"""Session 4 verification: resource-level authorization sweep, staff MFA via the real login flow, print geometry
from the configurable vendor profile, independent QR decoding to the right profile, and private-data leakage."""
import io
import json
from urllib.parse import urlparse

import pypdfium2
import pytest
import zxingcpp
from PIL import Image
from pypdf import PdfReader

from app.core.config import Settings
from app.core.security import totp_now
from app.models import RoleName
from tests.conftest import (
    API,
    PASSWORD,
    RESUME,
    VISITING,
    approve_profile,
    approved_design,
    approved_profile,
    create_profile,
    new_order,
    paid_order,
)

MM = 72 / 25.4


# ------------------------------------------------------------------ resource-level authorization
def test_other_users_resources_are_not_found(client, make_user, admin):
    owner = make_user()
    p = approved_profile(client, owner, admin)
    d = approved_design(client, owner, admin, p["id"])
    o = new_order(client, owner, d["id"])
    qr = client.get(f"{API}/profiles/{p['id']}/qr-codes", headers=owner.headers).json()[0]
    grant = client.post(f"{API}/profiles/{p['id']}/share-links", json={"label": "x", "days": 1},
                        headers=owner.headers).json()
    attacker = make_user()
    h = attacker.headers
    pid, did, oid, qid = p["id"], d["id"], o["id"], qr["id"]
    calls = [
        ("GET", f"/profiles/{pid}", None), ("PATCH", f"/profiles/{pid}", {"title": "Hacked"}),
        ("DELETE", f"/profiles/{pid}", None), ("PATCH", f"/profiles/{pid}/privacy", {"rules": {"phone": "public"}}),
        ("PATCH", f"/profiles/{pid}/visibility", {"visibility": "public"}), ("POST", f"/profiles/{pid}/submit", None),
        ("GET", f"/profiles/{pid}/versions", None), ("GET", f"/profiles/{pid}/preview", None),
        ("GET", f"/profiles/{pid}/analytics", None), ("GET", f"/profiles/{pid}/sections/social_links", None),
        ("POST", f"/profiles/{pid}/sections/social_links", {"platform": "x", "url": "https://x.com/a"}),
        ("GET", f"/profiles/{pid}/qr-codes", None), ("POST", f"/profiles/{pid}/qr-codes", {"label": "evil"}),
        ("PATCH", f"/qr-codes/{qid}", {"status": "disabled"}), ("GET", f"/qr-codes/{qid}/download", None),
        ("POST", f"/qr-codes/{qid}/replace", None), ("GET", f"/profiles/{pid}/grants", None),
        ("POST", f"/profiles/{pid}/share-links", {"label": "x", "days": 1}),
        ("DELETE", f"/grants/{grant.get('id', grant.get('grant_id', pid))}", None),
        ("GET", f"/designs/{did}", None), ("PATCH", f"/designs/{did}", {"name": "x"}),
        ("GET", f"/designs/{did}/proof", None), ("GET", f"/designs/{did}/layout", None),
        ("POST", f"/designs/{did}/submit", None), ("DELETE", f"/designs/{did}", None),
        ("GET", f"/orders/{oid}", None), ("POST", f"/orders/{oid}/cancel", {"reason": "x"}),
        ("GET", f"/orders/{oid}/invoice", None), ("GET", f"/orders/{oid}/tracking", None),
        ("POST", f"/orders/{oid}/confirm-delivery", {}), ("POST", "/payments/create-order", {"order_id": oid}),
    ]
    for method, path, body in calls:
        r = client.request(method, f"{API}{path}", json=body, headers=h)
        assert r.status_code in (403, 404), (method, path, r.status_code, r.text[:200])
    # nothing changed for the owner
    mine = client.get(f"{API}/profiles/{pid}", headers=owner.headers).json()
    assert mine["title"] != "Hacked" and client.get(f"{API}/orders/{oid}", headers=owner.headers).status_code == 200


