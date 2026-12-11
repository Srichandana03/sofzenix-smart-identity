"""Final client scope: a single administrator uploads clients' visiting cards (PNG), real OCR suggests the details,
the administrator reviews and saves them, and every client gets a stable Sofzenix link and QR code.

OCR tests run the real engine (RapidOCR / PP-OCRv5) on the client's reference card photographs and on generated
sample cards; nothing is mocked except where a test checks the manual-entry fallback.
"""
import hashlib
import io

import pytest
from PIL import Image

from app.models import MediaAsset, RoleName
from app.services import ocr
from scripts.sample_cards import CARDS, card_pngs
from tests.conftest import API
from tests.test_revised_scope import revised  # noqa: F401 - fixture

needs_ocr = pytest.mark.skipif(not ocr.available(), reason="OCR engine not installed")


def upload_card(client, admin, data: bytes, side="front", name="card.png", mime="image/png"):
    return client.post(f"{API}/admin/identities/card-images", data={"side": side},
                       files={"file": (name, data, mime)}, headers=admin.headers)


def extract(client, admin, front_id, back_id=None):
    r = client.post(f"{API}/admin/identities/extract", json={"front_asset_id": front_id, "back_asset_id": back_id},
                    headers=admin.headers)
    assert r.status_code == 200, r.text
    return r.json()


# ------------------------------------------------------------------ card image upload
def test_card_images_are_png_only_and_stored_byte_for_byte(client, revised, admin, db):  # noqa: F811
    front = card_pngs(CARDS[3])[0]  # transparent PNG with gold text
    r = upload_card(client, admin, front, name="client card.PNG")
    assert r.status_code == 201, r.text
    a = db.get(MediaAsset, __import__("uuid").UUID(r.json()["id"]))
    assert a.kind == "card_front" and a.mime == "image/png"
    stored = client.get(r.json()["url"].replace("http://testserver", "")).content
    assert hashlib.sha256(stored).hexdigest() == hashlib.sha256(front).hexdigest()  # original preserved exactly
    assert Image.open(io.BytesIO(stored)).mode == "RGBA"

    jpg = io.BytesIO()
    Image.new("RGB", (400, 250), "black").save(jpg, "JPEG")
    for data, name in ((jpg.getvalue(), "card.png"), (jpg.getvalue(), "card.jpg"), (b"not an image", "x.png"),
                       (front + b"<script>payload</script>", "card.png"), (front[:-30], "card.png")):
        r = upload_card(client, admin, data, name=name)
        assert r.status_code == 422, (name, r.text)
    assert "PNG" in upload_card(client, admin, jpg.getvalue()).json()["detail"]


def test_only_the_administrator_uploads_and_extracts(client, revised, make_user):  # noqa: F811
    for actor in (make_user(), make_user(RoleName.OPERATOR, mfa=True), make_user(RoleName.COMPANY_ADMIN)):
        assert upload_card(client, actor, card_pngs(CARDS[1])[0]).status_code == 403
        assert client.post(f"{API}/admin/identities/extract", json={"front_asset_id": str(__import__("uuid").uuid4())},
                           headers=actor.headers).status_code == 403
    assert upload_card(client, type("A", (), {"headers": {}})(), b"x").status_code == 401


# ------------------------------------------------------------------ real OCR
@needs_ocr
def test_ocr_reads_a_photographed_gold_on_black_card(client, revised, admin):  # noqa: F811
    """Synthetic stand-in for a client's phone photo of a gold-on-black PVC card (fictional person, see
    scripts/sample_cards.py): rotated, blurred, held over a patterned background, QR on the back."""
    card = next(c for c in CARDS if c["slug"] == "kiran-desai-photo")
    front_png, back_png = card_pngs(card)
    front = upload_card(client, admin, front_png).json()
    back = upload_card(client, admin, back_png, side="back").json()
    r = extract(client, admin, front["id"], back["id"])
    assert r["ok"] and r["engine"].startswith("RapidOCR")
    f = r["fields"]
    assert (f["full_name"], f["designation"], f["company_name"]) == ("Kiran Desai", "Founder & CEO", "Example Studio LLP")
    # nothing invented: the card has no phone, email, website or address
    assert not any(f[k] for k in ("mobile", "whatsapp", "email", "website", "office_address"))
    assert "Kiran Desai" in r["text"]  # the back carries only a QR code (no text lines)
    # the QR printed on the card is reported for review only
    assert [q["text"] for q in r["qr_codes"]] == ["https://cards.example.org/k7Qx"]


