"""Revised client scope: staff-managed digital visiting cards and employee resumes, PNG images, stable QR codes,
public profiles without login, commercial features switched off (COMMERCE_ENABLED / PUBLIC_SIGNUP_ENABLED false)."""
import io

import pytest
from PIL import Image

from app.core.config import Settings, get_settings
from app.models import RoleName
from tests.conftest import API, png_bytes


@pytest.fixture
def revised(monkeypatch):
    """The application's default configuration for this delivery."""
    s = get_settings()
    monkeypatch.setattr(s, "commerce_enabled", False)
    monkeypatch.setattr(s, "public_signup_enabled", False)
    monkeypatch.setattr(s, "png_only_images", True)
    return s


def upload(client, actor, kind="photo", data=None, name="image.png", mime="image/png"):
    return client.post(f"{API}/media", data={"kind": kind}, files={"file": (name, data or png_bytes(), mime)},
                       headers=actor.headers)


def jpeg_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (300, 300), (10, 10, 10)).save(buf, "JPEG")
    return buf.getvalue()


def transparent_png() -> bytes:
    im = Image.new("RGBA", (200, 200), (0, 0, 0, 0))  # fully transparent background
    for x in range(60, 140):
        for y in range(60, 140):
            im.putpixel((x, y), (201, 169, 97, 255))  # gold square
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


CARD = {"type": "visiting", "full_name": "Ananya Rao", "designation": "Director of Partnerships",
        "company_name": "Sofzenix Technologies", "mobile": "+91 98480 12345", "whatsapp": "+91 98480 12345",
        "email": "ananya@sofzenix.example", "website": "sofzenix.example",
        "office_address": "4th Floor, Hitech City, Hyderabad",
        "about_person": "Leads partnerships.", "about_company": "Digital identity products.",
        "services": [{"name": "Digital visiting cards", "description": "QR-enabled profiles"}],
        "products": [{"name": "PVC smart card"}],
        "social_links": [{"platform": "linkedin", "url": "https://www.linkedin.com/in/ananya-example"}],
        "additional_info": "Available Mon-Sat."}
RESUME = {"type": "resume", "full_name": "Karthik Reddy", "designation": "Senior Software Engineer",
          "company_name": "Sofzenix Technologies", "email": "karthik@sofzenix.example",
          "professional_summary": "Backend engineer with 8 years of experience.",
          "education": [{"institution": "JNTU Hyderabad", "degree": "B.Tech", "end_date": "2016"}],
          "experience": [{"company": "Sofzenix Technologies", "role": "Senior Software Engineer", "is_current": True}],
          "skills": [{"name": "Python"}, {"name": "PostgreSQL"}],
          "projects": [{"title": "Identity platform", "technologies": ["FastAPI"]}],
          "certifications": [{"name": "AWS Certified Developer", "issuer": "AWS"}],
          "achievements": [{"title": "Employee of the year"}]}


def create(client, admin, body=None, **kw):
    r = client.post(f"{API}/admin/identities", json={**(body or CARD), **kw}, headers=admin.headers)
    assert r.status_code == 201, r.text
    return r.json()


def publish(client, admin, iid):
    r = client.post(f"{API}/admin/identities/{iid}/publish", headers=admin.headers)
    assert r.status_code == 200, r.text
    return r.json()


def scan(client, token):
    """What a phone camera does: open the resolver, then the profile page. Never authenticated."""
    r = client.get(f"{API}/public/qr/{token}")
    assert r.status_code == 200, r.text
    return r.json()


def public(client, slug):
    return client.get(f"{API}/public/profiles/{slug}")


