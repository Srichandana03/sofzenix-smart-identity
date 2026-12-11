import type { Metadata } from "next";
import { Suspense } from "react";

import { Loading } from "@/components/app/common";
import { AccountSettings } from "@/components/dashboard/account-settings";

export const metadata: Metadata = { title: "Settings" };

export default function Page() {
  return (
    <Suspense fallback={<Loading />}>
      <AccountSettings />
    </Suspense>
  );
}
