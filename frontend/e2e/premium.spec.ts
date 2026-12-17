import { execFileSync } from "node:child_process";
import { mkdirSync } from "node:fs";
import path from "node:path";

import { devices, expect, test, type Page } from "@playwright/test";

import { ADMIN, BASE, loginStaff, session, unique } from "./helpers";

/**
 * Public website and customer submissions, end to end: a visitor explores the cards, chooses Royal Gold and sends the
 * form with a wrong phone number; the administrator finds the submission, corrects it, adds a photo, approves and
 * publishes it; a fresh phone scans the QR code; the printed card uses the chosen design.
 * Run against any backend database (MySQL included). FORWARDED_ALLOW_IPS=* lets each test act as another visitor.
 */
const OUT = path.join(__dirname, "test-results", "premium");
const WIDTHS = [360, 390, 768, 1024, 1200, 1280, 1440, 1920, 2560];
const visitor = () => `203.0.113.${1 + Math.floor(Math.random() * 250)}`;
const DESIGNS = ["black_gold", "luxury_black", "sleek_silver", "aura_white", "royal_gold", "custom_espresso", "custom_navy", "custom_forest", "custom_burgundy"];

/** Console errors, page errors and failed local requests. */
function watch(page: Page): string[] {
  const bad: string[] = [];
  page.on("console", (m) => m.type() === "error" && bad.push(`console: ${m.text()}`));
  page.on("pageerror", (e) => bad.push(`page: ${e.message}`));
  page.on("response", (r) => r.status() >= 400 && bad.push(`${r.status()} ${r.url()}`));
  return bad;
}

const form = (page: Page) => page.locator("form[aria-labelledby=form-heading]");
const field = (page: Page, name: string) => form(page).locator(`[name=${name}]`);

async function scrollThrough(page: Page) {
  await page.evaluate(async () => {
    for (let y = 0; y < document.documentElement.scrollHeight; y += innerHeight * 0.7) {
      scrollTo({ top: y, behavior: "instant" });
      await new Promise((r) => setTimeout(r, 60));
    }
    scrollTo({ top: 0, behavior: "instant" });
  });
}

