"""MySQL-only checks (the production database): the real server, schema objects created from the models (engine,
character set, collation, constraints, foreign keys, indexes), constraint enforcement, transactional rollback,
concurrent requests racing on the same rows, and the MySQL type rules in app/db/mysql.py (utf8mb4 text, case-
sensitive tokens, large files, sub-second timestamps). The PostgreSQL counterparts are in test_postgres.py.

Skipped on other databases. Run with TEST_DATABASE_URL=mysql+pymysql://... (deploy/integration: `it.sh test`)."""
import json
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, inspect, select, text
from sqlalchemy.exc import IntegrityError

from app.core.config import Settings
from app.db.session import SessionLocal, engine
from app.main import app
from app.models import (
    AuthSession,
    Base,
    Invoice,
    Order,
    OrderStatusHistory,
    Payment,
    QRCode,
    StoredFile,
    User,
    WebhookEvent,
)
from app.models.base import aware
from app.services import storage
from app.services.payments import get_gateway

from .conftest import API, PASSWORD, approved_design, approved_profile, new_order
from .test_revised_scope import public, revised, scan  # noqa: F401 - fixture

pytestmark = pytest.mark.skipif(engine.dialect.name != "mysql", reason="MySQL only")


def _race(n, fn):
    """Run fn(i) in n threads released together by a barrier; returns the results in order."""
    barrier = threading.Barrier(n)

    def run(i):
        barrier.wait()
        return fn(i)

    with ThreadPoolExecutor(n) as ex:
        return list(ex.map(run, range(n)))


# ------------------------------------------------------------------ server, connection and schema
def test_running_on_real_mysql_8_4_with_utf8mb4_and_read_committed():
    with engine.connect() as c:
        assert engine.dialect.name == "mysql" and engine.dialect.driver == "pymysql"
        version = c.execute(text("SELECT VERSION()")).scalar()
        assert tuple(int(x) for x in version.split("-")[0].split(".")[:2]) >= (8, 4), version
        assert c.execute(text("SELECT @@character_set_connection")).scalar() == "utf8mb4"
        assert c.execute(text("SELECT @@transaction_isolation")).scalar() == "READ-COMMITTED"


def test_every_table_is_innodb_utf8mb4_with_case_sensitive_collation():
    with engine.connect() as c:
        rows = c.execute(text("SELECT table_name, engine, table_collation FROM information_schema.tables "
                              "WHERE table_schema = DATABASE()")).all()
    by_name = {r[0]: (r[1], r[2]) for r in rows}
    for table in Base.metadata.sorted_tables:
        assert by_name.get(table.name) == ("InnoDB", "utf8mb4_0900_bin"), (table.name, by_name.get(table.name))


def test_mysql_column_types_hold_what_postgresql_held():
    with engine.connect() as c:
        def col(table, column):
            return c.execute(text("SELECT column_type FROM information_schema.columns WHERE table_schema = DATABASE() "
                                  "AND table_name = :t AND column_name = :c"), {"t": table, "c": column}).scalar()
        assert col("stored_files", "content") == "longblob"
        assert col("qr_scan_logs", "scanned_at") == "datetime(6)"
        assert col("visiting_card_details", "ocr_text") == "mediumtext"
        assert col("profile_versions", "content") == "json"
        assert col("profiles", "id") == "char(32)"


def test_every_model_foreign_key_exists_with_its_on_delete_rule():
    insp = inspect(engine)
    missing = []
    for table in Base.metadata.sorted_tables:
        actual = {(tuple(fk["constrained_columns"]), fk["referred_table"],
                   ((fk.get("options") or {}).get("ondelete") or "").upper() or None)
                  for fk in insp.get_foreign_keys(table.name)}
        for fk in table.foreign_key_constraints:
            want = (tuple(c.name for c in fk.columns), fk.referred_table.name, fk.ondelete)
            if want not in actual:
                missing.append((table.name, want))
    assert not missing, missing
    assert sum(len(t.foreign_key_constraints) for t in Base.metadata.sorted_tables) > 40


