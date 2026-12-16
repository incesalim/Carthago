import { describe, expect, it } from "vitest";
import { pivotSectorTrend, sectorCadence, sectorLatestValues, sectorTimeTicks, sectorValuesAt, sectorPaletteIndex, sectorSeriesCodes, sectorTrendScale } from "./sector-trend";

describe("sector-chart observation contract", () => {
  it("retains explicit and implicit gaps, disclosed zero and unlabelled source series", () => {
    const rows = [
      { period: "2026-03", bank_type_code: "A", value: 0 },
      { period: "2026-01", bank_type_code: "A", value: 12 },
      { period: "2026-02", bank_type_code: "A", value: null },
      { period: "2026-01", bank_type_code: "B", value: 8 },
    ];
    const codes = sectorSeriesCodes(rows, { A: "Sector" });
    expect(codes).toEqual(["A", "B"]);
    // Integer-like codes sort ascending as object keys; group order must win.
    expect(sectorSeriesCodes([], { "10001": "Sector ROE", "10005": "Private ROE", "10006": "State ROE", CPI: "CPI 12m avg" }))
      .toEqual(["10001", "10006", "10005", "CPI"]);
    expect(pivotSectorTrend(rows, codes)).toEqual([
      { period: "2026-01", A: 12, B: 8 },
      { period: "2026-02", A: null, B: null },
      { period: "2026-03", A: 0, B: null },
    ]);
    expect(rows[0].period).toBe("2026-03");
  });

  it("uses each series' own observation grid for deltas and labels an earlier last disclosure", () => {
    const rows = [
      { period: "2026-01", bank_type_code: "A", value: 10 },
      { period: "2026-01", bank_type_code: "B", value: 20 },
      { period: "2026-02", bank_type_code: "A", value: null },
      { period: "2026-02", bank_type_code: "B", value: 18 },
      { period: "2026-03", bank_type_code: "A", value: 12 },
      { period: "2026-03", bank_type_code: "B", value: null },
    ];
    expect(sectorLatestValues(rows, ["A", "B", "C"], 1)).toEqual([
      { code: "A", value: 12, period: "2026-03", delta: null },
      { code: "B", value: 18, period: "2026-02", delta: -2 },
      { code: "C", value: null, period: null, delta: null },
    ]);
    expect(sectorLatestValues(rows, ["A"], 2)[0].delta).toBe(2);
    // Retain the legacy ChartRow comparison basis when replacing its table.
    expect(sectorLatestValues(rows, ["A"], 1, "published")[0].delta).toBe(2);
  });

  it("does not turn non-finite readings into observations", () => {
    const rows = [{ period: "2026-01", bank_type_code: "A", value: Infinity }];
    expect(pivotSectorTrend(rows, ["A"])[0].A).toBeNull();
    expect(sectorLatestValues(rows, ["A"])[0].value).toBeNull();
  });
});

describe("sector-chart scales", () => {
  it("uses a useful line-chart range without an unsolicited zero baseline", () => {
    const scale = sectorTrendScale([15.5, 16.6, 21.8, 26.4]);
    expect(scale.domain[0]).toBeGreaterThan(0);
    expect(scale.domain[0]).toBeLessThanOrEqual(15.5);
    expect(scale.domain[1]).toBeGreaterThanOrEqual(26.4);
    expect(scale.ticks.every((tick, i, ticks) => i === 0 || tick - ticks[i - 1] === scale.step)).toBe(true);
    expect(scale.ticks.length).toBeLessThanOrEqual(7);
  });

  it("includes supplied thresholds and preserves zero when requested", () => {
    expect(sectorTrendScale([15.5, 21.8], [{ value: 12, label: "Target" }]).domain[0]).toBeLessThanOrEqual(12);
    const scale = sectorTrendScale([15.5, 21.8], [{ value: 100, label: "Reference" }], true);
    expect(scale.domain[0]).toBe(0);
    expect(scale.domain[1]).toBeGreaterThanOrEqual(100);
    expect(sectorTrendScale([-20, -10], [], true).domain[1]).toBe(0);
  });

  it("handles tiny ratios, constant values, negative series and entirely missing observations", () => {
    for (const values of [[0.001, 0.003], [16, 16], [-3, 2], [0, 0]]) {
      const scale = sectorTrendScale(values);
      expect(scale.domain[0]).toBeLessThanOrEqual(Math.min(...values));
      expect(scale.domain[1]).toBeGreaterThanOrEqual(Math.max(...values));
      expect(scale.domain[1]).toBeGreaterThan(scale.domain[0]);
      expect(scale.ticks.every(Number.isFinite)).toBe(true);
    }
    expect(sectorTrendScale([null, NaN, Infinity]).domain).toEqual([0, 1]);
  });

  it("keeps ownership colours independent of weekly/monthly code reuse", () => {
    expect(sectorPaletteIndex("State", 5)).toBe(1);
    expect(sectorPaletteIndex("Domestic", 5)).toBe(sectorPaletteIndex("Private", 2));
    expect(sectorPaletteIndex("Foreign", 1)).toBe(3);
  });
});