test.describe("public website", () => {
  test("no overflow, broken images, dead links or errors at any width", async ({ page, request }) => {
    test.setTimeout(360_000);
    const bad = watch(page);
    for (const width of WIDTHS) {
      await page.setViewportSize({ width, height: width < 700 ? 800 : 900 });
      await page.goto("/");
      await scrollThrough(page);
      const r = await page.evaluate(() => {
        const vw = document.documentElement.clientWidth;
        const clipped = [...document.querySelectorAll<HTMLElement>("h1,h2,h3,p,a,button,li,label,input,select,textarea,dd,summary")]
          .filter((e) => e.offsetParent && !e.closest("[aria-hidden=true],[role=img],dialog"))
          .filter((e) => { const b = e.getBoundingClientRect(); return b.width > 1 && (b.left < -1 || b.right > vw + 1); })
          .map((e) => `${e.tagName} ${e.textContent?.slice(0, 40)}`);
        return {
          overflow: document.documentElement.scrollWidth - vw, clipped,
          broken: [...document.images].filter((i) => i.offsetParent && (!i.complete || !i.naturalWidth)).map((i) => i.src),
        };
      });
      expect(r, `width ${width}`).toEqual({ overflow: 0, clipped: [], broken: [] });
      // the hero text never runs over the cards: they start at 37% of the picture
      const gap = await page.evaluate(() => {
        const img = document.querySelector<HTMLImageElement>("#home img")!;
        // measure the picture where it rests: pause its drift, parallax and zoom for the measurement
        const keep = img.getAttribute("style");
        img.style.cssText += ";animation:none;transition:none;transform:none;scale:1";
        const i = img.getBoundingClientRect();
        if (keep === null) img.removeAttribute("style"); else img.setAttribute("style", keep);
        const t = [...document.querySelectorAll("#home h1, #home h1 + p, #home h1 + p + div")].map((e) => {
          const range = document.createRange();
          range.selectNodeContents(e);
          return range.getBoundingClientRect();
        });
        if (Math.min(...t.map((b) => b.top)) >= i.bottom) return 1; // picture above the text
        const scale = Math.max(i.width / img.naturalWidth, i.height / img.naturalHeight);
        const cardsLeft = i.left + (i.width - img.naturalWidth * scale) / 2 + 0.3687 * img.naturalWidth * scale;
        return cardsLeft - Math.max(...t.map((b) => b.right));
      });
      expect(gap, `hero text clear of the cards at ${width}`).toBeGreaterThan(0);
    }
    expect(bad).toEqual([]);
    // every link leads somewhere
    const hrefs = [...new Set(await page.locator("a[href]").evaluateAll((a) => a.map((x) => x.getAttribute("href")!)))];
    for (const h of hrefs) {
      if (h.startsWith("http")) expect(h).toBe("https://www.sofzenix.com/");
      else if (h.includes("#")) {
        if (h.startsWith("/#") || h.startsWith("#")) await expect(page.locator(`[id="${h.split("#")[1]}"]`), h).toHaveCount(1);
      } else expect((await request.get(h)).status(), h).toBe(200);
    }
    // scope: no third-party brand, WhatsApp enquiry link, price, cart or account entry
    const text = (await page.locator("body").innerText()).toLowerCase();
    for (const no of ["zozo", "zoho", "nfc", "₹", "add to cart", "checkout", "sign up", "waterproof", "warranty"]) expect(text, no).not.toContain(no);
    expect(hrefs.filter((h) => /wa\.me|whatsapp/i.test(h))).toEqual([]);
  });

  test("navigation, mobile menu and keyboard use", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/");
    const nav = page.getByRole("navigation", { name: "Main", exact: true });
    for (const [label, id] of [["Our Cards", "cards"], ["Features", "features"], ["How It Works", "how-it-works"], ["About", "about"], ["Contact", "contact"]]) {
      await nav.getByRole("link", { name: label }).click();
      await expect(page.locator(`#${id}`)).toBeInViewport();
    }
    await page.setViewportSize({ width: 390, height: 800 });
    await page.getByRole("button", { name: "Open menu" }).click();
    const menu = page.getByRole("dialog", { name: "Menu" });
    for (const l of ["Home", "Our Cards", "Features", "How It Works", "About", "Contact", "Admin Sign In", "Get Your Card"])
      await expect(menu.getByRole("link", { name: l, exact: true })).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(menu).toBeHidden();
    await page.getByRole("button", { name: "Open menu" }).click();
    await menu.getByRole("link", { name: "Get Your Card" }).click();
    await expect(menu).toBeHidden();
    await expect(page.getByRole("heading", { name: "Get your card" })).toBeInViewport();
    // card detail: opens and closes with the keyboard, focus returns to the button
    await page.goto("/");
    const view = page.getByRole("button", { name: "View details of Aura White" });
    await view.focus();
    await page.keyboard.press("Enter");
    await expect(page.getByRole("dialog", { name: "Aura White" })).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(page.getByRole("dialog", { name: "Aura White" })).toBeHidden();
    await expect(view).toBeFocused();
    // the sample phone
    await page.getByRole("button", { name: /Your company brochure, attached/ }).click();
    await expect(page.getByRole("img", { name: /Sample company brochure/ })).toBeVisible();
    // sign-in
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.getByRole("link", { name: "Admin Sign In" }).first().click();
    await expect(page).toHaveURL(/\/login/);
  });

  test("Sofzenix branding only, bold sans-serif type, motion that reveals on scroll", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    const bad = watch(page);
    await page.goto("/");
    // no invented people or companies on the cards (the phone mock-up below is captioned as a fictional sample profile)
    const text = (await page.locator("#home").innerText()) + (await page.locator("#cards").innerText());
    for (const w of ["Isha Kapoor", "Rohan Iyer", "Meera Nair", "Kabir Anand", "Tara Sen", "Vikram Rao", "Ananya Das", "Neel Shah", "Northline", "Aarav"])
      expect(text).not.toContain(w);
    const alts = await page.locator("img").evaluateAll((i) => i.map((x) => (x as HTMLImageElement).alt).join(" | "));
    expect(alts).toMatch(/Sofzenix logo/);
    expect(alts).toMatch(/Sofzenix QR code/);
    // typography: Manrope, extra bold hero
    const h1 = page.getByRole("heading", { level: 1 });
    const f = await h1.evaluate((e) => ({ family: getComputedStyle(e).fontFamily, weight: Number(getComputedStyle(e).fontWeight) }));
    expect(f.family).toMatch(/Manrope/i);
    expect(f.weight).toBeGreaterThanOrEqual(700);
    expect(await page.locator("p").first().evaluate((e) => getComputedStyle(e).fontFamily)).toMatch(/Manrope/i);
    await expect(page.locator("html")).toHaveClass(/\bmotion\b/);
    // below the fold: hidden until scrolled to, then revealed
    const later = page.locator("#how-it-works [data-reveal]").first();
    await expect(later).not.toHaveClass(/is-in/);
    await later.scrollIntoViewIfNeeded();
    await expect(later).toHaveClass(/is-in/);
    await expect.poll(() => later.evaluate((e) => getComputedStyle(e).opacity)).toBe("1");
    expect(bad).toEqual([]);
  });

  test("without JavaScript every section is readable", async ({ browser }) => {
    const ctx = await browser.newContext({ baseURL: BASE, javaScriptEnabled: false });
    const page = await ctx.newPage();
    await page.goto("/");
    const hidden = await page.locator(".rise,[data-reveal]").evaluateAll((e) => e.filter((x) => getComputedStyle(x).opacity !== "1").length);
    expect(hidden).toBe(0);
    await expect(page.getByRole("heading", { name: "Get your card" })).toBeVisible();
    await ctx.close();
  });

  test("reduced motion: nothing moves and everything is visible", async ({ browser }) => {
    const ctx = await browser.newContext({ baseURL: BASE, reducedMotion: "reduce" });
    const page = await ctx.newPage();
    await page.goto("/");
    const running = await page.evaluate(() => document.getAnimations().length);
    expect(running).toBe(0);
    expect(await page.locator(".rise,[data-reveal]").evaluateAll((e) => e.every((x) => getComputedStyle(x).opacity === "1"))).toBe(true);
    await ctx.close();
  });

  test("form: required fields, inline messages, hidden field not reachable", async ({ page }) => {
    await page.goto("/#get-your-card");
    await form(page).getByRole("button", { name: "Send my details" }).click();
    await expect(page.getByText("Enter your full name.")).toBeVisible();
    await expect(page.getByText("Enter your mobile number.")).toBeVisible();
    await expect(page.getByText("Enter your email address.")).toBeVisible();
    await expect(page.getByText("Please agree before sending your details.")).toBeVisible();
    await expect(field(page, "full_name")).toBeFocused();
    await field(page, "email").fill("not-an-email");
    await field(page, "email").blur();
    await expect(page.getByText("Enter a valid email address, for example name@company.com.")).toBeVisible();
    await field(page, "email").fill("someone@example.com");
    await expect(page.getByText("Enter a valid email address, for example name@company.com.")).toBeHidden();
    await expect(field(page, "reference_code")).toHaveAttribute("tabindex", "-1");
    await expect(page.locator("input[type=file]")).toHaveCount(0);
  });
});

