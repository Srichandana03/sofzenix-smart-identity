"""Optional personal profile photograph (client request 2026-12-12).

The administrator may add, replace or remove a client's personal photograph. It appears on the public digital profile
(once published) and never on the physical visiting card. It is optional everywhere, and no photo change touches the
client's id, slug, QR token or QR destination. All people and images here are fictional / synthetic."""
import io
import struct
import zipfile
import zlib

import pytest
from PIL import Image, ImageCms
from sqlalchemy import select

from app.api.routes.identities import decode_png
from app.db.session import SessionLocal
from app.models import MediaAsset, Profile, QRCode, QRScanLog
from app.services import storage
from tests.conftest import API, png_bytes
from tests.test_revised_scope import public, revised, scan, upload  # noqa: F401 - fixture

CLIENT = {"type": "visiting", "full_name": "Nandini Rao", "designation": "Chief Architect",
          "company_name": "Banyan Design Studio", "mobile": "+91 90000 22222", "email": "nandini@example.com",
          "website": "https://example.com", "office_address": "12 Lake Road, Hyderabad",
          "about_person": "Designs calm, light-filled workplaces.",
          "social_links": [{"platform": "linkedin", "url": "https://www.linkedin.com/in/example"}]}


# ------------------------------------------------------------------ synthetic images
def photo(fmt="JPEG", size=(1600, 1200), mode="RGB", exif=None, icc=False, alpha=False) -> bytes:
    """A gradient 'portrait' with a solid colour block in the middle (to check colours survive)."""
    im = Image.linear_gradient("L").resize(size).convert(mode if not alpha else "RGBA")
    if mode == "RGB" and not alpha:
        im = Image.merge("RGB", (im.convert("L"), Image.new("L", size, 90), Image.new("L", size, 160)))
    cx, cy = size[0] // 2, size[1] // 2
    im.paste((30, 120, 200) if im.mode in ("RGB", "RGBA") else 120, (cx - 100, cy - 100, cx + 100, cy + 100))
    if alpha:
        im.putalpha(Image.new("L", size, 255))
        im.paste((0, 0, 0, 0), (0, 0, 50, 50))  # real transparency in one corner
    buf = io.BytesIO()
    kw = {}
    if exif is not None:
        kw["exif"] = exif
    if icc:
        kw["icc_profile"] = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    im.save(buf, fmt, **kw)
    return buf.getvalue()


def gps_exif(orientation=None) -> Image.Exif:
    ex = Image.Exif()
    ex[0x010F] = "SecretCam"  # Make
    ex[0x8825] = {1: "N", 2: (17.0, 23.0, 1.0), 3: "E", 4: (78.0, 29.0, 1.0)}  # GPS IFD: Hyderabad
    if orientation:
        ex[0x0112] = orientation
    return ex


def png_header_only(w: int, h: int) -> bytes:
    """A PNG that claims huge dimensions (decompression bomb shape) with a tiny body."""
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(b"\x00" * 64)) + chunk(b"IEND", b""))


# ------------------------------------------------------------------ helpers
def up(client, admin, data, name="photo.jpg", mime="image/jpeg"):
    return client.post(f"{API}/admin/identities/photos", files={"file": (name, data, mime)}, headers=admin.headers)


def up_ok(client, admin, data=None, name="photo.jpg", mime="image/jpeg") -> dict:
    r = up(client, admin, data or photo(), name, mime)
    assert r.status_code == 201, r.text
    return r.json()


def create(client, admin, **fields) -> dict:
    r = client.post(f"{API}/admin/identities", json={**CLIENT, **fields}, headers=admin.headers)
    assert r.status_code == 201, r.text
    return r.json()


def payload(d: dict, **changes) -> dict:
    """The full edit form as the admin UI sends it (other fields kept)."""
    keys = ("full_name", "designation", "company_name", "mobile", "whatsapp", "email", "website", "office_address",
            "maps_url", "about_person", "about_company", "services", "products", "social_links", "additional_info",
            "photo_asset_id", "logo_asset_id", "card_front_asset_id", "card_back_asset_id", "ocr_text",
            "card_qr_text")
    return {**{k: d.get(k) for k in keys}, **changes}


def save(client, admin, d, **changes) -> dict:
    r = client.put(f"{API}/admin/identities/{d['id']}", json=payload(d, **changes), headers=admin.headers)
    assert r.status_code == 200, r.text
    return r.json()


