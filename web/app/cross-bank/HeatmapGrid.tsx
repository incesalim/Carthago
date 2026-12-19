"use client";

/**
 * Cross-bank snapshot grid — banks (rows) × metrics (columns) at the record
 * quarter, scored against the peer frame the scorecard is using.
 *
 * This is the EVIDENCE layer: the scorecard above it carries the comparison, so
 * the grid's job is to let you check any bank against any metric. Hence:
 *   • one metric FAMILY at a time — all 21 columns at once meant 14 of them
 *     lived behind a horizontal scroll nobody drags;
 *   • the picks pinned to the top, each with its scorecard colour dot;
 *   • the rest under bank-type headings that carry the type's median, instead
 *     of a coloured type pill on every row (the pills fought the heat colours
 *     and doubled each row's height);
 *   • five-step tiles (scoreToTile): each colour is a fifth of the banks shown;
 *   • the unit once in the header, bare locale-formatted figures in the cells.
 *
 * Scores are computed HERE, from the rows actually on screen, so the colour and
 * the rank can never describe a different population than the one displayed.
 */
import { useText } from "@/i18n/use-text";
import { Fragment, useMemo, useState } from "react";
import {
  METRIC_FAMILIES,
  type MetricDef,
  type MetricFamily,
  type MetricKey,
} from "@/app/lib/heatmap";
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
import { PICK_COLORS, type BoardBank } from "./picks";
import BankMark from "@/app/components/BankMark";

export interface HeatmapBankRow extends BoardBank {
  /** Raw values, aligned to the full METRIC_DEFS order. */
  raw: (number | null)[];
}

interface Props {
  metrics: MetricDef[];
  rows: HeatmapBankRow[];
  /** Tickers on the scorecard — pinned above the type groups, in their pick colour. */
  picks: string[];
}

/** Good-direction arrow shown next to each column label. */
function directionArrow(dir: MetricDef["direction"]): string {
  if (dir === "higher_better") return "↑";
  if (dir === "higher_worse") return "↓";
  return "";
}

/** Bank-type groups in the order the page supplied the rows (type, then size). */
function groupsOf(rows: HeatmapBankRow[]): { code: string; label: string; rows: HeatmapBankRow[] }[] {
  const out: { code: string; label: string; rows: HeatmapBankRow[] }[] = [];
  for (const r of rows) {
    let g = out.find((x) => x.code === r.groupCode);
    if (!g) {
      g = { code: r.groupCode, label: r.groupLabel, rows: [] };
      out.push(g);
    }
    g.rows.push(r);
  }
  return out;
}

