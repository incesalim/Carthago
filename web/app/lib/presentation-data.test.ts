import { describe, expect, it } from "vitest";
import { analyseAt, type FrontSeries } from "./front-data";
import { GROUPS, headline, MEASURES, pct, type GroupId, type Pt } from "./findings";
import { buildDeckModel, deckMeasureIds, DECK_CHAPTERS, selectChapters } from "./presentation-data";
import { buildDeckHtml } from "./presentation-deck";

// Two years of monthly and weekly points per group; values differ by measure
// and group so a crossed wire shows up as a wrong number.
const MONTHS = Array.from({ length: 30 }, (_, i) => `${2024 + Math.floor((i + 4) / 12)}-${String(((i + 4) % 12) + 1).padStart(2, "0")}`); // 2024-05 … 2026-10
const WEEKS = Array.from({ length: 140 }, (_, i) => new Date(Date.UTC(2024, 3, 5) + i * 7 * 86_400_000).toISOString().slice(0, 10)); // to Dec 2026

function fixture(): FrontSeries {
  const by: FrontSeries["by"] = {};
  deckMeasureIds().forEach((id, k) => {
    const m = MEASURES[id];
    const out: Partial<Record<GroupId, Pt[]>> = {};
    GROUPS.forEach((g, gi) => {
      if (m.excludes?.includes(g)) { out[g] = (m.freq === "W" ? WEEKS : MONTHS).map((period) => ({ period, value: null })); return; }
      out[g] = (m.freq === "W" ? WEEKS : MONTHS).map((period, i) => ({ period, value: 10 + k + gi * 0.7 + i * 0.05 }));
    });
    by[id] = out;
  });
  return { by, cpiAvg: MONTHS.map((period, i) => ({ period, value: 40 - i * 0.3 })), months: MONTHS, latest: MONTHS.at(-1)! };
}

describe("deck model", () => {
  const fs = fixture();
  const model = buildDeckModel(fs, fs.latest!, "tr");

  it("prints the home page's analysis for every measure, at the same view month", () => {
    for (const a of [...model.summary, ...model.score, ...model.chapters.flatMap((c) => [c.lead, ...c.others])]) {
      const home = analyseAt(fs, a.m.id, fs.latest, "yoy");
      expect(a.last).toEqual(home.last);
      expect(a.yoy).toEqual(home.yoy);
      expect(headline(a, "tr").text).toBe(headline(home, "tr").text);
    }
  });

  it("names the weekly bulletin date the weekly figures stand on", () => {
    expect(model.month).toBe("2026-10");
    expect(model.week).toBe(WEEKS.at(-1));
    expect(model.summary.find((a) => a.m.id === "credit")?.last?.period).toBe(WEEKS.at(-1));
  });

  it("cuts weekly figures at a historical month", () => {
    const past = buildDeckModel(fs, "2025-06", "en");
    expect(past.latest).toBe(false);
    expect(past.week?.slice(0, 7)).toBe("2025-06");
  });

  it("orders chapters as the site's sector menu and folds old tab slugs", () => {
    expect(DECK_CHAPTERS.map((c) => c.id)).toEqual(["credit", "funding", "asset-quality", "capital", "profitability"]);
    expect(selectChapters("liquidity,capital,deposits,nope").map((c) => c.id)).toEqual(["funding", "capital"]);
  });
});

describe("deck html", () => {
  const fs = fixture();
  const opts = { origin: "https://carthago.app", generatedAt: "2026-12-19" };

  it("carries the same figure on the summary and in the chapter, with its date", () => {
    const html = buildDeckHtml(buildDeckModel(fs, fs.latest!, "tr"), opts);
    const credit = analyseAt(fs, "credit", fs.latest, "yoy");
    const fig = pct(credit.last!.value, 1, "tr");
    expect(html.split(fig).length - 1).toBeGreaterThanOrEqual(3); // summary, scorecard, chapter
    expect(html).toContain("Haftalık bülten");
    expect(html).toContain('lang="tr"');
    expect(html).not.toMatch(/BDDK · Sector Analytics|Georgia|[^-]serif/);
  });

  it("prints a missing value as a dash, never as zero", () => {
    const html = buildDeckHtml(buildDeckModel(fs, fs.latest!, "en"), opts);
    // Development & investment banks take no deposits: the scorecard's deposit row ends in a dash.
    const row = html.split("<tr>").find((r) => r.includes("Deposit growth"))!;
    expect(row.trim().endsWith('<td><span class="v">—</span></td></tr>')).toBe(true);
    expect(row).not.toMatch(/>0\.0%</);
  });

  it("is a print-sized document of nine slides: cover, findings, scorecard, five chapters, sources", () => {
    const html = buildDeckHtml(buildDeckModel(fs, fs.latest!, "en"), opts);
    expect(html.startsWith("<!doctype html>")).toBe(true);
    expect(html).toContain("@page { size: 1280px 720px; margin: 0; }");
    expect(html.match(/<section class="slide/g)?.length).toBe(9);
    expect(html).toContain("01 · Credit");
    expect(html).toContain("05 · Profitability");
  });

  it("escapes a caller-supplied title", () => {
    const html = buildDeckHtml(buildDeckModel(fs, fs.latest!, "en"), { ...opts, title: "<script>alert(1)</script>" });
    expect(html).toContain("&lt;script&gt;alert(1)&lt;/script&gt;");
    expect(html).not.toContain("<script>alert(1)</script>");
  });

  it("fires the print dialog only when asked", () => {
    const m = buildDeckModel(fs, fs.latest!, "tr");
    expect(buildDeckHtml(m, { ...opts, autoPrint: true })).toContain('addEventListener("load"');
    expect(buildDeckHtml(m, opts)).not.toContain('addEventListener("load"');
  });

  it("renders a placeholder when the database holds no month", () => {
    expect(buildDeckHtml(null, opts, "en")).toContain("No data yet.");
  });
});
