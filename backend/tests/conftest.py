import io
import os
import tempfile
from datetime import UTC, datetime

# SQLite in-memory by default. Set TEST_DATABASE_URL=mysql+pymysql://... (or postgresql+psycopg://...) to run the
# same suite on a disposable MySQL/PostgreSQL database. Every test starts from empty tables (MySQL: tables are created
# once, then emptied before each test; others: dropped and recreated). Never point it at real data.
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", "sqlite://")
os.environ["APP_ENV"] = "test"
os.environ["PAYMENT_PROVIDER"] = "mock"
os.environ["STORAGE_DIR"] = tempfile.mkdtemp(prefix="sfx-test-")
os.environ["PUBLIC_WEB_URL"] = "https://id.sofzenix.test"
# The retained commercial features (orders, payments, company portal, public sign-up) are off by default in the
# revised client scope but their code is kept, so the suite tests them switched on. tests/test_revised_scope.py
# switches them off and checks the revised, staff-managed application.
os.environ["COMMERCE_ENABLED"] = "true"
os.environ["PUBLIC_SIGNUP_ENABLED"] = "true"
os.environ["CARD_UPLOAD_ENABLED"] = "true"  # retired feature; its tests keep covering the code behind the flag

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from PIL import Image  # noqa: E402

from app.core.security import hash_password, rate_limiter  # noqa: E402
from app.db.session import SessionLocal, engine  # noqa: E402
from app.main import app, sync_templates  # noqa: E402
from app.models import (  # noqa: E402
    Base,
    Company,
    CompanyMember,
    CompanyStatus,
    MemberRole,
    Product,
    RoleName,
    User,
)
from app.seed import PRODUCTS  # noqa: E402
from app.services import sessions  # noqa: E402
from app.services.payments import reset_gateway  # noqa: E402

PASSWORD = "Passw0rd!x2026"
API = "/api/v1"


def _db_banner() -> str:
    from sqlalchemy import text
    with engine.connect() as c:
        if engine.dialect.name == "sqlite":
            version = "SQLite " + c.execute(text("SELECT sqlite_version()")).scalar()
        else:
            version = c.execute(text("SELECT version()")).scalar()
    return f"database: {engine.dialect.name} ({engine.url.render_as_string(hide_password=True)}) - {version}"


def pytest_report_header(config):
    return _db_banner()


def pytest_sessionstart(session):
    """REQUIRE_TEST_DIALECT=mysql (or postgresql) makes a server run fail loudly instead of silently using SQLite."""
    want = os.environ.get("REQUIRE_TEST_DIALECT")
    if want and engine.dialect.name != want:
        raise pytest.UsageError(f"REQUIRE_TEST_DIALECT={want} but the test engine is {engine.dialect.name} "
                                f"(set TEST_DATABASE_URL)")


_mysql_schema_ready = False


def _empty_schema() -> None:
    """Every test starts from empty tables. MySQL commits each DDL statement on its own, so recreating 52 tables per
    test would take hours: the tables are created once per run and then emptied (same starting state)."""
    global _mysql_schema_ready
    if engine.dialect.name != "mysql":
        Base.metadata.drop_all(engine)
        Base.metadata.create_all(engine)
        return
    if not _mysql_schema_ready:
        Base.metadata.drop_all(engine)
        Base.metadata.create_all(engine)
        _mysql_schema_ready = True
        return
    with engine.begin() as c:
        c.exec_driver_sql("SET FOREIGN_KEY_CHECKS=0")
        for table in reversed(Base.metadata.sorted_tables):
            c.execute(table.delete())
        c.exec_driver_sql("SET FOREIGN_KEY_CHECKS=1")


@pytest.fixture(autouse=True)
def _db():
    _empty_schema()
    with SessionLocal() as db:
        sync_templates(db)
        for pr in PRODUCTS:
            db.add(Product(**pr))
        db.commit()
    rate_limiter.reset()
    reset_gateway()
    yield


@pytest.fixture
def db():
    with SessionLocal() as s:
        yield s


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


class Actor:
    def __init__(self, user: User, token: str):
        self.user, self.id, self.email = user, user.id, user.email
        self.headers = {"Authorization": f"Bearer {token}"}


def login_as(user_id, mfa: bool = False) -> Actor:
    with SessionLocal() as db:
        u = db.get(User, user_id)
        _, access, _ = sessions.start_session(db, u, None, mfa_verified=mfa)
        db.commit()
        return Actor(u, access)


@pytest.fixture
def make_user():
    def _make(*roles, email=None, name="Test User", verified=True, mfa=False) -> Actor:
        roles = roles or (RoleName.INDIVIDUAL,)
        with SessionLocal() as db:
            u = User(email=email or f"u-{os.urandom(3).hex()}@example.com", name=name,
                     password_hash=hash_password(PASSWORD), email_verified_at=datetime.now(UTC) if verified else None)
            db.add(u)
            db.flush()
            for r in roles:
                sessions.ensure_role(db, u, r)
            db.commit()
            uid = u.id
        return login_as(uid, mfa=mfa)
    return _make


