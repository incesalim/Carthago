/**
 * How much of the banking system earns less than inflation.
 *
 * TCMB's Financial Stability Report (November 2026, chart IV.5.2) shows the
 * distribution of 12-month ROE weighted by asset share. A sector average hides
 * the tail: one large bank at 40% and three mid-sized ones below inflation
 * average out to "fine". Here each bank's trailing-twelve-month ROE (the same
 * figure Compare shows) is placed against annual CPI at the quarter end, and
 * the banks' asset shares are summed by band.
 *
 * Universe: every bank with an audited balance sheet and a TTM ROE that
 * quarter, Takasbank excluded (market infrastructure, see bank_names.ts).
 */
import type { BankMetricRow } from "./heatmap";
import { peersOnly } from "./bank_names";
import type { SectorTrendPoint } from "./sector-trend";

export type RoeBand = "loss" | "belowCpi" | "aboveCpi" | "wellAbove";

export const ROE_BAND_LABELS: Record<RoeBand, string> = {
  loss: "Loss-making",
  belowCpi: "Profitable, below inflation",
  aboveCpi: "Up to 10 pp above inflation",
  wellAbove: "More than 10 pp above inflation",
};

export interface RoeSnapshot {
  period: string;
  cpi: number;
  bands: { band: RoeBand; share: number; banks: number }[];
  banks: number;
}

export interface RoeVsInflation {
  /** Every complete quarter with CPI, oldest first. */
  quarters: RoeSnapshot[];
  /** Share of assets (%) by quarter — codes "below" (ROE under CPI, losses included) and "loss". */
  trend: SectorTrendPoint[];
}

/** "2026Q3" → "2026-09". */
export function quarterMonth(period: string): string | null {
  const m = /^(\d{4})Q([1-4])$/.exec(period);
  return m ? `${m[1]}-${String(Number(m[2]) * 3).padStart(2, "0")}` : null;
}

function bandOf(roePct: number, cpi: number): RoeBand {
  if (roePct < 0) return "loss";
  if (roePct < cpi) return "belowCpi";
  if (roePct < cpi + 10) return "aboveCpi";
  return "wellAbove";
}

/**
 * @param panel  heatmapPanel() rows; `roe` is a fraction, `total_assets` thousand TL.
 * @param cpi    annual CPI inflation (%) keyed "YYYY-MM".
 */
export function roeVsInflation(panel: readonly BankMetricRow[], cpi: Map<string, number>): RoeVsInflation {
  const usable = peersOnly(panel).filter(
    (r) => r.roe != null && Number.isFinite(r.roe) && r.total_assets != null && r.total_assets > 0,
  );
  const byPeriod = new Map<string, BankMetricRow[]>();
  for (const r of usable) {
    if (!byPeriod.has(r.period)) byPeriod.set(r.period, []);
    byPeriod.get(r.period)!.push(r);
  }
  const periods = [...byPeriod.keys()].sort();
  const maxBanks = Math.max(0, ...periods.map((p) => byPeriod.get(p)!.length));
  // A quarter only some banks have filed yet would describe the early filers,
  // not the system: require four in five of the usual count.
  const complete = periods.filter((p) => byPeriod.get(p)!.length >= 0.8 * maxBanks);

  const trend: SectorTrendPoint[] = [];
  const quarters: RoeSnapshot[] = [];
  for (const p of complete) {
    const month = quarterMonth(p);
    const inflation = month ? cpi.get(month) : undefined;
    if (month == null || inflation == null) continue;
    const rows = byPeriod.get(p)!;
    const total = rows.reduce((s, r) => s + (r.total_assets as number), 0);
    const sums: Record<RoeBand, { assets: number; banks: number }> = {
      loss: { assets: 0, banks: 0 }, belowCpi: { assets: 0, banks: 0 },
      aboveCpi: { assets: 0, banks: 0 }, wellAbove: { assets: 0, banks: 0 },
    };
    for (const r of rows) {
      const b = bandOf(100 * (r.roe as number), inflation);
      sums[b].assets += r.total_assets as number;
      sums[b].banks += 1;
    }
    const share = (a: number) => (100 * a) / total;
    trend.push({ period: month, bank_type_code: "below", value: share(sums.loss.assets + sums.belowCpi.assets) });
    trend.push({ period: month, bank_type_code: "loss", value: share(sums.loss.assets) });
    quarters.push({
      period: p,
      cpi: inflation,
      banks: rows.length,
      bands: (Object.keys(sums) as RoeBand[]).map((band) => ({ band, share: share(sums[band].assets), banks: sums[band].banks })),
    });
  }
  return { quarters, trend };
}