export default function HeatmapGrid({ metrics, rows, picks }: Props) {
  const tx = useText();
  const [family, setFamily] = useState<MetricFamily>("Asset quality");
  const [sortMetric, setSortMetric] = useState<MetricKey | null>(null);

  const shown = useMemo(
    () => metrics.filter((m) => m.family === family),
    [metrics, family],
  );

  /** Per-column scores + ranks over the rows on screen (full metric order). */
  const { scores, ranks } = useMemo(() => {
    const s = metrics.map((m, ci) =>
      normalizeColumn(rows.map((r) => r.raw[ci]), m.direction),
    );
    const rk = s.map((col) => {
      const present = rows
        .map((r, i) => ({ t: r.ticker, v: col[i] }))
        .filter((e): e is { t: string; v: number } => e.v != null);
      const m = new Map<string, string>();
      for (const e of present) {
        const better = present.filter((o) => o.v > e.v + 1e-12).length;
        m.set(e.t, `${better + 1}/${present.length}`);
      }
      return m;
    });
    return { scores: s, ranks: rk };
  }, [metrics, rows]);

  const pinned = useMemo(
    () =>
      picks
        .map((t) => rows.find((r) => r.ticker === t))
        .filter((r): r is HeatmapBankRow => r != null),
    [rows, picks],
  );

  /** Ranked by the clicked metric: one flat list, best first (ties by name). */
  const ranked = useMemo(() => {
    if (sortMetric == null) return null;
    const ci = metrics.findIndex((m) => m.key === sortMetric);
    return rows
      .filter((r) => !picks.includes(r.ticker))
      .map((r) => ({ r, s: scores[ci][rows.indexOf(r)] }))
      .sort((a, b) => {
        if (a.s == null && b.s == null) return a.r.name.localeCompare(b.r.name, "tr");
        if (a.s == null) return 1;
        if (b.s == null) return -1;
        return b.s - a.s || a.r.name.localeCompare(b.r.name, "tr");
      })
      .map((e) => e.r);
  }, [sortMetric, metrics, rows, picks, scores]);

  const groups = useMemo(() => groupsOf(rows), [rows]);

  const toggleSort = (key: MetricKey) =>
    setSortMetric((cur) => (cur === key ? null : key));

  const colSpan = shown.length + 1;

  const bankCell = (row: HeatmapBankRow, pinIndex: number | null) => (
    <td className="sticky left-0 z-10 h-[34px] max-w-0 truncate whitespace-nowrap bg-card px-2.5">
      {pinIndex != null && (
        <span
          aria-hidden
          className="mr-2 inline-block size-2 rounded-full align-[1px]"
          style={{ background: PICK_COLORS[pinIndex] }}
        />
      )}
      <BankMark ticker={row.ticker} className="mr-2 align-middle" />
      <span className={`text-[13.5px] text-foreground ${pinIndex != null ? "font-semibold" : "font-medium"}`}>
        {tx(row.name)}
      </span>
      <span className="ml-1.5 text-[11.5px] tracking-wide text-faint max-sm:hidden">{tx(row.ticker)}</span>
    </td>
  );

  const renderRow = (row: HeatmapBankRow, pinIndex: number | null) => {
    const i = rows.indexOf(row);
    return (
      <tr key={row.ticker}>
        {bankCell(row, pinIndex)}
        {shown.map((m) => {
          const ci = metrics.findIndex((x) => x.key === m.key);
          const raw = row.raw[ci];
          const tile = scoreToTile(scores[ci][i], m.direction === "neutral");
          const rank = tile ? ranks[ci].get(row.ticker) : null;
          const full = formatMetricValue(raw, m.unit, m.decimals);
          return (
            <td
              key={m.key}
              title={tx("{0} · {1}: {2}", { 0: row.name, 1: m.label, 2: full }) + (rank ? tx(" (rank {0})", { 0: rank }) : "")}
              style={tile ? { background: tile.bg, color: tile.fg } : { background: NO_DATA_FILL }}
              className="relative h-[34px] rounded-[3px] text-center text-[13px] tabular-nums"
            >
              {raw == null || !tile ? (
                <span className="sr-only">{tx("No data")}</span>
              ) : (
                formatMetricBare(raw, m.unit, m.decimals, tx.locale)
              )}
            </td>
          );
        })}
      </tr>
    );
  };

  /** A section heading row: label, count, and (for type groups) the median. */
  const headingRow = (key: string, label: string, note: string, list: HeatmapBankRow[] | null, first = false) => (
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
      {list &&
        shown.map((m) => {
          const ci = metrics.findIndex((x) => x.key === m.key);
          const med = median(list.map((r) => r.raw[ci]));
          return (
            <td
              key={m.key}
              className={`border-b border-border bg-card pb-1.5 ${first ? "pt-1.5" : "pt-4"} text-center text-[12.5px] tabular-nums text-muted-foreground`}
            >
              {med == null ? "" : formatMetricBare(med, m.unit, m.decimals, tx.locale)}
            </td>
          );
        })}
    </tr>
  );

  const countNote = (n: number, withMedian: boolean) =>
    tx(n === 1 ? "1 bank" : "{0} banks", { 0: n }) + (withMedian ? tx(" · median") : "");

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <Segmented<MetricFamily>
          aria-label="Metric family"
          className="flex-wrap [&>button]:text-[13px]"
          value={family}
          onChange={(f) => {
            setFamily(f);
            setSortMetric(null);
          }}
          options={METRIC_FAMILIES.filter((f) => metrics.some((m) => m.family === f)).map((f) => ({
            value: f,
            label: (
              <>
                {tx(f)}
                <span className="ml-1 font-normal opacity-70">{tx(metrics.filter((m) => m.family === f).length)}</span>
              </>
            ),
          }))}
        />
      </div>

      <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2">
        <p className="max-w-[62ch] text-[13px] leading-snug text-muted-foreground">
          {tx(sortMetric == null
            ? "Each colour is a fifth of the banks shown: dark red the worst 20%, dark green the best 20%. Metrics with no better side run blue, low to high. Click a column to rank every bank by it."
            : "Ranked by the highlighted metric, best first. Click it again to return to the bank-type groups.")}
        </p>
        <HeatmapLegend mode="both" />
      </div>

      <div className="overflow-x-auto">
        <table className="w-full min-w-[640px] table-fixed border-separate border-spacing-[2px]">
          <colgroup>
            <col className="w-[230px] max-sm:w-[176px]" />
            {shown.map((m) => (
              <col key={m.key} />
            ))}
          </colgroup>
          <thead>
            <tr>
              <th className="sticky left-0 z-20 border-b-[1.5px] border-foreground bg-card px-2.5 pb-2 text-left align-bottom text-[13px] font-medium text-foreground">
                {tx("Bank")}
              </th>
              {shown.map((m) => {
                const active = sortMetric === m.key;
                const unit = metricUnitLabel(m.unit);
                return (
                  <th
                    key={m.key}
                    aria-sort={active ? "descending" : undefined}
                    className="border-b-[1.5px] border-foreground px-1 pb-2 align-bottom"
                  >
                    <button
                      type="button"
                      onClick={() => toggleSort(m.key)}
                      title={tx(m.rule)}
                      className={`w-full text-center text-[13px] font-medium leading-tight transition-colors ${
                        active ? "text-primary" : "text-foreground hover:text-primary"
                      }`}
                    >
                      {tx(m.label)}
                      {directionArrow(m.direction) && (
                        <span className="ml-1 font-normal text-faint">{tx(directionArrow(m.direction))}</span>
                      )}
                      {active && <span aria-hidden className="ml-1">▾</span>}
                      {unit && <span className="mt-0.5 block text-[12px] font-normal text-faint">{tx(unit)}</span>}
                    </button>
                  </th>
                );
              })}
            </tr>
          </thead>
          <tbody>
            {pinned.length > 0 && (
              <>
                {headingRow("picks", "Your picks", countNote(pinned.length, false), null, true)}
                {pinned.map((r, i) => renderRow(r, i))}
              </>
            )}
            {ranked
              ? (
                <>
                  {headingRow("ranked", "All other banks", countNote(ranked.length, false), null, pinned.length === 0)}
                  {ranked.map((r) => renderRow(r, null))}
                </>
              )
              : groups.map((g, gi) => {
                  const rest = g.rows.filter((r) => !picks.includes(r.ticker));
                  return (
                    <Fragment key={g.code}>
                      {headingRow(g.code, g.label, countNote(g.rows.length, true), g.rows, pinned.length === 0 && gi === 0)}
                      {rest.map((r) => renderRow(r, null))}
                    </Fragment>
                  );
                })}
          </tbody>
        </table>
      </div>
      <p className="text-[12.5px] leading-relaxed text-faint">
        {tx("Your picks sit on top; the other banks follow their type, largest first. A type’s median includes any picks of that type. Colours and ranks are over every bank in the frame.")}
      </p>
    </div>
  );
}
