/**
 * What a chart readout shows for one series: the value at the focused period,
 * or the latest value when nothing is focused.
 *
 * Series on one plot can run at different cadences (a daily rate beside a
 * monthly one). When the focused period has no value for a series, the reading
 * is the last value before it, and carries its own period so the readout can
 * say which date it is from. Nothing after the focus is ever used.
 */
export type PlotReading = { value: number; period: string; lagged: boolean } | null;

type Row = Record<string, unknown>;

export function plotReading(
  rows: ReadonlyArray<Row>,
  periodKey: string,
  key: string,
  focus: string | null,
): PlotReading {
  let end = rows.length - 1;
  if (focus != null) {
    end = rows.findIndex((row) => String(row[periodKey]) === focus);
    if (end < 0) return null;
  }
  const target = String(rows[end]?.[periodKey] ?? "");
  for (let i = end; i >= 0; i--) {
    const v = rows[i][key];
    if (typeof v === "number" && Number.isFinite(v)) {
      const period = String(rows[i][periodKey]);
      return { value: v, period, lagged: period !== target };
    }
  }
  return null;
}

/** Enough y-tick decimals to print the scale's step exactly (at most two). */
export function tickDecimals(step: number): number {
  return [0, 1, 2].find((d) => Math.abs(step * 10 ** d - Math.round(step * 10 ** d)) < 1e-6) ?? 2;
}

/** True when every period is an ISO month or date, so calendar ticks apply. */
export function isoPeriods(periods: readonly string[]): boolean {
  return periods.length > 0 && periods.every((p) => /^\d{4}-\d{2}(-\d{2})?$/.test(p));
}