# ------------------------------------------------------------------ commercial scope is off
def test_commercial_routes_and_public_signup_are_disabled(client, revised, admin, make_user):
    user = make_user()
    for method, path, who in [
        ("get", "/orders", user), ("post", "/orders", user), ("get", "/products", user),
        ("post", "/payments/create-order", user), ("post", "/payments/webhook", None), ("get", "/company", user),
        ("get", "/printing/jobs", admin), ("get", "/admin/orders", admin), ("get", "/admin/payments", admin),
        ("get", "/admin/refunds", admin), ("get", "/admin/shipments", admin), ("get", "/admin/products", admin),
        ("get", "/admin/analytics/revenue", admin), ("get", "/admin/companies", admin),
        ("get", "/admin/reports/orders.csv", admin), ("get", "/admin/reports/payments.csv", admin),
    ]:
        r = getattr(client, method)(f"{API}{path}", headers=who.headers if who else {},
                                    **({"json": {}} if method == "post" else {}))
        assert r.status_code == 404, (path, r.status_code, r.text)
    for path in ("/auth/register", "/auth/register-company"):
        r = client.post(f"{API}{path}", json={"email": "x@example.com", "password": "Passw0rd!x2026", "name": "X"})
        assert r.status_code == 404, path
    health = client.get(f"{API}/health").json()
    assert health["features"] == {"commerce": False, "public_signup": False} and "payment_provider" not in health
    # staff tools that stay available; staff/user account management is off (single administrator)
    assert client.get(f"{API}/admin/reports/profiles.csv", headers=admin.headers).status_code == 200
    assert client.get(f"{API}/admin/users", headers=admin.headers).status_code == 404
    assert client.post(f"{API}/admin/staff", json={"email": "x@example.com", "name": "X", "role": "admin"},
                       headers=admin.headers).status_code == 404


def test_payment_credentials_are_not_required_without_commerce():
    base = {"app_env": "production", "secret_key": "k" * 40, "cookie_secure": True,
            "public_web_url": "https://cards.sofzenix.com", "database_url": "postgresql+psycopg://u:p@db/x",
            "email_backend": "smtp", "smtp_host": "smtp.example.com", "storage_backend": "s3", "s3_bucket": "b",
            "malware_scanner": "clamav", "cors_origins": ["https://cards.sofzenix.com"],
            "seed_admin_password": "a-strong-unique-password", "payment_provider": "mock"}
    assert Settings(**base, commerce_enabled=False).production_problems() == []
    assert any("PAYMENT_PROVIDER=mock" in x for x in Settings(**base, commerce_enabled=True).production_problems())
    assert any("Razorpay" in x for x in Settings(**{**base, "payment_provider": "razorpay"},
                                                 commerce_enabled=True).production_problems())


# ------------------------------------------------------------------ access control
def test_only_the_administrator_manages_identities(client, revised, make_user):
    user = make_user()
    company_admin = make_user(RoleName.COMPANY_ADMIN)
    for actor in (user, company_admin):
        assert client.get(f"{API}/admin/identities", headers=actor.headers).status_code == 403
        assert client.post(f"{API}/admin/identities", json=CARD, headers=actor.headers).status_code == 403
    assert client.get(f"{API}/admin/identities").status_code == 401
    # password-only administrator sign-in (SRS F-15): no second factor is needed for the admin API
    assert client.get(f"{API}/admin/identities", headers=make_user(RoleName.ADMIN, mfa=False).headers).status_code == 200


# ------------------------------------------------------------------ PNG images
def test_png_only_uploads_keep_transparency_and_quality(client, revised, admin):
    jpg = upload(client, admin, data=jpeg_bytes(), name="photo.jpg", mime="image/jpeg")
    assert jpg.status_code == 422 and "PNG" in jpg.json()["detail"]
    disguised = upload(client, admin, data=jpeg_bytes(), name="photo.png", mime="image/png")  # content is checked
    assert disguised.status_code == 422
    assert upload(client, admin, "logo", data=jpeg_bytes(), name="logo.jpeg", mime="image/jpeg").status_code == 422
    assert upload(client, admin, data=b"\x89PNG\r\n\x1a\nnot really").status_code == 422

    logo = upload(client, admin, "logo", data=transparent_png())
    assert logo.status_code == 201, logo.text
    a = logo.json()
    assert a["mime"] == "image/png" and (a["width"], a["height"]) == (200, 200)
    stored = Image.open(io.BytesIO(client.get(a["url"]).content))
    assert stored.format == "PNG" and stored.mode == "RGBA"
    assert stored.getpixel((5, 5))[3] == 0  # transparent corner stays transparent (no white fill)
    assert stored.getpixel((100, 100)) == (201, 169, 97, 255)  # colours are lossless

    opaque = upload(client, admin, data=png_bytes(color=(11, 11, 12)))
    assert opaque.json()["mime"] == "image/png"  # an opaque PNG is not converted to JPEG either
    assert Image.open(io.BytesIO(client.get(opaque.json()["url"]).content)).getpixel((0, 0)) == (11, 11, 12)


