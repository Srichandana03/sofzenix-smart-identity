import type { Metadata } from "next";

import { AddClient } from "@/components/admin/add-client";

export const metadata: Metadata = { title: "Add client" };

export default function Page() {
  return <AddClient />;
}
