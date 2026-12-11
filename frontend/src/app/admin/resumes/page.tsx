import type { Metadata } from "next";

import { IdentityList } from "@/components/admin/identity";

export const metadata: Metadata = { title: "Employee digital resumes" };

export default function Page() {
  return <IdentityList type="resume" />;
}
