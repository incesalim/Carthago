/**
 * Arithmetic for the /digital page: growth, inflation-adjusted growth,
 * constant prices, and the customer-acquisition windows.
 *
 * Periods are 'YYYY-MM': the quarter's last month for the quarterly
 * statistics, the month itself for acquisition. A gap or a missing value gives
 * no comparison (null), never a neighbour and never a zero.
 *
 * Pure: no D1, no React. Tests: digital-math.test.ts.
 */
import type { Pt } from "./findings";

/** Shift a 'YYYY-MM' period by whole months. */
export function addMonths(period: string, delta: number): string {
  const [y, m] = period.split("-").map(Number);
  const i = y * 12 + (m - 1) + delta;
  return `${Math.floor(i / 12)}-${String((i % 12) + 1).padStart(2, "0")}`;
}

/** The value at a period, or null. */
export function at(pts: readonly Pt[] | undefined, period: string | null | undefined): number | null {
  if (!pts || !period) return null;
  return pts.find((p) => p.period === period)?.value ?? null;
}

/** The latest period with a value. */
export const lastPeriod = (pts: readonly Pt[] | undefined): string | null => pts?.findLast((p) => p.value != null)?.period ?? null;

const ratio = (a: number | null, b: number | null) => (a == null || b == null || b <= 0 ? null : a / b);
const growth = (r: number | null) => (r == null ? null : (r - 1) * 100);

/** Change on a year earlier, percent. */
export const yoyAt = (pts: readonly Pt[] | undefined, period: string | null): number | null =>
  period ? growth(ratio(at(pts, period), at(pts, addMonths(period, -12)))) : null;

/** a ÷ b, period by period, times `scale`. */
export function perSeries(a: readonly Pt[], b: readonly Pt[], scale = 1): Pt[] {
  return a.map((p) => {
    const r = ratio(p.value, at(b, p.period));
    return { period: p.period, value: r == null ? null : r * scale };
  });
}

/** Sum of several series; null where any part is missing. */
export function sumSeries(...parts: (readonly Pt[])[]): Pt[] {
  const [first, ...rest] = parts;
  return first.map((p) => {
    const vals = [p.value, ...rest.map((r) => at(r, p.period))];
    return { period: p.period, value: vals.some((v) => v == null) ? null : (vals as number[]).reduce((s, v) => s + v, 0) };
  });
}

/** Change on the previous quarter. */
export const quarterDelta = (pts: readonly Pt[]): Pt[] => pts.map((p) => {
  const prev = at(pts, addMonths(p.period, -3));
  return { period: p.period, value: p.value == null || prev == null ? null : p.value - prev };
});

// ───────────────────────────────────────────── prices ──
/** Average consumer price index over a quarter named by its last month; null unless all three months are published. */
export function quarterCpi(cpi: ReadonlyMap<string, number>, period: string): number | null {
  const v = [-2, -1, 0].map((d) => cpi.get(addMonths(period, d)));
  return v.some((x) => x == null) ? null : (v as number[]).reduce((s, x) => s + x, 0) / 3;
}

/**
 * Real change on a year earlier, percent: a quarter's flow against the same
 * quarter a year earlier, deflated by the quarter-average index at both ends.
 * A flow is spread over its quarter, so the quarter's average is its price level.
 */
export function realYoyAt(pts: readonly Pt[] | undefined, cpi: ReadonlyMap<string, number>, period: string | null): number | null {
  if (!period) return null;
  const prices = ratio(quarterCpi(cpi, period), quarterCpi(cpi, addMonths(period, -12)));
  return growth(ratio(ratio(at(pts, period), at(pts, addMonths(period, -12))), prices));
}
export const realYoySeries = (pts: readonly Pt[], cpi: ReadonlyMap<string, number>): Pt[] => pts.map((p) => ({ period: p.period, value: realYoyAt(pts, cpi, p.period) }));

/** A quarterly flow restated in the prices of `base` (a quarter's last month). */
export function constantPrices(pts: readonly Pt[], cpi: ReadonlyMap<string, number>, base: string | null): Pt[] {
  const b = base ? quarterCpi(cpi, base) : null;
  return pts.map((p) => {
    const k = ratio(b, quarterCpi(cpi, p.period));
    return { period: p.period, value: p.value == null || k == null ? null : p.value * k };
  });
}

// ───────────────────────────────────────────── acquisition ──
/** month → method → people. */
export type MonthlyCounts = ReadonlyMap<string, Readonly<Record<string, number>>>;

export function toMonthly(rows: readonly { period: string; key: string; value: number | null }[]): Map<string, Record<string, number>> {
  const out = new Map<string, Record<string, number>>();
  for (const r of rows) {
    if (r.value == null) continue;
    let e = out.get(r.period);
    if (!e) out.set(r.period, (e = {}));
    e[r.key] = (e[r.key] ?? 0) + r.value;
  }
  return out;
}

/** True when a month repeats another month's figures: three or more identical counts cannot be a coincidence at this size. */
export function repeatsMonth(byMonth: MonthlyCounts, month: string, other: string): boolean {
  const a = byMonth.get(month), b = byMonth.get(other);
  if (!a || !b) return false;
  return Object.keys(a).filter((k) => a[k] > 0 && a[k] === b[k]).length >= 3;
}

/** Totals per key over the `n` months ending at `period`; null when a month is missing. */
export function windowTotals(byMonth: MonthlyCounts, period: string, n: number): Record<string, number> | null {
  const out: Record<string, number> = {};
  for (let i = 0; i < n; i++) {
    const e = byMonth.get(addMonths(period, -i));
    if (!e) return null;
    for (const k of Object.keys(e)) out[k] = (out[k] ?? 0) + e[k];
  }
  return out;
}

/** Trailing `n`-month total of some keys, one point per calendar month that has a full window. */
export function trailing(byMonth: MonthlyCounts, keys: readonly string[], n = 3): Pt[] {
  return [...byMonth.keys()].sort().flatMap((period) => {
    const w = windowTotals(byMonth, period, n);
    return w ? [{ period, value: keys.reduce((s, k) => s + (w[k] ?? 0), 0) }] : [];
  });
}

/** Part ÷ (part + rest), percent. */
export const shareOf = (part: number | null | undefined, rest: number | null | undefined): number | null =>
  part == null || rest == null || part + rest <= 0 ? null : (100 * part) / (part + rest);

export const shareSeries = (part: readonly Pt[], rest: readonly Pt[]): Pt[] =>
  part.flatMap((p) => { const v = shareOf(p.value, at(rest, p.period)); return v == null ? [] : [{ period: p.period, value: v }]; });

// ───────────────────────────────────────────── charts ──
/** Points as TimeSeriesChart takes them; a quarter is keyed on its first month, so a tick reads as that quarter. */
export function chartRows(pts: readonly Pt[], freq: "Q" | "M"): { period_date: string; value: number }[] {
  return pts.flatMap((p) => (p.value == null ? [] : [{ period_date: `${freq === "Q" ? addMonths(p.period, -2) : p.period}-01`, value: p.value }]));
}
