/**
 * Shared vocabulary for the Compare matchup — kept out of the components so the
 * scorecard (CompareBoard) and the evidence grid (HeatmapGrid) can both read it
 * without importing each other.
 */

/** The four the eye should be able to tell apart — chart-1/2/5/4 (navy, blue,
 *  plum, amber), all from the categorical palette in globals.css. Positional:
 *  the Nth pick always wears the Nth colour, on the strip and in the grid. */
export const PICK_COLORS = [
  "var(--chart-1)",
  "var(--chart-2)",
  "var(--chart-5)",
  "var(--chart-4)",
];

/** Four is the cap, and the cap is the point: it is what a person can hold at
 *  once. A fifth pick retires the first. */
export const MAX_PICKS = 4;

export interface BoardBank {
  ticker: string;
  name: string;
  groupCode: string;
  groupLabel: string;
}

export type FrameKey = "all" | "types" | "majors";
export const FRAME_KEYS: FrameKey[] = ["all", "types", "majors"];

/** The board's state as it lives in the URL: `banks`, `frame`, `q` (the
 *  quarter), `view` and `m` (the over-time metric). Defaults are left out of
 *  the URL; unknown or malformed values are dropped, never guessed at. */
export interface CompareQuery {
  picks?: string[];
  frame?: FrameKey;
  quarter?: string;
  view?: "snapshot" | "time";
  metric?: string;
}

export function parseCompareQuery(
  search: string,
  known: { tickers: Set<string>; periods: Set<string>; metrics: Set<string> },
): CompareQuery {
  const sp = new URLSearchParams(search);
  const out: CompareQuery = {};
  const banks = (sp.get("banks") ?? "")
    .split(",")
    .map((t) => t.trim().toUpperCase())
    .filter((t, i, a) => t && known.tickers.has(t) && a.indexOf(t) === i)
    .slice(0, MAX_PICKS);
  if (banks.length) out.picks = banks;
  const frame = sp.get("frame") as FrameKey | null;
  if (frame && FRAME_KEYS.includes(frame)) out.frame = frame;
  const q = sp.get("q");
  if (q && known.periods.has(q)) out.quarter = q;
  const view = sp.get("view");
  if (view === "time" || view === "snapshot") out.view = view;
  const m = sp.get("m");
  if (m && known.metrics.has(m)) out.metric = m;
  return out;
}

/** Writes the board's state over `search`, keeping any other parameters. */
export function writeCompareQuery(
  search: string,
  state: { picks: string[]; defaultPicks: string[]; frame: FrameKey; quarter: string; latest: string; view: string; metric: string; defaultMetric: string },
): string {
  const sp = new URLSearchParams(search);
  const set = (k: string, v: string | null) => (v ? sp.set(k, v) : sp.delete(k));
  set("banks", state.picks.join(",") === state.defaultPicks.join(",") ? null : state.picks.join(","));
  set("frame", state.frame === "all" ? null : state.frame);
  set("q", state.quarter === state.latest ? null : state.quarter);
  set("view", state.view === "time" ? "time" : null);
  set("m", state.view === "time" && state.metric !== state.defaultMetric ? state.metric : null);
  return sp.toString();
}

/** The latest quarter, at or before `at`, that every pick has filed — so a
 *  matchup never sets one bank's Q3 against another's Q2. Null when the picks
 *  share no quarter at all. `periods` ascending. */
export function latestCommonQuarter(
  filed: Map<string, Set<string>>,
  picks: string[],
  periods: string[],
  at: string,
): string | null {
  for (let i = periods.length - 1; i >= 0; i--) {
    const p = periods[i];
    if (p > at) continue;
    if (picks.every((t) => filed.get(t)?.has(p))) return p;
  }
  return null;
}
