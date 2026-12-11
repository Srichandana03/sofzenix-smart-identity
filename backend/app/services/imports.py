"""Bulk employee import (FR-04): CSV/XLSX parse, validate, detect duplicates, report row-level errors."""
import csv
import io
import re
from datetime import date, datetime

from email_validator import EmailNotValidError, validate_email
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import CompanyInvitation, CompanyMember, User

COLUMNS = {  # canonical -> accepted header spellings
    "employee_id": ("employee id", "employee_id", "emp id", "employee code"),
    "name": ("name", "full name", "employee name"),
    "email": ("email", "email address", "work email"),
    "phone": ("phone", "mobile", "phone number"),
    "department": ("department", "dept"),
    "designation": ("designation", "title", "job title"),
    "profile_type": ("profile type", "profile_type", "type"),
    "joining_date": ("joining date", "joining_date", "date of joining", "doj"),
}
REQUIRED = ("name", "email")
MAX_ROWS = 2000
PHONE = re.compile(r"^\+?[0-9 ()-]{7,20}$")


class ImportError_(ValueError):
    pass


def _rows_from_file(filename: str, data: bytes) -> list[list[str]]:
    name = filename.lower()
    if name.endswith(".xlsx"):
        from openpyxl import load_workbook
        try:
            wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        except Exception as e:  # noqa: BLE001 - openpyxl raises many types for bad files
            raise ImportError_("Could not read the Excel file") from e
        ws = wb.active
        out = []
        for row in ws.iter_rows(values_only=True):
            out.append(["" if v is None else (v.date().isoformat() if isinstance(v, datetime) else
                                               v.isoformat() if isinstance(v, date) else str(v)).strip() for v in row])
            if len(out) > MAX_ROWS + 1:
                break
        return out
    if name.endswith(".csv"):
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError as e:
            raise ImportError_("CSV must be UTF-8 encoded") from e
        return [[c.strip() for c in r] for r in csv.reader(io.StringIO(text))]
    raise ImportError_("Upload a .csv or .xlsx file")


def _parse_date(v: str) -> str | None:
    if not v:
        return None
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d.%m.%Y"):
        try:
            return datetime.strptime(v, fmt).date().isoformat()
        except ValueError:
            continue
    raise ValueError("joining date must be YYYY-MM-DD or DD-MM-YYYY")


def parse(db: Session, company_id, filename: str, data: bytes) -> list[dict]:
    raw = [r for r in _rows_from_file(filename, data) if any(c for c in r)]
    if not raw:
        raise ImportError_("The file is empty")
    header = [h.lower().strip() for h in raw[0]]
    index = {}
    for canon, names in COLUMNS.items():
        for i, h in enumerate(header):
            if h in names:
                index[canon] = i
    missing = [c for c in REQUIRED if c not in index]
    if missing:
        raise ImportError_(f"Missing required column(s): {', '.join(missing)}")
    body = raw[1:]
    if len(body) > MAX_ROWS:
        raise ImportError_(f"At most {MAX_ROWS} rows per import")

    existing_emails = {e for (e,) in db.execute(select(func.lower(User.email)).join(
        CompanyMember, CompanyMember.user_id == User.id).where(CompanyMember.company_id == company_id))}
    pending = {e for (e,) in db.execute(select(func.lower(CompanyInvitation.email)).where(
        CompanyInvitation.company_id == company_id, CompanyInvitation.status == "pending"))}
    codes = {c for (c,) in db.execute(select(CompanyMember.employee_code).where(
        CompanyMember.company_id == company_id, CompanyMember.employee_code.is_not(None)))}
    seen_emails, seen_codes, out = set(), set(), []
    for n, r in enumerate(body, start=2):
        row = {k: (r[index[k]].strip() if k in index and index[k] < len(r) else "") or None for k in COLUMNS}
        errors = []
        if not row["name"] or len(row["name"]) < 2:
            errors.append("name is required")
        try:
            row["email"] = validate_email(row["email"] or "", check_deliverability=False).normalized.lower()
        except EmailNotValidError:
            errors.append("invalid email")
        if row["phone"] and not PHONE.match(row["phone"]):
            errors.append("invalid phone")
        pt = (row["profile_type"] or "visiting").lower()
        if pt not in ("visiting", "resume", "none"):
            errors.append("profile type must be visiting, resume or none")
        row["profile_type"] = None if pt == "none" else pt
        try:
            row["joining_date"] = _parse_date(row["joining_date"] or "")
        except ValueError as e:
            errors.append(str(e))
        em, code = (row["email"] or "").lower(), row["employee_id"]
        if em in seen_emails:
            errors.append("duplicate email in file")
        elif em in existing_emails:
            errors.append("already a member of this company")
        elif em in pending:
            errors.append("already invited")
        if code:
            if code in seen_codes:
                errors.append("duplicate employee ID in file")
            elif code in codes:
                errors.append("employee ID already used")
            seen_codes.add(code)
        seen_emails.add(em)
        out.append({"row": n, **row, "errors": errors, "valid": not errors})
    return out
