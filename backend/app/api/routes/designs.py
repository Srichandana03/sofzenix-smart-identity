"""PVC card templates and designs (FR-07) with the design approval flow (FR-08)."""
import uuid
from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.deps import Principal, get_principal
from app.db.session import get_db
from app.models import CardDesign, CardTemplate, OrderItem, Profile, QRCode, QRStatus, ReviewStatus, TemplateVersion
from app.services import cards
from app.services import pdf as pdfsvc
from app.services import templates as tpl
from app.services.access import get_managed_profile
from app.services.audit import audit
from app.services.notify import notify_admins
from app.services.pricing import DEFAULT_BRANDING, get_setting

router = APIRouter(tags=["designs"])


class DesignCreate(BaseModel):
    profile_id: uuid.UUID
    template_id: uuid.UUID | None = None  # omitted: the default template for the profile type
    name: str = Field("My card", min_length=1, max_length=120)
    settings: dict = Field(default_factory=dict)
    qr_code_id: uuid.UUID | None = None


class DesignUpdate(BaseModel):
    template_id: uuid.UUID | None = None
    name: str | None = Field(None, min_length=1, max_length=120)
    settings: dict | None = None
    qr_code_id: uuid.UUID | None = None


def _default_template_id(db: Session, profile_type: str) -> uuid.UUID:
    ts = list(db.scalars(select(CardTemplate).where(CardTemplate.type == profile_type, CardTemplate.active.is_(True))
                         .order_by(CardTemplate.sort_order)))
    t = next((t for t in ts if t.current_version and t.current_version.spec.get("default")), ts[0] if ts else None)
    if not t:
        raise HTTPException(status.HTTP_409_CONFLICT, "No card template is available")
    return t.id


def template_out(t: CardTemplate) -> dict:
    spec = t.current_version.spec if t.current_version else {}
    return {"id": str(t.id), "code": t.code, "name": t.name, "description": t.description, "type": t.type,
            "orientation": t.orientation, "premium": t.premium, "active": t.active, "sort_order": t.sort_order,
            "version_id": str(t.current_version_id) if t.current_version_id else None,
            "version": t.current_version.version if t.current_version else None,
            "defaults": tpl.resolve_settings(spec.get("defaults"), None, None),
            "use_company_brand": bool(spec.get("use_company_brand")),
            "supports_align": bool(spec.get("supports_align")), "locked": bool(spec.get("locked")),
            "default": bool(spec.get("default"))}


def design_out(db: Session, d: CardDesign, *, layout: bool = False) -> dict:
    t = db.get(CardTemplate, d.template_version.template_id)
    prof = db.get(Profile, d.profile_id)
    out = {"id": str(d.id), "profile_id": str(d.profile_id), "profile_name": prof.display_name if prof else None,
           "company_issued": bool(prof and prof.company_id), "name": d.name, "status": d.status, "version": d.version,
           "settings": d.settings, "qr_code_id": str(d.qr_code_id) if d.qr_code_id else None,
           "template": {"id": str(t.id), "code": t.code, "name": t.name, "orientation": t.orientation,
                        "version": d.template_version.version},
           "review_remarks": d.review_remarks, "submitted_at": d.submitted_at, "approved_at": d.approved_at,
           "orderable": d.status == ReviewStatus.APPROVED and bool(d.approved_layout),
           "brand_optional": bool(get_setting(db, "branding", DEFAULT_BRANDING).get("allow_hide_brand")),
           "created_at": d.created_at, "updated_at": d.updated_at}
    if layout:
        lay = d.approved_layout if d.status == ReviewStatus.APPROVED and d.approved_layout else \
            cards.design_layout(db, d, use_published=False)
        out["layout"] = cards.with_signed_assets(db, lay)
    return out


def clean_settings(user: dict) -> dict:
    """Keep only recognised user overrides, normalised (template/brand defaults are applied at render time)."""
    resolved = tpl.resolve_settings(None, None, user)
    return {k: resolved[k] for k in user if k in resolved}


def _design(db: Session, design_id, p: Principal) -> tuple[CardDesign, Profile]:
    d = db.get(CardDesign, design_id)
    if not d:
        raise HTTPException(404, "Design not found")
    prof, _ = get_managed_profile(db, d.profile_id, p)
    return d, prof


def _template_version(db: Session, template_id, profile: Profile) -> TemplateVersion:
    t = db.get(CardTemplate, template_id)
    if not t or not t.active or not t.current_version_id:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Template not available")
    if t.type != profile.type:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"Choose a {profile.type} card template")
    return t.current_version


def _check_qr(db: Session, qr_id, profile: Profile) -> None:
    if qr_id:
        q = db.get(QRCode, qr_id)
        if not q or q.profile_id != profile.id:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "QR code does not belong to this profile")


# ------------------------------------------------------------------ templates
@router.get("/templates")
def list_templates(type: Literal["visiting", "resume"] | None = None, db: Session = Depends(get_db)):
    q = select(CardTemplate).where(CardTemplate.active.is_(True), CardTemplate.type != "client") \
        .order_by(CardTemplate.sort_order)
    if type:
        q = q.where(CardTemplate.type == type)
    return [template_out(t) for t in db.scalars(q)]


