"""Corporate accounts (FR-04): company profile & branding, departments, directory, invitations, bulk import."""
import io
import uuid
import zipfile
from datetime import UTC, date, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.responses import Response
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.deps import (
    Principal,
    active_membership,
    get_principal,
    require_approved_company,
    require_company_admin,
)
from app.core.security import new_token, token_hash
from app.db.session import get_db
from app.models import (
    BulkImportJob,
    Company,
    CompanyInvitation,
    CompanyMember,
    Department,
    MediaAsset,
    MemberRole,
    MemberStatus,
    Order,
    Profile,
    ProfileEvent,
    QRCode,
    QRScanLog,
    QRStatus,
    ResumeDetails,
    ReviewStatus,
    RoleName,
    User,
    Visibility,
    VisitingCardDetails,
    aware,
)
from app.schemas import HEX_RE, Phone, Url
from app.services import imports as importsvc
from app.services import qr as qrsvc
from app.services import sessions
from app.services.audit import audit
from app.services.notify import notify, send_email

router = APIRouter(prefix="/company", tags=["company"])
INVITE_DAYS = 14
EDITABLE_CHOICES = {"photo_asset_id", "phone", "whatsapp", "about", "social_links", "title", "location", "email",
                    "visibility", "skills", "education", "experience", "projects", "certifications"}


class CompanyUpdate(BaseModel):
    name: str | None = Field(None, min_length=2, max_length=200)
    industry: str | None = Field(None, max_length=120)
    website: Url = None
    phone: Phone = None
    address: str | None = Field(None, max_length=1000)
    city: str | None = Field(None, max_length=120)
    state: str | None = Field(None, max_length=120)
    postal_code: str | None = Field(None, max_length=16)
    logo_asset_id: uuid.UUID | None = None
    brand_primary: str | None = Field(None, pattern=HEX_RE)
    brand_accent: str | None = Field(None, pattern=HEX_RE)
    employee_editable_fields: list[str] | None = None


class DepartmentIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)


class MemberUpdate(BaseModel):
    department_id: uuid.UUID | None = None
    designation: str | None = Field(None, max_length=200)
    employee_code: str | None = Field(None, max_length=64)
    role: Literal["admin", "member"] | None = None


class InviteIn(BaseModel):
    email: EmailStr
    name: str | None = Field(None, max_length=200)
    phone: Phone = None
    department_id: uuid.UUID | None = None
    designation: str | None = Field(None, max_length=200)
    employee_code: str | None = Field(None, max_length=64)
    role: Literal["admin", "member"] = "member"
    profile_type: Literal["visiting", "resume"] | None = None
    joined_at: date | None = None


class TokenIn(BaseModel):
    token: str = Field(min_length=10, max_length=200)


# ------------------------------------------------------------------ helpers
def company_out(db: Session, co: Company) -> dict:
    logo = db.get(MediaAsset, co.logo_asset_id) if co.logo_asset_id else None
    from app.services import storage
    return {"id": str(co.id), "name": co.name, "slug": co.slug, "industry": co.industry, "website": co.website,
            "email": co.email, "phone": co.phone, "address": co.address, "city": co.city, "state": co.state,
            "postal_code": co.postal_code, "gstin": co.gstin, "employee_count": co.employee_count,
            "brand_primary": co.brand_primary, "brand_accent": co.brand_accent, "status": co.status,
            "employee_editable_fields": co.employee_editable_fields, "verification_notes": co.verification_notes,
            "verified_at": co.verified_at, "logo_asset_id": str(co.logo_asset_id) if co.logo_asset_id else None,
            "logo_url": storage.signed_url(logo.id, logo.storage_key, logo.mime) if logo else None,
            "created_at": co.created_at}


def member_out(db: Session, m: CompanyMember) -> dict:
    profiles = db.scalars(select(Profile).where(Profile.user_id == m.user_id, Profile.company_id == m.company_id)).all()
    return {"id": str(m.id), "user_id": str(m.user_id), "name": m.user.name, "email": m.user.email,
            "phone": m.user.phone, "employee_code": m.employee_code, "designation": m.designation,
            "department": {"id": str(m.department.id), "name": m.department.name} if m.department else None,
            "role": m.role, "status": m.status, "joined_at": m.joined_at, "departed_at": m.departed_at,
            "company_profiles": [{"id": str(x.id), "type": x.type, "status": x.status, "visibility": x.visibility,
                                  "slug": x.slug} for x in profiles]}


