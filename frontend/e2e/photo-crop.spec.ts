/**
 * Manual profile photo cropping (client request 2026-12-17), in the real browser against the real API:
 * the editor opens on the WHOLE photo (nothing cut automatically), zoom / fit / reset / drag (mouse and touch), cancel
 * keeps the current photo, apply + save + publish shows on the public profile exactly what the preview showed, the
 * hair at the top edge survives and the original background is kept. Photos are synthetic (no real person).
 */
import path from "node:path";

import { expect, type Page, test } from "@playwright/test";

import { ADMIN, loginStaff, unique } from "./helpers";

const FIX = path.join(__dirname, "fixtures");
const box = (page: Page, name: string) => page.getByRole("textbox", { name, exact: true });

/** Decode an image in the page and report: size, first row with "hair" on the centre column, corner alpha, a sample
 * pixel and a SHA-256 of the file bytes. */
async function analyse(page: Page, url: string, sample: [number, number]) {
  return page.evaluate(async ([u, sx, sy]) => {
    const bytes = await (await fetch(u as string)).arrayBuffer();
    const hash = Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256", bytes))).map((b) => b.toString(16).padStart(2, "0")).join("");
    const img = new Image();
    img.src = URL.createObjectURL(new Blob([bytes]));
    await img.decode();
    const c = document.createElement("canvas");
    c.width = img.naturalWidth;
    c.height = img.naturalHeight;
    const g = c.getContext("2d")!;
    g.drawImage(img, 0, 0);
    const d = g.getImageData(0, 0, c.width, c.height).data;
    const px = (x: number, y: number) => Array.from(d.slice((y * c.width + x) * 4, (y * c.width + x) * 4 + 4));
    let hairTop = -1;
    for (let y = 0; y < c.height; y++) {
      const [r, gg, b, a] = px(Math.floor(c.width / 2), y);
      if (a > 200 && r + gg + b < 150) { hairTop = y; break; }
    }
    // opaque pixels per colour family: blue backdrop, white backdrop, sky, grass
    const fam = { blue: 0, white: 0, sky: 0, grass: 0 };
    for (let i = 0; i < d.length; i += 4) {
      if (d[i + 3] < 250) continue;
      const [r, gg, b] = [d[i], d[i + 1], d[i + 2]];
      if (Math.abs(r - 36) < 14 && Math.abs(gg - 92) < 14 && Math.abs(b - 196) < 14) fam.blue++;
      else if (r > 240 && gg > 240 && b > 238) fam.white++;
      else if (b > 220 && b > r + 50 && gg > 160) fam.sky++;
      else if (gg > r + 30 && gg > b + 30) fam.grass++;
    }
    return { w: c.width, h: c.height, hairTop, cornerAlpha: px(2, 2)[3], sample: px(sx as number, sy as number), fam, hash };
  }, [url, sample[0], sample[1]] as const);
}

async function newClient(page: Page) {
  await loginStaff(page, ADMIN.email, ADMIN.password);
  await page.getByRole("link", { name: "Add Client" }).first().click();
  await expect(page.getByRole("heading", { name: "Add Client" })).toBeVisible();
  const name = `Photo Test ${unique("x").slice(-5)}`;
  await box(page, "Full name").fill(name);
  return name;
}

const zoomValue = (page: Page) => page.getByTestId("photo-crop-dialog").getByRole("slider", { name: "Zoom" }).inputValue().then(Number);

