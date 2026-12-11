"""Orders, server pricing, payment verification, webhooks, state machine, production & refunds."""
import json
import uuid

from sqlalchemy import select

from app.models import OrderStatusHistory, Payment
from app.services.payments import get_gateway
from tests.conftest import (
    API,
    SHIPPING,
    approved_design,
    approved_profile,
    checkout,
    create_profile,
    new_order,
    paid_order,
    product_id,
    template_id,
)


def _setup(client, make_user, admin):
    u = make_user()
    p = approved_profile(client, u, admin)
    d = approved_design(client, u, admin, p["id"])
    return u, p, d


def test_server_side_quote_tiers_and_gst(client, make_user, admin):
    u, _, d = _setup(client, make_user, admin)
    q = client.post(f"{API}/orders/quote", json={"items": [{"design_id": d["id"], "product_id": product_id(client),
                                                            "quantity": 1}]}, headers=u.headers).json()
    # 14900 + 7900 shipping = 22800; GST 18% = 4104
    assert (q["subtotal_paise"], q["discount_paise"], q["shipping_paise"], q["tax_paise"], q["total_paise"]) == \
        (14900, 0, 7900, 4104, 26904)
    q = client.post(f"{API}/orders/quote", json={"items": [{"design_id": d["id"], "product_id": product_id(client),
                                                            "quantity": 100}]}, headers=u.headers).json()
    # tier: 9900 x 100 = 990000 net; free shipping; GST 178200
    assert (q["subtotal_paise"], q["discount_paise"], q["shipping_paise"], q["tax_paise"], q["total_paise"]) == \
        (1490000, 500000, 0, 178200, 1168200)


def test_client_prices_ignored(client, make_user, admin):
    u, _, d = _setup(client, make_user, admin)
    r = client.post(f"{API}/orders", json={"items": [{"design_id": d["id"], "product_id": product_id(client),
                                                      "quantity": 1, "unit_price_paise": 1}],
                                           "address": SHIPPING, "total_paise": 1}, headers=u.headers)
    assert r.status_code == 201 and r.json()["total_paise"] == 26904


def test_unapproved_or_foreign_design_cannot_be_ordered(client, make_user, admin):
    u = make_user()
    p = approved_profile(client, u, admin)
    draft = client.post(f"{API}/designs", json={"profile_id": p["id"], "template_id": template_id(client, "modern")},
                        headers=u.headers).json()
    r = client.post(f"{API}/orders", json={"items": [{"design_id": draft["id"], "product_id": product_id(client),
                                                      "quantity": 1}], "address": SHIPPING}, headers=u.headers)
    assert r.status_code == 422 and "not approved" in r.json()["detail"]
    other = make_user()
    _, _, d = _setup(client, make_user, admin)
    r = client.post(f"{API}/orders", json={"items": [{"design_id": d["id"], "product_id": product_id(client),
                                                      "quantity": 1}], "address": SHIPPING}, headers=other.headers)
    assert r.status_code == 404


def test_mock_payment_flow_marks_paid_and_simulated(client, make_user, admin):
    u, _, d = _setup(client, make_user, admin)
    o = paid_order(client, u, d["id"])
    assert o["status"] == "design_approved" and o["payment_status"] == "paid" and o["simulated_payment"]
    assert [h["new_status"] for h in o["history"]] == ["created", "payment_pending", "paid", "design_approved"]
    assert o["invoice"]["number"].startswith("INV-")
    inv = client.get(f"{API}/orders/{o['id']}/invoice", headers=u.headers)
    assert inv.status_code == 200 and inv.content.startswith(b"%PDF")


def test_bad_signature_rejected(client, make_user, admin):
    u, _, d = _setup(client, make_user, admin)
    o = new_order(client, u, d["id"])
    cb = checkout(client, u, o["id"])
    cb["razorpay_signature"] = "0" * 64
    assert client.post(f"{API}/payments/verify", json=cb, headers=u.headers).status_code == 400
    assert client.get(f"{API}/orders/{o['id']}", headers=u.headers).json()["status"] == "payment_pending"


