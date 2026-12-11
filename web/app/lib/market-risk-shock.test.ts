import { describe, expect, it, vi } from "vitest";

vi.mock("./db", () => ({ cachedAll: vi.fn() }));

import { rateShockRows } from "./market-risk";

const rp = (bank_ticker: string, period: string, bucket: string, gap: number | null) => ({
  bank_ticker, period, bucket, gap, rate_sensitive_assets: null,
});

describe("rateShockRows", () => {
  it("sizes +1 point on the ≤1y buckets by the time left in the year", () => {
    const rows = rateShockRows(
      [
        rp("AKBNK", "2026Q3", "lt_1m", -1_200_000_000), // −₺1,200bn gap, reprices after ~2 weeks
        rp("AKBNK", "2026Q3", "1_3m", 300_000_000),
        rp("AKBNK", "2026Q3", "3_12m", 600_000_000),
        rp("AKBNK", "2026Q3", "1_5y", 900_000_000), // beyond the horizon: ignored
        rp("AKBNK", "2026Q3", "total", 0),
      ],
      [{ bank_ticker: "AKBNK", period: "2026Q3", total_capital: 400_000_000 }],
    );
    expect(rows).toHaveLength(1);
    const [r] = rows;
    const expected = (-1200 * (1 - 1 / 24) + 300 * (1 - 2 / 12) + 600 * (1 - 7.5 / 12)) * 0.01;
    expect(r.niiBn).toBeCloseTo(expected, 6);
    expect(r.pctCapital).toBeCloseTo((expected / 400) * 100, 6);
    expect(r.buckets.map((b) => b.label)).toEqual(["0–1M", "1–3M", "3–12M"]);
  });

  it("leaves capital null rather than zero, and skips a quarter with no ≤1y gap", () => {
    const rows = rateShockRows(
      [rp("X", "2026Q2", "lt_1m", 100_000_000), rp("X", "2026Q3", "1_5y", 5), rp("X", "2026Q3", "lt_1m", null)],
      [],
    );
    expect(rows.map((r) => r.period)).toEqual(["2026Q2"]);
    expect(rows[0].pctCapital).toBeNull();
  });

  it("sums split rows of one bucket (e.g. TL and FC lines)", () => {
    const rows = rateShockRows([rp("Y", "2026Q3", "3_12m", 40), rp("Y", "2026Q3", "3_12m", 60)], []);
    expect(rows[0].buckets[0].niiBn).toBeCloseTo((100 * 0.01 * (1 - 7.5 / 12)) / 1e6, 12);
  });
});
