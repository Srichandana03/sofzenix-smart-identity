"use client";

import { CreditCard, RefreshCw } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { SimulatedBanner } from "@/components/app/common";
import { Button } from "@/components/ui/button";
import { api, errorMessage } from "@/lib/api";
import { money } from "@/lib/format";
import type { CheckoutParams, OrderDetail } from "@/lib/types";

type RazorpayResponse = { razorpay_order_id: string; razorpay_payment_id: string; razorpay_signature: string };
type RazorpayCtor = new (opts: Record<string, unknown>) => { open: () => void; on: (ev: string, cb: (r: unknown) => void) => void };

function loadRazorpay(): Promise<RazorpayCtor> {
  const w = window as unknown as { Razorpay?: RazorpayCtor };
  if (w.Razorpay) return Promise.resolve(w.Razorpay);
  return new Promise((resolve, reject) => {
    const s = document.createElement("script");
    s.src = "https://checkout.razorpay.com/v1/checkout.js";
    s.onload = () => (w.Razorpay ? resolve(w.Razorpay) : reject(new Error("Razorpay failed to load")));
    s.onerror = () => reject(new Error("Could not load the payment window. Check your connection."));
    document.body.appendChild(s);
  });
}

/**
 * Starts checkout for an order. Success is only reported after the backend verifies the payment
 * (signature + server-side fetch of amount/currency/status) — the browser callback alone is never trusted.
 */
export function PayButton({ orderId, onDone }: { orderId: string; onDone: (o: OrderDetail) => void }) {
  const [params, setParams] = useState<CheckoutParams | null>(null);
  const [busy, setBusy] = useState(false);

  const verify = async (r: RazorpayResponse) => {
    try {
      const o = await api.post<OrderDetail>("/payments/verify", r);
      toast.success("Payment verified");
      onDone(o);
    } catch (e) {
      toast.error(errorMessage(e));
      onDone(await api.get<OrderDetail>(`/orders/${orderId}`));
    }
  };

  const cancelled = async (gatewayOrderId: string) => {
    try {
      const o = await api.post<OrderDetail>(`/payments/${gatewayOrderId}/cancel`);
      if (o.payment_status === "paid") toast.success("Your payment was received.");
      onDone(o);
    } catch (e) {
      toast.error(errorMessage(e));
    } finally {
      setBusy(false);
    }
  };

  const start = async () => {
    setBusy(true);
    try {
      const p = await api.post<CheckoutParams>("/payments/create-order", { order_id: orderId });
      setParams(p);
      if (p.gateway === "razorpay") {
        const Razorpay = await loadRazorpay();
        const rz = new Razorpay({
          key: p.key_id, amount: p.amount_paise, currency: p.currency, order_id: p.gateway_order_id,
          name: "Sofzenix", description: `Order ${p.order_number}`, prefill: p.prefill, theme: { color: "#111827" },
          handler: (r: RazorpayResponse) => void verify(r),
          // Closing the window: the server re-checks with Razorpay first, so a payment that did go through is kept.
          modal: { ondismiss: () => void cancelled(p.gateway_order_id) },
        });
        rz.on("payment.failed", () => toast.error("That payment attempt failed. You can try again in the same window."));
        rz.open();
      }
    } catch (e) {
      toast.error(errorMessage(e));
    } finally {
      setBusy(false);
    }
  };

  const simulate = async (succeed: boolean) => {
    if (!params) return;
    setBusy(true);
    try {
      const r = await api.post<RazorpayResponse>(`/payments/${params.gateway_order_id}/simulate`, { succeed });
      await verify(r);
    } catch (e) {
      toast.error(errorMessage(e));
    } finally {
      setBusy(false);
    }
  };

  if (params?.gateway === "mock") {
    return (
      <div className="space-y-3">
        <SimulatedBanner />
        <p className="text-sm">Amount due: <strong>{money(params.amount_paise, params.currency)}</strong> · {params.order_number}</p>
        <div className="flex flex-wrap gap-2">
          <Button disabled={busy} onClick={() => simulate(true)}>Simulate successful payment</Button>
          <Button disabled={busy} variant="outline" onClick={() => simulate(false)}>Simulate failed payment</Button>
        </div>
      </div>
    );
  }
  return (
    <div className="flex flex-wrap gap-2">
      <Button disabled={busy} onClick={start}>
        <CreditCard /> {busy ? "Opening payment…" : "Pay now"}
      </Button>
      <CheckPaymentButton orderId={orderId} onDone={onDone} />
    </div>
  );
}

/** "I paid but this still says pending": asks the backend to re-check the order's payments with the gateway. */
export function CheckPaymentButton({ orderId, onDone }: { orderId: string; onDone: (o: OrderDetail) => void }) {
  const [busy, setBusy] = useState(false);
  return (
    <Button variant="outline" disabled={busy} onClick={async () => {
      setBusy(true);
      try {
        const o = await api.post<OrderDetail>(`/orders/${orderId}/payment-status`);
        toast[o.payment_status === "paid" ? "success" : "info"](
          o.payment_status === "paid" ? "Payment confirmed." : "No completed payment found yet. If money was deducted, it is refunded automatically by your bank if the payment did not complete.");
        onDone(o);
      } catch (e) {
        toast.error(errorMessage(e));
      } finally {
        setBusy(false);
      }
    }}>
      <RefreshCw /> {busy ? "Checking…" : "I've paid: check status"}
    </Button>
  );
}