def invitation_out(i: CompanyInvitation) -> dict:
    return {"id": str(i.id), "email": i.email, "name": i.name, "role": i.role, "designation": i.designation,
            "employee_code": i.employee_code, "profile_type": i.profile_type, "status": i.status,
            "expires_at": i.expires_at, "accepted_at": i.accepted_at, "created_at": i.created_at,
            "department_id": str(i.department_id) if i.department_id else None}


def _member(db: Session, member_id, p: Principal) -> CompanyMember:
    m = db.get(CompanyMember, member_id)
    if not m or m.company_id != p.company_id:
        raise HTTPException(404, "Member not found")
    return m


def _dept(db: Session, dept_id, company_id) -> None:
    if dept_id:
        d = db.get(Department, dept_id)
        if not d or d.company_id != company_id:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown department")


def create_invitation(db: Session, co: Company, inviter: User, data: dict) -> tuple[CompanyInvitation, str]:
    email = data["email"].lower()
    if db.scalar(select(func.count()).select_from(CompanyMember).join(User).where(
            CompanyMember.company_id == co.id, func.lower(User.email) == email,
            CompanyMember.status == MemberStatus.ACTIVE)):
        raise HTTPException(status.HTTP_409_CONFLICT, f"{email} is already a member")
    for old in db.scalars(select(CompanyInvitation).where(CompanyInvitation.company_id == co.id,
                                                         CompanyInvitation.email == email,
                                                         CompanyInvitation.status == "pending")):
        old.status = "revoked"  # a new invitation supersedes older ones: single live token per person
    tok = new_token(24)
    inv = CompanyInvitation(company_id=co.id, email=email, name=data.get("name"), token_hash=token_hash(tok),
                            role=data.get("role") or MemberRole.MEMBER, department_id=data.get("department_id"),
                            designation=data.get("designation"), employee_code=data.get("employee_code"),
                            phone=data.get("phone"), profile_type=data.get("profile_type"),
                            joined_at=data.get("joined_at"), invited_by_id=inviter.id,
                            expires_at=datetime.now(UTC) + timedelta(days=INVITE_DAYS))
    db.add(inv)
    send_email(db, email, f"{co.name} invited you to Sofzenix",
               f"{inviter.name} invited you to join {co.name} on Sofzenix Smart Digital Identity.\n\n"
               f"Accept: {get_settings().public_web_url}/invite/{tok}\n"
               f"This single-use link expires in {INVITE_DAYS} days.")
    return inv, tok


# ------------------------------------------------------------------ company
@router.get("")
def my_company(p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    if not p.membership:
        raise HTTPException(404, "You are not a member of a company")
    out = company_out(db, db.get(Company, p.company_id))
    out["my_role"] = p.membership.role
    if not p.is_company_admin:  # employees see only basic company info
        out = {k: out[k] for k in ("id", "name", "slug", "industry", "website", "logo_url", "brand_primary",
                                   "brand_accent", "status", "employee_editable_fields", "my_role")}
    return out


@router.patch("")
def update_company(body: CompanyUpdate, p: Principal = Depends(require_company_admin), db: Session = Depends(get_db)):
    co = db.get(Company, p.company_id)
    changes = body.model_dump(exclude_unset=True)
    if "logo_asset_id" in changes and body.logo_asset_id:
        a = db.get(MediaAsset, body.logo_asset_id)
        if not a or a.kind != "logo" or a.owner_id != p.id:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Invalid logo")
        a.company_id = co.id
    if body.employee_editable_fields is not None:
        bad = set(body.employee_editable_fields) - EDITABLE_CHOICES
        if bad:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"Unknown fields: {', '.join(sorted(bad))}")
    if "name" in changes and co.status == "approved" and changes["name"] != co.name:
        co.status = "pending"  # legal name change needs re-verification
        co.verification_notes = "Name changed; re-verification required"
    for k, v in changes.items():
        if k in ("brand_primary", "brand_accent") and v:
            v = v.lower()
        setattr(co, k, v)
    audit(db, p.user, "company.update", "company", co.id, fields=sorted(changes))
    db.commit()
    return company_out(db, co)


# ------------------------------------------------------------------ departments
@router.get("/departments")
def departments(p: Principal = Depends(require_company_admin), db: Session = Depends(get_db)):
    rows = db.execute(select(Department, func.count(CompanyMember.id)).outerjoin(
        CompanyMember, (CompanyMember.department_id == Department.id) & (CompanyMember.status == MemberStatus.ACTIVE))
        .where(Department.company_id == p.company_id).group_by(Department.id).order_by(Department.name)).all()
    return [{"id": str(d.id), "name": d.name, "member_count": n} for d, n in rows]


