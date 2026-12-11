"use client";

import { AlertTriangle, CheckCircle2, Download, QrCode, RotateCcw, Save, ScanLine, Send, ShoppingCart, XCircle } from "lucide-react";
import Link from "next/link";
import { useEffect, useMemo, useRef, useState } from "react";
import { toast } from "sonner";

import { ErrorState, Loading, StatusBadge, useApi } from "@/components/app/common";
import { CardPreview } from "@/components/card/card-preview";
import { CheckField, Field, SelectField } from "@/components/dashboard/fields";
import { Button } from "@/components/ui/button";
import { ButtonLink } from "@/components/public/button-link";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { api, download, errorMessage } from "@/lib/api";
import { date } from "@/lib/format";
import type { CardLayout, CardSettings, Design, QrCheck, QRCodeInfo, Template } from "@/lib/types";

const FONTS: { value: CardSettings["font_family"]; label: string }[] = [
  { value: "poppins", label: "Poppins (modern sans)" }, { value: "inter", label: "Inter (grotesque sans)" },
  { value: "fjalla", label: "Fjalla One (condensed)" }, { value: "vera", label: "Classic sans" },
  { value: "crimson", label: "Crimson Text (serif)" },
];

const QR_STYLES: { value: CardSettings["qr_style"]; label: string }[] = [
  { value: "gold_panel", label: "Gold panel (dark code on gold, reliable)" },
  { value: "standard", label: "Standard black on white (most reliable)" },
  { value: "gold_on_black", label: "Gold on black, as the reference card (inverted: some scanner apps fail)" },
];

const COLOR_KEYS: { key: keyof CardSettings; label: string }[] = [
  { key: "background_color", label: "Background" },
  { key: "primary_color", label: "Primary" },
  { key: "accent_color", label: "Accent" },
  { key: "text_color", label: "Text" },
];
const TOGGLES: { key: keyof CardSettings; label: string }[] = [
  { key: "show_photo", label: "Photo" },
  { key: "show_logo", label: "Logo" },
  { key: "show_phone", label: "Phone" },
  { key: "show_whatsapp", label: "WhatsApp" },
  { key: "show_email", label: "Email" },
  { key: "show_website", label: "Website" },
  { key: "show_location", label: "Location" },
];

function ColorInput({ label, value, onChange, disabled }: { label: string; value: string; onChange: (v: string) => void; disabled?: boolean }) {
  const id = `c-${label}`;
  return (
    <div className="flex items-center gap-2">
      <input id={id} type="color" value={value} disabled={disabled} onChange={(e) => onChange(e.target.value)}
             className="h-8 w-10 cursor-pointer rounded border bg-transparent p-0.5" />
      <label htmlFor={id} className="text-sm">{label}</label>
      <code className="ml-auto text-xs text-muted-foreground">{value}</code>
    </div>
  );
}

