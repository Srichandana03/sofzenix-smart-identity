"""Customer submissions: the public website form and its review by the administrator (SRS F-20).

Public (no account, no files): `GET /public/submission-form` hands out a short-lived signed form token and
`POST /public/submissions` stores the details as a NEW submission. Nothing a visitor sends is ever published or
returned by a public endpoint; the answer is only a reference number.

Administrator (`/admin/submissions`): search, review, correct, reject, delete and approve. Approving creates ONE client
record through the same code as the manual client form (`identities.new_identity`), so the QR code, publishing, photo,
brochure, OCR and physical card all work unchanged. The submission row is locked while it is approved and stays linked
(`profile_id`), so clicking twice (or in two tabs) returns the same client.

Spam and abuse control, without outside services: size limit, signed form token (one submission per form, not faster
than a person can type, expires), hidden field, duplicate detection, and limits per source and overall that are counted
in the database, so they hold across worker processes and restarts. No raw IP address is stored.
"""
import hashlib
import hmac
import json
import re
import secrets
import time
import unicodedata
import uuid
from datetime import UTC, datetime, timedelta
from typing import Literal
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, EmailStr, Field, ValidationError, field_validator, model_validator
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.routes import identities as ids
from app.api.routes.public import _ip, _limit
from app.core.config import get_settings
from app.core.deps import Principal, require_admin
from app.core.security import rate_limiter
from app.db.session import get_db
from app.models import CustomerSubmission, MediaAsset, Profile, SubmissionStatus, VisitingCardDetails, aware
from app.schemas import Phone
from app.services import client_designs, storage
from app.services.audit import audit

public_router = APIRouter(prefix="/public", tags=["public-submissions"])
router = APIRouter(prefix="/admin/submissions", tags=["admin-submissions"])

PRIVACY_NOTICE_VERSION = "2026-12-16"  # the "Website form" section of the privacy page; bump it when that text changes
MAX_BODY_BYTES = 32 * 1024
MIN_FORM_SECONDS = 3
MAX_FORM_SECONDS = 12 * 3600
ATTEMPTS_PER_MINUTE = 10
PER_SOURCE_PER_HOUR, PER_SOURCE_PER_DAY, GLOBAL_PER_HOUR = 5, 15, 100
OPEN = (SubmissionStatus.NEW, SubmissionStatus.UNDER_REVIEW, SubmissionStatus.REJECTED)  # no client record yet


# ------------------------------------------------------------------ public form
def _real_host(v: str | None) -> str | None:
    """The shared URL rule adds a missing https://; here the address must also name a real host (example.com)."""
    if v:
        try:
            u = urlsplit(v)
            ok = "." in (u.hostname or "").strip(".") and not u.username and (u.port is None or u.port > 0)
        except ValueError:
            ok = False
        if not ok:
            raise ValueError("Enter a valid web address, for example www.example.com")
    return v


class PublicLink(ids.SocialLinkIn):
    _host = field_validator("url")(_real_host)


class SubmissionIn(ids.ContactDetails):
    """The administrator's contact fields with the same rules; name, mobile and email are required here so the
    Sofzenix team can reach the customer."""

    mobile: Phone
    email: EmailStr
    social_links: list[PublicLink] = Field(default_factory=list, max_length=12)
    notes: str | None = Field(None, max_length=2000)
    consent: Literal[True]
    form_token: str = Field(max_length=200)
    reference_code: str | None = Field(None, max_length=200)  # hidden field: people leave it empty

    _host = field_validator("website", "maps_url")(_real_host)

    @model_validator(mode="before")
    @classmethod
    def _clean(cls, data):
        return _clean_text(data)

    @model_validator(mode="after")
    def _reachable(self):
        if not self.mobile or sum(c.isdigit() for c in self.mobile) < 7:
            raise ValueError("A mobile number is required")
        return self


def _clean_text(v):
    """Drop control and text-direction characters (they can disguise text in the admin list) and normalise Unicode.
    Everything else is stored as typed: pages escape it on output."""
    if isinstance(v, str):
        v = unicodedata.normalize("NFC", v.replace("\r\n", "\n"))
        return "".join(c for c in v if c in "\n‌‍" or unicodedata.category(c) not in ("Cc", "Cf", "Cs")).strip()
    if isinstance(v, list):
        return [_clean_text(x) for x in v]
    if isinstance(v, dict):
        return {k: _clean_text(x) for k, x in v.items()}
    return v


def _sign(payload: str) -> str:
    return hmac.new(get_settings().secret_key.encode(), f"submission-form|{payload}".encode(),
                    hashlib.sha256).hexdigest()


