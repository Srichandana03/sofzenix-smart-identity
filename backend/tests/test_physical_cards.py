"""Final scope add-on: the client's physical visiting card (front/back PNG, both as ZIP, print) built from the
reviewed, published details. CR80 landscape at 300 DPI, gold on black, the client's own Sofzenix QR on the back."""
import io
import zipfile

import pytest
from PIL import Image

from app.api.routes.identities import decode_png
from scripts.sample_cards import CARDS, card_pngs
from tests.conftest import API
from tests.test_client_cards import extract, needs_ocr, upload_card
from tests.test_revised_scope import revised, scan  # noqa: F401 - fixture

GOLD = (0xc9, 0xa9, 0x61)
BLACK = (0x0b, 0x0b, 0x0c)


def make_client(client, admin, publish=True, **fields):
    body = {"type": "visiting", "full_name": "Meera Krishnan", "designation": "Managing Director",
            "company_name": "Lotus Interiors Pvt Ltd", **fields}
    d = client.post(f"{API}/admin/identities", json=body, headers=admin.headers)
    assert d.status_code == 201, d.text
    d = d.json()
    if publish:
        client.post(f"{API}/admin/identities/{d['id']}/publish", headers=admin.headers).raise_for_status()
    return d


def card(client, admin, ident, side="front", **params):
    r = client.get(f"{API}/admin/identities/{ident}/visiting-card", params={"side": side, **params},
                   headers=admin.headers)
    assert r.status_code == 200, r.text
    return r


def check(client, admin, ident) -> dict:
    r = client.get(f"{API}/admin/identities/{ident}/visiting-card/check", headers=admin.headers)
    assert r.status_code == 200, r.text
    return r.json()


def lines(client, admin, ident) -> list[str]:
    return check(client, admin, ident)["front_text"]


