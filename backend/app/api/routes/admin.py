"""Sofzenix administrator back-office: verification, reviews, templates, catalogue, orders, users, audit."""
import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.routes.designs import design_out, template_out
from app.api.routes.orders import order_out
from app.api.routes.profiles import detail as profile_detail
from app.core.config import get_settings
from app.core.deps import Principal, require_admin, require_commerce
from app.core.security import hash_password, new_token
from app.db.session import get_db
from app.models import (
    AuditLog,
    CardDesign,
    CardTemplate,
    Company,
    CompanyMember,
    CompanyStatus,
    Order,
    OrderStatus,
    Payment,
    PrintJob,
    Product,
    Profile,
    ProfileEvent,
    ProfileReview,
    ProfileVersion,
    QRCode,
    QRScanLog,
    Refund,
    ReviewStatus,
    Role,
    RoleName,
    Shipment,
    TemplateVersion,
    User,
    UserRole,
    UserStatus,
)
from app.schemas import Page, Url, user_out
from app.services import cards, sessions
from app.services import orders as osvc
from app.services import qr as qrsvc
from app.services import templates as tpl
from app.services.audit import audit
from app.services.notify import notify, send_email
from app.services.pricing import (
    DEFAULT_BRANDING,
    DEFAULT_COMMERCE,
    DEFAULT_COMPANY,
    DEFAULT_PRINT_PROFILE,
    get_setting,
    put_setting,
)

router = APIRouter(prefix="/admin", tags=["admin"])


class CompanyDecision(BaseModel):
    decision: Literal["approved", "rejected", "suspended"]
    notes: str | None = Field(None, max_length=2000)


class ReviewDecision(BaseModel):
    decision: Literal["approved", "changes_requested", "rejected", "suspended"]
    remarks: str | None = Field(None, max_length=2000)


class UserStatusIn(BaseModel):
    status: Literal["active", "suspended"]
    reason: str | None = Field(None, max_length=500)


class StaffIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    email: EmailStr
    role: Literal["admin", "operator"]


class RolesIn(BaseModel):
    add: list[Literal["admin", "operator"]] = []
    remove: list[Literal["admin", "operator"]] = []


class TemplateIn(BaseModel):
    code: str = Field(pattern=r"^[a-z0-9_]{2,40}$")
    name: str = Field(min_length=2, max_length=120)
    description: str | None = Field(None, max_length=1000)
    type: Literal["visiting", "resume"]
    spec: dict
    premium: bool = False
    sort_order: int = 100


class TemplateUpdate(BaseModel):
    name: str | None = Field(None, min_length=2, max_length=120)
    description: str | None = Field(None, max_length=1000)
    active: bool | None = None
    premium: bool | None = None
    sort_order: int | None = None
    spec: dict | None = None  # creates a new immutable TemplateVersion


class ProductIn(BaseModel):
    sku: str = Field(pattern=r"^[A-Z0-9-]{3,40}$")
    name: str = Field(min_length=2, max_length=120)
    finish: Literal["matte", "glossy"]
    price_paise: int = Field(ge=100, le=10_000_000)
    tiers: list[dict] = Field(default_factory=list, max_length=10)
    material: str = "PVC 0.76 mm (CR80)"
    active: bool = True


class ProductUpdate(BaseModel):
    name: str | None = Field(None, min_length=2, max_length=120)
    price_paise: int | None = Field(None, ge=100, le=10_000_000)
    tiers: list[dict] | None = Field(None, max_length=10)
    active: bool | None = None


class TransitionIn(BaseModel):
    status: str
    remarks: str | None = Field(None, max_length=1000)


class QueueIn(BaseModel):
    operator_id: uuid.UUID | None = None


class RefundIn(BaseModel):
    amount_paise: int = Field(ge=1)
    reason: str = Field(min_length=3, max_length=500)


