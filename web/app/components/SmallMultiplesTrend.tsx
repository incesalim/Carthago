"use client";

/**
 * One measure across several bank groups, faceted on a shared y-scale.
 *
 * The combined TrendChart remains the right form when the crossing of lines is
 * the question. This component is for the more common sector-page question:
 * how each ownership group moved, and how their latest levels compare. Keeping
 * one line per panel removes label collisions without surrendering a common
 * scale.
 *
 * Chart kit (2026-12-11): no tooltip. Every panel follows one shared focus
 * (`usePlotFocus`): the heading names the date, each panel shows its value,
 * change and peer band there, and a crosshair marks it on every panel.
 */
import { useMemo } from "react";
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
import { ChartCard } from "@/app/components/ui/chart-card";
import { ChartData } from "@/app/components/ui/chart-csv";
import { useChartFormat } from "@/i18n/use-chart-format";
import { useText } from "@/i18n/use-text";
import { usePlotFocus } from "@/app/components/use-plot-focus";
import { SteadyText, widestTexts } from "@/app/components/steady-text";
import {
  crosshairCursor,
  seriesColor,
  useChartTheme,
  PLOT_MARGIN_LEFT,
  Y_AXIS_WIDTH,
} from "@/app/lib/chart-theme";
import { groupSmallMultipleRows } from "@/app/lib/small-multiples";
import { type FormatKind } from "@/app/lib/chart-format";
import { useRangeFilter } from "@/app/lib/use-date-range";
import { isoPeriods, tickDecimals } from "@/app/lib/plot-reading";
import { sectorTimeTicks, sectorTrendScale } from "@/app/lib/sector-trend";

