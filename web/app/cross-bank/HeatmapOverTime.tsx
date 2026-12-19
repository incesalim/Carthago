"use client";

/**
 * Cross-bank over-time heatmap — banks (rows) × quarters (columns) for ONE
 * selected metric.
 *
 * Layout rules (2026-12-19 redesign):
 *   • the table opens scrolled to its right edge, so the latest quarter is the
 *     first thing seen — it used to open on 2022 with today off-screen;
 *   • years head the quarters, and a pinned right-hand column gives the change
 *     over the last twelve quarters;
 *   • picks first with their colour dot, then bank-type groups whose heading
 *     row carries each quarter's median;
 *   • banks with under eight of the last twelve quarters filed fold away
 *     behind one row — a line of dashes told the reader nothing;
 *   • five-step tiles (scoreToTile), bare locale-formatted figures.
 */
import { useText } from "@/i18n/use-text";
import { Fragment, useEffect, useMemo, useRef, useState } from "react";
import type { MetricDef, MetricKey } from "@/app/lib/heatmap";
import {
  NO_DATA_FILL,
  formatMetricBare,
  formatMetricValue,
  median,
  metricUnitLabel,
  normalizeColumn,
  scoreToTile,
} from "@/app/lib/heatmap-normalize";
import { Segmented } from "@/app/components/ui";
import HeatmapLegend from "./HeatmapLegend";
import { PICK_COLORS } from "./picks";
import BankMark from "@/app/components/BankMark";

export interface HeatmapTimeRow {
  ticker: string;
  name: string;
  groupCode: string;
  groupLabel: string;
}

/** One (bank, period) panel cell with raw values aligned to METRIC_DEFS. */
export interface PanelCell {
  ticker: string;
  period: string;
  raw: (number | null)[];
}

interface Props {
  metrics: MetricDef[];
  banks: HeatmapTimeRow[];
  /** Quarters ascending, e.g. ["2022Q1", …, "2026Q1"]. */
  periods: string[];
  panel: PanelCell[];
  /** Tickers on the scorecard — pinned first, in their pick colour. */
  picks: string[];
  /** The metric on the grid — held by the board so it lives in the URL. */
  metricKey: MetricKey;
  onMetric: (k: MetricKey) => void;
}

/** Quarters the change column and the short-history fold look back over. */
const WINDOW = 12;
/** A bank with fewer filed quarters than this inside WINDOW is folded away. */
const MIN_FILED = 8;

function splitPeriod(p: string): { year: string; q: string } | null {
  const m = /^(\d{4})Q([1-4])$/.exec(p);
  return m ? { year: m[1], q: m[2] } : null;
}

// How the colour rank is computed — the same raw values, ranked over a
// different population. "panel" ranks every bank-quarter together (who is worst
// overall); "period" ranks banks within each quarter (a clean cross-section per
// column); "bank" ranks each bank against its OWN history, so one bank's path
// uses the full ramp (spotting that bank deteriorating).
type ScaleMode = "panel" | "period" | "bank";

const SCALE_LABELS: Record<ScaleMode, string> = {
  panel: "Whole panel",
  period: "Within each quarter",
  bank: "Bank’s own history",
};