class CancelIn(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class ShipmentIn(BaseModel):
    courier: str = Field(min_length=2, max_length=120)
    tracking_number: str = Field(min_length=3, max_length=120)
    tracking_url: Url = None  # http(s) only: rendered as a link
    estimated_delivery: date | None = None


def _tiers(tiers: list[dict]) -> list[dict]:
    out = []
    for t in tiers:
        try:
            mq, up = int(t["min_qty"]), int(t["unit_price_paise"])
        except (KeyError, TypeError, ValueError) as e:
            raise HTTPException(422, "Each tier needs integer min_qty and unit_price_paise") from e
        if mq < 2 or up < 100:
            raise HTTPException(422, "Invalid tier")
        out.append({"min_qty": mq, "unit_price_paise": up})
    return sorted(out, key=lambda t: t["min_qty"])


# ------------------------------------------------------------------ dashboard
@router.get("/dashboard")
def dashboard(p: Principal = Depends(require_admin), db: Session = Depends(get_db)):
    c = lambda stmt: db.scalar(stmt) or 0  # noqa: E731
    paid = ("paid", "partially_refunded", "refunded")
    since = datetime.now(UTC) - timedelta(days=30)
    revenue = c(select(func.sum(Payment.amount_paise)).where(Payment.status.in_(paid)))
    refunds = c(select(func.sum(Refund.amount_paise)))
    status_counts = dict(db.execute(select(Order.status, func.count()).group_by(Order.status)).all())
    return {
        "users": c(select(func.count()).select_from(User)),
        "new_users_30d": c(select(func.count()).select_from(User).where(User.created_at >= since)),
        "companies": dict(db.execute(select(Company.status, func.count()).group_by(Company.status)).all()),
        "profiles": c(select(func.count()).select_from(Profile)),
        "published_profiles": c(select(func.count()).select_from(Profile).where(Profile.published_version_id.is_not(None))),
        "pending_profile_reviews": c(select(func.count()).select_from(Profile).where(
            Profile.status.in_((ReviewStatus.SUBMITTED, ReviewStatus.IN_REVIEW)))),
        "pending_design_reviews": c(select(func.count()).select_from(CardDesign).where(
            CardDesign.status.in_((ReviewStatus.SUBMITTED, ReviewStatus.IN_REVIEW)))),
        "pending_companies": c(select(func.count()).select_from(Company).where(
            Company.status == CompanyStatus.PENDING)),
        "orders_by_status": status_counts,
        "revenue_paise": revenue, "refunds_paise": refunds, "net_revenue_paise": revenue - refunds,
        "revenue_30d_paise": c(select(func.sum(Payment.amount_paise)).where(Payment.status.in_(paid),
                                                                          Payment.paid_at >= since)),
        "simulated_revenue_paise": c(select(func.sum(Payment.amount_paise)).where(
            Payment.status.in_(paid), Payment.is_simulated.is_(True))),
        "open_print_jobs": c(select(func.count()).select_from(PrintJob).where(
            PrintJob.status.in_(("queued", "printing", "qc")))),
    }


@router.get("/analytics/revenue", dependencies=[Depends(require_commerce)])
def revenue(days: int = Query(90, ge=7, le=730), p: Principal = Depends(require_admin), db: Session = Depends(get_db)):
    since = datetime.now(UTC) - timedelta(days=days)
    daily: dict[str, dict] = {}
    for pay in db.scalars(select(Payment).where(Payment.paid_at >= since)):
        d = daily.setdefault(pay.paid_at.date().isoformat(), {"date": pay.paid_at.date().isoformat(), "revenue_paise": 0,
                                                             "orders": 0, "simulated_paise": 0})
        d["revenue_paise"] += pay.amount_paise
        d["orders"] += 1
        if pay.is_simulated:
            d["simulated_paise"] += pay.amount_paise
    signups: dict[str, int] = {}
    for (created,) in db.execute(select(User.created_at).where(User.created_at >= since)):
        signups[created.date().isoformat()] = signups.get(created.date().isoformat(), 0) + 1
    return {"days": days, "daily": sorted(daily.values(), key=lambda r: r["date"]),
            "signups": [{"date": k, "count": v} for k, v in sorted(signups.items())]}


# ------------------------------------------------------------------ users
@router.get("/users", dependencies=[Depends(require_commerce)])
def users(q: str | None = Query(None, max_length=100), role: RoleName | None = None,
          status_: Literal["active", "suspended"] | None = Query(None, alias="status"),
          sort: Literal["newest", "oldest", "name", "email", "last_login"] = "newest",
          limit: int = Query(25, ge=1, le=200), offset: int = Query(0, ge=0),
          p: Principal = Depends(require_admin), db: Session = Depends(get_db)):
    """Server-side search (name/email/phone), role and status filters, sorting and pagination."""
    stmt = select(User)
    if q:
        like = f"%{q.strip().lower()}%"
        stmt = stmt.where(or_(func.lower(User.name).like(like), func.lower(User.email).like(like),
                              func.lower(func.coalesce(User.phone, "")).like(like)))
    if role:
        stmt = stmt.where(User.id.in_(select(UserRole.user_id).join(Role, Role.id == UserRole.role_id)
                                      .where(Role.name == role)))
    if status_:
        stmt = stmt.where(User.status == status_)
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0
    order = {"newest": User.created_at.desc(), "oldest": User.created_at.asc(), "name": func.lower(User.name),
             "email": User.email, "last_login": User.last_login_at.desc()}[sort]
    rows = db.scalars(stmt.order_by(order, User.id).limit(limit).offset(offset)).unique()
    return Page(items=[user_out(u) for u in rows], total=total, limit=limit, offset=offset)


@router.post("/users/{user_id}/status", dependencies=[Depends(require_commerce)])
def set_user_status(user_id: uuid.UUID, body: UserStatusIn, p: Principal = Depends(require_admin),
                    db: Session = Depends(get_db)):
    u = db.get(User, user_id)
    if not u:
        raise HTTPException(404, "User not found")
    if u.id == p.id:
        raise HTTPException(status.HTTP_409_CONFLICT, "You cannot change your own status")
    u.status = body.status
    if body.status == UserStatus.SUSPENDED:
        sessions.revoke_all(db, u.id, "suspended")
    audit(db, p.user, f"user.{body.status}", "user", u.id, reason=body.reason)
    db.commit()
    return user_out(u)


@router.post("/users/{user_id}/roles", dependencies=[Depends(require_commerce)])
def set_roles(user_id: uuid.UUID, body: RolesIn, p: Principal = Depends(require_admin), db: Session = Depends(get_db)):
    u = db.get(User, user_id)
    if not u:
        raise HTTPException(404, "User not found")
    if u.id == p.id and RoleName.ADMIN in body.remove:
        raise HTTPException(status.HTTP_409_CONFLICT, "You cannot remove your own admin role")
    for r in body.add:
        sessions.ensure_role(db, u, r)
    for r in body.remove:
        sessions.remove_role(u, r)
    sessions.revoke_all(db, u.id, "roles_changed")
    audit(db, p.user, "user.roles", "user", u.id, add=body.add, remove=body.remove)
    db.commit()
    db.refresh(u)
    return user_out(u)


@router.post("/staff", status_code=201, dependencies=[Depends(require_commerce)])
def create_staff(body: StaffIn, p: Principal = Depends(require_admin), db: Session = Depends(get_db)):
    """Create an operator/admin account. They set their password through the emailed reset link."""
    if db.scalar(select(User).where(User.email == body.email.lower())):
        raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered; assign the role instead")
    u = User(name=body.name, email=body.email.lower(), password_hash=hash_password(new_token()),
             email_verified_at=datetime.now(UTC), must_change_password=True)
    db.add(u)
    db.flush()
    sessions.ensure_role(db, u, body.role)
    tok = sessions.issue_token(db, u, "reset_password", hours=72)
    send_email(db, u.email, "Your Sofzenix staff account",
               f"Set your password: {get_settings().public_web_url}/reset-password?token={tok}\n"
               "Then enable two-factor authentication from your account page.")
    audit(db, p.user, "staff.create", "user", u.id, role=body.role)
    db.commit()
    return user_out(u)


# ------------------------------------------------------------------ companies
@router.get("/companies", dependencies=[Depends(require_commerce)])
def companies(status_: str | None = Query(None, alias="status"), p: Principal = Depends(require_admin),
              db: Session = Depends(get_db)):
    from app.api.routes.company import company_out
    stmt = select(Company).order_by(Company.created_at.desc())
    if status_:
        stmt = stmt.where(Company.status == status_)
    rows = list(db.scalars(stmt.limit(500)))
    counts = dict(db.execute(select(CompanyMember.company_id, func.count()).where(
        CompanyMember.company_id.in_([c.id for c in rows]), CompanyMember.status == "active")
        .group_by(CompanyMember.company_id)).all()) if rows else {}
    owners = {u.id: u for u in db.scalars(select(User).where(User.id.in_([c.owner_id for c in rows if c.owner_id])))}
    out = []
    for c in rows:
        o = owners.get(c.owner_id)
        out.append({**company_out(db, c), "active_members": counts.get(c.id, 0),
                    "owner": {"name": o.name, "email": o.email} if o else None})
    return out


@router.post("/companies/{company_id}/verify", dependencies=[Depends(require_commerce)])
def verify_company(company_id: uuid.UUID, body: CompanyDecision, p: Principal = Depends(require_admin),
                   db: Session = Depends(get_db)):
    from app.api.routes.company import company_out
    co = db.get(Company, company_id)
    if not co:
        raise HTTPException(404, "Company not found")
    co.status, co.verification_notes = body.decision, body.notes
    if body.decision == CompanyStatus.APPROVED:
        co.verified_at = datetime.now(UTC)
    owner = db.get(User, co.owner_id) if co.owner_id else None
    notify(db, owner, f"Company verification: {body.decision}",
           f"{co.name} was {body.decision}." + (f" Notes: {body.notes}" if body.notes else ""), "company", "/company")
    audit(db, p.user, f"company.{body.decision}", "company", co.id, notes=body.notes)
    db.commit()
    return company_out(db, co)


# ------------------------------------------------------------------ profile reviews
@router.get("/reviews/profiles")
def profile_queue(p: Principal = Depends(require_admin), db: Session = Depends(get_db)):
    rows = db.scalars(select(Profile).where(Profile.status.in_((ReviewStatus.SUBMITTED, ReviewStatus.IN_REVIEW)))
                      .order_by(Profile.updated_at))
    out = []
    for prof in rows:
        latest = db.scalar(select(ProfileVersion).where(ProfileVersion.profile_id == prof.id)
                           .order_by(ProfileVersion.version_number.desc()))
        owner = db.get(User, prof.user_id)
        out.append({"id": str(prof.id), "display_name": prof.display_name, "type": prof.type, "status": prof.status,
                    "owner": {"name": owner.name, "email": owner.email}, "company_issued": bool(prof.company_id),
                    "version_number": latest.version_number if latest else None,
                    "submitted_at": latest.created_at if latest else None,
                    "republish": bool(prof.published_version_id)})
    return out


@router.get("/profiles/{profile_id}")
def admin_profile(profile_id: uuid.UUID, p: Principal = Depends(require_admin), db: Session = Depends(get_db)):
    prof = db.get(Profile, profile_id)
    if not prof:
        raise HTTPException(404, "Profile not found")
    out = profile_detail(db, prof, "admin")
    latest = db.scalar(select(ProfileVersion).where(ProfileVersion.profile_id == prof.id)
                       .order_by(ProfileVersion.version_number.desc()))
    out["submitted_content"] = latest.content if latest else None
    out["published_content"] = db.get(ProfileVersion, prof.published_version_id).content \
        if prof.published_version_id else None
    return out


@router.post("/profiles/{profile_id}/start-review")
def start_profile_review(profile_id: uuid.UUID, p: Principal = Depends(require_admin), db: Session = Depends(get_db)):
    prof = db.get(Profile, profile_id)
    if not prof or prof.status != ReviewStatus.SUBMITTED:
        raise HTTPException(status.HTTP_409_CONFLICT, "Profile is not awaiting review")
    prof.status = ReviewStatus.IN_REVIEW
    db.commit()
    return {"status": prof.status}


@router.post("/profiles/{profile_id}/review")
def review_profile(profile_id: uuid.UUID, body: ReviewDecision, p: Principal = Depends(require_admin),
                   db: Session = Depends(get_db)):
    prof = db.get(Profile, profile_id)
    if not prof:
        raise HTTPException(404, "Profile not found")
    if body.decision != "suspended" and prof.status not in (ReviewStatus.SUBMITTED, ReviewStatus.IN_REVIEW):
        raise HTTPException(status.HTTP_409_CONFLICT, "Profile is not awaiting review")
    if body.decision in ("changes_requested", "rejected", "suspended") and not body.remarks:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Remarks are required")
    latest = db.scalar(select(ProfileVersion).where(ProfileVersion.profile_id == prof.id)
                       .order_by(ProfileVersion.version_number.desc()))
    if body.decision == "approved":
        prof.published_version_id, prof.published_at = latest.id, datetime.now(UTC)
    prof.status = body.decision  # changes_requested/rejected keep the previously approved version live
    db.add(ProfileReview(profile_id=prof.id, version_id=latest.id if latest else None, reviewer_id=p.id,
                         decision=body.decision, remarks=body.remarks))
    notify(db, db.get(User, prof.user_id), f"Profile {body.decision.replace('_', ' ')}",
           f"Your profile '{prof.display_name}' was {body.decision.replace('_', ' ')}."
           + (f"\n\nRemarks: {body.remarks}" if body.remarks else ""), "review", f"/dashboard/profiles/{prof.id}")
    audit(db, p.user, f"profile.{body.decision}", "profile", prof.id, version=latest.version_number if latest else None)
    db.commit()
    return profile_detail(db, prof, "admin")


# ------------------------------------------------------------------ design reviews
@router.get("/reviews/designs")
def design_queue(p: Principal = Depends(require_admin), db: Session = Depends(get_db)):
    rows = db.scalars(select(CardDesign).where(CardDesign.status.in_((ReviewStatus.SUBMITTED, ReviewStatus.IN_REVIEW)))
                      .order_by(CardDesign.submitted_at))
    out = []
    for d in rows:
        o = design_out(db, d)
        prof = db.get(Profile, d.profile_id)
        o["profile"] = {"display_name": prof.display_name, "type": prof.type}
        out.append(o)
    return out


@router.get("/designs/{design_id}")
def admin_design(design_id: uuid.UUID, p: Principal = Depends(require_admin), db: Session = Depends(get_db)):
    d = db.get(CardDesign, design_id)
    if not d:
        raise HTTPException(404, "Design not found")
    out = design_out(db, d)
    lay = d.approved_layout or cards.design_layout(db, d, use_published=True)
    out["layout"] = cards.with_signed_assets(db, lay)
    return out


@router.post("/designs/{design_id}/review")
def review_design(design_id: uuid.UUID, body: ReviewDecision, p: Principal = Depends(require_admin),
                  db: Session = Depends(get_db)):
    d = db.get(CardDesign, design_id)
    if not d:
        raise HTTPException(404, "Design not found")
    if d.status not in (ReviewStatus.SUBMITTED, ReviewStatus.IN_REVIEW):
        raise HTTPException(status.HTTP_409_CONFLICT, "Design is not awaiting review")
    if body.decision != "approved" and not body.remarks:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Remarks are required")
    if body.decision == "approved":
        layout = cards.design_layout(db, d, use_published=True)
        if any(w.startswith("No active QR") for w in layout["warnings"]):
            raise HTTPException(status.HTTP_409_CONFLICT, "The design's QR code is no longer active")
        if get_settings().is_production and (problem := qrsvc.url_problem(layout["qr_url"])):
            raise HTTPException(status.HTTP_409_CONFLICT, problem)
        d.approved_layout = layout  # frozen: orders copy this, never live profile data
        d.approved_at, d.approved_by_id = datetime.now(UTC), p.id
    d.status, d.review_remarks = body.decision, body.remarks
    prof = db.get(Profile, d.profile_id)
    notify(db, db.get(User, prof.user_id), f"Card design {body.decision.replace('_', ' ')}",
           f"Your card design '{d.name}' was {body.decision.replace('_', ' ')}."
           + (f"\n\nRemarks: {body.remarks}" if body.remarks else ""), "review", f"/dashboard/designs/{d.id}")
    audit(db, p.user, f"design.{body.decision}", "design", d.id)
    db.commit()
    return design_out(db, d)


# ------------------------------------------------------------------ templates
@router.get("/templates")
def all_templates(p: Principal = Depends(require_admin), db: Session = Depends(get_db)):
    return [{**template_out(t), "spec": t.current_version.spec if t.current_version else None}
            for t in db.scalars(select(CardTemplate).order_by(CardTemplate.sort_order))]


@router.post("/templates", status_code=201)
def create_template(body: TemplateIn, p: Principal = Depends(require_admin), db: Session = Depends(get_db)):
    errors = tpl.validate_spec(body.spec)
    if errors:
        raise HTTPException(422, "; ".join(errors))
    t = CardTemplate(code=body.code, name=body.name, description=body.description, type=body.type,
                     orientation=body.spec["orientation"], premium=body.premium, sort_order=body.sort_order,
                     created_by_id=p.id)
    db.add(t)
    try:
        db.flush()
    except IntegrityError as e:
        db.rollback()
        raise HTTPException(409, "Template code already exists") from e
    v = TemplateVersion(template_id=t.id, version=1, spec=body.spec, created_by_id=p.id)
    db.add(v)
    db.flush()
    t.current_version_id = v.id
    audit(db, p.user, "template.create", "template", t.id)
    db.commit()
    db.refresh(t)
    return template_out(t)


@router.patch("/templates/{template_id}")
def update_template(template_id: uuid.UUID, body: TemplateUpdate, p: Principal = Depends(require_admin),
                    db: Session = Depends(get_db)):
    t = db.get(CardTemplate, template_id)
    if not t:
        raise HTTPException(404, "Template not found")
    for k in ("name", "description", "active", "premium", "sort_order"):
        v = getattr(body, k)
        if v is not None:
            setattr(t, k, v)
    if body.spec is not None:
        errors = tpl.validate_spec(body.spec)
        if errors:
            raise HTTPException(422, "; ".join(errors))
        last = db.scalar(select(func.max(TemplateVersion.version)).where(TemplateVersion.template_id == t.id)) or 0
        v = TemplateVersion(template_id=t.id, version=last + 1, spec=body.spec, created_by_id=p.id)
        db.add(v)
        db.flush()
        t.current_version_id, t.orientation = v.id, body.spec["orientation"]  # existing designs keep their version
    audit(db, p.user, "template.update", "template", t.id)
    db.commit()
    db.refresh(t)
    return template_out(t)


# ------------------------------------------------------------------ products & settings
def product_out(x: Product) -> dict:
    return {"id": str(x.id), "sku": x.sku, "name": x.name, "finish": x.finish, "material": x.material,
            "price_paise": x.price_paise, "tiers": x.tiers, "active": x.active}


@router.get("/products", dependencies=[Depends(require_commerce)])
def all_products(p: Principal = Depends(require_admin), db: Session = Depends(get_db)):
    return [product_out(x) for x in db.scalars(select(Product).order_by(Product.price_paise))]


@router.post("/products", status_code=201, dependencies=[Depends(require_commerce)])
def create_product(body: ProductIn, p: Principal = Depends(require_admin), db: Session = Depends(get_db)):
    x = Product(**{**body.model_dump(), "tiers": _tiers(body.tiers)})
    db.add(x)
    try:
        audit(db, p.user, "product.create", "product", None, sku=body.sku)
        db.commit()
    except IntegrityError as e:
        db.rollback()
        raise HTTPException(409, "SKU already exists") from e
    return product_out(x)


@router.patch("/products/{product_id}", dependencies=[Depends(require_commerce)])
def update_product(product_id: uuid.UUID, body: ProductUpdate, p: Principal = Depends(require_admin),
                   db: Session = Depends(get_db)):
    x = db.get(Product, product_id)
    if not x:
        raise HTTPException(404, "Product not found")
    changes = body.model_dump(exclude_unset=True)
    if "tiers" in changes:
        changes["tiers"] = _tiers(changes["tiers"] or [])
    for k, v in changes.items():
        setattr(x, k, v)
    audit(db, p.user, "product.update", "product", x.id, fields=sorted(changes))
    db.commit()
    return product_out(x)


SETTINGS = {"commerce": DEFAULT_COMMERCE, "print_profile": DEFAULT_PRINT_PROFILE, "branding": DEFAULT_BRANDING,
            "company": DEFAULT_COMPANY}
SettingKey = Literal["commerce", "print_profile", "branding", "company"]


def _clean_company(db: Session, clean: dict, p: Principal) -> None:
    """Validate the company details with the same rules as profile fields; the logo must be an uploaded PNG."""
    from pydantic import TypeAdapter, ValidationError

    from app.models import MediaAsset
    from app.schemas import Phone, Url
    for k, kind in (("website", Url), ("maps_url", Url), ("phone", Phone), ("whatsapp", Phone)):
        if clean.get(k):
            try:
                clean[k] = TypeAdapter(kind).validate_python(clean[k]) or ""
            except ValidationError as e:
                raise HTTPException(422, f"Invalid {k.replace('_', ' ')}") from e
    if clean.get("email") and "@" not in clean["email"]:
        raise HTTPException(422, "Invalid email")
    for k, n in (("name", 200), ("about", 3000), ("address", 1000), ("email", 254)):
        if len(clean.get(k) or "") > n:
            raise HTTPException(422, f"{k} is too long (max {n})")
    if clean.get("logo_asset_id"):
        try:
            a = db.get(MediaAsset, uuid.UUID(clean["logo_asset_id"]))
        except ValueError:
            a = None
        if not a or a.kind != "logo" or a.mime != "image/png":
            raise HTTPException(422, "The company logo must be an uploaded PNG")


@router.get("/settings/{key}")
def read_setting(key: SettingKey, p: Principal = Depends(require_admin),
                 db: Session = Depends(get_db)):
    return get_setting(db, key, SETTINGS[key])


@router.put("/settings/{key}")
def write_setting(key: SettingKey, body: dict, p: Principal = Depends(require_admin),
                  db: Session = Depends(get_db)):
    default = SETTINGS[key]
    clean = {}
    for k, v in body.items():
        if k not in default:
            raise HTTPException(422, f"Unknown setting {k}")
        if type(default[k]) is bool and not isinstance(v, bool) or \
                type(default[k]) is int and not isinstance(v, int) or type(default[k]) is float and \
                not isinstance(v, (int, float)) or type(default[k]) is str and not isinstance(v, str):
            raise HTTPException(422, f"Invalid value for {k}")
        clean[k] = v
    if key == "company":
        _clean_company(db, clean, p)
    if key == "print_profile":
        if not 0 <= float(clean.get("bleed_mm", 3)) <= 5 or not 1 <= float(clean.get("safe_mm", 3)) <= 6:
            raise HTTPException(422, "bleed_mm must be 0-5 and safe_mm 1-6")
        if clean.get("color_mode", "rgb") not in ("rgb", "cmyk"):
            raise HTTPException(422, "color_mode must be rgb or cmyk")
    merged = put_setting(db, key, default, clean)
    audit(db, p.user, "settings.update", "setting", key, fields=sorted(clean))
    db.commit()
    return merged


# ------------------------------------------------------------------ orders
@router.get("/orders", dependencies=[Depends(require_commerce)])
def all_orders(status_: str | None = Query(None, alias="status"), q: str | None = Query(None, max_length=60),
               limit: int = Query(50, le=200), offset: int = 0, p: Principal = Depends(require_admin),
               db: Session = Depends(get_db)):
    stmt = select(Order)
    if status_:
        stmt = stmt.where(Order.status == status_)
    if q:
        stmt = stmt.join(User, User.id == Order.user_id).where(or_(Order.order_number.ilike(f"%{q}%"),
                                                                   User.email.ilike(f"%{q}%")))
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.scalars(stmt.order_by(Order.created_at.desc()).limit(limit).offset(offset)).unique()
    return Page(items=[order_out(db, o) for o in rows], total=total, limit=limit, offset=offset)


def _order(db: Session, order_id) -> Order:
    o = db.get(Order, order_id)
    if not o:
        raise HTTPException(404, "Order not found")
    return o


@router.get("/orders/{order_id}", dependencies=[Depends(require_commerce)])
def admin_order(order_id: uuid.UUID, p: Principal = Depends(require_admin), db: Session = Depends(get_db)):
    o = _order(db, order_id)
    out = order_out(db, o, full=True)
    out["admin_notes"] = o.admin_notes
    out["actions"] = osvc.admin_actions(o)
    out["print_jobs"] = [{"id": str(j.id), "order_item_id": str(j.order_item_id), "status": j.status,
                          "qc_status": j.qc_status, "operator_id": str(j.operator_id) if j.operator_id else None,
                          "quantity": j.quantity, "rejected_quantity": j.rejected_quantity, "notes": j.notes,
                          "reprint_of_id": str(j.reprint_of_id) if j.reprint_of_id else None}
                         for j in osvc.latest_jobs(db, o)]
    return out


@router.post("/orders/{order_id}/queue", dependencies=[Depends(require_commerce)])
def queue(order_id: uuid.UUID, body: QueueIn, p: Principal = Depends(require_admin), db: Session = Depends(get_db)):
    o = _order(db, order_id)
    if body.operator_id:
        op = db.get(User, body.operator_id)
        if not op or RoleName.OPERATOR not in op.roles:
            raise HTTPException(422, "Not a printing operator")
    osvc.queue_order(db, o, body.operator_id, p.user)
    db.commit()
    return admin_order(order_id, p, db)


@router.get("/order-statuses", dependencies=[Depends(require_commerce)])
def order_statuses(p: Principal = Depends(require_admin)):
    """All order states in workflow order, for filters (the backend owns the state machine)."""
    return [{"value": st.value, "label": st.value.replace("_", " ").capitalize()} for st in OrderStatus]


@router.post("/orders/{order_id}/transition", dependencies=[Depends(require_commerce)])
def admin_transition(order_id: uuid.UUID, body: TransitionIn, p: Principal = Depends(require_admin),
                     db: Session = Depends(get_db)):
    """Direct changes limited to cancel and deliver; other states have dedicated actions with side effects."""
    o = _order(db, order_id)
    if body.status not in osvc.ADMIN_DIRECT:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            f"'{body.status}' cannot be set directly; use the matching order action")
    if body.status == OrderStatus.CANCELLED:
        if not body.remarks or len(body.remarks.strip()) < 3:
            raise HTTPException(422, "A cancellation reason is required")
        osvc.cancel(db, o, p.user, body.remarks, by_admin=True)
    else:
        osvc.mark_delivered(db, o, p.user, body.remarks)
    db.commit()
    return admin_order(order_id, p, db)


