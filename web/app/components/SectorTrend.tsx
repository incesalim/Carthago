"use client";

import { useEffect, useMemo, useRef, useState, type PointerEvent as ReactPointerEvent, type ReactNode } from "react";
import {
  CartesianGrid, Line, LineChart, ReferenceArea, ReferenceDot, ReferenceLine,
  ResponsiveContainer, XAxis, YAxis,
} from "recharts";
import { ChartCard } from "@/app/components/ui/chart-card";
import { ChartData } from "@/app/components/ui/chart-csv";
import { type ChartAnnotation } from "@/app/components/chart-end-labels";
import { crosshairCursor, PLOT_MARGIN_LEFT, seriesColor, useChartTheme, Y_AXIS_WIDTH } from "@/app/lib/chart-theme";
import { type FormatKind } from "@/app/lib/chart-format";
import { wideToTable } from "@/app/lib/chart-csv";
import { useRangeFilter } from "@/app/lib/use-date-range";
import {
  pivotSectorTrend, sectorCadence, sectorLatestValues, sectorSeriesCodes,
  sectorTimeTicks, sectorTrendScale, sectorValuesAt, type SectorTrendPoint, type SectorTrendReference,
} from "@/app/lib/sector-trend";
import { useChartFormat } from "@/i18n/use-chart-format";
import { useText } from "@/i18n/use-text";
import { metric as metricDef, metricCaption, type MetricId } from "@/app/lib/metric-registry";
import styles from "./sector-trend.module.css";

export interface SectorTrendProps {
  data: SectorTrendPoint[];
  /** A registered figure: sets the format and precision, and prints its built caption as the source line unless `source` is given. */
  metric?: MetricId;
  seriesLabels?: Record<string, string>;
  title?: ReactNode;
  description?: ReactNode;
  source?: ReactNode;
  yFormat?: FormatKind;
  decimals?: number;
  zeroLine?: boolean;
  height?: number;
  hero?: string;
  references?: SectorTrendReference[];
  deltaPeriods?: number;
  deltaLabel?: string;
  /** Preserve a pre-existing comparison's published-observation lookback. */
  deltaBasis?: "periods" | "published";
  deltaFromFullHistory?: boolean;
  /** Combined trends for direct comparisons; facets for individual group histories. */
  mode?: "trend" | "groups";
  plain?: boolean;
  annotations?: ChartAnnotation[];
  referencePeriod?: string;
  referenceLabel?: string;
}

const SANS = "var(--font-sans), ui-sans-serif, sans-serif";
const NO_LABELS: Record<string, string> = {};
const NO_REFERENCES: SectorTrendReference[] = [];

function EndPoint({ cx, cy, index, value, lastIndex, color, background, opacity = 1 }: {
  cx?: number; cy?: number; index?: number; value?: number | null;
  lastIndex: number; color: string; background: string; opacity?: number;
}) {
  const visible = index === lastIndex && typeof value === "number" && cx != null && cy != null;
  return <circle cx={cx} cy={cy} r={visible ? 3.5 : 0} fill={color} stroke={background}
    strokeWidth={visible ? 1.5 : 0} opacity={visible ? opacity : 0} />;
}

