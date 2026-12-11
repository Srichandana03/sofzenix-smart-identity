"use client";

import { ExternalLink, Plus } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";

import { EmptyState, ErrorState, Loading, PageHeader, StatusBadge, useApi } from "@/components/app/common";
import { Field, SelectField, nullify } from "@/components/dashboard/fields";
import { Button } from "@/components/ui/button";
import { ButtonA, ButtonLink } from "@/components/public/button-link";
import { Card, CardContent } from "@/components/ui/card";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { api, errorMessage } from "@/lib/api";
import { date, humanize } from "@/lib/format";
import type { ProfileDetail, ProfileSummary, ProfileType } from "@/lib/types";

function CreateDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (v: boolean) => void }) {
  const router = useRouter();
  const [v, setV] = useState({ type: "visiting" as ProfileType, display_name: "", title: "", email: "", phone: "" });
  const [busy, setBusy] = useState(false);
  const set = (k: keyof typeof v) => (x: string) => setV((s) => ({ ...s, [k]: x }));
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Create a profile</DialogTitle>
          <DialogDescription>You can add the rest of the details after creating it.</DialogDescription>
        </DialogHeader>
        <form className="space-y-3" onSubmit={async (e) => {
          e.preventDefault();
          setBusy(true);
          try {
            const p = await api.post<ProfileDetail>("/profiles", nullify(v));
            toast.success("Profile created");
            router.push(`/dashboard/profiles/${p.id}`);
          } catch (err) {
            toast.error(errorMessage(err));
          } finally {
            setBusy(false);
          }
        }}>
          <SelectField label="Type" value={v.type} onChange={set("type")}
                       options={[{ value: "visiting", label: "Digital visiting card" }, { value: "resume", label: "Digital resume card" }]} />
          <Field label="Full name" required value={v.display_name} onChange={set("display_name")} />
          <Field label="Designation / headline" value={v.title} onChange={set("title")} />
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Email" type="email" value={v.email} onChange={set("email")} />
            <Field label="Phone" type="tel" value={v.phone} onChange={set("phone")} />
          </div>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>Cancel</Button>
            <Button type="submit" disabled={busy}>{busy ? "Creating…" : "Create"}</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

export function ProfilesList() {
  const params = useSearchParams();
  const router = useRouter();
  const { data, error, loading, reload } = useApi(() => api.get<ProfileSummary[]>("/profiles", { scope: "mine" }), []);
  const [created, setCreated] = useState(false);
  const open = created || params.get("new") === "1";
  const setOpen = (v: boolean) => {
    setCreated(v);
    if (!v && params.get("new")) router.replace("/dashboard/profiles");
  };

  return (
    <div>
      <PageHeader title="Profiles" description="Your digital visiting cards and resume cards."
                  actions={<Button onClick={() => setOpen(true)}><Plus /> New profile</Button>} />
      {loading && !data ? <Loading /> : error ? <ErrorState error={error} retry={reload} /> : data?.length ? (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {data.map((p) => (
            <Card key={p.id}>
              <CardContent className="space-y-2 pt-4">
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <Link href={`/dashboard/profiles/${p.id}`} className="block truncate font-medium hover:underline">{p.display_name}</Link>
                    <p className="truncate text-sm text-muted-foreground">{p.title ?? "—"}</p>
                  </div>
                  <span className="rounded bg-muted px-1.5 py-0.5 text-xs">{humanize(p.type)}</span>
                </div>
                <div className="flex flex-wrap gap-1.5"><StatusBadge status={p.status} /><StatusBadge status={p.visibility} />
                  {p.company_issued && <span className="rounded bg-muted px-1.5 py-0.5 text-xs">Company-issued</span>}</div>
                <p className="text-xs text-muted-foreground">Updated {date(p.updated_at)}</p>
                <div className="flex gap-2 pt-1">
                  <ButtonLink size="sm" href={`/dashboard/profiles/${p.id}`}>Edit</ButtonLink>
                  {p.published && <ButtonA size="sm" variant="outline" href={`/p/${p.slug}`} target="_blank" rel="noreferrer"><ExternalLink /> View</ButtonA>}
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      ) : (
        <EmptyState title="No profiles yet" description="Create a digital visiting card or a resume card."
                    action={<Button onClick={() => setOpen(true)}><Plus /> New profile</Button>} />
      )}
      <CreateDialog open={open} onOpenChange={setOpen} />
    </div>
  );
}