def test_every_model_index_and_unique_constraint_exists():
    insp = inspect(engine)
    missing = []
    for table in Base.metadata.sorted_tables:
        idx = {tuple(i["column_names"]): i["unique"] for i in insp.get_indexes(table.name)}
        uniq = {tuple(u["column_names"]) for u in insp.get_unique_constraints(table.name)}
        for i in table.indexes:
            if tuple(c.name for c in i.columns) not in idx:
                missing.append((table.name, i.name))
        for col in table.columns:
            if col.unique and (col.name,) not in uniq and not idx.get((col.name,)):
                missing.append((table.name, f"unique {col.name}"))
    assert not missing, missing


def test_hot_lookups_use_indexes(client, make_user, admin):
    owner = make_user()
    approved_profile(client, owner, admin)
    with engine.connect() as c:
        for sql in ("SELECT * FROM qr_codes WHERE token = 'x'", "SELECT * FROM profiles WHERE slug = 'x'",
                    "SELECT * FROM users WHERE email = 'x'", "SELECT * FROM orders WHERE order_number = 'x'",
                    "SELECT * FROM payments WHERE gateway_order_id = 'x'"):
            row = c.execute(text("EXPLAIN " + sql)).mappings().first()
            # "key" names the index used; an impossible WHERE on a unique index is also answered from the index
            assert row["key"] or "no matching row in const table" in (row.get("Extra") or ""), (sql, dict(row))


# ------------------------------------------------------------------ constraint enforcement
def test_unique_constraints_are_enforced(client, make_user, admin):
    owner = make_user()
    p = approved_profile(client, owner, admin)
    with SessionLocal() as db:
        db.add(User(email=owner.email, name="Dup", password_hash="x"))
        with pytest.raises(IntegrityError) as e:
            db.commit()
        assert "Duplicate entry" in str(e.value)
        db.rollback()
        token = db.scalar(select(QRCode.token).where(QRCode.profile_id == uuid.UUID(p["id"])))
        db.add(QRCode(profile_id=uuid.UUID(p["id"]), token=token, url="https://id.sofzenix.test/q/" + token))
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()
        db.add_all([WebhookEvent(gateway="mock", event_id="evt-dup", event_type="t", payload={}) for _ in range(2)])
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()


def test_foreign_keys_are_enforced_and_on_delete_rules_apply(client, make_user, admin):
    with SessionLocal() as db:
        db.add(QRCode(profile_id=uuid.uuid4(), token="orphan-1", url="https://id.sofzenix.test/q/orphan-1"))
        with pytest.raises(IntegrityError) as e:
            db.commit()
        assert "foreign key" in str(e.value).lower()
        db.rollback()

    owner = make_user()
    p = approved_profile(client, owner, admin)
    d = approved_design(client, owner, admin, p["id"])
    order = new_order(client, owner, d["id"])
    pid, oid = uuid.UUID(p["id"]).hex, uuid.UUID(order["id"]).hex  # CHAR(32) on MySQL
    with SessionLocal() as db:
        # RESTRICT: an order with history cannot be removed out from under its payments/invoices
        db.add(Payment(order_id=uuid.UUID(order["id"]), gateway="mock", gateway_order_id="g-" + uuid.uuid4().hex[:8],
                       amount_paise=1))
        db.commit()
        with pytest.raises(IntegrityError):
            db.execute(text("DELETE FROM orders WHERE id = :i"), {"i": oid})
            db.commit()
        db.rollback()
        # CASCADE: deleting a profile removes its QR codes
        db.execute(text("DELETE FROM order_items"))
        db.execute(text("DELETE FROM card_designs WHERE profile_id = :i"), {"i": pid})
        db.execute(text("UPDATE profiles SET published_version_id = NULL WHERE id = :i"), {"i": pid})
        db.execute(text("DELETE FROM profiles WHERE id = :i"), {"i": pid})
        db.commit()
        assert db.scalar(select(func.count()).select_from(QRCode).where(QRCode.profile_id == uuid.UUID(p["id"]))) == 0


def test_failed_transaction_rolls_back_every_statement():
    email = f"tx-{uuid.uuid4().hex[:8]}@example.com"
    with SessionLocal() as db:
        db.add(User(email=email, name="First", password_hash="x"))
        db.flush()
        db.add(QRCode(profile_id=uuid.uuid4(), token="tx-1", url="https://id.sofzenix.test/q/tx-1"))  # FK violation
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(User).where(User.email == email)) == 0


