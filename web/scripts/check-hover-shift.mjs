// Hover-shift check: moves a real mouse across every interactive chart plot
// and table on live pages and fails if anything on the page moves.
//
// Why: a chart readout follows the pointer (date, value, change). When a
// longer text wrapped to a new line, the readout grew and the plot under it
// jumped, on many pages at once; one-off fixes kept missing cases (2026-12-19:
// 22-87px jumps on /credit, /funding, /liquidity, /deposits, 7px on bank
// pages). The kit now reserves room for the longest text (SteadyText); this
// check is what keeps that true.
//
//   node web/scripts/check-hover-shift.mjs [--base https://carthago.app]
//        [--viewport 1440x900] [--locale tr] [--steps 10] [path ...]
//
// Needs Playwright with Chromium (not a web/ dependency: in Actions it is
// installed in a scratch folder and found through NODE_PATH). Read-only GETs.
// Exit 1 when any element moves more than 1px while the pointer is on a plot
// or a table row.
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const { chromium } = require("playwright");

const DEFAULT_PATHS = [
  "/", "/credit", "/deposits", "/funding", "/liquidity", "/capital",
  "/asset-quality", "/profitability", "/rates", "/digital", "/banks/GARAN",
  "/economy", "/economy/inflation", "/ownership",
];

const args = process.argv.slice(2);
const opt = (name, fallback) => {
  const i = args.indexOf(name);
  if (i < 0) return fallback;
  const value = args[i + 1];
  args.splice(i, 2);
  return value;
};
const base = opt("--base", "https://carthago.app");
const [width, height] = opt("--viewport", "1440x900").split("x").map(Number);
const locale = opt("--locale", "tr");
const steps = Number(opt("--steps", "10"));
const paths = args.length ? args : DEFAULT_PATHS;
const TOLERANCE = 1;

const browser = await chromium.launch();
const context = await browser.newContext({ viewport: { width, height }, deviceScaleFactor: 1 });
await context.addCookies([{ name: "carthago-locale", value: locale, url: base }]);
const page = await context.newPage();
const failures = [];

for (const path of paths) {
  try {
    await page.goto(base + path, { waitUntil: "networkidle", timeout: 60_000 });
  } catch (error) {
    failures.push(`${path}: did not load (${String(error).slice(0, 100)})`);
    continue;
  }
  await page.waitForTimeout(800);
  // Plots are the elements that take the pointer (touch-action: pan-y, or the
  // front frame's focusable SVG); probes are everything whose position a
  // reader would notice moving.
  const found = await page.evaluate(() => {
    const plots = [...document.querySelectorAll("main div, main svg")].filter((el) => {
      const box = el.getBoundingClientRect();
      if (box.height <= 60 || box.width <= 60) return false;
      return getComputedStyle(el).touchAction === "pan-y"
        || (el.tagName === "svg" && el.getAttribute("role") === "img" && el.getAttribute("tabindex") === "0");
    });
    const outer = plots.filter((el) => !plots.some((other) => other !== el && other.contains(el)));
    outer.forEach((el, i) => el.setAttribute("data-hover-check", `plot-${i}`));
    const tables = [...document.querySelectorAll("main table")].filter((el) => el.getBoundingClientRect().height > 40);
    tables.forEach((el, i) => el.setAttribute("data-hover-check", `table-${i}`));
    const probes = document.querySelectorAll("main h2, main h3, main table, main svg.recharts-surface, main [data-chart-plot], main [data-hover-check], footer");
    probes.forEach((el, i) => el.setAttribute("data-hover-probe", String(i)));
    return { plots: outer.length, tables: tables.length };
  });
  const snapshot = () => page.evaluate(() => [...document.querySelectorAll("[data-hover-probe]")]
    .map((el) => { const box = el.getBoundingClientRect(); return [box.top + scrollY, box.height]; }));
  const label = (selector) => page.evaluate((selector) => {
    const el = document.querySelector(selector);
    const card = el.closest("section, article, [class*=card], [class*=Card]") ?? el.parentElement;
    return (card?.querySelector("h2, h3, h4")?.textContent ?? el.getAttribute("aria-label") ?? "").trim().slice(0, 60);
  }, selector);

  const sweep = async (selector, pointsFor) => {
    await page.mouse.move(1, 1);
    await page.evaluate((selector) => document.querySelector(selector).scrollIntoView({ block: "center" }), selector);
    let before = await snapshot();
    // Wait for the page to settle (lazy content, fonts) before measuring.
    for (let i = 0; i < 10; i++) {
      await page.waitForTimeout(150);
      const again = await snapshot();
      if (JSON.stringify(again) === JSON.stringify(before)) break;
      before = again;
    }
    let worst = 0;
    for (const [x, y] of await pointsFor(selector)) {
      await page.mouse.move(x, y);
      await page.waitForTimeout(25);
      const now = await snapshot();
      for (let i = 0; i < now.length; i++) {
        worst = Math.max(worst, Math.abs(now[i][0] - before[i][0]), Math.abs(now[i][1] - before[i][1]));
      }
    }
    await page.mouse.move(1, 1);
    return Math.round(worst * 10) / 10;
  };

  const acrossPlot = (selector) => page.evaluate(({ selector, steps }) => {
    const box = document.querySelector(selector).getBoundingClientRect();
    return Array.from({ length: steps + 1 }, (_, k) => [box.left + 2 + (box.width - 4) * k / steps, box.top + box.height / 2]);
  }, { selector, steps });
  const overRows = (selector) => page.evaluate((selector) => {
    const points = [];
    for (const row of [...document.querySelector(selector).querySelectorAll("tbody tr, thead th")].slice(0, 30)) {
      const box = row.getBoundingClientRect();
      if (box.height && box.top > 0 && box.bottom < innerHeight) {
        points.push([box.left + Math.min(box.width / 2, 200), box.top + box.height / 2], [box.left + 20, box.top + box.height / 2]);
      }
    }
    return points;
  }, selector);

  for (let i = 0; i < found.plots; i++) {
    const selector = `[data-hover-check="plot-${i}"]`;
    const moved = await sweep(selector, acrossPlot);
    if (moved > TOLERANCE) failures.push(`${path}: chart "${await label(selector)}" moves the page ${moved}px under the pointer`);
  }
  for (let i = 0; i < Math.min(found.tables, 4); i++) {
    const selector = `[data-hover-check="table-${i}"]`;
    const moved = await sweep(selector, overRows);
    if (moved > TOLERANCE) failures.push(`${path}: table "${await label(selector)}" moves the page ${moved}px under the pointer`);
  }
  console.log(`${path}: ${found.plots} charts, ${Math.min(found.tables, 4)} tables checked`);
}
await browser.close();

if (failures.length) {
  console.log(`\nhover shift: FAIL at ${width}x${height} (${locale})`);
  for (const failure of failures) console.log(`  - ${failure}`);
  process.exit(1);
}
console.log(`\nhover shift OK at ${width}x${height} (${locale}): nothing moves under the pointer`);
