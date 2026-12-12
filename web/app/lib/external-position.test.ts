import { describe, expect, it } from "vitest";
import { latestOf, toTrend } from "./external-position";

describe("toTrend", () => {
  it("maps monthly rows to YYYY-MM, scales, and keeps our own keys", () => {
    const data = toTrend(
      { "TP.FDVY37": [{ period_date: "2026-09-01", value: -210211 }, { period_date: "2026-08-01", value: -214458 }] },
      { net: "TP.FDVY37" },
      { freq: "monthly", scale: 1 / 1000 },
    );
    expect(data).toEqual([
      { period: "2026-08", bank_type_code: "net", value: -214.458 },
      { period: "2026-09", bank_type_code: "net", value: -210.211 },
    ]);
  });

  it("dates a quarterly row at its quarter's last month and skips missing codes", () => {
    const data = toTrend(
      { "TP.BRUTDBORCOZEL.G17": [{ period_date: "2026-07-01", value: 4388.98 }] },
      { short: "TP.BRUTDBORCOZEL.G17", long: "TP.BRUTDBORCOZEL.G30" },
      { freq: "quarterly" },
    );
    expect(data).toEqual([{ period: "2026-09", bank_type_code: "short", value: 4388.98 }]);
  });
});

describe("latestOf", () => {
  it("returns the last non-null value of one key", () => {
    const d = [
      { period: "2026-08", bank_type_code: "banks", value: 117.22 },
      { period: "2026-09", bank_type_code: "banks", value: 114.32 },
      { period: "2026-10", bank_type_code: "other", value: 151.17 },
    ];
    expect(latestOf(d, "banks")).toEqual({ period: "2026-09", value: 114.32 });
    expect(latestOf(d, "none")).toBeNull();
  });
});
