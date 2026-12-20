import { describe, expect, it } from "vitest";
import type { PlRow } from "./audit";
import { basisSeries, basisSpan, derivePlRows } from "./pl-basis";

const row = (item_order: number, hierarchy: string, amount: number | null): PlRow => ({
  item_order,
  hierarchy,
  item_name: hierarchy,
  footnote: null,
  amount,
});

// Ziraat-like YTD figures (₺ thousands), 2025Q3 … 2026Q3.
const ytd: Record<string, Record<string, number>> = {
  "2025Q3": { "I.": 1031373, "XXV.": 120000 },
  "2025Q4": { "I.": 1442812, "XXV.": 167800 },
  "2026Q1": { "I.": 409651, "XXV.": 43500 },
  "2026Q2": { "I.": 858788, "XXV.": 74200 },
  "2026Q3": { "I.": 1357322, "XXV.": 124500 },
};
const rowsByPeriod: Record<string, PlRow[]> = Object.fromEntries(
  Object.entries(ytd).map(([p, m]) => [p, Object.entries(m).map(([h, v], i) => row(i, h, v))]),
);

describe("derivePlRows", () => {
  it("de-cumulates a quarter alone and leaves Q1 as filed", () => {
    const q3 = derivePlRows(rowsByPeriod, "2026Q3", "q")!;
    expect(q3.find((r) => r.hierarchy === "I.")!.amount).toBe(1357322 - 858788);
    const q1 = derivePlRows(rowsByPeriod, "2026Q1", "q")!;
    expect(q1.find((r) => r.hierarchy === "XXV.")!.amount).toBe(43500);
  });

  it("sums the four single quarters of a year to the filed full year", () => {
    const quarters = ["2026Q1", "2026Q2", "2026Q3"].map(
      (p) => derivePlRows(rowsByPeriod, p, "q")!.find((r) => r.hierarchy === "I.")!.amount!,
    );
    expect(quarters.reduce((a, b) => a + b, 0)).toBe(ytd["2026Q3"]["I."]);
  });

  it("builds the last twelve months from YTD + prior full year − prior YTD", () => {
    const ttm = derivePlRows(rowsByPeriod, "2026Q3", "ttm")!;
    expect(ttm.find((r) => r.hierarchy === "I.")!.amount).toBe(1357322 + 1442812 - 1031373);
  });

  it("keeps the larger of duplicated codes (a footnote stray beside the real line)", () => {
    const withStray: Record<string, PlRow[]> = {
      ...rowsByPeriod,
      "2026Q3": [...rowsByPeriod["2026Q3"], row(9, "I.", 1000)],
    };
    const q3 = derivePlRows(withStray, "2026Q3", "q")!;
    expect(q3.filter((r) => r.hierarchy === "I.")).toHaveLength(1);
    expect(q3.find((r) => r.hierarchy === "I.")!.amount).toBe(1357322 - 858788);
  });

  it("returns null for a code missing from a leg instead of inventing zero", () => {
    const gap: Record<string, PlRow[]> = {
      ...rowsByPeriod,
      "2026Q2": rowsByPeriod["2026Q2"].filter((r) => r.hierarchy !== "XXV."),
    };
    const q3 = derivePlRows(gap, "2026Q3", "q")!;
    expect(q3.find((r) => r.hierarchy === "XXV.")!.amount).toBeNull();
  });

  it("returns null when a needed period was not filed", () => {
    expect(derivePlRows(rowsByPeriod, "2025Q3", "q")).toBeNull();
  });
});

describe("basisSeries", () => {
  it("re-reads a YTD series per period, null where a leg is missing", () => {
    const s = new Map(Object.entries(ytd).map(([p, m]) => [p, m["I."]] as [string, number]));
    const q = basisSeries(s, "q");
    expect(q.get("2026Q2")).toBe(858788 - 409651);
    expect(q.get("2025Q3")).toBeNull();
    expect(basisSeries(s, "ytd")).toBe(s);
  });
});

describe("basisSpan", () => {
  it("names the months each basis covers", () => {
    expect(basisSpan("2026Q3", "q")).toEqual({ fromMonth: 7, fromYear: 2026, toMonth: 9, toYear: 2026 });
    expect(basisSpan("2026Q3", "ytd")).toEqual({ fromMonth: 1, fromYear: 2026, toMonth: 9, toYear: 2026 });
    expect(basisSpan("2026Q3", "ttm")).toEqual({ fromMonth: 10, fromYear: 2025, toMonth: 9, toYear: 2026 });
  });
});