def _form_key(token: str) -> str:
    """The form's unique key. 409 = expired or not ours (the page asks for a new token and tries again)."""
    expired = HTTPException(status.HTTP_409_CONFLICT, "This form has expired. Please submit it again.")
    issued, _, rest = token.partition(".")
    nonce, _, sig = rest.partition(".")
    if not issued.isascii() or not issued.isdigit() or not sig.isascii() or \
            not hmac.compare_digest(sig, _sign(f"{issued}.{nonce}")):
        raise expired
    age = time.time() - int(issued) / 1000
    if age > MAX_FORM_SECONDS:
        raise expired
    if age < MIN_FORM_SECONDS:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Please wait a few seconds and submit again.")
    return nonce


@public_router.get("/submission-form")
def submission_form(request: Request):
    _limit(request)
    payload = f"{int(time.time() * 1000)}.{secrets.token_urlsafe(24)}"
    return {"token": f"{payload}.{_sign(payload)}", "consent_version": PRIVACY_NOTICE_VERSION}


async def _small_json(request: Request) -> bytes:
    """Read the body ourselves so an oversized request is refused before it is held in memory or parsed. Only JSON is
    accepted: other websites cannot send it from a visitor's browser without our CORS permission."""
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "Send the form as JSON")
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > MAX_BODY_BYTES:
            raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "The form is too large")
    return bytes(data)


def _recent(db: Session, since: timedelta, source: str | None = None) -> int:
    q = select(func.count(CustomerSubmission.id)).where(CustomerSubmission.created_at >= datetime.now(UTC) - since)
    return db.scalar(q.where(CustomerSubmission.source_hash == source) if source else q) or 0


def _source(request: Request) -> str:
    """Like session_hash (salted, changes daily) but without the browser name, which a script can vary freely."""
    raw = f"{get_settings().secret_key}|submission|{datetime.now(UTC).date().isoformat()}|{_ip(request)}"
    return hashlib.sha256(raw.encode()).hexdigest()


def _reference() -> str:
    return "SFX-" + "".join(secrets.choice("23456789ABCDEFGHJKMNPQRSTUVWXYZ") for _ in range(8))


@public_router.post("/submissions", status_code=201)
def submit(request: Request, raw: bytes = Depends(_small_json), db: Session = Depends(get_db)):
    if not rate_limiter.hit(f"submission:{_ip(request)}", ATTEMPTS_PER_MINUTE):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many attempts. Please try again in a minute.")
    try:
        body = SubmissionIn.model_validate_json(raw)
    except ValidationError as e:
        # field and reason only: never echo (or log) what was typed
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            [{"loc": list(x["loc"]), "msg": x["msg"], "type": x["type"]} for x in e.errors()]) from None
    if body.reference_code:  # a bot filled the hidden field: answer as usual, store nothing
        return {"status": "received", "reference": _reference()}
    form_key = _form_key(body.form_token)
    contact = body.model_dump(mode="json", exclude={"notes", "consent", "form_token", "reference_code"})
    content = json.dumps([contact, body.notes], sort_keys=True, ensure_ascii=False).casefold()
    dedupe_key = hashlib.sha256(f"{datetime.now(UTC).date().isoformat()}|{content}".encode()).hexdigest()

    def existing() -> CustomerSubmission | None:
        return db.scalar(select(CustomerSubmission).where(or_(CustomerSubmission.form_key == form_key,
                                                              CustomerSubmission.dedupe_key == dedupe_key)))
    details = ids.IdentityIn(**contact).model_dump(mode="json")
    original = {**contact, "notes": body.notes}
    if found := existing():
        if found.dedupe_key != dedupe_key and found.status == SubmissionStatus.NEW:
            # The same form sent again with corrections (for example after a lost connection): keep the latest text.
            found.details, found.original, found.notes, found.dedupe_key = details, original, body.notes, dedupe_key
            _copy_columns(found, details)
            try:
                db.commit()
            except IntegrityError:
                db.rollback()
        return {"status": "already_received", "reference": found.reference}
    source = _source(request)
    if _recent(db, timedelta(hours=1), source) >= PER_SOURCE_PER_HOUR or \
            _recent(db, timedelta(days=1), source) >= PER_SOURCE_PER_DAY or \
            _recent(db, timedelta(hours=1)) >= GLOBAL_PER_HOUR:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS,
                            "Too many submissions were received. Please try again later.")
    s = CustomerSubmission(reference=_reference(), status=SubmissionStatus.NEW, details=details,
                           original=original, notes=body.notes,
                           consent_at=datetime.now(UTC), consent_version=PRIVACY_NOTICE_VERSION, form_key=form_key,
                           dedupe_key=dedupe_key, source_hash=source)
    _copy_columns(s, details)
    db.add(s)
    try:
        db.flush()
        audit(db, None, "submission.received", "submission", s.id)  # no personal details in the log
        db.commit()
    except IntegrityError:  # the same form sent twice at the same moment: the first one won
        db.rollback()
        if found := existing():
            return {"status": "already_received", "reference": found.reference}
        raise
    return {"status": "received", "reference": s.reference}


