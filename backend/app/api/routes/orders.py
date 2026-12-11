"""Customer orders, server-side quotes, checkout and payment verification (FR-09/FR-10)."""
import json
import logging
import uuid

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.deps import Principal, get_principal, require_admin, require_verified
from app.db.session import get_db
from app.models import (
    Address,
    CardDesign,
    CardTemplate,
    Invoice,
    MediaAsset,
    Order,
    OrderItem,
    OrderStatus,
    OrderStatusHistory,
    Payment,
    PaymentStatus,
    Product,
    Profile,
    Refund,
    ReviewStatus,
    Role,
    RoleName,
    Shipment,
    User,
    UserRole,
    WebhookEvent,
)
from app.schemas import Phone
from app.services import orders as svc
from app.services import storage
from app.services.access import get_managed_profile
from app.services.audit import audit
from app.services.notify import notify
from app.services.payments import MockGateway, PaymentError, get_gateway
from app.services.pricing import DEFAULT_COMMERCE, get_setting, quote

log = logging.getLogger("sofzenix.orders")
router = APIRouter(tags=["orders"])


class Line(BaseModel):
    design_id: uuid.UUID
    product_id: uuid.UUID
    quantity: int = Field(ge=1, le=1000)


class AddressIn(BaseModel):
    recipient: str = Field(min_length=2, max_length=200)
    phone: Phone
    line1: str = Field(min_length=3, max_length=300)
    line2: str | None = Field(None, max_length=300)
    city: str = Field(min_length=2, max_length=120)
    state: str = Field(min_length=2, max_length=120)
    postal_code: str = Field(pattern=r"^[1-9][0-9]{5}$")
    country: str = Field("IN", pattern=r"^IN$")
    is_default: bool = False


class QuoteIn(BaseModel):
    items: list[Line] = Field(min_length=1, max_length=50)


class OrderIn(QuoteIn):
    address_id: uuid.UUID | None = None
    address: AddressIn | None = None
    notes: str | None = Field(None, max_length=1000)


class VerifyIn(BaseModel):
    razorpay_order_id: str
    razorpay_payment_id: str
    razorpay_signature: str


class SimulateIn(BaseModel):
    succeed: bool = True


class CancelIn(BaseModel):
    reason: str | None = Field(None, max_length=500)


# ------------------------------------------------------------------ helpers
def _lines(db: Session, items: list[Line], p: Principal) -> list[tuple[CardDesign, Product, int]]:
    out = []
    max_qty = get_setting(db, "commerce", DEFAULT_COMMERCE)["max_qty_per_item"]
    for it in items:
        d = db.get(CardDesign, it.design_id)
        if not d:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown design")
        get_managed_profile(db, d.profile_id, p)
        if d.status != ReviewStatus.APPROVED or not d.approved_layout:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"Design '{d.name}' is not approved for printing")
        prod = db.get(Product, it.product_id)
        if not prod or not prod.active:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Product not available")
        if it.quantity > max_qty:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"At most {max_qty} cards per item")
        out.append((d, prod, it.quantity))
    return out


def _can_see(p: Principal, o: Order) -> bool:
    return p.is_admin or o.user_id == p.id or (o.company_id is not None and p.manages_company(o.company_id))


def get_order(db: Session, order_id, p: Principal) -> Order:
    o = db.get(Order, order_id)
    if not o or not _can_see(p, o):
        raise HTTPException(404, "Order not found")
    return o


