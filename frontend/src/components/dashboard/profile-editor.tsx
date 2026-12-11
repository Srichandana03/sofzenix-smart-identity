"use client";

import { Copy, Download, ExternalLink, Info, Link2, Plus, RefreshCw, Send, Trash2, Upload } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { toast } from "sonner";

import { ErrorState, Loading, StatusBadge, useApi } from "@/components/app/common";
import { Field, NativeSelect, SelectField, nullify } from "@/components/dashboard/fields";
import { SECTIONS_FOR, SectionList } from "@/components/dashboard/sections-editor";
import { Button } from "@/components/ui/button";
import { ButtonA, ButtonLink } from "@/components/public/button-link";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { api, download, errorMessage } from "@/lib/api";
import { date, humanize } from "@/lib/format";
import { PRIVACY_FIELDS, type FieldRule, type ProfileDetail, type QRCodeInfo, type Visibility } from "@/lib/types";

type Can = (field: string) => boolean;

function ManagedNotice({ p }: { p: ProfileDetail }) {
  if (!p.editable_fields) return null;
  return (
    <div role="note" className="mb-4 flex gap-2 rounded-lg border border-sky-200 bg-sky-50 p-3 text-sm text-sky-900">
      <Info className="mt-0.5 size-4 shrink-0" aria-hidden />
      <p>
        This is a company-issued profile. Your company manages most fields; you can edit:{" "}
        <strong>{p.editable_fields.length ? p.editable_fields.map(humanize).join(", ") : "nothing"}</strong>.
      </p>
    </div>
  );
}

async function uploadMedia(file: File, kind: string): Promise<string> {
  const fd = new FormData();
  fd.set("kind", kind);
  fd.set("file", file);
  const a = await api.upload<{ id: string }>("/media", fd);
  return a.id;
}

// ------------------------------------------------------------------ Basics
function Basics({ p, can, onSaved }: { p: ProfileDetail; can: Can; onSaved: (p: ProfileDetail) => void }) {
  const c = p.content;
  const [v, setV] = useState({ display_name: c.display_name, title: c.title ?? "", email: c.email ?? "", phone: c.phone ?? "",
    location: c.location ?? "", about: c.about ?? "" });
  const [busy, setBusy] = useState(false);
  const set = (k: keyof typeof v) => (x: string) => setV((s) => ({ ...s, [k]: x }));
  const save = async () => {
    setBusy(true);
    try {
      const changed: Record<string, unknown> = {};
      const orig: Record<string, unknown> = { display_name: c.display_name, title: c.title ?? "", email: c.email ?? "",
        phone: c.phone ?? "", location: c.location ?? "", about: c.about ?? "" };
      for (const [k, val] of Object.entries(v)) if (val !== orig[k]) changed[k] = val;
      if (!Object.keys(changed).length) return toast.info("No changes");
      onSaved(await api.patch<ProfileDetail>(`/profiles/${p.id}`, nullify(changed)));
      toast.success("Saved. Submit for review to publish your changes.");
    } catch (e) {
      toast.error(errorMessage(e));
    } finally {
      setBusy(false);
    }
  };
  return (
    <Card>
      <CardHeader>
        <CardTitle>Basic information</CardTitle>
        <CardDescription>Name, designation and at least one contact method are required before review.</CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="flex items-center gap-4">
          <div className="size-20 overflow-hidden rounded-full border bg-muted">
            {/* eslint-disable-next-line @next/next/no-img-element -- signed/backend URL, not optimisable */}
            {p.photo_url ? <img src={p.photo_url} alt="Profile photo" className="size-full object-cover" /> : null}
          </div>
          <div className="space-y-1">
            <label htmlFor="photo-upload" className={`inline-flex cursor-pointer items-center gap-1.5 rounded-lg border px-3 py-1.5 text-sm ${can("photo_asset_id") ? "hover:bg-muted" : "pointer-events-none opacity-50"}`}>
              <Upload className="size-4" aria-hidden /> Upload photo
            </label>
            <input id="photo-upload" type="file" accept="image/jpeg,image/png,image/webp" className="sr-only" disabled={!can("photo_asset_id")}
                   onChange={async (e) => {
                     const file = e.target.files?.[0];
                     if (!file) return;
                     try {
                       const id = await uploadMedia(file, "photo");
                       onSaved(await api.patch<ProfileDetail>(`/profiles/${p.id}`, { photo_asset_id: id }));
                       toast.success("Photo updated");
                     } catch (err) {
                       toast.error(errorMessage(err));
                     }
                   }} />
            <p className="text-xs text-muted-foreground">JPEG/PNG/WEBP, max 5 MB. At least 600×600 px for sharp printing.</p>
          </div>
        </div>
        <PageLook p={p} can={can} onSaved={onSaved} />
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Full name" required value={v.display_name} onChange={set("display_name")} disabled={!can("display_name")} />
          <Field label="Designation / headline" value={v.title} onChange={set("title")} disabled={!can("title")} />
          <Field label="Email" type="email" value={v.email} onChange={set("email")} disabled={!can("email")} />
          <Field label="Phone" type="tel" value={v.phone} onChange={set("phone")} disabled={!can("phone")} placeholder="+91 98765 43210" />
          <Field label="Location" value={v.location} onChange={set("location")} disabled={!can("location")} />
        </div>
        <Field label="About" multiline value={v.about} onChange={set("about")} disabled={!can("about")} maxLength={3000} />
        <Button onClick={save} disabled={busy}>{busy ? "Saving…" : "Save changes"}</Button>
      </CardContent>
    </Card>
  );
}

