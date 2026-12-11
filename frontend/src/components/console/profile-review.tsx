"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";

import { ErrorState, Loading, PageHeader, StatusBadge, useApi } from "@/components/app/common";
import { ContentDiff, DecisionPanel } from "@/components/console/review";
import { act, KeyValue, Section } from "@/components/console/ui";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { date, humanize } from "@/lib/format";
import type { ProfileContent, ProfileDetail } from "@/lib/types";

type AdminProfile = ProfileDetail & { submitted_content: ProfileContent | null; published_content: ProfileContent | null };

export function ProfileReview({ id }: { id: string }) {
  const router = useRouter();
  const p = useApi(() => api.get<AdminProfile>(`/admin/profiles/${id}`), [id]);
  if (p.loading) return <Loading />;
  if (p.error) return <ErrorState error={p.error} retry={p.reload} />;
  const d = p.data!;
  const awaiting = d.status === "submitted" || d.status === "in_review";

  return (
    <div className="space-y-6">
      <PageHeader title={`Review: ${d.display_name}`}
                  description={<span className="inline-flex flex-wrap items-center gap-2"><StatusBadge status={d.status} /> {humanize(d.type)} profile · visibility {d.visibility}{d.company_issued && " · company-issued"}</span>}
                  actions={<>
                    {d.status === "submitted" && (
                      <Button variant="outline" onClick={async () => { if (await act(() => api.post(`/admin/profiles/${id}/start-review`), "Marked as in review")) void p.reload(); }}>
                        Start review
                      </Button>
                    )}
                    {d.published && <Link href={`/p/${d.slug}`} target="_blank" className="self-center text-sm underline underline-offset-4">Live public page</Link>}
                  </>} />
      <Section title="Summary">
        <KeyValue items={[
          ["Slug", d.slug], ["Published", d.published ? date(d.published_at, true) : "Never"],
          ["Field privacy", Object.entries(d.privacy).map(([k, v]) => `${k}: ${v}`).join(", ") || "All public"],
          ["Photo", d.photo_url ? <a href={d.photo_url} target="_blank" rel="noreferrer" className="underline">View uploaded photo</a> : "None"],
        ]} />
      </Section>
      <ContentDiff published={d.published_content} submitted={d.submitted_content} />
      {d.reviews.length > 0 && (
        <Section title="Previous decisions">
          <ul className="space-y-2 text-sm">
            {d.reviews.map((r, i) => (
              <li key={i} className="flex flex-wrap gap-2"><StatusBadge status={r.decision} /> <span className="text-muted-foreground">{date(r.created_at, true)}</span> {r.remarks}</li>
            ))}
          </ul>
        </Section>
      )}
      <DecisionPanel
        decisions={awaiting ? ["approved", "changes_requested", "rejected", "suspended"] : ["suspended"]}
        note={awaiting ? "Approving publishes the submitted version. Requesting changes or rejecting keeps the currently published version live."
                       : "This profile is not awaiting review. You can still suspend it for policy violations; suspended profiles disappear from public view immediately."}
        onDecide={async (decision, remarks) => {
          await api.post(`/admin/profiles/${id}/review`, { decision, remarks: remarks || null });
          router.push("/admin/reviews");
        }}
      />
    </div>
  );
}
