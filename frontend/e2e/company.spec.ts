import { expect, test } from "@playwright/test";

import { ADMIN, canReadMail, DEMO_PASSWORD, mailedToken, session, signIn, unique } from "./helpers";

/**
 * Company lifecycle: self-registration → email verification → Sofzenix verification (admin, MFA) →
 * employee invitation → invitee signs up and accepts → bulk CSV import with row-level errors.
 * Each run uses fresh, unique companies and people, so the suite can be re-run on the same database.
 */
test.describe.serial("company onboarding", () => {
  test.skip(!canReadMail(), "needs the Mailpit inbox (E2E_MAILPIT_URL) or the dev SQLite database to read mailed links");

  const id = unique("co");
  const company = `E2E Works ${id}`;
  const owner = { name: "Olivia Owner", email: `${id}.owner@example.com` };
  const invitee = { name: "Ivan Invitee", email: `${id}.ivan@example.com` };

  test("a company registers itself and waits for verification", async ({ page }) => {
    await page.goto("/register/company");
    await page.locator("#company_name").fill(company);
    await page.locator("#industry").fill("Manufacturing");
    await page.locator("#business_email").fill(`hello@${id}.example.com`);
    await page.locator("#employee_count").selectOption({ index: 1 });
    await page.locator("#city").fill("Pune");
    await page.locator("#state").fill("Maharashtra");
    await page.locator("#name").fill(owner.name);
    await page.locator("#email").fill(owner.email);
    await page.locator("#password").fill(DEMO_PASSWORD);
    await page.locator("#confirm").fill(DEMO_PASSWORD);
    await page.locator("#consent").check();
    await page.getByRole("button", { name: "Register company" }).click();
    await expect(page).toHaveURL(/\/company/);
    await expect(page.getByText(/pending|verification|awaiting/i).first()).toBeVisible();

    // The owner proves mailbox control with the e-mailed link.
    const token = await mailedToken(owner.email, /verify-email\?token=([A-Za-z0-9_-]+)/);
    await page.goto(`/verify-email?token=${token}`);
    await expect(page.getByText(/verified/i).first()).toBeVisible();

    // Until Sofzenix verifies the company it cannot invite anyone.
    const s = await session(owner.email);
    const blocked = await s.post("/company/invitations", { email: invitee.email });
    expect(blocked.status()).toBe(403);
  });

  test("Sofzenix admin verifies the company from the console", async ({ page }) => {
    await signIn(page, ADMIN.email);
    await page.goto("/admin/companies");
    const row = page.getByRole("row").filter({ hasText: company });
    await expect(row).toBeVisible();
    await row.getByRole("button", { name: "Approve" }).click();
    const dialog = page.getByRole("dialog");
    await dialog.getByLabel("Notes for the company").fill("GSTIN and website checked (e2e).");
    await dialog.getByRole("button", { name: "Confirm" }).click();
    await expect(dialog).toBeHidden();
    await expect(page.getByRole("row").filter({ hasText: company })).toHaveCount(0); // left the pending list

    const s = await session(owner.email);
    const co = await s.json<{ status: string }>(s.get("/company"));
    expect(co.status).toBe("approved");
  });

  test("company admin invites an employee who signs up and accepts", async ({ page }) => {
    await signIn(page, owner.email);
    await page.goto("/company/invitations");
    await page.getByLabel("Work email").fill(invitee.email);
    await page.getByLabel("Full name").fill(invitee.name);
    await page.getByLabel("Designation").fill("Quality Engineer");
    await page.getByRole("button", { name: "Send invitation" }).click();
    const sent = page.getByRole("row").filter({ hasText: invitee.email });
    await expect(sent).toBeVisible();
    await expect(sent.getByText(/pending/i)).toBeVisible();

    // The invitee follows the link from their mailbox in a signed-out browser.
    const token = await mailedToken(invitee.email, /\/invite\/([A-Za-z0-9_-]+)/);
    await page.context().clearCookies();
    await page.goto(`/invite/${token}`);
    await expect(page.getByText(company).first()).toBeVisible();
    await page.getByRole("link", { name: "Create account" }).click();
    await page.locator("#name").fill(invitee.name);
    await page.locator("#email").fill(invitee.email);
    await page.locator("#password").fill(DEMO_PASSWORD);
    await page.locator("#confirm").fill(DEMO_PASSWORD);
    await page.locator("#consent").check();
    await page.getByRole("button", { name: "Create account" }).click();
    await expect(page).toHaveURL(new RegExp(`/invite/${token}`));
    await page.getByRole("button", { name: "Accept invitation" }).click();
    await expect(page).toHaveURL(/\/dashboard/);

    const s = await session(owner.email);
    const members = await s.json<{ user?: { email: string }; email?: string; designation?: string }[]>(s.get("/company/members"));
    const m = members.find((x) => (x.user?.email ?? x.email) === invitee.email);
    expect(m, "invitee is now an active member").toBeTruthy();

    // The token is single-use.
    const reuse = await (await session(invitee.email)).post("/company/invitations/accept", { token });
    expect(reuse.status()).toBeGreaterThanOrEqual(400);
  });

  test("bulk CSV import previews row errors and invites only valid rows", async ({ page }) => {
    await signIn(page, owner.email);
    await page.goto("/company/import");
    const good = `${id}.bulk1@example.com`;
    const csv = [
      "Employee ID,Name,Email,Phone,Department,Designation,Profile Type,Joining Date",
      `E-${id}-1,Bina Bulk,${good},,Operations,Supervisor,visiting,2026-01-15`,
      `E-${id}-2,No Email,not-an-email,,Operations,Operator,none,`,
      `E-${id}-3,,${id}.noname@example.com,,Operations,Operator,none,`,
    ].join("\n");
    await page.locator("#import-file").setInputFiles({ name: "employees.csv", mimeType: "text/csv", buffer: Buffer.from(csv) });
    await expect(page.getByText(/3 rows · 1 ready · 2 with problems/)).toBeVisible();
    await expect(page.getByRole("row").filter({ hasText: "not-an-email" }).getByRole("listitem").first()).toBeVisible();
    await page.getByRole("button", { name: "Send 1 invitation" }).click();
    await expect(page.getByText(/import completed/)).toBeVisible();
    await expect(page.getByRole("row").filter({ hasText: good }).getByText("Invited")).toBeVisible();

    await mailedToken(good, /\/invite\/([A-Za-z0-9_-]+)/);
    const s = await session(owner.email);
    const invs = await s.json<{ email: string }[]>(s.get("/company/invitations"));
    expect(invs.map((i) => i.email)).toContain(good);
    expect(invs.map((i) => i.email)).not.toContain(`${id}.noname@example.com`);
  });
});
