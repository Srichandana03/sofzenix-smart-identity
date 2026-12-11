"use client";

import { useState } from "react";

import { EmptyState, ErrorState, Loading, PageHeader, StatusBadge, useApi } from "@/components/app/common";
import { CardPair } from "@/components/card/card-preview";
import { act, FormDialog, Section, SelectField, TextAreaField, TextField } from "@/components/console/ui";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Textarea } from "@/components/ui/textarea";
import { api } from "@/lib/api";
import type { CardLayout, Template } from "@/lib/types";

type AdminTemplate = Template & { spec: Record<string, unknown> | null };

export default function AdminTemplatesPage() {
  const list = useApi(() => api.get<AdminTemplate[]>("/admin/templates"));
  const [editing, setEditing] = useState<AdminTemplate | "new" | null>(null);
  const [preview, setPreview] = useState<{ name: string; layout: CardLayout } | null>(null);

  return (
    <div className="space-y-6">
      <PageHeader title="Card templates" description="Templates are declarative JSON specs. Saving a spec creates a new immutable version; existing designs keep the version they were made with."
                  actions={<Button onClick={() => setEditing("new")}>New template</Button>} />
      {list.loading ? <Loading /> : list.error ? <ErrorState error={list.error} retry={list.reload} /> :
        !list.data?.length ? <EmptyState title="No templates" /> : (
          <div className="rounded-xl border bg-card">
            <Table>
              <TableCaption className="sr-only">Card templates</TableCaption>
              <TableHeader><TableRow><TableHead>Template</TableHead><TableHead>Type</TableHead><TableHead>Orientation</TableHead><TableHead>Version</TableHead><TableHead>Order</TableHead><TableHead>Status</TableHead><TableHead><span className="sr-only">Actions</span></TableHead></TableRow></TableHeader>
              <TableBody>
                {list.data.map((t) => (
                  <TableRow key={t.id}>
                    <TableCell><div className="font-medium">{t.name}{t.premium && <span className="ml-2 rounded bg-gold/20 px-1.5 text-xs text-gold-ink">premium</span>}</div><div className="font-mono text-xs text-muted-foreground">{t.code}</div></TableCell>
                    <TableCell className="capitalize">{t.type}</TableCell>
                    <TableCell className="capitalize">{t.orientation}</TableCell>
                    <TableCell>v{t.version ?? "—"}</TableCell>
                    <TableCell>{t.sort_order}</TableCell>
                    <TableCell><StatusBadge status={t.active ? "active" : "inactive"} /></TableCell>
                    <TableCell>
                      <div className="flex min-w-max justify-end gap-1">
                        <Button size="sm" variant="outline" onClick={() => act(async () => setPreview({ name: t.name, layout: await api.get<CardLayout>(`/templates/${t.id}/sample`) }))}>Preview</Button>
                        <Button size="sm" variant="outline" onClick={() => setEditing(t)}>Edit</Button>
                        <Button size="sm" variant="ghost" onClick={async () => {
                          if (await act(() => api.patch(`/admin/templates/${t.id}`, { active: !t.active }), t.active ? "Template hidden" : "Template activated")) void list.reload();
                        }}>{t.active ? "Deactivate" : "Activate"}</Button>
                      </div>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        )}
      {preview && (
        <Section title={`Sample preview: ${preview.name}`} actions={<Button size="sm" variant="ghost" onClick={() => setPreview(null)}>Close preview</Button>}>
          <CardPair layout={preview.layout} showGuides />
          {preview.layout.warnings.length > 0 && <ul className="mt-3 list-disc pl-5 text-sm text-amber-900">{preview.layout.warnings.map((w) => <li key={w}>{w}</li>)}</ul>}
        </Section>
      )}
      {editing && <TemplateEditor tpl={editing === "new" ? null : editing} onClose={() => setEditing(null)} onSaved={list.reload} />}
    </div>
  );
}

function TemplateEditor({ tpl, onClose, onSaved }: { tpl: AdminTemplate | null; onClose: () => void; onSaved: () => unknown }) {
  const [f, setF] = useState({
    code: tpl?.code ?? "", name: tpl?.name ?? "", description: tpl?.description ?? "", type: tpl?.type ?? "visiting",
    premium: tpl?.premium ?? false, sort_order: String(tpl?.sort_order ?? 100),
  });
  const original = tpl?.spec ? JSON.stringify(tpl.spec, null, 2) : "";
  const [spec, setSpec] = useState(original);
  const [specErr, setSpecErr] = useState("");

  return (
    <FormDialog open wide onOpenChange={(o) => !o && onClose()} title={tpl ? `Edit ${tpl.name}` : "New template"}
                submitLabel={tpl ? "Save" : "Create template"}
                description="The server validates the spec (CR80 bounds, fonts, element types) and returns any problems."
                onSubmit={async () => {
                  let parsed: Record<string, unknown> | undefined;
                  if (!tpl || spec !== original) {
                    try { parsed = JSON.parse(spec); } catch (e) { setSpecErr(`Invalid JSON: ${(e as Error).message}`); throw new Error("Spec is not valid JSON"); }
                  }
                  const sort = Number(f.sort_order);
                  if (!Number.isInteger(sort)) throw new Error("Sort order must be a whole number");
                  if (tpl) {
                    await api.patch(`/admin/templates/${tpl.id}`, { name: f.name, description: f.description || null, premium: f.premium, sort_order: sort, ...(parsed ? { spec: parsed } : {}) });
                  } else {
                    await api.post("/admin/templates", { code: f.code, name: f.name, description: f.description || null, type: f.type, premium: f.premium, sort_order: sort, spec: parsed });
                  }
                  await onSaved();
                }}>
      <div className="grid gap-4 sm:grid-cols-2">
        {!tpl && <TextField label="Code" required value={f.code} onChange={(v) => setF({ ...f, code: v })} hint="lowercase letters, digits, underscore" />}
        <TextField label="Name" required value={f.name} onChange={(v) => setF({ ...f, name: v })} />
        {!tpl && <SelectField label="Profile type" value={f.type} onChange={(v) => setF({ ...f, type: v as "visiting" | "resume" })} options={[{ value: "visiting", label: "Visiting" }, { value: "resume", label: "Resume" }]} />}
        <TextField label="Sort order" type="number" value={f.sort_order} onChange={(v) => setF({ ...f, sort_order: v })} />
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={f.premium} onChange={(e) => setF({ ...f, premium: e.target.checked })} /> Premium template</label>
      </div>
      <TextAreaField label="Description" value={f.description} onChange={(v) => setF({ ...f, description: v })} rows={2} />
      <div className="space-y-1.5">
        <Label htmlFor="tpl-spec">Spec (JSON)</Label>
        <Textarea id="tpl-spec" rows={14} className="font-mono text-xs [field-sizing:fixed]" value={spec} aria-invalid={!!specErr} aria-describedby="tpl-spec-hint"
                  onChange={(e) => { setSpec(e.target.value); setSpecErr(""); }} placeholder='{"orientation": "landscape", "front": {...}, "back": {...}}' />
        <p id="tpl-spec-hint" className={specErr ? "text-xs text-red-700" : "text-xs text-muted-foreground"}>
          {specErr || (tpl ? "Leave unchanged to keep the current version." : "Required. Copy an existing template's spec as a starting point.")}
        </p>
      </div>
    </FormDialog>
  );
}
