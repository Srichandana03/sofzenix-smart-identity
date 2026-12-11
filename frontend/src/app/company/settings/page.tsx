"use client";

import { useState } from "react";

import { ErrorState, Loading, PageHeader, StatusBadge, useApi } from "@/components/app/common";
import { act, Field, Section, TextAreaField, TextField } from "@/components/console/ui";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { api } from "@/lib/api";
import type { Company } from "@/lib/types";

const EDITABLE: { key: string; label: string }[] = [
  { key: "photo_asset_id", label: "Photo" }, { key: "phone", label: "Phone" }, { key: "whatsapp", label: "WhatsApp" },
  { key: "about", label: "About" }, { key: "social_links", label: "Social links" }, { key: "title", label: "Designation" },
  { key: "location", label: "Location" }, { key: "email", label: "Email" }, { key: "visibility", label: "Visibility" },
  { key: "skills", label: "Skills" }, { key: "education", label: "Education" }, { key: "experience", label: "Experience" },
  { key: "projects", label: "Projects" }, { key: "certifications", label: "Certifications" },
];

export default function CompanySettingsPage() {
  const company = useApi(() => api.get<Company>("/company"));
  if (company.loading) return <Loading />;
  if (company.error) return <ErrorState error={company.error} retry={company.reload} />;
  return <SettingsForm company={company.data!} onSaved={(c) => company.setData(c)} />;
}

function SettingsForm({ company, onSaved }: { company: Company; onSaved: (c: Company) => void }) {
  const [f, setF] = useState({
    name: company.name, industry: company.industry ?? "", website: company.website ?? "", phone: company.phone ?? "",
    address: company.address ?? "", city: company.city ?? "", state: company.state ?? "", postal_code: company.postal_code ?? "",
  });
  const [brand, setBrand] = useState({ brand_primary: company.brand_primary, brand_accent: company.brand_accent });
  const [fields, setFields] = useState<string[]>(company.employee_editable_fields);
  const logoUrl = company.logo_url;
  const [busy, setBusy] = useState(false);
  const set = (k: keyof typeof f) => (v: string) => setF({ ...f, [k]: v });

  async function save(body: Record<string, unknown>, msg: string) {
    setBusy(true);
    await act(async () => onSaved(await api.patch<Company>("/company", body)), msg);
    setBusy(false);
  }

  return (
    <div className="space-y-6">
      <PageHeader title="Branding & settings" description={<span className="inline-flex items-center gap-2">Verification <StatusBadge status={company.status} />{company.gstin && <span>· GSTIN {company.gstin}</span>}</span>} />
      <Section title="Company details" description="Changing the legal company name sends the company back for re-verification.">
        <form className="grid gap-4 sm:grid-cols-2" onSubmit={(e) => {
          e.preventDefault();
          void save(Object.fromEntries(Object.entries(f).map(([k, v]) => [k, v || null])), "Company details saved");
        }}>
          <TextField label="Company name" required value={f.name} onChange={set("name")} />
          <TextField label="Industry" value={f.industry} onChange={set("industry")} />
          <TextField label="Website" value={f.website} onChange={set("website")} placeholder="https://" />
          <TextField label="Phone" type="tel" value={f.phone} onChange={set("phone")} />
          <TextAreaField className="sm:col-span-2" label="Address" value={f.address} onChange={set("address")} rows={2} />
          <TextField label="City" value={f.city} onChange={set("city")} />
          <TextField label="State" value={f.state} onChange={set("state")} />
          <TextField label="PIN code" value={f.postal_code} onChange={set("postal_code")} />
          <div className="flex items-end"><Button type="submit" disabled={busy}>Save details</Button></div>
        </form>
      </Section>

      <Section title="Logo & brand colours" description="Used on corporate card templates and company profile pages.">
        <div className="grid gap-6 sm:grid-cols-2">
          <div className="space-y-3">
            <div className="grid h-24 w-48 place-items-center overflow-hidden rounded-lg border bg-white">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              {logoUrl ? <img src={logoUrl} alt={`${company.name} logo`} className="max-h-full max-w-full object-contain" /> : <span className="text-sm text-muted-foreground">No logo</span>}
            </div>
            <Field label="Upload logo" hint="PNG with transparency or JPEG, at least 600 px wide for crisp printing. Max 5 MB.">
              {(id) => (
                <Input id={id} type="file" accept="image/png,image/jpeg,image/webp" onChange={async (e) => {
                  const file = e.target.files?.[0];
                  if (!file) return;
                  const fd = new FormData();
                  fd.append("kind", "logo");
                  fd.append("file", file);
                  await act(async () => {
                    const asset = await api.upload<{ id: string }>("/media", fd);
                    onSaved(await api.patch<Company>("/company", { logo_asset_id: asset.id }));
                  }, "Logo updated");
                  e.target.value = "";
                }} />
              )}
            </Field>
          </div>
          <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); void save(brand, "Brand colours saved"); }}>
            {(["brand_primary", "brand_accent"] as const).map((k) => (
              <Field key={k} label={k === "brand_primary" ? "Primary colour" : "Accent colour"}>
                {(id) => (
                  <div className="flex items-center gap-2">
                    <input id={id} type="color" value={brand[k]} onChange={(e) => setBrand({ ...brand, [k]: e.target.value })} className="h-8 w-12 rounded border" />
                    <Input aria-label={`${k === "brand_primary" ? "Primary" : "Accent"} colour hex value`} value={brand[k]} pattern="#[0-9a-fA-F]{6}" onChange={(e) => setBrand({ ...brand, [k]: e.target.value })} className="w-32" />
                  </div>
                )}
              </Field>
            ))}
            <div className="flex gap-3 rounded-lg border p-3" aria-hidden>
              <div className="h-10 flex-1 rounded" style={{ background: brand.brand_primary }} />
              <div className="h-10 flex-1 rounded" style={{ background: brand.brand_accent }} />
            </div>
            <Button type="submit" disabled={busy}>Save colours</Button>
          </form>
        </div>
      </Section>

      <Section title="What employees may edit" description="Fields employees can change themselves on company-issued profiles. Everything else is managed by company administrators.">
        <form onSubmit={(e) => { e.preventDefault(); void save({ employee_editable_fields: fields }, "Permissions saved"); }}>
          <fieldset>
            <legend className="sr-only">Employee-editable fields</legend>
            <div className="grid gap-2 sm:grid-cols-3">
              {EDITABLE.map((it) => (
                <label key={it.key} className="flex items-center gap-2 rounded-lg border px-3 py-2 text-sm">
                  <input type="checkbox" checked={fields.includes(it.key)}
                         onChange={(e) => setFields(e.target.checked ? [...fields, it.key] : fields.filter((x) => x !== it.key))} />
                  {it.label}
                </label>
              ))}
            </div>
          </fieldset>
          <Button type="submit" className="mt-4" disabled={busy}>Save permissions</Button>
        </form>
      </Section>
    </div>
  );
}
