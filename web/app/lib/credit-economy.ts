/**
 * Credit against the economy, and what banks say about lending conditions.
 *
 * Two TCMB report charts the site had no version of (Financial Stability
 * Report, November 2026, charts III.1.1 and IV.1.2; Inflation Report 2026-IV,
 * chart 2.2.14):
 *
 *   creditToGdp()     new credit over the last four quarters, and the stock of
 *                     household and firm loans, as a share of nominal GDP.
 *   lendingSurvey()   the Bank Loan Tendency Survey: net share of banks
 *                     reporting easier standards / stronger demand.
 */
import { cachedAll } from "./db";
import type { SectorTrendPoint } from "./sector-trend";

const DAY = 86_400_000;

/** "2026-07-01" (quarter start, as EVDS stores quarters) → "2026-09" (its last month). */
export function quarterEndMonth(periodDate: string): string {
  const y = Number(periodDate.slice(0, 4));
  const m = Number(periodDate.slice(5, 7));
  const end = Math.floor((m - 1) / 3) * 3 + 3;
  return `${y}-${String(end).padStart(2, "0")}`;
}

/** Last calendar day of a "YYYY-MM" month, as an ISO date. */
function monthEnd(ym: string): string {
  const y = Number(ym.slice(0, 4));
  const m = Number(ym.slice(5, 7));
  return new Date(Date.UTC(y, m, 0)).toISOString().slice(0, 10);
}

/** The month that is `n` quarters before a quarter-end month. */
function quartersBack(ym: string, n: number): string {
  const total = Number(ym.slice(0, 4)) * 12 + Number(ym.slice(5, 7)) - 1 - 3 * n;
  return `${Math.floor(total / 12)}-${String((total % 12) + 1).padStart(2, "0")}`;
}

export interface CreditToGdp {
  /** Four-quarter change in loans ÷ four-quarter nominal GDP, % — codes total / households / firms. */
  flow: SectorTrendPoint[];
  /** Loan stock at quarter end ÷ four-quarter nominal GDP, % — codes households / firms. */
  stock: SectorTrendPoint[];
  latest: string | null;
}

export interface CreditInputs {
  /** Weekly bulletin, sector: period_date, item_id, currency (TL / FX), value in million TL. */
  weekly: { period_date: string; item_id: string; currency: string; value: number | null }[];
  /** TP.DK.USD.A, daily. */
  usd: { period_date: string; value: number | null }[];
  /** TP.GSYIH20.BY.B1GQ, quarterly, thousand TL, period_date = quarter start. */
  gdp: { period_date: string; value: number | null }[];
}

const SERIES = { total: "1.0.1", households: "1.0.2", firms: "1.0.12" } as const;
type Code = keyof typeof SERIES;

/**
 * Pure: the ratios from the raw rows, so the arithmetic is testable.
 *
 * Quarter-end balances are the last weekly print in the quarter's final three
 * weeks; a quarter whose end fell in the bulletin's 2023 gap reads null rather
 * than borrowing a print from mid-quarter.
 *
 * The flow is currency-adjusted: the FX leg's change is measured in US dollars
 * and valued at the quarter-end rate, so a weaker lira does not count as new
 * lending. Households = consumer loans + retail cards (1.0.2); firms =
 * commercial and other loans (1.0.12). Bank loans only: non-bank lenders and
 * firms' external borrowing are not in the bulletin.
 */