@router.post("/departments", status_code=201)
def add_department(body: DepartmentIn, p: Principal = Depends(require_company_admin), db: Session = Depends(get_db)):
    d = Department(company_id=p.company_id, name=body.name.strip())
    db.add(d)
    try:
        db.commit()
    except IntegrityError as e:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Department already exists") from e
    return {"id": str(d.id), "name": d.name, "member_count": 0}


@router.patch("/departments/{dept_id}")
def rename_department(dept_id: uuid.UUID, body: DepartmentIn, p: Principal = Depends(require_company_admin),
                      db: Session = Depends(get_db)):
    d = db.get(Department, dept_id)
    if not d or d.company_id != p.company_id:
        raise HTTPException(404, "Department not found")
    d.name = body.name.strip()
    try:
        db.commit()
    except IntegrityError as e:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Department already exists") from e
    return {"id": str(d.id), "name": d.name}


@router.delete("/departments/{dept_id}", status_code=204)
def delete_department(dept_id: uuid.UUID, p: Principal = Depends(require_company_admin), db: Session = Depends(get_db)):
    d = db.get(Department, dept_id)
    if not d or d.company_id != p.company_id:
        raise HTTPException(404, "Department not found")
    db.delete(d)  # members keep their membership; department set to NULL
    db.commit()


# ------------------------------------------------------------------ members / directory
@router.get("/members")
def members(q: str | None = Query(None, max_length=100), department_id: uuid.UUID | None = None,
            status_: Literal["active", "departed", "all"] = Query("active", alias="status"),
            p: Principal = Depends(require_company_admin), db: Session = Depends(get_db)):
    stmt = select(CompanyMember).join(User).where(CompanyMember.company_id == p.company_id)
    if status_ != "all":
        stmt = stmt.where(CompanyMember.status == status_)
    if department_id:
        stmt = stmt.where(CompanyMember.department_id == department_id)
    if q:
        like = f"%{q.lower()}%"
        stmt = stmt.where(or_(func.lower(User.name).like(like), func.lower(User.email).like(like),
                              func.lower(CompanyMember.employee_code).like(like),
                              func.lower(CompanyMember.designation).like(like)))
    return [member_out(db, m) for m in db.scalars(stmt.order_by(User.name).limit(1000)).unique()]


@router.patch("/members/{member_id}")
def update_member(member_id: uuid.UUID, body: MemberUpdate, p: Principal = Depends(require_company_admin),
                  db: Session = Depends(get_db)):
    m = _member(db, member_id, p)
    changes = body.model_dump(exclude_unset=True)
    if "department_id" in changes:
        _dept(db, body.department_id, p.company_id)
    if changes.get("role") == MemberRole.MEMBER and m.role == MemberRole.ADMIN:
        admins = db.scalar(select(func.count()).select_from(CompanyMember).where(
            CompanyMember.company_id == p.company_id, CompanyMember.role == MemberRole.ADMIN,
            CompanyMember.status == MemberStatus.ACTIVE))
        if admins <= 1:
            raise HTTPException(status.HTTP_409_CONFLICT, "A company needs at least one administrator")
    for k, v in changes.items():
        setattr(m, k, v)
    if changes.get("role") == MemberRole.ADMIN:
        sessions.ensure_role(db, m.user, RoleName.COMPANY_ADMIN)
    try:
        audit(db, p.user, "member.update", "company_member", m.id, fields=sorted(changes))
        db.commit()
    except IntegrityError as e:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Employee ID already used") from e
    return member_out(db, m)


