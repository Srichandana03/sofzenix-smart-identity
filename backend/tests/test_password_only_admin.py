"""SRS F-15: the single administrator signs in with email and password only (no code step, no authenticator setup).
The other protections stay: Argon2id hashing, rate limiting, sessions/refresh rotation, CSRF, logout, admin checks."""
import pytest
from sqlalchemy import select

from app.core.config import Settings
from app.core.security import hash_password
from app.models import AuthSession, RoleName, User
from tests.conftest import API
from tests.test_revised_scope import revised  # noqa: F401

PW = "Final-admin-passw0rd-2026"


def _admin(db, make_user, email="owner@example.com", legacy_mfa=False):
    a = make_user(RoleName.ADMIN, email=email)
    u = db.get(User, a.id)
    u.password_hash = hash_password(PW)
    if legacy_mfa:  # an account that had set up TOTP in the old flow
        u.mfa_secret, u.mfa_enabled = "JBSWY3DPEHPK3PXP", True
    db.commit()
    return u


@pytest.mark.parametrize("legacy_mfa", [False, True])
def test_email_and_password_go_straight_to_the_dashboard(client, db, revised, make_user, legacy_mfa):  # noqa: F811
    u = _admin(db, make_user, legacy_mfa=legacy_mfa)
    r = client.post(f"{API}/auth/login", json={"email": u.email, "password": PW})
    assert r.status_code == 200, r.text
    body = r.json()
    assert "mfa_token" not in body and body["mfa_required"] is False and "admin" in body["roles"]
    assert client.get(f"{API}/admin/identities").status_code == 200  # the cookie session alone opens the admin API
    assert client.get(f"{API}/admin/identities/stats").status_code == 200


def test_two_factor_routes_are_gone(client, db, revised, make_user):  # noqa: F811
    a = make_user(RoleName.ADMIN)
    for path, body in (("/auth/mfa/verify", {"mfa_token": "x", "code": "123456"}), ("/auth/mfa/setup", None),
                       ("/auth/mfa/enable", {"code": "123456"})):
        assert client.post(f"{API}{path}", json=body, headers=a.headers).status_code == 404, path


def test_wrong_password_unknown_email_and_rate_limit(client, db, revised, make_user):  # noqa: F811
    u = _admin(db, make_user)
    assert client.post(f"{API}/auth/login", json={"email": u.email, "password": PW + "x"}).status_code == 401
    assert client.post(f"{API}/auth/login", json={"email": "nobody@example.com", "password": PW}).status_code == 401
    codes = [client.post(f"{API}/auth/login", json={"email": u.email, "password": "wrong-passw0rd"}).status_code
             for _ in range(15)]
    assert 429 in codes  # brute-force protection still applies


def test_unauthenticated_and_non_admin_are_refused(client, revised, make_user):  # noqa: F811
    assert client.get(f"{API}/admin/identities").status_code == 401
    assert client.get(f"{API}/admin/identities", headers=make_user().headers).status_code == 403


def test_logout_ends_the_session(client, db, revised, make_user):  # noqa: F811
    u = _admin(db, make_user)
    client.post(f"{API}/auth/login", json={"email": u.email, "password": PW})
    csrf = client.cookies.get("sfx_csrf")
    assert client.post(f"{API}/auth/logout", headers={"X-CSRF-Token": csrf}).status_code in (200, 204)
    assert client.get(f"{API}/admin/identities").status_code == 401


def test_cookie_writes_still_need_csrf(client, db, revised, make_user):  # noqa: F811
    u = _admin(db, make_user)
    client.post(f"{API}/auth/login", json={"email": u.email, "password": PW})
    assert client.post(f"{API}/admin/identities", json={"name": "X"}).status_code == 403  # no X-CSRF-Token


def test_replacing_the_administrator_revokes_the_old_login(db, client, revised, monkeypatch, make_user):  # noqa: F811
    from app import admin_cli
    old = _admin(db, make_user, email="old-admin@example.com")
    client.post(f"{API}/auth/login", json={"email": old.email, "password": PW})
    monkeypatch.setenv("ADMIN_PASSWORD", "New-owner-passw0rd-2026")
    admin_cli.main(["create-admin", "--email", "new-owner@example.com", "--name", "Owner", "--replace"])
    db.expire_all()
    assert client.get(f"{API}/admin/identities").status_code == 401  # old session revoked
    client.cookies.clear()
    assert client.post(f"{API}/auth/login", json={"email": old.email, "password": PW}).status_code == 401
    assert all(s.revoked_at for s in db.scalars(select(AuthSession).where(AuthSession.user_id == old.id)))
    r = client.post(f"{API}/auth/login", json={"email": "new-owner@example.com", "password": "New-owner-passw0rd-2026"})
    assert r.status_code == 200 and "mfa_token" not in r.json()
    admins = [x for x in db.scalars(select(User)) if RoleName.ADMIN in x.roles and x.is_active]
    assert [x.email for x in admins] == ["new-owner@example.com"]
    new = db.scalar(select(User).where(User.email == "new-owner@example.com"))
    assert new.password_hash.startswith("$argon2id$") and "New-owner" not in new.password_hash


def test_production_does_not_require_mfa_in_the_final_scope_but_keeps_the_rest():
    base = {"app_env": "production", "secret_key": "k" * 40, "cookie_secure": True,
            "public_web_url": "https://verify.example.com", "database_url": "postgresql+psycopg://u:p@db/x",
            "commerce_enabled": False, "admin_mfa_required": False}
    problems = Settings(**base).production_problems()
    assert not any("MFA" in x for x in problems)
    assert any("COOKIE_SECURE" in x for x in Settings(**{**base, "cookie_secure": False}).production_problems())
    assert any("https" in x for x in Settings(**{**base, "public_web_url": "http://x.example.com"}).production_problems())
    assert Settings(**{**base, "commerce_enabled": True}).mfa_in_use is False  # explicit opt-out
    assert any("MFA" in x for x in Settings(**{**base, "commerce_enabled": True}).production_problems())


