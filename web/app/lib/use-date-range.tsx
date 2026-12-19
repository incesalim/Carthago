"use client";

/**
 * Windows chart rows to the dashboard's global date range (see
 * `web/app/components/range-context.tsx`). Pages already ship the full history
 * to the browser, so this is a pure client-side display filter — no refetch.
 *
 * Returns both shapes a chart might need:
 *   - `filtered`  — the row array windowed to the active range (TrendChart,
 *                   StackedArea filter one flat array before pivoting).
 *   - `predicate` — a `(period) => boolean` test for callers holding many
 *                   arrays (TimeSeriesChart filters each series in place).
 * The selector itself is global, so there's no per-chart control to render.
 */
import { useCallback, useMemo } from "react";
import { useChartRange } from "@/app/components/range-context";
import { lowerBound } from "@/app/lib/chart-range";

export interface RangeFilterResult<T> {
  filtered: T[];
  predicate: (period: string) => boolean;
}

export function useRangeFilter<T>(
  rows: T[],
  accessor: (row: T) => string,
): RangeFilterResult<T> {
  const { range } = useChartRange();

  // Latest period in the data — ISO strings sort lexicographically.
  let max = "";
  for (const r of rows) {
    const p = accessor(r);
    if (p > max) max = p;
  }

  const lb = lowerBound(max, range);
  // Stable between renders while the rows and the range hold, so a chart can
  // memoise on them (the readout sizes itself from every period once, not on
  // every pointer move).
  const predicate = useCallback((period: string) => lb === "" || period >= lb, [lb]);
  const filtered = useMemo(
    () => (lb === "" ? rows : rows.filter((r) => predicate(accessor(r)))),
    // `accessor` is an inline function at every call site; it reads the same field.
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [rows, predicate],
  );
  return { filtered, predicate };
}
