"""Client reference design: Sofzenix Signature Black & Gold PVC cards, the QR scanning workflow end to end, the
black & gold digital page theme, and the designer controls. Print files are verified from the generated PDF
(pypdf geometry, pdfium raster, zxing-cpp decoding), not from the on-screen preview."""
import io
from urllib.parse import urlparse

import pypdfium2
import pytest
import zxingcpp
from PIL import Image
from pypdf import PdfReader

from app.core.config import Settings
from app.services import qr as qrsvc
from app.services import templates as tpl
from app.services.pdf import render_card
from app.services.template_specs import SIG_GOLD, SPECS
from tests.conftest import API, approve_profile, approved_design, approved_profile, create_profile, png_bytes

MM = 72 / 25.4
MAHESH = {"display_name": "Gorantla Mahesh", "title": "Director & CEO", "company": "Sofzenix IT Solutions LLP"}
URL = "https://cards.sofzenix.com/q/AbCdEfGhIjKlMnOpQrStUv"


def _layout(code="signature", data=None, **settings):
    spec = SPECS[code]["spec"]
    return tpl.build_layout(spec, data or MAHESH, tpl.resolve_settings(spec["defaults"], None, settings), {}, URL)


def _decode_pdf(pdf: bytes, page: int) -> list[str]:
    im = pypdfium2.PdfDocument(pdf)[page].render(scale=300 / 72).to_pil().convert("L")
    return [r.text for r in zxingcpp.read_barcodes(im)]


def _texts(side) -> list[dict]:
    return [e for e in side["elements"] if e["type"] == "text"]


def _block_centre(texts) -> float:
    """Optical block centre: cap top of the first line to the baseline of the last (as measured on the card)."""
    return (texts[0]["y"] - tpl.cap_height(texts[0]["font"], texts[0]["size"]) + texts[-1]["y"]) / 2


def _brand(lay) -> str:
    """The back's lockup text, e.g. 'powered by Sofzenix' or, on the client's original card, 'powered by ZOZO'."""
    parts = [e["text"] for e in _texts(lay["back"]) if e["text"] in ("powered by", "Sofzenix", "Powered by Sofzenix")
             or e["text"] in "ZO" and e["y"] > 45]
    return " ".join(parts).replace("Z O Z O", "ZOZO")


# ------------------------------------------------------------------ template geometry and content
@pytest.mark.parametrize("code", ["signature", "signature_resume"])
def test_signature_front_is_centred_black_and_gold(code):
    lay = _layout(code)
    assert lay["orientation"] == "landscape" and (lay["width_mm"], lay["height_mm"]) == (85.6, 53.98)
    front, back = lay["front"], lay["back"]
    assert front["background"] == back["background"] == "#0b0b0c"
    texts = _texts(front)
    assert [t["text"] for t in texts] == ["Gorantla Mahesh", "Director & CEO", "Sofzenix IT Solutions LLP"]
    assert all(t["align"] == "center" and t["x"] == pytest.approx(85.6 / 2) for t in texts)
    assert all(t["color"] == SIG_GOLD for t in texts)
    # as on the reference card: big condensed name, then the company set larger than the designation
    assert texts[0]["size"] > texts[2]["size"] > texts[1]["size"]
    assert [t["font"] for t in texts] == ["fjalla-bold", "inter-bold", "inter-bold"]
    assert abs(_block_centre(texts) - 25.7) < 0.05
    # nothing else on the front (minimal design): no rects, images or QR
    assert {e["type"] for e in front["elements"]} == {"text"}
    assert lay["warnings"] == []


def test_signature_back_has_large_centred_qr_and_bottom_left_brand():
    back = _layout()["back"]
    qr = next(e for e in back["elements"] if e["type"] == "qr")
    assert qr["size"] >= 30 and abs(qr["x"] + qr["size"] / 2 - 85.6 / 2) < 0.01
    assert abs(qr["y"] + qr["size"] / 2 - 53.98 / 2) < 0.01
    assert qr["quiet"] == 4 and qrsvc.module_size_mm(qr["rows"], qr["size"]) >= qrsvc.MIN_MODULE_MM
    lead, mark = (next(e for e in _texts(back) if e["text"] == t) for t in ("powered by", "Sofzenix"))
    assert lead["x"] == mark["x"] < 10 and mark["y"] > lead["y"] > 53.98 - 9 and mark["align"] == "left"
    assert mark["size"] > lead["size"]
    assert not any("ZOZO" in e.get("text", "") for e in back["elements"])


