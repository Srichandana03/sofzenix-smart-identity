import type { Metadata } from "next";
import { Suspense } from "react";

import { Loading } from "@/components/app/common";

import { QrResolver } from "./resolver";

export const metadata: Metadata = { title: "Opening profile", robots: { index: false } };

async function Inner({ params }: { params: Promise<{ token: string }> }) {
  const { token } = await params;
  return <QrResolver token={token} />;
}

export default function Page({ params }: { params: Promise<{ token: string }> }) {
  return (
    <Suspense fallback={<Loading label="Opening profile…" />}>
      <Inner params={params} />
    </Suspense>
  );
}
