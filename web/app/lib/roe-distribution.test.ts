import { describe, expect, it } from "vitest";
import type { BankMetricRow } from "./heatmap";
import { quarterMonth, roeVsInflation } from "./roe-distribution";

const row = (bank_ticker: string, period: string, roe: number | null, total_assets: number | null) =>
  ({ bank_ticker, period, roe, total_assets }) as BankMetricRow;

describe("quarterMonth", () => {
  it("maps a quarter to its last month", () => {
    expect(quarterMonth("2026Q3")).toBe("2026-09");
    expect(quarterMonth("2026Q1")).toBe("2026-03");
    expect(quarterMonth("2026-09")).toBeNull();
  });
});

describe("roeVsInflation", () => {
  const cpi = new Map([["2026-06", 30], ["2026-09", 30]]);

  it("weights the bands by assets, not by bank count", () => {
    const panel = [
      row("AAA", "2026Q3", 0.45, 600), // 15 pp above
      row("BBB", "2026Q3", 0.35, 200), // 5 pp above
      row("CCC", "2026Q3", 0.2, 150), // below
      row("DDD", "2026Q3", -0.05, 50), // loss
    ];
    const { quarters, trend } = roeVsInflation(panel, cpi);
    expect(quarters).toHaveLength(1);
    const q = quarters[0];
    expect(q.cpi).toBe(30);
    expect(q.banks).toBe(4);
    expect(Object.fromEntries(q.bands.map((b) => [b.band, b.share]))).toEqual({
      loss: 5, belowCpi: 15, aboveCpi: 20, wellAbove: 60,
    });
    expect(trend).toEqual([
      { period: "2026-09", bank_type_code: "below", value: 20 },
      { period: "2026-09", bank_type_code: "loss", value: 5 },
    ]);
  });

  it("leaves out Takasbank, banks without ROE or assets, and half-filed quarters", () => {
    const panel = [
      row("AAA", "2026Q2", 0.4, 100), row("BBB", "2026Q2", 0.1, 100), row("CCC", "2026Q2", 0.1, 100),
      row("DDD", "2026Q2", 0.1, 100), row("EEE", "2026Q2", 0.1, 100),
      row("TAKAS", "2026Q3", -0.5, 10_000),
      row("AAA", "2026Q3", 0.4, 100), row("BBB", "2026Q3", null, 100),
    ];
    const { quarters } = roeVsInflation(panel, cpi);
    expect(quarters.map((q) => q.period)).toEqual(["2026Q2"]);
    expect(quarters[0].banks).toBe(5);
  });

  it("skips a quarter with no CPI print", () => {
    const { quarters } = roeVsInflation([row("AAA", "2026Q4", 0.4, 100)], cpi);
    expect(quarters).toEqual([]);
  });
});