def test_company_is_optional_and_block_recentres():
    lay = _layout(data={"display_name": "Rohan Iyer", "title": "Senior Software Engineer"})
    texts = _texts(lay["front"])
    assert [t["text"] for t in texts] == ["Rohan Iyer", "Senior Software Engineer"]
    assert abs(_block_centre(texts) - 25.7) < 0.05


# Measured on the client's reference photographs (kept outside the public repository), mm. Tolerances allow for photo
# perspective. The test uses a fictional name and title chosen to render at the same widths as the photographed lines
# (within 1.5%), so the measured baselines, cap heights and widths still apply unchanged.
REF_FRONT = {"Gorantla Mahesh": {"baseline": 24.0, "cap": 5.3, "width": 39.9},
             "Director & CEO": {"baseline": 28.7, "cap": 2.1, "width": 19.7},
             "Sofzenix IT Solutions LLP": {"baseline": 32.5, "cap": 2.6, "width": 38.9}}


def test_signature_matches_the_client_reference_geometry():
    lay = _layout()
    for t in _texts(lay["front"]):
        ref = REF_FRONT[t["text"]]
        assert abs(t["y"] - ref["baseline"]) < 0.4, t
        assert abs(tpl.cap_height(t["font"], t["size"]) - ref["cap"]) < 0.35, t
        assert abs(tpl.text_width(t["text"], t["font"], t["size"]) - ref["width"]) / ref["width"] < 0.06, t
        assert t["x"] == pytest.approx(85.6 / 2)
    for style in ("gold_panel", "gold_on_black", "standard"):
        back = _layout(qr_style=style)["back"]
        qr = next(e for e in back["elements"] if e["type"] == "qr")
        symbol = qrsvc.module_size_mm(qr["rows"], qr["size"]) * len(qr["rows"])
        assert abs(symbol - 29.2) < 0.01  # reference code is ~29 mm square, centred
        assert qr["x"] + qr["size"] / 2 == pytest.approx(85.6 / 2) and qr["y"] + qr["size"] / 2 == pytest.approx(26.99)
        panels = [e for e in back["elements"] if e["type"] == "rect"]
        assert bool(panels) is (style != "gold_on_black")  # reference style: gold modules straight on black
    lead, mark = (next(e for e in _texts(back) if e["text"] == t) for t in ("powered by", "Sofzenix"))
    assert (lead["y"], mark["y"]) == (pytest.approx(46.3), pytest.approx(50.1)) and lead["x"] >= 3.0  # safe zone
    assert "ZOZO" not in " ".join(e.get("text", "") for e in back["elements"])


def test_name_font_is_a_separate_setting():
    texts = _texts(_layout(name_font="poppins", font_family="vera")["front"])
    assert [t["font"] for t in texts] == ["poppins-bold", "vera-bold", "vera-bold"]
    same = _texts(_layout(name_font="", font_family="crimson")["front"])
    assert {t["font"] for t in same} == {"crimson-bold"}
    assert tpl.resolve_settings({}, None, {"name_font": "comic"})["name_font"] == ""


def test_long_names_shrink_then_truncate_inside_the_safe_zone():
    data = {"display_name": "Venkata Subrahmanya Lakshminarasimha Gorantla Mahesh Kumar Reddy",
            "title": "Founder, Chief Executive Officer and Principal Solutions Architect",
            "company": "Sofzenix Information Technology Consulting and Solutions Limited Liability Partnership"}
    lay = _layout(data=data)
    for t in _texts(lay["front"]):
        width = tpl.text_width(t["text"], t["font"], t["size"])
        assert width <= 72 + 0.01 and t["x"] - width / 2 >= 3.0  # inside max width and safe zone
    name = _texts(lay["front"])[0]
    assert name["size"] < 17.5
    assert not any("safe zone" in w for w in lay["warnings"])


