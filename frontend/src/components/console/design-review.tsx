"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { ErrorState, Loading, PageHeader, StatusBadge, useApi } from "@/components/app/common";
import { CardPair } from "@/components/card/card-preview";
import { DecisionPanel } from "@/components/console/review";
import { KeyValue, Section } from "@/components/console/ui";
import { api } from "@/lib/api";
import { date } from "@/lib/format";
import type { Design } from "@/lib/types";

export function DesignReview({ id }: { id: string }) {
  const router = useRouter();
  const d = useApi(() => api.get<Design>(`/admin/designs/${id}`), [id]);
  const [guides, setGuides] = useState(true);
  if (d.loading) return <Loading />;
  if (d.error) return <ErrorState error={d.error} retry={d.reload} />;
  const des = d.data!;
  const lay = des.layout!;
  const awaiting = des.status === "submitted" || des.status === "in_review";

  return (
    <div className="space-y-6">
      <PageHeader title={`Card design: ${des.name}`} description={<span className="inline-flex items-center gap-2"><StatusBadge status={des.status} /> {des.template.name} · v{des.version}</span>} />
      <Section title="Proof (published profile content)" description="Rendered from the approved profile version — this is exactly what will be frozen for printing on approval."
               actions={<label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={guides} onChange={(e) => setGuides(e.target.checked)} /> Show safe-zone guide</label>}>
        <CardPair layout={lay} showGuides={guides} />
      </Section>
      <Section title="Print checks">
        <KeyValue items={[
          ["Size", `${lay.width_mm} × ${lay.height_mm} mm (CR80, ${lay.orientation})`],
          ["Bleed / safe zone", `${lay.bleed_mm} mm / ${lay.safe_mm} mm`],
          ["Corner radius / thickness", `${lay.corner_radius_mm} mm / ${lay.thickness_mm} mm`],
          ["QR target", lay.qr_url],
          ["Submitted", date(des.submitted_at, true)],
        ]} />
        <div className="mt-4">
          <h3 className="text-sm font-medium">Warnings</h3>
          {lay.warnings.length === 0 ? <p className="mt-1 text-sm text-green-800">No layout, contrast, resolution or safe-zone warnings.</p> : (
            <ul className="mt-1 list-disc space-y-1 pl-5 text-sm text-amber-900">{lay.warnings.map((w) => <li key={w}>{w}</li>)}</ul>
          )}
        </div>
      </Section>
      {awaiting ? (
        <DecisionPanel decisions={["approved", "changes_requested", "rejected"]}
                       note="Approval freezes this layout; paid orders always print the frozen version."
                       onDecide={async (decision, remarks) => {
                         await api.post(`/admin/designs/${id}/review`, { decision, remarks: remarks || null });
                         router.push("/admin/reviews");
                       }} />
      ) : (
        <p className="text-sm text-muted-foreground">This design is not awaiting review{des.review_remarks ? ` · last remarks: ${des.review_remarks}` : ""}.</p>
      )}
    </div>
  );
}
