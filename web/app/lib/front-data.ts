/**
 * The series behind the front page and the chapter journeys, read once per
 * request and cut at the reader's view date (or a pinned month) before any
 * finding is computed (lib/findings.ts).
 *
 * Monthly ratios are BDDK Table 15 for the six headline groups; NIM and ROE are
 * turned from year-to-date into trailing twelve months exactly as the
 * profitability chapter does. Weekly loan growth is the 52-week change matched
 * by date (computeWeeklyGrowth), so the 2023 hole in the weekly table never
 * pairs a week with the wrong base.
 */

import {
  BANK_TYPES, PRIMARY_BANK_TYPES, WEEKLY_BANK_TYPES, evdsSeries, ratioCar, ratioCoverage, ratioLdr, ratioNim, ratioNpl,
  ratioOpex, ratioRoa, ratioRoe, ratioRwaDensity, weeklyGrowth, weeklySeries, type TimeSeriesRow,
} from "./metrics";
import { ttmFromYtdAnnualized } from "./profitability";
import { cpiFromIndex } from "./desk";
import { availableMonths } from "./as-of";
import { requestAsOf, setRequestAsOf } from "./request-as-of";
import { analyse, FRONT_MEASURES, GROUPS, MEASURES, MONTHLY_CODE, WEEKLY_CODE, type Analysis, type Compare, type GroupId, type Pt } from "./findings";

export interface FrontSeries {
  /** measure id → group → full series, oldest first */
  by: Record<string, Partial<Record<GroupId, Pt[]>>>;
  cpiAvg: Pt[];
  months: string[];
  latest: string | null;
}

type Row = { period: string; bank_type_code: string; value: number | null };

function byGroup(rows: readonly Row[], codes: Record<GroupId, string>): Partial<Record<GroupId, Pt[]>> {
  const out: Partial<Record<GroupId, Pt[]>> = {};
  for (const g of GROUPS) {
    out[g] = rows.filter((r) => r.bank_type_code === codes[g])
      .map((r) => ({ period: r.period, value: r.value == null || !Number.isFinite(r.value) ? null : r.value }))
      .sort((a, b) => a.period.localeCompare(b.period));
  }
  return out;
}

/**
 * Start reads with the request's "Data as of" cut lifted. The front frame cuts
 * every series itself (it needs the months AFTER the view date for the month
 * picker and the "latest" test), and `cachedAll` reads the request month
 * synchronously when it is called, so clearing it around the calls is enough.
 */
export function uncut<T>(start: () => T): T {
  const saved = requestAsOf();
  setRequestAsOf(null);
  try { return start(); } finally { setRequestAsOf(saved); }
}

const M_TYPES = PRIMARY_BANK_TYPES;
const W_TYPES = Object.values(WEEKLY_BANK_TYPES);
const WEEKS = 520;

/** FX ÷ total for one weekly balance, per group and week; a zero total is no share. */
async function weeklyFxShare(category: string, item: string): Promise<Row[]> {
  const [fx, tot] = await Promise.all([weeklySeries(category, item, "FX", W_TYPES, WEEKS), weeklySeries(category, item, "TOTAL", W_TYPES, WEEKS)]);
  const fxBy = new Map(fx.map((r) => [`${r.period}|${r.bank_type_code}`, r.value]));
  return tot.map((r) => {
    const f = fxBy.get(`${r.period}|${r.bank_type_code}`);
    return { period: r.period, bank_type_code: r.bank_type_code, value: f == null || !r.value ? null : (f / r.value) * 100 };
  });
}

/** Σ parts ÷ total for weekly balances, per group and week. */
async function weeklyShare(category: string, parts: string[], total: string): Promise<Row[]> {
  const [tot, ...ps] = await Promise.all([total, ...parts].map((item) => weeklySeries(category, item, "TOTAL", W_TYPES, WEEKS)));
  const sum = new Map<string, number>(), n = new Map<string, number>();
  for (const rows of ps) for (const r of rows) {
    const k = `${r.period}|${r.bank_type_code}`;
    if (r.value == null) continue;
    sum.set(k, (sum.get(k) ?? 0) + r.value);
    n.set(k, (n.get(k) ?? 0) + 1);
  }
  return tot.map((r) => {
    const k = `${r.period}|${r.bank_type_code}`;
    return { period: r.period, bank_type_code: r.bank_type_code, value: n.get(k) !== parts.length || !r.value ? null : ((sum.get(k) as number) / r.value) * 100 };
  });
}