def test_text_scale_and_alignment_settings():
    big = _texts(_layout(text_scale=1.2)["front"])[1]
    assert big["size"] == pytest.approx(7.7 * 1.2)
    left = _texts(_layout(text_align="left")["front"])
    assert all(t["align"] == "left" and t["x"] == 8.0 for t in left)
    clamped = tpl.resolve_settings({}, None, {"text_scale": 9, "text_align": "diagonal", "qr_style": "rainbow"})
    assert clamped["text_scale"] == 1.3 and clamped["text_align"] == "" and clamped["qr_style"] == "standard"


# ------------------------------------------------------------------ QR colour options and print files
@pytest.mark.parametrize("style,inverted", [("gold_panel", False), ("standard", False), ("gold_on_black", True)])
def test_qr_styles_decode_from_the_generated_pdf(style, inverted):
    lay = _layout(qr_style=style)
    qr = next(e for e in lay["back"]["elements"] if e["type"] == "qr")
    assert tpl.contrast(qr["dark"], qr["light"]) >= tpl.QR_MIN_CONTRAST
    assert any("inverted" in w for w in lay["notices"]) is inverted and lay["warnings"] == []
    pdf = render_card(lay, lambda _id: None, bleed=False)
    assert _decode_pdf(pdf, 1) == [URL]


def test_low_contrast_qr_colours_are_flagged():
    lay = _layout(qr_style="gold_panel", accent_color="#3a3a3a")
    assert any("QR contrast" in w for w in lay["warnings"])


def test_print_pdf_is_cr80_double_sided_with_bleed_and_embedded_fonts():
    lay = _layout()
    trim = PdfReader(io.BytesIO(render_card(lay, lambda _id: None, bleed=False)))
    assert len(trim.pages) == 2
    for page in trim.pages:
        assert abs(float(page.mediabox.width) - 85.60 * MM) < 0.01
        assert abs(float(page.mediabox.height) - 53.98 * MM) < 0.01
    bleed = PdfReader(io.BytesIO(render_card({**lay, "bleed_mm": 2.0}, lambda _id: None, bleed=True))).pages[0]
    assert abs(float(bleed.mediabox.width) - 89.60 * MM) < 0.01 and abs(float(bleed.trimbox.left) - 2 * MM) < 0.01
    fonts = bleed["/Resources"]["/Font"]
    assert fonts and all("/FontFile2" in (f.get_object().get("/FontDescriptor") or f.get_object()["/DescendantFonts"][0]
                                          .get_object()["/FontDescriptor"]).get_object() for f in fonts.values())


def test_cmyk_print_keeps_gold_panel_qr_scannable():
    lay = {**_layout(), "color_mode": "cmyk"}
    assert _decode_pdf(render_card(lay, lambda _id: None, bleed=False, color_mode="cmyk"), 1) == [URL]


