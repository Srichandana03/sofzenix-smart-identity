import type { Metadata } from "next";

import { IdentityList } from "@/components/admin/identity";

export const metadata: Metadata = { title: "Digital visiting cards" };

export default function Page() {
  return <IdentityList type="visiting" />;
}
