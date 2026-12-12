import { describe, expect, it } from "vitest";
import { groupShares, shareChange, shareMove } from "./group-share";

const r = (period: string, bank_type_code: string, value: number | null) => ({ period, bank_type_code, value });

describe("groupShares", () => {
  it("divides each group by the sector of the same week", () => {
    const s = groupShares([r("2026-11-27", "10001", 200), r("2026-11-27", "10004", 80), r("2026-11-27", "10003", 70)]);
    expect(s).toEqual([r("2026-11-27", "10004", 40), r("2026-11-27", "10003", 35)]);
  });

  it("keeps null apart from zero and drops weeks with no sector row", () => {
    const s = groupShares([
      r("2026-11-20", "10001", null), r("2026-11-20", "10004", 80),
      r("2026-11-27", "10001", 200), r("2026-11-27", "10004", null), r("2026-11-27", "10006", 0),
      r("2026-12-04", "10004", 90),
    ]);
    expect(s).toEqual([r("2026-11-20", "10004", null), r("2026-11-27", "10004", null), r("2026-11-27", "10006", 0)]);
  });
});

describe("shareMove", () => {
  it("compares the latest share with the one `back` published weeks earlier", () => {
    const shares = [r("a", "10004", 40), r("b", "10004", null), r("c", "10004", 38), r("d", "10004", 37)];
    expect(shareMove(shares, "10004", 2)).toEqual({ now: 37, then: 40, period: "d" });
    expect(shareMove(shares, "10004", 5)).toBeNull();
  });
});

describe("shareChange", () => {
  it("subtracts the share in the week a year earlier, matched by date", () => {
    const s = shareChange([r("2025-12-05", "10004", 36.9), r("2025-12-12", "10004", 37), r("2026-12-04", "10004", 37.9)]);
    expect(s).toHaveLength(1);
    expect(s[0].period).toBe("2026-12-04");
    expect(s[0].value).toBeCloseTo(1.0, 6); // 364 days back, not the 357-day neighbour
  });

  it("gives no point when the base week is missing, never a neighbour", () => {
    expect(shareChange([r("2025-10-01", "10004", 30), r("2026-12-04", "10004", 37.9)])).toEqual([]);
  });
});
