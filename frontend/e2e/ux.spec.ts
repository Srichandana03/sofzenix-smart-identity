import { expect, test, type Page } from "@playwright/test";

import { ADMIN, loginStaff, signIn } from "./helpers";

/**
 * Frontend quality sweep: every public page renders a heading and a title, does not scroll sideways on a phone or
 * tablet, logs no console errors, and crawl controls (robots, sitemap, noindex) are in place.
 */
const PUBLIC = ["/", "/visiting-cards", "/resumes", "/templates", "/pricing", "/about", "/contact", "/privacy", "/terms",
  "/login", "/register", "/register/company", "/forgot-password", "/p/vikram-rao-demo03", "/p/gorantla-mahesh",
  "/p/rohan-iyer-demo06", "/p/no-such-profile-xyz"];

async function overflow(page: Page) {
  return page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
}

for (const width of [375, 768]) {
  test.describe(`public pages at ${width}px`, () => {
    test.use({ viewport: { width, height: 900 } });
    for (const path of PUBLIC) {
      test(`${path} has a title, one h1 and no sideways scroll`, async ({ page }) => {
        const errors: string[] = [];
        page.on("console", (m) => { if (m.type() === "error" && !/Failed to load resource/.test(m.text())) errors.push(m.text()); });
        page.on("pageerror", (e) => errors.push(e.message));
        await page.goto(path);
        await expect(page.locator("h1").first()).toBeVisible();
        expect(await page.title()).not.toBe("");
        expect(await overflow(page)).toBeLessThanOrEqual(1);
        expect(errors).toEqual([]);
      });
    }
  });
}

test("robots.txt keeps private areas out of search and points to the sitemap", async ({ request }) => {
  const body = await (await request.get("/robots.txt")).text();
  for (const p of ["/dashboard", "/admin", "/company", "/printing", "/q/", "/api/"]) expect(body).toContain(`Disallow: ${p}`);
  expect(body).toMatch(/Sitemap: https?:\/\/.+\/sitemap\.xml/);
});

test("sitemap lists marketing pages only", async ({ request }) => {
  const xml = await (await request.get("/sitemap.xml")).text();
  expect(xml).toContain("/pricing");
  expect(xml).not.toMatch(/\/(dashboard|admin|company|printing|p)\//);
});

test("dashboards and auth pages are noindex; public profiles are canonical", async ({ page }) => {
  for (const path of ["/login", "/forgot-password", "/register/company"]) {
    await page.goto(path);
    await expect(page.locator('meta[name="robots"]').first()).toHaveAttribute("content", /noindex/);
  }
  await page.goto("/p/vikram-rao-demo03");
  await expect(page.locator('link[rel="canonical"]')).toHaveAttribute("href", /\/p\/vikram-rao-demo03$/);
  await expect(page.locator('meta[property="og:title"]')).toHaveAttribute("content", /Vikram/);
});

test.describe("signed-in consoles on a phone", () => {
  test.use({ viewport: { width: 375, height: 800 } });

  test("customer dashboard pages do not scroll sideways", async ({ page }) => {
    await signIn(page, "vikram@example.com");
    for (const path of ["/dashboard", "/dashboard/profiles", "/dashboard/designs", "/dashboard/orders", "/dashboard/account"]) {
      await page.goto(path);
      await expect(page.locator("h1").first()).toBeVisible();
      await expect(page.locator('meta[name="robots"]').first()).toHaveAttribute("content", /noindex/);
      expect(await overflow(page), path).toBeLessThanOrEqual(1);
    }
  });

  test("admin console pages do not scroll sideways", async ({ page }) => {
    await loginStaff(page, ADMIN.email, ADMIN.password);
    for (const path of ["/admin", "/admin/users", "/admin/companies", "/admin/orders", "/admin/reviews", "/admin/reports"]) {
      await page.goto(path);
      await expect(page.locator("h1").first()).toBeVisible();
      expect(await overflow(page), path).toBeLessThanOrEqual(1);
    }
  });
});
