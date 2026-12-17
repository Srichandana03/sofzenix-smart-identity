import { Suspense } from "react";

import { SubmissionReview } from "@/components/admin/submissions";
import { Loading } from "@/components/app/common";

type Props = { params: Promise<{ id: string }> };

async function Inner({ params }: Props) {
  return <SubmissionReview id={(await params).id} />;
}

export default function Page(props: Props) {
  return (
    <Suspense fallback={<Loading />}>
      <Inner {...props} />
    </Suspense>
  );
}
