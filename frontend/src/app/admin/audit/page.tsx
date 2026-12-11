"use client";

import { useState } from "react";

import { EmptyState, ErrorState, Loading, PageHeader, useApi } from "@/components/app/common";
import { Pager } from "@/components/console/ui";
import { Input } from "@/components/ui/input";
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { api } from "@/lib/api";
import { date } from "@/lib/format";
import type { Page } from "@/lib/types";

type Log = { id: string; actor: string | null; action: string; entity_type: string | null; entity_id: string | null; meta: Record<string, unknown> | null; created_at: string };
const LIMIT = 100;

export default function AuditPage() {
  const [action, setAction] = useState("");
  const [entity, setEntity] = useState("");
  const [offset, setOffset] = useState(0);
  const list = useApi(() => api.get<Page<Log>>("/admin/audit-logs", { action, entity_type: entity, limit: LIMIT, offset }), [action, entity, offset]);
  return (
    <div className="space-y-6">
      <PageHeader title="Audit log" description="Security-relevant and back-office actions. Entries are append-only." />
      <div className="grid gap-3 sm:grid-cols-2">
        <div><label htmlFor="au-action" className="text-sm font-medium">Action prefix</label>
          <Input id="au-action" className="mt-1.5" placeholder="e.g. auth. or order." value={action} onChange={(e) => { setAction(e.target.value); setOffset(0); }} /></div>
        <div><label htmlFor="au-entity" className="text-sm font-medium">Entity type</label>
          <Input id="au-entity" className="mt-1.5" placeholder="e.g. user, order, profile" value={entity} onChange={(e) => { setEntity(e.target.value); setOffset(0); }} /></div>
      </div>
      {list.loading ? <Loading /> : list.error ? <ErrorState error={list.error} retry={list.reload} /> :
        !list.data?.items.length ? <EmptyState title="No audit entries" /> : (
          <div className="rounded-xl border bg-card p-2">
            <Table>
              <TableCaption className="sr-only">Audit log entries, newest first</TableCaption>
              <TableHeader><TableRow><TableHead>Time</TableHead><TableHead>Actor</TableHead><TableHead>Action</TableHead><TableHead>Entity</TableHead><TableHead>Details</TableHead></TableRow></TableHeader>
              <TableBody>
                {list.data.items.map((a) => (
                  <TableRow key={a.id}>
                    <TableCell className="whitespace-nowrap">{date(a.created_at, true)}</TableCell>
                    <TableCell>{a.actor ?? <span className="text-muted-foreground">system</span>}</TableCell>
                    <TableCell className="font-mono text-xs">{a.action}</TableCell>
                    <TableCell className="text-xs">{a.entity_type ?? "—"}{a.entity_id && <div className="font-mono text-muted-foreground">{a.entity_id.slice(0, 13)}</div>}</TableCell>
                    <TableCell className="max-w-md font-mono text-xs break-all">{a.meta && Object.keys(a.meta).length ? JSON.stringify(a.meta) : ""}</TableCell>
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
