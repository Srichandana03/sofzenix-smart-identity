"""Manual photograph cropping (client request 2026-12-17) and the retired visiting card upload.

The administrator uploads the original (kept privately), chooses the visible square in the crop editor, and only the
cut square becomes the client's photograph. No face detection, centre crop, filter or background change: the result
is exactly the chosen pixels; area chosen past the photograph's edges is transparent. Images are synthetic."""
import io
import uuid
from datetime import UTC, datetime, timedelta

from PIL import Image
from sqlalchemy import func, select

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.models import MediaAsset
from app.services import storage
from tests.conftest import API, png_bytes
from tests.test_profile_photo import CLIENT, create, fetch, identity, publish, save
from tests.test_revised_scope import public, revised, scan  # noqa: F401 - fixture


def portrait(size=(900, 1200), bg=(40, 90, 200), fmt="JPEG") -> bytes:
    """A 'person' (dark head shape near the top edge, like hair touching the frame) on a coloured background."""
    im = Image.new("RGB", size, bg)
    w, h = size
    im.paste((25, 20, 18), (w // 3, 0, 2 * w // 3, h // 4))  # hair, touching the top edge
    im.paste((200, 160, 130), (w // 3, h // 4, 2 * w // 3, h // 2))  # face
    buf = io.BytesIO()
    im.save(buf, fmt, quality=95)
    return buf.getvalue()


def source(client, admin, data=None, name="portrait.jpg", mime="image/jpeg") -> dict:
    r = client.post(f"{API}/admin/identities/photo-sources", files={"file": (name, data or portrait(), mime)},
                    headers=admin.headers)
    assert r.status_code == 201, r.text
    return r.json()


def crop(client, admin, src_id, x, y, size, status=201) -> dict:
    r = client.post(f"{API}/admin/identities/photos/crop",
                    json={"source_asset_id": src_id, "x": x, "y": y, "size": size}, headers=admin.headers)
    assert r.status_code == status, r.text
    return r.json()


def image(client, url) -> Image.Image:
    return Image.open(io.BytesIO(fetch(client, url)[0]))


def close(a, b, tol=6) -> bool:
    return all(abs(int(x) - int(y)) <= tol for x, y in zip(a, b, strict=False))


def test_original_is_kept_privately_and_nothing_is_attached_until_crop_and_save(client, revised, admin):  # noqa: F811
    s = source(client, admin, portrait((3000, 4000)))
    assert s["kind"] == "client_photo_source" and max(s["width"], s["height"]) == storage.PHOTO_SOURCE_MAX_SIDE
    # an original can never be saved as a client's photograph (only the cropped result can)
    r = client.post(f"{API}/admin/identities", json={**CLIENT, "photo_asset_id": s["id"]}, headers=admin.headers)
    assert r.status_code == 422
    # "Cancel" in the editor = no crop call: the client keeps its photograph
    d = create(client, admin)
    assert d["photo_asset_id"] is None


def test_crop_inside_keeps_exact_pixels_and_background(client, revised, admin):  # noqa: F811
    s = source(client, admin, portrait((900, 1200), bg=(40, 90, 200)))
    c = crop(client, admin, s["id"], 150, 0, 600)  # the top of the head stays in: the administrator chose y=0
    assert c["kind"] == "client_photo" and c["mime"] == "image/jpeg" and (c["width"], c["height"]) == (600, 600)
    assert c["crop"] == {"x": 150, "y": 0, "size": 600} and c["source_asset_id"] == s["id"]
    got, orig = image(client, c["url"]).convert("RGB"), image(client, s["url"]).convert("RGB")
    for px in ((5, 5), (300, 10), (300, 200), (590, 590)):  # background, hair at the top edge, face, corner
        assert close(got.getpixel(px), orig.getpixel((px[0] + 150, px[1]))), px
    assert close(got.getpixel((5, 5)), (40, 90, 200))  # blue background preserved, not replaced or blurred


def test_fit_whole_photo_pads_with_transparency_not_a_new_background(client, revised, admin):  # noqa: F811
    s = source(client, admin, portrait((1200, 800), bg=(250, 250, 250)))  # landscape on white
    c = crop(client, admin, s["id"], 0, -200, 1200)  # whole photograph visible, centred vertically
    im = image(client, c["url"])
    assert c["mime"] == "image/png" and im.mode == "RGBA" and im.size == (800, 800)  # scaled down to 800
    assert im.getpixel((400, 30))[3] == 0 and im.getpixel((400, 770))[3] == 0  # padding transparent
    assert im.getpixel((20, 400))[3] == 255 and close(im.getpixel((20, 400))[:3], (250, 250, 250))


def test_crop_is_validated(client, revised, admin):  # noqa: F811
    s = source(client, admin)
    crop(client, admin, s["id"], 5000, 0, 100, status=422)  # outside
    crop(client, admin, s["id"], 0, 0, 10, status=422)  # too small
    crop(client, admin, s["id"], 0, 0, 99999, status=422)  # absurdly large
    crop(client, admin, str(uuid.uuid4()), 0, 0, 100, status=422)
    logo = client.post(f"{API}/media", data={"kind": "logo"}, files={"file": ("l.png", png_bytes(), "image/png")},
                       headers=admin.headers).json()
    crop(client, admin, logo["id"], 0, 0, 16, status=422)  # only photographs can be cropped
    r = client.post(f"{API}/admin/identities/photos/crop", json={"source_asset_id": s["id"], "x": "nan", "y": 0,
                                                                "size": 100}, headers=admin.headers)
    assert r.status_code == 422


def test_publish_shows_the_approved_crop_never_the_original(client, revised, admin):  # noqa: F811
    s = source(client, admin)
    c = crop(client, admin, s["id"], 100, 0, 700)
    d = publish(client, admin, create(client, admin, photo_asset_id=c["id"]))
    before = identity(client, admin, d)
    p = public(client, d["slug"]).json()
    assert p["content"]["photo_asset_id"] == c["id"] and s["id"] not in str(p)
    assert fetch(client, p["photo_url"])[0] == fetch(client, c["url"])[0]  # byte-identical to the preview
    # reposition later: the editor gets the original and last square
    r = client.get(f"{API}/admin/identities/photos/{c['id']}/source", headers=admin.headers).json()
    assert r["original_available"] and r["source"]["id"] == s["id"] and r["crop"] == c["crop"]
    c2 = crop(client, admin, s["id"], 0, 0, 900)
    d = publish(client, admin, save(client, admin, d, photo_asset_id=c2["id"]))
    assert public(client, d["slug"]).json()["content"]["photo_asset_id"] == c2["id"]
    assert identity(client, admin, d) == before  # id, slug, URL, QR token and destination unchanged
    assert scan(client, before[4])["slug"] == d["slug"]


def test_existing_photo_is_its_own_original_and_a_lost_original_is_explained(client, revised, admin):  # noqa: F811
    old = client.post(f"{API}/admin/identities/photos", files={"file": ("p.jpg", portrait(), "image/jpeg")},
                      headers=admin.headers).json()  # saved before cropping existed: whole photograph
    r = client.get(f"{API}/admin/identities/photos/{old['id']}/source", headers=admin.headers).json()
    assert r["original_available"] and r["source"]["id"] == old["id"] and r["crop"] is None
    c = crop(client, admin, old["id"], 0, 0, 600)
    assert c["source_asset_id"] == old["id"]
    s = source(client, admin)
    c2 = crop(client, admin, s["id"], 0, 0, 500)
    with SessionLocal() as db:
        db.get(MediaAsset, uuid.UUID(c2["id"])).source_asset_id = None  # original gone
        db.commit()
    r = client.get(f"{API}/admin/identities/photos/{c2['id']}/source", headers=admin.headers).json()
    assert not r["original_available"] and "upload the original photograph again" in r["detail"].lower()


def test_cleanup_keeps_originals_in_use_and_deleting_the_client_deletes_them(client, revised, admin):  # noqa: F811
    used_src, lost_src = source(client, admin), source(client, admin)
    used = crop(client, admin, used_src["id"], 0, 0, 600)
    d = create(client, admin, photo_asset_id=used["id"])
    old = datetime.now(UTC) - timedelta(days=3)
    with SessionLocal() as db:
        for a in (used_src, lost_src, used):
            db.get(MediaAsset, uuid.UUID(a["id"])).created_at = old
        db.commit()
    source(client, admin)  # any upload runs the cleanup
    with SessionLocal() as db:
        assert db.get(MediaAsset, uuid.UUID(lost_src["id"])) is None  # never cropped or saved
        assert db.get(MediaAsset, uuid.UUID(used_src["id"])) and db.get(MediaAsset, uuid.UUID(used["id"]))
    assert client.delete(f"{API}/admin/identities/{d['id']}", headers=admin.headers).status_code == 204
    with SessionLocal() as db:
        assert db.get(MediaAsset, uuid.UUID(used_src["id"])) is None and db.get(MediaAsset, uuid.UUID(used["id"])) is None


def test_only_the_administrator_can_crop(client, revised, admin, make_user):  # noqa: F811
    s = source(client, admin)
    for method, url, kw in (("post", "/admin/identities/photo-sources", {"files": {"file": ("p.jpg", portrait(),
                                                                                           "image/jpeg")}}),
                            ("post", "/admin/identities/photos/crop",
                             {"json": {"source_asset_id": s["id"], "x": 0, "y": 0, "size": 100}}),
                            ("get", f"/admin/identities/photos/{s['id']}/source", {})):
        assert getattr(client, method)(f"{API}{url}", **kw).status_code in (401, 403)


def test_card_upload_and_ocr_are_switched_off_by_default(client, revised, admin, monkeypatch):  # noqa: F811
    monkeypatch.setattr(get_settings(), "card_upload_enabled", False)
    r = client.post(f"{API}/admin/identities/card-images", data={"side": "front"},
                    files={"file": ("card.png", png_bytes(), "image/png")}, headers=admin.headers)
    assert r.status_code == 404
    r = client.post(f"{API}/admin/identities/extract", json={"front_asset_id": str(uuid.uuid4())},
                    headers=admin.headers)
    assert r.status_code == 404
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(MediaAsset)) == 0
    assert "card_upload_enabled" in type(get_settings()).model_fields
    assert type(get_settings()).model_fields["card_upload_enabled"].default is False
    create(client, admin)  # manual entry works