def test_card_png_size_resolution_background_and_qr(client, revised, admin):  # noqa: F811
    d = make_client(client, admin)
    for side in ("front", "back"):
        r = card(client, admin, d["id"], side)
        assert r.headers["content-type"] == "image/png"
        assert r.content[:8] == b"\x89PNG\r\n\x1a\n"
        assert r.headers["content-disposition"] == f'attachment; filename="{d["slug"]}-visiting-card-{side}.png"'
        im = Image.open(io.BytesIO(r.content))
        assert im.format == "PNG" and im.size == (1012, 638)  # 85.60 x 53.98 mm at 300 DPI, landscape
        assert [round(v) for v in im.info["dpi"]] == [300, 300]
        rgb = im.convert("RGB")
        w, h = rgb.size
        for xy in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1), (w // 2, 2), (2, h // 2)):
            assert rgb.getpixel(xy) == BLACK  # solid black to every edge: no white border
        colors = rgb.getcolors(1 << 20)
        assert not [c for _n, c in colors if min(c) > 235]  # nothing white anywhere
        assert max(n for n, c in colors if c == GOLD) > 1000  # gold typography / QR modules
    back = card(client, admin, d["id"], "back").content
    assert decode_png(back) == [d["qr"]["url"]]  # the client's own /q/{token} link
    assert scan(client, d["qr"]["token"])["slug"] == d["slug"]
    chk = check(client, admin, d["id"])
    assert chk["qr"]["status"] == "pass" and chk["warnings"] == []
    assert chk["sides"]["front"] == {"width": 1012, "height": 638, "dpi": [300, 300], "corner_colors": ["#0b0b0c"]}
    assert chk["front_text"] == ["Meera Krishnan", "Managing Director", "Lotus Interiors Pvt Ltd"]
    assert chk["elements"] == {"front": ["text", "text", "text"], "back": ["qr", "text", "text"]}  # no logo/photo
    assert chk["back_text"] == ["powered by", "Sofzenix"]  # the client's own lockup; no third-party branding


def test_both_sides_zip_and_inline_preview(client, revised, admin):  # noqa: F811
    d = make_client(client, admin)
    r = card(client, admin, d["id"], "both")
    assert r.headers["content-type"] == "application/zip"
    z = zipfile.ZipFile(io.BytesIO(r.content))
    names = sorted(z.namelist())
    assert names == [f"{d['slug']}-visiting-card-back.png", f"{d['slug']}-visiting-card-front.png"]
    for n in names:
        im = Image.open(io.BytesIO(z.read(n)))
        assert im.format == "PNG" and im.size == (1012, 638)
    r = card(client, admin, d["id"], "front", inline="true")
    assert r.headers["content-disposition"].startswith("inline;")


def test_missing_fields_are_not_invented(client, revised, admin):  # noqa: F811
    d = make_client(client, admin, designation=None, company_name=None, full_name="Arjun Mehta")
    assert lines(client, admin, d["id"]) == ["Arjun Mehta"]


def test_long_names_shrink_to_fit_without_clipping(client, revised, admin):  # noqa: F811
    d = make_client(client, admin, full_name="Venkata Lakshmi Narasimha Subrahmanya Gorantla",
                    designation="Senior Vice President, Strategic Partnerships and Business Development",
                    company_name="Sri Venkateswara Infrastructure and Engineering Solutions Private Limited")
    chk = check(client, admin, d["id"])
    assert chk["warnings"] == []  # nothing shortened: each line shrinks to fit the 77 mm text width
    assert chk["front_text"] == ["Venkata Lakshmi Narasimha Subrahmanya Gorantla",
                                 "Senior Vice President, Strategic Partnerships and Business Development",
                                 "Sri Venkateswara Infrastructure and Engineering Solutions Private Limited"]
    assert min(chk["front_text_sizes_pt"]) >= 5.0  # still readable when printed
    assert decode_png(card(client, admin, d["id"], "back").content) == [d["qr"]["url"]]


def test_update_regenerates_card_and_keeps_qr(client, revised, admin):  # noqa: F811
    d = make_client(client, admin)
    before = card(client, admin, d["id"], "back").content
    full = client.get(f"{API}/admin/identities/{d['id']}", headers=admin.headers).json()
    r = client.put(f"{API}/admin/identities/{d['id']}", json={"full_name": full["full_name"],
                   "company_name": full["company_name"], "designation": "Principal Designer"}, headers=admin.headers)
    assert r.status_code == 200, r.text
    # saved but not published: the card still shows the published details
    assert lines(client, admin, d["id"])[1] == "Managing Director"
    client.post(f"{API}/admin/identities/{d['id']}/publish", headers=admin.headers).raise_for_status()
    assert lines(client, admin, d["id"])[1] == "Principal Designer"
    after = card(client, admin, d["id"], "back").content
    assert decode_png(after) == decode_png(before) == [d["qr"]["url"]]  # same QR identity


def test_card_access_and_state_rules(client, revised, admin, make_user):  # noqa: F811
    d = make_client(client, admin, publish=False)
    r = client.get(f"{API}/admin/identities/{d['id']}/visiting-card", headers=admin.headers)
    assert r.status_code == 409 and "Publish" in r.text
    client.post(f"{API}/admin/identities/{d['id']}/publish", headers=admin.headers).raise_for_status()
    assert client.get(f"{API}/admin/identities/{d['id']}/visiting-card").status_code == 401
    assert client.get(f"{API}/admin/identities/{d['id']}/visiting-card", params={"side": "jpg"},
                      headers=admin.headers).status_code == 422  # PNG only, no JPG alternative


@needs_ocr
@pytest.mark.parametrize("card_def", [c for c in CARDS if c["slug"] in ("orbit-logistics", "lotus-interiors")],
                         ids=lambda c: c["slug"])
def test_workflow_upload_ocr_publish_card(client, revised, admin, card_def):  # noqa: F811
    front, back = card_pngs(card_def)
    fa = upload_card(client, admin, front).json()
    ba = upload_card(client, admin, back, side="back").json() if back else None
    r = extract(client, admin, fa["id"], ba and ba["id"])
    f = r["fields"]
    d = make_client(client, admin, full_name=f["full_name"], designation=f["designation"],
                    company_name=f["company_name"], card_front_asset_id=fa["id"],
                    card_back_asset_id=ba and ba["id"], ocr_text=r["text"],
                    card_qr_text="\n".join(q["text"] for q in r["qr_codes"]) or None)
    exp = card_def["expect"]
    expected = [exp["full_name"], exp.get("designation"), exp.get("company_name")]
    assert lines(client, admin, d["id"]) == [v for v in expected if v]
    decoded = decode_png(card(client, admin, d["id"], "back").content)
    assert decoded == [d["qr"]["url"]]  # never the QR printed on the uploaded card
    for q in r["qr_codes"]:
        assert q["text"] not in decoded


def test_concurrent_card_renders_do_not_crash():
    """The preview loads front, back and the check at once, and FastAPI runs them in parallel threads. PDFium is not
    thread-safe (unserialised renders crashed the demo server), so `pdf.render_png` serialises them."""
    from concurrent.futures import ThreadPoolExecutor

    from reportlab.lib.units import mm
    from reportlab.pdfgen import canvas

    from app.services import pdf as pdfsvc
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(85.6 * mm, 53.98 * mm))
    for text in ("front", "back"):
        c.setFillColorRGB(0.043, 0.043, 0.047)
        c.rect(0, 0, 85.6 * mm, 53.98 * mm, stroke=0, fill=1)
        c.setFillColorRGB(0.79, 0.66, 0.38)
        c.drawString(10 * mm, 25 * mm, text)
        c.showPage()
    c.save()
    data = buf.getvalue()
    with ThreadPoolExecutor(8) as ex:
        results = list(ex.map(lambda _i: pdfsvc.render_png(data, 300), range(24)))
    sizes = {Image.open(io.BytesIO(png)).size for pages in results for png in pages}
    assert sizes == {(1012, 638)} and all(len(r) == 2 for r in results)