def test_text_search_is_case_insensitive_on_mysql(client, make_user, admin):
    make_user(name="Zebulon Quimby", email="zebulon.q@example.com")
    for q in ("ZEBULON", "quimby", "Zebulon.Q@EXAMPLE"):  # the binary collation is case-sensitive; search must not be
        r = client.get(f"{API}/admin/users", params={"q": q}, headers=admin.headers)
        assert r.status_code == 200, r.text
        assert [u["name"] for u in r.json()["items"]] == ["Zebulon Quimby"], (q, r.json())


# ------------------------------------------------------------------ MySQL type rules (app/db/mysql.py)
def test_qr_tokens_and_slugs_match_exactly_never_a_differently_cased_value(client, revised, admin):  # noqa: F811
    d = client.post(f"{API}/admin/identities", headers=admin.headers,
                    json={"type": "visiting", "full_name": "Case Check", "company_name": "Exact Ltd"}).json()
    d = client.post(f"{API}/admin/identities/{d['id']}/publish", headers=admin.headers).json()
    token, slug = d["qr"]["token"], d["slug"]
    assert scan(client, token)["result"] == "ok"
    swapped = token.swapcase()
    assert swapped != token
    r = client.get(f"{API}/public/qr/{swapped}")
    assert r.status_code == 404 or r.json().get("result") != "ok", r.text
    assert public(client, slug.upper()).json().get("result") != "ok"


def test_unicode_and_indian_scripts_round_trip_through_a_client_profile(client, revised, admin):  # noqa: F811
    name = "श्रीनिवास రావు 👩‍💼"  # Devanagari, Telugu and a 4-byte emoji sequence
    company = "ಸಾಫ್ಟ್‌ವೇರ್ தமிழ் Ünïcödé & Co."
    about = "Bengali বাংলা, Gujarati ગુજરાતી, Malayalam മലയാളം, Punjabi ਪੰਜਾਬੀ; quotes “ok”; 🚀✅"
    d = client.post(f"{API}/admin/identities", json={"type": "visiting", "full_name": name, "company_name": company,
                                                     "about_person": about},
                    headers=admin.headers)
    assert d.status_code == 201, d.text
    d = client.post(f"{API}/admin/identities/{d.json()['id']}/publish", headers=admin.headers).json()
    c = public(client, d["slug"]).json()["content"]
    assert (c["display_name"], c["visiting"]["business_name"], c["about"]) == (name, company, about)
    hits = client.get(f"{API}/admin/identities", params={"q": "రావు"}, headers=admin.headers).json()["items"]
    assert [h["id"] for h in hits] == [d["id"]]
    v = client.get(f"{API}/public/profiles/{d['slug']}/vcard")
    assert v.status_code == 200 and name in v.text


def test_files_of_several_megabytes_are_stored_and_read_back_byte_for_byte(monkeypatch):
    monkeypatch.setattr(storage.get_settings(), "storage_backend", "database")
    data = bytes(range(256)) * (20 * 1024 * 1024 // 256 + 7)  # 20 MB + 1.75 KB: above BLOB/MEDIUMBLOB-sized limits
    key = storage.save_bytes(storage.new_key("tests", "bin"), data, "application/octet-stream")
    assert storage.read_bytes(key) == data
    with SessionLocal() as db:
        assert db.get(StoredFile, key).size == len(data)


def test_timestamps_keep_microseconds_and_read_back_as_utc(make_user):
    actor = make_user()
    with SessionLocal() as db:
        s = db.scalars(select(AuthSession).where(AuthSession.user_id == actor.id)).first()
        stamp = datetime(2026, 12, 13, 10, 11, 12, 345678, tzinfo=UTC)
        s.last_used_at = stamp
        db.commit()
    with SessionLocal() as db:
        back = db.scalars(select(AuthSession).where(AuthSession.user_id == actor.id)).first().last_used_at
        assert aware(back) == stamp


def test_production_refuses_the_mysql_root_account():
    def problems(url):
        return Settings(app_env="production", database_url=url).production_problems()
    assert any("not the MySQL root account" in p for p in problems("mysql://root:secret@db:3306/sofzenix"))
    assert not any("root account" in p for p in problems("mysql://sofzenix_app:secret@db:3306/sofzenix"))
    assert Settings(database_url="mysql://u:p@db/x").database_url == "mysql+pymysql://u:p@db/x?charset=utf8mb4"


# ------------------------------------------------------------------ concurrency
def test_concurrent_duplicate_registrations_create_one_account():
    email = f"race-{uuid.uuid4().hex[:8]}@example.com"

    def register(i):
        with TestClient(app, headers={"X-Forwarded-For": f"10.9.0.{i}"}) as c:
            return c.post(f"{API}/auth/register", json={"name": f"Racer {i}", "email": email, "password": PASSWORD,
                                                       "consent": True}).status_code

    codes = _race(6, register)
    assert sorted(codes) == [201] + [409] * 5, codes
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(User).where(User.email == email)) == 1


