"""Staff-managed digital identities (revised client scope).

Sofzenix administrators create, edit, publish, unpublish, deactivate and delete digital visiting cards and employee
digital resumes, and download their QR codes and PVC card files. Visitors only see published profiles through the
public page or the QR resolver; they never log in.

The flat payload maps onto the existing profile tables so every other part of the platform (public page, privacy
filter, vCard, resume PDF, card layouts) keeps working unchanged:

- core `profiles`: full name, designation, mobile, email, about the person, additional information, photo (the
  client's optional personal photograph: digital profile only, never on the physical card);
- `visiting_card_details` (for both types): company name, about the company, WhatsApp, website, office address,
  maps link, company logo, company brochure (optional PDF/PNG/JPEG kept byte-for-byte: digital profile only, never
  on the physical card);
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
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response
from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy import String, cast, func, or_, select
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
    CustomerSubmission,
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
    SubmissionStatus,
    Visibility,
    VisitingCardDetails,
    WorkExperience,
    aware,
)
from app.schemas import Phone, Url
from app.services import cards, client_designs, ocr, storage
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


def _design_code(v):
    return client_designs.normalise(v)


class ContactDetails(BaseModel):
    """Professional details shared by the administrator's client form and the public website form (same fields, same
    validation rules)."""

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
    social_links: list[SocialLinkIn] = Field(default_factory=list, max_length=12)
    card_design: str | None = Field(None, max_length=40)  # services/client_designs.py; None = Black & Gold

    _strip = field_validator("full_name", "designation", "company_name", "office_address", "about_person",
                             "about_company", "email", mode="before")(_blank_to_none)
    _design = field_validator("card_design")(_design_code)


class IdentityIn(ContactDetails):
    """Everything an administrator can enter. Optional fields left empty are stored as empty and hidden publicly."""

    services: list[ItemIn] = Field(default_factory=list, max_length=30)
    products: list[ItemIn] = Field(default_factory=list, max_length=30)
    additional_info: str | None = Field(None, max_length=3000)
    photo_asset_id: uuid.UUID | None = None
    logo_asset_id: uuid.UUID | None = None
    brochure_asset_id: uuid.UUID | None = None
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

    _strip_more = field_validator("additional_info", "professional_summary", "ocr_text", "card_qr_text",
                                  mode="before")(_blank_to_none)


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


PHOTO_KIND = "client_photo"  # personal photograph uploaded through POST /admin/identities/photos (PNG or JPEG)
PHOTO_SOURCE_KIND = "client_photo_source"  # private original kept for re-cropping (POST /admin/identities/photo-sources)
BROCHURE_KIND = "client_brochure"  # company brochure uploaded through POST /admin/identities/brochures
ABANDONED_PHOTO_AFTER = timedelta(hours=24)  # uploads (photos and brochures) never saved to any client


def _brochure_ref():
    """The brochure id frozen in a version's content (portable JSON path: MySQL JSON, SQLite JSON and PostgreSQL JSONB)."""
    return ProfileVersion.content[("visiting", "brochure_asset_id")].as_string()


def _referenced_photo_ids(db: Session) -> set[str]:
    """Every photo a client uses anywhere: working copies (drafts) and ALL published or superseded versions."""
    ids = {str(i) for i in db.scalars(select(Profile.photo_asset_id).where(Profile.photo_asset_id.is_not(None)))}
    ids |= {str(i) for i in db.scalars(select(ProfileVersion.content["photo_asset_id"].as_string())) if i}
    ids |= {str(i) for i in db.scalars(select(CustomerSubmission.details["photo_asset_id"].as_string())) if i}
    return ids


def _referenced_brochure_ids(db: Session) -> set[str]:
    """Every brochure a client uses anywhere: working copies (drafts) and ALL published or superseded versions."""
    ids = {str(i) for i in db.scalars(select(VisitingCardDetails.brochure_asset_id)
                                      .where(VisitingCardDetails.brochure_asset_id.is_not(None)))}
    ids |= {str(i) for i in db.scalars(select(_brochure_ref())) if i}
    ids |= {str(i) for i in db.scalars(select(CustomerSubmission.details["brochure_asset_id"].as_string())) if i}
    return ids


