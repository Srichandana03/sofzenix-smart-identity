import re
import time

from sqlalchemy import select

from app.core.security import totp_now
from app.models import EmailOutbox, RoleName, User
from tests.conftest import API, PASSWORD

REG = {"name": "Asha Verma", "email": "Asha@Example.com", "phone": "+91 98765 43210", "password": PASSWORD,
       "consent": True}


def _csrf(client) -> dict:
    return {"X-CSRF-Token": client.cookies.get("sfx_csrf")}


def _last_token(db, email: str) -> str:
    db.expire_all()
    body = db.scalars(select(EmailOutbox).where(EmailOutbox.to_email == email)
                      .order_by(EmailOutbox.created_at.desc())).first().body
    return re.search(r"token=([\w-]+)", body).group(1)


def test_register_login_me_logout(client, db):
    r = client.post(f"{API}/auth/register", json=REG)
    assert r.status_code == 201, r.text
    me = r.json()
    assert me["email"] == "asha@example.com" and me["roles"] == ["individual"] and not me["email_verified"]
    assert client.get(f"{API}/auth/me").json()["email"] == "asha@example.com"  # cookie session
    # CSRF: cookie-authenticated unsafe request without the header is refused
    assert client.post(f"{API}/auth/logout").status_code == 403
    assert client.post(f"{API}/auth/logout", headers=_csrf(client)).status_code == 204
    assert client.get(f"{API}/auth/me").status_code == 401
    r = client.post(f"{API}/auth/login", json={"email": "asha@example.com", "password": PASSWORD})
    assert r.status_code == 200 and r.json()["name"] == "Asha Verma"


def test_registration_validation(client):
    assert client.post(f"{API}/auth/register", json={**REG, "consent": False}).status_code == 422
    assert client.post(f"{API}/auth/register", json={**REG, "password": "short"}).status_code == 422
    assert client.post(f"{API}/auth/register", json={**REG, "password": "alllowercaseletters"}).status_code == 422
    assert client.post(f"{API}/auth/register", json=REG).status_code == 201
    client.cookies.clear()
    assert client.post(f"{API}/auth/register", json=REG).status_code == 409


def test_wrong_password_and_unknown_user_same_error(client):
    client.post(f"{API}/auth/register", json=REG)
    client.cookies.clear()
    a = client.post(f"{API}/auth/login", json={"email": REG["email"], "password": "Wrong!pass123"})
    b = client.post(f"{API}/auth/login", json={"email": "nobody@example.com", "password": "Wrong!pass123"})
    assert a.status_code == b.status_code == 401 and a.json() == b.json()


def test_email_verification(client, db):
    client.post(f"{API}/auth/register", json=REG)
    tok = _last_token(db, "asha@example.com")
    assert client.post(f"{API}/auth/verify-email", json={"token": tok}, headers=_csrf(client)).status_code == 200
    assert client.get(f"{API}/auth/me").json()["email_verified"]
    # single use
    assert client.post(f"{API}/auth/verify-email", json={"token": tok}, headers=_csrf(client)).status_code == 400


def test_refresh_rotation_and_replay_detection(client):
    client.post(f"{API}/auth/register", json=REG)
    old_refresh = client.cookies.get("sfx_refresh", path=f"{API}/auth")
    r = client.post(f"{API}/auth/refresh", headers=_csrf(client))
    assert r.status_code == 200
    new_refresh = client.cookies.get("sfx_refresh", path=f"{API}/auth")
    assert new_refresh and new_refresh != old_refresh
    # replaying the old refresh token revokes the whole session
    client.cookies.set("sfx_refresh", old_refresh, path=f"{API}/auth")
    assert client.post(f"{API}/auth/refresh", headers=_csrf(client)).status_code == 401
    client.cookies.set("sfx_refresh", new_refresh, path=f"{API}/auth")
    assert client.post(f"{API}/auth/refresh", headers=_csrf(client)).status_code == 401


def test_password_reset_revokes_sessions(client, db):
    client.post(f"{API}/auth/register", json=REG)
    access_before = client.cookies.get("sfx_access")
    r = client.post(f"{API}/auth/forgot-password", json={"email": "asha@example.com"}, headers=_csrf(client))
    assert r.status_code == 202
    assert client.post(f"{API}/auth/forgot-password", json={"email": "ghost@example.com"},
                       headers=_csrf(client)).json() == r.json()  # no account enumeration
    tok = _last_token(db, "asha@example.com")
    r = client.post(f"{API}/auth/reset-password", json={"token": tok, "new_password": "N3w!Password99"},
                    headers=_csrf(client))
    assert r.status_code == 200
    assert client.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {access_before}"}).status_code == 401
    client.cookies.clear()
    assert client.post(f"{API}/auth/login", json={"email": REG["email"], "password": PASSWORD}).status_code == 401
    assert client.post(f"{API}/auth/login", json={"email": REG["email"], "password": "N3w!Password99"}).status_code == 200


def test_company_registration_pending(client):
    r = client.post(f"{API}/auth/register-company", json={
        **REG, "email": "hr@acme.example", "company_name": "Acme Pvt Ltd", "business_email": "hello@acme.example",
        "gstin": "27AAPFU0939F1ZV", "employee_count": "11-50"})
    assert r.status_code == 201, r.text
    me = r.json()
    assert "company_admin" in me["roles"] and me["membership"]["company"]["status"] == "pending"
    assert me["membership"]["role"] == "admin"
    client.cookies.clear()
    bad = client.post(f"{API}/auth/register-company", json={
        **REG, "email": "x@acme.example", "company_name": "X", "business_email": "a@b.co", "gstin": "BAD"})
    assert bad.status_code == 422


