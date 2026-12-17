"use client";

/** Customer submissions from the website form: list, search, review in the existing client form, approve into ONE
 * client record, reject, delete. Backend: /api/v1/admin/submissions. */
import { Search, Trash2 } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { toast } from "sonner";

import { EmptyState, ErrorState, Loading, PageHeader, useApi } from "@/components/app/common";
import { formFrom, IdentityEditor, StateBadge, type IdentityDetail, type IdentityForm, type IdentitySummary } from "@/components/admin/identity";
import { act, LinkButton, Pager, Section, selectClass } from "@/components/console/ui";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api } from "@/lib/api";
import { designByCode } from "@/lib/card-designs";
import { date } from "@/lib/format";
import type { Brochure } from "@/lib/types";
import { cn } from "@/lib/utils";

export type SubmissionStatus = "new" | "under_review" | "approved" | "published" | "rejected";
type Summary = {
  id: string; reference: string; status: SubmissionStatus; full_name: string; designation: string | null; company_name: string | null;
  mobile: string | null; email: string | null; card_design: string; card_design_name: string; created_at: string; updated_at: string; client_id: string | null;
};
type Original = Partial<IdentityForm> & { notes?: string | null };
type Detail = Summary & {
  notes: string | null; consent_at: string; consent_version: string; reviewed_at: string | null; details: IdentityForm; original: Original;
  photo_url: string | null; brochure: Brochure | null; card_front_url: string | null; card_back_url: string | null;
  similar: { submissions: { id: string; reference: string; full_name: string }[]; clients: { id: string; full_name: string }[] };
  client: IdentitySummary | null;
};

const STATUS: Record<SubmissionStatus, { label: string; cls: string }> = {
  new: { label: "New", cls: "bg-sky-50 text-sky-900 ring-sky-300" },
  under_review: { label: "Under Review", cls: "bg-amber-50 text-amber-900 ring-amber-300" },
  approved: { label: "Approved", cls: "bg-violet-50 text-violet-900 ring-violet-200" },
  published: { label: "Published", cls: "bg-emerald-50 text-emerald-800 ring-emerald-300" },
  rejected: { label: "Rejected", cls: "bg-slate-100 text-slate-700 ring-slate-300" },
};
const STATUSES = Object.keys(STATUS) as SubmissionStatus[];
const PAGE = 25;

const changed = () => window.dispatchEvent(new Event("submissions-changed"));

export function SubmissionBadge({ status }: { status: SubmissionStatus }) {
  return <span className={cn("inline-flex whitespace-nowrap rounded-full px-2 py-0.5 text-xs font-medium ring-1", STATUS[status].cls)}>{STATUS[status].label}</span>;
}

