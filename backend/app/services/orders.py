"""Order lifecycle (FR-09/10/11): state machine, payment confirmation, invoices, refunds, print jobs."""
import logging
import secrets
import uuid
from datetime import UTC, datetime

from fastapi import HTTPException, status
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.models import (
    Invoice,
    MediaAsset,
    Order,
    OrderItem,
    OrderStatus,
    OrderStatusHistory,
    Payment,
    PaymentStatus,
    PrintJob,
    PrintJobStatus,
    Refund,
    Shipment,
    User,
)
from app.services import pdf as pdfsvc
from app.services import storage
from app.services.audit import audit
from app.services.cards import loader_for
from app.services.notify import notify, notify_admins
from app.services.payments import GatewayPayment, PaymentError, get_gateway

log = logging.getLogger("sofzenix.orders")
S = OrderStatus

TRANSITIONS: dict[str, set[str]] = {
    # design_approved from an unpaid state = audited corporate credit arrangement (authorize_corporate_credit)
    S.CREATED: {S.PAYMENT_PENDING, S.CANCELLED, S.DESIGN_APPROVED},
    S.PAYMENT_PENDING: {S.PAID, S.PAYMENT_FAILED, S.CANCELLED, S.DESIGN_APPROVED},
    S.PAYMENT_FAILED: {S.PAYMENT_PENDING, S.CANCELLED, S.DESIGN_APPROVED},
    S.PAID: {S.DESIGN_APPROVED, S.CANCELLED},
    S.DESIGN_APPROVED: {S.QUEUED, S.CANCELLED},
    S.QUEUED: {S.PRINTING, S.CANCELLED},
    S.PRINTING: {S.QC},
    S.QC: {S.PACKED, S.REPRINT},
    S.REPRINT: {S.PRINTING},
    S.PACKED: {S.DISPATCHED},
    S.DISPATCHED: {S.DELIVERED},
    S.DELIVERED: {S.REPRINT},
    S.CANCELLED: {S.REFUND_PENDING},
    S.REFUND_PENDING: {S.REFUNDED},
    S.REFUNDED: set(),
}
SYSTEM_ONLY = {S.PAYMENT_PENDING, S.PAID, S.PAYMENT_FAILED, S.DESIGN_APPROVED, S.REFUND_PENDING, S.REFUNDED}
OPERATOR_ALLOWED = {S.PRINTING, S.QC, S.REPRINT, S.PACKED, S.DISPATCHED}
CUSTOMER_MESSAGES = {
    S.PAID: "Payment received. Your cards are queued for production.",
    S.PAYMENT_FAILED: "Your payment did not go through. You can retry from your order page.",
    S.QUEUED: "Your cards are scheduled for printing.",
    S.PRINTING: "Your cards are being printed.",
    S.REPRINT: "Some cards did not pass quality checks and are being reprinted.",
    S.PACKED: "Your cards passed quality checks and are packed.",
    S.DISPATCHED: "Your cards have been dispatched.",
    S.DELIVERED: "Your cards were delivered. Thank you for choosing Sofzenix!",
    S.CANCELLED: "Your order was cancelled.",
    S.REFUNDED: "Your refund has been processed.",
}


def _customer_message(db: Session, order: Order, to: str) -> str:
    msg = CUSTOMER_MESSAGES[to]
    if to == S.DISPATCHED:
        from app.models import Shipment
        db.flush()  # the shipment row is added just before this transition
        sh = db.scalar(select(Shipment).where(Shipment.order_id == order.id).order_by(Shipment.dispatched_at.desc()))
        if sh:
            msg += f" Courier: {sh.courier}. Tracking number: {sh.tracking_number}."
            if sh.tracking_url:
                msg += f" Track it at {sh.tracking_url}"
    return msg


def new_order_number() -> str:
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return "SFX-" + datetime.now(UTC).strftime("%y%m%d") + "-" + "".join(secrets.choice(alphabet) for _ in range(6))


