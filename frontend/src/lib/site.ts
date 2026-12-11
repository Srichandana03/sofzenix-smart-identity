/**
 * Public origin of the web app (the permanent https domain in production). Read on the server; set SITE_URL (or
 * PUBLIC_WEB_URL, the backend's name for the same origin) when building and running the frontend.
 */
export const SITE_URL = (process.env.SITE_URL ?? process.env.PUBLIC_WEB_URL ?? "http://localhost:3000").replace(/\/+$/, "");

/** Public marketing pages, listed in the sitemap. Dashboards, consoles, auth and QR redirects are never indexed. */
import { COMMERCE_ENABLED } from "@/lib/features";

// Indexable public pages. In the revised (staff-managed) scope the marketing pages are switched off.
export const PUBLIC_PAGES = COMMERCE_ENABLED
  ? ["/", "/visiting-cards", "/resumes", "/templates", "/pricing", "/about", "/contact", "/privacy", "/terms"]
  : ["/", "/privacy", "/terms"];

export const NO_INDEX = { index: false, follow: false } as const;
