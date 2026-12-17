"""Selectable physical card designs (SRS F-19): every design is printable, readable and QR-safe, the default card is the
approved one, and choosing another design never touches the client's QR code or link."""
import io
import re
import zipfile
from pathlib import Path

import pytest
from PIL import Image
from sqlalchemy import select

from app.api.routes.identities import decode_png
from app.main import sync_templates
from app.models import CardTemplate, ProfileVersion, TemplateVersion, VisitingCardDetails
from app.services import pdf as pdfsvc
from app.services import templates as tpl
from app.services.client_designs import CLIENT_DESIGNS, DESIGN_CODES, design_spec
from app.services.template_specs import CLIENT_CARD_SPEC
from tests.conftest import API
from tests.test_physical_cards import card, check, make_client
from tests.test_revised_scope import revised, scan  # noqa: F401 - fixture

SHORT = {"display_name": "Aarav Mehta", "title": "Managing Director", "company": "Northline Studio"}
LONG = {"display_name": "Venkata Lakshmi Narasimha Subrahmanya Gorantla",
        "title": "Senior Vice President, Strategic Partnerships and Business Development",
        "company": "Sri Venkateswara Infrastructure and Engineering Solutions Private Limited"}
URLS = ("https://a.in/q/" + "A" * 22, "https://cards.sofzenix.com/q/" + "A" * 60)


def layout_for(code, data, url):
    spec = design_spec(code)
    return tpl.build_layout(spec, data, tpl.resolve_settings(spec["defaults"], None, {}), {}, url, safe_mm=3.0,
                            bleed_mm=3.0)


@pytest.mark.parametrize("code", DESIGN_CODES)
@pytest.mark.parametrize("data", [SHORT, LONG, {"display_name": "Om"}], ids=["short", "long", "name-only"])
@pytest.mark.parametrize("url", URLS, ids=["short-url", "long-url"])
def test_every_design_is_printable_and_its_qr_decodes(code, data, url):
    layout = layout_for(code, data, url)
    assert layout["warnings"] == []  # nothing shortened, outside the safe zone, low contrast or too small
    front_text = [e for e in layout["front"]["elements"] if e["type"] == "text"]
    assert [e["text"] for e in front_text] == list(data.values())
    assert min(e["size"] for e in front_text) >= 5.0
    assert [e["text"] for e in layout["back"]["elements"] if e["type"] == "text"] == ["powered by", "Sofzenix"]
    for side in ("front", "back"):
        for e in layout[side]["elements"]:
            if e["type"] == "text":
                assert tpl.contrast(e["color"], layout[side]["background"]) >= 4.5, (code, e["text"])
    qr = next(e for e in layout["back"]["elements"] if e["type"] == "qr")
    assert qr["quiet"] == 4 and tpl.contrast(qr["dark"], qr["light"]) >= 7
    lockup = max(e["x"] + tpl.text_width(e["text"], e["font"], e["size"])
                 for e in layout["back"]["elements"] if e["type"] == "text")
    assert qr["x"] - 0.6 - lockup >= 1.5  # branding stays clear of the QR panel
    front, back = pdfsvc.render_png(pdfsvc.render_card(layout, lambda _k: b"", bleed=False), 300)
    for png in (front, back):
        im = Image.open(io.BytesIO(png))
        assert im.size == (1012, 638) and [round(v) for v in im.info["dpi"]] == [300, 300]
    assert decode_png(back) == [url]


def test_default_design_is_the_approved_card():
    assert design_spec(None) is CLIENT_CARD_SPEC and design_spec("black_gold") is CLIENT_CARD_SPEC


def test_designs_are_installed_as_versioned_templates_and_hidden_from_the_gallery(client, db):
    rows = {t.code: t for t in db.scalars(select(CardTemplate).where(CardTemplate.type == "client"))}
    assert set(rows) == set(CLIENT_DESIGNS)
    assert all(rows[c].current_version.spec == m["spec"] for c, m in CLIENT_DESIGNS.items())
    before = len(db.scalars(select(TemplateVersion)).all())
    sync_templates(db)
    assert len(db.scalars(select(TemplateVersion)).all()) == before  # repeat start: no new versions
    assert not {t["code"] for t in client.get(f"{API}/templates").json()} & set(CLIENT_DESIGNS)


def test_website_catalogue_lists_the_same_designs():
    ts = (Path(__file__).parents[2] / "frontend" / "src" / "lib" / "card-designs.ts").read_text(encoding="utf-8")
    assert re.findall(r'^\s*code: "([a-z_]+)"', ts, re.M) == list(DESIGN_CODES)


def test_changing_the_design_keeps_qr_link_and_waits_for_publishing(client, revised, admin, db):  # noqa: F811
    d = make_client(client, admin)
    url = f"{API}/admin/identities/{d['id']}"
    assert d["card_design"] == "black_gold"
    assert check(client, admin, d["id"])["design"]["code"] == "black_gold"
    original = card(client, admin, d["id"], "front").content
    body = {"full_name": d["full_name"], "designation": d["designation"], "company_name": d["company_name"]}
    for code in list(CLIENT_DESIGNS)[:4]:
        r = client.put(url, json={**body, "card_design": code}, headers=admin.headers).json()
        assert r["card_design"] == code and r["has_unpublished_changes"] is True
        assert r["qr"]["token"] == d["qr"]["token"] and r["public_url"] == d["public_url"]
        client.post(f"{url}/publish", headers=admin.headers).raise_for_status()
        chk = check(client, admin, d["id"])
        assert (chk["design"]["code"], chk["qr"]["status"], chk["warnings"]) == (code, "pass", [])
        assert decode_png(card(client, admin, d["id"], "back").content) == [d["qr"]["url"]]
        z = zipfile.ZipFile(io.BytesIO(card(client, admin, d["id"], "both").content))
        assert len(z.namelist()) == 2
    assert scan(client, d["qr"]["token"])["slug"] == d["slug"]
    # the design is a print setting: visitors never see it
    assert "card_design" not in str(client.get(f"{API}/public/profiles/{d['slug']}").json())
    # back to the default: byte-identical to the card before
    client.put(url, json=body, headers=admin.headers).raise_for_status()
    client.post(f"{url}/publish", headers=admin.headers).raise_for_status()
    assert card(client, admin, d["id"], "front").content == original
    assert client.put(url, json={**body, "card_design": "neon"}, headers=admin.headers).status_code == 422


def test_clients_published_before_this_release_are_unchanged(client, revised, admin, db):  # noqa: F811
    d = make_client(client, admin)
    v = db.scalar(select(ProfileVersion))
    assert "card_design" not in v.content["visiting"]  # same snapshot as the previous release wrote
    assert db.scalar(select(VisitingCardDetails)).card_design is None
    now = client.get(f"{API}/admin/identities/{d['id']}", headers=admin.headers).json()
    assert now["has_unpublished_changes"] is False
