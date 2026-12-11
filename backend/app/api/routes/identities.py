"""Staff-managed digital identities (revised client scope).

Sofzenix administrators create, edit, publish, unpublish, deactivate and delete digital visiting cards and employee
digital resumes, and download their QR codes and PVC card files. Visitors only see published profiles through the
public page or the QR resolver; they never log in.

The flat payload maps onto the existing profile tables so every other part of the platform (public page, privacy
filter, vCard, resume PDF, card layouts) keeps working unchanged:

- core `profiles`: full name, designation, mobile, email, about the person, additional information, photo;
- `visiting_card_details` (for both types): company name, about the company, WhatsApp, website, office address,
  maps link, company logo;
- `resume_details` (resumes): professional summary and current company;
- section tables: services and products, social links, education, experience, skills, projects, certifications,
  achievements.

Publishing freezes the current content as an immutable `ProfileVersion` and points the profile at it. The QR code
token never changes, so a printed or shared QR keeps opening the latest published version.

Final client scope (SRS v3): each client is a visiting-card profile created from the client's own visiting card.
The administrator uploads the card's front/back PNGs (`/card-images`, stored byte-for-byte), runs OCR (`/extract`,
services/ocr.py), reviews the suggested details and saves them; the original images, OCR text and any QR code found
on the card are kept on `visiting_card_details`.
"""
import uuid
from datetime import UTC, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import Response
from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.routes.assets import asset_out
from app.api.routes.profiles import (
    AchievementIn,
    CertificationIn,
    EducationIn,
    ExperienceIn,
    ProjectIn,
    SkillIn,
    _check_asset,
    _unique_slug,
    ensure_qr,
)
from app.core.config import get_settings
from app.core.deps import Principal, require_admin
from app.db.session import get_db
from app.models import (
    Achievement,
    BusinessService,
    CardTemplate,
    Certification,
    Education,
    MediaAsset,
    OrderItem,
    Profile,
    ProfileReview,
    ProfileVersion,
    Project,
    QRCode,
    QRScanLog,
    QRStatus,
    ResumeDetails,
    ReviewStatus,
    Skill,
    SocialLink,
    Visibility,
    VisitingCardDetails,
    WorkExperience,
)
from app.schemas import Phone, Url
from app.services import cards, ocr, storage, template_specs
from app.services import pdf as pdfsvc
from app.services import qr as qrsvc
from app.services.audit import audit
from app.services.profile_content import SECTION_FIELDS, build_content, filter_content

router = APIRouter(prefix="/admin/identities", tags=["admin-identities"])

# Original ZOZO Black & Gold card: gold modules on the matte black card colour (contrast 8.7:1), quiet zone black.
QR_GOLD, QR_BLACK = "#c9a961", "#0b0b0c"
RESUME_SECTIONS = {"education": (Education, EducationIn), "experience": (WorkExperience, ExperienceIn),
                   "skills": (Skill, SkillIn), "projects": (Project, ProjectIn),
                   "certifications": (Certification, CertificationIn), "achievements": (Achievement, AchievementIn)}
LIVE_KEYS = ("display_name", "title", "email", "phone", "location", "about", "additional_info", "photo_asset_id",
             "visiting", "resume", "sections", "theme", "cover_asset_id")


# ------------------------------------------------------------------ schemas
class ItemIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(None, max_length=2000)


class SocialLinkIn(BaseModel):
    platform: Literal["linkedin", "github", "twitter", "instagram", "facebook", "youtube", "portfolio", "behance",
                      "dribbble", "other"]
    url: Url

    @field_validator("url")
    @classmethod
    def _required(cls, v):
        if not v:
            raise ValueError("URL is required")
        return v


def _blank_to_none(v):
    return v.strip() or None if isinstance(v, str) else v


