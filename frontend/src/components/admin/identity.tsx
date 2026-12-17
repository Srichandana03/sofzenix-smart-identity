"use client";

/**
 * Staff-managed digital identities (revised client scope): the add/edit form for digital visiting cards and employee
 * digital resumes, the searchable lists and the QR/PVC download actions. Backend: /api/v1/admin/identities.
 */
import {
  ArrowDown, ArrowUp, Crop, Download, ExternalLink, Eye, FileText, FileUp, ImageUp, Plus, QrCode, Search, Trash2, X,
} from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useId, useRef, useState } from "react";
import { toast } from "sonner";

import { EmptyState, ErrorState, Loading, PageHeader, useApi } from "@/components/app/common";
import { act, LinkButton, Section, selectClass } from "@/components/console/ui";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { VisitingCardSection } from "@/components/admin/visiting-card";
import { CardDesignPicker } from "@/components/admin/card-design-picker";
import { type PhotoSource, PhotoCropDialog, type SavedCrop } from "@/components/admin/photo-crop";
import { api, download, errorMessage } from "@/lib/api";
import { DEFAULT_DESIGN } from "@/lib/card-designs";
import { COMMERCE_ENABLED } from "@/lib/features";
import { brochureType, date, fileSize, initials } from "@/lib/format";
import type { Brochure } from "@/lib/types";
import { ButtonA } from "@/components/public/button-link";
import { cn } from "@/lib/utils";

export type IdentityType = "visiting" | "resume";
export type IdentityState = "published" | "draft" | "inactive";
type Row = Record<string, string | boolean | string[] | null>;
export type QrInfo = { id: string; token: string; url: string; status: string; created_at: string; png_path: string; warning: string | null };
export type IdentitySummary = {
  id: string; type: IdentityType; slug: string; full_name: string; designation: string | null; company_name: string | null;
  email: string | null; mobile: string | null; state: IdentityState; published: boolean; active: boolean; public_url: string;
  photo_url: string | null; created_at: string; updated_at: string; published_at: string | null; qr: QrInfo | null; scans: number;
};
export type IdentityForm = {
  full_name: string; designation: string; company_name: string; mobile: string; whatsapp: string; email: string;
  website: string; office_address: string; maps_url: string; about_person: string; about_company: string;
  services: Row[]; products: Row[]; social_links: Row[]; additional_info: string;
  photo_asset_id: string | null; logo_asset_id: string | null; brochure_asset_id: string | null;
  card_front_asset_id: string | null; card_back_asset_id: string | null; ocr_text: string; card_qr_text: string;
  professional_summary: string; education: Row[]; experience: Row[]; skills: Row[]; projects: Row[];
  certifications: Row[]; achievements: Row[]; card_design: string;
};
export type IdentityDetail = IdentitySummary & Omit<IdentityForm, "full_name" | "designation" | "company_name" | "mobile" | "email"> & {
  logo_url: string | null; brochure: Brochure | null; has_unpublished_changes: boolean; version: number;
  card_front_url: string | null; card_back_url: string | null; ocr_engine: string | null; ocr_at: string | null;
  submission: { id: string; reference: string; created_at: string } | null;
};
/** What /admin/identities/extract returns: suggestions only, never saved by itself. */
export type Extraction = {
  ok: boolean; error?: string; found_text?: boolean; engine: string | null; text: string;
  fields: Partial<Record<"full_name" | "designation" | "company_name" | "mobile" | "whatsapp" | "email" | "website" | "office_address", string | null>>;
  other: string[]; qr_codes: { side: string; text: string; format: string }[];
};
type Asset = { id: string; url: string; mime: string; width: number | null; height: number | null };

export const KIND: Record<IdentityType, { one: string; many: string; list: string; add: string }> = {
  visiting: COMMERCE_ENABLED
    ? { one: "digital visiting card", many: "Digital visiting cards", list: "/admin/cards", add: "/admin/cards/new" }
    : { one: "client", many: "Clients", list: "/admin/clients", add: "/admin/clients/new" },
  resume: { one: "employee digital resume", many: "Employee digital resumes", list: "/admin/resumes", add: "/admin/resumes/new" },
};

export const EMPTY: IdentityForm = {
  full_name: "", designation: "", company_name: "", mobile: "", whatsapp: "", email: "", website: "", office_address: "",
  maps_url: "", about_person: "", about_company: "", services: [], products: [], social_links: [], additional_info: "",
  photo_asset_id: null, logo_asset_id: null, brochure_asset_id: null, card_front_asset_id: null, card_back_asset_id: null, ocr_text: "",
  card_qr_text: "", professional_summary: "", education: [], experience: [], skills: [],
  projects: [], certifications: [], achievements: [], card_design: DEFAULT_DESIGN,
};
const RESUME_LISTS = ["education", "experience", "skills", "projects", "certifications", "achievements"] as const;

// ------------------------------------------------------------------ status
export function StateBadge({ state }: { state: IdentityState }) {
  const cls = {
    published: "bg-emerald-50 text-emerald-800 ring-emerald-200",
    draft: "bg-amber-50 text-amber-900 ring-amber-200",
    inactive: "bg-slate-100 text-slate-700 ring-slate-300",
  }[state];
  const label = { published: "Published", draft: "Not published", inactive: "Deactivated" }[state];
  return <span className={cn("inline-flex rounded-full px-2 py-0.5 text-xs font-medium ring-1", cls)}>{label}</span>;
}

function Avatar({ name, url }: { name: string; url: string | null }) {
  return url ? (
    // eslint-disable-next-line @next/next/no-img-element
    <img src={url} alt="" className="size-10 shrink-0 rounded-full bg-[#0b0b0c] object-cover ring-1 ring-[#c9a961]/60" />
  ) : (
    <span aria-hidden className="grid size-10 shrink-0 place-items-center rounded-full bg-[#0b0b0c] text-sm font-semibold text-[#c9a961]">
      {initials(name)}
    </span>
  );
}