# ------------------------------------------------------------------ the client workflow, end to end
def test_scan_workflow_profile_to_printed_card_to_public_page(client, make_user, admin):
    owner = make_user()
    # 1-4: create, enter details, submit, approve/publish
    prof = approved_profile(client, owner, admin, display_name="Gorantla Mahesh", title="Director & CEO",
                            phone="+91 90000 00001")
    client.put(f"{API}/profiles/{prof['id']}/visiting-card", json={"business_name": "Sofzenix IT Solutions LLP"},
               headers=owner.headers)
    prof = approve_profile(client, owner, admin, prof["id"])
    # 5: a permanent QR exists from creation
    qr = client.get(f"{API}/profiles/{prof['id']}/qr-codes", headers=owner.headers).json()[0]
    assert qr["url"] == qrsvc.resolver_url(qr["token"]) and "Mahesh" not in qr["url"]
    # 6-8: pick the Signature template; front and QR populate automatically
    d = approved_design(client, owner, admin, prof["id"], code="signature")
    lay = client.get(f"{API}/designs/{d['id']}", headers=owner.headers).json()["layout"]
    assert [t["text"] for t in _texts(lay["front"])] == ["Gorantla Mahesh", "Director & CEO",
                                                         "Sofzenix IT Solutions LLP"]
    assert lay["qr_url"] == qr["url"]
    check = client.post(f"{API}/designs/{d['id']}/qr-check", json={}, headers=owner.headers).json()
    assert check["status"] == "pass" and check["decoded"] == {"back": [qr["url"]]}
    # 9: print-ready PDF + 300 DPI PNGs of the approved design
    pdf = client.get(f"{API}/designs/{d['id']}/export", params={"kind": "print_pdf"}, headers=owner.headers)
    assert pdf.status_code == 200 and pdf.headers["content-type"] == "application/pdf"
    pages = PdfReader(io.BytesIO(pdf.content)).pages
    assert len(pages) == 2 and abs(float(pages[0].mediabox.width) - 85.60 * MM) < 0.01
    back_png = client.get(f"{API}/designs/{d['id']}/export", params={"kind": "png_back"}, headers=owner.headers)
    im = Image.open(io.BytesIO(back_png.content))
    assert abs(im.width - round(85.60 / 25.4 * 300)) <= 1
    # 10: scan the printed card (independent decoder on the exported print file)
    (scanned,) = _decode_pdf(pdf.content, 1)
    token = urlparse(scanned).path.removeprefix("/q/")
    # 11: the resolver opens the published card, anonymously
    client.cookies.clear()
    res = client.get(f"{API}/public/qr/{token}").json()
    assert res == {"result": "ok", "slug": prof["slug"], "path": f"/p/{prof['slug']}?src=qr"}
    page = client.get(f"{API}/public/profiles/{prof['slug']}", params={"src": "qr"})
    assert page.status_code == 200 and page.json()["content"]["display_name"] == "Gorantla Mahesh"
    # 12: contact interaction: the vCard
    vcf = client.get(f"{API}/public/profiles/{prof['slug']}/vcard").text
    assert "FN:Gorantla Mahesh" in vcf and "TEL" in vcf and "ORG:Sofzenix IT Solutions LLP" in vcf


def test_qr_stays_the_same_after_profile_updates(client, make_user, admin):
    owner = make_user()
    prof = approved_profile(client, owner, admin)
    before = client.get(f"{API}/profiles/{prof['id']}/qr-codes", headers=owner.headers).json()
    client.patch(f"{API}/profiles/{prof['id']}", json={"title": "Chief Design Officer", "location": "Pune"},
                 headers=owner.headers)
    approve_profile(client, owner, admin, prof["id"])
    after = client.get(f"{API}/profiles/{prof['id']}/qr-codes", headers=owner.headers).json()
    assert [(q["token"], q["url"]) for q in before] == [(q["token"], q["url"]) for q in after]
    d = approved_design(client, owner, admin, prof["id"], code="signature")
    assert client.get(f"{API}/designs/{d['id']}", headers=owner.headers).json()["layout"]["qr_url"] == before[0]["url"]


def test_export_needs_an_approved_design_and_ownership(client, make_user, admin):
    owner = make_user()
    prof = approved_profile(client, owner, admin)
    tid = next(t["id"] for t in client.get(f"{API}/templates").json() if t["code"] == "signature")
    d = client.post(f"{API}/designs", json={"profile_id": prof["id"], "template_id": tid}, headers=owner.headers).json()
    assert client.get(f"{API}/designs/{d['id']}/export", headers=owner.headers).status_code == 409
    other = make_user()
    assert client.get(f"{API}/designs/{d['id']}/export", headers=other.headers).status_code == 404
    assert client.post(f"{API}/designs/{d['id']}/qr-check", json={}, headers=other.headers).status_code == 404


def test_branding_can_only_be_hidden_when_the_platform_allows_it(client, make_user, admin):
    owner = make_user()
    prof = approved_profile(client, owner, admin)
    d = approved_design(client, owner, admin, prof["id"], code="signature", settings={"show_brand": False})
    lay = client.get(f"{API}/designs/{d['id']}", headers=owner.headers).json()
    assert _brand(lay["layout"]) == "powered by Sofzenix" and lay["brand_optional"] is False
    assert client.put(f"{API}/admin/settings/branding", json={"allow_hide_brand": True},
                      headers=admin.headers).status_code == 200
    preview = client.get(f"{API}/designs/{d['id']}/layout", params={"settings": '{"show_brand": false}'},
                         headers=owner.headers).json()
    assert _brand(preview) == ""
    assert client.put(f"{API}/admin/settings/branding", json={"allow_hide_brand": "yes"},
                      headers=admin.headers).status_code == 422