def cleanup_abandoned_uploads(db: Session, p: Principal) -> int:
    """Delete photos and brochures that were uploaded but never saved to any client (older than
    ABANDONED_PHOTO_AFTER). A file referenced by any client's draft, published version or earlier version is never
    touched; neither is any other kind of file (card images, logos)."""
    cutoff = datetime.now(UTC) - ABANDONED_PHOTO_AFTER
    old = db.scalars(select(MediaAsset).where(MediaAsset.kind.in_((PHOTO_KIND, PHOTO_SOURCE_KIND, BROCHURE_KIND)),
                                              MediaAsset.created_at < cutoff)).all()
    if not old:
        return 0
    used = _referenced_photo_ids(db) | _referenced_brochure_ids(db)
    gone = [a for a in old if a.kind != PHOTO_SOURCE_KIND and str(a.id) not in used]
    gone_ids = {a.id for a in gone}
    # An original stays while any photograph cut from it stays (it is what the administrator re-crops).
    kept_sources = {str(i) for i in db.scalars(select(MediaAsset.source_asset_id).where(
        MediaAsset.source_asset_id.is_not(None), MediaAsset.id.not_in(gone_ids) if gone_ids else True))}
    gone += [a for a in old if a.kind == PHOTO_SOURCE_KIND and str(a.id) not in kept_sources | used]
    keys = [a.storage_key for a in gone]
    for a in gone:
        if a.kind != PHOTO_SOURCE_KIND:
            db.delete(a)
    db.flush()  # cut photographs first: they point at their originals
    for a in gone:
        if a.kind == PHOTO_SOURCE_KIND:
            db.delete(a)
    if gone:
        for kind, action in ((PHOTO_KIND, "identity.photo_cleanup"), (PHOTO_SOURCE_KIND, "identity.photo_cleanup"),
                             (BROCHURE_KIND, "identity.brochure_cleanup")):
            n = sum(1 for a in gone if a.kind == kind)
            if n:
                audit(db, p.user, action, "media", None, deleted=n)
        db.commit()
        for k in keys:
            storage.delete(k)
    return len(gone)


cleanup_abandoned_photos = cleanup_abandoned_uploads


def _check_brochure(db: Session, prof: Profile, asset_id, p: Principal) -> None:
    """The optional company brochure: only an uploaded brochure (`client_brochure`) is accepted, and never one that
    belongs to another client (its working copy or any of its versions)."""
    if not asset_id or (prof.visiting and asset_id == prof.visiting.brochure_asset_id):
        return
    a = db.get(MediaAsset, asset_id)
    if not a:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            "The uploaded brochure is no longer available. Please upload the brochure again.")
    _check_asset(db, asset_id, p, prof.user_id, (BROCHURE_KIND,))
    other = db.scalar(select(VisitingCardDetails.id).where(VisitingCardDetails.brochure_asset_id == asset_id,
                                                           VisitingCardDetails.profile_id != prof.id).limit(1))
    if other is None:
        other = db.scalar(select(ProfileVersion.id).where(ProfileVersion.profile_id != prof.id,
                                                          _brochure_ref() == str(asset_id)).limit(1))
    if other is not None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            "This brochure belongs to another client. Please upload the brochure again.")


def brochure_out(db: Session, asset_id, scope: str) -> dict | None:
    """Name, type, size and links of a brochure. `scope` is signed into the links: "public" links work only while the
    brochure is part of a client's live published version; "admin" links (preview of a draft) only for staff."""
    a = db.get(MediaAsset, uuid.UUID(str(asset_id))) if asset_id else None
    if not a or a.kind != BROCHURE_KIND:
        return None
    url = storage.signed_url(a.id, scope=scope)
    return {"asset_id": str(a.id), "name": a.original_name or storage.brochure_filename(None, a.mime),
            "mime": a.mime, "bytes": a.bytes, "view_url": url, "download_url": f"{url}&dl=1"}