@router.post("/members/{member_id}/deactivate")
def deactivate_member(member_id: uuid.UUID, p: Principal = Depends(require_company_admin), db: Session = Depends(get_db)):
    """Employee departure: company-issued profiles are disabled immediately; personal profiles are untouched."""
    m = _member(db, member_id, p)
    if m.user_id == p.id:
        raise HTTPException(status.HTTP_409_CONFLICT, "You cannot deactivate yourself")
    if m.status == MemberStatus.DEPARTED:
        raise HTTPException(status.HTTP_409_CONFLICT, "Already deactivated")
    m.status, m.departed_at = MemberStatus.DEPARTED, datetime.now(UTC)
    affected = db.scalars(select(Profile).where(Profile.user_id == m.user_id, Profile.company_id == m.company_id)).all()
    for prof in affected:
        prof.visibility, prof.status = Visibility.DISABLED, ReviewStatus.ARCHIVED
        for q in db.scalars(select(QRCode).where(QRCode.profile_id == prof.id, QRCode.status == QRStatus.ACTIVE)):
            q.status = QRStatus.DISABLED
    sessions.remove_role(m.user, RoleName.EMPLOYEE)
    if m.role == MemberRole.ADMIN:
        sessions.remove_role(m.user, RoleName.COMPANY_ADMIN)
    notify(db, m.user, f"You left {m.company.name}",
           "Your company-issued profiles were deactivated. Your personal profiles are unaffected.", "company")
    audit(db, p.user, "member.deactivate", "company_member", m.id, disabled_profiles=len(affected))
    db.commit()
    return member_out(db, m)


# ------------------------------------------------------------------ invitations
@router.get("/invitations")
def invitations(p: Principal = Depends(require_company_admin), db: Session = Depends(get_db)):
    rows = db.scalars(select(CompanyInvitation).where(CompanyInvitation.company_id == p.company_id)
                      .order_by(CompanyInvitation.created_at.desc()).limit(500))
    now = datetime.now(UTC)
    out = []
    for i in rows:
        o = invitation_out(i)
        if i.status == "pending" and aware(i.expires_at) < now:
            o["status"] = "expired"
        out.append(o)
    return out


@router.post("/invitations", status_code=201)
def invite(body: InviteIn, p: Principal = Depends(require_approved_company), db: Session = Depends(get_db)):
    _dept(db, body.department_id, p.company_id)
    inv, _ = create_invitation(db, db.get(Company, p.company_id), p.user, body.model_dump())
    audit(db, p.user, "invitation.create", "company", p.company_id, email=inv.email)
    db.commit()
    return invitation_out(inv)


@router.delete("/invitations/{inv_id}", status_code=204)
def revoke_invitation(inv_id: uuid.UUID, p: Principal = Depends(require_company_admin), db: Session = Depends(get_db)):
    inv = db.get(CompanyInvitation, inv_id)
    if not inv or inv.company_id != p.company_id:
        raise HTTPException(404, "Invitation not found")
    if inv.status == "pending":
        inv.status = "revoked"
        db.commit()


def _pending_invitation(db: Session, token: str) -> CompanyInvitation:
    inv = db.scalar(select(CompanyInvitation).where(CompanyInvitation.token_hash == token_hash(token)))
    if not inv or inv.status != "pending" or aware(inv.expires_at) < datetime.now(UTC):
        raise HTTPException(status.HTTP_410_GONE, "This invitation is invalid, used or expired")
    return inv


@router.get("/invitations/lookup/{token}")
def invitation_lookup(token: str, db: Session = Depends(get_db)):
    """Public: shown on the invite landing page before sign-in."""
    inv = _pending_invitation(db, token)
    co = db.get(Company, inv.company_id)
    masked = inv.email[0] + "***" + inv.email[inv.email.index("@"):]
    return {"company": co.name, "email_hint": masked, "name": inv.name, "expires_at": inv.expires_at}