/** Digital page theme and cover image (both published with the next approved version). */
function PageLook({ p, can, onSaved }: { p: ProfileDetail; can: (f: string) => boolean; onSaved: (d: ProfileDetail) => void }) {
  const theme = p.content.theme ?? "classic";
  const choose = async (t: "classic" | "signature") => {
    try {
      onSaved(await api.patch<ProfileDetail>(`/profiles/${p.id}`, { theme: t }));
      toast.success(t === "signature" ? "Signature black & gold theme selected" : "Classic theme selected");
    } catch (err) {
      toast.error(errorMessage(err));
    }
  };
  return (
    <div className="space-y-3 rounded-xl border p-3">
      <fieldset>
        <legend className="text-sm font-medium">Digital page theme</legend>
        <div className="mt-2 grid gap-2 sm:grid-cols-2">
          {([
            ["classic", "Classic", "Light page with a midnight banner", "bg-white border-slate-200", "bg-[#111827]"],
            ["signature", "Signature black & gold", "Matches the Signature PVC card", "bg-[#0b0b0c] border-[#c6a15b]", "bg-[#c6a15b]"],
          ] as const).map(([value, label, hint, swatch, bar]) => (
            <label key={value} className={`flex cursor-pointer items-center gap-3 rounded-lg border p-2.5 text-sm has-[:checked]:border-gold has-[:checked]:ring-1 has-[:checked]:ring-gold ${can("theme") ? "" : "pointer-events-none opacity-50"}`}>
              <input type="radio" name={`theme-${p.id}`} value={value} checked={theme === value} disabled={!can("theme")}
                     onChange={() => choose(value)} className="accent-[#c6a15b]" />
              <span aria-hidden className={`grid h-9 w-14 shrink-0 place-items-end overflow-hidden rounded-md border ${swatch}`}><span className={`h-1.5 w-full ${bar}`} /></span>
              <span><span className="block font-medium">{label}</span><span className="text-xs text-muted-foreground">{hint}</span></span>
            </label>
          ))}
        </div>
      </fieldset>
      <div className="flex flex-wrap items-center gap-3">
        <div className="h-14 w-32 overflow-hidden rounded-md border bg-muted">
          {/* eslint-disable-next-line @next/next/no-img-element -- signed backend URL */}
          {p.cover_url ? <img src={p.cover_url} alt="Cover image" className="size-full object-cover" /> : null}
        </div>
        <label htmlFor={`cover-${p.id}`} className={`inline-flex cursor-pointer items-center gap-1.5 rounded-lg border px-3 py-1.5 text-sm ${can("cover_asset_id") ? "hover:bg-muted" : "pointer-events-none opacity-50"}`}>
          <Upload className="size-4" aria-hidden /> {p.cover_url ? "Replace cover" : "Upload cover image"}
        </label>
        <input id={`cover-${p.id}`} type="file" accept="image/jpeg,image/png,image/webp" className="sr-only" disabled={!can("cover_asset_id")}
               onChange={async (e) => {
                 const file = e.target.files?.[0];
                 if (!file) return;
                 try {
                   const id = await uploadMedia(file, "cover");
                   onSaved(await api.patch<ProfileDetail>(`/profiles/${p.id}`, { cover_asset_id: id }));
                   toast.success("Cover image updated");
                 } catch (err) {
                   toast.error(errorMessage(err));
                 }
               }} />
        {p.cover_url && (
          <Button size="sm" variant="ghost" disabled={!can("cover_asset_id")}
                  onClick={async () => onSaved(await api.patch<ProfileDetail>(`/profiles/${p.id}`, { cover_asset_id: null }))}>Remove</Button>
        )}
        <p className="w-full text-xs text-muted-foreground">Wide image (about 1600×600 px). Theme and cover go live after the next approval.</p>
      </div>
    </div>
  );
}

