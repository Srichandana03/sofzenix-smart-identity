"""QR code management (FR-06) and access requests / grants / share links (FR-05)."""
import uuid
from datetime import UTC, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.deps import Principal, get_principal, require_verified
from app.core.security import new_token, token_hash
from app.db.session import get_db
from app.models import Profile, ProfileAccessGrant, ProfileAccessRequest, QRCode, QRStatus, User, Visibility
from app.services import qr as qrsvc
from app.services.access import get_managed_profile
from app.services.audit import audit
from app.services.notify import notify

router = APIRouter(tags=["sharing"])


# ------------------------------------------------------------------ QR codes
class QRCreate(BaseModel):
    label: str = Field("QR code", min_length=1, max_length=80)


class QRStatusIn(BaseModel):
    status: Literal["active", "disabled", "revoked"]


def qr_out(q: QRCode) -> dict:
    return {"id": str(q.id), "token": q.token, "url": qrsvc.url_for(q), "label": q.label, "status": q.status,
            "replaced_by_id": str(q.replaced_by_id) if q.replaced_by_id else None, "created_at": q.created_at,
            "revoked_at": q.revoked_at}


def _qr(db: Session, qr_id, p: Principal) -> tuple[QRCode, Profile]:
    q = db.get(QRCode, qr_id)
    if not q:
        raise HTTPException(404, "QR code not found")
    prof, _ = get_managed_profile(db, q.profile_id, p)
    return q, prof


