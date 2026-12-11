"use client";


import { EmptyState, ErrorState, Loading, PageHeader, Stat, StatusBadge, useApi } from "@/components/app/common";
import { LinkButton, Section } from "@/components/console/ui";
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { api } from "@/lib/api";
import { money } from "@/lib/format";
import type { Analytics, Company } from "@/lib/types";

type CompanyAnalytics = Analytics & {
  employees_active: number;
  employees_departed: number;
  profiles_total: number;
  profiles_published: number;
  pending_invitations: number;
  by_department: { department: string; profiles: number; views: number; qr_scans: number }[];
  spend_paise: number;
};

export default function CompanyOverview() {
  const company = useApi(() => api.get<Company>("/company"));
  const stats = useApi(() => api.get<CompanyAnalytics>("/company/analytics", { days: 30 }));

  if (company.loading) return <Loading />;
  if (company.error) return <ErrorState error={company.error} retry={company.reload} />;
  const c = company.data!;
  const s = stats.data;

  return (
    <div className="space-y-6">
      <PageHeader title={c.name} description={<span className="inline-flex items-center gap-2">Verification <StatusBadge status={c.status} /></span>}
                  actions={<LinkButton href="/company/settings" variant="outline">Branding & settings</LinkButton>} />
      {c.status !== "approved" && (
        <div role="status" className={c.status === "pending" ? "rounded-lg border border-amber-300 bg-amber-50 p-4 text-sm text-amber-900" : "rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-800"}>
          {c.status === "pending" && <p><strong>Awaiting Sofzenix verification.</strong> Invitations, bulk import and company-issued profiles unlock once your company is approved.</p>}
          {c.status === "rejected" && <p><strong>Verification was rejected.</strong> Update your details in settings and contact support.</p>}
          {c.status === "suspended" && <p><strong>Your company account is suspended.</strong> Contact Sofzenix support.</p>}
          {c.verification_notes && <p className="mt-1">Notes from Sofzenix: {c.verification_notes}</p>}
        </div>
      )}
      {stats.error ? <ErrorState error={stats.error} retry={stats.reload} /> : !s ? <Loading /> : (
        <>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <Stat label="Active employees" value={s.employees_active} hint={`${s.employees_departed} departed · ${s.pending_invitations} invited`} />
            <Stat label="Company profiles" value={s.profiles_total} hint={`${s.profiles_published} published`} />
            <Stat label="Views (30 days)" value={s.views} hint={`${s.unique_visitors} unique visitors`} />
            <Stat label="QR scans (30 days)" value={s.qr_scans} hint={`${s.contact_clicks} contact clicks`} />
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <Stat label="Card spend (paid orders)" value={money(s.spend_paise)} />
            <Stat label="vCard downloads (30 days)" value={s.vcard_downloads} />
          </div>
          <Section title="By department" description="Last 30 days">
            {s.by_department.length === 0 ? <EmptyState title="No company profiles yet" description="Invite employees or create company profiles to see department statistics." /> : (
              <Table>
                <TableCaption className="sr-only">Profile views and QR scans by department</TableCaption>
                <TableHeader><TableRow><TableHead>Department</TableHead><TableHead className="text-right">Profiles</TableHead><TableHead className="text-right">Views</TableHead><TableHead className="text-right">QR scans</TableHead></TableRow></TableHeader>
                <TableBody>
                  {s.by_department.map((d) => (
                    <TableRow key={d.department}><TableCell>{d.department}</TableCell><TableCell className="text-right">{d.profiles}</TableCell><TableCell className="text-right">{d.views}</TableCell><TableCell className="text-right">{d.qr_scans}</TableCell></TableRow>
                  ))}
                </TableBody>
              </Table>
            )}
          </Section>
        </>
      )}
      <Section title="Quick actions">
        <div className="flex flex-wrap gap-2">
          <LinkButton href="/company/invitations">Invite an employee</LinkButton>
          <LinkButton href="/company/import" variant="outline">Bulk import</LinkButton>
          <LinkButton href="/company/profiles" variant="outline">Company profiles & QR codes</LinkButton>
          <LinkButton href="/company/orders" variant="outline">Orders</LinkButton>
        </div>
      </Section>
    </div>
  );
}
