"use client";

import { Download } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { PageHeader } from "@/components/app/common";
import { TextField } from "@/components/console/ui";
import { Button } from "@/components/ui/button";
import { download, errorMessage } from "@/lib/api";

const REPORTS = [
  { kind: "orders", title: "Orders", description: "Every order with totals, GST, status and whether payment was simulated." },
  { kind: "payments", title: "Payments", description: "Gateway payment attempts, amounts, refunds and the simulated flag." },
  { kind: "refunds", title: "Refunds", description: "Refund ledger with gateway references and reasons." },
  { kind: "users", title: "Users", description: "Registrations, roles, verification and MFA status, last login." },
  { kind: "companies", title: "Companies", description: "Companies with verification status and active member counts." },
  { kind: "profiles", title: "Profiles", description: "Profiles with status, visibility, total views and QR scans." },
] as const;

export default function AdminReportsPage() {
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  return (
    <div className="space-y-6">
      <PageHeader title="Reports" description="CSV exports for finance and operations. Amounts are in rupees; each export is recorded in the audit log." />
      <div className="grid max-w-md gap-3 sm:grid-cols-2">
        <TextField label="From (created on or after)" type="date" value={from} onChange={setFrom} />
        <TextField label="To (created on or before)" type="date" value={to} onChange={setTo} />
      </div>
      <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {REPORTS.map((r) => (
          <li key={r.kind} className="flex flex-col justify-between gap-3 rounded-xl border bg-card p-4">
            <div>
              <h2 className="font-semibold">{r.title}</h2>
              <p className="mt-1 text-sm text-muted-foreground">{r.description}</p>
            </div>
            <Button variant="outline" disabled={busy === r.kind} onClick={async () => {
              setBusy(r.kind);
              try {
                await download(`/admin/reports/${r.kind}.csv`, `sofzenix-${r.kind}.csv`, { from: from || undefined, to: to || undefined });
              } catch (e) {
                toast.error(errorMessage(e));
              } finally {
                setBusy(null);
              }
            }}><Download /> {busy === r.kind ? "Preparing…" : "Download CSV"}</Button>
          </li>
        ))}
      </ul>
    </div>
  );
}
