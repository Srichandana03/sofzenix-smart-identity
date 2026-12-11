"""Payment integration completeness.

Two kinds of tests, deliberately labelled:
- CONTRACT tests drive the real `RazorpayGateway` adapter against a fake Razorpay HTTP server (httpx.MockTransport):
  request paths, HTTP Basic auth with the key pair, amounts in paise, signature algorithms (documented Razorpay
  HMAC-SHA256 schemes) and error mapping. They are NOT Razorpay sandbox tests; those need test-mode keys
  (see REQUIRED_CREDENTIALS_AND_CONFIGURATION.md).
- FLOW tests run the application's payment flows end to end through the in-process mock gateway: pending payment
  recovery, customer cancellation, duplicate capture refunds, refund status sync (webhook and polling), reconciliation.
"""
import base64
import hashlib
import hmac
import json

import httpx
import pytest
from sqlalchemy import select

from app.models import AuditLog, Payment, Refund
from app.services import orders as osvc
from app.services.payments import PaymentError, RazorpayGateway, get_gateway
from tests.conftest import API, approved_design, approved_profile, checkout, new_order, paid_order

PAID = {"paid", "design_approved"}  # a paid order with an approved design moves straight on
KEY_ID, KEY_SECRET, WEBHOOK_SECRET = "rzp_test_contract", "contract_secret", "whsec_contract"


# ------------------------------------------------------------------ CONTRACT: RazorpayGateway vs fake Razorpay API
class FakeRazorpay:
    """Minimal stand-in for api.razorpay.com/v1 that records requests and checks Basic auth."""

    def __init__(self):
        self.calls: list[tuple[str, str, dict]] = []
        self.fail_with: int | None = None
        self.network_error = False

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if self.network_error:
            raise httpx.ConnectError("boom", request=request)
        auth = base64.b64decode(request.headers["authorization"].split()[1]).decode()
        assert auth == f"{KEY_ID}:{KEY_SECRET}"
        body = json.loads(request.content) if request.content else {}
        self.calls.append((request.method, request.url.path, body))
        if self.fail_with:
            return httpx.Response(self.fail_with, json={"error": {"description": "secret detail"}})
        p = request.url.path.removeprefix("/v1")
        if p == "/orders":
            return httpx.Response(200, json={"id": "order_ABC", "amount": body["amount"], "currency": body["currency"],
                                             "receipt": body["receipt"], "status": "created"})
        if p == "/orders/order_ABC/payments":
            return httpx.Response(200, json={"count": 2, "items": [
                {"id": "pay_F", "order_id": "order_ABC", "amount": 14900, "currency": "INR", "status": "failed"},
                {"id": "pay_C", "order_id": "order_ABC", "amount": 14900, "currency": "INR", "status": "captured"}]})
        if p == "/payments/pay_C":
            return httpx.Response(200, json={"id": "pay_C", "order_id": "order_ABC", "amount": 14900,
                                             "currency": "INR", "status": "authorized", "method": "upi"})
        if p == "/payments/pay_C/capture":
            return httpx.Response(200, json={"id": "pay_C", "order_id": "order_ABC", "amount": body["amount"],
                                             "currency": body["currency"], "status": "captured"})
        if p == "/payments/pay_C/refund":
            return httpx.Response(200, json={"id": "rfnd_1", "payment_id": "pay_C", "amount": body["amount"],
                                             "status": "pending"})
        if p == "/payments/pay_C/refunds/rfnd_1":
            return httpx.Response(200, json={"id": "rfnd_1", "payment_id": "pay_C", "amount": 5000,
                                             "status": "processed"})
        return httpx.Response(404, json={})


@pytest.fixture
def rzp(monkeypatch):
    fake = FakeRazorpay()
    gw = RazorpayGateway(KEY_ID, KEY_SECRET, WEBHOOK_SECRET, "https://api.razorpay.com/v1")
    monkeypatch.setattr(gw, "_client", lambda: httpx.Client(base_url="https://api.razorpay.com/v1",
                                                           auth=(KEY_ID, KEY_SECRET), transport=httpx.MockTransport(fake)))
    return gw, fake


