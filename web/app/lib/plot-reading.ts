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

/**
 * Everything a readout entry can show for one series, at rest and at every
 * period: its formatted values and its lag notes (the earlier period shown
 * when the focused one has no value). The readout reserves the width of the
 * longest of each, so moving the pointer never reflows it.
 */
export function readingTexts(
  rows: ReadonlyArray<Row>,
  periodKey: string,
  key: string,
  format: (value: number) => string,
  dateText: (period: string) => string,
): { values: string[]; notes: string[] } {
  const values = new Set<string>();
  const notes = new Set<string>();
  let lastPeriod: string | null = null;
  for (const row of rows) {
    const v = row[key];
    if (typeof v === "number" && Number.isFinite(v)) {
      values.add(format(v));
      lastPeriod = String(row[periodKey]);
    } else if (lastPeriod != null) {
      notes.add(dateText(lastPeriod));
    } else {
      values.add("—");
    }
  }
  if (lastPeriod == null) values.add("—");
  return { values: [...values], notes: [...notes] };
}
