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

import { BANK_TYPES, PRIMARY_BANK_TYPES, WEEKLY_BANK_TYPES, evdsSeries, ratioCar, ratioCoverage, ratioLdr, ratioNim, ratioNpl, ratioRoe, weeklyGrowth, type TimeSeriesRow } from "./metrics";
import { ttmFromYtdAnnualized } from "./profitability";
import { cpiFromIndex } from "./desk";
import { availableMonths } from "./as-of";
import { requestAsOf, setRequestAsOf } from "./request-as-of";
import { analyse, GROUPS, MEASURES, MONTHLY_CODE, WEEKLY_CODE, type Analysis, type Compare, type GroupId, type Pt } from "./findings";

export interface FrontSeries {
  /** measure id → group → full series, oldest first */
  by: Record<string, Partial<Record<GroupId, Pt[]>>>;
  cpiAvg: Pt[];
  months: string[];
  latest: string | null;
}

function byGroup(rows: readonly { period: string; bank_type_code: string; value: number | null }[], codes: Record<GroupId, string>): Partial<Record<GroupId, Pt[]>> {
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

export async function loadFrontSeries(opts: { coverage?: boolean } = {}): Promise<FrontSeries> {
  const groups = PRIMARY_BANK_TYPES;
  const [npl, car, nim, roe, ldr, cov, loans, cpiRaw] = await uncut(() => Promise.all([
    ratioNpl(groups),
    ratioCar(groups),
    ratioNim(groups).then(ttmFromYtdAnnualized),
    ratioRoe(groups).then(ttmFromYtdAnnualized),
    ratioLdr(groups),
    opts.coverage ? ratioCoverage(groups) : Promise.resolve([] as TimeSeriesRow[]),
    weeklyGrowth("krediler", "1.0.1", "TOTAL", 52, Object.values(WEEKLY_BANK_TYPES), 520),
    evdsSeries("TP.TUKFIY2025.GENEL", 12),
  ]));
  const cpi = cpiFromIndex((cpiRaw as { period_date: string; value: number | null }[])
    .filter((r): r is { period_date: string; value: number } => r.value != null));
  const months = availableMonths(npl.filter((r) => r.bank_type_code === BANK_TYPES.SECTOR));
  return {
    by: {
      npl: byGroup(npl, MONTHLY_CODE), car: byGroup(car, MONTHLY_CODE), nim: byGroup(nim, MONTHLY_CODE),
      roe: byGroup(roe, MONTHLY_CODE), ldr: byGroup(ldr, MONTHLY_CODE), cov: byGroup(cov, MONTHLY_CODE),
      credit: byGroup(loans, WEEKLY_CODE),
    },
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
