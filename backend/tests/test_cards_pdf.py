"""Print output evidence: CR80 geometry, bleed boxes, embedded fonts, 300 DPI raster and scannable QR codes."""
import io

import pypdfium2
import pytest
import zxingcpp
from pypdf import PdfReader

from app.services import pdf as pdfsvc
from app.services import templates as tpl
from app.services.template_specs import SAMPLE_DATA, SPECS
from tests.conftest import API, RESUME, approved_design, approved_profile, png_bytes

MM = 72 / 25.4
QR_URL = "https://id.sofzenix.test/q/AbCdEfGhIjKlMnOpQrStUv"


def _layout(code: str) -> dict:
    meta = SPECS[code]
    spec = meta["spec"]
    return tpl.build_layout(spec, SAMPLE_DATA[meta["type"]], tpl.resolve_settings(spec.get("defaults"), None, None),
                            {"photo": None, "logo": None}, QR_URL)


def _decode(pdf_bytes: bytes, page: int, dpi: int = 300) -> list[str]:
    img = pypdfium2.PdfDocument(pdf_bytes)[page].render(scale=dpi / 72).to_pil()
    return [r.text for r in zxingcpp.read_barcodes(img)]


@pytest.mark.parametrize("code", sorted(SPECS))
def test_every_template_validates_and_is_scannable(code):
    meta = SPECS[code]
    assert tpl.validate_spec(meta["spec"]) == []
    lay = _layout(code)
    assert lay["warnings"] == [], lay["warnings"]
    w, h = (85.60, 53.98) if meta["orientation"] == "landscape" else (53.98, 85.60)
    assert (lay["width_mm"], lay["height_mm"]) == (w, h)
    pdf = pdfsvc.render_card(lay, lambda _id: None, bleed=False)
    reader = PdfReader(io.BytesIO(pdf))
    assert len(reader.pages) == 2
    box = reader.pages[0].mediabox
    assert abs(float(box.width) - w * MM) < 0.01 and abs(float(box.height) - h * MM) < 0.01
    found = _decode(pdf, 0) + _decode(pdf, 1)
    assert QR_URL in found, f"{code}: QR not decodable at 300 DPI"
    # brand appears on the card
    text = " ".join(" ".join(p.extract_text() for p in reader.pages).split()).lower()
    if code.startswith("original"):  # the client's card keeps its authorised "powered by ZOZO" lockup
        assert "powered by" in text and "zozo" in text.replace(" ", "")
    else:
        assert tpl.BRAND_TEXT.lower() in text


def test_bleed_pdf_boxes_and_fonts_embedded():
    lay = _layout("classic")
    pdf = pdfsvc.render_card(lay, lambda _id: None, bleed=True)
    page = PdfReader(io.BytesIO(pdf)).pages[0]
    b = lay["bleed_mm"]
    assert abs(float(page.mediabox.width) - (85.60 + 2 * b) * MM) < 0.01
    assert abs(float(page.trimbox.left) - b * MM) < 0.01 and abs(float(page.trimbox.width) - 85.60 * MM) < 0.01
    fonts = page["/Resources"]["/Font"]
    for f in fonts.values():
        f = f.get_object()
        desc = f.get("/FontDescriptor") or f["/DescendantFonts"][0].get_object()["/FontDescriptor"]
        assert "/FontFile2" in desc.get_object(), f"font {f['/BaseFont']} not embedded"


def test_sheet_imposition_and_png_300dpi():
    lay = _layout("vertical")
    sheet = PdfReader(io.BytesIO(pdfsvc.render_sheet(lay, lambda _id: None)))
    assert len(sheet.pages) == 2 and round(float(sheet.pages[0].mediabox.width)) == 595
    card = pdfsvc.render_card(lay, lambda _id: None, bleed=False)
    front, _ = pdfsvc.render_png(card, 300)
    from PIL import Image
    im = Image.open(io.BytesIO(front))
    assert abs(im.width - round(53.98 / 25.4 * 300)) <= 1 and abs(im.height - round(85.60 / 25.4 * 300)) <= 1


def test_cmyk_mode_renders():
    lay = _layout("modern")
    pdf = pdfsvc.render_card(lay, lambda _id: None, bleed=True, color_mode="cmyk")
    assert QR_URL in _decode(pdf, 0) + _decode(pdf, 1)


def test_long_name_shrinks_instead_of_overflowing():
    meta = SPECS["classic"]
    data = {**SAMPLE_DATA["visiting"], "display_name": "Venkata Subramanian Lakshminarayanan Iyer-Krishnamurthy"}
    lay = tpl.build_layout(meta["spec"], data, tpl.resolve_settings(None, None, None), {}, QR_URL)
    name = next(e for e in lay["front"]["elements"] if e["type"] == "text" and "Venkata" in e["text"])
    w = lay["width_mm"]
    assert name["x"] + tpl.text_width(name["text"], name["font"], name["size"]) <= w - lay["safe_mm"] + 0.01 \
        or name["align"] != "left"
    assert name["size"] >= tpl.MIN_TEXT_PT


def test_low_resolution_photo_warns():
    meta = SPECS["classic"]
    lay = tpl.build_layout(meta["spec"], SAMPLE_DATA["visiting"], tpl.resolve_settings(None, None, None),
                           {"photo": {"id": "x", "width": 60, "height": 60}, "logo": None}, QR_URL)
    assert any("300 DPI" in w or "resolution" in w.lower() for w in lay["warnings"]), lay["warnings"]