def _check_photo(db: Session, prof: Profile, asset_id, p: Principal) -> None:
    """The optional personal photograph. New uploads (`client_photo`, PNG or JPEG) are accepted; a legacy `photo`
    asset keeps the PNG rule. A photograph that belongs to another client (its working copy or a published version)
    is refused, so one client's photo can never be attached to someone else."""
    if not asset_id or asset_id == prof.photo_asset_id:
        return
    a = db.get(MediaAsset, asset_id)
    if not a:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            "The uploaded photo is no longer available. Please upload the photo again.")
    if a.kind == "photo":
        _check_png(db, asset_id, p, prof.user_id, "photo")
    else:
        _check_asset(db, asset_id, p, prof.user_id, (PHOTO_KIND,))
    other = db.scalar(select(Profile.id).where(Profile.photo_asset_id == asset_id, Profile.id != prof.id).limit(1))
    if other is None:
        other = db.scalar(select(ProfileVersion.id).where(ProfileVersion.profile_id != prof.id,
                                                          cast(ProfileVersion.content, String).contains(str(asset_id)))
                          .limit(1))
    if other is not None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            "This photograph belongs to another client. Please upload the photograph again.")


def _check_png(db: Session, asset_id, p: Principal, prof_owner, kind: str) -> None:
    if not asset_id:
        return
    _check_asset(db, asset_id, p, prof_owner, (kind,))
    a = db.get(MediaAsset, asset_id)
    if get_settings().png_only_images and a.mime != "image/png":
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            f"The {'photo' if kind == 'photo' else 'company logo'} must be a PNG image")


ASSET_FIELDS = ("photo_asset_id", "logo_asset_id", "brochure_asset_id", "card_front_asset_id", "card_back_asset_id")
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


def submission_ref(db: Session, prof: Profile) -> dict | None:
    """The website submission this client was created from, if any."""
    s = db.scalar(select(CustomerSubmission).where(CustomerSubmission.profile_id == prof.id))
    return {"id": str(s.id), "reference": s.reference, "created_at": aware(s.created_at)} if s else None


def sync_submission(db: Session, prof: Profile) -> None:
    """The linked submission follows the client: published while the client has a public version, approved otherwise."""
    s = db.scalar(select(CustomerSubmission).where(CustomerSubmission.profile_id == prof.id))
    if s:
        s.status = SubmissionStatus.PUBLISHED if prof.published_version_id else SubmissionStatus.APPROVED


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
        "brochure_asset_id": str(v.brochure_asset_id) if v and v.brochure_asset_id else None,
        "brochure": brochure_out(db, v.brochure_asset_id, "admin") if v else None,
        "card_front_asset_id": str(v.card_front_asset_id) if v and v.card_front_asset_id else None,
        "card_back_asset_id": str(v.card_back_asset_id) if v and v.card_back_asset_id else None,
        "card_front_url": _signed(db, v.card_front_asset_id) if v else None,
        "card_back_url": _signed(db, v.card_back_asset_id) if v else None,
        "ocr_text": v.ocr_text if v else None, "ocr_engine": v.ocr_engine if v else None,
        "ocr_at": v.ocr_at if v else None, "card_qr_text": v.card_qr_text if v else None,
        "card_design": (v.card_design if v else None) or client_designs.DEFAULT_DESIGN,
        "submission": submission_ref(db, prof),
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
    _check_photo(db, prof, body.photo_asset_id, p)
    _check_png(db, body.logo_asset_id, p, prof.user_id, "logo")
    _check_brochure(db, prof, body.brochure_asset_id, p)
    prof.display_name, prof.title, prof.phone, prof.email = body.full_name, body.designation, body.mobile, body.email
    prof.about, prof.additional_info, prof.photo_asset_id = body.about_person, body.additional_info, body.photo_asset_id
    if not prof.visiting:
        prof.visiting = VisitingCardDetails()
    v = prof.visiting
    v.business_name, v.business_description, v.business_logo_asset_id = (body.company_name, body.about_company,
                                                                          body.logo_asset_id)
    v.whatsapp, v.website, v.address, v.maps_url = body.whatsapp, body.website, body.office_address, body.maps_url
    v.brochure_asset_id = body.brochure_asset_id
    v.card_design = body.card_design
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
def require_card_upload() -> None:
    """Card upload + OCR is retired (CARD_UPLOAD_ENABLED, default off): its endpoints answer 404 like any unknown path."""
    if not get_settings().card_upload_enabled:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not Found")


