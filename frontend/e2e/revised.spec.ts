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

/** Add Client opens the manual form directly (the card upload + OCR step was retired on 2026-12-17). */
async function addClient(page: Page) {
  await page.getByRole("link", { name: "Add Client" }).first().click();
  await expect(page.getByRole("heading", { name: "Add Client" })).toBeVisible();
  await expect(box(page, "Full name")).toHaveValue("");
  await expect(page.getByRole("button", { name: /Read details from card|Enter details manually|Choose (front|back) PNG/ })).toHaveCount(0);
}

/** The details of the fictional "Lotus Interiors" sample card, typed in as the administrator would. */
async function fillLotus(page: Page, name: string) {
  await box(page, "Full name").fill(name);
  await box(page, "Designation").fill("Managing Director");
  await box(page, "Company name").fill("Lotus Interiors Pvt Ltd");
  await box(page, "Mobile number").fill("+91 98490 11223");
  await box(page, "Email address").fill("meera@lotus-interiors.example");
  await box(page, "Website").fill("https://www.lotus-interiors.example");
  await box(page, "Office address").fill("Plot 42, Road No. 36, Jubilee Hills, Hyderabad 500033");
}

/** After choosing a photo file: the crop editor opens on the whole photo; apply it as positioned. */
async function applyPhoto(page: Page) {
  const dlg = page.getByTestId("photo-crop-dialog");
  await expect(dlg).toBeVisible();
  await expect(dlg.getByTestId("photo-crop-preview").locator("img")).toBeVisible();
  await dlg.getByRole("button", { name: "Apply photo" }).click();
  await expect(dlg).toHaveCount(0);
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

test.describe("final client scope: Add Client, links and QR codes", () => {
  test("client 1: Add Client form, save, QR, scan, update; the original QR keeps working", async ({ page, browser }) => {
    test.setTimeout(300_000);
    mkdirSync(OUT, { recursive: true });
    const suffix = unique("x").slice(-5);
    await loginStaff(page, ADMIN.email, ADMIN.password);
    await expect(page).toHaveURL(/\/admin/);
    const nav = page.getByRole("navigation", { name: "Sofzenix navigation" }).first();
    for (const item of ["Dashboard", "Add Client", "Manage Clients", "QR Codes", "Settings", /^Customer Submissions/])
      await expect(nav.getByRole("link", { name: item, exact: true })).toBeVisible();
    await expect(nav.getByRole("button", { name: "Logout" })).toBeVisible();
    await expect(nav.getByRole("link", { name: /Staff|Orders|Payments|resume/i })).toHaveCount(0);

    // Add Client: the manual form opens directly, with no card upload or OCR step
    await expect(nav.getByRole("link", { name: "Upload Visiting Card" })).toHaveCount(0);
    await addClient(page);
    await expect(page.getByText(/Card front|Card back|OCR/)).toHaveCount(0);
    const name = `Meera Krishnan ${suffix}`;
    await fillLotus(page, name);
    await page.getByRole("button", { name: "Same as mobile" }).click();

    // 5-7. save -> stored, unique link and QR
    const c = await saveAndPublish(page);
    expect(c.qrUrl).toMatch(/\/q\/[A-Za-z0-9_-]{16,}$/);
    expect(c.publicUrl).toMatch(/\/p\/meera-krishnan-/);
    await expect(page.getByRole("img", { name: `QR code for ${name}` })).toBeVisible();
    await expect(page.getByRole("img", { name: /uploaded earlier/ })).toHaveCount(0);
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

    // stored: the entered details; no card images
    const admin = await session(ADMIN.email);
    const saved = await admin.json<{ designation: string; whatsapp: string; ocr_text: string; card_front_asset_id: string; card_back_asset_id: string }>(
      admin.get(`/admin/identities/${c.id}`));
    expect(saved.designation).toBe("Principal Designer");
    expect(saved.whatsapp).toBe("+91 98490 11223");
    expect(saved.card_front_asset_id).toBeNull();
    expect(saved.card_back_asset_id).toBeNull();

    // Manage Clients: search finds the record
    await page.getByRole("link", { name: "Manage Clients" }).first().click();
    await page.getByRole("searchbox", { name: "Search" }).fill(name);
    await expect(page.getByRole("link", { name, exact: true })).toBeVisible();
  });

  test("retired card upload: the old address opens Add Client and the API refuses card images and OCR", async ({ page, browser }) => {
    test.setTimeout(180_000);
    await loginStaff(page, ADMIN.email, ADMIN.password);
    await page.goto("/admin/upload");
    await expect(page).toHaveURL(/\/admin\/clients\/new$/);
    await expect(page.getByRole("heading", { name: "Add Client" })).toBeVisible();
    const admin = await session(ADMIN.email);
    const png = readFileSync(path.join(CARDS, "nimbus-cloud-front.png"));
    const up = await admin.ctx.post("/api/v1/admin/identities/card-images", {
      headers: { "X-CSRF-Token": admin.cookies.find((c) => c.name === "sfx_csrf")?.value ?? "" },
      multipart: { side: "front", file: { name: "card.png", mimeType: "image/png", buffer: png } } });
    expect(up.status()).toBe(404);
    expect((await admin.post("/admin/identities/extract", { front_asset_id: "00000000-0000-0000-0000-000000000000" })).status()).toBe(404);
    // a client entered by hand gets its own link and QR, which opens without login
    const name = `Arjun Mehta ${unique("x").slice(-5)}`;
    await addClient(page);
    await box(page, "Full name").fill(name);
    await box(page, "Designation").fill("Senior Software Engineer");
    await box(page, "Company name").fill("Nimbus Cloud Technologies");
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
    // client 1: entered with Add Client
    await addClient(page);
    const name = `Meera Krishnan ${unique("x").slice(-5)}`;
    await fillLotus(page, name);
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
    await addClient(page);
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

  test("optional profile photo: none, add, replace, remove; the original QR and the physical card never change", async ({ page, browser }) => {
    test.setTimeout(300_000);
    const SHOTS = path.join(__dirname, "..", "..", "docs", "screenshots");
    mkdirSync(OUT, { recursive: true });
    mkdirSync(SHOTS, { recursive: true });
    const FIX = path.join(__dirname, "fixtures"); // synthetic abstract portraits, no real person
    const download = async (label: string) => {
      const [dl] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: label }).click()]);
      const file = path.join(OUT, `photo-${dl.suggestedFilename()}`);
      await dl.saveAs(file);
      return readFileSync(file);
    };
    const physical = async () => ({ front: await download("Download Front (PNG)"), back: await download("Download Back (PNG)") });
    const identity = async () => ({
      url: page.url().split("?")[0],
      qr: (await page.locator("dt:has-text('QR resolver URL') + dd").filter({ visible: true }).innerText()).trim(),
      link: (await page.locator("dt:has-text('Public profile URL') + dd").filter({ visible: true }).innerText()).trim(),
    });
    const saveAndPublishChanges = async () => {
      await page.getByRole("button", { name: "Save changes" }).click();
      await expect(page.getByText("Saved changes are not published yet")).toBeVisible();
      await page.getByRole("button", { name: "Publish changes" }).click();
      await expect(page.getByText("Saved changes are not published yet")).toHaveCount(0);
    };
    /** Scan the ORIGINAL QR as a phone (no account); returns the visible photo locator (or null) and closes nothing. */
    const visit = async (qrUrl: string, shot?: string, desktop = false) => {
      const ctx = await browser.newContext({ ...(desktop ? devices["Desktop Chrome"] : devices["Pixel 7"]), baseURL: BASE });
      const v = await ctx.newPage();
      await v.goto(new URL(qrUrl).pathname);
      await expect(v.getByRole("heading", { name, level: 1 })).toBeVisible();
      await expect(v.getByRole("link", { name: /Save Contact|Add to contacts|vCard/i }).first()).toBeVisible();
      const img = v.getByTestId("profile-photo");
      if (shot) await v.screenshot({ path: path.join(SHOTS, shot), fullPage: true });
      return { ctx, v, img };
    };

    await loginStaff(page, ADMIN.email, ADMIN.password);
    await addClient(page);
    const name = `Nandini Rao ${unique("x").slice(-5)}`;
    await box(page, "Full name").fill(name);
    await box(page, "Designation").fill("Chief Architect");
    await box(page, "Company name").fill("Banyan Design Studio");
    await box(page, "Mobile number").fill("+91 90000 22222");
    await box(page, "Email address").fill("nandini@example.com");
    await box(page, "Website").fill("https://example.com");
    // the client-specific company logo upload is replaced by the optional profile photo
    await expect(page.getByText("Profile photo (optional)")).toBeVisible();
    await expect(page.getByText("Upload a personal photograph to display on the client's digital profile when someone scans their QR code.")).toBeVisible();
    await expect(page.getByText("Company logo (optional)")).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Upload photo" })).toBeVisible();
    // validation messages before anything is sent
    const input = page.getByLabel("Profile photo", { exact: true }).filter({ visible: true });
    await input.setInputFiles({ name: "drawing.svg", mimeType: "image/svg+xml", buffer: Buffer.from("<svg/>") });
    await expect(page.getByText("Unsupported file type. Please upload a PNG, JPG or JPEG photograph.")).toBeVisible();
    await input.setInputFiles({ name: "huge.jpg", mimeType: "image/jpeg", buffer: Buffer.alloc(5 * 1024 * 1024 + 10, 0xff) });
    await expect(page.getByText("The photograph is larger than 5 MB. Please choose a smaller file.")).toBeVisible();
    await input.setInputFiles({ name: "broken.jpg", mimeType: "image/jpeg", buffer: JPEG_HEADER }); // the server checks the content
    await expect(page.getByText(/not a valid image or is damaged/)).toBeVisible();

    // Scenario B: saved and published without a photo
    await page.getByRole("button", { name: "Save client" }).click();
    const c = await saveAndPublishSaved(page);
    const id0 = await identity();
    const card0 = await physical();
    let s = await visit(c.qrUrl, "profile-photo-none-mobile.png");
    await expect(s.img).toHaveCount(0); // no photo, no placeholder, no empty frame
    await expect(s.v.locator("img[alt^='Photo of']")).toHaveCount(0);
    await s.ctx.close();

    // add a photo (JPG): preview, save -> still private, publish -> visible on the ORIGINAL QR
    await input.setInputFiles(path.join(FIX, "synthetic-portrait-a.jpg"));
    await applyPhoto(page);
    await expect(page.getByText("Photo added. Save to keep it.")).toBeVisible();
    await expect(page.getByRole("img", { name: "Profile photo preview" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Replace photo" })).toBeVisible();
    await page.screenshot({ path: path.join(SHOTS, "profile-photo-admin-preview.png"), fullPage: true });
    await page.getByRole("button", { name: "Save changes" }).click();
    await expect(page.getByText("Saved changes are not published yet")).toBeVisible();
    s = await visit(c.qrUrl);
    await expect(s.img).toHaveCount(0); // unpublished change stays private
    await s.ctx.close();
    await page.getByRole("button", { name: "Publish changes" }).click();
    await expect(page.getByText("Saved changes are not published yet")).toHaveCount(0);
    for (const desktop of [false, true]) {
      s = await visit(c.qrUrl, `profile-photo-${desktop ? "desktop" : "mobile"}.png`, desktop);
      await expect(s.img).toBeVisible();
      await expect.poll(() => s.img.evaluate((e: HTMLImageElement) => e.complete ? e.naturalWidth : 0)).toBeGreaterThan(0);
      expect(await s.img.evaluate((e) => getComputedStyle(e).objectFit)).toBe("cover"); // cropped, never stretched
      const pb = (await s.img.boundingBox())!;
      const hb = (await s.v.getByRole("heading", { name, level: 1 }).boundingBox())!;
      const sec = (await s.v.locator("section").first().boundingBox())!;
      expect(Math.abs(pb.width - pb.height)).toBeLessThan(1); // circle
      expect(pb.width).toBeGreaterThanOrEqual(desktop ? 140 : 108);
      expect(pb.y + pb.height).toBeLessThanOrEqual(hb.y); // above the name
      expect(Math.abs(pb.x + pb.width / 2 - (sec.x + sec.width / 2))).toBeLessThan(2); // horizontally centred
      await s.ctx.close();
    }
    const firstSrc = await (async () => { const x = await visit(c.qrUrl); const src = await x.img.getAttribute("src"); await x.ctx.close(); return src; })();

    // replace (PNG)
    await input.setInputFiles(path.join(FIX, "synthetic-portrait-b.png"));
    await applyPhoto(page);
    await expect(page.getByText("Photo replaced. Save to keep it.")).toBeVisible();
    await saveAndPublishChanges();
    s = await visit(c.qrUrl);
    await expect(s.img).toBeVisible();
    expect((await s.img.getAttribute("src"))!.split("?")[0]).not.toBe(firstSrc!.split("?")[0]);
    await s.ctx.close();

    // remove
    await page.getByRole("button", { name: "Remove photo" }).click();
    await expect(page.getByRole("button", { name: "Upload photo" })).toBeVisible();
    await saveAndPublishChanges();
    s = await visit(c.qrUrl);
    await expect(s.img).toHaveCount(0);
    await expect(s.v.getByText("Chief Architect").first()).toBeVisible();
    await s.ctx.close();

    // the same client, link, QR address and QR image; physical card identical byte for byte
    expect(await identity()).toEqual(id0);
    const card1 = await physical();
    expect(card1.front.equals(card0.front), "front PNG unchanged").toBe(true);
    expect(card1.back.equals(card0.back), "back PNG unchanged").toBe(true);
    const qr = decodeQr(path.join(OUT, `photo-${c.publicUrl.split("/p/")[1]}-visiting-card-back.png`));
    if (qr) expect(qr).toEqual([c.qrUrl]);
  });

  test("optional company brochure with and without a photo: add, preview, view, download, replace, remove; QR and card unchanged", async ({ page, browser }) => {
    test.setTimeout(300_000);
    const SHOTS = path.join(__dirname, "..", "..", "docs", "screenshots");
    mkdirSync(OUT, { recursive: true });
    mkdirSync(SHOTS, { recursive: true });
    const FIX = path.join(__dirname, "fixtures"); // synthetic brochures and portraits, fictional company
    const PDF = path.join(FIX, "synthetic-brochure.pdf");
    const FLYER = path.join(FIX, "synthetic-brochure-flyer.png");
    const download = async (label: string) => {
      const [dl] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: label }).click()]);
      const file = path.join(OUT, `brochure-${dl.suggestedFilename()}`);
      await dl.saveAs(file);
      return readFileSync(file);
    };
    const physical = async () => ({ front: await download("Download Front (PNG)"), back: await download("Download Back (PNG)") });
    const identity = async () => ({
      url: page.url().split("?")[0],
      qr: (await page.locator("dt:has-text('QR resolver URL') + dd").filter({ visible: true }).innerText()).trim(),
      link: (await page.locator("dt:has-text('Public profile URL') + dd").filter({ visible: true }).innerText()).trim(),
    });
    const saveChanges = async () => {
      await page.getByRole("button", { name: "Save changes" }).click();
      await expect(page.getByText("Saved changes are not published yet")).toBeVisible();
    };
    const publishChanges = async () => {
      await page.getByRole("button", { name: "Publish changes" }).click();
      await expect(page.getByText("Saved changes are not published yet")).toHaveCount(0);
    };
    /** Scan the ORIGINAL QR as a visitor (no account). */
    const visit = async (qrUrl: string, shot?: string, desktop = false) => {
      const ctx = await browser.newContext({ ...(desktop ? devices["Desktop Chrome"] : devices["Pixel 7"]), baseURL: BASE, acceptDownloads: true });
      const v = await ctx.newPage();
      await v.goto(new URL(qrUrl).pathname);
      await expect(v.getByRole("heading", { name, level: 1 })).toBeVisible();
      await expect(v.getByRole("link", { name: /Save Contact/i }).first()).toBeVisible();
      if (shot) await v.screenshot({ path: path.join(SHOTS, shot), fullPage: true });
      return { ctx, v, section: v.getByTestId("brochure-section"), photo: v.getByTestId("profile-photo") };
    };

    await loginStaff(page, ADMIN.email, ADMIN.password);
    await addClient(page);
    const name = `Kavya Iyer ${unique("x").slice(-5)}`;
    await box(page, "Full name").fill(name);
    await box(page, "Designation").fill("Founder");
    await box(page, "Company name").fill("Banyan Design Studio");
    await box(page, "Mobile number").fill("+91 90000 33333");
    await box(page, "Email address").fill("kavya@example.com");
    await expect(page.getByText("Company brochure (optional)")).toBeVisible();
    await expect(page.getByText("Upload a company brochure to allow visitors to view or download information about the company and its services when they scan the client's QR code.")).toBeVisible();
    await expect(page.getByText(/PDF, PNG, JPG or JPEG, up to 2 MB/)).toBeVisible();
    const input = page.getByLabel("Company brochure", { exact: true }).filter({ visible: true });
    await input.setInputFiles({ name: "logo.svg", mimeType: "image/svg+xml", buffer: Buffer.from("<svg/>") });
    await expect(page.getByText("Unsupported file type. Please upload the brochure as a PDF, PNG, JPG or JPEG file.")).toBeVisible();
    await input.setInputFiles({ name: "big.pdf", mimeType: "application/pdf", buffer: Buffer.alloc(2 * 1024 * 1024 + 10, 0x25) });
    await expect(page.getByText("The brochure is larger than 2 MB. Please upload a smaller file.")).toBeVisible();
    await input.setInputFiles({ name: "broken.pdf", mimeType: "application/pdf", buffer: Buffer.from("%PDF-1.7\ngarbage\n%%EOF\n") });
    await expect(page.getByText(/This PDF is damaged or is not a valid PDF file/)).toBeVisible();

    // Scenario C: brochure, no photo. Uploaded while creating the client.
    await input.setInputFiles(PDF);
    await expect(page.getByText("Brochure uploaded. Save to keep it.")).toBeVisible();
    await expect(page.getByTestId("brochure-file")).toContainText("synthetic-brochure.pdf");
    await expect(page.getByTestId("brochure-file")).toContainText(/PDF · \d+ KB/);
    const preview = page.getByRole("link", { name: /Preview brochure/ });
    const pr = await page.request.get((await preview.getAttribute("href"))!);
    expect(pr.headers()["content-type"]).toBe("application/pdf");
    expect(Buffer.from(await pr.body()).equals(readFileSync(PDF))).toBe(true);
    await page.getByRole("button", { name: "Save client" }).click();
    const c = await saveAndPublishSaved(page);
    const id0 = await identity();
    const card0 = await physical();
    await page.getByText("Company brochure (optional)").filter({ visible: true }).scrollIntoViewIfNeeded();
    await page.screenshot({ path: path.join(SHOTS, "brochure-admin-section.png") });
    let s = await visit(c.qrUrl, "brochure-c-no-photo-mobile.png");
    await expect(s.section).toBeVisible();
    await expect(s.photo).toHaveCount(0);
    await expect(s.section.getByRole("heading", { name: "Company Brochure" })).toBeVisible();
    await expect(s.section.getByText("Explore our company, products and services.")).toBeVisible();
    const view = s.section.getByRole("link", { name: /View Brochure/ });
    expect(await view.getAttribute("target")).toBe("_blank");
    const vr = await s.v.request.get((await view.getAttribute("href"))!);
    expect(vr.headers()["content-type"]).toBe("application/pdf");
    expect(vr.headers()["content-disposition"]).toMatch(/^inline; filename="synthetic-brochure.pdf"/);
    const [dl] = await Promise.all([s.v.waitForEvent("download"), s.section.getByRole("link", { name: /Download Brochure/ }).click()]);
    expect(dl.suggestedFilename()).toBe("synthetic-brochure.pdf");
    const saved = path.join(OUT, "brochure-visitor-download.pdf");
    await dl.saveAs(saved);
    expect(readFileSync(saved).equals(readFileSync(PDF)), "original bytes").toBe(true);
    const navBox = (await s.v.getByRole("navigation", { name: "Contact actions" }).boundingBox())!;
    expect((await s.section.boundingBox())!.y).toBeGreaterThan(navBox.y); // below the contact links
    await s.ctx.close();

    // Scenario A: add a photo as well
    await page.getByLabel("Profile photo", { exact: true }).filter({ visible: true }).setInputFiles(path.join(FIX, "synthetic-portrait-a.jpg"));
    await applyPhoto(page);
    await expect(page.getByText("Photo added. Save to keep it.")).toBeVisible();
    await saveChanges();
    await publishChanges();
    for (const desktop of [false, true]) {
      s = await visit(c.qrUrl, `brochure-a-photo-and-brochure-${desktop ? "desktop" : "mobile"}.png`, desktop);
      await expect(s.photo).toBeVisible();
      await expect(s.section).toBeVisible();
      await s.ctx.close();
    }

    // replace with a PNG flyer: saved but unpublished -> visitors still get the PDF
    await input.setInputFiles(FLYER);
    await expect(page.getByText("Brochure replaced. Save to keep it.")).toBeVisible();
    await expect(page.getByTestId("brochure-file")).toContainText("PNG image");
    await saveChanges();
    s = await visit(c.qrUrl);
    await expect(s.section).toContainText("synthetic-brochure.pdf");
    const oldLink = (await s.section.getByRole("link", { name: /View Brochure/ }).getAttribute("href"))!;
    await s.ctx.close();
    await publishChanges();
    s = await visit(c.qrUrl);
    await expect(s.section).toContainText("synthetic-brochure-flyer.png");
    const ir = await s.v.request.get((await s.section.getByRole("link", { name: /View Brochure/ }).getAttribute("href"))!);
    expect(ir.headers()["content-type"]).toBe("image/png");
    expect((await s.v.request.get(oldLink)).status()).toBe(404); // only the latest published brochure
    await s.ctx.close();

    // Scenario B: remove the brochure (photo stays)
    await page.getByRole("button", { name: "Remove brochure" }).click();
    await expect(page.getByRole("button", { name: "Upload brochure" })).toBeVisible();
    await saveChanges();
    await publishChanges();
    s = await visit(c.qrUrl, "brochure-b-photo-only-mobile.png");
    await expect(s.photo).toBeVisible();
    await expect(s.section).toHaveCount(0); // no empty section, no placeholder
    await s.ctx.close();

    // Scenario D: neither
    await page.getByRole("button", { name: "Remove photo" }).click();
    await saveChanges();
    await publishChanges();
    s = await visit(c.qrUrl, "brochure-d-neither-mobile.png");
    await expect(s.photo).toHaveCount(0);
    await expect(s.section).toHaveCount(0);
    await expect(s.v.getByText("Founder").first()).toBeVisible();
    await s.ctx.close();

    // the same client, link and QR; physical card identical byte for byte
    expect(await identity()).toEqual(id0);
    const card1 = await physical();
    expect(card1.front.equals(card0.front), "front PNG unchanged").toBe(true);
    expect(card1.back.equals(card0.back), "back PNG unchanged").toBe(true);
    const qr = decodeQr(path.join(OUT, `brochure-${c.publicUrl.split("/p/")[1]}-visiting-card-back.png`));
    if (qr) expect(qr).toEqual([c.qrUrl]);
  });

  test("Add Client: only a name is needed", async ({ page }) => {
    await loginStaff(page, ADMIN.email, ADMIN.password);
    await addClient(page);
    await expect(box(page, "Full name")).toHaveValue("");
    await box(page, "Full name").fill(`Manual ${unique("Entry").slice(-5)}`);
    await page.getByRole("button", { name: "Save client" }).click();
    await expect(page.getByText("Saved in the database.").filter({ visible: true })).toBeVisible();
  });

  test("homepage: original company logo and company QR in the About section (desktop and mobile)", async ({ page, browser }) => {
    mkdirSync(OUT, { recursive: true });
    const COMPANY_QR = "https://www.sofzenix.com/"; // decoded from references/company-branding/sofzenix-company-qr.webp.png
    const check = async (p: Page, label: string) => {
      await p.goto("/#about");
      await expect(p.getByRole("heading", { level: 1 })).toHaveCount(1);
      const brand = p.getByRole("main").getByRole("group", { name: "Sofzenix IT Solutions" });
      const logo = brand.getByRole("img", { name: "Sofzenix IT Solutions logo" });
      const qr = brand.getByRole("img", { name: /Sofzenix company QR code/ });
      await qr.scrollIntoViewIfNeeded();
      for (const img of [logo, qr]) {
        await expect(img).toBeVisible();
        await expect.poll(() => img.evaluate((e: HTMLImageElement) => e.complete && e.naturalWidth > 0)).toBe(true);
      }
      expect(await qr.evaluate((e: HTMLImageElement) => e.currentSrc)).toMatch(/\/branding\/sofzenix-company-qr-gold\.png$/);
      const [bl, bq] = await Promise.all([logo, qr].map(async (l) => (await l.boundingBox())!));
      expect(bl.y + bl.height).toBeLessThanOrEqual(bq.y); // logo above the QR
      expect(bq.width).toBeGreaterThanOrEqual(200); // comfortable to scan from a screen
      expect(await p.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
      // independent decode of the QR as the browser renders it
      const shot = path.join(OUT, `homepage-company-qr-${label}.png`);
      await qr.screenshot({ path: shot });
      const info = cardInfo(shot);
      if (info) expect(info.qr).toEqual([COMPANY_QR]);
    };
    await page.setViewportSize({ width: 1366, height: 900 });
    await check(page, "desktop");
    const ctx = await browser.newContext({ ...devices["Pixel 7"], baseURL: BASE });
    await check(await ctx.newPage(), "mobile");
    await ctx.close();
    // administrator sign-in still works from the homepage
    await page.getByRole("banner").getByRole("link", { name: "Admin Sign In" }).click();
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
    await expect(page.getByRole("link", { name: "Admin Sign In" }).first()).toBeVisible();
    await expect(page.getByRole("link", { name: /Get started|Pricing/ })).toHaveCount(0);
  });
});