def transition(db: Session, order: Order, to: str, actor: User | None, remarks: str | None = None, *,
               system: bool = False, operator: bool = False) -> Order:
    frm = order.status
    if to not in TRANSITIONS.get(frm, set()):
        raise HTTPException(status.HTTP_409_CONFLICT, f"Cannot move order from {frm} to {to}")
    if to in SYSTEM_ONLY and not system:
        raise HTTPException(status.HTTP_409_CONFLICT, f"'{to}' is set automatically by the system")
    if operator and to not in OPERATOR_ALLOWED:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Printing operators cannot make this change")
    now = datetime.now(UTC)
    if to == S.CANCELLED:
        order.cancelled_at, order.cancel_reason = now, remarks
    order.status = to
    db.add(OrderStatusHistory(order_id=order.id, old_status=frm, new_status=to,
                              actor_id=actor.id if actor else None, remarks=remarks))
    audit(db, actor, f"order.{to}", "order", order.id, old=frm, remarks=remarks)
    if to in CUSTOMER_MESSAGES:
        notify(db, order.user, f"Order {order.order_number}: {to.replace('_', ' ')}", _customer_message(db, order, to),
               "order", f"/dashboard/orders/{order.id}")
    # Paid orders contain only designs approved before checkout -> design gate passes immediately.
    if to == S.PAID:
        transition(db, order, S.DESIGN_APPROVED, None, "All designs were approved before payment", system=True)
    if to == S.CANCELLED and order.payment_status in ("paid", "partially_refunded"):
        transition(db, order, S.REFUND_PENDING, actor, "Paid order cancelled", system=True)
    return order


def cancel(db: Session, order: Order, actor: User, reason: str | None, *, by_admin: bool) -> None:
    if not by_admin and order.status not in (S.CREATED, S.PAYMENT_PENDING, S.PAYMENT_FAILED):
        raise HTTPException(status.HTTP_409_CONFLICT, "Paid orders can only be cancelled by Sofzenix support")
    transition(db, order, S.CANCELLED, actor, reason or "Cancelled")


# ------------------------------------------------------------------ payments
def confirm_payment(db: Session, payment: Payment, gateway_payment_id: str, gp: GatewayPayment | None,
                    actor: User | None, source: str) -> Payment:
    """Mark paid only after the gateway independently confirms order id, amount, currency and status. Idempotent."""
    order = db.execute(select(Order).where(Order.id == payment.order_id).with_for_update(of=Order)).scalar_one()
    # The order row lock serialises concurrent confirmations (checkout callback, webhook, reconcile). Re-read the
    # payment under the lock: another transaction may have marked it paid while we waited.
    db.refresh(payment)
    if payment.status in (PaymentStatus.PAID, PaymentStatus.PARTIALLY_REFUNDED, PaymentStatus.REFUNDED) \
            or order.payment_status == "paid" and payment.gateway_payment_id != gateway_payment_id:
        if payment.gateway_payment_id == gateway_payment_id:
            return payment
        refund_duplicate(db, order, payment, gateway_payment_id, actor, source)
        raise HTTPException(status.HTTP_409_CONFLICT, "This order was already paid. The second payment has been "
                            "refunded automatically.")
    gw = get_gateway()
    try:
        gp = gp or gw.fetch_payment(gateway_payment_id)
        if gp.status == "authorized":
            gp = gw.capture(gateway_payment_id, payment.amount_paise, payment.currency)
    except PaymentError as e:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(e)) from e
    if gp.status == "failed":
        payment.status, payment.failure_reason = PaymentStatus.FAILED, "Gateway reported failure"
        if order.status == S.PAYMENT_PENDING:
            transition(db, order, S.PAYMENT_FAILED, actor, "Payment failed", system=True)
        db.commit()
        raise HTTPException(status.HTTP_402_PAYMENT_REQUIRED, "Payment failed")
    problems = []
    if gp.order_id != payment.gateway_order_id:
        problems.append("payment belongs to a different gateway order")
    if gp.amount_paise != payment.amount_paise or payment.amount_paise != order.total_paise:
        problems.append("amount mismatch")
    if gp.currency != payment.currency:
        problems.append("currency mismatch")
    if gp.status != "captured":
        problems.append(f"payment status is {gp.status}")
    if db.scalar(select(Payment.id).where(Payment.gateway_payment_id == gateway_payment_id, Payment.id != payment.id)):
        problems.append("payment id already used")
    if problems:
        audit(db, actor, "payment.rejected", "payment", payment.id, source=source, problems=problems)
        db.commit()
        log.warning("Payment %s rejected: %s", gateway_payment_id, problems)
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Payment could not be verified")
    payment.gateway_payment_id, payment.status, payment.paid_at = gateway_payment_id, PaymentStatus.PAID, datetime.now(UTC)
    payment.method = (gp.raw or {}).get("method")
    payment.raw = {"source": source, "gateway": {k: gp.raw.get(k) for k in ("id", "status", "method", "amount")}
                   if gp.raw else {}}
    order.payment_status, order.paid_at = "paid", payment.paid_at
    if order.status in (S.PAYMENT_PENDING, S.PAYMENT_FAILED):
        if order.status == S.PAYMENT_FAILED:
            transition(db, order, S.PAYMENT_PENDING, actor, "Payment retried", system=True)
        transition(db, order, S.PAID, actor, f"Payment {gateway_payment_id} verified ({source})", system=True)
        issue_invoice(db, order)
    else:  # e.g. cancelled while the customer was paying: money must be refunded
        audit(db, actor, "payment.after_cancel", "payment", payment.id, order_status=order.status)
        if order.status == S.CANCELLED:
            transition(db, order, S.REFUND_PENDING, actor, "Payment received after cancellation", system=True)
    db.commit()
    return payment


