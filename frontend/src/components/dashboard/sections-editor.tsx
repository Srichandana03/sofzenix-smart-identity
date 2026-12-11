"use client";

import { ArrowDown, ArrowUp, Pencil, Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { ErrorState, Loading, useApi } from "@/components/app/common";
import { CheckField, Field, SelectField, nullify } from "@/components/dashboard/fields";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { api, errorMessage } from "@/lib/api";
import type { ProfileType, SectionRow } from "@/lib/types";

type FieldDef = {
  key: string;
  label: string;
  kind?: "text" | "textarea" | "bool" | "select" | "list" | "date" | "asset";
  options?: string[];
  required?: boolean;
};

export const SECTIONS: Record<string, { label: string; title: (r: SectionRow) => string; fields: FieldDef[] }> = {
  experience: {
    label: "Experience",
    title: (r) => `${r.role ?? ""} · ${r.company ?? ""}`,
    fields: [
      { key: "company", label: "Company", required: true },
      { key: "role", label: "Role", required: true },
      { key: "start_date", label: "Start (YYYY-MM)", kind: "date" },
      { key: "end_date", label: "End (YYYY-MM)", kind: "date" },
      { key: "is_current", label: "I currently work here", kind: "bool" },
      { key: "responsibilities", label: "Responsibilities", kind: "textarea" },
    ],
  },
  education: {
    label: "Education",
    title: (r) => `${r.degree ?? ""} ${r.institution ? `· ${r.institution}` : ""}`,
    fields: [
      { key: "institution", label: "Institution", required: true },
      { key: "degree", label: "Degree" },
      { key: "specialization", label: "Specialization" },
      { key: "start_date", label: "Start (YYYY)", kind: "date" },
      { key: "end_date", label: "End (YYYY)", kind: "date" },
      { key: "grade", label: "Grade" },
    ],
  },
  skills: {
    label: "Skills",
    title: (r) => `${r.name}${r.proficiency ? ` · ${r.proficiency}` : ""}`,
    fields: [
      { key: "name", label: "Skill", required: true },
      { key: "category", label: "Category" },
      { key: "proficiency", label: "Proficiency", kind: "select", options: ["", "beginner", "intermediate", "advanced", "expert"] },
    ],
  },
  projects: {
    label: "Projects",
    title: (r) => String(r.title ?? ""),
    fields: [
      { key: "title", label: "Title", required: true },
      { key: "description", label: "Description", kind: "textarea" },
      { key: "technologies", label: "Technologies (comma separated)", kind: "list" },
      { key: "link", label: "Link" },
    ],
  },
  certifications: {
    label: "Certifications",
    title: (r) => `${r.name}${r.issuer ? ` · ${r.issuer}` : ""}`,
    fields: [
      { key: "name", label: "Name", required: true },
      { key: "issuer", label: "Issuer" },
      { key: "issue_date", label: "Issued (YYYY-MM)", kind: "date" },
      { key: "expiry_date", label: "Expires (YYYY-MM)", kind: "date" },
      { key: "credential_id", label: "Credential ID" },
      { key: "credential_url", label: "Credential URL" },
    ],
  },
  achievements: {
    label: "Achievements",
    title: (r) => String(r.title ?? ""),
    fields: [
      { key: "title", label: "Title", required: true },
      { key: "description", label: "Description", kind: "textarea" },
      { key: "date", label: "Date (YYYY-MM)", kind: "date" },
    ],
  },
  languages: {
    label: "Languages",
    title: (r) => `${r.name}${r.proficiency ? ` · ${r.proficiency}` : ""}`,
    fields: [
      { key: "name", label: "Language", required: true },
      { key: "proficiency", label: "Proficiency", kind: "select", options: ["", "basic", "conversational", "fluent", "native"] },
    ],
  },
  social_links: {
    label: "Social links",
    title: (r) => `${r.platform} · ${r.url}`,
    fields: [
      { key: "platform", label: "Platform", kind: "select", required: true,
        options: ["linkedin", "github", "twitter", "instagram", "facebook", "youtube", "portfolio", "behance", "dribbble", "other"] },
      { key: "url", label: "URL", required: true },
    ],
  },
  services: {
    label: "Services & products",
    title: (r) => `${r.name} (${r.kind})`,
    fields: [
      { key: "kind", label: "Type", kind: "select", options: ["service", "product"] },
      { key: "name", label: "Name", required: true },
      { key: "description", label: "Description", kind: "textarea" },
    ],
  },
  gallery: {
    label: "Gallery",
    title: (r) => String(r.caption || "Image"),
    fields: [
      { key: "asset_id", label: "Image", kind: "asset", required: true },
      { key: "caption", label: "Caption" },
    ],
  },
};

export const SECTIONS_FOR: Record<ProfileType, string[]> = {
  resume: ["experience", "education", "skills", "projects", "certifications", "achievements", "languages", "social_links"],
  visiting: ["services", "gallery", "social_links"],
};

function blank(fields: FieldDef[]): Record<string, unknown> {
  const o: Record<string, unknown> = {};
  for (const f of fields) o[f.key] = f.kind === "bool" ? false : f.kind === "list" ? [] : f.kind === "select" ? (f.options?.[0] ?? "") : "";
  return o;
}

function ItemDialog({
  open, onOpenChange, name, initial, onSave,
}: {
  open: boolean;
  onOpenChange: (v: boolean) => void;
  name: string;
  initial: Record<string, unknown>;
  onSave: (v: Record<string, unknown>) => Promise<void>;
}) {
  const def = SECTIONS[name];
  const [v, setV] = useState<Record<string, unknown>>(initial);
  const [busy, setBusy] = useState(false);
  const set = (k: string, val: unknown) => setV((p) => ({ ...p, [k]: val }));
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>{initial.id ? "Edit" : "Add"} {def.label.toLowerCase()}</DialogTitle>
        </DialogHeader>
        <form
          className="space-y-3"
          onSubmit={async (e) => {
            e.preventDefault();
            setBusy(true);
            try {
              const body: Record<string, unknown> = {};
              for (const f of def.fields) body[f.key] = v[f.key];
              await onSave(nullify(body));
              onOpenChange(false);
            } catch (err) {
              toast.error(errorMessage(err));
            } finally {
              setBusy(false);
            }
          }}
        >
          {def.fields.map((f) => {
            const val = v[f.key];
            if (f.kind === "bool") return <CheckField key={f.key} label={f.label} checked={!!val} onChange={(x) => set(f.key, x)} />;
            if (f.kind === "select")
              return (
                <SelectField key={f.key} label={f.label} value={String(val ?? "")} onChange={(x) => set(f.key, x)}
                             options={(f.options ?? []).map((o) => ({ value: o, label: o ? o.replace(/_/g, " ") : "—" }))} />
              );
            if (f.kind === "list")
              return (
                <Field key={f.key} label={f.label} value={Array.isArray(val) ? val.join(", ") : ""}
                       onChange={(x) => set(f.key, x.split(",").map((s) => s.trim()).filter(Boolean))} />
              );
            if (f.kind === "asset")
              return (
                <div key={f.key} className="space-y-1.5">
                  <label className="text-sm font-medium" htmlFor={`asset-${name}`}>{f.label}</label>
                  <input id={`asset-${name}`} type="file" accept="image/jpeg,image/png,image/webp" className="block text-sm"
                         onChange={async (e) => {
                           const file = e.target.files?.[0];
                           if (!file) return;
                           const fd = new FormData();
                           fd.set("kind", "gallery");
                           fd.set("file", file);
                           try {
                             const a = await api.upload<{ id: string }>("/media", fd);
                             set(f.key, a.id);
                             toast.success("Image uploaded");
                           } catch (err) {
                             toast.error(errorMessage(err));
                           }
                         }} />
                  {val ? <p className="text-xs text-success">Image attached</p> : null}
                </div>
              );
            return (
              <Field key={f.key} label={f.label} value={String(val ?? "")} onChange={(x) => set(f.key, x)}
                     multiline={f.kind === "textarea"} required={f.required} />
            );
          })}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>Cancel</Button>
            <Button type="submit" disabled={busy}>{busy ? "Saving…" : "Save"}</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

export function SectionList({ profileId, name, disabled, onChanged }: { profileId: string; name: string; disabled?: boolean; onChanged?: () => void }) {
  const def = SECTIONS[name];
  const base = `/profiles/${profileId}/sections/${name}`;
  const { data, error, loading, reload } = useApi(() => api.get<SectionRow[]>(base), [base]);
  const [editing, setEditing] = useState<Record<string, unknown> | null>(null);

  const after = async () => {
    await reload();
    onChanged?.();
  };
  const move = async (i: number, dir: -1 | 1) => {
    if (!data) return;
    const ids = data.map((r) => r.id);
    [ids[i], ids[i + dir]] = [ids[i + dir], ids[i]];
    try {
      await api.post(`${base}/reorder`, { ids });
      await after();
    } catch (e) {
      toast.error(errorMessage(e));
    }
  };

  return (
    <section aria-labelledby={`sec-${name}`} className="rounded-xl border bg-card p-4">
      <div className="mb-3 flex items-center justify-between">
        <h3 id={`sec-${name}`} className="font-medium">{def.label}</h3>
        <Button size="sm" variant="outline" disabled={disabled} onClick={() => setEditing(blank(def.fields))}>
          <Plus /> Add
        </Button>
      </div>
      {loading && !data ? <Loading /> : error ? <ErrorState error={error} retry={reload} /> : data && data.length ? (
        <ol className="divide-y">
          {data.map((r, i) => (
            <li key={r.id} className="flex items-center gap-2 py-2 text-sm">
              <span className="flex-1 truncate">{def.title(r)}</span>
              <Button size="icon-sm" variant="ghost" aria-label="Move up" disabled={disabled || i === 0} onClick={() => move(i, -1)}><ArrowUp /></Button>
              <Button size="icon-sm" variant="ghost" aria-label="Move down" disabled={disabled || i === data.length - 1} onClick={() => move(i, 1)}><ArrowDown /></Button>
              <Button size="icon-sm" variant="ghost" aria-label={`Edit ${def.title(r)}`} disabled={disabled} onClick={() => setEditing({ ...r })}><Pencil /></Button>
              <Button size="icon-sm" variant="ghost" aria-label={`Delete ${def.title(r)}`} disabled={disabled}
                      onClick={async () => {
                        if (!confirm("Delete this entry?")) return;
                        try {
                          await api.del(`${base}/${r.id}`);
                          await after();
                        } catch (e) {
                          toast.error(errorMessage(e));
                        }
                      }}><Trash2 /></Button>
            </li>
          ))}
        </ol>
      ) : (
        <p className="text-sm text-muted-foreground">Nothing added yet.</p>
      )}
      {editing && (
        <ItemDialog
          key={String(editing.id ?? "new")}
          open
          onOpenChange={(o) => !o && setEditing(null)}
          name={name}
          initial={editing}
          onSave={async (body) => {
            if (editing.id) await api.patch(`${base}/${editing.id}`, body);
            else await api.post(base, body);
            toast.success("Saved");
            await after();
          }}
        />
      )}
    </section>
  );
}
