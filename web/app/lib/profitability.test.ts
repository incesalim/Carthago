import { describe, expect, it } from "vitest";
import {
  RECONCILE_TOLERANCE,
  avgStock,
  bridge,
  costIncome,
  costIncomeTtm,
  deCumulate,
  engine,
  type BsRow,
  type PnlRow,
} from "./profitability";

const T = 1e6; // ₺ trn → the ₺-thousand units the tables store

/** Real shape: the statement is CUMULATIVE, and January is the year to date. */
const pnl = (o: Partial<PnlRow> & { year: number; month: number }): PnlRow => ({
  dep_int: null, nii: null, prov: null, fees: null,
  opex: null, other: null, tax: null, net: null,
  ...o,
});

describe("deCumulate", () => {
  it("treats January as the year to date and subtracts thereafter", () => {
    const rows = [
      pnl({ year: 2026, month: 1, net: 0.09 * T }),
      pnl({ year: 2026, month: 2, net: 0.17 * T }),
      pnl({ year: 2026, month: 3, net: 0.29 * T }),
    ];
    expect(deCumulate(rows, "net").map((p) => p.value)).toEqual([
      expect.closeTo(0.09, 6),
      expect.closeTo(0.08, 6),
      expect.closeTo(0.12, 6),
    ]);
  });

  it("resets across the year boundary — December's YTD is not January's base", () => {
    const rows = [
      pnl({ year: 2025, month: 12, net: 0.94 * T }),
      pnl({ year: 2026, month: 1, net: 0.09 * T }),
    ];
    const out = deCumulate(rows, "net");
    // January must be 0.09, NOT 0.09 − 0.94
    expect(out.at(-1)!.value).toBeCloseTo(0.09, 6);
  });

  it("drops a month whose predecessor is missing rather than inventing one", () => {
    const rows = [
      pnl({ year: 2026, month: 1, net: 0.09 * T }),
      pnl({ year: 2026, month: 3, net: 0.29 * T }), // February absent
    ];
    expect(deCumulate(rows, "net").map((p) => p.period)).toEqual(["2026-01"]);
  });
});

describe("bridge", () => {
  const rows = [
    pnl({ year: 2026, month: 4, nii: 0.5 * T, prov: 0.1 * T, fees: 0.3 * T,
          opex: 0.4 * T, other: -0.05 * T, tax: 0.05 * T, net: 0.2 * T }),
    // May, cumulative: the month itself is nii .206, prov .044, fees .177,
    // opex .209, other −.054, tax .017 → net .059
    pnl({ year: 2026, month: 5, nii: 0.706 * T, prov: 0.144 * T, fees: 0.477 * T,
          opex: 0.609 * T, other: -0.104 * T, tax: 0.067 * T, net: 0.259 * T }),
  ];

  it("de-cumulates the month and reconciles to the REPORTED net line", () => {
    const b = bridge(rows)!;
    expect(b.period).toBe("2026-05");
    expect(b.nii).toBeCloseTo(0.206, 6);
    expect(b.opex).toBeCloseTo(-0.209, 6);
    expect(b.other).toBeCloseTo(-0.054, 6);
    expect(b.net).toBeCloseTo(0.059, 6);
    expect(b.gap).toBeCloseTo(0, 6);
    expect(b.reconciles).toBe(true);
  });

  it("FAILS LOUDLY when the parts stop summing to the reported total", () => {
    // BDDK renumbers a line → opex lands somewhere else → the sum drifts
    const broken = rows.map((r) =>
      r.month === 5 ? { ...r, opex: 0.309 * T } : r,
    );
    const b = bridge(broken)!;
    expect(b.reconciles).toBe(false);
    expect(Math.abs(b.gap)).toBeGreaterThan(RECONCILE_TOLERANCE);
  });
});

describe("engine", () => {
  // 36% of the base is demand and pays nothing; the sector pays 33% on the rest.
  const bs: BsRow[] = Array.from({ length: 13 }, (_, i) => ({
    year: 2026, month: i + 1,
    demand: 10 * T, time_dep: 20 * T, total_dep: 30 * T, equity: 4 * T,
  }));
  const p: PnlRow[] = [
    pnl({ year: 2026, month: 12, dep_int: 6.6 * T, net: 1 * T }), // 6.6 ÷ 20 = 33%
  ];

  it("prices the free book at the rate the sector pays everyone else", () => {
    const e = engine(p, bs).at(-1)!;
    expect(e.demandShare).toBeCloseTo(33.33, 1); // 10 of 30
    expect(e.paidOnTime).toBeCloseTo(33, 1);     // 6.6 ÷ 20
    expect(e.blended).toBeCloseTo(22, 1);        // 6.6 ÷ 30
    expect(e.free).toBeCloseTo(11, 1);
    expect(e.worth).toBeCloseTo(3.3, 2);         // 33% × 10trn
    expect(e.ratio).toBeCloseTo(3.3, 1);         // worth ÷ 1trn of profit
  });

  it("expresses the counterfactual as a COST in pp of the published ROE", () => {
    const e = engine(p, bs).at(-1)!;
    // ₺3.3trn against ₺4trn of equity = 82.5pp — applied to whatever ROE the
    // source publishes, never a home-made ROE of our own.
    expect(e.roeCost).toBeCloseTo(82.5, 1);
  });

  it("skips a month it cannot form honestly", () => {
    expect(engine(p, [])).toHaveLength(0);
  });

  it("uses trailing-twelve-month flows, so January does not reset", () => {
    // 2025: 0.5trn of deposit interest a month. Jan 2026 pays 1trn alone; the
    // YTD-annualized rate would jump to 12trn/yr, the TTM rate is 6.5trn.
    const rows: PnlRow[] = [
      pnl({ year: 2025, month: 1, dep_int: 0.5 * T, net: 0.1 * T }),
      pnl({ year: 2025, month: 12, dep_int: 6 * T, net: 1.2 * T }),
      pnl({ year: 2026, month: 1, dep_int: 1 * T, net: 0.1 * T }),
    ];
    const e = engine(rows, bs).find((x) => x.period === "2026-01")!;
    expect(e.paidOnTime).toBeCloseTo(32.5, 1); // 6.5 ÷ 20
    expect(engine(rows, bs).some((x) => x.period === "2025-01")).toBe(false);
  });
});

