"use client";

import { useState } from "react";

import { EmptyState, ErrorState, Loading, PageHeader, StatusBadge, useApi } from "@/components/app/common";
import { act, FormDialog, rupeesToPaise, Section, SelectField, TextField } from "@/components/console/ui";
import { Button } from "@/components/ui/button";
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { api } from "@/lib/api";
import { money } from "@/lib/format";
import type { Product } from "@/lib/types";

type Commerce = { currency: string; gst_percent: number; shipping_paise: number; free_shipping_min_subtotal_paise: number; max_qty_per_item: number; seller_name: string; seller_gstin: string; seller_address: string };
type PrintProfile = { bleed_mm: number; safe_mm: number; color_mode: "rgb" | "cmyk"; vendor: string };

export default function AdminProductsPage() {
  const list = useApi(() => api.get<Product[]>("/admin/products"));
  const [editing, setEditing] = useState<Product | "new" | null>(null);
  return (
    <div className="space-y-6">
      <PageHeader title="Products & pricing" description="PVC card products, quantity tiers, tax, shipping and print settings. Prices are stored in paise; GST is computed server-side."
                  actions={<Button onClick={() => setEditing("new")}>New product</Button>} />
      <Section title="Products">
        {list.loading ? <Loading /> : list.error ? <ErrorState error={list.error} retry={list.reload} /> :
          !list.data?.length ? <EmptyState title="No products" /> : (
            <Table>
              <TableCaption className="sr-only">Card products</TableCaption>
              <TableHeader><TableRow><TableHead>SKU</TableHead><TableHead>Name</TableHead><TableHead>Finish</TableHead><TableHead className="text-right">Unit price</TableHead><TableHead>Tiers</TableHead><TableHead>Status</TableHead><TableHead><span className="sr-only">Actions</span></TableHead></TableRow></TableHeader>
              <TableBody>
                {list.data.map((p) => (
                  <TableRow key={p.id}>
                    <TableCell className="font-mono text-xs">{p.sku}</TableCell>
                    <TableCell>{p.name}<div className="text-xs text-muted-foreground">{p.material}</div></TableCell>
                    <TableCell className="capitalize">{p.finish}</TableCell>
                    <TableCell className="text-right">{money(p.price_paise)}</TableCell>
                    <TableCell className="text-xs">{p.tiers.length ? p.tiers.map((t) => `${t.min_qty}+ @ ${money(t.unit_price_paise)}`).join(" · ") : "—"}</TableCell>
                    <TableCell><StatusBadge status={p.active === false ? "inactive" : "active"} /></TableCell>
                    <TableCell className="text-right"><Button size="sm" variant="outline" onClick={() => setEditing(p)}>Edit</Button></TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
      </Section>
      <CommerceSettings />
      <PrintSettings />
      {editing && <ProductEditor product={editing === "new" ? null : editing} onClose={() => setEditing(null)} onSaved={list.reload} />}
    </div>
  );
}

function ProductEditor({ product, onClose, onSaved }: { product: Product | null; onClose: () => void; onSaved: () => unknown }) {
  const [f, setF] = useState({
    sku: product?.sku ?? "", name: product?.name ?? "", finish: product?.finish ?? "matte", material: product?.material ?? "PVC 0.76 mm (CR80)",
    price: product ? (product.price_paise / 100).toFixed(2) : "", active: product?.active ?? true,
  });
  const [tiers, setTiers] = useState(product?.tiers.map((t) => ({ min_qty: String(t.min_qty), price: (t.unit_price_paise / 100).toFixed(2) })) ?? []);
  return (
    <FormDialog open wide onOpenChange={(o) => !o && onClose()} title={product ? `Edit ${product.sku}` : "New product"} submitLabel={product ? "Save" : "Create"}
                onSubmit={async () => {
                  const price_paise = rupeesToPaise(f.price);
                  if (!Number.isInteger(price_paise) || price_paise < 100) throw new Error("Unit price must be at least ₹1.00");
                  const t = tiers.map((x) => ({ min_qty: Number(x.min_qty), unit_price_paise: rupeesToPaise(x.price) }));
                  if (t.some((x) => !Number.isInteger(x.min_qty) || x.min_qty < 2 || !Number.isInteger(x.unit_price_paise) || x.unit_price_paise < 1)) throw new Error("Each tier needs a minimum quantity of 2+ and a valid price");
                  if (product) await api.patch(`/admin/products/${product.id}`, { name: f.name, price_paise, tiers: t, active: f.active });
                  else await api.post("/admin/products", { sku: f.sku.toUpperCase(), name: f.name, finish: f.finish, material: f.material, price_paise, tiers: t, active: f.active });
                  await onSaved();
                }}>
      <div className="grid gap-4 sm:grid-cols-2">
        {!product && <TextField label="SKU" required value={f.sku} onChange={(v) => setF({ ...f, sku: v.toUpperCase() })} hint="A–Z, 0–9 and dashes, 3–40 characters" />}
        <TextField label="Name" required value={f.name} onChange={(v) => setF({ ...f, name: v })} />
        {!product && <SelectField label="Finish" value={f.finish} onChange={(v) => setF({ ...f, finish: v as "matte" | "glossy" })} options={[{ value: "matte", label: "Matte" }, { value: "glossy", label: "Glossy" }]} />}
        {!product && <TextField label="Material" value={f.material} onChange={(v) => setF({ ...f, material: v })} />}
        <TextField label="Unit price (₹, excl. GST)" type="number" step="0.01" min={1} required value={f.price} onChange={(v) => setF({ ...f, price: v })} />
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={f.active} onChange={(e) => setF({ ...f, active: e.target.checked })} /> Available for ordering</label>
      </div>
      <fieldset className="space-y-2">
        <legend className="text-sm font-medium">Quantity tiers</legend>
        {tiers.map((t, i) => (
          <div key={i} className="flex items-end gap-2">
            <TextField label="Min quantity" type="number" min={2} value={t.min_qty} onChange={(v) => setTiers(tiers.map((x, j) => (j === i ? { ...x, min_qty: v } : x)))} />
            <TextField label="Unit price (₹)" type="number" step="0.01" value={t.price} onChange={(v) => setTiers(tiers.map((x, j) => (j === i ? { ...x, price: v } : x)))} />
            <Button type="button" variant="ghost" onClick={() => setTiers(tiers.filter((_, j) => j !== i))} aria-label={`Remove tier ${i + 1}`}>Remove</Button>
          </div>
        ))}
        {tiers.length < 10 && <Button type="button" size="sm" variant="outline" onClick={() => setTiers([...tiers, { min_qty: "", price: "" }])}>Add tier</Button>}
      </fieldset>
    </FormDialog>
  );
}

function CommerceSettings() {
  const s = useApi(() => api.get<Commerce>("/admin/settings/commerce"));
  if (s.loading) return <Loading />;
  if (s.error) return <ErrorState error={s.error} retry={s.reload} />;
  return <CommerceForm initial={s.data!} onSaved={s.setData} />;
}

function CommerceForm({ initial, onSaved }: { initial: Commerce; onSaved: (c: Commerce) => void }) {
  const [f, setF] = useState({
    gst_percent: String(initial.gst_percent), shipping: (initial.shipping_paise / 100).toFixed(2),
    free_min: (initial.free_shipping_min_subtotal_paise / 100).toFixed(2), max_qty: String(initial.max_qty_per_item),
    seller_name: initial.seller_name, seller_gstin: initial.seller_gstin, seller_address: initial.seller_address,
  });
  const set = (k: keyof typeof f) => (v: string) => setF({ ...f, [k]: v });
  return (
    <Section title="Commerce settings" description={`Currency: ${initial.currency}. Seller details appear on GST invoices.`}>
      <form className="grid gap-4 sm:grid-cols-2" onSubmit={async (e) => {
        e.preventDefault();
        const body = {
          gst_percent: Number(f.gst_percent), shipping_paise: rupeesToPaise(f.shipping), free_shipping_min_subtotal_paise: rupeesToPaise(f.free_min),
          max_qty_per_item: Number(f.max_qty), seller_name: f.seller_name, seller_gstin: f.seller_gstin, seller_address: f.seller_address,
        };
        if (![body.gst_percent, body.shipping_paise, body.free_shipping_min_subtotal_paise, body.max_qty_per_item].every(Number.isInteger)) {
          await act(() => Promise.reject(new Error("GST % and max quantity must be whole numbers; amounts must be valid rupee values.")));
          return;
        }
        await act(async () => onSaved(await api.put<Commerce>("/admin/settings/commerce", body)), "Commerce settings saved");
      }}>
        <TextField label="GST %" type="number" min={0} max={28} step={1} value={f.gst_percent} onChange={set("gst_percent")} />
        <TextField label="Shipping fee (₹)" type="number" step="0.01" min={0} value={f.shipping} onChange={set("shipping")} />
        <TextField label="Free shipping from subtotal (₹)" type="number" step="0.01" min={0} value={f.free_min} onChange={set("free_min")} />
        <TextField label="Max quantity per item" type="number" min={1} step={1} value={f.max_qty} onChange={set("max_qty")} />
        <TextField label="Seller name" value={f.seller_name} onChange={set("seller_name")} />
        <TextField label="Seller GSTIN" value={f.seller_gstin} onChange={set("seller_gstin")} />
        <TextField className="sm:col-span-2" label="Seller address" value={f.seller_address} onChange={set("seller_address")} />
        <div><Button type="submit">Save commerce settings</Button></div>
      </form>
    </Section>
  );
}

function PrintSettings() {
  const s = useApi(() => api.get<PrintProfile>("/admin/settings/print_profile"));
  if (s.loading) return <Loading />;
  if (s.error) return <ErrorState error={s.error} retry={s.reload} />;
  return <PrintForm initial={s.data!} onSaved={s.setData} />;
}

function PrintForm({ initial, onSaved }: { initial: PrintProfile; onSaved: (c: PrintProfile) => void }) {
  const [f, setF] = useState({ bleed_mm: String(initial.bleed_mm), safe_mm: String(initial.safe_mm), color_mode: initial.color_mode, vendor: initial.vendor });
  return (
    <Section title="Print profile" description="Applied to newly generated print files. CR80 trim size (85.60 × 53.98 mm) and 0.76 mm thickness are fixed.">
      <form className="grid gap-4 sm:grid-cols-2" onSubmit={async (e) => {
        e.preventDefault();
        const bleed = Number(f.bleed_mm), safe = Number(f.safe_mm);
        if (!(bleed >= 0 && bleed <= 5) || !(safe >= 1 && safe <= 6)) { await act(() => Promise.reject(new Error("Bleed must be 0–5 mm and safe zone 1–6 mm."))); return; }
        await act(async () => onSaved(await api.put<PrintProfile>("/admin/settings/print_profile", { bleed_mm: bleed, safe_mm: safe, color_mode: f.color_mode, vendor: f.vendor })), "Print profile saved");
      }}>
        <TextField label="Bleed (mm)" type="number" step="0.1" min={0} max={5} value={f.bleed_mm} onChange={(v) => setF({ ...f, bleed_mm: v })} />
        <TextField label="Safe zone (mm)" type="number" step="0.1" min={1} max={6} value={f.safe_mm} onChange={(v) => setF({ ...f, safe_mm: v })} />
        <SelectField label="Colour mode" value={f.color_mode} onChange={(v) => setF({ ...f, color_mode: v as "rgb" | "cmyk" })} options={[{ value: "rgb", label: "RGB" }, { value: "cmyk", label: "CMYK" }]} />
        <TextField label="Print vendor" value={f.vendor} onChange={(v) => setF({ ...f, vendor: v })} />
        <div><Button type="submit">Save print profile</Button></div>
      </form>
    </Section>
  );
}
