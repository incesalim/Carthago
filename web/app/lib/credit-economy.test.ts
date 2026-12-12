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

  it("reads null when the quarter end has no print, never a mid-quarter one", () => {
    const gdp = ["2025-01-01", "2025-04-01", "2025-07-01", "2025-10-01"].map((period_date) => ({ period_date, value: 1_000_000_000 }));
    const weekly = [...wk("2025-11-14", "1.0.2", 500, 0), ...wk("2024-12-27", "1.0.2", 400, 0)];
    const r = computeCreditToGdp({ weekly, usd: [], gdp });
    expect(r.stock.length).toBe(0);
  });
});
