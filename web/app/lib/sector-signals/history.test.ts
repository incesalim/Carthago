import { describe, expect, it } from "vitest";
import { cutInputs, novelty, periodKey, traceHistory } from "./history";
import { evaluateAssetQualitySignals } from "./asset-quality";
import type { SectorSignal } from "./types";

describe("periodKey", () => {
  it("orders every period spelling at the end of its period", () => {
    expect(periodKey("2026-10")).toBe("2026-10-31");
    expect(periodKey("2026-10-02")).toBe("2026-10-02");
    expect(periodKey("2026Q2")).toBe("2026-06-31");
    expect(periodKey("2025")).toBe("2025-12-31");
    expect(periodKey(2025, 3)).toBe("2025-03-31");
    expect(periodKey(null)).toBeNull();
  });
});

describe("cutInputs", () => {
  it("cuts dated rows, period-keyed maps and nested records; drops a dated snapshot newer than the cut", () => {
    const input = {
      monthly: [{ period: "2026-08", value: 1 }, { period: "2026-09", value: 2 }, { period: "2026-10", value: 3 }],
      weekly: [{ period_date: "2026-09-25", value: 1 }, { period_date: "2026-10-02", value: 2 }],
      pnl: [{ year: 2026, month: 9, v: 1 }, { year: 2026, month: 10, v: 2 }],
      cpi: new Map([["2026-09", 30], ["2026-10", 31]]),
      evds: { A: [{ period_date: "2026-09-30", value: 1 }, { period_date: "2026-10-31", value: 2 }] },
      ladder: { period: "2026Q3", stage2Share: 1 },
      banks: { period: "2026Q3", rows: [{ bank_ticker: "X" }] },
      undated: [{ x: 1 }],
    };
    const cut = cutInputs(input, periodKey("2026-10")!);
    expect(cut.monthly.map((r) => r.period)).toEqual(["2026-08", "2026-09"]);
    expect(cut.weekly.map((r) => r.period_date)).toEqual(["2026-09-25", "2026-10-02"]);
    expect(cut.pnl.map((r) => r.month)).toEqual([9]);
    expect([...cut.cpi.keys()]).toEqual(["2026-09"]);
    expect(cut.evds.A).toHaveLength(1);
    expect(cut.ladder).toEqual(input.ladder); // 2026Q3 ends 09-31, before the cut
    expect(cutInputs(input, periodKey("2026-09")!).ladder).toBeNull();
    expect(cutInputs(input, periodKey("2026-09")!).banks).toEqual({ period: null, rows: [] });
    expect(cut.undated).toEqual(input.undated);
    expect(input.monthly).toHaveLength(3); // the input is not mutated
  });
});

describe("traceHistory on a real rule", () => {
  // NPL ratio: flat for a year, then rising every month from 2026-01.
  const npl = [
    ...["2025-01", "2025-02", "2025-03", "2025-04", "2025-05", "2025-06", "2025-07", "2025-08", "2025-09", "2025-10", "2025-11", "2025-12"]
      .map((period) => ({ period, value: 1.8 })),
    ...["2026-01", "2026-02", "2026-03", "2026-04", "2026-05", "2026-06", "2026-07", "2026-08", "2026-09", "2026-10"]
      .map((period, i) => ({ period, value: 1.9 + i * 0.05 })),
  ];
  const input = { npl, grossNpl: [], loans: [], cpiYoY: new Map<string, number>(), ladder: null, roll: [] };
  const streak = (signals: SectorSignal[]) => signals.find((s) => s.id === "asset-quality:npl_ratio_streak")!;

  it("finds when the streak signal first fired and calls it persisting", () => {
    const now = evaluateAssetQualitySignals(input);
    expect(streak(now).state).toBe("active");
    const h = traceHistory(input, evaluateAssetQualitySignals, now).get("asset-quality:npl_ratio_streak")!;
    // Six rises are first complete at 2026-06 (Jan..Jun vs Dec): active Jun..Oct = 5 observations.
    expect(h).toMatchObject({ previous: "active", previousAsOf: "2026-09", run: 5, since: "2026-06", complete: true });
    expect(novelty("active", h)).toBe("persisting");
  });

  it("calls the first month new", () => {
    const cutIn = { ...input, npl: npl.filter((r) => r.period <= "2026-06") };
    const now = evaluateAssetQualitySignals(cutIn);
    const h = traceHistory(cutIn, evaluateAssetQualitySignals, now).get("asset-quality:npl_ratio_streak")!;
    expect(h).toMatchObject({ previous: "clear", run: 1, since: "2026-06" });
    expect(novelty("active", h)).toBe("new");
  });

  it("stops honestly when a snapshot input has no history", () => {
    const now = evaluateAssetQualitySignals(input);
    const h = traceHistory(input, evaluateAssetQualitySignals, now).get("asset-quality:watchlist_thinly_covered")!;
    expect(h.previous).toBeNull();
    expect(novelty(streak(now).state === "active" ? "active" : "clear", { ...h })).toBe(streak(now).state === "active" ? "unknown" : null);
  });
});
