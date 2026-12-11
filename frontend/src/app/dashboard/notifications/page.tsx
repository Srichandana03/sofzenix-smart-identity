"use client";

import Link from "next/link";
import { toast } from "sonner";

import { EmptyState, ErrorState, Loading, PageHeader, useApi } from "@/components/app/common";
import { Button } from "@/components/ui/button";
import { api, errorMessage } from "@/lib/api";
import { date } from "@/lib/format";
import type { Notification } from "@/lib/types";

export default function NotificationsPage() {
  const { data, error, loading, reload } = useApi(() => api.get<{ unread: number; items: Notification[] }>("/notifications"), []);
  const markRead = async (id?: string) => {
    try {
      await api.post(id ? `/notifications/${id}/read` : "/notifications/read-all");
      await reload();
    } catch (e) {
      toast.error(errorMessage(e));
    }
  };
  return (
    <div>
      <PageHeader title="Notifications" description={data ? `${data.unread} unread` : undefined}
                  actions={<Button variant="outline" disabled={!data?.unread} onClick={() => markRead()}>Mark all as read</Button>} />
      {loading && !data ? <Loading /> : error ? <ErrorState error={error} retry={reload} /> : data?.items.length ? (
        <ul className="divide-y rounded-xl border bg-card">
          {data.items.map((n) => (
            <li key={n.id} className={`flex gap-3 p-4 text-sm ${n.read ? "" : "bg-gold/5"}`}>
              <span aria-hidden className={`mt-1.5 size-2 shrink-0 rounded-full ${n.read ? "bg-transparent" : "bg-gold"}`} />
              <div className="min-w-0 flex-1">
                <p className="font-medium">{n.title}{!n.read && <span className="sr-only"> (unread)</span>}</p>
                <p className="text-muted-foreground">{n.message}</p>
                <p className="mt-1 text-xs text-muted-foreground">{date(n.created_at, true)}</p>
              </div>
              <div className="flex shrink-0 flex-col items-end gap-1">
                {n.link && <Link className="text-sm underline" href={n.link} onClick={() => !n.read && void markRead(n.id)}>Open</Link>}
                {!n.read && <Button size="xs" variant="ghost" onClick={() => markRead(n.id)}>Mark read</Button>}
              </div>
            </li>
          ))}
        </ul>
      ) : <EmptyState title="You're all caught up" description="Review decisions, order updates and access requests will appear here." />}
    </div>
  );
}
