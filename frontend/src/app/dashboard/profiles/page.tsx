import { Suspense } from "react";

import { Loading } from "@/components/app/common";
import { ProfilesList } from "@/components/dashboard/profiles-list";

export default function Page() {
  return (
    <Suspense fallback={<Loading />}>
      <ProfilesList />
    </Suspense>
  );
}
