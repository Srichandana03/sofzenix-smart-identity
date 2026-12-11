"use client";

import Link from "next/link";
import { useState } from "react";

import { ErrorState, Loading, PageHeader, SimulatedBanner, StatusBadge, useApi } from "@/components/app/common";
import { FormDialog, KeyValue, Section, SelectField, TextAreaField, TextField, rupeesToPaise } from "@/components/console/ui";
import { Button } from "@/components/ui/button";
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { api } from "@/lib/api";
import { date, money } from "@/lib/format";
import type { OrderAction, OrderDetail } from "@/lib/types";

type Operator = { id: string; name: string; email: string };
type Dlg = null | Exclude<OrderAction["action"], "pay" | "confirm_delivery" | "request_reprint" | "invoice">;

export function AdminOrder({ id }: { id: string }) {
  const o = useApi(() => api.get<OrderDetail>(`/admin/orders/${id}`), [id]);
  const [dlg, setDlg] = useState<Dlg>(null);
  if (o.loading) return <Loading />;
  if (o.error) return <ErrorState error={o.error} retry={o.reload} />;
  const d = o.data!;
  const set = (x: OrderDetail) => o.setData(x);
  // The backend decides which actions are valid now (single source of truth for the order state machine).
  const actions = d.actions ?? [];
  const refundable = actions.find((a) => a.action === "refund")?.max_paise ?? 0;

  return (
    <div className="space-y-6">
      <PageHeader title={`Order ${d.order_number}`}
                  description={<span className="inline-flex flex-wrap items-center gap-2"><StatusBadge status={d.status} /> Payment <StatusBadge status={d.payment_status} /> · placed {date(d.created_at, true)}</span>}
                  actions={actions.length ? <>
                    {actions.filter((a) => a.action !== "invoice").map((a) => (
                      <Button key={a.action} variant={a.destructive ? "destructive" : a.action === "queue" || a.action === "ship" ? "default" : "outline"}
                              onClick={() => setDlg(a.action as Dlg)}>{a.label}</Button>
                    ))}
                  </> : undefined} />
      {d.simulated_payment && <SimulatedBanner />}

      <div className="grid gap-6 lg:grid-cols-2">
        <Section title="Customer & delivery">
          <KeyValue items={[
            ["Customer", <span key="c">{d.customer.name} · <a className="underline" href={`mailto:${d.customer.email}`}>{d.customer.email}</a></span>],
            ["Ship to", `${d.shipping.recipient}, ${d.shipping.phone}`],
            ["Address", [d.shipping.line1, d.shipping.line2, d.shipping.city, d.shipping.state, d.shipping.postal_code].filter(Boolean).join(", ")],
            ["Customer notes", d.customer_notes ?? "—"],
            ["Admin notes", d.admin_notes ?? "—"],
            ["Cancel reason", d.cancel_reason ?? "—"],
            ["Invoice", d.invoice ? `${d.invoice.number} (${date(d.invoice.issued_at)})` : "Not issued"],
          ]} />
        </Section>
        <Section title="Totals">
          <KeyValue items={[
            ["Subtotal", money(d.subtotal_paise, d.currency)], ["Discount", `− ${money(d.discount_paise, d.currency)}`],
            ["Shipping", money(d.shipping_paise, d.currency)], ["GST", money(d.tax_paise, d.currency)],
            ["Total", <strong key="t">{money(d.total_paise, d.currency)}</strong>],
            ["Refundable", money(refundable, d.currency)],
          ]} />
        </Section>
      </div>

      <Section title="Items" description="Printing always uses the design snapshot frozen at design approval.">
        <Table>
          <TableCaption className="sr-only">Order items</TableCaption>
          <TableHeader><TableRow><TableHead>Design</TableHead><TableHead>Template</TableHead><TableHead>Finish</TableHead><TableHead className="text-right">Qty</TableHead><TableHead className="text-right">Unit</TableHead><TableHead className="text-right">Total</TableHead><TableHead>Status</TableHead></TableRow></TableHeader>
          <TableBody>
            {d.items.map((it) => (
              <TableRow key={it.id}>
                <TableCell><Link className="underline underline-offset-2" href={`/admin/reviews/designs/${it.design_id}`}>v{it.design_version}</Link></TableCell>
                <TableCell>{it.template ?? "—"} <span className="text-xs text-muted-foreground">{it.orientation}</span></TableCell>
                <TableCell className="capitalize">{it.finish}</TableCell>
                <TableCell className="text-right">{it.quantity}</TableCell>
                <TableCell className="text-right">{money(it.unit_price_paise, d.currency)}</TableCell>
                <TableCell className="text-right">{money(it.total_paise, d.currency)}</TableCell>
                <TableCell><StatusBadge status={it.status} /></TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </Section>

      {!!d.print_jobs?.length && (
        <Section title="Print jobs">
          <Table>
            <TableCaption className="sr-only">Latest print job per item</TableCaption>
            <TableHeader><TableRow><TableHead>Job</TableHead><TableHead>Status</TableHead><TableHead>QC</TableHead><TableHead className="text-right">Qty</TableHead><TableHead className="text-right">Rejected</TableHead><TableHead>Notes</TableHead></TableRow></TableHeader>
            <TableBody>
              {d.print_jobs.map((j) => (
                <TableRow key={j.id}>
                  <TableCell><Link className="underline underline-offset-2" href={`/printing/jobs/${j.id}`}>{j.id.slice(0, 8)}</Link>{j.reprint_of_id && <span className="ml-1 text-xs text-amber-800">reprint</span>}</TableCell>
                  <TableCell><StatusBadge status={j.status} /></TableCell>
                  <TableCell>{j.qc_status ?? "—"}</TableCell>
                  <TableCell className="text-right">{j.quantity}</TableCell>
                  <TableCell className="text-right">{j.rejected_quantity}</TableCell>
                  <TableCell className="max-w-xs truncate">{j.notes ?? ""}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </Section>
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        <Section title="Payments">
          {d.payments.length === 0 ? <p className="text-sm text-muted-foreground">No payment attempts.</p> : (
            <ul className="space-y-2 text-sm">
              {d.payments.map((p) => (
                <li key={p.id} className="rounded-lg border p-3">
                  <div className="flex flex-wrap items-center gap-2"><StatusBadge status={p.status} /> <strong>{money(p.amount_paise, d.currency)}</strong> via {p.gateway}
                    {p.is_simulated && <span className="rounded bg-amber-100 px-1.5 text-xs font-medium text-amber-900">SIMULATED — not real money</span>}</div>
                  <div className="mt-1 text-xs text-muted-foreground">{p.gateway_payment_id ?? p.gateway_order_id} · {p.method ?? ""} {p.paid_at && `· paid ${date(p.paid_at, true)}`}{p.refunded_paise > 0 && ` · refunded ${money(p.refunded_paise, d.currency)}`}</div>
                </li>
              ))}
            </ul>
          )}
        </Section>
        <Section title="Shipments">
          {d.shipments.length === 0 ? <p className="text-sm text-muted-foreground">Not shipped yet.</p> : (
            <ul className="space-y-2 text-sm">
              {d.shipments.map((s, i) => (
                <li key={i} className="rounded-lg border p-3">
                  <div className="flex items-center gap-2"><StatusBadge status={s.status} /> {s.courier} · {s.tracking_url ? <a className="underline" href={s.tracking_url} target="_blank" rel="noreferrer">{s.tracking_number}</a> : s.tracking_number}</div>
                  <div className="mt-1 text-xs text-muted-foreground">Dispatched {date(s.dispatched_at)}{s.estimated_delivery && ` · ETA ${date(s.estimated_delivery)}`}{s.delivered_at && ` · delivered ${date(s.delivered_at)}`}</div>
                </li>
              ))}
            </ul>
          )}
        </Section>
      </div>

      <Section title="Status history">
        <ol className="space-y-2 text-sm">
          {d.history.map((h, i) => (
            <li key={i} className="flex flex-wrap items-center gap-2">
              <span className="w-40 text-muted-foreground">{date(h.created_at, true)}</span>
              {h.old_status && <><StatusBadge status={h.old_status} /> <span aria-label="to">→</span></>} <StatusBadge status={h.new_status} />
              {h.remarks && <span className="text-muted-foreground">{h.remarks}</span>}
            </li>
          ))}
        </ol>
      </Section>

      {dlg === "queue" && <QueueDialog id={id} onClose={() => setDlg(null)} onDone={set} />}
      {dlg === "cancel" && <StatusDialog id={id} status="cancelled" onClose={() => setDlg(null)} onDone={set} />}
      {dlg === "deliver" && <StatusDialog id={id} status="delivered" onClose={() => setDlg(null)} onDone={set} />}
      {dlg === "authorize_credit" && <CreditDialog id={id} onClose={() => setDlg(null)} onDone={set} />}
      {dlg === "reprint" && <ReprintDialog id={id} onClose={() => setDlg(null)} onDone={set} />}
      {dlg === "refund" && <RefundDialog id={id} max={refundable} currency={d.currency} onClose={() => setDlg(null)} onDone={set} />}
      {dlg === "ship" && <ShipmentDialog id={id} onClose={() => setDlg(null)} onDone={set} />}
    </div>
  );
}

type DlgProps = { id: string; onClose: () => void; onDone: (o: OrderDetail) => void };

function QueueDialog({ id, onClose, onDone }: DlgProps) {
  const ops = useApi(() => api.get<Operator[]>("/admin/operators"));
  const [op, setOp] = useState("");
  return (
    <FormDialog open onOpenChange={(v) => !v && onClose()} title="Queue for printing" submitLabel="Queue order"
                description="Creates one print job per item from the frozen design snapshots and generates print files."
                onSubmit={async () => onDone(await api.post<OrderDetail>(`/admin/orders/${id}/queue`, { operator_id: op || null }))}>
      {ops.loading ? <Loading /> : (
        <SelectField label="Assign operator" value={op} onChange={setOp}
                     options={[{ value: "", label: "Unassigned (operator claims later)" }, ...(ops.data ?? []).map((u) => ({ value: u.id, label: `${u.name} (${u.email})` }))]} />
      )}
    </FormDialog>
  );
}

function StatusDialog({ id, status, onClose, onDone }: DlgProps & { status: "cancelled" | "delivered" }) {
  const [remarks, setRemarks] = useState("");
  const cancel = status === "cancelled";
  return (
    <FormDialog open onOpenChange={(v) => !v && onClose()} title={cancel ? "Cancel order" : "Mark as delivered"}
                submitLabel={cancel ? "Cancel order" : "Mark delivered"} destructive={cancel}
                description={cancel ? "Paid orders move to refund pending; issue the refund afterwards." : "Closes open shipments as delivered and notifies the customer."}
                onSubmit={async () => {
                  if (cancel && remarks.trim().length < 3) throw new Error("Please give a cancellation reason.");
                  onDone(await api.post<OrderDetail>(`/admin/orders/${id}/transition`, { status, remarks: remarks.trim() || null }));
                }}>
      <TextAreaField label={cancel ? "Cancellation reason (shown to customer)" : "Remarks (optional)"} value={remarks} onChange={setRemarks} />
    </FormDialog>
  );
}

function CreditDialog({ id, onClose, onDone }: DlgProps) {
  const [reason, setReason] = useState("");
  return (
    <FormDialog open onOpenChange={(v) => !v && onClose()} title="Authorize corporate credit" submitLabel="Authorize and release to production"
                description="Lets this verified company's unpaid order go to production on agreed credit terms (invoiced outside the platform). This is recorded in the audit log with your reason."
                onSubmit={async () => {
                  if (reason.trim().length < 5) throw new Error("Reference the agreement (at least 5 characters).");
                  onDone(await api.post<OrderDetail>(`/admin/orders/${id}/authorize-credit`, { reason: reason.trim() }));
                }}>
      <TextAreaField label="Agreement reference / reason" value={reason} onChange={setReason} />
    </FormDialog>
  );
}

function ReprintDialog({ id, onClose, onDone }: DlgProps) {
  const [reason, setReason] = useState("");
  const [qty, setQty] = useState("");
  return (
    <FormDialog open onOpenChange={(v) => !v && onClose()} title="Issue replacement" submitLabel="Create reprint jobs"
                description="Creates new print jobs from the same frozen print files. Leave quantity empty to reprint every card."
                onSubmit={async () => {
                  if (reason.trim().length < 3) throw new Error("Please give a reason.");
                  const q = qty ? Number(qty) : null;
                  if (q !== null && (!Number.isInteger(q) || q < 1)) throw new Error("Quantity must be a whole number.");
                  onDone(await api.post<OrderDetail>(`/admin/orders/${id}/reprint`, { reason: reason.trim(), quantity: q }));
                }}>
      <TextField label="Quantity per item (optional)" type="number" min={1} value={qty} onChange={setQty} />
      <TextAreaField label="Reason" value={reason} onChange={setReason} />
    </FormDialog>
  );
}

function RefundDialog({ id, max, currency, onClose, onDone }: DlgProps & { max: number; currency: string }) {
  const [amount, setAmount] = useState((max / 100).toFixed(2));
  const [reason, setReason] = useState("");
  return (
    <FormDialog open onOpenChange={(v) => !v && onClose()} title="Issue refund" submitLabel="Refund" destructive
                description={`Up to ${money(max, currency)} can be refunded. A full refund cancels the order.`}
                onSubmit={async () => {
                  const paise = rupeesToPaise(amount);
                  if (!Number.isInteger(paise) || paise <= 0 || paise > max) throw new Error(`Enter an amount between ₹0.01 and ${money(max, currency)}.`);
                  if (reason.trim().length < 3) throw new Error("Please give a reason (at least 3 characters).");
                  onDone(await api.post<OrderDetail>(`/admin/orders/${id}/refund`, { amount_paise: paise, reason: reason.trim() }));
                }}>
      <TextField label="Amount (₹)" type="number" min={0.01} step="0.01" required value={amount} onChange={setAmount} />
      <TextAreaField label="Reason" value={reason} onChange={setReason} />
    </FormDialog>
  );
}

function ShipmentDialog({ id, onClose, onDone }: DlgProps) {
  const [f, setF] = useState({ courier: "", tracking_number: "", tracking_url: "", estimated_delivery: "" });
  return (
    <FormDialog open onOpenChange={(v) => !v && onClose()} title="Add shipment" submitLabel="Mark dispatched"
                onSubmit={async () => onDone(await api.post<OrderDetail>(`/admin/orders/${id}/shipment`, {
                  courier: f.courier, tracking_number: f.tracking_number, tracking_url: f.tracking_url || null, estimated_delivery: f.estimated_delivery || null,
                }))}>
      <ShipmentFields f={f} setF={setF} />
    </FormDialog>
  );
}

export type ShipmentForm = { courier: string; tracking_number: string; tracking_url: string; estimated_delivery: string };

export function ShipmentFields({ f, setF }: { f: ShipmentForm; setF: (f: ShipmentForm) => void }) {
  return (
    <>
      <TextField label="Courier" required value={f.courier} onChange={(v) => setF({ ...f, courier: v })} maxLength={120} />
      <TextField label="Tracking number" required value={f.tracking_number} onChange={(v) => setF({ ...f, tracking_number: v })} maxLength={120} />
      <TextField label="Tracking URL" type="url" value={f.tracking_url} onChange={(v) => setF({ ...f, tracking_url: v })} />
      <TextField label="Estimated delivery" type="date" value={f.estimated_delivery} onChange={(v) => setF({ ...f, estimated_delivery: v })} />
    </>
  );
}
