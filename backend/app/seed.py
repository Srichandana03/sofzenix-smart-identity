"""Seed: roles, Sofzenix admin, the 10 built-in templates, products. `--demo` adds sample accounts and content.

Usage: python -m app.seed [--demo]
"""
import sys
from datetime import UTC, datetime

from sqlalchemy import select

from app.core.config import get_settings
from app.core.security import hash_password
from app.db.session import SessionLocal
from app.main import sync_templates
from app.models import (
    Achievement,
    BusinessService,
    CardDesign,
    CardTemplate,
    Certification,
    Company,
    CompanyMember,
    CompanyStatus,
    Education,
    Language,
    MemberRole,
    Product,
    Profile,
    ProfilePrivacy,
    ProfileVersion,
    Project,
    QRCode,
    ResumeDetails,
    ReviewStatus,
    Role,
    RoleName,
    Skill,
    SocialLink,
    User,
    VisitingCardDetails,
    WorkExperience,
)
from app.services import qr as qrsvc
from app.services import sessions
from app.services.profile_content import build_content

DEMO_PASSWORD = "Demo!2345678"
# Development-only TOTP secret for the demo admin/operator, so MFA stays ON in local review and e2e tests.
# Current code: `python -m app.devtools totp`. Demo seeding is refused when APP_ENV=production.
DEMO_TOTP_SECRET = "JBSWY3DPEHPK3PXPSOFZENIXDEMO2345"
PRODUCTS = [
    {"sku": "PVC-CR80-MATTE", "name": "PVC card - matte", "finish": "matte", "price_paise": 14900,
     "tiers": [{"min_qty": 25, "unit_price_paise": 12900}, {"min_qty": 100, "unit_price_paise": 9900}]},
    {"sku": "PVC-CR80-GLOSSY", "name": "PVC card - glossy", "finish": "glossy", "price_paise": 16900,
     "tiers": [{"min_qty": 25, "unit_price_paise": 14900}, {"min_qty": 100, "unit_price_paise": 11900}]},
]


def _user(db, email, name, roles, password=DEMO_PASSWORD, **kw) -> User:
    u = db.scalar(select(User).where(User.email == email))
    if u:
        return u
    u = User(email=email, name=name, password_hash=hash_password(password), email_verified_at=datetime.now(UTC), **kw)
    db.add(u)
    db.flush()
    for r in roles:
        sessions.ensure_role(db, u, r)
    return u


def _publish(db, prof: Profile) -> None:
    db.flush()
    db.refresh(prof)
    v = ProfileVersion(profile_id=prof.id, version_number=1, content=build_content(db, prof))
    db.add(v)
    db.flush()
    prof.published_version_id, prof.published_at, prof.status = v.id, datetime.now(UTC), ReviewStatus.APPROVED
    tok = qrsvc.new_token()
    db.add(QRCode(profile_id=prof.id, token=tok, url=qrsvc.resolver_url(tok), label="Default"))


def _profile(db, user, slug, type_, *, publish=True, **fields) -> tuple[Profile, bool]:
    existing = db.scalar(select(Profile).where(Profile.slug == slug))
    if existing:
        return existing, False
    prof = Profile(user_id=user.id, type=type_, slug=slug, **fields)
    db.add(prof)
    db.flush()
    return prof, True


def _approved_design(db, prof: Profile, template_code: str, name: str, approver: User | None,
                     settings: dict | None = None) -> CardDesign | None:
    """An approved card design for a published demo profile (layout frozen from the published content)."""
    from app.services import cards
    existing = db.scalar(select(CardDesign).where(CardDesign.profile_id == prof.id, CardDesign.name == name))
    if existing:
        return existing
    t = db.scalar(select(CardTemplate).where(CardTemplate.code == template_code))
    if not t or not t.current_version_id:
        return None
    db.flush()
    db.refresh(prof)
    qr = cards.default_qr(db, prof)
    now = datetime.now(UTC)
    d = CardDesign(profile_id=prof.id, template_version_id=t.current_version_id, qr_code_id=qr.id if qr else None,
                   name=name, settings=settings or {}, status=ReviewStatus.APPROVED, submitted_at=now,
                   approved_at=now, approved_by_id=approver.id if approver else None)
    db.add(d)
    db.flush()
    db.refresh(d)
    d.approved_layout = cards.design_layout(db, d, use_published=True)
    return d


def _sections(db, prof, model, rows):
    for i, row in enumerate(rows):
        db.add(model(profile_id=prof.id, display_order=i, **row))


