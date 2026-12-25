/**
 * Arithmetic for month-end stocks (fund assets, non-bank balance sheets):
 * constant prices, real growth, and how far the latest value sits from its
 * highest reading.
 *
 * A stock is a single day's level, so its price level is that month's consumer
 * price index. (A quarter's flow uses the quarter's average: lib/digital-math.)
 * A month whose index is not published yet gives null, never a neighbour's.
 *
 * Pure: no D1, no React. Tests: stock-math.test.ts.
 */
import type { Pt } from "./findings";
import { addMonths, at } from "./digital-math";

export type Cpi = ReadonlyMap<string, number>;

/** EVDS index rows as month → index. */
export const cpiByMonth = (rows: readonly { period_date: string; value: number | null }[]): Map<string, number> =>
  new Map(rows.flatMap((r) => (r.value == null ? [] : [[r.period_date.slice(0, 7), r.value] as const])));

/** The latest month that has both a value and a published index: the base for constant prices. */
export const priceBase = (pts: readonly Pt[], cpi: Cpi): string | null => pts.findLast((p) => p.value != null && cpi.has(p.period))?.period ?? null;

/** A month-end stock restated in the prices of `base`. */
export function constantStock(pts: readonly Pt[], cpi: Cpi, base: string | null): Pt[] {
  const b = base ? cpi.get(base) : undefined;
  return pts.map((p) => {
    const i = cpi.get(p.period);
    return { period: p.period, value: p.value == null || !b || !i ? null : (p.value * b) / i };
  });
}

/** Real change on a year earlier, percent, month by month. */
export function realStockYoy(pts: readonly Pt[], cpi: Cpi): Pt[] {
  return pts.map((p) => {
    const y = addMonths(p.period, -12), then = at(pts, y), a = cpi.get(p.period), b = cpi.get(y);
    return { period: p.period, value: p.value == null || !then || !a || !b ? null : ((p.value / then) / (a / b) - 1) * 100 };
  });
}

/** The highest reading, and how far the latest one is below it (percent, 0 at the high). */
export function belowHigh(pts: readonly Pt[]): { high: Pt; last: Pt; below: number } | null {
  const vals = pts.filter((p) => p.value != null);
  if (!vals.length) return null;
  const high = vals.reduce((m, p) => ((p.value as number) > (m.value as number) ? p : m));
  const last = vals[vals.length - 1];
  return { high, last, below: high.value ? (1 - (last.value as number) / (high.value as number)) * 100 : 0 };
}