export function computeCreditToGdp({ weekly, usd, gdp }: CreditInputs): CreditToGdp {
  const out: CreditToGdp = { flow: [], stock: [], latest: null };
  const gdpRows = gdp
    .filter((r) => r.value != null)
    .map((r) => ({ q: quarterEndMonth(r.period_date), v: (r.value as number) / 1000 })) // → million TL
    .sort((a, b) => a.q.localeCompare(b.q));
  if (gdpRows.length < 4) return out;
  const gdpBy = new Map(gdpRows.map((r) => [r.q, r.v]));

  const dates = [...new Set(weekly.map((r) => r.period_date.slice(0, 10)))].sort();
  const cell = new Map<string, number | null>();
  for (const r of weekly) cell.set(`${r.period_date.slice(0, 10)}|${r.item_id}|${r.currency}`, r.value);
  const usdRows = usd
    .filter((u) => u.value != null)
    .map((u) => ({ d: u.period_date.slice(0, 10), v: u.value as number }))
    .sort((a, b) => a.d.localeCompare(b.d));
  const usdOn = (d: string): number | null => {
    let v: number | null = null;
    for (const u of usdRows) {
      if (u.d > d) break;
      if (Date.parse(d) - Date.parse(u.d) <= 4 * DAY) v = u.v;
    }
    return v;
  };
  const quarterDate = (q: string): string | null => {
    const end = monthEnd(q);
    const from = new Date(Date.parse(end) - 21 * DAY).toISOString().slice(0, 10);
    const inWindow = dates.filter((d) => d >= from && d <= end);
    return inWindow.at(-1) ?? null;
  };
  const leg = (d: string, code: Code, cur: "TL" | "FX") => cell.get(`${d}|${SERIES[code]}|${cur}`) ?? null;

  const quarters = gdpRows.map((r) => r.q);
  for (const q of quarters) {
    const four = [0, 1, 2, 3].map((k) => gdpBy.get(quartersBack(q, k)));
    if (four.some((v) => v == null)) continue;
    const gdp4 = (four as number[]).reduce((s, v) => s + v, 0);
    const d = quarterDate(q);
    const d0 = quarterDate(quartersBack(q, 4));
    for (const code of ["total", "households", "firms"] as Code[]) {
      // Stock: TL + FX at today's lira value; households and firms only.
      if (code !== "total" && d) {
        const tl = leg(d, code, "TL");
        const fx = leg(d, code, "FX");
        out.stock.push({ period: q, bank_type_code: code, value: tl != null && fx != null ? (100 * (tl + fx)) / gdp4 : null });
      }
      if (!d || !d0) {
        out.flow.push({ period: q, bank_type_code: code, value: null });
        continue;
      }
      const tl1 = leg(d, code, "TL"), tl0 = leg(d0, code, "TL");
      const fx1 = leg(d, code, "FX"), fx0 = leg(d0, code, "FX");
      const r1 = usdOn(d), r0 = usdOn(d0);
      const flow =
        tl1 != null && tl0 != null && fx1 != null && fx0 != null && r1 && r0
          ? tl1 - tl0 + (fx1 / r1 - fx0 / r0) * r1
          : null;
      out.flow.push({ period: q, bank_type_code: code, value: flow == null ? null : (100 * flow) / gdp4 });
    }
  }
  // Start where the bulletin starts; a leading run of nulls is not history.
  const firstFlow = out.flow.find((p) => p.value != null)?.period;
  const firstStock = out.stock.find((p) => p.value != null)?.period;
  out.flow = firstFlow ? out.flow.filter((p) => p.period >= firstFlow) : [];
  out.stock = firstStock ? out.stock.filter((p) => p.period >= firstStock) : [];
  out.latest = [...out.flow].reverse().find((p) => p.value != null)?.period ?? null;
  return out;
}

export async function creditToGdp(): Promise<CreditToGdp> {
  const [weekly, usd, gdp] = await Promise.all([
    cachedAll<CreditInputs["weekly"][number]>(
      `SELECT period_date, item_id, currency, value
         FROM weekly_series
        WHERE bank_type_code = '10001'
          AND item_id IN ('1.0.1', '1.0.2', '1.0.12')
          AND currency IN ('TL', 'FX')
        ORDER BY period_date`,
    ),
    cachedAll<CreditInputs["usd"][number]>(
      `SELECT period_date, value FROM evds_series
        WHERE code = 'TP.DK.USD.A' AND value IS NOT NULL AND period_date >= '2019-01-01'
        ORDER BY period_date`,
    ),
    cachedAll<CreditInputs["gdp"][number]>(
      `SELECT period_date, value FROM evds_series
        WHERE code = 'TP.GSYIH20.BY.B1GQ' AND value IS NOT NULL AND period_date >= '2018-01-01'
        ORDER BY period_date`,
    ),
  ]);
  return computeCreditToGdp({ weekly, usd, gdp });
}

// ─────────────────────────────────────────────────────────── lending survey

/**
 * Bank Loan Tendency Survey codes charted. Sign: TCMB reports the net share of
 * banks with POSITIVE = easier standards or stronger demand. Read off the data,
 * where the convention is unmistakable: corporate standards −38.7 in 2018 Q3
 * (the currency crisis) and +51.8 in 2020 Q2 (the state-led credit push).
 */
export const SURVEY_CODES = {
  stdFirms: "TP.BKEA.S001",
  stdConsumer: "TP.BKEA.S058",
  demFirms: "TP.BKEA.S024",
  demConsumer: "TP.BKEA.S094",
} as const;

export async function lendingSurvey(): Promise<{ data: SectorTrendPoint[]; latest: string | null }> {
  const codes: string[] = Object.values(SURVEY_CODES);
  const rows = await cachedAll<{ code: string; period_date: string; value: number | null }>(
    `SELECT code, period_date, value FROM evds_series
      WHERE code IN (${codes.map(() => "?").join(", ")}) AND period_date >= '2018-01-01'
      ORDER BY period_date`,
    codes,
  );
  const keyOf = new Map<string, string>(Object.entries(SURVEY_CODES).map(([k, c]) => [c, k]));
  const data = rows.map((r) => ({
    period: quarterEndMonth(r.period_date),
    bank_type_code: keyOf.get(r.code) ?? r.code,
    value: r.value,
  }));
  const latest = data.filter((d) => d.value != null).map((d) => d.period).sort().at(-1) ?? null;
  return { data, latest };
}