@router.post("/card-images", status_code=201, dependencies=[Depends(require_card_upload)])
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


@router.post("/photos", status_code=201)
async def upload_photo(file: UploadFile = File(...), p: Principal = Depends(require_admin),
                       db: Session = Depends(get_db)):
    """A client's optional personal photograph for the public digital profile (never printed on the physical card).
    PNG or JPG/JPEG up to MAX_UPLOAD_MB, checked by content, scaled down and stored without metadata
    (`storage.process_profile_photo`). Nothing is attached to a client until the client is saved, and nothing is
    public until the client is published."""
    cleanup_abandoned_uploads(db, p)
    db.commit()  # no connection is held while the photo waits for / runs under HEAVY_WORK
    limit = get_settings().max_upload_mb * 1024 * 1024
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                            f"The photograph is larger than {get_settings().max_upload_mb} MB. Please choose a "
                            "smaller file.")
    if not data:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "The file is empty")
    try:
        verdict = storage.scan(data)
        if verdict == "infected":
            audit(db, p.user, "media.infected", "media", None, kind=PHOTO_KIND)
            db.commit()
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "File rejected by malware scan")
        out, mime, width, height = await run_in_threadpool(storage.process_profile_photo, data)
    except storage.ScannerUnavailable as e:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(e)) from e
    except storage.InvalidUpload as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(e)) from e
    ext = "png" if mime == "image/png" else "jpg"
    key = storage.save_bytes(storage.new_key(f"media/{PHOTO_KIND}", ext), out, mime)
    a = MediaAsset(owner_id=p.id, kind=PHOTO_KIND, storage_key=key, mime=mime, bytes=len(out), width=width,
                   height=height, scan_status=verdict, original_name=(file.filename or "")[:255] or None)
    db.add(a)
    audit(db, p.user, "identity.photo_upload", "media", None)
    db.commit()
    return asset_out(a)


@router.post("/photo-sources", status_code=201)
async def upload_photo_source(file: UploadFile = File(...), p: Principal = Depends(require_admin),
                              db: Session = Depends(get_db)):
    """Step 1 of adding a photograph: the original is checked like any photograph (content type, size, malware),
    stored privately without metadata (longest side <= PHOTO_SOURCE_MAX_SIDE) and shown to the administrator in the
    crop editor. It is never public and never attached to a client: only the cropped photograph made from it in
    step 2 (POST /photos/crop) is. Kept so the photograph can be repositioned later."""
    cleanup_abandoned_uploads(db, p)
    db.commit()
    limit = get_settings().max_upload_mb * 1024 * 1024
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                            f"The photograph is larger than {get_settings().max_upload_mb} MB. Please choose a "
                            "smaller file.")
    if not data:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "The file is empty")
    try:
        verdict = storage.scan(data)
        if verdict == "infected":
            audit(db, p.user, "media.infected", "media", None, kind=PHOTO_SOURCE_KIND)
            db.commit()
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "File rejected by malware scan")
        out, mime, width, height = await run_in_threadpool(storage.process_profile_photo, data,
                                                           storage.PHOTO_SOURCE_MAX_SIDE)
    except storage.ScannerUnavailable as e:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(e)) from e
    except storage.InvalidUpload as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(e)) from e
    del data
    ext = "png" if mime == "image/png" else "jpg"
    key = storage.save_bytes(storage.new_key(f"media/{PHOTO_SOURCE_KIND}", ext), out, mime)
    a = MediaAsset(owner_id=p.id, kind=PHOTO_SOURCE_KIND, storage_key=key, mime=mime, bytes=len(out), width=width,
                   height=height, scan_status=verdict, original_name=(file.filename or "")[:255] or None)
    db.add(a)
    audit(db, p.user, "identity.photo_source_upload", "media", None)
    db.commit()
    return asset_out(a)


