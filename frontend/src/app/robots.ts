import type { MetadataRoute } from "next";

import { SITE_URL } from "@/lib/site";

export default function robots(): MetadataRoute.Robots {
  return {
    rules: [{
      userAgent: "*",
      allow: ["/", "/p/"],
      // Private areas, auth flows, invitations and QR redirects (scan logging must not count crawlers).
      disallow: ["/dashboard", "/admin", "/company", "/printing", "/api/", "/q/", "/invite/", "/login", "/register",
                 "/forgot-password", "/reset-password", "/verify-email"],
    }],
    sitemap: `${SITE_URL}/sitemap.xml`,
    host: SITE_URL,
  };
}
