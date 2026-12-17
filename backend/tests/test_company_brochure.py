"""Optional company brochure (client request 2026-12-12).

The administrator may add, preview, replace or remove one brochure per client (PDF, PNG, JPG/JPEG, up to
BROCHURE_MAX_MB, 2 MB by default). Visitors see it on the public digital profile once published, never on the physical
visiting card. Files are stored and served byte-for-byte. Brochure and photo are independent and optional, and no
brochure change touches the client's id, slug, QR token, QR destination or scan history. All companies, people and
files here are fictional / synthetic."""
import io
import struct
import uuid
import zipfile
import zlib
from datetime import UTC, datetime, timedelta

import pytest
from PIL import Image, ImageDraw
from pypdf import PdfReader, PdfWriter
from pypdf.generic import DictionaryObject, NameObject, TextStringObject
from sqlalchemy import select

from app.db.session import SessionLocal
from app.models import MediaAsset, Profile, QRCode, QRScanLog, StoredFile
from app.services import storage
from tests.conftest import API, png_bytes
from tests.test_profile_photo import (
    CLIENT,
    card_pixels,
    create,
    identity,
    publish,
    up_ok,
)
from tests.test_revised_scope import public, revised, scan, upload  # noqa: F401 - fixture


# ------------------------------------------------------------------ synthetic brochures
def page_image(n: int, size=(1240, 1754), noise=False) -> Image.Image:
    im = Image.new("RGB", size, (250, 247, 240))
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, size[0], 220), fill=(20, 60, 110))
    d.text((60, 80), f"Banyan Design Studio - brochure page {n}", fill="white")
    d.text((60, 400), "Workplace interiors, lighting design, furniture.", fill=(30, 30, 30))
    if noise:
        im.paste(Image.effect_noise((size[0], 600), 90).convert("RGB"), (0, 900))
    return im


def pdf_bytes(pages=1, noise=False) -> bytes:
    ims = [page_image(i + 1, noise=noise) for i in range(pages)]
    buf = io.BytesIO()
    ims[0].save(buf, "PDF", save_all=True, append_images=ims[1:], resolution=150)
    return buf.getvalue()


def image_bytes(fmt="PNG", size=(1240, 1754)) -> bytes:
    buf = io.BytesIO()
    page_image(1, size).save(buf, fmt)
    return buf.getvalue()


def rewrite(pdf: bytes, change) -> bytes:
    w = PdfWriter(clone_from=io.BytesIO(pdf))
    change(w)
    out = io.BytesIO()
    w.write(out)
    return out.getvalue()


def png_chunk(t: bytes, d: bytes) -> bytes:
    return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)


def png_zlib_bomb() -> bytes:
    """Header says 1000 x 1000 RGB (3 MB of pixel data); the IDAT inflates to 200 MB."""
    big = zlib.compress(b"\x00" * 200_000_000, 9)
    return (storage.PNG_SIGNATURE + png_chunk(b"IHDR", struct.pack(">IIBBBBB", 1000, 1000, 8, 2, 0, 0, 0))
            + png_chunk(b"IDAT", big) + png_chunk(b"IEND", b""))


# ------------------------------------------------------------------ helpers
def bup(client, admin, data, name="brochure.pdf", mime="application/pdf", **form):
    return client.post(f"{API}/admin/identities/brochures", files={"file": (name, data, mime)}, data=form,
                       headers=admin.headers)


def bup_ok(client, admin, data=None, name="brochure.pdf", mime="application/pdf", **form) -> dict:
    r = bup(client, admin, pdf_bytes() if data is None else data, name, mime, **form)
    assert r.status_code == 201, r.text
    return r.json()


def payload(d: dict, **changes) -> dict:
    keys = ("full_name", "designation", "company_name", "mobile", "whatsapp", "email", "website", "office_address",
            "maps_url", "about_person", "about_company", "services", "products", "social_links", "additional_info",
            "photo_asset_id", "logo_asset_id", "brochure_asset_id", "card_front_asset_id", "card_back_asset_id",
            "ocr_text", "card_qr_text")
    return {**{k: d.get(k) for k in keys}, **changes}


def save(client, admin, d, **changes) -> dict:
    r = client.put(f"{API}/admin/identities/{d['id']}", json=payload(d, **changes), headers=admin.headers)
    assert r.status_code == 200, r.text
    return r.json()