// ------------------------------------------------------------------ Details
function VisitingDetails({ p, can, reload }: { p: ProfileDetail; can: Can; reload: () => void }) {
  const d = p.content.visiting!;
  const [v, setV] = useState({
    business_name: d.business_name ?? "", business_description: d.business_description ?? "", industry: d.industry ?? "",
    whatsapp: d.whatsapp ?? "", website: d.website ?? "", address: d.address ?? "", maps_url: d.maps_url ?? "",
  });
  const [logo, setLogo] = useState<string | null>(d.business_logo_asset_id);
  const [hours, setHours] = useState(d.hours ?? []);
  const [busy, setBusy] = useState(false);
  const set = (k: keyof typeof v) => (x: string) => setV((s) => ({ ...s, [k]: x }));
  const biz = can("visiting");
  return (
    <Card>
      <CardHeader><CardTitle>Business details</CardTitle></CardHeader>
      <CardContent className="space-y-4">
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Business name" value={v.business_name} onChange={set("business_name")} disabled={!biz} />
          <Field label="Industry" value={v.industry} onChange={set("industry")} disabled={!biz} />
          <Field label="WhatsApp" type="tel" value={v.whatsapp} onChange={set("whatsapp")} disabled={!can("whatsapp")} />
          <Field label="Website" value={v.website} onChange={set("website")} disabled={!biz} />
          <Field label="Address" value={v.address} onChange={set("address")} disabled={!biz} />
          <Field label="Google Maps link" value={v.maps_url} onChange={set("maps_url")} disabled={!biz} />
        </div>
        <Field label="Business description" multiline value={v.business_description} onChange={set("business_description")} disabled={!biz} />
        <div className="space-y-1.5">
          <label htmlFor="logo-upload" className="text-sm font-medium">Business logo</label>
          <input id="logo-upload" type="file" accept="image/png,image/jpeg,image/webp" disabled={!biz} className="block text-sm"
                 onChange={async (e) => {
                   const f = e.target.files?.[0];
                   if (!f) return;
                   try {
                     setLogo(await uploadMedia(f, "logo"));
                     toast.success("Logo uploaded — save to apply");
                   } catch (err) {
                     toast.error(errorMessage(err));
                   }
                 }} />
          {logo && <p className="text-xs text-muted-foreground">Logo attached.</p>}
        </div>
        <fieldset className="space-y-2">
          <legend className="text-sm font-medium">Business hours</legend>
          {hours.map((h, i) => (
            <div key={i} className="flex gap-2">
              <Field className="flex-1" label={`Days ${i + 1}`} value={h.day} disabled={!biz}
                     onChange={(x) => setHours((hs) => hs.map((y, j) => (j === i ? { ...y, day: x } : y)))} placeholder="Mon–Fri" />
              <Field className="flex-1" label={`Time ${i + 1}`} value={h.time} disabled={!biz}
                     onChange={(x) => setHours((hs) => hs.map((y, j) => (j === i ? { ...y, time: x } : y)))} placeholder="9:00–18:00" />
              <Button variant="ghost" size="icon" className="mt-6" aria-label={`Remove hours row ${i + 1}`} disabled={!biz}
                      onClick={() => setHours((hs) => hs.filter((_, j) => j !== i))}><Trash2 /></Button>
            </div>
          ))}
          <Button variant="outline" size="sm" disabled={!biz || hours.length >= 14} onClick={() => setHours((hs) => [...hs, { day: "", time: "" }])}>
            <Plus /> Add hours
          </Button>
        </fieldset>
        <Button disabled={busy} onClick={async () => {
          setBusy(true);
          try {
            await api.put(`/profiles/${p.id}/visiting-card`, { ...nullify(v), business_logo_asset_id: logo,
              hours: hours.filter((h) => h.day && h.time) });
            toast.success("Details saved");
            reload();
          } catch (e) {
            toast.error(errorMessage(e));
          } finally {
            setBusy(false);
          }
        }}>{busy ? "Saving…" : "Save details"}</Button>
      </CardContent>
    </Card>
  );
}

