import { describe, expect, it } from "vitest";
import { formationForBank, formationRow, quarterOf, type FormationRow } from "./npl-formation";

const base = {
  bank_ticker: "GARAN",
  period: "2026Q3",
  additions: 89_600,
  collections: -25_600,
  writeOffs: -3_000,
  sold: 2_000,
  loans: 2_852_000,
  loansPriorYearEnd: 2_288_000,
};

describe("quarterOf", () => {
  it("reads the quarter, and refuses anything else", () => {
    expect(quarterOf("2026Q3")).toBe(3);
    expect(quarterOf("2026")).toBeNull();
  });
});

describe("formationRow", () => {
  it("annualises year-to-date additions over average loans", () => {
    const r = formationRow(base)!;
    const avg = (2_852_000 + 2_288_000) / 2;
    expect(r.rate).toBeCloseTo(((89_600 * 4) / 3 / avg) * 100, 6);
    expect(r.rate).toBeCloseTo(4.65, 2);
  });
  it("uses magnitudes for the reducing flows, whatever sign was filed", () => {
    const r = formationRow(base)!;
    expect(r.collections).toBe(25_600);
    expect(r.disposals).toBe(5_000);
    expect(r.collectedShare).toBeCloseTo((25_600 / 89_600) * 100, 6);
  });
  it("keeps undisclosed flows null, not zero", () => {
    const r = formationRow({ ...base, collections: null, writeOffs: null, sold: null })!;
    expect(r.collections).toBeNull();
    expect(r.netRate).toBeNull();
    expect(r.collectedShare).toBeNull();
    expect(r.disposals).toBeNull();
  });
  it("needs both ends of the loan book", () => {
    expect(formationRow({ ...base, loansPriorYearEnd: null })).toBeNull();
    expect(formationRow({ ...base, loans: 0 })).toBeNull();
    expect(formationRow({ ...base, additions: null })).toBeNull();
  });
  it("Q4 covers the full year, so it is not scaled", () => {
    const r = formationRow({ ...base, period: "2025Q4", additions: 40_000, loans: 2_000_000, loansPriorYearEnd: 2_000_000 })!;
    expect(r.rate).toBeCloseTo(2, 6);
  });
});

describe("formationForBank", () => {
  const row = (bank_ticker: string, period: string, rate: number) =>
    ({ bank_ticker, period, rate, netRate: null, collectedShare: null, additions: 1, collections: null, disposals: null }) as FormationRow;
  it("ranks the latest quarter, fastest first, among banks that filed it", () => {
    const rows = [row("A", "2026Q2", 9), row("A", "2026Q3", 3), row("B", "2026Q3", 5), row("C", "2026Q3", 1)];
    const r = formationForBank(rows, "A")!;
    expect(r.own.map((x) => x.period)).toEqual(["2026Q2", "2026Q3"]);
    expect(r.rank).toBe(2);
    expect(r.field).toBe(3);
  });
  it("returns null for a bank with no rows", () => {
    expect(formationForBank([row("A", "2026Q3", 3)], "Z")).toBeNull();
  });
});
