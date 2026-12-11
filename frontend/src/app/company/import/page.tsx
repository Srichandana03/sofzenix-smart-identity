"use client";

import { useRef, useState } from "react";

import { EmptyState, ErrorState, Loading, PageHeader, StatusBadge, useApi } from "@/components/app/common";
import { act, Section } from "@/components/console/ui";
import { Button } from "@/components/ui/button";
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { api, download } from "@/lib/api";
import { date } from "@/lib/format";

type Row = {
  row: number; employee_id: string | null; name: string | null; email: string | null; phone: string | null;
  department: string | null; designation: string | null; profile_type: string | null; joining_date: string | null;
  errors: string[]; valid: boolean; new_department?: boolean; result?: string;
};
type Job = { id: string; filename: string; status: string; total_rows: number; success_count: number; failure_count: number; created_at: string; rows?: Row[] };

export default function ImportPage() {
  const history = useApi(() => api.get<Job[]>("/company/imports"));
  const [job, setJob] = useState<Job | null>(null);
  const [busy, setBusy] = useState(false);
  const [onlyErrors, setOnlyErrors] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);

  async function upload(file: File) {
    const fd = new FormData();
    fd.append("file", file);
    setBusy(true);
    await act(async () => setJob(await api.upload<Job>("/company/imports", fd)));
    setBusy(false);
    if (fileRef.current) fileRef.current.value = "";
    void history.reload();
  }

  const rows = (job?.rows ?? []).filter((r) => !onlyErrors || !r.valid);

  return (
    <div className="space-y-6">
      <PageHeader title="Bulk import" description="Upload a CSV or Excel (.xlsx) file of employees. Nothing is sent until you review the preview and confirm."
                  actions={<Button variant="outline" onClick={() => act(() => download("/company/imports-template.csv", "employees-template.csv"))}>Download template</Button>} />
      <Section title="1. Upload file" description="Columns: Employee ID, Name, Email, Phone, Department, Designation, Profile Type (visiting/resume/none), Joining Date. Name and Email are required. Max 2,000 rows, 5 MB.">
        <label htmlFor="import-file" className="text-sm font-medium">Employee file</label>
        <input id="import-file" ref={fileRef} type="file" accept=".csv,.xlsx" disabled={busy}
               className="mt-1.5 block w-full text-sm file:mr-3 file:rounded-lg file:border-0 file:bg-primary file:px-3 file:py-1.5 file:text-primary-foreground"
               onChange={(e) => e.target.files?.[0] && upload(e.target.files[0])} />
        {busy && <Loading label="Validating file…" />}
      </Section>

      {job && (
        <Section title={`2. Review: ${job.filename}`}
                 description={`${job.total_rows} rows · ${job.success_count} ready · ${job.failure_count} with problems${job.status === "completed" ? " · import completed" : ""}`}
                 actions={
                   <>
                     <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={onlyErrors} onChange={(e) => setOnlyErrors(e.target.checked)} /> Show only rows with problems</label>
                     {job.status === "previewed" && (
                       <Button disabled={busy || job.success_count === 0} onClick={async () => {
                         setBusy(true);
                         await act(async () => setJob(await api.post<Job>(`/company/imports/${job.id}/commit`)), "Invitations sent for valid rows");
                         setBusy(false);
                         void history.reload();
                       }}>Send {job.success_count} invitation{job.success_count === 1 ? "" : "s"}</Button>
                     )}
                   </>
                 }>
          {job.failure_count > 0 && job.status === "previewed" && (
            <p className="mb-3 text-sm text-amber-800">Rows with problems are skipped. Fix them in your file and upload it again, or continue with the valid rows.</p>
          )}
          <Table>
            <TableCaption className="sr-only">Import preview with row-level validation results</TableCaption>
            <TableHeader><TableRow><TableHead>Row</TableHead><TableHead>Name</TableHead><TableHead>Email</TableHead><TableHead>Employee ID</TableHead><TableHead>Department</TableHead><TableHead>Designation</TableHead><TableHead>Profile</TableHead><TableHead>Result</TableHead></TableRow></TableHeader>
            <TableBody>
              {rows.map((r) => (
                <TableRow key={r.row} className={r.valid ? "" : "bg-red-50/60"}>
                  <TableCell>{r.row}</TableCell>
                  <TableCell>{r.name ?? "—"}</TableCell>
                  <TableCell>{r.email ?? "—"}</TableCell>
                  <TableCell>{r.employee_id ?? "—"}</TableCell>
                  <TableCell>{r.department ?? "—"}{r.new_department && <span className="ml-1 rounded bg-sky-100 px-1 text-xs text-sky-800">new</span>}</TableCell>
                  <TableCell>{r.designation ?? "—"}</TableCell>
                  <TableCell className="capitalize">{r.profile_type ?? "none"}</TableCell>
                  <TableCell>
                    {r.valid ? <span className="text-sm text-green-800">{r.result === "invited" ? "Invited" : "Ready"}</span> : (
                      <ul className="list-disc pl-4 text-sm text-red-800">{r.errors.map((e) => <li key={e}>{e}</li>)}</ul>
                    )}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </Section>
      )}

      <Section title="Import history">
        {history.loading ? <Loading /> : history.error ? <ErrorState error={history.error} retry={history.reload} /> :
          !history.data?.length ? <EmptyState title="No imports yet" /> : (
            <Table>
              <TableCaption className="sr-only">Past imports</TableCaption>
              <TableHeader><TableRow><TableHead>File</TableHead><TableHead>Date</TableHead><TableHead>Status</TableHead><TableHead className="text-right">Rows</TableHead><TableHead className="text-right">OK</TableHead><TableHead className="text-right">Failed</TableHead><TableHead><span className="sr-only">Open</span></TableHead></TableRow></TableHeader>
              <TableBody>
                {history.data.map((j) => (
                  <TableRow key={j.id}>
                    <TableCell>{j.filename}</TableCell><TableCell>{date(j.created_at, true)}</TableCell>
                    <TableCell><StatusBadge status={j.status} /></TableCell>
                    <TableCell className="text-right">{j.total_rows}</TableCell><TableCell className="text-right">{j.success_count}</TableCell><TableCell className="text-right">{j.failure_count}</TableCell>
                    <TableCell className="text-right"><Button size="sm" variant="outline" onClick={() => act(async () => setJob(await api.get<Job>(`/company/imports/${j.id}`)))}>Open</Button></TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
      </Section>
    </div>
  );
}
