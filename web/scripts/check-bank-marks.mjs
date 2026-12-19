// Bank-mark coverage check: every list of banks on the live site shows each
// bank's square mark (BankMark, data-bank-mark) beside its name.
//
// Why: marks are added list by list, and a new table that prints bank names
// without them is easy to miss (2026-12-19: logos were added to every list at
// once after Salim asked; this is what keeps a later list from going without).
//
//   node web/scripts/check-bank-marks.mjs [--base https://carthago.app]
//        [--viewport 1440x900] [--locale tr] [path ...]
//
// A "list" is three or more sibling rows (tr, li, option, button or link) that
// each print a bank's name or ticker. A row passes when it holds a
// [data-bank-mark]. Single mentions in prose, charts (svg), nav and selects are
// not lists and are ignored, as is anything under [data-bank-mark-skip] (a
// bank tag on a news headline is a label, not a row in a list of banks). Needs Playwright with Chromium (see
// check-hover-shift.mjs). Read-only GETs. Exit 1 when any list row lacks a mark.
import { createRequire } from "node:module";
import { readFileSync } from "node:fs";

const require = createRequire(import.meta.url);
const { chromium } = require("playwright");

const DEFAULT_PATHS = [
  "/", "/banks", "/cross-bank", "/capital", "/asset-quality", "/credit", "/deposits",
  "/funding", "/liquidity", "/profitability", "/rates", "/digital", "/ownership",
  "/actions", "/products", "/news", "/regulation", "/banks/GARAN",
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
const paths = args.length ? args : DEFAULT_PATHS;

// Names and tickers straight from the source of truth.
const src = readFileSync(new URL("../app/lib/bank_names.ts", import.meta.url), "utf8");
const block = src.split("export const BANK_NAMES")[1].split("};")[0];
const names = Object.fromEntries([...block.matchAll(/^\s+([A-Z]+): "([^"]+)"/gm)].map((m) => [m[1], m[2]]));
const labels = [...Object.keys(names), ...Object.values(names)];

const browser = await chromium.launch();
const context = await browser.newContext({ viewport: { width, height }, deviceScaleFactor: 1 });
await context.addCookies([{ name: "carthago-locale", value: locale, url: base }]);
const page = await context.newPage();
const failures = [];
let checked = 0;

for (const path of paths) {
  try {
    await page.goto(base + path, { waitUntil: "networkidle", timeout: 60_000 });
  } catch (error) {
    failures.push(`${path}: did not load (${String(error).slice(0, 100)})`);
    continue;
  }
  await page.waitForTimeout(800);
  const result = await page.evaluate((labels) => {
    const set = new Set(labels);
    const rows = new Set();
    // Walk text nodes, not leaf elements: once a mark sits beside a name, the
    // name is a bare text node inside an element that also holds the mark.
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    for (let node = walker.nextNode(); node; node = walker.nextNode()) {
      if (!set.has((node.textContent || "").trim())) continue;
      const el = node.parentElement;
      if (!el) continue;
      if (el.closest("nav, header, footer, svg, select, option, [role=dialog], [aria-hidden=true], [data-bank-mark-skip]")) continue;
      if (el.getBoundingClientRect().width === 0) continue;
      const row = el.closest("tr, li, [role=option]") || el.closest("button, a");
      if (row) rows.add(row);
    }
    // Group rows by parent; only three or more siblings make a list.
    const groups = new Map();
    for (const row of rows) {
      const key = row.parentElement;
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push(row);
    }
    let listRows = 0;
    const missing = [];
    for (const list of groups.values()) {
      if (list.length < 3) continue;
      for (const row of list) {
        listRows++;
        if (!row.querySelector("[data-bank-mark]")) {
          const section = row.closest("section, [id]");
          const heading = section?.querySelector("h2, h3")?.textContent?.trim();
          missing.push(`${(row.textContent || "").trim().slice(0, 40)} — in "${heading || section?.id || "?"}"`);
        }
      }
    }
    return { listRows, missing };
  }, labels);
  checked += result.listRows;
  if (result.missing.length) {
    failures.push(`${path}: ${result.missing.length} of ${result.listRows} bank rows without a mark, e.g.\n    ` +
      result.missing.slice(0, 4).join("\n    "));
  }
  console.log(`${path}: ${result.listRows} bank rows, ${result.missing.length} without a mark`);
}

await browser.close();
if (failures.length) {
  console.error(`\n${failures.length} page(s) with bank lists missing marks:\n` + failures.join("\n"));
  process.exit(1);
}
console.log(`\nAll ${checked} bank-list rows carry a mark.`);