class CreditIn(BaseModel):
    reason: str = Field(min_length=5, max_length=500)


@router.post("/orders/{order_id}/authorize-credit", dependencies=[Depends(require_commerce)])
def authorize_credit(order_id: uuid.UUID, body: CreditIn, p: Principal = Depends(require_admin),
                     db: Session = Depends(get_db)):
    o = _order(db, order_id)
    osvc.authorize_corporate_credit(db, o, p.user, body.reason)
    db.commit()
    return admin_order(order_id, p, db)


class ReprintIn(BaseModel):
    reason: str = Field(min_length=3, max_length=500)
    quantity: int | None = Field(None, ge=1, le=10000)


@router.post("/orders/{order_id}/reprint", dependencies=[Depends(require_commerce)])
def admin_reprint(order_id: uuid.UUID, body: ReprintIn, p: Principal = Depends(require_admin),
                  db: Session = Depends(get_db)):
    o = _order(db, order_id)
    osvc.admin_reprint(db, o, p.user, body.quantity, body.reason)
    db.commit()
    return admin_order(order_id, p, db)


@router.post("/orders/{order_id}/refund", dependencies=[Depends(require_commerce)])
def refund(order_id: uuid.UUID, body: RefundIn, p: Principal = Depends(require_admin), db: Session = Depends(get_db)):
    o = _order(db, order_id)
    osvc.refund(db, o, body.amount_paise, body.reason, p.user)
    db.commit()
    return admin_order(order_id, p, db)


