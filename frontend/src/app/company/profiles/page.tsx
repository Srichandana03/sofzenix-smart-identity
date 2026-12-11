"use client";

import Link from "next/link";
import { useState } from "react";

import { EmptyState, ErrorState, Loading, PageHeader, StatusBadge, useApi } from "@/components/app/common";
import { act, LinkButton, Section, selectClass } from "@/components/console/ui";
import { Button } from "@/components/ui/button";
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { api, download } from "@/lib/api";
import { date } from "@/lib/format";
import type { ProfileSummary } from "@/lib/types";

type Dept = { id: string; name: string };

export default function CompanyProfilesPage() {
  const profiles = useApi(() => api.get<ProfileSummary[]>("/profiles", { scope: "company" }));
  const depts = useApi(() => api.get<Dept[]>("/company/departments"));
  const [dept, setDept] = useState("");
  const [fmt, setFmt] = useState("png");

  return (
    <div className="space-y-6">
      <PageHeader title="Company profiles" description="Company-issued visiting and resume cards. Create new ones from the Employees page."
                  actions={<LinkButton href="/company/employees" variant="outline">Go to employees</LinkButton>} />
      <Section title="Bulk QR export" description="Download a ZIP of every active QR code of your company-issued profiles. Each code encodes only the secure resolver link.">
        <div className="flex flex-wrap items-end gap-3">
          <div>
            <label htmlFor="qr-dept" className="mb-1.5 block text-sm font-medium">Department</label>
            <select id="qr-dept" className={selectClass} value={dept} onChange={(e) => setDept(e.target.value)}>
              <option value="">All departments</option>
              {depts.data?.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
            </select>
          </div>
          <div>
            <label htmlFor="qr-fmt" className="mb-1.5 block text-sm font-medium">Format</label>
            <select id="qr-fmt" className={selectClass} value={fmt} onChange={(e) => setFmt(e.target.value)}>
              <option value="png">PNG (300 DPI)</option>
              <option value="svg">SVG (vector)</option>
            </select>
          </div>
          <Button onClick={() => act(() => download("/company/qr-export", "company-qr-codes.zip", { fmt, department_id: dept }), "Download started")}>
            Download ZIP
          </Button>
        </div>
      </Section>
      <Section title="Profiles">
        {profiles.loading ? <Loading /> : profiles.error ? <ErrorState error={profiles.error} retry={profiles.reload} /> :
          !profiles.data?.length ? <EmptyState title="No company profiles yet" description="Invite employees with a profile type, or create profiles from the Employees page." /> : (
            <Table>
              <TableCaption className="sr-only">Company-issued profiles</TableCaption>
              <TableHeader><TableRow><TableHead>Name</TableHead><TableHead>Type</TableHead><TableHead>Review</TableHead><TableHead>Visibility</TableHead><TableHead>Updated</TableHead><TableHead><span className="sr-only">Actions</span></TableHead></TableRow></TableHeader>
              <TableBody>
                {profiles.data.map((p) => (
                  <TableRow key={p.id}>
                    <TableCell><div className="font-medium">{p.display_name}</div><div className="text-xs text-muted-foreground">{p.title ?? ""}</div></TableCell>
                    <TableCell className="capitalize">{p.type}</TableCell>
                    <TableCell><StatusBadge status={p.status} /></TableCell>
                    <TableCell><StatusBadge status={p.visibility} /></TableCell>
                    <TableCell>{date(p.updated_at)}</TableCell>
                    <TableCell>
                      <div className="flex min-w-max justify-end gap-1">
                        <LinkButton size="sm" variant="outline" href={`/dashboard/profiles/${p.id}`}>Edit</LinkButton>
                        <LinkButton size="sm" variant="outline" href={`/dashboard/designs?profile=${p.id}`}>Card designs</LinkButton>
                        {p.published && <Link href={`/p/${p.slug}`} className="self-center px-2 text-sm underline underline-offset-2" target="_blank">Public page</Link>}
                      </div>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
      </Section>
    </div>
  );
}
