"""Shared validators and small response models used across routers."""
import re
import uuid
from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict

from app.core.security import validate_password_strength

PHONE_RE = re.compile(r"^\+?[0-9 ()-]{7,20}$")
HEX_RE = r"^#[0-9a-fA-F]{6}$"


def _phone(v: str | None) -> str | None:
    if v in (None, ""):
        return None
    v = v.strip()
    if not PHONE_RE.match(v):
        raise ValueError("Invalid phone number")
    return v


def _url(v: str | None) -> str | None:
    if v in (None, ""):
        return None
    v = v.strip()
    if not re.match(r"^https?://", v, re.I):
        v = "https://" + v
    if not re.match(r"^https?://[^\s/$.?#][^\s<>\"']*$", v, re.I) or len(v) > 300:
        raise ValueError("Invalid URL")
    return v


def _password(v: str) -> str:
    return validate_password_strength(v)


def _gstin(v: str | None) -> str | None:
    if not v:
        return None
    v = v.strip().upper()
    if not re.match(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$", v):
        raise ValueError("Invalid GSTIN")
    return v


Phone = Annotated[str | None, AfterValidator(_phone)]
Url = Annotated[str | None, AfterValidator(_url)]
Password = Annotated[str, AfterValidator(_password)]
GSTIN = Annotated[str | None, AfterValidator(_gstin)]


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class CompanyBrief(ORM):
    id: uuid.UUID
    name: str
    slug: str
    status: str


class MembershipOut(BaseModel):
    company: CompanyBrief
    role: str
    designation: str | None
    department: str | None
    employee_code: str | None


class UserOut(ORM):
    id: uuid.UUID
    name: str
    email: str
    phone: str | None
    status: str
    email_verified: bool = False
    roles: list[str] = []
    mfa_enabled: bool
    must_change_password: bool
    created_at: datetime
    last_login_at: datetime | None = None


def user_out(u) -> UserOut:
    out = UserOut.model_validate(u)
    out.email_verified, out.roles = bool(u.email_verified_at), sorted(u.roles)
    return out


class Page(BaseModel):
    items: list
    total: int
    limit: int
    offset: int