// ------------------------------------------------------------------ list
export function IdentityList({ type }: { type: IdentityType }) {
  const k = KIND[type];
  const [q, setQ] = useState("");
  const [query, setQuery] = useState("");
  const [state, setState] = useState("");
  useEffect(() => {
    const t = setTimeout(() => setQuery(q), 300);
    return () => clearTimeout(t);
  }, [q]);
  const list = useApi(() => api.get<{ total: number; items: IdentitySummary[] }>("/admin/identities", { type, q: query, state, limit: 200 }),
    [type, query, state]);
  return (
    <div className="space-y-5">
      <PageHeader title={COMMERCE_ENABLED || type === "resume" ? k.many : "Manage Clients"}
                  description={COMMERCE_ENABLED || type === "resume" ? `Search, preview, publish and manage every ${k.one}.`
                    : "Search, view, edit, publish and delete client records."}
                  actions={<LinkButton href={k.add}><Plus aria-hidden /> {COMMERCE_ENABLED || type === "resume" ? `Add ${k.one}` : "Upload visiting card"}</LinkButton>} />
      <div className="flex flex-wrap items-end gap-3">
        <div className="relative min-w-60 flex-1">
          <Label htmlFor="identity-search" className="sr-only">Search</Label>
          <Search className="pointer-events-none absolute left-2.5 top-2 size-4 text-muted-foreground" aria-hidden />
          <Input id="identity-search" type="search" className="pl-8" placeholder="Search by name, designation, company, email or phone"
                 value={q} onChange={(e) => setQ(e.target.value)} />
        </div>
        <div>
          <Label htmlFor="identity-state" className="sr-only">Status</Label>
          <select id="identity-state" className={cn(selectClass, "w-44")} value={state} onChange={(e) => setState(e.target.value)}>
            <option value="">All statuses</option>
            <option value="published">Published</option>
            <option value="draft">Not published</option>
            <option value="inactive">Deactivated</option>
          </select>
        </div>
      </div>
      {list.loading ? <Loading /> : list.error ? <ErrorState error={list.error} retry={list.reload} /> :
        list.data!.items.length === 0 ? (
          <EmptyState title={query || state ? "No matching profiles" : `No ${k.one}s yet`}
                      description={query || state ? "Try a different search." : `Add the first ${k.one}.`}
                      action={<LinkButton href={k.add}><Plus aria-hidden /> {COMMERCE_ENABLED || type === "resume" ? `Add ${k.one}` : "Upload visiting card"}</LinkButton>} />
        ) : (
          <>
            <p className="text-sm text-muted-foreground">{list.data!.total} {list.data!.total === 1 ? (type === "visiting" && !COMMERCE_ENABLED ? "client" : "profile") : (type === "visiting" && !COMMERCE_ENABLED ? "clients" : "profiles")}</p>
            <ul className="divide-y rounded-xl border bg-card" aria-label={k.many}>
              {list.data!.items.map((x) => (
                <li key={x.id} className="flex flex-wrap items-center gap-3 p-3 sm:p-4">
                  <Avatar name={x.full_name} url={x.photo_url} />
                  <div className="min-w-48 flex-1">
                    <Link href={`/admin/identities/${x.id}`} className="font-medium hover:underline">{x.full_name}</Link>
                    <p className="text-sm text-muted-foreground">{[x.designation, x.company_name].filter(Boolean).join(" · ") || "—"}</p>
                  </div>
                  <div className="text-xs text-muted-foreground">
                    <StateBadge state={x.state} />
                    <p className="mt-1">Updated {date(x.updated_at)} · {x.scans} QR {x.scans === 1 ? "scan" : "scans"}</p>
                  </div>
                  <div className="flex gap-1.5">
                    <LinkButton href={`/admin/identities/${x.id}`} size="sm" variant="outline">View / edit</LinkButton>
                    {x.published && x.active && (
                      <a className="inline-flex h-7 items-center gap-1 rounded-md border px-2.5 text-[0.8rem] hover:bg-muted"
                         href={`/p/${x.slug}`} target="_blank" rel="noopener noreferrer">
                        Open <ExternalLink className="size-3.5" aria-hidden /><span className="sr-only"> public profile of {x.full_name} (new tab)</span>
                      </a>
                    )}
                  </div>
                </li>
              ))}
            </ul>
          </>
        )}
    </div>
  );
}

// ------------------------------------------------------------------ form building blocks
function F({ label, value, onChange, type = "text", required, hint, multiline, maxLength, placeholder, autoComplete, className }: {
  label: string; value: string; onChange: (v: string) => void; type?: string; required?: boolean; hint?: string;
  multiline?: boolean; maxLength?: number; placeholder?: string; autoComplete?: string; className?: string;
}) {
  const id = useId();
  return (
    <div className={cn("space-y-1.5", className)}>
      <Label htmlFor={id}>{label}{required && <span aria-hidden className="text-destructive"> *</span>}</Label>
      {multiline ? (
        <Textarea id={id} rows={4} value={value} maxLength={maxLength} onChange={(e) => onChange(e.target.value)}
                  aria-describedby={hint ? `${id}-h` : undefined} placeholder={placeholder} />
      ) : (
        <Input id={id} type={type} value={value} required={required} maxLength={maxLength} placeholder={placeholder}
               autoComplete={autoComplete ?? "off"} onChange={(e) => onChange(e.target.value)} aria-describedby={hint ? `${id}-h` : undefined} />
      )}
      {hint && <p id={`${id}-h`} className="text-xs text-muted-foreground">{hint}</p>}
    </div>
  );
}

type Col = { key: string; label: string; type?: "text" | "textarea" | "checkbox" | "select" | "tags"; required?: boolean;
  options?: { value: string; label: string }[]; placeholder?: string; wide?: boolean };

