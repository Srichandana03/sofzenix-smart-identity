import { Suspense } from "react";

import { SubmissionList } from "@/components/admin/submissions";
import { Loading } from "@/components/app/common";

type Props = { searchParams: Promise<{ status?: string }> };

async function Inner({ searchParams }: Props) {
  return <SubmissionList initialStatus={(await searchParams).status} />;
}

export default function Page(props: Props) {
  return (
    <Suspense fallback={<Loading />}>
      <Inner {...props} />
    </Suspense>
  );
}
