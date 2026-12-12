/**
 * The private sector's external balance sheet — two charts TCMB's Financial
 * Stability Report leads its external-risk chapter with (November 2026):
 *
 *  - non-financial companies' FX position (bie_fdvy, monthly, USD million):
 *    total FX assets less FX liabilities, and the short-term net position
 *    (assets and liabilities due within a year), which is what a lira shock
 *    tests first;
 *  - banks' external borrowing: the rollover ratio TCMB publishes
 *    (bie_oderoll, monthly, percent; above 100 means maturing external debt
 *    was more than replaced) and the stock of banks' external loans and bonds
 *    by maturity (bie_brutdborcozel, quarterly, USD million).
 *
 * Codes and values were read from EVDS3 on 2026-12-12; see evds_scraper.py.
 * Until the scheduled EVDS run has loaded them the series are empty and the
 * pages leave the charts out.
 */
import { evdsMulti, type EvdsRow } from "./metrics";
import type { SectorTrendPoint } from "./sector-trend";
import { quarterEndMonth } from "./credit-economy";

export const FX_POSITION_CODES = {
  assets: "TP.FDVY01",
  liabilities: "TP.FDVY12",
  net: "TP.FDVY37",
  shortNet: "TP.FDVY40",
} as const;

export const ROLLOVER_CODES = {
  banks: "TP.ODEROLL.K1",
  other: "TP.ODEROLL.K2",
} as const;

export const BANK_EXT_DEBT_CODES = {
  total: "TP.BRUTDBORCOZEL.G3",
  short: "TP.BRUTDBORCOZEL.G17",
  long: "TP.BRUTDBORCOZEL.G30",
} as const;

type Freq = "monthly" | "quarterly";

/** EVDS rows keyed by our own code names → long-form trend points. */
export function toTrend(
  byCode: Record<string, readonly EvdsRow[] | undefined>,
  codes: Record<string, string>,
  { freq, scale = 1 }: { freq: Freq; scale?: number },
): SectorTrendPoint[] {
  const out: SectorTrendPoint[] = [];
  for (const [key, code] of Object.entries(codes)) {
    for (const r of byCode[code] ?? []) {
      if (r.value == null || !Number.isFinite(r.value)) continue;
      const period = freq === "quarterly" ? quarterEndMonth(r.period_date) : r.period_date.slice(0, 7);
      out.push({ period, bank_type_code: key, value: r.value * scale });
    }
  }
  return out.sort((a, b) => a.period.localeCompare(b.period));
}

/** Latest value of one key, with its period. */
export function latestOf(data: readonly SectorTrendPoint[], key: string): { period: string; value: number } | null {
  for (let i = data.length - 1; i >= 0; i--) {
    const d = data[i];
    if (d.bank_type_code === key && d.value != null) return { period: d.period, value: d.value };
  }
  return null;
}

export async function corporateFxPosition() {
  const rows = await evdsMulti(Object.values(FX_POSITION_CODES), 9);
  // USD million → USD billion.
  return toTrend(rows, FX_POSITION_CODES, { freq: "monthly", scale: 1 / 1000 });
}

export async function bankExternalBorrowing() {
  const rows = await evdsMulti([...Object.values(ROLLOVER_CODES), ...Object.values(BANK_EXT_DEBT_CODES)], 9);
  return {
    rollover: toTrend(rows, ROLLOVER_CODES, { freq: "monthly" }),
    debt: toTrend(rows, { short: BANK_EXT_DEBT_CODES.short, long: BANK_EXT_DEBT_CODES.long }, { freq: "quarterly", scale: 1 / 1000 }),
  };
}