test("customer journey: choose, submit, review, correct, approve, publish, scan, print", async ({ page, browser }) => {
  test.setTimeout(240_000);
  mkdirSync(OUT, { recursive: true });
  const name = `Ishita Verma ${unique("x").slice(-5)}`;
  const email = `${unique("ishita")}@example.com`;

  // --- visitor
  const ctx = await browser.newContext({ baseURL: BASE, viewport: { width: 1440, height: 900 }, extraHTTPHeaders: { "X-Forwarded-For": visitor() } });
  const v = await ctx.newPage();
  const bad = watch(v);
  await v.goto("/");
  await v.getByRole("main").getByRole("link", { name: "Explore Cards" }).click();
  await v.getByRole("button", { name: "View details of Royal Gold" }).click();
  const detail = v.getByRole("dialog", { name: "Royal Gold" });
  const flip = detail.getByTestId("card-flip");
  await expect(flip).toHaveAttribute("data-side", "front");
  await detail.getByRole("button", { name: "Show back" }).click();
  await expect(flip).toHaveAttribute("data-side", "back");
  await flip.click({ force: true }); // a click on the card turns it over too (it floats gently, so it is never "stable")
  await expect(flip).toHaveAttribute("data-side", "front");
  await detail.getByRole("button", { name: "Get this card" }).click();
  await expect(detail).toBeHidden();
  await expect(v.locator("input[name=card_design][value=royal_gold]")).toBeChecked();
  await field(v, "full_name").fill(name);
  await field(v, "designation").fill("Founder");
  await field(v, "company_name").fill("Saffron & Stone");
  await field(v, "mobile").fill("+91 11111 11111"); // wrong on purpose: corrected by the administrator
  await field(v, "email").fill(email);
  await field(v, "website").fill("www.saffronstone.example");
  await field(v, "office_address").fill("12 MG Road, Bengaluru 560001");
  await form(v).getByRole("textbox", { name: "Link 1: web address" }).fill("linkedin.com/in/example");
  await field(v, "about_company").fill("Interior styling studio.");
  await field(v, "notes").fill("Please keep the lettering small.");
  await form(v).getByRole("checkbox").check();
  await form(v).getByRole("button", { name: "Send my details" }).dblclick();
  await expect(v.getByRole("heading", { name: "Thank you. We have your details." })).toBeVisible({ timeout: 15_000 });
  const reference = await v.getByTestId("submission-reference").innerText();
  expect(reference).toMatch(/^SFX-[A-Z0-9]{8}$/);
  expect(bad).toEqual([]);

  // --- administrator
  await loginStaff(page, ADMIN.email, ADMIN.password);
  await expect(page.getByTestId("new-submissions")).toContainText(/\d+ new customer submission/);
  await page.getByTestId("new-submissions").click();
  await expect(page.getByRole("heading", { name: "Customer Submissions" })).toBeVisible();
  await page.getByRole("searchbox", { name: "Search submissions" }).fill(email);
  const list = page.getByRole("list", { name: "Customer submissions" });
  await expect(list.getByRole("listitem")).toHaveCount(1); // the double click made one submission
  await list.getByRole("link", { name, exact: true }).click();
  await expect(page.getByTestId("submission-notes")).toHaveText("Please keep the lettering small.");
  const box = (n: string) => page.getByRole("textbox", { name: n, exact: true });
  await expect(box("Full name")).toHaveValue(name); // nothing to retype
  await expect(box("Company name")).toHaveValue("Saffron & Stone");
  await expect(box("Profile URL *").or(page.getByRole("textbox", { name: /Profile URL/ })).first()).toHaveValue("https://linkedin.com/in/example");
  await expect(page.getByRole("radio", { name: "Royal Gold" })).toBeChecked();
  await box("Mobile number").fill("+91 98765 00000");
  await page.getByLabel("Profile photo", { exact: true }).setInputFiles(path.join(__dirname, "fixtures", "synthetic-portrait-a.jpg"));
  await page.getByTestId("photo-crop-dialog").getByRole("button", { name: "Apply photo" }).click();
  await expect(page.getByRole("img", { name: "Profile photo preview" })).toBeVisible();
  await page.getByRole("button", { name: "Save review" }).click();
  await expect(page.getByText("Under Review", { exact: true }).first()).toBeVisible();
  await page.reload();
  await expect(box("Mobile number")).toHaveValue("+91 98765 00000");
  await page.getByText("What the customer sent").click();
  await expect(page.getByText("+91 11111 11111")).toBeVisible(); // the original is kept
  await page.getByRole("button", { name: "Approve and publish" }).dblclick();
  await expect(page).toHaveURL(/\/admin\/identities\//);
  const id = page.url().split("/identities/")[1].split("?")[0];
  await expect(page.getByRole("link", { name: reference })).toBeVisible();
  const qrUrl = (await page.locator("dt:has-text('QR resolver URL') + dd").innerText()).trim();

  // --- a phone scans the QR code
  const phone = await browser.newContext({ ...devices["Pixel 7"], baseURL: BASE });
  const p = await phone.newPage();
  await p.goto(new URL(qrUrl).pathname);
  await expect(p.getByRole("heading", { name })).toBeVisible();
  await expect(p.getByRole("link", { name: /call/i }).first()).toHaveAttribute("href", /98765/);
  await expect(p.locator("body")).not.toContainText("lettering small");
  await p.screenshot({ path: path.join(OUT, "published-profile-mobile.png"), fullPage: true });
  await phone.close();

  // --- physical card in the chosen design; then another design, same QR
  await page.getByRole("button", { name: "Preview Visiting Card" }).click();
  await expect(page.getByText(/QR on the back decoded by an independent reader/)).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText(/Design: Royal Gold/)).toBeVisible();
  const s = await session(ADMIN.email);
  expect((await s.json<{ total: number }>(s.get("/admin/identities", { type: "visiting", q: email }))).total).toBe(1);
  const d = await s.json<Record<string, unknown>>(s.get(`/admin/identities/${id}`));
  for (const code of DESIGNS) {
    const payload = { full_name: name, designation: "Founder", company_name: "Saffron & Stone", email, mobile: d.mobile, card_design: code };
    await s.json(s.put(`/admin/identities/${id}`, payload));
    await s.json(s.post(`/admin/identities/${id}/publish`));
    const check = await s.json<{ design: { code: string }; qr: { status: string; expected: string }; warnings: string[] }>(s.get(`/admin/identities/${id}/visiting-card/check`));
    expect([check.design.code, check.qr.status, check.qr.expected, check.warnings]).toEqual([code, "pass", qrUrl, []]);
    for (const side of ["front", "back"]) {
      const png = await (await s.get(`/admin/identities/${id}/visiting-card`, { side })).body();
      expect([png.readUInt32BE(16), png.readUInt32BE(20)]).toEqual([1012, 638]);
      const file = path.join(OUT, `card-${code}-${side}.png`);
      (await import("node:fs")).writeFileSync(file, png);
      const py = process.env.E2E_PYTHON;
      if (py && side === "back")
        expect(execFileSync(py, ["-I", "-c", "import sys,zxingcpp;from PIL import Image;print(zxingcpp.read_barcodes(Image.open(sys.argv[1]).convert('L'))[0].text)", file], { encoding: "utf-8" }).trim()).toBe(qrUrl);
    }
  }

  // --- deleting the submission keeps the client and the QR code
  await page.goto("/admin/submissions");
  await page.getByRole("searchbox", { name: "Search submissions" }).fill(reference);
  await expect(list.getByRole("listitem")).toHaveCount(1);
  await list.getByRole("link", { name, exact: true }).click();
  await expect(page.getByText("Published", { exact: true }).first()).toBeVisible();
  page.once("dialog", (x) => x.accept());
  await page.getByRole("button", { name: "Delete submission" }).click();
  await expect(page).toHaveURL(/\/admin\/submissions$/);
  expect((await page.request.get(`/p/${d.slug}`)).status()).toBe(200);
  await ctx.close();
});

