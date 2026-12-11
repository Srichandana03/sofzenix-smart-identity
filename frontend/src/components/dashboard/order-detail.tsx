"use client";

import { Download, ExternalLink, Truck } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { toast } from "sonner";

import { ErrorState, Loading, SimulatedBanner, StatusBadge, useApi } from "@/components/app/common";
import { PayButton } from "@/components/dashboard/payment";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { api, download, errorMessage } from "@/lib/api";
import { date, humanize, money } from "@/lib/format";
import type { OrderDetail } from "@/lib/types";


export function OrderDetailView({ orderId, backHref = "/dashboard/orders" }: { orderId: string; backHref?: string }) {
  const { data: o, error, loading, reload, setData } = useApi(() => api.get<OrderDetail>(`/orders/${orderId}`), [orderId]);
  if (loading && !o) return <Loading />;
  if (error || !o) return <ErrorState error={error ?? "Not found"} retry={reload} />;
  // Permitted actions come from the backend state machine; the UI does not re-derive them.
  const can = (a: string) => (o.actions ?? []).some((x) => x.action === a);

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <Link href={backHref} className="text-sm text-muted-foreground hover:underline">← Orders</Link>
          <h1 className="text-2xl font-semibold">Order {o.order_number}</h1>
          <p className="mt-1 flex items-center gap-2 text-sm text-muted-foreground">
            Placed {date(o.created_at, true)} <StatusBadge status={o.status} /> <StatusBadge status={o.payment_status} />
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {can("invoice") && o.invoice && (
            <Button variant="outline" onClick={() => download(`/orders/${o.id}/invoice`, `${o.invoice!.number}.pdf`).catch((e) => toast.error(errorMessage(e)))}>
              <Download /> Invoice {o.invoice.number}
            </Button>
          )}
          {can("confirm_delivery") && (
            <Button onClick={async () => {
              if (!confirm("Confirm that you have received this order?")) return;
              try {
                setData(await api.post<OrderDetail>(`/orders/${o.id}/confirm-delivery`, {}));
                toast.success("Thanks — delivery confirmed");
              } catch (e) {
                toast.error(errorMessage(e));
              }
            }}>I have received my cards</Button>
          )}
          {can("request_reprint") && <ReprintRequest orderId={o.id} onSent={reload} />}
          {can("cancel") && (
            <Button variant="destructive" onClick={async () => {
              if (!confirm("Cancel this order?")) return;
              try {
                setData(await api.post<OrderDetail>(`/orders/${o.id}/cancel`, { reason: "Cancelled by customer" }));
                toast.success("Order cancelled");
              } catch (e) {
                toast.error(errorMessage(e));
              }
            }}>Cancel order</Button>
          )}
        </div>
      </div>

      {o.simulated_payment && <SimulatedBanner />}

      {can("pay") && (
        <Card>
          <CardHeader><CardTitle>{o.status === "payment_failed" ? "Payment failed — try again" : "Complete payment"}</CardTitle></CardHeader>
          <CardContent><PayButton orderId={o.id} onDone={setData} /></CardContent>
        </Card>
      )}

      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_320px]">
        <div className="space-y-6">
          <Card>
            <CardHeader><CardTitle>Items</CardTitle></CardHeader>
            <CardContent>
              <table className="w-full text-sm">
                <thead><tr className="text-left text-muted-foreground"><th className="py-2 font-medium">Card</th><th className="py-2 font-medium">Finish</th><th className="py-2 text-right font-medium">Qty</th><th className="py-2 text-right font-medium">Amount</th></tr></thead>
                <tbody className="divide-y">
                  {o.items.map((it) => (
                    <tr key={it.id}>
                      <td className="py-2">
                        <Link className="hover:underline" href={`/dashboard/designs/${it.design_id}`}>{humanize(it.template ?? "Design")}</Link>
                        <span className="block text-xs text-muted-foreground">design v{it.design_version} · {it.orientation} · {humanize(it.status)}</span>
                      </td>
                      <td className="py-2 capitalize">{it.finish}</td>
                      <td className="py-2 text-right">{it.quantity}</td>
                      <td className="py-2 text-right">{money(it.total_paise)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </CardContent>
          </Card>
          <Card>
            <CardHeader><CardTitle>Progress</CardTitle></CardHeader>
            <CardContent>
              <ol className="relative ml-2 border-l pl-5">
                {o.history.map((h, i) => (
                  <li key={i} className="mb-4 last:mb-0">
                    <span aria-hidden className={`absolute -left-[5px] mt-1.5 size-2.5 rounded-full ${i === o.history.length - 1 ? "bg-gold" : "bg-slate"}`} />
                    <p className="text-sm font-medium">{humanize(h.new_status)}</p>
                    <p className="text-xs text-muted-foreground">{date(h.created_at, true)}{h.remarks ? ` · ${h.remarks}` : ""}</p>
                  </li>
                ))}
              </ol>
            </CardContent>
          </Card>
          {o.shipments.length > 0 && (
            <Card>
              <CardHeader><CardTitle>Shipping</CardTitle></CardHeader>
              <CardContent className="space-y-2 text-sm">
                {o.shipments.map((s, i) => (
                  <div key={i} className="flex items-start gap-3 rounded-lg border p-3">
                    <Truck className="mt-0.5 size-4" aria-hidden />
                    <div className="flex-1">
                      <p className="font-medium">{s.courier} · {s.tracking_number} <StatusBadge status={s.status} /></p>
                      <p className="text-xs text-muted-foreground">
                        Dispatched {date(s.dispatched_at)}{s.estimated_delivery ? ` · ETA ${date(s.estimated_delivery)}` : ""}
                        {s.delivered_at ? ` · Delivered ${date(s.delivered_at)}` : ""}
                      </p>
                    </div>
                    {s.tracking_url && (
                      <a className="inline-flex items-center gap-1 text-sm underline" href={s.tracking_url} target="_blank" rel="noreferrer">
                        Track <ExternalLink className="size-3" aria-hidden />
                      </a>
                    )}
                  </div>
                ))}
              </CardContent>
            </Card>
          )}
        </div>
        <div className="space-y-6">
          <Card>
            <CardHeader><CardTitle>Summary</CardTitle></CardHeader>
            <CardContent>
              <dl className="space-y-1.5 text-sm">
                <div className="flex justify-between"><dt>Subtotal</dt><dd>{money(o.subtotal_paise)}</dd></div>
                {o.discount_paise > 0 && <div className="flex justify-between text-success"><dt>Bulk discount</dt><dd>−{money(o.discount_paise)}</dd></div>}
                <div className="flex justify-between"><dt>Shipping</dt><dd>{o.shipping_paise ? money(o.shipping_paise) : "Free"}</dd></div>
                <div className="flex justify-between"><dt>GST</dt><dd>{money(o.tax_paise)}</dd></div>
                <div className="flex justify-between border-t pt-1.5 font-semibold"><dt>Total</dt><dd>{money(o.total_paise)}</dd></div>
              </dl>
            </CardContent>
          </Card>
          <Card>
            <CardHeader><CardTitle>Ship to</CardTitle></CardHeader>
            <CardContent className="text-sm">
              <address className="not-italic">
                {o.shipping.recipient}<br />{o.shipping.line1}<br />{o.shipping.line2 && <>{o.shipping.line2}<br /></>}
                {o.shipping.city}, {o.shipping.state} {o.shipping.postal_code}<br />{o.shipping.phone}
              </address>
            </CardContent>
          </Card>
          {o.payments.length > 0 && (
            <Card>
              <CardHeader><CardTitle>Payments</CardTitle></CardHeader>
              <CardContent className="space-y-2 text-sm">
                {o.payments.map((p) => (
                  <div key={p.id} className="rounded-lg border p-2">
                    <p className="flex flex-wrap items-center gap-1.5">{money(p.amount_paise)} <StatusBadge status={p.status} />
                      {p.is_simulated && <span className="rounded bg-amber-100 px-1.5 text-xs text-amber-900">Simulated</span>}</p>
                    <p className="text-xs text-muted-foreground">{p.gateway} · {p.gateway_payment_id ?? p.gateway_order_id}{p.paid_at ? ` · ${date(p.paid_at, true)}` : ""}</p>
                    {p.refunded_paise > 0 && <p className="text-xs">Refunded {money(p.refunded_paise)}</p>}
                  </div>
                ))}
              </CardContent>
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}

function ReprintRequest({ orderId, onSent }: { orderId: string; onSent: () => void }) {
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  if (!open) return <Button variant="outline" onClick={() => setOpen(true)}>Report a problem</Button>;
  return (
    <form className="flex w-full max-w-md flex-col gap-2 rounded-lg border bg-white p-3" onSubmit={async (e) => {
      e.preventDefault();
      if (reason.trim().length < 10) return toast.error("Please describe the problem (at least 10 characters).");
      setBusy(true);
      try {
        await api.post(`/orders/${orderId}/reprint-request`, { reason: reason.trim() });
        toast.success("Sent to Sofzenix support. We will contact you about a replacement.");
        setOpen(false);
        setReason("");
        onSent();
      } catch (err) {
        toast.error(errorMessage(err));
      } finally {
        setBusy(false);
      }
    }}>
      <label htmlFor="reprint-reason" className="text-sm font-medium">What is wrong with the cards?</label>
      <textarea id="reprint-reason" className="min-h-20 rounded-md border px-3 py-2 text-sm" value={reason}
                onChange={(e) => setReason(e.target.value)} maxLength={1000} required />
      <div className="flex gap-2">
        <Button type="submit" disabled={busy}>{busy ? "Sending…" : "Request replacement"}</Button>
        <Button type="button" variant="ghost" onClick={() => setOpen(false)}>Cancel</Button>
      </div>
    </form>
  );
}
