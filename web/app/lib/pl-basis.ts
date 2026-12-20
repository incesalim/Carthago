/**
 * The income statement and cash flow are filed YEAR-TO-DATE: a Q3 column is
 * nine months. Readers asked for the quarter on its own as well (2026-12-20),
 * so every flow figure on the bank page is read on one of four bases:
 *
 *   q    — the quarter alone        YTD(q) − YTD(q−1); Q1 is already one quarter
 *   ytd  — as filed                 YTD(q)
 *   ttm  — the last twelve months   YTD(q) + FY(prior year) − YTD(same quarter a year ago)
 *   fy   — the full year            YTD(Q4)
 *
 * Pure functions, no React, no D1. A figure that needs a period the filings do
 * not hold is null, never 0 (null is not zero).
 */
import type { PlRow } from "./audit";
import { ordOf, singleQuarter, ttmEndingAt } from "./period-math";

export type FlowBasis = "q" | "ytd" | "ttm" | "fy";

export const FLOW_BASES: FlowBasis[] = ["q", "ytd", "ttm", "fy"];

/** One basis value from a YTD series keyed by ordinal. */
export function basisValue(
  ytdByOrd: Map<number, number>,
  ord: number,
  basis: FlowBasis,
): number | null {
  if (basis === "q") return singleQuarter(ytdByOrd, ord);
  if (basis === "ttm") return ttmEndingAt(ytdByOrd, ord);
  return ytdByOrd.get(ord) ?? null;
}

/** A period→YTD series re-read on a basis, for every period it holds. */
export function basisSeries(
  series: Map<string, number | null>,
  basis: FlowBasis,
): Map<string, number | null> {
  if (basis === "ytd" || basis === "fy") return series;
  const byOrd = new Map<number, number>();
  for (const [p, v] of series) {
    const o = ordOf(p);
    if (o != null && v != null) byOrd.set(o, v);
  }
  const out = new Map<string, number | null>();
  for (const p of series.keys()) {
    const o = ordOf(p);
    out.set(p, o == null ? null : basisValue(byOrd, o, basis));
  }
  return out;
}

/** "VI" → "VI." (one bank prints romans without the dot), as pl-sankey does. */
const canon = (h: string) => (/^[IVXLCDM]+$/.test(h) ? `${h}.` : h);

/** Filed rows → one row per code, the larger magnitude winning (strays like a
 *  footnote fragment "IV. = 1000" sit beside the real line). */
function dedupe(rows: PlRow[]): Map<string, PlRow> {
  const out = new Map<string, PlRow>();
  for (const r of rows) {
    const code = canon(r.hierarchy);
    const prev = out.get(code);
    if (
      !prev ||
      (r.amount != null && (prev.amount == null || Math.abs(r.amount) > Math.abs(prev.amount)))
    ) {
      out.set(code, { ...r, hierarchy: code });
    }
  }
  return out;
}

/** The periods (and signs) a basis needs at `period`, or null if not a quarter. */
function legs(period: string, basis: FlowBasis): Array<[string, 1 | -1]> | null {
  const m = /^(\d{4})Q([1-4])$/.exec(period);
  if (!m) return null;
  const y = Number(m[1]);
  const q = Number(m[2]);
  if (basis === "ytd" || basis === "fy") return [[period, 1]];
  if (basis === "q") return q === 1 ? [[period, 1]] : [[period, 1], [`${y}Q${q - 1}`, -1]];
  // ttm
  return q === 4
    ? [[period, 1]]
    : [[period, 1], [`${y - 1}Q4`, 1], [`${y - 1}Q${q}`, -1]];
}

/**
 * The filed P&L rows of `period`, re-read on `basis`: same codes, labels and
 * order as the filing, each amount combined from the YTD legs. A code missing
 * from any leg comes out null. Returns null when a needed period was not filed
 * at all, so the caller can say so instead of drawing a partial bridge.
 */
export function derivePlRows(
  rowsByPeriod: Record<string, PlRow[]>,
  period: string,
  basis: FlowBasis,
): PlRow[] | null {
  const need = legs(period, basis);
  if (!need) return null;
  const maps: Array<[Map<string, PlRow>, 1 | -1]> = [];
  for (const [p, sign] of need) {
    const rows = rowsByPeriod[p];
    if (!rows || rows.length === 0) return null;
    maps.push([dedupe(rows), sign]);
  }
  const [base] = maps[0];
  const out: PlRow[] = [];
  for (const [code, row] of base) {
    let total: number | null = 0;
    for (const [m, sign] of maps) {
      const v = m.get(code)?.amount;
      if (v == null) {
        total = null;
        break;
      }
      total += sign * v;
    }
    out.push({ ...row, amount: total });
  }
  return out.sort((a, b) => a.item_order - b.item_order);
}

/** "2026Q3" → the calendar span a basis covers, as [first month, last month, year span]. */
export function basisSpan(
  period: string,
  basis: FlowBasis,
): { fromMonth: number; fromYear: number; toMonth: number; toYear: number } | null {
  const m = /^(\d{4})Q([1-4])$/.exec(period);
  if (!m) return null;
  const y = Number(m[1]);
  const q = Number(m[2]);
  const toMonth = q * 3;
  if (basis === "q") return { fromMonth: toMonth - 2, fromYear: y, toMonth, toYear: y };
  if (basis === "ttm") {
    return q === 4
      ? { fromMonth: 1, fromYear: y, toMonth: 12, toYear: y }
      : { fromMonth: toMonth + 1, fromYear: y - 1, toMonth, toYear: y };
  }
  return { fromMonth: 1, fromYear: y, toMonth, toYear: y };
}