def publish(client, admin, d) -> dict:
    r = client.post(f"{API}/admin/identities/{d['id']}/publish", headers=admin.headers)
    assert r.status_code == 200, r.text
    return r.json()


def fetch(client, url) -> tuple[bytes, str]:
    r = client.get(url)
    assert r.status_code == 200, r.text
    return r.content, r.headers["content-type"]


def pixels(png: bytes) -> bytes:
    return Image.open(io.BytesIO(png)).convert("RGB").tobytes()


def card_pixels(client, admin, ident) -> dict:
    out = {}
    for side in ("front", "back"):
        r = client.get(f"{API}/admin/identities/{ident}/visiting-card", params={"side": side}, headers=admin.headers)
        assert r.status_code == 200, r.text
        out[side] = pixels(r.content)
    r = client.get(f"{API}/admin/identities/{ident}/visiting-card", params={"side": "both"}, headers=admin.headers)
    z = zipfile.ZipFile(io.BytesIO(r.content))
    out["zip"] = sorted((n, pixels(z.read(n))) for n in z.namelist())
    return out


def identity(client, admin, d) -> tuple:
    """Everything a printed QR depends on."""
    g = client.get(f"{API}/admin/identities/{d['id']}", headers=admin.headers).json()
    qr = client.get(f"{API}/admin/identities/{d['id']}/qr.png", headers=admin.headers).content
    return g["id"], g["slug"], g["public_url"], g["qr"]["id"], g["qr"]["token"], g["qr"]["url"], decode_png(qr)


# ------------------------------------------------------------------ processing
def test_jpeg_photo_is_scaled_oriented_and_stripped_of_metadata(client, revised, admin):  # noqa: F811
    raw = photo("JPEG", (3000, 2000), exif=gps_exif(orientation=6), icc=True)  # rotated 90° by the camera tag
    a = up_ok(client, admin, raw, "IMG_0001.JPG")
    assert a["kind"] == "client_photo" and a["mime"] == "image/jpeg"
    assert (a["width"], a["height"]) == (533, 800)  # orientation applied, longest side 800, aspect ratio kept
    data, ctype = fetch(client, a["url"])
    assert ctype == "image/jpeg" and len(data) < len(raw)
    im = Image.open(io.BytesIO(data))
    assert im.format == "JPEG" and im.size == (533, 800)
    assert not im.getexif() and "exif" not in im.info  # no camera make, no GPS
    assert b"SecretCam" not in data and b"GPS" not in data
    assert im.info.get("icc_profile")  # colour profile kept, colours not altered
    r, g, b = im.convert("RGB").getpixel((266, 400))  # centre block (30, 120, 200) survives re-encoding
    assert abs(r - 30) < 12 and abs(g - 120) < 12 and abs(b - 200) < 12


def test_png_photo_small_images_are_not_upscaled_and_transparency_is_kept(client, revised, admin):  # noqa: F811
    a = up_ok(client, admin, photo("PNG", (400, 500)), "portrait.png", "image/png")
    assert a["mime"] == "image/jpeg" and (a["width"], a["height"]) == (400, 500)  # opaque PNG -> compact JPEG
    t = up_ok(client, admin, photo("PNG", (700, 600), alpha=True), "cutout.png", "image/png")
    assert t["mime"] == "image/png" and (t["width"], t["height"]) == (700, 600)
    im = Image.open(io.BytesIO(fetch(client, t["url"])[0]))
    assert im.mode == "RGBA" and im.getpixel((5, 5))[3] == 0 and im.getpixel((350, 300))[3] == 255
    # declared type and extension are ignored: a JPEG named .png is accepted as what it really is
    assert up_ok(client, admin, photo("JPEG"), "really-a-jpeg.png", "image/png")["mime"] == "image/jpeg"


def test_large_transparent_and_palette_pngs_are_reduced_correctly():
    out, mime, w, h = storage.process_profile_photo(photo("PNG", (2600, 2000), alpha=True))
    im = Image.open(io.BytesIO(out))
    assert mime == "image/png" and (w, h) == (800, 615) and im.mode == "RGBA"
    assert im.getpixel((2, 2))[3] == 0 and im.getpixel((400, 307))[3] == 255  # transparency kept after reduction
    r, g, b, _ = im.getpixel((400, 307))
    assert abs(r - 30) < 12 and abs(g - 120) < 12 and abs(b - 200) < 12  # colours unchanged
    pal = io.BytesIO()
    Image.open(io.BytesIO(photo("PNG", (3000, 2000)))).convert("P").save(pal, "PNG")
    out, mime, w, h = storage.process_profile_photo(pal.getvalue())
    assert mime == "image/jpeg" and w == 800 and abs(h - 533) <= 1  # 3:2 kept (±1 px rounding)