class PhotoCropIn(BaseModel):
    source_asset_id: uuid.UUID
    x: float = Field(allow_inf_nan=False)
    y: float = Field(allow_inf_nan=False)
    size: float = Field(gt=0, allow_inf_nan=False)


@router.post("/photos/crop", status_code=201)
async def crop_photo(body: PhotoCropIn, p: Principal = Depends(require_admin), db: Session = Depends(get_db)):
    """Step 2: make the published photograph from the square the administrator chose in the crop editor. The
    original is unchanged; the result is a new `client_photo` (attached to the client when the client is saved)
    that remembers its original and the square, so it can be repositioned later. A photograph saved before cropping
    existed can be its own original."""
    src = db.get(MediaAsset, body.source_asset_id)
    if not src or src.kind not in (PHOTO_SOURCE_KIND, PHOTO_KIND) or not src.width or not src.height:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            "The original photograph is no longer available. Please upload it again.")
    w, h = src.width, src.height
    if body.size < 16 or body.size > 4 * max(w, h) or body.x >= w or body.y >= h or body.x + body.size <= 0 \
            or body.y + body.size <= 0:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "The chosen area is outside the photograph")
    data, key_src, src_id = storage.read_bytes(src.storage_key), src.storage_key, src.id
    db.commit()  # no connection is held during the crop
    out, mime, width, height = await run_in_threadpool(storage.crop_profile_photo, data, body.x, body.y, body.size)
    del data
    ext = "png" if mime == "image/png" else "jpg"
    key = storage.save_bytes(storage.new_key(f"media/{PHOTO_KIND}", ext), out, mime)
    crop = {"x": round(body.x, 2), "y": round(body.y, 2), "size": round(body.size, 2)}
    a = MediaAsset(owner_id=p.id, kind=PHOTO_KIND, storage_key=key, mime=mime, bytes=len(out), width=width,
                   height=height, scan_status="clean", source_asset_id=src_id, crop=crop)
    db.add(a)
    audit(db, p.user, "identity.photo_crop", "media", None)
    db.commit()
    del key_src
    return {**asset_out(a), "crop": crop, "source_asset_id": str(src_id)}


@router.get("/photos/{asset_id}/source")
def photo_source(asset_id: uuid.UUID, p: Principal = Depends(require_admin), db: Session = Depends(get_db)):
    """What the crop editor opens to reposition a saved photograph: its original and the square chosen last time.
    A photograph saved before cropping existed is the whole photograph as uploaded, so it is its own original."""
    a = db.get(MediaAsset, asset_id)
    if not a or a.kind != PHOTO_KIND:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Photograph not found")
    if a.crop is None:
        return {"source": asset_out(a), "crop": None, "original_available": True}
    src = db.get(MediaAsset, a.source_asset_id) if a.source_asset_id else None
    if not src:
        return {"source": None, "crop": a.crop, "original_available": False,
                "detail": "The original of this photograph is no longer stored. Upload the original photograph "
                          "again to reposition it."}
    return {"source": asset_out(src), "crop": a.crop, "original_available": True}


def _same_brochure(db: Session, identity_id: uuid.UUID, data: bytes) -> MediaAsset | None:
    """A brochure with exactly these bytes that this client already uses (working copy or any version): re-uploading
    it reuses the stored file instead of keeping a second copy. Only this client's own files are considered."""
    prof = db.get(Profile, identity_id)
    if not prof:
        return None
    ids = {prof.visiting.brochure_asset_id} if prof.visiting and prof.visiting.brochure_asset_id else set()
    ids |= {uuid.UUID(i) for i in db.scalars(select(_brochure_ref()).where(ProfileVersion.profile_id == prof.id))
            if i}
    for i in ids:
        a = db.get(MediaAsset, i)
        if a and a.kind == BROCHURE_KIND and a.bytes == len(data) and storage.read_bytes(a.storage_key) == data:
            return a
    return None