def test_profile_rejects_non_png_image_references(client, revised, admin, monkeypatch):
    monkeypatch.setattr(revised, "png_only_images", False)
    jpg = upload(client, admin, data=jpeg_bytes(), name="p.jpg", mime="image/jpeg").json()  # legacy JPEG asset
    monkeypatch.setattr(revised, "png_only_images", True)
    r = client.post(f"{API}/admin/identities", json={**CARD, "photo_asset_id": jpg["id"]}, headers=admin.headers)
    assert r.status_code == 422 and "PNG" in r.text


# ------------------------------------------------------------------ the revised end-to-end workflow
def test_admin_workflow_create_publish_scan_update_keeps_qr(client, revised, admin, db):
    from app.models import Profile, ProfileVersion, QRCode
    photo = upload(client, admin, data=transparent_png()).json()
    logo = upload(client, admin, "logo", data=transparent_png()).json()
    created = create(client, admin, photo_asset_id=photo["id"], logo_asset_id=logo["id"])
    iid, slug, token = created["id"], created["slug"], created["qr"]["token"]
    assert created["state"] == "draft" and created["photo_url"] and created["logo_url"]
    assert created["qr"]["url"] == f"https://id.sofzenix.test/q/{token}"
    assert created["public_url"] == f"https://id.sofzenix.test/p/{slug}"
    # stored in the database with identifiers, publication status and timestamps
    prof = db.get(Profile, __import__("uuid").UUID(iid))
    assert prof.display_name == "Ananya Rao" and prof.visiting.business_name == "Sofzenix Technologies"
    assert prof.additional_info == "Available Mon-Sat." and prof.photo_asset_id and prof.created_at and prof.updated_at
    assert prof.published_version_id is None
    pre = client.get(f"{API}/admin/identities/{iid}/preview", headers=admin.headers).json()
    assert pre["preview"] and pre["content"]["display_name"] == "Ananya Rao" and pre["logo_url"] and pre["photo_url"]
    # not public until published: the page and the QR show "not available"
    assert public(client, slug).status_code == 404
    assert scan(client, token)["result"] == "unavailable"

    published = publish(client, admin, iid)
    assert published["state"] == "published" and published["version"] == 1
    hit = scan(client, token)
    assert hit == {"result": "ok", "slug": slug, "path": f"/p/{slug}?src=qr"}
    page = public(client, slug)
    assert page.status_code == 200
    c = page.json()["content"]
    assert (c["display_name"], c["title"], c["phone"], c["email"]) == (
        "Ananya Rao", "Director of Partnerships", "+91 98480 12345", "ananya@sofzenix.example")
    assert c["visiting"]["whatsapp"] == "+91 98480 12345" and c["visiting"]["website"] == "https://sofzenix.example"
    assert c["visiting"]["address"].startswith("4th Floor") and c["visiting"]["business_description"]
    assert [s["kind"] for s in c["sections"]["services"]] == ["service", "product"]
    assert c["additional_info"] == "Available Mon-Sat." and c["theme"] == "signature"
    assert page.json()["photo_url"] and page.json()["logo_url"]
    assert client.get(f"{API}/public/profiles/{slug}/vcard").status_code == 200

    # QR PNG: gold on black, decodes (independent decoder) to the stable resolver URL
    png = client.get(f"{API}/admin/identities/{iid}/qr.png", headers=admin.headers)
    assert png.status_code == 200 and png.headers["content-type"] == "image/png"
    assert f'filename="{slug}-qr.png"' in png.headers["content-disposition"]
    im = Image.open(io.BytesIO(png.content)).convert("RGB")
    assert im.getpixel((2, 2)) == (11, 11, 12)  # black quiet zone
    assert (201, 169, 97) in {c for _, c in im.getcolors(1 << 16)}  # gold modules
    import zxingcpp
    assert [r.text for r in zxingcpp.read_barcodes(im.convert("L"))] == [f"https://id.sofzenix.test/q/{token}"]
    check = client.get(f"{API}/admin/identities/{iid}/qr-check", headers=admin.headers).json()
    assert check["status"] == "pass" and check["decoded"] == [check["expected"]]

    # update: the working copy changes, the public page keeps the published version until re-published
    body = {**CARD, "designation": "Vice President, Partnerships", "mobile": "+91 90000 11111", "photo_asset_id": photo["id"],
            "logo_asset_id": logo["id"]}
    body.pop("type")
    upd = client.put(f"{API}/admin/identities/{iid}", json=body, headers=admin.headers)
    assert upd.status_code == 200 and upd.json()["has_unpublished_changes"] is True
    assert public(client, slug).json()["content"]["title"] == "Director of Partnerships"
    republished = publish(client, admin, iid)
    assert republished["version"] == 2 and republished["qr"]["token"] == token and republished["slug"] == slug
    assert scan(client, token)["slug"] == slug  # the original QR...
    assert public(client, slug).json()["content"]["title"] == "Vice President, Partnerships"  # ...opens the update
    assert db.query(QRCode).filter_by(profile_id=prof.id).count() == 1
    assert db.query(ProfileVersion).filter_by(profile_id=prof.id).count() == 2