def refund_duplicate(db: Session, order: Order, payment: Payment, gateway_payment_id: str, actor: User | None,
                     source: str) -> None:
    """A second captured payment for an already-paid order (double click, two tabs, retried UPI): refund it in full.

    Recorded on the original payment row (`raw.duplicates`), audited and reported to admins. Idempotent per payment id.
    """
    dups = list((payment.raw or {}).get("duplicates", []))
    if any(d.get("payment_id") == gateway_payment_id for d in dups):
        return
    gw = get_gateway()
    try:
        gp = gw.fetch_payment(gateway_payment_id)
    except PaymentError as e:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(e)) from e
    if gp.order_id != payment.gateway_order_id and not any(
            p.gateway_order_id == gp.order_id for p in order.payments):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Payment could not be verified")
    entry = {"payment_id": gateway_payment_id, "amount_paise": gp.amount_paise, "status": gp.status, "source": source}
    if gp.status == "captured":
        try:
            r = gw.refund(gateway_payment_id, gp.amount_paise, {"order": order.order_number, "reason": "duplicate"})
            entry.update(refund_id=r.get("id"), refund_status=r.get("status"))
        except PaymentError as e:
            entry["refund_error"] = str(e)
    payment.raw = {**(payment.raw or {}), "duplicates": [*dups, entry]}
    audit(db, actor, "payment.duplicate", "payment", payment.id, **entry)
    notify_admins(db, f"Duplicate payment on {order.order_number}",
                  f"A second payment ({gateway_payment_id}, Rs {gp.amount_paise / 100:.2f}, {gp.status}) arrived for an "
                  f"already-paid order. " + ("It was refunded automatically." if entry.get("refund_id") else
                                             "Check it in the Razorpay dashboard."),
                  f"/admin/orders/{order.id}")
    db.commit()


def reconcile_payment(db: Session, payment: Payment, actor: User | None = None, source: str = "reconcile") -> str:
    """Ask the gateway what really happened to a payment whose callback/webhook we may have missed.

    Returns paid | failed | pending | settled. Safe to repeat (confirm_payment is idempotent)."""
    if payment.status not in (PaymentStatus.CREATED, PaymentStatus.FAILED):
        return "settled"
    try:
        attempts = get_gateway().fetch_order_payments(payment.gateway_order_id)
    except PaymentError as e:
        log.warning("Reconcile %s: %s", payment.gateway_order_id, e)
        return "pending"
    good = [a for a in attempts if a.status in ("captured", "authorized")]
    result = "pending"
    for a in good:
        try:
            confirm_payment(db, payment, a.payment_id, None, actor, source)
            result = "paid"
        except HTTPException as e:
            if e.status_code != status.HTTP_409_CONFLICT:  # 409 = duplicate, already refunded above
                log.warning("Reconcile %s: payment %s rejected (%s)", payment.gateway_order_id, a.payment_id, e.detail)
    if result == "paid" or payment.status == PaymentStatus.PAID:
        return "paid"
    if attempts and all(a.status == "failed" for a in attempts) and payment.status == PaymentStatus.CREATED:
        payment.status, payment.failure_reason = PaymentStatus.FAILED, "All payment attempts failed"
        order = db.get(Order, payment.order_id)
        if order.status == S.PAYMENT_PENDING:
            transition(db, order, S.PAYMENT_FAILED, actor, "Payment failed (reconciled)", system=True)
        db.commit()
        return "failed"
    return result


