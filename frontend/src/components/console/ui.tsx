"use client";

/** Small shared building blocks for the company / admin / printing consoles. */
import Link from "next/link";
import { useId, useState } from "react";
import { toast } from "sonner";

import { Button, buttonVariants } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { errorMessage } from "@/lib/api";
import { cn } from "@/lib/utils";

export function Field({ label, hint, children, className }: { label: string; hint?: string; children: (id: string) => React.ReactNode; className?: string }) {
  const id = useId();
  return (
    <div className={cn("space-y-1.5", className)}>
      <Label htmlFor={id}>{label}</Label>
      {children(id)}
      {hint && <p className="text-xs text-muted-foreground">{hint}</p>}
    </div>
  );
}

export function TextField({ label, value, onChange, hint, type = "text", required, placeholder, className, ...rest }: {
  label: string; value: string; onChange: (v: string) => void; hint?: string; type?: string; required?: boolean;
  placeholder?: string; className?: string; min?: number; max?: number; step?: number | string; maxLength?: number;
}) {
  return (
    <Field label={label} hint={hint} className={className}>
      {(id) => (
        <Input id={id} type={type} value={value} required={required} placeholder={placeholder}
               onChange={(e) => onChange(e.target.value)} {...rest} />
      )}
    </Field>
  );
}

export function TextAreaField({ label, value, onChange, hint, rows = 3, className }: {
  label: string; value: string; onChange: (v: string) => void; hint?: string; rows?: number; className?: string;
}) {
  return (
    <Field label={label} hint={hint} className={className}>
      {(id) => <Textarea id={id} rows={rows} value={value} onChange={(e) => onChange(e.target.value)} />}
    </Field>
  );
}

export const selectClass =
  "h-8 w-full rounded-lg border border-input bg-white px-2 text-sm outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50";

export function SelectField({ label, value, onChange, options, hint, className }: {
  label: string; value: string; onChange: (v: string) => void; options: { value: string; label: string }[];
  hint?: string; className?: string;
}) {
  return (
    <Field label={label} hint={hint} className={className}>
      {(id) => (
        <select id={id} className={selectClass} value={value} onChange={(e) => onChange(e.target.value)}>
          {options.map((o) => (
            <option key={o.value} value={o.value}>{o.label}</option>
          ))}
        </select>
      )}
    </Field>
  );
}