@needs_ocr
@pytest.mark.parametrize("card", CARDS, ids=[c["slug"] for c in CARDS])
def test_ocr_reads_different_client_card_designs(card):
    front, back = card_pngs(card)
    r = ocr.extract(front, back)
    for k, v in card["expect"].items():
        assert r["fields"][k] == v, (k, r["fields"], r["text"])
    if card.get("qr"):
        assert [q["text"] for q in r["qr_codes"]] == [card["qr"]]


def test_parser_never_invents_values():
    L = ocr.Line  # noqa: N806
    lines = [L("Priya Nair", 0.99, 0, 0, 400, 60), L("Thank you", 0.95, 0, 80, 200, 110)]
    out = ocr.parse_fields(lines)
    assert out["fields"]["full_name"] == "Priya Nair"
    assert all(v is None for k, v in out["fields"].items() if k != "full_name")
    assert out["other"] == ["Thank you"]
    assert ocr.parse_fields([])["fields"] == dict.fromkeys(out["fields"])


def test_manual_entry_when_ocr_cannot_run(client, revised, admin, monkeypatch):  # noqa: F811
    def broken(*_a, **_k):
        raise ocr.OCRUnavailable("The OCR engine is not installed on this server")
    monkeypatch.setattr(ocr, "extract", broken)
    front = upload_card(client, admin, card_pngs(CARDS[0])[0]).json()
    r = extract(client, admin, front["id"])
    assert r["ok"] is False and "not installed" in r["error"] and r["fields"] == {}
    d = client.post(f"{API}/admin/identities", json={"type": "visiting", "full_name": "Manual Entry",
                                                     "card_front_asset_id": front["id"]}, headers=admin.headers)
    assert d.status_code == 201 and d.json()["card_front_url"]


# ------------------------------------------------------------------ the complete workflow, several clients
@needs_ocr
def test_complete_workflow_for_several_clients(client, revised, admin):  # noqa: F811
    from app.api.routes.identities import decode_png as decode
    from tests.test_revised_scope import scan
    made = []
    for card in CARDS[:3]:
        front, back = card_pngs(card)
        fa = upload_card(client, admin, front).json()
        ba = upload_card(client, admin, back, side="back").json() if back else None
        r = extract(client, admin, fa["id"], ba and ba["id"])
        fields = {k: v for k, v in r["fields"].items() if v}
        if "website" in fields and not fields["website"].startswith("http"):
            fields["website"] = "https://" + fields["website"]  # the administrator completes the address
        body = {"type": "visiting", **fields, "additional_info": "\n".join(r["other"]) or None,
                "card_front_asset_id": fa["id"], "card_back_asset_id": ba and ba["id"], "ocr_text": r["text"]}
        d = client.post(f"{API}/admin/identities", json=body, headers=admin.headers)
        assert d.status_code == 201, d.text
        d = d.json()
        assert d["ocr_text"] == r["text"] and d["ocr_engine"].startswith("RapidOCR") and d["card_front_url"]
        assert d["public_url"].endswith(f"/p/{d['slug']}") and d["qr"]["url"].endswith(f"/q/{d['qr']['token']}")
        client.post(f"{API}/admin/identities/{d['id']}/publish", headers=admin.headers).raise_for_status()
        png = client.get(f"{API}/admin/identities/{d['id']}/qr.png", headers=admin.headers)
        assert png.headers["content-type"] == "image/png"
        assert decode(png.content) == [d["qr"]["url"]]  # our own link, never the card's printed QR
        assert scan(client, d["qr"]["token"])["slug"] == d["slug"]
        content = client.get(f"{API}/public/profiles/{d['slug']}").json()["content"]
        assert content["display_name"] == card["expect"]["full_name"] and content["email"] == card["expect"]["email"]
        made.append(d)
    assert len({d["qr"]["token"] for d in made}) == len({d["slug"] for d in made}) == 3

    # correct a detail, republish: the same QR opens the updated details
    d = made[0]
    full = client.get(f"{API}/admin/identities/{d['id']}", headers=admin.headers).json()
    body = {k: full[k] for k in ("full_name", "company_name", "mobile", "email", "website", "office_address",
                                 "card_front_asset_id", "card_back_asset_id", "ocr_text")}
    r = client.put(f"{API}/admin/identities/{d['id']}", json={**body, "designation": "Principal Designer"},
                   headers=admin.headers)
    assert r.status_code == 200, r.text
    assert r.json()["ocr_text"] == full["ocr_text"] and r.json()["card_front_asset_id"] == full["card_front_asset_id"]
    client.post(f"{API}/admin/identities/{d['id']}/publish", headers=admin.headers).raise_for_status()
    assert scan(client, d["qr"]["token"])["slug"] == d["slug"]
    assert client.get(f"{API}/public/profiles/{d['slug']}").json()["content"]["title"] == "Principal Designer"

    # search, then a restart: everything is still there
    hits = client.get(f"{API}/admin/identities", params={"q": "Nimbus"}, headers=admin.headers).json()["items"]
    assert [h["slug"] for h in hits] == [made[1]["slug"]]
    from fastapi.testclient import TestClient

    from app.main import create_app
    with TestClient(create_app()) as fresh:
        for x in made:
            assert fresh.get(f"{API}/public/qr/{x['qr']['token']}").json()["slug"] == x["slug"]
        again = fresh.get(f"{API}/admin/identities/{made[2]['id']}", headers=admin.headers).json()
        assert again["ocr_text"] and again["card_front_url"]


