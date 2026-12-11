import { Suspense } from "react";

import { Loading } from "@/components/app/common";
import { DesignsList } from "@/components/dashboard/designs-list";

export default function Page() {
  return (
    <Suspense fallback={<Loading />}>
      <DesignsList />
    </Suspense>
  );
}
