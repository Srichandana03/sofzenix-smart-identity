"use client";

import { useState } from "react";

import { ErrorState, Loading, PageHeader, StatusBadge, useApi } from "@/components/app/common";
import { ShipmentFields, type ShipmentForm } from "@/components/console/admin-order";
import { act, FormDialog, KeyValue, Section, TextAreaField, TextField } from "@/components/console/ui";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { date } from "@/lib/format";
import type { PrintJob } from "@/lib/types";

const FILE_LABELS: Record<string, string> = {
  card: "Card PDF (trim size, front + back)",
  bleed: "Card PDF with bleed & crop marks",
  sheet: "Imposition sheet (A4)",
  png_front: "Front PNG (300 DPI)",
  png_back: "Back PNG (300 DPI)",
};

export function JobDetail({ id }: { id: string }) {
  const j = useApi(() => api.get<PrintJob>(`/printing/jobs/${id}`), [id]);
  const [notes, setNotes] = useState("");
  const [qc, setQc] = useState<null | "pass" | "fail">(null);
  const [rejected, setRejected] = useState("0");
  const [shipping, setShipping] = useState(false);
  const [ship, setShip] = useState<ShipmentForm>({ courier: "", tracking_number: "", tracking_url: "", estimated_delivery: "" });
  if (j.loading) return <Loading />;
  if (j.error) return <ErrorState error={j.error} retry={j.reload} />;
  const d = j.data!;

  async function move(status: "printing" | "qc") {
    if (await act(() => api.post(`/printing/jobs/${id}/status`, { status, notes: notes || null }), status === "printing" ? "Printing started" : "Sent to quality check")) {
      setNotes("");
      void j.reload();
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader title={`Print job · order ${d.order_number}`}
                  description={<span className="inline-flex flex-wrap items-center gap-2">Job <StatusBadge status={d.status} /> Order <StatusBadge status={d.order_status} />{d.reprint_of_id && <span className="rounded bg-amber-100 px-1.5 text-xs text-amber-900">Reprint</span>}</span>}
                  actions={<>
                    {d.status === "queued" && <Button onClick={() => move("printing")}>Start printing</Button>}
                    {d.status === "printing" && <Button onClick={() => move("qc")}>Send to QC</Button>}
                    {d.status === "qc" && <>
                      <Button onClick={() => setQc("pass")}>QC passed</Button>
                      <Button variant="destructive" onClick={() => setQc("fail")}>QC failed</Button>
                    </>}
                    {d.order_status === "qc" && d.status === "passed" && (
                      <Button variant="outline" onClick={async () => { if (await act(() => api.post(`/printing/orders/${d.order_id}/pack`), "Order packed")) void j.reload(); }}>Pack order</Button>
                    )}
                    {d.order_status === "packed" && <Button onClick={() => setShipping(true)}>Dispatch</Button>}
                  </>} />

      <div className="grid gap-6 lg:grid-cols-2">
        <Section title="Job">
          <KeyValue items={[
            ["Quantity", `${d.quantity} cards`], ["Finish", d.finish], ["Template", `${d.template ?? "—"} (${d.orientation ?? "—"})`],
            ["QC", d.qc_status ? `${d.qc_status}${d.rejected_quantity ? ` · ${d.rejected_quantity} rejected` : ""}` : "—"],
            ["Notes", d.notes ?? "—"], ["Created", date(d.created_at, true)], ["Completed", d.completed_at ? date(d.completed_at, true) : "—"],
          ]} />
        </Section>
        <Section title="Print specification">
          {d.spec ? (
            <KeyValue items={[
              ["Trim size", `${d.spec.width_mm} × ${d.spec.height_mm} mm (CR80)`], ["Bleed", `${d.spec.bleed_mm ?? "—"} mm`],
              ["Thickness", `${d.spec.thickness_mm ?? "—"} mm PVC`], ["Corner radius", `${d.spec.corner_radius_mm ?? "—"} mm`],
              ["Colour mode", d.spec.color_mode.toUpperCase()], ["Minimum resolution", `${d.spec.min_dpi} DPI`],
            ]} />
          ) : <p className="text-sm text-muted-foreground">No specification available.</p>}
        </Section>
      </div>

      <Section title="Production files" description="Links are signed and expire after 15 minutes — reload this page for fresh links.">
        {!d.files || Object.keys(d.files).length === 0 ? <p className="text-sm text-muted-foreground">Print files have not been generated.</p> : (
          <ul className="grid gap-2 sm:grid-cols-2">
            {Object.entries(d.files).map(([k, url]) => (
              <li key={k}><a href={url} target="_blank" rel="noreferrer" className="flex items-center justify-between rounded-lg border px-3 py-2 text-sm hover:bg-muted">
                <span>{FILE_LABELS[k] ?? k}</span><span className="text-muted-foreground">Download ↗</span>
              </a></li>
            ))}
          </ul>
        )}
      </Section>

      {d.shipping && (
        <Section title="Ship to">
          <address className="text-sm not-italic">
            {d.shipping.recipient} · {d.shipping.phone}<br />
            {d.shipping.line1}{d.shipping.line2 ? `, ${d.shipping.line2}` : ""}<br />
            {d.shipping.city}, {d.shipping.state} {d.shipping.postal_code}
          </address>
        </Section>
      )}

      {(d.status === "queued" || d.status === "printing") && (
        <Section title="Operator notes">
          <TextAreaField label="Notes saved with the next status change" value={notes} onChange={setNotes} rows={2} />
        </Section>
      )}

      <FormDialog open={qc !== null} onOpenChange={(o) => !o && setQc(null)} destructive={qc === "fail"}
                  title={qc === "pass" ? "Record QC pass" : "Record QC failure"}
                  description={qc === "pass" ? "All cards meet print quality." : "A reprint job is created automatically for the rejected cards (or the whole job if none are specified)."}
                  submitLabel={qc === "pass" ? "Pass" : "Fail & reprint"}
                  onSubmit={async () => {
                    const r = qc === "fail" ? Number(rejected) || 0 : 0;
                    if (r < 0 || r > d.quantity) throw new Error(`Rejected quantity must be 0–${d.quantity}.`);
                    await api.post(`/printing/jobs/${id}/qc`, { passed: qc === "pass", rejected_quantity: r, notes: notes || null });
                    setNotes("");
                    await j.reload();
                  }}>
        {qc === "fail" && <TextField label="Rejected cards" type="number" min={0} max={d.quantity} value={rejected} onChange={setRejected} />}
        <TextAreaField label="QC notes" value={notes} onChange={setNotes} rows={2} />
      </FormDialog>

      <FormDialog open={shipping} onOpenChange={setShipping} title="Dispatch order" submitLabel="Mark dispatched"
                  onSubmit={async () => {
                    await api.post(`/printing/orders/${d.order_id}/dispatch`, { ...ship, tracking_url: ship.tracking_url || null, estimated_delivery: ship.estimated_delivery || null });
                    await j.reload();
                  }}>
        <ShipmentFields f={ship} setF={setShip} />
      </FormDialog>
    </div>
  );
}