class IdentityIn(BaseModel):
    """Everything an administrator can enter. Optional fields left empty are stored as empty and hidden publicly."""

    full_name: str = Field(min_length=2, max_length=200)
    designation: str | None = Field(None, max_length=200)
    company_name: str | None = Field(None, max_length=200)
    mobile: Phone = None
    whatsapp: Phone = None
    email: EmailStr | None = None
    website: Url = None
    office_address: str | None = Field(None, max_length=1000)
    maps_url: Url = None
    about_person: str | None = Field(None, max_length=3000)
    about_company: str | None = Field(None, max_length=3000)
    services: list[ItemIn] = Field(default_factory=list, max_length=30)
    products: list[ItemIn] = Field(default_factory=list, max_length=30)
    social_links: list[SocialLinkIn] = Field(default_factory=list, max_length=12)
    additional_info: str | None = Field(None, max_length=3000)
    photo_asset_id: uuid.UUID | None = None
    logo_asset_id: uuid.UUID | None = None
    # client's own visiting card (original PNGs) and what OCR read from it
    card_front_asset_id: uuid.UUID | None = None
    card_back_asset_id: uuid.UUID | None = None
    ocr_text: str | None = Field(None, max_length=20000)
    card_qr_text: str | None = Field(None, max_length=4000)
    # employee digital resume
    professional_summary: str | None = Field(None, max_length=4000)
    education: list[EducationIn] = Field(default_factory=list, max_length=20)
    experience: list[ExperienceIn] = Field(default_factory=list, max_length=30)
    skills: list[SkillIn] = Field(default_factory=list, max_length=50)
    projects: list[ProjectIn] = Field(default_factory=list, max_length=30)
    certifications: list[CertificationIn] = Field(default_factory=list, max_length=30)
    achievements: list[AchievementIn] = Field(default_factory=list, max_length=30)

    _strip = field_validator("full_name", "designation", "company_name", "office_address", "about_person",
                             "about_company", "additional_info", "professional_summary", "email",
                             "ocr_text", "card_qr_text", mode="before")(_blank_to_none)


class IdentityCreate(IdentityIn):
    type: Literal["visiting", "resume"]


# ------------------------------------------------------------------ helpers
def _load(db: Session, identity_id: uuid.UUID) -> Profile:
    prof = db.get(Profile, identity_id)
    if not prof:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Profile not found")
    return prof


def _rows(db: Session, model, prof: Profile) -> list:
    return list(db.scalars(select(model).where(model.profile_id == prof.id).order_by(model.display_order, model.id)))


def _row_dict(name: str, r) -> dict:
    return {f: getattr(r, f) for f in SECTION_FIELDS[name]}


def _check_png(db: Session, asset_id, p: Principal, prof_owner, kind: str) -> None:
    if not asset_id:
        return
    _check_asset(db, asset_id, p, prof_owner, (kind,))
    a = db.get(MediaAsset, asset_id)
    if get_settings().png_only_images and a.mime != "image/png":
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            f"The {'photo' if kind == 'photo' else 'company logo'} must be a PNG image")


CARD_KINDS = {"front": "card_front", "back": "card_back"}


def _check_card(db: Session, asset_id, kind: str) -> None:
    if not asset_id:
        return
    a = db.get(MediaAsset, asset_id)
    if not a or a.kind != kind or a.mime != "image/png":
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            f"The visiting card {kind.split('_')[1]} image must be an uploaded PNG card image")


def _signed(db: Session, asset_id) -> str | None:
    a = db.get(MediaAsset, uuid.UUID(str(asset_id))) if asset_id else None
    return storage.signed_url(a.id, a.storage_key, a.mime) if a else None


def _qr(db: Session, prof: Profile) -> QRCode | None:
    return db.scalar(select(QRCode).where(QRCode.profile_id == prof.id).order_by(QRCode.created_at))


def _scans(db: Session, profile_ids: list) -> dict:
    if not profile_ids:
        return {}
    rows = db.execute(select(QRCode.profile_id, func.count(QRScanLog.id)).join(QRScanLog, QRScanLog.qr_id == QRCode.id)
                      .where(QRCode.profile_id.in_(profile_ids)).group_by(QRCode.profile_id))
    return {pid: n for pid, n in rows.all()}  # noqa: C416 - Row tuples


def _state(prof: Profile) -> str:
    if prof.visibility == Visibility.DISABLED:
        return "inactive"
    return "published" if prof.published_version_id else "draft"


def _qr_out(db: Session, prof: Profile) -> dict | None:
    q = _qr(db, prof)
    if not q:
        return None
    url = qrsvc.url_for(q)
    return {"id": str(q.id), "token": q.token, "url": url, "status": q.status, "created_at": q.created_at,
            "png_path": f"/admin/identities/{prof.id}/qr.png", "warning": qrsvc.url_problem(url)}