@router.get("/upload-limits")
def upload_limits(p: Principal = Depends(require_admin)):
    """File limits the admin forms show and pre-check (the server enforces them again on upload)."""
    s = get_settings()
    return {"photo_max_mb": s.max_upload_mb, "brochure_max_mb": s.brochure_max_mb,
            "brochure_types": ["application/pdf", "image/png", "image/jpeg"]}


@router.post("/brochures", status_code=201)
async def upload_brochure(file: UploadFile = File(...), identity_id: uuid.UUID | None = Form(None),
                          p: Principal = Depends(require_admin), db: Session = Depends(get_db)):
    """A client's optional company brochure (PDF, PNG, JPG/JPEG up to BROCHURE_MAX_MB) for the public digital profile;
    never printed on the physical card. Checked by content (`storage.validate_brochure`) and stored exactly as
    uploaded: no compression, conversion or recolouring. Nothing is attached to a client until the client is saved,
    and nothing is public until the client is published. `identity_id` (optional) lets an identical re-upload for the
    same client reuse the file already stored."""
    cleanup_abandoned_uploads(db, p)
    db.commit()  # no connection is held while the brochure waits for / runs under HEAVY_WORK
    mb = get_settings().brochure_max_mb
    data = await file.read(mb * 1024 * 1024 + 1)
    if len(data) > mb * 1024 * 1024:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                            f"The brochure is larger than {mb} MB. Please upload a smaller file.")
    if not data:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "The file is empty")
    try:
        verdict = storage.scan(data)
        if verdict == "infected":
            audit(db, p.user, "media.infected", "media", None, kind=BROCHURE_KIND)
            db.commit()
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "File rejected by malware scan")
        mime, width, height, pages = await run_in_threadpool(storage.validate_brochure, data)
    except storage.ScannerUnavailable as e:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(e)) from e
    except storage.InvalidUpload as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(e)) from e
    a = _same_brochure(db, identity_id, data) if identity_id else None
    reused = a is not None
    if not a:
        key = storage.save_bytes(storage.new_key(f"media/{BROCHURE_KIND}", storage.BROCHURE_EXT[mime]), data, mime)
        a = MediaAsset(owner_id=p.id, kind=BROCHURE_KIND, storage_key=key, mime=mime, bytes=len(data), width=width,
                       height=height, scan_status=verdict,
                       original_name=storage.brochure_filename(file.filename, mime))
        db.add(a)
        audit(db, p.user, "identity.brochure_upload", "media", None, mime=mime, bytes=len(data))
        db.commit()
    del data
    return {**brochure_out(db, a.id, "admin"), "pages": pages, "reused": reused}


class ExtractIn(BaseModel):
    front_asset_id: uuid.UUID
    back_asset_id: uuid.UUID | None = None


@router.post("/extract", dependencies=[Depends(require_card_upload)])
def extract(body: ExtractIn, p: Principal = Depends(require_admin), db: Session = Depends(get_db)):
    """Read the uploaded card with OCR and suggest details for review. Nothing is saved here. If OCR cannot run, the
    answer says so (ok=false) and the administrator enters the details manually."""
    _check_card(db, body.front_asset_id, "card_front")
    _check_card(db, body.back_asset_id, "card_back")
    front = storage.read_bytes(db.get(MediaAsset, body.front_asset_id).storage_key)
    back = storage.read_bytes(db.get(MediaAsset, body.back_asset_id).storage_key) if body.back_asset_id else None
    db.commit()  # hand the database connection back while OCR runs (or waits its turn for HEAVY_WORK)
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
            "submissions_new": db.scalar(select(func.count(CustomerSubmission.id))
                                         .where(CustomerSubmission.status == SubmissionStatus.NEW)) or 0,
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
    prof = new_identity(db, body, p)
    db.commit()
    db.refresh(prof)
    return detail(db, prof)