# ------------------------------------------------------------------ administrator
class ApproveIn(BaseModel):
    details: ids.IdentityIn
    publish: bool = False


class StatusIn(BaseModel):
    status: Literal["new", "under_review", "rejected"]


def _copy_columns(s: CustomerSubmission, d: dict) -> None:
    s.full_name, s.company_name, s.mobile, s.email = d["full_name"], d["company_name"], d["mobile"], d["email"]
    s.card_design = d["card_design"]


def _load(db: Session, submission_id: uuid.UUID, *, lock: bool = False) -> CustomerSubmission:
    q = select(CustomerSubmission).where(CustomerSubmission.id == submission_id)
    s = db.scalar(q.with_for_update().execution_options(populate_existing=True) if lock else q)
    if not s:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Submission not found")
    return s


def _open(s: CustomerSubmission) -> None:
    if s.profile_id:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "This submission is already a client. Make changes on the client's page.")


def _summary(s: CustomerSubmission) -> dict:
    return {"id": str(s.id), "reference": s.reference, "status": s.status, "full_name": s.full_name,
            "designation": s.details.get("designation"), "company_name": s.company_name, "mobile": s.mobile,
            "email": s.email, "card_design": s.card_design or client_designs.DEFAULT_DESIGN,
            "card_design_name": client_designs.design_name(s.card_design),
            "created_at": aware(s.created_at), "updated_at": aware(s.updated_at),
            "client_id": str(s.profile_id) if s.profile_id else None}



def _similar(db: Session, s: CustomerSubmission) -> dict:
    """Other records with the same email address, for the administrator to notice repeat customers."""
    if not s.email:
        return {"submissions": [], "clients": []}
    email = s.email.lower()
    subs = db.scalars(select(CustomerSubmission).where(func.lower(CustomerSubmission.email) == email,
                                                       CustomerSubmission.id != s.id)
                      .order_by(CustomerSubmission.created_at.desc()).limit(5)).all()
    clients = db.scalars(select(Profile).where(func.lower(Profile.email) == email,
                                               Profile.id != (s.profile_id or uuid.UUID(int=0))).limit(5)).all()
    return {"submissions": [{"id": str(x.id), "reference": x.reference, "full_name": x.full_name} for x in subs],
            "clients": [{"id": str(x.id), "full_name": x.display_name} for x in clients]}


def _detail(db: Session, s: CustomerSubmission) -> dict:
    d = s.details
    prof = db.get(Profile, s.profile_id) if s.profile_id else None
    return {**_summary(s), "notes": s.notes, "consent_at": aware(s.consent_at), "consent_version": s.consent_version,
            "reviewed_at": aware(s.reviewed_at),
            "details": {**d, "card_design": d.get("card_design") or client_designs.DEFAULT_DESIGN},
            "original": {**s.original, "card_design": s.original.get("card_design") or client_designs.DEFAULT_DESIGN},
            "photo_url": ids._signed(db, d.get("photo_asset_id")),
            "brochure": ids.brochure_out(db, d.get("brochure_asset_id"), "admin"),
            "card_front_url": ids._signed(db, d.get("card_front_asset_id")),
            "card_back_url": ids._signed(db, d.get("card_back_asset_id")),
            "similar": _similar(db, s),
            "client": ids.summary(db, prof) if prof else None}


@router.get("")
def list_submissions(q: str | None = Query(None, max_length=100),
                     status_: SubmissionStatus | None = Query(None, alias="status"),
                     limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0),
                     p: Principal = Depends(require_admin), db: Session = Depends(get_db)):
    stmt = select(CustomerSubmission)
    if status_:
        stmt = stmt.where(CustomerSubmission.status == status_)
    if q and (term := q.strip()):
        c = CustomerSubmission
        conds = [x.icontains(term, autoescape=True) for x in (c.full_name, c.company_name, c.mobile, c.email, c.reference)]
        if len(digits := re.sub(r"\D", "", term)) >= 4:  # 98765 43210 finds +91-98765-43210
            bare = c.mobile
            for ch in " -()+":
                bare = func.replace(bare, ch, "")
            conds.append(bare.contains(digits))
        stmt = stmt.where(or_(*conds))
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.scalars(stmt.order_by(CustomerSubmission.created_at.desc(), CustomerSubmission.id)
                      .limit(limit).offset(offset)).all()
    counts = dict.fromkeys(SubmissionStatus, 0)
    for st, n in db.execute(select(CustomerSubmission.status, func.count()).group_by(CustomerSubmission.status)):
        counts[st] = n
    return {"total": total, "items": [_summary(s) for s in rows], "counts": counts}


