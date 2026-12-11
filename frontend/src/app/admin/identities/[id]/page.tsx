import { Suspense } from "react";

import { Loading } from "@/components/app/common";
import { IdentityManager } from "@/components/admin/identity";

type Props = { params: Promise<{ id: string }>; searchParams: Promise<{ created?: string }> };

async function Inner({ params, searchParams }: Props) {
  const [{ id }, sp] = await Promise.all([params, searchParams]);
  return <IdentityManager id={id} created={sp.created === "1"} />;
}

export default function Page(props: Props) {
  return (
    <Suspense fallback={<Loading />}>
      <Inner {...props} />
    </Suspense>
  );
}