/** Sector charts pair readable histories with a current, precisely labelled comparison. */
export default function SectorTrend({
  data, metric, seriesLabels = NO_LABELS, title, description, source: sourceProp,
  yFormat: yFormatProp, decimals: decimalsProp, zeroLine = false, height, hero,
  references = NO_REFERENCES, deltaPeriods, deltaLabel, deltaBasis = "periods", deltaFromFullHistory = false, mode = "trend", plain = true,
  annotations, referencePeriod, referenceLabel,
}: SectorTrendProps) {
  const tx = useText();
  const def = metric ? metricDef(metric) : null;
  const yFormat = yFormatProp ?? def?.format ?? "raw";
  const decimals = decimalsProp ?? def?.decimals ?? 1;
  const source = sourceProp ?? (metric ? metricCaption(metric, tx) : undefined);
  const theme = useChartTheme();
  const formatters = useChartFormat();
  const formatValue = (value: number) => formatters[yFormat](value, decimals);
  const { filtered } = useRangeFilter(data, (row) => row.period);
  const codes = useMemo(() => sectorSeriesCodes(data, seriesLabels), [data, seriesLabels]);
  const wide = useMemo(() => pivotSectorTrend(filtered, codes), [filtered, codes]);
  const latest = useMemo(() => {
    const current = sectorLatestValues(filtered, codes, deltaPeriods, deltaBasis);
    if (!deltaFromFullHistory) return current;
    const history = sectorLatestValues(data, codes, deltaPeriods, deltaBasis);
    return current.map((entry) => ({ ...entry, delta: history.find((row) => row.code === entry.code && row.period === entry.period)?.delta ?? null }));
  }, [filtered, codes, deltaPeriods, deltaBasis, deltaFromFullHistory, data]);
  const scale = useMemo(() => sectorTrendScale(filtered.map((row) => row.value), references, zeroLine), [filtered, references, zeroLine]);
  const heroCode = hero ?? codes.find((code) => seriesLabels[code] === "Sector") ?? null;
  const latestPeriod = wide.at(-1)?.period ?? null;
  const groups = mode === "groups" && codes.length > 1;
  const compact = !groups && codes.length <= 3;
  const [hovered, setHovered] = useState<string | null>(null);
  // The period under the cursor or finger. The readout follows it; nothing
  // floats over the plot, so the line next to the point stays visible.
  const [focus, setFocus] = useState<string | null>(null);
  // Pointer events, not Recharts' mouse/touch hooks: one path for mouse, pen
  // and finger. The plot's edges come from its own gridline, so the period
  // under the pointer is exact whatever width the y-axis took.
  const touchHold = useRef(false);
  const ownDown = useRef<Event | null>(null);
  const focusFromPointer = (event: ReactPointerEvent<HTMLDivElement>) => {
    const grid = event.currentTarget.querySelector<SVGLineElement>(".recharts-cartesian-grid-horizontal line");
    const svg = grid?.ownerSVGElement;
    if (!grid || !svg || wide.length === 0) return;
    const box = svg.getBoundingClientRect();
    const left = box.left + Number(grid.getAttribute("x1"));
    const right = box.left + Number(grid.getAttribute("x2"));
    const t = Math.min(1, Math.max(0, (event.clientX - left) / Math.max(1, right - left)));
    setFocus(wide[Math.round(t * (wide.length - 1))]?.period ?? null);
  };
  const pointerHandlers = {
    onPointerMove: focusFromPointer,
    onPointerDown: (event: ReactPointerEvent<HTMLDivElement>) => {
      touchHold.current = event.pointerType !== "mouse";
      ownDown.current = event.nativeEvent;
      focusFromPointer(event);
    },
    onPointerLeave: () => { if (!touchHold.current) setFocus(null); },
  };
  // A finger leaves the reading where it lifted; the next touch elsewhere clears it.
  const plotsRef = useRef<HTMLDivElement | null>(null);
  useEffect(() => {
    if (focus == null || !touchHold.current) return;
    const clear = (event: PointerEvent) => {
      // The touch that set the reading reaches the document too, after its
      // target may already have re-rendered away: skip that one event.
      if (event === ownDown.current) return;
      if (!plotsRef.current?.contains(event.target as Node)) { touchHold.current = false; setFocus(null); }
    };
    document.addEventListener("pointerdown", clear);
    return () => document.removeEventListener("pointerdown", clear);
  }, [focus]);
  const timeTicks = useMemo(() => sectorTimeTicks(wide.map((row) => row.period)), [wide]);
  const cadence = useMemo(() => sectorCadence(wide.map((row) => row.period)), [wide]);
  const readout = useMemo(() => {
    const at = sectorValuesAt(deltaFromFullHistory ? data : filtered, codes, focus, deltaPeriods, deltaBasis);
    return at;
  }, [data, filtered, codes, focus, deltaPeriods, deltaBasis, deltaFromFullHistory]);
  const [pinned, setPinned] = useState<string | null>(null);
  const selected = hovered ?? pinned;
  const name = (code: string) => tx(seriesLabels[code] ?? code);
  const color = (code: string) => seriesColor(theme, code, codes.indexOf(code), seriesLabels[code]);
  const toggle = (code: string) => setPinned((previous) => previous === code ? null : code);
  const finiteValues = latest.filter((entry) => entry.value != null);
  const railEntries = groups ? [...latest].sort((a, b) => {
    if (a.code === heroCode) return -1;
    if (b.code === heroCode) return 1;
    return (b.value ?? -Infinity) - (a.value ?? -Infinity);
  }) : latest;
  const lastIndexes = new Map(latest.map((entry) => [entry.code, wide.findIndex((row) => row.period === entry.period)]));
  const tickUnit = yFormat === "trn" ? 1_000_000 : yFormat === "bn" ? 1_000 : 1;
  const axisStep = scale.step / tickUnit;
  const tickDecimals = [0, 1, 2, 3, 4, 5, 6].find((places) => Math.abs(axisStep * 10 ** places - Math.round(axisStep * 10 ** places)) < 1e-8) ?? 6;
  const formatTick = (value: number) => formatters[yFormat](value, tickDecimals);
  const formatDelta = (value: number) => {
    // A change that rounds to zero carries no sign.
    const sign = Math.abs(value) < 0.5 * 10 ** -decimals ? "" : value < 0 ? "−" : "+";
    const signed = `${sign}${formatters.raw(Math.abs(value), decimals)}`;
    return yFormat === "pct" || yFormat === "rate" ? tx("{0} pp", { 0: signed })
      : `${sign}${formatters[yFormat](Math.abs(value), decimals)}`;
  };
  const single = codes.length === 1;
  const changeText = (value: number) => tx(`{0} on the ${cadence}`, { 0: formatDelta(value) });
  const deltaText = (value: number) => {
    const m = /^(\d+)\s*([dwmqy])$/.exec(deltaLabel ?? "");
    if (!m) return deltaLabel ? `${formatDelta(value)} · ${tx(deltaLabel)}` : formatDelta(value);
    const unit = { d: "days", w: "weeks", m: "months", q: "quarters", y: "years" }[m[2] as "d" | "w" | "m" | "q" | "y"];
    return tx(`{0} over {1} ${unit}`, { 0: formatDelta(value), 1: m[1] });
  };
  const markerEvents = [
    ...(annotations ?? []),
    ...(referencePeriod ? [{ period: referencePeriod, label: referenceLabel }] : []),
  ].filter((event) => wide.length > 0 && event.period >= wide[0].period && event.period <= wide[wide.length - 1].period);

  const referenceMarks = (small: boolean) => <>
    {zeroLine && !references.some((reference) => reference.value === 0) && <ReferenceLine y={0} stroke={theme.reference} strokeDasharray="4 4" />}
    {references.filter((reference) => Number.isFinite(reference.value)).map((reference, i) => <ReferenceLine
      key={`ref-${i}`} y={reference.value} stroke={theme.warning} strokeDasharray="5 4" strokeWidth={1.5}
      label={small ? undefined : { value: /\d/.test(tx(reference.label)) ? tx(reference.label) : `${tx(reference.label)} ${formatValue(reference.value)}`, position: "insideTopRight", fill: theme.inkMuted, fontSize: 12, fontFamily: SANS }}
    />)}
    {markerEvents.flatMap((event, i) => {
      const start = wide.find((row) => row.period >= event.period)?.period;
      const end = event.endPeriod ? wide.find((row) => row.period >= event.endPeriod!)?.period ?? latestPeriod : null;
      return [
        ...(end ? [<ReferenceArea key={`event-area-${i}`} x1={start} x2={end} fill={theme.cursor} stroke="none" />] : []),
        <ReferenceLine key={`event-${i}`} x={start} stroke={theme.reference} strokeDasharray="4 4"
          label={!small && event.label ? { value: tx(event.label), position: "insideTopLeft", fill: theme.inkMuted, fontSize: 12, fontFamily: SANS } : undefined} />,
      ];
    })}
  </>;

  const plot = (visibleCodes: string[], small = false) => <ResponsiveContainer width="100%" height="100%" minWidth={0}>
    <LineChart data={wide}
      margin={{ top: references.length || markerEvents.length ? 24 : 14, right: 18, bottom: 8, left: PLOT_MARGIN_LEFT }} accessibilityLayer>
      <CartesianGrid vertical={false} stroke={theme.grid} />
      <XAxis dataKey="period" axisLine={false} tickLine={false} tickMargin={12}
        ticks={timeTicks.ticks} interval={small && timeTicks.ticks.length > 4 ? 1 : 0}
        tick={{ fontFamily: SANS, fontSize: 12, fill: theme.inkMuted }}
        tickFormatter={(period) => timeTicks.unit === "year" ? String(period).slice(0, 4) : tx(String(period).slice(0, 7))} />
      <YAxis width={Y_AXIS_WIDTH} domain={scale.domain} ticks={scale.ticks} allowDataOverflow
        tickMargin={9} axisLine={false} tickLine={false}
        tick={{ fontFamily: SANS, fontSize: 12, fill: theme.inkMuted }}
        tickFormatter={formatTick} />
      {referenceMarks(small)}
      {focus && <ReferenceLine x={focus} {...crosshairCursor(theme)} />}
      {focus && visibleCodes.map((code) => {
        const value = wide.find((row) => row.period === focus)?.[code];
        return typeof value === "number" ? <ReferenceDot key={`focus-${code}`} x={focus} y={value} r={4}
          fill={color(code)} stroke={theme.tooltipBg} strokeWidth={2} ifOverflow="visible" /> : null;
      })}
      {small && heroCode && !visibleCodes.includes(heroCode) && <Line
        dataKey={heroCode} name={name(heroCode)} type="linear" stroke={theme.contextActive} strokeWidth={1.5}
        strokeOpacity={0.48} strokeDasharray="4 4" connectNulls={false} dot={false} activeDot={false} isAnimationActive={false} />}
      {visibleCodes.map((code) => {
        const opacity = selected && selected !== code ? 0.24 : 1;
        return <Line key={code} dataKey={code} name={name(code)} type="linear"
          stroke={color(code)} strokeWidth={code === heroCode || selected === code ? 3 : 2}
          strokeOpacity={opacity} strokeLinecap="round" strokeLinejoin="round"
          connectNulls={false} isAnimationActive={false} onClick={() => toggle(code)}
          dot={<EndPoint lastIndex={lastIndexes.get(code) ?? -1} color={color(code)} background={theme.tooltipBg} opacity={opacity} />}
          activeDot={{ r: 4, fill: color(code), stroke: theme.tooltipBg, strokeWidth: 2 }} />;
      })}
    </LineChart>
  </ResponsiveContainer>;

  return <ChartCard title={title} description={description} source={source} plain={plain}
    className={styles.card} bodyClassName={styles.body}>
    <ChartData table={wideToTable(wide, { key: "period", label: "Period" }, codes.map((code) => ({ key: code, label: seriesLabels[code] ?? code })))} />
    {groups && heroCode && <p className={styles.comparisonNote}><i />{tx("Sector reference")} · {tx("Shared scale")}</p>}
    {finiteValues.length === 0 ? <p className={styles.empty}>{tx("No published observations in the selected period.")}</p> :
      <div className={styles.layout} data-sector-trend-mode={groups ? "groups" : "trend"} data-compact={compact || undefined}
        onKeyDown={(event) => { if (event.key === "Escape") { setPinned(null); setHovered(null); } }}>
        <div className={styles.histories} ref={plotsRef}>
          {groups && <div className={styles.railHeading} data-focus={focus != null || undefined} aria-live="polite">
            <span>{focus ? tx(focus) : latestPeriod ? tx("Latest · {0}", { 0: tx(latestPeriod) }) : "—"}</span>
          </div>}
          {groups ? <div className={styles.facets}>
            {codes.map((code) => <section className={styles.facet} key={code} data-hero={code === heroCode || undefined}>
              <button className={styles.facetTitle} type="button" aria-pressed={pinned === code}
                onMouseEnter={() => setHovered(code)} onMouseLeave={() => setHovered(null)}
                onFocus={() => setHovered(code)} onBlur={() => setHovered(null)} onClick={() => toggle(code)}>
                <span className={styles.keyMark} style={{ background: color(code) }} />
                <span className={styles.facetName}>{name(code)}</span>
                {(() => { const at = readout.find((row) => row.code === code); return <strong className={styles.facetValue}>{at?.value == null ? "—" : formatValue(at.value)}</strong>; })()}
              </button>
              {(() => {
                const at = readout.find((row) => row.code === code);
                if (!at || (at.change == null && at.delta == null)) return null;
                return <p className={styles.facetNote}>
                  {at.change != null && deltaPeriods !== 1 && <span>{changeText(at.change)}</span>}
                  {deltaPeriods != null && at.delta != null && <span>{deltaText(at.delta)}</span>}
                </p>;
              })()}
              <div className={styles.facetPlot} data-chart-plot="facet" style={{ height: "var(--sector-chart-height, 180px)" }} {...pointerHandlers}>{plot([code], true)}</div>
            </section>)}
          </div> : <div className={styles.plot} data-chart-plot="history" style={{ height: `var(--sector-chart-height, ${height ?? 320}px)` }} {...pointerHandlers}>{plot(codes)}</div>}
        </div>
        {groups ? null : <aside className={styles.rail} aria-label={tx("Values")} aria-live="polite" data-single={single || undefined}>
          <div className={styles.railHeading} data-focus={focus != null || undefined}>
            <span>{focus ? tx(focus) : latestPeriod ? tx("Latest · {0}", { 0: tx(latestPeriod) }) : "—"}</span>
          </div>
          <div className={styles.entries}>
            {railEntries.map((base) => {
              const entry = readout.find((row) => row.code === base.code) ?? { ...base, change: null };
              const lagged = focus == null && entry.period && entry.period !== latestPeriod;
              const showChange = entry.change != null && deltaPeriods !== 1;
              return <button key={entry.code} type="button" className={styles.entry}
              data-hero={entry.code === heroCode || undefined} data-muted={selected != null && selected !== entry.code || undefined}
              aria-pressed={pinned === entry.code} onClick={() => toggle(entry.code)}
              onMouseEnter={() => setHovered(entry.code)} onMouseLeave={() => setHovered(null)}
              onFocus={() => setHovered(entry.code)} onBlur={() => setHovered(null)}>
              <span className={styles.entryHeading}>
                {!single && <span className={styles.keyMark} style={{ background: color(entry.code) }} />}
                {!single && <span className={styles.entryName}>{name(entry.code)}</span>}
                <strong className={styles.entryValue}>{entry.value == null ? "—" : formatValue(entry.value)}</strong>
              </span>
              {!compact && <span className={styles.dotTrack} aria-hidden="true">
                {references.map((reference, i) => <i className={styles.referenceTick} key={i}
                  style={{ left: `${(reference.value - scale.domain[0]) / (scale.domain[1] - scale.domain[0]) * 100}%`, borderColor: theme.warning }} />)}
                {entry.value != null && <i className={styles.dot} style={{ left: `${(entry.value - scale.domain[0]) / (scale.domain[1] - scale.domain[0]) * 100}%`, background: color(entry.code) }} />}
              </span>}
              {(showChange || deltaPeriods != null || lagged) && <span className={styles.entryNote}>
                {showChange && <span>{changeText(entry.change as number)}</span>}
                {deltaPeriods != null && entry.delta != null && <span>{deltaText(entry.delta)}</span>}
                {lagged && <span>{tx(entry.period as string)}</span>}
              </span>}
            </button>;
            })}
          </div>
          {!compact && <div className={styles.railScale} aria-hidden="true"><span>{formatTick(scale.domain[0])}</span><span>{formatTick(scale.domain[1])}</span></div>}
          {pinned && <button className={styles.reset} onClick={() => { setPinned(null); setHovered(null); }}>{tx("Reset selection")}</button>}
        </aside>}
      </div>}
  </ChartCard>;
}
