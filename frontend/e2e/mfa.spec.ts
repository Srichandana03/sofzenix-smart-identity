import { expect, request as pwRequest, test } from "@playwright/test";

import { ADMIN, BASE, freshTotp, loginStaff, totpAt, USERS } from "./helpers";

/** A 6-digit code that is not valid for any step the server would accept right now. */
function wrongCode() {
  const step = Math.floor(Date.now() / 30_000);
  const valid = new Set([-1, 0, 1, 2].map((d) => totpAt(step + d)));
  for (const c of ["000000", "111111", "222222", "333333", "444444"]) if (!valid.has(c)) return c;
  return "999999";
}

/**
 * Staff MFA stays ENABLED for these tests: we prove the second factor is enforced, then complete it with the
 * development-only demo TOTP secret.
 */
test.describe("staff MFA", () => {
  test("password alone opens no staff session and admin APIs stay closed", async () => {
    const ctx = await pwRequest.newContext({ baseURL: BASE });
    const r = await ctx.post("/api/v1/auth/login", { data: { email: ADMIN.email, password: ADMIN.password } });
    expect(r.status()).toBe(200);
    const body = await r.json();
    expect(body.mfa_required).toBe(true);
    expect(body.mfa_token).toBeTruthy();
    expect(body.id, "no user payload before the second factor").toBeUndefined();
    const names = (await ctx.storageState()).cookies.map((c) => c.name);
    expect(names).not.toContain("sfx_access");
    expect(names).not.toContain("sfx_refresh");
    expect((await ctx.get("/api/v1/admin/dashboard")).status()).toBe(401);
    expect((await ctx.get("/api/v1/printing/jobs")).status()).toBe(401);

    // A wrong code is refused and still yields no session.
    const wrong = await ctx.post("/api/v1/auth/mfa/verify", { data: { mfa_token: body.mfa_token, code: wrongCode() } });
    expect(wrong.status()).toBe(401);
    expect((await ctx.get("/api/v1/admin/dashboard")).status()).toBe(401);
    await ctx.dispose();
  });

  test("a TOTP code cannot be replayed", async () => {
    const ctx = await pwRequest.newContext({ baseURL: BASE });
    const login = async () => (await (await ctx.post("/api/v1/auth/login", { data: { email: USERS.operator, password: "Demo!2345678" } })).json()).mfa_token as string;
    const code = await freshTotp(USERS.operator);
    expect((await ctx.post("/api/v1/auth/mfa/verify", { data: { mfa_token: await login(), code } })).status()).toBe(200);
    expect((await ctx.get("/api/v1/printing/jobs")).status()).toBe(200);
    const fresh = await pwRequest.newContext({ baseURL: BASE });
    const t2 = (await (await fresh.post("/api/v1/auth/login", { data: { email: USERS.operator, password: "Demo!2345678" } })).json()).mfa_token;
    const replay = await fresh.post("/api/v1/auth/mfa/verify", { data: { mfa_token: t2, code } });
    expect(replay.status(), "the same code must not open a second session").toBe(401);
    await ctx.dispose();
    await fresh.dispose();
  });

  test("admin signs in through the two-factor screen", async ({ page }) => {
    await page.goto("/login");
    await page.locator("#email").fill(ADMIN.email);
    await page.locator("#password").fill(ADMIN.password);
    await page.getByRole("button", { name: "Sign in" }).click();
    await expect(page.getByRole("heading", { name: "Two-factor authentication" })).toBeVisible();
    await page.locator("#code").fill(wrongCode());
    await page.getByRole("button", { name: "Verify and sign in" }).click();
    await expect(page.getByText(/invalid or expired code/i)).toBeVisible();
    await page.locator("#code").fill(await freshTotp(ADMIN.email));
    await page.getByRole("button", { name: "Verify and sign in" }).click();
    await expect(page).toHaveURL(/\/admin$/);
  });

  test("operator UI sign-in lands on the printing console", async ({ page }) => {
    await loginStaff(page, USERS.operator, "Demo!2345678");
    await expect(page).toHaveURL(/\/printing$/);
    await page.goto("/admin/users");
    await expect(page).not.toHaveURL(/\/admin\/users/);
  });
});