def _demo(db) -> None:
    s = get_settings()
    admin = db.scalar(select(User).where(User.email == s.seed_admin_email))
    operator = _user(db, "operator@sofzenix.local", "Print Operator", [RoleName.OPERATOR])
    for staff in (admin, operator):
        if staff and not staff.mfa_enabled:
            staff.mfa_secret, staff.mfa_enabled = DEMO_TOTP_SECRET, True

    # --- individual with a resume
    ind = _user(db, "asha@example.com", "Asha Verma", [RoleName.INDIVIDUAL], phone="+91 98765 43210")
    p, new = _profile(db, ind, "asha-verma-demo01", "resume", display_name="Asha Verma", title="Full-Stack Developer",
                      email="asha@example.com", phone="+91 98765 43210", location="Pune, India",
                      about="I build reliable web products end to end, from database design to polished interfaces.")
    if new:
        db.add(ResumeDetails(profile_id=p.id, experience_years=4, availability="open_to_work",
                             portfolio_url="https://asha.dev", current_company="Nimbus Labs",
                             objective="Lead engineering on a product team building tools people rely on daily.",
                             summary="Full-stack developer with 4 years shipping TypeScript and Python products. "
                                     "Comfortable owning features from schema to UI, with a focus on accessibility "
                                     "and performance."))
        _sections(db, p, Skill, [{"name": n, "category": c, "proficiency": lvl} for n, c, lvl in [
            ("TypeScript", "Languages", "expert"), ("Python", "Languages", "advanced"), ("React", "Frontend", "expert"),
            ("Next.js", "Frontend", "advanced"), ("FastAPI", "Backend", "advanced"),
            ("PostgreSQL", "Data", "advanced"), ("Docker", "DevOps", "intermediate")]])
        _sections(db, p, WorkExperience, [
            {"company": "Nimbus Labs", "role": "Software Engineer", "start_date": "2022-01", "is_current": True,
             "responsibilities": "Own the billing and onboarding flows; cut checkout drop-off by 18%."},
            {"company": "Brightpath", "role": "Junior Developer", "start_date": "2021-02", "end_date": "2021-12",
             "responsibilities": "Built internal dashboards in React and maintained REST APIs."}])
        _sections(db, p, Education, [{"institution": "College of Engineering Pune", "degree": "B.Tech",
                                      "specialization": "Computer Science", "start_date": "2017",
                                      "end_date": "2021", "grade": "8.7 CGPA"}])
        _sections(db, p, Project, [{"title": "OpenShelf", "description": "Open-source library catalogue for schools.",
                                    "technologies": ["Next.js", "PostgreSQL"], "link": "https://github.com/example/openshelf"}])
        _sections(db, p, Certification, [{"name": "AWS Certified Developer – Associate", "issuer": "Amazon Web Services",
                                          "issue_date": "2023-06", "credential_id": "DEMO-1234"}])
        _sections(db, p, Achievement, [{"title": "Smart India Hackathon finalist", "date": "2020"}])
        _sections(db, p, Language, [{"name": "English", "proficiency": "fluent"},
                                    {"name": "Hindi", "proficiency": "native"},
                                    {"name": "Marathi", "proficiency": "native"}])
        _sections(db, p, SocialLink, [{"platform": "linkedin", "url": "https://www.linkedin.com/in/example-asha"},
                                      {"platform": "github", "url": "https://github.com/example-asha"}])
        _publish(db, p)

    # --- individual with a visiting card (services, products, hours)
    vik = _user(db, "vikram@example.com", "Vikram Rao", [RoleName.INDIVIDUAL], phone="+91 99887 76655")
    p, new = _profile(db, vik, "vikram-rao-demo03", "visiting", display_name="Vikram Rao",
                      title="Founder & Principal Architect",
                      email="vikram@example.com", phone="+91 99887 76655", location="Hyderabad, India",
                      about="Architecture studio designing calm, sustainable homes and workplaces.")
    if new:
        db.add(VisitingCardDetails(profile_id=p.id, business_name="Rao Design Studio", industry="Architecture",
                                   business_description="Residential and workplace architecture, interiors and "
                                                        "sustainable retrofits.",
                                   whatsapp="+91 99887 76655", website="https://example.com/rao-studio",
                                   address="Road No. 12, Banjara Hills, Hyderabad 500034",
                                   maps_url="https://maps.google.com/?q=Banjara+Hills+Hyderabad",
                                   hours=[{"day": "Mon–Fri", "time": "10:00–19:00"}, {"day": "Sat", "time": "10:00–14:00"}]))
        _sections(db, p, BusinessService, [
            {"kind": "service", "name": "Residential architecture", "description": "Concept to completion."},
            {"kind": "service", "name": "Workplace interiors", "description": "Offices that people enjoy."},
            {"kind": "product", "name": "Design consultation", "description": "Two-hour site and brief review."}])
        _sections(db, p, SocialLink, [{"platform": "instagram", "url": "https://instagram.com/example.studio"},
                                      {"platform": "linkedin", "url": "https://www.linkedin.com/company/example-studio"}])
        _publish(db, p)

    # --- private resume: visible only to approved viewers; phone hidden from everyone
    kar = _user(db, "karan@example.com", "Karan Mehta", [RoleName.INDIVIDUAL])
    p, new = _profile(db, kar, "karan-mehta-demo04", "resume", display_name="Karan Mehta", title="Data Scientist",
                      email="karan@example.com", phone="+91 90000 11111", location="Chennai, India",
                      visibility="private", about="Applied ML for healthcare operations.")
    if new:
        db.add(ResumeDetails(profile_id=p.id, experience_years=6, current_company="MedAnalytics"))
        db.add(ProfilePrivacy(profile_id=p.id, field="phone", rule="hidden"))
        _sections(db, p, Skill, [{"name": "Python"}, {"name": "PyTorch"}, {"name": "SQL"}])
        _publish(db, p)

    # --- verified company with an admin and an employee
    owner = _user(db, "hr@acme.example", "Ravi Kumar", [RoleName.COMPANY_ADMIN])
    co = db.scalar(select(Company).where(Company.slug == "acme-technologies"))
    if not co:
        co = Company(owner_id=owner.id, name="Acme Technologies", slug="acme-technologies",
                     email="hello@acme.example", website="https://acme.example", industry="Software",
                     status=CompanyStatus.APPROVED, verified_at=datetime.now(UTC), brand_primary="#0f766e",
                     brand_accent="#f59e0b", city="Bengaluru", state="Karnataka", employee_count="51-200")
        db.add(co)
        db.flush()
        db.add(CompanyMember(company_id=co.id, user_id=owner.id, role=MemberRole.ADMIN, designation="HR Manager"))
    emp = _user(db, "neha@acme.example", "Neha Singh", [RoleName.EMPLOYEE])
    if not db.scalar(select(CompanyMember).where(CompanyMember.user_id == emp.id)):
        db.add(CompanyMember(company_id=co.id, user_id=emp.id, designation="Senior Engineer", employee_code="ACME-042"))
    p, new = _profile(db, emp, "neha-singh-demo02", "visiting", company_id=co.id, display_name="Neha Singh",
                      title="Senior Engineer", email="neha@acme.example", phone="+91 91234 56789", location="Bengaluru")
    if new:
        db.add(VisitingCardDetails(profile_id=p.id, business_name=co.name, website=co.website, industry=co.industry))
        _publish(db, p)

    # --- client reference demo: Sofzenix Signature black & gold card. Only the details the client supplied (name,
    # designation, company) are filled in; contact details stay blank for the owner to add (never invented).
    sat = _user(db, "mahesh.demo@sofzenix.local", "Gorantla Mahesh", [RoleName.INDIVIDUAL])
    p, new = _profile(db, sat, "gorantla-mahesh", "visiting", display_name="Gorantla Mahesh", title="Director & CEO",
                      theme="signature")
    if new:
        db.add(VisitingCardDetails(profile_id=p.id, business_name="Sofzenix IT Solutions LLP"))
        _publish(db, p)
    # client-required physical card (locked layout); the Signature designs are kept as editable variants
    _approved_design(db, p, "original", "Original black & gold PVC card", admin)
    _approved_design(db, p, "signature", "Signature black & gold", admin, settings={"qr_style": "gold_panel"})
    _approved_design(db, p, "signature", "Signature reference style", admin, settings={"qr_style": "gold_on_black"})

    # --- fictional employee resume on the matching Signature resume card
    roh = _user(db, "rohan.iyer@example.com", "Rohan Iyer", [RoleName.INDIVIDUAL])
    p, new = _profile(db, roh, "rohan-iyer-demo06", "resume", display_name="Rohan Iyer",
                      title="Senior Software Engineer", email="rohan.iyer@example.com", location="Hyderabad, India",
                      theme="signature",
                      about="Fictional demo profile. Backend engineer who designs dependable APIs and data pipelines.")
    if new:
        db.add(ResumeDetails(profile_id=p.id, experience_years=6, current_company="Acme Technologies",
                             availability="employed", portfolio_url="https://example.com/rohan-iyer",
                             summary="Six years building Python and Go services for payments and logistics. Leads "
                                     "API design reviews and mentors junior engineers."))
        _sections(db, p, Skill, [{"name": n, "category": c, "proficiency": lvl} for n, c, lvl in [
            ("Python", "Languages", "expert"), ("Go", "Languages", "advanced"), ("PostgreSQL", "Data", "advanced"),
            ("Kafka", "Data", "intermediate"), ("Kubernetes", "Platform", "intermediate")]])
        _sections(db, p, WorkExperience, [
            {"company": "Acme Technologies", "role": "Senior Software Engineer", "start_date": "2022-04",
             "is_current": True, "responsibilities": "Leads the order-routing service; reduced p95 latency by 40%."},
            {"company": "Northwind Logistics", "role": "Software Engineer", "start_date": "2019-07",
             "end_date": "2022-03", "responsibilities": "Built shipment tracking APIs and event pipelines."}])
        _sections(db, p, Education, [{"institution": "Example Institute of Technology", "degree": "B.E.",
                                      "specialization": "Information Technology", "start_date": "2015",
                                      "end_date": "2019"}])
        _sections(db, p, Project, [{"title": "RouteKit", "description": "Open-source route optimisation toolkit.",
                                    "technologies": ["Go", "PostGIS"], "link": "https://github.com/example/routekit"}])
        _sections(db, p, Certification, [{"name": "Certified Kubernetes Application Developer",
                                          "issuer": "CNCF", "issue_date": "2024-02", "credential_id": "DEMO-CKAD"}])
        _sections(db, p, Achievement, [{"title": "Engineering excellence award", "date": "2024"}])
        _sections(db, p, SocialLink, [{"platform": "linkedin", "url": "https://www.linkedin.com/in/example-rohan"},
                                      {"platform": "github", "url": "https://github.com/example-rohan"}])
        _publish(db, p)
    _approved_design(db, p, "original_resume", "Original black & gold resume card", admin)
    _approved_design(db, p, "signature_resume", "Signature resume card", admin, settings={"qr_style": "gold_panel"})

    # --- company awaiting Sofzenix verification
    gl_owner = _user(db, "owner@globex.example", "Sana Iyer", [RoleName.COMPANY_ADMIN])
    if not db.scalar(select(Company).where(Company.slug == "globex-retail")):
        gx = Company(owner_id=gl_owner.id, name="Globex Retail", slug="globex-retail", email="contact@globex.example",
                     industry="Retail", city="Mumbai", state="Maharashtra", employee_count="11-50")
        db.add(gx)
        db.flush()
        db.add(CompanyMember(company_id=gx.id, user_id=gl_owner.id, role=MemberRole.ADMIN, designation="Director"))

    # --- profile submitted and waiting in the admin review queue
    mee = _user(db, "meera@example.com", "Meera Nair", [RoleName.INDIVIDUAL])
    p, new = _profile(db, mee, "meera-nair-demo05", "visiting", display_name="Meera Nair", title="Chartered Accountant",
                      email="meera@example.com", phone="+91 93333 22222", location="Kochi, India")
    if new:
        db.add(VisitingCardDetails(profile_id=p.id, business_name="Nair & Associates", industry="Accounting"))
        db.flush()
        db.refresh(p)
        db.add(ProfileVersion(profile_id=p.id, version_number=1, content=build_content(db, p), created_by_id=mee.id))
        p.status = ReviewStatus.SUBMITTED


