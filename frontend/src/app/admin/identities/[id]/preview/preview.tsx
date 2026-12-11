"use client";

import { ErrorState, Loading, useApi } from "@/components/app/common";
import { LinkButton } from "@/components/console/ui";
import { api } from "@/lib/api";
import type { PublicProfile } from "@/lib/types";
import { PublicProfileCard } from "@/app/p/[slug]/profile-view";

/** The saved (possibly unpublished) details rendered by the same component visitors see. */
export function IdentityPreview({ id }: { id: string }) {
  const res = useApi(() => api.get<PublicProfile>(`/admin/identities/${id}/preview`), [id]);
  if (res.loading) return <Loading />;
  if (res.error) return <ErrorState error={res.error} retry={res.reload} />;
  return (
    <div className="space-y-4">
      <div role="note" className="flex flex-wrap items-center gap-3 rounded-lg border border-amber-300 bg-amber-50 px-3 py-2 text-sm text-amber-900">
        <span className="flex-1"><strong>Preview.</strong> This is how the saved details will look once published. Contact buttons work; saving the contact needs the published profile.</span>
        <LinkButton href={`/admin/identities/${id}`} size="sm" variant="outline">Back to editing</LinkButton>
      </div>
      <div className="-mx-4 sm:-mx-6 lg:-mx-8">
        <PublicProfileCard profile={res.data!} share={null} />
      </div>
    </div>
  );
}
