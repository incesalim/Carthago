/**
 * The live overview: tiles and "what changed", computed for one month.
 *
 * Every function here takes series already cut at the reader's "Data as of"
 * month (lib/as-of.ts) and a comparison month, and returns figures and whole
 * sentences. Nothing is typed: a branch exists for each direction, and a
 * sentence whose operands are missing is left out rather than printed with a
 * dash. Sentences are whole templates per branch so the Turkish catalogue can
 * phrase each case.
 */

import { valueAt, type Point } from "./as-of";
import { monthLabel, streak, windowExtremes } from "./desk";
import { realRate } from "./real-terms";

type Translate = (text: string, slots?: Record<string | number, unknown>) => string;

// A true minus sign, as on the signed changes beside it ("−2.3%", not "-2.3%").
export const pct = (v: number | null | undefined, d: number) =>
  v == null ? "—" : `${v < 0 && Number(v.toFixed(d)) !== 0 ? "−" : ""}${Math.abs(v).toFixed(d)}%`;
export const signedPt = (v: number, d: number) => `${v < 0 ? "−" : "+"}${Math.abs(v).toFixed(d)} pp`;

export interface Tile {
  value: number | null;
  period: string | null;
  /** Change against the comparison month, in points; null when either end is missing. */
  delta: number | null;
  comparePeriod: string | null;
  /** The last 13 observations up to `period`, for the sparkline. */
  spark: Point[];
}

/** One figure at the month, against the comparison month. */
export function tile(rows: readonly Point[], month: string, compare: string): Tile {
  const now = valueAt(rows, month);
  const then = valueAt(rows, compare);
  // A comparison that resolves to the same observation is no comparison:
  // a series that stopped before the comparison month would otherwise print +0.
  const usable = now && then && then.period < now.period ? then : null;
  const upTo = now ? rows.filter((r) => r.period <= now.period) : [];
  return {
    value: now?.value ?? null,
    period: now?.period ?? null,
    delta: now?.value != null && usable?.value != null ? now.value - usable.value : null,
    comparePeriod: usable?.period ?? null,
    spark: upTo.slice(-13),
  };
}

/** "−2.1 pp vs Oct 2025", or null. */
export function deltaNote(t: Tile, decimals: number, tx: Translate): string | null {
  if (t.delta == null || t.comparePeriod == null) return null;
  return tx("{0} vs {1}", { 0: signedPt(t.delta, decimals), 1: monthLabel(t.comparePeriod) });
}

export interface Change {
  label: string;
  text: string;
}

export interface ChangeInputs {
  npl: Point[];
  car: Point[];
  ldr: Point[];
  roe: Point[];
  cpiAvg: Point[];
  month: string;
  compare: string;
}

/**
 * Up to four computed changes, most notable first. Each series must already be
 * cut at `month`; runs and extremes are read from its tail.
 */
