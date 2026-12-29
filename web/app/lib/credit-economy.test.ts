import { describe, expect, it } from "vitest";
import { computeCreditToGdp, quarterEndMonth } from "./credit-economy";

const wk = (d: string, item: string, tl: number, fx: number) => [
  { period_date: d, item_id: item, currency: "TL", value: tl },
  { period_date: d, item_id: item, currency: "FX", value: fx },
];

describe("credit against GDP", () => {
  it("maps an EVDS quarter start to its last month", () => {
    expect(quarterEndMonth("2026-07-01")).toBe("2026-09");
    expect(quarterEndMonth("2026-01-01")).toBe("2026-03");
  });

  it("measures the FX leg in dollars, so a weaker lira is not new credit", () => {
    // Four quarters of GDP at 1,000 bn TL each (thousand TL in EVDS).
    const gdp = ["2025-01-01", "2025-04-01", "2025-07-01", "2025-10-01"].map((period_date) => ({ period_date, value: 1_000_000_000 }));
    // FX book is $10 bn both years; USD/TRY doubles from 20 to 40.
    const weekly = [
      ...wk("2024-12-27", "1.0.1", 1000, 200_000), ...wk("2024-12-27", "1.0.2", 400, 0), ...wk("2024-12-27", "1.0.12", 600, 200_000),
      ...wk("2025-12-26", "1.0.1", 1300, 400_000), ...wk("2025-12-26", "1.0.2", 500, 0), ...wk("2025-12-26", "1.0.12", 800, 400_000),
    ];
    const usd = [{ period_date: "2024-12-27", value: 20 }, { period_date: "2025-12-26", value: 40 }];
    const r = computeCreditToGdp({ weekly, usd, gdp });
    const total = r.flow.find((p) => p.period === "2025-12" && p.bank_type_code === "total");
    // TL change 300 m over 4,000,000 m of GDP; the FX leg adds nothing.
    expect(total?.value).toBeCloseTo((100 * 300) / 4_000_000, 10);
    const hh = r.stock.find((p) => p.period === "2025-12" && p.bank_type_code === "households");
    expect(hh?.value).toBeCloseTo((100 * 500) / 4_000_000, 10);
    expect(r.latest).toBe("2025-12");
  });

  it("fills a quarter end the weekly bulletin misses from the monthly one, and says so", () => {
    const gdp = ["2023-01-01", "2023-04-01", "2023-07-01", "2023-10-01", "2024-01-01"].map((period_date) => ({ period_date, value: 1_000_000_000 }));
    const week = (d: string, hhTl: number, firmTl: number, firmFx: number) => [
      ...wk(d, "1.0.1", hhTl + firmTl, firmFx), ...wk(d, "1.0.2", hhTl, 0), ...wk(d, "1.0.12", firmTl, firmFx),
    ];
    const weekly = [...week("2022-12-30", 300, 500, 0), ...week("2024-03-29", 700, 900, 600)];
    const monthly = [
      { period: "2022-09", code: "total", tl: 1, fx: 1 }, { period: "2022-09", code: "households", tl: 1, fx: 0 },
      { period: "2023-03", code: "total", tl: 1000, fx: 200 }, { period: "2023-03", code: "households", tl: 400, fx: 0 },
      // A weekly print exists here, so the monthly figure must not be used.
      { period: "2024-03", code: "total", tl: 9, fx: 9 }, { period: "2024-03", code: "households", tl: 9, fx: 0 },
    ];
    const usd = [{ period_date: "2023-03-31", value: 20 }, { period_date: "2024-03-29", value: 30 }];
    const r = computeCreditToGdp({ weekly, monthly, usd, gdp });
    const at = (code: string) => r.flow.find((p) => p.period === "2024-03" && p.bank_type_code === code)?.value;
    expect(at("households")).toBeCloseTo((100 * 300) / 4_000_000, 10);
    // TL +300; FX $20 m - $10 m at 30 = 300.
    expect(at("firms")).toBeCloseTo((100 * 600) / 4_000_000, 10);
    expect(at("total")).toBeCloseTo((100 * 900) / 4_000_000, 10);
    expect(r.monthlyFilled).toEqual(["2023-03"]);
  });

  it("reads null when the quarter end has no print, never a mid-quarter one", () => {
    const gdp = ["2025-01-01", "2025-04-01", "2025-07-01", "2025-10-01"].map((period_date) => ({ period_date, value: 1_000_000_000 }));
    const weekly = [...wk("2025-11-14", "1.0.2", 500, 0), ...wk("2024-12-27", "1.0.2", 400, 0)];
    const r = computeCreditToGdp({ weekly, usd: [], gdp });
    expect(r.stock.length).toBe(0);
  });
});