function ResumeDetails({ p, can, reload }: { p: ProfileDetail; can: Can; reload: () => void }) {
  const d = p.content.resume!;
  const [v, setV] = useState({
    objective: d.objective ?? "", summary: d.summary ?? "", experience_years: d.experience_years?.toString() ?? "",
    current_company: d.current_company ?? "", availability: d.availability ?? "", portfolio_url: d.portfolio_url ?? "",
    whatsapp: d.whatsapp ?? "",
  });
  const [busy, setBusy] = useState(false);
  const [resumeAsset, setResumeAsset] = useState<string | null>(d.resume_asset_id ?? null);
  const set = (k: keyof typeof v) => (x: string) => setV((s) => ({ ...s, [k]: x }));
  const ok = can("resume");
  return (
    <Card>
      <CardHeader><CardTitle>Resume details</CardTitle></CardHeader>
      <CardContent className="space-y-4">
        <Field label="Career objective" multiline value={v.objective} onChange={set("objective")} disabled={!ok} />
        <Field label="Professional summary" multiline value={v.summary} onChange={set("summary")} disabled={!ok} />
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Years of experience" type="number" value={v.experience_years} onChange={set("experience_years")} disabled={!ok} />
          <Field label="Current company" value={v.current_company} onChange={set("current_company")} disabled={!ok} />
          <SelectField label="Availability" value={v.availability} onChange={set("availability")} disabled={!ok}
                       options={[{ value: "", label: "Not specified" }, { value: "open_to_work", label: "Open to work" },
                         { value: "employed", label: "Employed" }, { value: "freelance", label: "Freelance" },
                         { value: "not_looking", label: "Not looking" }]} />
          <Field label="Portfolio URL" value={v.portfolio_url} onChange={set("portfolio_url")} disabled={!ok} />
          <Field label="WhatsApp" type="tel" value={v.whatsapp} onChange={set("whatsapp")} disabled={!ok} />
        </div>
        <div className="space-y-2 rounded-lg border p-3">
          <div className="flex flex-wrap items-center gap-2 pb-2">
            <span className="text-sm font-medium">Generated resume PDF:</span>
            <Button size="sm" variant="outline" onClick={() => download(`/profiles/${p.id}/resume/pdf`, `${p.slug}-draft-resume.pdf`, { source: "draft", audience: "owner" }).catch((e) => toast.error(errorMessage(e)))}>Preview (everything)</Button>
            <Button size="sm" variant="outline" disabled={!p.published} onClick={() => download(`/profiles/${p.id}/resume/pdf`, `${p.slug}-public-resume.pdf`, { source: "published", audience: "public" }).catch((e) => toast.error(errorMessage(e)))}>What visitors download</Button>
          </div>
          <p className="text-sm font-medium">Your own resume PDF (optional)</p>
          <p className="text-xs text-muted-foreground">
            Visitors can always download a PDF generated from your approved profile. You can also attach your own
            PDF (max 5 MB); it follows the &ldquo;attachments&rdquo; privacy rule and goes public only after approval.
          </p>
          <div className="flex flex-wrap items-center gap-2 text-sm">
            <span>{resumeAsset ? "A PDF is attached." : "No PDF attached."}</span>
            <label htmlFor="resume-upload" className={`inline-flex cursor-pointer items-center rounded-lg border px-3 py-1.5 ${ok ? "hover:bg-muted" : "pointer-events-none opacity-50"}`}>
              {resumeAsset ? "Replace PDF" : "Upload PDF"}
            </label>
            <input id="resume-upload" type="file" accept="application/pdf" className="sr-only" disabled={!ok}
                   onChange={async (e) => {
                     const file = e.target.files?.[0];
                     e.target.value = "";
                     if (!file) return;
                     try {
                       const id = await uploadMedia(file, "resume");
                       await api.put(`/profiles/${p.id}/resume`, { ...nullify(v),
                         experience_years: v.experience_years === "" ? null : Number(v.experience_years), resume_asset_id: id });
                       setResumeAsset(id);
                       toast.success("Resume PDF attached");
                       reload();
                     } catch (err) {
                       toast.error(errorMessage(err));
                     }
                   }} />
            {resumeAsset && ok && (
              <Button size="sm" variant="ghost" onClick={async () => {
                try {
                  await api.put(`/profiles/${p.id}/resume`, { ...nullify(v),
                    experience_years: v.experience_years === "" ? null : Number(v.experience_years), resume_asset_id: null });
                  setResumeAsset(null);
                  reload();
                } catch (err) {
                  toast.error(errorMessage(err));
                }
              }}>Remove</Button>
            )}
          </div>
        </div>
        <Button disabled={busy} onClick={async () => {
          setBusy(true);
          try {
            await api.put(`/profiles/${p.id}/resume`, { ...nullify(v),
              experience_years: v.experience_years === "" ? null : Number(v.experience_years), resume_asset_id: resumeAsset });
            toast.success("Details saved");
            reload();
          } catch (e) {
            toast.error(errorMessage(e));
          } finally {
            setBusy(false);
          }
        }}>{busy ? "Saving…" : "Save details"}</Button>
      </CardContent>
    </Card>
  );
}

