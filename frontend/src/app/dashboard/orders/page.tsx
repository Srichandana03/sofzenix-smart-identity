"use client";

import Link from "next/link";

import { EmptyState, ErrorState, Loading, PageHeader, StatusBadge, useApi } from "@/components/app/common";
import { ButtonLink } from "@/components/public/button-link";
import { api } from "@/lib/api";
import { date, money } from "@/lib/format";
import type { OrderSummary } from "@/lib/types";

export default function OrdersPage() {
  const { data, error, loading, reload } = useApi(() => api.get<OrderSummary[]>("/orders", { scope: "mine" }), []);
  return (
    <div>
      <PageHeader title="Orders" description="PVC card orders, payments and delivery." />
      {loading && !data ? <Loading /> : error ? <ErrorState error={error} retry={reload} /> : data?.length ? (
        <div className="overflow-x-auto rounded-xl border bg-card">
          <table className="w-full text-sm">
            <caption className="sr-only">Your orders</caption>
            <thead className="border-b text-left text-muted-foreground">
              <tr><th className="p-3 font-medium">Order</th><th className="p-3 font-medium">Placed</th><th className="p-3 font-medium">Items</th>
                <th className="p-3 font-medium">Status</th><th className="p-3 font-medium">Payment</th><th className="p-3 text-right font-medium">Total</th></tr>
            </thead>
            <tbody className="divide-y">
              {data.map((o) => (
                <tr key={o.id}>
                  <td className="p-3"><Link className="font-medium hover:underline" href={`/dashboard/orders/${o.id}`}>{o.order_number}</Link>
                    {o.simulated_payment && <span className="ml-1.5 rounded bg-amber-100 px-1 text-xs text-amber-900">Simulated</span>}</td>
                  <td className="p-3">{date(o.created_at)}</td>
                  <td className="p-3">{o.item_count}</td>
                  <td className="p-3"><StatusBadge status={o.status} /></td>
                  <td className="p-3"><StatusBadge status={o.payment_status} /></td>
                  <td className="p-3 text-right">{money(o.total_paise)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <EmptyState title="No orders yet" description="Once a card design is approved you can order printed PVC cards."
                    action={<ButtonLink href="/dashboard/designs">Go to designs</ButtonLink>} />
      )}
    </div>
  );
}
