"use client";

import { AlertTriangle, Inbox, Loader2 } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { errorMessage } from "@/lib/api";
import { humanize } from "@/lib/format";
import { cn } from "@/lib/utils";

export function Logo({ className, light = false }: { className?: string; light?: boolean }) {
  return (
    <Link href="/" className={cn("inline-flex items-center gap-2 font-semibold", className)} aria-label="Sofzenix home">
      <span aria-hidden className="grid size-8 place-items-center rounded-lg bg-gold text-[#111827] font-bold font-[family-name:var(--font-poppins)]">
        S
      </span>
      <span className={cn("font-[family-name:var(--font-poppins)] tracking-tight", light ? "text-white" : "text-foreground")}>
        Sofzenix <span className={light ? "text-gold" : "text-gold-ink"}>ID</span>
      </span>
    </Link>
  );
}

export function PageHeader({ title, description, actions }: { title: string; description?: React.ReactNode; actions?: React.ReactNode }) {
  return (
    <div className="mb-6 flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
        {description && <p className="mt-1 text-sm text-muted-foreground">{description}</p>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </div>
  );
}

const TONES: Record<string, string> = {
  approved: "bg-green-50 text-green-800 border-green-200",
  active: "bg-green-50 text-green-800 border-green-200",
  paid: "bg-green-50 text-green-800 border-green-200",
  delivered: "bg-green-50 text-green-800 border-green-200",
  passed: "bg-green-50 text-green-800 border-green-200",
  public: "bg-green-50 text-green-800 border-green-200",
  ok: "bg-green-50 text-green-800 border-green-200",
  submitted: "bg-amber-50 text-amber-800 border-amber-200",
  in_review: "bg-amber-50 text-amber-800 border-amber-200",
  pending: "bg-amber-50 text-amber-800 border-amber-200",
  payment_pending: "bg-amber-50 text-amber-800 border-amber-200",
  changes_requested: "bg-orange-50 text-orange-800 border-orange-200",
  reprint: "bg-orange-50 text-orange-800 border-orange-200",
  unlisted: "bg-sky-50 text-sky-800 border-sky-200",
  private: "bg-slate-100 text-slate-700 border-slate-200",
  rejected: "bg-red-50 text-red-800 border-red-200",
  suspended: "bg-red-50 text-red-800 border-red-200",
  failed: "bg-red-50 text-red-800 border-red-200",
  payment_failed: "bg-red-50 text-red-800 border-red-200",
  cancelled: "bg-red-50 text-red-800 border-red-200",
  disabled: "bg-red-50 text-red-800 border-red-200",
  revoked: "bg-red-50 text-red-800 border-red-200",
  departed: "bg-slate-100 text-slate-700 border-slate-200",
};

export function StatusBadge({ status, className }: { status: string; className?: string }) {
  return (
    <Badge variant="outline" className={cn("capitalize", TONES[status] ?? "bg-slate-50 text-slate-700 border-slate-200", className)}>
      {humanize(status)}
    </Badge>
  );
}

export function Loading({ label = "Loading…" }: { label?: string }) {
  return (
    <div role="status" className="flex items-center gap-2 py-10 justify-center text-sm text-muted-foreground">
      <Loader2 className="size-4 animate-spin" aria-hidden />
      {label}
    </div>
  );
}

export function ErrorState({ error, retry }: { error: unknown; retry?: () => void }) {
  return (
    <div role="alert" className="flex flex-col items-center gap-2 rounded-xl border border-red-200 bg-red-50 p-6 text-center text-sm text-red-800">
      <AlertTriangle className="size-5" aria-hidden />
      <p>{errorMessage(error)}</p>
      {retry && (
        <button onClick={retry} className="font-medium underline underline-offset-4">
          Try again
        </button>
      )}
    </div>
  );
}

export function EmptyState({ title, description, action }: { title: string; description?: string; action?: React.ReactNode }) {
  return (
    <div className="flex flex-col items-center gap-2 rounded-xl border border-dashed bg-white p-10 text-center">
      <Inbox className="size-8 text-slate" aria-hidden />
      <p className="font-medium">{title}</p>
      {description && <p className="max-w-md text-sm text-muted-foreground">{description}</p>}
      {action && <div className="mt-2">{action}</div>}
    </div>
  );
}

export function Stat({ label, value, hint }: { label: string; value: React.ReactNode; hint?: React.ReactNode }) {
  return (
    <div className="rounded-xl border bg-card p-4">
      <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">{label}</p>
      <p className="mt-1 text-2xl font-semibold font-[family-name:var(--font-poppins)]">{value}</p>
      {hint && <p className="mt-0.5 text-xs text-muted-foreground">{hint}</p>}
    </div>
  );
}

/** Small data hook: loads on mount and whenever `deps` change; `reload()` refetches. */
export function useApi<T>(loader: () => Promise<T>, deps: unknown[] = []) {
  const [data, setData] = useState<T | undefined>(undefined);
  const [error, setError] = useState<unknown>(null);
  const [loading, setLoading] = useState(true);
  const loaderRef = useRef(loader);
  useEffect(() => {
    loaderRef.current = loader;
  });
  const reload = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const d = await loaderRef.current();
      setData(d);
      return d;
    } catch (e) {
      setError(e);
      return undefined;
    } finally {
      setLoading(false);
    }
  }, []);
  useEffect(() => {
    let alive = true;
    loaderRef.current().then(
      (d) => {
        if (!alive) return;
        setData(d);
        setError(null);
      },
      (e) => alive && setError(e),
    ).finally(() => alive && setLoading(false));
    return () => {
      alive = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
  return { data, error, loading, reload, setData };
}

export function SimulatedBanner() {
  return (
    <div role="note" className="rounded-lg border border-amber-300 bg-amber-50 px-3 py-2 text-sm text-amber-900">
      <strong>Development payment adapter:</strong> payments here are simulated. No real money moves and
      invoices are not valid tax documents.
    </div>
  );
}
