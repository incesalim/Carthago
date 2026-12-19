import type { SectorSignal, SignalState } from "./types";

/**
 * How long has a signal been in its current state? Answered by REPLAY, not by a
 * stored log: every evaluator is a pure function of its input series, so cutting
 * those series just before the signal's own observation date and evaluating again
 * gives the state at the previous observation — and so on backwards.
 *
 * Why replay rather than a history table: it needs no D1 writes (the cost centre),
 * it has the whole history from day one instead of filling up from today, and it
 * cannot drift from the rule because it IS the rule. The trade-off, stated in the
 * UI: it reads today's data vintage, so a later revision of an old figure changes
 * the replayed past. "Since" means "by today's data, true at every observation
 * since".
 */

/** A sortable day key for any period spelling the inputs use. Monthly and quarterly
 *  observations count at the END of their period: that is when they are known. */
export function periodKey(raw: unknown, month?: unknown): string | null {
  if (typeof raw === "number" && Number.isFinite(raw)) {
    const m = typeof month === "number" && month >= 1 && month <= 12 ? month : 12;
    return `${raw}-${String(m).padStart(2, "0")}-31`;
  }
  if (typeof raw !== "string") return null;
  const s = raw.trim();
  let m: RegExpMatchArray | null;
  if ((m = s.match(/^(\d{4})-(\d{2})-(\d{2})/))) return `${m[1]}-${m[2]}-${m[3]}`;
  if ((m = s.match(/^(\d{4})-(\d{2})$/))) return `${m[1]}-${m[2]}-31`;
  if ((m = s.match(/^(\d{4})Q([1-4])$/i))) return `${m[1]}-${String(Number(m[2]) * 3).padStart(2, "0")}-31`;
  if ((m = s.match(/^(\d{4})$/))) return `${m[1]}-12-31`;
  return null;
}

function rowKey(o: Record<string, unknown>): string | null | undefined {
  if ("period" in o) return periodKey(o.period);
  if ("period_date" in o) return periodKey(o.period_date);
  if ("year" in o) return periodKey(Number(o.year), "month" in o ? Number(o.month) : undefined);
  return undefined; // not a dated row
}

const isPlain = (v: unknown): v is Record<string, unknown> =>
  v != null && typeof v === "object" && !Array.isArray(v) && !(v instanceof Map);

/**
 * The inputs as they stood before `cut` (exclusive). Dated rows in arrays are
 * filtered; Maps keyed by period are filtered; a dated single object (the latest
 * stage ladder, the latest per-bank capital table) becomes unavailable when it is
 * newer than the cut, because its history was never loaded — the signal then
 * replays as `unavailable` and the trace stops honestly instead of reusing the
 * present. Undated values pass through unchanged.
 */
export function cutInputs<T>(input: T, cut: string): T {
  const walk = (v: unknown, top: boolean): unknown => {
    if (Array.isArray(v)) {
      return v.filter((item) => {
        if (!isPlain(item)) return true;
        const k = rowKey(item);
        return k === undefined || (k !== null && k < cut);
      });
    }
    if (v instanceof Map) {
      const out = new Map();
      for (const [k, val] of v) {
        const key = periodKey(k);
        if (key === null || key < cut) out.set(k, val);
      }
      return out;
    }
    if (isPlain(v)) {
      const k = top ? undefined : rowKey(v);
      if (k !== undefined) {
        if (k !== null && k < cut) return v;
        // Newer than the cut, no history behind it.
        return Array.isArray(v.rows) ? { ...v, period: null, rows: [] } : null;
      }
      const out: Record<string, unknown> = {};
      for (const [key, val] of Object.entries(v)) out[key] = walk(val, false);
      return out;
    }
    return v;
  };
  return walk(input, true) as T;
}

export interface SignalHistory {
  /** State at the previous observation of this signal's own clock; null = none. */
  previous: SignalState | null;
  previousAsOf: string | null;
  /** Consecutive observations, ending now, in the current state (≥ 1). */
  run: number;
  /** asOf of the first observation of that run. */
  since: string | null;
  /** false when the trace ran out of data or steps while still in the current
   *  state: the run is then a floor ("at least"). */
  complete: boolean;
}

export const MAX_REPLAY_STEPS = 120;

/** Trace every signal of one sector backwards. `evaluate` must be pure. */
export function traceHistory<I>(
  input: I,
  evaluate: (input: I) => SectorSignal[],
  current: readonly SectorSignal[],
  maxSteps = MAX_REPLAY_STEPS,
): Map<string, SignalHistory> {
  const cache = new Map<string, Map<string, SectorSignal>>();
  const at = (cut: string) => {
    let hit = cache.get(cut);
    if (!hit) {
      hit = new Map(evaluate(cutInputs(input, cut)).map((s) => [s.id, s]));
      cache.set(cut, hit);
    }
    return hit;
  };
  const out = new Map<string, SignalHistory>();
  for (const sig of current) {
    const h: SignalHistory = { previous: null, previousAsOf: null, run: 1, since: sig.asOf, complete: false };
    let asOf = sig.asOf;
    for (let step = 0; step < maxSteps; step++) {
      const cut = periodKey(asOf);
      if (!cut) break;
      const prev = at(cut).get(sig.id);
      const prevKey = periodKey(prev?.asOf);
      // No earlier observation on this signal's clock: the data starts here.
      if (!prev || !prevKey || prevKey >= cut) break;
      if (step === 0) {
        h.previous = prev.state;
        h.previousAsOf = prev.asOf;
      }
      if (prev.state !== sig.state) {
        h.complete = true;
        break;
      }
      h.run += 1;
      h.since = prev.asOf;
      asOf = prev.asOf;
    }
    out.set(sig.id, h);
  }
  return out;
}

/** The reading an analyst wants first. */
export type SignalNovelty = "new" | "persisting" | "cleared" | "unknown" | null;

export function novelty(state: SignalState, h: SignalHistory | undefined): SignalNovelty {
  if (!h) return null;
  if (state === "active") {
    if (h.previous === "active") return "persisting";
    if (h.previous === "clear") return "new";
    return "unknown";
  }
  if (state === "clear" && h.previous === "active") return "cleared";
  return null;
}
