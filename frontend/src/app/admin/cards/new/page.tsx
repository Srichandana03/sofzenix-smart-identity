import type { Metadata } from "next";

import { PageHeader } from "@/components/app/common";
import { IdentityEditor } from "@/components/admin/identity";

export const metadata: Metadata = { title: "Add digital visiting card" };

export default function Page() {
  return (
    <div className="space-y-5">
      <PageHeader title="Add digital visiting card"
                  description="Enter the person's details and upload PNG images. Only fields you fill in appear on the public profile." />
      <IdentityEditor type="visiting" />
    </div>
  );
}