export function SubmissionList({ initialStatus }: { initialStatus?: string }) {
  const [q, setQ] = useState("");
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState<SubmissionStatus | "">(STATUSES.includes(initialStatus as SubmissionStatus) ? (initialStatus as SubmissionStatus) : "");
  const [offset, setOffset] = useState(0);
  useEffect(() => {
    const t = setTimeout(() => {
      setQuery(q);
      setOffset(0);
    }, 300);
    return () => clearTimeout(t);
  }, [q]);
  const list = useApi(() => api.get<{ total: number; items: Summary[]; counts: Record<SubmissionStatus, number> }>("/admin/submissions", { q: query, status, limit: PAGE, offset }),
    [query, status, offset]);
  return (
    <div className="space-y-5">
      <PageHeader title="Customer Submissions" description="Details customers sent through the website form. Nothing here is public until you approve and publish it." />
      <div className="flex flex-wrap items-end gap-3">
        <div className="relative min-w-60 flex-1">
          <Label htmlFor="submission-search" className="sr-only">Search submissions</Label>
          <Search className="pointer-events-none absolute left-2.5 top-2 size-4 text-muted-foreground" aria-hidden />
          <Input id="submission-search" type="search" className="pl-8" placeholder="Search by name, company, phone, email or reference" value={q} onChange={(e) => setQ(e.target.value)} />
        </div>
        <div>
          <Label htmlFor="submission-status" className="sr-only">Status</Label>
          <select id="submission-status" className={cn(selectClass, "w-52")} value={status} onChange={(e) => { setStatus(e.target.value as SubmissionStatus | ""); setOffset(0); }}>
            <option value="">All statuses</option>
            {STATUSES.map((s) => <option key={s} value={s}>{STATUS[s].label}{list.data ? ` (${list.data.counts[s]})` : ""}</option>)}
          </select>
        </div>
      </div>
      {list.error ? <ErrorState error={list.error} retry={list.reload} /> : !list.data ? <Loading /> :
        list.data.items.length === 0 ? (
          <EmptyState title={query || status ? "No matching submissions" : "No submissions yet"}
                      description={query || status ? "Try a different search or status." : "When a customer sends the Get Your Card form, it appears here."} />
        ) : (
          <>
            <p className="text-sm text-muted-foreground" role="status">{list.data.total} {list.data.total === 1 ? "submission" : "submissions"}</p>
            <ul className="divide-y rounded-xl border bg-card" aria-label="Customer submissions">
              {list.data.items.map((s) => {
                const d = designByCode(s.card_design);
                return (
                  <li key={s.id} className="grid items-center gap-x-5 gap-y-2 p-4 sm:grid-cols-[1.3fr_1.2fr_auto]">
                    <div className="min-w-0">
                      <Link href={`/admin/submissions/${s.id}`} className={cn("break-words hover:underline", s.status === "new" ? "font-semibold" : "font-medium")}>{s.full_name}</Link>
                      <p className="break-words text-sm text-muted-foreground">{[s.designation, s.company_name].filter(Boolean).join(", ") || "No company given"}</p>
                      <p className="mt-1 flex items-center gap-1.5 text-xs text-muted-foreground"><span aria-hidden className="size-3 rounded-sm ring-1 ring-black/20" style={{ background: d.face }} />{d.name}</p>
                    </div>
                    <div className="min-w-0 text-sm text-muted-foreground">
                      <p>{s.mobile}</p><p className="break-all">{s.email}</p>
                    </div>
                    <div className="flex items-center justify-between gap-4 sm:justify-end">
                      <div className="text-xs text-muted-foreground sm:text-right"><SubmissionBadge status={s.status} /><p className="mt-1">{date(s.created_at, true)}</p></div>
                      <LinkButton href={`/admin/submissions/${s.id}`} size="sm" variant="outline">{s.client_id ? "View" : "Review"}<span className="sr-only"> submission from {s.full_name}</span></LinkButton>
                    </div>
                  </li>
                );
              })}
            </ul>
            <Pager total={list.data.total} limit={PAGE} offset={offset} onChange={setOffset} />
          </>
        )}
    </div>
  );
}

const ORIGINAL: [keyof Original, string][] = [["full_name", "Full name"], ["designation", "Designation"], ["company_name", "Company"], ["mobile", "Mobile"],
  ["whatsapp", "WhatsApp / additional"], ["email", "Email"], ["website", "Website"], ["office_address", "Address"], ["about_company", "About the business"]];

function OriginalDetails({ d }: { d: Detail }) {
  const rows: [string, string][] = ORIGINAL.flatMap(([k, label]) => (d.original[k] ? [[label, String(d.original[k])] as [string, string]] : []));
  for (const l of d.original.social_links ?? []) rows.push([String(l.platform), String(l.url)]);
  rows.push(["Card design", designByCode(d.original.card_design).name]);
  return (
    <dl className="grid gap-x-4 gap-y-2 text-sm sm:grid-cols-[10rem_1fr]">
      {rows.map(([k, v], i) => <div key={i} className="contents"><dt className="capitalize text-muted-foreground">{k}</dt><dd className="whitespace-pre-line break-words">{v}</dd></div>)}
    </dl>
  );
}