@router.get("/new-count")
def new_count(p: Principal = Depends(require_admin), db: Session = Depends(get_db)):
    return {"new": db.scalar(select(func.count(CustomerSubmission.id))
                             .where(CustomerSubmission.status == SubmissionStatus.NEW)) or 0}


@router.get("/{submission_id}")
def get_submission(submission_id: uuid.UUID, p: Principal = Depends(require_admin), db: Session = Depends(get_db)):
    return _detail(db, _load(db, submission_id))


def _save_details(db: Session, s: CustomerSubmission, body: ids.IdentityIn) -> None:
    ids._check_card(db, body.card_front_asset_id, "card_front")
    ids._check_card(db, body.card_back_asset_id, "card_back")
    s.details = ids.IdentityIn(**body.model_dump()).model_dump(mode="json")
    _copy_columns(s, s.details)
    s.reviewed_at = datetime.now(UTC)


@router.put("/{submission_id}")
def save_submission(submission_id: uuid.UUID, body: ids.IdentityIn, p: Principal = Depends(require_admin),
                    db: Session = Depends(get_db)):
    """Save corrections without creating a client yet. What the customer sent is kept in `original`."""
    s = _load(db, submission_id, lock=True)
    _open(s)
    _save_details(db, s, body)
    if s.status == SubmissionStatus.NEW:
        s.status = SubmissionStatus.UNDER_REVIEW
    audit(db, p.user, "submission.update", "submission", s.id)
    db.commit()
    db.refresh(s)
    return _detail(db, s)


@router.post("/{submission_id}/status")
def set_status(submission_id: uuid.UUID, body: StatusIn, p: Principal = Depends(require_admin),
               db: Session = Depends(get_db)):
    """Review states only. "Approved" and "Published" follow from creating and publishing the client."""
    s = _load(db, submission_id, lock=True)
    _open(s)
    if s.status != body.status:
        s.status, s.reviewed_at = body.status, datetime.now(UTC)
        audit(db, p.user, "submission.status", "submission", s.id, status=body.status)
    db.commit()
    db.refresh(s)
    return _detail(db, s)


@router.post("/{submission_id}/approve")
def approve(submission_id: uuid.UUID, body: ApproveIn, p: Principal = Depends(require_admin),
            db: Session = Depends(get_db)):
    """Create the client from the reviewed details (and publish it with `publish=true`). Safe to repeat: once the
    client exists it is returned as it is; repeating never creates a second client, QR code or version."""
    s = _load(db, submission_id, lock=True)
    prof = db.get(Profile, s.profile_id) if s.profile_id else None
    created = prof is None
    if created:
        _save_details(db, s, body.details)
        prof = ids.new_identity(db, ids.IdentityCreate(type="visiting", **body.details.model_dump()), p)
        db.flush()
        s.profile_id, s.status = prof.id, SubmissionStatus.APPROVED
        audit(db, p.user, "submission.approve", "submission", s.id, client=str(prof.id))
        db.flush()
        db.refresh(prof)
    if body.publish and not prof.published_version_id:
        ids.publish_identity(db, prof, p)
    db.commit()
    db.refresh(prof)
    return {"created": created, "client_id": str(prof.id), "client": ids.detail(db, prof)}


@router.delete("/{submission_id}", status_code=204)
def delete_submission(submission_id: uuid.UUID, p: Principal = Depends(require_admin), db: Session = Depends(get_db)):
    """Delete the submission only. A client created from it, its files and its QR code are never touched."""
    s = _load(db, submission_id, lock=True)
    keys = []
    if not s.profile_id:  # card scans added during review belong to nobody else; photos/brochures are cleaned up later
        for f in ("card_front_asset_id", "card_back_asset_id"):
            a = db.get(MediaAsset, uuid.UUID(s.details[f])) if s.details.get(f) else None
            used = a and db.scalar(select(VisitingCardDetails.id).where(
                or_(VisitingCardDetails.card_front_asset_id == a.id, VisitingCardDetails.card_back_asset_id == a.id)))
            if a and not used:
                keys.append(a.storage_key)
                db.delete(a)
    audit(db, p.user, "submission.delete", "submission", s.id, reference=s.reference)
    db.delete(s)
    db.commit()
    for k in keys:
        storage.delete(k)