def summary(db: Session, prof: Profile, scans: int | None = None) -> dict:
    v, r = prof.visiting, prof.resume
    return {
        "id": str(prof.id), "type": prof.type, "slug": prof.slug, "full_name": prof.display_name,
        "designation": prof.title, "company_name": (v.business_name if v else None) or (r.current_company if r else None),
        "email": prof.email, "mobile": prof.phone, "state": _state(prof), "published": bool(prof.published_version_id),
        "active": prof.visibility != Visibility.DISABLED, "public_url": qrsvc.profile_page_url(prof.slug),
        "photo_url": _signed(db, prof.photo_asset_id), "created_at": prof.created_at, "updated_at": prof.updated_at,
        "published_at": prof.published_at, "qr": _qr_out(db, prof),
        "scans": scans if scans is not None else _scans(db, [prof.id]).get(prof.id, 0),
    }


def detail(db: Session, prof: Profile) -> dict:
    v, r = prof.visiting, prof.resume
    services = _rows(db, BusinessService, prof)
    out = summary(db, prof)
    out.update({
        "whatsapp": (v.whatsapp if v else None) or (r.whatsapp if r else None),
        "website": v.website if v else None, "office_address": v.address if v else None,
        "maps_url": v.maps_url if v else None, "about_person": prof.about,
        "about_company": v.business_description if v else None,
        "services": [{"name": s.name, "description": s.description} for s in services if s.kind != "product"],
        "products": [{"name": s.name, "description": s.description} for s in services if s.kind == "product"],
        "social_links": [{"platform": s.platform, "url": s.url} for s in _rows(db, SocialLink, prof)],
        "additional_info": prof.additional_info,
        "photo_asset_id": str(prof.photo_asset_id) if prof.photo_asset_id else None,
        "logo_asset_id": str(v.business_logo_asset_id) if v and v.business_logo_asset_id else None,
        "logo_url": _signed(db, v.business_logo_asset_id) if v else None,
        "card_front_asset_id": str(v.card_front_asset_id) if v and v.card_front_asset_id else None,
        "card_back_asset_id": str(v.card_back_asset_id) if v and v.card_back_asset_id else None,
        "card_front_url": _signed(db, v.card_front_asset_id) if v else None,
        "card_back_url": _signed(db, v.card_back_asset_id) if v else None,
        "ocr_text": v.ocr_text if v else None, "ocr_engine": v.ocr_engine if v else None,
        "ocr_at": v.ocr_at if v else None, "card_qr_text": v.card_qr_text if v else None,
        "professional_summary": r.summary if r else None,
        **{name: [_row_dict(name, x) for x in _rows(db, model, prof)] for name, (model, _) in RESUME_SECTIONS.items()},
    })
    pv = db.get(ProfileVersion, prof.published_version_id) if prof.published_version_id else None
    content = build_content(db, prof)
    out["has_unpublished_changes"] = not pv or any(pv.content.get(k) != content.get(k) for k in LIVE_KEYS)
    out["version"] = db.scalar(select(func.max(ProfileVersion.version_number))
                               .where(ProfileVersion.profile_id == prof.id)) or 0
    return out


def _replace_rows(db: Session, model, prof: Profile, rows: list[dict]) -> None:
    for old in _rows(db, model, prof):
        db.delete(old)
    db.flush()
    for i, data in enumerate(rows):
        db.add(model(profile_id=prof.id, display_order=i, **data))


