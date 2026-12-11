import type { Metadata } from "next";
import { Suspense } from "react";

import { Loading } from "@/components/app/common";

import { VerifyEmail } from "./verify";

export const metadata: Metadata = { title: "Verify email" };

export default function Page() {
  return (
    <Suspense fallback={<Loading />}>
      <VerifyEmail />
    </Suspense>
  );
}
