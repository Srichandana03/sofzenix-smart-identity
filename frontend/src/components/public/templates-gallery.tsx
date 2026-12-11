"use client";

import { useState } from "react";

import { ErrorState, useApi } from "@/components/app/common";
import { CardPreview } from "@/components/card/card-preview";
import { api } from "@/lib/api";
import type { CardLayout, Template } from "@/lib/types";
import { cn } from "@/lib/utils";

type Filter = "all" | "visiting" | "resume";

function TemplateCard({ t }: { t: Template }) {
  const [side, setSide] = useState<"front" | "back">("front");
  const { data, error } = useApi(() => api.get<CardLayout>(`/templates/${t.id}/sample`), [t.id]);
  const portrait = t.orientation === "portrait";
  return (
    <li className="flex flex-col rounded-2xl border bg-white p-5">
      <div className={cn("grid place-items-center rounded-xl bg-[#F1F5F9] p-5", portrait ? "min-h-80" : "min-h-56")}>
        {data ? (
          <div className={portrait ? "w-36" : "w-full max-w-xs"}>
            <CardPreview layout={data} side={side} label={`${t.name} template, ${side} side, sample data`} />
          </div>
        ) : error ? (
          <p className="text-sm text-muted-foreground">Preview unavailable</p>
        ) : (
          <div aria-hidden className={cn("animate-pulse rounded-lg bg-white", portrait ? "h-56 w-36" : "aspect-[85.6/53.98] w-full max-w-xs")} />
        )}
      </div>
      <div className="mt-4 flex items-start justify-between gap-3">
        <div>
          <h3 className="font-semibold">{t.name}</h3>
          <p className="text-xs uppercase tracking-wide text-muted-foreground">
            {t.type === "visiting" ? "Visiting card" : "Resume card"} · {t.orientation}{t.premium ? " · premium" : ""}
          </p>
        </div>
        <div role="group" aria-label={`${t.name} side`} className="flex shrink-0 rounded-lg border p-0.5 text-xs">
          {(["front", "back"] as const).map((s) => (
            <button key={s} type="button" aria-pressed={side === s} onClick={() => setSide(s)}
                    className={cn("rounded-md px-2.5 py-1 capitalize", side === s ? "bg-[#111827] text-white" : "hover:bg-muted")}>
              {s}
            </button>
          ))}
        </div>
      </div>
      {t.description && <p className="mt-2 text-sm text-muted-foreground">{t.description}</p>}
    </li>
  );
}

export function TemplatesGallery() {
  const [filter, setFilter] = useState<Filter>("all");
  const { data, error, reload } = useApi(() => api.get<Template[]>("/templates"));
  if (error) return <ErrorState error={error} retry={reload} />;
  const list = (data ?? []).filter((t) => filter === "all" || t.type === filter);
  return (
    <div>
      <div role="group" aria-label="Filter templates" className="mb-6 inline-flex rounded-xl border bg-white p-1 text-sm">
        {([["all", "All templates"], ["visiting", "Visiting cards"], ["resume", "Resume cards"]] as const).map(([k, label]) => (
          <button key={k} type="button" aria-pressed={filter === k} onClick={() => setFilter(k)}
                  className={cn("rounded-lg px-3 py-1.5", filter === k ? "bg-[#111827] text-white" : "text-muted-foreground hover:text-foreground")}>
            {label}
          </button>
        ))}
      </div>
      {!data ? (
        <p role="status" className="text-sm text-muted-foreground">Loading templates…</p>
      ) : (
        <ul className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {list.map((t) => <TemplateCard key={t.id} t={t} />)}
        </ul>
      )}
    </div>
  );
}
