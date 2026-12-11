import { expect, test } from "@playwright/test";

import { ADMIN, createVisiting, session, signIn, unique, USERS } from "./helpers";

/** Back-office review of profiles and card designs, driven through the admin console (MFA-verified session). */
test.describe.serial("admin review", () => {
  const name = `Rhea Review ${unique("")}`;
  let profileId = "";
  let slug = "";

  test("request changes needs remarks; the owner sees them and nothing goes public", async ({ page }) => {
    const owner = await session(USERS.vikram);
    const p = await createVisiting(owner, { display_name: name, title: "Draft Title", email: "rhea.review@example.com" });
    profileId = p.id;
    slug = p.slug;
    await owner.json(owner.post(`/profiles/${profileId}/submit`));

    await signIn(page, ADMIN.email);
    await page.goto(`/admin/reviews/profiles/${profileId}`);
    await expect(page.getByRole("heading", { name: `Review: ${name}` })).toBeVisible();
    await page.getByRole("button", { name: "Start review" }).click();
    await page.getByRole("button", { name: "Request changes" }).click();
    await expect(page.getByText("Please add remarks explaining this decision.")).toBeVisible();
    await page.locator("#review-remarks").fill("Please use your full job title, e.g. 'Head of Sales'.");
    await page.getByRole("button", { name: "Request changes" }).click();
    await expect(page).toHaveURL(/\/admin\/reviews$/);

    const after = await owner.json<{ status: string; reviews: { remarks: string }[] }>(owner.get(`/profiles/${profileId}`));
    expect(after.status).toBe("changes_requested");
    expect(after.reviews.map((r) => r.remarks).join(" ")).toContain("full job title");
    // Never approved → not public.
    expect((await page.request.get(`/api/v1/public/profiles/${slug}`)).status()).toBe(404);

    await signIn(page, USERS.vikram);
    await page.goto(`/dashboard/profiles/${profileId}`);
    await page.getByRole("tab", { name: "Review" }).click();
    await expect(page.getByText("full job title").first()).toBeVisible();
  });

  test("approval publishes the submitted version", async ({ page }) => {
    const owner = await session(USERS.vikram);
    await owner.json(owner.patch(`/profiles/${profileId}`, { title: "Head of Sales" }));
    await owner.json(owner.post(`/profiles/${profileId}/submit`));

    await signIn(page, ADMIN.email);
    await page.goto(`/admin/reviews/profiles/${profileId}`);
    await expect(page.getByText("Head of Sales").first()).toBeVisible(); // diff shows the submitted change
    await page.getByRole("button", { name: "Approve" }).click();
    await expect(page).toHaveURL(/\/admin\/reviews$/);

    await page.context().clearCookies();
    await page.goto(`/p/${slug}`);
    await expect(page.getByRole("heading", { name })).toBeVisible();
    await expect(page.getByText("Head of Sales").first()).toBeVisible();
  });

  test("card design approval from the design review screen", async ({ page }) => {
    const owner = await session(USERS.vikram);
    const templates = await owner.json<{ id: string }[]>(owner.get("/templates", { type: "visiting" }));
    const d = await owner.json<{ id: string }>(owner.post("/designs", { profile_id: profileId, template_id: templates[0].id, settings: {} }), 201);
    await owner.json(owner.post(`/designs/${d.id}/submit`));

    await signIn(page, ADMIN.email);
    await page.goto(`/admin/reviews/designs/${d.id}`);
    await expect(page.getByText(/85\.6 × 53\.98 mm/)).toBeVisible(); // CR80 print checks
    await expect(page.getByText(/\/q\//).first()).toBeVisible(); // QR target is the opaque /q/{token} URL
    await page.getByRole("button", { name: "Request changes" }).click();
    await expect(page.getByText("Please add remarks explaining this decision.")).toBeVisible();
    await page.getByRole("button", { name: "Approve" }).click();
    await expect(page).toHaveURL(/\/admin\/reviews$/);

    const des = await owner.json<{ status: string }>(owner.get(`/designs/${d.id}`));
    expect(des.status).toBe("approved");
    const admin = await session(ADMIN.email);
    const again = await admin.post(`/admin/designs/${d.id}/review`, { decision: "approved" });
    expect(again.status(), "a decided design is not re-reviewable").toBe(409);
  });
});
