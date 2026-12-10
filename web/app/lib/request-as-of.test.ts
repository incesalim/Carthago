import { describe, expect, it } from "vitest";
import { cutRowsAt, rowPeriod } from "./request-as-of";

describe("request as-of cut", () => {
  it("reads the period from every row shape the data layer returns", () => {
    expect(rowPeriod({ period: "2025-06" })).toBe("2025-06");
    expect(rowPeriod({ period: "2025-06-27" })).toBe("2025-06-27");
    expect(rowPeriod({ period: "2025Q2" })).toBe("2025Q2");
    expect(rowPeriod({ period: "2025" })).toBe("2025-12");
    expect(rowPeriod({ period_date: "2025-06-01" })).toBe("2025-06-01");
    expect(rowPeriod({ date: "2025-06-30T00:00:00Z" })).toBe("2025-06-30");
    expect(rowPeriod({ year: 2025, month: 6 })).toBe("2025-06");
    expect(rowPeriod({ year: 2025, quarter: 2 })).toBe("2025Q2");
    expect(rowPeriod({ bank_ticker: "AKBNK", value: 1 })).toBeNull();
  });
  it("keeps rows up to the end of the month and every undated row", () => {
    const rows = [
      { period: "2025-05" }, { period: "2025-06" }, { period: "2025-07" },
      { period: "2025-06-30" }, { period: "2025-07-04" },
      { period: "2025Q2" }, { period: "2025Q3" }, { period: "2024" }, { period: "2025" },
      { label: "undated" },
    ];
    expect(cutRowsAt(rows, "2025-06")).toEqual([
      { period: "2025-05" }, { period: "2025-06" }, { period: "2025-06-30" },
      { period: "2025Q2" }, { period: "2024" }, { label: "undated" },
    ]);
  });
  it("passes everything when no month is set", () => {
    const rows = [{ period: "2099-01" }];
    expect(cutRowsAt(rows, null)).toBe(rows);
  });
});
