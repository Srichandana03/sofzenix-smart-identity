"""Resource-level authorisation for profiles and related records."""
from datetime import UTC, datetime

from fastapi import HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.deps import Principal
from app.core.security import token_hash
from app.models import Company, Profile, ProfileAccessGrant, ReviewStatus, Visibility, aware


def manager_role(p: Principal | None, profile: Profile) -> str | None:
    """'admin' | 'owner' | 'company' | None. Personal profiles are never managed by an employer."""
    if not p:
        return None
    if p.is_admin:
        return "admin"
    if profile.company_id and p.manages_company(profile.company_id):
        return "company"
    if profile.user_id == p.id:
        return "owner"
    return None


def get_managed_profile(db: Session, profile_id, p: Principal) -> tuple[Profile, str]:
    prof = db.get(Profile, profile_id)
    role = manager_role(p, prof) if prof else None
    if not role:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Profile not found")
    return prof, role


def editable_fields(db: Session, profile: Profile, role: str) -> set[str] | None:
    """None = everything. Employees editing a company-issued profile get the company's allow-list."""
    if role in ("admin", "company") or not profile.company_id:
        return None
    co = db.get(Company, profile.company_id)
    return set(co.employee_editable_fields or []) if co else set()


def grant_level(db: Session, profile: Profile, p: Principal | None, share_token: str | None) -> bool:
    now = datetime.now(UTC)
    conds = []
    if p:
        conds.append(ProfileAccessGrant.viewer_id == p.id)
    if share_token:
        conds.append(ProfileAccessGrant.token_hash == token_hash(share_token))
    if not conds:
        return False
    grants = db.scalars(select(ProfileAccessGrant).where(ProfileAccessGrant.profile_id == profile.id,
                                                         ProfileAccessGrant.revoked_at.is_(None), or_(*conds))).all()
    return any(g.expires_at is None or aware(g.expires_at) > now for g in grants)


def viewer_level(db: Session, profile: Profile, p: Principal | None, share_token: str | None = None) -> str:
    if manager_role(p, profile):
        return "manager"
    return "authorized" if grant_level(db, profile, p, share_token) else "public"


def publicly_available(profile: Profile) -> bool:
    return bool(profile.published_version_id) and profile.visibility != Visibility.DISABLED and \
        profile.status not in (ReviewStatus.SUSPENDED, ReviewStatus.ARCHIVED)
