import { Suspense } from "react";

import { Loading } from "@/components/app/common";

import { IdentityPreview } from "./preview";

type Props = { params: Promise<{ id: string }> };

async function Inner({ params }: Props) {
  const { id } = await params;
  return <IdentityPreview id={id} />;
}

export default function Page(props: Props) {
  return (
    <Suspense fallback={<Loading />}>
      <Inner {...props} />
    </Suspense>
  );
}
