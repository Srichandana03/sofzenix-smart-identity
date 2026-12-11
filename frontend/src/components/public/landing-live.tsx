"use client";

import { Check } from "lucide-react";

import { useApi } from "@/components/app/common";
import { CardPreview } from "@/components/card/card-preview";
import { api } from "@/lib/api";
import { money } from "@/lib/format";
import type { CardLayout, Product, Template } from "@/lib/types";

/** Sample card rendered by the same layout engine used for print. */
export function SampleCards() {
  const { data } = useApi(async () => {
    const ts = await api.get<Template[]>("/templates");
    const pick = [ts.find((t) => t.type === "visiting" && t.orientation === "landscape"), ts.find((t) => t.type === "resume")]
      .filter((t): t is Template => !!t);
    return Promise.all(pick.map((t) => api.get<CardLayout>(`/templates/${t.id}/sample`).then((l) => ({ t, l }))));
  });
  if (!data?.length) {
    return <div aria-hidden className="aspect-[85.6/53.98] w-full max-w-md rounded-2xl bg-white/10" />;
  }
  return (
    <div className="relative mx-auto w-full max-w-md">
      {data[1] && (
        <div className="absolute -right-4 top-10 w-3/4 rotate-6 opacity-90 sm:-right-10">
          <CardPreview layout={data[1].l} side="front" label={`Sample ${data[1].t.name} resume card`} />
        </div>
      )}
      <div className="relative w-full -rotate-3">
        <CardPreview layout={data[0].l} side="front" label={`Sample ${data[0].t.name} visiting card`} />
      </div>
    </div>
  );
}

export function Pricing() {
  const { data, error } = useApi(() => api.get<Product[]>("/products"));
  if (error) return <p className="text-sm text-muted-foreground">Pricing is temporarily unavailable.</p>;
  if (!data) return <p className="text-sm text-muted-foreground" role="status">Loading prices…</p>;
  return (
    <div className="grid gap-4 md:grid-cols-2">
      {data.map((p) => (
        <div key={p.id} className="rounded-2xl border bg-white p-6">
          <h3 className="text-lg font-semibold">{p.name}</h3>
          <p className="text-sm text-muted-foreground">{p.material} · {p.finish} finish</p>
          <p className="mt-4 text-3xl font-semibold">{money(p.price_paise)}<span className="text-sm font-normal text-muted-foreground"> / card</span></p>
          {p.tiers.length > 0 && (
            <ul className="mt-4 space-y-1.5 text-sm">
              {p.tiers.map((t) => (
                <li key={t.min_qty} className="flex items-center gap-2">
                  <Check className="size-4 text-success" aria-hidden />
                  {money(t.unit_price_paise)} each for {t.min_qty}+ cards
                </li>
              ))}
            </ul>
          )}
          <p className="mt-4 text-xs text-muted-foreground">Prices exclude 18% GST and shipping; the final total is calculated at checkout.</p>
        </div>
      ))}
    </div>
  );
}