const SANS = "var(--font-sans), ui-sans-serif, sans-serif";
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
  /** One entity's different measures (a bank's ROE, NIM, CAR): draw every
   *  panel in the hero ink, since a colour per panel would mean nothing. */
  oneInk?: boolean;
  /** Per panel code, a limit by period (a regulatory cap, a floor): a dashed
   *  step line, and the panel reads the value against it instead of a change. */
  limits?: Record<string, { period: string; value: number | null }[]>;
  /** Names the limit in the key and the panel readout, e.g. "Cap". */
  limitLabel?: string;
  /** Names the line in the key when limits are drawn, e.g. "8-week growth". */
  valueLabel?: string;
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
  oneInk = false,
  limits,
  limitLabel = "Limit",
  valueLabel = "Value",
}: Props) {
  const tx = useText();
  const t = useChartTheme();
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
    const limitBy = new Map((limits?.[group.code] ?? []).map((l) => [l.period, l.value]));
    return {
      ...group,
      rows: group.rows.map((row) => {
        const b = byPeriod.get(row.period);
        return {
          ...row,
          band: b?.lo != null && b?.hi != null ? ([b.lo, b.hi] as [number, number]) : null,
          mid: b?.mid ?? null,
          limit: limitBy.get(row.period) ?? null,
        };
      }),
    };
  });
  const hasBands = grouped.some((group) => group.rows.some((row) => row.band != null));
  const hasLimits = grouped.some((group) => group.rows.some((row) => row.limit != null));

  // Every panel runs on the same periods, so one focus lines up across them;
  // a period a group did not report is a gap in its line, never a zero.
  const periods = useMemo(
    () => [...new Set(grouped.flatMap((group) => group.rows.map((row) => row.period)))].sort(),
    [grouped],
  );
  const aligned = grouped.map((group) => {
    const byPeriod = new Map(group.rows.map((row) => [row.period, row]));
    return periods.map((period) => byPeriod.get(period) ?? { period, value: null, band: null, mid: null, limit: null });
  });
  const { focus, handlers, ref } = usePlotFocus(periods);
  const calendar = isoPeriods(periods);
  const timeTicks = useMemo(() => sectorTimeTicks(periods), [periods]);
  const latest = periods.at(-1) ?? null;
  const formatChange = (delta: number) => yFormat === "pct"
    ? tx("{0} pp", { 0: signed(delta, formatters.raw(Math.abs(delta), decimals)) })
    : tx(signed(delta, fmt(Math.abs(delta), decimals)));

  // A panel's readout: the value at the focus (or the latest), and under it
  // the limit, the peer band (under the pointer) or the change. Written as
  // plain text so each panel can reserve the width of its longest line up
  // front (SteadyText): the title beside it then wraps the same way at every
  // period, and the plot under it never moves.
  type PanelRow = typeof grouped[number]["rows"][number];
  const valueText = (current: PanelRow | undefined) => current?.value != null ? tx(fmt(current.value, decimals)) : "—";
  const noteText = (rows: PanelRow[], at: number, focused: boolean) => {
    const current = at >= 0 ? rows[at] : undefined;
    if (hasLimits) {
      if (current?.limit == null) return "—";
      const limit = tx("{0} {1}", { 0: tx(limitLabel), 1: fmt(current.limit, decimals) });
      if (current.value == null) return limit;
      const gap = Math.abs(current.value - current.limit);
      const gapText = yFormat === "pct" ? tx("{0} pp", { 0: formatters.raw(gap, decimals) }) : fmt(gap, decimals);
      return `${limit} · ${tx(current.value > current.limit ? "{0} above" : "{0} below", { 0: gapText })}`;
    }
    if (focused && current?.band) return tx("Peers {0}–{1}", { 0: fmt(current.band[0], decimals), 1: fmt(current.band[1], decimals) });
    const prior = at >= deltaPeriods ? rows[at - deltaPeriods] : undefined;
    const delta = current?.value != null && prior?.value != null ? current.value - prior.value : null;
    return delta == null ? "—" : `${formatChange(delta)} · ${tx(deltaLabel)}`;
  };
  const panelSizes = (rows: PanelRow[]) => ({
    value: widestTexts(["—", ...rows.map((row) => valueText(row))]),
    note: widestTexts(["—", noteText(rows, rows.length - 1, false), ...rows.map((_, i) => noteText(rows, i, true))]),
  });
  const headingSizes = widestTexts([...periods.map((period) => tx(period)), ...(latest ? [tx("Latest · {0}", { 0: tx(latest) })] : [])], 6);

  const values = grouped.flatMap((group) => group.rows.flatMap((row) => row.value == null ? [] : [row.value]));
  // Nice, evenly stepped ticks from the kit's scale; the band counts too.
  const scaleOf = (rows: typeof grouped[number]["rows"][]) =>
    sectorTrendScale(rows.flat().flatMap((row) => [row.value, ...(row.band ?? []), row.limit]), [], zeroLine);
  const shared = scaleOf(grouped.map((group) => group.rows));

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
          hasLimits
            ? {
                columns: ["Period", "Series", "Value", limitLabel],
                rows: grouped.flatMap((group) =>
                  group.rows.map((row) => [row.period, tx(seriesLabels[group.code]), row.value, row.limit]),
                ),
              }
            : hasBands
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
      {hasLimits && (
        <div className="mb-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-[12px] text-muted-foreground" aria-hidden="true">
          <span className="inline-flex items-center gap-1.5">
            <span className="inline-block h-0.5 w-4 rounded bg-foreground" />
            {tx(valueLabel)}
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="inline-block w-4 border-t-2 border-dashed" style={{ borderColor: t.reference }} />
            {tx(limitLabel)}
          </span>
        </div>
      )}
      {values.length > 0 && (
        <div aria-live="polite" className={cn("mb-2 text-[13px] leading-5 tabular-nums", focus ? "text-foreground" : "text-muted-foreground")}>
          <SteadyText sizes={headingSizes}>{focus ? tx(focus) : latest ? tx("Latest · {0}", { 0: tx(latest) }) : null}</SteadyText>
        </div>
      )}
      <div
        ref={ref}
        data-small-multiples
        data-columns={columns}
        className={cn("grid grid-cols-1 border-l border-t border-hair", COLS[columns])}
      >
        {grouped.map((group, gi) => {
          // At rest: the latest value and its change. Under the pointer: the
          // focused period's value, its change from that point, and the band.
          const at = focus == null ? group.rows.length - 1 : group.rows.findIndex((row) => row.period === focus);
          const current = at >= 0 ? group.rows[at] : undefined;
          const sizes = panelSizes(group.rows);
          const isSector = seriesLabels[group.code] === "Sector";
          const color = oneInk ? t.hero : seriesColor(t, group.code, originalCodes.indexOf(group.code), seriesLabels[group.code]);
          const scale = independentScales ? scaleOf([group.rows]) : shared;
          return (
            <section
              key={group.code}
              className="min-w-0 border-b border-r border-hair px-3 pb-2.5 pt-2.5"
            >
              <div className="flex min-h-11 items-start justify-between gap-3">
                <div className="text-[13px] font-medium leading-5 text-foreground">
                  {tx(seriesLabels[group.code])}
                </div>
                <div className="shrink-0 text-right tabular-nums">
                  <div className="text-[17px] font-medium leading-6 text-foreground">
                    <SteadyText align="end" sizes={sizes.value}>{valueText(current)}</SteadyText>
                  </div>
                  <div className="text-[12px] leading-4 text-muted-foreground">
                    <SteadyText align="end" sizes={sizes.note}>{noteText(group.rows, at, focus != null)}</SteadyText>
                  </div>
                </div>
              </div>
              <div data-chart-plot="facet" style={{ height: `var(--sector-chart-height, ${height}px)`, touchAction: "pan-y" }} {...handlers}>
                <ResponsiveContainer width="100%" height="100%">
                  <ComposedChart data={aligned[gi]} margin={{ top: 7, right: 5, bottom: 4, left: PLOT_MARGIN_LEFT }}>
                    <CartesianGrid vertical={false} stroke={t.grid} />
                    <XAxis
                      dataKey="period"
                      {...(calendar
                        ? { ticks: timeTicks.ticks, interval: timeTicks.ticks.length > 4 && columns > 1 ? 1 : 0 }
                        : { interval: "preserveStartEnd" as const, minTickGap: 55 })}
                      tickFormatter={(value) => calendar && timeTicks.unit === "year" ? String(value).slice(0, 4) : tx(String(value).slice(0, 7))}
                      tick={{ fontSize: 12, fill: t.inkMuted, fontFamily: SANS }}
                      tickMargin={8}
                      axisLine={false}
                      tickLine={false}
                    />
                    <YAxis
                      domain={scale.domain}
                      ticks={scale.ticks.length > 4 ? scale.ticks.filter((_, i) => i % 2 === 0) : scale.ticks}
                      allowDataOverflow
                      width={Y_AXIS_WIDTH}
                      tickFormatter={(value) => fmt(Number(value), tickDecimals(scale.ticks.length > 4 ? scale.step * 2 : scale.step))}
                      tick={{ fontSize: 12, fill: t.inkMuted, fontFamily: SANS }}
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
                          fill: t.inkMuted,
                          fontSize: 12,
                          fontFamily: SANS,
                        } : undefined}
                      />
                    )}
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
                    {hasLimits && (
                      <Line
                        type="stepAfter"
                        dataKey="limit"
                        name="limit"
                        stroke={t.reference}
                        strokeWidth={1.5}
                        strokeDasharray="4 3"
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
                      activeDot={false}
                      connectNulls={false}
                      isAnimationActive={false}
                    />
                    {focus && <ReferenceLine x={focus} {...crosshairCursor(t)} />}
                    {focus && current?.value != null && current.period === focus && (
                      <ReferenceDot x={focus} y={current.value} r={4} fill={color}
                        stroke={t.tooltipBg} strokeWidth={2} ifOverflow="visible" />
                    )}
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
