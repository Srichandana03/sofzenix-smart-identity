import type { Metadata } from "next";
import { Suspense } from "react";

import { Loading } from "@/components/app/common";

import { ResetForm } from "./reset-form";

export const metadata: Metadata = { title: "Choose a new password" };

export default function Page() {
  return (
    <Suspense fallback={<Loading />}>
      <ResetForm />
    </Suspense>
  );
}
