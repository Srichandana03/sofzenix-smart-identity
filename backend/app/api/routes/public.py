"""Visitor-facing endpoints: published profiles, QR resolution, vCard, resume PDF, analytics events.

Only approved snapshots (ProfileVersion) are served, filtered live by visibility and field privacy rules.
Holding a QR code or URL never grants more than the profile's visibility allows (FR-05/FR-06).
"""
import hashlib
from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import Response
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.deps import Principal, get_optional_principal
from app.core.security import rate_limiter
from app.db.session import get_db
from app.models import (
    MediaAsset,
    Profile,
    ProfileEvent,
    ProfileVersion,
    QRCode,
    QRScanLog,
    QRStatus,
    ReviewStatus,
    Visibility,
)
from app.services import qr as qrsvc
from app.services import storage
from app.services.access import manager_role, publicly_available, viewer_level
from app.services.documents import resume_pdf
from app.services.notify import send_email
from app.services.profile_content import filter_content, vcard

router = APIRouter(prefix="/public", tags=["public"])


class EventIn(BaseModel):
    type: Literal["contact_click", "share"]
    detail: str | None = Field(None, max_length=40)
    source: Literal["qr", "link", "share"] | None = None


def _ip(request: Request) -> str:
    return request.client.host if request.client else "?"


def _limit(request: Request) -> None:
    if not rate_limiter.hit(f"public:{_ip(request)}", get_settings().rate_limit_public_per_minute):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many requests")


def session_hash(request: Request) -> str:
    """Daily-rotating, salted visitor hash: counts unique visitors without storing IPs."""
    day = datetime.now(UTC).date().isoformat()
    raw = f"{get_settings().secret_key}|{day}|{_ip(request)}|{request.headers.get('user-agent', '')}"
    return hashlib.sha256(raw.encode()).hexdigest()


def _device(ua: str) -> tuple[str, str]:
    u = ua.lower()
    device = "tablet" if "ipad" in u or "tablet" in u else "mobile" if "mobi" in u or "android" in u else "desktop"
    browser = next((b for b, k in (("edge", "edg/"), ("chrome", "chrome"), ("firefox", "firefox"),
                                   ("safari", "safari")) if k in u), "other")
    return device, browser


def _load(db: Session, slug: str) -> Profile:
    prof = db.scalar(select(Profile).where(Profile.slug == slug))
    if not prof:
        raise HTTPException(404, "Profile not found")
    return prof


def resolve(db: Session, prof: Profile, p: Principal | None, share: str | None) -> tuple[str, dict | None]:
    """-> (result, filtered content). result: ok | restricted | unavailable."""
    if manager_role(p, prof) and prof.published_version_id:
        content = db.get(ProfileVersion, prof.published_version_id).content
        return "ok", filter_content(content, prof.rules(), "manager")
    if not publicly_available(prof):
        return "unavailable", None
    level = viewer_level(db, prof, p, share)
    if prof.visibility == Visibility.PRIVATE and level == "public":
        return "restricted", None
    content = db.get(ProfileVersion, prof.published_version_id).content
    return "ok", filter_content(content, prof.rules(), level)


def _signed(db: Session, asset_id) -> str | None:
    if not asset_id:
        return None
    import uuid as _uuid
    a = db.get(MediaAsset, _uuid.UUID(str(asset_id)))
    return storage.signed_url(a.id, a.storage_key, a.mime) if a else None


def _event(db: Session, prof: Profile, request: Request, type_: str, source: str | None = None,
           detail: str | None = None) -> None:
    db.add(ProfileEvent(profile_id=prof.id, event_type=type_, source=source, detail=detail,
                        session_hash=session_hash(request)))


