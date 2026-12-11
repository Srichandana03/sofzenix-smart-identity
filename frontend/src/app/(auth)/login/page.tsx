import type { Metadata } from "next";
import { Suspense } from "react";

import { Loading } from "@/components/app/common";

import { LoginForm } from "./login-form";

export const metadata: Metadata = { title: "Sign in" };

export default function Page() {
  return (
    <Suspense fallback={<Loading />}>
      <LoginForm />
    </Suspense>
  );
}
