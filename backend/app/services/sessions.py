"""Login sessions with rotating refresh tokens, email/reset tokens and role helpers."""
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException, Response, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import create_access_token, new_token, token_hash
from app.models import AuthSession, Role, User, UserRole, VerificationToken, aware


def ensure_role(db: Session, user: User, name: str) -> None:
    if name in user.roles:
        return
    role = db.scalar(select(Role).where(Role.name == name))
    if not role:
        role = Role(name=name)
        db.add(role)
        db.flush()
    user.user_roles.append(UserRole(user_id=user.id, role_id=role.id, role=role))


def remove_role(user: User, name: str) -> None:
    user.user_roles[:] = [ur for ur in user.user_roles if ur.role.name != name]


def _set_cookies(response: Response, access: str, refresh: str | None) -> None:
    s = get_settings()
    common = {"httponly": True, "secure": s.cookie_secure, "samesite": "lax"}
    response.set_cookie(s.access_cookie, access, max_age=s.access_token_minutes * 60, path="/", **common)
    if refresh:
        response.set_cookie(s.refresh_cookie, refresh, max_age=s.refresh_token_days * 86400,
                            path=f"{s.api_prefix}/auth", **common)
    # Double-submit CSRF token, readable by the frontend and echoed in X-CSRF-Token.
    response.set_cookie(s.csrf_cookie, new_token(16), max_age=s.refresh_token_days * 86400, path="/",
                        secure=s.cookie_secure, samesite="lax", httponly=False)


def clear_cookies(response: Response) -> None:
    s = get_settings()
    response.delete_cookie(s.access_cookie, path="/")
    response.delete_cookie(s.refresh_cookie, path=f"{s.api_prefix}/auth")
    response.delete_cookie(s.csrf_cookie, path="/")


def start_session(db: Session, user: User, response: Response | None, *, mfa_verified: bool,
                  user_agent: str | None = None) -> tuple[AuthSession, str, str]:
    s = get_settings()
    refresh = new_token()
    sess = AuthSession(user_id=user.id, refresh_token_hash=token_hash(refresh), mfa_verified=mfa_verified,
                       expires_at=datetime.now(UTC) + timedelta(days=s.refresh_token_days),
                       user_agent=(user_agent or "")[:300] or None)
    db.add(sess)
    db.flush()
    access = create_access_token(str(user.id), str(sess.id))
    if response is not None:
        _set_cookies(response, access, refresh)
    return sess, access, refresh


def rotate(db: Session, refresh: str, response: Response) -> AuthSession:
    h = token_hash(refresh)
    sess = db.scalar(select(AuthSession).where(AuthSession.refresh_token_hash == h))
    if not sess:
        reused = db.scalar(select(AuthSession).where(AuthSession.previous_token_hash == h))
        if reused and not reused.revoked_at:  # an old token was replayed: assume theft, kill the session
            reused.revoked_at, reused.revoked_reason = datetime.now(UTC), "refresh_reuse"
            from app.services.audit import audit
            audit(db, db.get(User, reused.user_id), "auth.refresh_reuse", "session", reused.id)
            db.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expired")
    if sess.revoked_at or aware(sess.expires_at) < datetime.now(UTC):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expired")
    new_refresh = new_token()
    sess.previous_token_hash, sess.refresh_token_hash = h, token_hash(new_refresh)
    sess.last_used_at = datetime.now(UTC)
    db.commit()
    _set_cookies(response, create_access_token(str(sess.user_id), str(sess.id)), new_refresh)
    return sess


def revoke_all(db: Session, user_id, reason: str) -> None:
    db.execute(update(AuthSession).where(AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None))
               .values(revoked_at=datetime.now(UTC), revoked_reason=reason))


def issue_token(db: Session, user: User, purpose: str, hours: int) -> str:
    tok = new_token()
    db.add(VerificationToken(user_id=user.id, purpose=purpose, token_hash=token_hash(tok),
                             expires_at=datetime.now(UTC) + timedelta(hours=hours)))
    return tok


def consume_token(db: Session, tok: str, purpose: str) -> User:
    vt = db.scalar(select(VerificationToken).where(VerificationToken.token_hash == token_hash(tok),
                                                   VerificationToken.purpose == purpose))
    if not vt or vt.used_at or aware(vt.expires_at) < datetime.now(UTC):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "This link is invalid or has expired")
    vt.used_at = datetime.now(UTC)
    return db.get(User, vt.user_id)
