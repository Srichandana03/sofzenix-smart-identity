"use client";

import { Check } from "lucide-react";
import { useId, useState } from "react";

import { ErrorState, useApi } from "@/components/app/common";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api } from "@/lib/api";
import { money } from "@/lib/format";
import type { Product } from "@/lib/types";

function unitFor(p: Product, qty: number): number {
  return [...p.tiers].sort((a, b) => b.min_qty - a.min_qty).find((t) => qty >= t.min_qty)?.unit_price_paise ?? p.price_paise;
}

export function PricingTable() {
  const { data, error, reload } = useApi(() => api.get<Product[]>("/products"));
  const [qty, setQty] = useState("50");
  const qtyId = useId();
  if (error) return <ErrorState error={error} retry={reload} />;
  if (!data) return <p role="status" className="text-sm text-muted-foreground">Loading prices…</p>;
  const n = Math.max(1, Math.min(1000, Number.parseInt(qty, 10) || 1));
  return (
    <div className="space-y-8">
      <div className="grid gap-5 md:grid-cols-2">
        {data.map((p) => (
          <div key={p.id} className="flex flex-col rounded-2xl border bg-white p-6">
            <p className="text-xs font-semibold uppercase tracking-wider text-gold-ink">{p.finish} finish</p>
            <h3 className="mt-1 text-xl font-semibold">{p.name}</h3>
            <p className="text-sm text-muted-foreground">{p.material}</p>
            <p className="mt-5 text-4xl font-semibold">{money(p.price_paise)}<span className="text-sm font-normal text-muted-foreground"> / card</span></p>
            <table className="mt-5 w-full text-sm">
              <caption className="sr-only">Volume pricing for {p.name}</caption>
              <thead><tr className="text-left text-xs uppercase tracking-wide text-muted-foreground"><th className="pb-2 font-medium">Quantity</th><th className="pb-2 text-right font-medium">Per card</th></tr></thead>
              <tbody className="divide-y">
                <tr><td className="py-2">1 – {(p.tiers[0]?.min_qty ?? 1001) - 1}</td><td className="py-2 text-right">{money(p.price_paise)}</td></tr>
                {[...p.tiers].sort((a, b) => a.min_qty - b.min_qty).map((t, i, arr) => (
                  <tr key={t.min_qty}>
                    <td className="py-2">{t.min_qty}{arr[i + 1] ? ` – ${arr[i + 1].min_qty - 1}` : "+"}</td>
                    <td className="py-2 text-right font-medium">{money(t.unit_price_paise)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <ul className="mt-5 space-y-1.5 text-sm">
              {["Double-sided full colour", "Functional QR code to your profile", "CR80, 0.76 mm, rounded corners"].map((x) => (
                <li key={x} className="flex items-center gap-2"><Check className="size-4 text-success" aria-hidden />{x}</li>
              ))}
            </ul>
          </div>
        ))}
      </div>
      <div className="rounded-2xl border bg-white p-6">
        <h3 className="text-lg font-semibold">Estimate your order</h3>
        <div className="mt-4 flex flex-wrap items-end gap-6">
          <div className="space-y-1.5">
            <Label htmlFor={qtyId}>Cards</Label>
            <Input id={qtyId} type="number" min={1} max={1000} value={qty} onChange={(e) => setQty(e.target.value)} className="h-10 w-32" />
          </div>
          <dl className="flex flex-wrap gap-8" aria-live="polite">
            {data.map((p) => (
              <div key={p.id}>
                <dt className="text-xs uppercase tracking-wide text-muted-foreground">{p.finish}</dt>
                <dd className="text-2xl font-semibold">{money(unitFor(p, n) * n)}</dd>
                <dd className="text-xs text-muted-foreground">{money(unitFor(p, n))} × {n}</dd>
              </div>
            ))}
          </dl>
        </div>
        <p className="mt-4 text-xs text-muted-foreground">
          Estimate before GST and shipping. Your exact total — including GST and any shipping charge — is calculated by our
          server at checkout before you pay. Prices in INR, delivery within India.
        </p>
      </div>
    </div>
  );
}