describe("sectorValuesAt", () => {
  const rows = [
    { period: "2026-01", bank_type_code: "A", value: 1 },
    { period: "2026-02", bank_type_code: "A", value: 3 },
    { period: "2026-03", bank_type_code: "A", value: null },
    { period: "2026-04", bank_type_code: "A", value: 6 },
  ];
  it("reads the latest published value by default, with its changes", () => {
    expect(sectorValuesAt(rows, ["A"], null, 2)[0]).toEqual({ code: "A", value: 6, period: "2026-04", delta: 3, change: 3 });
  });
  it("reads the hovered period and never borrows a neighbour for a gap", () => {
    expect(sectorValuesAt(rows, ["A"], "2026-02", 1)[0]).toEqual({ code: "A", value: 3, period: "2026-02", delta: 2, change: 2 });
    expect(sectorValuesAt(rows, ["A"], "2026-03", 1)[0].value).toBeNull();
  });
  it("counts published observations when asked", () => {
    expect(sectorValuesAt(rows, ["A"], null, 2, "published")[0].delta).toBe(5);
  });
});

describe("sectorCadence", () => {
  it("names the rhythm from the median gap", () => {
    expect(sectorCadence(["2026-01", "2026-02", "2026-03"])).toBe("month");
    expect(sectorCadence(["2026-01-02", "2026-01-09", "2026-01-16"])).toBe("week");
    expect(sectorCadence(["2025-03-31", "2025-06-30", "2025-09-30"])).toBe("quarter");
  });
});

describe("sectorTimeTicks", () => {
  it("ticks year starts on long ranges", () => {
    const months = Array.from({ length: 37 }, (_, i) => { const m = 9 + i; return `${2023 + Math.floor(m / 12)}-${String(m % 12 + 1).padStart(2, "0")}`; });
    expect(sectorTimeTicks(months)).toEqual({ ticks: ["2024-01", "2025-01", "2026-01"], unit: "year" });
  });
  it("ticks quarter starts on a year", () => {
    const months = ["2026-01", "2026-02", "2026-03", "2026-04", "2026-05", "2026-06", "2026-07", "2026-08", "2026-09", "2026-10"];
    expect(sectorTimeTicks(months).ticks).toEqual(["2026-01", "2026-04", "2026-07", "2026-10"]);
  });
  it("uses the first weekly date of each year", () => {
    expect(sectorTimeTicks(["2024-11-29", "2025-01-03", "2025-06-06", "2026-01-02", "2026-11-27"]).ticks).toEqual(["2025-01-03", "2026-01-02"]);
  });
});

describe("sectorTrendScale near zero", () => {
  it("never pads an all-positive series below zero", () => {
    const scale = sectorTrendScale([0.2, 0.25, 8.1]);
    expect(scale.domain[0]).toBe(0);
    expect(scale.ticks.every((tick) => tick >= 0)).toBe(true);
  });
});
