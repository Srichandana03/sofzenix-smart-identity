"use client";

import Link from "next/link";

import { EmptyState, ErrorState, Loading, PageHeader, StatusBadge, useApi } from "@/components/app/common";
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { api } from "@/lib/api";
import { date, money } from "@/lib/format";

type PaymentRow = {
  id: string; order_id: string; gateway: string; is_simulated: boolean; gateway_order_id: string; gateway_payment_id: string | null;
  amount_paise: number; refunded_paise: number; status: string; paid_at: string | null; created_at: string;
};

export default function AdminPaymentsPage() {
  const list = useApi(() => api.get<PaymentRow[]>("/admin/payments", { limit: 500 }));
  const rows = list.data ?? [];
  const simulated = rows.filter((p) => p.is_simulated).length;
  return (
    <div className="space-y-6">
      <PageHeader title="Payments" description="Latest 500 payment attempts across all gateways." />
      {simulated > 0 && (
        <div role="note" className="rounded-lg border border-amber-300 bg-amber-50 px-3 py-2 text-sm text-amber-900">
          {simulated} payment{simulated === 1 ? "" : "s"} below went through the <strong>simulated development adapter</strong>. They are marked SIMULATED and represent no real money.
        </div>
      )}
      {list.loading ? <Loading /> : list.error ? <ErrorState error={list.error} retry={list.reload} /> :
        !rows.length ? <EmptyState title="No payments yet" /> : (
          <div className="rounded-xl border bg-card">
            <Table>
              <TableCaption className="sr-only">Payments, newest first</TableCaption>
              <TableHeader><TableRow><TableHead>Created</TableHead><TableHead>Gateway</TableHead><TableHead>Gateway IDs</TableHead><TableHead className="text-right">Amount</TableHead><TableHead className="text-right">Refunded</TableHead><TableHead>Status</TableHead><TableHead>Order</TableHead></TableRow></TableHeader>
              <TableBody>
                {rows.map((p) => (
                  <TableRow key={p.id} className={p.is_simulated ? "bg-amber-50/50" : ""}>
                    <TableCell>{date(p.created_at, true)}</TableCell>
                    <TableCell>{p.gateway}{p.is_simulated && <span className="ml-2 rounded bg-amber-200 px-1.5 text-xs font-semibold text-amber-900">SIMULATED</span>}</TableCell>
                    <TableCell className="font-mono text-xs">{p.gateway_order_id}{p.gateway_payment_id && <div>{p.gateway_payment_id}</div>}</TableCell>
                    <TableCell className="text-right">{money(p.amount_paise)}</TableCell>
                    <TableCell className="text-right">{p.refunded_paise ? money(p.refunded_paise) : "—"}</TableCell>
                    <TableCell><StatusBadge status={p.status} />{p.paid_at && <div className="text-xs text-muted-foreground">{date(p.paid_at, true)}</div>}</TableCell>
                    <TableCell><Link href={`/admin/orders/${p.order_id}`} className="underline underline-offset-2">Open order</Link></TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        )}
    </div>
  );
}