@router.post("/orders/{order_id}/shipment", dependencies=[Depends(require_commerce)])
def ship(order_id: uuid.UUID, body: ShipmentIn, p: Principal = Depends(require_admin), db: Session = Depends(get_db)):
    from app.api.routes.printing import dispatch_order
    dispatch_order(db, _order(db, order_id), body, p.user, operator=False)
    db.commit()
    return admin_order(order_id, p, db)


@router.get("/operators", dependencies=[Depends(require_commerce)])
def operators(p: Principal = Depends(require_admin), db: Session = Depends(get_db)):
    return [{"id": str(u.id), "name": u.name, "email": u.email} for u in db.scalars(select(User))
            if RoleName.OPERATOR in u.roles and u.is_active]


# ------------------------------------------------------------------ audit
@router.get("/audit-logs")
def audit_logs(action: str | None = None, entity_type: str | None = None, limit: int = Query(100, le=500),
               offset: int = 0, p: Principal = Depends(require_admin), db: Session = Depends(get_db)):
    stmt = select(AuditLog)
    if action:
        stmt = stmt.where(AuditLog.action.like(f"{action}%"))
    if entity_type:
        stmt = stmt.where(AuditLog.entity_type == entity_type)
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.scalars(stmt.order_by(AuditLog.created_at.desc()).limit(limit).offset(offset))
    names = {}
    items = []
    for a in rows:
        if a.actor_id and a.actor_id not in names:
            u = db.get(User, a.actor_id)
            names[a.actor_id] = u.email if u else None
        items.append({"id": str(a.id), "actor": names.get(a.actor_id), "action": a.action,
                      "entity_type": a.entity_type, "entity_id": a.entity_id, "meta": a.meta,
                      "created_at": a.created_at})
    return Page(items=items, total=total, limit=limit, offset=offset)


