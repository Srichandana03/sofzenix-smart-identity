"use client";

import Link from "next/link";

import { EmptyState, ErrorState, Loading, PageHeader, StatusBadge, useApi } from "@/components/app/common";
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { api } from "@/lib/api";
import { date, money } from "@/lib/format";

type RefundRow = {
  id: string; order_id: string; order_number: string; amount_paise: number; status: string; reason: string | null;
  gateway_refund_id: string | null; is_simulated: boolean; created_at: string;
};

export default function AdminRefundsPage() {
  const list = useApi(() => api.get<RefundRow[]>("/admin/refunds", { limit: 500 }));
  return (
    <div className="space-y-6">
      <PageHeader title="Refunds" description="Refunds are issued from an order. This is the full refund ledger, newest first." />
      {list.loading ? <Loading /> : list.error ? <ErrorState error={list.error} retry={list.reload} /> :
        !list.data?.length ? <EmptyState title="No refunds yet" description="Refunds you issue from an order's page appear here." /> : (
          <div className="overflow-x-auto rounded-xl border bg-card">
            <Table>
              <TableCaption className="sr-only">Refunds</TableCaption>
              <TableHeader><TableRow><TableHead>Date</TableHead><TableHead>Order</TableHead><TableHead className="text-right">Amount</TableHead><TableHead>Status</TableHead><TableHead>Reason</TableHead><TableHead>Gateway ref</TableHead></TableRow></TableHeader>
              <TableBody>
                {list.data.map((r) => (
                  <TableRow key={r.id} className={r.is_simulated ? "bg-amber-50/50" : ""}>
                    <TableCell>{date(r.created_at, true)}</TableCell>
                    <TableCell><Link className="underline underline-offset-2" href={`/admin/orders/${r.order_id}`}>{r.order_number}</Link></TableCell>
                    <TableCell className="text-right">{money(r.amount_paise)}</TableCell>
                    <TableCell><StatusBadge status={r.status} />{r.is_simulated && <span className="ml-2 rounded bg-amber-200 px-1.5 text-xs font-semibold text-amber-900">SIMULATED</span>}</TableCell>
                    <TableCell className="max-w-xs truncate">{r.reason ?? "—"}</TableCell>
                    <TableCell className="font-mono text-xs">{r.gateway_refund_id ?? "—"}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        )}
    </div>
  );
}
