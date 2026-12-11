"""Authentication and authorisation dependencies.

A Principal bundles the user, their login session and their active company membership (if any).
Company permissions are always derived from membership, never from a global flag.
"""
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import decode_token
from app.db.session import get_db
from app.models import (
    AuthSession,
    Company,
    CompanyMember,
    CompanyStatus,
    MemberRole,
    MemberStatus,
    RoleName,
    User,
    aware,
)


@dataclass
class Principal:
    user: User
    session: AuthSession
    membership: CompanyMember | None

    @property
    def id(self) -> uuid.UUID:
        return self.user.id

    @property
    def roles(self) -> set[str]:
        return self.user.roles

    @property
    def is_admin(self) -> bool:
        return RoleName.ADMIN in self.roles

    @property
    def is_operator(self) -> bool:
        return RoleName.OPERATOR in self.roles

    @property
    def company_id(self) -> uuid.UUID | None:
        return self.membership.company_id if self.membership else None

    @property
    def is_company_admin(self) -> bool:
        return bool(self.membership and self.membership.role == MemberRole.ADMIN)

    def manages_company(self, company_id) -> bool:
        return self.is_company_admin and company_id is not None and self.company_id == company_id


def active_membership(db: Session, user_id) -> CompanyMember | None:
    return db.scalar(select(CompanyMember).where(CompanyMember.user_id == user_id,
                                                 CompanyMember.status == MemberStatus.ACTIVE)
                     .order_by(CompanyMember.created_at))


def _token(request: Request) -> str | None:
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return request.cookies.get(get_settings().access_cookie)


def get_optional_principal(request: Request, db: Session = Depends(get_db)) -> Principal | None:
    tok = _token(request)
    payload = decode_token(tok) if tok else None
    if not payload:
        return None
    try:
        sess = db.get(AuthSession, uuid.UUID(payload["sid"]))
        user = db.get(User, uuid.UUID(payload["sub"]))
    except (KeyError, ValueError):
        return None
    if not sess or not user or sess.user_id != user.id or sess.revoked_at or \
            aware(sess.expires_at) < datetime.now(UTC) or not user.is_active:
        return None
    return Principal(user=user, session=sess, membership=active_membership(db, user.id))


def require_commerce() -> None:
    """Commercial features are off in the revised client scope: their routes answer 404 as if they did not exist."""
    if not get_settings().commerce_enabled:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")


def require_mfa_scope() -> None:
    """Two-factor routes (/auth/mfa/*) exist only where two-factor sign-in is used (commercial scope): 404 otherwise."""
    if not get_settings().mfa_in_use:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")


def require_public_signup() -> None:
    """Public self-registration is off in the revised client scope: only Sofzenix staff have accounts."""
    if not get_settings().public_signup_enabled:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")


def get_principal(p: Principal | None = Depends(get_optional_principal)) -> Principal:
    if not p:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    return p


def require_verified(p: Principal = Depends(get_principal)) -> Principal:
    if not p.user.email_verified_at:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Please verify your email address first")
    return p


def _mfa_ok(p: Principal) -> bool:
    return not get_settings().mfa_in_use or p.session.mfa_verified


def require_admin(p: Principal = Depends(get_principal)) -> Principal:
    if not p.is_admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Sofzenix administrator access required")
    if not _mfa_ok(p):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Multi-factor authentication required")
    return p


def require_operator(p: Principal = Depends(get_principal)) -> Principal:
    if not (p.is_operator or p.is_admin):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Printing operator access required")
    if not _mfa_ok(p):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Multi-factor authentication required")
    return p


def require_company_admin(p: Principal = Depends(get_principal), db: Session = Depends(get_db)) -> Principal:
    if not p.is_company_admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Company administrator access required")
    return p


def require_approved_company(p: Principal = Depends(require_company_admin), db: Session = Depends(get_db)) -> Principal:
    co = db.get(Company, p.company_id)
    if not co or co.status != CompanyStatus.APPROVED:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Your company must be verified by Sofzenix first")
    return p