def apply_refund_status(db: Session, r: Refund, new_status: str, source: str) -> bool:
    """Bring a local refund in line with the gateway (processed | failed). Returns True if anything changed."""
    if new_status not in ("processed", "failed") or r.status == new_status or r.status == "failed":
        return False
    pay = db.get(Payment, r.payment_id)
    order = db.get(Order, pay.order_id)
    r.status = new_status
    if new_status == "processed":
        if order.status == S.REFUND_PENDING and pay.refunded_paise >= pay.amount_paise:
            transition(db, order, S.REFUNDED, None, f"Refund {r.gateway_refund_id} processed ({source})", system=True)
    else:  # failed at the bank/gateway: the money is still with us, put it back as refundable
        pay.refunded_paise = max(0, pay.refunded_paise - r.amount_paise)
        pay.status = PaymentStatus.PAID if pay.refunded_paise == 0 else PaymentStatus.PARTIALLY_REFUNDED
        order.payment_status = pay.status
        notify_admins(db, f"Refund failed on {order.order_number}",
                      f"Refund {r.gateway_refund_id} of Rs {r.amount_paise / 100:.2f} failed at the gateway. "
                      "Issue it again from the order page.", f"/admin/orders/{order.id}")
    audit(db, None, f"refund.{new_status}", "order", order.id, refund=r.gateway_refund_id, source=source)
    db.commit()
    return True


def sync_refund(db: Session, r: Refund) -> bool:
    pay = db.get(Payment, r.payment_id)
    try:
        gr = get_gateway().fetch_refund(pay.gateway_payment_id, r.gateway_refund_id)
    except PaymentError as e:
        log.warning("Refund sync %s: %s", r.gateway_refund_id, e)
        return False
    return apply_refund_status(db, r, gr.status, "sync")


def reconcile_all(db: Session, older_than_minutes: int = 10) -> dict:
    """Recover stuck payments and pending refunds. Run on a schedule (`python -m app.jobs reconcile`)."""
    from datetime import timedelta
    cutoff = datetime.now(UTC) - timedelta(minutes=older_than_minutes)
    out = {"payments": {}, "refunds_changed": 0}
    for pay in list(db.scalars(select(Payment).where(Payment.status == PaymentStatus.CREATED,
                                                     Payment.created_at <= cutoff))):
        res = reconcile_payment(db, pay)
        out["payments"][res] = out["payments"].get(res, 0) + 1
    for r in list(db.scalars(select(Refund).where(Refund.status == "pending", Refund.gateway_refund_id.is_not(None)))):
        out["refunds_changed"] += int(sync_refund(db, r))
    return out


def refund(db: Session, order: Order, amount_paise: int, reason: str, actor: User) -> Refund:
    pay = next((p for p in order.payments if p.status in (PaymentStatus.PAID, PaymentStatus.PARTIALLY_REFUNDED)), None)
    if not pay:
        raise HTTPException(status.HTTP_409_CONFLICT, "No captured payment to refund")
    remaining = pay.amount_paise - pay.refunded_paise
    if amount_paise <= 0 or amount_paise > remaining:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"Refund must be between 1 and {remaining} paise")
    try:
        gref = get_gateway().refund(pay.gateway_payment_id, amount_paise, {"order": order.order_number})
    except PaymentError as e:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(e)) from e
    r = Refund(payment_id=pay.id, gateway_refund_id=gref["id"], amount_paise=amount_paise,
               status="processed" if gref.get("status") == "processed" else "pending", reason=reason,
               created_by_id=actor.id)
    db.add(r)
    pay.refunded_paise += amount_paise
    pay.status = PaymentStatus.REFUNDED if pay.refunded_paise >= pay.amount_paise else PaymentStatus.PARTIALLY_REFUNDED
    order.payment_status = pay.status
    audit(db, actor, "refund.create", "order", order.id, amount=amount_paise, reason=reason)
    if pay.status == PaymentStatus.REFUNDED:
        if order.status not in (S.CANCELLED, S.REFUND_PENDING, S.REFUNDED):
            transition(db, order, S.CANCELLED, actor, f"Refunded: {reason}")
        if order.status == S.CANCELLED:
            transition(db, order, S.REFUND_PENDING, actor, "Refund issued", system=True)
        if order.status == S.REFUND_PENDING and r.status == "processed":  # else: refund sync/webhook completes it
            transition(db, order, S.REFUNDED, actor, reason, system=True)
    else:
        notify(db, order.user, f"Partial refund for {order.order_number}",
               f"A refund of Rs {amount_paise / 100:.2f} has been issued.", "order", f"/dashboard/orders/{order.id}")
    return r


