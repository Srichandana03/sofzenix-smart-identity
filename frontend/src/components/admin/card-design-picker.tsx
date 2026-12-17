"use client";

import { useId } from "react";

import { CARD_DESIGNS, flatImage } from "@/lib/card-designs";

/** The physical card designs, as sample pictures from the print engine. */
export function CardDesignPicker({ value, onChange }: { value: string; onChange: (code: string) => void }) {
  const name = useId();
  return (
    <fieldset>
      <legend className="sr-only">Physical card design</legend>
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
        {CARD_DESIGNS.map((d) => (
          <label key={d.code} className="cursor-pointer">
            <input type="radio" name={name} value={d.code} checked={value === d.code} onChange={() => onChange(d.code)} className="peer sr-only" aria-label={d.name} />
            <span className="block h-full rounded-lg border p-2 text-xs transition-colors hover:border-slate-400 peer-checked:border-[#111827] peer-checked:bg-muted peer-checked:ring-2 peer-checked:ring-[#111827] peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-gold">
              {/* eslint-disable-next-line @next/next/no-img-element -- pre-sized local file */}
              <img src={flatImage(d.code, "front")} width={1012} height={638} loading="lazy" alt="" className="w-full rounded-[3.7%] ring-1 ring-black/10" />
              <span className="mt-2 block font-medium">{d.name}</span>
            </span>
          </label>
        ))}
      </div>
    </fieldset>
  );
}
