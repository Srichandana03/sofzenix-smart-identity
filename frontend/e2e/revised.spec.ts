import { execFileSync } from "node:child_process";
import { mkdirSync, readFileSync } from "node:fs";
import path from "node:path";

import { devices, expect, test, type Page } from "@playwright/test";

import { ADMIN, BASE, loginStaff, session, unique } from "./helpers";

/**
 * Final client scope, end to end in a real browser with the real OCR engine:
 * the administrator signs in (TOTP) -> uploads a client's visiting card PNG (front/back) -> the details are read
 * automatically -> reviews and corrects them -> saves (database) -> unique Sofzenix link and QR -> downloads the QR PNG
 * -> scanning it (a phone with no account) opens the client's details -> the administrator updates them -> the
 * ORIGINAL QR opens the updated details. Repeated for a second client with a different card design.
 *
 * Sample cards: references/sample-cards (fictional; `python -m scripts.sample_cards`). Set E2E_PYTHON to a Python
 * with zxing-cpp (e.g. backend/.venv/Scripts/python) to decode the downloaded PNG with an independent QR reader.
 */
const CARDS = path.join(__dirname, "..", "..", "references", "sample-cards");
const JPEG_HEADER = Buffer.from([0xff, 0xd8, 0xff, 0xe0, 0x00, 0x10, 0x4a, 0x46, 0x49, 0x46, 0x00, 0x01]);
const OUT = path.join(__dirname, "test-results", "revised");

function decodeQr(file: string): string[] | null {
  const py = process.env.E2E_PYTHON;
  if (!py) return null;
  const code = "import sys,zxingcpp;from PIL import Image;print('\\n'.join(r.text for r in zxingcpp.read_barcodes(Image.open(sys.argv[1]).convert('L'))))";
  return execFileSync(py, ["-I", "-c", code, file], { encoding: "utf-8" }).trim().split("\n").filter(Boolean);
}

/** Independent checks of a downloaded card PNG (Pillow + zxing-cpp via E2E_PYTHON): size, DPI, corners, QR text. */
function cardInfo(file: string): { size: number[]; dpi: number[]; corners: string[]; qr: string[] } | null {
  const py = process.env.E2E_PYTHON;
  if (!py) return null;
  const code = [
    "import sys,json,zxingcpp", "from PIL import Image", "im=Image.open(sys.argv[1]); assert im.format=='PNG'",
    "rgb=im.convert('RGB'); w,h=rgb.size",
    "c=sorted({'#%02x%02x%02x'%rgb.getpixel(p) for p in ((0,0),(w-1,0),(0,h-1),(w-1,h-1))})",
    "print(json.dumps({'size':[w,h],'dpi':[round(v) for v in im.info.get('dpi',(0,0))],'corners':c,"
      + "'qr':[r.text for r in zxingcpp.read_barcodes(rgb.convert('L'))]}))",
  ].join("\n");
  return JSON.parse(execFileSync(py, ["-I", "-c", code, file], { encoding: "utf-8" }));
}

/** PNG width/height from the IHDR chunk (no dependencies). */
const pngSize = (buf: Buffer) => [buf.readUInt32BE(16), buf.readUInt32BE(20)];

const box = (page: Page, name: string) => page.getByRole("textbox", { name, exact: true });

async function scanAsVisitor(browser: import("@playwright/test").Browser, qrUrl: string) {
  // A phone camera opens the URL in a fresh browser: no cookies, no account.
  const ctx = await browser.newContext({ ...devices["Pixel 7"], baseURL: BASE });
  const page = await ctx.newPage();
  await page.goto(new URL(qrUrl).pathname);
  return { ctx, page };
}

/** Upload Visiting Card -> read with OCR -> review page. */
async function uploadAndRead(page: Page, front: string, back?: string) {
  await page.getByRole("link", { name: "Upload Visiting Card" }).first().click();
  await expect(page.getByRole("heading", { name: "Upload Visiting Card" })).toBeVisible();
  await page.getByLabel(/^Card front/).setInputFiles(front);
  await expect(page.getByRole("img", { name: /Card front: uploaded visiting card/ })).toBeVisible();
  if (back) {
    await page.getByLabel("Card back (if available)", { exact: true }).setInputFiles(back);
    await expect(page.getByRole("img", { name: /Card back .*uploaded visiting card/ })).toBeVisible();
  }
  await page.getByRole("button", { name: "Read details from card" }).click();
  await expect(page.getByRole("heading", { name: "Review client details" })).toBeVisible({ timeout: 120_000 });
}

