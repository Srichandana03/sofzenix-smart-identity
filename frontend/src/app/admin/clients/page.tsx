import type { Metadata } from "next";

import { IdentityList } from "@/components/admin/identity";

export const metadata: Metadata = { title: "Manage clients" };

export default function Page() {
  return <IdentityList type="visiting" />;
}
