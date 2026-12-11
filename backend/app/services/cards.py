"""Glue between designs/profiles and the layout + PDF engines."""
import uuid

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import CardDesign, Company, MediaAsset, Profile, ProfileVersion, QRCode, QRStatus
from app.services import pdf as pdfsvc
from app.services import qr as qrsvc
from app.services import storage
from app.services import templates as tpl
from app.services.pricing import DEFAULT_BRANDING, DEFAULT_PRINT_PROFILE, get_setting
from app.services.profile_content import build_content, card_data, filter_content


def _img(db: Session, asset_id) -> dict | None:
    if not asset_id:
        return None
    a = db.get(MediaAsset, uuid.UUID(str(asset_id)))
    return {"id": str(a.id), "width": a.width, "height": a.height} if a and a.width else None


def default_qr(db: Session, profile: Profile) -> QRCode | None:
    return db.scalar(select(QRCode).where(QRCode.profile_id == profile.id, QRCode.status == QRStatus.ACTIVE)
                     .order_by(QRCode.created_at))


def build_layout_for(db: Session, profile: Profile, spec: dict, user_settings: dict, qr: QRCode | None, *,
                     use_published: bool) -> dict:
    if use_published:
        if not profile.published_version_id:
            raise HTTPException(409, "The profile has no approved version")
        content = db.get(ProfileVersion, profile.published_version_id).content
    else:
        content = build_content(db, profile)
    data = filter_content(content, profile.rules(), "public")  # cards carry only publicly visible fields
    brand = None
    company = db.get(Company, profile.company_id) if profile.company_id else None
    if company and spec.get("use_company_brand"):
        brand = {"primary_color": company.brand_primary, "accent_color": company.brand_accent}
    if spec.get("locked"):  # client-approved layout: style settings cannot change it
        brand, user_settings = None, {}
    settings = tpl.resolve_settings(spec.get("defaults"), brand, user_settings)
    if not get_setting(db, "branding", DEFAULT_BRANDING).get("allow_hide_brand"):
        settings["show_brand"] = True
    logo_id = (data.get("visiting") or {}).get("business_logo_asset_id") or (company.logo_asset_id if company else None)
    images = {"photo": _img(db, data.get("photo_asset_id")), "logo": _img(db, logo_id)}
    pp = get_setting(db, "print_profile", DEFAULT_PRINT_PROFILE)
    qr_url = qrsvc.url_for(qr) if qr else "https://example.invalid/q/no-active-qr"
    layout = tpl.build_layout(spec, card_data(data, qr_url.split("://", 1)[-1]), settings, images, qr_url,
                              safe_mm=pp["safe_mm"], bleed_mm=pp["bleed_mm"])
    layout["color_mode"] = pp["color_mode"]
    if not qr or qr.status != QRStatus.ACTIVE:
        layout["warnings"].insert(0, "No active QR code: create or reactivate one before ordering")
    elif problem := qrsvc.url_problem(qr_url):
        layout["warnings"].insert(0, f"{problem}. Fine for testing; never print production cards with it")
    if not use_published and profile.status != "approved":
        layout["warnings"].insert(0, "Preview uses unapproved profile content")
    return layout


def revoke_stale_approvals(db: Session, profile: Profile, actor) -> list[CardDesign]:
    """After a privacy change, re-render approved designs from the published profile. Any design whose frozen
    layout no longer matches (e.g. it shows a field that is now hidden) loses its approval, so the old content can
    no longer be ordered or printed. Snapshots of already-paid orders are immutable and unaffected."""
    import json

    from app.models import ReviewStatus
    from app.services.audit import audit

    changed = []
    designs = db.scalars(select(CardDesign).where(CardDesign.profile_id == profile.id,
                                                  CardDesign.status == ReviewStatus.APPROVED))
    for d in designs:
        fresh = design_layout(db, d, use_published=True)
        old = d.approved_layout or {}
        if any(json.dumps(fresh.get(k), sort_keys=True) != json.dumps(old.get(k), sort_keys=True)
               for k in ("front", "back")):
            d.status, d.approved_layout, d.approved_at = ReviewStatus.CHANGES_REQUESTED, None, None
            d.version += 1
            d.review_remarks = "Privacy settings changed. Review the card and submit it again."
            audit(db, actor, "design.approval_revoked_privacy", "design", d.id)
            changed.append(d)
    return changed


def design_layout(db: Session, design: CardDesign, *, use_published: bool) -> dict:
    profile = db.get(Profile, design.profile_id)
    qr = db.get(QRCode, design.qr_code_id) if design.qr_code_id else default_qr(db, profile)
    return build_layout_for(db, profile, design.template_version.spec, design.settings, qr,
                            use_published=use_published)


def asset_ids(layout: dict) -> set[str]:
    return {el["asset_id"] for s in ("front", "back") for el in layout[s]["elements"] if el["type"] == "image"}


def with_signed_assets(db: Session, layout: dict) -> dict:
    """Attach short-lived URLs for preview rendering. Never stored."""
    urls = {}
    for aid in asset_ids(layout):
        a = db.get(MediaAsset, uuid.UUID(aid))
        if a:
            urls[aid] = storage.signed_url(a.id, a.storage_key, a.mime)
    return {**layout, "asset_urls": urls}


def loader_for(db: Session, layout: dict) -> pdfsvc.AssetLoader:
    keys = {}
    for aid in asset_ids(layout):
        a = db.get(MediaAsset, uuid.UUID(aid))
        if a:
            keys[aid] = a.storage_key
    return pdfsvc.default_loader(keys)


def qr_scan_check(db: Session, layout: dict) -> dict:
    """Render the card exactly as the PDF prints it, rasterise at 300 DPI and decode it with an independent decoder
    (zxing-cpp). `pass` only when every QR found decodes to the layout's resolver URL."""
    try:
        import zxingcpp
    except ImportError:  # pragma: no cover - optional at runtime
        return {"status": "unavailable", "detail": "QR decoder not installed", "expected": layout.get("qr_url")}
    pdf = pdfsvc.render_card(layout, loader_for(db, layout), bleed=False)
    front, back = pdfsvc.render_png(pdf, 300)
    import io

    from PIL import Image
    found = {}
    for name, png in (("front", front), ("back", back)):
        if any(el["type"] == "qr" for el in layout[name]["elements"]):
            found[name] = [r.text for r in zxingcpp.read_barcodes(Image.open(io.BytesIO(png)).convert("L"))]
    expected = layout.get("qr_url")
    ok = bool(found) and all(v == [expected] for v in found.values())
    return {"status": "pass" if ok else "fail", "expected": expected, "decoded": found,
            "detail": "QR decodes to the profile resolver URL" if ok else
            "The printed QR did not decode to the resolver URL: use the Standard or Gold panel QR, a larger code or "
            "higher contrast"}