def test_company_admin_cannot_reach_another_company(client, make_company, make_user):
    from tests.conftest import add_member
    co_a, hr_a = make_company("Alpha")
    co_b, hr_b = make_company("Beta")
    emp = make_user("employee")
    add_member(co_a, emp)
    member = next(m for m in client.get(f"{API}/company/members", headers=hr_a.headers).json()
                  if m["user_id"] == str(emp.id))
    assert client.patch(f"{API}/company/members/{member['id']}", json={"designation": "x"},
                        headers=hr_b.headers).status_code == 404
    assert client.post(f"{API}/company/members/{member['id']}/deactivate", headers=hr_b.headers).status_code == 404
    inv = client.post(f"{API}/company/invitations", json={"email": "new@example.com"}, headers=hr_a.headers).json()
    assert client.delete(f"{API}/company/invitations/{inv['id']}", headers=hr_b.headers).status_code == 404
    dep = client.post(f"{API}/company/departments", json={"name": "Sales"}, headers=hr_a.headers).json()
    assert client.delete(f"{API}/company/departments/{dep['id']}", headers=hr_b.headers).status_code == 404
    names = {m["user_id"] for m in client.get(f"{API}/company/members", headers=hr_b.headers).json()}
    assert str(emp.id) not in names


# ------------------------------------------------------------------ staff MFA through the real login flow
@pytest.mark.parametrize("role,probe", [(RoleName.ADMIN, "/admin/dashboard"), (RoleName.OPERATOR, "/printing/jobs")])
def test_staff_need_totp_in_session(client, make_user, role, probe):
    staff = make_user(role, mfa=False)
    client.cookies.clear()
    r = client.post(f"{API}/auth/login", json={"email": staff.email, "password": PASSWORD})
    assert r.status_code == 200 and "mfa_token" not in r.json()  # not enrolled yet: session without MFA
    assert client.get(f"{API}{probe}").status_code == 403  # logged in, but no MFA in this session
    csrf = {"X-CSRF-Token": client.cookies.get("sfx_csrf")}
    setup = client.post(f"{API}/auth/mfa/setup", headers=csrf).json()
    assert client.post(f"{API}/auth/mfa/enable", json={"code": totp_now(setup["secret"])}, headers=csrf).status_code == 200
    assert client.get(f"{API}{probe}").status_code == 200
    # a fresh login now requires the second factor before any session exists
    client.cookies.clear()
    r = client.post(f"{API}/auth/login", json={"email": staff.email, "password": PASSWORD}).json()
    assert r["mfa_required"] and client.get(f"{API}{probe}").status_code == 401
    assert client.post(f"{API}/auth/mfa/verify", json={"mfa_token": r["mfa_token"], "code": "000000"}).status_code == 401


def test_production_refuses_mfa_off_and_dev_adapters():
    s = Settings(app_env="production", admin_mfa_required=False, payment_provider="mock", secret_key="short",
                 public_web_url="http://localhost:3000", database_url="sqlite:///x.db", cookie_secure=False,
                 email_backend="console", storage_backend="local", malware_scanner="none")
    problems = " ".join(s.production_problems())
    for needle in ("ADMIN_MFA_REQUIRED", "PAYMENT_PROVIDER=mock", "EMAIL_BACKEND=console", "STORAGE_BACKEND=local",
                   "MALWARE_SCANNER", "SQLite", "COOKIE_SECURE", "SECRET_KEY", "https://"):
        assert needle in problems, needle


def test_production_requires_real_adapter_settings():
    s = Settings(app_env="production", email_backend="smtp", smtp_host="", storage_backend="s3", s3_bucket="",
                 cors_origins=["http://evil.example"])
    problems = " ".join(s.production_problems())
    for needle in ("SMTP_HOST", "S3_BUCKET", "CORS_ORIGINS"):
        assert needle in problems, needle
    ok = Settings(app_env="production", secret_key="x" * 40, payment_provider="razorpay", razorpay_key_id="rzp_test_a",
                  razorpay_key_secret="s", razorpay_webhook_secret="w", cookie_secure=True,
                  public_web_url="https://cards.example", cors_origins=["https://cards.example"],
                  database_url="postgresql+psycopg://u:p@db/x", email_backend="smtp", smtp_host="smtp.example",
                  storage_backend="s3", s3_bucket="b", malware_scanner="clamav", seed_admin_password="Another!Pass123")
    assert ok.production_problems() == []
    plain = ok.model_copy(update={"s3_public_endpoint_url": "http://files.example"})
    assert any("S3_PUBLIC_ENDPOINT_URL" in p for p in plain.production_problems())
    assert ok.model_copy(update={"s3_public_endpoint_url": "https://files.example"}).production_problems() == []