async function saveAndPublish(page: Page) {
  await page.getByRole("button", { name: "Save client" }).click();
  return saveAndPublishSaved(page);
}

/** After "Save client": publish and read the client's link and QR address. */
async function saveAndPublishSaved(page: Page) {
  await expect(page).toHaveURL(/\/admin\/identities\/[0-9a-f-]+\?created=1/);
  await expect(page.getByText("Saved in the database.").filter({ visible: true })).toBeVisible();
  await page.getByRole("button", { name: "Publish", exact: true }).click();
  await expect(page.getByText("Published", { exact: true }).first()).toBeVisible();
  return {
    id: page.url().split("/identities/")[1].split("?")[0],
    qrUrl: (await page.locator("dt:has-text('QR resolver URL') + dd").filter({ visible: true }).innerText()).trim(),
    publicUrl: (await page.locator("dt:has-text('Public profile URL') + dd").filter({ visible: true }).innerText()).trim(),
  };
}

test.describe("final client scope: visiting card upload, OCR, links and QR codes", () => {
  test("client 1: upload card, OCR, review, save, QR, scan, update; the original QR keeps working", async ({ page, browser }) => {
    test.setTimeout(300_000);
    mkdirSync(OUT, { recursive: true });
    const suffix = unique("x").slice(-5);
    await loginStaff(page, ADMIN.email, ADMIN.password);
    await expect(page).toHaveURL(/\/admin/);
    const nav = page.getByRole("navigation", { name: "Sofzenix navigation" }).first();
    for (const item of ["Dashboard", "Upload Visiting Card", "Manage Clients", "QR Codes", "Settings"])
      await expect(nav.getByRole("link", { name: item, exact: true })).toBeVisible();
    await expect(nav.getByRole("button", { name: "Logout" })).toBeVisible();
    await expect(nav.getByRole("link", { name: /Staff|Orders|Payments|resume/i })).toHaveCount(0);

    // JPG is refused before upload
    await page.getByRole("link", { name: "Upload Visiting Card" }).first().click();
    await page.getByLabel(/^Card front/).setInputFiles({ name: "card.jpg", mimeType: "image/jpeg", buffer: JPEG_HEADER });
    await expect(page.getByText("Please choose a PNG image of the card. JPG/JPEG files are not accepted.")).toBeVisible();

    // 2-4. upload the card (front and back), read it automatically, review
    await uploadAndRead(page, path.join(CARDS, "lotus-interiors-front.png"), path.join(CARDS, "lotus-interiors-back.png"));
    await expect(box(page, "Full name")).toHaveValue("Meera Krishnan");
    await expect(box(page, "Designation")).toHaveValue("Managing Director");
    await expect(box(page, "Company name")).toHaveValue("Lotus Interiors Pvt Ltd");
    await expect(box(page, "Mobile number")).toHaveValue("+91 98490 11223");
    await expect(box(page, "Email address")).toHaveValue("meera@lotus-interiors.example");
    await expect(box(page, "Website")).toHaveValue("www.lotus-interiors.example");
    await expect(box(page, "Office address")).toHaveValue("Plot 42, Road No. 36, Jubilee Hills, Hyderabad 500033");
    await expect(box(page, "WhatsApp number")).toHaveValue(""); // not on the card: left empty
    await page.getByText(/All text read by OCR/).click();
    await expect(page.getByText(/\[back\]/)).toBeVisible();
    // corrections by the administrator (unique name for repeatable runs, full website address, WhatsApp)
    const name = `Meera Krishnan ${suffix}`;
    await box(page, "Full name").fill(name);
    await box(page, "Website").fill("https://www.lotus-interiors.example");
    await page.getByRole("button", { name: "Same as mobile" }).click();

    // 5-7. save -> stored, unique link and QR
    const c = await saveAndPublish(page);
    expect(c.qrUrl).toMatch(/\/q\/[A-Za-z0-9_-]{16,}$/);
    expect(c.publicUrl).toMatch(/\/p\/meera-krishnan-/);
    await expect(page.getByRole("img", { name: `QR code for ${name}` })).toBeVisible();
    await expect(page.getByRole("img", { name: /Card front: uploaded visiting card/ })).toBeVisible();
    await expect(page.getByText(/ZOZO/)).toHaveCount(0); // no forced third-party branding

    // 8. download the QR code as PNG
    const [dl] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: "QR code (PNG)" }).click()]);
    const file = path.join(OUT, dl.suggestedFilename());
    await dl.saveAs(file);
    expect(readFileSync(file).subarray(0, 8).equals(Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]))).toBe(true);
    const decoded = decodeQr(file);
    if (decoded) expect(decoded, "independent QR decoder").toEqual([c.qrUrl]);

    // 9-10. scan: the client's details open without login; empty fields are hidden
    const v1 = await scanAsVisitor(browser, c.qrUrl);
    await expect(v1.page).toHaveURL(/\/p\/meera-krishnan-[^?]+\?src=qr/);
    await expect(v1.page.getByRole("heading", { name })).toBeVisible();
    await expect(v1.page.getByText("Managing Director", { exact: true })).toBeVisible();
    const actions = v1.page.getByRole("navigation", { name: "Contact actions" });
    await expect(actions.getByRole("link", { name: /Call Now/ })).toHaveAttribute("href", "tel:+919849011223");
    await expect(actions.getByRole("link", { name: /Send Email/ })).toHaveAttribute("href", "mailto:meera@lotus-interiors.example");
    await expect(actions.getByRole("link", { name: /Get Directions/ })).toHaveAttribute("href", /google\.com\/maps\/search/);
    await expect(v1.page.getByRole("link", { name: /sign in/i })).toHaveCount(0);
    await v1.page.screenshot({ path: path.join(OUT, "client-public-page-mobile.png"), fullPage: true });

    // 11. update -> the ORIGINAL QR opens the updated details
    await box(page, "Designation").fill("Principal Designer");
    await page.getByRole("button", { name: "Save changes" }).click();
    await page.getByRole("button", { name: "Publish changes" }).click();
    await expect(page.getByText("Saved changes are not published yet")).toHaveCount(0);
    expect((await page.locator("dt:has-text('QR resolver URL') + dd").filter({ visible: true }).innerText()).trim()).toBe(c.qrUrl);
    const v2 = await scanAsVisitor(browser, c.qrUrl);
    await expect(v2.page.getByText("Principal Designer", { exact: true })).toBeVisible();
    await expect(v2.page.getByText("Managing Director")).toHaveCount(0);
    await v1.ctx.close();
    await v2.ctx.close();

    // stored: card images, OCR text, reviewed details
    const admin = await session(ADMIN.email);
    const saved = await admin.json<{ designation: string; whatsapp: string; ocr_text: string; card_front_asset_id: string; card_back_asset_id: string }>(
      admin.get(`/admin/identities/${c.id}`));
    expect(saved.designation).toBe("Principal Designer");
    expect(saved.whatsapp).toBe("+91 98490 11223");
    expect(saved.ocr_text).toContain("Meera Krishnan");
    expect(saved.card_front_asset_id && saved.card_back_asset_id).toBeTruthy();

    // Manage Clients: search finds the record
    await page.getByRole("link", { name: "Manage Clients" }).first().click();
    await page.getByRole("searchbox", { name: "Search" }).fill(name);
    await expect(page.getByRole("link", { name, exact: true })).toBeVisible();
  });

  test("client 2 (different card design) and a photographed gold-on-black card", async ({ page, browser }) => {
    test.setTimeout(300_000);
    await loginStaff(page, ADMIN.email, ADMIN.password);
    // synthetic phone photo of a gold-on-black card (fictional): OCR fills name, designation, company; its printed QR
    // is shown separately
    await uploadAndRead(page, path.join(CARDS, "kiran-desai-photo-front.png"), path.join(CARDS, "kiran-desai-photo-back.png"));
    await expect(box(page, "Full name")).toHaveValue("Kiran Desai");
    await expect(box(page, "Designation")).toHaveValue("Founder & CEO");
    await expect(box(page, "Company name")).toHaveValue("Example Studio LLP");
    await expect(box(page, "Mobile number")).toHaveValue("");
    await expect(page.getByText("QR code found on the uploaded card")).toBeVisible();
    await expect(page.getByText("https://cards.example.org/k7Qx")).toBeVisible();
    await expect(box(page, "Additional information")).toHaveValue("");
    await page.getByRole("button", { name: "Start over" }).click();

    // second client: white-on-navy card, front only
    const suffix = unique("x").slice(-5);
    await page.goto("/admin");
    await uploadAndRead(page, path.join(CARDS, "nimbus-cloud-front.png"));
    await expect(box(page, "Full name")).toHaveValue("Arjun Mehta");
    await expect(box(page, "Designation")).toHaveValue("Senior Software Engineer");
    await expect(box(page, "Company name")).toHaveValue("Nimbus Cloud Technologies");
    const name = `Arjun Mehta ${suffix}`;
    await box(page, "Full name").fill(name);
    const c = await saveAndPublish(page);
    const v = await scanAsVisitor(browser, c.qrUrl);
    await expect(v.page.getByRole("heading", { name })).toBeVisible();
    await expect(v.page.getByText("Nimbus Cloud Technologies").first()).toBeVisible();
    await v.ctx.close();
  });

  test("physical visiting card: preview, PNG downloads, both sides, print; update keeps the QR; second client", async ({ page, browser, context }) => {
    test.setTimeout(300_000);
    mkdirSync(OUT, { recursive: true });
    const save = async (label: string) => {
      const [dl] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: label }).click()]);
      const file = path.join(OUT, dl.suggestedFilename());
      await dl.saveAs(file);
      return { file, name: dl.suggestedFilename(), buf: readFileSync(file) };
    };
    await loginStaff(page, ADMIN.email, ADMIN.password);
    // client 1: from an uploaded card through OCR
    await uploadAndRead(page, path.join(CARDS, "lotus-interiors-front.png"), path.join(CARDS, "lotus-interiors-back.png"));
    const name = `Meera Krishnan ${unique("x").slice(-5)}`;
    await box(page, "Full name").fill(name);
    const card = page.getByRole("region", { name: "Physical visiting card" });
    await page.getByRole("button", { name: "Save client" }).click();
    await expect(page.getByText("Publish the client first: the card uses the published details.")).toBeVisible();
    const c = await saveAndPublishSaved(page);

    // 6. preview front and back
    await card.getByRole("button", { name: "Preview Visiting Card" }).click();
    await expect(card.getByRole("img", { name: `Front of ${name}'s visiting card` })).toBeVisible();
    await expect(card.getByRole("img", { name: `Back of ${name}'s visiting card` })).toBeVisible();
    await expect(card.getByText(`QR on the back decoded by an independent reader: ${c.qrUrl}`)).toBeVisible();
    await expect(card.getByText("1012 × 638 px per side at 300 DPI.")).toBeVisible();

    // 7-10. downloads: genuine PNGs, CR80 at 300 DPI, black to the edges; the back decodes to the client's own link
    const front = await save("Download Front (PNG)");
    const back = await save("Download Back (PNG)");
    for (const f of [front, back]) {
      expect(f.buf.subarray(0, 8).equals(Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]))).toBe(true);
      expect(f.name).toMatch(/-visiting-card-(front|back)\.png$/);
      expect(pngSize(f.buf)).toEqual([1012, 638]);
      const info = cardInfo(f.file);
      if (info) expect([info.size, info.dpi, info.corners]).toEqual([[1012, 638], [300, 300], ["#0b0b0c"]]);
    }
    const backInfo = cardInfo(back.file);
    if (backInfo) expect(backInfo.qr, "QR decoded from the downloaded back").toEqual([c.qrUrl]);
    if (backInfo) expect(cardInfo(front.file)!.qr).toEqual([]); // no QR on the front
    const both = await save("Download Both Cards");
    expect(both.name).toMatch(/-visiting-card\.zip$/);
    expect(both.buf.subarray(0, 2).toString()).toBe("PK");
    const v = await scanAsVisitor(browser, c.qrUrl);
    await expect(v.page.getByRole("heading", { name })).toBeVisible();
    await v.ctx.close();

    // 11. print view in a new tab: the browser's print dialog opens; pages are exactly the card size
    await context.addInitScript(() => {
      (window as unknown as { __prints: number }).__prints = 0;
      window.print = () => { (window as unknown as { __prints: number }).__prints++; };
    });
    const [pp] = await Promise.all([context.waitForEvent("page"), card.getByRole("link", { name: /Print Visiting Card/ }).click()]);
    await expect(pp.getByRole("heading", { name: "Print Visiting Card" })).toBeVisible();
    await expect.poll(() => pp.evaluate(() => (window as unknown as { __prints: number }).__prints), { timeout: 60_000 }).toBe(1);
    await expect(pp.getByRole("img", { name: "Front of the visiting card" })).toBeVisible();
    const pdfPages = async () => {
      const pdf = (await pp.pdf({ preferCSSPageSize: true, printBackground: true })).toString("latin1");
      const boxes = [...pdf.matchAll(/\/MediaBox\s*\[\s*0 0 ([\d.]+) ([\d.]+)\s*\]/g)].map((m) => [Number(m[1]), Number(m[2])]);
      return boxes;
    };
    let pages = await pdfPages();
    expect(pages.length).toBe(2);
    for (const [w, h] of pages) { // 85.60 x 53.98 mm = 242.65 x 153.01 pt
      expect(Math.abs(w - 242.65)).toBeLessThan(1);
      expect(Math.abs(h - 153.01)).toBeLessThan(1);
    }
    await pp.emulateMedia({ media: "print" });
    await pp.screenshot({ path: path.join(OUT, "print-media.png"), fullPage: true });
    await pp.emulateMedia({ media: null }); // back to defaults (page.pdf() then uses print styles again)
    await pp.getByLabel("Back only").check();
    pages = await pdfPages();
    expect(pages.length).toBe(1);
    await pp.getByRole("button", { name: "Print", exact: true }).click();
    expect(await pp.evaluate(() => (window as unknown as { __prints: number }).__prints)).toBe(2);
    await pp.close();

    // 12. update -> the card follows the published details; the QR identity is unchanged
    await box(page, "Designation").fill("Principal Designer");
    await page.getByRole("button", { name: "Save changes" }).click();
    await page.getByRole("button", { name: "Publish changes" }).click();
    await expect(page.getByText("Saved changes are not published yet")).toHaveCount(0);
    const admin = await session(ADMIN.email);
    const chk = await admin.json<{ front_text: string[]; back_text: string[]; qr: { status: string; expected: string } }>(
      admin.get(`/admin/identities/${c.id}/visiting-card/check`));
    expect(chk.front_text).toEqual([name, "Principal Designer", "Lotus Interiors Pvt Ltd"]);
    expect(chk.back_text).toEqual(["powered by", "Sofzenix"]); // bottom-left lockup on every back
    expect(chk.qr).toMatchObject({ status: "pass", expected: c.qrUrl });
    const back2 = await save("Download Back (PNG)");
    const again = cardInfo(back2.file);
    if (again) expect(again.qr).toEqual([c.qrUrl]);

    // 13. a second client (entered manually, long company name): its own card and QR
    await page.getByRole("link", { name: "Upload Visiting Card" }).first().click();
    await page.getByRole("button", { name: "Enter details manually" }).click();
    const name2 = `Venkata Lakshmi Narasimha ${unique("x").slice(-5)}`;
    await box(page, "Full name").fill(name2);
    await box(page, "Designation").fill("Chief Executive Officer");
    await box(page, "Company name").fill("Sri Venkateswara Infrastructure and Engineering Solutions Private Limited");
    await page.getByRole("button", { name: "Save client" }).click();
    const c2 = await saveAndPublishSaved(page);
    expect(c2.qrUrl).not.toBe(c.qrUrl);
    const chk2 = await admin.json<{ warnings: string[]; front_text: string[] }>(admin.get(`/admin/identities/${c2.id}/visiting-card/check`));
    expect(chk2.warnings).toEqual([]); // nothing shortened
    expect(chk2.front_text[2]).toBe("Sri Venkateswara Infrastructure and Engineering Solutions Private Limited");
    const back3 = await save("Download Back (PNG)");
    const info3 = cardInfo(back3.file);
    if (info3) expect(info3.qr).toEqual([c2.qrUrl]);
  });

  test("manual entry without OCR", async ({ page }) => {
    await loginStaff(page, ADMIN.email, ADMIN.password);
    await page.getByRole("link", { name: "Upload Visiting Card" }).first().click();
    await page.getByRole("button", { name: "Enter details manually" }).click();
    await expect(page.getByRole("heading", { name: "Review client details" })).toBeVisible();
    await expect(box(page, "Full name")).toHaveValue("");
    await box(page, "Full name").fill(`Manual ${unique("Entry").slice(-5)}`);
    await page.getByRole("button", { name: "Save client" }).click();
    await expect(page.getByText("Saved in the database.").filter({ visible: true })).toBeVisible();
  });

  test("homepage: company logo and company QR in the hero, information boxes below (desktop and mobile)", async ({ page, browser }) => {
    mkdirSync(OUT, { recursive: true });
    const COMPANY_QR = "https://www.sofzenix.com/"; // decoded from references/company-branding/sofzenix-company-qr.webp.png
    const check = async (p: Page, label: string) => {
      await p.goto("/");
      // left side unchanged
      await expect(p.getByText("Sofzenix Smart Digital Identity", { exact: true })).toBeVisible();
      const h1 = p.getByRole("heading", { level: 1, name: "Digital visiting cards with a QR code." });
      await expect(h1).toBeVisible();
      await expect(p.getByText(/Scan a Sofzenix QR code or open a client.s link/)).toBeVisible();
      const signIn = p.getByRole("main").getByRole("link", { name: "Administrator sign in" });
      await expect(signIn).toBeVisible();
      // branding container with the two original (recoloured) images, both loaded
      const brand = p.getByRole("group", { name: "Sofzenix IT Solutions" });
      const logo = brand.getByRole("img", { name: "Sofzenix IT Solutions logo" });
      const qr = brand.getByRole("img", { name: /Sofzenix company QR code/ });
      for (const img of [logo, qr]) {
        await expect(img).toBeVisible();
        expect(await img.evaluate((e: HTMLImageElement) => e.complete && e.naturalWidth > 0)).toBe(true);
      }
      expect(await qr.evaluate((e: HTMLImageElement) => e.currentSrc)).toMatch(/\/branding\/sofzenix-company-qr-gold\.png$/);
      // the three information boxes, below the hero
      const info = p.getByRole("region", { name: "About the platform" });
      for (const t of ["Digital visiting cards", "Stable QR codes", "Managed by Sofzenix"])
        await expect(info.getByText(t, { exact: true })).toBeVisible();
      const [bh, bs, bb, bl, bq, bi] = await Promise.all([h1, signIn, brand, logo, qr, info].map(async (l) => (await l.boundingBox())!));
      expect(bl.y + bl.height).toBeLessThanOrEqual(bq.y); // logo above the QR
      expect(bi.y).toBeGreaterThanOrEqual(bb.y + bb.height); // info boxes below the branding container
      expect(bi.y).toBeGreaterThanOrEqual(bs.y + bs.height);
      expect(bq.width).toBeGreaterThanOrEqual(200); // comfortable to scan from a screen
      expect(await p.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
      // independent decode of the QR as the browser renders it
      const shot = path.join(OUT, `homepage-company-qr-${label}.png`);
      await qr.screenshot({ path: shot });
      const info2 = cardInfo(shot);
      if (info2) expect(info2.qr).toEqual([COMPANY_QR]);
      await p.screenshot({ path: path.join(OUT, `homepage-${label}.png`), fullPage: true });
      return { bh, bs, bb, bi };
    };
    // desktop: text left, branding container right, boxes in one row below
    await page.setViewportSize({ width: 1366, height: 900 });
    const d = await check(page, "desktop");
    expect(d.bb.x).toBeGreaterThan(d.bh.x + d.bh.width - 1);
    expect(Math.abs((d.bb.y + d.bb.height / 2) - (d.bh.y + d.bh.height / 2))).toBeLessThan(250); // same row
    // mobile: heading, description, sign in, then branding, then the boxes
    const ctx = await browser.newContext({ ...devices["Pixel 7"], baseURL: BASE });
    const m = await check(await ctx.newPage(), "mobile");
    expect(m.bb.y).toBeGreaterThanOrEqual(m.bs.y + m.bs.height);
    await ctx.close();
    // administrator sign-in still works from the homepage
    await page.getByRole("main").getByRole("link", { name: "Administrator sign in" }).click();
    await expect(page).toHaveURL(/\/login/);
  });

  test("administrator sign-in: email + password straight to the dashboard, no code step; logout; protected pages", async ({ page }) => {
    // not signed in: admin pages send visitors to the sign-in page, admin APIs refuse
    await page.context().clearCookies();
    await page.goto("/admin");
    await expect(page).toHaveURL(/\/login/);
    expect((await page.request.get("/api/v1/admin/identities")).status()).toBe(401);
    // wrong password
    await page.locator("#email").fill(ADMIN.email);
    await page.locator("#password").fill(ADMIN.password + "-wrong");
    await page.getByRole("button", { name: "Sign in" }).click();
    await expect(page.getByText("Invalid email or password")).toBeVisible();
    // correct password: dashboard directly, no verification-code screen
    await page.locator("#password").fill(ADMIN.password);
    await page.getByRole("button", { name: "Sign in" }).click();
    await expect(page).toHaveURL(/\/admin(\?|$)/);
    await expect(page.getByRole("heading", { name: "Dashboard" })).toBeVisible();
    for (const label of ["Clients", "Published", "Active QR codes", "QR scans, last 30 days"])
      await expect(page.getByText(label, { exact: true }).filter({ visible: true }).first()).toBeVisible();
    await expect(page.getByText(/Authentication code|authenticator|two-factor|verification code/i)).toHaveCount(0);
    await expect(page.getByText(/Temporary address/)).toHaveCount(0); // orange banner removed
    // Settings: password and sessions only
    await page.goto("/admin/settings");
    await expect(page.getByRole("heading", { name: "Change password" }).or(page.getByText("Change password", { exact: true })).first()).toBeVisible();
    await expect(page.getByText(/two-factor|authenticator/i)).toHaveCount(0);
    await expect(page.getByText("At least 12 characters, with letters and numbers.")).toBeVisible();
    // logout ends the session
    await page.getByRole("navigation", { name: "Sofzenix navigation" }).first().getByRole("button", { name: "Logout" }).click();
    await expect(page).toHaveURL(/\/(login)?(\?|$)/);
    expect((await page.request.get("/api/v1/admin/identities")).status()).toBe(401);
    await page.goto("/admin/clients");
    await expect(page).toHaveURL(/\/login/);
  });

  test("removed features: commerce, sign-up, customer area, staff accounts, resumes", async ({ page, request }) => {
    for (const p of ["/pricing", "/register", "/company", "/printing", "/dashboard", "/dashboard/orders", "/admin/orders",
      "/admin/payments", "/admin/users", "/admin/resumes"]) {
      const res = await page.goto(p);
      expect(res?.status(), p).toBe(404);
    }
    for (const p of ["/api/v1/products", "/api/v1/orders"]) expect((await request.get(p)).status(), p).toBe(404);
    expect((await request.post("/api/v1/auth/register", { data: {} })).status()).toBe(404);
    const health = await (await request.get("/api/v1/health")).json();
    expect(health.features).toEqual({ commerce: false, public_signup: false });
    await page.goto("/");
    await expect(page.getByRole("link", { name: "Administrator sign in" }).first()).toBeVisible();
    await expect(page.getByRole("link", { name: /Get started|Pricing/ })).toHaveCount(0);
  });
});
