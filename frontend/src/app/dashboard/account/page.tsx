import { Suspense } from "react";

import { Loading } from "@/components/app/common";
import { AccountSettings } from "@/components/dashboard/account-settings";

export default function Page() {
  return (
    <Suspense fallback={<Loading />}>
      <AccountSettings />
    </Suspense>
  );
}
