import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.responses import Response
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.routes.auth import slugify
from app.core.config import get_settings
from app.core.deps import Principal, get_principal
from app.db.session import get_db
from app.models import (
    PRIVACY_FIELDS,
    SECTION_MODELS,
    CardDesign,
    Company,
    CompanyStatus,
    FieldRule,
    MediaAsset,
    OrderItem,
    Profile,
    ProfileEvent,
    ProfilePrivacy,
    ProfileReview,
    ProfileVersion,
    QRCode,
    QRScanLog,
    ResumeDetails,
    ReviewStatus,
    User,
    VisitingCardDetails,
)
from app.schemas import Phone, Url
from app.services import cards, documents, storage
from app.services import qr as qrsvc
from app.services.access import editable_fields, get_managed_profile
from app.services.audit import audit
from app.services.notify import notify_admins
from app.services.profile_content import SECTION_FIELDS, build_content, contact_methods, filter_content

router = APIRouter(prefix="/profiles", tags=["profiles"])
EDITED_STATES = {ReviewStatus.APPROVED, ReviewStatus.REJECTED, ReviewStatus.CHANGES_REQUESTED, ReviewStatus.SUBMITTED,
                 ReviewStatus.IN_REVIEW}


COVER_KINDS = ("cover", "gallery", "photo")


# ------------------------------------------------------------------ schemas
class ProfileCore(BaseModel):
    display_name: str | None = Field(None, min_length=2, max_length=200)
    title: str | None = Field(None, max_length=200)
    email: EmailStr | None = None
    phone: Phone = None
    location: str | None = Field(None, max_length=200)
    about: str | None = Field(None, max_length=3000)
    photo_asset_id: uuid.UUID | None = None
    cover_asset_id: uuid.UUID | None = None
    theme: Literal["classic", "signature"] | None = None


class ProfileCreate(ProfileCore):
    type: Literal["visiting", "resume"]
    display_name: str = Field(min_length=2, max_length=200)
    company_issued: bool = False  # company admins: create a company-issued profile
    for_user_id: uuid.UUID | None = None  # company admins: the employee who will own it


class HoursItem(BaseModel):
    day: str = Field(max_length=40)
    time: str = Field(max_length=40)


class VisitingIn(BaseModel):
    business_name: str | None = Field(None, max_length=200)
    business_logo_asset_id: uuid.UUID | None = None
    business_description: str | None = Field(None, max_length=3000)
    industry: str | None = Field(None, max_length=120)
    whatsapp: Phone = None
    website: Url = None
    address: str | None = Field(None, max_length=1000)
    maps_url: Url = None
    hours: list[HoursItem] = Field(default_factory=list, max_length=14)


class ResumeIn(BaseModel):
    objective: str | None = Field(None, max_length=2000)
    summary: str | None = Field(None, max_length=4000)
    experience_years: int | None = Field(None, ge=0, le=70)
    current_company: str | None = Field(None, max_length=200)
    availability: Literal["open_to_work", "employed", "not_looking", "freelance"] | None = None
    portfolio_url: Url = None
    whatsapp: Phone = None
    resume_asset_id: uuid.UUID | None = None  # uploaded PDF (POST /media kind=resume)


D10 = Field(None, max_length=10)


class EducationIn(BaseModel):
    institution: str = Field(min_length=1, max_length=200)
    degree: str | None = Field(None, max_length=200)
    specialization: str | None = Field(None, max_length=200)
    start_date: str | None = D10
    end_date: str | None = D10
    grade: str | None = Field(None, max_length=40)


class ExperienceIn(BaseModel):
    company: str = Field(min_length=1, max_length=200)
    role: str = Field(min_length=1, max_length=200)
    start_date: str | None = D10
    end_date: str | None = D10
    is_current: bool = False
    responsibilities: str | None = Field(None, max_length=3000)


class SkillIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    category: str | None = Field(None, max_length=80)
    proficiency: Literal["beginner", "intermediate", "advanced", "expert"] | None = None


class ProjectIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(None, max_length=3000)
    technologies: list[str] = Field(default_factory=list, max_length=20)
    link: Url = None


class CertificationIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    issuer: str | None = Field(None, max_length=200)
    issue_date: str | None = D10
    expiry_date: str | None = D10
    credential_id: str | None = Field(None, max_length=120)
    credential_url: Url = None


class AchievementIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(None, max_length=2000)
    date: str | None = D10


class LanguageIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    proficiency: Literal["basic", "conversational", "fluent", "native"] | None = None


class SocialIn(BaseModel):
    platform: Literal["linkedin", "github", "twitter", "instagram", "facebook", "youtube", "portfolio", "behance",
                      "dribbble", "other"]
    url: Url


class ServiceIn(BaseModel):
    kind: Literal["service", "product"] = "service"
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(None, max_length=2000)


class GalleryIn(BaseModel):
    asset_id: uuid.UUID
    caption: str | None = Field(None, max_length=200)


SECTION_SCHEMAS = {"education": EducationIn, "experience": ExperienceIn, "skills": SkillIn, "projects": ProjectIn,
                   "certifications": CertificationIn, "achievements": AchievementIn, "languages": LanguageIn,
                   "social_links": SocialIn, "services": ServiceIn, "gallery": GalleryIn}
RESUME_ONLY = {"education", "experience", "skills", "projects", "certifications", "achievements", "languages"}
VISITING_ONLY = {"services", "gallery"}
SECTION_LIMIT = 50


class Reorder(BaseModel):
    ids: list[uuid.UUID] = Field(max_length=SECTION_LIMIT)


class VisibilityIn(BaseModel):
    visibility: Literal["public", "unlisted", "private", "disabled"]


class PrivacyIn(BaseModel):
    rules: dict[str, Literal["public", "private", "hidden"]]


# ------------------------------------------------------------------ helpers
def _unique_slug(db: Session, name: str) -> str:
    base = slugify(name)[:50]
    while True:  # random suffix => slugs are not enumerable
        slug = f"{base}-{secrets.token_hex(3)}"
        if not db.scalar(select(func.count()).select_from(Profile).where(Profile.slug == slug)):
            return slug


def _check_asset(db: Session, asset_id, p: Principal, profile_owner_id, kinds: tuple[str, ...]) -> None:
    if not asset_id:
        return
    a = db.get(MediaAsset, asset_id)
    ok = a and a.kind in kinds and (a.owner_id in (p.id, profile_owner_id) or p.is_admin or
                                    (a.company_id and p.manages_company(a.company_id)))
    if not ok:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Invalid file reference")


def mark_edited(profile: Profile) -> None:
    """Edits move the working copy back to draft; the approved version stays live (FR-08)."""
    if profile.status in EDITED_STATES:
        profile.status = ReviewStatus.DRAFT


def ensure_qr(db: Session, profile: Profile) -> QRCode:
    q = db.scalar(select(QRCode).where(QRCode.profile_id == profile.id).order_by(QRCode.created_at))
    if q:
        return q
    tok = qrsvc.new_token()
    q = QRCode(profile_id=profile.id, token=tok, url=qrsvc.resolver_url(tok), label="Default")
    db.add(q)
    return q


def summary(db: Session, prof: Profile) -> dict:
    return {"id": str(prof.id), "type": prof.type, "slug": prof.slug, "display_name": prof.display_name,
            "title": prof.title, "status": prof.status, "visibility": prof.visibility,
            "company_issued": bool(prof.company_id), "company_id": str(prof.company_id) if prof.company_id else None,
            "user_id": str(prof.user_id), "published": bool(prof.published_version_id),
            "published_at": prof.published_at, "updated_at": prof.updated_at,
            "public_url": qrsvc.profile_page_url(prof.slug)}


def detail(db: Session, prof: Profile, role: str) -> dict:
    content = build_content(db, prof)
    out = {**summary(db, prof), "content": content, "privacy": prof.rules(), "my_role": role,
           "editable_fields": sorted(editable_fields(db, prof, role) or []) or None,
           "qr_codes": [{"id": str(q.id), "token": q.token, "url": qrsvc.url_for(q), "label": q.label, "status": q.status,
                         "created_at": q.created_at} for q in db.scalars(
               select(QRCode).where(QRCode.profile_id == prof.id).order_by(QRCode.created_at))],
           "reviews": [{"decision": r.decision, "remarks": r.remarks, "created_at": r.created_at} for r in db.scalars(
               select(ProfileReview).where(ProfileReview.profile_id == prof.id)
               .order_by(ProfileReview.created_at.desc()).limit(10))]}
    photo = db.get(MediaAsset, prof.photo_asset_id) if prof.photo_asset_id else None
    out["photo_url"] = storage.signed_url(photo.id, photo.storage_key, photo.mime) if photo else None
    cover = db.get(MediaAsset, prof.cover_asset_id) if prof.cover_asset_id else None
    out["cover_url"] = storage.signed_url(cover.id, cover.storage_key, cover.mime) if cover else None
    pv = db.get(ProfileVersion, prof.published_version_id) if prof.published_version_id else None
    live_keys = ("display_name", "title", "email", "phone", "location", "about", "photo_asset_id", "visiting",
                 "resume", "sections", "theme", "cover_asset_id")
    out["has_unpublished_changes"] = not pv or any(pv.content.get(k) != content.get(k) for k in live_keys)
    return out


