import { createHmac } from "node:crypto";
import path from "node:path";

import { expect, request as pwRequest, type APIRequestContext, type APIResponse, type Page } from "@playwright/test";

/**
 * Shared e2e helpers. The suite runs against a backend seeded with `python -m app.seed --demo` and
 * staff MFA ENABLED (the default). Staff sign-ins complete the real TOTP step using the development-only
 * demo secret that the demo seed assigns to admin/operator accounts.
 */
export const BASE = process.env.E2E_BASE_URL ?? "http://localhost:3000";
export const DEMO_PASSWORD = "Demo!2345678";
// The administrator the tests sign in as; create it first (docs/TESTING.md) and pass its password in E2E_ADMIN_PASSWORD.
if (!process.env.E2E_ADMIN_PASSWORD) throw new Error("Set E2E_ADMIN_PASSWORD to the password of admin@sofzenix.local (docs/TESTING.md)");
export const ADMIN = { email: "admin@sofzenix.local", password: process.env.E2E_ADMIN_PASSWORD };
export const USERS = {
  asha: "asha@example.com",
  vikram: "vikram@example.com",
  karan: "karan@example.com",
  meera: "meera@example.com",
  hr: "hr@acme.example",
  neha: "neha@acme.example",
  globex: "owner@globex.example",
  operator: "operator@sofzenix.local",
};
/** The retained commercial suites run with E2E_COMMERCE=1 (two-factor staff sign-in); the default is the final scope. */
export const COMMERCE_E2E = process.env.E2E_COMMERCE === "1";

/** Development-only TOTP secret set on staff accounts by the demo seed (never used in production). */
export const DEMO_TOTP_SECRET = process.env.E2E_TOTP_SECRET ?? "JBSWY3DPEHPK3PXPSOFZENIXDEMO2345";
const STAFF = new Set([ADMIN.email, USERS.operator]);

export function unique(prefix: string) {
  return `${prefix}${Date.now().toString(36)}${Math.floor(Math.random() * 1e4)}`;
}

// ------------------------------------------------------------------ dev database (read-only)
type Row = Record<string, unknown>;
type Db = { prepare(sql: string): { get(...a: unknown[]): Row | undefined; all(...a: unknown[]): Row[] } };
const DB_PATH = process.env.E2E_DB_PATH ?? path.resolve(process.cwd(), "../backend/e2e.db");

/**
 * Read-only access to the backend's SQLite dev database (node:sqlite), used only for what a real user would read
 * from their mailbox (verification and invitation links in `email_outbox`) and the TOTP replay counter.
 * Returns null when the database is not reachable (e.g. PostgreSQL); callers skip in that case.
 */
export function devDb(): Db | null {
  try {
    const getBuiltin = (process as unknown as { getBuiltinModule?: (n: string) => unknown }).getBuiltinModule;
    const mod = getBuiltin?.("node:sqlite") as { DatabaseSync: new (p: string, o: object) => Db } | undefined;
    return mod ? new mod.DatabaseSync(DB_PATH, { readOnly: true }) : null;
  } catch {
    return null;
  }
}

/**
 * Local test inbox (Mailpit, deploy/integration). When set, mailed links are read from messages actually delivered
 * over SMTP instead of the SQLite outbox, so the suite also runs against the PostgreSQL container stack.
 */
export const MAILPIT = process.env.E2E_MAILPIT_URL ?? "";

/** True when mailed links can be read (Mailpit inbox or the SQLite dev database). */
export const canReadMail = () => Boolean(MAILPIT) || devDb() !== null;

async function mailpitBodies(email: string): Promise<string[]> {
  const ctx = await pwRequest.newContext({ baseURL: MAILPIT });
  try {
    const list = await (await ctx.get("/api/v1/search", { params: { query: `to:"${email}"`, limit: "20" } })).json();
    const out: string[] = [];
    for (const m of (list.messages ?? []) as { ID: string }[]) {
      const msg = await (await ctx.get(`/api/v1/message/${m.ID}`)).json();
      out.push(String(msg.Text ?? ""));
    }
    return out; // newest first
  } finally {
    await ctx.dispose();
  }
}

/** Latest link of the given kind (`/invite/`, `/verify-email?token=`) e-mailed to `email`. */
export async function mailedToken(email: string, marker: RegExp): Promise<string> {
  const db = MAILPIT ? null : devDb();
  if (!MAILPIT && !db) throw new Error(`Dev database not readable at ${DB_PATH} and E2E_MAILPIT_URL not set`);
  for (let i = 0; i < 40; i++) {
    const bodies = MAILPIT ? await mailpitBodies(email)
      : db!.prepare("SELECT body FROM email_outbox WHERE lower(to_email) = lower(?) ORDER BY created_at DESC")
        .all(email).map((r) => String(r.body));
    for (const b of bodies) {
      const m = b.match(marker);
      if (m) return m[1];
    }
    await new Promise((res) => setTimeout(res, 250));
  }
  throw new Error(`No mail matching ${marker} for ${email}`);
}

