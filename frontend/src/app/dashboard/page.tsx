"use client";

import { Plus } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { useAuth } from "@/components/app/auth-provider";
import { EmptyState, ErrorState, Loading, PageHeader, Stat, StatusBadge, useApi } from "@/components/app/common";
import { DailyChart } from "@/components/dashboard/bar-chart";
import { NativeSelect } from "@/components/dashboard/fields";
import { ButtonLink } from "@/components/public/button-link";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { api } from "@/lib/api";
import { date, humanize, money } from "@/lib/format";
import type { Analytics, OrderSummary, ProfileSummary } from "@/lib/types";

export default function DashboardHome() {
  const { me } = useAuth();
  const [days, setDays] = useState("30");
  const analytics = useApi(() => api.get<Analytics>("/analytics/me", { days }), [days]);
  const profiles = useApi(() => api.get<ProfileSummary[]>("/profiles", { scope: "mine" }), []);
  const orders = useApi(() => api.get<OrderSummary[]>("/orders", { scope: "mine" }), []);
  const a = analytics.data;

  return (
    <div className="space-y-6">
      <PageHeader title={`Welcome${me ? `, ${me.name.split(" ")[0]}` : ""}`} description="Your digital identity at a glance."
                  actions={<ButtonLink href="/dashboard/profiles?new=1"><Plus /> New profile</ButtonLink>} />
      <section aria-labelledby="perf" className="space-y-3">
        <div className="flex items-center justify-between">
          <h2 id="perf" className="text-lg font-medium">Performance</h2>
          <NativeSelect aria-label="Period" className="w-36" value={days} onChange={(e) => setDays(e.target.value)}>
            <option value="7">Last 7 days</option><option value="30">Last 30 days</option><option value="90">Last 90 days</option>
          </NativeSelect>
        </div>
        {analytics.error ? <ErrorState error={analytics.error} retry={analytics.reload} /> : !a ? <Loading /> : (
          <>
            <div className="grid grid-cols-2 gap-3 md:grid-cols-3 lg:grid-cols-6">
              <Stat label="Profile views" value={a.views} />
              <Stat label="Unique visitors" value={a.unique_visitors} />
              <Stat label="QR scans" value={a.qr_scans} />
              <Stat label="Contact clicks" value={a.contact_clicks} />
              <Stat label="vCard saves" value={a.vcard_downloads} />
              <Stat label="Resume downloads" value={a.resume_downloads} />
            </div>
            <Card><CardContent className="pt-4"><DailyChart data={a.daily} /></CardContent></Card>
          </>
        )}
      </section>
      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader><CardTitle>Your profiles</CardTitle></CardHeader>
          <CardContent>
            {profiles.error ? <ErrorState error={profiles.error} retry={profiles.reload} /> : !profiles.data ? <Loading /> : profiles.data.length ? (
              <ul className="divide-y text-sm">
                {profiles.data.slice(0, 5).map((p) => (
                  <li key={p.id} className="flex items-center gap-2 py-2">
                    <Link className="flex-1 font-medium hover:underline" href={`/dashboard/profiles/${p.id}`}>{p.display_name}</Link>
                    <span className="text-xs text-muted-foreground">{humanize(p.type)}</span>
                    <StatusBadge status={p.status} />
                  </li>
                ))}
              </ul>
            ) : <EmptyState title="No profiles yet" description="Create a visiting card or resume profile to get started."
                            action={<ButtonLink href="/dashboard/profiles?new=1">Create profile</ButtonLink>} />}
          </CardContent>
        </Card>
        <Card>
          <CardHeader><CardTitle>Recent orders</CardTitle></CardHeader>
          <CardContent>
            {orders.error ? <ErrorState error={orders.error} retry={orders.reload} /> : !orders.data ? <Loading /> : orders.data.length ? (
              <ul className="divide-y text-sm">
                {orders.data.slice(0, 5).map((o) => (
                  <li key={o.id} className="flex items-center gap-2 py-2">
                    <Link className="flex-1 font-medium hover:underline" href={`/dashboard/orders/${o.id}`}>{o.order_number}</Link>
                    <span className="text-xs text-muted-foreground">{date(o.created_at)} · {money(o.total_paise)}</span>
                    <StatusBadge status={o.status} />
                  </li>
                ))}
              </ul>
            ) : <p className="text-sm text-muted-foreground">No orders yet. Approved card designs can be ordered as PVC cards.</p>}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