@router.get("/profiles/{profile_id}/qr-codes")
def list_qr(profile_id: uuid.UUID, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    prof, _ = get_managed_profile(db, profile_id, p)
    return [qr_out(q) for q in db.scalars(select(QRCode).where(QRCode.profile_id == prof.id)
                                          .order_by(QRCode.created_at))]


@router.post("/profiles/{profile_id}/qr-codes", status_code=201)
def create_qr(profile_id: uuid.UUID, body: QRCreate, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    prof, _ = get_managed_profile(db, profile_id, p)
    if len(db.scalars(select(QRCode.id).where(QRCode.profile_id == prof.id)).all()) >= 20:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "At most 20 QR codes per profile")
    tok = qrsvc.new_token()
    q = QRCode(profile_id=prof.id, token=tok, url=qrsvc.resolver_url(tok), label=body.label)
    db.add(q)
    audit(db, p.user, "qr.create", "qr", None, profile=str(prof.id))
    db.commit()
    return qr_out(q)


@router.patch("/qr-codes/{qr_id}")
def set_qr_status(qr_id: uuid.UUID, body: QRStatusIn, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    q, _ = _qr(db, qr_id, p)
    if q.status == QRStatus.REVOKED:
        raise HTTPException(status.HTTP_409_CONFLICT, "Revoked QR codes cannot be changed; create a replacement")
    q.status = body.status
    if body.status == QRStatus.REVOKED:
        q.revoked_at = datetime.now(UTC)
    audit(db, p.user, f"qr.{body.status}", "qr", q.id)
    db.commit()
    return qr_out(q)


@router.post("/qr-codes/{qr_id}/replace", status_code=201)
def replace_qr(qr_id: uuid.UUID, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    """Revoke a (lost/leaked) code and issue a new token. Printed cards with the old code stop resolving."""
    q, prof = _qr(db, qr_id, p)
    tok = qrsvc.new_token()
    new = QRCode(profile_id=prof.id, token=tok, url=qrsvc.resolver_url(tok), label=q.label)
    db.add(new)
    db.flush()
    q.status, q.revoked_at, q.replaced_by_id = QRStatus.REVOKED, datetime.now(UTC), new.id
    audit(db, p.user, "qr.replace", "qr", q.id, new=str(new.id))
    db.commit()
    return qr_out(new)


@router.get("/qr-codes/{qr_id}/download")
def download_qr(qr_id: uuid.UUID, fmt: Literal["svg", "png"] = "png", p: Principal = Depends(get_principal),
                db: Session = Depends(get_db)):
    q, prof = _qr(db, qr_id, p)
    data = qrsvc.svg(qrsvc.url_for(q)) if fmt == "svg" else qrsvc.png(qrsvc.url_for(q))
    return Response(data, media_type="image/svg+xml" if fmt == "svg" else "image/png",
                    headers={"Content-Disposition": f'attachment; filename="{prof.slug}-qr.{fmt}"'})


# ------------------------------------------------------------------ access requests
class AccessRequestIn(BaseModel):
    message: str | None = Field(None, max_length=500)


class Decision(BaseModel):
    decision: Literal["approved", "denied"]
    expires_in_days: int | None = Field(None, ge=1, le=365)


class ShareLinkIn(BaseModel):
    label: str | None = Field(None, max_length=120)
    expires_in_days: int = Field(7, ge=1, le=90)


def _req_out(db: Session, r: ProfileAccessRequest) -> dict:
    u = db.get(User, r.requester_id)
    prof = db.get(Profile, r.profile_id)
    return {"id": str(r.id), "profile_id": str(r.profile_id), "profile_name": prof.display_name,
            "profile_slug": prof.slug, "requester": {"id": str(u.id), "name": u.name, "email": u.email},
            "message": r.message, "status": r.status, "requested_at": r.requested_at, "reviewed_at": r.reviewed_at}


@router.post("/public/profiles/{slug}/access-requests", status_code=201)
def request_access(slug: str, body: AccessRequestIn, p: Principal = Depends(require_verified),
                   db: Session = Depends(get_db)):
    prof = db.scalar(select(Profile).where(Profile.slug == slug))
    if not prof or not prof.published_version_id or prof.visibility == Visibility.DISABLED:
        raise HTTPException(404, "Profile not found")
    if prof.user_id == p.id:
        raise HTTPException(status.HTTP_409_CONFLICT, "This is your own profile")
    if db.scalar(select(ProfileAccessRequest).where(ProfileAccessRequest.profile_id == prof.id,
                                                    ProfileAccessRequest.requester_id == p.id,
                                                    ProfileAccessRequest.status == "pending")):
        raise HTTPException(status.HTTP_409_CONFLICT, "You already have a pending request")
    r = ProfileAccessRequest(profile_id=prof.id, requester_id=p.id, message=body.message)
    db.add(r)
    notify(db, db.get(User, prof.user_id), "New access request",
           f"{p.user.name} asked to see the full profile '{prof.display_name}'.", "access_request",
           "/dashboard/access")
    db.commit()
    return _req_out(db, r)


@router.get("/access-requests")
def my_access_requests(direction: Literal["incoming", "outgoing"] = "incoming", p: Principal = Depends(get_principal),
                       db: Session = Depends(get_db)):
    q = select(ProfileAccessRequest).order_by(ProfileAccessRequest.requested_at.desc())
    if direction == "incoming":
        q = q.join(Profile).where(Profile.user_id == p.id)
    else:
        q = q.where(ProfileAccessRequest.requester_id == p.id)
    return [_req_out(db, r) for r in db.scalars(q.limit(200))]


@router.post("/access-requests/{request_id}/decision")
def decide_access(request_id: uuid.UUID, body: Decision, p: Principal = Depends(get_principal),
                  db: Session = Depends(get_db)):
    r = db.get(ProfileAccessRequest, request_id)
    if not r:
        raise HTTPException(404, "Request not found")
    prof, _ = get_managed_profile(db, r.profile_id, p)
    if r.status != "pending":
        raise HTTPException(status.HTTP_409_CONFLICT, "Request already decided")
    r.status, r.reviewed_at = body.decision, datetime.now(UTC)
    if body.decision == "approved":
        exp = datetime.now(UTC) + timedelta(days=body.expires_in_days) if body.expires_in_days else None
        db.add(ProfileAccessGrant(profile_id=prof.id, viewer_id=r.requester_id, expires_at=exp, created_by_id=p.id,
                                  label="Access request"))
    notify(db, db.get(User, r.requester_id), f"Access request {body.decision}",
           f"Your request to view '{prof.display_name}' was {body.decision}.", "access_request", f"/p/{prof.slug}")
    audit(db, p.user, f"access.{body.decision}", "profile", prof.id, requester=str(r.requester_id))
    db.commit()
    return _req_out(db, r)


@router.get("/profiles/{profile_id}/grants")
def list_grants(profile_id: uuid.UUID, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    prof, _ = get_managed_profile(db, profile_id, p)
    out = []
    for g in db.scalars(select(ProfileAccessGrant).where(ProfileAccessGrant.profile_id == prof.id)
                        .order_by(ProfileAccessGrant.created_at.desc())):
        u = db.get(User, g.viewer_id) if g.viewer_id else None
        out.append({"id": str(g.id), "kind": "user" if u else "link", "viewer": {"name": u.name, "email": u.email}
                    if u else None, "label": g.label, "expires_at": g.expires_at, "revoked_at": g.revoked_at,
                    "created_at": g.created_at})
    return out


@router.post("/profiles/{profile_id}/share-links", status_code=201)
def create_share_link(profile_id: uuid.UUID, body: ShareLinkIn, p: Principal = Depends(get_principal),
                      db: Session = Depends(get_db)):
    """Expiring link that unlocks 'private' fields/profiles. The raw token is shown once; only its hash is stored."""
    prof, _ = get_managed_profile(db, profile_id, p)
    tok = new_token(24)
    g = ProfileAccessGrant(profile_id=prof.id, token_hash=token_hash(tok), label=body.label or "Share link",
                           expires_at=datetime.now(UTC) + timedelta(days=body.expires_in_days), created_by_id=p.id)
    db.add(g)
    audit(db, p.user, "share_link.create", "profile", prof.id, days=body.expires_in_days)
    db.commit()
    return {"id": str(g.id), "url": f"{qrsvc.profile_page_url(prof.slug)}?share={tok}", "expires_at": g.expires_at}


@router.delete("/grants/{grant_id}", status_code=204)
def revoke_grant(grant_id: uuid.UUID, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    g = db.get(ProfileAccessGrant, grant_id)
    if not g:
        raise HTTPException(404, "Grant not found")
    get_managed_profile(db, g.profile_id, p)
    g.revoked_at = datetime.now(UTC)  # effective immediately: grants are checked on every request
    audit(db, p.user, "grant.revoke", "profile", g.profile_id)
    db.commit()
