import { describe, expect, it } from "vitest";
import {
  addMonths, at, chartRows, constantPrices, lastPeriod, perSeries, quarterCpi, quarterDelta, realYoyAt, repeatsMonth, shareOf,
  shareSeries, sumSeries, toMonthly, trailing, windowTotals, yoyAt,
} from "./digital-math";
import { DIGITAL_MEASURES, DIGITAL_SPEC } from "./digital-measures";
import { analyseMacro, fmtChange, fmtValue, macroHeadline } from "./macro";

/** Published CPI (2025 = 100), the third quarters of 2025 and 2026. */
const cpi = new Map([
  ["2025-07", 100.421925], ["2025-08", 102.465761], ["2025-09", 105.780006],
  ["2026-07", 132.31], ["2026-08", 134.75], ["2026-09", 137.23],
]);
/** TBB, value of mobile transfers, ₺ billion. */
const transfers = [{ period: "2025-09", value: 31542.53 }, { period: "2026-09", value: 40152.74 }];

describe("periods and values", () => {
  it("shifts across a year end", () => {
    expect(addMonths("2026-01", -2)).toBe("2025-11");
    expect(addMonths("2025-12", 1)).toBe("2026-01");
  });
  it("takes the last period that has a value", () => {
    expect(lastPeriod([{ period: "2026-03", value: 1 }, { period: "2026-06", value: null }])).toBe("2026-03");
    expect(lastPeriod([])).toBeNull();
  });
  it("gives no comparison across a gap", () => {
    expect(yoyAt([{ period: "2025-06", value: 1 }, { period: "2026-09", value: 2 }], "2026-09")).toBeNull();
    expect(quarterDelta([{ period: "2026-03", value: 1 }, { period: "2026-09", value: 5 }]).map((p) => p.value)).toEqual([null, null]);
  });
  it("keeps a missing part missing instead of counting it as zero", () => {
    const a = [{ period: "2026-09", value: 3 }], b = [{ period: "2026-09", value: null }];
    expect(at(sumSeries(a, b), "2026-09")).toBeNull();
    expect(at(perSeries(a, b), "2026-09")).toBeNull();
    expect(shareOf(null, 5)).toBeNull();
  });
});

describe("inflation", () => {
  it("averages the quarter and needs all three months", () => {
    expect(quarterCpi(cpi, "2026-09")).toBeCloseTo(134.763, 2);
    expect(quarterCpi(cpi, "2026-10")).toBeNull();
  });
  it("turns 27% nominal growth into a real fall", () => {
    expect(yoyAt(transfers, "2026-09")).toBeCloseTo(27.3, 1);
    expect(realYoyAt(transfers, cpi, "2026-09")).toBeCloseTo(-2.8, 1);
  });
  it("leaves the base quarter alone when restating prices, and agrees with the real change", () => {
    const real = constantPrices(transfers, cpi, "2026-09");
    expect(at(real, "2026-09")).toBeCloseTo(40152.74, 2);
    expect((40152.74 / (at(real, "2025-09") as number) - 1) * 100).toBeCloseTo(realYoyAt(transfers, cpi, "2026-09") as number, 6);
  });
});

describe("customer acquisition", () => {
  const rows = (period: string, m: Record<string, number>) => Object.entries(m).map(([key, value]) => ({ period, key, value }));
  it("finds April 2022 repeating April 2023, and nothing in months that only share one figure", () => {
    const by = toMonthly([
      ...rows("2022-04", { branch: 747097, bulk: 128646, remote_rep: 687113, remote_courier: 125671, remote_application: 1552666 }),
      ...rows("2023-04", { branch: 747097, bulk: 128646, remote_rep: 687113, remote_courier: 126160, remote_application: 1552666 }),
      ...rows("2025-05", { branch: 1, remote_rep: 2088, bulk: 0 }), ...rows("2025-08", { branch: 2, remote_rep: 2088, bulk: 0 }),
    ]);
    expect(repeatsMonth(by, "2022-04", "2023-04")).toBe(true);
    expect(repeatsMonth(by, "2025-05", "2025-08")).toBe(false);
    expect(repeatsMonth(by, "2022-04", "2024-04")).toBe(false);
  });
  it("skips a window with a missing month", () => {
    const by = toMonthly([...rows("2026-01", { branch: 1 }), ...rows("2026-02", { branch: 1 }), ...rows("2026-04", { branch: 1 })]);
    expect(windowTotals(by, "2026-04", 3)).toBeNull();
    expect(trailing(by, ["branch"])).toEqual([]);
  });
  it("leaves bulk sign-ups out of the remote share", () => {
    const by = toMonthly(["2026-09", "2026-10", "2026-11"].flatMap((p) => rows(p, { branch: 40, remote_rep: 50, remote_courier: 10, bulk: 900 })));
    expect(shareSeries(trailing(by, ["remote_rep", "remote_courier"]), trailing(by, ["branch"]))).toEqual([{ period: "2026-11", value: 60 }]);
  });
});

describe("chart rows", () => {
  it("keys a quarter on its first month and drops nulls", () => {
    expect(chartRows([{ period: "2026-06", value: null }, { period: "2026-09", value: 4 }], "Q")).toEqual([{ period_date: "2026-07-01", value: 4 }]);
    expect(chartRows([{ period: "2026-11", value: 4 }], "M")).toEqual([{ period_date: "2026-11-01", value: 4 }]);
  });
});

describe("the page's measures", () => {
  it("defines every measure the frame lists, in both languages", () => {
    for (const id of DIGITAL_SPEC.measures) {
      const m = DIGITAL_MEASURES[id];
      expect(m?.id).toBe(id);
      for (const f of [m.label, m.metric, m.subj, m.note, m.def, m.source]) { expect(f.en).toBeTruthy(); expect(f.tr).toBeTruthy(); }
      expect(DIGITAL_SPEC.anchors?.[id]).toMatch(/^#/);
    }
  });
  it("prints a transaction count in millions with its change in percent", () => {
    expect(fmtValue(1964.31, "count", 0, "tr")).toBe("1.964 milyon");
    expect(fmtValue(1964.31, "count", 0, "en")).toBe("1,964 mn");
    expect(fmtChange(16.42, "count", 1, "tr")).toBe("+\u2060%16,4");
  });
  it("words a count's yearly change in percent", () => {
    const pts = [["2025Q3", 100], ["2025Q4", 130], ["2026Q1", 110], ["2026Q2", 120], ["2026Q3", 116.4]].map(([period, value]) => ({ period: period as string, value: value as number }));
    const a = analyseMacro(DIGITAL_MEASURES.transfers, pts);
    expect(a.chgYear).toBeCloseTo(16.4, 6);
    expect(macroHeadline(a, "tr").text).toBe("Mobil transfer sayısı bir yıl öncesine göre %16,4 daha yüksek");
  });
});
