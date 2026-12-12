import { describe, expect, it } from "vitest";
import { quarterEnd, quarterEndingBy, sumStages } from "./aq-journey";

const row = (bank_ticker: string, period: string, s2: number | null, s3: number | null, tot: number | null, e2: number | null, e3: number | null) =>
  ({ bank_ticker, period, stage2_amount: s2, stage3_amount: s3, total_amount: tot, stage2_ecl: e2, stage3_ecl: e3 });

describe("sumStages", () => {
  const rows = [
    row("A", "2025Q3", 10, 4, 100, -2, -3),
    row("B", "2025Q3", 20, null, 200, null, null),
    row("A", "2026Q3", 12, 5, 110, -3, -4),
    row("B", "2026Q3", 30, 6, 220, 5, 4),
    row("C", "2026Q3", 50, 10, 300, 8, 7), // new bank: not in the matched panel
    row("D", "2026Q3", null, 1, 50, null, 1), // no Stage 2: outside the share set
  ];
  const [q1, q2] = sumStages(rows);

  it("sums the share set and keeps each coverage leg like for like", () => {
    expect(q1).toMatchObject({ period: "2025Q3", n: 2, s2: 30, s3: 4, tot: 300, tot3: 100, s2e: 10, e2: 2, n2e: 1, s3e: 4, e3: 3, n3e: 1, nm: 0 });
    expect(q2).toMatchObject({ period: "2026Q3", n: 3, s2: 92, s3: 21, tot: 630, tot3: 630, n2e: 3, e2: 16 });
    // Stage 3 coverage includes D, which prints Stage 3 and its provision but no Stage 2
    expect(q2.n3e).toBe(4);
    expect(q2.e3).toBe(16);
  });

  it("builds the matched panel from banks in the share set both years", () => {
    expect(q2).toMatchObject({ nm: 2, s2m: 42, totm: 330, s2mp: 30, totmp: 300 });
  });

  it("never invents a Stage 3 sum when no bank prints it", () => {
    const [q] = sumStages([row("A", "2024Q1", 10, null, 100, null, null)]);
    expect(q.s3).toBeNull();
    expect(q.tot3).toBeNull();
  });
});

describe("quarter helpers", () => {
  it("maps months to the quarter that has ended", () => {
    expect(quarterEndingBy("2026-10")).toBe("2026Q3");
    expect(quarterEndingBy("2026-09")).toBe("2026Q3");
    expect(quarterEndingBy("2026-02")).toBe("2025Q4");
    expect(quarterEnd("2026Q3")).toBe("2026-09");
  });
});
