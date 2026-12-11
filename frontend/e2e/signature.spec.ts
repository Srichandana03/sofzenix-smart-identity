import { expect, test } from "@playwright/test";

import { session, signIn } from "./helpers";

/**
 * Client reference workflow: the Sofzenix Signature black & gold card. Uses the demo seed's Gorantla Mahesh
 * (published visiting card + approved Signature design) and the fictional Rohan Iyer resume.
 */
const MAHESH = "mahesh.demo@sofzenix.local";

async function maheshIds() {
  const s = await session(MAHESH);
  const profiles = await s.json<{ id: string; slug: string }[]>(s.get("/profiles"));
  const prof = profiles.find((p) => p.slug === "gorantla-mahesh")!;
  const qrs = await s.json<{ token: string; url: string; status: string }[]>(s.get(`/profiles/${prof.id}/qr-codes`));
  const designs = await s.json<{ id: string; name: string }[]>(s.get("/designs"));
  return { prof, qr: qrs.find((q) => q.status === "active")!, design: designs.find((d) => d.name === "Signature black & gold")! };
}

test("scanning Mahesh's QR opens his black & gold card without login @mobile", async ({ page, request }) => {
  const { qr } = await maheshIds();
  await page.context().clearCookies();
  await page.goto(`/q/${qr.token}`); // what the phone camera opens (host differs only by PUBLIC_WEB_URL)
  await expect(page).toHaveURL(/\/p\/gorantla-mahesh/);
  await expect(page.getByRole("heading", { level: 1, name: "Gorantla Mahesh" })).toBeVisible();
  await expect(page.getByText("Director & CEO", { exact: true })).toBeVisible();
  await expect(page.getByText("Sofzenix IT Solutions LLP").first()).toBeVisible();
  await expect(page.locator(".theme-signature")).toHaveCount(1);
  // no contact details were supplied, so no contact buttons are invented
  for (const name of ["Call Now", "WhatsApp", "Send Email", "Visit Website", "Get Directions"]) {
    await expect(page.getByRole("link", { name })).toHaveCount(0);
  }
  const save = page.getByRole("link", { name: "Save Contact" });
  await expect(save).toBeVisible();
  await expect(page.getByRole("button", { name: "Share Profile" })).toBeVisible();
  const vcf = await (await request.get(await save.getAttribute("href") as string)).text();
  expect(vcf).toContain("FN:Gorantla Mahesh");
  expect(vcf).toContain("ORG:Sofzenix IT Solutions LLP");
  expect(vcf).not.toMatch(/^TEL|^EMAIL/m);
  // mobile-first: nothing overflows horizontally
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  expect(overflow).toBeLessThanOrEqual(1);
});

test("a full visiting card shows every contact action", async ({ page }) => {
  await page.goto("/p/vikram-rao-demo03");
  for (const name of ["Call Now", "WhatsApp", "Send Email", "Visit Website", "Get Directions", "Save Contact"]) {
    await expect(page.getByRole("link", { name })).toBeVisible();
  }
  await expect(page.getByRole("link", { name: "Call Now" })).toHaveAttribute("href", /^tel:\+\d+$/);
  await expect(page.getByRole("link", { name: "WhatsApp" })).toHaveAttribute("href", /^https:\/\/wa\.me\/\d+$/);
  await expect(page.getByRole("link", { name: "Send Email" })).toHaveAttribute("href", "mailto:vikram@example.com");
});

test("the Signature design previews, passes the QR scan check and exports print files", async ({ page }) => {
  const { design } = await maheshIds();
  await signIn(page, MAHESH);
  await page.goto(`/dashboard/designs/${design.id}`);
  await expect(page.getByRole("heading", { name: "Signature black & gold" })).toBeVisible();
  await expect(page.getByRole("img", { name: /Card front preview/ })).toBeVisible();
  await page.getByRole("button", { name: "Check QR scan" }).click();
  await expect(page.getByRole("status").filter({ hasText: "Decoded from the 300 DPI print render" })).toBeVisible();
  const [pdf] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: "Print-ready PDF" }).click()]);
  expect(pdf.suggestedFilename()).toMatch(/\.pdf$/);
  const [png] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: /PNG back/ }).click()]);
  expect(png.suggestedFilename()).toMatch(/\.png$/);
  await page.getByRole("group", { name: "Card side" }).getByRole("button", { name: "back", exact: true }).click();
  await page.getByLabel("Bleed guides").check();
  await expect(page.getByRole("img", { name: /Card back preview.*bleed/ })).toBeVisible();
});

test("the fictional employee resume offers sharing and the resume PDF @mobile", async ({ page, request }) => {
  await page.goto("/p/rohan-iyer-demo06");
  await expect(page.getByRole("heading", { level: 1, name: "Rohan Iyer" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Share Resume" })).toBeVisible();
  const pdf = page.getByRole("link", { name: "Resume PDF" });
  await expect(pdf).toBeVisible();
  const res = await request.get(await pdf.getAttribute("href") as string);
  expect(res.status()).toBe(200);
  expect((await res.body()).subarray(0, 4).toString()).toBe("%PDF");
  for (const section of ["Experience", "Education", "Skills", "Projects", "Certifications"]) {
    await expect(page.getByRole("heading", { name: section })).toBeVisible();
  }
});

test("the client's Original card is locked, scannable and exports print files", async ({ page }) => {
  const s = await session(MAHESH);
  const designs = await s.json<{ id: string; name: string }[]>(s.get("/designs"));
  const original = designs.find((d) => d.name === "Original black & gold PVC card")!;
  await signIn(page, MAHESH);
  await page.goto(`/dashboard/designs/${original.id}`);
  await expect(page.getByText("Client-approved design: layout locked")).toBeVisible();
  for (const label of ["Text size", "QR colour", "Name font"]) await expect(page.getByLabel(label)).toHaveCount(0);
  await page.getByRole("button", { name: "Check QR scan" }).click();
  await expect(page.getByRole("status").filter({ hasText: "Decoded from the 300 DPI print render" })).toBeVisible();
  const [pdf] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: "Print-ready PDF" }).click()]);
  expect(pdf.suggestedFilename()).toMatch(/\.pdf$/);
});
