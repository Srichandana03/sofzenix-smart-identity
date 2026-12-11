"use client";

import { Plus } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";

import { EmptyState, ErrorState, Loading, PageHeader, StatusBadge, useApi } from "@/components/app/common";
import { NativeSelect } from "@/components/dashboard/fields";
import { TemplateGallery } from "@/components/dashboard/template-gallery";
import { Button } from "@/components/ui/button";
import { ButtonLink } from "@/components/public/button-link";
import { Card, CardContent } from "@/components/ui/card";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { api, errorMessage } from "@/lib/api";
import { date } from "@/lib/format";
import type { Design, ProfileSummary } from "@/lib/types";

function NewDesign({ profiles, initialProfile, onClose }: { profiles: ProfileSummary[]; initialProfile: string; onClose: () => void }) {
  const router = useRouter();
  const [profileId, setProfileId] = useState(initialProfile || profiles[0]?.id || "");
  const [templateId, setTemplateId] = useState("");
  const [busy, setBusy] = useState(false);
  const profile = profiles.find((p) => p.id === profileId);
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-3xl">
        <DialogHeader><DialogTitle>New PVC card design</DialogTitle></DialogHeader>
        <div className="space-y-4">
          <div className="space-y-1.5">
            <label htmlFor="nd-profile" className="text-sm font-medium">Profile</label>
            <NativeSelect id="nd-profile" value={profileId} onChange={(e) => { setProfileId(e.target.value); setTemplateId(""); }}>
              {profiles.map((p) => <option key={p.id} value={p.id}>{p.display_name} ({p.type})</option>)}
            </NativeSelect>
            {profile && !profile.published && (
              <p className="text-xs text-amber-700">This profile has no approved version yet. You can design now, but approval needs a published profile.</p>
            )}
          </div>
          {profile && <TemplateGallery type={profile.type} value={templateId} onChange={setTemplateId} />}
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>Cancel</Button>
          <Button disabled={!profileId || busy} onClick={async () => {
            setBusy(true);
            try {
              const d = await api.post<Design>("/designs", { profile_id: profileId, template_id: templateId || undefined, name: `${profile?.display_name} card` });
              router.push(`/dashboard/designs/${d.id}`);
            } catch (e) {
              toast.error(errorMessage(e));
              setBusy(false);
            }
          }}>{busy ? "Creating…" : "Create design"}</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

export function DesignsList() {
  const params = useSearchParams();
  const router = useRouter();
  const filter = params.get("profile") ?? "";
  const profiles = useApi(() => api.get<ProfileSummary[]>("/profiles", { scope: "mine" }), []);
  const designs = useApi(() => api.get<Design[]>("/designs", filter ? { profile_id: filter } : undefined), [filter]);
  const [creating, setCreating] = useState(false);
  const name = (id: string) => profiles.data?.find((p) => p.id === id)?.display_name ?? "";

  return (
    <div>
      <PageHeader title="Card designs" description="Design print-ready CR80 PVC cards from your approved profiles."
                  actions={<Button disabled={!profiles.data?.length} onClick={() => setCreating(true)}><Plus /> New design</Button>} />
      {profiles.data && profiles.data.length > 1 && (
        <div className="mb-4 flex items-center gap-2">
          <label htmlFor="pf" className="text-sm">Profile</label>
          <NativeSelect id="pf" className="w-64" value={filter}
                        onChange={(e) => router.replace(e.target.value ? `/dashboard/designs?profile=${e.target.value}` : "/dashboard/designs")}>
            <option value="">All profiles</option>
            {profiles.data.map((p) => <option key={p.id} value={p.id}>{p.display_name}</option>)}
          </NativeSelect>
        </div>
      )}
      {designs.loading && !designs.data ? <Loading /> : designs.error ? <ErrorState error={designs.error} retry={designs.reload} /> : designs.data?.length ? (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {designs.data.map((d) => (
            <Card key={d.id}>
              <CardContent className="space-y-2 pt-4 text-sm">
                <Link href={`/dashboard/designs/${d.id}`} className="block font-medium hover:underline">{d.name}</Link>
                <p className="text-muted-foreground">{d.template.name} · v{d.version} · {name(d.profile_id)}</p>
                <div className="flex items-center gap-2"><StatusBadge status={d.status} /><span className="text-xs text-muted-foreground">Updated {date(d.updated_at)}</span></div>
                <div className="flex gap-2 pt-1">
                  <ButtonLink size="sm" href={`/dashboard/designs/${d.id}`}>Open</ButtonLink>
                  {d.orderable && <ButtonLink size="sm" variant="outline" href={`/dashboard/orders/new?design=${d.id}`}>Order</ButtonLink>}
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      ) : (
        <EmptyState title="No designs yet" description={profiles.data?.length ? "Pick a template to design your PVC card." : "Create a profile first."}
                    action={profiles.data?.length ? <Button onClick={() => setCreating(true)}><Plus /> New design</Button> :
                      <ButtonLink href="/dashboard/profiles?new=1">Create profile</ButtonLink>} />
      )}
      {creating && profiles.data && <NewDesign profiles={profiles.data} initialProfile={filter} onClose={() => setCreating(false)} />}
    </div>
  );
}