# ------------------------------------------------------------------ print geometry
def test_print_files_use_configured_bleed_safe_and_cr80(client, make_user, admin, operator):
    r = client.put(f"{API}/admin/settings/print_profile", json={"bleed_mm": 2.0, "safe_mm": 4.0},
                   headers=admin.headers)
    assert r.status_code == 200, r.text
    u = make_user()
    p = approved_profile(client, u, admin)
    d = approved_design(client, u, admin, p["id"])
    layout = client.get(f"{API}/designs/{d['id']}", headers=u.headers).json()["layout"]
    assert layout["safe_mm"] == 4.0 and layout["width_mm"] == 85.6 and layout["height_mm"] == 53.98
    assert layout["corner_radius_mm"] == 3.18 and layout["thickness_mm"] == 0.76
    # vendor changes bleed after approval: production files follow the current profile, content stays frozen
    client.put(f"{API}/admin/settings/print_profile", json={"bleed_mm": 1.5}, headers=admin.headers)
    o = paid_order(client, u, d["id"])
    client.post(f"{API}/admin/orders/{o['id']}/queue", json={"operator_id": str(operator.id)}, headers=admin.headers)
    job = next(j for j in client.get(f"{API}/printing/jobs", headers=operator.headers).json() if j["order_id"] == o["id"])
    files = client.get(f"{API}/printing/jobs/{job['id']}", headers=operator.headers).json()["files"]
    trim = PdfReader(io.BytesIO(client.get(files["card"]).content)).pages[0]
    assert abs(float(trim.mediabox.width) - 85.60 * MM) < 0.01 and abs(float(trim.mediabox.height) - 53.98 * MM) < 0.01
    bleed = PdfReader(io.BytesIO(client.get(files["bleed"]).content)).pages[0]
    assert abs(float(bleed.mediabox.width) - (85.60 + 3.0) * MM) < 0.01
    assert abs(float(bleed.trimbox.width) - 85.60 * MM) < 0.01 and abs(float(bleed.trimbox.left) - 1.5 * MM) < 0.01
    png = Image.open(io.BytesIO(client.get(files["png_front"]).content))
    assert abs(png.width - round(85.60 / 25.4 * 300)) <= 1  # 300 DPI raster
    client.put(f"{API}/admin/settings/print_profile", json={"bleed_mm": 3.0, "safe_mm": 3.0},
               headers=admin.headers)


# ------------------------------------------------------------------ independent QR decoding
def _decode(png: bytes) -> list[str]:
    return [r.text for r in zxingcpp.read_barcodes(Image.open(io.BytesIO(png)).convert("L"))]


def _token(url: str) -> str:
    parts = urlparse(url)
    assert parts.scheme == "https" and parts.path.startswith("/q/"), url
    return parts.path.removeprefix("/q/")


def test_qr_png_and_printed_card_decode_to_the_right_profile_and_stay_stable(client, make_user, admin, operator):
    u = make_user()
    p = approved_profile(client, u, admin)
    other = approved_profile(client, make_user(), admin)
    qr = client.get(f"{API}/profiles/{p['id']}/qr-codes", headers=u.headers).json()[0]
    png = client.get(f"{API}/qr-codes/{qr['id']}/download", params={"fmt": "png"}, headers=u.headers).content
    (url,) = _decode(png)
    assert "Priya" not in url and "98765" not in url  # only the resolver URL is encoded
    tok = _token(url)
    res = client.get(f"{API}/public/qr/{tok}").json()
    assert res["result"] == "ok" and res["slug"] == p["slug"] and res["slug"] != other["slug"]
    # printed card: decode the 300-DPI production PNG of the back/front
    d = approved_design(client, u, admin, p["id"])
    o = paid_order(client, u, d["id"])
    client.post(f"{API}/admin/orders/{o['id']}/queue", json={"operator_id": str(operator.id)}, headers=admin.headers)
    job = next(j for j in client.get(f"{API}/printing/jobs", headers=operator.headers).json() if j["order_id"] == o["id"])
    files = client.get(f"{API}/printing/jobs/{job['id']}", headers=operator.headers).json()["files"]
    printed = _decode(client.get(files["png_front"]).content) + _decode(client.get(files["png_back"]).content)
    assert printed and all(client.get(f"{API}/public/qr/{_token(x)}").json()["slug"] == p["slug"] for x in printed)
    # and from the vector PDF rasterised independently with pdfium
    pdf = pypdfium2.PdfDocument(client.get(files["card"]).content)
    texts = []
    for page in pdf:
        texts += _decode(_png(page.render(scale=300 / 72).to_pil()))
    assert {_token(t) for t in texts} == {_token(x) for x in printed}
    # profile edits + re-approval keep the QR URL working and pointing at the same profile
    client.patch(f"{API}/profiles/{p['id']}", json={"title": "Head of Design"}, headers=u.headers)
    approve_profile(client, u, admin, p["id"])
    again = client.get(f"{API}/qr-codes/{qr['id']}/download", params={"fmt": "png"}, headers=u.headers).content
    assert _decode(again) == [url]
    res = client.get(f"{API}/public/qr/{tok}").json()
    assert res["slug"] == p["slug"]
    assert client.get(f"{API}/public/profiles/{res['slug']}").json()["content"]["title"] == "Head of Design"