// ------------------------------------------------------------------ TOTP (RFC 6238, SHA1, 6 digits, 30 s)
function base32(s: string): Buffer {
  const alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";
  let bits = "";
  for (const c of s.replace(/=+$/, "").toUpperCase()) bits += alphabet.indexOf(c).toString(2).padStart(5, "0");
  const out: number[] = [];
  for (let i = 0; i + 8 <= bits.length; i += 8) out.push(parseInt(bits.slice(i, i + 8), 2));
  return Buffer.from(out);
}

export function totpAt(step: number, secret = DEMO_TOTP_SECRET): string {
  const msg = Buffer.alloc(8);
  msg.writeBigUInt64BE(BigInt(step));
  const h = createHmac("sha1", base32(secret)).update(msg).digest();
  const o = h[h.length - 1] & 0x0f;
  const n = ((h[o] & 0x7f) << 24) | (h[o + 1] << 16) | (h[o + 2] << 8) | h[o + 3];
  return String(n % 1_000_000).padStart(6, "0");
}

const lastStep = new Map<string, number>();
const nowStep = () => Math.floor(Date.now() / 1000 / 30);

/**
 * A code the server will accept for `email`. The backend accepts steps within ±1 of now but never a step at or
 * below the last one used (replay protection), so we read that counter and, when needed, wait for the next window.
 */
export async function freshTotp(email: string): Promise<string> {
  const row = devDb()?.prepare("SELECT mfa_last_step FROM users WHERE lower(email) = lower(?)").get(email);
  const used = Math.max(Number(row?.mfa_last_step ?? -1), lastStep.get(email) ?? -1);
  const step = Math.max(nowStep(), used + 1);
  if (step > nowStep() + 1) {
    const waitMs = (step - 1) * 30_000 - Date.now() + 500;
    await new Promise((res) => setTimeout(res, Math.max(waitMs, 0)));
  }
  lastStep.set(email, step);
  return totpAt(step);
}

// ------------------------------------------------------------------ API sessions
export type Session = {
  email: string;
  ctx: APIRequestContext;
  cookies: Awaited<ReturnType<APIRequestContext["storageState"]>>["cookies"];
  get(url: string, params?: Record<string, string>): Promise<APIResponse>;
  post(url: string, data?: unknown): Promise<APIResponse>;
  patch(url: string, data?: unknown): Promise<APIResponse>;
  put(url: string, data?: unknown): Promise<APIResponse>;
  del(url: string): Promise<APIResponse>;
  json<T = Record<string, unknown>>(res: Promise<APIResponse> | APIResponse, status?: number): Promise<T>;
};

const cache = new Map<string, { s: Session; at: number }>();
const TTL_MS = 10 * 60_000; // access tokens live 15 min; reuse well inside that so nobody needs to refresh

/**
 * Cookie session for `email` (cached per worker), completing the MFA step for staff. Requests carry the CSRF
 * double-submit header, like the web app. Reusing sessions keeps us under the per-minute login rate limit and
 * avoids burning a TOTP window per test.
 */
export async function session(email: string, password = email === ADMIN.email ? ADMIN.password : DEMO_PASSWORD): Promise<Session> {
  const hit = cache.get(email);
  if (hit && Date.now() - hit.at < TTL_MS) return hit.s;
  const ctx = await pwRequest.newContext({ baseURL: BASE });
  const r = await ctx.post("/api/v1/auth/login", { data: { email, password } });
  expect(r.status(), await r.text()).toBe(200);
  const body = await r.json();
  // Two-factor sign-in exists only in the commercial scope (E2E_COMMERCE=1); the final scope is password-only.
  if (STAFF.has(email)) expect(body.mfa_required, "second factor only in the commercial scope").toBe(COMMERCE_E2E);
  if (body.mfa_required) {
    const v = await ctx.post("/api/v1/auth/mfa/verify", { data: { mfa_token: body.mfa_token, code: await freshTotp(email) } });
    expect(v.status(), await v.text()).toBe(200);
  }
  const cookies = (await ctx.storageState()).cookies;
  const csrf = cookies.find((c) => c.name === "sfx_csrf")?.value ?? "";
  const headers = { "X-CSRF-Token": csrf };
  const s: Session = {
    email, ctx, cookies,
    get: (url, params) => ctx.get(`/api/v1${url}`, { params }),
    post: (url, data) => ctx.post(`/api/v1${url}`, { headers, data: data ?? {} }),
    patch: (url, data) => ctx.patch(`/api/v1${url}`, { headers, data: data ?? {} }),
    put: (url, data) => ctx.put(`/api/v1${url}`, { headers, data: data ?? {} }),
    del: (url) => ctx.delete(`/api/v1${url}`, { headers }),
    async json(res, status) {
      const rr = await res;
      if (status) expect(rr.status(), await rr.text()).toBe(status);
      else expect(rr.ok(), await rr.text()).toBeTruthy();
      return rr.json();
    },
  };
  cache.set(email, { s, at: Date.now() });
  return s;
}

