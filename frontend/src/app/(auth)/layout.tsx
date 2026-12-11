import type { Metadata } from "next";

import { NO_INDEX } from "@/lib/site";

/** Sign-in, registration and recovery pages are never indexed. */
export const metadata: Metadata = { robots: NO_INDEX };

export default function AuthLayout({ children }: { children: React.ReactNode }) {
  return children;
}
