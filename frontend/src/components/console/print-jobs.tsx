"use client";

import { Download } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { useAuth } from "@/components/app/auth-provider";
import { EmptyState, ErrorState, Loading, PageHeader, StatusBadge, useApi } from "@/components/app/common";
import { act, LinkButton } from "@/components/console/ui";
import { Button } from "@/components/ui/button";
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { api, download, errorMessage } from "@/lib/api";
import { date } from "@/lib/format";
import type { PrintJob } from "@/lib/types";

export function JobList({ state, title, description }: { state: "open" | "done"; title: string; description: string }) {
  const { me } = useAuth();
  const jobs = useApi(() => api.get<PrintJob[]>("/printing/jobs", { state }), [state]);
  const [picked, setPicked] = useState<string[]>([]);
  const mine = (j: PrintJob) => j.operator_id === me?.id || (me?.roles.includes("admin") ?? false);
  const toggle = (id: string) => setPicked((x) => (x.includes(id) ? x.filter((y) => y !== id) : [...x, id]));
  async function batch(kind: "sheet" | "card") {
    try {
      await download("/printing/batch.pdf", `batch-${kind}-${picked.length}-jobs.pdf`, { job_ids: picked.join(","), kind });
    } catch (e) {
      toast.error(errorMessage(e));
    }
  }
  return (
    <div className="space-y-6">
      <PageHeader title={title} description={description} actions={state === "open" && picked.length > 0 ? <>
        <Button onClick={() => batch("sheet")}><Download /> Batch sheets ({picked.length})</Button>
        <Button variant="outline" onClick={() => batch("card")}>Batch card PDFs</Button>
      </> : undefined} />
      {jobs.loading ? <Loading /> : jobs.error ? <ErrorState error={jobs.error} retry={jobs.reload} /> :
        !jobs.data?.length ? <EmptyState title={state === "open" ? "No open jobs" : "No completed jobs"} description={state === "open" ? "Jobs appear here when an admin queues a paid order with an approved design." : undefined} /> : (
          <div className="rounded-xl border bg-card">
            <Table>
              <TableCaption className="sr-only">{title}</TableCaption>
              <TableHeader><TableRow>{state === "open" && <TableHead className="w-10"><span className="sr-only">Select for batch</span></TableHead>}<TableHead>Order</TableHead><TableHead>Template</TableHead><TableHead>Finish</TableHead><TableHead className="text-right">Qty</TableHead><TableHead>Job status</TableHead><TableHead>Order status</TableHead><TableHead>{state === "open" ? "Queued" : "Completed"}</TableHead><TableHead><span className="sr-only">Actions</span></TableHead></TableRow></TableHeader>
              <TableBody>
                {jobs.data.map((j) => (
                  <TableRow key={j.id}>
                    {state === "open" && (
                      <TableCell>
                        {mine(j) && (
                          <input type="checkbox" className="size-4 accent-[#111827]" checked={picked.includes(j.id)} onChange={() => toggle(j.id)}
                                 aria-label={`Select ${j.order_number} for a batch print file`} />
                        )}
                      </TableCell>
                    )}
                    <TableCell className="font-medium">{j.order_number}{j.reprint_of_id && <span className="ml-2 rounded bg-amber-100 px-1.5 text-xs text-amber-900">reprint</span>}</TableCell>
                    <TableCell>{j.template ?? "—"} <span className="text-xs text-muted-foreground">{j.orientation}</span></TableCell>
                    <TableCell className="capitalize">{j.finish}</TableCell>
                    <TableCell className="text-right">{j.quantity}{j.rejected_quantity > 0 && <div className="text-xs text-red-700">{j.rejected_quantity} rejected</div>}</TableCell>
                    <TableCell><StatusBadge status={j.status} /></TableCell>
                    <TableCell><StatusBadge status={j.order_status} /></TableCell>
                    <TableCell>{date(state === "open" ? j.created_at : j.completed_at, true)}</TableCell>
                    <TableCell>
                      <div className="flex min-w-max justify-end gap-1">
                        {state === "open" && !j.operator_id && (
                          <Button size="sm" variant="outline" onClick={async () => { if (await act(() => api.post(`/printing/jobs/${j.id}/claim`), "Job claimed")) void jobs.reload(); }}>Claim</Button>
                        )}
                        {j.operator_id && j.operator_id !== me?.id && <span className="self-center text-xs text-muted-foreground">Assigned to another operator</span>}
                        <LinkButton size="sm" href={`/printing/jobs/${j.id}`}>Open</LinkButton>
                      </div>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        )}
    </div>
  );
}
