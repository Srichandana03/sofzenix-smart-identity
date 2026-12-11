import { expect, test } from "@playwright/test";

import { ADMIN, login, session, signIn, USERS } from "./helpers";

test("individual: approved design → order → simulated payment → admin sees paid order", async ({ page }) => {
  const asha = await session(USERS.asha);
  const profiles = await asha.json<{ id: string; slug: string }[]>(asha.get("/profiles"));
  const profile = profiles.find((p) => p.slug === "asha-verma-demo01")!;
  const templates = await asha.json<{ id: string }[]>(asha.get("/templates", { type: "resume" }));
  const design = await asha.json<{ id: string }>(asha.post("/designs", { profile_id: profile.id, template_id: templates[0].id, settings: {} }), 201);
  await asha.json(asha.post(`/designs/${design.id}/submit`));

  // Admin approval through an MFA-verified staff session.
  const admin = await session(ADMIN.email);
  await admin.json(admin.post(`/admin/designs/${design.id}/review`, { decision: "approved" }));

  // UI: design shows approved with the card preview, then order it.
  await login(page, USERS.asha);
  await page.goto(`/dashboard/designs/${design.id}`);
  await expect(page.getByText(/approved/i).first()).toBeVisible();
  await expect(page.locator("svg[viewBox]").first()).toBeVisible();

  await page.goto(`/dashboard/orders/new?design=${design.id}`);
  await page.getByLabel("Quantity").fill("10");
  const recipient = page.getByLabel("Recipient");
  if (await recipient.count()) {
    await recipient.fill("Asha Verma");
    await page.getByLabel("Phone").fill("+919876543210");
    await page.getByLabel("Address line 1").fill("12 MG Road");
    await page.getByLabel("City").fill("Bengaluru");
    await page.getByLabel("State").fill("Karnataka");
    await page.getByLabel("PIN code").fill("560001");
  }
  await expect(page.getByText(/GST/i).first()).toBeVisible();
  await page.getByRole("button", { name: "Place order & pay" }).click();

  // Mock gateway: starting checkout must show the simulated-payment notice before any "payment".
  await page.getByRole("button", { name: /pay now/i }).click();
  await expect(page.getByText(/payments here are simulated/i)).toBeVisible();
  await page.getByRole("button", { name: "Simulate successful payment" }).click();
  await expect(page.getByText(/design approved|paid/i).first()).toBeVisible({ timeout: 15_000 });
  await expect(page.getByText(/simulated/i).first()).toBeVisible();

  const orders = await asha.json<{ items?: { id: string; status: string; order_number: string }[] }>(asha.get("/orders"));
  const latest = (orders.items ?? (orders as unknown as { id: string; status: string; order_number: string }[]))[0];
  expect(latest.status).toBe("design_approved");

  // Admin console lists it.
  await signIn(page, ADMIN.email);
  await page.goto(`/admin/orders/${latest.id}`);
  await expect(page.getByText(latest.order_number).first()).toBeVisible();
  await expect(page.getByText(/simulated/i).first()).toBeVisible();
});

test("role areas are guarded: individual cannot open admin or company consoles", async ({ page }) => {
  await login(page, USERS.asha);
  await page.goto("/admin");
  await expect(page).toHaveURL(/\/dashboard$/);
  await page.goto("/company");
  await expect(page).toHaveURL(/\/dashboard$/);
});

test("company admin sees the company console and employees @mobile", async ({ page }) => {
  await login(page, USERS.hr);
  await expect(page).toHaveURL(/\/company/);
  await page.goto("/company/employees");
  await expect(page.getByText("Neha Singh").first()).toBeVisible();
});
