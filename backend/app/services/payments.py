"""Payment gateway adapters.

`razorpay` talks to the Razorpay REST API (test or live keys). `mock` is a local development stand-in
that follows the same contract (order -> payment id + HMAC signature -> server-side fetch) so the
verification code path is exercised without credentials. `mock` is refused in production.
"""
import hashlib
import hmac
import secrets
from dataclasses import dataclass
from threading import Lock

import httpx

from app.core.config import get_settings


class PaymentError(Exception):
    pass


@dataclass
class GatewayOrder:
    provider_order_id: str
    amount_paise: int
    currency: str
    raw: dict


@dataclass
class GatewayPayment:
    payment_id: str
    order_id: str
    amount_paise: int
    currency: str
    status: str  # created | authorized | captured | failed | refunded
    raw: dict


@dataclass
class GatewayRefund:
    refund_id: str
    payment_id: str
    amount_paise: int
    status: str  # pending | processed | failed
    raw: dict


def _payment(d: dict) -> GatewayPayment:
    return GatewayPayment(d["id"], d.get("order_id") or "", int(d["amount"]), d["currency"], d["status"], d)


def _refund(d: dict) -> GatewayRefund:
    return GatewayRefund(d["id"], d.get("payment_id") or "", int(d["amount"]), d.get("status") or "pending", d)


def _hmac_hex(secret: str, msg: bytes) -> str:
    return hmac.new(secret.encode(), msg, hashlib.sha256).hexdigest()


class RazorpayGateway:
    name = "razorpay"
    simulated = False

    def __init__(self, key_id: str, key_secret: str, webhook_secret: str, api_base: str):
        self.key_id, self._secret, self._webhook_secret, self._base = key_id, key_secret, webhook_secret, api_base

    def _client(self) -> httpx.Client:
        return httpx.Client(base_url=self._base, auth=(self.key_id, self._secret), timeout=15)

    def _call(self, method: str, path: str, what: str, **kw) -> dict:
        """One API call. Network errors and 4xx/5xx become PaymentError (never leaking the response body)."""
        try:
            with self._client() as c:
                r = c.request(method, path, **kw)
        except httpx.HTTPError as e:
            raise PaymentError(f"Razorpay {what} failed (network error)") from e
        if r.status_code >= 400:
            raise PaymentError(f"Razorpay {what} failed ({r.status_code})")
        return r.json()

    def create_order(self, amount_paise: int, currency: str, receipt: str, notes: dict) -> GatewayOrder:
        d = self._call("POST", "/orders", "order creation", json={
            "amount": amount_paise, "currency": currency, "receipt": receipt[:40], "notes": notes})
        return GatewayOrder(d["id"], int(d["amount"]), d["currency"], d)

    def fetch_order_payments(self, provider_order_id: str) -> list[GatewayPayment]:
        """Every payment attempt on a gateway order (used to recover payments whose callback never arrived)."""
        d = self._call("GET", f"/orders/{provider_order_id}/payments", "order payments lookup")
        return [_payment(x) for x in d.get("items", [])]

    def fetch_refund(self, payment_id: str, refund_id: str) -> GatewayRefund:
        return _refund(self._call("GET", f"/payments/{payment_id}/refunds/{refund_id}", "refund lookup"))

    def verify_signature(self, provider_order_id: str, payment_id: str, signature: str) -> bool:
        expected = _hmac_hex(self._secret, f"{provider_order_id}|{payment_id}".encode())
        return hmac.compare_digest(expected, signature or "")

    def verify_webhook(self, body: bytes, signature: str) -> bool:
        if not self._webhook_secret:
            return False
        return hmac.compare_digest(_hmac_hex(self._webhook_secret, body), signature or "")

    def fetch_payment(self, payment_id: str) -> GatewayPayment:
        return _payment(self._call("GET", f"/payments/{payment_id}", "payment lookup"))

    def refund(self, payment_id: str, amount_paise: int, notes: dict) -> dict:
        return self._call("POST", f"/payments/{payment_id}/refund", "refund",
                          json={"amount": amount_paise, "notes": notes})

    def capture(self, payment_id: str, amount_paise: int, currency: str) -> GatewayPayment:
        return _payment(self._call("POST", f"/payments/{payment_id}/capture", "capture",
                                   json={"amount": amount_paise, "currency": currency}))


