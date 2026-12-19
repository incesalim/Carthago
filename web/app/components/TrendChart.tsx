"use client";

import { useLocale } from "next-intl";

import type React from "react";

/**
 * Multi-series time-series line/area chart.
 * Designed for showing one metric over time, optionally split by bank type.
 *
 * Chart kit (2026-12-11): no tooltip floats over the plot. The readout above
 * it names every series and shows the latest values; it follows the cursor or
 * finger to the period under it (`usePlotFocus`), with a crosshair and a dot
 * on each line. Hover or click a readout entry to isolate a line. A "Sector"
 * series (or `hero`) draws heavier than the rest.
 */
import { useChartFormat } from "@/i18n/use-chart-format";
import { useText } from "@/i18n/use-text";
import { useMemo, useState } from "react";
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Line,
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
import { type FormatKind } from "@/app/lib/chart-format";
import { isoPeriods, plotReading, readingTexts, tickDecimals } from "@/app/lib/plot-reading";
import { sectorTimeTicks, sectorTrendScale } from "@/app/lib/sector-trend";
import { useRangeFilter } from "@/app/lib/use-date-range";

const SANS = "var(--font-sans), ui-sans-serif, sans-serif";

export interface TrendPoint {
  period: string;
  bank_type_code: string;
  value: number | null;
}

export type { ChartAnnotation };

interface Props {
  /** Long-form rows {period, bank_type_code, value}. */
  data: TrendPoint[];
  /** Map of bank_type_code → label shown in legend. */
  seriesLabels: Record<string, string>;
  /** Card headline — a finding sentence on lead charts (chart-findings.ts). */
  title?: string;
  /** Card subtitle — the metric, units, period (when title is a finding). */
  description?: React.ReactNode;
  /** Mono source footer, e.g. "Source: BDDK monthly bulletin". */
  source?: React.ReactNode;
  /** Render on the sheet without card chrome (Desk evidence layer). */
  plain?: boolean;
  yFormat?: FormatKind;
  decimals?: number;
  /** Show a horizontal line at y=0 (useful for growth rates). */
  zeroLine?: boolean;
  height?: number;
  /** Kept for older call sites: every chart now carries the readout. */
  readout?: boolean;
  /**
   * Series code to emphasise as the hero line (navy) with the rest as grey
   * context. Defaults to the series labelled "Sector" when one exists.
   */
  hero?: string;
  /** On-chart annotations (dashed line + optional band + mono note). */
  annotations?: ChartAnnotation[];
}


// Fixed display order for the bank-group series (Sector, then the deposit-
// ownership trio, then participation/dev). Series whose label isn't listed keep
// their original order (single-series, TL/FX, consumer-segment charts, …).
const BANK_GROUP_ORDER = ["Sector", "State", "Domestic", "Foreign", "Participation", "Dev & Inv"];

/**
 * End-dot: a small filled circle drawn at the series' last point only (r=0
 * elsewhere so Recharts always gets a valid SVG element). Passed via the
 * element form `dot={<EndDot … />}` — Recharts clones it per point, injecting
 * `cx/cy/index/value`. `dim` mirrors the line opacity so an isolated series
 * fades its dot too.
 */
function EndDot(props: {
  cx?: number;
  cy?: number;
  index?: number;
  value?: number | null;
  color?: string;
  bg?: string;
  lastIndex?: number;
  dim?: number;
}) {
  const { cx, cy, index, value, color, bg, lastIndex, dim = 1 } = props;
  const show =
    index === lastIndex && value != null && cx != null && cy != null;
  return (
    <circle
      cx={cx}
      cy={cy}
      r={show ? 3 : 0}
      fill={color}
      fillOpacity={show ? dim : 0}
      stroke={bg}
      strokeWidth={show ? 1.5 : 0}
    />
  );
}