@pytest.mark.parametrize("url", ["https://a.in/q/x", "http://192.168.31.151:3000/q/" + "A" * 22,
                                 "https://cards.sofzenix.com/q/" + "A" * 22, "https://cards.sofzenix.com/q/" + "A" * 60])
def test_back_branding_bottom_left_like_the_reference_card(url):
    """The reference card's bottom-left lockup with ZOZO replaced by Sofzenix: small bold "powered by" above a larger
    bold "Sofzenix", ink from 3.2 mm, wordmark baseline 50.1 mm (as measured for the ZOZO lockup). It stays clear of
    the centred QR's quiet zone for short and long QR addresses, and the code still decodes from the rendered PNG."""
    from app.services import pdf as pdfsvc
    from app.services import templates as tpl
    from app.services.template_specs import CLIENT_CARD_SPEC, H, W
    data = {"display_name": "Meera Krishnan", "title": "Managing Director", "company": "Lotus Interiors Pvt Ltd"}
    layout = tpl.build_layout(CLIENT_CARD_SPEC, data, tpl.resolve_settings(CLIENT_CARD_SPEC["defaults"], None, {}),
                              {}, url, safe_mm=3.0, bleed_mm=3.0)
    qr = next(e for e in layout["back"]["elements"] if e["type"] == "qr")
    lead, mark = [e for e in layout["back"]["elements"] if e["type"] == "text"]
    assert (lead["text"], mark["text"]) == ("powered by", "Sofzenix")
    assert lead["x"] == mark["x"] == 3.2 and lead["align"] == mark["align"] == "left"  # bottom-left corner
    assert mark["y"] == 50.1 and abs(lead["y"] - 46.3) < 1e-6  # baselines of the reference lockup
    assert lead["size"] < mark["size"] and "bold" in mark["font"].lower()  # small lead, larger bold wordmark
    assert lead["color"] == mark["color"] == qr["dark"] == "#c9a961"  # the card's gold
    assert H - mark["y"] >= 3.0  # inside the 3 mm safe margin
    assert abs(qr["x"] + qr["size"] / 2 - W / 2) < 1e-3 and abs(qr["y"] + qr["size"] / 2 - H / 2) < 1e-3  # centred
    right = max(e["x"] + tpl.text_width(e["text"], e["font"], e["size"]) for e in (lead, mark))
    assert qr["x"] - right >= 3.0, (url, right, qr["x"])  # clear of the quiet zone (QR box includes it)
    assert layout["warnings"] == []
    pdf = pdfsvc.render_card(layout, lambda _k: b"", bleed=False)
    _front, back = pdfsvc.render_png(pdf, 300)
    assert Image.open(io.BytesIO(back)).size == (1012, 638)
    assert decode_png(back) == [url]  # independent reader (zxing-cpp) on the PNG with the branding