def get(client, url, **params):
    return client.get(url, params=params or None)


# ------------------------------------------------------------------ validation (service)
def test_valid_brochures_are_accepted_and_kept_byte_for_byte():
    one, many = pdf_bytes(1), pdf_bytes(12)
    assert storage.validate_brochure(one) == ("application/pdf", None, None, 1)
    assert storage.validate_brochure(many) == ("application/pdf", None, None, 12)
    assert storage.validate_brochure(image_bytes("PNG"))[:3] == ("image/png", 1240, 1754)
    assert storage.validate_brochure(image_bytes("JPEG"))[:3] == ("image/jpeg", 1240, 1754)
    # benign PDF features stay allowed: "open at page 2" and an ordinary web link
    def view_and_link(w):
        w.open_destination = w.pages[1]
        w.add_uri(0, "https://example.com", [50, 50, 200, 80])
    assert storage.validate_brochure(rewrite(many, view_and_link))[0] == "application/pdf"


@pytest.mark.parametrize("data", [
    b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>',
    b"MZ\x90\x00\x03\x00\x00\x00" + b"\x00" * 200,  # Windows executable
    b"\x7fELF" + b"\x00" * 200,
    b"GIF89a" + b"\x00" * 200,
    b"RIFF\x00\x00\x00\x00WEBPVP8 " + b"\x00" * 200,
    b"PK\x03\x04" + b"\x00" * 200,  # zip / docx
    b"<html><body>brochure</body></html>",
    b"just text",
], ids=["svg", "exe", "elf", "gif", "webp", "zip", "html", "text"])
def test_unsupported_types_are_rejected(data):
    with pytest.raises(storage.InvalidUpload, match="Unsupported file type"):
        storage.validate_brochure(data)


