import { describe, expect, it } from "vitest";
import { quartersToTarget, roomRow, shiftQuarter, summarize } from "./capital-room";

describe("shiftQuarter", () => {
  it("steps across year ends", () => {
    expect(shiftQuarter("2026Q3", -2)).toBe("2026Q1");
    expect(shiftQuarter("2026Q1", -2)).toBe("2025Q3");
    expect(shiftQuarter("2025Q4", 1)).toBe("2026Q1");
  });
});

describe("roomRow", () => {
  it("measures the extra RWA the capital carries at 12%", () => {
    // ZIRAAT 2026Q3: 1,019.5bn capital on 7,017.2bn RWA = 14.53%.
    const r = roomRow({ bank_ticker: "ZIRAAT", capital: 1019.5, rwa: 7017.2, capitalPrior: 927.6, rwaPrior: 6075.5 })!;
    expect(r.car).toBeCloseTo(14.53, 2);
    expect(r.room).toBeCloseTo(1019.5 / 0.12 - 7017.2, 6);
    expect(r.roomPct).toBeCloseTo((14.528 / 12 - 1) * 100, 1);
    expect(r.capitalGrowth).toBeCloseTo(9.9, 1);
    expect(r.rwaGrowth).toBeCloseTo(15.5, 1);
    // ln(14.53/12) / (ln(1.155/1.099)/2) ≈ 7.7 quarters.
    expect(r.quartersToTarget).toBeGreaterThan(7);
    expect(r.quartersToTarget).toBeLessThan(8.5);
  });

  it("keeps a missing prior apart from no growth", () => {
    const r = roomRow({ bank_ticker: "X", capital: 15, rwa: 100, capitalPrior: null, rwaPrior: 90 })!;
    expect(r.capitalGrowth).toBeNull();
    expect(r.quartersToTarget).toBeNull();
    expect(roomRow({ bank_ticker: "Y", capital: null, rwa: 100, capitalPrior: 1, rwaPrior: 1 })).toBeNull();
  });
});

describe("quartersToTarget", () => {
  it("is zero below the target and null while the ratio rises", () => {
    expect(quartersToTarget(9.5, 1, 50)).toBe(0);
    expect(quartersToTarget(18, 20, 10)).toBeNull();
  });
});

describe("summarize", () => {
  it("sums the sector over banks with both ends and sorts the tightest first", () => {
    const s = summarize("2026Q3", [
      { bank_ticker: "A", capital: 20, rwa: 100, capitalPrior: 19, rwaPrior: 95 },
      { bank_ticker: "B", capital: 9, rwa: 100, capitalPrior: 10, rwaPrior: 60 },
      { bank_ticker: "C", capital: 15, rwa: 100, capitalPrior: null, rwaPrior: null },
    ]);
    expect(s.priorPeriod).toBe("2026Q1");
    expect(s.n).toBe(2);
    expect(s.rows.map((r) => r.bank_ticker)).toEqual(["B", "C", "A"]);
    expect(s.below).toBe(1);
    expect(s.outgrowing).toBe(1);
    expect(s.sector!.car).toBeCloseTo(14.5, 6);
    expect(s.sector!.capitalGrowth).toBeCloseTo((29 / 29 - 1) * 100, 6);
  });
});