@router.get("/payments", dependencies=[Depends(require_commerce)])
def payments(p: Principal = Depends(require_admin), db: Session = Depends(get_db), limit: int = Query(100, le=500)):
    rows = db.scalars(select(Payment).order_by(Payment.created_at.desc()).limit(limit))
    return [{"id": str(x.id), "order_id": str(x.order_id), "gateway": x.gateway, "is_simulated": x.is_simulated,
             "gateway_order_id": x.gateway_order_id, "gateway_payment_id": x.gateway_payment_id,
             "amount_paise": x.amount_paise, "refunded_paise": x.refunded_paise, "status": x.status,
             "paid_at": x.paid_at, "created_at": x.created_at} for x in rows]



@router.get("/refunds", dependencies=[Depends(require_commerce)])
def refunds(p: Principal = Depends(require_admin), db: Session = Depends(get_db), limit: int = Query(100, le=500)):
    rows = db.execute(select(Refund, Payment, Order).join(Payment, Refund.payment_id == Payment.id)
                      .join(Order, Payment.order_id == Order.id).order_by(Refund.created_at.desc()).limit(limit)).all()
    return [{"id": str(r.id), "order_id": str(o.id), "order_number": o.order_number, "amount_paise": r.amount_paise,
             "status": r.status, "reason": r.reason, "gateway_refund_id": r.gateway_refund_id,
             "is_simulated": pay.is_simulated, "created_at": r.created_at} for r, pay, o in rows]


