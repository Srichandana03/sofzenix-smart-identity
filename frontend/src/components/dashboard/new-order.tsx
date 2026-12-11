"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { toast } from "sonner";

import { ErrorState, Loading, PageHeader, useApi } from "@/components/app/common";
import { CardPreview } from "@/components/card/card-preview";
import { Field, SelectField, nullify } from "@/components/dashboard/fields";
import { PayButton } from "@/components/dashboard/payment";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { api, errorMessage } from "@/lib/api";
import { money } from "@/lib/format";
import type { Address, Design, OrderDetail, Product, Quote } from "@/lib/types";

const EMPTY: Address = { recipient: "", phone: "", line1: "", line2: "", city: "", state: "", postal_code: "" };

export function NewOrder({ orderBase = "/dashboard/orders" }: { orderBase?: string }) {
  const params = useSearchParams();
  const designId = params.get("design") ?? "";
  const router = useRouter();
  const design = useApi(() => (designId ? api.get<Design>(`/designs/${designId}`) : Promise.reject(new Error("No design selected"))), [designId]);
  const products = useApi(() => api.get<Product[]>("/products"), []);
  const addresses = useApi(() => api.get<Address[]>("/addresses"), []);
  const [productId, setProductId] = useState("");
  const [qty, setQty] = useState("1");
  const [quote, setQuote] = useState<Quote | null>(null);
  const [quoteErr, setQuoteErr] = useState<string | null>(null);
  const [addrId, setAddrId] = useState(""); // "" = not chosen yet -> default saved address
  const [addr, setAddr] = useState<Address>(EMPTY);
  const [saveAddr, setSaveAddr] = useState(true);
  const [notes, setNotes] = useState("");
  const [busy, setBusy] = useState(false);
  const [order, setOrder] = useState<OrderDetail | null>(null);

  const pid = productId || products.data?.[0]?.id || "";
  const defaultAddr = addresses.data?.find((a) => a.is_default) ?? addresses.data?.[0];
  const chosenAddr = addrId || defaultAddr?.id || "new";

  // Live server-side quote (prices are never computed in the browser).
  useEffect(() => {
    const n = Number(qty);
    if (!designId || !pid || !Number.isInteger(n) || n < 1) return;
    const t = setTimeout(() => {
      api.post<Quote>("/orders/quote", { items: [{ design_id: designId, product_id: pid, quantity: n }] })
        .then((q) => { setQuote(q); setQuoteErr(null); })
        .catch((e) => { setQuote(null); setQuoteErr(errorMessage(e)); });
    }, 300);
    return () => clearTimeout(t);
  }, [designId, pid, qty]);

  if (design.loading || products.loading) return <Loading />;
  if (design.error || !design.data) return <ErrorState error={design.error ?? "Design not found"} />;
  const d = design.data;
  if (!d.orderable) return <ErrorState error="This design must be approved by Sofzenix before it can be ordered." />;

  const placeOrder = async () => {
    setBusy(true);
    try {
      let body: Record<string, unknown> = { items: [{ design_id: d.id, product_id: pid, quantity: Number(qty) }], notes: notes || null };
      if (chosenAddr !== "new") body = { ...body, address_id: chosenAddr };
      else {
        const a = nullify({ ...addr }) as Address;
        if (saveAddr) {
          const saved = await api.post<Address>("/addresses", { ...a, is_default: !addresses.data?.length });
          body = { ...body, address_id: saved.id };
        } else body = { ...body, address: a };
      }
      const o = await api.post<OrderDetail>("/orders", body);
      setOrder(o);
      toast.success(`Order ${o.order_number} created`);
    } catch (e) {
      toast.error(errorMessage(e));
    } finally {
      setBusy(false);
    }
  };

  if (order) {
    return (
      <div className="mx-auto max-w-xl space-y-4">
        <PageHeader title={`Pay for order ${order.order_number}`} description={`Total ${money(order.total_paise)} (incl. GST and shipping)`} />
        <Card>
          <CardContent className="pt-4">
            <PayButton orderId={order.id} onDone={(o) => {
              if (o.payment_status === "paid") router.push(`${orderBase}/${o.id}`);
              else setOrder(o);
            }} />
          </CardContent>
        </Card>
        <Button variant="link" onClick={() => router.push(`${orderBase}/${order.id}`)}>Pay later — view order</Button>
      </div>
    );
  }

  const setA = (k: keyof Address) => (v: string) => setAddr((a) => ({ ...a, [k]: v }));
  return (
    <div>
      <PageHeader title="Order PVC cards" description={`${d.name} · ${d.template.name}`} />
      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_340px]">
        <div className="space-y-6">
          <Card>
            <CardHeader><CardTitle>Card</CardTitle></CardHeader>
            <CardContent className="grid gap-4 sm:grid-cols-2">
              {d.layout && (
                <div className={d.layout.orientation === "portrait" ? "mx-auto w-40" : ""}>
                  <CardPreview layout={d.layout} side="front" />
                </div>
              )}
              <div className="space-y-4">
                <SelectField label="Finish" value={pid} onChange={setProductId}
                             options={(products.data ?? []).map((p) => ({ value: p.id, label: `${p.name} — ${money(p.price_paise)} each` }))} />
                <Field label="Quantity" type="number" value={qty} onChange={setQty}
                       hint={products.data?.find((p) => p.id === pid)?.tiers.map((t) => `${t.min_qty}+ at ${money(t.unit_price_paise)}`).join(" · ")} />
                <p className="text-xs text-muted-foreground">CR80 85.60 × 53.98 mm, 0.76 mm PVC, printed both sides.</p>
              </div>
            </CardContent>
          </Card>
          <Card>
            <CardHeader><CardTitle>Shipping address</CardTitle></CardHeader>
            <CardContent className="space-y-4">
              {addresses.data && addresses.data.length > 0 && (
                <SelectField label="Deliver to" value={chosenAddr} onChange={setAddrId}
                             options={[...addresses.data.map((a) => ({ value: a.id!, label: `${a.recipient}, ${a.line1}, ${a.city} ${a.postal_code}` })),
                               { value: "new", label: "New address…" }]} />
              )}
              {chosenAddr === "new" && (
                <div className="grid gap-4 sm:grid-cols-2">
                  <Field label="Recipient" required value={addr.recipient} onChange={setA("recipient")} />
                  <Field label="Phone" type="tel" required value={addr.phone} onChange={setA("phone")} />
                  <Field className="sm:col-span-2" label="Address line 1" required value={addr.line1} onChange={setA("line1")} />
                  <Field className="sm:col-span-2" label="Address line 2" value={addr.line2 ?? ""} onChange={setA("line2")} />
                  <Field label="City" required value={addr.city} onChange={setA("city")} />
                  <Field label="State" required value={addr.state} onChange={setA("state")} />
                  <Field label="PIN code" required value={addr.postal_code} onChange={setA("postal_code")} hint="6-digit Indian PIN code" />
                  <label className="flex items-center gap-2 self-end text-sm">
                    <input type="checkbox" className="size-4" checked={saveAddr} onChange={(e) => setSaveAddr(e.target.checked)} /> Save this address
                  </label>
                </div>
              )}
              <Field label="Notes for Sofzenix (optional)" multiline value={notes} onChange={setNotes} maxLength={1000} />
            </CardContent>
          </Card>
        </div>
        <Card className="h-fit lg:sticky lg:top-20">
          <CardHeader><CardTitle>Price</CardTitle></CardHeader>
          <CardContent className="space-y-3 text-sm">
            {quoteErr ? <p role="alert" className="text-destructive">{quoteErr}</p> : quote ? (
              <dl className="space-y-1.5" aria-live="polite">
                <div className="flex justify-between"><dt>{quote.lines[0]?.quantity} × {money(quote.lines[0]?.list_price_paise)}</dt><dd>{money(quote.subtotal_paise)}</dd></div>
                {quote.discount_paise > 0 && <div className="flex justify-between text-success"><dt>Bulk discount</dt><dd>−{money(quote.discount_paise)}</dd></div>}
                <div className="flex justify-between"><dt>Shipping</dt><dd>{quote.shipping_paise ? money(quote.shipping_paise) : "Free"}</dd></div>
                <div className="flex justify-between"><dt>GST {quote.gst_percent}%</dt><dd>{money(quote.tax_paise)}</dd></div>
                <div className="flex justify-between border-t pt-1.5 text-base font-semibold"><dt>Total</dt><dd>{money(quote.total_paise)}</dd></div>
              </dl>
            ) : <Loading label="Calculating…" />}
            <Button className="w-full" disabled={busy || !quote} onClick={placeOrder}>{busy ? "Placing order…" : "Place order & pay"}</Button>
            <p className="text-xs text-muted-foreground">Prices are calculated by Sofzenix servers. Printing starts only after payment is verified.</p>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