def test_concurrent_payment_confirmations_mark_the_order_paid_once(client, make_user, admin):
    """Checkout callback, its retry and the gateway webhook racing for the same payment."""
    owner = make_user()
    p = approved_profile(client, owner, admin)
    d = approved_design(client, owner, admin, p["id"])
    order = new_order(client, owner, d["id"])
    goid = client.post(f"{API}/payments/create-order", json={"order_id": order["id"]}, headers=owner.headers).json()[
        "gateway_order_id"]
    cb = client.post(f"{API}/payments/{goid}/simulate", json={"succeed": True}, headers=owner.headers).json()
    body = json.dumps({"id": "evt_" + uuid.uuid4().hex[:10], "event": "payment.captured",
                       "payload": {"payment": {"entity": {"id": cb["razorpay_payment_id"], "order_id": goid}}}}).encode()
    sig = get_gateway().sign_webhook(body)

    def confirm(i):
        with TestClient(app) as c:
            if i % 3 == 2:
                return c.post(f"{API}/payments/webhook", content=body,
                              headers={"X-Razorpay-Signature": sig, "Content-Type": "application/json"}).status_code
            return c.post(f"{API}/payments/verify", json=cb, headers=owner.headers).status_code

    codes = _race(6, confirm)
    assert all(code == 200 for code in codes), codes
    with SessionLocal() as db:
        oid = uuid.UUID(order["id"])
        assert db.get(Order, oid).payment_status == "paid"
        paid = db.scalars(select(OrderStatusHistory).where(OrderStatusHistory.order_id == oid,
                                                           OrderStatusHistory.new_status == "paid")).all()
        assert len(paid) == 1
        assert db.scalar(select(func.count()).select_from(Invoice).where(Invoice.order_id == oid)) == 1
        assert db.scalar(select(func.count()).select_from(WebhookEvent)) == 1  # duplicates de-duplicated by event id


def test_concurrent_payments_get_unique_sequential_invoice_numbers(client, make_user, admin):
    owner = make_user()
    p = approved_profile(client, owner, admin)
    d = approved_design(client, owner, admin, p["id"])
    callbacks = []
    for _ in range(5):
        order = new_order(client, owner, d["id"])
        goid = client.post(f"{API}/payments/create-order", json={"order_id": order["id"]},
                           headers=owner.headers).json()["gateway_order_id"]
        callbacks.append(client.post(f"{API}/payments/{goid}/simulate", json={"succeed": True},
                                     headers=owner.headers).json())

    def pay(i):
        with TestClient(app) as c:
            return c.post(f"{API}/payments/verify", json=callbacks[i], headers=owner.headers).status_code

    assert _race(5, pay) == [200] * 5
    with SessionLocal() as db:
        numbers = sorted(db.scalars(select(Invoice.invoice_number)))
    assert len(numbers) == len(set(numbers)) == 5
    assert [int(n.rsplit("-", 1)[1]) for n in numbers] == [1, 2, 3, 4, 5]


def test_concurrent_qr_scans_are_all_counted(client, make_user, admin):
    owner = make_user()
    p = approved_profile(client, owner, admin)
    token = p["qr_codes"][0]["token"]

    def scan_once(i):
        with TestClient(app, headers={"X-Forwarded-For": f"10.8.0.{i}"}) as c:
            return c.get(f"{API}/public/qr/{token}").status_code

    assert _race(8, scan_once) == [200] * 8
    a = client.get(f"{API}/profiles/{p['id']}/analytics", headers=owner.headers).json()
    assert a["qr_scans"] == 8
