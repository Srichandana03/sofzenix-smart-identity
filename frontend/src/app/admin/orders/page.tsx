"use client";

import { useState } from "react";

import { EmptyState, ErrorState, Loading, PageHeader, StatusBadge, useApi } from "@/components/app/common";
import { LinkButton, Pager, selectClass } from "@/components/console/ui";
import { Input } from "@/components/ui/input";
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { api } from "@/lib/api";
import { date, money } from "@/lib/format";
import type { OrderSummary, Page } from "@/lib/types";

const LIMIT = 50;

export default function AdminOrdersPage() {
  const [status, setStatus] = useState("");
  const [q, setQ] = useState("");
  const [offset, setOffset] = useState(0);
  const list = useApi(() => api.get<Page<OrderSummary>>("/admin/orders", { status, q, limit: LIMIT, offset }), [status, q, offset]);
  const statuses = useApi(() => api.get<{ value: string; label: string }[]>("/admin/order-statuses"));

  return (
    <div className="space-y-6">
      <PageHeader title="Orders" description="All PVC card orders. Open an order to queue it, change status, refund or ship." />
      <div className="grid gap-3 sm:grid-cols-[1fr_220px]">
        <div><label htmlFor="ord-q" className="sr-only">Search</label>
          <Input id="ord-q" placeholder="Order number or customer email" value={q} maxLength={60} onChange={(e) => { setQ(e.target.value); setOffset(0); }} /></div>
        <div><label htmlFor="ord-status" className="sr-only">Status</label>
          <select id="ord-status" className={selectClass} value={status} onChange={(e) => { setStatus(e.target.value); setOffset(0); }}>
            <option value="">All statuses</option>
            {(statuses.data ?? []).map((s) => <option key={s.value} value={s.value}>{s.label}</option>)}
          </select></div>
      </div>
      {list.loading ? <Loading /> : list.error ? <ErrorState error={list.error} retry={list.reload} /> :
        !list.data?.items.length ? <EmptyState title="No orders found" /> : (
          <div className="rounded-xl border bg-card p-2">
            <Table>
              <TableCaption className="sr-only">Orders, newest first</TableCaption>
              <TableHeader><TableRow><TableHead>Order</TableHead><TableHead>Placed</TableHead><TableHead className="text-right">Cards</TableHead><TableHead className="text-right">Total</TableHead><TableHead>Payment</TableHead><TableHead>Status</TableHead><TableHead><span className="sr-only">Open</span></TableHead></TableRow></TableHeader>
              <TableBody>
                {list.data.items.map((o) => (
                  <TableRow key={o.id}>
                    <TableCell className="font-medium">{o.order_number}{o.company_id && <span className="ml-2 rounded bg-sky-100 px-1.5 text-xs text-sky-800">company</span>}{o.simulated_payment && <span className="ml-1 rounded bg-amber-100 px-1.5 text-xs text-amber-900">simulated</span>}</TableCell>
                    <TableCell>{date(o.created_at, true)}</TableCell>
                    <TableCell className="text-right">{o.item_count}</TableCell>
                    <TableCell className="text-right">{money(o.total_paise, o.currency)}</TableCell>
                    <TableCell><StatusBadge status={o.payment_status} /></TableCell>
                    <TableCell><StatusBadge status={o.status} /></TableCell>
                    <TableCell className="text-right"><LinkButton size="sm" variant="outline" href={`/admin/orders/${o.id}`}>Manage</LinkButton></TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
            <div className="px-2 pb-2"><Pager total={list.data.total} limit={LIMIT} offset={offset} onChange={setOffset} /></div>
          </div>
        )}
    </div>
  );
}