describe("avgStock / costIncome", () => {
  it("averages the trailing window", () => {
    const bs: BsRow[] = [
      { year: 2026, month: 1, demand: null, time_dep: null, total_dep: null, equity: 2 * T },
      { year: 2026, month: 2, demand: null, time_dep: null, total_dep: null, equity: 4 * T },
    ];
    expect(avgStock(bs, "2026-02", "equity")).toBeCloseTo(3, 6);
  });

  it("computes cost ÷ income from the annualized YTD", () => {
    const rows = [pnl({ year: 2026, month: 6, nii: 0.6 * T, fees: 0.4 * T, opex: 0.5 * T })];
    // annualization cancels in the ratio: 0.5 ÷ (0.6 + 0.4) = 50%
    expect(costIncome(rows)[0].value).toBeCloseTo(50, 6);
  });

  it("puts cost ÷ income on a trailing-twelve-month basis and skips months it can't form", () => {
    const rows = [
      pnl({ year: 2025, month: 1, nii: 0.1 * T, fees: 0.1 * T, opex: 0.1 * T }),
      pnl({ year: 2025, month: 12, nii: 1.2 * T, fees: 0.8 * T, opex: 1.0 * T }),
      // January alone: 0.2 / (0.1 + 0.1) = 100% on a YTD basis
      pnl({ year: 2026, month: 1, nii: 0.1 * T, fees: 0.1 * T, opex: 0.2 * T }),
      pnl({ year: 2026, month: 2, nii: 0.2 * T, fees: 0.2 * T, opex: 0.3 * T }),
    ];
    const ttm = costIncomeTtm(rows);
    // 2025-01 has no prior year; 2026-02 has no 2025-02 → both left out
    expect(ttm.map((r) => r.period)).toEqual(["2025-12", "2026-01"]);
    expect(ttm[0].value).toBeCloseTo(50, 6);
    // (0.2 + 1.0 − 0.1) ÷ ((0.1 + 1.2 − 0.1) + (0.1 + 0.8 − 0.1)) = 1.1 ÷ 2.0
    expect(ttm[1].value).toBeCloseTo(55, 6);
    expect(costIncomeTtm([{ ...rows[2], opex: null }, rows[1], rows[0]]).map((r) => r.period)).toEqual(["2025-12"]);
  });
});

describe("ttmFromYtdAnnualized", () => {
  const row = (period: string, value: number) => ({ period, bank_type_code: "10001", value });
  it("removes the January restart and keeps December as the year", async () => {
    const { ttmFromYtdAnnualized } = await import("./profitability");
    // A flat 24%/yr earner published YTD-annualized prints 24 every month;
    // TTM must also read 24, including January.
    const flat = ["2024-01", "2024-06", "2024-12", "2025-01", "2025-06", "2025-12"].map((p) => row(p, 24));
    expect(ttmFromYtdAnnualized(flat).map((r) => [r.period, r.value])).toEqual([
      ["2024-12", 24], ["2025-01", 24], ["2025-06", 24], ["2025-12", 24],
    ]);
  });
  it("weights the new months by their share of the year", async () => {
    const { ttmFromYtdAnnualized } = await import("./profitability");
    // 2024: 24 all year. Jan 2025 prints 12 annualized (1% that month).
    const rows = [row("2024-01", 24), row("2024-12", 24), row("2025-01", 12)];
    const jan = ttmFromYtdAnnualized(rows).find((r) => r.period === "2025-01");
    expect(jan?.value).toBeCloseTo(24 + (12 - 24) / 12, 10); // 23
  });
  it("leaves out a month whose prior inputs are missing", async () => {
    const { ttmFromYtdAnnualized } = await import("./profitability");
    expect(ttmFromYtdAnnualized([row("2025-03", 20), row("2024-12", 22)]).map((r) => r.period)).toEqual(["2024-12"]);
  });
});
