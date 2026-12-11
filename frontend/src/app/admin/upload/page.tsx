import type { Metadata } from "next";

import { UploadVisitingCard } from "@/components/admin/upload-card";

export const metadata: Metadata = { title: "Upload visiting card" };

export default function Page() {
  return <UploadVisitingCard />;
}