test("a lost connection keeps the text and a retry sends it once", async ({ browser }) => {
  const ctx = await browser.newContext({ ...devices["Pixel 7"], baseURL: BASE, extraHTTPHeaders: { "X-Forwarded-For": visitor() } });
  const page = await ctx.newPage();
  await page.goto("/#get-your-card");
  const email = `${unique("retry")}@example.com`;
  await field(page, "full_name").fill("Dev Patel");
  await field(page, "mobile").fill("+91 90000 12345");
  await field(page, "email").fill(email);
  await form(page).getByRole("checkbox").check();
  await page.route("**/public/submissions", (r) => r.abort());
  await form(page).getByRole("button", { name: "Send my details" }).click();
  await expect(page.getByText(/could not be sent/)).toBeVisible({ timeout: 15_000 });
  await expect(field(page, "full_name")).toHaveValue("Dev Patel");
  await page.unroute("**/public/submissions");
  await form(page).getByRole("button", { name: "Send my details" }).click();
  await expect(page.getByRole("heading", { name: "Thank you. We have your details." })).toBeVisible({ timeout: 15_000 });
  const s = await session(ADMIN.email);
  const found = await s.json<{ total: number; items: { id: string }[] }>(s.get("/admin/submissions", { q: email }));
  expect(found.total).toBe(1);
  await s.del(`/admin/submissions/${found.items[0].id}`);
  await ctx.close();
});
