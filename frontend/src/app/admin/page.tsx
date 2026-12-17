"use client";

import { FileUser, IdCard, Inbox, Plus, QrCode, UserPlus, Users } from "lucide-react";
import Link from "next/link";

import { ErrorState, Loading, PageHeader, Stat, useApi } from "@/components/app/common";
import { KIND, StateBadge, type IdentitySummary } from "@/components/admin/identity";
import { LinkButton, Section } from "@/components/console/ui";
import { api } from "@/lib/api";
import { COMMERCE_ENABLED } from "@/lib/features";
import { date } from "@/lib/format";
import { cn } from "@/lib/utils";

type Counts = { total: number; published: number; draft: number; inactive: number };
type Stats = { visiting: Counts; resume: Counts; scans_30d: number; qr_codes: number; recent: IdentitySummary[];
  public_web_url: string; qr_warning: string | null; submissions_new: number };

export default function AdminOverview() {
  const s = useApi(() => api.get<Stats>("/admin/identities/stats"));
  if (s.loading) return <Loading />;
  if (s.error) return <ErrorState error={s.error} retry={s.reload} />;
  const d = s.data!;
  if (!COMMERCE_ENABLED) return <ClientDashboard d={d} />;
  return (
    <div className="space-y-6">
      <PageHeader title="Dashboard" description="Digital visiting cards and employee digital resumes managed by Sofzenix staff." />
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Stat label="Digital visiting cards" value={d.visiting.total} hint={`${d.visiting.published} published · ${d.visiting.draft} not published · ${d.visiting.inactive} deactivated`} />
        <Stat label="Employee digital resumes" value={d.resume.total} hint={`${d.resume.published} published · ${d.resume.draft} not published · ${d.resume.inactive} deactivated`} />
        <Stat label="Active QR codes" value={d.qr_codes} hint={`Resolve at ${d.public_web_url}/q/…`} />
        <Stat label="QR scans, last 30 days" value={d.scans_30d} />
      </div>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <LinkButton href={KIND.visiting.add} className="h-11"><Plus aria-hidden /> Add visiting card</LinkButton>
        <LinkButton href={KIND.resume.add} className="h-11"><Plus aria-hidden /> Add employee resume</LinkButton>
        <LinkButton href={KIND.visiting.list} variant="outline" className="h-11"><IdCard aria-hidden /> Manage visiting cards</LinkButton>
        <LinkButton href={KIND.resume.list} variant="outline" className="h-11"><FileUser aria-hidden /> Manage resumes</LinkButton>
      </div>
      <Section title="Recently updated" actions={<LinkButton href="/admin/qr" size="sm" variant="outline"><QrCode aria-hidden /> QR codes</LinkButton>}>
        {d.recent.length === 0 ? <p className="text-sm text-muted-foreground">No profiles yet. Add the first visiting card or resume.</p> : (
          <ul className="divide-y">
            {d.recent.map((x) => (
              <li key={x.id} className="flex flex-wrap items-center gap-3 py-2.5">
                <div className="min-w-48 flex-1">
                  <Link href={`/admin/identities/${x.id}`} className="font-medium hover:underline">{x.full_name}</Link>
                  <p className="text-xs text-muted-foreground">{x.type === "resume" ? "Employee resume" : "Visiting card"} · updated {date(x.updated_at, true)}</p>
                </div>
                <StateBadge state={x.state} />
              </li>
            ))}
          </ul>
        )}
      </Section>
    </div>
  );
}

/** Final client scope: one administrator managing clients' visiting cards. */
function ClientDashboard({ d }: { d: Stats }) {
  const recent = d.recent.filter((x) => x.type === "visiting");
  return (
    <div className="space-y-6">
      <PageHeader title="Dashboard" description="Clients' visiting cards, their Sofzenix links and QR codes." />
      <Link href={d.submissions_new ? "/admin/submissions?status=new" : "/admin/submissions"} data-testid="new-submissions"
            className={cn("flex flex-wrap items-center gap-x-4 gap-y-2 rounded-xl border p-4 transition-colors", d.submissions_new ? "border-gold bg-gold/10 hover:bg-gold/20" : "bg-card hover:bg-muted")}>
        <Inbox className="size-5 text-gold-ink" aria-hidden />
        <span className="font-medium">{d.submissions_new === 0 ? "No new customer submissions"
          : `${d.submissions_new} new customer ${d.submissions_new === 1 ? "submission" : "submissions"}`}</span>
        <span className="text-sm text-muted-foreground">{d.submissions_new ? "waiting for your review" : "Requests sent from the website appear here"}</span>
        <span className="ml-auto text-sm font-medium underline underline-offset-4">Open Customer Submissions</span>
      </Link>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Stat label="Clients" value={d.visiting.total} hint={`${d.visiting.published} published · ${d.visiting.draft} not published`} />
        <Stat label="Published" value={d.visiting.published} />
        <Stat label="Active QR codes" value={d.qr_codes} hint={`Open at ${d.public_web_url}/q/…`} />
        <Stat label="QR scans, last 30 days" value={d.scans_30d} />
      </div>
      <div className="grid gap-3 sm:grid-cols-3">
        <LinkButton href="/admin/clients/new" className="h-11"><UserPlus aria-hidden /> Add Client</LinkButton>
        <LinkButton href="/admin/clients" variant="outline" className="h-11"><Users aria-hidden /> Manage Clients</LinkButton>
        <LinkButton href="/admin/qr" variant="outline" className="h-11"><QrCode aria-hidden /> QR Codes</LinkButton>
      </div>
      <Section title="Recently updated clients">
        {recent.length === 0 ? <p className="text-sm text-muted-foreground">No clients yet. Add the first client.</p> : (
          <ul className="divide-y">
            {recent.map((x) => (
              <li key={x.id} className="flex flex-wrap items-center gap-3 py-2.5">
                <div className="min-w-48 flex-1">
                  <Link href={`/admin/identities/${x.id}`} className="font-medium hover:underline">{x.full_name}</Link>
                  <p className="text-xs text-muted-foreground">{[x.company_name, `updated ${date(x.updated_at, true)}`].filter(Boolean).join(" · ")}</p>
                </div>
                <StateBadge state={x.state} />
              </li>
            ))}
          </ul>
        )}
      </Section>
    </div>
  );
}