def _seed_admin_wanted(db, s) -> bool:
    """SEED_ADMIN_* creates the first administrator only. Left empty (the recommended production setup uses
    `python -m app.admin_cli create-admin`), or once an active administrator exists on a single-administrator site,
    nothing is created, so re-running the migrate step can never add a second administrator."""
    if not s.seed_admin_email.strip() or not s.seed_admin_password:
        return False
    if s.commerce_enabled:
        return True
    from app.models import UserRole
    q = select(User).join(UserRole, UserRole.user_id == User.id).join(Role, Role.id == UserRole.role_id).where(
        Role.name == RoleName.ADMIN.value)
    return not any(u.is_active for u in db.scalars(q))


def seed(demo: bool = False) -> None:
    s = get_settings()
    if demo and s.is_deployed:
        raise SystemExit(f"Refusing to create demo accounts with APP_ENV={s.app_env}")
    with SessionLocal() as db:
        for r in RoleName:
            if not db.scalar(select(Role).where(Role.name == r)):
                db.add(Role(name=r))
        db.flush()
        sync_templates(db)
        for pr in PRODUCTS if (s.commerce_enabled or demo) else ():  # card price list: commercial scope only
            if not db.scalar(select(Product).where(Product.sku == pr["sku"])):
                db.add(Product(**pr))
        if _seed_admin_wanted(db, s):
            _user(db, s.seed_admin_email.strip().lower(), "Sofzenix Admin", [RoleName.ADMIN],
                  password=s.seed_admin_password)
        if demo:
            _demo(db)
        db.commit()
    print("Seed complete." + (f" Demo password: {DEMO_PASSWORD}" if demo else ""))


if __name__ == "__main__":
    seed(demo="--demo" in sys.argv)