def _apply(db: Session, prof: Profile, body: IdentityIn, p: Principal) -> None:
    if prof.type != "resume":
        extra = [n for n in (*RESUME_SECTIONS, "professional_summary") if getattr(body, n)]
        if extra:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                                f"Resume details are only available on employee resumes: {', '.join(extra)}")
    _check_png(db, body.photo_asset_id, p, prof.user_id, "photo")
    _check_png(db, body.logo_asset_id, p, prof.user_id, "logo")
    prof.display_name, prof.title, prof.phone, prof.email = body.full_name, body.designation, body.mobile, body.email
    prof.about, prof.additional_info, prof.photo_asset_id = body.about_person, body.additional_info, body.photo_asset_id
    if not prof.visiting:
        prof.visiting = VisitingCardDetails()
    v = prof.visiting
    v.business_name, v.business_description, v.business_logo_asset_id = (body.company_name, body.about_company,
                                                                          body.logo_asset_id)
    v.whatsapp, v.website, v.address, v.maps_url = body.whatsapp, body.website, body.office_address, body.maps_url
    _check_card(db, body.card_front_asset_id, "card_front")
    _check_card(db, body.card_back_asset_id, "card_back")
    v.card_front_asset_id, v.card_back_asset_id = body.card_front_asset_id, body.card_back_asset_id
    if body.ocr_text != v.ocr_text:
        v.ocr_text = body.ocr_text
        v.ocr_engine, v.ocr_at = (ocr.ENGINE_NAME, datetime.now(UTC)) if body.ocr_text else (None, None)
    v.card_qr_text = body.card_qr_text
    if prof.type == "resume":
        if not prof.resume:
            prof.resume = ResumeDetails()
        prof.resume.summary, prof.resume.current_company = body.professional_summary, body.company_name
        for name, (model, _) in RESUME_SECTIONS.items():
            _replace_rows(db, model, prof, [x.model_dump() for x in getattr(body, name)])
    _replace_rows(db, BusinessService, prof,
                  [{"kind": "service", **x.model_dump()} for x in body.services] +
                  [{"kind": "product", **x.model_dump()} for x in body.products])
    _replace_rows(db, SocialLink, prof, [x.model_dump() for x in body.social_links])
    if prof.status in (ReviewStatus.APPROVED, ReviewStatus.SUBMITTED, ReviewStatus.IN_REVIEW):
        prof.status = ReviewStatus.DRAFT  # working copy differs from the live version until published again
    prof.updated_at = datetime.now(UTC)


def _template_spec(db: Session, prof: Profile) -> dict:
    code = "original_resume" if prof.type == "resume" else "original"
    t = db.scalar(select(CardTemplate).where(CardTemplate.code == code))
    if not t or not t.current_version:
        raise HTTPException(status.HTTP_409_CONFLICT, "The Original ZOZO card template is not installed")
    return t.current_version.spec


def qr_png(url: str, style: Literal["gold_on_black", "standard"] = "gold_on_black", scale: int = 16) -> bytes:
    import io
    out = io.BytesIO()
    dark, light = (QR_GOLD, QR_BLACK) if style == "gold_on_black" else (qrsvc.QR_DARK, "#ffffff")
    qrsvc.make(url).save(out, kind="png", scale=scale, border=qrsvc.QUIET_ZONE_MODULES, dark=dark, light=light,
                         dpi=300)
    return out.getvalue()


def decode_png(data: bytes) -> list[str]:
    import io

    import zxingcpp
    from PIL import Image
    return [r.text for r in zxingcpp.read_barcodes(Image.open(io.BytesIO(data)).convert("L"))]


# ------------------------------------------------------------------ endpoints
@router.post("/card-images", status_code=201)
async def upload_card_image(side: Literal["front", "back"] = Form(...), file: UploadFile = File(...),
                            p: Principal = Depends(require_admin), db: Session = Depends(get_db)):
    """A client's visiting card (front or back) as PNG. The real format is checked and the file is stored exactly as
    uploaded (no re-encoding, no resizing, transparency and colours preserved)."""
    limit = get_settings().max_upload_mb * 1024 * 1024
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, f"Max {get_settings().max_upload_mb} MB")
    if not data:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Empty file")
    kind = CARD_KINDS[side]
    try:
        verdict = storage.scan(data)
        if verdict == "infected":
            audit(db, p.user, "media.infected", "media", None, kind=kind)
            db.commit()
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "File rejected by malware scan")
        width, height = storage.validate_png_original(data)
    except storage.ScannerUnavailable as e:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(e)) from e
    except storage.InvalidUpload as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(e)) from e
    key = storage.save_bytes(storage.new_key(f"media/{kind}", "png"), data, "image/png")
    a = MediaAsset(owner_id=p.id, kind=kind, storage_key=key, mime="image/png", bytes=len(data), width=width,
                   height=height, scan_status=verdict, original_name=(file.filename or "")[:255] or None)
    db.add(a)
    audit(db, p.user, "identity.card_image", "media", None, side=side)
    db.commit()
    return asset_out(a)


class ExtractIn(BaseModel):
    front_asset_id: uuid.UUID
    back_asset_id: uuid.UUID | None = None


