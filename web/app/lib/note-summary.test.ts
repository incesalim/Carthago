import { describe, expect, it } from "vitest";
import { depositProfile, relatedLending } from "./note-summary";

describe("depositProfile", () => {
  const m = {
    dep_total: 1000, dep_demand: 385, dep_m1: 100, dep_m1_3: 300, dep_m3_12: 150, dep_y1_plus: 65,
    ins_saving_covered: 411, ins_saving_exceeding: 589,
  };
  it("turns buckets into shares of total deposits", () => {
    const r = depositProfile("GARAN", "2026Q3", m)!;
    expect(r.demand).toBeCloseTo(38.5, 6);
    expect(r.withinMonth).toBeCloseTo(48.5, 6);
    expect(r.demand + r.upTo1m + r.m1to3 + r.m3to12 + r.over1y).toBeCloseTo(100, 6);
    expect(r.insured).toBeCloseTo(41.1, 6);
  });
  it("leaves insured null when the insurance note was not printed", () => {
    const dep = Object.fromEntries(Object.entries(m).filter(([k]) => !k.startsWith("ins_")));
    expect(depositProfile("X", "2026Q3", dep)!.insured).toBeNull();
  });
  it("needs a positive total", () => {
    expect(depositProfile("X", "2026Q3", { dep_demand: 5 })).toBeNull();
    expect(depositProfile("X", "2026Q3", { dep_total: 0 })).toBeNull();
  });
});

describe("relatedLending", () => {
  const m = {
    rg_loans_cash: 93_410, rg_loans_noncash: 19_740,
    rg_loans_cash_associates_subsidiaries: 80_000, rg_loans_cash_shareholders: 3_410, rg_loans_cash_other_risk_group: 10_000,
  };
  it("measures cash loans against the loan book and all risk-group loans against capital", () => {
    const r = relatedLending("GARAN", "2026Q3", m, 2_851_571, 400_000)!;
    expect(r.pctLoans).toBeCloseTo((93_410 / 2_851_571) * 100, 6);
    expect(r.pctCapital).toBeCloseTo(((93_410 + 19_740) / 400_000) * 100, 6);
    expect(r.subsidiaries).toBe(80_000);
  });
  it("keeps missing denominators and parties null, never zero", () => {
    const r = relatedLending("X", "2026Q3", { rg_loans_cash: 5 }, null, 0)!;
    expect(r.pctLoans).toBeNull();
    expect(r.pctCapital).toBeNull();
    expect(r.nonCash).toBeNull();
    expect(r.shareholders).toBeNull();
  });
  it("returns null when the filing printed no risk-group loans", () => {
    expect(relatedLending("X", "2026Q3", { rg_deposits: 4 }, 100, 100)).toBeNull();
  });
});
