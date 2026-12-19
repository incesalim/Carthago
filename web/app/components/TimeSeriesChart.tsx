"use client";

import { useLocale } from "next-intl";

import type React from "react";

/**
 * Multi-series line chart for irregular time-series (e.g. EVDS daily series
 * with non-bank-code identification). Simpler than TrendChart since we
 * don't need bank-type pivot.
 *
 * Chart kit (2026-12-11): no tooltip floats over the plot. The readout above
 * it names every series and shows the latest values; it follows the cursor or
 * finger to the period under it (`usePlotFocus`), with a crosshair and a dot
 * on each line. Hover or click a readout entry to isolate a line. A `hero`
 * series draws heavier than the rest.
 */
import { useChartFormat } from "@/i18n/use-chart-format";
import { useText } from "@/i18n/use-text";
import { useMemo, useState } from "react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceDot,
  ReferenceLine,
  ResponsiveContainer,
  XAxis,
  YAxis,
} from "recharts";
import { ChartReadout } from "./chart-readout";
import { usePlotFocus } from "./use-plot-focus";
import { ChartCard } from "@/app/components/ui/chart-card";
import { ChartData } from "@/app/components/ui/chart-csv";
import { renderAnnotations, type ChartAnnotation } from "@/app/components/chart-end-labels";
import {
  useChartTheme,
  seriesColor,
  crosshairCursor,
  PLOT_MARGIN_LEFT,
  Y_AXIS_WIDTH,
} from "@/app/lib/chart-theme";
import { wideToTable } from "@/app/lib/chart-csv";
import { fmtQuarter, type FormatKind } from "@/app/lib/chart-format";
import { plotReading, readingTexts, tickDecimals } from "@/app/lib/plot-reading";
import { sectorTimeTicks, sectorTrendScale } from "@/app/lib/sector-trend";
import { useRangeFilter } from "@/app/lib/use-date-range";

const SANS = "var(--font-sans), ui-sans-serif, sans-serif";
/** Milliseconds for a period key ('YYYY-MM', 'YYYY-MM-DD'); quarters map to their first month. */
function timeOf(period: string): number {
  const q = /^(\d{4})-?Q([1-4])$/i.exec(period);
  if (q) return Date.UTC(Number(q[1]), (Number(q[2]) - 1) * 3, 1);
  const [y, m = "1", d = "1"] = period.split("-");
  return Date.UTC(Number(y), Number(m) - 1, Number(d));
}

interface Point {
  period_date: string;
  value: number;
}

interface Props {
  /** Map of seriesLabel → array of {period_date, value}. */
  series: Record<string, Point[]>;
  /** Card headline — a finding sentence on lead charts (chart-findings.ts). */
  title?: string;
  /** Card subtitle — the metric, units, period (when title is a finding). */
  description?: React.ReactNode;
  /** Mono source footer, e.g. "Source: TCMB EVDS". */
  source?: React.ReactNode;
  yFormat?: Extract<FormatKind, "pct" | "rate" | "raw" | "fx">;
  /** x-axis tick/tooltip label style. "date" → YYYY-MM (default), "quarter" → YYYY-Qn. */
  xFormat?: "date" | "quarter";
  decimals?: number;
  height?: number;
  /** Kept for older call sites: every chart now carries the readout. */
  readout?: boolean;
  /** Series label to emphasise as the navy hero over grey context (opt-in —
   *  economy series have no natural aggregate, unlike bank groups). */
  hero?: string;
  /** On-chart annotations (dashed line + optional band + mono note). */
  annotations?: ChartAnnotation[];
  /** Render the plot WITHOUT the ChartCard chrome — for composed cards that
   *  already provide a surface/heading (no export pills in this mode). */
  bare?: boolean;
  /** Sit directly on the sheet: heading + mono sub-line + footer, no card. */
  plain?: boolean;
}

