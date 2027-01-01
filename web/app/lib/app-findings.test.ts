import { describe, expect, it, vi } from "vitest";
import type { BankMetricRow } from "./heatmap";
import { decode, type Overview } from "./app-api-contract.generated";
import { bankPeers, macroFinding, sectorFinding } from "./app-findings";
import { MEASURES, analyse, headline, type Pt } from "./findings";
import { shiftMonth } from "./findings";

vi.mock("@/app/lib/app-api-contract.generated", () => import("./app-api-contract.generated"));
vi.mock("@/app/lib/cf-env", () => ({ getEnv: async () => ({}), envFlag: () => false }));
import { appResponse } from "../api/app/v1/_shared";

const months = (start: string, values: (number | null)[]): Pt[] => values.map((value, i) => ({ period: shiftMonth(start, i), value }));
const rising = months("2024-01", Array.from({ length: 30 }, (_, i) => 1.5 + i * 0.05));

const overview = (front: unknown): Overview => ({
  record: { period: null, label: "—", vs: "—" }, coverage: { banks: 38 },
  levels: { totalAssets: null, assetsYoY: null, loansYoY: null, depositsYoY: null }, units: { amounts: "thousand TL", rates: "percent" },
  vitals: [], movers: [], transmission: [], flags: [], standings: { period: null, best: [], thinnest: [] }, pulse: null, ahead: [], front,
} as unknown as Overview);

describe("sector findings on the wire", () => {
  const a = analyse(MEASURES.npl, { sector: rising, state: rising, foreign: rising }, "yoy");
  const f = sectorFinding(a);
  it("carries the site's own sentence, changes and run", () => {
    expect(f.headline).toEqual({ en: headline(a, "en").text, tr: headline(a, "tr").text });
    expect(f.last).toEqual({ t: "2026-06", v: 2.95 });
    expect(f.year?.t).toBe("2025-06");
    expect(f.chgYear).toBeCloseTo(0.6);
    expect(f.run).toEqual({ n: 29, dir: 1, from: "2024-01" });
    expect(f.groups.map((g) => g.id)).toEqual(["sector", "state", "foreign"]);
    expect(decode("overview", overview({ month: "2026-06", measures: [f] })).front?.measures).toHaveLength(1);
  });
  it("marks no run when a missing month breaks it", () => {
    const g = sectorFinding(analyse(MEASURES.npl, { sector: months("2024-01", [1, 2, null, 3, 4]) }, "yoy"));
    expect(g.run).toBeNull();
    expect(g.year).toBeNull();
    expect(g.chgYear).toBeNull();
  });
  it("sends an empty measure as nulls, never zeros", () => {
    const e = sectorFinding(analyse(MEASURES.npl, {}, "yoy"));
    expect(e).toMatchObject({ last: null, chgPrev: null, chgYear: null, series: [], groups: [] });
  });
});

describe("macro findings on the wire", () => {
  it("keeps a price's change in percent and its unit", () => {
    const f = macroFinding("usdtry", months("2025-01", Array.from({ length: 13 }, (_, i) => 40 + i)));
    expect(f).toMatchObject({ unit: "fx", freq: "M" });
    expect(f.chgYear).toBeCloseTo(30);
  });
});

describe("a bank among its peers", () => {
  const T = ["ZIRAAT", "VAKBN", "HALKB", "GARAN", "YKBNK", "AKBNK", "ISCTR", "QNBFB", "DENIZ", "TEB"];
  const Q = ["2024Q4", "2025Q1", "2025Q2", "2025Q3", "2025Q4", "2026Q1", "2026Q2", "2026Q3"];
  const panel = T.flatMap((t, b) => Q.map((p, q) => ({
    bank_ticker: t, period: p, total_assets: 1e8 * (b + 1), npl_ratio: b === 0 ? 0.01 + q * 0.002 : 0.01 * b, car: 15 + b, cet1: 12 + b,
  } as unknown as BankMetricRow)));
  const p = bankPeers(panel, "ZIRAAT", "2026Q3")!;
  it("opens on the strongest story and ranks best first", () => {
    expect(p.hero).toBe("npl_ratio");
    const npl = p.rows.find((r) => r.key === "npl_ratio")!;
    expect(npl).toMatchObject({ rank: 3, n: 10, lower: 2, run: { n: 7, dir: 1, from: "2024Q4" } });
    expect(npl.value).toBeCloseTo(2.4); // points, not the stored fraction
    expect(npl.headline.tr).toBe("Takipteki kredi oranı 7 çeyrektir yükseliyor; hâlâ emsal medyanın altında");
    expect(p.universe).toEqual({ en: "10 deposit banks", tr: "10 mevduat bankası" });
  });
  it("is absent for a bank the panel does not hold", () => {
    expect(bankPeers(panel, "TAKAS", "2026Q3")).toBeNull();
  });
});

describe("additive blocks fail alone", () => {
  it("drops an invalid optional block and serves the rest", async () => {
    const spy = vi.spyOn(console, "error").mockImplementation(() => {});
    const body = await appResponse("overview", overview({ month: 5, measures: [] }), ["front"]).json() as Overview;
    expect(body.front).toBeNull();
    expect(body.coverage.banks).toBe(38);
    expect(spy).toHaveBeenCalled();
    spy.mockRestore();
  });
  it("still refuses a broken required field", () => {
    expect(() => appResponse("overview", { ...overview(null), coverage: undefined as never }, ["front"])).toThrow();
  });
});
