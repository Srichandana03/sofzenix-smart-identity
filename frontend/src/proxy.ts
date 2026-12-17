import { NextResponse, type NextRequest } from "next/server";

/**
 * Pages of the switched-off commercial scope answer 404 (see src/lib/features.ts). The flags are inlined at build time.
 * Signup pages follow NEXT_PUBLIC_PUBLIC_SIGNUP_ENABLED, everything else NEXT_PUBLIC_COMMERCE_ENABLED (which also
 * covers the customer dashboard, staff accounts and resume pages that the single-administrator scope does not use).
 */
const SIGNUP = ["/register", "/invite"];
/** Earlier admin addresses and their single-administrator equivalents. */
const MOVED: Record<string, string> = {
  "/admin/cards": "/admin/clients", "/admin/cards/new": "/admin/clients/new", "/admin/upload": "/admin/clients/new",
  "/admin/account": "/admin/settings", "/admin/company": "/admin/settings",
};

export function proxy(request: NextRequest) {
  const path = request.nextUrl.pathname;
  if (path in MOVED) {
    if (process.env.NEXT_PUBLIC_COMMERCE_ENABLED === "true") return NextResponse.next();
    const url = request.nextUrl.clone();
    url.pathname = MOVED[path];
    return NextResponse.redirect(url);
  }
  const signup = SIGNUP.some((p) => path === p || path.startsWith(`${p}/`));
  const enabled = signup
    ? process.env.NEXT_PUBLIC_PUBLIC_SIGNUP_ENABLED === "true"
    : process.env.NEXT_PUBLIC_COMMERCE_ENABLED === "true";
  if (enabled) return NextResponse.next();
  return NextResponse.rewrite(new URL("/feature-not-available", request.url), { status: 404 });
}

export const config = {
  matcher: [
    "/register/:path*", "/invite/:path*", "/pricing/:path*", "/templates/:path*", "/visiting-cards/:path*",
    "/resumes/:path*", "/about/:path*", "/contact/:path*", "/company/:path*", "/printing/:path*",
    "/dashboard/orders/:path*", "/dashboard/designs/:path*", "/dashboard/profiles/:path*", "/dashboard/access/:path*",
    "/admin/orders/:path*", "/admin/payments/:path*", "/admin/refunds/:path*", "/admin/shipments/:path*",
    "/admin/products/:path*", "/admin/companies/:path*", "/admin/reports/:path*", "/admin/reviews/:path*",
    // Final client scope: single administrator, visiting cards only (no customer area, staff accounts or resumes)
    "/admin/cards", "/admin/cards/new", "/admin/account", "/admin/company",
    "/dashboard", "/dashboard/:path*", "/admin/users/:path*", "/admin/resumes/:path*", "/admin/templates/:path*",
  ],
};
