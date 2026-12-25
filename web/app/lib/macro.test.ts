import { describe, expect, it } from "vitest";
import {
  MACRO, analyseMacro, fmtChange, fmtTick, fmtValue, historyPosition, macroHeadline, macroStreak, periodLongM, toMacroPts,
} from "./macro";

/** A monthly series from a start month and values. */
const monthly = (start: string, values: (number | null)[]) => {
  const [y0, m0] = start.split("-").map(Number);
  return values.map((value, i) => {
    const t = y0 * 12 + (m0 - 1) + i;
    return { period: `${Math.floor(t / 12)}-${String((t % 12) + 1).padStart(2, "0")}`, value };
  });
};

describe("macro formatting", () => {
  it("prints each unit in both languages with a true minus", () => {
    expect(fmtValue(30.123, "pct", 1, "en")).toBe("30.1%");
    expect(fmtValue(30.123, "pct", 1, "tr")).toBe("%30,1");
    expect(fmtValue(51.164, "fx", 2, "tr")).toBe("₺51,16");
    expect(fmtValue(-38.44, "usdbn", 1, "en")).toBe("−\u2060$38.4bn");
    expect(fmtValue(1402.5, "usdbn", 1, "tr")).toBe("$1.402,5 milyar");
    expect(fmtValue(32.71, "mn", 1, "en")).toBe("32.7 mn");
    expect(fmtValue(null, "pct", 1, "en")).toBe("—");
    expect(fmtTick(-2, "usdbn", 0, "en")).toBe("−$2");
    expect(fmtValue(10.391, "trytrn", 2, "en")).toBe("₺10.39trn");
    expect(fmtValue(10.391, "trytrn", 2, "tr")).toBe("₺10,39 trilyon");
    expect(fmtValue(-54.2, "trybn", 0, "tr")).toBe("−\u2060₺54 milyar");
    expect(fmtValue(2446, "num", 0, "tr")).toBe("2.446");
    expect(fmtTick(10, "trytrn", 0, "en")).toBe("₺10");
  });

  it("counts a rate's change in points and a price's in percent", () => {
    expect(fmtChange(0.34, "pct", 1, "en")).toBe("+0.3 pp");
    expect(fmtChange(-0.34, "pct", 1, "tr")).toBe("−0,3 puan");
    expect(fmtChange(20, "fx", 1, "tr")).toBe("+\u2060%20,0");
    expect(fmtChange(-4.06, "usdbn", 1, "en")).toBe("−\u2060$4.1bn");
    expect(fmtChange(0.01, "pct", 1, "en")).toBe("±0.0 pp");
    expect(fmtChange(3.72, "trytrn", 1, "en")).toBe("+3.7%");
    expect(fmtChange(-54.2, "trybn", 0, "en")).toBe("−\u2060₺54bn");
    expect(fmtChange(59, "num", 0, "tr")).toBe("+59");
  });
});

describe("periods", () => {
  it("keys quarterly rows by quarter and names them in both languages", () => {
    const pts = toMacroPts([{ period_date: "2026-07-01", value: 3 }, { period_date: "2026-04-01", value: 2 }], "Q");
    expect(pts.map((p) => p.period)).toEqual(["2026Q2", "2026Q3"]);
    expect(periodLongM("2026Q3", "Q", "en")).toBe("Q3 2026");
    expect(periodLongM("2026Q3", "Q", "tr")).toBe("2026 3. çeyrek");
  });

  it("keeps a missing value as null, never zero", () => {
    const pts = toMacroPts([{ period_date: "2026-01-01", value: null }], "M");
    expect(pts[0].value).toBeNull();
  });
});

describe("macroHeadline", () => {
  it("reads a long run first", () => {
    const a = analyseMacro(MACRO.cpi, monthly("2025-01", [50, 49, 48, 47, 46, 45, 44, 43]));
    expect(macroStreak(a.sec, "M").n).toBe(7);
    expect(macroHeadline(a, "en")).toEqual({ kind: "streak", text: "Annual consumer inflation has fallen for 7 straight months" });
  });

  it("speaks of a deficit widening, not a balance falling", () => {
    const a = analyseMacro(MACRO.tradeBal, monthly("2025-01", [-50, -51, -52, -53, -54, -55, -56]));
    expect(macroHeadline(a, "en").text).toBe("The 12-month trade deficit has widened for 6 straight months");
    expect(macroHeadline(a, "tr").text).toBe("12 aylık dış ticaret açığı 6 aydır kesintisiz genişliyor");
  });

  it("compares with a year earlier when no run or extreme stands out", () => {
    const vals = [10, 11, 10, 11, 10, 11, 10, 11, 10, 11, 10, 11, 12.5];
    const a = analyseMacro(MACRO.unemp, monthly("2025-01", vals));
    expect(macroHeadline(a, "en")).toEqual({ kind: "yoy", text: "Unemployment is 2.5 points higher than a year earlier" });
    expect(macroHeadline(a, "tr").text).toBe("İşsizlik oranı bir yıl öncesine göre 2,5 puan daha yüksek");
  });

  it("falls back to the level, and to the topic when there is no data", () => {
    const a = analyseMacro(MACRO.gdp, [{ period: "2026Q2", value: 3.1 }, { period: "2026Q3", value: 3.0 }]);
    expect(macroHeadline(a, "en")).toEqual({ kind: "level", text: "Real GDP growth was 3.0% in Q3 2026" });
    expect(macroHeadline(analyseMacro(MACRO.gdp, []), "en").kind).toBe("topic");
  });

  it("cuts the series at the view month", () => {
    const a = analyseMacro(MACRO.cpi, monthly("2026-01", [40, 39, 38]), "2026-02");
    expect(a.last?.period).toBe("2026-02");
  });
});

describe("capitals", () => {
  it("does not turn an English i into a dotted capital", () => {
    const a = analyseMacro(MACRO.ip, monthly("2026-09", [3, 2.9]));
    expect(macroHeadline(a, "en").text.startsWith("Industrial")).toBe(true);
  });
});

describe("share-of-GDP levels", () => {
  it("names a deficit as a share of GDP", () => {
    const a = analyseMacro(MACRO.budgetGdp, [{ period: "2026-09", value: -3.3 }, { period: "2026-10", value: -3.42 }]);
    expect(macroHeadline(a, "en").text).toBe("The budget deficit was 3.4% of GDP in October 2026");
    expect(macroHeadline(a, "tr").text).toBe("Bütçe açığı Ekim 2026 itibarıyla GSYH'ye oranla %3,4");
  });
});

describe("historyPosition", () => {
  it("places the latest value between its window's low and high", () => {
    const a = analyseMacro(MACRO.cpi, monthly("2025-01", [20, 60, 40]));
    const h = historyPosition(a)!;
    expect(h.lo.value).toBe(20);
    expect(h.hi.value).toBe(60);
    expect(h.share).toBeCloseTo(0.5);
  });
});