def order_out(db: Session, o: Order, *, full: bool = False) -> dict:
    out = {"id": str(o.id), "order_number": o.order_number, "status": o.status, "payment_status": o.payment_status,
           "subtotal_paise": o.subtotal_paise, "discount_paise": o.discount_paise, "tax_paise": o.tax_paise,
           "shipping_paise": o.shipping_paise, "total_paise": o.total_paise, "currency": o.currency,
           "company_id": str(o.company_id) if o.company_id else None, "created_at": o.created_at,
           "paid_at": o.paid_at, "item_count": sum(i.quantity for i in o.items),
           "simulated_payment": any(pm.is_simulated for pm in o.payments)}
    if full:
        inv = db.scalar(select(Invoice).where(Invoice.order_id == o.id))
        out.update(
            shipping=o.shipping, customer_notes=o.customer_notes, cancel_reason=o.cancel_reason,
            customer={"id": str(o.user.id), "name": o.user.name, "email": o.user.email},
            items=[{"id": str(i.id), "design_id": str(i.design_id), "profile_id": str(i.profile_id),
                    "design_version": i.design_version, "template": i.design_snapshot.get("template"),
                    "orientation": i.design_snapshot.get("orientation"), "finish": i.finish, "quantity": i.quantity,
                    "unit_price_paise": i.unit_price_paise, "list_price_paise": i.list_price_paise,
                    "total_paise": i.total_paise, "status": i.status} for i in o.items],
            payments=[{"id": str(pm.id), "gateway": pm.gateway, "is_simulated": pm.is_simulated,
                       "gateway_order_id": pm.gateway_order_id, "gateway_payment_id": pm.gateway_payment_id,
                       "amount_paise": pm.amount_paise, "refunded_paise": pm.refunded_paise, "status": pm.status,
                       "method": pm.method, "paid_at": pm.paid_at} for pm in o.payments],
            history=[{"old_status": h.old_status, "new_status": h.new_status, "remarks": h.remarks,
                      "created_at": h.created_at} for h in o.history],
            shipments=[{"courier": s.courier, "tracking_number": s.tracking_number, "tracking_url": s.tracking_url,
                        "status": s.status, "dispatched_at": s.dispatched_at, "delivered_at": s.delivered_at,
                        "estimated_delivery": s.estimated_delivery}
                       for s in db.scalars(select(Shipment).where(Shipment.order_id == o.id))],
            invoice={"number": inv.invoice_number, "issued_at": inv.issued_at} if inv else None,
            actions=svc.customer_actions(o))
    return out


# ------------------------------------------------------------------ catalogue & addresses
@router.get("/products")
def products(db: Session = Depends(get_db)):
    return [{"id": str(x.id), "sku": x.sku, "name": x.name, "material": x.material, "finish": x.finish,
             "price_paise": x.price_paise, "tiers": x.tiers}
            for x in db.scalars(select(Product).where(Product.active.is_(True)).order_by(Product.price_paise))]


def address_out(a: Address) -> dict:
    return {"id": str(a.id), "recipient": a.recipient, "phone": a.phone, "line1": a.line1, "line2": a.line2,
            "city": a.city, "state": a.state, "postal_code": a.postal_code, "country": a.country,
            "is_default": a.is_default}