def test_seed_never_adds_a_second_administrator(db, revised, monkeypatch, make_user):  # noqa: F811
    from app import seed as seed_mod
    s = revised
    monkeypatch.setattr(s, "seed_admin_email", "")
    seed_mod.seed()  # empty SEED_ADMIN_EMAIL: no account (production uses admin_cli create-admin)
    db.expire_all()
    assert not db.scalar(select(User).where(User.email == ""))
    make_user(RoleName.ADMIN, email="owner@example.com")
    monkeypatch.setattr(s, "seed_admin_email", "second@example.com")
    monkeypatch.setattr(s, "seed_admin_password", "Another-passw0rd-2026")
    seed_mod.seed()  # an administrator exists: the migrate step must not create another
    db.expire_all()
    assert not db.scalar(select(User).where(User.email == "second@example.com"))
    from app.models import Product
    for x in db.scalars(select(Product)):
        db.delete(x)
    db.commit()
    seed_mod.seed()  # the commercial card price list is not created in the final scope
    assert db.scalar(select(Product)) is None


def test_no_default_administrator_or_known_password_is_shipped(db, revised, monkeypatch):  # noqa: F811
    """Out of the box (no SEED_ADMIN_* set) seeding creates no account at all, and the password published in early
    development examples is refused in production."""
    from app import seed as seed_mod
    defaults = Settings(_env_file=None)
    assert defaults.seed_admin_email == "" and defaults.seed_admin_password == ""
    monkeypatch.setattr(revised, "seed_admin_email", defaults.seed_admin_email)
    monkeypatch.setattr(revised, "seed_admin_password", defaults.seed_admin_password)
    seed_mod.seed()
    db.expire_all()
    from app.models import Role, UserRole
    admins = select(User).join(UserRole, UserRole.user_id == User.id).join(Role, Role.id == UserRole.role_id).where(
        Role.name == RoleName.ADMIN)
    assert db.scalar(admins) is None
    assert any("SEED_ADMIN_PASSWORD" in p for p in Settings(_env_file=None, app_env="production",
                                                          seed_admin_password="ChangeMe!Admin123").production_problems())


def test_a_failed_handover_leaves_the_administrator_untouched(db, revised, monkeypatch, make_user, capsys):  # noqa: F811
    """create-admin --replace with an unacceptable password stops before demoting or reporting anything."""
    from app import admin_cli
    old = _admin(db, make_user, email="current-admin@example.com")
    monkeypatch.setenv("ADMIN_PASSWORD", "short1")
    with pytest.raises(SystemExit, match="at least 12"):
        admin_cli.main(["create-admin", "--email", "next-admin@example.com", "--name", "Next", "--replace"])
    assert "removed" not in capsys.readouterr().out
    db.expire_all()
    assert RoleName.ADMIN in db.get(User, old.id).roles
    assert not db.scalar(select(User).where(User.email == "next-admin@example.com"))


SHORT = SHORT1 = "Shortpw123"  # 10 characters with letters and numbers: too short for the administrator


def test_administrator_passwords_need_12_characters_everywhere(client, db, revised, monkeypatch, make_user):  # noqa: F811
    from app import admin_cli
    from app.services import sessions
    assert len(SHORT) == 10
    # 1. CLI (account creation and set-password)
    monkeypatch.setenv("ADMIN_PASSWORD", SHORT)
    with pytest.raises(SystemExit, match="at least 12"):
        admin_cli.main(["create-admin", "--email", "owner@example.com", "--name", "Owner"])
    db.expire_all()
    assert not db.scalar(select(User).where(User.email == "owner@example.com"))
    u = _admin(db, make_user)
    with pytest.raises(SystemExit, match="at least 12"):
        admin_cli.main(["set-password", "--email", u.email])
    # 2. Settings -> Change password
    client.post(f"{API}/auth/login", json={"email": u.email, "password": PW})
    h = {"X-CSRF-Token": client.cookies.get("sfx_csrf")}
    r = client.post(f"{API}/auth/change-password", json={"current_password": PW, "new_password": SHORT1}, headers=h)
    assert r.status_code == 422 and "at least 12" in r.text
    ok = client.post(f"{API}/auth/change-password", json={"current_password": PW, "new_password": PW + "x"}, headers=h)
    assert ok.status_code == 200
    # 3. Forgot password -> reset link
    token = sessions.issue_token(db, u, "reset_password", 1)
    db.commit()
    client.cookies.clear()
    r = client.post(f"{API}/auth/reset-password", json={"token": token, "new_password": SHORT1})
    assert r.status_code == 422 and "at least 12" in r.text
    r = client.post(f"{API}/auth/reset-password", json={"token": token, "new_password": "Reset-passw0rd-2026"})
    assert r.status_code == 200, r.text  # the refused attempt did not use up the link
    assert client.post(f"{API}/auth/login", json={"email": u.email, "password": "Reset-passw0rd-2026"}).status_code == 200


def test_non_administrators_keep_the_general_rule(client, db, make_user):
    from app.core.security import hash_password
    a = make_user()
    user = db.get(User, a.id)
    user.password_hash = hash_password(PW)
    db.commit()
    r = client.post(f"{API}/auth/change-password", json={"current_password": PW, "new_password": SHORT1},
                    headers=a.headers)
    assert r.status_code == 200, r.text