def test_unpublish_deactivate_activate_and_delete(client, revised, admin):
    iid = create(client, admin)["id"]
    d = publish(client, admin, iid)
    slug, token = d["slug"], d["qr"]["token"]
    r = client.post(f"{API}/admin/identities/{iid}/unpublish", headers=admin.headers).json()
    assert r["state"] == "draft" and public(client, slug).status_code == 404 and scan(client, token)["result"] == "unavailable"
    publish(client, admin, iid)
    r = client.post(f"{API}/admin/identities/{iid}/deactivate", headers=admin.headers).json()
    assert r["state"] == "inactive" and public(client, slug).status_code == 404
    assert scan(client, token) == {"result": "disabled", "slug": None, "path": None}
    assert client.post(f"{API}/admin/identities/{iid}/publish", headers=admin.headers).status_code == 409
    r = client.post(f"{API}/admin/identities/{iid}/activate", headers=admin.headers).json()
    assert r["state"] == "published" and scan(client, token)["result"] == "ok"
    assert client.delete(f"{API}/admin/identities/{iid}", headers=admin.headers).status_code == 204
    assert client.get(f"{API}/admin/identities/{iid}", headers=admin.headers).status_code == 404
    assert client.get(f"{API}/public/qr/{token}").status_code == 404 and public(client, slug).status_code == 404


def test_employee_resume_and_hidden_missing_information(client, revised, admin):
    d = create(client, admin, RESUME)
    assert [e["institution"] for e in d["education"]] == ["JNTU Hyderabad"] and len(d["skills"]) == 2
    publish(client, admin, d["id"])
    c = public(client, d["slug"]).json()["content"]
    assert c["resume"]["summary"].startswith("Backend engineer") and c["resume"]["current_company"] == "Sofzenix Technologies"
    for name, n in (("education", 1), ("experience", 1), ("skills", 2), ("projects", 1), ("certifications", 1),
                    ("achievements", 1)):
        assert len(c["sections"][name]) == n, name
    # nothing invented: fields the admin left empty stay empty
    assert c["phone"] is None and c["visiting"]["whatsapp"] is None and c["visiting"]["website"] is None
    assert c["visiting"]["address"] is None and c["about"] is None and c["additional_info"] is None
    assert c["sections"]["services"] == [] and c["sections"]["social_links"] == []
    assert client.get(f"{API}/public/profiles/{d['slug']}/resume").status_code == 200  # resume PDF
    # resume-only details are refused on a visiting card rather than silently dropped
    r = client.post(f"{API}/admin/identities", json={**CARD, "skills": [{"name": "Sales"}]}, headers=admin.headers)
    assert r.status_code == 422 and "skills" in r.text


def test_validation_of_entered_details(client, revised, admin):
    for bad in ({"full_name": "A"}, {"email": "not-an-email"}, {"mobile": "call me"}, {"website": "not a url"},
                {"social_links": [{"platform": "linkedin", "url": ""}]}):
        r = client.post(f"{API}/admin/identities", json={**CARD, **bad}, headers=admin.headers)
        assert r.status_code == 422, bad
    r = client.post(f"{API}/admin/identities", json={**CARD, "email": "", "website": "", "designation": "  "},
                    headers=admin.headers)
    assert r.status_code == 201 and r.json()["email"] is None and r.json()["designation"] is None