/**
 * One reader per measure id. Each must call its D1 reads synchronously (an
 * async function runs to its first await), so `uncut` covers them.
 */
export const LOADERS: Record<string, () => Promise<readonly Row[]>> = {
  npl: () => ratioNpl(M_TYPES),
  cov: () => ratioCoverage(M_TYPES),
  car: () => ratioCar(M_TYPES),
  rwa: () => ratioRwaDensity(M_TYPES),
  nim: () => ratioNim(M_TYPES).then(ttmFromYtdAnnualized),
  roe: () => ratioRoe(M_TYPES).then(ttmFromYtdAnnualized),
  roa: () => ratioRoa(M_TYPES).then(ttmFromYtdAnnualized),
  opex: () => ratioOpex(M_TYPES).then(ttmFromYtdAnnualized),
  ldr: () => ratioLdr(M_TYPES),
  demand: () => weeklyShare("mevduat", ["4.0.3", "4.0.6", "4.0.9"], "4.0.1"),
  credit: () => weeklyGrowth("krediler", "1.0.1", "TOTAL", 52, W_TYPES, WEEKS),
  creditTl: () => weeklyGrowth("krediler", "1.0.1", "TL", 52, W_TYPES, WEEKS),
  fxLoans: () => weeklyFxShare("krediler", "1.0.1"),
  deposits: () => weeklyGrowth("mevduat", "4.0.1", "TOTAL", 52, W_TYPES, WEEKS),
  fxDeposits: () => weeklyFxShare("mevduat", "4.0.1"),
};

/**
 * The series for `measures` (default: the front page's six), plus the month
 * calendar (Table 15, as "Data as of" uses) and, when a measure carries an
 * inflation reference, CPI's 12-month average.
 */
export async function loadFrontSeries(opts: { measures?: readonly string[] } = {}): Promise<FrontSeries> {
  const ids = [...(opts.measures ?? FRONT_MEASURES)];
  const needCpi = ids.some((id) => MEASURES[id]?.cpiRef);
  const [series, calendar, cpiRaw] = await uncut(() => Promise.all([
    Promise.all(ids.map((id) => LOADERS[id]())),
    ids.includes("npl") ? Promise.resolve(null) : ratioNpl([BANK_TYPES.SECTOR]),
    needCpi ? evdsSeries("TP.TUKFIY2025.GENEL", 12) : Promise.resolve([]),
  ]));
  const by: FrontSeries["by"] = {};
  ids.forEach((id, i) => { by[id] = byGroup(series[i], MEASURES[id].freq === "W" ? WEEKLY_CODE : MONTHLY_CODE); });
  const nplRows = (calendar ?? (series[ids.indexOf("npl")] as TimeSeriesRow[])).filter((r) => r.bank_type_code === BANK_TYPES.SECTOR);
  const months = availableMonths(nplRows);
  const cpi = cpiFromIndex((cpiRaw as { period_date: string; value: number | null }[])
    .filter((r): r is { period_date: string; value: number } => r.value != null));
  return {
    by,
    cpiAvg: cpi.avg12.map((r) => ({ period: r.period, value: r.value })),
    months,
    latest: months.at(-1) ?? null,
  };
}

/** Rows up to the end of `month` (monthly 'YYYY-MM' ≤ month; weekly dates ≤ the month's last day). */
export const upTo = (pts: readonly Pt[] | undefined, month: string | null): Pt[] =>
  !pts ? [] : month == null ? [...pts] : pts.filter((r) => r.period.slice(0, 7) <= month);

/**
 * One measure's analysis with every group cut at `month`. On the latest view a
 * weekly measure is not cut: the weekly bulletin runs ahead of the monthly one,
 * and its newest week, labelled with its own date, is the freshest figure we
 * hold. A historical view cuts it at the month like everything else.
 */
export function analyseAt(fs: FrontSeries, id: string, month: string | null, cmp: Compare): Analysis {
  const m = MEASURES[id];
  const at = m.freq === "W" && month === fs.latest ? null : month;
  const cut: Partial<Record<GroupId, Pt[]>> = {};
  for (const g of GROUPS) cut[g] = upTo(fs.by[id]?.[g], at);
  return analyse(m, cut, cmp, upTo(fs.cpiAvg, month));
}
