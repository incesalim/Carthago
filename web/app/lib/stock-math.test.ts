import { describe, expect, it } from "vitest";
import { belowHigh, constantStock, cpiByMonth, priceBase, realStockYoy } from "./stock-math";

const cpi = cpiByMonth([{ period_date: "2025-10-01", value: 100 }, { period_date: "2026-10-01", value: 130 }, { period_date: "2026-11-01", value: null }]);
const pts = [{ period: "2025-10", value: 10 }, { period: "2026-10", value: 13 }, { period: "2026-11", value: 14 }];

describe("month-end stocks", () => {
  it("restates in the base month's prices and leaves a month without an index empty", () => {
    expect(priceBase(pts, cpi)).toBe("2026-10");
    expect(constantStock(pts, cpi, "2026-10").map((p) => p.value)).toEqual([13, 13, null]);
  });

  it("takes inflation out of the yearly change", () => {
    const r = realStockYoy(pts, cpi);
    expect(r[0].value).toBeNull();
    expect(r[1].value).toBeCloseTo(0, 9);
    expect(r[2].value).toBeNull();
  });

  it("says how far the latest value is below its high", () => {
    const b = belowHigh([{ period: "2026-08", value: 20 }, { period: "2026-09", value: 15 }, { period: "2026-10", value: null }]);
    expect(b?.high.period).toBe("2026-08");
    expect(b?.below).toBeCloseTo(25, 9);
    expect(belowHigh([])).toBeNull();
  });
});