# ------------------------------------------------------------------ QR URLs: LAN testing vs production
@pytest.mark.parametrize("url,ok", [
    ("https://cards.sofzenix.com/q/x", True), ("http://cards.sofzenix.com/q/x", False),
    ("https://localhost:3000/q/x", False), ("http://192.168.1.20:3000/q/x", False),
    ("https://192.168.1.20/q/x", False), ("https://id.sofzenix.test/q/x", False), ("https://pc.local/q/x", False),
])
def test_url_problem_detects_non_permanent_addresses(url, ok):
    assert (qrsvc.url_problem(url) is None) is ok


def test_production_refuses_a_lan_or_ip_public_url():
    s = Settings(app_env="production", public_web_url="https://192.168.1.20")
    assert any("permanent domain" in x for x in s.production_problems())


def test_layout_warns_when_the_qr_is_not_on_the_permanent_domain(client, make_user, admin):
    # the test suite's PUBLIC_WEB_URL is https://id.sofzenix.test, i.e. a test host
    owner = make_user()
    prof = approved_profile(client, owner, admin)
    d = approved_design(client, owner, admin, prof["id"], code="signature")
    warnings = client.get(f"{API}/designs/{d['id']}", headers=owner.headers).json()["layout"]["warnings"]
    assert any("never print production cards" in w for w in warnings)


def test_production_blocks_approving_cards_with_a_test_qr_url(client, make_user, admin, monkeypatch):
    owner = make_user()
    prof = approved_profile(client, owner, admin)
    tid = next(t["id"] for t in client.get(f"{API}/templates").json() if t["code"] == "signature")
    d = client.post(f"{API}/designs", json={"profile_id": prof["id"], "template_id": tid}, headers=owner.headers).json()
    assert client.post(f"{API}/designs/{d['id']}/submit", headers=owner.headers).status_code == 200
    from app.core import config
    monkeypatch.setattr(config.Settings, "is_production", property(lambda self: True))
    r = client.post(f"{API}/admin/designs/{d['id']}/review", json={"decision": "approved"}, headers=admin.headers)
    assert r.status_code == 409 and "test host" in r.json()["detail"]


# ------------------------------------------------------------------ digital page theme and cover
def test_theme_and_cover_publish_through_approval_and_respect_privacy(client, make_user, admin):
    owner = make_user()
    prof = approved_profile(client, owner, admin)
    up = client.post(f"{API}/media", data={"kind": "cover"}, files={"file": ("c.png", png_bytes(1600, 600), "image/png")},
                     headers=owner.headers)
    assert up.status_code == 201, up.text
    r = client.patch(f"{API}/profiles/{prof['id']}", json={"theme": "signature", "cover_asset_id": up.json()["id"]},
                     headers=owner.headers).json()
    assert r["cover_url"] and r["has_unpublished_changes"]
    pub = client.get(f"{API}/public/profiles/{prof['slug']}").json()
    assert pub["content"]["theme"] == "classic" and pub["cover_url"] is None  # not approved yet
    approve_profile(client, owner, admin, prof["id"])
    pub = client.get(f"{API}/public/profiles/{prof['slug']}").json()
    assert pub["content"]["theme"] == "signature" and pub["cover_url"]
    client.patch(f"{API}/profiles/{prof['id']}/privacy", json={"rules": {"photo": "hidden"}}, headers=owner.headers)
    assert client.get(f"{API}/public/profiles/{prof['slug']}").json()["cover_url"] is None
    assert client.patch(f"{API}/profiles/{prof['id']}", json={"theme": "neon"}, headers=owner.headers).status_code == 422


def test_vcard_without_contact_details_invents_nothing(client, make_user, admin):
    owner = make_user()
    prof = create_profile(client, owner, display_name="Gorantla Mahesh", title="Director & CEO",
                          phone="+91 90000 00002")
    client.patch(f"{API}/profiles/{prof['id']}/privacy", json={"rules": {"phone": "hidden", "email": "hidden"}},
                 headers=owner.headers)
    approve_profile(client, owner, admin, prof["id"])
    vcf = client.get(f"{API}/public/profiles/{prof['slug']}/vcard").text
    assert "FN:Gorantla Mahesh" in vcf and "TEL" not in vcf and "EMAIL" not in vcf and "90000" not in vcf


