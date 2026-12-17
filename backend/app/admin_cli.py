"""Staff account management from the command line (no web sign-up exists in the revised scope).

    python -m app.admin_cli create-admin --email admin@example.com --name "Full Name"
    python -m app.admin_cli set-password --email admin@example.com
    python -m app.admin_cli reset-mfa --email admin@example.com
    python -m app.admin_cli list-admins

The password is read from the ADMIN_PASSWORD environment variable or asked for interactively (never passed as a
command-line argument, so it does not end up in shell history). It is stored only as an Argon2id hash. In the
final client scope the administrator signs in with email and password only; reset-mfa applies to the switched-off
commercial scope (staff two-factor sign-in).
"""
import argparse
import getpass
import os
import sys
from datetime import UTC, datetime

from sqlalchemy import select

from app.core.security import ADMIN_MIN_PASSWORD_LENGTH, admin_password_problem, hash_password, validate_password_strength
from app.db.session import SessionLocal
from app.models import RoleName, User
from app.services import sessions
from app.services.audit import audit


def _password() -> str:
    pw = os.environ.get("ADMIN_PASSWORD")
    if not pw:
        pw = getpass.getpass(f"New password (min {ADMIN_MIN_PASSWORD_LENGTH} characters, letters and numbers): ")
        if getpass.getpass("Repeat password: ") != pw:
            raise SystemExit("Passwords do not match")
    if problem := admin_password_problem(pw):
        raise SystemExit(problem)
    try:
        return validate_password_strength(pw)
    except ValueError as e:
        raise SystemExit(str(e)) from e


def _user(db, email: str) -> User:
    u = db.scalar(select(User).where(User.email == email.strip().lower()))
    if not u:
        raise SystemExit(f"No account with email {email}")
    return u


def _other_admins(db, email: str) -> list[User]:
    from app.models import Role, UserRole
    q = select(User).join(UserRole, UserRole.user_id == User.id).join(Role, Role.id == UserRole.role_id).where(
        Role.name == RoleName.ADMIN.value, User.email != email)
    return [u for u in db.scalars(q) if u.is_active]


def create_admin(email: str, name: str, replace: bool = False) -> None:
    """Single-administrator site (final client scope): refuses a second active administrator unless --replace, which
    removes the administrator role from the others and signs them out."""
    from app.core.config import get_settings
    with SessionLocal() as db:
        email = email.strip().lower()
        u = db.scalar(select(User).where(User.email == email))
        new_password = None if u else _password()  # checked before anything changes or is reported
        others = _other_admins(db, email)
        if others and not get_settings().commerce_enabled:
            if not replace:
                sys.exit(f"An administrator already exists ({', '.join(o.email for o in others)}). This site has a single "
                         "administrator: use set-password / reset-mfa for that account, or create-admin --replace to "
                         "hand over to a new account.")
            for o in others:
                sessions.remove_role(o, RoleName.ADMIN)
                sessions.revoke_all(db, o.id, "admin_replaced_cli")
                audit(db, None, "staff.admin_replaced_cli", "user", o.id, by=email)
                print(f"{o.email}: administrator role removed, signed out.")
        if u:
            sessions.ensure_role(db, u, RoleName.ADMIN)
            print(f"{email} already exists: administrator role ensured (password unchanged).")
        else:
            u = User(email=email, name=name, password_hash=hash_password(new_password),
                     email_verified_at=datetime.now(UTC))
            db.add(u)
            db.flush()
            sessions.ensure_role(db, u, RoleName.ADMIN)
            print(f"Administrator {email} created. Sign in at /login with this email and password.")
        audit(db, None, "staff.create_cli", "user", u.id, role="admin")
        db.commit()


def set_password(email: str) -> None:
    with SessionLocal() as db:
        u = _user(db, email)
        u.password_hash, u.must_change_password = hash_password(_password()), False
        sessions.revoke_all(db, u.id, "password_reset_cli")
        audit(db, None, "user.password_reset_cli", "user", u.id)
        db.commit()
        print(f"Password updated for {u.email}; existing sessions were signed out.")


def reset_mfa(email: str) -> None:
    with SessionLocal() as db:
        u = _user(db, email)
        u.mfa_enabled, u.mfa_secret = False, None
        sessions.revoke_all(db, u.id, "mfa_reset_cli")
        audit(db, None, "user.mfa_reset_cli", "user", u.id)
        db.commit()
        print(f"Two-factor authentication reset for {u.email}; they set it up again at next sign-in.")


def list_admins() -> None:
    with SessionLocal() as db:
        for u in db.scalars(select(User).order_by(User.email)):
            if RoleName.ADMIN in u.roles:
                print(f"{u.email}\t{u.name}\t{u.status}")


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="python -m app.admin_cli", description="Sofzenix staff accounts")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("create-admin")
    c.add_argument("--email", required=True)
    c.add_argument("--name", required=True)
    c.add_argument("--replace", action="store_true", help="hand over: remove the administrator role from other accounts")
    for name in ("set-password", "reset-mfa"):
        sub.add_parser(name).add_argument("--email", required=True)
    sub.add_parser("list-admins")
    a = ap.parse_args(argv)
    if a.cmd == "create-admin":
        create_admin(a.email, a.name, a.replace)
    elif a.cmd == "set-password":
        set_password(a.email)
    elif a.cmd == "reset-mfa":
        reset_mfa(a.email)
    else:
        list_admins()


if __name__ == "__main__":
    main(sys.argv[1:])