export default function TrendChart({
  data,
  seriesLabels,
  title,
  description,
  source,
  plain = false,
  yFormat = "raw",
  decimals = 2,
  zeroLine = false,
  height = 320,
  hero,
  annotations,
}: Props) {
  const tx = useText();
  const t = useChartTheme();
  // Hovering a readout entry emphasises that line and fades the rest;
  // clicking pins the isolation.
  const [hovered, setHovered] = useState<string | null>(null);
  const [pinned, setPinned] = useState<string | null>(null);
  const active = hovered ?? pinned;

  // Window to the dashboard's global date range (filter rows before pivoting).
  const { filtered } = useRangeFilter(data, (r) => r.period);

  // Pivot long → wide: { period, "10001": v, "10003": v, ... }
  // Order series by BANK_GROUP_ORDER (by label); unknown labels keep their order.
  const rank = (code: string) => {
    const i = BANK_GROUP_ORDER.indexOf(seriesLabels[code]);
    return i === -1 ? Number.MAX_SAFE_INTEGER : i;
  };
  const codes = Object.keys(seriesLabels).sort((a, b) => rank(a) - rank(b));
  type Wide = { period: string; [code: string]: string | number | null };
  const byPeriod = new Map<string, Wide>();
  for (const r of filtered) {
    if (!byPeriod.has(r.period)) byPeriod.set(r.period, { period: r.period });
    byPeriod.get(r.period)![r.bank_type_code] = r.value;
  }
  const wide = Array.from(byPeriod.values()).sort((a, b) =>
    a.period.localeCompare(b.period),
  );

  const formatters = useChartFormat();
  const fmt = formatters[yFormat];
  const lastIdx = wide.length - 1;

  const periods = useMemo(() => wide.map((row) => row.period), [wide]);
  const { focus, handlers, ref } = usePlotFocus(periods);
  const calendar = isoPeriods(periods);
  const timeTicks = useMemo(() => sectorTimeTicks(periods), [periods]);
  const scale = useMemo(
    () => sectorTrendScale(wide.flatMap((row) => codes.map((c) => (typeof row[c] === "number" ? (row[c] as number) : null))), [], zeroLine),
    [wide, codes, zeroLine],
  );
  const allMonthStart = calendar && periods.every((p) => p.length === 7 || p.slice(8, 10) === "01");
  const dateText = (p: string) => tx(allMonthStart ? p.slice(0, 7) : p);
  const latest = periods.at(-1) ?? null;
  // Every text the readout can show, so it reserves room for the longest
  // and nothing moves as the pointer crosses the plot (see SteadyText).
  const locale = useLocale();
  const readoutSizes = useMemo(() => ({
    heading: [...periods.map(dateText), ...(latest ? [tx("Latest · {0}", { 0: dateText(latest) })] : [])],
    entries: new Map(codes.map((key) => [key, readingTexts(wide, "period", key, (v) => fmt(v, decimals), dateText)])),
  }),
  // The formatters are rebuilt every render but depend only on the locale.
  // `wide` is rebuilt every render; it changes only with these.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  [filtered, seriesLabels, locale, yFormat, decimals]);
  const heading = focus
    ? dateText(focus)
    : latest
      ? tx("Latest · {0}", { 0: dateText(latest) })
      : undefined;

  // Emphasis changes line weight; series identity stays stable at every width.
  const heroKey = hero ?? codes.find((c) => seriesLabels[c] === "Sector") ?? null;
  const heroMode = heroKey != null && codes.length > 1;
  const lineColor = (code: string, i: number): string =>
    seriesColor(t, code, i, seriesLabels[code]);

  return (
    <ChartCard title={tx(title)} description={tx(description)} source={tx(source)} plain={plain}>
      <div ref={ref} className="chart-split">
      <ChartData
        table={wideToTable(
          wide,
          { key: "period", label: "Period" },
          codes.map((c) => ({ key: c, label: seriesLabels[c] })),
        )}
      />
      <div data-chart-split>
      <ChartReadout
        heading={heading}
        headingSizes={readoutSizes.heading}
        focused={focus != null}
        entries={codes.map((code, i) => {
          const reading = plotReading(wide, "period", code, focus);
          return {
            key: code,
            name: tx(seriesLabels[code]),
            value: reading ? fmt(reading.value, decimals) : "—",
            color: lineColor(code, i),
            note: reading?.lagged ? dateText(reading.period) : undefined,
            sizes: readoutSizes.entries.get(code)?.values,
            noteSizes: readoutSizes.entries.get(code)?.notes,
          };
        })}
        active={active}
        pinned={pinned}
        onHover={setHovered}
        onPin={(code) => setPinned((p) => (p === code ? null : code))}
      />
      <div
        data-chart-plot="history"
        style={{ "--plot-h": `${height}px`, height: "var(--sector-chart-height, var(--plot-h))", touchAction: "pan-y" } as React.CSSProperties}
        {...handlers}
      >
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart
            data={wide}
            margin={{ top: 10, right: 16, left: PLOT_MARGIN_LEFT, bottom: 4 }}
          >
            {/* Horizontal hairlines only — drop the vertical grid + axis lines. */}
            <CartesianGrid vertical={false} stroke={t.grid} />
            <XAxis
              dataKey="period"
              {...(calendar ? { ticks: timeTicks.ticks, interval: 0 } : { minTickGap: 48 })}
              tickFormatter={(value) =>
                calendar && timeTicks.unit === "year"
                  ? String(value).slice(0, 4)
                  : tx(calendar ? String(value).slice(0, 7) : String(value))
              }
              tick={{ fontSize: 12, fill: t.inkMuted, fontFamily: SANS }}
              tickMargin={12}
              axisLine={false}
              tickLine={false}
            />
            <YAxis
              width={Y_AXIS_WIDTH}
              domain={scale.domain}
              ticks={scale.ticks}
              allowDataOverflow
              tick={{ fontSize: 12, fill: t.inkMuted, fontFamily: SANS }}
              tickFormatter={(v) => fmt(v, tickDecimals(scale.step))}
              tickMargin={9}
              axisLine={false}
              tickLine={false}
            />
            {zeroLine && <ReferenceLine y={0} stroke={t.reference} strokeDasharray="4 4" />}
            {renderAnnotations(annotations, wide, "period", t)}
            {codes.length === 1
              ? (() => {
                  // Lone series → a soft area fill under a primary line.
                  const code = codes[0];
                  const color = seriesColor(t, code, 0, seriesLabels[code]);
                  const gid = `trend-area-${code.replace(/[^a-z0-9]/gi, "")}`;
                  return (
                    <>
                      <defs>
                        <linearGradient id={gid} x1="0" y1="0" x2="0" y2="1">
                          <stop offset="0%" stopColor={color} stopOpacity={0.12} />
                          <stop offset="100%" stopColor={color} stopOpacity={0} />
                        </linearGradient>
                      </defs>
                      <Area
                        type="linear"
                        dataKey={code}
                        name={tx(seriesLabels[code])}
                        stroke={color}
                        strokeWidth={2.5}
                        strokeLinecap="round"
                        strokeLinejoin="round"
                        fill={`url(#${gid})`}
                        dot={<EndDot color={color} bg={t.tooltipBg} lastIndex={lastIdx} />}
                        activeDot={false}
                        isAnimationActive={false}
                      />
                    </>
                  );
                })()
              : codes.map((code, i) => {
                  const color = lineColor(code, i);
                  const opacity = active && active !== code ? 0.18 : 1;
                  const width = heroMode
                    ? code === heroKey
                      ? 2.5
                      : active === code
                        ? 2.25
                        : 1.75
                    : (seriesLabels[code] === "Sector" ? 2.5 : 2) +
                      (active === code ? 0.75 : 0);
                  return (
                    <Line
                      key={code}
                      type="linear"
                      dataKey={code}
                      name={tx(seriesLabels[code])}
                      stroke={color}
                      strokeWidth={width}
                      strokeOpacity={opacity}
                      strokeLinecap="round"
                      strokeLinejoin="round"
                      dot={<EndDot color={color} bg={t.tooltipBg} lastIndex={lastIdx} dim={opacity} />}
                      activeDot={false}
                      isAnimationActive={false}
                    />
                  );
                })}
            {focus && <ReferenceLine x={focus} {...crosshairCursor(t)} />}
            {focus && codes.map((code, i) => {
              const value = wide.find((row) => row.period === focus)?.[code];
              return typeof value === "number" ? (
                <ReferenceDot key={`focus-${code}`} x={focus} y={value} r={4}
                  fill={lineColor(code, i)} stroke={t.tooltipBg} strokeWidth={2} ifOverflow="visible" />
              ) : null;
            })}
          </ComposedChart>
        </ResponsiveContainer>
      </div>
      </div>
      </div>
    </ChartCard>
  );
}
