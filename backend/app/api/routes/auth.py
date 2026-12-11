import json
import re
import secrets
import uuid
from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import AfterValidator, BaseModel, EmailStr, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.deps import (
    Principal,
    active_membership,
    get_optional_principal,
    get_principal,
    require_mfa_scope,
    require_public_signup,
)
from app.core.security import (
    admin_password_problem,
    create_access_token,
    decode_token,
    dummy_verify,
    hash_password,
    rate_limiter,
    totp_accept,
    totp_secret,
    totp_uri,
    verify_password,
)
from app.db.session import get_db
from app.models import (
    AuthSession,
    Company,
    CompanyMember,
    CompanyStatus,
    Consent,
    MemberRole,
    RoleName,
    User,
    UserStatus,
)
from app.schemas import GSTIN, CompanyBrief, MembershipOut, Password, Phone, Url, user_out
from app.services import qr as qrsvc
from app.services import sessions
from app.services.audit import audit
from app.services.notify import notify_admins, send_email

router = APIRouter(prefix="/auth", tags=["auth"])


class RegisterIndividual(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    email: EmailStr
    phone: Phone = None
    password: Password
    consent: bool


class RegisterCompany(RegisterIndividual):
    company_name: str = Field(min_length=2, max_length=200)
    industry: str | None = Field(None, max_length=120)
    website: Url = None
    address: str | None = Field(None, max_length=1000)
    city: str | None = Field(None, max_length=120)
    state: str | None = Field(None, max_length=120)
    postal_code: str | None = Field(None, max_length=16)
    business_email: EmailStr
    business_phone: Phone = None
    gstin: GSTIN = None
    employee_count: str | None = Field(None, pattern=r"^(1-10|11-50|51-200|201-1000|1000\+)$")


# Login/forgot accept any stored address: staff accounts may use internal domains (e.g. *.local) that
# EmailStr rejects as reserved. Registration still validates strictly.
LoginEmail = Annotated[str, Field(min_length=3, max_length=254), AfterValidator(lambda v: v.strip().lower())]


class Login(BaseModel):
    email: LoginEmail
    password: str = Field(max_length=128)


class MfaVerify(BaseModel):
    mfa_token: str
    code: str = Field(min_length=6, max_length=6)


class TokenIn(BaseModel):
    token: str = Field(min_length=10, max_length=200)


class ForgotIn(BaseModel):
    email: LoginEmail


class ResetIn(BaseModel):
    token: str = Field(min_length=10, max_length=200)
    new_password: Password


class ChangePassword(BaseModel):
    current_password: str
    new_password: Password


class CodeIn(BaseModel):
    code: str = Field(min_length=6, max_length=6)


def slugify(text: str) -> str:
    return (re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "x")[:60]


def me_payload(db: Session, user: User, sess: AuthSession | None = None) -> dict:
    m = active_membership(db, user.id)
    out = user_out(user).model_dump(mode="json")
    out["membership"] = MembershipOut(
        company=CompanyBrief.model_validate(m.company), role=m.role, designation=m.designation,
        department=m.department.name if m.department else None, employee_code=m.employee_code,
    ).model_dump(mode="json") if m else None
    is_staff = bool(user.roles & {RoleName.ADMIN, RoleName.OPERATOR})
    out["mfa_required"] = is_staff and get_settings().mfa_in_use
    out["mfa_verified"] = bool(sess and sess.mfa_verified)
    return out


def _limit(request: Request, key: str, limit: int) -> None:
    ip = request.client.host if request.client else "?"
    if not rate_limiter.hit(f"{key}:{ip}", limit):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many attempts. Please wait a minute.")


def _limit_account(key: str, limit: int, window_s: float = 60.0) -> None:
    """Per-account throttle independent of the client IP (stops distributed guessing against one account)."""
    if not rate_limiter.hit(f"acct:{key}", limit, window_s):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many attempts. Please wait a minute.")


ACCOUNT_LOGIN_PER_MINUTE = 20  # across all IPs; per-IP+email limit is rate_limit_login_per_minute
MFA_PER_USER_PER_5_MIN = 10  # 10 guesses in 5 min against a 1-in-a-million code space
PASSWORD_CHECKS_PER_MINUTE = 5  # change-password / delete-account current-password checks per user


def _new_user(db: Session, body: RegisterIndividual, role: str) -> User:
    if not body.consent:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "You must accept the terms and privacy policy")
    if db.scalar(select(func.count()).select_from(User).where(User.email == body.email.lower())):
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email already exists")
    u = User(name=body.name.strip(), email=body.email.lower(), phone=body.phone, password_hash=hash_password(body.password))
    db.add(u)
    try:
        db.flush()  # a concurrent sign-up with the same email loses here, on the unique index
    except IntegrityError as e:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email already exists") from e
    sessions.ensure_role(db, u, role)
    db.add(Consent(user_id=u.id, kind="terms_privacy", version=get_settings().terms_version))
    return u