# ------------------------------------------------------------------ invoices
def issue_invoice(db: Session, order: Order) -> Invoice:
    existing = db.scalar(select(Invoice).where(Invoice.order_id == order.id))
    if existing:
        return existing
    year = datetime.now(UTC).year
    if db.get_bind().dialect.name == "postgresql":
        # Invoice numbers are sequential per year: serialise allocation across concurrent payments (released at
        # commit/rollback). SQLite already serialises writers.
        db.execute(text("SELECT pg_advisory_xact_lock(hashtext('sofzenix.invoice_number'))"))
    elif db.get_bind().dialect.name == "mysql" and db.scalar(text("SELECT GET_LOCK('sofzenix.invoice_number', 30)")) != 1:
        # Same on MySQL: a named lock, released when the connection returns to the pool after commit/rollback
        # (db.session: RELEASE_ALL_LOCKS on reset).
        raise RuntimeError("could not allocate an invoice number (lock timeout)")
    seq = (db.scalar(select(func.count()).select_from(Invoice).where(Invoice.invoice_number.like(f"INV-{year}-%"))) or 0) + 1
    inv = Invoice(order_id=order.id, invoice_number=f"INV-{year}-{seq:06d}")
    db.add(inv)
    db.flush()
    from app.services.documents import invoice_pdf
    data = invoice_pdf(db, order, inv)
    key = storage.save_bytes(storage.new_key("invoices", "pdf"), data, "application/pdf")
    asset = MediaAsset(owner_id=order.user_id, company_id=order.company_id, kind="invoice", storage_key=key,
                       mime="application/pdf", bytes=len(data), scan_status="clean", access_level="private")
    db.add(asset)
    db.flush()
    inv.pdf_asset_id = asset.id
    return inv


# ------------------------------------------------------------------ production
def _save_asset(db: Session, data: bytes, kind: str, mime: str, ext: str, order: Order) -> MediaAsset:
    key = storage.save_bytes(storage.new_key(f"print/{order.order_number}", ext), data, mime)
    a = MediaAsset(owner_id=None, company_id=order.company_id, kind=kind, storage_key=key, mime=mime,
                   bytes=len(data), scan_status="clean", access_level="internal")
    db.add(a)
    db.flush()
    return a


def generate_print_files(db: Session, order: Order, item: OrderItem) -> dict:
    # Content comes from the frozen snapshot; production geometry (bleed, colour mode) from the current vendor
    # print profile, so a vendor change does not require re-approving designs. Safe zone was validated at approval.
    from app.services.pricing import DEFAULT_PRINT_PROFILE, get_setting

    pp = get_setting(db, "print_profile", DEFAULT_PRINT_PROFILE)
    layout = {**item.design_snapshot, "bleed_mm": float(pp["bleed_mm"]), "color_mode": pp.get("color_mode", "rgb")}
    loader = loader_for(db, layout)
    title = f"{order.order_number} item {item.id.hex[:8]} x{item.quantity} {item.finish}"
    mode = layout["color_mode"]
    card = pdfsvc.render_card(layout, loader, bleed=False, title=title, color_mode=mode)
    files = {
        "card": str(_save_asset(db, card, "print", "application/pdf", "pdf", order).id),
        "bleed": str(_save_asset(db, pdfsvc.render_card(layout, loader, bleed=True, title=title, color_mode=mode),
                                 "print", "application/pdf", "pdf", order).id),
        "sheet": str(_save_asset(db, pdfsvc.render_sheet(layout, loader, title=title, color_mode=mode),
                                 "print", "application/pdf", "pdf", order).id),
    }
    front, back = pdfsvc.render_png(card, 300)
    files["png_front"] = str(_save_asset(db, front, "print", "image/png", "png", order).id)
    files["png_back"] = str(_save_asset(db, back, "print", "image/png", "png", order).id)
    item.print_files = files
    item.print_asset_id = uuid.UUID(files["card"])
    return files


