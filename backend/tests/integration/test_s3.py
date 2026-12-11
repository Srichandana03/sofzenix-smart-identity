"""Real S3-compatible object storage (local SeaweedFS): upload, presigned download, private access, deletion and
generated documents. Not a verification of AWS S3 / R2 themselves."""
import io
import time

import httpx
import pytest
from PIL import Image

from app.core.config import get_settings
from app.services import storage

from ..conftest import API, approved_design, approved_profile, paid_order, png_bytes


def head(client, key):
    try:
        client.head_object(Bucket=get_settings().s3_bucket, Key=key)
        return True
    except client.exceptions.ClientError:
        return False


def upload_photo(client, owner, exif=True):
    # a gallery image: JPEG is still accepted there (photos and logos are PNG-only, see test_png_photo_stays_png)
    r = client.post(f"{API}/media", data={"kind": "gallery"},
                    files={"file": ("me.jpg", png_bytes(exif=exif), "image/jpeg")}, headers=owner.headers)
    assert r.status_code == 201, r.text
    return r.json()


def test_upload_lands_in_the_bucket_and_presigned_url_downloads_it(client, s3, make_user, db):
    from app.models import MediaAsset
    owner = make_user()
    a = upload_photo(client, owner)
    key = db.get(MediaAsset, __import__("uuid").UUID(a["id"])).storage_key
    obj = s3.get_object(Bucket=get_settings().s3_bucket, Key=key)
    assert obj["ContentType"] == "image/jpeg"
    data = obj["Body"].read()
    assert b"SecretCam" not in data  # re-encoded: EXIF stripped before storage
    assert a["url"].startswith(get_settings().s3_endpoint_url) and "X-Amz-Signature=" in a["url"]
    r = httpx.get(a["url"])
    assert r.status_code == 200 and r.content == data
    assert Image.open(io.BytesIO(r.content)).format == "JPEG"


def test_bucket_is_private_and_signatures_are_checked(client, s3, make_user, db):
    from app.models import MediaAsset
    owner = make_user()
    a = upload_photo(client, owner)
    key = db.get(MediaAsset, __import__("uuid").UUID(a["id"])).storage_key
    base = f"{get_settings().s3_endpoint_url}/{get_settings().s3_bucket}"
    assert httpx.get(f"{base}/{key}").status_code == 403  # anonymous object read
    assert httpx.get(f"{base}?list-type=2").status_code == 403  # anonymous listing
    tampered = a["url"].replace("X-Amz-Signature=", "X-Amz-Signature=0")
    assert httpx.get(tampered).status_code == 403
    other_key = a["url"].replace(key, key.replace(".jpg", "x.jpg"))
    assert httpx.get(other_key).status_code == 403  # a signature is bound to its object


def test_presigned_url_expires(client, s3, make_user, db):
    from app.models import MediaAsset
    owner = make_user()
    a = upload_photo(client, owner)
    asset = db.get(MediaAsset, __import__("uuid").UUID(a["id"]))
    url = storage.signed_url(asset.id, asset.storage_key, asset.mime, seconds=1)
    assert httpx.get(url).status_code == 200
    time.sleep(2.5)
    assert httpx.get(url).status_code == 403


def test_only_authorised_users_get_download_urls(client, s3, make_user, admin):
    owner, stranger = make_user(), make_user()
    a = upload_photo(client, owner)
    assert client.get(f"{API}/media/{a['id']}/url", headers=stranger.headers).status_code == 404
    assert client.get(f"{API}/media/{a['id']}/url").status_code == 401
    assert client.get(f"{API}/media/{a['id']}/url", headers=owner.headers).status_code == 200
    assert client.get(f"{API}/media/{a['id']}/url", headers=admin.headers).status_code == 200
    # the app's own signed link redirects to a short-lived presigned bucket URL
    exp = int(time.time()) + 60
    r = client.get(f"{API}/media/{a['id']}", params={"exp": exp, "sig": storage._sig(a["id"], exp)},
                   follow_redirects=False)
    assert r.status_code in (302, 307) and "X-Amz-Signature=" in r.headers["location"]
    assert client.get(f"{API}/media/{a['id']}", params={"exp": exp, "sig": "bad"}).status_code == 403


def test_delete_removes_the_object(client, s3, make_user, db):
    from app.models import MediaAsset
    owner, stranger = make_user(), make_user()
    a = upload_photo(client, owner)
    key = db.get(MediaAsset, __import__("uuid").UUID(a["id"])).storage_key
    assert head(s3, key)
    assert client.delete(f"{API}/media/{a['id']}", headers=stranger.headers).status_code == 404
    assert head(s3, key)
    assert client.delete(f"{API}/media/{a['id']}", headers=owner.headers).status_code == 204
    assert not head(s3, key)
    assert httpx.get(a["url"]).status_code == 404


def test_invoice_pdf_is_stored_privately_in_the_bucket(client, s3, make_user, admin, db):
    from sqlalchemy import select

    from app.models import Invoice, MediaAsset
    owner = make_user()
    p = approved_profile(client, owner, admin)
    d = approved_design(client, owner, admin, p["id"], code="original")
    order = paid_order(client, owner, d["id"])
    inv = db.scalar(select(Invoice).where(Invoice.order_id == __import__("uuid").UUID(order["id"])))
    asset = db.get(MediaAsset, inv.pdf_asset_id)
    body = s3.get_object(Bucket=get_settings().s3_bucket, Key=asset.storage_key)["Body"].read()
    assert body.startswith(b"%PDF-")
    assert httpx.get(f"{get_settings().s3_endpoint_url}/{get_settings().s3_bucket}/{asset.storage_key}").status_code == 403


@pytest.mark.parametrize("public", ["http://localhost:8088", "https://files.example.com"])
def test_public_endpoint_is_used_for_presigned_urls(s3, monkeypatch, public):
    monkeypatch.setattr(get_settings(), "s3_public_endpoint_url", public)
    url = storage.signed_url("x", "media/photo/abc.jpg", "image/jpeg")
    assert url.startswith(f"{public}/{get_settings().s3_bucket}/media/photo/abc.jpg?")


def test_png_photo_stays_png_with_transparency(client, s3, make_user, db):
    from app.models import MediaAsset
    owner = make_user()
    r = client.post(f"{API}/media", data={"kind": "photo"},
                    files={"file": ("me.png", png_bytes(mode="RGBA", color=(0, 0, 0, 0)), "image/png")},
                    headers=owner.headers)
    assert r.status_code == 201, r.text
    key = db.get(MediaAsset, __import__("uuid").UUID(r.json()["id"])).storage_key
    obj = s3.get_object(Bucket=get_settings().s3_bucket, Key=key)
    assert obj["ContentType"] == "image/png"
    im = Image.open(io.BytesIO(obj["Body"].read()))
    assert im.format == "PNG" and im.mode == "RGBA" and im.getpixel((0, 0))[3] == 0