class MockGateway:
    """In-process fake. State lives in memory: restart the server and pending mock payments are forgotten."""

    name = "mock"
    key_id = "rzp_test_mock"
    simulated = True  # payments through this adapter are never real money

    def __init__(self, secret: str):
        self._secret = "mock-gateway:" + secret
        self._orders: dict[str, GatewayOrder] = {}
        self._payments: dict[str, GatewayPayment] = {}
        self._refunds: dict[str, GatewayRefund] = {}
        self._lock = Lock()

    def create_order(self, amount_paise: int, currency: str, receipt: str, notes: dict) -> GatewayOrder:
        oid = "order_mock_" + secrets.token_hex(7)
        o = GatewayOrder(oid, amount_paise, currency, {"id": oid, "receipt": receipt, "notes": notes})
        with self._lock:
            self._orders[oid] = o
        return o

    def simulate_checkout(self, provider_order_id: str, succeed: bool) -> tuple[str, str]:
        """What the Razorpay checkout widget would hand back to the browser."""
        with self._lock:
            o = self._orders.get(provider_order_id)
            if not o:
                raise PaymentError("Unknown mock order (server restarted?) - create a new payment")
            pid = "pay_mock_" + secrets.token_hex(7)
            self._payments[pid] = GatewayPayment(pid, o.provider_order_id, o.amount_paise, o.currency,
                                                 "captured" if succeed else "failed", {})
        sig = _hmac_hex(self._secret, f"{provider_order_id}|{pid}".encode())
        return pid, sig

    def verify_signature(self, provider_order_id: str, payment_id: str, signature: str) -> bool:
        expected = _hmac_hex(self._secret, f"{provider_order_id}|{payment_id}".encode())
        return hmac.compare_digest(expected, signature or "")

    def sign_webhook(self, body: bytes) -> str:
        return _hmac_hex(self._secret, body)

    def verify_webhook(self, body: bytes, signature: str) -> bool:
        return hmac.compare_digest(self.sign_webhook(body), signature or "")

    def fetch_payment(self, payment_id: str) -> GatewayPayment:
        with self._lock:
            p = self._payments.get(payment_id)
        if not p:
            raise PaymentError("Unknown payment")
        return p

    def capture(self, payment_id: str, amount_paise: int, currency: str) -> GatewayPayment:
        p = self.fetch_payment(payment_id)
        if p.status == "authorized":
            p.status = "captured"
        return p

    def refund(self, payment_id: str, amount_paise: int, notes: dict) -> dict:
        self.fetch_payment(payment_id)
        rid = "rfnd_mock_" + secrets.token_hex(7)
        with self._lock:
            self._refunds[rid] = GatewayRefund(rid, payment_id, amount_paise, "processed", {})
        return {"id": rid, "amount": amount_paise, "status": "processed"}

    def fetch_order_payments(self, provider_order_id: str) -> list[GatewayPayment]:
        with self._lock:
            return [p for p in self._payments.values() if p.order_id == provider_order_id]

    def fetch_refund(self, payment_id: str, refund_id: str) -> GatewayRefund:
        with self._lock:
            r = self._refunds.get(refund_id)
        if not r:
            raise PaymentError("Unknown refund")
        return r

    def add_payment(self, provider_order_id: str, status: str) -> str:
        """Test/dev helper: a payment attempt made on the gateway without the browser callback reaching us."""
        with self._lock:
            o = self._orders[provider_order_id]
            pid = "pay_mock_" + secrets.token_hex(7)
            self._payments[pid] = GatewayPayment(pid, provider_order_id, o.amount_paise, o.currency, status, {})
        return pid


_gateway = None


def get_gateway():
    global _gateway
    if _gateway is None:
        s = get_settings()
        if s.payment_provider == "razorpay":
            _gateway = RazorpayGateway(s.razorpay_key_id, s.razorpay_key_secret, s.razorpay_webhook_secret,
                                       s.razorpay_api_base)
        else:
            if s.is_production:
                raise RuntimeError("Mock payment gateway is disabled in production")
            _gateway = MockGateway(s.secret_key)
    return _gateway


def reset_gateway() -> None:
    global _gateway
    _gateway = None
