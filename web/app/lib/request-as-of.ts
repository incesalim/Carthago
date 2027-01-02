/**
 * The month a sector page is being read at, for the length of one request.
 *
 * A chapter sets it once (`setRequestAsOf(parseAsOf(searchParams.asof))`)
 * before it fetches anything, and `cachedAll` then drops every row dated after
 * the end of that month. One choke point instead of seven chapters each
 * cutting dozens of series by hand, and the data cache is untouched: rows are
 * cut AFTER the cached read, so the cache key and the cached rows never change.
 *
 * Request scope comes from React's `cache()`: one store per server render.
 * Outside a render (route handlers, the public API) `cache()` does not
 * memoize, every call gets a fresh store, and nothing is ever cut. With no
 * `asof` the month is null and rows pass untouched, so the default (latest)
 * view cannot change.
 */
import { cache } from "react";
import { onOrBefore } from "./as-of";

const store = cache((): { month: string | null } => ({ month: null }));

export function setRequestAsOf(month: string | null): void {
  store().month = month;
}

export function requestAsOf(): string | null {
  return store().month;
}

const DATED = /^\d{4}(-\d{2}(-\d{2})?|Q[1-4])$/;

/** The row's own date, as a period `onOrBefore` understands, or null when it carries none. */
export function rowPeriod(row: unknown): string | null {
  if (row == null || typeof row !== "object") return null;
  const r = row as Record<string, unknown>;
  for (const k of ["period", "period_date", "date"]) {
    const v = r[k];
    if (typeof v === "string") {
      const s = v.slice(0, 10);
      if (DATED.test(s)) return s;
      // An annual period ('2025') is published after its December.
      if (/^\d{4}$/.test(s)) return `${s}-12`;
    }
  }
  const y = Number(r.year), m = Number(r.month);
  if (Number.isInteger(y) && y > 1900 && Number.isInteger(m) && m >= 1 && m <= 12) return `${y}-${String(m).padStart(2, "0")}`;
  const q = Number(r.quarter);
  if (Number.isInteger(y) && y > 1900 && Number.isInteger(q) && q >= 1 && q <= 4) return `${y}Q${q}`;
  return null;
}

/** Rows dated up to the end of `month`; undated rows pass (they are not a time series). */
export function cutRowsAt<T>(rows: T[], month: string | null): T[] {
  if (month == null) return rows;
  return rows.filter((row) => {
    const p = rowPeriod(row);
    return p == null || onOrBefore(p, month);
  });
}

/**
 * SQL ceilings for "latest month" subqueries, so a snapshot panel picks the
 * latest month AT the reader's month instead of returning rows the cut then
 * drops. Bind as `AND year * 100 + month <= ?` (or `* 12`). With no month set
 * they bind a value above any real stamp, so the latest view is unchanged.
 */
export function asOfStamp100(): number {
  const m = requestAsOf();
  return m ? Number(m.slice(0, 4)) * 100 + Number(m.slice(5, 7)) : 999999;
}

export function asOfStamp12(): number {
  const m = requestAsOf();
  return m ? Number(m.slice(0, 4)) * 12 + Number(m.slice(5, 7)) : 99999999;
}
