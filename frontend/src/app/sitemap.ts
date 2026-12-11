import type { MetadataRoute } from "next";

import { PUBLIC_PAGES, SITE_URL } from "@/lib/site";

/** Marketing pages only. Public profiles are reachable by link/QR; owners decide who gets them, so none are listed. */
export default function sitemap(): MetadataRoute.Sitemap {
  return PUBLIC_PAGES.map((path) => ({
    url: `${SITE_URL}${path === "/" ? "" : path}`,
    changeFrequency: path === "/" ? "weekly" : "monthly",
    priority: path === "/" ? 1 : 0.6,
  }));
}