@router.get("/shipments", dependencies=[Depends(require_commerce)])
def shipments(status_: Literal["dispatched", "delivered"] | None = Query(None, alias="status"),
              p: Principal = Depends(require_admin), db: Session = Depends(get_db), limit: int = Query(100, le=500)):
    stmt = select(Shipment, Order).join(Order, Shipment.order_id == Order.id)
    if status_:
        stmt = stmt.where(Shipment.status == status_)
    rows = db.execute(stmt.order_by(Shipment.dispatched_at.desc()).limit(limit)).all()
    return [{"order_id": str(o.id), "order_number": o.order_number, "courier": sh.courier,
             "tracking_number": sh.tracking_number, "tracking_url": sh.tracking_url, "status": sh.status,
             "dispatched_at": sh.dispatched_at, "estimated_delivery": sh.estimated_delivery,
             "delivered_at": sh.delivered_at, "order_status": o.status} for sh, o in rows]


def csv_safe(value) -> str:
    """Neutralise spreadsheet formula injection: user-controlled cells starting with = + - @ (or tab/CR) are prefixed
    with an apostrophe so Excel/Sheets treat them as text (OWASP CSV injection)."""
    text = "" if value is None else str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


class _SafeCsv:
    def __init__(self, writer):
        self._w = writer

    def writerow(self, row) -> None:
        self._w.writerow([csv_safe(v) for v in row])