def test_demo_seed_creates_the_client_demonstration(client):
    from app.db.session import SessionLocal
    from app.models import CardDesign, Profile
    from app.seed import seed
    seed(demo=True)
    with SessionLocal() as db:
        from sqlalchemy import select
        sat = db.scalar(select(Profile).where(Profile.slug == "gorantla-mahesh"))
        assert sat.theme == "signature" and sat.status == "approved" and sat.email is None and sat.phone is None
        d = db.scalar(select(CardDesign).where(CardDesign.profile_id == sat.id))
        assert d.status == "approved"
        texts = [e["text"] for e in d.approved_layout["front"]["elements"] if e["type"] == "text"]
        assert texts == ["Gorantla Mahesh", "Director & CEO", "Sofzenix IT Solutions LLP"]
        roh = db.scalar(select(Profile).where(Profile.slug == "rohan-iyer-demo06"))
        assert roh.type == "resume" and roh.status == "approved"
    res = client.get(f"{API}/public/profiles/gorantla-mahesh").json()
    assert res["content"]["visiting"]["business_name"] == "Sofzenix IT Solutions LLP"
    resume = client.get(f"{API}/public/profiles/rohan-iyer-demo06/resume")
    assert resume.status_code == 200 and resume.content.startswith(b"%PDF")


# ------------------------------------------------------------------ client-required "Original Black & Gold PVC Card"
@pytest.mark.parametrize("code", ["original", "original_resume"])
def test_original_card_reproduces_the_reference_layout(code):
    lay = _layout(code)
    front, back = lay["front"], lay["back"]
    assert front["background"] == back["background"] == "#0b0b0c"
    # front: exactly the three reference lines, nothing else (no photo, logo, border, contacts or extra text)
    assert [e["type"] for e in front["elements"]] == ["text"] * 3
    for t in _texts(front):
        ref = REF_FRONT[t["text"]]
        assert abs(t["y"] - ref["baseline"]) < 0.4 and t["x"] == pytest.approx(85.6 / 2) and t["color"] == SIG_GOLD
    # back: gold modules straight on black (no panel), centred ~29.2 mm code, "powered by ZOZO" bottom left
    assert {e["type"] for e in back["elements"]} == {"qr", "text", "poly"}
    qr = next(e for e in back["elements"] if e["type"] == "qr")
    assert (qr["dark"], qr["light"]) == (SIG_GOLD, "#0b0b0c")
    assert abs(qrsvc.module_size_mm(qr["rows"], qr["size"]) * len(qr["rows"]) - 29.2) < 0.01
    lead, *letters = _texts(back)
    assert (lead["text"], lead["x"], lead["y"]) == ("powered by", 3.2, pytest.approx(46.3))
    assert "".join(t["text"] for t in letters) == "ZOZO" and {t["y"] for t in letters} == {50.1}
    # letter centres measured on the reference photo (mm from the card edge)
    assert [t["x"] for t in letters] == pytest.approx([4.30, 6.815, 9.41, 12.09])
    assert {t["font"] for t in letters} == {"poppinsbold-bold"}
    assert abs(tpl.cap_height("poppinsbold-bold", letters[0]["size"]) - 2.48) < 0.05
    drop = next(e for e in back["elements"] if e["type"] == "poly")  # the mark inside the last O
    xs = [p[0] for p in drop["points"]]
    assert min(xs) > 12.09 - 1.0 and max(xs) < 12.09 + 1.0 and drop["fill"] == SIG_GOLD
    assert _brand(lay) == "powered by ZOZO" and "Sofzenix" not in _brand(lay)
    pdf = render_card(lay, lambda _id: None, bleed=False)
    assert _decode_pdf(pdf, 1) == [URL] and _decode_pdf(pdf, 0) == []


def test_original_card_is_locked_against_style_changes():
    spec = SPECS["original"]["spec"]
    assert spec["locked"] and spec["default"]
    assert SPECS["original_resume"]["spec"]["locked"] and SPECS["original_resume"]["spec"]["default"]