def queue_order(db: Session, order: Order, operator_id, actor: User) -> list[PrintJob]:
    if order.status != S.DESIGN_APPROVED:
        raise HTTPException(status.HTTP_409_CONFLICT, "Only paid orders with approved designs can be queued")
    from app.core.config import get_settings
    from app.services.qr import url_problem
    if get_settings().is_production:
        for item in order.items:
            if problem := url_problem((item.design_snapshot or {}).get("qr_url", "")):
                raise HTTPException(status.HTTP_409_CONFLICT, f"Order item cannot be printed: {problem}")
    jobs = []
    for item in order.items:
        generate_print_files(db, order, item)
        job = PrintJob(order_item_id=item.id, operator_id=operator_id, print_asset_id=item.print_asset_id,
                       quantity=item.quantity)
        db.add(job)
        item.status = "queued"
        jobs.append(job)
    transition(db, order, S.QUEUED, actor, "Print jobs created")
    if operator_id:
        notify(db, db.get(User, operator_id), f"New print job: {order.order_number}",
               f"{len(jobs)} job(s) assigned to you.", "printing", "/printing", email=False)
    return jobs


def latest_jobs(db: Session, order: Order) -> list[PrintJob]:
    jobs = db.scalars(select(PrintJob).join(OrderItem).where(OrderItem.order_id == order.id)
                      .order_by(PrintJob.created_at)).all()
    latest = {}
    for j in jobs:
        latest[j.order_item_id] = j  # a reprint supersedes the earlier job for the same item
    return list(latest.values())


def sync_order_from_jobs(db: Session, order: Order, actor: User, *, operator: bool) -> None:
    """Advance the order as its print jobs progress: queued/reprint -> printing -> qc."""
    db.flush()
    states = {j.status for j in latest_jobs(db, order)}
    if order.status in (S.QUEUED, S.REPRINT) and states - {PrintJobStatus.QUEUED}:
        transition(db, order, S.PRINTING, actor, "Printing started", operator=operator)
    if order.status == S.PRINTING and states <= {PrintJobStatus.QC, PrintJobStatus.PASSED, PrintJobStatus.FAILED}:
        transition(db, order, S.QC, actor, "All items printed; quality check", operator=operator)


# ------------------------------------------------------------------ back-office actions (single source of truth)
# States an admin may set through the generic transition endpoint. Everything else has a dedicated action that
# carries the workflow side effects (queue -> print files + jobs, ship -> shipment row, reprint -> new jobs) or is
# driven by print jobs / payments.
ADMIN_DIRECT = {S.CANCELLED, S.DELIVERED}


def refundable_paise(order: Order) -> int:
    return sum(p.amount_paise - p.refunded_paise for p in order.payments
               if p.status in (PaymentStatus.PAID, PaymentStatus.PARTIALLY_REFUNDED))


def admin_actions(order: Order) -> list[dict]:
    """Actions the admin console may offer for this order right now. The frontend renders exactly these."""
    allowed = TRANSITIONS.get(order.status, set())
    acts = []
    if order.status == S.DESIGN_APPROVED:
        acts.append({"action": "queue", "label": "Queue for printing"})
    if order.status == S.PACKED:
        acts.append({"action": "ship", "label": "Add shipment & dispatch"})
    if S.DELIVERED in allowed:
        acts.append({"action": "deliver", "label": "Mark delivered"})
    if order.status == S.DELIVERED:
        acts.append({"action": "reprint", "label": "Reprint (replacement)"})
    if order.company_id and order.status in PAYABLE:
        acts.append({"action": "authorize_credit", "label": "Authorize corporate credit"})
    if S.CANCELLED in allowed:
        acts.append({"action": "cancel", "label": "Cancel order", "destructive": True})
    if refundable_paise(order) > 0:
        acts.append({"action": "refund", "label": "Refund", "destructive": True, "max_paise": refundable_paise(order)})
    return acts