@router.get("/profiles/{slug}/meta")
def public_meta(slug: str, db: Session = Depends(get_db)):
    """Minimal anonymous summary for page titles/OpenGraph (server-side rendering). Public visibility only, never
    cookies or grants, no view event (so metadata fetches do not count as visits)."""
    prof = _load(db, slug)
    result, content = resolve(db, prof, None, None)
    if result != "ok" or prof.visibility != Visibility.PUBLIC:
        raise HTTPException(404, "Not available")
    return {"visibility": prof.visibility, "display_name": content.get("display_name"), "title": content.get("title"),
            "type": prof.type}


@router.get("/profiles/{slug}")
def public_profile(slug: str, request: Request, share: str | None = None,
                   src: Literal["qr", "link", "share"] | None = None, p: Principal | None = Depends(get_optional_principal),
                   db: Session = Depends(get_db)):
    _limit(request)
    prof = _load(db, slug)
    result, content = resolve(db, prof, p, share)
    if result == "unavailable":
        raise HTTPException(404, "This profile is not available")
    if result == "restricted":
        return {"result": "restricted", "slug": prof.slug, "type": prof.type, "display_name": prof.display_name,
                "can_request_access": True}
    if not manager_role(p, prof):
        _event(db, prof, request, "view", src or ("share" if share else "link"))
        db.commit()
    images = {"photo_url": _signed(db, content.get("photo_asset_id")),
              "cover_url": _signed(db, content.get("cover_asset_id")),
              "logo_url": _signed(db, (content.get("visiting") or {}).get("business_logo_asset_id") or
                                  (content.get("company") or {}).get("logo_asset_id")),
              "gallery": [{"url": _signed(db, g["asset_id"]), "caption": g.get("caption")}
                          for g in content["sections"].get("gallery", [])]}
    resume = content.get("resume") or {}
    from app.api.routes.identities import brochure_out  # after privacy filtering: a hidden brochure is not linked

    images["brochure"] = brochure_out(db, (content.get("visiting") or {}).get("brochure_asset_id"), "public")
    return {"result": "ok", "slug": prof.slug, "type": prof.type, "visibility": prof.visibility,
            "noindex": prof.visibility != Visibility.PUBLIC, "content": content, **images,
            "has_resume_file": bool(resume.get("resume_asset_id")), "page_url": qrsvc.profile_page_url(prof.slug),
            "published_at": prof.published_at}


@router.get("/qr/{token}")
def resolve_qr(token: str, request: Request, p: Principal | None = Depends(get_optional_principal),
               db: Session = Depends(get_db)):
    """Resolver behind {PUBLIC_WEB_URL}/q/{token}. Logs the scan, then tells the web app where to go."""
    _limit(request)
    q = db.scalar(select(QRCode).where(QRCode.token == token))
    if not q:
        raise HTTPException(404, "Unknown QR code")
    prof = db.get(Profile, q.profile_id)
    if q.status != QRStatus.ACTIVE:
        result = "revoked" if q.status == QRStatus.REVOKED else "disabled"
    else:
        r, _ = resolve(db, prof, p, None)
        result = {"ok": "ok", "restricted": "restricted", "unavailable": "unavailable"}[r]
        if prof.visibility == Visibility.DISABLED or prof.status == ReviewStatus.SUSPENDED:
            result = "disabled"
    device, browser = _device(request.headers.get("user-agent", ""))
    db.add(QRScanLog(qr_id=q.id, device=device, browser=browser, session_hash=session_hash(request),
                     access_result=result))
    db.commit()
    if result in ("ok", "restricted"):
        return {"result": result, "slug": prof.slug, "path": f"/p/{prof.slug}?src=qr"}
    return {"result": result, "slug": None, "path": None}


@router.post("/profiles/{slug}/events", status_code=204)
def record_event(slug: str, body: EventIn, request: Request, p: Principal | None = Depends(get_optional_principal),
                 db: Session = Depends(get_db)):
    _limit(request)
    prof = _load(db, slug)
    result, _ = resolve(db, prof, p, None)
    if result == "ok" and not manager_role(p, prof):
        _event(db, prof, request, body.type, body.source, body.detail)
        db.commit()


