"""Security hardening (Phase 7 review, docs/SECURITY_REVIEW.md).

Includes an automatic sweep over EVERY registered route, so a new endpoint that forgets its auth dependency
fails the suite even if nobody writes a dedicated test for it.
"""
import re
import uuid

import pytest

from app.core.security import rate_limiter, totp_secret
from app.db.session import SessionLocal
from app.main import app
from app.models import User, UserStatus
from tests.conftest import API, PASSWORD, png_bytes

# Routes that are public by design (anonymous access is the feature). Everything else must refuse anonymous users.
PUBLIC = {
    ("GET", "/health"), ("GET", "/templates"), ("GET", "/templates/{template_id}"), ("GET", "/products"),
    ("POST", "/auth/register"), ("POST", "/auth/register-company"), ("POST", "/auth/login"),
    ("POST", "/auth/mfa/verify"), ("POST", "/auth/refresh"), ("POST", "/auth/logout"),
    ("POST", "/auth/verify-email"), ("POST", "/auth/forgot-password"), ("POST", "/auth/reset-password"),
    ("GET", "/media/{asset_id}"),  # HMAC-signed, expiring URL
    ("POST", "/payments/webhook"),  # HMAC-signed by the gateway
    ("GET", "/invitations/{token}"), ("POST", "/invitations/{token}/accept"),
    ("GET", "/company/invitations/lookup/{token}"),  # the secret invitation token is the credential
    ("GET", "/company/imports-template.csv"),  # static blank CSV header row, no data
    ("GET", "/templates/{template_id}/sample"),  # template thumbnail with built-in sample data
}
PUBLIC_PREFIXES = ("/public/", "/fonts/")


def _routes():
    for path, ops in app.openapi()["paths"].items():
        if path.startswith(API):
            for m in ops:
                if m in ("get", "post", "put", "patch", "delete"):
                    yield m.upper(), path[len(API):]


def _fill(path: str) -> str:
    return re.sub(r"\{[^}]+\}", lambda m: "x.csv" if m.group(0) == "{kind}" else str(uuid.uuid4()), path)


def _is_public(method: str, path: str) -> bool:
    return (method, path) in PUBLIC or path.startswith(PUBLIC_PREFIXES) or path.endswith("/accept-invite")


ALL = sorted(set(_routes()))


@pytest.mark.parametrize("method,path", [r for r in ALL if not _is_public(*r)])
def test_every_private_route_refuses_anonymous_callers(client, method, path):
    client.cookies.clear()
    r = client.request(method, API + _fill(path), json={})
    assert r.status_code in (401, 403), f"{method} {path} -> {r.status_code} without authentication"


@pytest.mark.parametrize("method,path", [r for r in ALL if r[1].startswith(("/admin/", "/printing/"))])
def test_every_staff_route_refuses_ordinary_users(client, make_user, method, path):
    user = make_user()
    r = client.request(method, API + _fill(path), json={}, headers=user.headers)
    assert r.status_code == 403, f"{method} {path} -> {r.status_code} for a non-staff user"


def test_sweep_covers_the_api():
    assert len(ALL) > 120  # guards against the route enumeration silently matching nothing


# ------------------------------------------------------------------ brute force / rate limits
def test_login_has_a_per_account_limit_across_ips(client, make_user, monkeypatch):
    from app.api.routes import auth as auth_routes
    from app.core.config import get_settings
    victim = make_user()
    monkeypatch.setattr(get_settings(), "rate_limit_login_per_minute", 1000)  # per-IP limit out of the way
    monkeypatch.setattr(auth_routes, "ACCOUNT_LOGIN_PER_MINUTE", 3)
    codes = [client.post(f"{API}/auth/login", json={"email": victim.email, "password": "wrong-Passw0rd!"}).status_code
             for _ in range(4)]
    assert codes == [401, 401, 401, 429]