def test_process_profile_photo_service_limits():
    with pytest.raises(storage.InvalidUpload, match="dimensions are too large"):
        storage.process_profile_photo(png_header_only(20000, 20000))  # refused from the header, never decoded
    with pytest.raises(storage.InvalidUpload, match="dimensions are too large"):
        storage.process_profile_photo(png_header_only(6000, 4500))  # 27 MP > 25 MP
    with pytest.raises(storage.InvalidUpload, match="maximum 16 megapixels"):
        storage.process_profile_photo(png_header_only(4500, 4000))  # PNG is decoded at full size: 16 MP limit
    assert Image.MAX_IMAGE_PIXELS == storage.MAX_PIXELS  # global limit restored for other uploads


# ------------------------------------------------------------------ validation
@pytest.mark.parametrize(("data", "name", "mime"), [
    (b"GIF89a" + b"\x00" * 100, "anim.gif", "image/gif"),
    (b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>', "x.svg", "image/svg+xml"),
    (b"MZ\x90\x00" + b"\x00" * 200, "setup.exe", "application/octet-stream"),
    (b"%PDF-1.4 not an image", "doc.pdf", "application/pdf"),
    (b"hello", "notes.jpg", "image/jpeg"),
])
def test_unsupported_files_are_rejected(client, revised, admin, data, name, mime):  # noqa: F811
    r = up(client, admin, data, name, mime)
    assert r.status_code == 422
    assert "PNG, JPG or JPEG" in r.json()["detail"]


def test_webp_gif_corrupted_oversized_and_huge_images_are_rejected(client, revised, admin):  # noqa: F811
    for fmt in ("WEBP", "GIF", "BMP"):
        buf = io.BytesIO()
        Image.new("RGB", (64, 64), (10, 20, 30)).save(buf, fmt)
        r = up(client, admin, buf.getvalue(), f"x.{fmt.lower()}", "image/jpeg")
        assert r.status_code == 422 and "Unsupported file type" in r.json()["detail"], fmt
    jpg = photo("JPEG")
    r = up(client, admin, jpg[: len(jpg) // 3])  # truncated download
    assert r.status_code == 422 and "not a valid image or is damaged" in r.json()["detail"]
    r = up(client, admin, png_header_only(20000, 20000), "bomb.png", "image/png")
    assert r.status_code == 422 and "dimensions are too large" in r.json()["detail"]
    r = up(client, admin, b"\xff\xd8\xff" + b"\x00" * (5 * 1024 * 1024))  # just over 5 MB
    assert r.status_code == 413 and "larger than 5 MB" in r.json()["detail"]
    r = up(client, admin, b"")
    assert r.status_code == 422
    with SessionLocal() as db:
        assert not db.scalars(select(MediaAsset).where(MediaAsset.kind == "client_photo")).all()  # nothing stored


def test_only_the_administrator_can_upload_photos(client, revised, admin, make_user):  # noqa: F811
    assert client.post(f"{API}/admin/identities/photos", files={"file": ("p.jpg", photo(), "image/jpeg")}
                       ).status_code == 401
    someone = make_user()
    r = client.post(f"{API}/admin/identities/photos", files={"file": ("p.jpg", photo(), "image/jpeg")},
                    headers=someone.headers)
    assert r.status_code in (401, 403, 404)
    a = up_ok(client, admin)
    assert client.get(f"{API}/media/{a['id']}").status_code == 422  # bytes need a signed link
    assert client.get(f"{API}/media/{a['id']}?exp=9999999999&sig=forged").status_code == 403


def test_only_photo_uploads_are_accepted_as_the_profile_photo(client, revised, admin):  # noqa: F811
    card = client.post(f"{API}/admin/identities/card-images", data={"side": "front"},
                       files={"file": ("card.png", png_bytes(), "image/png")}, headers=admin.headers).json()
    r = client.post(f"{API}/admin/identities", json={**CLIENT, "photo_asset_id": card["id"]}, headers=admin.headers)
    assert r.status_code == 422  # a visiting card image can never become the personal photo
    import uuid
    r = client.post(f"{API}/admin/identities", json={**CLIENT, "photo_asset_id": str(uuid.uuid4())},
                    headers=admin.headers)
    assert r.status_code == 422


# ------------------------------------------------------------------ scenarios A and B
def test_scenario_b_no_photo_save_publish_qr_and_public_profile(client, revised, admin):  # noqa: F811
    d = create(client, admin)
    assert d["photo_asset_id"] is None and d["photo_url"] is None
    d = publish(client, admin, d)
    assert d["state"] == "published" and d["qr"]["status"] == "active"
    assert decode_png(client.get(f"{API}/admin/identities/{d['id']}/qr.png", headers=admin.headers).content) == \
        [d["qr"]["url"]]
    assert scan(client, d["qr"]["token"])["path"] == f"/p/{d['slug']}?src=qr"
    p = public(client, d["slug"]).json()
    assert p["result"] == "ok" and p["photo_url"] is None
    c = p["content"]
    assert (c["display_name"], c["title"], c["visiting"]["business_name"]) == \
        ("Nandini Rao", "Chief Architect", "Banyan Design Studio")
    assert c["phone"] == "+91 90000 22222" and c["email"] == "nandini@example.com"
    assert c["visiting"]["website"] == "https://example.com" and c["visiting"]["address"] == "12 Lake Road, Hyderabad"
    assert c["about"] == "Designs calm, light-filled workplaces."
    assert c["sections"]["social_links"][0]["url"] == "https://www.linkedin.com/in/example"
    v = client.get(f"{API}/public/profiles/{d['slug']}/vcard")
    assert v.status_code == 200 and "Nandini Rao" in v.text


def test_scenario_a_create_with_png_or_jpeg_photo(client, revised, admin):  # noqa: F811
    for data, name, mime in ((photo("PNG"), "a.png", "image/png"), (photo("JPEG"), "b.jpeg", "image/jpeg"),
                             (photo("JPEG"), "c.jpg", "image/jpeg")):
        a = up_ok(client, admin, data, name, mime)
        d = create(client, admin, photo_asset_id=a["id"])
        assert d["photo_asset_id"] == a["id"] and d["photo_url"]
        assert public(client, d["slug"]).status_code == 404  # nothing public before publishing
        d = publish(client, admin, d)
        p = public(client, d["slug"]).json()
        data2, ctype = fetch(client, p["photo_url"])
        assert ctype == "image/jpeg" and Image.open(io.BytesIO(data2)).format == "JPEG"


# ------------------------------------------------------------------ QR stability through add / replace / remove
def test_add_replace_remove_photo_keeps_qr_identity_and_physical_card(client, revised, admin):  # noqa: F811
    d = publish(client, admin, create(client, admin))
    ident = identity(client, admin, d)
    _id, slug, page_url, _qr_id, token, qr_url, decoded = ident
    assert decoded == [qr_url] and qr_url.endswith(f"/q/{token}") and page_url.endswith(f"/p/{slug}")
    card0 = card_pixels(client, admin, d["id"])
    assert public(client, slug).json()["photo_url"] is None

    # add: saved but unpublished -> still private
    first = up_ok(client, admin, photo("JPEG"))
    d = save(client, admin, d, photo_asset_id=first["id"])
    assert d["has_unpublished_changes"] and d["photo_asset_id"] == first["id"]
    assert public(client, slug).json()["photo_url"] is None
    prev = client.get(f"{API}/admin/identities/{d['id']}/preview", headers=admin.headers).json()
    assert prev["photo_url"] and prev["preview"] is True  # the admin can preview it
    d = publish(client, admin, d)
    assert scan(client, token)["slug"] == slug  # the ORIGINAL QR code
    p = public(client, slug).json()
    assert p["content"]["photo_asset_id"] == first["id"]
    assert fetch(client, p["photo_url"])[1] == "image/jpeg"
    assert identity(client, admin, d) == ident
    assert card_pixels(client, admin, d["id"]) == card0  # photo never on the physical card

    # replace: the published version keeps showing the old photo until the change is published
    second = up_ok(client, admin, photo("PNG", (900, 900)), "new.png", "image/png")
    d = save(client, admin, d, photo_asset_id=second["id"])
    assert public(client, slug).json()["content"]["photo_asset_id"] == first["id"]
    d = publish(client, admin, d)
    assert scan(client, token)["slug"] == slug
    assert public(client, slug).json()["content"]["photo_asset_id"] == second["id"]
    assert identity(client, admin, d) == ident
    assert card_pixels(client, admin, d["id"]) == card0
    with SessionLocal() as db:
        assert db.get(MediaAsset, __import__("uuid").UUID(first["id"])) is not None  # never deleted on replace

    # remove
    d = save(client, admin, d, photo_asset_id=None)
    assert public(client, slug).json()["content"]["photo_asset_id"] == second["id"]
    d = publish(client, admin, d)
    assert scan(client, token)["result"] == "ok"
    p = public(client, slug).json()
    assert p["result"] == "ok" and p["photo_url"] is None and p["content"]["display_name"] == "Nandini Rao"
    assert identity(client, admin, d) == ident
    assert card_pixels(client, admin, d["id"]) == card0
    assert d["version"] == 4

    with SessionLocal() as db:  # one QR row, the same token, every scan logged against it
        prof = db.get(Profile, __import__("uuid").UUID(d["id"]))
        qrs = db.scalars(select(QRCode).where(QRCode.profile_id == prof.id)).all()
        assert [q.token for q in qrs] == [token]
        assert len(db.scalars(select(QRScanLog).where(QRScanLog.qr_id == qrs[0].id)).all()) == 3  # the three scans above
        assert prof.slug == slug


def test_photo_change_keeps_every_other_detail(client, revised, admin):  # noqa: F811
    logo = upload(client, admin, kind="logo").json()  # a company logo saved before this feature
    d = publish(client, admin, create(client, admin, logo_asset_id=logo["id"], whatsapp="+91 90000 33333",
                                      maps_url="https://maps.google.com/?q=Hyderabad",
                                      services=[{"name": "Interior design", "description": None}]))
    before = {k: v for k, v in d.items() if k not in ("photo_asset_id", "photo_url", "updated_at", "logo_url",
                                                      "has_unpublished_changes", "card_front_url", "card_back_url",
                                                      "qr")}
    a = up_ok(client, admin)
    d = publish(client, admin, save(client, admin, d, photo_asset_id=a["id"]))
    after = {k: v for k, v in d.items() if k in before}
    assert {k: v for k, v in after.items() if k not in ("version", "published_at")} == \
        {k: v for k, v in before.items() if k not in ("version", "published_at")}
    assert d["logo_asset_id"] == logo["id"]  # the old logo is kept, not turned into the photo
    p = public(client, d["slug"]).json()
    assert p["logo_url"] and p["photo_url"] and p["content"]["photo_asset_id"] == a["id"]
    assert p["content"]["visiting"]["business_logo_asset_id"] == logo["id"]


# ------------------------------------------------------------------ isolation between clients
def test_a_photo_cannot_be_attached_to_another_client(client, revised, admin):  # noqa: F811
    a = up_ok(client, admin)
    one = publish(client, admin, create(client, admin, photo_asset_id=a["id"]))
    r = client.post(f"{API}/admin/identities", json={**CLIENT, "full_name": "Arjun Menon", "photo_asset_id": a["id"]},
                    headers=admin.headers)
    assert r.status_code == 422 and "another client" in r.json()["detail"]
    two = create(client, admin, full_name="Arjun Menon")
    r = client.put(f"{API}/admin/identities/{two['id']}", json=payload(two, photo_asset_id=a["id"]),
                   headers=admin.headers)
    assert r.status_code == 422
    # still refused after client one replaced it in the working copy: its published version shows it
    save(client, admin, one, photo_asset_id=None)
    r = client.put(f"{API}/admin/identities/{two['id']}", json=payload(two, photo_asset_id=a["id"]),
                   headers=admin.headers)
    assert r.status_code == 422
    # saving client one again with its own photo is fine
    save(client, admin, one, photo_asset_id=a["id"])


def test_deleting_a_client_removes_only_its_own_photos(client, revised, admin):  # noqa: F811
    old, cur, other = up_ok(client, admin), up_ok(client, admin), up_ok(client, admin)
    card = client.post(f"{API}/admin/identities/card-images", data={"side": "front"},
                       files={"file": ("card.png", png_bytes(), "image/png")}, headers=admin.headers).json()
    keep = publish(client, admin, create(client, admin, full_name="Arjun Menon", photo_asset_id=other["id"],
                                         card_front_asset_id=card["id"]))
    d = publish(client, admin, create(client, admin, photo_asset_id=old["id"]))
    d = save(client, admin, d, photo_asset_id=cur["id"])  # old: only in the published version; cur: working copy
    assert client.delete(f"{API}/admin/identities/{d['id']}", headers=admin.headers).status_code == 204
    import uuid
    with SessionLocal() as db:
        assert db.get(MediaAsset, uuid.UUID(old["id"])) is None and db.get(MediaAsset, uuid.UUID(cur["id"])) is None
        assert db.get(MediaAsset, uuid.UUID(other["id"])) is not None
        assert db.get(MediaAsset, uuid.UUID(card["id"])) is not None
    p = public(client, keep["slug"]).json()
    assert p["photo_url"] and fetch(client, p["photo_url"])[1] == "image/jpeg"


def test_existing_png_photo_assets_still_work(client, revised, admin):  # noqa: F811
    legacy = upload(client, admin, kind="photo").json()  # uploaded through the earlier PNG-only photo field
    d = publish(client, admin, create(client, admin, photo_asset_id=legacy["id"]))
    assert public(client, d["slug"]).json()["photo_url"]
    save(client, admin, d, designation="Principal Architect")  # re-saving keeps it


def test_photos_persist_in_database_storage_like_the_hosted_backend(client, revised, admin, monkeypatch):  # noqa: F811
    """Render Free has no persistent disk: STORAGE_BACKEND=database keeps the bytes in `stored_files`."""
    from app.core.config import get_settings
    from app.models import StoredFile
    monkeypatch.setattr(get_settings(), "storage_backend", "database")
    a = up_ok(client, admin, photo("JPEG", (2000, 1500)))
    d = publish(client, admin, create(client, admin, photo_asset_id=a["id"]))
    data, ctype = fetch(client, public(client, d["slug"]).json()["photo_url"])
    assert ctype == "image/jpeg" and Image.open(io.BytesIO(data)).size == (800, 600)
    with SessionLocal() as db:
        key = db.get(MediaAsset, __import__("uuid").UUID(a["id"])).storage_key
        row = db.get(StoredFile, key)
        assert row is not None and row.size == len(data) < 400_000  # small: database space on the free plan


# ------------------------------------------------------------------ storage growth (Neon free plan)
def test_only_abandoned_uploads_are_cleaned_up_never_a_referenced_photo(client, revised, admin):  # noqa: F811
    """Uploaded but never saved for 24 h -> deleted on the next upload. Kept: photos in any client's draft, published
    version or earlier version, recent uploads, and every other kind of file."""
    import uuid
    from datetime import UTC, datetime, timedelta

    from app.models import StoredFile
    draft_only, published, replaced, abandoned, recent = (up_ok(client, admin) for _ in range(5))
    logo = upload(client, admin, kind="logo").json()
    card = client.post(f"{API}/admin/identities/card-images", data={"side": "front"},
                       files={"file": ("card.png", png_bytes(), "image/png")}, headers=admin.headers).json()
    create(client, admin, full_name="Arjun Menon", photo_asset_id=draft_only["id"])  # never published
    d = publish(client, admin, create(client, admin, photo_asset_id=replaced["id"], logo_asset_id=logo["id"],
                                      card_front_asset_id=card["id"]))
    publish(client, admin, save(client, admin, d, photo_asset_id=published["id"]))  # `replaced` only in v1 now
    old = datetime.now(UTC) - timedelta(days=3)
    with SessionLocal() as db:
        for a in (draft_only, published, replaced, abandoned, logo, card):
            db.get(MediaAsset, uuid.UUID(a["id"])).created_at = old
        abandoned_key = db.get(MediaAsset, uuid.UUID(abandoned["id"])).storage_key
        db.commit()
    up_ok(client, admin)  # any upload runs the cleanup
    with SessionLocal() as db:
        gone = {a["id"] for a in (draft_only, published, replaced, abandoned, recent, logo, card)
                if db.get(MediaAsset, uuid.UUID(a["id"])) is None}
        assert gone == {abandoned["id"]}
        assert db.get(StoredFile, abandoned_key) is None or not storage.exists(abandoned_key)
    p = public(client, d["slug"]).json()
    assert p["content"]["photo_asset_id"] == published["id"] and fetch(client, p["photo_url"])[1] == "image/jpeg"
    # a form left open past the cleanup gets a clear message, not a broken photo
    r = client.post(f"{API}/admin/identities", json={**CLIENT, "photo_asset_id": abandoned["id"]},
                    headers=admin.headers)
    assert r.status_code == 422 and "upload the photo again" in r.json()["detail"]
