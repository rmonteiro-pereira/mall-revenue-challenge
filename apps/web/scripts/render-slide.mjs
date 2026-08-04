// Rende slides/slide.html em slide.png (2x) e slide.pdf (16:9, 13,333in × 7,5in).
// Vive em apps/web para resolver o Playwright do node_modules daqui.
import { chromium } from "playwright";
import { fileURLToPath } from "node:url";
import path from "node:path";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", "..", "..");
const slideDir = path.join(root, "slides");

const browser = await chromium.launch();
const page = await browser.newPage({
  viewport: { width: 1280, height: 720 },
  deviceScaleFactor: 2,
});
await page.goto("file:///" + path.join(slideDir, "slide.html").replace(/\\/g, "/"), {
  waitUntil: "networkidle",
});
await page.locator(".slide").screenshot({ path: path.join(slideDir, "slide.png") });
await page.pdf({
  path: path.join(slideDir, "slide.pdf"),
  preferCSSPageSize: true,
  printBackground: true,
});
await browser.close();
console.log("slides/slide.png e slides/slide.pdf atualizados");