def test_change_password_current_password_checks_are_throttled_and_audited(client, make_user, db):
    from app.models import AuditLog
    u = make_user()
    codes = [client.post(f"{API}/auth/change-password", headers=u.headers,
                         json={"current_password": "nope", "new_password": "N3w!Passw0rd2026"}).status_code
             for _ in range(6)]
    assert codes == [400] * 5 + [429]
    assert db.query(AuditLog).filter_by(action="user.change_password_failed", actor_id=u.id).count() == 5


def test_mfa_verify_is_throttled_per_user_and_failures_audited(client, make_user, db):
    from app.core.security import create_access_token
    from app.models import AuditLog
    staff = make_user()
    with SessionLocal() as s:
        user = s.get(User, staff.id)
        user.mfa_secret, user.mfa_enabled = totp_secret(), True
        s.commit()
    tok = create_access_token(str(staff.id), "pending", purpose="mfa", minutes=5)
    codes = []
    for i in range(12):
        rate_limiter._hits.pop("mfa:testclient", None)  # isolate the per-user limit from the per-IP one
        codes.append(client.post(f"{API}/auth/mfa/verify", json={"mfa_token": tok, "code": f"{i:06d}"}).status_code)
    assert codes[:10] == [401] * 10 and codes[10:] == [429, 429]
    assert db.query(AuditLog).filter_by(action="auth.mfa_failed", actor_id=staff.id).count() == 10


def test_contact_form_is_limited_and_subject_cannot_carry_headers(client):
    body = {"name": "Eve\r\nBcc: victim@example.com", "email": "eve@example.com", "message": "Hello there, team!"}
    assert client.post(f"{API}/public/contact", json=body).status_code == 202
    with SessionLocal() as s:
        from app.models import EmailOutbox
        subject = s.query(EmailOutbox).order_by(EmailOutbox.created_at.desc()).first().subject
    assert "\r" not in subject and "\n" not in subject
    codes = [client.post(f"{API}/public/contact", json=body).status_code for _ in range(5)]
    assert codes[-1] == 429


def test_refresh_of_a_suspended_user_ends_the_session(client, make_user):
    u = make_user()
    r = client.post(f"{API}/auth/login", json={"email": u.email, "password": PASSWORD})
    assert r.status_code == 200
    with SessionLocal() as s:
        s.get(User, u.id).status = UserStatus.SUSPENDED
        s.commit()
    csrf = client.cookies.get("sfx_csrf")
    assert client.post(f"{API}/auth/refresh", headers={"X-CSRF-Token": csrf}).status_code == 401


def test_refresh_token_replay_is_audited(client, make_user, db):
    from app.models import AuditLog
    u = make_user()
    client.post(f"{API}/auth/login", json={"email": u.email, "password": PASSWORD})
    old = client.cookies.get("sfx_refresh")
    csrf = client.cookies.get("sfx_csrf")
    assert client.post(f"{API}/auth/refresh", headers={"X-CSRF-Token": csrf}).status_code == 200
    client.cookies.set("sfx_refresh", old, path=f"{API}/auth")
    assert client.post(f"{API}/auth/refresh", headers={"X-CSRF-Token": client.cookies.get("sfx_csrf")}).status_code == 401
    assert db.query(AuditLog).filter_by(action="auth.refresh_reuse").count() == 1


# ------------------------------------------------------------------ uploads
def test_oversized_image_dimensions_are_refused_before_decoding():
    from app.services import storage
    big = png_bytes(w=8000, h=6000)  # 48 MP > 40 MP limit (Pillow alone would only warn below 80 MP)
    with pytest.raises(storage.InvalidUpload, match="too large"):
        storage.process_image(big)


def test_svg_and_html_are_not_accepted_as_images(client, make_user):
    u = make_user()
    svg = b'<svg xmlns="http://www.w3.org/2000/svg" onload="alert(1)"><rect width="1" height="1"/></svg>'
    for name, data in (("x.svg", svg), ("x.png", b"<html><script>alert(1)</script></html>")):
        r = client.post(f"{API}/media", headers=u.headers, data={"kind": "photo"},
                        files={"file": (name, data, "image/png")})
        assert r.status_code == 422, name