REPORTS = ("orders", "payments", "refunds", "users", "companies", "profiles")


@router.get("/reports/{kind}.csv")
def report_csv(kind: Literal["orders", "payments", "refunds", "users", "companies", "profiles"],
               date_from: date | None = Query(None, alias="from"), date_to: date | None = Query(None, alias="to"),
               p: Principal = Depends(require_admin), db: Session = Depends(get_db)):
    """CSV exports for finance and operations. Simulated payments are flagged in their own column."""
    if kind in ("orders", "payments", "refunds", "companies"):
        require_commerce()
    import csv
    import io

    from fastapi.responses import Response

    def rng(col):
        conds = []
        if date_from:
            conds.append(col >= datetime.combine(date_from, datetime.min.time(), UTC))
        if date_to:
            conds.append(col < datetime.combine(date_to + timedelta(days=1), datetime.min.time(), UTC))
        return conds

    buf = io.StringIO()
    w = _SafeCsv(csv.writer(buf))
    if kind == "orders":
        w.writerow(["order_number", "created_at", "status", "payment_status", "customer_email", "company_id", "cards",
                    "subtotal_inr", "discount_inr", "shipping_inr", "gst_inr", "total_inr", "simulated_payment"])
        for o in db.scalars(select(Order).where(*rng(Order.created_at)).order_by(Order.created_at)).unique():
            w.writerow([o.order_number, o.created_at.isoformat(), o.status, o.payment_status, o.user.email,
                        o.company_id or "", sum(i.quantity for i in o.items), *(f"{v / 100:.2f}" for v in (
                            o.subtotal_paise, o.discount_paise, o.shipping_paise, o.tax_paise, o.total_paise)),
                        any(x.is_simulated for x in o.payments)])
    elif kind == "payments":
        w.writerow(["order_id", "gateway", "gateway_order_id", "gateway_payment_id", "status", "amount_inr",
                    "refunded_inr", "method", "paid_at", "simulated"])
        for x in db.scalars(select(Payment).where(*rng(Payment.created_at)).order_by(Payment.created_at)):
            w.writerow([x.order_id, x.gateway, x.gateway_order_id, x.gateway_payment_id or "", x.status,
                        f"{x.amount_paise / 100:.2f}", f"{x.refunded_paise / 100:.2f}", x.method or "",
                        x.paid_at.isoformat() if x.paid_at else "", x.is_simulated])
    elif kind == "refunds":
        w.writerow(["created_at", "payment_id", "gateway_refund_id", "amount_inr", "status", "reason"])
        for r in db.scalars(select(Refund).where(*rng(Refund.created_at)).order_by(Refund.created_at)):
            w.writerow([r.created_at.isoformat(), r.payment_id, r.gateway_refund_id or "", f"{r.amount_paise / 100:.2f}",
                        r.status, r.reason or ""])
    elif kind == "users":
        w.writerow(["created_at", "name", "email", "roles", "status", "email_verified", "mfa_enabled", "last_login_at"])
        for u in db.scalars(select(User).where(*rng(User.created_at)).order_by(User.created_at)).unique():
            w.writerow([u.created_at.isoformat(), u.name, u.email, " ".join(u.roles), u.status,
                        bool(u.email_verified_at), u.mfa_enabled, u.last_login_at.isoformat() if u.last_login_at else ""])
    elif kind == "companies":
        w.writerow(["created_at", "name", "slug", "status", "industry", "city", "employee_count", "members"])
        for c in db.scalars(select(Company).where(*rng(Company.created_at)).order_by(Company.created_at)):
            members = db.scalar(select(func.count()).select_from(CompanyMember).where(
                CompanyMember.company_id == c.id, CompanyMember.status == "active"))
            w.writerow([c.created_at.isoformat(), c.name, c.slug, c.status, c.industry or "", c.city or "",
                        c.employee_count or "", members])
    else:
        w.writerow(["created_at", "slug", "type", "status", "visibility", "company_id", "published", "views_total",
                    "qr_scans_total"])
        for pr in db.scalars(select(Profile).where(*rng(Profile.created_at)).order_by(Profile.created_at)):
            views = db.scalar(select(func.count()).select_from(ProfileEvent).where(
                ProfileEvent.profile_id == pr.id, ProfileEvent.event_type == "view"))
            scans = db.scalar(select(func.count()).select_from(QRScanLog).join(QRCode).where(QRCode.profile_id == pr.id))
            w.writerow([pr.created_at.isoformat(), pr.slug, pr.type, pr.status, pr.visibility, pr.company_id or "",
                        bool(pr.published_version_id), views, scans])
    audit(db, p.user, "report.export", "report", None, kind=kind)
    db.commit()
    stamp = datetime.now(UTC).strftime("%Y%m%d")
    return Response(buf.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="sofzenix-{kind}-{stamp}.csv"'})