/** Repeating rows (services, education, ...) with add, remove and reorder. */
function ListEditor({ title, item, cols, rows, onChange, max = 30 }: {
  title: string; item: string; cols: Col[]; rows: Row[]; onChange: (r: Row[]) => void; max?: number;
}) {
  const baseId = useId();
  const blank = (): Row => Object.fromEntries(cols.map((c) => [c.key, c.type === "checkbox" ? false : c.type === "tags" ? [] : c.type === "select" ? (c.options?.[0]?.value ?? "") : ""]));
  const set = (i: number, key: string, v: Row[string]) => onChange(rows.map((r, j) => (j === i ? { ...r, [key]: v } : r)));
  const move = (i: number, d: number) => {
    const next = [...rows];
    [next[i], next[i + d]] = [next[i + d], next[i]];
    onChange(next);
  };
  return (
    <fieldset className="space-y-3">
      <legend className="text-sm font-semibold">{title}</legend>
      {rows.length === 0 && <p className="text-sm text-muted-foreground">None added. Empty sections are hidden on the public profile.</p>}
      <ol className="space-y-3">
        {rows.map((r, i) => (
          <li key={i} className="rounded-lg border bg-muted/30 p-3">
            <div className="grid gap-3 sm:grid-cols-2">
              {cols.map((c) => {
                const id = `${baseId}-${i}-${c.key}`;
                const label = <Label htmlFor={id}>{c.label}{c.required && <span aria-hidden className="text-destructive"> *</span>}</Label>;
                if (c.type === "checkbox")
                  return (
                    <div key={c.key} className="flex items-center gap-2 self-end pb-1.5">
                      <input id={id} type="checkbox" className="size-4 accent-[#111827]" checked={!!r[c.key]} onChange={(e) => set(i, c.key, e.target.checked)} />
                      <Label htmlFor={id} className="font-normal">{c.label}</Label>
                    </div>
                  );
                return (
                  <div key={c.key} className={cn("space-y-1.5", (c.wide || c.type === "textarea") && "sm:col-span-2")}>
                    {label}
                    {c.type === "textarea" ? (
                      <Textarea id={id} rows={3} value={(r[c.key] as string) ?? ""} onChange={(e) => set(i, c.key, e.target.value)} />
                    ) : c.type === "select" ? (
                      <select id={id} className={selectClass} value={(r[c.key] as string) ?? ""} onChange={(e) => set(i, c.key, e.target.value)}>
                        {c.options!.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
                      </select>
                    ) : c.type === "tags" ? (
                      <Input id={id} value={((r[c.key] as string[]) ?? []).join(", ")} placeholder={c.placeholder}
                             onChange={(e) => set(i, c.key, e.target.value.split(",").map((t) => t.trimStart()))} />
                    ) : (
                      <Input id={id} value={(r[c.key] as string) ?? ""} required={c.required} placeholder={c.placeholder}
                             onChange={(e) => set(i, c.key, e.target.value)} />
                    )}
                  </div>
                );
              })}
            </div>
            <div className="mt-2 flex justify-end gap-1">
              <Button type="button" size="icon-sm" variant="ghost" disabled={i === 0} onClick={() => move(i, -1)} aria-label={`Move ${item} ${i + 1} up`}><ArrowUp /></Button>
              <Button type="button" size="icon-sm" variant="ghost" disabled={i === rows.length - 1} onClick={() => move(i, 1)} aria-label={`Move ${item} ${i + 1} down`}><ArrowDown /></Button>
              <Button type="button" size="icon-sm" variant="ghost" onClick={() => onChange(rows.filter((_, j) => j !== i))} aria-label={`Remove ${item} ${i + 1}`}><X /></Button>
            </div>
          </li>
        ))}
      </ol>
      {rows.length < max && (
        <Button type="button" size="sm" variant="outline" onClick={() => onChange([...rows, blank()])}><Plus aria-hidden /> Add {item}</Button>
      )}
    </fieldset>
  );
}

/** PNG-only image picker. The server checks the real file format too; previews sit on the card's black. */
export function PngUpload({ label, kind, assetId, url, onChange, hint }: {
  label: string; kind: "photo" | "logo"; assetId: string | null; url: string | null;
  onChange: (asset: { id: string; url: string } | null) => void; hint?: string;
}) {
  const id = useId();
  const input = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  async function pick(file: File | undefined) {
    setError(null);
    if (!file) return;
    if (file.type !== "image/png" && !file.name.toLowerCase().endsWith(".png")) {
      setError("Please choose a PNG image. JPG/JPEG files are not accepted.");
      return;
    }
    const form = new FormData();
    form.append("kind", kind);
    form.append("file", file);
    setBusy(true);
    try {
      const a = await api.upload<Asset>("/media", form);
      onChange({ id: a.id, url: a.url });
      toast.success(`${label} uploaded`);
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
      if (input.current) input.current.value = "";
    }
  }
  return (
    <div className="space-y-2">
      <Label htmlFor={id}>{label}</Label>
      <div className="flex items-center gap-4">
        <div className={cn("grid shrink-0 place-items-center overflow-hidden bg-[#0b0b0c] ring-1 ring-[#c9a961]/50",
          kind === "photo" ? "size-24 rounded-full" : "h-20 w-36 rounded-lg")}>
          {url && assetId ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img src={url} alt={`${label} preview`} className={cn("size-full", kind === "photo" ? "object-cover" : "object-contain p-2")} />
          ) : <ImageUp className="size-6 text-[#c9a961]/70" aria-hidden />}
        </div>
        <div className="space-y-2">
          <input ref={input} id={id} type="file" accept="image/png,.png" className="sr-only" onChange={(e) => pick(e.target.files?.[0])}
                 aria-describedby={`${id}-hint`} />
          <div className="flex flex-wrap gap-2">
            <Button type="button" size="sm" variant="outline" disabled={busy} onClick={() => input.current?.click()}>
              <ImageUp aria-hidden /> {busy ? "Uploading…" : assetId ? "Replace PNG" : "Upload PNG"}
            </Button>
            {assetId && <Button type="button" size="sm" variant="ghost" onClick={() => onChange(null)}>Remove</Button>}
          </div>
          <p id={`${id}-hint`} className="text-xs text-muted-foreground">{hint ?? "PNG only, up to 5 MB. Transparent PNGs keep their transparency."}</p>
          {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
        </div>
      </div>
    </div>
  );
}

const PHOTO_MAX_MB = 5;
const PHOTO_TYPES = ["image/png", "image/jpeg"];

/** The client's optional personal photograph (digital profile only; never printed on the physical card). PNG, JPG or
 * JPEG up to 5 MB. The original is uploaded privately (checked, scaled down, metadata removed), then the crop editor
 * opens: only the area the administrator applies becomes the photograph. "Adjust photo" reopens the editor on the
 * original. The preview sits on black in the same circle the public profile uses. */
export function ProfilePhotoUpload({ assetId, url, onChange }: {
  assetId: string | null; url: string | null; onChange: (asset: { id: string; url: string } | null) => void;
}) {
  const id = useId();
  const input = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [editing, setEditing] = useState<{ source: PhotoSource; saved: SavedCrop | null; isNew: boolean } | null>(null);
  async function pick(file: File | undefined) {
    setError(null);
    if (!file) return;
    const name = file.name.toLowerCase();
    if (!PHOTO_TYPES.includes(file.type) && !/\.(png|jpe?g)$/.test(name)) {
      setError("Unsupported file type. Please upload a PNG, JPG or JPEG photograph.");
      return;
    }
    if (file.size > PHOTO_MAX_MB * 1024 * 1024) {
      setError(`The photograph is larger than ${PHOTO_MAX_MB} MB. Please choose a smaller file.`);
      return;
    }
    const form = new FormData();
    form.append("file", file);
    setBusy(true);
    try {
      const a = await api.upload<Asset>("/admin/identities/photo-sources", form);
      setEditing({ source: { id: a.id, url: a.url, width: a.width ?? 1, height: a.height ?? 1 }, saved: null, isNew: true });
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
      if (input.current) input.current.value = "";
    }
  }
  async function adjust() {
    if (!assetId) return;
    setError(null);
    setBusy(true);
    try {
      const r = await api.get<{ source: Asset | null; crop: SavedCrop | null; original_available: boolean; detail?: string }>(
        `/admin/identities/photos/${assetId}/source`);
      if (!r.original_available || !r.source) {
        setError(r.detail ?? "The original photograph is no longer stored. Please upload the original again.");
        return;
      }
      setEditing({ source: { id: r.source.id, url: r.source.url, width: r.source.width ?? 1, height: r.source.height ?? 1 },
                   saved: r.crop, isNew: false });
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="space-y-2">
      <Label htmlFor={id}>Profile photo</Label>
      <div className="flex flex-wrap items-center gap-4">
        <div className="grid size-36 shrink-0 place-items-center rounded-lg bg-[#0b0b0c] ring-1 ring-[#c9a961]/50">
          {url && assetId ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img src={url} alt="Profile photo preview" data-testid="profile-photo-preview"
                 className="size-28 rounded-full border-2 border-[#c9a961] bg-[#0b0b0c] object-cover" />
          ) : <ImageUp className="size-7 text-[#c9a961]/70" aria-hidden />}
        </div>
        <div className="space-y-2">
          <input ref={input} id={id} type="file" accept="image/png,image/jpeg,.png,.jpg,.jpeg" className="sr-only"
                 onChange={(e) => pick(e.target.files?.[0])} aria-describedby={`${id}-hint`} />
          <div className="flex flex-wrap gap-2">
            <Button type="button" size="sm" variant="outline" disabled={busy} onClick={() => input.current?.click()}>
              <ImageUp aria-hidden /> {busy ? "Please wait…" : assetId ? "Replace photo" : "Upload photo"}
            </Button>
            {assetId && <Button type="button" size="sm" variant="outline" disabled={busy} onClick={adjust}>
              <Crop aria-hidden /> Adjust photo</Button>}
            {assetId && <Button type="button" size="sm" variant="ghost" disabled={busy} onClick={() => { setError(null); onChange(null); }}>
              <Trash2 aria-hidden /> Remove photo</Button>}
          </div>
          <p id={`${id}-hint`} className="text-xs text-muted-foreground">
            Optional. PNG, JPG or JPEG, up to {PHOTO_MAX_MB} MB. You choose the visible area before it is used. Not
            printed on the physical visiting card. Changes are kept when you save and shown publicly when you publish.</p>
          {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
        </div>
      </div>
      <PhotoCropDialog open={!!editing} source={editing?.source ?? null} saved={editing?.saved ?? null}
                       onCancel={() => setEditing(null)}
                       onApplied={(photo) => {
                         const isNew = editing?.isNew;
                         setEditing(null);
                         onChange(photo);
                         toast.success(isNew ? (assetId ? "Photo replaced. Save to keep it." : "Photo added. Save to keep it.")
                           : "Photo adjusted. Save to keep it.");
                       }} />
    </div>
  );
}

const BROCHURE_TYPES = ["application/pdf", "image/png", "image/jpeg"];

/** The client's optional company brochure (digital profile only; never on the physical card). PDF, PNG, JPG or JPEG,
 * up to the server's BROCHURE_MAX_MB (2 MB by default, read from /admin/identities/upload-limits). The file is stored
 * and served exactly as uploaded; the server checks the real type and refuses PDFs with scripts or attachments. */
export function BrochureUpload({ info, identityId, onChange }: {
  info: Brochure | null; identityId?: string; onChange: (brochure: Brochure | null) => void;
}) {
  const id = useId();
  const input = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [maxMb, setMaxMb] = useState(2);
  useEffect(() => {
    api.get<{ brochure_max_mb: number }>("/admin/identities/upload-limits")
      .then((r) => setMaxMb(r.brochure_max_mb)).catch(() => {});
  }, []);
  async function pick(file: File | undefined) {
    setError(null);
    if (!file) return;
    if (!BROCHURE_TYPES.includes(file.type) && !/\.(pdf|png|jpe?g)$/.test(file.name.toLowerCase())) {
      setError("Unsupported file type. Please upload the brochure as a PDF, PNG, JPG or JPEG file.");
      return;
    }
    if (file.size > maxMb * 1024 * 1024) {
      setError(`The brochure is larger than ${maxMb} MB. Please upload a smaller file.`);
      return;
    }
    const form = new FormData();
    form.append("file", file);
    if (identityId) form.append("identity_id", identityId);
    setBusy(true);
    try {
      const b = await api.upload<Brochure>("/admin/identities/brochures", form);
      onChange(b);
      toast.success(info ? "Brochure replaced. Save to keep it." : "Brochure uploaded. Save to keep it.");
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
      if (input.current) input.current.value = "";
    }
  }
  return (
    <div className="space-y-2">
      <Label htmlFor={id}>Company brochure</Label>
      <div className="flex flex-wrap items-center gap-4">
        <div className="grid size-36 shrink-0 place-items-center rounded-lg bg-[#0b0b0c] ring-1 ring-[#c9a961]/50">
          {info ? (
            <div className="px-2 text-center">
              <FileText className="mx-auto size-10 text-[#c9a961]" aria-hidden />
              <p className="mt-2 text-xs font-semibold tracking-wide text-[#c9a961]">{brochureType(info.mime)}</p>
            </div>
          ) : <FileUp className="size-7 text-[#c9a961]/70" aria-hidden />}
        </div>
        <div className="min-w-0 flex-1 space-y-2">
          {info && (
            <div data-testid="brochure-file" className="min-w-0">
              <p className="truncate text-sm font-medium" title={info.name}>{info.name}</p>
              <p className="text-xs text-muted-foreground">{brochureType(info.mime)} · {fileSize(info.bytes)}</p>
            </div>
          )}
          <input ref={input} id={id} type="file" accept="application/pdf,image/png,image/jpeg,.pdf,.png,.jpg,.jpeg"
                 className="sr-only" onChange={(e) => pick(e.target.files?.[0])} aria-describedby={`${id}-hint`} />
          <div className="flex flex-wrap gap-2">
            <Button type="button" size="sm" variant="outline" disabled={busy} onClick={() => input.current?.click()}>
              <FileUp aria-hidden /> {busy ? "Uploading…" : info ? "Replace brochure" : "Upload brochure"}
            </Button>
            {info && (
              <ButtonA size="sm" variant="outline" href={info.view_url} target="_blank" rel="noopener noreferrer">
                <Eye aria-hidden /> Preview brochure<span className="sr-only"> (opens in a new tab)</span>
              </ButtonA>
            )}
            {info && <Button type="button" size="sm" variant="ghost" disabled={busy} onClick={() => { setError(null); onChange(null); }}>
              <Trash2 aria-hidden /> Remove brochure</Button>}
          </div>
          <p id={`${id}-hint`} className="text-xs text-muted-foreground">
            Optional. One brochure per client: PDF, PNG, JPG or JPEG, up to {maxMb} MB. Kept exactly as uploaded (all
            pages, colours and layout). Not printed on the physical visiting card. Changes are kept when you save and
            shown publicly when you publish.</p>
          {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
        </div>
      </div>
    </div>
  );
}

/** Card images uploaded with the retired "Upload Visiting Card" feature: kept with the record and shown read-only. */
function EarlierCardImages({ front, back }: { front: string | null; back: string | null }) {
  return (
    <Section title="Visiting card images uploaded earlier" description="Kept with the client record. Not shown publicly.">
      <div className="grid gap-6 md:grid-cols-2">
        {([["Card front", front], ["Card back", back]] as const).map(([label, url]) => url && (
          <figure key={label} className="space-y-2">
            <figcaption className="text-sm font-medium">{label}</figcaption>
            <div className="aspect-[85.6/53.98] w-full max-w-sm overflow-hidden rounded-lg bg-muted ring-1 ring-border">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={url} alt={`${label} uploaded earlier`} className="size-full object-contain" />
            </div>
          </figure>
        ))}
      </div>
    </Section>
  );
}

/** What OCR read, for review: the full text, unplaced lines (copy into Additional information) and any QR code
 * printed on the client's card (shown only; the client's new QR always points to the Sofzenix link). */
function ExtractionReview({ extraction, ocrText, qrText, onCopyOther }: {
  extraction?: Extraction | null; ocrText: string; qrText: string; onCopyOther: (line: string) => void;
}) {
  if (!extraction && !ocrText && !qrText) return null;
  return (
    <Section title="Read from the visiting card" description="Check every field above against the card. Correct anything misread and fill in what the card does not show; nothing is added that is not on the card.">
      <div className="space-y-4 text-sm">
        {extraction && !extraction.ok && (
          <p role="alert" className="rounded-lg border border-amber-300 bg-amber-50 px-3 py-2 text-amber-900">
            Automatic reading was not possible: {extraction.error}. Please enter the details manually.</p>
        )}
        {extraction?.ok && !extraction.found_text && (
          <p role="status" className="rounded-lg border border-amber-300 bg-amber-50 px-3 py-2 text-amber-900">
            No text could be read from this image. Please enter the details manually.</p>
        )}
        {extraction?.other && extraction.other.length > 0 && (
          <div>
            <p className="font-medium">Other text on the card</p>
            <p className="text-xs text-muted-foreground">Not placed in a field. Add a line to Additional information if it should be published.</p>
            <ul className="mt-2 space-y-1">
              {extraction.other.map((line, i) => (
                <li key={i} className="flex flex-wrap items-center gap-2">
                  <span className="rounded bg-muted px-2 py-0.5">{line}</span>
                  <Button type="button" size="xs" variant="ghost" onClick={() => onCopyOther(line)}>Add to additional information</Button>
                </li>
              ))}
            </ul>
          </div>
        )}
        {qrText && (
          <div role="note" className="rounded-lg border border-sky-200 bg-sky-50 px-3 py-2 text-sky-950">
            <p className="font-medium">QR code found on the uploaded card</p>
            <p className="break-all font-mono text-xs">{qrText}</p>
            <p className="mt-1 text-xs">Shown for review only. The client&apos;s new QR code always opens their Sofzenix page, never this address.</p>
          </div>
        )}
        {ocrText && (
          <details>
            <summary className="cursor-pointer font-medium">All text read by OCR{extraction?.engine ? ` (${extraction.engine})` : ""}</summary>
            <pre className="mt-2 max-h-64 overflow-auto whitespace-pre-wrap rounded-lg bg-muted p-3 text-xs">{ocrText}</pre>
          </details>
        )}
      </div>
    </Section>
  );
}

const SOCIAL = ["linkedin", "github", "twitter", "instagram", "facebook", "youtube", "portfolio", "behance", "dribbble", "other"]
  .map((v) => ({ value: v, label: { linkedin: "LinkedIn", github: "GitHub", twitter: "X (Twitter)", youtube: "YouTube" }[v] ?? v[0].toUpperCase() + v.slice(1) }));

function fromDetail(d: IdentityDetail): IdentityForm {
  const s = (v: string | null | undefined) => v ?? "";
  return {
    full_name: d.full_name, designation: s(d.designation), company_name: s(d.company_name), mobile: s(d.mobile),
    whatsapp: s(d.whatsapp), email: s(d.email), website: s(d.website), office_address: s(d.office_address),
    maps_url: s(d.maps_url), about_person: s(d.about_person), about_company: s(d.about_company), services: d.services,
    products: d.products, social_links: d.social_links, additional_info: s(d.additional_info),
    photo_asset_id: d.photo_asset_id, logo_asset_id: d.logo_asset_id, brochure_asset_id: d.brochure_asset_id,
    card_front_asset_id: d.card_front_asset_id,
    card_back_asset_id: d.card_back_asset_id, ocr_text: s(d.ocr_text), card_qr_text: s(d.card_qr_text),
    professional_summary: s(d.professional_summary),
    education: d.education, experience: d.experience, skills: d.skills, projects: d.projects,
    certifications: d.certifications, achievements: d.achievements, card_design: d.card_design,
  };
}

/** A submission's details (routes.submissions) as form values. */
export function formFrom(d: Partial<Record<keyof IdentityForm, unknown>>): IdentityForm {
  return Object.fromEntries(Object.entries(EMPTY).map(([k, blank]) => [k, d[k as keyof IdentityForm] ?? blank])) as IdentityForm;
}

/** Payload for the API: empty strings become null and blank rows are dropped (nothing invented, nothing empty saved). */
function toPayload(f: IdentityForm, type: IdentityType) {
  const n = (v: string) => (v.trim() ? v.trim() : null);
  const clean = (rows: Row[]) => rows
    .map((r) => Object.fromEntries(Object.entries(r).map(([k, v]) => [k, typeof v === "string" ? n(v) : Array.isArray(v) ? v.map((t) => t.trim()).filter(Boolean) : v])))
    .filter((r) => Object.values(r).some((v) => (Array.isArray(v) ? v.length : typeof v === "string" ? v : false)));
  const base = {
    full_name: f.full_name.trim(), designation: n(f.designation), company_name: n(f.company_name), mobile: n(f.mobile),
    whatsapp: n(f.whatsapp), email: n(f.email), website: n(f.website), office_address: n(f.office_address),
    maps_url: n(f.maps_url), about_person: n(f.about_person), about_company: n(f.about_company),
    services: clean(f.services), products: clean(f.products), social_links: clean(f.social_links).filter((r) => r.url),
    additional_info: n(f.additional_info), photo_asset_id: f.photo_asset_id, logo_asset_id: f.logo_asset_id,
    brochure_asset_id: f.brochure_asset_id,
    card_front_asset_id: f.card_front_asset_id, card_back_asset_id: f.card_back_asset_id, ocr_text: n(f.ocr_text),
    card_qr_text: n(f.card_qr_text), card_design: f.card_design,
  };
  if (type !== "resume") return base;
  return { ...base, professional_summary: n(f.professional_summary),
    ...Object.fromEntries(RESUME_LISTS.map((k) => [k, clean(f[k])])) };
}

type CompanyDefaults = { name: string; website: string; about: string; email: string; phone: string; whatsapp: string; address: string; maps_url: string; logo_asset_id: string };

// ------------------------------------------------------------------ form
/** Reviewing a customer submission in this same form (components/admin/submissions.tsx). */
export type SubmissionMode = {
  photoUrl: string | null; brochure: Brochure | null;
  onSave: (body: object) => Promise<void>; onApprove: (body: object, publish: boolean) => Promise<void>;
};

export function IdentityEditor({ type, initial, onSaved, prefill, extraction, cardUrls, submission }: {
  type: IdentityType; initial?: IdentityDetail; onSaved?: (d: IdentityDetail) => void;
  /** Prefilled values (a customer submission) and card images uploaded earlier (retired card upload). */
  prefill?: Partial<IdentityForm>; extraction?: Extraction | null; cardUrls?: { front: string | null; back: string | null };
  submission?: SubmissionMode;
}) {
  const router = useRouter();
  const [f, setF] = useState<IdentityForm>(initial ? fromDetail(initial) : { ...EMPTY, ...prefill });
  const [photoUrl, setPhotoUrl] = useState<string | null>(initial?.photo_url ?? submission?.photoUrl ?? null);
  const [logoUrl, setLogoUrl] = useState<string | null>(initial?.logo_url ?? null);
  const [brochure, setBrochure] = useState<Brochure | null>(initial?.brochure ?? submission?.brochure ?? null);
  const frontUrl = initial?.card_front_url ?? cardUrls?.front ?? null;
  const backUrl = initial?.card_back_url ?? cardUrls?.back ?? null;
  const clientCard = type === "visiting" && !COMMERCE_ENABLED;
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [company, setCompany] = useState<CompanyDefaults | null>(null);
  const set = <K extends keyof IdentityForm>(k: K) => (v: IdentityForm[K]) => setF((x) => ({ ...x, [k]: v }));
  const resume = type === "resume";

  useEffect(() => {
    if (initial || clientCard) return;
    api.get<CompanyDefaults>("/admin/settings/company").then(setCompany).catch(() => {});
  }, [initial, clientCard]);

  function applyCompanyDetails() {
    if (!company) return;
    setF((x) => ({
      ...x, company_name: x.company_name || company.name, website: x.website || company.website,
      about_company: x.about_company || company.about, office_address: x.office_address || company.address,
      maps_url: x.maps_url || company.maps_url, logo_asset_id: x.logo_asset_id || company.logo_asset_id || null,
    }));
    if (company.logo_asset_id && !f.logo_asset_id)
      api.get<{ url: string }>(`/media/${company.logo_asset_id}/url`).then((r) => setLogoUrl(r.url)).catch(() => {});
    toast.success("Company details filled in where empty");
  }

  async function save(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (busy) return;
    const action = (e.nativeEvent as SubmitEvent).submitter?.getAttribute("value");
    setError(null);
    if (f.full_name.trim().length < 2) {
      setError("Full name is required (at least 2 characters).");
      return;
    }
    setBusy(true);
    try {
      const body = toPayload(f, type);
      if (submission) {
        if (action === "approve" || action === "publish") await submission.onApprove(body, action === "publish");
        else await submission.onSave(body);
        return;
      }
      const d = initial
        ? await api.put<IdentityDetail>(`/admin/identities/${initial.id}`, body)
        : await api.post<IdentityDetail>("/admin/identities", { type, ...body });
      toast.success(initial ? "Changes saved" : clientCard ? "Client saved" : "Profile saved");
      onSaved?.(d);
      if (!initial) router.push(`/admin/identities/${d.id}?created=1`);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={save} className="space-y-5" noValidate>
      {clientCard ? (
        (f.card_front_asset_id && frontUrl) || (f.card_back_asset_id && backUrl) ? (
          <EarlierCardImages front={f.card_front_asset_id ? frontUrl : null} back={f.card_back_asset_id ? backUrl : null} />
        ) : null
      ) : (
        <Section title="Images" description="PNG files only. They are shown on a black background, as on the card.">
          <div className="grid gap-6 md:grid-cols-2">
            <PngUpload label="Profile photo" kind="photo" assetId={f.photo_asset_id} url={photoUrl}
                       onChange={(a) => { set("photo_asset_id")(a?.id ?? null); setPhotoUrl(a?.url ?? null); }} />
            <PngUpload label="Company logo" kind="logo" assetId={f.logo_asset_id} url={logoUrl}
                       onChange={(a) => { set("logo_asset_id")(a?.id ?? null); setLogoUrl(a?.url ?? null); }} />
          </div>
        </Section>
      )}

      {clientCard && (
        <ExtractionReview extraction={extraction} ocrText={f.ocr_text} qrText={f.card_qr_text}
                          onCopyOther={(line) => set("additional_info")(f.additional_info ? `${f.additional_info}\n${line}` : line)} />
      )}

      <Section title="Personal and professional details"
               actions={!initial && company?.name ? <Button type="button" size="sm" variant="outline" onClick={applyCompanyDetails}>Use company details</Button> : undefined}>
        <div className="grid gap-4 sm:grid-cols-2">
          <F label="Full name" value={f.full_name} onChange={set("full_name")} required maxLength={200} />
          <F label="Designation" value={f.designation} onChange={set("designation")} maxLength={200} />
          <F label="Company name" value={f.company_name} onChange={set("company_name")} maxLength={200} className="sm:col-span-2" />
        </div>
      </Section>

      <Section title="Contact details" description="Each action button (call, WhatsApp, email, website, directions) appears only when its detail is entered.">
        <div className="grid gap-4 sm:grid-cols-2">
          <F label="Mobile number" type="tel" value={f.mobile} onChange={set("mobile")} placeholder="+91 98765 43210" />
          <div className="space-y-1.5">
            <F label="WhatsApp number" type="tel" value={f.whatsapp} onChange={set("whatsapp")} placeholder="+91 98765 43210"
               hint="Include the country code." />
            {f.mobile && f.whatsapp !== f.mobile && (
              <Button type="button" size="xs" variant="ghost" onClick={() => set("whatsapp")(f.mobile)}>Same as mobile</Button>
            )}
          </div>
          <F label="Email address" type="email" value={f.email} onChange={set("email")} maxLength={254} />
          <F label="Website" type="url" value={f.website} onChange={set("website")} placeholder="https://example.com" />
          <F label="Office address" value={f.office_address} onChange={set("office_address")} multiline maxLength={1000} className="sm:col-span-2"
             hint="Directions open a map search for this address unless a map link is given." />
          <F label="Google Maps link (optional)" type="url" value={f.maps_url} onChange={set("maps_url")} className="sm:col-span-2" />
        </div>
      </Section>

      {clientCard && (
        <Section title="Profile photo (optional)" description="Upload a personal photograph to display on the client's digital profile when someone scans their QR code.">
          <div className="space-y-5">
            <ProfilePhotoUpload assetId={f.photo_asset_id} url={photoUrl}
                                onChange={(a) => { set("photo_asset_id")(a?.id ?? null); setPhotoUrl(a?.url ?? null); }} />
            {f.logo_asset_id && (
              // A company logo saved before this section became the profile photo: kept unchanged (still shown on the
              // public profile) and never treated as a personal photo. It can only be removed here, not replaced.
              <div className="flex flex-wrap items-center gap-3 rounded-lg border bg-muted/30 p-3 text-sm">
                {logoUrl && (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img src={logoUrl} alt="Company logo saved earlier" className="h-12 w-20 rounded bg-[#0b0b0c] object-contain p-1" />
                )}
                <p className="min-w-48 flex-1 text-muted-foreground">
                  This client has a company logo saved earlier. It is kept and still shown on the public profile.</p>
                <Button type="button" size="sm" variant="ghost" onClick={() => { set("logo_asset_id")(null); setLogoUrl(null); }}>
                  Remove company logo</Button>
              </div>
            )}
          </div>
        </Section>
      )}

      {clientCard && (
        <Section title="Company brochure (optional)" description="Upload a company brochure to allow visitors to view or download information about the company and its services when they scan the client's QR code.">
          <BrochureUpload info={f.brochure_asset_id ? brochure : null} identityId={initial?.id}
                          onChange={(b) => { set("brochure_asset_id")(b?.asset_id ?? null); setBrochure(b); }} />
        </Section>
      )}

      <Section title="About">
        <div className="grid gap-4">
          <F label="About the person" value={f.about_person} onChange={set("about_person")} multiline maxLength={3000} />
          <F label="About the company" value={f.about_company} onChange={set("about_company")} multiline maxLength={3000} />
        </div>
      </Section>

      {resume && (
        <Section title="Employee resume" description="Professional summary, education, work experience, skills, projects, certifications and achievements.">
          <div className="space-y-6">
            <F label="Professional summary" value={f.professional_summary} onChange={set("professional_summary")} multiline maxLength={4000} />
            <ListEditor title="Education" item="education" rows={f.education} onChange={set("education")} max={20} cols={[
              { key: "institution", label: "Institution", required: true }, { key: "degree", label: "Degree" },
              { key: "specialization", label: "Specialization" }, { key: "grade", label: "Grade" },
              { key: "start_date", label: "Start (YYYY or YYYY-MM)" }, { key: "end_date", label: "End (YYYY or YYYY-MM)" }]} />
            <ListEditor title="Work experience" item="experience" rows={f.experience} onChange={set("experience")} cols={[
              { key: "role", label: "Role", required: true }, { key: "company", label: "Company", required: true },
              { key: "start_date", label: "Start (YYYY-MM)" }, { key: "end_date", label: "End (YYYY-MM)" },
              { key: "is_current", label: "Current position", type: "checkbox" },
              { key: "responsibilities", label: "Responsibilities", type: "textarea" }]} />
            <ListEditor title="Skills" item="skill" rows={f.skills} onChange={set("skills")} max={50} cols={[
              { key: "name", label: "Skill", required: true }, { key: "category", label: "Category (optional)" }]} />
            <ListEditor title="Projects" item="project" rows={f.projects} onChange={set("projects")} cols={[
              { key: "title", label: "Title", required: true }, { key: "link", label: "Link" },
              { key: "technologies", label: "Technologies (comma separated)", type: "tags", wide: true },
              { key: "description", label: "Description", type: "textarea" }]} />
            <ListEditor title="Certifications" item="certification" rows={f.certifications} onChange={set("certifications")} cols={[
              { key: "name", label: "Certification", required: true }, { key: "issuer", label: "Issuer" },
              { key: "issue_date", label: "Issued (YYYY-MM)" }, { key: "credential_url", label: "Verification link" }]} />
            <ListEditor title="Achievements" item="achievement" rows={f.achievements} onChange={set("achievements")} cols={[
              { key: "title", label: "Achievement", required: true }, { key: "date", label: "Date (YYYY-MM)" },
              { key: "description", label: "Description", type: "textarea" }]} />
          </div>
        </Section>
      )}

      {clientCard && (
        <Section title="Physical card design" description={initial?.published
          ? "The design used for the printed card. A change is applied when you save and publish; the QR code and link stay the same."
          : "The design used for the printed card. You can change it at any time; the QR code and link stay the same."}>
          <CardDesignPicker value={f.card_design} onChange={set("card_design")} />
        </Section>
      )}

      <Section title="Services and products">
        <div className="space-y-6">
          <ListEditor title="Services" item="service" rows={f.services} onChange={set("services")} cols={[
            { key: "name", label: "Service", required: true }, { key: "description", label: "Description", type: "textarea" }]} />
          <ListEditor title="Products" item="product" rows={f.products} onChange={set("products")} cols={[
            { key: "name", label: "Product", required: true }, { key: "description", label: "Description", type: "textarea" }]} />
        </div>
      </Section>

      <Section title="Social media links">
        <ListEditor title="Links" item="link" rows={f.social_links} onChange={set("social_links")} max={12} cols={[
          { key: "platform", label: "Platform", type: "select", options: SOCIAL },
          { key: "url", label: "Profile URL", required: true, placeholder: "https://" }]} />
      </Section>

      <Section title="Additional information">
        <F label="Additional information" value={f.additional_info} onChange={set("additional_info")} multiline maxLength={3000}
           hint="Anything else to show on the public profile, e.g. office hours or languages." />
      </Section>

      {error && <p role="alert" className="rounded-lg border border-destructive/30 bg-destructive/5 p-3 text-sm text-destructive">{error}</p>}
      <div className="sticky bottom-0 z-10 -mx-4 flex flex-wrap items-center gap-2 border-t bg-white/95 px-4 py-3 backdrop-blur sm:-mx-6 sm:px-6 lg:-mx-8 lg:px-8">
        {submission ? (
          <>
            <Button type="submit" variant="outline" value="save" disabled={busy}>Save review</Button>
            <Button type="submit" variant="outline" value="approve" disabled={busy}>Approve and create client</Button>
            <Button type="submit" value="publish" disabled={busy}>{busy ? "Working…" : "Approve and publish"}</Button>
            <p className="text-xs text-muted-foreground">Approving creates one client record with its link and QR code.</p>
          </>
        ) : (
          <>
            <Button type="submit" disabled={busy}>{busy ? "Saving…" : initial ? "Save changes" : clientCard ? "Save client" : "Save profile"}</Button>
            <LinkButton href={KIND[type].list} variant="ghost">Cancel</LinkButton>
            <p className="text-xs text-muted-foreground">Saved details go live when you publish{initial?.published ? " again" : ""}.</p>
          </>
        )}
      </div>
    </form>
  );
}

// ------------------------------------------------------------------ edit page with actions
export function IdentityManager({ id, created }: { id: string; created?: boolean }) {
  const router = useRouter();
  const res = useApi(() => api.get<IdentityDetail>(`/admin/identities/${id}`), [id]);
  const [check, setCheck] = useState<{ status: string; expected: string; decoded: string[] } | null>(null);
  if (res.loading) return <Loading />;
  if (res.error) return <ErrorState error={res.error} retry={res.reload} />;
  const d = res.data!;
  const k = KIND[d.type];
  const run = (path: string, msg: string) => act(async () => res.setData(await api.post<IdentityDetail>(`/admin/identities/${id}/${path}`)), msg);

  return (
    <div className="space-y-5">
      <PageHeader title={d.full_name}
                  description={<span className="inline-flex flex-wrap items-center gap-2">{k.one[0].toUpperCase() + k.one.slice(1)} <StateBadge state={d.state} />
                    {d.published && d.has_unpublished_changes && d.active && <span className="text-xs text-amber-800">Saved changes are not published yet</span>}</span>}
                  actions={<LinkButton href={k.list} variant="outline">{COMMERCE_ENABLED ? "Back to list" : "Back to clients"}</LinkButton>} />
      {created && <p role="status" className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-900">
        Saved in the database. The unique link and QR code are ready. Publish to make the details visible to people who scan it.</p>}

      {d.submission && <p className="text-sm text-muted-foreground">Created from customer submission{" "}
        <Link href={`/admin/submissions/${d.submission.id}`} className="font-medium text-foreground underline underline-offset-4">{d.submission.reference}</Link>,
        received {date(d.submission.created_at, true)}.</p>}

      <Section title="Publishing and sharing">
        <div className="grid gap-5 lg:grid-cols-[1fr_auto]">
          <div className="space-y-3 text-sm">
            <dl className="grid gap-2 sm:grid-cols-[10rem_1fr]">
              <dt className="text-muted-foreground">Public profile URL</dt>
              <dd className="break-all font-mono text-xs">{d.public_url}</dd>
              <dt className="text-muted-foreground">QR resolver URL</dt>
              <dd className="break-all font-mono text-xs">{d.qr?.url ?? "—"}</dd>
              <dt className="text-muted-foreground">Version</dt>
              <dd>{d.version ? `v${d.version}` : "Never published"}{d.published_at ? ` · published ${date(d.published_at, true)}` : ""}</dd>
              <dt className="text-muted-foreground">QR scans</dt><dd>{d.scans}</dd>
              <dt className="text-muted-foreground">Created / updated</dt><dd>{date(d.created_at, true)} / {date(d.updated_at, true)}</dd>
            </dl>
            <div className="flex flex-wrap gap-2">
              {d.active && (!d.published || d.has_unpublished_changes) && (
                <Button onClick={() => run("publish", d.published ? "Changes published" : "Profile published")}>
                  {d.published ? "Publish changes" : "Publish"}
                </Button>
              )}
              {d.published && d.active && (
                <Button variant="outline" onClick={() => confirm("Take the public profile offline? The QR code will show 'not available' until you publish again.") && run("unpublish", "Profile unpublished")}>Unpublish</Button>
              )}
              <LinkButton href={`/admin/identities/${id}/preview`} variant="outline"><Eye aria-hidden /> Preview</LinkButton>
              {d.published && d.active && (
                <a className="inline-flex h-8 items-center gap-1.5 rounded-lg border px-2.5 text-sm hover:bg-muted" href={`/p/${d.slug}`} target="_blank" rel="noopener noreferrer">
                  <ExternalLink className="size-4" aria-hidden /> Open public profile<span className="sr-only"> (new tab)</span>
                </a>
              )}
              {d.active ? (
                <Button variant="outline" onClick={() => confirm("Deactivate this profile? Its page and QR code will show 'not available'.") && run("deactivate", "Profile deactivated")}>Deactivate</Button>
              ) : (
                <Button variant="outline" onClick={() => run("activate", "Profile reactivated")}>Reactivate</Button>
              )}
              <Button variant="destructive" onClick={async () => {
                if (!confirm(`Permanently delete ${d.full_name}${COMMERCE_ENABLED ? "" : " and the uploaded card images"}? The link and QR code stop working. This cannot be undone.`)) return;
                if (await act(() => api.del(`/admin/identities/${id}`), "Profile deleted")) router.replace(k.list);
              }}><Trash2 aria-hidden /> Delete</Button>
            </div>
          </div>
          {d.qr && (
            <div className="flex flex-col items-center gap-2">
              <QrImage id={id} token={d.qr.token} name={d.full_name} />
              <Button size="sm" onClick={() => download(`/admin/identities/${id}/qr.png`, `${d.slug}-qr.png`)}><Download aria-hidden /> QR code (PNG)</Button>
              <Button size="sm" variant="ghost" onClick={async () => {
                try { setCheck(await api.get(`/admin/identities/${id}/qr-check`)); } catch (e) { toast.error(errorMessage(e)); }
              }}><QrCode aria-hidden /> Verify QR</Button>
              {check && <p role="status" className={cn("max-w-56 text-center text-xs", check.status === "pass" ? "text-emerald-700" : "text-destructive")}>
                {check.status === "pass" ? "Decoded correctly by an independent reader." : `Check ${check.status}.`}</p>}
            </div>
          )}
        </div>
      </Section>

      {!COMMERCE_ENABLED && d.type === "visiting" && (
        <VisitingCardSection id={id} slug={d.slug} name={d.full_name} published={d.published} version={`${d.updated_at}`} />
      )}

      {COMMERCE_ENABLED && d.published && (
        <Section title="Original ZOZO Black & Gold PVC card" description="Locked client template, built from the published details. 300 DPI PNGs and a print-ready PDF (CR80, 85.60 × 53.98 mm).">
          <div className="flex flex-wrap gap-2">
            <Button size="sm" variant="outline" onClick={() => download(`/admin/identities/${id}/card`, `${d.slug}-pvc-front-300dpi.png`, { kind: "png_front" }).catch((e) => toast.error(errorMessage(e)))}><Download aria-hidden /> Front PNG</Button>
            <Button size="sm" variant="outline" onClick={() => download(`/admin/identities/${id}/card`, `${d.slug}-pvc-back-300dpi.png`, { kind: "png_back" }).catch((e) => toast.error(errorMessage(e)))}><Download aria-hidden /> Back PNG</Button>
            <Button size="sm" variant="outline" onClick={() => download(`/admin/identities/${id}/card`, `${d.slug}-pvc-card.pdf`, { kind: "print_pdf" }).catch((e) => toast.error(errorMessage(e)))}><Download aria-hidden /> Print PDF</Button>
          </div>
        </Section>
      )}

      <IdentityEditor key={d.updated_at} type={d.type} initial={d} onSaved={(n) => res.setData(n)} />
    </div>
  );
}

/** Shows the gold-on-black QR (fetched with the admin session; the PNG endpoint is authenticated). */
export function QrImage({ id, token, name, size = 176 }: { id: string; token: string; name: string; size?: number }) {
  const [src, setSrc] = useState<string | null>(null);
  useEffect(() => {
    let url: string | null = null;
    let alive = true;
    fetch(`/api/v1/admin/identities/${id}/qr.png`, { credentials: "same-origin" })
      .then((r) => (r.ok ? r.blob() : null))
      .then((b) => {
        if (b && alive) {
          url = URL.createObjectURL(b);
          setSrc(url);
        }
      })
      .catch(() => {});
    return () => {
      alive = false;
      if (url) URL.revokeObjectURL(url);
    };
  }, [id, token]);
  return src ? (
    // eslint-disable-next-line @next/next/no-img-element
    <img src={src} alt={`QR code for ${name}`} width={size} height={size} className="rounded-lg" />
  ) : <div style={{ width: size, height: size }} className="rounded-lg bg-[#0b0b0c]" aria-hidden />;
}