@router.post("/extract")
def extract(body: ExtractIn, p: Principal = Depends(require_admin), db: Session = Depends(get_db)):
    """Read the uploaded card with OCR and suggest details for review. Nothing is saved here. If OCR cannot run, the
    answer says so (ok=false) and the administrator enters the details manually."""
    _check_card(db, body.front_asset_id, "card_front")
    _check_card(db, body.back_asset_id, "card_back")
    front = storage.read_bytes(db.get(MediaAsset, body.front_asset_id).storage_key)
    back = storage.read_bytes(db.get(MediaAsset, body.back_asset_id).storage_key) if body.back_asset_id else None
    try:
        out = ocr.extract(front, back)
    except ocr.OCRUnavailable as e:
        return {"ok": False, "error": str(e), "engine": None, "text": "", "fields": {}, "other": [], "qr_codes": []}
    except Exception:  # noqa: BLE001 - a damaged image or engine failure must not block manual entry
        import logging
        logging.getLogger(__name__).exception("OCR failed")
        return {"ok": False, "error": "The card could not be read automatically", "engine": ocr.ENGINE_NAME,
                "text": "", "fields": {}, "other": [], "qr_codes": []}
    found = any(out["fields"].values()) or out["other"]
    return {"ok": True, "found_text": bool(found), **out}


@router.get("/stats")
def stats(p: Principal = Depends(require_admin), db: Session = Depends(get_db)):
    profiles = db.scalars(select(Profile)).all()
    counts = {t: {"total": 0, "published": 0, "draft": 0, "inactive": 0} for t in ("visiting", "resume")}
    for x in profiles:
        if x.type in counts:
            counts[x.type]["total"] += 1
            counts[x.type][_state(x)] += 1
    since = datetime.now(UTC) - timedelta(days=30)
    scans_30d = db.scalar(select(func.count(QRScanLog.id)).where(QRScanLog.scanned_at >= since)) or 0
    recent = sorted(profiles, key=lambda x: x.updated_at or x.created_at, reverse=True)[:6]
    return {"visiting": counts["visiting"], "resume": counts["resume"], "scans_30d": scans_30d,
            "qr_codes": db.scalar(select(func.count(QRCode.id)).where(QRCode.status == QRStatus.ACTIVE)) or 0,
            "recent": [summary(db, x) for x in recent],
            "public_web_url": get_settings().public_web_url,
            "qr_warning": qrsvc.url_problem(qrsvc.resolver_url("x"))}


@router.get("")
def list_identities(type_: Literal["visiting", "resume"] | None = Query(None, alias="type"),
                    q: str | None = Query(None, max_length=100),
                    state: Literal["published", "draft", "inactive"] | None = None,
                    limit: int = Query(100, ge=1, le=500), offset: int = Query(0, ge=0),
                    p: Principal = Depends(require_admin), db: Session = Depends(get_db)):
    stmt = select(Profile).outerjoin(VisitingCardDetails, VisitingCardDetails.profile_id == Profile.id)
    if type_:
        stmt = stmt.where(Profile.type == type_)
    if state == "inactive":
        stmt = stmt.where(Profile.visibility == Visibility.DISABLED)
    elif state:
        stmt = stmt.where(Profile.visibility != Visibility.DISABLED)
        stmt = stmt.where(Profile.published_version_id.is_not(None) if state == "published"
                          else Profile.published_version_id.is_(None))
    if q and q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Profile.display_name.ilike(like), Profile.title.ilike(like), Profile.email.ilike(like),
                              Profile.phone.ilike(like), Profile.slug.ilike(like),
                              VisitingCardDetails.business_name.ilike(like)))
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    items = db.scalars(stmt.order_by(Profile.updated_at.desc(), Profile.id).limit(limit).offset(offset)).all()
    scans = _scans(db, [x.id for x in items])
    return {"total": total, "items": [summary(db, x, scans.get(x.id, 0)) for x in items]}


@router.post("", status_code=201)
def create_identity(body: IdentityCreate, p: Principal = Depends(require_admin), db: Session = Depends(get_db)):
    prof = Profile(user_id=p.id, type=body.type, slug=_unique_slug(db, body.full_name), display_name=body.full_name,
                   theme="signature", visibility=Visibility.PUBLIC, status=ReviewStatus.DRAFT)
    db.add(prof)
    db.flush()
    _apply(db, prof, body, p)
    ensure_qr(db, prof)  # the QR identity exists from the start and never changes
    audit(db, p.user, "identity.create", "profile", prof.id, type=body.type)
    db.commit()
    db.refresh(prof)
    return detail(db, prof)