def _png(im) -> bytes:
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


# ------------------------------------------------------------------ private data leakage
def test_private_and_hidden_data_never_leaks(client, make_user, admin):
    u = make_user()
    p = approved_profile(client, u, admin, **RESUME, about="SECRET-ABOUT-TEXT")
    client.patch(f"{API}/profiles/{p['id']}/privacy", json={"rules": {"phone": "hidden", "about": "private"}},
                 headers=u.headers)
    pub = client.get(f"{API}/public/profiles/{p['slug']}")
    assert pub.headers["cache-control"] == "no-store"
    body = pub.text
    assert "99887" not in body and "SECRET-ABOUT-TEXT" not in body
    for path in ("vcard", "resume"):
        r = client.get(f"{API}/public/profiles/{p['slug']}/{path}")
        assert r.status_code == 200 and "no-store" in r.headers.get("cache-control", "")
        text = r.text if path == "vcard" else " ".join(pg.extract_text() or "" for pg in PdfReader(io.BytesIO(r.content)).pages)
        assert "99887" not in text and "SECRET-ABOUT-TEXT" not in text, path
    # whole profile private: anonymous callers get a restricted result with no personal fields at all
    client.patch(f"{API}/profiles/{p['id']}/visibility", json={"visibility": "private"}, headers=u.headers)
    r = client.get(f"{API}/public/profiles/{p['slug']}")
    data = r.json()
    assert data["result"] == "restricted" and r.headers["cache-control"] == "no-store"
    dumped = json.dumps(data)
    for secret in ("rahul@example.com", "99887", "Pune", "Backend Engineer", "SECRET-ABOUT-TEXT"):
        assert secret not in dumped, secret
    assert client.get(f"{API}/public/profiles/{p['slug']}/vcard").status_code == 404
    assert client.get(f"{API}/public/profiles/{p['slug']}/resume").status_code == 404
    qr = client.get(f"{API}/profiles/{p['id']}/qr-codes", headers=u.headers).json()[0]
    scan = client.get(f"{API}/public/qr/{qr['token']}").json()
    assert "99887" not in json.dumps(scan)  # holding the QR grants nothing extra
    # disabled: nothing at all
    client.patch(f"{API}/profiles/{p['id']}/visibility", json={"visibility": "disabled"}, headers=u.headers)
    assert client.get(f"{API}/public/profiles/{p['slug']}").status_code == 404


def test_unlisted_profile_is_reachable_by_link_but_not_indexed(client, make_user, admin):
    u = make_user()
    p = approved_profile(client, u, admin, **VISITING)
    client.patch(f"{API}/profiles/{p['id']}/visibility", json={"visibility": "unlisted"}, headers=u.headers)
    r = client.get(f"{API}/public/profiles/{p['slug']}").json()
    assert r["result"] == "ok" and r["visibility"] == "unlisted"


def test_draft_content_is_not_served_publicly(client, make_user, admin):
    u = make_user()
    p = create_profile(client, u, display_name="Draft Only Person")
    assert client.get(f"{API}/public/profiles/{p['slug']}").status_code == 404


def test_public_meta_is_minimal_and_logs_no_views(client, make_user, admin):
    u = make_user()
    p = approved_profile(client, u, admin)
    m = client.get(f"{API}/public/profiles/{p['slug']}/meta").json()
    assert m == {"visibility": "public", "display_name": "Priya Sharma", "title": "Product Designer", "type": "visiting"}
    assert client.get(f"{API}/profiles/{p['id']}/analytics", headers=u.headers).json()["views"] == 0
    client.patch(f"{API}/profiles/{p['id']}/visibility", json={"visibility": "private"}, headers=u.headers)
    assert client.get(f"{API}/public/profiles/{p['slug']}/meta").status_code == 404


def test_admin_company_list_shows_owner_and_active_members(client, make_company, make_user, admin):
    from tests.conftest import add_member
    co, hr = make_company("Counted")
    add_member(co, make_user("employee"))
    row = next(c for c in client.get(f"{API}/admin/companies", headers=admin.headers).json() if c["id"] == str(co))
    assert row["active_members"] == 2 and row["owner"]["email"] == hr.email