def _send_verification(db: Session, u: User) -> None:
    tok = sessions.issue_token(db, u, "verify_email", hours=48)
    send_email(db, u.email, "Verify your Sofzenix email",
               f"Hi {u.name},\n\nConfirm your email: {get_settings().public_web_url}/verify-email?token={tok}\n"
               "This link expires in 48 hours.")


@router.post("/register", status_code=201, dependencies=[Depends(require_public_signup)])
def register(body: RegisterIndividual, request: Request, response: Response, db: Session = Depends(get_db)):
    _limit(request, "register", 10)
    u = _new_user(db, body, RoleName.INDIVIDUAL)
    _send_verification(db, u)
    audit(db, u, "user.register", "user", u.id)
    sess, _, _ = sessions.start_session(db, u, response, mfa_verified=False, user_agent=request.headers.get("user-agent"))
    db.commit()
    return me_payload(db, u, sess)


@router.post("/register-company", status_code=201, dependencies=[Depends(require_public_signup)])
def register_company(body: RegisterCompany, request: Request, response: Response, db: Session = Depends(get_db)):
    _limit(request, "register", 10)
    u = _new_user(db, body, RoleName.COMPANY_ADMIN)
    base = slug = slugify(body.company_name)
    while db.scalar(select(func.count()).select_from(Company).where(Company.slug == slug)):
        slug = f"{base}-{secrets.token_hex(2)}"
    co = Company(owner_id=u.id, name=body.company_name.strip(), slug=slug, industry=body.industry, website=body.website,
                 email=body.business_email.lower(), phone=body.business_phone, address=body.address, city=body.city,
                 state=body.state, postal_code=body.postal_code, gstin=body.gstin, employee_count=body.employee_count,
                 status=CompanyStatus.PENDING)
    db.add(co)
    db.flush()
    db.add(CompanyMember(company_id=co.id, user_id=u.id, role=MemberRole.ADMIN, designation="Administrator"))
    _send_verification(db, u)
    audit(db, u, "company.register", "company", co.id)
    notify_admins(db, "New company awaiting verification", co.name, "/admin/companies")
    sess, _, _ = sessions.start_session(db, u, response, mfa_verified=False, user_agent=request.headers.get("user-agent"))
    db.commit()
    return me_payload(db, u, sess)


def _single_admin_refused(u: User) -> bool:
    """Final client scope: only the administrator manages the site. With the commercial scope off, accounts without
    the admin role (legacy customers, company admins, printing operators) cannot sign in."""
    return not get_settings().commerce_enabled and RoleName.ADMIN.value not in u.roles


@router.post("/login")
def login(body: Login, request: Request, response: Response, db: Session = Depends(get_db)):
    _limit(request, f"login:{body.email.lower()}", get_settings().rate_limit_login_per_minute)
    _limit_account(f"login:{body.email.lower()}", ACCOUNT_LOGIN_PER_MINUTE)
    u = db.scalar(select(User).where(User.email == body.email.lower()))
    if not u:
        dummy_verify()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password")
    if not verify_password(body.password, u.password_hash):
        audit(db, u, "auth.login_failed", "user", u.id)
        db.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password")
    if u.status == UserStatus.SUSPENDED:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This account is suspended. Contact support.")
    if _single_admin_refused(u):
        audit(db, u, "auth.login_refused_not_admin", "user", u.id)
        db.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password")
    if u.mfa_enabled and get_settings().mfa_in_use:  # second step (commercial scope only); no session yet
        return {"mfa_required": True,
                "mfa_token": create_access_token(str(u.id), "pending", purpose="mfa", minutes=5)}
    u.last_login_at = datetime.now(UTC)
    sess, _, _ = sessions.start_session(db, u, response, mfa_verified=False, user_agent=request.headers.get("user-agent"))
    audit(db, u, "auth.login", "user", u.id)
    db.commit()
    return me_payload(db, u, sess)