@router.get("/{identity_id}")
def get_identity(identity_id: uuid.UUID, p: Principal = Depends(require_admin), db: Session = Depends(get_db)):
    return detail(db, _load(db, identity_id))


@router.put("/{identity_id}")
def update_identity(identity_id: uuid.UUID, body: IdentityIn, p: Principal = Depends(require_admin),
                    db: Session = Depends(get_db)):
    prof = _load(db, identity_id)
    _apply(db, prof, body, p)
    audit(db, p.user, "identity.update", "profile", prof.id)
    db.commit()
    db.refresh(prof)
    return detail(db, prof)


@router.get("/{identity_id}/preview")
def preview(identity_id: uuid.UUID, p: Principal = Depends(require_admin), db: Session = Depends(get_db)):
    """The current (possibly unpublished) details exactly as a visitor would see them once published. Same shape as
    GET /public/profiles/{slug}."""
    prof = _load(db, identity_id)
    content = filter_content(build_content(db, prof), prof.rules(), "public")
    v = content.get("visiting") or {}
    return {"result": "ok", "slug": prof.slug, "type": prof.type, "visibility": prof.visibility, "noindex": True,
            "content": content, "photo_url": _signed(db, prof.photo_asset_id),
            "cover_url": _signed(db, prof.cover_asset_id), "logo_url": _signed(db, v.get("business_logo_asset_id")),
            "gallery": [], "has_resume_file": False, "page_url": qrsvc.profile_page_url(prof.slug),
            "published_at": prof.published_at, "preview": True}


@router.post("/{identity_id}/publish")
def publish(identity_id: uuid.UUID, p: Principal = Depends(require_admin), db: Session = Depends(get_db)):
    """Freeze the current details as a new immutable version and make it the public one."""
    prof = _load(db, identity_id)
    if prof.visibility == Visibility.DISABLED:
        raise HTTPException(status.HTTP_409_CONFLICT, "Reactivate the profile before publishing it")
    if get_settings().is_production and (problem := qrsvc.url_problem(qrsvc.resolver_url("x"))):
        raise HTTPException(status.HTTP_409_CONFLICT, f"PUBLIC_WEB_URL is not a permanent domain: {problem}")
    last = db.scalar(select(func.max(ProfileVersion.version_number)).where(ProfileVersion.profile_id == prof.id)) or 0
    v = ProfileVersion(profile_id=prof.id, version_number=last + 1, content=build_content(db, prof), created_by_id=p.id)
    db.add(v)
    db.flush()
    db.add(ProfileReview(profile_id=prof.id, version_id=v.id, reviewer_id=p.id, decision="approved",
                         remarks="Published by Sofzenix staff"))
    prof.published_version_id, prof.published_at, prof.status = v.id, datetime.now(UTC), ReviewStatus.APPROVED
    q = ensure_qr(db, prof)
    if q.status == QRStatus.DISABLED:
        q.status = QRStatus.ACTIVE
    audit(db, p.user, "identity.publish", "profile", prof.id, version=v.version_number)
    db.commit()
    db.refresh(prof)
    return detail(db, prof)


@router.post("/{identity_id}/unpublish")
def unpublish(identity_id: uuid.UUID, p: Principal = Depends(require_admin), db: Session = Depends(get_db)):
    """Take the public page offline. Details and the QR identity are kept; publishing again restores both."""
    prof = _load(db, identity_id)
    prof.published_version_id, prof.status = None, ReviewStatus.DRAFT
    audit(db, p.user, "identity.unpublish", "profile", prof.id)
    db.commit()
    db.refresh(prof)
    return detail(db, prof)


@router.post("/{identity_id}/deactivate")
def deactivate(identity_id: uuid.UUID, p: Principal = Depends(require_admin), db: Session = Depends(get_db)):
    """Switch the profile off: its page and QR code show "not available" until it is reactivated."""
    prof = _load(db, identity_id)
    prof.visibility = Visibility.DISABLED
    audit(db, p.user, "identity.deactivate", "profile", prof.id)
    db.commit()
    db.refresh(prof)
    return detail(db, prof)


@router.post("/{identity_id}/activate")
def activate(identity_id: uuid.UUID, p: Principal = Depends(require_admin), db: Session = Depends(get_db)):
    prof = _load(db, identity_id)
    prof.visibility = Visibility.PUBLIC
    audit(db, p.user, "identity.activate", "profile", prof.id)
    db.commit()
    db.refresh(prof)
    return detail(db, prof)


