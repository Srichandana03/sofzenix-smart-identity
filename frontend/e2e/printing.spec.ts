import { expect, test } from "@playwright/test";

import { ADMIN, approvedDesign, paidOrder, session, signIn, unique, USERS } from "./helpers";

/**
 * Fulfilment: admin queues a paid order → operator claims the job → printing → QC fail (automatic reprint) →
 * QC pass → pack → dispatch → the customer confirms delivery. Payment is the simulated mock gateway only.
 */
test.describe.serial("printing and fulfilment", () => {
  let orderId = "";
  let orderNumber = "";
  const tracking = unique("TRK").toUpperCase();

  test.beforeAll(async () => {
    const asha = await session(USERS.asha);
    const profiles = await asha.json<{ id: string; slug: string }[]>(asha.get("/profiles"));
    const profile = profiles.find((p) => p.slug === "asha-verma-demo01")!;
    const d = await approvedDesign(asha, profile.id, "resume");
    const o = await paidOrder(asha, d.id, 10);
    orderId = o.id;
    orderNumber = o.order_number;
  });

  test("admin queues the paid order for printing (unassigned)", async ({ page }) => {
    await signIn(page, ADMIN.email);
    await page.goto(`/admin/orders/${orderId}`);
    await expect(page.getByText(orderNumber).first()).toBeVisible();
    await expect(page.getByText(/simulated/i).first()).toBeVisible();
    await page.getByRole("button", { name: "Queue for printing" }).click();
    const dialog = page.getByRole("dialog");
    await dialog.getByLabel("Assign operator").selectOption("");
    await dialog.getByRole("button", { name: "Queue order" }).click();
    await expect(dialog).toBeHidden();
    const admin = await session(ADMIN.email);
    expect((await admin.json<{ status: string }>(admin.get(`/admin/orders/${orderId}`))).status).toBe("queued");
  });

  test("operator claims, prints, fails QC and the reprint passes", async ({ page }) => {
    await signIn(page, USERS.operator);
    await page.goto("/printing");
    const row = page.getByRole("row").filter({ hasText: orderNumber });
    await expect(row).toHaveCount(1);
    await row.getByRole("button", { name: "Claim" }).click();
    await expect(row.getByRole("button", { name: "Claim" })).toHaveCount(0);
    await row.getByRole("link", { name: "Open" }).click();

    await expect(page.getByRole("heading", { name: `Print job · order ${orderNumber}` })).toBeVisible();
    await page.getByRole("button", { name: "Start printing" }).click();
    await page.getByRole("button", { name: "Send to QC" }).click();
    await page.getByRole("button", { name: "QC failed" }).click();
    let dialog = page.getByRole("dialog");
    await dialog.getByLabel("Rejected cards").fill("3");
    await dialog.getByLabel("QC notes").fill("Colour banding on 3 cards");
    await dialog.getByRole("button", { name: "Fail & reprint" }).click();
    await expect(dialog).toBeHidden();

    const admin = await session(ADMIN.email);
    expect((await admin.json<{ status: string }>(admin.get(`/admin/orders/${orderId}`))).status).toBe("reprint");

    // The reprint job (for the 3 rejected cards) stays with the same operator.
    await page.goto("/printing");
    const reprint = page.getByRole("row").filter({ hasText: orderNumber }).filter({ hasText: "reprint" });
    await expect(reprint).toHaveCount(1);
    await reprint.getByRole("link", { name: "Open" }).click();
    await page.getByRole("button", { name: "Start printing" }).click();
    await page.getByRole("button", { name: "Send to QC" }).click();
    await page.getByRole("button", { name: "QC passed" }).click();
    dialog = page.getByRole("dialog");
    await dialog.getByRole("button", { name: "Pass" }).click();
    await expect(dialog).toBeHidden();
    expect((await admin.json<{ status: string }>(admin.get(`/admin/orders/${orderId}`))).status).toBe("qc");
  });

  test("operator packs and dispatches with tracking", async ({ page }) => {
    await signIn(page, USERS.operator);
    await page.goto("/printing/done");
    await page.getByRole("row").filter({ hasText: orderNumber }).filter({ hasText: /passed/i }).getByRole("link", { name: "Open" }).click();
    await page.getByRole("button", { name: "Pack order" }).click();
    await page.getByRole("button", { name: "Dispatch" }).click();
    const dialog = page.getByRole("dialog");
    await dialog.getByLabel("Courier").fill("BlueDart");
    await dialog.getByLabel("Tracking number").fill(tracking);
    await dialog.getByLabel("Tracking URL").fill("https://example.com/track");
    await dialog.getByRole("button", { name: "Mark dispatched" }).click();
    await expect(dialog).toBeHidden();
    const admin = await session(ADMIN.email);
    expect((await admin.json<{ status: string }>(admin.get(`/admin/orders/${orderId}`))).status).toBe("dispatched");
  });

  test("customer sees tracking and confirms delivery", async ({ page }) => {
    await signIn(page, USERS.asha);
    await page.goto(`/dashboard/orders/${orderId}`);
    await expect(page.getByText(tracking).first()).toBeVisible();
    page.once("dialog", (d) => d.accept());
    await page.getByRole("button", { name: "I have received my cards" }).click();
    await expect(page.getByText(/delivery confirmed|delivered/i).first()).toBeVisible();
    await expect(page.getByRole("button", { name: "I have received my cards" })).toHaveCount(0);
    const asha = await session(USERS.asha);
    expect((await asha.json<{ status: string }>(asha.get(`/orders/${orderId}`))).status).toBe("delivered");
  });
});