def _guard_fields(db: Session, prof: Profile, role: str, fields: set[str]) -> None:
    allowed = editable_fields(db, prof, role)
    if allowed is not None and not fields <= allowed:
        raise HTTPException(status.HTTP_403_FORBIDDEN,
                            f"Your company manages these fields: {', '.join(sorted(fields - allowed))}")


# ------------------------------------------------------------------ CRUD
@router.get("")
def list_profiles(scope: Literal["mine", "company"] = "mine", p: Principal = Depends(get_principal),
                  db: Session = Depends(get_db)):
    q = select(Profile).order_by(Profile.updated_at.desc())
    if scope == "company":
        if not p.is_company_admin:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Company administrator access required")
        q = q.where(Profile.company_id == p.company_id)
    else:
        q = q.where(Profile.user_id == p.id)
    return [summary(db, x) for x in db.scalars(q)]


@router.post("", status_code=201)
def create_profile(body: ProfileCreate, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    owner_id, company_id = p.id, None
    if body.company_issued or body.for_user_id:
        if not p.is_company_admin:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Only company administrators can issue company profiles")
        co = db.get(Company, p.company_id)
        if co.status != CompanyStatus.APPROVED:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Your company must be verified by Sofzenix first")
        company_id = co.id
        if body.for_user_id:
            from app.core.deps import active_membership
            m = active_membership(db, body.for_user_id)
            if not m or m.company_id != co.id:
                raise HTTPException(status.HTTP_403_FORBIDDEN, "That person is not an active member of your company")
            owner_id = body.for_user_id
    _check_asset(db, body.photo_asset_id, p, owner_id, ("photo",))
    _check_asset(db, body.cover_asset_id, p, owner_id, COVER_KINDS)
    data = body.model_dump(exclude={"type", "company_issued", "for_user_id"}, exclude_none=True)
    prof = Profile(user_id=owner_id, company_id=company_id, type=body.type, slug=_unique_slug(db, body.display_name),
                   **data)
    db.add(prof)
    db.flush()
    if body.type == "visiting":
        co = db.get(Company, company_id) if company_id else None
        db.add(VisitingCardDetails(profile_id=prof.id, business_name=co.name if co else None,
                                   website=co.website if co else None, industry=co.industry if co else None))
    else:
        db.add(ResumeDetails(profile_id=prof.id))
    ensure_qr(db, prof)
    audit(db, p.user, "profile.create", "profile", prof.id, type=body.type, company_issued=bool(company_id))
    db.commit()
    db.refresh(prof)
    return detail(db, prof, "company" if company_id and p.is_company_admin else "owner")


@router.get("/{profile_id}")
def get_profile(profile_id: uuid.UUID, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    prof, role = get_managed_profile(db, profile_id, p)
    return detail(db, prof, role)


@router.patch("/{profile_id}")
def update_profile(profile_id: uuid.UUID, body: ProfileCore, p: Principal = Depends(get_principal),
                   db: Session = Depends(get_db)):
    prof, role = get_managed_profile(db, profile_id, p)
    changes = body.model_dump(exclude_unset=True)
    _guard_fields(db, prof, role, set(changes))
    if "display_name" in changes and not changes["display_name"]:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Name is required")
    if "photo_asset_id" in changes:
        _check_asset(db, changes["photo_asset_id"], p, prof.user_id, ("photo",))
    if "cover_asset_id" in changes:
        _check_asset(db, changes["cover_asset_id"], p, prof.user_id, COVER_KINDS)
    if "theme" in changes and not changes["theme"]:
        changes["theme"] = "classic"
    for k, v in changes.items():
        setattr(prof, k, v)
    mark_edited(prof)
    audit(db, p.user, "profile.update", "profile", prof.id, fields=sorted(changes))
    db.commit()
    return detail(db, prof, role)


@router.delete("/{profile_id}", status_code=204)
def delete_profile(profile_id: uuid.UUID, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    prof, role = get_managed_profile(db, profile_id, p)
    if prof.company_id and role == "owner":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Company-issued profiles are managed by your company")
    if db.scalar(select(func.count()).select_from(OrderItem).where(OrderItem.profile_id == prof.id)):
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "Printed cards point to this profile. Disable or archive it instead of deleting.")
    audit(db, p.user, "profile.delete", "profile", prof.id)
    prof.published_version_id = None
    db.flush()
    db.delete(prof)
    db.commit()


@router.post("/{profile_id}/archive")
def archive_profile(profile_id: uuid.UUID, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    prof, role = get_managed_profile(db, profile_id, p)
    prof.status = ReviewStatus.ARCHIVED
    audit(db, p.user, "profile.archive", "profile", prof.id)
    db.commit()
    return detail(db, prof, role)


# ------------------------------------------------------------------ type details
@router.get("/{profile_id}/visiting-card")
def get_visiting(profile_id: uuid.UUID, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    prof, _ = get_managed_profile(db, profile_id, p)
    return build_content(db, prof)["visiting"]


@router.put("/{profile_id}/visiting-card")
def put_visiting(profile_id: uuid.UUID, body: VisitingIn, p: Principal = Depends(get_principal),
                 db: Session = Depends(get_db)):
    prof, role = get_managed_profile(db, profile_id, p)
    if prof.type != "visiting":
        raise HTTPException(status.HTTP_409_CONFLICT, "Not a visiting card profile")
    data = body.model_dump()
    current = build_content(db, prof)["visiting"] or {}
    changed = {k for k, v in data.items() if (str(v) if isinstance(v, uuid.UUID) else v) != current.get(k)}
    _guard_fields(db, prof, role, {"whatsapp" if k == "whatsapp" else "visiting" for k in changed})
    _check_asset(db, body.business_logo_asset_id, p, prof.user_id, ("logo",))
    data["hours"] = [h.model_dump() for h in body.hours]
    for k, v in data.items():
        setattr(prof.visiting, k, v)
    mark_edited(prof)
    db.commit()
    return build_content(db, prof)["visiting"]


@router.get("/{profile_id}/resume")
def get_resume(profile_id: uuid.UUID, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    prof, _ = get_managed_profile(db, profile_id, p)
    return build_content(db, prof)["resume"]


@router.put("/{profile_id}/resume")
def put_resume(profile_id: uuid.UUID, body: ResumeIn, p: Principal = Depends(get_principal),
               db: Session = Depends(get_db)):
    prof, role = get_managed_profile(db, profile_id, p)
    if prof.type != "resume":
        raise HTTPException(status.HTTP_409_CONFLICT, "Not a resume profile")
    _guard_fields(db, prof, role, {"resume"})
    _check_asset(db, body.resume_asset_id, p, prof.user_id, ("resume",))
    for k, v in body.model_dump().items():
        setattr(prof.resume, k, v)
    mark_edited(prof)
    db.commit()
    return build_content(db, prof)["resume"]


# ------------------------------------------------------------------ sections
def _section(name: str, prof: Profile):
    if name not in SECTION_MODELS:
        raise HTTPException(404, "Unknown section")
    if name in RESUME_ONLY and prof.type != "resume" or name in VISITING_ONLY and prof.type != "visiting":
        raise HTTPException(status.HTTP_409_CONFLICT, f"'{name}' is not available on {prof.type} profiles")
    return SECTION_MODELS[name]


def _row_out(name: str, r) -> dict:
    return {"id": str(r.id), "display_order": r.display_order,
            **{f: (str(getattr(r, f)) if isinstance(getattr(r, f), uuid.UUID) else getattr(r, f))
               for f in SECTION_FIELDS[name]}}


@router.get("/{profile_id}/sections/{name}")
def list_section(profile_id: uuid.UUID, name: str, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    prof, _ = get_managed_profile(db, profile_id, p)
    m = _section(name, prof)
    return [_row_out(name, r) for r in db.scalars(select(m).where(m.profile_id == prof.id)
                                                  .order_by(m.display_order, m.id))]


@router.post("/{profile_id}/sections/{name}", status_code=201)
def add_section(profile_id: uuid.UUID, name: str, body: dict, p: Principal = Depends(get_principal),
                db: Session = Depends(get_db)):
    prof, role = get_managed_profile(db, profile_id, p)
    m = _section(name, prof)
    _guard_fields(db, prof, role, {name})
    data = SECTION_SCHEMAS[name].model_validate(body).model_dump()
    if name == "gallery":
        _check_asset(db, data["asset_id"], p, prof.user_id, ("gallery", "photo"))
    count = db.scalar(select(func.count()).select_from(m).where(m.profile_id == prof.id))
    if count >= SECTION_LIMIT:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"At most {SECTION_LIMIT} {name} entries")
    row = m(profile_id=prof.id, display_order=count, **data)
    db.add(row)
    mark_edited(prof)
    db.commit()
    return _row_out(name, row)


@router.patch("/{profile_id}/sections/{name}/{item_id}")
def edit_section(profile_id: uuid.UUID, name: str, item_id: uuid.UUID, body: dict,
                 p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    prof, role = get_managed_profile(db, profile_id, p)
    m = _section(name, prof)
    _guard_fields(db, prof, role, {name})
    row = db.get(m, item_id)
    if not row or row.profile_id != prof.id:
        raise HTTPException(404, "Entry not found")
    schema = SECTION_SCHEMAS[name]
    merged = {**_row_out(name, row), **body}
    data = schema.model_validate({k: merged.get(k) for k in schema.model_fields}).model_dump()
    for k, v in data.items():
        setattr(row, k, v)
    mark_edited(prof)
    db.commit()
    return _row_out(name, row)


@router.delete("/{profile_id}/sections/{name}/{item_id}", status_code=204)
def delete_section(profile_id: uuid.UUID, name: str, item_id: uuid.UUID, p: Principal = Depends(get_principal),
                   db: Session = Depends(get_db)):
    prof, role = get_managed_profile(db, profile_id, p)
    m = _section(name, prof)
    _guard_fields(db, prof, role, {name})
    row = db.get(m, item_id)
    if not row or row.profile_id != prof.id:
        raise HTTPException(404, "Entry not found")
    db.delete(row)
    mark_edited(prof)
    db.commit()


@router.post("/{profile_id}/sections/{name}/reorder")
def reorder_section(profile_id: uuid.UUID, name: str, body: Reorder, p: Principal = Depends(get_principal),
                    db: Session = Depends(get_db)):
    prof, role = get_managed_profile(db, profile_id, p)
    m = _section(name, prof)
    _guard_fields(db, prof, role, {name})
    rows = {r.id: r for r in db.scalars(select(m).where(m.profile_id == prof.id))}
    if set(body.ids) != set(rows):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "ids must list every entry exactly once")
    for i, rid in enumerate(body.ids):
        rows[rid].display_order = i
    mark_edited(prof)
    db.commit()
    return [_row_out(name, rows[i]) for i in body.ids]


# ------------------------------------------------------------------ privacy & visibility
@router.patch("/{profile_id}/visibility")
def set_visibility(profile_id: uuid.UUID, body: VisibilityIn, p: Principal = Depends(get_principal),
                   db: Session = Depends(get_db)):
    prof, role = get_managed_profile(db, profile_id, p)
    if prof.company_id and role == "owner" and "visibility" not in (editable_fields(db, prof, role) or set()):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Your company manages this profile's visibility")
    prof.visibility = body.visibility  # takes effect immediately, no review needed
    audit(db, p.user, "profile.visibility", "profile", prof.id, visibility=body.visibility)
    db.commit()
    return summary(db, prof)


@router.patch("/{profile_id}/privacy")
def set_privacy(profile_id: uuid.UUID, body: PrivacyIn, p: Principal = Depends(get_principal),
                db: Session = Depends(get_db)):
    prof, _ = get_managed_profile(db, profile_id, p)
    bad = set(body.rules) - set(PRIVACY_FIELDS)
    if bad:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"Unknown privacy fields: {', '.join(sorted(bad))}")
    existing = {r.field: r for r in prof.privacy_rules}
    for field, rule in body.rules.items():
        if rule == FieldRule.PUBLIC and field in existing:
            prof.privacy_rules.remove(existing[field])
        elif field in existing:
            existing[field].rule = rule
        elif rule != FieldRule.PUBLIC:
            prof.privacy_rules.append(ProfilePrivacy(profile_id=prof.id, field=field, rule=rule))
    audit(db, p.user, "profile.privacy", "profile", prof.id, rules=body.rules)
    db.flush()
    db.expire(prof, ["privacy_rules"])
    revoked = cards.revoke_stale_approvals(db, prof, p.user) if prof.published_version_id else []
    db.commit()
    db.refresh(prof)
    return {"privacy": prof.rules(), "designs_needing_review": [str(d.id) for d in revoked]}


# ------------------------------------------------------------------ review workflow
def validation_errors(content: dict) -> list[str]:
    errors = []
    if not content.get("display_name"):
        errors.append("Name is required")
    if content["type"] == "visiting" and not content.get("title"):
        errors.append("Designation is required")
    if contact_methods(content) == 0:
        errors.append("Add at least one contact method (email, phone or WhatsApp)")
    return errors


@router.post("/{profile_id}/submit")
def submit(profile_id: uuid.UUID, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    prof, role = get_managed_profile(db, profile_id, p)
    owner = db.get(User, prof.user_id)
    if not (p.user.email_verified_at or owner.email_verified_at):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Please verify your email address first")
    if prof.status in (ReviewStatus.SUBMITTED, ReviewStatus.IN_REVIEW):
        raise HTTPException(status.HTTP_409_CONFLICT, "Already awaiting review")
    if prof.status == ReviewStatus.SUSPENDED:
        raise HTTPException(status.HTTP_409_CONFLICT, "This profile is suspended by Sofzenix")
    content = build_content(db, prof)
    errors = validation_errors(content)
    if errors:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "; ".join(errors))
    last = db.scalar(select(func.max(ProfileVersion.version_number)).where(ProfileVersion.profile_id == prof.id)) or 0
    db.add(ProfileVersion(profile_id=prof.id, version_number=last + 1, content=content, created_by_id=p.id))
    prof.status = ReviewStatus.SUBMITTED
    audit(db, p.user, "profile.submit", "profile", prof.id, version=last + 1)
    notify_admins(db, "Profile submitted for review", f"{prof.display_name} ({prof.type}) v{last + 1}",
                  f"/admin/reviews/profiles/{prof.id}")
    db.commit()
    return detail(db, prof, role)


@router.get("/{profile_id}/versions")
def versions(profile_id: uuid.UUID, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    prof, _ = get_managed_profile(db, profile_id, p)
    rows = db.scalars(select(ProfileVersion).where(ProfileVersion.profile_id == prof.id)
                      .order_by(ProfileVersion.version_number.desc())).all()
    return [{"id": str(v.id), "version_number": v.version_number, "created_at": v.created_at,
             "published": v.id == prof.published_version_id} for v in rows]


@router.get("/{profile_id}/preview")
def preview(profile_id: uuid.UUID, as_: Literal["public", "authorized", "manager"] = Query("public", alias="as"),
            p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    """What a visitor at the given level would see for the *current draft*."""
    prof, _ = get_managed_profile(db, profile_id, p)
    return filter_content(build_content(db, prof), prof.rules(), as_)


# ------------------------------------------------------------------ analytics
def analytics_for(db: Session, profile_ids: list, days: int) -> dict:
    since = datetime.now(UTC) - timedelta(days=days)
    empty = {"days": days, "views": 0, "unique_visitors": 0, "qr_scans": 0, "contact_clicks": 0,
             "vcard_downloads": 0, "resume_downloads": 0, "by_source": {}, "daily": []}
    if not profile_ids:
        return empty
    events = db.scalars(select(ProfileEvent).where(ProfileEvent.profile_id.in_(profile_ids),
                                                   ProfileEvent.occurred_at >= since)).all()
    scans = db.scalars(select(QRScanLog).join(QRCode).where(QRCode.profile_id.in_(profile_ids),
                                                            QRScanLog.scanned_at >= since)).all()
    daily: dict[str, dict] = {}
    by_source: dict[str, int] = {}
    for e in events:
        if e.event_type == "view":
            by_source[e.source or "link"] = by_source.get(e.source or "link", 0) + 1
            d = daily.setdefault(e.occurred_at.date().isoformat(), {"date": e.occurred_at.date().isoformat(),
                                                                    "views": 0, "scans": 0})
            d["views"] += 1
    for s in scans:
        d = daily.setdefault(s.scanned_at.date().isoformat(), {"date": s.scanned_at.date().isoformat(), "views": 0,
                                                               "scans": 0})
        d["scans"] += 1
    count = lambda t: sum(1 for e in events if e.event_type == t)  # noqa: E731
    return {**empty, "views": count("view"),
            "unique_visitors": len({e.session_hash for e in events if e.event_type == "view" and e.session_hash}),
            "qr_scans": len(scans), "contact_clicks": count("contact_click"),
            "vcard_downloads": count("vcard_download"), "resume_downloads": count("resume_download"),
            "by_source": by_source, "daily": sorted(daily.values(), key=lambda r: r["date"])}


@router.get("/{profile_id}/analytics")
def profile_analytics(profile_id: uuid.UUID, days: int = Query(30, ge=1, le=365), p: Principal = Depends(get_principal),
                      db: Session = Depends(get_db)):
    prof, _ = get_managed_profile(db, profile_id, p)
    return analytics_for(db, [prof.id], days)


def designs_for(db: Session, profile_id) -> list[CardDesign]:
    return db.scalars(select(CardDesign).where(CardDesign.profile_id == profile_id)).all()


# ------------------------------------------------------------------ resume files (FR-03)
@router.get("/{profile_id}/resume/pdf")
def resume_pdf_preview(profile_id: uuid.UUID, source: Literal["draft", "published"] = "draft",
                       audience: Literal["owner", "public"] = "owner",
                       p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    """Structured resume PDF for the profile manager. audience=public applies the visitor privacy filter, so the
    owner can check exactly what visitors will download."""
    prof, _ = get_managed_profile(db, profile_id, p)
    if prof.type != "resume":
        raise HTTPException(status.HTTP_409_CONFLICT, "Not a resume profile")
    if source == "published":
        if not prof.published_version_id:
            raise HTTPException(status.HTTP_409_CONFLICT, "No approved version yet")
        content = db.get(ProfileVersion, prof.published_version_id).content
    else:
        content = build_content(db, prof)
    if audience == "public":
        content = filter_content(content, prof.rules(), "public")
    return Response(documents.resume_pdf(content), media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{prof.slug}-{source}-resume.pdf"',
                             "Cache-Control": "no-store"})


@router.post("/{profile_id}/resume/upload")
async def resume_upload(profile_id: uuid.UUID, file: UploadFile = File(...), p: Principal = Depends(get_principal),
                        db: Session = Depends(get_db)):
    """Upload and attach the owner's own resume PDF (validated, scanned, size-limited). Goes public only after
    approval and only if the 'attachments' privacy rule allows it."""
    prof, role = get_managed_profile(db, profile_id, p)
    if prof.type != "resume":
        raise HTTPException(status.HTTP_409_CONFLICT, "Not a resume profile")
    _guard_fields(db, prof, role, {"resume"})
    limit = get_settings().max_upload_mb * 1024 * 1024
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, f"Max {get_settings().max_upload_mb} MB")
    try:
        verdict = storage.scan(data)
        if verdict == "infected":
            audit(db, p.user, "media.infected", "profile", prof.id, kind="resume")
            db.commit()
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "File rejected by malware scan")
        storage.validate_pdf(data)
    except storage.ScannerUnavailable as e:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(e)) from e
    except storage.InvalidUpload as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(e)) from e
    key = storage.save_bytes(storage.new_key("media/resume", "pdf"), data, "application/pdf")
    a = MediaAsset(owner_id=prof.user_id, kind="resume", storage_key=key, mime="application/pdf", bytes=len(data),
                   original_name=(file.filename or "resume.pdf")[:255], scan_status=verdict)
    db.add(a)
    db.flush()
    prof.resume.resume_asset_id = a.id
    mark_edited(prof)
    audit(db, p.user, "profile.resume_upload", "profile", prof.id, asset=str(a.id))
    db.commit()
    return build_content(db, prof)["resume"]