def test_locked_design_ignores_settings_and_is_the_default(client, make_user, admin):
    owner = make_user()
    prof = approved_profile(client, owner, admin, display_name="Gorantla Mahesh", title="Director & CEO")
    ts = client.get(f"{API}/templates", params={"type": "visiting"}).json()
    assert ts[0]["code"] == "original" and ts[0]["default"] and ts[0]["locked"]
    r = client.post(f"{API}/designs", json={"profile_id": prof["id"]}, headers=owner.headers)  # no template chosen
    assert r.status_code == 201 and r.json()["template"]["code"] == "original"
    did = r.json()["id"]
    hostile = {"background_color": "#ffffff", "text_color": "#ff0000", "qr_style": "standard", "font_family": "crimson",
               "text_scale": 1.3, "text_align": "left", "show_logo": True, "show_brand": False}
    assert client.patch(f"{API}/designs/{did}", json={"settings": hostile}, headers=owner.headers).status_code == 200
    lay = client.get(f"{API}/designs/{did}", headers=owner.headers).json()["layout"]
    assert lay["front"]["background"] == "#0b0b0c"
    assert {t["color"] for t in _texts(lay["front"])} == {SIG_GOLD}
    assert [t["font"] for t in _texts(lay["front"])] == ["fjalla-bold", "inter-bold"]  # name, designation
    assert all(t["x"] == pytest.approx(85.6 / 2) for t in _texts(lay["front"]))
    qr = next(e for e in lay["back"]["elements"] if e["type"] == "qr")
    assert qr["dark"] == SIG_GOLD and not [e for e in lay["back"]["elements"] if e["type"] == "rect"]
    assert _brand(lay) == "powered by ZOZO"  # locked: show_brand=False is ignored


def test_employee_resume_card_uses_the_same_design_and_opens_the_resume(client, make_user, admin):
    emp = make_user()
    prof = approved_profile(client, emp, admin, type="resume", display_name="Rohan Iyer", title="Senior Engineer")
    r = client.post(f"{API}/designs", json={"profile_id": prof["id"]}, headers=emp.headers)
    assert r.json()["template"]["code"] == "original_resume"
    d = approved_design(client, emp, admin, prof["id"], code="original_resume")
    pdf = client.get(f"{API}/designs/{d['id']}/export", params={"kind": "print_pdf"}, headers=emp.headers).content
    (scanned,) = _decode_pdf(pdf, 1)
    client.cookies.clear()
    res = client.get(f"{API}/public/qr/{urlparse(scanned).path.removeprefix('/q/')}").json()
    assert res["slug"] == prof["slug"]
    assert client.get(f"{API}/public/profiles/{prof['slug']}").json()["type"] == "resume"


def test_gold_on_black_code_survives_photo_like_degradation():
    """The inverted reference-style code still decodes after blur, tilt, low contrast and JPEG compression."""
    from PIL import ImageEnhance, ImageFilter
    pdf = render_card(_layout("original"), lambda _id: None, bleed=False)
    im = pypdfium2.PdfDocument(pdf)[1].render(scale=300 / 72).to_pil().convert("RGB")
    im = ImageEnhance.Contrast(ImageEnhance.Brightness(im).enhance(0.8)).enhance(0.6)
    im = im.rotate(12, expand=True, fillcolor=(20, 20, 20)).filter(ImageFilter.GaussianBlur(1.5)).resize((420, 300))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=40)
    assert [r.text for r in zxingcpp.read_barcodes(Image.open(buf).convert("L"))] == [URL]


def test_zozo_branding_only_on_the_original_card_and_in_the_print_file():
    """The client's original card carries 'powered by ZOZO'; the platform's own templates keep Sofzenix."""
    for code in ("original", "original_resume"):
        lay = _layout(code)
        text = " ".join(" ".join(p.extract_text() for p in PdfReader(io.BytesIO(
            render_card(lay, lambda _id: None, bleed=False))).pages).split())
        assert "powered by" in text and "ZOZO" in text.replace(" ", "") and "Sofzenix IT Solutions LLP" in text
        assert "powered by Sofzenix" not in text
    assert _brand(_layout("signature")) == "powered by Sofzenix"
    assert SPECS["original"]["name"] == SPECS["original_resume"]["name"] == "Original ZOZO Black & Gold PVC Card"
