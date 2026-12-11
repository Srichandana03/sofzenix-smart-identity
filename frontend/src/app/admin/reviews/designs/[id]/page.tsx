import { Suspense } from "react";

import { Loading } from "@/components/app/common";
import { DesignReview } from "@/components/console/design-review";

type Params = { params: Promise<{ id: string }> };

async function Inner({ params }: Params) {
  const { id } = await params;
  return <DesignReview id={id} />;
}

export default function Page({ params }: Params) {
  return (
    <Suspense fallback={<Loading />}>
      <Inner params={params} />
    </Suspense>
  );
}
