"use client";

import Link from "next/link";
import { useState } from "react";

import { EmptyState, ErrorState, Loading, PageHeader, StatusBadge, useApi } from "@/components/app/common";
import { act, FormDialog, Section, selectClass, SelectField, TextField } from "@/components/console/ui";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { api } from "@/lib/api";
import type { Member } from "@/lib/types";

type Dept = { id: string; name: string; member_count: number };

export default function EmployeesPage() {
  const [q, setQ] = useState("");
  const [dept, setDept] = useState("");
  const [status, setStatus] = useState("active");
  const depts = useApi(() => api.get<Dept[]>("/company/departments"));
  const members = useApi(() => api.get<Member[]>("/company/members", { q, department_id: dept, status }), [q, dept, status]);
  const [editing, setEditing] = useState<Member | null>(null);
  const [leaving, setLeaving] = useState<Member | null>(null);
  const [issuing, setIssuing] = useState<Member | null>(null);

  return (
    <div className="space-y-6">
      <PageHeader title="Employees" description="Your company directory. Company administrators manage company-issued profiles; employees' personal profiles stay private to them." />
      <Section title="Directory">
        <div className="mb-4 grid gap-3 sm:grid-cols-[1fr_200px_160px]">
          <div>
            <label htmlFor="emp-search" className="sr-only">Search employees</label>
            <Input id="emp-search" placeholder="Search name, email, employee ID, designation" value={q} onChange={(e) => setQ(e.target.value)} />
          </div>
          <div>
            <label htmlFor="emp-dept" className="sr-only">Department</label>
            <select id="emp-dept" className={selectClass} value={dept} onChange={(e) => setDept(e.target.value)}>
              <option value="">All departments</option>
              {depts.data?.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
            </select>
          </div>
          <div>
            <label htmlFor="emp-status" className="sr-only">Status</label>
            <select id="emp-status" className={selectClass} value={status} onChange={(e) => setStatus(e.target.value)}>
              <option value="active">Active</option>
              <option value="departed">Departed</option>
              <option value="all">All</option>
            </select>
          </div>
        </div>
        {members.loading ? <Loading /> : members.error ? <ErrorState error={members.error} retry={members.reload} /> :
          !members.data?.length ? <EmptyState title="No employees found" description="Invite employees or run a bulk import." /> : (
            <Table>
              <TableCaption className="sr-only">Company employees</TableCaption>
              <TableHeader>
                <TableRow>
                  <TableHead>Name</TableHead><TableHead>Employee ID</TableHead><TableHead>Department</TableHead>
                  <TableHead>Designation</TableHead><TableHead>Role</TableHead><TableHead>Status</TableHead>
                  <TableHead>Company profiles</TableHead><TableHead><span className="sr-only">Actions</span></TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {members.data.map((m) => (
                  <TableRow key={m.id}>
                    <TableCell><div className="font-medium">{m.name}</div><div className="text-xs text-muted-foreground">{m.email}</div></TableCell>
                    <TableCell>{m.employee_code ?? "—"}</TableCell>
                    <TableCell>{m.department?.name ?? "—"}</TableCell>
                    <TableCell>{m.designation ?? "—"}</TableCell>
                    <TableCell className="capitalize">{m.role}</TableCell>
                    <TableCell><StatusBadge status={m.status} /></TableCell>
                    <TableCell>
                      <div className="flex flex-wrap gap-1">
                        {m.company_profiles.length === 0 && <span className="text-muted-foreground">None</span>}
                        {m.company_profiles.map((p) => (
                          <Link key={p.id} href={`/dashboard/profiles/${p.id}`} className="text-xs underline underline-offset-2">
                            {p.type} · {p.status.replace("_", " ")}
                          </Link>
                        ))}
                      </div>
                    </TableCell>
                    <TableCell>
                      {m.status === "active" && (
                        <div className="flex min-w-max justify-end gap-1">
                          <Button size="sm" variant="outline" onClick={() => setEditing(m)} aria-label={`Edit ${m.name}`}>Edit</Button>
                          <Button size="sm" variant="outline" onClick={() => setIssuing(m)} aria-label={`Create company profile for ${m.name}`}>New profile</Button>
                          <Button size="sm" variant="destructive" onClick={() => setLeaving(m)} aria-label={`Deactivate ${m.name}`}>Deactivate</Button>
                        </div>
                      )}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
      </Section>

      <Departments depts={depts.data ?? []} reload={() => { void depts.reload(); void members.reload(); }} />

      {editing && <EditMember member={editing} depts={depts.data ?? []} onClose={() => setEditing(null)} onSaved={members.reload} />}
      {issuing && <IssueProfile member={issuing} onClose={() => setIssuing(null)} onSaved={members.reload} />}
      <FormDialog
        open={!!leaving}
        onOpenChange={(o) => !o && setLeaving(null)}
        title={`Deactivate ${leaving?.name ?? ""}?`}
        description="Use this when an employee leaves. Their company-issued profiles are disabled immediately and their QR codes stop resolving. Their personal profiles are not affected and remain theirs."
        submitLabel="Deactivate employee"
        destructive
        onSubmit={async () => {
          await api.post(`/company/members/${leaving!.id}/deactivate`);
          await members.reload();
        }}
      />
    </div>
  );
}

function EditMember({ member, depts, onClose, onSaved }: { member: Member; depts: Dept[]; onClose: () => void; onSaved: () => unknown }) {
  const [f, setF] = useState({ department_id: member.department?.id ?? "", designation: member.designation ?? "", employee_code: member.employee_code ?? "", role: member.role });
  return (
    <FormDialog open onOpenChange={(o) => !o && onClose()} title={`Edit ${member.name}`} onSubmit={async () => {
      await api.patch(`/company/members/${member.id}`, { department_id: f.department_id || null, designation: f.designation || null, employee_code: f.employee_code || null, role: f.role });
      await onSaved();
    }}>
      <SelectField label="Department" value={f.department_id} onChange={(v) => setF({ ...f, department_id: v })}
                   options={[{ value: "", label: "Unassigned" }, ...depts.map((d) => ({ value: d.id, label: d.name }))]} />
      <TextField label="Designation" value={f.designation} onChange={(v) => setF({ ...f, designation: v })} maxLength={200} />
      <TextField label="Employee ID" value={f.employee_code} onChange={(v) => setF({ ...f, employee_code: v })} maxLength={64} />
      <SelectField label="Company role" value={f.role} onChange={(v) => setF({ ...f, role: v as Member["role"] })}
                   options={[{ value: "member", label: "Member" }, { value: "admin", label: "Administrator" }]}
                   hint="Administrators manage employees, invitations, profiles and orders for the company." />
    </FormDialog>
  );
}

function IssueProfile({ member, onClose, onSaved }: { member: Member; onClose: () => void; onSaved: () => unknown }) {
  const [f, setF] = useState({ type: "visiting", display_name: member.name, title: member.designation ?? "", email: member.email, phone: member.phone ?? "" });
  return (
    <FormDialog open onOpenChange={(o) => !o && onClose()} title={`Company profile for ${member.name}`} submitLabel="Create profile"
                description="The profile belongs to the employee but is managed by your company. It is deactivated if they leave."
                onSubmit={async () => {
                  await api.post("/profiles", { ...f, title: f.title || null, phone: f.phone || null, email: f.email || null, for_user_id: member.user_id });
                  await onSaved();
                }}>
      <SelectField label="Profile type" value={f.type} onChange={(v) => setF({ ...f, type: v })}
                   options={[{ value: "visiting", label: "Digital visiting card" }, { value: "resume", label: "Resume card" }]} />
      <TextField label="Display name" required value={f.display_name} onChange={(v) => setF({ ...f, display_name: v })} />
      <TextField label="Designation" value={f.title} onChange={(v) => setF({ ...f, title: v })} />
      <TextField label="Work email" type="email" value={f.email} onChange={(v) => setF({ ...f, email: v })} />
      <TextField label="Phone" type="tel" value={f.phone} onChange={(v) => setF({ ...f, phone: v })} />
    </FormDialog>
  );
}

function Departments({ depts, reload }: { depts: Dept[]; reload: () => void }) {
  const [name, setName] = useState("");
  const [renaming, setRenaming] = useState<Dept | null>(null);
  const [newName, setNewName] = useState("");
  return (
    <Section title="Departments" description="Deleting a department keeps its members; they become unassigned.">
      <form className="mb-4 flex gap-2" onSubmit={async (e) => {
        e.preventDefault();
        if (await act(() => api.post("/company/departments", { name }), "Department added")) { setName(""); reload(); }
      }}>
        <label htmlFor="new-dept" className="sr-only">New department name</label>
        <Input id="new-dept" placeholder="New department" value={name} onChange={(e) => setName(e.target.value)} required maxLength={120} />
        <Button type="submit">Add</Button>
      </form>
      {depts.length === 0 ? <p className="text-sm text-muted-foreground">No departments yet.</p> : (
        <ul className="divide-y rounded-lg border">
          {depts.map((d) => (
            <li key={d.id} className="flex items-center justify-between gap-2 px-3 py-2 text-sm">
              <span>{d.name} <span className="text-muted-foreground">· {d.member_count} active</span></span>
              <span className="flex gap-1">
                <Button size="sm" variant="ghost" onClick={() => { setRenaming(d); setNewName(d.name); }} aria-label={`Rename ${d.name}`}>Rename</Button>
                <Button size="sm" variant="ghost" onClick={async () => {
                  if (window.confirm(`Delete department “${d.name}”? Members are kept and become unassigned.`) &&
                      await act(() => api.del(`/company/departments/${d.id}`), "Department deleted")) reload();
                }} aria-label={`Delete ${d.name}`}>Delete</Button>
              </span>
            </li>
          ))}
        </ul>
      )}
      <FormDialog open={!!renaming} onOpenChange={(o) => !o && setRenaming(null)} title="Rename department" onSubmit={async () => {
        await api.patch(`/company/departments/${renaming!.id}`, { name: newName });
        reload();
      }}>
        <TextField label="Name" value={newName} onChange={setNewName} required maxLength={120} />
      </FormDialog>
    </Section>
  );
}