@router.get("/profiles/{slug}/vcard")
def download_vcard(slug: str, request: Request, share: str | None = None,
                   p: Principal | None = Depends(get_optional_principal), db: Session = Depends(get_db)):
    _limit(request)
    prof = _load(db, slug)
    result, content = resolve(db, prof, p, share)
    if result != "ok":
        raise HTTPException(404, "This profile is not available")
    _event(db, prof, request, "vcard_download")
    db.commit()
    return Response(vcard(content, qrsvc.profile_page_url(prof.slug)), media_type="text/vcard; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{prof.slug}.vcf"'})


@router.get("/profiles/{slug}/resume")
def download_resume(slug: str, request: Request, kind: Literal["generated", "uploaded"] = Query("generated"),
                    share: str | None = None, p: Principal | None = Depends(get_optional_principal),
                    db: Session = Depends(get_db)):
    """Resume download with privacy enforced: hidden sections are omitted, uploaded file follows 'attachments'."""
    _limit(request)
    prof = _load(db, slug)
    result, content = resolve(db, prof, p, share)
    if result != "ok" or prof.type != "resume":
        raise HTTPException(404, "Resume not available")
    if kind == "uploaded":
        aid = (content.get("resume") or {}).get("resume_asset_id")
        if not aid:
            raise HTTPException(404, "No resume file is shared")
        import uuid as _uuid
        a = db.get(MediaAsset, _uuid.UUID(aid))
        data = storage.read_bytes(a.storage_key)
    else:
        data = resume_pdf(content)
    _event(db, prof, request, "resume_download", detail=kind)
    db.commit()
    return Response(data, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{prof.slug}-resume.pdf"'})


@router.get("/qr/{token}/image")
def qr_image(token: str, fmt: Literal["svg", "png"] = "svg", db: Session = Depends(get_db)):
    """Image of an active QR code (encodes only the resolver URL)."""
    q = db.scalar(select(QRCode).where(QRCode.token == token, QRCode.status == QRStatus.ACTIVE))
    if not q:
        raise HTTPException(404, "Unknown QR code")
    data = qrsvc.svg(qrsvc.url_for(q)) if fmt == "svg" else qrsvc.png(qrsvc.url_for(q))
    return Response(data, media_type="image/svg+xml" if fmt == "svg" else "image/png",
                    headers={"Cache-Control": "no-cache"})  # revocation must take effect at once


class ContactIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    phone: str | None = Field(None, max_length=32)
    company: str | None = Field(None, max_length=200)
    topic: Literal["sales", "corporate", "support", "printing", "other"] = "other"
    message: str = Field(min_length=10, max_length=4000)
    website: str | None = Field(None, max_length=200)  # honeypot: humans leave it empty


CONTACT_PER_IP_PER_HOUR = 5
CONTACT_GLOBAL_PER_HOUR = 200


@router.post("/contact", status_code=202)
def contact(body: ContactIn, request: Request, db: Session = Depends(get_db)):
    """Public contact form: forwarded to SUPPORT_EMAIL through the email adapter (console in development)."""
    _limit(request)
    # Each message sends an email: much tighter than page views, per IP and globally (mail-bomb protection).
    if not rate_limiter.hit(f"contact:{_ip(request)}", CONTACT_PER_IP_PER_HOUR, 3600) \
            or not rate_limiter.hit("contact:all", CONTACT_GLOBAL_PER_HOUR, 3600):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many messages. Please try again later.")
    if body.website:  # bot filled the hidden field; accept silently
        return {"status": "received"}
    name = " ".join(body.name.split())  # no CR/LF reaches the Subject header
    text = (f"From: {name} <{body.email}>\nPhone: {body.phone or '-'}\nCompany: {body.company or '-'}\n"
            f"Topic: {body.topic}\n\n{body.message}")
    send_email(db, get_settings().support_email, f"[Contact/{body.topic}] {name}", text)
    db.commit()
    return {"status": "received"}
