/**
 * "Data as of": view the site at any past month.
 *
 * The site stays live (no editions), and a reader picks the month to read it
 * at: `?asof=2025-06`. Every series a page shows is cut at the END of that
 * month on the server, before any sentence is computed, so a headline can
 * never describe data the charts do not show. Monthly rows ('YYYY-MM') keep
 * periods up to the month; weekly and daily rows ('YYYY-MM-DD') keep dates up
 * to its last day; quarterly audited rows ('YYYYQn') keep quarters that ended
 * by then.
 *
 * `?cmp=prev` compares with the month before, the default with a year ago.
 * A comparison is a calendar month, never "n observations back", so a weekly
 * figure and a monthly one compared "with a year ago" use the same date.
 */

export type Compare = "yoy" | "prev";

const MONTH = /^(\d{4})-(0[1-9]|1[0-2])$/;

/** A valid `asof` month, or null for "latest". Anything else is ignored, not trusted. */
export function parseAsOf(value: string | string[] | undefined): string | null {
  const v = Array.isArray(value) ? value[0] : value;
  return v && MONTH.test(v) ? v : null;
}

export function parseCompare(value: string | string[] | undefined): Compare {
  const v = Array.isArray(value) ? value[0] : value;
  return v === "prev" ? "prev" : "yoy";
}

/** Month string n months from `month` (negative goes back). */
export function shiftMonth(month: string, n: number): string {
  const m = MONTH.exec(month);
  if (!m) return month;
  const total = Number(m[1]) * 12 + Number(m[2]) - 1 + n;
  return `${Math.floor(total / 12)}-${String((total % 12) + 1).padStart(2, "0")}`;
}

/** The month a comparison reads: one month or twelve before `month`. */
export function compareMonth(month: string, cmp: Compare): string {
  return shiftMonth(month, cmp === "prev" ? -1 : -12);
}

/** Does a period ('YYYY-MM', 'YYYY-MM-DD' or 'YYYYQn') fall at or before the end of `month`? */
export function onOrBefore(period: string, month: string): boolean {
  const q = /^(\d{4})Q([1-4])$/.exec(period);
  if (q) return `${q[1]}-${String(Number(q[2]) * 3).padStart(2, "0")}` <= month;
  return period.slice(0, 7) <= month;
}

/** Rows up to the end of `month`; all rows when `month` is null (latest). */
export function cutAt<T>(rows: readonly T[], month: string | null, period: (row: T) => string): T[] {
  return month == null ? [...rows] : rows.filter((row) => onOrBefore(period(row), month));
}

export interface Point {
  period: string;
  value: number | null;
}

/** The last non-null observation at or before the end of `month`. */
export function valueAt(rows: readonly Point[], month: string): Point | null {
  let best: Point | null = null;
  for (const row of rows) {
    if (row.value == null || !onOrBefore(row.period, month)) continue;
    if (best == null || row.period > best.period) best = row;
  }
  return best;
}

/** Months a reader can choose, newest last, from the periods of a monthly series. */
export function availableMonths(rows: readonly { period: string }[]): string[] {
  return [...new Set(rows.map((row) => row.period.slice(0, 7)).filter((p) => MONTH.test(p)))].sort();
}

/** Query string for an overview link, dropping defaults so "latest, vs a year ago" is the bare URL. */
export function asOfQuery(month: string | null, cmp: Compare): string {
  const params = new URLSearchParams();
  if (month) params.set("asof", month);
  if (cmp !== "yoy") params.set("cmp", cmp);
  const s = params.toString();
  return s ? `?${s}` : "";
}