def test_amount_tampering_detected(client, make_user, admin, db):
    u, _, d = _setup(client, make_user, admin)
    o = new_order(client, u, d["id"])
    cb = checkout(client, u, o["id"])
    gw = get_gateway()
    gw._payments[cb["razorpay_payment_id"]].amount_paise = 100  # gateway says a different amount was paid
    r = client.post(f"{API}/payments/verify", json=cb, headers=u.headers)
    assert r.status_code == 400
    assert client.get(f"{API}/orders/{o['id']}", headers=u.headers).json()["payment_status"] == "unpaid"


def test_failed_payment_then_retry(client, make_user, admin):
    u, _, d = _setup(client, make_user, admin)
    o = new_order(client, u, d["id"])
    cb = checkout(client, u, o["id"], succeed=False)
    assert client.post(f"{API}/payments/verify", json=cb, headers=u.headers).status_code == 402
    assert client.get(f"{API}/orders/{o['id']}", headers=u.headers).json()["status"] == "payment_failed"
    cb = checkout(client, u, o["id"], succeed=True)
    r = client.post(f"{API}/payments/verify", json=cb, headers=u.headers)
    assert r.status_code == 200 and r.json()["status"] == "design_approved"


def test_webhook_idempotent_and_signed(client, make_user, admin, db):
    u, _, d = _setup(client, make_user, admin)
    o = new_order(client, u, d["id"])
    cb = checkout(client, u, o["id"])
    body = json.dumps({"id": "evt_1", "event": "payment.captured", "payload": {"payment": {"entity": {
        "id": cb["razorpay_payment_id"], "order_id": cb["razorpay_order_id"]}}}}).encode()
    gw = get_gateway()
    bad = client.post(f"{API}/payments/webhook", content=body, headers={"X-Razorpay-Signature": "nope"})
    assert bad.status_code == 400
    h = {"X-Razorpay-Signature": gw.sign_webhook(body), "X-Razorpay-Event-Id": "evt_1"}
    assert client.post(f"{API}/payments/webhook", content=body, headers=h).json() == {"status": "processed"}
    assert client.post(f"{API}/payments/webhook", content=body, headers=h).json() == {"status": "duplicate"}
    # the browser callback arriving later is a no-op, not a double charge
    assert client.post(f"{API}/payments/verify", json=cb, headers=u.headers).status_code == 200
    db.expire_all()
    pays = db.scalars(select(Payment)).all()
    assert len(pays) == 1 and pays[0].status == "paid"
    hist = [h.new_status for h in db.scalars(select(OrderStatusHistory).order_by(OrderStatusHistory.created_at))]
    assert hist.count("paid") == 1


def test_cannot_print_before_payment(client, make_user, admin):
    u, _, d = _setup(client, make_user, admin)
    o = new_order(client, u, d["id"])
    r = client.post(f"{API}/admin/orders/{o['id']}/queue", json={}, headers=admin.headers)
    assert r.status_code == 409
    r = client.post(f"{API}/admin/orders/{o['id']}/transition", json={"status": "printing"}, headers=admin.headers)
    assert r.status_code == 409
    r = client.post(f"{API}/admin/orders/{o['id']}/transition", json={"status": "paid"}, headers=admin.headers)
    assert r.status_code == 409  # paid is set only by verified payments


