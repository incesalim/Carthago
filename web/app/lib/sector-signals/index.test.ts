import { afterEach, describe, expect, it, vi } from "vitest";
import type { SectorSignal } from "./types";

const mocks = vi.hoisted(() => ({
  overview: vi.fn<() => Promise<SectorSignal[]>>(),
  credit: vi.fn<() => Promise<SectorSignal[]>>(),
  deposits: vi.fn<() => Promise<SectorSignal[]>>(),
  liquidity: vi.fn<() => Promise<SectorSignal[]>>(),
  asset: vi.fn<() => Promise<SectorSignal[]>>(),
  capital: vi.fn<() => Promise<SectorSignal[]>>(),
  profitability: vi.fn<() => Promise<SectorSignal[]>>(),
}));
// Each sector's loader resolves to its signals and its evaluator is the identity,
// so the mocks drive the snapshot exactly as before while the replay runs for real.
vi.mock("./overview", () => ({ loadOverviewInputs: mocks.overview, evaluateOverviewSignals: (input: unknown) => input }));
vi.mock("./credit", () => ({ loadCreditInputs: mocks.credit, buildCreditSignals: (input: unknown) => input }));
vi.mock("./deposits", () => ({ loadDepositsInputs: mocks.deposits, buildDepositsSignals: (input: unknown) => input }));
vi.mock("./liquidity", () => ({ loadLiquidityInputs: mocks.liquidity, buildLiquiditySignals: (input: unknown) => input }));
vi.mock("./asset-quality", () => ({ loadAssetQualityInputs: mocks.asset, evaluateAssetQualitySignals: (input: unknown) => input }));
vi.mock("./capital", () => ({ loadCapitalInputs: mocks.capital, evaluateCapitalSignals: (input: unknown) => input }));
vi.mock("./profitability", () => ({ loadProfitabilityInputs: mocks.profitability, evaluateProfitabilitySignals: (input: unknown) => input }));
import { loadSignalSnapshot } from "./index";

const signal: SectorSignal = {
  id: "credit:real_credit_contraction", sector: "credit", state: "unavailable",
  title: { en: "Real credit", tr: "Reel kredi" }, summary: { en: "CPI missing", tr: "TÜFE eksik" },
  criterion: { en: "Below zero", tr: "Sıfırın altında" }, source: { en: "BDDK; CPI", tr: "BDDK; TÜFE" },
  asOf: null, cadence: "mixed", rule: "real < 0", href: "/credit#growth",
  facts: [{ key: "real", label: { en: "Growth", tr: "Büyüme" }, value: null, unit: "percent", asOf: null }],
};
function reset() {
  Object.values(mocks).forEach(mock => mock.mockResolvedValue([]));
  mocks.credit.mockResolvedValue([signal]);
  vi.spyOn(console, "error").mockImplementation(() => {});
}
afterEach(() => vi.restoreAllMocks());

describe("research snapshot failure boundaries", () => {
  it("retains null facts and records failed topics separately from non-triggered conditions", async () => {
    reset();
    mocks.deposits.mockRejectedValue(new Error("D1 unavailable"));
    const snapshot = await loadSignalSnapshot();
    expect(snapshot.failedSectors).toEqual(["deposits"]);
    expect(snapshot.signals).toHaveLength(1);
    expect(snapshot.signals[0]).toMatchObject(signal);
    // Unavailable now, no observation date: nothing to replay.
    expect(snapshot.signals[0].history).toMatchObject({ previous: null, run: 1 });
    expect(snapshot.signals[0].novelty).toBeNull();
    expect(snapshot.basis).toBe("latest-available");
    expect(JSON.parse(JSON.stringify(snapshot)).signals[0].facts[0].value).toBeNull();
  });
  it("does not expose non-finite values as null after JSON serialization", async () => {
    reset();
    mocks.credit.mockResolvedValue([{ ...signal, facts: [{ ...signal.facts[0], value: Number.NaN }] }]);
    expect((await loadSignalSnapshot()).failedSectors).toEqual(["credit"]);
  });
  it("rejects ambiguous duplicated identities instead of silently dropping observations", async () => {
    reset();
    mocks.credit.mockResolvedValue([signal, signal]);
    const snapshot = await loadSignalSnapshot();
    expect(snapshot.signals).toEqual([]);
    expect(snapshot.failedSectors).toEqual(["credit"]);
  });
});
