import { Suspense } from "react";

import { Loading } from "@/components/app/common";
import { DesignEditor } from "@/components/dashboard/design-editor";

async function Inner({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <DesignEditor designId={id} />;
}

export default function Page({ params }: { params: Promise<{ id: string }> }) {
  return (
    <Suspense fallback={<Loading />}>
      <Inner params={params} />
    </Suspense>
  );
}
