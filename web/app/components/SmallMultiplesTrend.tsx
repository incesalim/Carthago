"use client";

/**
 * One measure across several bank groups, faceted on a shared y-scale.
 *
 * The combined TrendChart remains the right form when the crossing of lines is
 * the question. This component is for the more common sector-page question:
 * how each ownership group moved, and how their latest levels compare. Keeping
 * one line per panel removes label collisions without surrendering a common
 * scale.
 */
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { ChartCard } from "@/app/components/ui/chart-card";
import { ChartData } from "@/app/components/ui/chart-csv";
import { useChartFormat } from "@/i18n/use-chart-format";
import { useText } from "@/i18n/use-text";
import {
  crosshairCursor,
  seriesColor,
  tooltipStyles,
  useChartTheme,
  PLOT_MARGIN_LEFT,
  Y_AXIS_WIDTH,
} from "@/app/lib/chart-theme";
import { groupSmallMultipleRows } from "@/app/lib/small-multiples";
import { type FormatKind } from "@/app/lib/chart-format";
import { useRangeFilter } from "@/app/lib/use-date-range";
import { cn } from "@/app/lib/cn";

export interface SmallMultiplePoint {
  period: string;
  bank_type_code: string;
  value: number | null;
}

interface Props {
  data: SmallMultiplePoint[];
  seriesLabels: Record<string, string>;
  title?: React.ReactNode;
  description?: React.ReactNode;
  source?: React.ReactNode;
  yFormat?: FormatKind;
  decimals?: number;
  zeroLine?: boolean;
  deltaPeriods?: number;
  deltaLabel?: string;
  height?: number;
  columns?: 1 | 2 | 3;
  plain?: boolean;
  /** Shared event marker, for example a detected level shift. */
  referencePeriod?: string;
  referenceLabel?: string;
  /** One y-scale per panel, for panels that each show a DIFFERENT measure
   *  (a bank's ROE, NIM, CAR…). Panels of one measure keep the shared scale. */
  independentScales?: boolean;
  /** Per panel code, a peer band by period: middle half (lo–hi) and median.
   *  Drawn behind the line in a neutral grey; the panel's scale includes it. */
  bands?: Record<string, { period: string; lo: number | null; mid: number | null; hi: number | null }[]>;
  /** Names the band's universe in the key, e.g. "deposit banks". */
  bandLabel?: string;
}

const GROUP_ORDER = ["Sector", "State", "Private", "Domestic", "Foreign", "Participation", "Dev & Inv"];

const COLS: Record<1 | 2 | 3, string> = {
  1: "",
  2: "sm:grid-cols-2",
  3: "sm:grid-cols-2 xl:grid-cols-3",
};

function signed(value: number, formatted: string): string {
  const sign = value >= 0 ? "+" : "−";
  const clean = formatted.replace(/^[+−-]/, "");
  const prefix = clean.match(/^[^\d.,]+/)?.[0] ?? "";
  return `${prefix}${sign}${clean.slice(prefix.length)}`;
}