def test_damaged_files_are_rejected():
    pdf = pdf_bytes(2)
    for bad in (pdf[: len(pdf) // 2], b"%PDF-1.7\n" + b"\x00garbage" * 100 + b"\n%%EOF\n"):
        with pytest.raises(storage.InvalidUpload, match="damaged"):
            storage.validate_brochure(bad)
    png = bytearray(image_bytes("PNG"))
    png[200] ^= 0xFF  # CRC no longer matches
    for bad in (bytes(png), image_bytes("PNG")[:-500], png_zlib_bomb()):
        with pytest.raises(storage.InvalidUpload, match="damaged"):
            storage.validate_brochure(bad)
    with pytest.raises(storage.InvalidUpload, match="damaged"):
        storage.validate_brochure(image_bytes("JPEG")[:-3000])


def test_huge_image_dimensions_are_rejected_without_decoding():
    from tests.test_profile_photo import png_header_only
    with pytest.raises(storage.InvalidUpload, match="too large"):
        storage.validate_brochure(png_header_only(20000, 20000))


def _launch(w):
    w.pages[0][NameObject("/AA")] = DictionaryObject({NameObject("/O"): DictionaryObject(
        {NameObject("/S"): NameObject("/Launch"), NameObject("/F"): TextStringObject("calc.exe")})})


@pytest.mark.parametrize("change", [
    lambda w: w._root_object.__setitem__(NameObject("/OpenAction"), DictionaryObject(
        {NameObject("/S"): NameObject("/JavaScript"), NameObject("/JS"): TextStringObject("app.alert('hello');")})),
    lambda w: w.add_attachment("notes.txt", b"attached file"),
    _launch,
], ids=["javascript", "attachment", "launch"])
def test_pdfs_with_active_content_are_rejected(change):
    with pytest.raises(storage.InvalidUpload, match="scripts, attachments"):
        storage.validate_brochure(rewrite(pdf_bytes(2), change))


def test_encrypted_pdfs_are_rejected():
    with pytest.raises(storage.InvalidUpload, match="password-protected"):
        storage.validate_brochure(rewrite(pdf_bytes(1), lambda w: w.encrypt("secret", algorithm="RC4-128")))


def test_card_png_check_no_longer_decodes_but_still_catches_damage():
    """Visiting card uploads: same acceptance as before, verified without decoding into memory."""
    good = png_bytes()
    assert storage.validate_png_original(good) == Image.open(io.BytesIO(good)).size
    big = io.BytesIO()
    Image.new("RGBA", (3000, 2000), (10, 10, 10, 255)).save(big, "PNG")
    assert storage.validate_png_original(big.getvalue()) == (3000, 2000)
    bad = bytearray(good)
    bad[60] ^= 0xFF
    with pytest.raises(storage.InvalidUpload):
        storage.validate_png_original(bytes(bad))


def test_file_names_are_sanitised():
    f = storage.brochure_filename
    assert f("../../etc/passwd.pdf", "application/pdf") == "passwd.pdf"
    assert f("C:\\Users\\x\\Company Profile 2026.PDF", "application/pdf") == "Company Profile 2026.pdf"
    assert f("brochure.exe", "application/pdf") == "brochure.pdf"  # the real type decides the extension
    n = f('a"b\r\nContent-Type: text/html;.png', "image/png")
    assert n.endswith(".png") and not set('"\r\n/\\;:<>') & set(n)
    assert f("", "image/jpeg") == "brochure.jpg" and f(None, "image/png") == "brochure.png"
    assert f("ಕಂಪನಿ ಪರಿಚಯ.pdf", "application/pdf").endswith(".pdf")
    h = storage.content_disposition("attachment", 'Ann"ual.pdf')
    assert h.startswith('attachment; filename="Annual.pdf"; filename*=UTF-8\'\'')


# ------------------------------------------------------------------ upload endpoint
def test_upload_limits_messages_and_admin_only(client, revised, admin, make_user, monkeypatch):  # noqa: F811
    from app.core.config import get_settings
    lim = client.get(f"{API}/admin/identities/upload-limits", headers=admin.headers).json()
    assert lim["brochure_max_mb"] == 2 and lim["photo_max_mb"] == 5
    big = pdf_bytes(1) + b"%" + b"0" * (2 * 1024 * 1024)
    r = bup(client, admin, big)
    assert r.status_code == 413 and r.json()["detail"] == ("The brochure is larger than 2 MB. Please upload a "
                                                           "smaller file.")
    near = pdf_bytes(4, noise=True)
    assert 1_000_000 < len(near) <= 2 * 1024 * 1024, len(near)
    assert bup_ok(client, admin, near)["bytes"] == len(near)
    monkeypatch.setattr(get_settings(), "brochure_max_mb", 1)  # centrally configurable
    r = bup(client, admin, near)
    assert r.status_code == 413 and "larger than 1 MB" in r.json()["detail"]
    monkeypatch.undo()
    assert bup(client, admin, b"").status_code == 422
    r = bup(client, admin, b"<svg/>", "brochure.pdf")  # name and declared type are ignored
    assert r.status_code == 422 and "Unsupported file type" in r.json()["detail"]
    assert client.post(f"{API}/admin/identities/brochures",
                       files={"file": ("b.pdf", pdf_bytes(), "application/pdf")}).status_code == 401
    user = make_user("viewer@example.com")
    assert bup(client, user, pdf_bytes()).status_code in (401, 403, 404)


def test_uploaded_name_type_and_size_are_reported(client, revised, admin):  # noqa: F811
    data = pdf_bytes(3)
    b = bup_ok(client, admin, data, name="../Banyan Company Profile.exe")
    assert b["name"] == "Banyan Company Profile.pdf" and b["mime"] == "application/pdf"
    assert b["bytes"] == len(data) and b["pages"] == 3 and b["reused"] is False
    assert "scope=admin" in b["view_url"] and b["download_url"].endswith("&dl=1")
    r = client.get(b["view_url"])
    assert r.status_code == 200 and r.content == data  # byte-for-byte, nothing compressed or converted
    assert r.headers["content-type"] == "application/pdf"
    assert r.headers["content-disposition"].startswith('inline; filename="Banyan Company Profile.pdf"')
    assert r.headers["x-content-type-options"] == "nosniff"
    assert "frame-ancestors 'none'" in r.headers["content-security-policy"]
    assert "sandbox" not in r.headers["content-security-policy"]  # sandbox would block the browser's PDF viewer
    r = client.get(b["download_url"])
    assert r.headers["content-disposition"].startswith('attachment; filename="Banyan Company Profile.pdf"')
    png = bup_ok(client, admin, image_bytes("PNG"), "flyer.png", "image/png")
    r = client.get(png["view_url"])
    assert r.headers["content-type"] == "image/png" and "sandbox" in r.headers["content-security-policy"]


# ------------------------------------------------------------------ lifecycle, QR and physical card
def test_add_preview_replace_remove_brochure_keeps_qr_identity_and_physical_card(client, revised, admin):  # noqa: F811
    d = publish(client, admin, create(client, admin))
    ident = identity(client, admin, d)
    token, qr_url, decoded = ident[4], ident[5], ident[6]
    assert decoded == [qr_url]
    slug = d["slug"]
    card0 = card_pixels(client, admin, d["id"])
    assert public(client, slug).json()["brochure"] is None and d["brochure"] is None

    # add: saved but unpublished -> private; the admin can preview it
    pdf = pdf_bytes(4)
    first = bup_ok(client, admin, pdf, "Company Profile.pdf", identity_id=d["id"])
    d = save(client, admin, d, brochure_asset_id=first["asset_id"])
    assert d["has_unpublished_changes"] and d["brochure"]["name"] == "Company Profile.pdf"
    assert public(client, slug).json()["brochure"] is None
    prev = client.get(f"{API}/admin/identities/{d['id']}/preview", headers=admin.headers).json()
    assert prev["brochure"]["mime"] == "application/pdf" and client.get(prev["brochure"]["view_url"]).content == pdf
    forged = prev["brochure"]["view_url"].replace("scope=admin", "scope=public")
    assert client.get(forged).status_code == 403  # the scope is signed
    unscoped = storage.signed_url(first["asset_id"])
    assert client.get(unscoped).status_code == 404  # brochures are never served without a scope

    d = publish(client, admin, d)
    assert scan(client, token)["slug"] == slug  # the ORIGINAL QR code
    b1 = public(client, slug).json()["brochure"]
    assert b1["name"] == "Company Profile.pdf" and b1["bytes"] == len(pdf) and "scope=public" in b1["view_url"]
    v = client.get(b1["view_url"])
    assert v.status_code == 200 and v.content == pdf and v.headers["content-disposition"].startswith("inline")
    dl = client.get(b1["download_url"])
    assert dl.content == pdf and dl.headers["content-disposition"].startswith("attachment")
    assert len(PdfReader(io.BytesIO(dl.content)).pages) == 4  # every page kept
    assert identity(client, admin, d) == ident
    assert card_pixels(client, admin, d["id"]) == card0  # never on the physical card

    # replace with a JPG: the published version keeps offering the PDF until the change is published
    jpg = image_bytes("JPEG")
    second = bup_ok(client, admin, jpg, "flyer.jpg", "image/jpeg")
    d = save(client, admin, d, brochure_asset_id=second["asset_id"])
    assert public(client, slug).json()["brochure"]["asset_id"] == first["asset_id"]
    assert client.get(b1["view_url"]).status_code == 200
    d = publish(client, admin, d)
    b2 = public(client, slug).json()["brochure"]
    assert b2["asset_id"] == second["asset_id"] and client.get(b2["view_url"]).content == jpg
    assert client.get(b1["view_url"]).status_code == 404  # only the latest published brochure is reachable
    assert scan(client, token)["slug"] == slug and identity(client, admin, d) == ident
    assert card_pixels(client, admin, d["id"]) == card0
    with SessionLocal() as db:
        assert db.get(MediaAsset, uuid.UUID(first["asset_id"])) is not None  # kept: version 2 still refers to it

    # remove
    d = save(client, admin, d, brochure_asset_id=None)
    assert public(client, slug).json()["brochure"]["asset_id"] == second["asset_id"]
    d = publish(client, admin, d)
    p = public(client, slug).json()
    assert p["brochure"] is None and p["content"]["display_name"] == "Nandini Rao"
    assert client.get(b2["view_url"]).status_code == 404
    assert scan(client, token)["result"] == "ok" and identity(client, admin, d) == ident
    z = zipfile.ZipFile(io.BytesIO(client.get(f"{API}/admin/identities/{d['id']}/visiting-card",
                                              params={"side": "both"}, headers=admin.headers).content))
    assert sorted(z.namelist()) == sorted(n for n, _ in card0["zip"])  # only the two card sides, no brochure
    assert card_pixels(client, admin, d["id"]) == card0
    assert d["version"] == 4
    with SessionLocal() as db:
        prof = db.get(Profile, uuid.UUID(d["id"]))
        qrs = db.scalars(select(QRCode).where(QRCode.profile_id == prof.id)).all()
        assert [q.token for q in qrs] == [token] and qrs[0].status == "active"
        assert len(db.scalars(select(QRScanLog).where(QRScanLog.qr_id == qrs[0].id)).all()) == 3  # the three scans above


def test_unpublish_or_deactivate_closes_public_brochure_links(client, revised, admin):  # noqa: F811
    b = bup_ok(client, admin)
    d = publish(client, admin, create(client, admin, brochure_asset_id=b["asset_id"]))
    url = public(client, d["slug"]).json()["brochure"]["view_url"]
    assert client.get(url).status_code == 200
    client.post(f"{API}/admin/identities/{d['id']}/deactivate", headers=admin.headers)
    assert client.get(url).status_code == 404
    client.post(f"{API}/admin/identities/{d['id']}/activate", headers=admin.headers)
    assert client.get(url).status_code == 200
    client.post(f"{API}/admin/identities/{d['id']}/unpublish", headers=admin.headers)
    assert client.get(url).status_code == 404


@pytest.mark.parametrize("with_photo,with_brochure", [(True, True), (True, False), (False, True), (False, False)],
                         ids=["A-photo-and-brochure", "B-photo-only", "C-brochure-only", "D-neither"])
def test_photo_and_brochure_are_independent_and_optional(client, revised, admin, with_photo,  # noqa: F811
                                                         with_brochure):
    fields = {}
    if with_photo:
        fields["photo_asset_id"] = up_ok(client, admin)["id"]
    if with_brochure:
        fields["brochure_asset_id"] = bup_ok(client, admin)["asset_id"]
    d = publish(client, admin, create(client, admin, **fields))
    p = public(client, d["slug"]).json()
    assert p["result"] == "ok" and p["content"]["display_name"] == "Nandini Rao"
    assert bool(p["photo_url"]) is with_photo and bool(p["brochure"]) is with_brochure
    assert scan(client, d["qr"]["token"])["slug"] == d["slug"]
    vcf = client.get(f"{API}/public/profiles/{d['slug']}/vcard")
    assert vcf.status_code == 200 and b"Nandini Rao" in vcf.content


def test_a_brochure_cannot_be_attached_to_another_client(client, revised, admin):  # noqa: F811
    b = bup_ok(client, admin)
    a = create(client, admin, brochure_asset_id=b["asset_id"])
    r = client.post(f"{API}/admin/identities", json={**CLIENT, "full_name": "Arjun Menon",
                                                       "brochure_asset_id": b["asset_id"]}, headers=admin.headers)
    assert r.status_code == 422 and "belongs to another client" in r.json()["detail"]
    publish(client, admin, a)
    save(client, admin, a, brochure_asset_id=None)  # only the published version refers to it now
    r = client.post(f"{API}/admin/identities", json={**CLIENT, "brochure_asset_id": b["asset_id"]},
                    headers=admin.headers)
    assert r.status_code == 422 and "belongs to another client" in r.json()["detail"]
    for wrong in (up_ok(client, admin)["id"], upload(client, admin, kind="logo").json()["id"], str(uuid.uuid4())):
        r = client.post(f"{API}/admin/identities", json={**CLIENT, "brochure_asset_id": wrong}, headers=admin.headers)
        assert r.status_code == 422
    r = client.post(f"{API}/admin/identities", json={**CLIENT, "photo_asset_id": bup_ok(client, admin)["asset_id"]},
                    headers=admin.headers)
    assert r.status_code == 422  # a brochure is never accepted as the photo


def test_identical_reupload_for_the_same_client_reuses_the_stored_file(client, revised, admin):  # noqa: F811
    data = pdf_bytes(2)
    d = publish(client, admin, create(client, admin, brochure_asset_id=bup_ok(client, admin, data)["asset_id"]))
    again = bup_ok(client, admin, data, identity_id=d["id"])
    assert again["reused"] is True and again["asset_id"] == d["brochure"]["asset_id"]
    other = create(client, admin, full_name="Arjun Menon")
    fresh = bup_ok(client, admin, data, identity_id=other["id"])  # another client never shares the file
    assert fresh["reused"] is False and fresh["asset_id"] != again["asset_id"]


def test_deleting_a_client_removes_only_its_own_brochures(client, revised, admin):  # noqa: F811
    mine, theirs = bup_ok(client, admin), bup_ok(client, admin)
    a = publish(client, admin, create(client, admin, brochure_asset_id=mine["asset_id"]))
    b = create(client, admin, full_name="Arjun Menon", brochure_asset_id=theirs["asset_id"])
    assert client.delete(f"{API}/admin/identities/{a['id']}", headers=admin.headers).status_code == 204
    with SessionLocal() as db:
        assert db.get(MediaAsset, uuid.UUID(mine["asset_id"])) is None
        assert db.get(MediaAsset, uuid.UUID(theirs["asset_id"])) is not None
    assert client.get(f"{API}/admin/identities/{b['id']}", headers=admin.headers).json()["brochure"]


def test_brochures_persist_in_database_storage_like_the_hosted_backend(client, revised, admin,  # noqa: F811
                                                                       monkeypatch):
    from app.core.config import get_settings
    monkeypatch.setattr(get_settings(), "storage_backend", "database")
    data = pdf_bytes(3)
    b = bup_ok(client, admin, data)
    d = publish(client, admin, create(client, admin, brochure_asset_id=b["asset_id"]))
    assert client.get(public(client, d["slug"]).json()["brochure"]["download_url"]).content == data
    with SessionLocal() as db:
        row = db.get(StoredFile, db.get(MediaAsset, uuid.UUID(b["asset_id"])).storage_key)
        assert row is not None and row.size == len(data) and bytes(row.content) == data


def test_only_abandoned_brochures_are_cleaned_up(client, revised, admin):  # noqa: F811
    """Uploaded but never saved for 24 h -> deleted on the next upload. Kept: brochures in any client's draft,
    published version or earlier version, recent uploads, photos, logos and card images."""
    draft_only, published, replaced, abandoned, recent = (bup_ok(client, admin) for _ in range(5))
    pic = up_ok(client, admin)
    logo = upload(client, admin, kind="logo").json()
    card = client.post(f"{API}/admin/identities/card-images", data={"side": "front"},
                       files={"file": ("card.png", png_bytes(), "image/png")}, headers=admin.headers).json()
    create(client, admin, full_name="Arjun Menon", brochure_asset_id=draft_only["asset_id"])
    d = publish(client, admin, create(client, admin, brochure_asset_id=replaced["asset_id"], photo_asset_id=pic["id"],
                                      logo_asset_id=logo["id"], card_front_asset_id=card["id"]))
    publish(client, admin, save(client, admin, d, brochure_asset_id=published["asset_id"]))
    old = datetime.now(UTC) - timedelta(days=3)
    ids = [x["asset_id"] for x in (draft_only, published, replaced, abandoned)] + [pic["id"], logo["id"], card["id"]]
    with SessionLocal() as db:
        for i in ids:
            db.get(MediaAsset, uuid.UUID(i)).created_at = old
        db.commit()
    bup_ok(client, admin)  # any brochure or photo upload runs the cleanup
    with SessionLocal() as db:
        gone = {i for i in ids + [recent["asset_id"]] if db.get(MediaAsset, uuid.UUID(i)) is None}
    assert gone == {abandoned["asset_id"]}
    r = client.post(f"{API}/admin/identities", json={**CLIENT, "brochure_asset_id": abandoned["asset_id"]},
                    headers=admin.headers)
    assert r.status_code == 422 and "upload the brochure again" in r.json()["detail"]


def test_brochure_privacy_rule_hides_it_like_other_attachments(client, revised, admin):  # noqa: F811
    from app.models import ProfilePrivacy
    b = bup_ok(client, admin)
    d = publish(client, admin, create(client, admin, brochure_asset_id=b["asset_id"]))
    url = public(client, d["slug"]).json()["brochure"]["view_url"]
    with SessionLocal() as db:
        db.add(ProfilePrivacy(profile_id=uuid.UUID(d["id"]), field="attachments", rule="hidden"))
        db.commit()
    assert public(client, d["slug"]).json()["brochure"] is None
    # a link issued before the change keeps working until its signed expiry (at most SIGNED_URL_SECONDS, 1 hour)
    assert client.get(url).status_code == 200