/** Signs the browser page in by reusing the cached API session's cookies (no extra login / TOTP window). */
export async function signIn(page: Page, email: string, password?: string): Promise<Session> {
  const s = await session(email, password);
  await page.context().clearCookies();
  await page.context().addCookies(s.cookies);
  return s;
}

/** Real UI sign-in (password form). Not for staff: use `loginStaff`. */
export async function login(page: Page, email: string, password = DEMO_PASSWORD) {
  await page.goto("/login");
  await page.locator("#email").fill(email);
  await page.locator("#password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).not.toHaveURL(/\/login/);
}

/** Real UI sign-in for staff: email + password, plus the TOTP step only in the commercial scope (E2E_COMMERCE=1). */
export async function loginStaff(page: Page, email: string, password: string) {
  await page.goto("/login");
  await page.locator("#email").fill(email);
  await page.locator("#password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  if (COMMERCE_E2E) {
    await expect(page.getByLabel("Authentication code")).toBeVisible();
    await page.locator("#code").fill(await freshTotp(email));
    await page.getByRole("button", { name: "Verify and sign in" }).click();
  }
  await expect(page).not.toHaveURL(/\/login/);
}

// ------------------------------------------------------------------ domain setup shortcuts
export type Profile = { id: string; slug: string; status: string; display_name: string; [k: string]: unknown };

/** Creates a visiting profile for the signed-in owner with the given core fields (not submitted). */
export async function createVisiting(s: Session, fields: Record<string, unknown>): Promise<Profile> {
  return s.json<Profile>(s.post("/profiles", { type: "visiting", ...fields }), 201);
}

/** Owner submits, admin approves (API). Returns the profile as the owner sees it. */
export async function publish(owner: Session, profileId: string): Promise<Profile> {
  await owner.json(owner.post(`/profiles/${profileId}/submit`));
  const admin = await session(ADMIN.email);
  await admin.json(admin.post(`/admin/profiles/${profileId}/review`, { decision: "approved" }));
  return owner.json<Profile>(owner.get(`/profiles/${profileId}`));
}

/** Creates, submits and approves a card design for a published profile. */
export async function approvedDesign(owner: Session, profileId: string, type: "visiting" | "resume") {
  const templates = await owner.json<{ id: string }[]>(owner.get("/templates", { type }));
  const d = await owner.json<{ id: string }>(owner.post("/designs", { profile_id: profileId, template_id: templates[0].id, settings: {} }), 201);
  await owner.json(owner.post(`/designs/${d.id}/submit`));
  const admin = await session(ADMIN.email);
  await admin.json(admin.post(`/admin/designs/${d.id}/review`, { decision: "approved" }));
  return d;
}

export const ADDRESS = {
  recipient: "E2E Recipient", phone: "+919876543210", line1: "12 MG Road", city: "Bengaluru",
  state: "Karnataka", postal_code: "560001", country: "IN",
};

/** Places an order for an approved design and pays it through the mock gateway (simulated, no real money). */
export async function paidOrder(owner: Session, designId: string, quantity = 10) {
  const products = await owner.json<{ id: string }[]>(owner.get("/products"));
  const o = await owner.json<{ id: string; order_number: string }>(owner.post("/orders", {
    items: [{ design_id: designId, product_id: products[0].id, quantity }], address: ADDRESS,
  }), 201);
  const pay = await owner.json<{ gateway_order_id: string; simulated: boolean }>(owner.post("/payments/create-order", { order_id: o.id }));
  expect(pay.simulated).toBe(true);
  const sim = await owner.json(owner.post(`/payments/${pay.gateway_order_id}/simulate`, { succeed: true }));
  const done = await owner.json<{ status: string }>(owner.post("/payments/verify", sim));
  expect(done.status).toBe("design_approved");
  return o;
}
