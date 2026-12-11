import { expect, request as pwRequest, test } from "@playwright/test";

import { BASE, createVisiting, publish, session, signIn, unique, USERS } from "./helpers";

/**
 * Visitor-facing privacy: QR codes survive profile updates, field-level privacy filters pages/vCards/metadata,
 * and private profiles need an approved access request. Uses a fresh profile per run (owner: Karan, requester: Meera).
 */
test.describe.serial("privacy and QR", () => {
  const tag = unique("");
  const name = `Priya Private ${tag}`;
  const email = `priya.${tag}@example.com`;
  const phone = "+91 98111 22334";
  const phoneRe = /98111\s?22334/;
  let profileId = "";
  let slug = "";
  let token = "";

  const anon = () => pwRequest.newContext({ baseURL: BASE });

  test.beforeAll(async () => {
    const owner = await session(USERS.karan);
    const p = await createVisiting(owner, { display_name: name, title: "Product Designer", email, phone, location: "Chennai" });
    profileId = p.id;
    slug = (await publish(owner, profileId)).slug;
  });

  test("the QR code keeps working after the profile is updated and re-approved", async ({ page }) => {
    const owner = await session(USERS.karan);
    const qrs = await owner.json<{ token: string; url: string; status: string }[]>(owner.get(`/profiles/${profileId}/qr-codes`));
    const active = qrs.find((q) => q.status === "active")!;
    token = active.token;
    expect(active.url).toMatch(new RegExp(`/q/${token}$`));
    expect(active.url, "the QR encodes only an opaque token, not the slug or personal data").not.toContain(slug);

    await owner.json(owner.patch(`/profiles/${profileId}`, { title: "Lead Product Designer" }));
    await publish(owner, profileId);

    const after = await owner.json<{ token: string; status: string }[]>(owner.get(`/profiles/${profileId}/qr-codes`));
    expect(after.find((q) => q.status === "active")!.token).toBe(token);

    await page.context().clearCookies();
    await page.goto(`/q/${token}`);
    await expect(page).toHaveURL(new RegExp(`/p/${slug}`));
    await expect(page.getByText("Lead Product Designer").first()).toBeVisible();

    const ctx = await anon();
    const img = await ctx.get(`/api/v1/public/qr/${token}/image`);
    expect(img.ok()).toBeTruthy();
    expect(img.headers()["cache-control"] ?? "").toContain("no-cache");
    await ctx.dispose();
  });

  test("field-level privacy filters the page, the API, the vCard and server metadata", async ({ page }) => {
    const owner = await session(USERS.karan);
    await owner.json(owner.patch(`/profiles/${profileId}/privacy`, { rules: { phone: "hidden", email: "private" } }));

    const ctx = await anon();
    const pub = await (await ctx.get(`/api/v1/public/profiles/${slug}`)).json();
    expect(pub.result).toBe("ok");
    const json = JSON.stringify(pub);
    expect(json).not.toMatch(phoneRe);
    expect(json).not.toContain(email);
    expect(json).toContain("Chennai");

    const vcf = await (await ctx.get(`/api/v1/public/profiles/${slug}/vcard`)).text();
    expect(vcf).toContain("BEGIN:VCARD");
    expect(vcf).toContain(name);
    expect(vcf).not.toMatch(/^TEL/m);
    expect(vcf).not.toContain(email);

    const meta = JSON.stringify(await (await ctx.get(`/api/v1/public/profiles/${slug}/meta`)).json());
    expect(meta).not.toContain(email);

    const html = await (await ctx.get(`/p/${slug}`)).text(); // server-rendered HTML / metadata
    expect(html).not.toContain(email);
    expect(html).not.toMatch(phoneRe);
    await ctx.dispose();

    await page.context().clearCookies();
    await page.goto(`/p/${slug}`);
    await expect(page.getByRole("heading", { name })).toBeVisible();
    await expect(page.getByRole("link", { name: "Call Now" })).toHaveCount(0);
    await expect(page.getByRole("link", { name: "Send Email" })).toHaveCount(0);

    // The owner still sees everything.
    const mine = await owner.json(owner.get(`/profiles/${profileId}`));
    expect(JSON.stringify(mine)).toContain(email);
  });

  test("a private profile needs an approved access request; hidden fields stay hidden", async ({ page }) => {
    const owner = await session(USERS.karan);
    await owner.json(owner.patch(`/profiles/${profileId}/visibility`, { visibility: "private" }));

    const ctx = await anon();
    const restricted = await (await ctx.get(`/api/v1/public/profiles/${slug}`)).json();
    expect(restricted.result).toBe("restricted");
    expect(restricted.content).toBeUndefined();
    expect(JSON.stringify(restricted)).not.toContain("Chennai");
    expect((await ctx.get(`/api/v1/public/profiles/${slug}/vcard`)).status()).toBe(404);
    expect((await ctx.get(`/api/v1/public/profiles/${slug}/meta`)).status()).toBe(404);
    const qr = await (await ctx.get(`/api/v1/public/qr/${token}`)).json();
    expect(qr.result, "holding the QR grants nothing extra").toBe("restricted");
    await ctx.dispose();

    await page.context().clearCookies();
    await page.goto(`/p/${slug}`);
    await expect(page.getByText(/is private/)).toBeVisible();
    await expect(page.getByRole("link", { name: "Sign in to request access" })).toBeVisible();

    // Meera asks for access.
    await signIn(page, USERS.meera);
    await page.goto(`/p/${slug}`);
    await page.getByLabel("Message to the owner (optional)").fill("We met at the design meetup.");
    await page.getByRole("button", { name: "Request access" }).click();
    await expect(page.getByText("Request sent.")).toBeVisible();
    const meera = await session(USERS.meera);
    expect((await (await meera.get(`/public/profiles/${slug}`)).json()).result).toBe("restricted");

    // Karan approves from the dashboard.
    await signIn(page, USERS.karan);
    await page.goto("/dashboard/access");
    const req = page.getByRole("listitem").filter({ hasText: "Meera Nair" }).filter({ hasText: name });
    await expect(req).toBeVisible();
    await req.getByLabel("Access duration").selectOption("7");
    await req.getByRole("button", { name: "Approve" }).click();
    await expect(req.getByRole("button", { name: "Approve" })).toHaveCount(0);

    // Meera now sees the profile and the "approved viewers" e-mail, but never the hidden phone.
    const full = await (await meera.get(`/public/profiles/${slug}`)).json();
    expect(full.result).toBe("ok");
    expect(JSON.stringify(full)).toContain(email);
    expect(JSON.stringify(full)).not.toMatch(phoneRe);
    await signIn(page, USERS.meera);
    await page.goto(`/p/${slug}`);
    await expect(page.getByRole("heading", { name })).toBeVisible();
    await expect(page.getByRole("link", { name: "Send Email" })).toBeVisible();
    await expect(page.getByRole("link", { name: "Call Now" })).toHaveCount(0);
  });
});