@pytest.mark.parametrize("payload", [
    b"/OpenAction << /S /JavaScript /JS (app.alert(1)) >>",
    b"/OpenAction << /S /J#61vaScript /JS (app.alert(1)) >>",  # hex-escaped name
    b"/OpenAction << /S /Launch /F (cmd.exe) >>",
])
def test_pdfs_with_active_content_are_refused_anywhere_in_the_file(payload):
    from app.services import storage
    pdf = _pdf_with_catalog_extra(payload)
    with pytest.raises(storage.InvalidUpload):
        storage.validate_pdf(pdf)


def test_plain_pdf_mentioning_js_in_text_is_accepted():
    from app.services import storage
    storage.validate_pdf(_pdf_with_catalog_extra(b"", text="Skills: /js /javascript developer"))


def test_storage_keys_cannot_escape_the_storage_root():
    from app.services import storage
    for key in ("../outside.txt", "media/../../etc/passwd", "/etc/passwd"):
        with pytest.raises(ValueError):
            storage._path(key)
        assert storage.exists(key) is False


# ------------------------------------------------------------------ injection
def test_admin_csv_reports_neutralise_formula_injection(client, make_user, admin):
    make_user(name="=HYPERLINK(\"http://evil.example\",\"x\")")
    body = client.get(f"{API}/admin/reports/users.csv", headers=admin.headers).text
    assert "'=HYPERLINK" in body
    assert "\n=HYPERLINK" not in body and ",=HYPERLINK" not in body


def test_csv_safe_prefixes_every_dangerous_lead_character():
    from app.api.routes.admin import csv_safe
    for v in ("=1+1", "+1", "-1", "@SUM(A1)", "\tx", "\rx"):
        assert csv_safe(v).startswith("'"), v
    assert csv_safe("Priya") == "Priya" and csv_safe(None) == "" and csv_safe(5) == "5"


def test_vcard_values_cannot_inject_properties():
    from app.services.profile_content import vcard
    card = vcard({"display_name": "Eve\rEMAIL:evil@example.com", "title": "A\r\nTEL:1"}, "https://x/p/e")
    lines = card.split("\r\n")
    assert not any(line.startswith(("EMAIL", "TEL")) for line in lines)
    assert all("\r" not in line and "\n" not in line for line in lines)


# ------------------------------------------------------------------ headers and configuration
def test_api_responses_carry_security_headers(client):
    h = client.get(f"{API}/health").headers
    assert h["x-content-type-options"] == "nosniff" and h["x-frame-options"] == "DENY"
    assert "frame-ancestors 'none'" in h["content-security-policy"] and "sandbox" in h["content-security-policy"]
    assert h["cache-control"] == "no-store" and "referrer-policy" in h


def test_production_refuses_wildcard_cors():
    from app.core.config import Settings
    assert any("wildcard" in p for p in Settings(app_env="production", cors_origins=["*"]).production_problems())


def test_jwt_rejects_other_algorithms_and_purposes():
    import jwt as pyjwt

    from app.core.config import get_settings
    from app.core.security import create_access_token, decode_token
    none_tok = pyjwt.encode({"sub": "x", "sid": "y", "typ": "access", "exp": 9999999999}, None, algorithm="none")
    assert decode_token(none_tok) is None
    mfa_tok = create_access_token("x", "pending", purpose="mfa")
    assert decode_token(mfa_tok, purpose="access") is None  # an MFA step token is not an access token
    forged = pyjwt.encode({"sub": "x", "typ": "access", "exp": 9999999999}, get_settings().secret_key + "x",
                          algorithm="HS256")
    assert decode_token(forged) is None


def _pdf_with_catalog_extra(extra: bytes, text: str = "Resume") -> bytes:
    """Minimal valid PDF with `extra` inserted into the catalog dictionary (offsets computed)."""
    stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode()
    objs = [b"<< /Type /Catalog /Pages 2 0 R " + extra + b" >>",
            b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R >>",
            b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream"]
    out, offsets = bytearray(b"%PDF-1.4\n"), []
    for i, o in enumerate(objs, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % i + o + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    out += b"".join(b"%010d 00000 n \n" % off for off in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref)
    return bytes(out)