export default function TimeSeriesChart({
  series,
  title,
  description,
  source,
  yFormat = "raw",
  xFormat = "date",
  decimals = 2,
  height = 320,
  hero,
  annotations,
  bare = false,
  plain = false,
}: Props) {
  const tx = useText();
  const t = useChartTheme();
  const formatters = useChartFormat();
  const fmt = formatters[yFormat];

  // Window to the dashboard's global date range. Series are per-label arrays,
  // so we apply the shared predicate to each one during the pivot below.
  const { predicate } = useRangeFilter(
    Object.values(series).flat(),
    (p) => p.period_date,
  );
  const isQuarter = xFormat === "quarter";
  const labels = Object.keys(series);
  // Hovering a readout entry emphasises that line and fades the rest;
  // clicking pins the isolation.
  const [hovered, setHovered] = useState<string | null>(null);
  const [pinned, setPinned] = useState<string | null>(null);
  const active = hovered ?? pinned;

  // Pivot all series into a wide structure { period_date, label1: v, label2: v }
  const byDate = new Map<string, Record<string, number | string>>();
  for (const label of labels) {
    for (const p of series[label]) {
      if (!predicate(p.period_date)) continue;
      if (!byDate.has(p.period_date)) {
        byDate.set(p.period_date, { period_date: p.period_date, t: timeOf(p.period_date) });
      }
      byDate.get(p.period_date)![label] = p.value;
    }
  }
  const data = Array.from(byDate.values()).sort((a, b) =>
    String(a.period_date).localeCompare(String(b.period_date)),
  );
  // A time axis, not a category one: a monthly series beside a daily one
  // keeps calendar spacing instead of squeezing its months together.
  const periods = useMemo(() => data.map((d) => String(d.period_date)), [data]);
  const xs = useMemo(() => periods.map(timeOf), [periods]);
  const { focus, handlers, ref } = usePlotFocus(periods, xs);
  const timeTicks = useMemo(() => sectorTimeTicks(periods), [periods]);
  const scale = useMemo(
    () => sectorTrendScale(data.flatMap((d) => labels.map((l) => (typeof d[l] === "number" ? (d[l] as number) : null)))),
    [data, labels],
  );

  // Dates read as quarters in "quarter" mode; otherwise the full date for a
  // genuinely daily series (FX, share price), collapsed to the month when
  // every point sits on a month-start.
  const allMonthStart =
    data.length > 0 &&
    data.every((d) => String(d.period_date).slice(8, 10) === "01");
  const dateText = (v: string) =>
    isQuarter ? tx(fmtQuarter(v)) : tx(allMonthStart ? v.slice(0, 7) : v);
  const tickText = (v: string) =>
    isQuarter && timeTicks.unit !== "year"
      ? tx(fmtQuarter(v))
      : timeTicks.unit === "year"
        ? v.slice(0, 4)
        : tx(v.slice(0, 7));

  const heroMode = hero != null && labels.length > 1;
  const lineColor = (label: string, i: number): string => seriesColor(t, label, i);
  const latest = periods.at(-1) ?? null;
  // Every text the readout can show, so it reserves room for the longest
  // and nothing moves as the pointer crosses the plot (see SteadyText).
  const locale = useLocale();
  const readoutSizes = useMemo(() => ({
    heading: [...periods.map(dateText), ...(latest ? [tx("Latest · {0}", { 0: dateText(latest) })] : [])],
    entries: new Map(labels.map((key) => [key, readingTexts(data, "period_date", key, (v) => fmt(v, decimals), dateText)])),
  }),
  // The formatters are rebuilt every render but depend only on the locale.
  // `data` is rebuilt every render; it changes only with these.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  [series, predicate, xFormat, locale, yFormat, decimals]);
  const heading = focus
    ? dateText(focus)
    : latest
      ? tx("Latest · {0}", { 0: dateText(latest) })
      : undefined;

  const body = (
    <div ref={ref} className="chart-split">
      <ChartData
        table={wideToTable(
          data,
          { key: "period_date", label: "Date" },
          labels.map((l) => ({ key: l, label: l })),
        )}
      />
      <div data-chart-split>
      <ChartReadout
        heading={heading}
        headingSizes={readoutSizes.heading}
        focused={focus != null}
        entries={labels.map((label, i) => {
          const reading = plotReading(data, "period_date", label, focus);
          return {
            key: label,
            name: tx(label),
            value: reading ? fmt(reading.value, decimals) : "—",
            color: lineColor(label, i),
            note: reading?.lagged ? dateText(reading.period) : undefined,
            sizes: readoutSizes.entries.get(label)?.values,
            noteSizes: readoutSizes.entries.get(label)?.notes,
          };
        })}
        active={active}
        pinned={pinned}
        onHover={setHovered}
        onPin={(label) => setPinned((p) => (p === label ? null : label))}
      />
      <div
        data-chart-plot="history"
        style={{ "--plot-h": `${height}px`, height: "var(--sector-chart-height, var(--plot-h))", touchAction: "pan-y" } as React.CSSProperties}
        {...handlers}
      >
        <ResponsiveContainer width="100%" height="100%">
          <LineChart
            data={data}
            margin={{ top: 10, right: 16, left: PLOT_MARGIN_LEFT, bottom: 4 }}
          >
            <CartesianGrid vertical={false} stroke={t.grid} />
            <XAxis
              dataKey="t"
              type="number"
              scale="time"
              domain={["dataMin", "dataMax"]}
              ticks={timeTicks.ticks.map(timeOf)}
              interval={0}
              axisLine={false}
              tickLine={false}
              tickMargin={12}
              tick={{ fontFamily: SANS, fontSize: 12, fill: t.inkMuted }}
              tickFormatter={(v) => tickText(periods[xs.indexOf(Number(v))] ?? "")}
            />
            <YAxis
              width={Y_AXIS_WIDTH}
              domain={scale.domain}
              ticks={scale.ticks}
              allowDataOverflow
              axisLine={false}
              tickLine={false}
              tickMargin={9}
              tick={{ fontFamily: SANS, fontSize: 12, fill: t.inkMuted }}
              tickFormatter={(v) => fmt(v, tickDecimals(scale.step))}
            />
            {renderAnnotations(annotations, data, "period_date", t, timeOf)}
            {labels.map((label, i) => (
              <Line
                key={label}
                type="linear"
                dataKey={label}
                name={tx(label)}
                stroke={lineColor(label, i)}
                strokeWidth={
                  heroMode
                    ? label === hero
                      ? 2.5
                      : active === label
                        ? 2.25
                        : 1.75
                    : active === label
                      ? 2.75
                      : 2
                }
                strokeOpacity={active && active !== label ? 0.18 : 1}
                dot={false}
                activeDot={false}
                connectNulls
                isAnimationActive={false}
              />
            ))}
            {focus && <ReferenceLine x={timeOf(focus)} {...crosshairCursor(t)} />}
            {focus && labels.map((label, i) => {
              const value = data.find((d) => d.period_date === focus)?.[label];
              return typeof value === "number" ? (
                <ReferenceDot key={`focus-${label}`} x={timeOf(focus)} y={value} r={4}
                  fill={lineColor(label, i)} stroke={t.tooltipBg} strokeWidth={2}
                  ifOverflow="visible" />
              ) : null;
            })}
          </LineChart>
        </ResponsiveContainer>
      </div>
      </div>
    </div>
  );

  if (bare) return body;
  return (
    <ChartCard title={tx(title)} description={tx(description)} source={tx(source)} plain={plain}>
      {body}
    </ChartCard>
  );
}
