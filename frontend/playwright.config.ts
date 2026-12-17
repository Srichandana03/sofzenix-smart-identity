import { defineConfig, devices } from "@playwright/test";

/**
 * E2E against a running stack: backend on :8000 seeded with `python -m app.seed --demo` (staff MFA stays ON;
 * helpers complete TOTP with the dev-only demo secret and read mailed links from the SQLite dev DB, see
 * E2E_DB_PATH), frontend on :3000 (`npm run build && npm start`, or `npm run dev`). Set E2E_BASE_URL otherwise.
 *
 * Default: the revised client scope (e2e/revised.spec.ts and premium.spec.ts; commercial features off). E2E_COMMERCE=1 runs the retained
 * commercial-scope suites instead, against a stack built and started with COMMERCE_ENABLED / PUBLIC_SIGNUP_ENABLED
 * (and NEXT_PUBLIC_*) set to true.
 */
const COMMERCE = process.env.E2E_COMMERCE === "1";
export default defineConfig({
  testDir: "./e2e",
  testMatch: COMMERCE ? undefined : ["revised.spec.ts", "premium.spec.ts", "photo-crop.spec.ts"],
  testIgnore: COMMERCE ? ["revised.spec.ts", "premium.spec.ts"] : undefined,
  outputDir: "./e2e/test-results",
  fullyParallel: false,
  workers: 1,
  timeout: 90_000, // first hits on `next dev` compile routes on demand; TOTP may wait for the next 30 s window
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [["github"], ["html", { open: "never" }]] : "list",
  use: {
    baseURL: process.env.E2E_BASE_URL ?? "http://localhost:3000",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  projects: [
    { name: "desktop", use: { ...devices["Desktop Chrome"] } },
    { name: "mobile", use: { ...devices["Pixel 7"] }, grep: /@mobile/ },
  ],
});