test("photo editor: whole photo first, zoom, fit, reset, cancel, apply; published photo = preview; hair and background kept", async ({ page, browser }) => {
  test.setTimeout(240_000);
  await newClient(page);
  const input = page.getByLabel("Profile photo", { exact: true }).filter({ visible: true });
  await input.setInputFiles(path.join(FIX, "synthetic-portrait-blue-tall.jpg"));
  const dlg = page.getByTestId("photo-crop-dialog");
  await expect(dlg).toBeVisible();
  await expect(dlg.getByRole("img", { name: "Original photograph" })).toBeVisible();
  await expect(dlg.getByTestId("photo-crop-preview").locator("img")).toBeVisible();
  const fit = await zoomValue(page);
  expect(fit).toBeCloseTo(900 / Math.hypot(900, 1200), 2); // opens with the whole photo inside the circle
  await dlg.screenshot({ path: "e2e/test-results/photo-crop/editor-desktop.png" });

  // zoom in, fit whole photo, reset
  await dlg.getByRole("button", { name: "Zoom in" }).click();
  await dlg.getByRole("button", { name: "Zoom in" }).click();
  expect(await zoomValue(page)).toBeCloseTo(fit + 0.2, 2);
  await dlg.getByRole("button", { name: "Fit whole photo" }).click();
  expect(await zoomValue(page)).toBeCloseTo(fit, 2);
  await dlg.getByRole("button", { name: "Zoom in" }).click();
  await dlg.getByRole("button", { name: "Reset" }).click();
  expect(await zoomValue(page)).toBeCloseTo(fit, 2);

  // cancel: nothing is attached
  await dlg.getByRole("button", { name: "Cancel" }).click();
  await expect(dlg).toHaveCount(0);
  await expect(page.getByTestId("profile-photo-preview")).toHaveCount(0);

  // apply the whole photo
  await input.setInputFiles(path.join(FIX, "synthetic-portrait-blue-tall.jpg"));
  await expect(dlg).toBeVisible();
  await dlg.getByRole("button", { name: "Apply photo" }).click();
  await expect(page.getByText("Photo added. Save to keep it.")).toBeVisible();
  const preview = page.getByTestId("profile-photo-preview");
  const previewUrl = (await preview.getAttribute("src"))!;
  const a = await analyse(page, previewUrl, [180, 400]);
  expect([a.w, a.h]).toEqual([800, 800]);
  expect(a.hairTop, "the hair at the top edge is inside the photo, not cut").toBeGreaterThan(0);
  expect(a.cornerAlpha, "space around a fitted photo is transparent, not a new background").toBe(0);
  expect(a.fam.blue, "the blue background is kept, not removed or replaced").toBeGreaterThan(40_000);

  // save + publish: the public profile shows exactly the approved file
  await page.getByRole("button", { name: "Save client" }).click();
  await expect(page).toHaveURL(/\/admin\/identities\/[0-9a-f-]+\?created=1/);
  await page.getByRole("button", { name: "Publish", exact: true }).click();
  await expect(page.getByText("Published", { exact: true }).first()).toBeVisible();
  const publicUrl = (await page.locator("dt:has-text('Public profile URL') + dd").filter({ visible: true }).innerText()).trim();
  const visitor = await browser.newContext();
  const v = await visitor.newPage();
  await v.goto(new URL(publicUrl).pathname); // the path: in production the link carries the permanent domain
  const photo = v.getByTestId("profile-photo");
  await expect(photo).toBeVisible();
  const pub = await analyse(v, (await photo.getAttribute("src"))!, [180, 400]);
  expect(pub.hash, "published photo is byte-identical to the approved preview").toBe(a.hash);
  expect(await photo.evaluate((e) => getComputedStyle(e).objectFit)).toBe("cover"); // square file: nothing more is cut
  await v.screenshot({ path: "e2e/test-results/photo-crop/public-profile.png" });

  // reposition later: the editor reopens on the original at the saved position; zoom in, drag, apply
  await page.getByRole("button", { name: "Adjust photo" }).click();
  await expect(dlg).toBeVisible();
  for (let i = 0; i < 4; i++) await dlg.getByRole("button", { name: "Zoom in" }).click();
  const area = (await dlg.getByTestId("photo-crop-area").boundingBox())!;
  await page.mouse.move(area.x + area.width / 2, area.y + area.height / 2);
  await page.mouse.down();
  await page.mouse.move(area.x + area.width / 2, area.y + area.height / 2 + 40, { steps: 8 });
  await page.mouse.up();
  await dlg.getByRole("button", { name: "Apply photo" }).click();
  await expect(page.getByText("Photo adjusted. Save to keep it.")).toBeVisible();
  const adjusted = await analyse(page, (await preview.getAttribute("src"))!, [400, 400]);
  expect(adjusted.hash).not.toBe(a.hash);
  await page.getByRole("button", { name: "Save changes" }).click();
  await page.getByRole("button", { name: "Publish changes" }).click();
  await expect(page.getByText("Saved changes are not published yet")).toHaveCount(0);
  await v.reload();
  await expect(photo).toBeVisible();
  expect((await analyse(v, (await photo.getAttribute("src"))!, [400, 400])).hash).toBe(adjusted.hash);

  // replace with a landscape on white, cancel: the current photo stays
  await input.setInputFiles(path.join(FIX, "synthetic-landscape-white.jpg"));
  await expect(dlg).toBeVisible();
  await dlg.getByRole("button", { name: "Cancel" }).click();
  expect((await analyse(page, (await preview.getAttribute("src"))!, [400, 400])).hash).toBe(adjusted.hash);
  // replace and apply: white background kept
  await input.setInputFiles(path.join(FIX, "synthetic-landscape-white.jpg"));
  await dlg.getByRole("button", { name: "Apply photo" }).click();
  await expect(page.getByText("Photo replaced. Save to keep it.")).toBeVisible();
  const white = await analyse(page, (await preview.getAttribute("src"))!, [400, 230]);
  expect(white.fam.white, "the white background is kept").toBeGreaterThan(40_000);
  await visitor.close();
});

test("photo editor on a phone: touch drag moves the photo; square outdoor photo kept", async ({ browser }) => {
  test.setTimeout(180_000);
  const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true, deviceScaleFactor: 2 });
  const page = await ctx.newPage();
  await newClient(page);
  await page.getByLabel("Profile photo", { exact: true }).filter({ visible: true }).setInputFiles(path.join(FIX, "synthetic-square-outdoor.jpg"));
  const dlg = page.getByTestId("photo-crop-dialog");
  await expect(dlg).toBeVisible();
  const area = (await dlg.getByTestId("photo-crop-area").boundingBox())!;
  expect(area.width).toBeLessThanOrEqual(390);
  const img = dlg.getByTestId("photo-crop-preview").locator("img");
  const before = await img.getAttribute("style");
  const cdp = await ctx.newCDPSession(page);
  const cx = area.x + area.width / 2;
  const cy = area.y + area.height / 2;
  await cdp.send("Input.dispatchTouchEvent", { type: "touchStart", touchPoints: [{ x: cx, y: cy }] });
  for (let i = 1; i <= 8; i++) await cdp.send("Input.dispatchTouchEvent", { type: "touchMove", touchPoints: [{ x: cx + i * 5, y: cy + i * 4 }] });
  await cdp.send("Input.dispatchTouchEvent", { type: "touchEnd", touchPoints: [] });
  await expect.poll(() => img.getAttribute("style")).not.toBe(before);
  await page.screenshot({ path: "e2e/test-results/photo-crop/editor-mobile.png" });
  await dlg.getByRole("button", { name: "Apply photo" }).click();
  const p = await analyse(page, (await page.getByTestId("profile-photo-preview").getAttribute("src"))!, [200, 250]);
  expect(p.fam.sky, "sky kept").toBeGreaterThan(20_000);
  expect(p.fam.grass, "grass kept").toBeGreaterThan(5_000);
  await ctx.close();
});