def new_identity(db: Session, body: IdentityCreate, p: Principal) -> Profile:
    """Create a client record with its permanent QR identity (caller commits)."""
    prof = Profile(user_id=p.id, type=body.type, slug=_unique_slug(db, body.full_name), display_name=body.full_name,
                   theme="signature", visibility=Visibility.PUBLIC, status=ReviewStatus.DRAFT)
    db.add(prof)
    db.flush()
    _apply(db, prof, body, p)
    ensure_qr(db, prof)  # the QR identity exists from the start and never changes
    audit(db, p.user, "identity.create", "profile", prof.id, type=body.type)
    return prof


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
            "brochure": brochure_out(db, v.get("brochure_asset_id"), "admin"), "gallery": [],
            "has_resume_file": False, "page_url": qrsvc.profile_page_url(prof.slug),
            "published_at": prof.published_at, "preview": True}


@router.post("/{identity_id}/publish")
def publish(identity_id: uuid.UUID, p: Principal = Depends(require_admin), db: Session = Depends(get_db)):
    """Freeze the current details as a new immutable version and make it the public one."""
    prof = _load(db, identity_id)
    publish_identity(db, prof, p)
    db.commit()
    db.refresh(prof)
    return detail(db, prof)


def publish_identity(db: Session, prof: Profile, p: Principal) -> None:
    """Publish the current details (caller commits). The row lock makes simultaneous clicks take turns, so version
    numbers never collide; the QR code is created once and only ever reused."""
    db.execute(select(Profile.id).where(Profile.id == prof.id).with_for_update())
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
    sync_submission(db, prof)
    audit(db, p.user, "identity.publish", "profile", prof.id, version=v.version_number)


@router.post("/{identity_id}/unpublish")
def unpublish(identity_id: uuid.UUID, p: Principal = Depends(require_admin), db: Session = Depends(get_db)):
    """Take the public page offline. Details and the QR identity are kept; publishing again restores both."""
    prof = _load(db, identity_id)
    prof.published_version_id, prof.status = None, ReviewStatus.DRAFT
    sync_submission(db, prof)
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


def _own_brochures(db: Session, prof: Profile) -> list[MediaAsset]:
    """Brochures used by this client's working copy or any of its versions and by no other client: deleted with the
    client; never deleted on replace/remove (a published version may still offer them)."""
    ids = {prof.visiting.brochure_asset_id} if prof.visiting and prof.visiting.brochure_asset_id else set()
    ids |= {uuid.UUID(i) for i in db.scalars(select(_brochure_ref()).where(ProfileVersion.profile_id == prof.id))
            if i}
    out = []
    for i in ids:
        a = db.get(MediaAsset, i)
        if not a or a.kind != BROCHURE_KIND:
            continue
        shared = db.scalar(select(VisitingCardDetails.id).where(VisitingCardDetails.brochure_asset_id == i,
                                                                VisitingCardDetails.profile_id != prof.id).limit(1)) or \
            db.scalar(select(ProfileVersion.id).where(ProfileVersion.profile_id != prof.id,
                                                      _brochure_ref() == str(i)).limit(1))
        if shared is None:
            out.append(a)
    return out