@router.post("/invitations/accept")
def accept_invitation(body: TokenIn, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    inv = _pending_invitation(db, body.token)
    if inv.email.lower() != p.user.email.lower():
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This invitation was sent to a different email address")
    if active_membership(db, p.id):
        raise HTTPException(status.HTTP_409_CONFLICT, "You are already a member of a company")
    co = db.get(Company, inv.company_id)
    existing = db.scalar(select(CompanyMember).where(CompanyMember.company_id == co.id, CompanyMember.user_id == p.id))
    if existing:  # rejoining after departure
        existing.status, existing.departed_at, existing.role = MemberStatus.ACTIVE, None, inv.role
        existing.department_id, existing.designation = inv.department_id, inv.designation
        m = existing
    else:
        m = CompanyMember(company_id=co.id, user_id=p.id, role=inv.role, department_id=inv.department_id,
                          designation=inv.designation, employee_code=inv.employee_code, joined_at=inv.joined_at)
        db.add(m)
    inv.status, inv.accepted_at = "accepted", datetime.now(UTC)
    p.user.email_verified_at = p.user.email_verified_at or datetime.now(UTC)  # token proves mailbox control
    sessions.ensure_role(db, p.user, RoleName.EMPLOYEE)
    if inv.role == MemberRole.ADMIN:
        sessions.ensure_role(db, p.user, RoleName.COMPANY_ADMIN)
    if inv.phone and not p.user.phone:
        p.user.phone = inv.phone
    db.flush()
    if inv.profile_type:
        from app.api.routes.profiles import _unique_slug, ensure_qr
        prof = Profile(user_id=p.id, company_id=co.id, type=inv.profile_type, display_name=p.user.name,
                       title=inv.designation, email=p.user.email, phone=p.user.phone,
                       slug=_unique_slug(db, p.user.name))
        db.add(prof)
        db.flush()
        if inv.profile_type == "visiting":
            db.add(VisitingCardDetails(profile_id=prof.id, business_name=co.name, website=co.website,
                                       industry=co.industry))
        else:
            db.add(ResumeDetails(profile_id=prof.id, current_company=co.name))
        ensure_qr(db, prof)
    audit(db, p.user, "invitation.accept", "company", co.id)
    try:
        db.commit()
    except IntegrityError as e:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Employee ID already used in this company") from e
    return {"company": {"id": str(co.id), "name": co.name}, "role": m.role}


# ------------------------------------------------------------------ bulk import
def job_out(j: BulkImportJob, rows: bool = True) -> dict:
    out = {"id": str(j.id), "filename": j.filename, "status": j.status, "total_rows": j.total_rows,
           "success_count": j.success_count, "failure_count": j.failure_count, "created_at": j.created_at}
    if rows:
        out["rows"] = j.rows
    return out


@router.post("/imports", status_code=201)
async def import_preview(file: UploadFile = File(...), p: Principal = Depends(require_approved_company),
                         db: Session = Depends(get_db)):
    data = await file.read(5 * 1024 * 1024 + 1)
    if len(data) > 5 * 1024 * 1024:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "Max 5 MB")
    try:
        rows = importsvc.parse(db, p.company_id, file.filename or "upload.csv", data)
    except importsvc.ImportError_ as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(e)) from e
    depts = {d.name.lower(): d for d in db.scalars(select(Department).where(Department.company_id == p.company_id))}
    for r in rows:
        r["new_department"] = bool(r["department"] and r["department"].lower() not in depts)
    valid = sum(1 for r in rows if r["valid"])
    j = BulkImportJob(company_id=p.company_id, uploader_id=p.id, filename=(file.filename or "upload")[:255],
                      total_rows=len(rows), success_count=valid, failure_count=len(rows) - valid, rows=rows)
    db.add(j)
    db.commit()
    return job_out(j)


@router.get("/imports")
def import_jobs(p: Principal = Depends(require_company_admin), db: Session = Depends(get_db)):
    return [job_out(j, rows=False) for j in db.scalars(select(BulkImportJob).where(
        BulkImportJob.company_id == p.company_id).order_by(BulkImportJob.created_at.desc()).limit(50))]


@router.get("/imports/{job_id}")
def import_job(job_id: uuid.UUID, p: Principal = Depends(require_company_admin), db: Session = Depends(get_db)):
    j = db.get(BulkImportJob, job_id)
    if not j or j.company_id != p.company_id:
        raise HTTPException(404, "Import not found")
    return job_out(j)


@router.post("/imports/{job_id}/commit")
def import_commit(job_id: uuid.UUID, p: Principal = Depends(require_approved_company), db: Session = Depends(get_db)):
    """Send invitations for every valid row (departments created as needed). Invalid rows are skipped."""
    j = db.get(BulkImportJob, job_id)
    if not j or j.company_id != p.company_id:
        raise HTTPException(404, "Import not found")
    if j.status != "previewed":
        raise HTTPException(status.HTTP_409_CONFLICT, "This import was already processed")
    co = db.get(Company, p.company_id)
    # re-validate against current data (members may have joined since the preview)
    depts = {d.name.lower(): d for d in db.scalars(select(Department).where(Department.company_id == co.id))}
    rows, sent, failed = [], 0, 0
    for r in j.rows:
        r = dict(r)
        if r["valid"]:
            try:
                dept = None
                if r.get("department"):
                    dept = depts.get(r["department"].lower())
                    if not dept:
                        dept = Department(company_id=co.id, name=r["department"][:120])
                        db.add(dept)
                        db.flush()
                        depts[dept.name.lower()] = dept
                with db.begin_nested():
                    create_invitation(db, co, p.user, {
                        "email": r["email"], "name": r["name"], "phone": r.get("phone"),
                        "department_id": dept.id if dept else None, "designation": r.get("designation"),
                        "employee_code": r.get("employee_id"), "profile_type": r.get("profile_type"),
                        "joined_at": date.fromisoformat(r["joining_date"]) if r.get("joining_date") else None})
                r["result"] = "invited"
                sent += 1
            except HTTPException as e:
                r["valid"], r["errors"], r["result"] = False, [e.detail], "failed"
                failed += 1
        else:
            r["result"] = "skipped"
            failed += 1
        rows.append(r)
    j.rows, j.success_count, j.failure_count, j.status = rows, sent, failed, "completed"
    audit(db, p.user, "import.commit", "company", co.id, invited=sent, failed=failed)
    db.commit()
    return job_out(j)


