import { describe, expect, it } from "vitest";
import { plotReading } from "./plot-reading";

const rows = [
  { p: "2025-01-01", a: 1, b: 10 },
  { p: "2025-01-02", a: 2 },
  { p: "2025-01-03", a: null, b: 12 },
  { p: "2025-01-04", a: 4 },
];

describe("plotReading", () => {
  it("reads the latest value when nothing is focused", () => {
    expect(plotReading(rows, "p", "a", null)).toEqual({ value: 4, period: "2025-01-04", lagged: false });
    expect(plotReading(rows, "p", "b", null)).toEqual({ value: 12, period: "2025-01-03", lagged: true });
  });
  it("reads the focused period", () => {
    expect(plotReading(rows, "p", "a", "2025-01-02")).toEqual({ value: 2, period: "2025-01-02", lagged: false });
  });
  it("falls back to the last earlier value, never a later one", () => {
    expect(plotReading(rows, "p", "a", "2025-01-03")).toEqual({ value: 2, period: "2025-01-02", lagged: true });
    expect(plotReading([{ p: "x" }, { p: "y", a: 1 }], "p", "a", "x")).toBeNull();
  });
  it("returns null for an unknown focus", () => {
    expect(plotReading(rows, "p", "a", "2030-01-01")).toBeNull();
  });
});

describe("tickDecimals and isoPeriods", () => {
  it("prints the step exactly", async () => {
    const { tickDecimals } = await import("./plot-reading");
    expect([5, 2.5, 0.25, 0.1, 1e-4].map(tickDecimals)).toEqual([0, 1, 2, 1, 2]);
  });
  it("recognises calendar periods only", async () => {
    const { isoPeriods } = await import("./plot-reading");
    expect(isoPeriods(["2025-01", "2025-02-01"])).toBe(true);
    expect(isoPeriods(["2025Q1"])).toBe(false);
    expect(isoPeriods([])).toBe(false);
  });
});
