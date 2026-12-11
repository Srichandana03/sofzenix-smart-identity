"use client";

import Link from "next/link";
import { useState } from "react";

import { EmptyState, ErrorState, Loading, PageHeader, StatusBadge, useApi } from "@/components/app/common";
import { selectClass } from "@/components/console/ui";
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { api } from "@/lib/api";
import { date } from "@/lib/format";

type ShipmentRow = {
  order_id: string; order_number: string; courier: string; tracking_number: string; tracking_url: string | null; status: string;
  dispatched_at: string | null; estimated_delivery: string | null; delivered_at: string | null; order_status: string;
};

export default function AdminShipmentsPage() {
  const [status, setStatus] = useState("dispatched");
  const list = useApi(() => api.get<ShipmentRow[]>("/admin/shipments", { status: status || undefined, limit: 500 }), [status]);
  return (
    <div className="space-y-6">
      <PageHeader title="Shipments" description="Courier hand-offs and delivery confirmations. Mark an order delivered from its order page." />
      <div className="max-w-xs">
        <label htmlFor="sh-status" className="sr-only">Shipment status</label>
        <select id="sh-status" className={selectClass} value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="dispatched">In transit</option><option value="delivered">Delivered</option><option value="">All</option>
        </select>
      </div>
      {list.loading ? <Loading /> : list.error ? <ErrorState error={list.error} retry={list.reload} /> :
        !list.data?.length ? <EmptyState title="No shipments" /> : (
          <div className="overflow-x-auto rounded-xl border bg-card">
            <Table>
              <TableCaption className="sr-only">Shipments</TableCaption>
              <TableHeader><TableRow><TableHead>Order</TableHead><TableHead>Courier</TableHead><TableHead>Tracking</TableHead><TableHead>Dispatched</TableHead><TableHead>ETA</TableHead><TableHead>Delivered</TableHead><TableHead>Status</TableHead></TableRow></TableHeader>
              <TableBody>
                {list.data.map((s) => (
                  <TableRow key={`${s.order_id}-${s.tracking_number}`}>
                    <TableCell><Link className="underline underline-offset-2" href={`/admin/orders/${s.order_id}`}>{s.order_number}</Link></TableCell>
                    <TableCell>{s.courier}</TableCell>
                    <TableCell>{s.tracking_url ? <a className="underline" href={s.tracking_url} target="_blank" rel="noreferrer">{s.tracking_number}</a> : s.tracking_number}</TableCell>
                    <TableCell>{date(s.dispatched_at)}</TableCell>
                    <TableCell>{date(s.estimated_delivery)}</TableCell>
                    <TableCell>{date(s.delivered_at)}</TableCell>
                    <TableCell><StatusBadge status={s.status} /></TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        )}
    </div>
  );
}
