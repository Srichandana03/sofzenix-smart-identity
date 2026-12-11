"use client";

import { useEffect, useState } from "react";

import { ErrorState, Loading, PageHeader, useApi } from "@/components/app/common";
import { PngUpload } from "@/components/admin/identity";
import { act, Section, TextAreaField, TextField } from "@/components/console/ui";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";

type Company = { name: string; website: string; about: string; email: string; phone: string; whatsapp: string; address: string; maps_url: string; logo_asset_id: string };

function CompanyForm({ initial }: { initial: Company }) {
  const [c, setC] = useState(initial);
  const [logoUrl, setLogoUrl] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const set = (k: keyof Company) => (v: string) => setC((x) => ({ ...x, [k]: v }));
  useEffect(() => {
    if (initial.logo_asset_id) api.get<{ url: string }>(`/media/${initial.logo_asset_id}/url`).then((r) => setLogoUrl(r.url)).catch(() => {});
  }, [initial.logo_asset_id]);
  return (
    <form className="space-y-5" onSubmit={async (e) => {
      e.preventDefault();
      setBusy(true);
      await act(async () => setC(await api.put<Company>("/admin/settings/company", c)), "Company settings saved");
      setBusy(false);
    }}>
      <Section title="Company details" description="Used to pre-fill new visiting cards and resumes (“Use company details”). Changing them does not alter existing profiles.">
        <div className="grid gap-4 sm:grid-cols-2">
          <TextField label="Company name" value={c.name} onChange={set("name")} maxLength={200} />
          <TextField label="Website" type="url" value={c.website} onChange={set("website")} placeholder="https://" />
          <TextField label="Email" type="email" value={c.email} onChange={set("email")} />
          <TextField label="Phone" type="tel" value={c.phone} onChange={set("phone")} />
          <TextField label="WhatsApp" type="tel" value={c.whatsapp} onChange={set("whatsapp")} />
          <TextField label="Google Maps link" type="url" value={c.maps_url} onChange={set("maps_url")} />
          <TextAreaField label="Office address" value={c.address} onChange={set("address")} className="sm:col-span-2" />
          <TextAreaField label="About the company" value={c.about} onChange={set("about")} rows={4} className="sm:col-span-2" />
        </div>
      </Section>
      <Section title="Company logo">
        <PngUpload label="Company logo" kind="logo" assetId={c.logo_asset_id || null} url={logoUrl}
                   onChange={(a) => { set("logo_asset_id")(a?.id ?? ""); setLogoUrl(a?.url ?? null); }} />
      </Section>
      <Button type="submit" disabled={busy}>{busy ? "Saving…" : "Save company settings"}</Button>
    </form>
  );
}

export default function CompanySettings() {
  const res = useApi(() => api.get<Company>("/admin/settings/company"));
  return (
    <div className="space-y-5">
      <PageHeader title="Company settings" />
      {res.loading ? <Loading /> : res.error ? <ErrorState error={res.error} retry={res.reload} /> : <CompanyForm initial={res.data!} />}
    </div>
  );
}
