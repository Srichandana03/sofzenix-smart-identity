"use client";

import { useState } from "react";

import { act, Section } from "@/components/console/ui";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import type { ProfileContent } from "@/lib/types";

export type Decision = "approved" | "changes_requested" | "rejected" | "suspended";

const LABELS: Record<Decision, string> = {
  approved: "Approve",
  changes_requested: "Request changes",
  rejected: "Reject",
  suspended: "Suspend",
};

/** Decision panel; remarks are required for every decision except approval (enforced by the API as well). */
export function DecisionPanel({ decisions, onDecide, disabled, note }: {
  decisions: Decision[]; onDecide: (d: Decision, remarks: string) => Promise<unknown>; disabled?: boolean; note?: React.ReactNode;
}) {
  const [remarks, setRemarks] = useState("");
  const [busy, setBusy] = useState<Decision | null>(null);
  const [err, setErr] = useState("");
  return (
    <Section title="Decision">
      {note && <div className="mb-3 text-sm text-muted-foreground">{note}</div>}
      <Label htmlFor="review-remarks">Remarks for the owner</Label>
      <Textarea id="review-remarks" rows={3} className="mt-1.5" value={remarks} maxLength={2000}
                aria-describedby="review-remarks-hint" aria-invalid={!!err}
                onChange={(e) => { setRemarks(e.target.value); setErr(""); }} />
      <p id="review-remarks-hint" className={err ? "mt-1 text-xs text-red-700" : "mt-1 text-xs text-muted-foreground"}>
        {err || "Required when requesting changes, rejecting or suspending. The owner sees these remarks."}
      </p>
      <div className="mt-3 flex flex-wrap gap-2">
        {decisions.map((d) => (
          <Button key={d} variant={d === "approved" ? "default" : d === "changes_requested" ? "outline" : "destructive"}
                  disabled={disabled || busy !== null}
                  onClick={async () => {
                    if (d !== "approved" && !remarks.trim()) { setErr("Please add remarks explaining this decision."); return; }
                    setBusy(d);
                    await act(() => onDecide(d, remarks.trim()), `${LABELS[d]}: done`);
                    setBusy(null);
                  }}>
            {busy === d ? "Saving…" : LABELS[d]}
          </Button>
        ))}
      </div>
    </Section>
  );
}

type Flat = [string, string][];

function str(v: unknown): string {
  if (v === null || v === undefined || v === "") return "";
  if (typeof v === "object") return JSON.stringify(v);
  return String(v);
}

/** Flatten profile content into labelled rows for side-by-side comparison. */
export function flatten(c: ProfileContent | null | undefined): Flat {
  if (!c) return [];
  const out: Flat = [];
  for (const k of ["display_name", "title", "email", "phone", "location", "about", "photo_asset_id"] as const) out.push([k, str(c[k])]);
  for (const [area, obj] of [["visiting", c.visiting], ["resume", c.resume]] as const) {
    if (obj) for (const [k, v] of Object.entries(obj)) out.push([`${area}.${k}`, str(v)]);
  }
  for (const [name, rows] of Object.entries(c.sections ?? {})) {
    rows.forEach((r, i) => {
      const { id: _id, display_order: _o, ...rest } = r;
      void _id; void _o;
      out.push([`${name} #${i + 1}`, Object.values(rest).filter((v) => v !== null && v !== "" && v !== false).map(str).join(" · ")]);
    });
  }
  return out;
}

export function ContentDiff({ published, submitted }: { published: ProfileContent | null; submitted: ProfileContent | null }) {
  const a = new Map(flatten(published));
  const b = new Map(flatten(submitted));
  const keys = Array.from(new Set([...a.keys(), ...b.keys()])).filter((k) => a.get(k) || b.get(k));
  const changed = keys.filter((k) => (a.get(k) ?? "") !== (b.get(k) ?? "")).length;
  return (
    <Section title="Content comparison" description={published ? `${changed} field${changed === 1 ? "" : "s"} changed since the published version (highlighted).` : "First submission — nothing is published yet."}>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <caption className="sr-only">Published content compared with submitted content; changed rows are marked</caption>
          <thead>
            <tr className="border-b text-left">
              <th scope="col" className="py-2 pr-3 font-medium">Field</th>
              <th scope="col" className="py-2 pr-3 font-medium">Published (live)</th>
              <th scope="col" className="py-2 font-medium">Submitted</th>
            </tr>
          </thead>
          <tbody>
            {keys.map((k) => {
              const diff = (a.get(k) ?? "") !== (b.get(k) ?? "");
              return (
                <tr key={k} className={diff ? "border-b bg-amber-50" : "border-b"}>
                  <th scope="row" className="py-2 pr-3 align-top font-normal text-muted-foreground whitespace-nowrap">
                    {k}{diff && <span className="ml-1 rounded bg-amber-200 px-1 text-[11px] text-amber-900">changed</span>}
                  </th>
                  <td className="py-2 pr-3 align-top break-words">{a.get(k) || <span className="text-muted-foreground">—</span>}</td>
                  <td className="py-2 align-top break-words">{b.get(k) || <span className="text-muted-foreground">—</span>}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </Section>
  );
}
