import { describe, expect, it } from "vitest";
import { weekSample } from "./rates-measures";
import { formatters, createFormatters } from "./chart-format";
import { sectorTimeTicks } from "./sector-trend";

describe("weekSample", () => {
  it("keeps the last published day of each Monday-to-Sunday week on its own date", () => {
    const pts = [
      ["2026-12-14", 1], ["2026-12-18", 2], ["2026-12-20", 3], // Mon, Fri, Sun
      ["2026-12-21", 4], ["2026-12-24", 5], // Mon, Thu of the next week
    ].map(([period, value]) => ({ period: period as string, value: value as number }));
    expect(weekSample(pts).map((p) => p.period)).toEqual(["2026-12-20", "2026-12-24"]);
  });
  it("skips a day with no value instead of reading it as zero", () => {
    expect(weekSample([{ period: "2026-12-22", value: 7 }, { period: "2026-12-23", value: null }]))
      .toEqual([{ period: "2026-12-22", value: 7 }]);
  });
});

describe("chart labels", () => {
  it("puts the minus sign before the lira symbol", () => {
    expect(formatters.bn(-506_000, 0)).toBe("−₺506 bn");
    expect(createFormatters("tr").bn(-506_000, 0)).toBe("−₺506 milyar");
    expect(formatters.trn(1_500_000, 1)).toBe("₺1.5 trn");
  });
  it("falls back to half-year ticks when quarters would crowd a phone", () => {
    const months = Array.from({ length: 22 }, (_, i) => new Date(Date.UTC(2025, i, 1)).toISOString().slice(0, 10));
    const { ticks, unit } = sectorTimeTicks(months);
    expect(unit).toBe("quarter");
    expect(ticks).toEqual(["2025-01-01", "2025-07-01", "2026-01-01", "2026-07-01"]);
  });
});