def test_full_production_flow_with_reprint(client, make_user, admin, operator):
    u, _, d = _setup(client, make_user, admin)
    o = paid_order(client, u, d["id"], qty=3)
    r = client.post(f"{API}/admin/orders/{o['id']}/queue", json={"operator_id": str(operator.id)},
                    headers=admin.headers)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "queued"
    jobs = client.get(f"{API}/printing/jobs", headers=operator.headers).json()
    assert len(jobs) == 1
    job = client.get(f"{API}/printing/jobs/{jobs[0]['id']}", headers=operator.headers).json()
    assert set(job["files"]) == {"card", "bleed", "sheet", "png_front", "png_back"}
    assert job["spec"]["width_mm"] == 85.6 and job["spec"]["min_dpi"] == 300
    assert client.get(job["files"]["card"]).content.startswith(b"%PDF")
    # another operator sees nothing
    other_op = make_user("operator", mfa=True)
    assert client.get(f"{API}/printing/jobs/{job['id']}", headers=other_op.headers).status_code == 404
    jid = job["id"]
    assert client.post(f"{API}/printing/jobs/{jid}/status", json={"status": "printing"},
                       headers=operator.headers).json()["order_status"] == "printing"
    assert client.post(f"{API}/printing/jobs/{jid}/status", json={"status": "qc"},
                       headers=operator.headers).json()["order_status"] == "qc"
    r = client.post(f"{API}/printing/jobs/{jid}/qc", json={"passed": False, "rejected_quantity": 1,
                                                          "notes": "Smudged QR"}, headers=operator.headers)
    assert r.json()["status"] == "failed" and r.json()["order_status"] == "reprint"
    assert client.post(f"{API}/printing/orders/{o['id']}/pack", headers=operator.headers).status_code == 409
    reprint = next(j for j in client.get(f"{API}/printing/jobs", headers=operator.headers).json()
                   if j["reprint_of_id"] == jid)
    assert reprint["quantity"] == 1
    client.post(f"{API}/printing/jobs/{reprint['id']}/status", json={"status": "printing"}, headers=operator.headers)
    client.post(f"{API}/printing/jobs/{reprint['id']}/status", json={"status": "qc"}, headers=operator.headers)
    client.post(f"{API}/printing/jobs/{reprint['id']}/qc", json={"passed": True}, headers=operator.headers)
    assert client.post(f"{API}/printing/orders/{o['id']}/pack", headers=operator.headers).json()["status"] == "packed"
    r = client.post(f"{API}/printing/orders/{o['id']}/dispatch", json={"courier": "BlueDart",
                                                                      "tracking_number": "BD123456"},
                    headers=operator.headers)
    assert r.json()["status"] == "dispatched"
    # operators cannot mark delivered or refund
    assert client.post(f"{API}/admin/orders/{o['id']}/transition", json={"status": "delivered"},
                       headers=operator.headers).status_code == 403
    r = client.post(f"{API}/admin/orders/{o['id']}/transition", json={"status": "delivered"}, headers=admin.headers)
    assert r.json()["status"] == "delivered"
    full = client.get(f"{API}/orders/{o['id']}", headers=u.headers).json()
    assert full["shipments"][0]["status"] == "delivered"
    expected = ["created", "payment_pending", "paid", "design_approved", "queued", "printing", "qc", "reprint",
                "printing", "qc", "packed", "dispatched", "delivered"]
    assert [h["new_status"] for h in full["history"]] == expected


def test_order_snapshot_immutable_after_design_and_profile_edits(client, make_user, admin, db):
    from app.models import OrderItem
    u, p, d = _setup(client, make_user, admin)
    o = paid_order(client, u, d["id"])
    db.expire_all()
    before = db.scalar(select(OrderItem).where(OrderItem.design_id == uuid.UUID(d["id"]))).design_snapshot
    client.patch(f"{API}/designs/{d['id']}", json={"settings": {"primary_color": "#b91c1c"}}, headers=u.headers)
    client.patch(f"{API}/profiles/{p['id']}", json={"display_name": "Changed Name"}, headers=u.headers)
    approve = client.post(f"{API}/profiles/{p['id']}/submit", headers=u.headers)
    assert approve.status_code == 200
    client.post(f"{API}/admin/profiles/{p['id']}/review", json={"decision": "approved"}, headers=admin.headers)
    db.expire_all()
    after = db.scalar(select(OrderItem).where(OrderItem.design_id == uuid.UUID(d["id"]))).design_snapshot
    assert after == before
    client.post(f"{API}/admin/orders/{o['id']}/queue", json={}, headers=admin.headers)
    db.expire_all()
    item = db.scalar(select(OrderItem).where(OrderItem.design_id == uuid.UUID(d["id"])))
    import io

    from pypdf import PdfReader

    from app.models import MediaAsset
    from app.services import storage
    pdf = storage.read_bytes(db.get(MediaAsset, item.print_asset_id).storage_key)
    text = "".join(pg.extract_text() for pg in PdfReader(io.BytesIO(pdf)).pages)
    assert "Priya Sharma" in text and "Changed Name" not in text