@router.get("/imports-template.csv")
def import_template():
    csv = ("Employee ID,Name,Email,Phone,Department,Designation,Profile Type,Joining Date\n"
           "E001,Asha Rao,asha.rao@example.com,+91 98765 43210,Sales,Account Manager,visiting,2024-04-01\n")
    return Response(csv, media_type="text/csv", headers={"Content-Disposition": 'attachment; filename="employees.csv"'})


# ------------------------------------------------------------------ bulk QR & analytics
@router.get("/qr-export")
def qr_export(fmt: Literal["png", "svg"] = "png", department_id: uuid.UUID | None = None,
              p: Principal = Depends(require_approved_company), db: Session = Depends(get_db)):
    """ZIP of the active QR codes of all company-issued profiles."""
    stmt = select(Profile, QRCode).join(QRCode, QRCode.profile_id == Profile.id).where(
        Profile.company_id == p.company_id, QRCode.status == QRStatus.ACTIVE)
    if department_id:
        stmt = stmt.join(CompanyMember, (CompanyMember.user_id == Profile.user_id) &
                         (CompanyMember.company_id == Profile.company_id)).where(
            CompanyMember.department_id == department_id)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for prof, q in db.execute(stmt).all():
            data = qrsvc.png(qrsvc.url_for(q)) if fmt == "png" else qrsvc.svg(qrsvc.url_for(q))
            z.writestr(f"{prof.slug}-{q.label.replace('/', '-')[:30]}-{q.token[:6]}.{fmt}", data)
    return Response(buf.getvalue(), media_type="application/zip",
                    headers={"Content-Disposition": 'attachment; filename="company-qr-codes.zip"'})


@router.get("/analytics")
def company_analytics(days: int = Query(30, ge=1, le=365), p: Principal = Depends(require_company_admin),
                      db: Session = Depends(get_db)):
    from app.api.routes.profiles import analytics_for
    since = datetime.now(UTC) - timedelta(days=days)
    profiles = db.scalars(select(Profile).where(Profile.company_id == p.company_id)).all()
    totals = analytics_for(db, [x.id for x in profiles], days)
    members = db.scalars(select(CompanyMember).where(CompanyMember.company_id == p.company_id)).all()
    dept_of = {m.user_id: (m.department.name if m.department else "Unassigned") for m in members}
    by_dept: dict[str, dict] = {}
    for prof in profiles:
        d = by_dept.setdefault(dept_of.get(prof.user_id, "Unassigned"),
                               {"department": dept_of.get(prof.user_id, "Unassigned"), "profiles": 0, "views": 0,
                                "qr_scans": 0})
        d["profiles"] += 1
        d["views"] += db.scalar(select(func.count()).select_from(ProfileEvent).where(
            ProfileEvent.profile_id == prof.id, ProfileEvent.event_type == "view", ProfileEvent.occurred_at >= since))
        d["qr_scans"] += db.scalar(select(func.count()).select_from(QRScanLog).join(QRCode).where(
            QRCode.profile_id == prof.id, QRScanLog.scanned_at >= since))
    spend = db.scalar(select(func.coalesce(func.sum(Order.total_paise), 0)).where(
        Order.company_id == p.company_id, Order.payment_status.in_(("paid", "partially_refunded")))) or 0
    return {**totals, "employees_active": sum(1 for m in members if m.status == MemberStatus.ACTIVE),
            "employees_departed": sum(1 for m in members if m.status == MemberStatus.DEPARTED),
            "profiles_total": len(profiles),
            "profiles_published": sum(1 for x in profiles if x.published_version_id),
            "pending_invitations": db.scalar(select(func.count()).select_from(CompanyInvitation).where(
                CompanyInvitation.company_id == p.company_id, CompanyInvitation.status == "pending")),
            "by_department": sorted(by_dept.values(), key=lambda r: -r["views"]), "spend_paise": spend}
