"use client";

import { useState } from "react";

import { EmptyState, ErrorState, Loading, PageHeader, StatusBadge, useApi } from "@/components/app/common";
import { act, Section, SelectField, TextField } from "@/components/console/ui";
import { Button } from "@/components/ui/button";
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { api } from "@/lib/api";
import { date } from "@/lib/format";

type Invitation = {
  id: string; email: string; name: string | null; role: string; designation: string | null; employee_code: string | null;
  profile_type: string | null; status: string; expires_at: string; accepted_at: string | null; created_at: string;
};
type Dept = { id: string; name: string };

const EMPTY = { email: "", name: "", phone: "", department_id: "", designation: "", employee_code: "", role: "member", profile_type: "visiting", joined_at: "" };

export default function InvitationsPage() {
  const list = useApi(() => api.get<Invitation[]>("/company/invitations"));
  const depts = useApi(() => api.get<Dept[]>("/company/departments"));
  const [f, setF] = useState(EMPTY);
  const [busy, setBusy] = useState(false);
  const set = (k: keyof typeof EMPTY) => (v: string) => setF({ ...f, [k]: v });

  return (
    <div className="space-y-6">
      <PageHeader title="Invitations" description="Invitations are single-use links bound to the invited email address and expire after 14 days." />
      <Section title="Invite an employee">
        <form className="grid gap-4 sm:grid-cols-2" onSubmit={async (e) => {
          e.preventDefault();
          setBusy(true);
          const ok = await act(() => api.post("/company/invitations", {
            email: f.email, name: f.name || null, phone: f.phone || null, department_id: f.department_id || null,
            designation: f.designation || null, employee_code: f.employee_code || null, role: f.role,
            profile_type: f.profile_type || null, joined_at: f.joined_at || null,
          }), `Invitation sent to ${f.email}`);
          setBusy(false);
          if (ok) { setF(EMPTY); void list.reload(); }
        }}>
          <TextField label="Work email" type="email" required value={f.email} onChange={set("email")} />
          <TextField label="Full name" value={f.name} onChange={set("name")} />
          <TextField label="Phone" type="tel" value={f.phone} onChange={set("phone")} />
          <SelectField label="Department" value={f.department_id} onChange={set("department_id")}
                       options={[{ value: "", label: "Unassigned" }, ...(depts.data ?? []).map((d) => ({ value: d.id, label: d.name }))]} />
          <TextField label="Designation" value={f.designation} onChange={set("designation")} />
          <TextField label="Employee ID" value={f.employee_code} onChange={set("employee_code")} />
          <SelectField label="Company role" value={f.role} onChange={set("role")} options={[{ value: "member", label: "Member" }, { value: "admin", label: "Administrator" }]} />
          <SelectField label="Create company profile on joining" value={f.profile_type} onChange={set("profile_type")}
                       options={[{ value: "visiting", label: "Digital visiting card" }, { value: "resume", label: "Resume card" }, { value: "", label: "No profile" }]} />
          <TextField label="Joining date" type="date" value={f.joined_at} onChange={set("joined_at")} />
          <div className="flex items-end"><Button type="submit" disabled={busy}>{busy ? "Sending…" : "Send invitation"}</Button></div>
        </form>
      </Section>
      <Section title="Sent invitations">
        {list.loading ? <Loading /> : list.error ? <ErrorState error={list.error} retry={list.reload} /> :
          !list.data?.length ? <EmptyState title="No invitations yet" /> : (
            <Table>
              <TableCaption className="sr-only">Sent invitations</TableCaption>
              <TableHeader><TableRow><TableHead>Email</TableHead><TableHead>Designation</TableHead><TableHead>Role</TableHead><TableHead>Profile</TableHead><TableHead>Status</TableHead><TableHead>Expires</TableHead><TableHead><span className="sr-only">Actions</span></TableHead></TableRow></TableHeader>
              <TableBody>
                {list.data.map((i) => (
                  <TableRow key={i.id}>
                    <TableCell><div className="font-medium">{i.email}</div>{i.name && <div className="text-xs text-muted-foreground">{i.name}</div>}</TableCell>
                    <TableCell>{i.designation ?? "—"}</TableCell>
                    <TableCell className="capitalize">{i.role}</TableCell>
                    <TableCell className="capitalize">{i.profile_type ?? "—"}</TableCell>
                    <TableCell><StatusBadge status={i.status} /></TableCell>
                    <TableCell>{i.status === "accepted" ? `Accepted ${date(i.accepted_at)}` : date(i.expires_at)}</TableCell>
                    <TableCell className="text-right">
                      {i.status === "pending" && (
                        <Button size="sm" variant="destructive" aria-label={`Revoke invitation for ${i.email}`} onClick={async () => {
                          if (await act(() => api.del(`/company/invitations/${i.id}`), "Invitation revoked")) void list.reload();
                        }}>Revoke</Button>
                      )}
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
