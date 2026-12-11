import { Suspense } from "react";

import { Loading } from "@/components/app/common";
import { NewOrder } from "@/components/dashboard/new-order";

export default function Page() {
  return (
    <Suspense fallback={<Loading />}>
      <NewOrder />
    </Suspense>
  );
}