@router.get("/addresses")
def addresses(p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    return [address_out(a) for a in db.scalars(select(Address).where(Address.user_id == p.id)
                                               .order_by(Address.is_default.desc(), Address.created_at))]


@router.post("/addresses", status_code=201)
def add_address(body: AddressIn, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    if body.is_default:
        for a in db.scalars(select(Address).where(Address.user_id == p.id)):
            a.is_default = False
    a = Address(user_id=p.id, **body.model_dump())
    db.add(a)
    db.commit()
    return address_out(a)


@router.delete("/addresses/{address_id}", status_code=204)
def delete_address(address_id: uuid.UUID, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    a = db.get(Address, address_id)
    if not a or a.user_id != p.id:
        raise HTTPException(404, "Address not found")
    db.delete(a)
    db.commit()


# ------------------------------------------------------------------ orders
@router.post("/orders/quote")
def order_quote(body: QuoteIn, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    return quote(db, [(prod, qty) for _, prod, qty in _lines(db, body.items, p)])


@router.post("/orders", status_code=201)
def create_order(body: OrderIn, p: Principal = Depends(require_verified), db: Session = Depends(get_db)):
    lines = _lines(db, body.items, p)
    if body.address_id:
        a = db.get(Address, body.address_id)
        if not a or a.user_id != p.id:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown address")
        ship = address_out(a)
    elif body.address:
        ship = body.address.model_dump(exclude={"is_default"})
    else:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "A shipping address is required")
    ship.pop("id", None)
    ship.pop("is_default", None)
    q = quote(db, [(prod, qty) for _, prod, qty in lines])
    company_id = None
    if p.is_company_admin and all(db.get(Profile, d.profile_id).company_id == p.company_id for d, _, _ in lines):
        company_id = p.company_id  # bulk/company order, visible to company admins
    o = Order(order_number=svc.new_order_number(), user_id=p.id, company_id=company_id, shipping=ship,
              subtotal_paise=q["subtotal_paise"], discount_paise=q["discount_paise"], tax_paise=q["tax_paise"],
              shipping_paise=q["shipping_paise"], total_paise=q["total_paise"], currency=q["currency"],
              customer_notes=body.notes)
    db.add(o)
    db.flush()
    for (d, prod, qty), ql in zip(lines, q["lines"], strict=True):
        tmpl = db.get(CardTemplate, d.template_version.template_id)
        snapshot = {**d.approved_layout, "template": tmpl.code}
        db.add(OrderItem(order_id=o.id, profile_id=d.profile_id, design_id=d.id, design_version=d.version,
                         design_snapshot=snapshot, product_id=prod.id, finish=prod.finish, quantity=qty,
                         unit_price_paise=ql["unit_price_paise"], list_price_paise=ql["list_price_paise"],
                         total_paise=ql["total_paise"]))
    db.add(OrderStatusHistory(order_id=o.id, old_status=None, new_status=OrderStatus.CREATED, actor_id=p.id))
    audit(db, p.user, "order.create", "order", o.id, total=o.total_paise)
    db.commit()
    db.refresh(o)
    return order_out(db, o, full=True)


@router.get("/orders")
def list_orders(scope: str = "mine", p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    q = select(Order).order_by(Order.created_at.desc()).limit(200)
    if scope == "company":
        if not p.is_company_admin:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Company administrator access required")
        q = q.where(Order.company_id == p.company_id)
    else:
        q = q.where(Order.user_id == p.id)
    return [order_out(db, o) for o in db.scalars(q).unique()]


@router.get("/orders/{order_id}")
def read_order(order_id: uuid.UUID, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    return order_out(db, get_order(db, order_id, p), full=True)


@router.post("/orders/{order_id}/cancel")
def cancel_order(order_id: uuid.UUID, body: CancelIn, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    o = get_order(db, order_id, p)
    svc.cancel(db, o, p.user, body.reason, by_admin=False)
    db.commit()
    return order_out(db, o, full=True)


@router.get("/orders/{order_id}/tracking")
def order_tracking(order_id: uuid.UUID, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    return svc.tracking(db, get_order(db, order_id, p))


class DeliveryIn(BaseModel):
    remarks: str | None = Field(None, max_length=500)


@router.post("/orders/{order_id}/confirm-delivery")
def confirm_delivery(order_id: uuid.UUID, body: DeliveryIn, p: Principal = Depends(get_principal),
                     db: Session = Depends(get_db)):
    """Customer confirms receipt of a dispatched order."""
    o = get_order(db, order_id, p)
    if o.status != OrderStatus.DISPATCHED:
        raise HTTPException(status.HTTP_409_CONFLICT, "Only dispatched orders can be confirmed as delivered")
    svc.mark_delivered(db, o, p.user, body.remarks or "Delivery confirmed by customer")
    db.commit()
    return order_out(db, o, full=True)


class ReprintRequestIn(BaseModel):
    reason: str = Field(min_length=10, max_length=1000)


@router.post("/orders/{order_id}/reprint-request", status_code=202)
def reprint_request(order_id: uuid.UUID, body: ReprintRequestIn, p: Principal = Depends(get_principal),
                    db: Session = Depends(get_db)):
    """Customer reports damaged/defective cards. Sofzenix admins are notified and decide on a replacement."""
    o = get_order(db, order_id, p)
    if o.status != OrderStatus.DELIVERED:
        raise HTTPException(status.HTTP_409_CONFLICT, "Replacements can be requested after delivery")
    db.add(OrderStatusHistory(order_id=o.id, old_status=o.status, new_status=o.status, actor_id=p.id,
                              remarks=f"Customer requested replacement: {body.reason}"))
    for admin in db.scalars(select(User).join(UserRole).join(Role).where(Role.name == RoleName.ADMIN)):
        notify(db, admin, f"Replacement requested: {o.order_number}", body.reason, "order",
               f"/admin/orders/{o.id}", email=False)
    audit(db, p.user, "order.reprint_requested", "order", o.id, reason=body.reason)
    db.commit()
    return {"status": "received"}


@router.get("/orders/{order_id}/invoice")
def invoice(order_id: uuid.UUID, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    o = get_order(db, order_id, p)
    inv = db.scalar(select(Invoice).where(Invoice.order_id == o.id))
    if not inv or not inv.pdf_asset_id:
        raise HTTPException(404, "Invoice is issued after payment")
    a = db.get(MediaAsset, inv.pdf_asset_id)
    return Response(storage.read_bytes(a.storage_key), media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{inv.invoice_number}.pdf"'})


# ------------------------------------------------------------------ payments
@router.post("/payments/create-order")
def create_payment(body: dict, p: Principal = Depends(require_verified), db: Session = Depends(get_db)):
    """Create (or reuse) a gateway order for the server-computed total. Returns checkout parameters."""
    try:
        order_id = uuid.UUID(str(body.get("order_id")))
    except ValueError as e:
        raise HTTPException(422, "order_id required") from e
    o = get_order(db, order_id, p)
    if o.status not in (OrderStatus.CREATED, OrderStatus.PAYMENT_PENDING, OrderStatus.PAYMENT_FAILED):
        raise HTTPException(status.HTTP_409_CONFLICT, f"Order is {o.status}")
    for it in o.items:  # design must still be the approved version that was snapshotted (privacy may have changed)
        d = db.get(CardDesign, it.design_id)
        if not d or d.status != ReviewStatus.APPROVED or d.version != it.design_version:
            raise HTTPException(status.HTTP_409_CONFLICT, "A card design in this order changed after ordering "
                                "(for example after a privacy change). Please cancel this order and order again.")
    gw = get_gateway()
    pay = next((x for x in o.payments if x.status == PaymentStatus.CREATED and x.amount_paise == o.total_paise), None)
    if not pay:
        try:
            go = gw.create_order(o.total_paise, o.currency, o.order_number, {"order_id": str(o.id)})
        except PaymentError as e:
            raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(e)) from e
        if go.amount_paise != o.total_paise or go.currency != o.currency:
            raise HTTPException(status.HTTP_502_BAD_GATEWAY, "Gateway returned a different amount")
        pay = Payment(order_id=o.id, gateway=gw.name, is_simulated=gw.simulated, gateway_order_id=go.provider_order_id,
                      amount_paise=o.total_paise, currency=o.currency)
        db.add(pay)
    if o.status in (OrderStatus.CREATED, OrderStatus.PAYMENT_FAILED):
        svc.transition(db, o, OrderStatus.PAYMENT_PENDING, p.user, "Checkout started", system=True)
    db.commit()
    return {"gateway": gw.name, "simulated": gw.simulated, "key_id": gw.key_id, "gateway_order_id": pay.gateway_order_id,
            "amount_paise": pay.amount_paise, "currency": pay.currency, "order_number": o.order_number,
            "prefill": {"name": p.user.name, "email": p.user.email, "contact": o.shipping.get("phone")}}


@router.post("/payments/verify")
def verify_payment(body: VerifyIn, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    """Checkout callback. Signature check, then independent server-side fetch of the payment."""
    pay = db.scalar(select(Payment).where(Payment.gateway_order_id == body.razorpay_order_id))
    if not pay:
        raise HTTPException(404, "Payment not found")
    get_order(db, pay.order_id, p)
    if not get_gateway().verify_signature(body.razorpay_order_id, body.razorpay_payment_id, body.razorpay_signature):
        audit(db, p.user, "payment.bad_signature", "payment", pay.id)
        db.commit()
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Payment signature is invalid")
    svc.confirm_payment(db, pay, body.razorpay_payment_id, None, p.user, "checkout")
    return order_out(db, db.get(Order, pay.order_id), full=True)


@router.post("/payments/{gateway_order_id}/cancel")
def cancel_payment(gateway_order_id: str, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    """The customer closed the checkout window. Ask the gateway first (the payment may have gone through anyway);
    only an attempt that really did not complete is marked failed, so the order can be paid again."""
    pay = db.scalar(select(Payment).where(Payment.gateway_order_id == gateway_order_id))
    if not pay:
        raise HTTPException(404, "Payment not found")
    o = get_order(db, pay.order_id, p)
    if svc.reconcile_payment(db, pay, p.user, "cancel") == "pending" and pay.status == PaymentStatus.CREATED:
        pay.status, pay.failure_reason = PaymentStatus.FAILED, "Checkout closed by the customer"
        if o.status == OrderStatus.PAYMENT_PENDING:
            svc.transition(db, o, OrderStatus.PAYMENT_FAILED, p.user, "Checkout cancelled", system=True)
        audit(db, p.user, "payment.cancelled", "payment", pay.id)
        db.commit()
    return order_out(db, db.get(Order, pay.order_id), full=True)


@router.post("/orders/{order_id}/payment-status")
def refresh_payment_status(order_id: uuid.UUID, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    """'I paid but the page says pending': re-check this order's open payments with the gateway."""
    o = get_order(db, order_id, p)
    for pay in list(o.payments):
        if pay.status in (PaymentStatus.CREATED, PaymentStatus.FAILED):
            svc.reconcile_payment(db, pay, p.user, "customer-check")
    db.refresh(o)
    return order_out(db, o, full=True)


@router.post("/payments/reconcile")
def reconcile_payments(older_than_minutes: int = 10, p: Principal = Depends(require_admin),
                       db: Session = Depends(get_db)):
    """Admin: recover payments stuck in 'created' and sync pending refunds with the gateway (also run by cron)."""
    out = svc.reconcile_all(db, max(0, min(older_than_minutes, 10080)))
    audit(db, p.user, "payment.reconcile", "payment", None, **{k: str(v) for k, v in out.items()})
    db.commit()
    return out


@router.post("/payments/{gateway_order_id}/simulate")
def simulate_payment(gateway_order_id: str, body: SimulateIn, p: Principal = Depends(get_principal),
                     db: Session = Depends(get_db)):
    """Development only: plays the checkout widget for the mock gateway. Marked simulated everywhere."""
    gw = get_gateway()
    if not isinstance(gw, MockGateway):
        raise HTTPException(404, "Not available")
    pay = db.scalar(select(Payment).where(Payment.gateway_order_id == gateway_order_id))
    if not pay:
        raise HTTPException(404, "Payment not found")
    get_order(db, pay.order_id, p)
    try:
        pid, sig = gw.simulate_checkout(gateway_order_id, body.succeed)
    except PaymentError as e:
        raise HTTPException(status.HTTP_409_CONFLICT, str(e)) from e
    return {"razorpay_order_id": gateway_order_id, "razorpay_payment_id": pid, "razorpay_signature": sig}


@router.post("/payments/webhook")
async def webhook(request: Request, x_razorpay_signature: str = Header(""), x_razorpay_event_id: str = Header(""),
                  db: Session = Depends(get_db)):
    """Gateway webhook: signature verified over the raw body, events de-duplicated by event id."""
    body = await request.body()
    gw = get_gateway()
    if not gw.verify_webhook(body, x_razorpay_signature):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid signature")
    try:
        event = json.loads(body)
    except ValueError as e:
        raise HTTPException(400, "Invalid JSON") from e
    event_id = x_razorpay_event_id or event.get("id") or ""
    if not event_id:
        raise HTTPException(400, "Missing event id")
    ev = WebhookEvent(gateway=gw.name, event_id=event_id, event_type=event.get("event", "?"), payload=event)
    db.add(ev)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        return {"status": "duplicate"}
    entity = ((event.get("payload") or {}).get("payment") or {}).get("entity") or {}
    refund_entity = ((event.get("payload") or {}).get("refund") or {}).get("entity") or {}
    result = "ignored"
    if event.get("event", "").startswith("refund.") and refund_entity.get("id"):
        r = db.scalar(select(Refund).where(Refund.gateway_refund_id == refund_entity["id"]))
        if r:
            new = {"refund.processed": "processed", "refund.failed": "failed"}.get(event["event"])
            result = "processed" if new and svc.apply_refund_status(db, r, new, "webhook") else "unchanged"
    elif event.get("event") in ("payment.captured", "payment.authorized", "order.paid") and entity.get("order_id"):
        pay = db.scalar(select(Payment).where(Payment.gateway_order_id == entity["order_id"]))
        if pay:
            try:
                svc.confirm_payment(db, pay, entity["id"], None, None, "webhook")
                result = "processed"
            except HTTPException as e:
                result = f"rejected:{e.status_code}"
    elif event.get("event") == "payment.failed" and entity.get("order_id"):
        pay = db.scalar(select(Payment).where(Payment.gateway_order_id == entity["order_id"]))
        if pay and pay.status == PaymentStatus.CREATED:
            pay.status, pay.failure_reason = PaymentStatus.FAILED, (entity.get("error_description") or "failed")[:300]
            o = db.get(Order, pay.order_id)
            if o.status == OrderStatus.PAYMENT_PENDING:
                svc.transition(db, o, OrderStatus.PAYMENT_FAILED, None, "Payment failed (webhook)", system=True)
            result = "processed"
    ev = db.scalar(select(WebhookEvent).where(WebhookEvent.event_id == event_id))
    ev.result = result
    db.commit()
    return {"status": result}