export default function HeatmapOverTime({ metrics, banks, periods, panel, picks, metricKey, onMetric }: Props) {
  const tx = useText();
  const [scaleMode, setScaleMode] = useState<ScaleMode>("panel");
  const [showShort, setShowShort] = useState(false);
  const scroller = useRef<HTMLDivElement>(null);
  const metric = metrics.find((m) => m.key === metricKey) ?? metrics[0];
  const ci = metrics.findIndex((m) => m.key === metric.key);
  const neutral = metric.direction === "neutral";
  const pointsUnit = metric.unit === "pct" || metric.unit === "pts";

  // Raw value + 0..1 score per (ticker|period). The score's population depends
  // on scaleMode: the whole panel, or per-bank / per-quarter groups normalized
  // independently so each group spans the full colour range.
  const { rawByKey, scoreByKey } = useMemo(() => {
    const rawMap = new Map<string, number | null>();
    const scoreMap = new Map<string, number | null>();
    panel.forEach((c) => rawMap.set(`${c.ticker}|${c.period}`, c.raw[ci]));

    if (scaleMode === "panel") {
      const scores = normalizeColumn(panel.map((c) => c.raw[ci]), metric.direction);
      panel.forEach((c, i) => scoreMap.set(`${c.ticker}|${c.period}`, scores[i]));
    } else {
      const groups = new Map<string, PanelCell[]>();
      for (const c of panel) {
        const g = scaleMode === "bank" ? c.ticker : c.period;
        (groups.get(g) ?? groups.set(g, []).get(g)!).push(c);
      }
      for (const cells of groups.values()) {
        const scores = normalizeColumn(cells.map((c) => c.raw[ci]), metric.direction);
        cells.forEach((c, i) => scoreMap.set(`${c.ticker}|${c.period}`, scores[i]));
      }
    }
    return { rawByKey: rawMap, scoreByKey: scoreMap };
  }, [panel, ci, metric.direction, scaleMode]);

  const recent = periods.slice(-WINDOW);
  const valueAt = (t: string, p: string) => rawByKey.get(`${t}|${p}`) ?? null;
  const filedRecent = (t: string) => recent.filter((p) => valueAt(t, p) != null).length;

  /** Change over the window: latest quarter minus the first one filed in it. */
  const change = (t: string): number | null => {
    const last = valueAt(t, periods[periods.length - 1]);
    const firstP = recent.find((p) => valueAt(t, p) != null);
    const first = firstP ? valueAt(t, firstP) : null;
    if (last == null || first == null || firstP === periods[periods.length - 1]) return null;
    return last - first;
  };

  const pinned = useMemo(
    () => picks.map((t) => banks.find((b) => b.ticker === t)).filter((b): b is HeatmapTimeRow => b != null),
    [banks, picks],
  );
  const groups = useMemo(() => {
    const out: { code: string; label: string; all: HeatmapTimeRow[] }[] = [];
    for (const b of banks) {
      let g = out.find((x) => x.code === b.groupCode);
      if (!g) out.push((g = { code: b.groupCode, label: b.groupLabel, all: [] }));
      g.all.push(b);
    }
    return out;
  }, [banks]);
  const short = banks.filter((b) => !picks.includes(b.ticker) && filedRecent(b.ticker) < MIN_FILED);
  const isShort = (b: HeatmapTimeRow) => short.includes(b);

  // Open on the latest quarter: scroll the table to its right edge.
  useEffect(() => {
    const el = scroller.current;
    if (el) el.scrollLeft = el.scrollWidth;
  }, [metric.key, periods.length]);

  const years: { year: string; span: number }[] = [];
  for (const p of periods) {
    const y = splitPeriod(p)?.year ?? p;
    const last = years[years.length - 1];
    if (last && last.year === y) last.span++;
    else years.push({ year: y, span: 1 });
  }
  const quarterLabel = (p: string) => {
    const s = splitPeriod(p);
    if (!s) return p;
    return tx.locale === "tr" ? `${s.q}.Ç` : `Q${s.q}`;
  };
  const colSpan = periods.length + 2;
  const unit = metricUnitLabel(metric.unit);

  const deltaTone = (d: number | null) => {
    if (d == null || neutral || Math.abs(d) < 1e-9) return "text-muted-foreground";
    const worse = metric.direction === "higher_worse" ? d > 0 : d < 0;
    return worse ? "text-negative" : "text-positive";
  };
  const fmtDelta = (d: number | null) => {
    if (d == null) return "—";
    const s = formatMetricBare(Math.abs(d), metric.unit, metric.decimals, tx.locale);
    return d > 0 ? `+${s}` : d < 0 ? `−${s}` : s;
  };

  const row = (bank: HeatmapTimeRow, pinIndex: number | null) => {
    const d = change(bank.ticker);
    return (
      <tr key={bank.ticker}>
        <td className="sticky left-0 z-10 h-[34px] max-w-0 truncate whitespace-nowrap bg-card px-2.5">
          {pinIndex != null && (
            <span aria-hidden className="mr-2 inline-block size-2 rounded-full align-[1px]" style={{ background: PICK_COLORS[pinIndex] }} />
          )}
          <BankMark ticker={bank.ticker} className="mr-2 align-middle" />
          <span className={`text-[13.5px] text-foreground ${pinIndex != null ? "font-semibold" : "font-medium"}`}>{tx(bank.name)}</span>
          <span className="ml-1.5 text-[11.5px] tracking-wide text-faint max-sm:hidden">{tx(bank.ticker)}</span>
        </td>
        {periods.map((p) => {
          const raw = valueAt(bank.ticker, p);
          const tile = raw == null ? null : scoreToTile(scoreByKey.get(`${bank.ticker}|${p}`) ?? 0.5, neutral);
          return (
            <td
              key={p}
              title={tx("{0} · {1} · {2}: {3}", { 0: bank.name, 1: metric.label, 2: p, 3: formatMetricValue(raw, metric.unit, metric.decimals) })}
              style={tile ? { background: tile.bg, color: tile.fg } : { background: NO_DATA_FILL }}
              className="relative h-[34px] rounded-[3px] text-center text-[13px] tabular-nums"
            >
              {tile ? formatMetricBare(raw, metric.unit, metric.decimals, tx.locale) : <span className="sr-only">{tx("No data")}</span>}
            </td>
          );
        })}
        <td className={`sticky right-0 z-10 bg-card px-2 text-center text-[13px] font-semibold tabular-nums ${deltaTone(d)}`}>
          {fmtDelta(d)}
        </td>
      </tr>
    );
  };

  const headingRow = (key: string, label: string, note: string, list: HeatmapTimeRow[] | null, first = false) => (
    <tr key={`h-${key}`}>
      {/* The label sits in the pinned first column even on a full-width
          heading, so it stays put while the table scrolls sideways. */}
      <td
        className={`sticky left-0 z-10 border-b border-border bg-card px-2.5 pb-1.5 ${first ? "pt-1.5" : "pt-4"} text-[13px] font-semibold text-foreground`}
      >
        {tx(label)}
        <span className="ml-1.5 font-normal text-faint">{tx(note)}</span>
      </td>
      {!list && <td colSpan={colSpan - 1} className="border-b border-border bg-card" />}
      {list && (
        <>
          {periods.map((p) => {
            const med = median(list.map((b) => valueAt(b.ticker, p)));
            return (
              <td key={p} className={`border-b border-border bg-card pb-1.5 ${first ? "pt-1.5" : "pt-4"} text-center text-[12.5px] tabular-nums text-muted-foreground`}>
                {med == null ? "" : formatMetricBare(med, metric.unit, metric.decimals, tx.locale)}
              </td>
            );
          })}
          <td className="sticky right-0 z-10 border-b border-border bg-card" />
        </>
      )}
    </tr>
  );

  const caption = {
    panel: neutral
      ? "Every bank-quarter ranked together, in fifths: darker is higher."
      : "Every bank-quarter ranked together, in fifths: dark red the worst 20%, dark green the best 20%.",
    period: neutral
      ? "Banks ranked within each quarter, in fifths: darker is higher."
      : "Banks ranked within each quarter, in fifths: dark red the quarter’s worst 20%, dark green its best.",
    bank: neutral
      ? "Each bank against its own history, in fifths: darker is higher."
      : "Each bank against its own history, in fifths: dark red the bank’s worst 20% of quarters, dark green its best.",
  }[scaleMode];

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <label htmlFor="heatmap-metric" className="text-[13px] text-muted-foreground">{tx("Metric")}</label>
        <select
          id="heatmap-metric"
          value={metricKey}
          onChange={(e) => onMetric(e.target.value as MetricKey)}
          className="h-8 rounded-md border border-border bg-card px-2 text-[13px] text-foreground"
        >
          {metrics.map((m) => (
            <option key={m.key} value={m.key}>
              {tx(m.label)}
            </option>
          ))}
        </select>
        <span className="text-[13px] text-muted-foreground">{tx("Colour scale")}</span>
        <Segmented<ScaleMode>
          aria-label="Colour scale"
          className="[&>button]:text-[13px]"
          value={scaleMode}
          onChange={setScaleMode}
          options={(["panel", "period", "bank"] as ScaleMode[]).map((m) => ({ value: m, label: SCALE_LABELS[m] }))}
        />
      </div>

      <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2">
        <p className="max-w-[62ch] text-[13px] leading-snug text-muted-foreground">
          {tx(caption)}{" "}
          {pointsUnit && tx("The right-hand column is the change over the last twelve quarters, in percentage points.")}
        </p>
        <HeatmapLegend
          mode={neutral ? "neutral" : "directional"}
          worse={scaleMode === "bank" ? "Its worst" : "Worse"}
          better={scaleMode === "bank" ? "Its best" : "Better"}
        />
      </div>

      <div ref={scroller} className="overflow-x-auto">
        <table
          className="table-fixed border-separate border-spacing-[2px]"
          style={{ width: `max(100%, ${230 + periods.length * 62 + 92}px)` }}
        >
          <colgroup>
            <col className="w-[230px] max-sm:w-[176px]" />
            {periods.map((p) => (
              <col key={p} />
            ))}
            <col className="w-[92px]" />
          </colgroup>
          <thead>
            <tr>
              <th className="sticky left-0 z-20 bg-card" />
              {years.map((y) => (
                <th key={y.year} colSpan={y.span} className="border-b border-border pb-1 text-center text-[12px] font-medium tabular-nums text-faint">
                  {tx(y.year)}
                </th>
              ))}
              <th className="sticky right-0 z-20 bg-card" />
            </tr>
            <tr>
              <th className="sticky left-0 z-20 border-b-[1.5px] border-foreground bg-card px-2.5 pb-2 pt-1.5 text-left align-bottom text-[13px] font-medium text-foreground">
                {tx("Bank")}
                {unit && <span className="ml-1.5 font-normal text-faint">{tx(unit)}</span>}
              </th>
              {periods.map((p) => (
                <th key={p} className="border-b-[1.5px] border-foreground pb-2 pt-1.5 text-center align-bottom text-[13px] font-medium tabular-nums text-foreground">
                  {tx(quarterLabel(p))}
                </th>
              ))}
              <th className="sticky right-0 z-20 border-b-[1.5px] border-foreground bg-card px-1 pb-2 pt-1.5 text-center align-bottom text-[12.5px] font-medium leading-tight text-foreground">
                {pointsUnit ? tx("12 quarters") : ""}
                {pointsUnit && <span className="mt-0.5 block text-[12px] font-normal text-faint">{tx("pp")}</span>}
              </th>
            </tr>
          </thead>
          <tbody>
            {pinned.length > 0 && (
              <>
                {headingRow("picks", "Your picks", tx(pinned.length === 1 ? "1 bank" : "{0} banks", { 0: pinned.length }), null, true)}
                {pinned.map((b, i) => row(b, i))}
              </>
            )}
            {groups.map((g, gi) => {
              const rest = g.all.filter((b) => !picks.includes(b.ticker) && !isShort(b));
              return (
                <Fragment key={g.code}>
                  {headingRow(g.code, g.label, "median", g.all, pinned.length === 0 && gi === 0)}
                  {rest.map((b) => row(b, null))}
                </Fragment>
              );
            })}
            {short.length > 0 && (
              <>
                <tr>
                  <td className="sticky left-0 z-10 overflow-visible whitespace-nowrap border-t border-border px-2.5 py-3">
                    <button
                      type="button"
                      onClick={() => setShowShort((s) => !s)}
                      aria-expanded={showShort}
                      className="text-left text-[13px] text-primary hover:underline"
                    >
                      {tx(showShort
                        ? "Hide the {0} banks with under eight of the last twelve quarters"
                        : "Show the {0} banks with under eight of the last twelve quarters", { 0: short.length })}
                      {!showShort && <span className="ml-1 text-faint">({short.map((b) => b.name).join(", ")})</span>}
                    </button>
                  </td>
                  <td colSpan={colSpan - 1} className="border-t border-border" />
                </tr>
                {showShort && short.map((b) => row(b, null))}
              </>
            )}
          </tbody>
        </table>
      </div>
      <p className="text-[12.5px] leading-relaxed text-faint">
        {tx("The table opens on the latest quarter; scroll left for earlier ones. A type’s median is over the banks that filed that quarter.")}
      </p>
    </div>
  );
}
