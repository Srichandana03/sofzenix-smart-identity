import type { Metadata } from "next";

import { AppShell } from "@/components/app/app-shell";
import { NO_INDEX } from "@/lib/site";

export const metadata: Metadata = { title: { default: "Printing console", template: "%s · Sofzenix" }, robots: NO_INDEX };

export default function Layout({ children }: { children: React.ReactNode }) {
  return <AppShell area="printing">{children}</AppShell>;
}