export function SubmissionReview({ id }: { id: string }) {
  const router = useRouter();
  const res = useApi(() => api.get<Detail>(`/admin/submissions/${id}`), [id]);
  if (res.error) return <ErrorState error={res.error} retry={res.reload} />;
  if (!res.data) return <Loading />;
  const d = res.data;
  const update = (n: Detail) => {
    res.setData(n);
    changed();
  };
  const setStatus = (status: SubmissionStatus, msg: string) => act(async () => update(await api.post<Detail>(`/admin/submissions/${id}/status`, { status })), msg);
  const similar = [...d.similar.clients.map((c) => ({ href: `/admin/identities/${c.id}`, label: `${c.full_name} (client)` })),
    ...d.similar.submissions.map((s) => ({ href: `/admin/submissions/${s.id}`, label: `${s.full_name} (${s.reference})` }))];

  return (
    <div className="space-y-5">
      <PageHeader title={d.full_name}
                  description={<span className="inline-flex flex-wrap items-center gap-2">Submission {d.reference} <SubmissionBadge status={d.status} /></span>}
                  actions={<LinkButton href="/admin/submissions" variant="outline">Back to submissions</LinkButton>} />

      <Section title="Submission">
        <div className="space-y-4">
          <dl className="grid gap-x-4 gap-y-2 text-sm sm:grid-cols-[10rem_1fr]">
            <dt className="text-muted-foreground">Received</dt><dd>{date(d.created_at, true)}</dd>
            <dt className="text-muted-foreground">Consent</dt><dd>Agreed {date(d.consent_at, true)} (notice {d.consent_version})</dd>
            <dt className="text-muted-foreground">Card design</dt><dd>{designByCode(d.card_design).name}</dd>
            <dt className="text-muted-foreground">Customer&apos;s notes</dt><dd className="whitespace-pre-line break-words" data-testid="submission-notes">{d.notes ?? "None"}</dd>
          </dl>
          {similar.length > 0 && !d.client && (
            <p role="note" className="rounded-lg border border-amber-300 bg-amber-50 px-3 py-2 text-sm text-amber-900">
              The same email address is also used by:{" "}
              {similar.map((s, i) => <span key={s.href}>{i > 0 && ", "}<Link href={s.href} className="font-medium underline underline-offset-4">{s.label}</Link></span>)}.
              Check that this is not a repeat before you approve.</p>
          )}
          <div className="flex flex-wrap gap-2">
            {d.status === "new" && <Button size="sm" variant="outline" onClick={() => setStatus("under_review", "Marked as under review")}>Mark as under review</Button>}
            {(d.status === "new" || d.status === "under_review") && (
              <Button size="sm" variant="outline" onClick={() => confirm(`Reject the submission from ${d.full_name}? No client is created. You can reopen it later.`) && setStatus("rejected", "Submission rejected")}>Reject</Button>
            )}
            {d.status === "rejected" && <Button size="sm" variant="outline" onClick={() => setStatus("under_review", "Submission reopened")}>Reopen</Button>}
            <Button size="sm" variant="destructive" onClick={async () => {
              if (!confirm(`Permanently delete the submission from ${d.full_name}?${d.client ? " The client record, profile and QR code created from it are kept." : ""} This cannot be undone.`)) return;
              if (await act(() => api.del(`/admin/submissions/${id}`), "Submission deleted")) {
                changed();
                router.replace("/admin/submissions");
              }
            }}><Trash2 aria-hidden /> Delete submission</Button>
          </div>
          <details open={!!d.client}>
            <summary className="cursor-pointer text-sm font-medium">What the customer sent</summary>
            <div className="mt-3 rounded-lg bg-muted/50 p-4"><OriginalDetails d={d} /></div>
          </details>
        </div>
      </Section>

      {d.client ? (
        <Section title="Client record" description="This submission has been approved. Edit, publish, download the QR code and print the card on the client's page.">
          <div className="flex flex-wrap items-center gap-3">
            <p className="font-medium">{d.client.full_name}</p><StateBadge state={d.client.state} />
            <LinkButton href={`/admin/identities/${d.client.id}`}>Open client</LinkButton>
          </div>
        </Section>
      ) : (
        <>
          <p className="text-sm text-muted-foreground">The customer&apos;s details are filled in below. Correct or complete them, add a photo or brochure, then approve.</p>
          <IdentityEditor key={d.updated_at} type="visiting" prefill={formFrom(d.details)} cardUrls={{ front: d.card_front_url, back: d.card_back_url }}
                          submission={{
                            photoUrl: d.photo_url, brochure: d.brochure,
                            onSave: async (body) => {
                              update(await api.put<Detail>(`/admin/submissions/${id}`, body));
                              toast.success("Review saved");
                            },
                            onApprove: async (body, publish) => {
                              const r = await api.post<{ created: boolean; client_id: string; client: IdentityDetail }>(`/admin/submissions/${id}/approve`, { details: body, publish });
                              changed();
                              toast.success(r.client.published ? "Client created and published" : "Client created");
                              router.push(`/admin/identities/${r.client_id}${r.client.published ? "" : "?created=1"}`);
                            },
                          }} />
        </>
      )}
    </div>
  );
}
