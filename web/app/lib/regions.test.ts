import { describe, expect, it, vi } from "vitest";

vi.mock("./db", () => ({ cachedAll: vi.fn() }));

import {
  type ProvinceRow,
  classOf,
  concentrationSeries,
  impliedPopulation,
  measureValue,
  nationalValue,
  populationBreak,
  provinceValues,
  quantileBreaks,
  quarterName,
  yearEarlier,
} from "./regions";

const row = (over: Partial<ProvinceRow>): ProvinceRow => ({
  period: "2026-09",
  province_code: "06",
  province_name: "ANKARA",
  loans_total: 1_000,
  loans_npl: 30,
  deposits_total: 800,
  deposits_savings_fc: 200,
  deposits_other_fc: 100,
  gold_deposits_total: 40,
  branches: 10,
  population_per_branch: 5_000,
  loans_per_capita: 19.4, // performing loans only, as BDDK prints it
  deposits_per_capita: 16, // 800,000 TL ÷ 50,000 people
  ...over,
});

describe("province measures", () => {
  it("computes ratios from the row and keeps null apart from zero", () => {
    expect(measureValue("loan_deposit", row({}))).toBeCloseTo(125);
    expect(measureValue("npl_ratio", row({}))).toBeCloseTo(3);
    expect(measureValue("fx_share", row({}))).toBeCloseTo(37.5);
    expect(measureValue("gold_share", row({ gold_deposits_total: null }))).toBeNull();
    expect(measureValue("gold_share", row({ gold_deposits_total: 0 }))).toBe(0);
    expect(measureValue("loan_deposit", row({ deposits_total: 0 }))).toBeNull();
    expect(measureValue("fx_share", row({ deposits_savings_fc: null, deposits_other_fc: null }))).toBeNull();
  });

  it("puts all cash loans over BDDK's population, not its performing-only figure", () => {
    expect(impliedPopulation(row({}))).toBeCloseTo(50_000);
    expect(measureValue("loans_pc", row({}))).toBeCloseTo(20); // 1,000,000 TL ÷ 50,000
    expect(measureValue("loans_pc", row({ deposits_per_capita: null }))).toBeNull();
  });

  it("measures growth against the same province four quarters earlier", () => {
    expect(measureValue("loan_growth", row({}), row({ loans_total: 800 }))).toBeCloseTo(25);
    expect(measureValue("loan_growth", row({}), null)).toBeNull();
  });

  it("leaves branches abroad off the map but in the national loan/deposit sums", () => {
    const rows = [row({}), row({ province_code: "abroad", province_name: "YURT DIŞI", loans_total: 200, deposits_total: 0 })];
    expect(provinceValues("loan_deposit", rows, []).map((v) => v.code)).toEqual(["06"]);
    expect(nationalValue("loan_deposit", rows, [])).toBeCloseTo(150);
    expect(nationalValue("loans_pc", rows, [])).toBeCloseTo(20);
    expect(nationalValue("people_per_branch", rows, [])).toBeCloseTo(5_000);
  });
});

describe("classes", () => {
  it("splits into equal-count groups and places values", () => {
    const b = quantileBreaks([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, null]);
    expect(b).toHaveLength(4);
    expect(classOf(1, b)).toBe(0);
    expect(classOf(10, b)).toBe(4);
    expect(classOf(null, b)).toBeNull();
    expect(quantileBreaks([1, 2, null])).toEqual([]);
  });
});

describe("three big cities", () => {
  it("shares the national total and leaves the rest null when a city is missing", () => {
    const s = concentrationSeries([
      { period: "2026-09", ist: 50, ank: 20, izm: 10, all: 200 },
      { period: "2026-06", ist: 50, ank: null, izm: 10, all: 200 },
      { period: "2026-03", ist: 1, ank: 1, izm: 1, all: null },
    ]);
    const at = (p: string, c: string) => s.find((r) => r.period === p && r.bank_type_code === c)?.value;
    expect(at("2026-09", "IST")).toBeCloseTo(25);
    expect(at("2026-09", "REST")).toBeCloseTo(60);
    expect(at("2026-06", "ANK")).toBeNull();
    expect(at("2026-06", "REST")).toBeNull();
    expect(s.some((r) => r.period === "2026-03")).toBe(false);
  });
});

describe("population base", () => {
  it("flags a quarter whose base falls more than 10% below an earlier one", () => {
    const pops = [85.28e6, 85.37e6, 67.74e6].map((population) => ({ population }));
    expect(populationBreak(pops)).toEqual({ population: 67.74e6, earlier: 85.37e6 });
  });

  it("does not flag normal growth, a recovered base or missing data", () => {
    expect(populationBreak([80e6, 82e6, 83e6].map((population) => ({ population })))).toBeNull();
    expect(populationBreak([85.37e6, 67.74e6, 86.09e6].map((population) => ({ population })))).toBeNull();
    expect(populationBreak([{ population: 85e6 }, { population: null }])).toBeNull();
    expect(populationBreak([])).toBeNull();
  });
});

describe("periods", () => {
  it("names quarters and steps back a year", () => {
    expect(quarterName("2026-09")).toBe("Q3 2026");
    expect(quarterName("2007-12")).toBe("Q4 2007");
    expect(quarterName(null)).toBe("—");
    expect(yearEarlier("2026-03")).toBe("2025-03");
  });
});