/** Controlled dialog wrapper with a form, busy state and error toast. */
export function FormDialog({ open, onOpenChange, title, description, submitLabel = "Save", onSubmit, children, destructive, wide }: {
  open: boolean; onOpenChange: (o: boolean) => void; title: string; description?: React.ReactNode; submitLabel?: string;
  onSubmit: () => Promise<unknown>; children?: React.ReactNode; destructive?: boolean; wide?: boolean;
}) {
  const [busy, setBusy] = useState(false);
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className={cn(wide ? "sm:max-w-2xl" : "sm:max-w-md", "max-h-[90vh] overflow-y-auto")}>
        <form
          className="grid gap-4"
          onSubmit={async (e) => {
            e.preventDefault();
            setBusy(true);
            try {
              await onSubmit();
              onOpenChange(false);
            } catch (err) {
              toast.error(errorMessage(err));
            } finally {
              setBusy(false);
            }
          }}
        >
          <DialogHeader>
            <DialogTitle>{title}</DialogTitle>
            {description && <DialogDescription>{description}</DialogDescription>}
          </DialogHeader>
          {children}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>Cancel</Button>
            <Button type="submit" variant={destructive ? "destructive" : "default"} disabled={busy}>
              {busy ? "Working…" : submitLabel}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

/** Run an async action with toast feedback. Returns true on success. */
export async function act(fn: () => Promise<unknown>, success?: string): Promise<boolean> {
  try {
    await fn();
    if (success) toast.success(success);
    return true;
  } catch (e) {
    toast.error(errorMessage(e));
    return false;
  }
}

export function Section({ title, description, actions, children, className }: {
  title: string; description?: React.ReactNode; actions?: React.ReactNode; children: React.ReactNode; className?: string;
}) {
  return (
    <section className={cn("rounded-xl border bg-card p-4 sm:p-5", className)} aria-label={title}>
      <div className="mb-4 flex flex-wrap items-start justify-between gap-2">
        <div>
          <h2 className="text-base font-semibold">{title}</h2>
          {description && <p className="mt-0.5 text-sm text-muted-foreground">{description}</p>}
        </div>
        {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
      </div>
      {children}
    </section>
  );
}

export function KeyValue({ items }: { items: [string, React.ReactNode][] }) {
  return (
    <dl className="grid gap-x-6 gap-y-2 text-sm sm:grid-cols-[max-content_1fr]">
      {items.map(([k, v]) => (
        <div key={k} className="contents">
          <dt className="text-muted-foreground">{k}</dt>
          <dd className="font-medium break-words">{v ?? "—"}</dd>
        </div>
      ))}
    </dl>
  );
}

export function Pager({ total, limit, offset, onChange }: { total: number; limit: number; offset: number; onChange: (o: number) => void }) {
  if (total <= limit) return null;
  const page = Math.floor(offset / limit) + 1;
  const pages = Math.ceil(total / limit);
  return (
    <nav aria-label="Pagination" className="mt-4 flex items-center justify-between text-sm">
      <span className="text-muted-foreground">Page {page} of {pages} · {total} total</span>
      <div className="flex gap-2">
        <Button variant="outline" size="sm" disabled={offset === 0} onClick={() => onChange(Math.max(0, offset - limit))}>Previous</Button>
        <Button variant="outline" size="sm" disabled={offset + limit >= total} onClick={() => onChange(offset + limit)}>Next</Button>
      </div>
    </nav>
  );
}

/** Accessible bar chart (SVG with a data table fallback for screen readers). */
export function BarChart({ data, label, format = (v: number) => String(v) }: {
  data: { label: string; value: number; secondary?: number }[]; label: string; format?: (v: number) => string;
}) {
  const max = Math.max(1, ...data.map((d) => d.value));
  const scale = max * 1.15; // headroom so the tallest bar never fills the plot
  const W = 600, H = 160;
  const slots = Math.max(data.length, 14);
  const slot = W / slots;
  const bw = Math.min(slot * 0.7, 36);
  return (
    <figure>
      <svg viewBox={`0 0 ${W} ${H + 20}`} className="w-full" role="img" aria-label={`${label}: ${data.length} data points, maximum ${format(max)}`}>
        <line x1={0} y1={H} x2={W} y2={H} stroke="#cbd5e1" strokeWidth={1} />
        {data.map((d, i) => {
          const h = (d.value / scale) * H;
          const sh = d.secondary ? (d.secondary / scale) * H : 0;
          const x = (slots - data.length + i) * slot + (slot - bw) / 2; // newest at the right
          return (
            <g key={d.label}>
              <title>{`${d.label}: ${format(d.value)}${d.secondary ? ` (simulated ${format(d.secondary)})` : ""}`}</title>
              <rect x={x} y={H - h} width={bw} height={h} fill="#111827" rx={1} />
              {sh > 0 && <rect x={x} y={H - sh} width={bw} height={sh} fill="#c6a15b" rx={1} />}
            </g>
          );
        })}
        {data.length > 0 && (
          <>
            <text x={0} y={H + 15} fontSize={11} fill="#4b5563">{data[0]!.label}</text>
            <text x={W} y={H + 15} fontSize={11} fill="#4b5563" textAnchor="end">{data[data.length - 1]!.label}</text>
          </>
        )}
      </svg>
      <figcaption className="sr-only">
        <table>
          <caption>{label}</caption>
          <tbody>{data.map((d) => <tr key={d.label}><th>{d.label}</th><td>{format(d.value)}</td></tr>)}</tbody>
        </table>
      </figcaption>
    </figure>
  );
}

export function rupeesToPaise(v: string): number {
  const n = Number(v);
  return Number.isFinite(n) ? Math.round(n * 100) : NaN;
}

/** A link styled as a button (base-ui Button rendering an anchor). */
export function LinkButton({ href, children, variant = "default", size = "default", className }: {
  href: string; children: React.ReactNode; variant?: "default" | "outline" | "secondary" | "ghost" | "link" | "destructive";
  size?: "default" | "sm" | "xs" | "lg"; className?: string;
}) {
  return (
    <Link href={href} className={cn(buttonVariants({ variant, size }), className)}>
      {children}
    </Link>
  );
}
