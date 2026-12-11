"use client";

import { useMemo, useState } from "react";

import { EmptyState, ErrorState, Loading, PageHeader, StatusBadge, useApi } from "@/components/app/common";
import { FormDialog, Pager, selectClass, TextAreaField } from "@/components/console/ui";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { api } from "@/lib/api";
import { date } from "@/lib/format";
import type { Company } from "@/lib/types";

type AdminCompany = Company & { owner?: { name: string; email: string } | null; active_members?: number };
type Decision = "approved" | "rejected" | "suspended";
const PAGE = 25;
const safeUrl = (u?: string | null) => (u && /^https?:\/\//i.test(u) ? u : null);

export default function AdminCompaniesPage() {
  const [status, setStatus] = useState("pending");
  const list = useApi(() => api.get<AdminCompany[]>("/admin/companies", { status }), [status]);
  const [target, setTarget] = useState<{ c: AdminCompany; d: Decision } | null>(null);
  const [notes, setNotes] = useState("");
  const [q, setQ] = useState("");
  const [offset, setOffset] = useState(0);
  const rows = useMemo(() => {
    const needle = q.trim().toLowerCase();
    return (list.data ?? []).filter((c) => !needle || [c.name, c.email, c.gstin, c.city, c.owner?.email, c.owner?.name]
      .some((v) => v?.toLowerCase().includes(needle)));
  }, [list.data, q]);

  return (
    <div className="space-y-6">
      <PageHeader title="Companies" description="Verify company accounts before they can invite employees or issue company profiles."
                  actions={<div className="flex flex-wrap gap-2"><label htmlFor="co-q" className="sr-only">Search companies</label>
                    <Input id="co-q" type="search" placeholder="Search name, email, GSTIN…" className="w-full sm:w-56" value={q}
                           onChange={(e) => { setQ(e.target.value); setOffset(0); }} />
                    <label htmlFor="co-status" className="sr-only">Status</label>
                    <select id="co-status" className={selectClass} value={status} onChange={(e) => { setStatus(e.target.value); setOffset(0); }}>
                      <option value="pending">Pending</option><option value="approved">Approved</option><option value="rejected">Rejected</option><option value="suspended">Suspended</option><option value="">All</option>
                    </select></div>} />
      {list.loading ? <Loading /> : list.error ? <ErrorState error={list.error} retry={list.reload} /> :
        !rows.length ? <EmptyState title="No companies" description="Nothing matches this filter." /> : (
          <div className="space-y-3">
          <div className="rounded-xl border bg-card">
            <Table>
              <TableCaption className="sr-only">Companies</TableCaption>
              <TableHeader><TableRow><TableHead>Company</TableHead><TableHead>Contact</TableHead><TableHead>GSTIN</TableHead><TableHead>Size</TableHead><TableHead>Registered</TableHead><TableHead>Status</TableHead><TableHead><span className="sr-only">Actions</span></TableHead></TableRow></TableHeader>
              <TableBody>
                {rows.slice(offset, offset + PAGE).map((c) => (
                  <TableRow key={c.id}>
                    <TableCell><div className="font-medium">{c.name}</div><div className="text-xs text-muted-foreground">{[c.industry, c.city, c.state].filter(Boolean).join(" · ")}</div>
                      {safeUrl(c.website) && <a href={safeUrl(c.website)!} target="_blank" rel="noopener noreferrer" className="text-xs underline">{c.website}</a>}</TableCell>
                    <TableCell><div>{c.owner?.name ?? "—"}</div>{c.owner && <div className="text-xs text-muted-foreground">{c.owner.email}</div>}<div className="text-xs text-muted-foreground">{c.email}{c.phone ? ` · ${c.phone}` : ""}</div></TableCell>
                    <TableCell>{c.gstin ?? "—"}</TableCell>
                    <TableCell>{c.employee_count ?? "—"}<div className="text-xs text-muted-foreground">{c.active_members ?? 0} active on platform</div></TableCell>
                    <TableCell>{date(c.created_at)}</TableCell>
                    <TableCell><StatusBadge status={c.status} />{c.verification_notes && <div className="mt-1 max-w-48 text-xs text-muted-foreground">{c.verification_notes}</div>}</TableCell>
                    <TableCell>
                      <div className="flex min-w-max justify-end gap-1">
                        {c.status !== "approved" && <Button size="sm" onClick={() => { setNotes(""); setTarget({ c, d: "approved" }); }}>Approve</Button>}
                        {c.status === "pending" && <Button size="sm" variant="outline" onClick={() => { setNotes(""); setTarget({ c, d: "rejected" }); }}>Reject</Button>}
                        {c.status === "approved" && <Button size="sm" variant="destructive" onClick={() => { setNotes(""); setTarget({ c, d: "suspended" }); }}>Suspend</Button>}
                      </div>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
          <Pager total={rows.length} limit={PAGE} offset={offset} onChange={setOffset} />
          </div>
        )}
      <FormDialog open={!!target} onOpenChange={(o) => !o && setTarget(null)} destructive={target?.d !== "approved"}
                  title={`${target?.d === "approved" ? "Approve" : target?.d === "rejected" ? "Reject" : "Suspend"} ${target?.c.name ?? ""}`}
                  description={target?.d === "suspended" ? "Suspending hides all company-issued profiles and blocks company administration." : "The company administrator is notified with your notes."}
                  submitLabel="Confirm"
                  onSubmit={async () => {
                    if (target!.d !== "approved" && !notes.trim()) throw new Error("Notes are required for this decision.");
                    await api.post(`/admin/companies/${target!.c.id}/verify`, { decision: target!.d, notes: notes.trim() || null });
                    await list.reload();
                  }}>
        <TextAreaField label="Notes for the company" value={notes} onChange={setNotes} />
      </FormDialog>
    </div>
  );
}