def mark_delivered(db: Session, order: Order, actor: User, remarks: str | None) -> None:
    transition(db, order, S.DELIVERED, actor, remarks or "Delivered")
    now = datetime.now(UTC)
    for sh in db.scalars(select(Shipment).where(Shipment.order_id == order.id, Shipment.status == "dispatched")):
        sh.status, sh.delivered_at = "delivered", now
    for item in order.items:
        item.status = "delivered"


def admin_reprint(db: Session, order: Order, actor: User, quantity: int | None, reason: str) -> list[PrintJob]:
    """Replacement after delivery (damage, defect): new jobs from the same frozen print files."""
    if order.status != S.DELIVERED:
        raise HTTPException(status.HTTP_409_CONFLICT, "Only delivered orders can be reprinted this way")
    latest = {j.order_item_id: j for j in latest_jobs(db, order)}
    jobs = []
    for item in order.items:
        qty = min(quantity or item.quantity, item.quantity)
        prev = latest.get(item.id)
        job = PrintJob(order_item_id=item.id, operator_id=prev.operator_id if prev else None,
                       print_asset_id=item.print_asset_id, quantity=qty, reprint_of_id=prev.id if prev else None,
                       notes=f"Replacement: {reason}")
        db.add(job)
        item.status = "queued"
        jobs.append(job)
    transition(db, order, S.REPRINT, actor, f"Replacement: {reason}")
    return jobs


PAYABLE = {S.CREATED, S.PAYMENT_PENDING, S.PAYMENT_FAILED}


def customer_actions(order: Order) -> list[dict]:
    """Actions the customer (owner or company admin) may take now. The frontend renders exactly these."""
    acts = []
    if order.status in PAYABLE:
        acts.append({"action": "pay", "label": "Pay now" if order.status != S.PAYMENT_FAILED else "Retry payment"})
        acts.append({"action": "cancel", "label": "Cancel order", "destructive": True})
    if order.status == S.DISPATCHED:
        acts.append({"action": "confirm_delivery", "label": "I have received my cards"})
    if order.status == S.DELIVERED:
        acts.append({"action": "request_reprint", "label": "Report a problem / request replacement"})
    if order.payment_status in ("paid", "partially_refunded", "refunded"):
        acts.append({"action": "invoice", "label": "Download invoice"})
    return acts


def tracking(db: Session, order: Order) -> dict:
    steps = [S.PAID, S.DESIGN_APPROVED, S.QUEUED, S.PRINTING, S.QC, S.PACKED, S.DISPATCHED, S.DELIVERED]
    reached = {h.new_status: h.created_at for h in order.history}
    return {"order_number": order.order_number, "status": order.status,
            "steps": [{"status": st, "at": reached.get(st), "done": st in reached} for st in steps],
            "shipments": [{"courier": sh.courier, "tracking_number": sh.tracking_number, "tracking_url": sh.tracking_url,
                           "status": sh.status, "dispatched_at": sh.dispatched_at,
                           "estimated_delivery": sh.estimated_delivery, "delivered_at": sh.delivered_at}
                          for sh in db.scalars(select(Shipment).where(Shipment.order_id == order.id))]}


def authorize_corporate_credit(db: Session, order: Order, actor: User, reason: str) -> None:
    """SRS FR-09 exception: an admin lets an approved company's unpaid order into production on agreed credit
    terms (invoiced offline). Audited; never available to individual orders; designs must still be approved."""
    from app.models import CardDesign, Company, CompanyStatus, ReviewStatus

    if not order.company_id:
        raise HTTPException(status.HTTP_409_CONFLICT, "Credit terms are only available for company orders")
    co = db.get(Company, order.company_id)
    if not co or co.status != CompanyStatus.APPROVED:
        raise HTTPException(status.HTTP_409_CONFLICT, "The company is not verified")
    if order.status not in PAYABLE:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Order is {order.status}")
    for it in order.items:
        d = db.get(CardDesign, it.design_id)
        if not d or d.status != ReviewStatus.APPROVED or d.version != it.design_version:
            raise HTTPException(status.HTTP_409_CONFLICT, "A design in this order is no longer approved")
    order.payment_status = "credit_authorized"
    transition(db, order, S.DESIGN_APPROVED, actor, f"Corporate credit authorized: {reason}", system=True)
    audit(db, actor, "order.corporate_credit", "order", order.id, reason=reason, total=order.total_paise)