export function DesignEditor({ designId, orderHref = (id: string) => `/dashboard/orders/new?design=${id}`, backHref = "/dashboard/designs" }: {
  designId: string;
  orderHref?: (designId: string) => string;
  backHref?: string;
}) {
  const { data: design, error, loading, reload, setData } = useApi(() => api.get<Design>(`/designs/${designId}`), [designId]);
  const [settings, setSettings] = useState<Partial<CardSettings>>({});
  const [templateId, setTemplateId] = useState<string>("");
  const [qrId, setQrId] = useState<string>("");
  const [name, setName] = useState("");
  const [layout, setLayout] = useState<CardLayout | null>(null);
  const [side, setSide] = useState<"front" | "back">("front");
  const [guides, setGuides] = useState(true);
  const [bleed, setBleed] = useState(false);
  const [qrCheckState, setQrCheck] = useState<{ fp: string; result: QrCheck } | null>(null);
  const [checking, setChecking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [previewing, setPreviewing] = useState(false);
  const loadedFor = useRef<string | null>(null);

  // Initialise editor state from the loaded design once per design version.
  useEffect(() => {
    if (!design) return;
    const k = `${design.id}:${design.version}:${design.updated_at}`;
    if (loadedFor.current === k) return;
    loadedFor.current = k;
    setSettings({ ...(design.layout?.settings ?? {}), ...design.settings });
    setTemplateId(design.template.id);
    setQrId(design.qr_code_id ?? "");
    setName(design.name);
    setLayout(design.layout ?? null);
  }, [design]);

  // Only templates of the same card type (visiting/resume) as the current one can be used.
  const { data: allTemplates } = useApi(() => api.get<Template[]>("/templates"), []);
  const curTemplate = allTemplates?.find((t) => t.id === design?.template.id);
  const templates = curTemplate ? allTemplates!.filter((t) => t.type === curTemplate.type) : undefined;
  const selTemplate = allTemplates?.find((t) => t.id === templateId);
  const { data: qrs } = useApi(() => (design ? api.get<QRCodeInfo[]>(`/profiles/${design.profile_id}/qr-codes`) : Promise.resolve([] as QRCodeInfo[])), [design?.profile_id]);

  const locked = design ? design.status === "submitted" || design.status === "in_review" : true;
  const dirty = useMemo(() => {
    if (!design) return false;
    const base = { ...(design.layout?.settings ?? {}), ...design.settings };
    return JSON.stringify(base) !== JSON.stringify(settings) || templateId !== design.template.id || name !== design.name ||
      (qrId || null) !== design.qr_code_id;
  }, [design, settings, templateId, name, qrId]);

  // Debounced live preview of unsaved state.
  useEffect(() => {
    if (!design || !dirty) return;
    const t = setTimeout(async () => {
      setPreviewing(true);
      try {
        setLayout(await api.get<CardLayout>(`/designs/${design.id}/layout`, {
          settings: JSON.stringify(settings), template_id: templateId !== design.template.id ? templateId : undefined }));
      } catch (e) {
        toast.error(errorMessage(e));
      } finally {
        setPreviewing(false);
      }
    }, 350);
    return () => clearTimeout(t);
  }, [design, settings, templateId, dirty]);

  if (loading && !design) return <Loading />;
  if (error || !design) return <ErrorState error={error ?? "Not found"} retry={reload} />;

  const set = <K extends keyof CardSettings>(k: K, v: CardSettings[K]) => setSettings((s) => ({ ...s, [k]: v }));
  const save = async () => {
    setBusy(true);
    try {
      const d = await api.patch<Design>(`/designs/${design.id}`, {
        name, settings, template_id: templateId !== design.template.id ? templateId : undefined,
        qr_code_id: qrId || null,
      });
      setData(d);
      toast.success(design.status === "approved" ? "Saved as a new version — submit it for approval again" : "Design saved");
      return d;
    } catch (e) {
      toast.error(errorMessage(e));
      return null;
    } finally {
      setBusy(false);
    }
  };
  const lay = layout ?? design.layout;
  // A check result only applies to the exact settings it was run with.
  const fp = JSON.stringify([settings, templateId]);
  const qrCheck = qrCheckState?.fp === fp ? qrCheckState.result : null;
  const runQrCheck = async () => {
    setChecking(true);
    try {
      const result = await api.post<QrCheck>(`/designs/${design.id}/qr-check`, {
        settings, template_id: templateId !== design.template.id ? templateId : undefined });
      setQrCheck({ fp, result });
    } catch (e) {
      toast.error(errorMessage(e));
    } finally {
      setChecking(false);
    }
  };
  const exportable = design.orderable && !dirty;
  const slugName = design.name.replace(/[^a-z0-9]+/gi, "-").toLowerCase();

  return (
    <div>
      <div className="mb-6 flex flex-col gap-2 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <Link href={backHref} className="text-sm text-muted-foreground hover:underline">← Back to designs</Link>
          <h1 className="text-2xl font-semibold">{design.name}</h1>
          <p className="mt-1 flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
            {design.template.name} · v{design.version} <StatusBadge status={design.status} />
            {design.profile && <span>· {design.profile.display_name}</span>}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {design.orderable && !dirty && (
            <ButtonLink href={orderHref(design.id)}><ShoppingCart /> Order cards</ButtonLink>
          )}
          <Button variant="outline" onClick={() => download(`/designs/${design.id}/proof`, `proof-${design.name}.pdf`)}><Download /> Proof PDF</Button>
        </div>
      </div>
      <div className="mb-4 flex flex-wrap items-center gap-2 rounded-lg border bg-card p-2 text-sm">
        <span className="px-1 font-medium">Print files</span>
        {exportable ? (
          <>
            <Button size="sm" variant="outline" onClick={() => download(`/designs/${design.id}/export`, `${slugName}-print.pdf`, { kind: "print_pdf" })}><Download /> Print-ready PDF</Button>
            <Button size="sm" variant="outline" onClick={() => download(`/designs/${design.id}/export`, `${slugName}-bleed.pdf`, { kind: "bleed_pdf" })}><Download /> PDF with bleed</Button>
            <Button size="sm" variant="outline" onClick={() => download(`/designs/${design.id}/export`, `${slugName}-front.png`, { kind: "png_front" })}>PNG front (300 DPI)</Button>
            <Button size="sm" variant="outline" onClick={() => download(`/designs/${design.id}/export`, `${slugName}-back.png`, { kind: "png_back" })}>PNG back (300 DPI)</Button>
          </>
        ) : (
          <span className="text-muted-foreground">Available once this design version is approved (download the watermarked proof meanwhile).</span>
        )}
      </div>

      {design.review_remarks && (
        <div role="note" className="mb-4 rounded-lg border border-orange-200 bg-orange-50 p-3 text-sm text-orange-900">
          <strong>Reviewer remarks:</strong> {design.review_remarks}
        </div>
      )}
      {locked && (
        <div role="note" className="mb-4 rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900">
          Submitted {date(design.submitted_at, true)} — editing is locked until Sofzenix reviews it.
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_340px]">
        <div className="space-y-4">
          <div className="flex flex-wrap items-center gap-2">
            <div role="group" aria-label="Card side" className="inline-flex rounded-lg border p-0.5">
              {(["front", "back"] as const).map((s) => (
                <button key={s} aria-pressed={side === s} onClick={() => setSide(s)}
                        className={`rounded-md px-3 py-1 text-sm capitalize ${side === s ? "bg-primary text-primary-foreground" : ""}`}>{s}</button>
              ))}
            </div>
            <CheckField label="Safe-zone guides" checked={guides} onChange={setGuides} />
            <CheckField label="Bleed guides" checked={bleed} onChange={setBleed} />
            {previewing && <span className="text-xs text-muted-foreground" role="status">Updating preview…</span>}
          </div>
          {lay ? (
            <div className={lay.orientation === "portrait" ? "mx-auto max-w-xs" : "mx-auto max-w-xl"}>
              <CardPreview layout={lay} side={side} showGuides={guides} showBleed={bleed} />
              <p className="mt-2 text-center text-xs text-muted-foreground">
                CR80 {lay.width_mm} × {lay.height_mm} mm · {lay.thickness_mm} mm PVC · red dashes = {lay.safe_mm} mm safe zone
                {bleed ? ` · blue dashes = trim, outer edge = ${lay.bleed_mm} mm bleed` : ` · ${lay.bleed_mm} mm bleed`}
              </p>
              <p className="mt-1 text-center text-xs text-muted-foreground">Gold is shown digitally; metallic ink or foil depends on the printing vendor.</p>
            </div>
          ) : <Loading />}
          <div className="flex flex-wrap items-center gap-2">
            <Button size="sm" variant="outline" onClick={runQrCheck} disabled={checking}><ScanLine /> {checking ? "Decoding…" : "Check QR scan"}</Button>
            {qrCheck && (
              <p role="status" className={`flex items-center gap-1.5 text-sm ${qrCheck.status === "pass" ? "text-success" : qrCheck.status === "fail" ? "text-red-700" : "text-muted-foreground"}`}>
                {qrCheck.status === "pass" ? <CheckCircle2 className="size-4" aria-hidden /> : qrCheck.status === "fail" ? <XCircle className="size-4" aria-hidden /> : <QrCode className="size-4" aria-hidden />}
                {qrCheck.status === "pass" ? `Decoded from the 300 DPI print render: ${qrCheck.expected}` : qrCheck.detail}
              </p>
            )}
          </div>
          {lay && lay.warnings.length > 0 && (
            <div role="alert" className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900">
              <p className="mb-1 flex items-center gap-1.5 font-medium"><AlertTriangle className="size-4" aria-hidden /> Print checks</p>
              <ul className="list-disc space-y-0.5 pl-5">{lay.warnings.map((w) => <li key={w}>{w}</li>)}</ul>
            </div>
          )}
          {lay && (lay.notices?.length ?? 0) > 0 && (
            <div role="note" className="rounded-lg border bg-muted/40 p-3 text-sm text-muted-foreground">
              <ul className="list-disc space-y-0.5 pl-5">{lay.notices!.map((w) => <li key={w}>{w}</li>)}</ul>
            </div>
          )}
        </div>

        <Card>
          <CardHeader><CardTitle>Customise</CardTitle></CardHeader>
          <CardContent className="space-y-5">
            <Field label="Design name" value={name} onChange={setName} disabled={locked} />
            <SelectField label="Template" value={templateId} onChange={setTemplateId} disabled={locked}
                         options={(templates ?? [{ id: design.template.id, name: design.template.name } as Template]).map((t) => ({
                           value: t.id, label: `${t.name}${t.orientation ? ` (${t.orientation})` : ""}` }))} />
            <SelectField label="QR code on card" value={qrId} onChange={setQrId} disabled={locked}
                         options={[{ value: "", label: "Default active code" },
                           ...(qrs ?? []).filter((q) => q.status === "active").map((q) => ({ value: q.id, label: q.label }))]} />
            {selTemplate?.locked ? (
              <div role="note" className="rounded-lg border border-gold/40 bg-gold/10 p-3 text-sm">
                <p className="font-medium">Client-approved design: layout locked</p>
                <p className="mt-1 text-muted-foreground">
                  Colours, fonts, sizes, positions, QR appearance and branding are fixed to the approved physical card.
                  The name, designation and company come from your published profile; update them on the profile and
                  get it approved. The QR code is your permanent profile code and never changes.
                </p>
              </div>
            ) : (
              <>
              <fieldset className="space-y-2">
                <legend className="mb-1 text-sm font-medium">Colours</legend>
                {COLOR_KEYS.map(({ key, label }) => (
                  <ColorInput key={key} label={label} value={String(settings[key] ?? "#000000")} disabled={locked}
                              onChange={(v) => set(key, v as never)} />
                ))}
              </fieldset>
              <SelectField label={selTemplate?.defaults?.name_font ? "Font (designation, company)" : "Font"}
                           value={String(settings.font_family ?? "poppins")} disabled={locked}
                           onChange={(v) => set("font_family", v as CardSettings["font_family"])}
                           options={FONTS} />
              {selTemplate?.defaults?.name_font && (
                <SelectField label="Name font" value={String(settings.name_font ?? "")} disabled={locked}
                             onChange={(v) => set("name_font", v as CardSettings["name_font"])}
                             options={[{ value: "", label: "Same as the main font" }, ...FONTS]} />
              )}
              <div className="space-y-1.5">
                <label htmlFor="text-scale" className="flex justify-between text-sm font-medium">
                  <span>Text size</span><span className="text-muted-foreground">{Math.round(Number(settings.text_scale ?? 1) * 100)}%</span>
                </label>
                <input id="text-scale" type="range" min={0.8} max={1.3} step={0.05} disabled={locked}
                       value={Number(settings.text_scale ?? 1)} onChange={(e) => set("text_scale", Number(e.target.value))}
                       className="w-full accent-[#c6a15b]" />
                <p className="text-xs text-muted-foreground">Long names shrink automatically to stay inside the safe zone.</p>
              </div>
              {selTemplate?.supports_align && (
                <SelectField label="Text alignment" value={String(settings.text_align ?? "")} disabled={locked}
                             onChange={(v) => set("text_align", v as CardSettings["text_align"])}
                             options={[{ value: "", label: "Template default (centred)" }, { value: "left", label: "Left" },
                               { value: "center", label: "Centre" }, { value: "right", label: "Right" }]} />
              )}
              <SelectField label="QR colour" value={String(settings.qr_style ?? "standard")} disabled={locked}
                           onChange={(v) => set("qr_style", v as CardSettings["qr_style"])}
                           options={QR_STYLES.map((q) => ({ value: q.value, label: q.label }))} />
              <Field label="Tagline" value={String(settings.tagline ?? "")} onChange={(v) => set("tagline", v)} disabled={locked} maxLength={60} />
              <fieldset className="grid grid-cols-2 gap-2">
                <legend className="mb-1 text-sm font-medium">Show on card</legend>
                {TOGGLES.map(({ key, label }) => (
                  <CheckField key={key} label={label} checked={Boolean(settings[key])} disabled={locked}
                              onChange={(v) => set(key, v as never)} />
                ))}
                {design.brand_optional && (
                  <CheckField label="Powered by Sofzenix" checked={settings.show_brand !== false} disabled={locked}
                              onChange={(v) => set("show_brand", v)} />
                )}
              </fieldset>
              </>
            )}
            <div className="flex flex-wrap gap-2 border-t pt-4">
              <Button onClick={save} disabled={busy || locked || !dirty}><Save /> Save</Button>
              <Button variant="outline" disabled={busy || locked} onClick={async () => {
                try {
                  const d = await api.post<Design>(`/designs/${design.id}/reset`);
                  setData(d);
                  toast.success("Reset to template defaults");
                } catch (e) {
                  toast.error(errorMessage(e));
                }
              }}><RotateCcw /> Reset</Button>
              <Button variant="secondary" disabled={busy || locked || design.status === "approved" && !dirty} onClick={async () => {
                const saved = dirty ? await save() : design;
                if (!saved) return;
                try {
                  setData(await api.post<Design>(`/designs/${design.id}/submit`));
                  toast.success("Submitted for design approval");
                } catch (e) {
                  toast.error(errorMessage(e));
                }
              }}><Send /> Submit for approval</Button>
            </div>
            <p className="text-xs text-muted-foreground">
              The printed card always uses your approved profile content. Approved designs are frozen for orders; edits create a new version.
            </p>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
