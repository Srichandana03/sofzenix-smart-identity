"use client";

import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { toast } from "sonner";

import { EmptyState, ErrorState, Loading, PageHeader, useApi } from "@/components/app/common";
import { LinkButton, Section, SelectField, TextAreaField, TextField } from "@/components/console/ui";
import { Button } from "@/components/ui/button";
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { api, errorMessage } from "@/lib/api";
import { money } from "@/lib/format";
import type { Address, Design, OrderDetail, Product, Quote } from "@/lib/types";

const EMPTY_ADDR = { recipient: "", phone: "", line1: "", line2: "", city: "", state: "", postal_code: "" };

/** Bulk order: one order covering several employees' approved card designs (tiered pricing applies per line). */
export default function CompanyBulkOrderPage() {
  const router = useRouter();
  const designs = useApi(() => api.get<Design[]>("/designs"));
  const products = useApi(() => api.get<Product[]>("/products"));
  const addresses = useApi(() => api.get<Address[]>("/addresses"));
  const [qty, setQty] = useState<Record<string, string>>({});
  const [productId, setProductId] = useState("");
  const [addrId, setAddrId] = useState("new");
  const [addr, setAddr] = useState(EMPTY_ADDR);
  const [notes, setNotes] = useState("");
  const [quote, setQuote] = useState<Quote | null>(null);
  const [busy, setBusy] = useState(false);

  const orderable = useMemo(() => (designs.data ?? []).filter((d) => d.orderable && d.company_issued), [designs.data]);
  const pid = productId || products.data?.[0]?.id || "";
  const items = useMemo(() => orderable.map((d) => ({ design_id: d.id, product_id: pid, quantity: Number(qty[d.id] || 0) }))
    .filter((i) => Number.isInteger(i.quantity) && i.quantity > 0), [orderable, qty, pid]);
  const chosenAddr = addrId === "new" && addresses.data?.length && !addr.recipient ? addresses.data[0].id ?? "new" : addrId;

  useEffect(() => {
    if (!items.length || !pid) return;
    let alive = true;
    const t = setTimeout(() => {
      api.post<Quote>("/orders/quote", { items }).then((q) => alive && setQuote(q), (e) => alive && toast.error(errorMessage(e)));
    }, 350);
    return () => {
      alive = false;
      clearTimeout(t);
    };
  }, [items, pid]);

  if (designs.loading || products.loading) return <Loading />;
  if (designs.error) return <ErrorState error={designs.error} retry={designs.reload} />;

  return (
    <div className="space-y-6">
      <PageHeader title="New bulk order" description="Order PVC cards for several employees at once. Only approved designs of company-issued profiles can be ordered."
                  actions={<LinkButton href="/company/orders" variant="outline">Back to orders</LinkButton>} />
      {!orderable.length ? (
        <EmptyState title="No approved company card designs yet"
                    description="Create company profiles for employees, design their cards and get the designs approved by Sofzenix first."
                    action={<LinkButton href="/company/profiles">Company profiles</LinkButton>} />
      ) : (
        <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_340px]">
          <div className="space-y-6">
            <Section title="Cards" description="Enter a quantity for each card you want printed. Leave 0 to skip.">
              <div className="mb-3 max-w-xs">
                <SelectField label="Finish (all cards)" value={pid} onChange={setProductId}
                             options={(products.data ?? []).map((p) => ({ value: p.id, label: `${p.name} — ${money(p.price_paise)}` }))} />
              </div>
              <div className="overflow-x-auto">
                <Table>
                  <TableCaption className="sr-only">Approved company card designs</TableCaption>
                  <TableHeader><TableRow><TableHead>Employee</TableHead><TableHead>Design</TableHead><TableHead>Template</TableHead><TableHead className="w-32">Quantity</TableHead></TableRow></TableHeader>
                  <TableBody>
                    {orderable.map((d) => (
                      <TableRow key={d.id}>
                        <TableCell className="font-medium">{d.profile_name ?? "—"}</TableCell>
                        <TableCell>{d.name} <span className="text-xs text-muted-foreground">v{d.version}</span></TableCell>
                        <TableCell>{d.template.name}</TableCell>
                        <TableCell>
                          <label className="sr-only" htmlFor={`q-${d.id}`}>Quantity for {d.profile_name}</label>
                          <input id={`q-${d.id}`} type="number" min={0} max={1000} inputMode="numeric" value={qty[d.id] ?? ""} placeholder="0"
                                 onChange={(e) => setQty((x) => ({ ...x, [d.id]: e.target.value }))}
                                 className="h-9 w-24 rounded-md border px-2 text-right" />
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
            </Section>
            <Section title="Delivery address">
              <div className="space-y-3">
                <SelectField label="Deliver to" value={chosenAddr} onChange={setAddrId}
                             options={[...(addresses.data ?? []).map((a) => ({ value: a.id!, label: `${a.recipient}, ${a.line1}, ${a.city}` })), { value: "new", label: "New address…" }]} />
                {chosenAddr === "new" && (
                  <div className="grid gap-3 sm:grid-cols-2">
                    <TextField label="Recipient" required value={addr.recipient} onChange={(v) => setAddr({ ...addr, recipient: v })} />
                    <TextField label="Phone" type="tel" required value={addr.phone} onChange={(v) => setAddr({ ...addr, phone: v })} />
                    <TextField className="sm:col-span-2" label="Address line 1" required value={addr.line1} onChange={(v) => setAddr({ ...addr, line1: v })} />
                    <TextField className="sm:col-span-2" label="Address line 2" value={addr.line2} onChange={(v) => setAddr({ ...addr, line2: v })} />
                    <TextField label="City" required value={addr.city} onChange={(v) => setAddr({ ...addr, city: v })} />
                    <TextField label="State" required value={addr.state} onChange={(v) => setAddr({ ...addr, state: v })} />
                    <TextField label="PIN code" required value={addr.postal_code} onChange={(v) => setAddr({ ...addr, postal_code: v })} hint="6-digit PIN code" />
                  </div>
                )}
                <TextAreaField label="Notes for Sofzenix (optional)" value={notes} onChange={setNotes} />
              </div>
            </Section>
          </div>
          <aside className="h-fit space-y-3 rounded-xl border bg-card p-4 lg:sticky lg:top-20">
            <h2 className="font-semibold">Summary</h2>
            {!items.length ? <p className="text-sm text-muted-foreground">Add quantities to see a price.</p> : quote ? (
              <dl className="space-y-1 text-sm">
                <div className="flex justify-between"><dt>Cards</dt><dd>{items.reduce((a, i) => a + i.quantity, 0)}</dd></div>
                <div className="flex justify-between"><dt>Subtotal</dt><dd>{money(quote.subtotal_paise)}</dd></div>
                {quote.discount_paise > 0 && <div className="flex justify-between text-success"><dt>Bulk discount</dt><dd>− {money(quote.discount_paise)}</dd></div>}
                <div className="flex justify-between"><dt>Shipping</dt><dd>{quote.shipping_paise ? money(quote.shipping_paise) : "Free"}</dd></div>
                <div className="flex justify-between"><dt>GST ({quote.gst_percent}%)</dt><dd>{money(quote.tax_paise)}</dd></div>
                <div className="flex justify-between border-t pt-2 text-base font-semibold"><dt>Total</dt><dd>{money(quote.total_paise)}</dd></div>
              </dl>
            ) : <Loading label="Calculating…" />}
            <p className="text-xs text-muted-foreground">Prices are calculated by the server. You pay on the next screen; agreed corporate credit terms are applied by Sofzenix.</p>
            <Button className="w-full" disabled={busy || !items.length || !quote} onClick={async () => {
              setBusy(true);
              try {
                const body = chosenAddr === "new" ? { items, address: { ...addr, line2: addr.line2 || null }, notes: notes || null }
                  : { items, address_id: chosenAddr, notes: notes || null };
                const o = await api.post<OrderDetail>("/orders", body);
                toast.success(`Order ${o.order_number} created`);
                router.push(`/dashboard/orders/${o.id}`);
              } catch (e) {
                toast.error(errorMessage(e));
              } finally {
                setBusy(false);
              }
            }}>{busy ? "Placing order…" : "Place bulk order"}</Button>
          </aside>
        </div>
      )}
    </div>
  );
}
