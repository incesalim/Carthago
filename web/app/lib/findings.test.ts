import { describe, expect, it } from "vitest";
import { analyse, extreme, groupSentence, headline, MEASURES, pct, pp, prevIndex, signedPct, streak, trAbl, trDat, trPoss, yearAgoIndex, type Pt } from "./findings";

const months = (start: string, values: (number | null)[]): Pt[] => values.map((value, i) => {
  const y = Number(start.slice(0, 4)), m = Number(start.slice(5, 7)) - 1 + i;
  return { period: `${y + Math.floor(m / 12)}-${String((m % 12) + 1).padStart(2, "0")}`, value };
});

describe("periods", () => {
  it("treats a skipped month as no neighbour", () => {
    const pts = [{ period: "2025-01", value: 1 }, { period: "2025-03", value: 2 }];
    expect(prevIndex(pts, 1, "M")).toBe(-1);
  });
  it("finds the week a year earlier by date, not by row count", () => {
    const pts: Pt[] = [{ period: "2025-01-03", value: 1 }, { period: "2025-06-06", value: 2 }, { period: "2026-01-02", value: 3 }];
    expect(yearAgoIndex(pts, 2, "W")).toBe(0);
    expect(yearAgoIndex(pts.slice(1), 1, "W")).toBe(-1);
  });
});

describe("streak and extreme", () => {
  it("counts moves one way and stops at a gap", () => {
    expect(streak(months("2025-01", [1, 2, 3, 4]), "M")).toMatchObject({ n: 3, dir: 1, baseIdx: 0 });
    expect(streak(months("2025-01", [1, null, 3, 4]), "M").n).toBe(1);
  });
  it("makes no high/low claim across a missing value", () => {
    expect(extreme(months("2025-01", [5, null, 1, 2, 3]))).toMatchObject({ dir: -1, run: 0 });
  });
});

describe("headline", () => {
  const sector = months("2022-01", Array.from({ length: 30 }, (_, i) => (i < 8 ? 2 - i * 0.01 : 1.9 + (i - 8) * 0.05)));
  it("leads with a streak of 6+ months, in both languages", () => {
    const a = analyse(MEASURES.npl, { sector }, "yoy");
    expect(headline(a, "en")).toEqual({ kind: "streak", text: "The NPL ratio has risen for 21 straight months" });
    expect(headline(a, "tr").text).toBe("Takipteki kredi oranı 21 aydır kesintisiz yükseliyor");
  });
  it("compares ROE with average inflation when the CPI month matches", () => {
    const roe = months("2025-01", [30, 28]);
    const a = analyse(MEASURES.roe, { sector: roe }, "yoy", months("2025-01", [40, 31.2]));
    expect(headline(a, "en").text).toBe("Return on equity, 28.0%, is below average inflation of 31.2%");
  });
  it("falls back to the level, and never prints a missing value as zero", () => {
    const a = analyse(MEASURES.car, { sector: months("2026-09", [null, 18.1]) }, "yoy");
    expect(headline(a, "en").text).toBe("Capital adequacy was 18.1% in October 2026");
    expect(analyse(MEASURES.car, { sector: [] }, "yoy").empty).toBe(true);
  });
});

describe("groups", () => {
  it("leaves out a group where the ratio is undefined, and counts the rest", () => {
    const s = months("2025-01", Array.from({ length: 13 }, (_, i) => 80 + i));
    const a = analyse(MEASURES.ldr, { sector: s, state: s, domestic: s, foreign: s, participation: s, devinv: months("2025-01", Array(13).fill(0)) }, "yoy");
    expect(a.groups.find((g) => g.group === "devinv")).toMatchObject({ eligible: false, reason: "undefined" });
    expect(groupSentence(a, "en")).toBe("4 of 4 groups are higher than a year earlier.");
    expect(groupSentence(a, "tr")).toBe("4 grubun 4'ü bir yıl öncesine göre daha yüksek.");
  });
});

describe("formatting", () => {
  it("formats per locale with a true minus", () => {
    expect(pct(-1.234, 2, "en")).toBe("−1.23%");
    expect(pct(3.237, 2, "tr")).toBe("%3,24");
    expect(pp(0.183, 2, "tr")).toBe("+0,18 puan");
    expect(signedPct(84.44, 1, "tr")).toBe("+%84,4");
  });
  it("picks Turkish suffixes after numerals", () => {
    expect(["2022", "2023", "2026"].map((y) => trAbl(y))).toEqual(["den", "ten", "dan"]);
    expect([33, 32, 30, 5].map(trPoss)).toEqual(["ü", "si", "u", "i"]);
    expect([37, 30, 35].map(trDat)).toEqual(["ye", "a", "e"]);
  });
});
