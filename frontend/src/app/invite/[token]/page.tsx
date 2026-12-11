import type { Metadata } from "next";
import { Suspense } from "react";

import { Loading } from "@/components/app/common";

import { InviteView } from "./invite-view";

export const metadata: Metadata = { title: "Company invitation", robots: { index: false } };

async function Inner({ params }: { params: Promise<{ token: string }> }) {
  const { token } = await params;
  return <InviteView token={token} />;
}

export default function Page({ params }: { params: Promise<{ token: string }> }) {
  return (
    <Suspense fallback={<Loading />}>
      <Inner params={params} />
    </Suspense>
  );
}