def test_contract_order_creation_sends_paise_receipt_and_notes(rzp):
    gw, fake = rzp
    go = gw.create_order(14900, "INR", "SFX-2026-000123-with-a-very-long-receipt-number", {"order_id": "u1"})
    assert (go.provider_order_id, go.amount_paise, go.currency) == ("order_ABC", 14900, "INR")
    method, path, body = fake.calls[0]
    assert (method, path) == ("POST", "/v1/orders")
    assert body["amount"] == 14900 and isinstance(body["amount"], int) and len(body["receipt"]) <= 40
    assert body["notes"] == {"order_id": "u1"}


def test_contract_checkout_and_webhook_signatures_follow_razorpay_scheme(rzp):
    gw, _ = rzp
    # checkout: HMAC_SHA256(order_id + "|" + payment_id, key_secret), hex
    good = hmac.new(KEY_SECRET.encode(), b"order_ABC|pay_C", hashlib.sha256).hexdigest()
    assert gw.verify_signature("order_ABC", "pay_C", good)
    assert not gw.verify_signature("order_ABC", "pay_OTHER", good) and not gw.verify_signature("order_ABC", "pay_C", "")
    # webhook: HMAC_SHA256(raw body, webhook_secret), hex; never the key secret
    body = b'{"event":"payment.captured"}'
    assert gw.verify_webhook(body, hmac.new(WEBHOOK_SECRET.encode(), body, hashlib.sha256).hexdigest())
    assert not gw.verify_webhook(body, hmac.new(KEY_SECRET.encode(), body, hashlib.sha256).hexdigest())
    assert not RazorpayGateway(KEY_ID, KEY_SECRET, "", "x").verify_webhook(body, "")  # no secret configured: refuse


def test_contract_fetch_capture_refund_and_recovery_calls(rzp):
    gw, fake = rzp
    assert gw.fetch_payment("pay_C").status == "authorized"
    cap = gw.capture("pay_C", 14900, "INR")
    assert cap.status == "captured" and fake.calls[-1][2] == {"amount": 14900, "currency": "INR"}
    attempts = gw.fetch_order_payments("order_ABC")
    assert [(a.payment_id, a.status) for a in attempts] == [("pay_F", "failed"), ("pay_C", "captured")]
    r = gw.refund("pay_C", 5000, {"order": "SFX-1"})
    assert r["status"] == "pending" and fake.calls[-1][1:] == ("/v1/payments/pay_C/refund",
                                                               {"amount": 5000, "notes": {"order": "SFX-1"}})
    assert gw.fetch_refund("pay_C", "rfnd_1").status == "processed"


def test_contract_errors_become_payment_errors_without_leaking_details(rzp):
    gw, fake = rzp
    fake.fail_with = 401
    with pytest.raises(PaymentError) as e:
        gw.create_order(100, "INR", "r", {})
    assert "401" in str(e.value) and "secret detail" not in str(e.value)
    fake.fail_with, fake.network_error = None, True
    with pytest.raises(PaymentError, match="network error"):
        gw.fetch_payment("pay_C")


# ------------------------------------------------------------------ FLOW tests (mock gateway, labelled simulated)
def _order(client, make_user, admin):
    u = make_user()
    p = approved_profile(client, u, admin)
    d = approved_design(client, u, admin, p["id"])
    return u, d, new_order(client, u, d["id"])


def _start(client, u, order_id) -> str:
    r = client.post(f"{API}/payments/create-order", json={"order_id": order_id}, headers=u.headers)
    assert r.status_code == 200, r.text
    return r.json()["gateway_order_id"]


def test_missed_callback_is_recovered_by_the_customer_status_check(client, make_user, admin):
    u, _, o = _order(client, make_user, admin)
    goid = _start(client, u, o["id"])
    get_gateway().add_payment(goid, "captured")  # paid on the gateway, but the browser never called back
    r = client.post(f"{API}/orders/{o['id']}/payment-status", headers=u.headers).json()
    assert r["status"] in PAID and r["payment_status"] == "paid"
    assert client.get(f"{API}/orders/{o['id']}/invoice", headers=u.headers).status_code == 200


