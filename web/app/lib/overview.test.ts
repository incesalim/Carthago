import { describe, expect, it } from "vitest";
import { createText } from "@/i18n/text";
import { deltaNote, metricChange, tile, whatChanged } from "./overview";

const months = (start: number, values: (number | null)[]) =>
  values.map((value, i) => {
    const t = start + i;
    return { period: `${Math.floor(t / 12)}-${String((t % 12) + 1).padStart(2, "0")}`, value };
  });
const en = createText("en");

describe("overview tiles", () => {
  it("compares with a calendar month and leaves a missing end out", () => {
    const s = months(2025 * 12, [10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22]); // 2025-01 … 2026-01
    const t = tile(s, "2026-01", "2025-01");
    expect(t.value).toBe(22);
    expect(t.delta).toBe(12);
    expect(deltaNote(t, 1, en)).toBe("+12.0 pp vs Jan 2025");
    expect(tile(s, "2026-01", "2024-12").delta).toBeNull();
    expect(tile(s, "2024-06", "2023-06").value).toBeNull();
  });
});

describe("what changed", () => {
  const base = { car: [], ldr: [], roe: [], cpiAvg: [], month: "2026-06", compare: "2025-06" };
  it("reports a run of NPL rises with its length", () => {
    const npl = months(2025 * 12 + 5, [2, 2.1, 2.2, 2.3, 2.4, 2.5, 2.6, 2.7, 2.8, 2.9, 3, 3.1, 3.2]);
    const [first] = whatChanged({ ...base, npl }, en);
    expect(first.text).toBe("has risen for 12 months in a row, to 3.20%.");
  });

  it("phrases real ROE by its sign now and then", () => {
    const roe = months(2025 * 12 + 5, [40, ...Array(11).fill(30), 25]);
    const cpiAvg = months(2025 * 12 + 5, [35, ...Array(11).fill(32), 31]);
    const items = whatChanged({ ...base, npl: [], roe, cpiAvg }, en);
    expect(items.find((c) => c.label === "Real return on equity")?.text).toBe("turned negative: 25.0% against 31.0% average inflation.");
  });

  it("leaves out a sentence whose operands are missing", () => {
    expect(whatChanged({ ...base, npl: [] }, en)).toEqual([]);
  });

  it("has Turkish for every branch it printed", () => {
    const npl = months(2025 * 12 + 5, [3.2, 3.1, 3, 2.9, 2.8, 2.7, 2.6, 2.5, 2.4, 2.3, 2.2, 2.1, 2]);
    const [first] = whatChanged({ ...base, npl }, createText("tr"));
    expect(first.label).toBe("Takipteki kredi oranı");
    expect(first.text).not.toMatch(/months in a row/);
  });
});

describe("metricChange", () => {

  const m = (p: string, v: number) => ({ period: p, value: v });
  it("reports a monthly run, else the change against the comparison month", () => {
    const rising = [m("2025-01", 1), m("2025-02", 1.1), m("2025-03", 1.2), m("2025-04", 1.3)];
    expect(metricChange("NPL ratio", rising, "2025-04", "2024-04", 2, en)?.text).toBe("has risen for 3 months in a row, to 1.30%.");
    const flat = [m("2024-04", 2), m("2025-03", 2.5), m("2025-04", 2.5)];
    expect(metricChange("NPL ratio", flat, "2025-04", "2024-04", 1, en)?.text).toBe("is 2.5%, +0.5 pp against Apr 2024.");
  });
  it("labels a quarterly comparison by its quarter and leaves out missing operands", () => {
    const q = [m("2024Q2", 10), m("2025Q2", 12)];
    expect(metricChange("Stage 2 share", q, "2025-06", "2024-06", 1, en, false)?.text).toBe("is 12.0%, +2.0 pp against Q2 2024.");
    expect(metricChange("Stage 2 share", [m("2025Q2", 12)], "2025-06", "2024-06", 1, en, false)).toBeNull();
  });
});
