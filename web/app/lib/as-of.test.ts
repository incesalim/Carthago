import { describe, expect, it } from "vitest";
import { asOfQuery, availableMonths, compareMonth, cutAt, onOrBefore, parseAsOf, parseCompare, shiftMonth, valueAt } from "./as-of";

describe("as-of", () => {
  it("accepts only a real month", () => {
    expect(parseAsOf("2025-06")).toBe("2025-06");
    expect(parseAsOf(["2024-12", "x"])).toBe("2024-12");
    for (const bad of ["2025-13", "2025-6", "2025-06-01", "latest", "", undefined]) expect(parseAsOf(bad)).toBeNull();
    expect(parseCompare("prev")).toBe("prev");
    expect(parseCompare("anything")).toBe("yoy");
  });

  it("shifts months across year ends", () => {
    expect(shiftMonth("2026-01", -1)).toBe("2025-12");
    expect(shiftMonth("2025-12", 1)).toBe("2026-01");
    expect(compareMonth("2026-10", "yoy")).toBe("2025-10");
    expect(compareMonth("2026-01", "prev")).toBe("2025-12");
  });

  it("cuts monthly, weekly and quarterly periods at the end of the month", () => {
    expect(onOrBefore("2026-06", "2026-06")).toBe(true);
    expect(onOrBefore("2026-06-27", "2026-06")).toBe(true);
    expect(onOrBefore("2026-07-03", "2026-06")).toBe(false);
    expect(onOrBefore("2026Q2", "2026-06")).toBe(true);
    expect(onOrBefore("2026Q3", "2026-08")).toBe(false);
    const rows = [{ period: "2026-05" }, { period: "2026-06" }, { period: "2026-07" }];
    expect(cutAt(rows, "2026-06", (r) => r.period).map((r) => r.period)).toEqual(["2026-05", "2026-06"]);
    expect(cutAt(rows, null, (r) => r.period)).toHaveLength(3);
  });

  it("reads the last non-null value at or before a month, never a later one", () => {
    const rows = [{ period: "2025-10-03", value: 1 }, { period: "2025-10-31", value: null }, { period: "2025-11-07", value: 3 }];
    expect(valueAt(rows, "2025-10")).toEqual({ period: "2025-10-03", value: 1 });
    expect(valueAt(rows, "2025-09")).toBeNull();
  });

  it("lists months and builds minimal links", () => {
    expect(availableMonths([{ period: "2026-02" }, { period: "2026-01" }, { period: "2026-02" }])).toEqual(["2026-01", "2026-02"]);
    expect(asOfQuery(null, "yoy")).toBe("");
    expect(asOfQuery("2025-06", "prev")).toBe("?asof=2025-06&cmp=prev");
  });
});
