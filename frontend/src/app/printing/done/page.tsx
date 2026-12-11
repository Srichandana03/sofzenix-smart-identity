"use client";

import { JobList } from "@/components/console/print-jobs";

export default function PrintingDonePage() {
  return <JobList state="done" title="Completed jobs" description="Jobs that passed or failed quality check." />;
}
