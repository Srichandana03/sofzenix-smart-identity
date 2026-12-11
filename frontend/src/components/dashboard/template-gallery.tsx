"use client";

import { ErrorState, Loading, useApi } from "@/components/app/common";
import { CardPreview } from "@/components/card/card-preview";
import { api } from "@/lib/api";
import type { CardLayout, ProfileType, Template } from "@/lib/types";

function TemplateThumb({ t }: { t: Template }) {
  const { data } = useApi(() => api.get<CardLayout>(`/templates/${t.id}/sample`), [t.id]);
  return (
    <div className={t.orientation === "portrait" ? "mx-auto w-24" : ""}>
      {data ? <CardPreview layout={data} side="front" label={`${t.name} sample`} /> : <div className="aspect-[85.6/54] animate-pulse rounded bg-muted" />}
    </div>
  );
}

/** Radio-group style template picker for one card type. */
export function TemplateGallery({ type, value, onChange }: { type: ProfileType; value: string; onChange: (id: string) => void }) {
  const { data, error, loading, reload } = useApi(() => api.get<Template[]>("/templates", { type }), [type]);
  if (loading && !data) return <Loading label="Loading templates…" />;
  if (error) return <ErrorState error={error} retry={reload} />;
  return (
    <div role="radiogroup" aria-label="Card template" className="grid gap-3 sm:grid-cols-2 md:grid-cols-3">
      {data?.filter((t) => t.active).map((t) => {
        // Nothing picked yet: the client-required default template is the one that will be used.
        const selected = value ? value === t.id : Boolean(t.default);
        return (
        <button key={t.id} type="button" role="radio" aria-checked={selected} onClick={() => onChange(t.id)}
                className={`space-y-2 rounded-xl border p-3 text-left transition ${selected ? "border-gold ring-2 ring-gold/50" : "hover:border-foreground/30"}`}>
          <TemplateThumb t={t} />
          <p className="text-sm font-medium">{t.name}{t.premium && <span className="ml-1.5 rounded bg-gold/20 px-1 text-xs">Premium</span>}</p>
          <p className="text-xs capitalize text-muted-foreground">
            {t.orientation}{t.use_company_brand ? " · company brand" : ""}{t.default ? " · default" : ""}{t.locked ? " · layout locked" : ""}
          </p>
        </button>
        );
      })}
    </div>
  );
}
