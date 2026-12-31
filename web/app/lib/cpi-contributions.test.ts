import { describe, expect, it } from "vitest";
import tr from "@/i18n/tr.json";
import { latestContributions } from "./cpi-contributions";

const groups = Array.from({ length: 13 }, (_, i) => String(i + 1).padStart(2, "0"));
const month = (date: string, annual: (i: number) => number, monthly: (i: number) => number) =>
  groups.flatMap((g, i) => [
    { code: `TUIK.CONTRIB.CPI_Y_${g}`, period_date: date, value: annual(i) },
    { code: `TUIK.CONTRIB.CPI_M_${g}`, period_date: date, value: monthly(i) },
  ]);

describe("latestContributions", () => {
  it("ranks the groups and adds up to the rate", () => {
    const c = latestContributions([...month("2026-12-01", () => 1, () => 0), ...month("2027-01-01", (i) => i, (i) => -i)])!;
    expect(c.period).toBe("2027-01");
    expect(c.annual[0]).toEqual({ label: "Personal care & misc", value: 12, prev: 1 });
    expect(c.monthly[0].label).toBe("Food & non-alc. bev.");
    expect(c.annualTotal).toBe(78);
    expect(c.monthlyTotal).toBe(-78);
  });

  it("skips a month with a group missing, and keeps a missing prior month apart from zero", () => {
    const c = latestContributions([...month("2026-10-01", () => 1, () => 1), ...month("2026-11-01", () => 2, () => 2).slice(1)])!;
    expect(c.period).toBe("2026-10");
    expect(c.annual.every((r) => r.prev === null)).toBe(true);
    expect(latestContributions([])).toBeNull();
  });

  it("has a Turkish label for every group", () => {
    const c = latestContributions(month("2026-11-01", () => 1, () => 1))!;
    for (const r of c.annual) expect(Object.keys(tr)).toContain(r.label);
  });
});
