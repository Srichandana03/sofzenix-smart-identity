"""Uploads and signed media delivery. Bytes live in object storage; only metadata in the database."""
import uuid
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import RedirectResponse, Response
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.deps import Principal, get_principal
from app.db.session import get_db
from app.models import MediaAsset
from app.services import storage
from app.services.audit import audit

router = APIRouter(tags=["media"])
IMAGE_KINDS = {"photo", "logo", "gallery", "cover"}
PNG_KINDS = {"photo", "logo"}  # client requirement: profile photos and company logos are PNG


def can_read(p: Principal, a: MediaAsset) -> bool:
    if p.is_admin or a.owner_id == p.id:
        return True
    if a.access_level == "internal" and p.is_operator:
        return True
    return bool(a.company_id and p.manages_company(a.company_id))


def asset_out(a: MediaAsset) -> dict:
    return {"id": str(a.id), "kind": a.kind, "mime": a.mime, "bytes": a.bytes, "width": a.width, "height": a.height,
            "original_name": a.original_name, "scan_status": a.scan_status, "created_at": a.created_at,
            "url": storage.signed_url(a.id, a.storage_key, a.mime)}


@router.post("/media", status_code=201)
async def upload(kind: Literal["photo", "logo", "gallery", "cover", "resume"] = Form(...), file: UploadFile = File(...),
                 p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    limit = get_settings().max_upload_mb * 1024 * 1024
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, f"Max {get_settings().max_upload_mb} MB")
    if not data:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Empty file")
    try:
        verdict = storage.scan(data)
        if verdict == "infected":
            audit(db, p.user, "media.infected", "media", None, kind=kind)
            db.commit()
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "File rejected by malware scan")
        width = height = None
        if kind in IMAGE_KINDS:
            png_only = get_settings().png_only_images and kind in PNG_KINDS
            data, mime, width, height = storage.process_image(data, png_only=png_only)
            ext = "png" if mime == "image/png" else "jpg"
        else:
            storage.validate_pdf(data)
            mime, ext = "application/pdf", "pdf"
    except storage.ScannerUnavailable as e:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(e)) from e
    except storage.InvalidUpload as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(e)) from e
    key = storage.save_bytes(storage.new_key(f"media/{kind}", ext), data, mime)
    a = MediaAsset(owner_id=p.id, company_id=p.company_id if p.is_company_admin and kind == "logo" else None,
                   kind=kind, storage_key=key, mime=mime, bytes=len(data), width=width, height=height,
                   scan_status=verdict, original_name=(file.filename or "")[:255] or None)
    db.add(a)
    db.commit()
    return asset_out(a)


