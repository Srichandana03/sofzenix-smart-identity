import type { Metadata } from "next";
import { Suspense } from "react";

import { Loading } from "@/components/app/common";

import { PublicProfileView } from "./profile-view";

type Params = { params: Promise<{ slug: string }> };
type Meta = { visibility: string; display_name: string; title: string | null; type: "visiting" | "resume" };

/**
 * Server metadata for link previews and search. It uses a dedicated, anonymous, non-logging endpoint
 * (no cookies are sent, so a viewer's grants can never leak into metadata) and only publishes name/title
 * for profiles whose visibility is "public". Fetched with no-store so privacy changes apply immediately.
 */
export async function generateMetadata({ params }: Params): Promise<Metadata> {
  const { slug } = await params;
  const base = process.env.BACKEND_URL ?? "http://localhost:8000";
  try {
    const res = await fetch(`${base}/api/v1/public/profiles/${encodeURIComponent(slug)}/meta`, {
      cache: "no-store",
      headers: { accept: "application/json" },
    });
    if (res.status === 404) return { title: "Profile not available", robots: { index: false, follow: false } };
    if (!res.ok) return { title: "Profile" };
    const m = (await res.json()) as Meta;
    if (m.visibility !== "public") return { title: "Profile", robots: { index: false, follow: false } };
    const kind = m.type === "resume" ? "Digital resume" : "Digital visiting card";
    const title = m.title ? `${m.display_name} · ${m.title}` : m.display_name;
    const description = `${kind} of ${m.display_name}${m.title ? `, ${m.title}` : ""} on Sofzenix.`;
    return {
      title,
      description,
      alternates: { canonical: `/p/${encodeURIComponent(slug)}` },
      openGraph: { title, description, type: "profile", siteName: "Sofzenix", url: `/p/${encodeURIComponent(slug)}` },
      twitter: { card: "summary", title, description },
    };
  } catch {
    return { title: "Profile" };
  }
}

async function Inner({ params }: Params) {
  const { slug } = await params;
  return <PublicProfileView slug={slug} />;
}

export default function Page({ params }: Params) {
  return (
    <Suspense fallback={<Loading label="Loading profile…" />}>
      <Inner params={params} />
    </Suspense>
  );
}