def test_scheduled_reconciliation_recovers_paid_and_failed_attempts(client, make_user, admin, db):
    u1, _, o1 = _order(client, make_user, admin)
    u2, _, o2 = _order(client, make_user, admin)
    get_gateway().add_payment(_start(client, u1, o1["id"]), "authorized")  # needs capture
    get_gateway().add_payment(_start(client, u2, o2["id"]), "failed")
    out = osvc.reconcile_all(db, older_than_minutes=0)
    assert out["payments"] == {"paid": 1, "failed": 1}
    assert client.get(f"{API}/orders/{o1['id']}", headers=u1.headers).json()["status"] in PAID
    assert client.get(f"{API}/orders/{o2['id']}", headers=u2.headers).json()["status"] == "payment_failed"
    assert osvc.reconcile_all(db, older_than_minutes=0)["payments"] == {}  # idempotent


def test_customer_cancels_checkout_then_pays(client, make_user, admin):
    u, _, o = _order(client, make_user, admin)
    goid = _start(client, u, o["id"])
    r = client.post(f"{API}/payments/{goid}/cancel", headers=u.headers).json()
    assert r["status"] == "payment_failed"
    cb = checkout(client, u, o["id"])  # retry creates a fresh gateway order
    assert cb["razorpay_order_id"] != goid
    assert client.post(f"{API}/payments/verify", json=cb, headers=u.headers).json()["status"] in PAID


def test_cancel_does_not_lose_a_payment_that_actually_went_through(client, make_user, admin):
    u, _, o = _order(client, make_user, admin)
    goid = _start(client, u, o["id"])
    get_gateway().add_payment(goid, "captured")
    assert client.post(f"{API}/payments/{goid}/cancel", headers=u.headers).json()["status"] in PAID


def test_duplicate_capture_is_refunded_automatically_and_order_paid_once(client, make_user, admin, db):
    u, d, o = _order(client, make_user, admin)
    cb = checkout(client, u, o["id"])
    assert client.post(f"{API}/payments/verify", json=cb, headers=u.headers).json()["status"] in PAID
    dup = get_gateway().add_payment(cb["razorpay_order_id"], "captured")  # second tab / retried UPI
    gw = get_gateway()
    body = json.dumps({"id": "evt_dup", "event": "payment.captured", "payload": {"payment": {"entity": {
        "id": dup, "order_id": cb["razorpay_order_id"]}}}}).encode()
    r = client.post(f"{API}/payments/webhook", content=body,
                    headers={"X-Razorpay-Signature": gw.sign_webhook(body), "X-Razorpay-Event-Id": "evt_dup"})
    assert r.json()["status"] == "rejected:409"
    db.expire_all()
    pay = db.scalar(select(Payment).where(Payment.gateway_order_id == cb["razorpay_order_id"]))
    assert pay.status == "paid" and pay.gateway_payment_id == cb["razorpay_payment_id"]
    (entry,) = pay.raw["duplicates"]
    assert entry["payment_id"] == dup and entry["refund_status"] == "processed"
    assert db.scalar(select(AuditLog).where(AuditLog.action == "payment.duplicate"))
    # a repeat delivery of the same duplicate does not refund twice
    osvc.refund_duplicate(db, db.get(type(pay).order.property.mapper.class_, pay.order_id), pay, dup, None, "again")
    db.expire_all()
    assert len(db.get(Payment, pay.id).raw["duplicates"]) == 1


def test_payment_authorized_webhook_captures_and_marks_paid(client, make_user, admin):
    u, _, o = _order(client, make_user, admin)
    goid = _start(client, u, o["id"])
    pid = get_gateway().add_payment(goid, "authorized")
    gw = get_gateway()
    body = json.dumps({"id": "evt_auth", "event": "payment.authorized", "payload": {"payment": {"entity": {
        "id": pid, "order_id": goid}}}}).encode()
    r = client.post(f"{API}/payments/webhook", content=body,
                    headers={"X-Razorpay-Signature": gw.sign_webhook(body), "X-Razorpay-Event-Id": "evt_auth"})
    assert r.json()["status"] == "processed"
    assert client.get(f"{API}/orders/{o['id']}", headers=u.headers).json()["status"] in PAID


def _pending_refunds(monkeypatch):
    gw = get_gateway()
    real = gw.refund

    def pending(payment_id, amount, notes):
        out = real(payment_id, amount, notes)
        gw._refunds[out["id"]].status = "pending"
        return {**out, "status": "pending"}
    monkeypatch.setattr(gw, "refund", pending)
    return gw


