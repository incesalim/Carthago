/**
 * Data layer for /funds: TEFAS fund-market aggregates.
 * Reads the four `tefas_*` tables populated by scripts/update_tefas.py
 * (daily grain, aggregated at ingest from the per-fund TEFAS endpoints).
 *
 * Every series samples the MONTH-END trading day per fund type and is keyed by
 * 'YYYY-MM', so the types align even when their last trading day differs. The
 * running month shows its latest trading day. AUM is stored in raw TL and
 * rescaled to ₺ trillion here.
 *
 * GYF/GSYF (real-estate and venture-capital funds) are left out: they are not
 * priced daily, so one date's SUM counts only the funds that happened to report.
 * TEFAS publishes no investor count for exchange-traded funds; the stored 0 is
 * "not reported" and is returned as null, never as zero investors.
 */
import { cachedAll } from "./db";
import type { Locale, Pt } from "./findings";
import type { StackPoint } from "@/app/components/StackedArea";

type L2 = Record<Locale, string>;

/** Fund types priced daily, largest group first. */
export const FUND_TYPES = [
  { key: "YAT", label: { en: "Mutual funds", tr: "Yatırım fonları" } },
  { key: "EMK", label: { en: "Pension funds", tr: "Emeklilik fonları" } },
  { key: "BYF", label: { en: "Exchange-traded funds", tr: "Borsa yatırım fonları" } },
] as const satisfies readonly { key: string; label: L2 }[];
export type FundType = (typeof FUND_TYPES)[number]["key"];

const TL_TO_TRN = 1 / 1e12;
const TL_TO_BN = 1 / 1e9;

interface MonthlyTypeRow {
  period: string; // 'YYYY-MM'
  fon_tipi: string;
  aum_try: number | null;
  investors: number | null;
  funds: number | null;
}

/** Month-end sector totals per fund type (SUM over managers). */
export async function monthlyByType(): Promise<MonthlyTypeRow[]> {
  return cachedAll<MonthlyTypeRow>(
    `WITH month_ends AS (
       SELECT fon_tipi, substr(date, 1, 7) AS ym, MAX(date) AS d
         FROM tefas_manager_daily
        WHERE fon_tipi IN ('YAT','EMK','BYF')
        GROUP BY fon_tipi, substr(date, 1, 7)
     )
     SELECT me.ym AS period, t.fon_tipi,
            SUM(t.aum_try) AS aum_try,
            SUM(t.investor_count) AS investors,
            SUM(t.fund_count) AS funds
       FROM tefas_manager_daily t
       JOIN month_ends me ON t.fon_tipi = me.fon_tipi AND t.date = me.d
      GROUP BY me.ym, t.fon_tipi
      ORDER BY period`,
  );
}

export interface FundBook {
  /** ₺ trillion. */
  aum: Record<FundType, Pt[]>;
  /** Millions of accounts; empty for exchange-traded funds. */
  investors: Record<FundType, Pt[]>;
  funds: Record<FundType, Pt[]>;
}

/** The monthly rows as one series per fund type and field. */
export function fundBook(rows: readonly MonthlyTypeRow[]): FundBook {
  const of = (key: FundType, field: "aum_try" | "investors" | "funds", scale: number): Pt[] => rows
    .filter((r) => r.fon_tipi === key)
    .map((r) => {
      const v = r[field];
      return { period: r.period, value: v == null || (field === "investors" && v === 0) ? null : v * scale };
    });
  const all = (field: "aum_try" | "investors" | "funds", scale: number) =>
    Object.fromEntries(FUND_TYPES.map((t) => [t.key, of(t.key, field, scale)])) as Record<FundType, Pt[]>;
  return { aum: all("aum_try", TL_TO_TRN), investors: all("investors", 1e-6), funds: all("funds", 1) };
}

/** Fund categories, read from fund names. Small categories merge into "rest", which stays last. */
export const CATEGORY_SERIES = [
  { key: "hedge", label: { en: "Hedge (serbest)", tr: "Serbest" } },
  { key: "money_market", label: { en: "Money market", tr: "Para piyasası" } },
  { key: "precious_metals", label: { en: "Precious metals", tr: "Kıymetli madenler" } },
  { key: "equity", label: { en: "Equity", tr: "Hisse senedi" } },
  { key: "debt", label: { en: "Debt", tr: "Borçlanma araçları" } },
  { key: "rest", label: { en: "Other", tr: "Diğer" } },
] as const satisfies readonly { key: string; label: L2 }[];

const MAIN_CATEGORIES = new Set<string>(CATEGORY_SERIES.map((s) => s.key).filter((k) => k !== "rest"));

