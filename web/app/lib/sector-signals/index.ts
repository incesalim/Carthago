import { evaluateOverviewSignals, loadOverviewInputs } from "./overview";
import { buildCreditSignals, loadCreditInputs } from "./credit";
import { buildDepositsSignals, loadDepositsInputs } from "./deposits";
import { buildLiquiditySignals, loadLiquidityInputs } from "./liquidity";
import { evaluateAssetQualitySignals, loadAssetQualityInputs } from "./asset-quality";
import { evaluateCapitalSignals, loadCapitalInputs } from "./capital";
import { evaluateProfitabilitySignals, loadProfitabilityInputs } from "./profitability";
import { novelty, traceHistory } from "./history";
import type { SectorKey } from "../sector-pages";
import type { SectorSignal } from "./types";

export interface SignalSnapshot {
  schema: "carthago.sector-signals.v1";
  basis: "latest-available";
  evaluatedAt: string;
  signals: SectorSignal[];
  failedSectors: SectorKey[];
}

interface Collector<I> {
  load: () => Promise<I>;
  evaluate: (input: I) => SectorSignal[];
}
const collector = <I,>(load: () => Promise<I>, evaluate: (input: I) => SectorSignal[]): Collector<unknown> =>
  ({ load, evaluate }) as Collector<unknown>;

const collectors: Partial<Record<SectorKey, Collector<unknown>>> = {
  overview: collector(loadOverviewInputs, evaluateOverviewSignals),
  credit: collector(loadCreditInputs, buildCreditSignals),
  deposits: collector(loadDepositsInputs, buildDepositsSignals),
  liquidity: collector(loadLiquidityInputs, buildLiquiditySignals),
  "asset-quality": collector(loadAssetQualityInputs, evaluateAssetQualitySignals),
  capital: collector(loadCapitalInputs, evaluateCapitalSignals),
  profitability: collector(loadProfitabilityInputs, evaluateProfitabilitySignals),
};

/** Evaluate one sector and replay each signal's rule backwards (history.ts). A
 *  replay failure never costs the sector its current signals. */
async function collect({ load, evaluate }: Collector<unknown>): Promise<SectorSignal[]> {
  const input = await load();
  const signals = evaluate(input);
  try {
    const history = traceHistory(input, evaluate, signals);
    return signals.map((s) => {
      const h = history.get(s.id);
      return h ? { ...s, history: h, novelty: novelty(s.state, h) } : s;
    });
  } catch (e) {
    console.error("Signal history replay failed", e);
    return signals;
  }
}

/** This is current source data, not an analyst's historical database snapshot. */
export async function loadSignalSnapshot(): Promise<SignalSnapshot> {
  const entries = Object.entries(collectors) as [SectorKey, Collector<unknown>][];
  const results = await Promise.allSettled(entries.map(async ([sector, c]) => {
    const signals = await collect(c);
    const ids = new Set<string>();
    for (const signal of signals) {
      if (signal.sector !== sector || !signal.id.startsWith(`${sector}:`) || ids.has(signal.id)) {
        throw new Error(`Invalid signal identity in ${sector}`);
      }
      ids.add(signal.id);
      if (signal.facts.some(fact => fact.value !== null && !Number.isFinite(fact.value))) {
        throw new Error(`Non-finite signal fact in ${sector}`);
      }
    }
    return signals;
  }));
  const signals: SectorSignal[] = [];
  const failedSectors: SectorKey[] = [];
  results.forEach((result, i) => {
    if (result.status === "fulfilled") signals.push(...result.value);
    else {
      failedSectors.push(entries[i][0]);
      console.error(`Sector signals unavailable: ${entries[i][0]}`, result.reason);
    }
  });
  return { schema: "carthago.sector-signals.v1", basis: "latest-available", evaluatedAt: new Date().toISOString(), signals, failedSectors };
}