@router.get("/templates/{template_id}/sample")
def template_sample(template_id: uuid.UUID, db: Session = Depends(get_db)):
    """Layout with sample data, for template galleries."""
    from app.services.template_specs import SAMPLE_DATA
    t = db.get(CardTemplate, template_id)
    if not t or not t.current_version:
        raise HTTPException(404, "Template not found")
    spec = t.current_version.spec
    return tpl.build_layout(spec, SAMPLE_DATA[t.type], tpl.resolve_settings(spec.get("defaults"), None, None),
                            {"photo": None, "logo": None}, "https://example.com/q/sample")


# ------------------------------------------------------------------ designs
@router.get("/designs")
def list_designs(profile_id: uuid.UUID | None = None, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    if profile_id:
        prof, _ = get_managed_profile(db, profile_id, p)
        ids = [prof.id]
    else:
        ids = list(db.scalars(select(Profile.id).where(Profile.user_id == p.id)))
        if p.is_company_admin:
            ids += list(db.scalars(select(Profile.id).where(Profile.company_id == p.company_id)))
    rows = db.scalars(select(CardDesign).where(CardDesign.profile_id.in_(ids)).order_by(CardDesign.updated_at.desc()))
    return [design_out(db, d) for d in rows]


@router.post("/designs", status_code=201)
def create_design(body: DesignCreate, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    prof, _ = get_managed_profile(db, body.profile_id, p)
    tv = _template_version(db, body.template_id or _default_template_id(db, prof.type), prof)
    _check_qr(db, body.qr_code_id, prof)
    d = CardDesign(profile_id=prof.id, template_version_id=tv.id, name=body.name, qr_code_id=body.qr_code_id,
                   settings=clean_settings(body.settings))
    db.add(d)
    audit(db, p.user, "design.create", "design", None, profile=str(prof.id))
    db.commit()
    db.refresh(d)
    return design_out(db, d, layout=True)


@router.get("/designs/{design_id}")
def get_design(design_id: uuid.UUID, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    d, _ = _design(db, design_id, p)
    return design_out(db, d, layout=True)


@router.patch("/designs/{design_id}")
def update_design(design_id: uuid.UUID, body: DesignUpdate, p: Principal = Depends(get_principal),
                  db: Session = Depends(get_db)):
    d, prof = _design(db, design_id, p)
    if d.status in (ReviewStatus.SUBMITTED, ReviewStatus.IN_REVIEW):
        raise HTTPException(status.HTTP_409_CONFLICT, "Design is awaiting review; wait for the decision")
    changes = body.model_dump(exclude_unset=True)
    if "template_id" in changes and body.template_id:
        d.template_version_id = _template_version(db, body.template_id, prof).id
    if "qr_code_id" in changes:
        _check_qr(db, body.qr_code_id, prof)
        d.qr_code_id = body.qr_code_id
    if body.name:
        d.name = body.name
    if body.settings is not None:
        d.settings = clean_settings(body.settings)
    if d.status == ReviewStatus.APPROVED or d.approved_layout:
        # Approved layouts already copied into orders stay untouched; this starts a new design version.
        d.version += 1
        d.approved_layout, d.approved_at, d.approved_by_id = None, None, None
    d.status = ReviewStatus.DRAFT
    db.commit()
    db.expire(d)
    return design_out(db, d, layout=True)


@router.post("/designs/{design_id}/reset")
def reset_design(design_id: uuid.UUID, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    return update_design(design_id, DesignUpdate(settings={}), p, db)


@router.delete("/designs/{design_id}", status_code=204)
def delete_design(design_id: uuid.UUID, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    d, _ = _design(db, design_id, p)
    if db.scalar(select(func.count()).select_from(OrderItem).where(OrderItem.design_id == d.id)):
        raise HTTPException(status.HTTP_409_CONFLICT, "This design has been ordered and cannot be deleted")
    db.delete(d)
    db.commit()


@router.post("/designs/{design_id}/submit")
def submit_design(design_id: uuid.UUID, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    d, prof = _design(db, design_id, p)
    if d.status in (ReviewStatus.SUBMITTED, ReviewStatus.IN_REVIEW, ReviewStatus.APPROVED):
        raise HTTPException(status.HTTP_409_CONFLICT, f"Design is already {d.status}")
    if not prof.published_version_id:
        raise HTTPException(status.HTTP_409_CONFLICT, "Get the profile approved before submitting a card design")
    layout = cards.design_layout(db, d, use_published=True)
    qr = db.get(QRCode, d.qr_code_id) if d.qr_code_id else cards.default_qr(db, prof)
    if not qr or qr.status != QRStatus.ACTIVE:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "The card needs an active QR code")
    check = cards.qr_scan_check(db, layout)
    if check["status"] == "fail":
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, check["detail"])
    d.qr_code_id = qr.id  # pin the QR code the proof was made with
    d.status, d.submitted_at, d.review_remarks = ReviewStatus.SUBMITTED, datetime.now(UTC), None
    audit(db, p.user, "design.submit", "design", d.id, warnings=len(layout["warnings"]))
    notify_admins(db, "Card design submitted for review", f"{d.name} for {prof.display_name}",
                  f"/admin/reviews/designs/{d.id}")
    db.commit()
    return design_out(db, d, layout=True)


@router.get("/designs/{design_id}/proof")
def proof(design_id: uuid.UUID, fmt: Literal["pdf", "png"] = "pdf", side: Literal["front", "back"] = "front",
          p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    """Watermarked proof. Production files are generated only for paid orders."""
    d, _ = _design(db, design_id, p)
    layout = d.approved_layout if d.status == ReviewStatus.APPROVED and d.approved_layout else \
        cards.design_layout(db, d, use_published=False)
    data = pdfsvc.render_card(layout, cards.loader_for(db, layout), bleed=True, title=f"Proof - {d.name}",
                              watermark="PROOF - NOT FOR PRINT")
    if fmt == "png":
        front, back = pdfsvc.render_png(data, 200)
        return Response(front if side == "front" else back, media_type="image/png")
    return Response(data, media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="proof-{d.id.hex[:8]}.pdf"'})


@router.post("/designs/{design_id}/qr-check")
def qr_check(design_id: uuid.UUID, body: dict | None = None, p: Principal = Depends(get_principal),
             db: Session = Depends(get_db)):
    """Decode the QR from a 300-DPI render of the print file (optionally with unsaved editor settings)."""
    d, prof = _design(db, design_id, p)
    body = body or {}
    tid = body.get("template_id")
    spec = _template_version(db, uuid.UUID(str(tid)), prof).spec if tid else d.template_version.spec
    user = body.get("settings") if isinstance(body.get("settings"), dict) else d.settings
    qr = db.get(QRCode, d.qr_code_id) if d.qr_code_id else cards.default_qr(db, prof)
    lay = cards.build_layout_for(db, prof, spec, user, qr, use_published=False)
    return cards.qr_scan_check(db, lay)


@router.get("/designs/{design_id}/export")
def export_design(design_id: uuid.UUID,
                  kind: Literal["print_pdf", "bleed_pdf", "png_front", "png_back"] = "print_pdf",
                  p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    """Print-ready files of an APPROVED design (the frozen approved layout, published content only). Drafts get the
    watermarked proof instead. `print_pdf`: trim size, 2 pages; `bleed_pdf`: with bleed and trim boxes using the
    current vendor print profile; PNGs: 300 DPI."""
    d, prof = _design(db, design_id, p)
    if d.status != ReviewStatus.APPROVED or not d.approved_layout:
        raise HTTPException(status.HTTP_409_CONFLICT, "Print files are available once the design is approved")
    from app.services.pricing import DEFAULT_PRINT_PROFILE
    pp = get_setting(db, "print_profile", DEFAULT_PRINT_PROFILE)
    layout = {**d.approved_layout, "bleed_mm": float(pp["bleed_mm"]), "color_mode": pp.get("color_mode", "rgb")}
    loader = cards.loader_for(db, layout)
    title = f"{prof.display_name} - {d.name} v{d.version}"
    pdf = pdfsvc.render_card(layout, loader, bleed=kind == "bleed_pdf", title=title,
                             color_mode=layout["color_mode"])
    audit(db, p.user, "design.export", "design", d.id, kind=kind)
    db.commit()
    stem = f"{prof.slug}-card-v{d.version}"
    if kind.startswith("png"):
        front, back = pdfsvc.render_png(pdfsvc.render_card(layout, loader, bleed=False, title=title), 300)
        side = "front" if kind == "png_front" else "back"
        return Response(front if side == "front" else back, media_type="image/png",
                        headers={"Content-Disposition": f'attachment; filename="{stem}-{side}-300dpi.png"'})
    suffix = "bleed" if kind == "bleed_pdf" else "trim"
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{stem}-{suffix}.pdf"'})


@router.get("/designs/{design_id}/layout")
def design_layout_preview(design_id: uuid.UUID, settings: str | None = Query(None, max_length=4000),
                          template_id: uuid.UUID | None = None, p: Principal = Depends(get_principal),
                          db: Session = Depends(get_db)):
    """Live preview of unsaved editor state (settings as JSON)."""
    import json
    d, prof = _design(db, design_id, p)
    spec = _template_version(db, template_id, prof).spec if template_id else d.template_version.spec
    try:
        user = json.loads(settings) if settings else d.settings
    except ValueError as e:
        raise HTTPException(422, "settings must be JSON") from e
    qr = db.get(QRCode, d.qr_code_id) if d.qr_code_id else cards.default_qr(db, prof)
    lay = cards.build_layout_for(db, prof, spec, user if isinstance(user, dict) else {}, qr, use_published=False)
    return cards.with_signed_assets(db, lay)
