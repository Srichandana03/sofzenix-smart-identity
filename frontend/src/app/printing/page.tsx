"use client";

import { JobList } from "@/components/console/print-jobs";

export default function PrintingQueuePage() {
  return <JobList state="open" title="Print queue" description="Jobs assigned to you plus unassigned queued jobs you can claim. Tick jobs to download one batch print file. Production files come from the design snapshot frozen at approval." />;
}