@router.delete("/{identity_id}", status_code=204)
def delete_identity(identity_id: uuid.UUID, p: Principal = Depends(require_admin), db: Session = Depends(get_db)):
    """Permanent. Its QR code stops resolving. Profiles that printed cards point to must be deactivated instead."""
    prof = _load(db, identity_id)
    if db.scalar(select(func.count()).select_from(OrderItem).where(OrderItem.profile_id == prof.id)):
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "Printed cards point to this profile. Deactivate it instead of deleting it.")
    audit(db, p.user, "identity.delete", "profile", prof.id, name=prof.display_name, type=prof.type)
    v = prof.visiting
    card_assets = [db.get(MediaAsset, a) for a in ((v.card_front_asset_id, v.card_back_asset_id) if v else ()) if a]
    prof.published_version_id = None
    db.flush()
    db.delete(prof)
    keys = []
    for a in card_assets:  # the client's card images belong to this record only
        if a:
            keys.append(a.storage_key)
            db.delete(a)
    db.commit()
    for k in keys:
        storage.delete(k)


@router.get("/{identity_id}/qr.png")
def qr_download(identity_id: uuid.UUID, style: Literal["gold_on_black", "standard"] = "gold_on_black",
                p: Principal = Depends(require_admin), db: Session = Depends(get_db)):
    """Downloadable QR code. It encodes only {PUBLIC_WEB_URL}/q/{token}; the token never changes."""
    prof = _load(db, identity_id)
    q = ensure_qr(db, prof)
    db.commit()
    data = qr_png(qrsvc.url_for(q), style)
    return Response(data, media_type="image/png", headers={
        "Content-Disposition": f'attachment; filename="{prof.slug}-qr{"" if style == "gold_on_black" else "-standard"}.png"'})


@router.get("/{identity_id}/qr-check")
def qr_check(identity_id: uuid.UUID, p: Principal = Depends(require_admin), db: Session = Depends(get_db)):
    """Independently decode the downloadable gold-on-black QR PNG (zxing-cpp) and compare it with the resolver URL."""
    prof = _load(db, identity_id)
    q = ensure_qr(db, prof)
    db.commit()
    expected = qrsvc.url_for(q)
    try:
        decoded = decode_png(qr_png(expected))
    except ImportError:  # pragma: no cover - zxing-cpp is a runtime dependency
        return {"status": "unavailable", "expected": expected, "decoded": []}
    return {"status": "pass" if decoded == [expected] else "fail", "expected": expected, "decoded": decoded,
            "warning": qrsvc.url_problem(expected)}


@router.get("/{identity_id}/card")
def card_file(identity_id: uuid.UUID, kind: Literal["png_front", "png_back", "print_pdf", "proof"] = "png_front",
              p: Principal = Depends(require_admin), db: Session = Depends(get_db)):
    """Original ZOZO Black & Gold PVC card (locked template) built from the PUBLISHED profile: 300 DPI PNG front or
    back, or the 2-page print-ready PDF at CR80 trim size. `proof` is the layout JSON with its checks."""
    prof = _load(db, identity_id)
    if not prof.published_version_id:
        raise HTTPException(status.HTTP_409_CONFLICT, "Publish the profile first: cards use the published details")
    layout = cards.build_layout_for(db, prof, _template_spec(db, prof), {}, cards.default_qr(db, prof),
                                    use_published=True)
    if kind == "proof":
        return cards.with_signed_assets(db, layout)
    loader = cards.loader_for(db, layout)
    title = f"{prof.display_name} - Original ZOZO Black & Gold PVC Card"
    pdf = pdfsvc.render_card(layout, loader, bleed=False, title=title)
    audit(db, p.user, "identity.card_export", "profile", prof.id, kind=kind)
    db.commit()
    if kind == "print_pdf":
        return Response(pdf, media_type="application/pdf",
                        headers={"Content-Disposition": f'attachment; filename="{prof.slug}-pvc-card.pdf"'})
    front, back = pdfsvc.render_png(pdf, 300)
    side = "front" if kind == "png_front" else "back"
    return Response(front if side == "front" else back, media_type="image/png",
                    headers={"Content-Disposition": f'attachment; filename="{prof.slug}-pvc-{side}-300dpi.png"'})


# ------------------------------------------------------------------ client's physical visiting card (final scope)
CARD_DPI = 300


