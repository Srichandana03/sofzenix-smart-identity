import { expect, test } from "@playwright/test";

import { ADMIN, createVisiting, session, signIn, USERS } from "./helpers";

type Prof = { id: string; slug: string };

/**
 * Tenant isolation and RBAC through the real HTTP API (via the Next.js proxy). Other people's resources answer 404
 * (indistinguishable from "does not exist"); role-gated areas answer 401/403.
 */
test.describe("tenant isolation", () => {
  test("company admin manages company-issued profiles only, never an employee's personal profile", async ({ page }) => {
    const neha = await session(USERS.neha);
    const personal = await createVisiting(neha, { display_name: "Neha Personal", title: "Weekend Photographer", email: "neha.photo@example.com" });
    const nehaProfiles = await neha.json<Prof[]>(neha.get("/profiles"));
    const companyIssued = nehaProfiles.find((p) => p.slug === "neha-singh-demo02")!;

    const hr = await session(USERS.hr);
    expect((await hr.get(`/profiles/${personal.id}`)).status()).toBe(404);
    expect((await hr.patch(`/profiles/${personal.id}`, { title: "Hijacked" })).status()).toBe(404);
    expect((await hr.patch(`/profiles/${personal.id}/visibility`, { visibility: "disabled" })).status()).toBe(404);
    expect((await hr.get(`/profiles/${companyIssued.id}`)).status()).toBe(200);
    const companyList = await hr.json<Prof[]>(hr.get("/profiles", { scope: "company" }));
    expect(companyList.map((p) => p.id)).toContain(companyIssued.id);
    expect(companyList.map((p) => p.id)).not.toContain(personal.id);

    await signIn(page, USERS.hr);
    await page.goto(`/dashboard/profiles/${personal.id}`);
    await expect(page.getByText(/not found/i).first()).toBeVisible();
    await expect(page.getByText("Weekend Photographer")).toHaveCount(0);

    await neha.del(`/profiles/${personal.id}`);
  });

  test("another company cannot see or touch Acme's people, profiles or orders", async () => {
    const globex = await session(USERS.globex);
    const hr = await session(USERS.hr);
    const acmeProfiles = await hr.json<Prof[]>(hr.get("/profiles", { scope: "company" }));
    const acmeMembers = await hr.json<{ id: string }[]>(hr.get("/company/members"));

    expect((await globex.get(`/profiles/${acmeProfiles[0].id}`)).status()).toBe(404);
    const theirs = await globex.json<Prof[]>(globex.get("/profiles", { scope: "company" }));
    expect(theirs.map((p) => p.id)).not.toContain(acmeProfiles[0].id);
    const gm = await globex.json<{ id: string }[]>(globex.get("/company/members"));
    expect(gm.map((m) => m.id)).not.toContain(acmeMembers[0].id);
    expect((await globex.patch(`/company/members/${acmeMembers[0].id}`, { designation: "x" })).status()).toBe(404);
    const orders = await globex.json<{ id: string }[]>(globex.get("/orders", { scope: "company" }));
    const acmeOrders = await hr.json<{ id: string }[]>(hr.get("/orders", { scope: "company" }));
    for (const o of acmeOrders) expect(orders.map((x) => x.id)).not.toContain(o.id);
    // An unverified company cannot invite anyone yet.
    expect((await globex.post("/company/invitations", { email: "someone@globex.example" })).status()).toBe(403);
  });

  test("individuals cannot reach other people's orders, designs or the back office", async () => {
    const asha = await session(USERS.asha);
    const karan = await session(USERS.karan);
    const ashaOrders = await asha.json<{ id: string }[]>(asha.get("/orders"));
    const ashaDesigns = await asha.json<{ id: string }[] | { items: { id: string }[] }>(asha.get("/designs"));
    const designs = Array.isArray(ashaDesigns) ? ashaDesigns : ashaDesigns.items;
    const ashaProfiles = await asha.json<Prof[]>(asha.get("/profiles"));

    if (ashaOrders.length) {
      expect((await karan.get(`/orders/${ashaOrders[0].id}`)).status()).toBe(404);
      expect((await karan.get(`/orders/${ashaOrders[0].id}/invoice`)).status()).toBe(404);
      expect((await karan.post(`/orders/${ashaOrders[0].id}/cancel`)).status()).toBe(404);
    }
    if (designs.length) expect((await karan.get(`/designs/${designs[0].id}`)).status()).toBe(404);
    expect((await karan.get(`/profiles/${ashaProfiles[0].id}`)).status()).toBe(404);
    expect((await karan.get(`/profiles/${ashaProfiles[0].id}/qr-codes`)).status()).toBe(404);

    for (const url of ["/admin/users", "/admin/orders", "/admin/companies", "/printing/jobs", "/company/members"]) {
      expect([401, 403], url).toContain((await karan.get(url)).status());
    }
  });

  test("employees and operators stay inside their roles", async () => {
    const neha = await session(USERS.neha);
    expect([403, 404]).toContain((await neha.get("/company/members")).status());
    expect([403, 404]).toContain((await neha.post("/company/invitations", { email: "x@acme.example" })).status());

    const op = await session(USERS.operator);
    expect((await op.get("/printing/jobs")).status()).toBe(200);
    for (const url of ["/admin/users", "/admin/companies", "/admin/audit-logs"]) {
      expect((await op.get(url)).status(), url).toBe(403);
    }
    const admin = await session(ADMIN.email);
    expect((await admin.get("/admin/users", { limit: "5" })).status()).toBe(200);
  });
});
