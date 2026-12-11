"use client";

/**
 * Shared line-chart helpers: the latest point of a series, and on-chart
 * annotations (a dashed period line, an optional band, a short note).
 *
 * The direct end-of-line labels that lived here were retired with the chart
 * kit redo (2026-12-11): every chart now names its series and values in the
 * readout above the plot, which follows the cursor or finger.
 */
import { ReferenceArea, ReferenceLine } from "recharts";
import { type ChartTheme } from "@/app/lib/chart-theme";

type Row = Record<string, string | number | null>;

/** Per-series LAST NON-NULL point (series may end at different periods). */
export function lastPoint(
  rows: ReadonlyArray<Row>,
  periodKey: string,
  key: string,
): { period: string; value: number; index: number } | null {
  for (let i = rows.length - 1; i >= 0; i--) {
    const v = rows[i][key];
    if (typeof v === "number" && !Number.isNaN(v)) {
      return { period: String(rows[i][periodKey]), value: v, index: i };
    }
  }
  return null;
}

export interface ChartAnnotation {
  /** Period to mark ('YYYY-MM' / 'YYYYQN' — same key space as the chart). */
  period: string;
  /** Optional band end — renders a shaded ReferenceArea period→endPeriod. */
  endPeriod?: string;
  /** Short mono note drawn at the top of the line. */
  label?: string;
}

/** First period in `rows` ≥ `p` (lexical — chronological for our keys). */
function snapPeriod(
  rows: ReadonlyArray<Row>,
  periodKey: string,
  p: string,
): string | null {
  for (const r of rows) {
    const rp = String(r[periodKey]);
    if (rp >= p) return rp;
  }
  return null;
}

/**
 * Annotation elements (shaded band + dashed line + mono note) to spread as
 * DIRECT chart children — plain function, not a component, so Recharts
 * registers the Reference* elements. Annotations outside the (range-filtered)
 * window drop silently.
 */
export function renderAnnotations(
  annotations: ReadonlyArray<ChartAnnotation> | undefined,
  rows: ReadonlyArray<Row>,
  periodKey: string,
  t: ChartTheme,
  /** Position on a time axis; category axes use the period itself. */
  toX: (period: string) => string | number = (period) => period,
) {
  if (!annotations?.length || !rows.length) return null;
  return annotations.flatMap((a, i) => {
    const x = snapPeriod(rows, periodKey, a.period);
    if (x == null) return [];
    const parts = [];
    if (a.endPeriod) {
      const x2 = snapPeriod(rows, periodKey, a.endPeriod) ?? String(rows[rows.length - 1][periodKey]);
      parts.push(
        <ReferenceArea
          key={`ann-band-${i}`}
          x1={toX(x)}
          x2={toX(x2)}
          fill={t.cursor}
          stroke="none"
        />,
      );
    }
    parts.push(
      <ReferenceLine
        key={`ann-line-${i}`}
        x={toX(x)}
        stroke={t.reference}
        strokeDasharray="3 3"
        label={
          a.label
            ? {
                value: a.label,
                position: "insideTopLeft",
                fill: t.inkMuted,
                fontSize: 12,
                fontFamily: "var(--font-sans), ui-sans-serif, sans-serif",
              }
            : undefined
        }
      />,
    );
    return parts;
  });
}
