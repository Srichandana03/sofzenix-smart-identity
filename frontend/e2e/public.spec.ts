import { expect, test } from "@playwright/test";

import { login, unique, USERS } from "./helpers";

test("landing page renders with products and navigation @mobile", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await expect(page.getByText(/CR80/).first()).toBeVisible();
  await expect(page.getByRole("link", { name: /sign in|log in/i }).first()).toBeVisible();
});

test("published resume profile is public and offers contact save @mobile", async ({ page }) => {
  await page.goto("/p/asha-verma-demo01");
  await expect(page.getByRole("heading", { name: "Asha Verma" })).toBeVisible();
  await expect(page.getByText(/Save contact/i)).toBeVisible();
});

test("unknown profile and unknown QR show friendly errors", async ({ page }) => {
  await page.goto("/p/does-not-exist-xyz");
  await expect(page.getByText(/not available|not found|unavailable/i).first()).toBeVisible();
  await page.goto("/q/not-a-real-token");
  await expect(page.getByText(/not recognised|unknown|not found|invalid/i).first()).toBeVisible();
});

test("QR token resolves to the profile page", async ({ page, request }) => {
  await login(page, USERS.asha);
  const profiles = await (await page.request.get("/api/v1/profiles")).json();
  const p = profiles.find((x: { slug: string }) => x.slug === "asha-verma-demo01");
  const qrs = await (await page.request.get(`/api/v1/profiles/${p.id}/qr-codes`)).json();
  const token = qrs[0]?.token;
  expect(token).toBeTruthy();
  const anon = await request.get(`/api/v1/public/qr/${token}`);
  expect((await anon.json()).result).toBe("ok");
  await page.context().clearCookies();
  await page.goto(`/q/${token}`);
  await expect(page).toHaveURL(/\/p\/asha-verma-demo01/);
});

test("registration creates an account and lands in the dashboard", async ({ page }) => {
  const email = `${unique("e2e")}@example.com`;
  await page.goto("/register");
  await page.getByLabel(/full name|^name/i).fill("E2E Tester");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel(/^password/i).first().fill("E2e!Password123");
  const confirm = page.getByLabel(/confirm/i);
  if (await confirm.count()) await confirm.fill("E2e!Password123");
  for (const box of await page.getByRole("checkbox").all()) await box.check();
  await page.getByRole("button", { name: /create account|register|sign up/i }).click();
  await expect(page).toHaveURL(/\/dashboard/);
  await expect(page.getByText(/verify your email/i)).toBeVisible();
});

test("bad credentials are rejected with a message", async ({ page }) => {
  await page.goto("/login");
  await page.locator("#email").fill(USERS.asha);
  await page.locator("#password").fill("wrong-password-1");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("alert").first()).toBeVisible();
  await expect(page).toHaveURL(/\/login/);
});