def test_design_flow_proof_and_immutability(client, make_user, admin):
    u = make_user()
    photo = client.post(f"{API}/media", data={"kind": "photo"}, files={"file": ("p.png", png_bytes(900, 900), "image/png")},
                        headers=u.headers).json()
    p = approved_profile(client, u, admin, **RESUME, photo_asset_id=photo["id"])
    tid = next(t["id"] for t in client.get(f"{API}/templates", params={"type": "resume"}).json()
               if t["code"] == "resume_portrait")
    vtid = next(t["id"] for t in client.get(f"{API}/templates", params={"type": "visiting"}).json())
    r = client.post(f"{API}/designs", json={"profile_id": p["id"], "template_id": vtid}, headers=u.headers)
    assert r.status_code == 422  # template type must match profile type
    d = client.post(f"{API}/designs", json={"profile_id": p["id"], "template_id": tid,
                                            "settings": {"accent_color": "#0F766E", "bogus": 1}},
                    headers=u.headers).json()
    assert d["settings"] == {"accent_color": "#0f766e"} and d["layout"]["orientation"] == "portrait"
    proof = client.get(f"{API}/designs/{d['id']}/proof", headers=u.headers)
    assert proof.status_code == 200 and proof.headers["content-type"] == "application/pdf"
    assert "PROOF" in "".join(pg.extract_text() for pg in PdfReader(io.BytesIO(proof.content)).pages)
    client.post(f"{API}/designs/{d['id']}/submit", headers=u.headers)
    assert client.patch(f"{API}/designs/{d['id']}", json={"name": "x"}, headers=u.headers).status_code == 409
    approved = client.post(f"{API}/admin/designs/{d['id']}/review", json={"decision": "approved"},
                           headers=admin.headers).json()
    assert approved["orderable"]
    # editing an approved design starts a new version and makes it non-orderable until re-approved
    r = client.patch(f"{API}/designs/{d['id']}", json={"settings": {"accent_color": "#b91c1c"}}, headers=u.headers)
    assert r.json()["version"] == 2 and not r.json()["orderable"] and r.json()["status"] == "draft"


def test_design_requires_approved_profile(client, make_user):
    u = make_user()
    p = client.post(f"{API}/profiles", json={"type": "visiting", "display_name": "No Approval", "title": "X",
                                             "email": "a@example.com"}, headers=u.headers).json()
    tid = client.get(f"{API}/templates", params={"type": "visiting"}).json()[0]["id"]
    d = client.post(f"{API}/designs", json={"profile_id": p["id"], "template_id": tid}, headers=u.headers).json()
    assert "unapproved" in d["layout"]["warnings"][0]
    assert client.post(f"{API}/designs/{d['id']}/submit", headers=u.headers).status_code == 409


def test_printed_card_uses_published_content_only(client, make_user, admin):
    u = make_user()
    p = approved_profile(client, u, admin)
    design = approved_design(client, u, admin, p["id"])
    client.patch(f"{API}/profiles/{p['id']}", json={"display_name": "Unapproved Name"}, headers=u.headers)
    lay = client.get(f"{API}/admin/designs/{design['id']}", headers=admin.headers).json()["layout"]
    texts = " ".join(e.get("text", "") for s in ("front", "back") for e in lay[s]["elements"])
    assert "Priya Sharma" in texts and "Unapproved" not in texts


def test_templates_catalogue(client):
    ts = client.get(f"{API}/templates").json()
    assert len(ts) == 14  # ten launch templates + the two Sofzenix Signature (client reference) templates
    assert sum(t["type"] == "visiting" for t in ts) == 7 and sum(t["type"] == "resume" for t in ts) == 7
    sig = {t["code"]: t for t in ts if t["code"].startswith("signature")}
    assert set(sig) == {"signature", "signature_resume"} and all(t["premium"] and t["supports_align"] for t in sig.values())
    assert sig["signature"]["name"] == "Sofzenix Signature Black & Gold" and ts[0]["code"] == "original"
    assert {t["orientation"] for t in ts} == {"landscape", "portrait"}
    sample = client.get(f"{API}/templates/{ts[0]['id']}/sample").json()
    assert sample["front"]["elements"] and sample["qr_url"].startswith("https://")
    assert client.get(f"{API}/fonts/Poppins-Regular.ttf").status_code == 200
    assert client.get(f"{API}/fonts/..%2Fsecret").status_code == 404


def _texts(layout: dict) -> str:
    return " ".join(str(el.get("text", "")) for k in ("front", "back") for el in layout[k]["elements"])


def test_restrictive_privacy_change_revokes_card_approval_and_blocks_stale_orders(client, make_user, admin):
    from tests.conftest import new_order
    u = make_user()
    p = approved_profile(client, u, admin)  # visiting profile with phone
    d = approved_design(client, u, admin, p["id"])
    full = client.get(f"{API}/designs/{d['id']}", headers=u.headers).json()
    assert "98765" in _texts(full["layout"])
    order = new_order(client, u, d["id"])  # unpaid order holding the old snapshot
    # a change that does not touch the card keeps the approval
    r = client.patch(f"{API}/profiles/{p['id']}/privacy", json={"rules": {"education": "hidden"}}, headers=u.headers)
    assert r.json()["designs_needing_review"] == []
    # hiding the phone printed on the card revokes the approval
    r = client.patch(f"{API}/profiles/{p['id']}/privacy", json={"rules": {"phone": "hidden"}}, headers=u.headers)
    assert r.json()["designs_needing_review"] == [d["id"]]
    after = client.get(f"{API}/designs/{d['id']}", headers=u.headers).json()
    assert after["status"] == "changes_requested" and "98765" not in _texts(after["layout"])
    r = client.post(f"{API}/payments/create-order", json={"order_id": order["id"]}, headers=u.headers)
    assert r.status_code == 409
    # and the new layout never contains the hidden phone, nor the public vCard
    assert "98765" not in client.get(f"{API}/public/profiles/{p['slug']}/vcard").text
