"use client";

import { useState } from "react";
import { toast } from "sonner";

import { EmptyState, ErrorState, Loading, PageHeader, StatusBadge, useApi } from "@/components/app/common";
import { NativeSelect } from "@/components/dashboard/fields";
import { Button } from "@/components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { api, errorMessage } from "@/lib/api";
import { date } from "@/lib/format";

interface AccessRequest {
  id: string; profile_id: string; profile_name: string; profile_slug: string;
  requester: { id: string; name: string; email: string }; message: string | null;
  status: "pending" | "approved" | "denied"; requested_at: string; reviewed_at: string | null;
}

function Incoming() {
  const { data, error, loading, reload } = useApi(() => api.get<AccessRequest[]>("/access-requests", { direction: "incoming" }), []);
  const [expiry, setExpiry] = useState<Record<string, string>>({});
  const decide = async (r: AccessRequest, decision: "approved" | "denied") => {
    try {
      const d = expiry[r.id] ?? "30";
      await api.post(`/access-requests/${r.id}/decision`, { decision, expires_in_days: d === "0" ? null : Number(d) });
      toast.success(decision === "approved" ? "Access granted" : "Request denied");
      await reload();
    } catch (e) {
      toast.error(errorMessage(e));
    }
  };
  if (loading && !data) return <Loading />;
  if (error) return <ErrorState error={error} retry={reload} />;
  if (!data?.length) return <EmptyState title="No requests" description="When someone asks to see private details of your profile, it appears here." />;
  return (
    <ul className="space-y-3">
      {data.map((r) => (
        <li key={r.id} className="rounded-xl border bg-card p-4 text-sm">
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-medium">{r.requester.name}</span>
            <span className="text-muted-foreground">({r.requester.email})</span>
            <span className="text-muted-foreground">→ {r.profile_name}</span>
            <StatusBadge status={r.status} />
            <span className="ml-auto text-xs text-muted-foreground">{date(r.requested_at, true)}</span>
          </div>
          {r.message && <p className="mt-2 whitespace-pre-line rounded bg-muted p-2">{r.message}</p>}
          {r.status === "pending" && (
            <div className="mt-3 flex flex-wrap items-center gap-2">
              <NativeSelect aria-label="Access duration" className="w-40" value={expiry[r.id] ?? "30"}
                            onChange={(e) => setExpiry((x) => ({ ...x, [r.id]: e.target.value }))}>
                <option value="7">For 7 days</option><option value="30">For 30 days</option>
                <option value="90">For 90 days</option><option value="0">No expiry</option>
              </NativeSelect>
              <Button size="sm" onClick={() => decide(r, "approved")}>Approve</Button>
              <Button size="sm" variant="outline" onClick={() => decide(r, "denied")}>Deny</Button>
            </div>
          )}
        </li>
      ))}
    </ul>
  );
}

function Outgoing() {
  const { data, error, loading, reload } = useApi(() => api.get<AccessRequest[]>("/access-requests", { direction: "outgoing" }), []);
  if (loading && !data) return <Loading />;
  if (error) return <ErrorState error={error} retry={reload} />;
  if (!data?.length) return <EmptyState title="No requests sent" description="Request access from a private profile's public page." />;
  return (
    <ul className="divide-y rounded-xl border bg-card text-sm">
      {data.map((r) => (
        <li key={r.id} className="flex flex-wrap items-center gap-2 p-3">
          <a className="font-medium hover:underline" href={`/p/${r.profile_slug}`}>{r.profile_name}</a>
          <StatusBadge status={r.status} />
          <span className="ml-auto text-xs text-muted-foreground">{date(r.requested_at, true)}</span>
        </li>
      ))}
    </ul>
  );
}

export default function AccessPage() {
  return (
    <div>
      <PageHeader title="Access requests" description="Approve who can see fields you marked “Approved viewers”. Manage share links from each profile's Sharing tab." />
      <Tabs defaultValue="incoming">
        <TabsList><TabsTrigger value="incoming">Received</TabsTrigger><TabsTrigger value="outgoing">Sent</TabsTrigger></TabsList>
        <TabsContent value="incoming" className="mt-4"><Incoming /></TabsContent>
        <TabsContent value="outgoing" className="mt-4"><Outgoing /></TabsContent>
      </Tabs>
    </div>
  );
}