def _visiting_card(db: Session, identity_id: uuid.UUID) -> tuple[Profile, dict, bytes, bytes]:
    """Front and back PNGs of the client's physical card (CR80 85.60 x 53.98 mm, landscape, 300 DPI) built from the
    PUBLISHED details with `template_specs.CLIENT_CARD_SPEC`: gold name/designation/company on black, the client's own
    Sofzenix QR (`/q/{token}`, never the QR printed on the uploaded card) centred on the back. No branding added."""
    prof = _load(db, identity_id)
    if prof.type != "visiting":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    if not prof.published_version_id:
        raise HTTPException(status.HTTP_409_CONFLICT, "Publish the client first: the card uses the published details")
    q = cards.default_qr(db, prof)
    if not q:
        raise HTTPException(status.HTTP_409_CONFLICT, "This client has no active QR code")
    layout = cards.build_layout_for(db, prof, template_specs.CLIENT_CARD_SPEC, {}, q, use_published=True)
    pdf = pdfsvc.render_card(layout, cards.loader_for(db, layout), bleed=False, title=f"{prof.display_name} - visiting card")
    front, back = pdfsvc.render_png(pdf, CARD_DPI)
    return prof, layout, front, back


@router.get("/{identity_id}/visiting-card")
def visiting_card(identity_id: uuid.UUID, side: Literal["front", "back", "both"] = "front", inline: bool = False,
                  p: Principal = Depends(require_admin), db: Session = Depends(get_db)):
    """`front`/`back`: one 300 DPI PNG; `both`: a ZIP holding the two PNGs. `inline=true` for the on-screen preview."""
    prof, _layout, front, back = _visiting_card(db, identity_id)
    if not inline:
        audit(db, p.user, "identity.visiting_card_download", "profile", prof.id, side=side)
        db.commit()
    if side == "both":
        import io
        import zipfile
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as z:  # PNGs are already compressed
            z.writestr(f"{prof.slug}-visiting-card-front.png", front)
            z.writestr(f"{prof.slug}-visiting-card-back.png", back)
        return Response(buf.getvalue(), media_type="application/zip", headers={
            "Content-Disposition": f'attachment; filename="{prof.slug}-visiting-card.zip"'})
    disp = "inline" if inline else "attachment"
    return Response(front if side == "front" else back, media_type="image/png", headers={
        "Content-Disposition": f'{disp}; filename="{prof.slug}-visiting-card-{side}.png"', "Cache-Control": "no-store"})


@router.get("/{identity_id}/visiting-card/check")
def visiting_card_check(identity_id: uuid.UUID, p: Principal = Depends(require_admin), db: Session = Depends(get_db)):
    """Checks of the rendered card: pixel size, DPI, background, layout warnings (for example a shortened line) and
    the back's QR decoded from the PNG by an independent reader (zxing-cpp)."""
    import io

    from PIL import Image
    prof, layout, front, back = _visiting_card(db, identity_id)
    sides = {}
    for name, png in (("front", front), ("back", back)):
        im = Image.open(io.BytesIO(png))
        rgb = im.convert("RGB")
        w, h = rgb.size
        corners = {rgb.getpixel(xy) for xy in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1))}
        sides[name] = {"width": w, "height": h, "dpi": [round(v) for v in im.info.get("dpi", (0, 0))],
                       "corner_colors": sorted("#{:02x}{:02x}{:02x}".format(*c) for c in corners)}
    expected = qrsvc.url_for(cards.default_qr(db, prof))
    decoded = decode_png(back)
    placed = {n: [e["type"] for e in layout[n]["elements"] if e["type"] != "rect"] for n in ("front", "back")}
    host = qrsvc.url_problem(expected)  # reported once, under qr.warning
    return {"size_mm": [85.6, 53.98], "dpi": CARD_DPI, "sides": sides,
            "warnings": [w for w in layout.get("warnings", []) if not (host and w.startswith(host))],
            "front_text": [e["text"] for e in layout["front"]["elements"] if e["type"] == "text"],
            "front_text_sizes_pt": [e["size"] for e in layout["front"]["elements"] if e["type"] == "text"],
            "back_text": [e["text"] for e in layout["back"]["elements"] if e["type"] == "text"],
            "elements": placed,
            "qr": {"expected": expected, "decoded": decoded,
                   "status": "pass" if decoded == [expected] else "fail", "warning": host}}