def test_delete_client_removes_record_and_card_images(client, revised, admin, db):  # noqa: F811
    from app.services import storage
    fa = upload_card(client, admin, card_pngs(CARDS[1])[0]).json()
    d = client.post(f"{API}/admin/identities", json={"type": "visiting", "full_name": "Arjun Mehta",
                                                     "card_front_asset_id": fa["id"]}, headers=admin.headers).json()
    key = db.get(MediaAsset, __import__("uuid").UUID(fa["id"])).storage_key
    assert client.delete(f"{API}/admin/identities/{d['id']}", headers=admin.headers).status_code == 204
    db.expire_all()
    assert db.get(MediaAsset, __import__("uuid").UUID(fa["id"])) is None and not storage.exists(key)
    assert client.get(f"{API}/public/qr/{d['qr']['token']}").status_code == 404  # link and QR are gone


def test_card_image_fields_only_accept_card_uploads(client, revised, admin):  # noqa: F811
    logo = client.post(f"{API}/media", data={"kind": "logo"}, files={"file": ("l.png", card_pngs(CARDS[0])[0],
                                                                              "image/png")}, headers=admin.headers)
    r = client.post(f"{API}/admin/identities", json={"type": "visiting", "full_name": "X Y",
                                                     "card_front_asset_id": logo.json()["id"]}, headers=admin.headers)
    assert r.status_code == 422 and "card front" in r.text


# ------------------------------------------------------------------ single administrator
def test_only_the_administrator_can_sign_in(client, revised, make_user, db):  # noqa: F811
    from app.core.security import hash_password
    from app.models import User
    for role in (RoleName.INDIVIDUAL, RoleName.OPERATOR, RoleName.COMPANY_ADMIN):
        u = make_user(role)
        user = db.get(User, u.id)
        user.password_hash = hash_password("A-long-passw0rd-2026")
        db.commit()
        r = client.post(f"{API}/auth/login", json={"email": user.email, "password": "A-long-passw0rd-2026"})
        assert r.status_code == 401 and r.json()["detail"] == "Invalid email or password", role
    a = make_user(RoleName.ADMIN, mfa=True)
    admin_user = db.get(User, a.id)
    admin_user.password_hash = hash_password("A-long-passw0rd-2026")
    db.commit()
    r = client.post(f"{API}/auth/login", json={"email": admin_user.email, "password": "A-long-passw0rd-2026"})
    assert r.status_code == 200 and r.json()["mfa_required"] is False and "mfa_token" not in r.json()  # F-15


def test_admin_cli_keeps_a_single_administrator(db, revised, monkeypatch, make_user, capsys):  # noqa: F811
    from sqlalchemy import select

    from app import admin_cli
    from app.models import User
    existing = make_user(RoleName.ADMIN, mfa=True)
    monkeypatch.setenv("ADMIN_PASSWORD", "A-long-admin-passw0rd")
    with pytest.raises(SystemExit) as e:
        admin_cli.main(["create-admin", "--email", "owner@example.com", "--name", "Owner"])
    assert "single administrator" in str(e.value)
    admin_cli.main(["create-admin", "--email", "owner@example.com", "--name", "Owner", "--replace"])
    db.expire_all()
    assert "admin" in db.scalar(select(User).where(User.email == "owner@example.com")).roles
    assert "admin" not in db.get(User, existing.id).roles
