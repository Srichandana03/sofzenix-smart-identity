import type { Metadata } from "next";

import { PageHeader } from "@/components/app/common";
import { IdentityEditor } from "@/components/admin/identity";

export const metadata: Metadata = { title: "Add employee digital resume" };

export default function Page() {
  return (
    <div className="space-y-5">
      <PageHeader title="Add employee digital resume"
                  description="Enter the employee's details, resume sections and PNG images. Only fields you fill in appear on the public profile." />
      <IdentityEditor type="resume" />
    </div>
  );
}
