"use client";

import { EmptyState, ErrorState, Loading, PageHeader, StatusBadge, useApi } from "@/components/app/common";
import { LinkButton } from "@/components/console/ui";
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { api } from "@/lib/api";
import { date, money } from "@/lib/format";
import type { OrderSummary } from "@/lib/types";

export default function CompanyOrdersPage() {
  const orders = useApi(() => api.get<OrderSummary[]>("/orders", { scope: "company" }));
  return (
    <div className="space-y-6">
      <PageHeader title="Company orders" description="PVC card orders placed for company-issued profiles."
                  actions={<LinkButton href="/company/orders/new">New bulk order</LinkButton>} />
      {orders.loading ? <Loading /> : orders.error ? <ErrorState error={orders.error} retry={orders.reload} /> :
        !orders.data?.length ? <EmptyState title="No company orders yet" description="Approved card designs of company profiles can be ordered in bulk with tiered pricing." /> : (
          <div className="rounded-xl border bg-card">
            <Table>
              <TableCaption className="sr-only">Company orders</TableCaption>
              <TableHeader><TableRow><TableHead>Order</TableHead><TableHead>Date</TableHead><TableHead className="text-right">Cards</TableHead><TableHead className="text-right">Total</TableHead><TableHead>Payment</TableHead><TableHead>Status</TableHead><TableHead><span className="sr-only">Open</span></TableHead></TableRow></TableHeader>
              <TableBody>
                {orders.data.map((o) => (
                  <TableRow key={o.id}>
                    <TableCell className="font-medium">{o.order_number}{o.simulated_payment && <span className="ml-2 rounded bg-amber-100 px-1.5 text-xs text-amber-900">simulated</span>}</TableCell>
                    <TableCell>{date(o.created_at)}</TableCell>
                    <TableCell className="text-right">{o.item_count}</TableCell>
                    <TableCell className="text-right">{money(o.total_paise, o.currency)}</TableCell>
                    <TableCell><StatusBadge status={o.payment_status} /></TableCell>
                    <TableCell><StatusBadge status={o.status} /></TableCell>
                    <TableCell className="text-right"><LinkButton size="sm" variant="outline" href={`/dashboard/orders/${o.id}`}>View</LinkButton></TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        )}
    </div>
  );
}
