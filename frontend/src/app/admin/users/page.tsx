"use client";

import { useEffect, useState } from "react";

import { useAuth } from "@/components/app/auth-provider";
import { EmptyState, ErrorState, Loading, PageHeader, StatusBadge, useApi } from "@/components/app/common";
import { act, FormDialog, Pager, selectClass, SelectField, TextAreaField, TextField } from "@/components/console/ui";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { api } from "@/lib/api";
import { COMMERCE_ENABLED } from "@/lib/features";
import { date } from "@/lib/format";
import type { Page } from "@/lib/types";

type UserRow = {
  id: string; name: string; email: string; phone: string | null; status: string; email_verified: boolean; roles: string[];
  mfa_enabled: boolean; must_change_password: boolean; created_at: string; last_login_at: string | null;
};
const LIMIT = 25;

export default function AdminUsersPage() {
  const { me } = useAuth();
  const [q, setQ] = useState("");
  const [query, setQuery] = useState("");
  const [role, setRole] = useState("");
  const [status, setStatus] = useState("");
  const [sort, setSort] = useState("newest");
  const [offset, setOffset] = useState(0);
  useEffect(() => {
    const t = setTimeout(() => setQuery(q.trim()), 300); // debounce: search runs server-side
    return () => clearTimeout(t);
  }, [q]);
  const list = useApi(() => api.get<Page<UserRow>>("/admin/users", {
    q: query || undefined, role: role || undefined, status: status || undefined, sort, limit: LIMIT, offset,
  }), [query, role, status, sort, offset]);
  const [suspending, setSuspending] = useState<UserRow | null>(null);
  const [reason, setReason] = useState("");
  const [staff, setStaff] = useState(false);

  async function roles(u: UserRow, body: { add?: string[]; remove?: string[] }, msg: string) {
    if (await act(() => api.post(`/admin/users/${u.id}/roles`, { add: body.add ?? [], remove: body.remove ?? [] }), msg)) void list.reload();
  }

  return (
    <div className="space-y-6">
      <PageHeader title={COMMERCE_ENABLED ? "Users" : "Staff accounts"} description="Suspend accounts and manage staff roles. Role or status changes sign the user out of every session."
                  actions={<Button onClick={() => setStaff(true)}>Add staff member</Button>} />
      <div className="grid gap-3 sm:grid-cols-[1fr_170px_150px_170px]">
        <div><label htmlFor="u-q" className="sr-only">Search users</label>
          <Input id="u-q" type="search" placeholder="Search name, email or phone" value={q} onChange={(e) => { setQ(e.target.value); setOffset(0); }} /></div>
        <div><label htmlFor="u-status" className="sr-only">Status</label>
          <select id="u-status" className={selectClass} value={status} onChange={(e) => { setStatus(e.target.value); setOffset(0); }}>
            <option value="">Any status</option><option value="active">Active</option><option value="suspended">Suspended</option>
          </select></div>
        <div><label htmlFor="u-sort" className="sr-only">Sort</label>
          <select id="u-sort" className={selectClass} value={sort} onChange={(e) => { setSort(e.target.value); setOffset(0); }}>
            <option value="newest">Newest first</option><option value="oldest">Oldest first</option><option value="name">Name A–Z</option>
            <option value="email">Email A–Z</option><option value="last_login">Recent login</option>
          </select></div>
        <div><label htmlFor="u-role" className="sr-only">Role</label>
          <select id="u-role" className={selectClass} value={role} onChange={(e) => { setRole(e.target.value); setOffset(0); }}>
            <option value="">All roles</option>
            {["individual", "employee", "company_admin", "admin", "operator"].map((r) => <option key={r} value={r}>{r.replace("_", " ")}</option>)}
          </select></div>
      </div>
      {list.loading ? <Loading /> : list.error ? <ErrorState error={list.error} retry={list.reload} /> :
        !list.data?.items.length ? <EmptyState title="No users found" /> : (
          <div className="rounded-xl border bg-card p-2">
            <Table>
              <TableCaption className="sr-only">Users</TableCaption>
              <TableHeader><TableRow><TableHead>User</TableHead><TableHead>Roles</TableHead><TableHead>Security</TableHead><TableHead>Joined</TableHead><TableHead>Last login</TableHead><TableHead>Status</TableHead><TableHead><span className="sr-only">Actions</span></TableHead></TableRow></TableHeader>
              <TableBody>
                {list.data.items.map((u) => {
                  const self = u.id === me?.id;
                  return (
                    <TableRow key={u.id}>
                      <TableCell><div className="font-medium">{u.name}{self && <span className="ml-1 text-xs text-muted-foreground">(you)</span>}</div><div className="text-xs text-muted-foreground">{u.email}</div></TableCell>
                      <TableCell><div className="flex flex-wrap gap-1">{u.roles.map((r) => <span key={r} className="rounded bg-muted px-1.5 text-xs">{r.replace("_", " ")}</span>)}</div></TableCell>
                      <TableCell className="text-xs">{u.email_verified ? "Email verified" : "Email unverified"}<br />{u.mfa_enabled ? "MFA on" : "MFA off"}{u.must_change_password && " · must reset password"}</TableCell>
                      <TableCell>{date(u.created_at)}</TableCell>
                      <TableCell>{u.last_login_at ? date(u.last_login_at, true) : "Never"}</TableCell>
                      <TableCell><StatusBadge status={u.status} /></TableCell>
                      <TableCell>
                        <div className="flex flex-wrap justify-end gap-1">
                          {!self && (u.status === "suspended"
                            ? <Button size="sm" variant="outline" onClick={async () => { if (await act(() => api.post(`/admin/users/${u.id}/status`, { status: "active", reason: null }), "User reactivated")) void list.reload(); }}>Reactivate</Button>
                            : <Button size="sm" variant="destructive" onClick={() => { setReason(""); setSuspending(u); }}>Suspend</Button>)}
                          {u.roles.includes("operator")
                            ? <Button size="sm" variant="ghost" onClick={() => roles(u, { remove: ["operator"] }, "Operator role removed")}>− Operator</Button>
                            : <Button size="sm" variant="ghost" onClick={() => roles(u, { add: ["operator"] }, "Operator role granted")}>+ Operator</Button>}
                          {!self && (u.roles.includes("admin")
                            ? <Button size="sm" variant="ghost" onClick={() => { if (window.confirm(`Remove admin role from ${u.email}?`)) void roles(u, { remove: ["admin"] }, "Admin role removed"); }}>− Admin</Button>
                            : <Button size="sm" variant="ghost" onClick={() => { if (window.confirm(`Grant full admin access to ${u.email}? They must enable MFA to use it.`)) void roles(u, { add: ["admin"] }, "Admin role granted"); }}>+ Admin</Button>)}
                        </div>
                      </TableCell>
                    </TableRow>
                  );
                })}
              </TableBody>
            </Table>
            <div className="px-2 pb-2"><Pager total={list.data.total} limit={LIMIT} offset={offset} onChange={setOffset} /></div>
          </div>
        )}
      <FormDialog open={!!suspending} onOpenChange={(o) => !o && setSuspending(null)} destructive submitLabel="Suspend user"
                  title={`Suspend ${suspending?.email ?? ""}?`} description="The user is signed out everywhere and cannot sign in. Their public profiles remain as they are unless suspended separately."
                  onSubmit={async () => {
                    if (!reason.trim()) throw new Error("Please record a reason.");
                    await api.post(`/admin/users/${suspending!.id}/status`, { status: "suspended", reason: reason.trim() });
                    await list.reload();
                  }}>
        <TextAreaField label="Reason (recorded in the audit log)" value={reason} onChange={setReason} />
      </FormDialog>
      {staff && <StaffDialog onClose={() => setStaff(false)} onSaved={list.reload} />}
    </div>
  );
}

function StaffDialog({ onClose, onSaved }: { onClose: () => void; onSaved: () => unknown }) {
  const [f, setF] = useState({ name: "", email: "", role: COMMERCE_ENABLED ? "operator" : "admin" });
  return (
    <FormDialog open onOpenChange={(o) => !o && onClose()} title="Add staff member" submitLabel="Create account"
                description="Creates an account and emails a link to set a password. Staff must enable two-factor authentication before using the console."
                onSubmit={async () => { await api.post("/admin/staff", f); await onSaved(); }}>
      <TextField label="Full name" required value={f.name} onChange={(v) => setF({ ...f, name: v })} />
      <TextField label="Email" type="email" required value={f.email} onChange={(v) => setF({ ...f, email: v })} />
      {COMMERCE_ENABLED && (
        <SelectField label="Role" value={f.role} onChange={(v) => setF({ ...f, role: v })} options={[{ value: "operator", label: "Printing operator" }, { value: "admin", label: "Administrator" }]} />
      )}
    </FormDialog>
  );
}