def test_list_search_filters_and_stats(client, revised, admin):
    a = create(client, admin)
    create(client, admin, RESUME)
    create(client, admin, {**CARD, "full_name": "Zubin Mistry", "company_name": "Mistry Exports"})
    publish(client, admin, a["id"])
    lst = lambda **q: client.get(f"{API}/admin/identities", params=q, headers=admin.headers).json()
    assert lst()["total"] == 3
    assert lst(type="visiting")["total"] == 2 and lst(type="resume")["total"] == 1
    assert [x["full_name"] for x in lst(q="mistry EXP")["items"]] == ["Zubin Mistry"]  # matches company name
    assert lst(q="nobody-by-this-name")["items"] == []
    assert [x["full_name"] for x in lst(q="MISTRY")["items"]] == ["Zubin Mistry"]  # case-insensitive, company too
    assert [x["full_name"] for x in lst(q="exports")["items"]] == ["Zubin Mistry"]
    assert [x["full_name"] for x in lst(state="published")["items"]] == ["Ananya Rao"]
    assert lst(state="draft")["total"] == 2
    scan(client, a["qr"]["token"])
    s = client.get(f"{API}/admin/identities/stats", headers=admin.headers).json()
    assert s["visiting"] == {"total": 2, "published": 1, "draft": 1, "inactive": 0}
    assert s["resume"]["total"] == 1 and s["scans_30d"] == 1 and s["qr_codes"] == 3
    assert "local/test host" in s["qr_warning"]  # *.test is a temporary domain: never print with it
    assert lst(state="published")["items"][0]["scans"] == 1


def test_original_pvc_card_files_from_published_profile(client, revised, admin):
    d = create(client, admin)
    assert client.get(f"{API}/admin/identities/{d['id']}/card", headers=admin.headers).status_code == 409
    publish(client, admin, d["id"])
    proof = client.get(f"{API}/admin/identities/{d['id']}/card", params={"kind": "proof"}, headers=admin.headers).json()
    assert proof["front"]["background"].lower() == "#0b0b0c" and proof["back"]["background"].lower() == "#0b0b0c"
    assert proof["qr_url"] == d["qr"]["url"]
    for kind in ("png_front", "png_back"):
        r = client.get(f"{API}/admin/identities/{d['id']}/card", params={"kind": kind}, headers=admin.headers)
        assert r.status_code == 200 and r.headers["content-type"] == "image/png"
        im = Image.open(io.BytesIO(r.content))
        assert im.info.get("dpi", (0,))[0] == pytest.approx(300, abs=1)
        assert im.convert("RGB").getpixel((5, 5)) == (11, 11, 12)  # black card, no white background
    pdf = client.get(f"{API}/admin/identities/{d['id']}/card", params={"kind": "print_pdf"}, headers=admin.headers)
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")


def test_company_settings_prefill_and_png_logo(client, revised, admin, monkeypatch):
    r = client.put(f"{API}/admin/settings/company", json={"name": "Sofzenix Technologies", "website": "sofzenix.example",
                                                          "phone": "+91 40 1234 5678"}, headers=admin.headers)
    assert r.status_code == 200 and r.json()["website"] == "https://sofzenix.example"
    assert client.put(f"{API}/admin/settings/company", json={"phone": "nope"}, headers=admin.headers).status_code == 422
    monkeypatch.setattr(revised, "png_only_images", False)
    jpg = upload(client, admin, "logo", data=jpeg_bytes(), name="l.jpg", mime="image/jpeg").json()
    monkeypatch.setattr(revised, "png_only_images", True)
    assert client.put(f"{API}/admin/settings/company", json={"logo_asset_id": jpg["id"]},
                      headers=admin.headers).status_code == 422
    png = upload(client, admin, "logo", data=transparent_png()).json()
    assert client.put(f"{API}/admin/settings/company", json={"logo_asset_id": png["id"]},
                      headers=admin.headers).json()["logo_asset_id"] == png["id"]


def test_data_survives_an_application_restart(client, revised, admin):
    """A new app instance (fresh process state, same database) still serves the profile and its QR."""
    from fastapi.testclient import TestClient

    from app.main import create_app
    d = publish(client, admin, create(client, admin)["id"])
    with TestClient(create_app()) as fresh:
        assert fresh.get(f"{API}/public/qr/{d['qr']['token']}").json()["slug"] == d["slug"]
        assert fresh.get(f"{API}/public/profiles/{d['slug']}").json()["content"]["display_name"] == "Ananya Rao"