def test_admin_requires_mfa(client, make_user):
    no_mfa = make_user(RoleName.ADMIN, mfa=False)
    r = client.get(f"{API}/admin/dashboard", headers=no_mfa.headers)
    assert r.status_code == 403 and "Multi-factor" in r.json()["detail"]
    with_mfa = make_user(RoleName.ADMIN, mfa=True)
    assert client.get(f"{API}/admin/dashboard", headers=with_mfa.headers).status_code == 200
    plain = make_user()
    assert client.get(f"{API}/admin/dashboard", headers=plain.headers).status_code == 403


def test_mfa_enrolment_and_login(client, db):
    client.post(f"{API}/auth/register", json=REG)
    setup = client.post(f"{API}/auth/mfa/setup", headers=_csrf(client)).json()
    assert setup["otpauth_uri"].startswith("otpauth://totp/")
    assert client.post(f"{API}/auth/mfa/enable", json={"code": "000000"}, headers=_csrf(client)).status_code == 400
    r = client.post(f"{API}/auth/mfa/enable", json={"code": totp_now(setup["secret"])}, headers=_csrf(client))
    assert r.status_code == 200 and r.json()["mfa_enabled"]
    client.cookies.clear()
    r = client.post(f"{API}/auth/login", json={"email": REG["email"], "password": PASSWORD})
    assert r.json()["mfa_required"] and "sfx_access" not in client.cookies
    tok = r.json()["mfa_token"]
    assert client.post(f"{API}/auth/mfa/verify", json={"mfa_token": tok, "code": "123456"}).status_code == 401
    # the code used for enrolment cannot be replayed
    replay = client.post(f"{API}/auth/mfa/verify", json={"mfa_token": tok, "code": totp_now(setup["secret"])})
    assert replay.status_code == 401
    nxt = totp_now(setup["secret"], time.time() + 30)  # next time step (accepted within the +/-1 window)
    r = client.post(f"{API}/auth/mfa/verify", json={"mfa_token": tok, "code": nxt})
    assert r.status_code == 200 and r.json()["mfa_verified"]
    client.cookies.clear()
    tok = client.post(f"{API}/auth/login", json={"email": REG["email"], "password": PASSWORD}).json()["mfa_token"]
    assert client.post(f"{API}/auth/mfa/verify", json={"mfa_token": tok, "code": nxt}).status_code == 401


def test_suspended_user_blocked(client, admin, make_user, db):
    u = make_user()
    r = client.post(f"{API}/admin/users/{u.id}/status", json={"status": "suspended", "reason": "abuse"},
                    headers=admin.headers)
    assert r.status_code == 200
    assert client.get(f"{API}/auth/me", headers=u.headers).status_code == 401  # sessions revoked
    r = client.post(f"{API}/auth/login", json={"email": u.email, "password": PASSWORD})
    assert r.status_code == 403


def test_login_rate_limited(client):
    for _ in range(10):
        client.post(f"{API}/auth/login", json={"email": "x@example.com", "password": "Wrong!pass123"})
    r = client.post(f"{API}/auth/login", json={"email": "x@example.com", "password": "Wrong!pass123"})
    assert r.status_code == 429


def test_change_password(client, make_user, db):
    u = make_user()
    r = client.post(f"{API}/auth/change-password", json={"current_password": "nope", "new_password": "An0ther!Pass1"},
                    headers=u.headers)
    assert r.status_code == 400
    r = client.post(f"{API}/auth/change-password", json={"current_password": PASSWORD,
                                                         "new_password": "An0ther!Pass1"}, headers=u.headers)
    assert r.status_code == 200
    assert client.get(f"{API}/auth/me", headers=u.headers).status_code == 401  # old session revoked
    assert db.scalar(select(User).where(User.id == u.id)).password_hash.startswith("$argon2id$")


def test_health_and_security_headers(client):
    r = client.get(f"{API}/health")
    assert r.json()["status"] == "ok" and r.json()["payments_simulated"] is True
    assert r.headers["x-content-type-options"] == "nosniff" and r.headers["x-frame-options"] == "DENY"
    assert r.headers["cache-control"] == "no-store"


def test_update_own_name_and_phone(client, make_user):
    u = make_user()
    r = client.patch(f"{API}/auth/me", json={"name": "Renamed Person", "phone": "+919876543210"}, headers=u.headers)
    assert r.status_code == 200, r.text
    assert r.json()["name"] == "Renamed Person" and r.json()["phone"] == "+919876543210"
    assert client.patch(f"{API}/auth/me", json={"name": "X"}, headers=u.headers).status_code == 422
    r = client.patch(f"{API}/auth/me", json={"email": "x@y.z", "name": "Still Fine"}, headers=u.headers)
    assert r.json()["email"] != "x@y.z"


def test_seed_style_internal_domain_can_log_in(client, db):
    from app.core.security import hash_password
    db.add(User(name="Staff Person", email="ops@sofzenix.local", password_hash=hash_password(PASSWORD)))
    db.commit()
    r = client.post(f"{API}/auth/login", json={"email": " OPS@sofzenix.local ", "password": PASSWORD})
    assert r.status_code == 200, r.text