def test_customer_cancel_rules_and_refunds(client, make_user, admin):
    u, _, d = _setup(client, make_user, admin)
    o1 = new_order(client, u, d["id"])
    r = client.post(f"{API}/orders/{o1['id']}/cancel", json={"reason": "changed mind"}, headers=u.headers)
    assert r.json()["status"] == "cancelled"
    o2 = paid_order(client, u, d["id"])
    assert client.post(f"{API}/orders/{o2['id']}/cancel", json={}, headers=u.headers).status_code == 409
    r = client.post(f"{API}/admin/orders/{o2['id']}/refund", json={"amount_paise": 1000, "reason": "goodwill"},
                    headers=admin.headers)
    assert r.json()["payment_status"] == "partially_refunded" and r.json()["status"] == "design_approved"
    too_much = client.post(f"{API}/admin/orders/{o2['id']}/refund",
                           json={"amount_paise": o2["total_paise"], "reason": "x full"}, headers=admin.headers)
    assert too_much.status_code == 422
    r = client.post(f"{API}/admin/orders/{o2['id']}/refund",
                    json={"amount_paise": o2["total_paise"] - 1000, "reason": "cancel order"}, headers=admin.headers)
    assert r.json()["payment_status"] == "refunded" and r.json()["status"] == "refunded"


def test_company_bulk_order_visible_to_company_admin(client, make_company, make_user, admin):
    from tests.conftest import add_member, approve_profile
    co_id, hr = make_company()
    emp = make_user()
    add_member(co_id, emp)
    prof = client.post(f"{API}/profiles", json={"type": "visiting", "display_name": "Emp One", "title": "Eng",
                                                "phone": "+91 90000 00000", "for_user_id": str(emp.id)},
                       headers=hr.headers).json()
    approve_profile(client, hr, admin, prof["id"])
    d = approved_design(client, hr, admin, prof["id"], code="corporate")
    o = paid_order(client, hr, d["id"], qty=50)
    assert o["company_id"] == str(co_id)
    assert [x["id"] for x in client.get(f"{API}/orders", params={"scope": "company"}, headers=hr.headers).json()] == \
        [o["id"]]
    assert client.get(f"{API}/orders/{o['id']}", headers=emp.headers).status_code == 404
    assert client.get(f"{API}/company/analytics", headers=hr.headers).json()["spend_paise"] == o["total_paise"]


def test_admin_dashboard_reports_simulated_revenue(client, make_user, admin):
    u, _, d = _setup(client, make_user, admin)
    o = paid_order(client, u, d["id"])
    dash = client.get(f"{API}/admin/dashboard", headers=admin.headers).json()
    assert dash["revenue_paise"] == o["total_paise"] == dash["simulated_revenue_paise"]


def test_profile_with_orders_cannot_be_deleted(client, make_user, admin):
    u, p, d = _setup(client, make_user, admin)
    new_order(client, u, d["id"])
    assert client.delete(f"{API}/profiles/{p['id']}", headers=u.headers).status_code == 409
    unused = create_profile(client, u)
    assert client.delete(f"{API}/profiles/{unused['id']}", headers=u.headers).status_code == 204


def test_operator_can_claim_unassigned_job(client, make_user, admin, operator):
    u, _, d = _setup(client, make_user, admin)
    o = paid_order(client, u, d["id"], qty=2)
    assert client.post(f"{API}/admin/orders/{o['id']}/queue", json={}, headers=admin.headers).status_code == 200
    jobs = client.get(f"{API}/printing/jobs", headers=operator.headers).json()
    job = next(j for j in jobs if j["order_id"] == o["id"])
    assert job["operator_id"] is None
    # cannot act before claiming
    r = client.post(f"{API}/printing/jobs/{job['id']}/status", json={"status": "printing"}, headers=operator.headers)
    assert r.status_code == 404
    assert client.post(f"{API}/printing/jobs/{job['id']}/claim", headers=operator.headers).status_code == 200
    other = make_user("operator", mfa=True)
    assert all(j["id"] != job["id"] for j in client.get(f"{API}/printing/jobs", headers=other.headers).json())
    assert client.post(f"{API}/printing/jobs/{job['id']}/claim", headers=other.headers).status_code == 404
    r = client.post(f"{API}/printing/jobs/{job['id']}/status", json={"status": "printing"}, headers=operator.headers)
    assert r.status_code == 200