def test_full_refund_waits_for_the_gateway_then_completes_by_webhook(client, make_user, admin, db, monkeypatch):
    u, d, o = _order(client, make_user, admin)
    paid = paid_order(client, u, d["id"])
    gw = _pending_refunds(monkeypatch)
    r = client.post(f"{API}/admin/orders/{paid['id']}/refund", json={"amount_paise": paid["total_paise"],
                                                                     "reason": "Customer request"}, headers=admin.headers)
    assert r.status_code == 200, r.text
    assert client.get(f"{API}/orders/{paid['id']}", headers=u.headers).json()["status"] == "refund_pending"
    ref = db.scalar(select(Refund))
    body = json.dumps({"id": "evt_rf", "event": "refund.processed", "payload": {"refund": {"entity": {
        "id": ref.gateway_refund_id, "payment_id": "x", "amount": ref.amount_paise, "status": "processed"}}}}).encode()
    h = {"X-Razorpay-Signature": gw.sign_webhook(body), "X-Razorpay-Event-Id": "evt_rf"}
    assert client.post(f"{API}/payments/webhook", content=body, headers=h).json()["status"] == "processed"
    assert client.get(f"{API}/orders/{paid['id']}", headers=u.headers).json()["status"] == "refunded"
    assert client.post(f"{API}/payments/webhook", content=body, headers=h).json()["status"] == "duplicate"


def test_failed_partial_refund_is_reverted_and_can_be_reissued(client, make_user, admin, db, monkeypatch):
    u, d, _ = _order(client, make_user, admin)
    paid = paid_order(client, u, d["id"])
    gw = _pending_refunds(monkeypatch)
    client.post(f"{API}/admin/orders/{paid['id']}/refund", json={"amount_paise": 5000, "reason": "Damaged card"},
                headers=admin.headers)
    ref = db.scalar(select(Refund))
    gw._refunds[ref.gateway_refund_id].status = "failed"
    assert osvc.reconcile_all(db, older_than_minutes=0)["refunds_changed"] == 1  # polling sync
    db.expire_all()
    pay = db.get(Payment, ref.payment_id)
    assert (db.get(Refund, ref.id).status, pay.refunded_paise, pay.status) == ("failed", 0, "paid")
    detail = client.get(f"{API}/admin/orders/{paid['id']}", headers=admin.headers).json()
    assert any(a["action"] == "refund" and a["max_paise"] == paid["total_paise"] for a in detail["actions"])


def test_reconcile_endpoint_is_admin_only(client, make_user, admin):
    u = make_user()
    assert client.post(f"{API}/payments/reconcile", headers=u.headers).status_code in (403, 404)
    r = client.post(f"{API}/payments/reconcile", params={"older_than_minutes": 0}, headers=admin.headers)
    assert r.status_code == 200 and set(r.json()) == {"payments", "refunds_changed"}


def test_razorpay_outage_returns_502_not_500(client, make_user, admin, monkeypatch):
    u, _, o = _order(client, make_user, admin)
    from app.services import payments as paysvc
    gw = RazorpayGateway(KEY_ID, KEY_SECRET, WEBHOOK_SECRET, "https://api.razorpay.com/v1")
    fake = FakeRazorpay()
    fake.network_error = True
    monkeypatch.setattr(gw, "_client", lambda: httpx.Client(transport=httpx.MockTransport(fake),
                                                           base_url="https://api.razorpay.com/v1"))
    monkeypatch.setattr(paysvc, "_gateway", gw)
    r = client.post(f"{API}/payments/create-order", json={"order_id": o["id"]}, headers=u.headers)
    assert r.status_code == 502 and "network error" in r.json()["detail"]


def test_dispatch_email_includes_courier_and_tracking(client, make_user, admin, operator, db):
    from app.models import EmailOutbox
    from tests.test_orders import _dispatched
    _dispatched(client, make_user, admin, operator)
    mail = db.scalars(select(EmailOutbox).where(EmailOutbox.subject.like("%dispatched"))).all()
    assert mail and "Tracking number:" in mail[-1].body