export default function SmallMultiplesTrend({
  data,
  seriesLabels,
  title,
  description,
  source,
  yFormat = "raw",
  decimals = 1,
  zeroLine = false,
  deltaPeriods = 12,
  deltaLabel = "12m",
  height = 142,
  columns = 3,
  plain = true,
  referencePeriod,
  referenceLabel,
  independentScales = false,
  bands,
  bandLabel,
}: Props) {
  const tx = useText();
  const t = useChartTheme();
  const tt = tooltipStyles(t);
  const formatters = useChartFormat();
  const fmt = formatters[yFormat];
  const { filtered } = useRangeFilter(data, (row) => row.period);

  const rank = (code: string) => {
    const i = GROUP_ORDER.indexOf(seriesLabels[code]);
    return i === -1 ? Number.MAX_SAFE_INTEGER : i;
  };
  const originalCodes = Object.keys(seriesLabels);
  const codes = [...originalCodes].sort((a, b) => rank(a) - rank(b));
  const grouped = groupSmallMultipleRows(filtered, codes).map((group) => {
    const byPeriod = new Map((bands?.[group.code] ?? []).map((b) => [b.period, b]));
    return {
      ...group,
      rows: group.rows.map((row) => {
        const b = byPeriod.get(row.period);
        return {
          ...row,
          band: b?.lo != null && b?.hi != null ? ([b.lo, b.hi] as [number, number]) : null,
          mid: b?.mid ?? null,
        };
      }),
    };
  });
  const hasBands = grouped.some((group) => group.rows.some((row) => row.band != null));

  const values = grouped.flatMap((group) => group.rows.flatMap((row) => row.value == null ? [] : [row.value]));
  let min = values.length ? Math.min(...values) : 0;
  let max = values.length ? Math.max(...values) : 1;
  if (zeroLine) {
    min = Math.min(0, min);
    max = Math.max(0, max);
  }
  const domainOf = (lo: number, hi: number): [number, number] => {
    if (zeroLine) {
      lo = Math.min(0, lo);
      hi = Math.max(0, hi);
    }
    const span = hi - lo || Math.max(Math.abs(hi), 1);
    return [lo - span * 0.08, hi + span * 0.08];
  };
  const domain = domainOf(min, max);

  return (
    <ChartCard
      title={tx(title)}
      description={tx(description)}
      source={tx(source)}
      plain={plain}
      bodyClassName="max-w-[64rem]"
    >
      <ChartData
        table={
          hasBands
            ? {
                columns: ["Period", "Group", "Value", "Peers, 25th percentile", "Peers, median", "Peers, 75th percentile"],
                rows: grouped.flatMap((group) =>
                  group.rows.map((row) => [row.period, tx(seriesLabels[group.code]), row.value, row.band?.[0] ?? null, row.mid, row.band?.[1] ?? null]),
                ),
              }
            : {
                columns: ["Period", "Group", "Value"],
                rows: grouped.flatMap((group) =>
                  group.rows.map((row) => [row.period, tx(seriesLabels[group.code]), row.value]),
                ),
              }
        }
      />
      {values.length === 0 && <p className="py-6 text-[13px] text-muted-foreground">{tx("No published observations in the selected period.")}</p>}
      {hasBands && (
        <div className="mb-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-[12px] text-muted-foreground" aria-hidden="true">
          <span className="inline-flex items-center gap-1.5">
            <span className="inline-block h-0.5 w-4 rounded bg-foreground" />
            {tx("This bank")}
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="inline-block h-2.5 w-4" style={{ background: t.reference, opacity: 0.3 }} />
            {bandLabel ? tx("Middle half of {0}", { 0: tx(bandLabel) }) : tx("Middle half of peers")}
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="inline-block w-4 border-t border-dashed" style={{ borderColor: t.reference }} />
            {tx("Peer median")}
          </span>
        </div>
      )}
      <div
        data-small-multiples
        data-columns={columns}
        className={cn("grid grid-cols-1 border-l border-t border-hair", COLS[columns])}
      >
        {grouped.map((group) => {
          const current = group.rows.at(-1);
          const prior = group.rows.at(-1 - deltaPeriods);
          const delta = current?.value != null && prior?.value != null ? current.value - prior.value : null;
          const isSector = seriesLabels[group.code] === "Sector";
          const color = seriesColor(t, group.code, originalCodes.indexOf(group.code), seriesLabels[group.code]);
          const own = group.rows.flatMap((row) => [row.value, ...(row.band ?? [])].filter((v): v is number => v != null));
          const panelDomain = independentScales && own.length ? domainOf(Math.min(...own), Math.max(...own)) : domain;
          return (
            <section
              key={group.code}
              className="min-w-0 border-b border-r border-hair px-3 pb-2.5 pt-2.5"
            >
              <div className="flex min-h-9 items-start justify-between gap-3">
                <div className="text-[11px] font-semibold leading-tight text-foreground">
                  {tx(seriesLabels[group.code])}
                </div>
                <div className="text-right font-mono tabular-nums">
                  <div className="text-[13px] font-semibold text-foreground">
                    {current?.value != null ? tx(fmt(current.value, decimals)) : "—"}
                  </div>
                  <div className="text-[12px] text-faint">
                    {delta == null ? "—" : <>{yFormat === "pct"
                      ? tx("{0} pp", { 0: signed(delta, formatters.raw(Math.abs(delta), decimals)) })
                      : tx(signed(delta, fmt(Math.abs(delta), decimals)))} · {tx(deltaLabel)}</>}
                  </div>
                </div>
              </div>
              <div data-chart-plot="facet" style={{ height: `var(--sector-chart-height, ${height}px)` }}>
                <ResponsiveContainer width="100%" height="100%">
                  <ComposedChart data={group.rows} margin={{ top: 7, right: 5, bottom: 4, left: PLOT_MARGIN_LEFT }}>
                    <CartesianGrid vertical={false} stroke={t.grid} />
                    <XAxis
                      dataKey="period"
                      interval="preserveStartEnd"
                      minTickGap={55}
                      tickFormatter={(value) => tx(String(value).slice(0, 7))}
                      tick={{ fontSize: 12, fill: t.axis, fontFamily: "var(--font-familjen), sans-serif" }}
                      tickMargin={5}
                      axisLine={false}
                      tickLine={false}
                    />
                    <YAxis
                      domain={panelDomain}
                      width={Y_AXIS_WIDTH}
                      tickCount={3}
                      tickFormatter={(value) => fmt(Number(value), 0)}
                      tick={{ fontSize: 12, fill: t.axis, fontFamily: "var(--font-familjen), sans-serif" }}
                      axisLine={false}
                      tickLine={false}
                    />
                    {zeroLine && <ReferenceLine y={0} stroke={t.reference} strokeDasharray="3 3" />}
                    {referencePeriod && (
                      <ReferenceLine
                        x={referencePeriod}
                        stroke={t.reference}
                        strokeDasharray="3 3"
                        label={isSector && referenceLabel ? {
                          value: tx(referenceLabel),
                          position: "insideTopRight",
                          fill: t.axis,
                          fontSize: 8,
                        } : undefined}
                      />
                    )}
                    <Tooltip
                      {...tt}
                      cursor={crosshairCursor(t)}
                      labelFormatter={(label) => tx(String(label))}
                      formatter={(value, name) =>
                        Array.isArray(value)
                          ? [`${fmt(Number(value[0]), decimals)} – ${fmt(Number(value[1]), decimals)}`, tx("Peers, middle half")]
                          : [fmt(Number(value), decimals), name === "mid" ? tx("Peer median") : tx(seriesLabels[group.code])]
                      }
                    />
                    {hasBands && (
                      <Area
                        dataKey="band"
                        name="band"
                        stroke="none"
                        fill={t.reference}
                        fillOpacity={0.3}
                        connectNulls={false}
                        isAnimationActive={false}
                        activeDot={false}
                      />
                    )}
                    {hasBands && (
                      <Line
                        type="linear"
                        dataKey="mid"
                        name="mid"
                        stroke={t.reference}
                        strokeWidth={1}
                        strokeDasharray="3 3"
                        dot={false}
                        activeDot={false}
                        connectNulls={false}
                        isAnimationActive={false}
                      />
                    )}
                    <Line
                      type="linear"
                      dataKey="value"
                      name={tx(seriesLabels[group.code])}
                      stroke={color}
                      strokeWidth={isSector ? 2.5 : 2}
                      strokeLinecap="round"
                      strokeLinejoin="round"
                      dot={false}
                      activeDot={{ r: 3, fill: color, stroke: t.tooltipBg, strokeWidth: 1.5 }}
                      connectNulls={false}
                      isAnimationActive={false}
                    />
                  </ComposedChart>
                </ResponsiveContainer>
              </div>
            </section>
          );
        })}
      </div>
    </ChartCard>
  );
}