def test_admin_cli_creates_admin_and_resets_password(db, monkeypatch, capsys):
    from sqlalchemy import select

    from app import admin_cli
    from app.core.security import verify_password
    from app.models import User
    monkeypatch.setenv("ADMIN_PASSWORD", "short1")
    with pytest.raises(SystemExit):
        admin_cli.main(["create-admin", "--email", "Staff@Example.com", "--name", "Staff One"])
    monkeypatch.setenv("ADMIN_PASSWORD", "A-long-admin-passw0rd")
    admin_cli.main(["create-admin", "--email", "Staff@Example.com", "--name", "Staff One"])
    u = db.scalar(select(User).where(User.email == "staff@example.com"))
    assert u and "admin" in u.roles and verify_password("A-long-admin-passw0rd", u.password_hash)
    monkeypatch.setenv("ADMIN_PASSWORD", "Another-passw0rd-2026")
    admin_cli.main(["set-password", "--email", "staff@example.com"])
    db.expire_all()
    assert verify_password("Another-passw0rd-2026", db.get(User, u.id).password_hash)
    admin_cli.main(["list-admins"])
    assert "staff@example.com" in capsys.readouterr().out


# ------------------------------------------------------------------ temporary demo deployment
def test_database_storage_keeps_uploads_in_postgresql(client, revised, admin, monkeypatch, db):
    from app.models import StoredFile
    from app.services import storage
    monkeypatch.setattr(revised, "storage_backend", "database")
    a = upload(client, admin, "logo", data=transparent_png()).json()
    row = db.query(StoredFile).one()
    key = row.key
    assert row.content_type == "image/png" and row.size == a["bytes"] and row.key.startswith("media/logo/")
    got = client.get(a["url"])
    assert got.status_code == 200 and Image.open(io.BytesIO(got.content)).getpixel((5, 5))[3] == 0
    assert storage.exists(key)
    assert client.delete(f"{API}/media/{a['id']}", headers=admin.headers).status_code == 204
    db.expire_all()
    assert db.query(StoredFile).count() == 0 and not storage.exists(key)


def test_demo_deployment_checks():
    ok = {"app_env": "demo", "secret_key": "k" * 40, "cookie_secure": True,
          "public_web_url": "https://sofzenix-demo.onrender.com", "database_url": "postgresql+psycopg://u:p@db/x",
          "storage_backend": "database", "cors_origins": ["https://sofzenix-demo.vercel.app"],
          "seed_admin_password": "a-strong-unique-password", "email_backend": "console", "malware_scanner": "none",
          "commerce_enabled": False, "public_signup_enabled": False}
    assert Settings(**ok).deploy_problems() == []
    assert Settings(**ok).is_deployed and not Settings(**ok).is_production
    for bad, needle in (({"secret_key": "short"}, "SECRET_KEY"), ({"cookie_secure": False}, "COOKIE_SECURE"),
                        ({"public_web_url": "http://x.onrender.com"}, "https"), ({"database_url": "sqlite://"}, "SQLite"),
                        ({"storage_backend": "local"}, "persistent disk"),
                        ({"seed_admin_password": "ChangeMe!Admin123"}, "SEED_ADMIN_PASSWORD"),
                        ({"commerce_enabled": True}, "COMMERCE_ENABLED"), ({"cors_origins": ["*"]}, "wildcards")):
        problems = Settings(**{**ok, **bad}).deploy_problems()
        assert any(needle in x for x in problems), (bad, problems)
    assert Settings(**{**ok, "admin_mfa_required": False}).deploy_problems() == []  # password-only admin (F-15)
    # production stays strict: the demo allowances are not production allowances
    prod = Settings(**{**ok, "app_env": "production"}).deploy_problems()
    assert any("EMAIL_BACKEND=console" in x for x in prod) and any("MALWARE_SCANNER" in x for x in prod)


def test_hosted_postgres_urls_use_psycopg():
    for url in ("postgres://u:p@host:5432/db", "postgresql://u:p@host/db?sslmode=require"):
        assert Settings(database_url=url).database_url.startswith("postgresql+psycopg://u:p@host")
    assert Settings(database_url="sqlite:///./x.db").database_url == "sqlite:///./x.db"
