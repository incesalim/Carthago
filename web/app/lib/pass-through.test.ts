import { describe, expect, it } from "vitest";
import { passThrough, policyCycle, sinceBase, valueAt } from "./pass-through";

const p = (period: string, value: number) => ({ period, value });
// Hikes to 50, holds, then three cuts to 44.
const policy = [
  p("2024-01-01", 45), p("2024-03-21", 50), p("2024-06-01", 50),
  p("2024-12-26", 47.5), p("2025-01-23", 45), p("2025-03-06", 44), p("2025-04-01", 44),
];

describe("policyCycle", () => {
  it("starts the cycle at the first move in the latest direction", () => {
    const c = policyCycle(policy)!;
    expect(c.direction).toBe(-1);
    expect(c.base).toEqual(p("2024-06-01", 50));
    expect(c.latest).toEqual(p("2025-04-01", 44));
    expect(c.moves).toBe(3);
  });

  it("returns null for a rate that never moved", () => {
    expect(policyCycle([p("2025-01-01", 40), p("2025-02-01", 40)])).toBeNull();
  });
});

describe("passThrough", () => {
  it("compares each rate's change since the base with the policy move", () => {
    const c = policyCycle(policy)!;
    const [dep, loan] = passThrough(c, {
      DEP: [p("2024-05-31", 48), p("2025-03-28", 42)],
      LOAN: [p("2024-05-31", 60), p("2025-03-28", 57)],
      LATE: [p("2025-01-01", 40)], // no reading before the base: skipped
    });
    expect(dep).toMatchObject({ key: "DEP", delta: -6, ratio: 100 });
    expect(loan.ratio).toBeCloseTo(50);
    expect(passThrough(c, { LATE: [p("2025-01-01", 40)] })).toEqual([]);
  });
});

describe("sinceBase", () => {
  it("puts policy on the survey dates as a change from the base", () => {
    const c = policyCycle(policy)!;
    const rows = sinceBase(c, policy, { DEP: [p("2024-05-31", 48), p("2024-12-27", 47), p("2025-03-28", 42)] });
    const at = (d: string, k: string) => rows.find((r) => r.period === d && r.bank_type_code === k)?.value;
    expect(at("2024-12-27", "DEP")).toBe(-1);
    expect(at("2024-12-27", "POLICY")).toBe(-2.5);
    expect(at("2025-03-28", "POLICY")).toBe(-6);
    expect(rows.some((r) => r.period === "2024-05-31")).toBe(false); // before the base date
  });

  it("reads the value on or before a date", () => {
    expect(valueAt(policy, "2024-12-31")).toBe(47.5);
    expect(valueAt(policy, "2023-12-31")).toBeNull();
  });
});