@router.post("/mfa/verify", dependencies=[Depends(require_mfa_scope)])
def mfa_verify(body: MfaVerify, request: Request, response: Response, db: Session = Depends(get_db)):
    _limit(request, "mfa", 10)
    data = decode_token(body.mfa_token, purpose="mfa")
    u = db.get(User, uuid.UUID(data["sub"])) if data else None
    if u:
        _limit_account(f"mfa:{u.id}", MFA_PER_USER_PER_5_MIN, 300)
    if not u or not u.is_active or not totp_accept(u, body.code):
        if u:
            audit(db, u, "auth.mfa_failed", "user", u.id)
            db.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired code")
    u.last_login_at = datetime.now(UTC)
    sess, _, _ = sessions.start_session(db, u, response, mfa_verified=True, user_agent=request.headers.get("user-agent"))
    audit(db, u, "auth.login_mfa", "user", u.id)
    db.commit()
    return me_payload(db, u, sess)


@router.post("/mfa/setup", dependencies=[Depends(require_mfa_scope)])
def mfa_setup(p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    if p.user.mfa_enabled:
        raise HTTPException(status.HTTP_409_CONFLICT, "MFA is already enabled")
    p.user.mfa_secret = totp_secret()
    db.commit()
    uri = totp_uri(p.user.mfa_secret, p.user.email)
    return {"secret": p.user.mfa_secret, "otpauth_uri": uri, "qr_svg": qrsvc.svg(uri, scale=5).decode()}


@router.post("/mfa/enable", dependencies=[Depends(require_mfa_scope)])
def mfa_enable(body: CodeIn, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    if not p.user.mfa_secret or not totp_accept(p.user, body.code):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid code")
    p.user.mfa_enabled = True
    p.session.mfa_verified = True
    audit(db, p.user, "auth.mfa_enabled", "user", p.id)
    db.commit()
    return me_payload(db, p.user, p.session)


@router.post("/refresh")
def refresh(request: Request, response: Response, db: Session = Depends(get_db)):
    tok = request.cookies.get(get_settings().refresh_cookie)
    if not tok:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "No session")
    sess = sessions.rotate(db, tok, response)
    u = db.get(User, sess.user_id)
    if not u or not u.is_active or _single_admin_refused(u):  # suspended/deleted/not admin: end the session
        sess.revoked_at, sess.revoked_reason = datetime.now(UTC), "inactive_user"
        db.commit()
        sessions.clear_cookies(response)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expired")
    return me_payload(db, u, sess)


@router.post("/logout", status_code=204)
def logout(response: Response, p: Principal | None = Depends(get_optional_principal),
           db: Session = Depends(get_db)):
    if p:
        p.session.revoked_at, p.session.revoked_reason = datetime.now(UTC), "logout"
        db.commit()
    sessions.clear_cookies(response)


@router.post("/logout-all", status_code=204)
def logout_all(response: Response, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    sessions.revoke_all(db, p.id, "logout_all")
    db.commit()
    sessions.clear_cookies(response)


@router.get("/me")
def me(p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    return me_payload(db, p.user, p.session)


class MeUpdate(BaseModel):
    name: str | None = Field(None, min_length=2, max_length=120)
    phone: Phone = None


@router.patch("/me")
def update_me(body: MeUpdate, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    """Name and phone only; email changes would need re-verification and are not supported."""
    data = body.model_dump(exclude_unset=True)
    if "name" in data and data["name"]:
        p.user.name = data["name"].strip()
    if "phone" in data:
        p.user.phone = data["phone"]
    audit(db, p.user, "user.update_self", "user", p.user.id, fields=sorted(data))
    db.commit()
    return me_payload(db, p.user, p.session)


@router.post("/verify-email")
def verify_email(body: TokenIn, db: Session = Depends(get_db)):
    u = sessions.consume_token(db, body.token, "verify_email")
    u.email_verified_at = u.email_verified_at or datetime.now(UTC)
    audit(db, u, "user.verify_email", "user", u.id)
    db.commit()
    return {"verified": True}


@router.post("/resend-verification", status_code=202)
def resend_verification(request: Request, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    _limit(request, f"resend:{p.id}", 3)
    if not p.user.email_verified_at:
        _send_verification(db, p.user)
        db.commit()
    return {"sent": True}


@router.post("/forgot-password", status_code=202)
def forgot_password(body: ForgotIn, request: Request, db: Session = Depends(get_db)):
    _limit(request, "forgot", 5)
    u = db.scalar(select(User).where(User.email == body.email.lower()))
    if u and u.is_active:
        tok = sessions.issue_token(db, u, "reset_password", hours=1)
        send_email(db, u.email, "Reset your Sofzenix password",
                   f"Reset your password: {get_settings().public_web_url}/reset-password?token={tok}\n"
                   "This link expires in 1 hour. If you did not ask for this, ignore this email.")
        db.commit()
    return {"sent": True}  # identical response whether or not the account exists


def _check_staff_password(u: User, pw: str) -> None:
    if u.roles & {RoleName.ADMIN, RoleName.OPERATOR} and (problem := admin_password_problem(pw)):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, problem)


@router.post("/reset-password")
def reset_password(body: ResetIn, db: Session = Depends(get_db)):
    u = sessions.consume_token(db, body.token, "reset_password")
    _check_staff_password(u, body.new_password)  # raises before commit: the reset link stays usable
    u.password_hash, u.must_change_password = hash_password(body.new_password), False
    u.email_verified_at = u.email_verified_at or datetime.now(UTC)  # proved control of the mailbox
    sessions.revoke_all(db, u.id, "password_reset")
    audit(db, u, "user.reset_password", "user", u.id)
    db.commit()
    return {"reset": True}


@router.post("/change-password")
def change_password(body: ChangePassword, request: Request, response: Response, p: Principal = Depends(get_principal),
                    db: Session = Depends(get_db)):
    _limit_account(f"pwcheck:{p.id}", PASSWORD_CHECKS_PER_MINUTE)
    if not verify_password(body.current_password, p.user.password_hash):
        audit(db, p.user, "user.change_password_failed", "user", p.id)
        db.commit()
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Current password is incorrect")
    _check_staff_password(p.user, body.new_password)
    p.user.password_hash, p.user.must_change_password = hash_password(body.new_password), False
    sessions.revoke_all(db, p.id, "password_change")
    sess, _, _ = sessions.start_session(db, p.user, response, mfa_verified=p.session.mfa_verified,
                                        user_agent=request.headers.get("user-agent"))
    audit(db, p.user, "user.change_password", "user", p.id)
    db.commit()
    return me_payload(db, p.user, sess)


# ------------------------------------------------------------------ data export & account deletion (SRS NFR)
@router.get("/me/export")
def export_my_data(p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    """Machine-readable copy of the user's personal data (account, profiles with all content, orders, consents)."""
    from app.api.routes.orders import order_out
    from app.models import Address, Consent, Notification, Order, Profile, ProfileAccessRequest
    from app.services.profile_content import build_content

    u = p.user
    data = {
        "exported_at": datetime.now(UTC).isoformat(),
        "account": user_out(u).model_dump(mode="json"),
        "profiles": [{"id": str(pr.id), "slug": pr.slug, "type": pr.type, "visibility": pr.visibility,
                      "status": pr.status, "privacy": pr.rules(), "content": build_content(db, pr)}
                     for pr in db.scalars(select(Profile).where(Profile.user_id == u.id))],
        "orders": [order_out(db, o, full=True) for o in db.scalars(select(Order).where(Order.user_id == u.id)).unique()],
        "addresses": [{"recipient": a.recipient, "phone": a.phone, "line1": a.line1, "line2": a.line2, "city": a.city,
                       "state": a.state, "postal_code": a.postal_code, "country": a.country}
                      for a in db.scalars(select(Address).where(Address.user_id == u.id))],
        "consents": [{"kind": c.kind, "version": c.version, "accepted_at": c.accepted_at.isoformat()}
                     for c in db.scalars(select(Consent).where(Consent.user_id == u.id))],
        "access_requests_made": [{"profile_id": str(r.profile_id), "status": r.status,
                                  "requested_at": r.requested_at.isoformat()}
                                 for r in db.scalars(select(ProfileAccessRequest)
                                                     .where(ProfileAccessRequest.requester_id == u.id))],
        "notifications": [{"title": n.title, "created_at": n.created_at.isoformat()}
                          for n in db.scalars(select(Notification).where(Notification.user_id == u.id))],
    }
    audit(db, u, "user.data_export", "user", u.id)
    db.commit()
    return Response(json.dumps(data, default=str, indent=2), media_type="application/json",
                    headers={"Content-Disposition": 'attachment; filename="sofzenix-my-data.json"',
                             "Cache-Control": "no-store"})


class DeleteAccountIn(BaseModel):
    password: str = Field(max_length=128)
    confirm: Literal["DELETE"]


@router.post("/me/delete")
def delete_my_account(body: DeleteAccountIn, response: Response, p: Principal = Depends(get_principal),
                      db: Session = Depends(get_db)):
    """Erase the account: personal profiles (with QR codes, events, designs) and uploads are deleted, company
    memberships end, sessions are revoked and the user row is anonymised. Orders and invoices are kept with their
    shipping snapshots for tax/legal retention. Blocked while an order is in production or the user owns a company."""
    from app.models import Address, Company, MediaAsset, Order, OrderStatus, Profile
    from app.services import storage

    u = p.user
    _limit_account(f"pwcheck:{u.id}", PASSWORD_CHECKS_PER_MINUTE)
    if not verify_password(body.password, u.password_hash):
        audit(db, u, "user.delete_failed", "user", u.id)
        db.commit()
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Password is incorrect")
    if {RoleName.ADMIN, RoleName.OPERATOR} & set(u.roles):
        raise HTTPException(status.HTTP_409_CONFLICT, "Staff accounts are removed by another administrator")
    if db.scalar(select(func.count()).select_from(Company).where(Company.owner_id == u.id,
                                                                   Company.status != "closed")):
        raise HTTPException(status.HTTP_409_CONFLICT, "Transfer or close your company before deleting your account")
    open_states = (OrderStatus.PAID, OrderStatus.DESIGN_APPROVED, OrderStatus.QUEUED, OrderStatus.PRINTING,
                   OrderStatus.QC, OrderStatus.REPRINT, OrderStatus.PACKED, OrderStatus.DISPATCHED,
                   OrderStatus.REFUND_PENDING)
    if db.scalar(select(func.count()).select_from(Order).where(Order.user_id == u.id, Order.status.in_(open_states))):
        raise HTTPException(status.HTTP_409_CONFLICT, "You have orders in progress; delete after they are delivered")
    for pr in db.scalars(select(Profile).where(Profile.user_id == u.id, Profile.company_id.is_(None))):
        db.delete(pr)
    for m in db.scalars(select(CompanyMember).where(CompanyMember.user_id == u.id)):
        m.status = "departed"
    keys = [a.storage_key for a in db.scalars(select(MediaAsset).where(MediaAsset.owner_id == u.id,
                                                                       MediaAsset.kind.in_(("photo", "logo",
                                                                                            "gallery", "resume"))))]
    db.query(MediaAsset).filter(MediaAsset.owner_id == u.id,
                                MediaAsset.kind.in_(("photo", "logo", "gallery", "resume"))).delete()
    db.query(Address).filter(Address.user_id == u.id).delete()
    for s_ in db.scalars(select(AuthSession).where(AuthSession.user_id == u.id, AuthSession.revoked_at.is_(None))):
        s_.revoked_at, s_.revoked_reason = datetime.now(UTC), "account_deleted"
    audit(db, u, "user.deleted", "user", u.id)
    u.name, u.email, u.phone = "Deleted user", f"deleted-{u.id.hex}@deleted.invalid", None
    u.password_hash, u.mfa_secret, u.mfa_enabled, u.status = hash_password(secrets.token_urlsafe(32)), None, False, \
        "deleted"
    db.commit()
    for k in keys:
        storage.delete(k)
    sessions.clear_cookies(response)
    return {"status": "deleted"}