// ------------------------------------------------------------------ Privacy
const RULE_LABEL: Record<FieldRule, string> = { public: "Public", private: "Approved viewers", hidden: "Only me" };

function Privacy({ p, can, onSaved }: { p: ProfileDetail; can: Can; onSaved: () => void }) {
  const [rules, setRules] = useState<Record<string, FieldRule>>(() => {
    const r: Record<string, FieldRule> = {};
    for (const f of PRIVACY_FIELDS) r[f] = p.privacy[f] ?? "public";
    return r;
  });
  const [vis, setVis] = useState<Visibility>(p.visibility);
  const [busy, setBusy] = useState(false);
  return (
    <div className="space-y-4">
      <Card>
        <CardHeader>
          <CardTitle>Profile visibility</CardTitle>
          <CardDescription>Changes apply immediately to your public page, QR codes and downloads.</CardDescription>
        </CardHeader>
        <CardContent className="flex flex-wrap items-end gap-3">
          <SelectField className="w-64" label="Who can see this profile" value={vis} onChange={(x) => setVis(x as Visibility)}
                       disabled={!can("visibility")}
                       options={[{ value: "public", label: "Public — anyone, searchable" },
                         { value: "unlisted", label: "Unlisted — anyone with the link or QR" },
                         { value: "private", label: "Private — approved viewers only" },
                         { value: "disabled", label: "Disabled — nobody" }]} />
          <Button variant="outline" disabled={!can("visibility") || vis === p.visibility} onClick={async () => {
            try {
              await api.patch(`/profiles/${p.id}/visibility`, { visibility: vis });
              toast.success("Visibility updated");
              onSaved();
            } catch (e) {
              toast.error(errorMessage(e));
            }
          }}>Apply</Button>
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>Field privacy</CardTitle>
          <CardDescription>“Approved viewers” are people you grant access to or who hold a share link.</CardDescription>
        </CardHeader>
        <CardContent>
          <table className="w-full text-sm">
            <caption className="sr-only">Privacy rule per field</caption>
            <thead><tr className="text-left text-muted-foreground"><th className="py-2 font-medium">Field</th><th className="py-2 font-medium">Visible to</th></tr></thead>
            <tbody className="divide-y">
              {PRIVACY_FIELDS.map((f) => (
                <tr key={f}>
                  <td className="py-2">{humanize(f)}</td>
                  <td className="py-2">
                    <NativeSelect aria-label={`Privacy for ${humanize(f)}`} className="max-w-52" value={rules[f]}
                                  onChange={(e) => setRules((r) => ({ ...r, [f]: e.target.value as FieldRule }))}>
                      {(Object.keys(RULE_LABEL) as FieldRule[]).map((k) => <option key={k} value={k}>{RULE_LABEL[k]}</option>)}
                    </NativeSelect>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <Button className="mt-4" disabled={busy} onClick={async () => {
            setBusy(true);
            try {
              await api.patch(`/profiles/${p.id}/privacy`, { rules });
              toast.success("Privacy rules saved");
              onSaved();
            } catch (e) {
              toast.error(errorMessage(e));
            } finally {
              setBusy(false);
            }
          }}>Save privacy rules</Button>
        </CardContent>
      </Card>
    </div>
  );
}

// ------------------------------------------------------------------ QR codes
function QRCodes({ p }: { p: ProfileDetail }) {
  const { data, error, loading, reload } = useApi(() => api.get<QRCodeInfo[]>(`/profiles/${p.id}/qr-codes`), [p.id]);
  const [label, setLabel] = useState("");
  const act = async (fn: () => Promise<unknown>, msg: string) => {
    try {
      await fn();
      toast.success(msg);
      await reload();
    } catch (e) {
      toast.error(errorMessage(e));
    }
  };
  if (loading && !data) return <Loading />;
  if (error) return <ErrorState error={error} retry={reload} />;
  return (
    <div className="space-y-4">
      <p className="text-sm text-muted-foreground">
        Each QR code points to a secure link, never to your data directly. Disable, revoke or replace a code at any time —
        scanning a code never bypasses your privacy settings.
      </p>
      <form className="flex items-end gap-2" onSubmit={(e) => {
        e.preventDefault();
        void act(() => api.post(`/profiles/${p.id}/qr-codes`, { label: label || "QR code" }), "QR code created");
        setLabel("");
      }}>
        <Field className="w-64" label="New QR code label" value={label} onChange={setLabel} placeholder="e.g. Conference badge" />
        <Button type="submit" variant="outline"><Plus /> Create</Button>
      </form>
      <div className="grid gap-4 sm:grid-cols-2">
        {data?.map((q) => (
          <Card key={q.id}>
            <CardContent className="flex gap-4 pt-4">
              {q.status === "active" ? (
                // eslint-disable-next-line @next/next/no-img-element -- backend-generated QR image
                <img src={`/api/v1/public/qr/${encodeURIComponent(q.token)}/image`} alt={`QR code ${q.label}`} className="size-28 rounded border bg-white" />
              ) : (
                <div className="grid size-28 place-items-center rounded border bg-muted text-xs text-muted-foreground">{humanize(q.status)}</div>
              )}
              <div className="min-w-0 flex-1 space-y-1.5 text-sm">
                <div className="flex items-center gap-2"><span className="font-medium">{q.label}</span><StatusBadge status={q.status} /></div>
                <p className="truncate text-xs text-muted-foreground" title={q.url}>{q.url}</p>
                <p className="text-xs text-muted-foreground">Created {date(q.created_at)}</p>
                <div className="flex flex-wrap gap-1.5">
                  <Button size="xs" variant="outline" onClick={() => download(`/qr-codes/${q.id}/download`, `qr-${q.label}.png`, { fmt: "png" })}><Download /> PNG</Button>
                  <Button size="xs" variant="outline" onClick={() => download(`/qr-codes/${q.id}/download`, `qr-${q.label}.svg`, { fmt: "svg" })}><Download /> SVG</Button>
                  {q.status === "active" && <Button size="xs" variant="outline" onClick={() => act(() => api.patch(`/qr-codes/${q.id}`, { status: "disabled" }), "Disabled")}>Disable</Button>}
                  {q.status === "disabled" && <Button size="xs" variant="outline" onClick={() => act(() => api.patch(`/qr-codes/${q.id}`, { status: "active" }), "Reactivated")}>Reactivate</Button>}
                  {q.status !== "revoked" && (
                    <>
                      <Button size="xs" variant="outline" onClick={() => confirm("Replace this code? Printed cards with the old code will stop working.") &&
                        act(() => api.post(`/qr-codes/${q.id}/replace`), "Replaced with a new code")}><RefreshCw /> Replace</Button>
                      <Button size="xs" variant="destructive" onClick={() => confirm("Revoke permanently?") &&
                        act(() => api.patch(`/qr-codes/${q.id}`, { status: "revoked" }), "Revoked")}>Revoke</Button>
                    </>
                  )}
                </div>
              </div>
            </CardContent>
          </Card>
        ))}
      </div>
    </div>
  );
}

// ------------------------------------------------------------------ Sharing
interface Grant { id: string; kind: "user" | "link"; viewer: { name: string; email: string } | null; label: string | null; expires_at: string | null; revoked_at: string | null; created_at: string }

function Sharing({ p }: { p: ProfileDetail }) {
  const { data, error, loading, reload } = useApi(() => api.get<Grant[]>(`/profiles/${p.id}/grants`), [p.id]);
  const [days, setDays] = useState("7");
  const [label, setLabel] = useState("");
  const [link, setLink] = useState<string | null>(null);
  return (
    <div className="space-y-4">
      <Card>
        <CardHeader>
          <CardTitle>Share link</CardTitle>
          <CardDescription>An expiring link that also reveals fields you marked “Approved viewers”. It is shown only once.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-3">
          <div className="flex flex-wrap items-end gap-2">
            <Field className="w-56" label="Label" value={label} onChange={setLabel} placeholder="e.g. Recruiter at Acme" />
            <SelectField className="w-40" label="Expires in" value={days} onChange={setDays}
                         options={["1", "3", "7", "14", "30", "90"].map((d) => ({ value: d, label: `${d} day${d === "1" ? "" : "s"}` }))} />
            <Button onClick={async () => {
              try {
                const r = await api.post<{ url: string }>(`/profiles/${p.id}/share-links`, { label: label || null, expires_in_days: Number(days) });
                setLink(r.url);
                await reload();
              } catch (e) {
                toast.error(errorMessage(e));
              }
            }}><Link2 /> Create link</Button>
          </div>
          {link && (
            <div className="flex items-center gap-2 rounded-lg border bg-muted p-2 text-sm">
              <code className="flex-1 truncate">{link}</code>
              <Button size="sm" variant="outline" onClick={() => navigator.clipboard.writeText(link).then(() => toast.success("Copied"))}><Copy /> Copy</Button>
            </div>
          )}
        </CardContent>
      </Card>
      <Card>
        <CardHeader><CardTitle>Who has access</CardTitle></CardHeader>
        <CardContent>
          {loading && !data ? <Loading /> : error ? <ErrorState error={error} retry={reload} /> : data?.length ? (
            <ul className="divide-y text-sm">
              {data.map((g) => (
                <li key={g.id} className="flex items-center gap-3 py-2">
                  <div className="flex-1">
                    <p className="font-medium">{g.viewer ? `${g.viewer.name} (${g.viewer.email})` : g.label ?? "Share link"}</p>
                    <p className="text-xs text-muted-foreground">
                      {g.kind === "link" ? "Share link" : "Person"} · {g.expires_at ? `expires ${date(g.expires_at)}` : "no expiry"}
                    </p>
                  </div>
                  {g.revoked_at ? <StatusBadge status="revoked" /> : (
                    <Button size="sm" variant="destructive" onClick={async () => {
                      try {
                        await api.del(`/grants/${g.id}`);
                        toast.success("Access revoked");
                        await reload();
                      } catch (e) {
                        toast.error(errorMessage(e));
                      }
                    }}>Revoke</Button>
                  )}
                </li>
              ))}
            </ul>
          ) : <p className="text-sm text-muted-foreground">No one has been granted access yet.</p>}
        </CardContent>
      </Card>
    </div>
  );
}

// ------------------------------------------------------------------ Review
interface Version { id: string; version_number: number; created_at: string; published: boolean }

function Review({ p, onChanged }: { p: ProfileDetail; onChanged: (p: ProfileDetail) => void }) {
  const { data: versions, reload } = useApi(() => api.get<Version[]>(`/profiles/${p.id}/versions`), [p.id, p.status]);
  const [busy, setBusy] = useState(false);
  const awaiting = p.status === "submitted" || p.status === "in_review";
  return (
    <div className="space-y-4">
      <Card>
        <CardHeader>
          <CardTitle>Review & publishing</CardTitle>
          <CardDescription>
            Sofzenix reviews every version before it goes public. While a new version is in review, the last approved
            version stays live.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-3 text-sm">
          <p className="flex items-center gap-2">Status: <StatusBadge status={p.status} /> {p.published && <span className="text-muted-foreground">· published {date(p.published_at)}</span>}</p>
          {p.has_unpublished_changes && !awaiting && (
            <p className="rounded-lg border border-amber-200 bg-amber-50 p-2 text-amber-900">You have changes that are not published yet.</p>
          )}
          <div className="flex flex-wrap gap-2">
            <Button disabled={busy || awaiting || p.status === "suspended"} onClick={async () => {
              setBusy(true);
              try {
                onChanged(await api.post<ProfileDetail>(`/profiles/${p.id}/submit`));
                toast.success("Submitted for review");
                await reload();
              } catch (e) {
                toast.error(errorMessage(e));
              } finally {
                setBusy(false);
              }
            }}><Send /> {awaiting ? "Awaiting review" : "Submit for review"}</Button>
            {p.published && (
              <ButtonA variant="outline" href={`/p/${p.slug}`} target="_blank" rel="noreferrer">
                <ExternalLink /> View public page
              </ButtonA>
            )}
          </div>
        </CardContent>
      </Card>
      {p.reviews.length > 0 && (
        <Card>
          <CardHeader><CardTitle>Reviewer feedback</CardTitle></CardHeader>
          <CardContent>
            <ul className="space-y-3 text-sm">
              {p.reviews.map((r, i) => (
                <li key={i} className="rounded-lg border p-3">
                  <div className="flex items-center gap-2"><StatusBadge status={r.decision} /><span className="text-xs text-muted-foreground">{date(r.created_at, true)}</span></div>
                  {r.remarks && <p className="mt-1.5 whitespace-pre-line">{r.remarks}</p>}
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>
      )}
      <Card>
        <CardHeader><CardTitle>Version history</CardTitle></CardHeader>
        <CardContent>
          {versions?.length ? (
            <ul className="divide-y text-sm">
              {versions.map((v) => (
                <li key={v.id} className="flex items-center justify-between py-2">
                  <span>Version {v.version_number} · {date(v.created_at, true)}</span>
                  {v.published && <StatusBadge status="public" />}
                </li>
              ))}
            </ul>
          ) : <p className="text-sm text-muted-foreground">No versions submitted yet.</p>}
        </CardContent>
      </Card>
    </div>
  );
}

// ------------------------------------------------------------------ Editor
export function ProfileEditor({ profileId, backHref = "/dashboard/profiles" }: { profileId: string; backHref?: string }) {
  const { data: p, error, loading, reload, setData } = useApi(() => api.get<ProfileDetail>(`/profiles/${profileId}`), [profileId]);
  const [tab, setTab] = useState("basics");

  if (loading && !p) return <Loading />;
  if (error || !p) return <ErrorState error={error ?? "Not found"} retry={reload} />;

  const ver = p.updated_at; // remount forms when the profile changes so they show fresh values
  const can: Can = (field) => p.editable_fields === null || p.editable_fields.includes(field);
  const refresh = () => void reload();
  return (
    <div>
      <div className="mb-6 flex flex-col gap-2 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <Link href={backHref} className="text-sm text-muted-foreground hover:underline">← Back</Link>
          <h1 className="text-2xl font-semibold">{p.display_name}</h1>
          <p className="mt-1 flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
            {humanize(p.type)} card <StatusBadge status={p.status} /> <StatusBadge status={p.visibility} />
            {p.company_issued && <span className="rounded bg-muted px-1.5 py-0.5 text-xs">Company-issued</span>}
          </p>
        </div>
        <ButtonLink variant="outline" href={`/dashboard/designs?profile=${p.id}`}>Design PVC card</ButtonLink>
      </div>
      <ManagedNotice p={p} />
      <Tabs value={tab} onValueChange={(v) => setTab(String(v))}>
        <div className="overflow-x-auto pb-1">
          <TabsList>
            <TabsTrigger value="basics">Basics</TabsTrigger>
            <TabsTrigger value="details">Details</TabsTrigger>
            <TabsTrigger value="sections">Sections</TabsTrigger>
            <TabsTrigger value="privacy">Privacy</TabsTrigger>
            <TabsTrigger value="qr">QR codes</TabsTrigger>
            <TabsTrigger value="sharing">Sharing</TabsTrigger>
            <TabsTrigger value="review">Review</TabsTrigger>
          </TabsList>
        </div>
        <TabsContent value="basics" className="mt-4"><Basics key={ver} p={p} can={can} onSaved={setData} /></TabsContent>
        <TabsContent value="details" className="mt-4">
          {p.type === "visiting" ? <VisitingDetails key={ver} p={p} can={can} reload={refresh} /> : <ResumeDetails key={ver} p={p} can={can} reload={refresh} />}
        </TabsContent>
        <TabsContent value="sections" className="mt-4 space-y-4">
          {SECTIONS_FOR[p.type].map((s) => <SectionList key={s} profileId={p.id} name={s} disabled={!can(s)} onChanged={refresh} />)}
        </TabsContent>
        <TabsContent value="privacy" className="mt-4"><Privacy key={ver} p={p} can={can} onSaved={refresh} /></TabsContent>
        <TabsContent value="qr" className="mt-4"><QRCodes p={p} /></TabsContent>
        <TabsContent value="sharing" className="mt-4"><Sharing p={p} /></TabsContent>
        <TabsContent value="review" className="mt-4"><Review p={p} onChanged={setData} /></TabsContent>
      </Tabs>
    </div>
  );
}
