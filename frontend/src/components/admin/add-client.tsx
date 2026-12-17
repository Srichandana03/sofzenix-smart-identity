"use client";

/**
 * Add Client: the manual client form, opened directly (the visiting card upload + OCR step was retired at the
 * client's request, 2026-12-17). Nothing is saved until "Save client"; the saved client opens on its own page.
 */
import { useState } from "react";

import { PageHeader } from "@/components/app/common";
import { IdentityEditor } from "@/components/admin/identity";

export function AddClient() {
  // Next.js keeps this page's state alive between visits: after a save the next visit starts with an empty form.
  const [round, setRound] = useState(0);
  return (
    <div className="space-y-5">
      <PageHeader title="Add Client"
                  description="Enter the client's details. Save to create the client with their own link and QR code; publish when ready." />
      <IdentityEditor key={round} type="visiting" onSaved={() => setRound((r) => r + 1)} />
    </div>
  );
}