@pytest.fixture
def make_company(make_user):
    """-> (company_id, company admin Actor)."""
    def _make(name="Acme", status=CompanyStatus.APPROVED):
        admin_actor = make_user(RoleName.COMPANY_ADMIN, name=f"{name} HR")
        with SessionLocal() as db:
            c = Company(owner_id=admin_actor.id, name=name, slug=f"{name.lower()}-{os.urandom(2).hex()}",
                        email=f"info@{name.lower()}.com", status=status)
            db.add(c)
            db.flush()
            db.add(CompanyMember(company_id=c.id, user_id=admin_actor.id, role=MemberRole.ADMIN))
            db.commit()
            return c.id, admin_actor
    return _make


def add_member(company_id, actor: Actor, role=MemberRole.MEMBER) -> None:
    with SessionLocal() as db:
        db.add(CompanyMember(company_id=company_id, user_id=actor.id, role=role))
        db.commit()


@pytest.fixture
def admin(make_user):
    return make_user(RoleName.ADMIN, name="Admin", mfa=True)


@pytest.fixture
def operator(make_user):
    return make_user(RoleName.OPERATOR, name="Operator", mfa=True)


def png_bytes(w=600, h=600, color=(200, 30, 30), mode="RGB", exif=False) -> bytes:
    im = Image.new(mode, (w, h), color)
    buf = io.BytesIO()
    if exif:
        ex = Image.Exif()
        ex[0x010F] = "SecretCam"  # Make
        im.save(buf, "JPEG", exif=ex)
    else:
        im.save(buf, "PNG")
    return buf.getvalue()


VISITING = {"type": "visiting", "display_name": "Priya Sharma", "title": "Product Designer",
            "email": "priya@example.com", "phone": "+91 98765 43210", "location": "Mumbai"}
RESUME = {"type": "resume", "display_name": "Rahul Mehta", "title": "Backend Engineer",
          "email": "rahul@example.com", "phone": "+91 99887 66554", "location": "Pune"}


def create_profile(client, owner: Actor, **overrides) -> dict:
    r = client.post(f"{API}/profiles", json={**VISITING, **overrides}, headers=owner.headers)
    assert r.status_code == 201, r.text
    return r.json()


def approve_profile(client, owner: Actor, admin: Actor, pid: str) -> dict:
    r = client.post(f"{API}/profiles/{pid}/submit", headers=owner.headers)
    assert r.status_code == 200, r.text
    r = client.post(f"{API}/admin/profiles/{pid}/review", json={"decision": "approved"}, headers=admin.headers)
    assert r.status_code == 200, r.text
    return r.json()


def approved_profile(client, owner: Actor, admin: Actor, **overrides) -> dict:
    p = create_profile(client, owner, **overrides)
    return approve_profile(client, owner, admin, p["id"])


def template_id(client, code: str) -> str:
    return next(t["id"] for t in client.get(f"{API}/templates").json() if t["code"] == code)


def approved_design(client, owner: Actor, admin: Actor, profile_id: str, code="classic", settings=None) -> dict:
    r = client.post(f"{API}/designs", json={"profile_id": profile_id, "template_id": template_id(client, code),
                                            "settings": settings or {}}, headers=owner.headers)
    assert r.status_code == 201, r.text
    did = r.json()["id"]
    r = client.post(f"{API}/designs/{did}/submit", headers=owner.headers)
    assert r.status_code == 200, r.text
    r = client.post(f"{API}/admin/designs/{did}/review", json={"decision": "approved"}, headers=admin.headers)
    assert r.status_code == 200, r.text
    return r.json()


def product_id(client, finish="matte") -> str:
    return next(p["id"] for p in client.get(f"{API}/products").json() if p["finish"] == finish)


SHIPPING = {"recipient": "Priya Sharma", "phone": "+91 98765 43210", "line1": "12 MG Road", "city": "Mumbai",
            "state": "Maharashtra", "postal_code": "400001"}


def new_order(client, owner: Actor, design_id: str, qty=1, finish="matte") -> dict:
    r = client.post(f"{API}/orders", json={"items": [{"design_id": design_id, "product_id": product_id(client, finish),
                                                      "quantity": qty}], "address": SHIPPING}, headers=owner.headers)
    assert r.status_code == 201, r.text
    return r.json()


def checkout(client, owner: Actor, order_id: str, succeed=True) -> dict:
    r = client.post(f"{API}/payments/create-order", json={"order_id": order_id}, headers=owner.headers)
    assert r.status_code == 200, r.text
    goid = r.json()["gateway_order_id"]
    return client.post(f"{API}/payments/{goid}/simulate", json={"succeed": succeed}, headers=owner.headers).json()


def paid_order(client, owner: Actor, design_id: str, qty=1, finish="matte") -> dict:
    order = new_order(client, owner, design_id, qty, finish)
    cb = checkout(client, owner, order["id"])
    r = client.post(f"{API}/payments/verify", json=cb, headers=owner.headers)
    assert r.status_code == 200, r.text
    return r.json()