export function whatChanged(d: ChangeInputs, tx: Translate): Change[] {
  const out: Change[] = [];
  const nplNow = valueAt(d.npl, d.month);

  // NPL: a run of rises or falls, else the change against the comparison month.
  if (nplNow?.value != null) {
    const up = streak(d.npl, "up");
    const down = streak(d.npl, "down");
    const t = tile(d.npl, d.month, d.compare);
    if (up >= 3) out.push({ label: tx("NPL ratio"), text: tx("has risen for {0} months in a row, to {1}.", { 0: up, 1: pct(nplNow.value, 2) }) });
    else if (down >= 3) out.push({ label: tx("NPL ratio"), text: tx("has fallen for {0} months in a row, to {1}.", { 0: down, 1: pct(nplNow.value, 2) }) });
    else if (t.delta != null) out.push({ label: tx("NPL ratio"), text: tx("is {0}, {1} against {2}.", { 0: pct(nplNow.value, 2), 1: signedPt(t.delta, 2), 2: monthLabel(t.comparePeriod) }) });
  }

  // Loans / deposits at a 13-month extreme.
  const ext = windowExtremes(d.ldr, 13);
  const ldrNow = d.ldr.at(-1);
  if (ext && ldrNow?.value != null && d.ldr.filter((r) => r.value != null).length >= 13) {
    if (ldrNow.period === ext.maxPeriod) out.push({ label: tx("Loan / deposit ratio"), text: tx("reached {0}, its highest in 13 months.", { 0: pct(ldrNow.value, 1) }) });
    else if (ldrNow.period === ext.minPeriod) out.push({ label: tx("Loan / deposit ratio"), text: tx("fell to {0}, its lowest in 13 months.", { 0: pct(ldrNow.value, 1) }) });
  }

  // Real return on equity: Fisher against the 12-month-average CPI, now and at the comparison month.
  const roeNow = valueAt(d.roe, d.month);
  const cpiNow = valueAt(d.cpiAvg, d.month);
  const realNow = realRate(roeNow?.value, cpiNow?.value);
  if (realNow != null && roeNow && cpiNow) {
    const realThen = realRate(valueAt(d.roe, d.compare)?.value, valueAt(d.cpiAvg, d.compare)?.value);
    const slots = { 0: pct(roeNow.value, 1), 1: pct(cpiNow.value, 1) };
    const text = realNow < 0
      ? realThen != null && realThen >= 0
        ? tx("turned negative: {0} against {1} average inflation.", slots)
        : tx("is negative: {0} against {1} average inflation.", slots)
      : realThen != null && realThen < 0
        ? tx("turned positive: {0} against {1} average inflation.", slots)
        : tx("is positive: {0} against {1} average inflation.", slots);
    out.push({ label: tx("Real return on equity"), text });
  }

  // Capital adequacy: only a run of three or more monthly moves is news.
  const carNow = valueAt(d.car, d.month);
  if (carNow?.value != null) {
    const down = streak(d.car, "down");
    const up = streak(d.car, "up");
    if (down >= 3) out.push({ label: tx("Capital adequacy"), text: tx("has fallen for {0} months in a row, to {1}.", { 0: down, 1: pct(carNow.value, 1) }) });
    else if (up >= 3) out.push({ label: tx("Capital adequacy"), text: tx("has risen for {0} months in a row, to {1}.", { 0: up, 1: pct(carNow.value, 1) }) });
  }

  return out.slice(0, 4);
}

const periodLabel = (p: string | null) => {
  const q = p ? /^(\d{4})Q([1-4])$/.exec(p) : null;
  return q ? `Q${q[2]} ${q[1]}` : monthLabel(p);
};

/**
 * One chapter "What changed" line for a series already cut at `month`: a run
 * of three or more rises or falls when `runs` (monthly series only, since the
 * sentence says "months"), else the change against `compare`. Null when the
 * operands are missing, so a line is left out rather than printed with a dash.
 */
export function metricChange(
  label: string, rows: readonly Point[], month: string, compare: string, decimals: number, tx: Translate, runs = true,
): Change | null {
  const now = valueAt(rows, month);
  if (now?.value == null) return null;
  if (runs) {
    const cut = rows.filter((r) => r.period <= now.period);
    const up = streak(cut, "up");
    const down = streak(cut, "down");
    if (up >= 3) return { label: tx(label), text: tx("has risen for {0} months in a row, to {1}.", { 0: up, 1: pct(now.value, decimals) }) };
    if (down >= 3) return { label: tx(label), text: tx("has fallen for {0} months in a row, to {1}.", { 0: down, 1: pct(now.value, decimals) }) };
  }
  const t = tile(rows, month, compare);
  if (t.delta == null) return null;
  return { label: tx(label), text: tx("is {0}, {1} against {2}.", { 0: pct(now.value, decimals), 1: signedPt(t.delta, decimals), 2: periodLabel(t.comparePeriod) }) };
}