/** Mutual-fund AUM by category, ₺ trillion, one wide row per month. */
export async function categoryStack(fonTipi: string): Promise<StackPoint[]> {
  const rows = await cachedAll<{ period: string; category: string; aum_try: number | null }>(
    `WITH month_ends AS (
       SELECT substr(date, 1, 7) AS ym, MAX(date) AS d
         FROM tefas_category_daily
        WHERE fon_tipi = ?1
        GROUP BY substr(date, 1, 7)
     )
     SELECT me.ym AS period, t.category, SUM(t.aum_try) AS aum_try
       FROM tefas_category_daily t
       JOIN month_ends me ON t.date = me.d
      WHERE t.fon_tipi = ?1
      GROUP BY me.ym, t.category
      ORDER BY period`,
    [fonTipi],
  );
  const byPeriod = new Map<string, StackPoint>();
  for (const r of rows) {
    if (!byPeriod.has(r.period)) {
      const p: StackPoint = { period: r.period };
      for (const s of CATEGORY_SERIES) p[s.key] = 0;
      byPeriod.set(r.period, p);
    }
    const p = byPeriod.get(r.period)!;
    const key = MAIN_CATEGORIES.has(r.category) ? r.category : "rest";
    p[key] = (Number(p[key]) || 0) + (r.aum_try ?? 0) * TL_TO_TRN;
  }
  return [...byPeriod.values()].sort((a, b) =>
    String(a.period).localeCompare(String(b.period)));
}

/** Display rollup of the ~11 stored asset classes into a readable stack. */
export const ALLOCATION_SERIES = [
  { key: "money_market", label: { en: "Deposits, repo and money market", tr: "Mevduat, repo ve para piyasası" } },
  { key: "corp_debt", label: { en: "Corporate debt", tr: "Özel sektör borçlanma araçları" } },
  { key: "participation", label: { en: "Participation (sukuk and accounts)", tr: "Katılım (kira sertifikası ve hesap)" } },
  { key: "gov_debt", label: { en: "Government debt", tr: "Devlet borçlanma araçları" } },
  { key: "equity", label: { en: "Equity", tr: "Hisse senedi" } },
  { key: "fund_units", label: { en: "Fund units", tr: "Fon payları" } },
  { key: "precious_metals", label: { en: "Precious metals", tr: "Kıymetli madenler" } },
  { key: "other", label: { en: "Other", tr: "Diğer" } },
] as const satisfies readonly { key: string; label: L2 }[];

const ALLOCATION_DISPLAY: Record<string, string> = {
  equity_tr: "equity",
  equity_foreign: "equity",
  gov_debt_tr: "gov_debt",
  gov_debt_fx: "gov_debt",
  corp_debt: "corp_debt",
  foreign_debt: "corp_debt",
  participation: "participation",
  money_market: "money_market",
  precious_metals: "precious_metals",
  fund_units: "fund_units",
  other: "other",
};

/** AUM-weighted portfolio mix, percent, one wide row per month. */
export async function allocationStack(fonTipi: string): Promise<StackPoint[]> {
  const rows = await cachedAll<{ period: string; asset_class: string; pct: number | null }>(
    `WITH month_ends AS (
       SELECT substr(date, 1, 7) AS ym, MAX(date) AS d
         FROM tefas_allocation_daily
        WHERE fon_tipi = ?1
        GROUP BY substr(date, 1, 7)
     )
     SELECT me.ym AS period, t.asset_class, t.weighted_pct AS pct
       FROM tefas_allocation_daily t
       JOIN month_ends me ON t.date = me.d
      WHERE t.fon_tipi = ?1
      ORDER BY period`,
    [fonTipi],
  );
  const byPeriod = new Map<string, StackPoint>();
  for (const r of rows) {
    if (!byPeriod.has(r.period)) {
      const p: StackPoint = { period: r.period };
      for (const s of ALLOCATION_SERIES) p[s.key] = 0;
      byPeriod.set(r.period, p);
    }
    const p = byPeriod.get(r.period)!;
    const key = ALLOCATION_DISPLAY[r.asset_class] ?? "other";
    // Repo borrowing can make money_market slightly negative; clamp at 0 so
    // the percent stack doesn't fold — the distortion is < 1pp of the mix.
    p[key] = Math.max(0, (Number(p[key]) || 0) + (r.pct ?? 0));
  }
  return [...byPeriod.values()].sort((a, b) =>
    String(a.period).localeCompare(String(b.period)));
}

/** One column of a wide stack as a series. */
export const stackSeries = (rows: readonly StackPoint[], key: string): Pt[] =>
  rows.map((r) => ({ period: String(r.period), value: typeof r[key] === "number" ? (r[key] as number) : null }));

/** One column as a percent of the row's total. */
export const stackShare = (rows: readonly StackPoint[], key: string, keys: readonly string[]): Pt[] =>
  rows.map((r) => {
    const total = keys.reduce((s, k) => s + (Number(r[k]) || 0), 0);
    return { period: String(r.period), value: total > 0 ? (100 * (Number(r[key]) || 0)) / total : null };
  });

export interface TopFundRow {
  fon_tipi: string;
  date: string;
  rank: number;
  fon_kodu: string;
  fon_unvan: string | null;
  manager: string | null;
  aum_bn: number | null;
  investor_count: number | null;
}

/** Latest top-15 per fund type, AUM in ₺ billion. */
export async function topFunds(): Promise<TopFundRow[]> {
  return cachedAll<TopFundRow>(
    `WITH latest AS (
       SELECT fon_tipi, MAX(date) AS d FROM tefas_top_funds GROUP BY fon_tipi
     )
     SELECT t.fon_tipi, t.date, t.rank, t.fon_kodu, t.fon_unvan, t.manager,
            t.aum_try * ${TL_TO_BN} AS aum_bn, t.investor_count
       FROM tefas_top_funds t
       JOIN latest l ON t.fon_tipi = l.fon_tipi AND t.date = l.d
      ORDER BY t.fon_tipi, t.rank`,
  );
}
