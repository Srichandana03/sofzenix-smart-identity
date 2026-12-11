import { Suspense } from "react";

import { Loading } from "@/components/app/common";
import { ProfileEditor } from "@/components/dashboard/profile-editor";

async function Inner({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <ProfileEditor profileId={id} />;
}

export default function Page({ params }: { params: Promise<{ id: string }> }) {
  return (
    <Suspense fallback={<Loading />}>
      <Inner params={params} />
    </Suspense>
  );
}