def _dispatched(client, make_user, admin, operator):
    u, _, d = _setup(client, make_user, admin)
    o = paid_order(client, u, d["id"], qty=2)
    client.post(f"{API}/admin/orders/{o['id']}/queue", json={"operator_id": str(operator.id)}, headers=admin.headers)
    job = client.get(f"{API}/printing/jobs", headers=operator.headers).json()
    jid = next(j["id"] for j in job if j["order_id"] == o["id"])
    for st in ("printing", "qc"):
        client.post(f"{API}/printing/jobs/{jid}/status", json={"status": st}, headers=operator.headers)
    client.post(f"{API}/printing/jobs/{jid}/qc", json={"passed": True}, headers=operator.headers)
    client.post(f"{API}/printing/orders/{o['id']}/pack", headers=operator.headers)
    r = client.post(f"{API}/printing/orders/{o['id']}/dispatch", json={"courier": "DTDC", "tracking_number": "DTDC1001"},
                    headers=operator.headers)
    assert r.json()["status"] == "dispatched", r.text
    return u, o


def test_admin_actions_come_from_backend_and_bypasses_are_refused(client, make_user, admin):
    u, _, d = _setup(client, make_user, admin)
    o = paid_order(client, u, d["id"])
    detail = client.get(f"{API}/admin/orders/{o['id']}", headers=admin.headers).json()
    assert {a["action"] for a in detail["actions"]} == {"queue", "cancel", "refund"}
    for bypass in ("queued", "printing", "packed", "dispatched", "paid", "refunded"):
        r = client.post(f"{API}/admin/orders/{o['id']}/transition", json={"status": bypass}, headers=admin.headers)
        assert r.status_code == 409, (bypass, r.text)
    r = client.post(f"{API}/admin/orders/{o['id']}/transition", json={"status": "cancelled"}, headers=admin.headers)
    assert r.status_code == 422  # reason required
    statuses = client.get(f"{API}/admin/order-statuses", headers=admin.headers).json()
    assert statuses[0]["value"] == "created" and len(statuses) == 15
    mine = client.get(f"{API}/orders/{o['id']}", headers=u.headers).json()
    assert {a["action"] for a in mine["actions"]} == {"invoice"}


def test_customer_confirms_delivery_and_requests_replacement(client, make_user, admin, operator):
    u, o = _dispatched(client, make_user, admin, operator)
    mine = client.get(f"{API}/orders/{o['id']}", headers=u.headers).json()
    assert "confirm_delivery" in {a["action"] for a in mine["actions"]}
    stranger = make_user()
    assert client.post(f"{API}/orders/{o['id']}/confirm-delivery", json={}, headers=stranger.headers).status_code == 404
    r = client.post(f"{API}/orders/{o['id']}/confirm-delivery", json={}, headers=u.headers)
    assert r.status_code == 200 and r.json()["status"] == "delivered"
    assert r.json()["shipments"][0]["status"] == "delivered" and r.json()["shipments"][0]["delivered_at"]
    t = client.get(f"{API}/orders/{o['id']}/tracking", headers=u.headers).json()
    assert all(s["done"] for s in t["steps"])
    r = client.post(f"{API}/orders/{o['id']}/reprint-request", json={"reason": "Two cards arrived cracked."},
                    headers=u.headers)
    assert r.status_code == 202
    notes = client.get(f"{API}/notifications", headers=admin.headers).json()
    assert any("Replacement requested" in n["title"] for n in notes["items"])
    # admin issues a replacement: new jobs from the frozen print files, order back in production
    detail = client.get(f"{API}/admin/orders/{o['id']}", headers=admin.headers).json()
    assert "reprint" in {a["action"] for a in detail["actions"]}
    r = client.post(f"{API}/admin/orders/{o['id']}/reprint", json={"reason": "Cracked in transit", "quantity": 2},
                    headers=admin.headers)
    assert r.status_code == 200 and r.json()["status"] == "reprint"
    jobs = r.json()["print_jobs"]
    assert jobs[0]["reprint_of_id"] and jobs[0]["quantity"] == 2 and jobs[0]["status"] == "queued"


def test_admin_marks_delivered(client, make_user, admin, operator):
    _, o = _dispatched(client, make_user, admin, operator)
    detail = client.get(f"{API}/admin/orders/{o['id']}", headers=admin.headers).json()
    assert "deliver" in {a["action"] for a in detail["actions"]}
    r = client.post(f"{API}/admin/orders/{o['id']}/transition", json={"status": "delivered"}, headers=admin.headers)
    assert r.json()["status"] == "delivered"


def test_tracking_url_cannot_carry_a_script_scheme():
    from app.api.routes.printing import ShipmentIn
    sh = ShipmentIn(courier="DTDC", tracking_number="X12345", tracking_url="javascript:alert(1)")
    assert sh.tracking_url.startswith("https://")