def _own_photos(db: Session, prof: Profile) -> list[MediaAsset]:
    """Personal photographs (`client_photo`) used by this client's working copy or any of its versions and by no other
    client. Deleted with the client; never deleted on replace/remove (the published version may still show them)."""
    ids = {prof.photo_asset_id} if prof.photo_asset_id else set()
    for content in db.scalars(select(ProfileVersion.content).where(ProfileVersion.profile_id == prof.id)):
        if content.get("photo_asset_id"):
            ids.add(uuid.UUID(str(content["photo_asset_id"])))
    out = []
    for i in ids:
        a = db.get(MediaAsset, i)
        if not a or a.kind != PHOTO_KIND:
            continue
        shared = db.scalar(select(Profile.id).where(Profile.photo_asset_id == i, Profile.id != prof.id).limit(1)) or \
            db.scalar(select(ProfileVersion.id).where(ProfileVersion.profile_id != prof.id,
                                                      cast(ProfileVersion.content, String).contains(str(i))).limit(1))
        if shared is None:
            out.append(a)
    return out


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
    own_photos = _own_photos(db, prof)
    photo_assets = own_photos + _own_brochures(db, prof)
    gone_ids = {a.id for a in own_photos}
    sources = []
    for sid in {a.source_asset_id for a in own_photos if a.source_asset_id}:
        s = db.get(MediaAsset, sid)
        if s and s.kind == PHOTO_SOURCE_KIND and db.scalar(select(MediaAsset.id).where(
                MediaAsset.source_asset_id == sid, MediaAsset.id.not_in(gone_ids)).limit(1)) is None:
            sources.append(s)
    prof.published_version_id = None
    # The submission it came from is kept and goes back to review (explicitly: the foreign key also clears itself).
    if sub := db.scalar(select(CustomerSubmission).where(CustomerSubmission.profile_id == prof.id)):
        sub.profile_id, sub.status = None, SubmissionStatus.UNDER_REVIEW
        sub.details = {**sub.details, **dict.fromkeys(ASSET_FIELDS)}  # its files are deleted with the client
    db.flush()
    db.delete(prof)
    keys = []
    for a in card_assets + photo_assets:  # card images, personal photos and brochures belong to this record only
        if a:
            keys.append(a.storage_key)
            db.delete(a)
    db.flush()  # the photographs go before the originals they were cut from
    for a in sources:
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


def published_design(db: Session, prof: Profile) -> str | None:
    content = db.get(ProfileVersion, prof.published_version_id).content
    return (content.get("visiting") or {}).get("card_design")


def _card_spec(db: Session, code: str | None) -> dict:
    """The installed template of a chosen design; the approved default card is fixed in code."""
    if code is None:
        return client_designs.design_spec(None)
    t = db.scalar(select(CardTemplate).where(CardTemplate.code == code, CardTemplate.type == client_designs.DESIGN_TYPE))
    return t.current_version.spec if t and t.current_version else client_designs.design_spec(code)


def _visiting_card(db: Session, identity_id: uuid.UUID) -> tuple[Profile, dict, bytes, bytes]:
    """Front and back PNGs of the client's physical card (CR80 85.60 x 53.98 mm, landscape, 300 DPI) built from the
    PUBLISHED details with the published card design (`services/client_designs.py`; the approved Black & Gold card
    unless another was chosen): name/designation/company on the front, the client's own Sofzenix QR (`/q/{token}`,
    never the QR printed on the uploaded card) centred on the back."""
    prof = _load(db, identity_id)
    if prof.type != "visiting":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    if not prof.published_version_id:
        raise HTTPException(status.HTTP_409_CONFLICT, "Publish the client first: the card uses the published details")
    q = cards.default_qr(db, prof)
    if not q:
        raise HTTPException(status.HTTP_409_CONFLICT, "This client has no active QR code")
    layout = cards.build_layout_for(db, prof, _card_spec(db, published_design(db, prof)), {}, q, use_published=True)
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
    code = published_design(db, prof)
    return {"size_mm": [85.6, 53.98], "dpi": CARD_DPI, "sides": sides,
            "design": {"code": code or client_designs.DEFAULT_DESIGN, "name": client_designs.design_name(code)},
            "warnings": [w for w in layout.get("warnings", []) if not (host and w.startswith(host))],
            "front_text": [e["text"] for e in layout["front"]["elements"] if e["type"] == "text"],
            "front_text_sizes_pt": [e["size"] for e in layout["front"]["elements"] if e["type"] == "text"],
            "back_text": [e["text"] for e in layout["back"]["elements"] if e["type"] == "text"],
            "elements": placed,
            "qr": {"expected": expected, "decoded": decoded,
                   "status": "pass" if decoded == [expected] else "fail", "warning": host}}