@router.get("/media/{asset_id}/url")
def media_url(asset_id: uuid.UUID, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    a = db.get(MediaAsset, asset_id)
    if not a or not can_read(p, a):
        raise HTTPException(404, "Not found")
    return {"url": storage.signed_url(a.id, a.storage_key, a.mime)}


def _brochure_is_live(db: Session, asset_id: uuid.UUID) -> bool:
    """The brochure is part of the PUBLISHED version of a client whose profile is switched on."""
    from sqlalchemy import select

    from app.models import Profile, ProfileVersion, Visibility

    ref = ProfileVersion.content[("visiting", "brochure_asset_id")].as_string()
    return db.scalar(select(Profile.id).join(ProfileVersion, ProfileVersion.id == Profile.published_version_id)
                     .where(Profile.visibility != Visibility.DISABLED, ref == str(asset_id)).limit(1)) is not None


@router.get("/media/{asset_id}")
def media(asset_id: uuid.UUID, exp: int = Query(...), sig: str = Query(...),
          scope: Literal["public", "admin"] | None = None, dl: bool = False, db: Session = Depends(get_db)):
    """Serve bytes for a valid, unexpired signature (local storage backend).

    Company brochures are only served through scoped links: "admin" (staff preview, issued only to administrators)
    or "public" (issued by the public profile), and a public link is refused as soon as the brochure is no longer in
    the client's live published version (replaced, removed, unpublished or switched off). They are sent byte-for-byte
    with their real type, inline to view (`dl=1`: as a download) under a sanitised file name. Scripts in a viewed PDF
    were refused at upload, and the API's Content-Security-Policy applies (no framing; images also sandboxed)."""
    if not storage.verify_signature(str(asset_id), exp, sig, scope):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Link expired or invalid")
    a = db.get(MediaAsset, asset_id)
    if a and a.kind == "client_brochure":
        if scope is None or (scope == "public" and not _brochure_is_live(db, a.id)):
            raise HTTPException(404, "This brochure is not available")
        name = a.original_name or storage.brochure_filename(None, a.mime)
        key, mime = a.storage_key, a.mime
        db.commit()  # release this request's connection BEFORE storage opens its own (see below)
        try:
            data = storage.read_bytes(key)
        except FileNotFoundError as e:
            raise HTTPException(404, "Not found") from e
        return Response(data, media_type=mime, headers={
            "Cache-Control": "private, max-age=300", "X-Content-Type-Options": "nosniff",
            "Content-Disposition": storage.content_disposition("attachment" if dl else "inline", name),
            "Cross-Origin-Resource-Policy": "same-origin"})
    if not a:
        raise HTTPException(404, "Not found")
    if get_settings().storage_backend == "s3":
        if not storage.exists(a.storage_key):
            raise HTTPException(404, "Not found")
        return RedirectResponse(storage.signed_url(a.id, a.storage_key, a.mime, seconds=300))
    headers = {"Cache-Control": "private, max-age=300", "X-Content-Type-Options": "nosniff"}
    if a.mime == "application/pdf":
        headers["Content-Disposition"] = f'attachment; filename="{a.kind}-{a.id.hex[:8]}.pdf"'
    key, mime = a.storage_key, a.mime
    # With STORAGE_BACKEND=database the bytes are read through a second session. Holding this request's pooled
    # connection meanwhile let simultaneous downloads take every connection and wait on each other (pool timeout).
    db.commit()
    try:
        data = storage.read_bytes(key)
    except FileNotFoundError as e:
        raise HTTPException(404, "Not found") from e
    return Response(data, media_type=mime, headers=headers)


@router.delete("/media/{asset_id}", status_code=204)
def delete_media(asset_id: uuid.UUID, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    """Delete an upload the user owns. Refused while an unfinished order still needs it for printing."""
    import json

    from sqlalchemy import select

    from app.models import Order, OrderItem, OrderStatus

    a = db.get(MediaAsset, asset_id)
    if not a or not (a.owner_id == p.id or p.is_admin):
        raise HTTPException(404, "Not found")
    if a.kind in ("print", "invoice", "import"):
        raise HTTPException(status.HTTP_409_CONFLICT, "System files cannot be deleted")
    done = (OrderStatus.DELIVERED, OrderStatus.CANCELLED, OrderStatus.REFUNDED, OrderStatus.REFUND_PENDING)
    snaps = db.scalars(select(OrderItem.design_snapshot).join(Order).where(Order.user_id == a.owner_id,
                                                                           Order.status.not_in(done)))
    if any(str(a.id) in json.dumps(snap) for snap in snaps):
        raise HTTPException(status.HTTP_409_CONFLICT, "This image is used by an order that is still being produced")
    _detach(db, a.id)
    key = a.storage_key
    db.delete(a)
    audit(db, p.user, "media.delete", "media", asset_id, kind=a.kind)
    db.commit()
    storage.delete(key)
    return Response(status_code=204)


def _detach(db: Session, asset_id: uuid.UUID) -> None:
    """Clear references explicitly (SQLite does not always enforce ON DELETE SET NULL)."""
    from sqlalchemy import update

    from app.models import CardDesign, Company, GalleryItem, Profile, ResumeDetails, VisitingCardDetails

    db.execute(update(Profile).where(Profile.photo_asset_id == asset_id).values(photo_asset_id=None))
    db.execute(update(Profile).where(Profile.cover_asset_id == asset_id).values(cover_asset_id=None))
    db.execute(update(ResumeDetails).where(ResumeDetails.resume_asset_id == asset_id).values(resume_asset_id=None))
    db.execute(update(VisitingCardDetails).where(VisitingCardDetails.business_logo_asset_id == asset_id)
               .values(business_logo_asset_id=None))
    db.execute(update(VisitingCardDetails).where(VisitingCardDetails.card_front_asset_id == asset_id)
               .values(card_front_asset_id=None))
    db.execute(update(VisitingCardDetails).where(VisitingCardDetails.card_back_asset_id == asset_id)
               .values(card_back_asset_id=None))
    db.execute(update(VisitingCardDetails).where(VisitingCardDetails.brochure_asset_id == asset_id)
               .values(brochure_asset_id=None))
    db.execute(update(Company).where(Company.logo_asset_id == asset_id).values(logo_asset_id=None))
    db.execute(update(CardDesign).where(CardDesign.pdf_asset_id == asset_id).values(pdf_asset_id=None))
    db.query(GalleryItem).filter(GalleryItem.asset_id == asset_id).delete()
