import type { NextConfig } from "next";

// All browser calls go to /api/v1/* on the same origin and are proxied to FastAPI, so auth cookies stay
// first-party (SameSite=Lax) and no CORS is needed. BACKEND_URL is read at build/start time.
const backend = process.env.BACKEND_URL ?? "http://localhost:8000";
const isProd = process.env.NODE_ENV === "production";
// HTTPS-only headers (HSTS, upgrade-insecure-requests) follow the configured public origin, not NODE_ENV: a production
// build served over plain http (local or LAN review) would otherwise break every asset load.
const httpsSite = (process.env.SITE_URL ?? process.env.PUBLIC_WEB_URL ?? "").startsWith("https://");

// Content-Security-Policy. Next's App Router injects inline bootstrap scripts, so script-src needs 'unsafe-inline'
// (no nonce pipeline); everything else is locked to this origin plus Razorpay Checkout (script, iframe, API calls).
// img-src allows https: because S3 storage serves uploads from presigned bucket URLs. Dev adds eval/websocket for
// hot reload only.
const csp = [
  "default-src 'self'",
  `script-src 'self' 'unsafe-inline' https://checkout.razorpay.com${isProd ? "" : " 'unsafe-eval'"}`,
  "style-src 'self' 'unsafe-inline'",
  "img-src 'self' data: blob: https:",
  "font-src 'self' data:",
  `connect-src 'self' https://*.razorpay.com${isProd ? "" : " ws: wss:"}`,
  "frame-src https://api.razorpay.com https://checkout.razorpay.com",
  "object-src 'none'",
  "base-uri 'self'",
  "form-action 'self'",
  "frame-ancestors 'none'",
  ...(httpsSite ? ["upgrade-insecure-requests"] : []),
].join("; ");

const nextConfig: NextConfig = {
  cacheComponents: true,
  partialPrefetching: true,
  output: "standalone",
  poweredByHeader: false,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  async rewrites() {
    return [{ source: "/api/v1/:path*", destination: `${backend}/api/v1/:path*` }];
  },
  async headers() {
    return [
      {
        source: "/:path*",
        headers: [
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
          { key: "X-Frame-Options", value: "DENY" },
          { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=(), payment=(self \"https://api.razorpay.com\")" },
          { key: "Content-Security-Policy", value: csp },
          { key: "Cross-Origin-Opener-Policy", value: "same-origin-allow-popups" },
          // Pins HTTPS for a year once the site runs on its https domain (Caddy sends it too).
          ...(httpsSite ? [{ key: "Strict-Transport-Security", value: "max-age=31536000; includeSubDomains" }] : []),
        ],
      },
    ];
  },
};

export default nextConfig;
