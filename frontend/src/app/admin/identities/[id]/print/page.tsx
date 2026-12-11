import type { Metadata } from "next";
import { Suspense } from "react";

import { Loading } from "@/components/app/common";
import { VisitingCardPrint } from "@/components/admin/visiting-card";

export const metadata: Metadata = { title: "Print Visiting Card" };

type Props = { params: Promise<{ id: string }> };

async function Inner({ params }: Props) {
  const { id } = await params;
  return <VisitingCardPrint id={id} />;
}

export default function Page(props: Props) {
  return (
    <Suspense fallback={<Loading />}>
      <Inner {...props} />
    </Suspense>
  );
}
