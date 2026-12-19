"use client";

/**
 * /cross-bank — "the matchup sheet": the brief layer of the Compare tab.
 *
 * The tab is named Compare, so it has to let you compare BANKS, not just rank
 * everything at once. Three controls drive the whole page:
 *
 *   • the bench    — pick up to four banks (four is what a person can hold);
 *   • the frame    — who they are measured against (all / their types / majors);
 *   • the metric   — every metric is a ROW on a real value axis.
 *
 * The scorecard is the point. A rank-coloured cell says "3rd of 34" but hides
 * DISTANCE: a bank 0.1pp behind the leader is painted exactly as far from it as
 * one 10pp behind. Here each metric gets its own axis — every peer a faint tick,
 * the interquartile band shaded, the median marked, the picks as labelled dots —
 * so the gaps are to scale and the sector's bunching is visible.
 *
 * Everything (axes, medians, ranks, the read, the grid below) recomputes off the
 * frame, because a rank is only meaningful against a stated peer set. Ranks come
 * from normalizeColumn() — the SAME percentile rule the heatmap cells use — so
 * "rank" is defined in exactly one place.
 */
import { useText } from "@/i18n/use-text";
import { useEffect, useMemo, useState, type ReactNode } from "react";
import {
  METRIC_FAMILIES,
  type MetricDef,
  type MetricFamily,
  type MetricKey,
} from "@/app/lib/heatmap";
import {
  formatMetricValue,
  median,
  normalizeColumn,
  quantile,
} from "@/app/lib/heatmap-normalize";
import { Depth, Vital } from "@/app/components/desk";
import { InfoTip } from "@/app/components/ui";
import { SectorMetrics, SectorSection } from "@/app/components/sector-report";
import HeatmapView, { type ViewKind } from "./HeatmapView";
import type { PanelCell } from "./HeatmapOverTime";
import {
  latestCommonQuarter,
  MAX_PICKS,
  parseCompareQuery,
  PICK_COLORS,
  writeCompareQuery,
  type BoardBank,
  type CompareQuery,
  type FrameKey,
} from "./picks";
import { ScrollX } from "@/app/components/ui/scroll-x";

interface Props {
  metrics: MetricDef[];
  /** Every bank in the panel, ordered by group then assets desc. */
  banks: BoardBank[];
  /** Quarters ascending. */
  periods: string[];
  /** One cell per (bank, quarter), raw values aligned to `metrics`. */
  panel: PanelCell[];
  /** The latest quarter a quorum of banks has filed — the snapshot. */
  period: string;
  /** Market-share + concentration block, server-rendered and slotted under the grid. */
  marketShare?: ReactNode;
  /** The matchup parsed from the URL on the server, so the first paint matches. */
  initial?: CompareQuery;
}

/** Deposit-bank majors. Panel assets are THOUSAND-TL, so ₺500bn = 500e6. */
const MAJORS_MIN = 500e6;

const DEFAULT_PICKS = ["AKBNK", "GARAN", "ISCTR", "YKBNK"];

const DEFAULT_METRIC: MetricKey = "npl_ratio";

const FRAME_LABELS: Record<FrameKey, string> = {
  all: "All banks",
  types: "Same bank types",
  majors: "Majors ₺500bn+",
};

/** Column statistics over one metric across the framed banks. */
interface Col {
  /** 0..1 percentile score per ticker (1 = best), null when not filed. */
  scores: Map<string, number | null>;
  /** Competition rank per ticker (1 = best); ties share a rank. */
  ranks: Map<string, number>;
  /** How many banks in the frame filed this metric. */
  n: number;
  min: number;
  max: number;
  med: number;
  q1: number;
  q3: number;
}

/** A formatted value without its unit word, for the phone's narrow Δ column
 *  (the unit is the row's, printed beside it). */
const bareValue = (text: string) => text.replace(/(%|pp| bn| trn)$/, "");
/** "₺3,880 bn" → ["₺3,880", "bn"], so a phone can stack the unit under the
 *  number instead of letting the line break wherever it falls. */
const splitMoney = (text: string): [string, string | null] => {
  const m = /^(.*) (bn|trn)$/.exec(text);
  return m ? [m[1], m[2]] : [text, null];
};

/** Position (0..100) of `v` on an axis running lo→hi, log-scaled for size. */
function axisPos(v: number, lo: number, hi: number, log?: boolean): number {
  if (hi === lo) return 50;
  const p = log
    ? ((Math.log10(v) - Math.log10(lo)) / (Math.log10(hi) - Math.log10(lo))) * 100
    : ((v - lo) / (hi - lo)) * 100;
  return Math.max(0, Math.min(100, p));
}

/** The strip is inset 6px each side, so a % of the CONTAINER overshoots the
 *  axis. Convert an axis-% into a CSS left offset that lands on the axis. */
function leftOf(p: number): string {
  return `calc(6px + ${p}% - ${(p / 100) * 12}px)`;
}

/** The bench open on a desktop, behind one control on a phone. Both are in
 *  the markup and CSS picks one, so the first paint is already right. */
function BenchWrap({ label, children }: { label: string; children: ReactNode }) {
  return (
    <>
    <div className="max-sm:hidden">{children}</div>
    <details className="group sm:hidden">
      <summary className="mx-5 mb-4 mt-3 flex h-9 cursor-pointer list-none items-center justify-between rounded-md border border-border bg-background px-3 text-[13px] font-medium text-foreground [&::-webkit-details-marker]:hidden">
        {label}
        <span aria-hidden className="text-muted-foreground transition-transform group-open:rotate-180">▾</span>
      </summary>
      {children}
    </details>
    </>
  );
}

export default function CompareBoard({
  metrics,
  banks,
  periods,
  panel,
  period,
  marketShare,
  initial,
}: Props) {
  const tx = useText();
  const defaultPicks = useMemo(() => {
    const known = new Set(banks.map((b) => b.ticker));
    const seed = DEFAULT_PICKS.filter((t) => known.has(t));
    return seed.length ? seed : banks.slice(0, MAX_PICKS).map((b) => b.ticker);
  }, [banks]);
  const [picks, setPicks] = useState<string[]>(initial?.picks ?? defaultPicks);
  const [frame, setFrame] = useState<FrameKey>(initial?.frame ?? "all");
  /** The quarter the reader asked for; the board reads the latest quarter at
   *  or before it that every pick has filed. */
  const [quarter, setQuarter] = useState(initial?.quarter ?? period);
  const [view, setView] = useState<ViewKind>(initial?.view ?? "snapshot");
  const [metricKey, setMetricKey] = useState<MetricKey>((initial?.metric as MetricKey | undefined) ?? DEFAULT_METRIC);
  const [restored, setRestored] = useState(false);
  /** A phone holds two picks' columns; every pick stays a dot on the axis. */
  const [narrow, setNarrow] = useState(false);
  /** Below lg the scorecard stacks each metric's name over its row, so a
   *  tablet sees every pick without scrolling sideways. */
  const [compact, setCompact] = useState(false);

  // Picks, frame, quarter and the grid's view live in the URL, so a bank page
  // can hand its bank over (?banks=AKBNK), Back returns to the same matchup
  // and a shared link opens it.
  useEffect(() => {
    const q = parseCompareQuery(window.location.search, {
      tickers: new Set(banks.map((b) => b.ticker)),
      periods: new Set(periods.filter((p) => p <= period)),
      metrics: new Set(metrics.map((m) => m.key)),
    });
    /* eslint-disable react-hooks/set-state-in-effect */
    if (q.picks) setPicks(q.picks);
    if (q.frame) setFrame(q.frame);
    if (q.quarter) setQuarter(q.quarter);
    if (q.view) setView(q.view);
    if (q.metric) setMetricKey(q.metric as MetricKey);
    setRestored(true);
    /* eslint-enable react-hooks/set-state-in-effect */
  }, [banks, periods, period, metrics]);
  useEffect(() => {
    if (!restored) return;
    const qs = writeCompareQuery(window.location.search, {
      picks, defaultPicks, frame, quarter, latest: period, view, metric: metricKey, defaultMetric: DEFAULT_METRIC,
    });
    window.history.replaceState(window.history.state, "", `${window.location.pathname}${qs ? `?${qs}` : ""}${window.location.hash}`);
  }, [restored, picks, defaultPicks, frame, quarter, period, view, metricKey]);
  useEffect(() => {
    const mq = window.matchMedia("(max-width: 639px)");
    const mqc = window.matchMedia("(max-width: 1023px)");
    const on = () => { setNarrow(mq.matches); setCompact(mqc.matches); };
    on();
    mq.addEventListener("change", on);
    mqc.addEventListener("change", on);
    return () => { mq.removeEventListener("change", on); mqc.removeEventListener("change", on); };
  }, []);

  /** Which quarters each bank filed. */
  const filed = useMemo(() => {
    const m = new Map<string, Set<string>>();
    for (const c of panel) {
      let s = m.get(c.ticker);
      if (!s) m.set(c.ticker, (s = new Set()));
      s.add(c.period);
    }
    return m;
  }, [panel]);
  /** The quarter the board reads: the latest every pick filed, at or before
   *  the one asked for. */
  const readAt = useMemo(
    () => latestCommonQuarter(filed, picks, periods, quarter) ?? quarter,
    [filed, picks, periods, quarter],
  );
  /** The last twelve quarters the reader can step back to. */
  const quarterOptions = useMemo(
    () => periods.filter((p) => p <= period).slice(-12).reverse(),
    [periods, period],
  );

  const byTicker = useMemo(
    () => new Map(banks.map((b) => [b.ticker, b])),
    [banks],
  );

  /** Snapshot raw values at the record quarter, per ticker. */
  const snapshot = useMemo(() => {
    const m = new Map<string, (number | null)[]>();
    for (const c of panel) if (c.period === readAt) m.set(c.ticker, c.raw);
    return m;
  }, [panel, readAt]);

  /** The peer frame: the set every axis, median and rank is computed over.
   *  The picks are ALWAYS in it — you cannot compare a bank against a set it
   *  has been filtered out of. */
  const frameBanks = useMemo(() => {
    const picked = new Set(picks);
    const keep = (b: BoardBank) => {
      if (picked.has(b.ticker)) return true;
      if (frame === "types") {
        const types = new Set(picks.map((t) => byTicker.get(t)?.groupCode));
        return types.has(b.groupCode);
      }
      if (frame === "majors") {
        const a = snapshot.get(b.ticker)?.[0];
        return a != null && a >= MAJORS_MIN;
      }
      return true;
    };
    return banks.filter((b) => snapshot.has(b.ticker) && keep(b));
  }, [banks, picks, frame, byTicker, snapshot]);

  /** Count each frame would hold, for the switch's own labels. */
  const frameCounts = useMemo(() => {
    const picked = new Set(picks);
    const types = new Set(picks.map((t) => byTicker.get(t)?.groupCode));
    const filed = banks.filter((b) => snapshot.has(b.ticker));
    return {
      all: filed.length,
      types: filed.filter((b) => picked.has(b.ticker) || types.has(b.groupCode)).length,
      majors: filed.filter((b) => {
        const a = snapshot.get(b.ticker)?.[0];
        return picked.has(b.ticker) || (a != null && a >= MAJORS_MIN);
      }).length,
    } as Record<FrameKey, number>;
  }, [banks, picks, byTicker, snapshot]);

  /** Per-metric stats over the frame — scores from the shared percentile rule. */
  const cols = useMemo(() => {
    const out = new Map<string, Col>();
    metrics.forEach((m, ci) => {
      const raw = frameBanks.map((b) => snapshot.get(b.ticker)?.[ci] ?? null);
      const scores = normalizeColumn(raw, m.direction);
      const scoreByTicker = new Map<string, number | null>();
      frameBanks.forEach((b, i) => scoreByTicker.set(b.ticker, scores[i]));

      const ranks = new Map<string, number>();
      for (const b of frameBanks) {
        const s = scoreByTicker.get(b.ticker);
        if (s == null) continue;
        let better = 0;
        for (const o of frameBanks) {
          const so = scoreByTicker.get(o.ticker);
          if (so != null && so > s + 1e-12) better++;
        }
        ranks.set(b.ticker, better + 1);
      }

      const vals = raw.filter((v): v is number => v != null);
      out.set(m.key, {
        scores: scoreByTicker,
        ranks,
        n: vals.length,
        min: vals.length ? Math.min(...vals) : 0,
        max: vals.length ? Math.max(...vals) : 0,
        med: median(vals) ?? 0,
        q1: quantile(vals, 0.25) ?? 0,
        q3: quantile(vals, 0.75) ?? 0,
      });
    });
    return out;
  }, [metrics, frameBanks, snapshot]);

  /** Median of one metric across the frame, per quarter — the vitals sparklines. */
  const medianSeries = (key: string) => {
    const ci = metrics.findIndex((m) => m.key === key);
    if (ci < 0) return [];
    const inFrame = new Set(frameBanks.map((b) => b.ticker));
    return periods
      .filter((p) => p <= readAt)
      .map((p) => {
        const vals = panel
          .filter((c) => c.period === p && inFrame.has(c.ticker))
          .map((c) => c.raw[ci]);
        const v = median(vals);
        return { period: p, value: v == null ? null : v * 100 };
      })
      .filter((pt) => pt.value != null)
      .slice(-13);
  };

  const medOf = (key: string) => {
    const c = cols.get(key);
    return c && c.n ? c.med : null;
  };
  /** The frame's rank-1 bank on a metric (null when nobody filed it). */
  const bestOf = (key: string) =>
    frameBanks.find((b) => cols.get(key)?.ranks.get(b.ticker) === 1) ?? null;
  const rawOf = (ticker: string, key: string) =>
    snapshot.get(ticker)?.[metrics.findIndex((m) => m.key === key)] ?? null;

  // ---- concentration, over the frame's own assets --------------------------
  const conc = useMemo(() => {
    const rows = frameBanks
      .map((b) => ({ b, a: snapshot.get(b.ticker)?.[0] ?? null }))
      .filter((r): r is { b: BoardBank; a: number } => r.a != null);
    const total = rows.reduce((s, r) => s + r.a, 0);
    if (!total) return null;
    const shares = rows.map((r) => ({ b: r.b, s: r.a / total }));
    shares.sort((x, y) => y.s - x.s);
    const hhi = shares.reduce((s, r) => s + (r.s * 100) ** 2, 0);
    return { hhi, leader: shares[0] };
  }, [frameBanks, snapshot]);

  const togglePick = (ticker: string) => {
    setPicks((cur) => {
      const i = cur.indexOf(ticker);
      if (i >= 0) return cur.length > 1 ? cur.filter((t) => t !== ticker) : cur;
      if (cur.length < MAX_PICKS) return [...cur, ticker];
      return [...cur.slice(1), ticker]; // a fifth pick retires the first
    });
  };

  // ---- the read — deterministic, straight off the same columns --------------
  const read = useMemo(() => {
    const directional = metrics.filter((m) => m.direction !== "neutral");
    const wins = new Map<string, number>(picks.map((t) => [t, 0]));
    let judged = 0;
    for (const m of directional) {
      const c = cols.get(m.key);
      if (!c) continue;
      const have = picks.filter((t) => c.scores.get(t) != null);
      if (have.length < 2) continue;
      judged++;
      let top = have[0];
      for (const t of have) {
        if ((c.scores.get(t) as number) > (c.scores.get(top) as number)) top = t;
      }
      wins.set(top, (wins.get(top) ?? 0) + 1);
    }
    const ranked = [...picks].sort((a, b) => (wins.get(b) ?? 0) - (wins.get(a) ?? 0));

    // Where the picks disagree most, as a share of the frame's whole range.
    let widest: { m: MetricDef; rel: number; spread: number; hi: string; lo: string } | null = null;
    metrics.forEach((m, ci) => {
      const c = cols.get(m.key);
      if (!c || c.max === c.min) return;
      const vs = picks
        .map((t) => ({ t, v: snapshot.get(t)?.[ci] ?? null }))
        .filter((e): e is { t: string; v: number } => e.v != null);
      if (vs.length < 2) return;
      const hi = vs.reduce((a, b) => (b.v > a.v ? b : a));
      const lo = vs.reduce((a, b) => (b.v < a.v ? b : a));
      const spread = hi.v - lo.v;
      const rel = spread / (c.max - c.min);
      if (!widest || rel > widest.rel) widest = { m, rel, spread, hi: hi.t, lo: lo.t };
    });

    return { judged, wins, ranked, widest };
  }, [metrics, picks, cols, snapshot]);

  const nameOf = (t: string) => byTicker.get(t)?.name ?? t;

  // ---- render --------------------------------------------------------------
  const shown = narrow ? picks.slice(0, 2) : picks;
  const gridCols = narrow
    ? `minmax(128px,1fr) repeat(${shown.length}, 58px) 52px`
    : compact
    ? `minmax(200px,1fr) repeat(${shown.length}, 82px) 72px`
    : `minmax(190px,1.3fr) minmax(230px,2.1fr) repeat(${shown.length}, minmax(74px,0.62fr)) minmax(78px,0.6fr)`;

  const benchGroups = useMemo(() => {
    const out: { code: string; label: string; rows: BoardBank[] }[] = [];
    for (const b of banks) {
      let g = out.find((x) => x.code === b.groupCode);
      if (!g) {
        g = { code: b.groupCode, label: b.groupLabel, rows: [] };
        out.push(g);
      }
      g.rows.push(b);
    }
    return out;
  }, [banks]);

  return (
    <>
      {/* ---- the matchup: picks + the frame they are measured against ---- */}
      <section
        aria-labelledby="matchup-title"
        className="mt-[22px] rounded-[10px] border border-border bg-card"
      >
        <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3 border-b border-border px-5 py-4">
          <div className="min-w-0">
            <h2 id="matchup-title" className="text-[18px] font-semibold tracking-[-0.02em] text-foreground">
              {tx("Banks in the matchup")}
            </h2>
            <p className="mt-0.5 text-[13px] text-muted-foreground">
              {picks.length === 1
                ? tx("{0} against its peer frame. Add up to three banks to compare.", { 0: nameOf(picks[0]) })
                : tx("Pick up to four. The peer frame sets every axis, median and rank below.")}
            </p>
            {readAt !== quarter && (
              <p className="mt-1 text-[13px] text-foreground">
                {tx("Read at {0}, the latest quarter every bank in the matchup filed.", { 0: readAt })}
              </p>
            )}
          </div>
          <div className="flex flex-wrap items-center gap-x-5 gap-y-2.5">
            <label className="inline-flex items-center gap-2 text-[13px] text-muted-foreground">
              {tx("Quarter")}
              <select
                value={quarter}
                onChange={(e) => setQuarter(e.target.value)}
                className="h-8 rounded-md border border-border bg-background px-2 text-[13px] font-medium text-foreground"
              >
                {quarterOptions.map((p) => (
                  <option key={p} value={p}>{tx(p)}</option>
                ))}
              </select>
            </label>
            <div className="flex flex-wrap items-center gap-2.5">
            <span id="frame-label" className="text-[13px] text-muted-foreground">{tx("Measured against")}</span>
            <div role="group" aria-labelledby="frame-label" className="inline-flex flex-wrap rounded-md border border-border bg-background p-0.5">
              {(Object.keys(FRAME_LABELS) as FrameKey[]).map((k) => (
                <button
                  key={k}
                  type="button"
                  onClick={() => setFrame(k)}
                  aria-pressed={frame === k}
                  className={`rounded-[5px] px-3 py-1 text-[13px] font-medium transition-colors duration-150 ${
                    frame === k
                      ? "bg-card text-foreground shadow-[0_1px_2px_rgb(0_0_0/0.08)]"
                      : "text-muted-foreground hover:text-foreground"
                  }`}
                >
                  {tx(FRAME_LABELS[k])}
                  <span className="ml-1.5 font-normal tabular-nums text-faint">{tx(frameCounts[k])}</span>
                </button>
              ))}
            </div>
            </div>
          </div>
        </div>
        {(
          <div className="flex flex-wrap gap-1.5 px-5 pt-4 sm:hidden">
            {picks.map((t, i) => (
              <button
                key={t}
                type="button"
                onClick={() => togglePick(t)}
                disabled={picks.length === 1}
                aria-label={tx("Drop {0} from the matchup", { 0: nameOf(t) })}
                className="inline-flex h-8 items-center gap-1.5 rounded-full border px-3 text-[13px] font-medium text-foreground disabled:cursor-default"
                style={{ borderColor: PICK_COLORS[i], background: `color-mix(in srgb, ${PICK_COLORS[i]} 9%, var(--card))` }}
              >
                <span aria-hidden className="inline-block size-2 shrink-0 rounded-full" style={{ background: PICK_COLORS[i] }} />
                {tx(nameOf(t))}
                {picks.length > 1 && <span aria-hidden className="text-muted-foreground">×</span>}
              </button>
            ))}
          </div>
        )}
        {/* A phone keeps the 37-bank bench behind one control, so the
            scorecard is not five screens down. */}
        <BenchWrap label={tx("Add or change banks")}>
        <div className="grid gap-x-8 gap-y-5 px-5 py-5 sm:grid-cols-2 lg:grid-cols-5">
          {benchGroups.map((g) => (
            <div key={g.code} className="min-w-0">
              <div className="mb-2 text-[12.5px] font-semibold text-muted-foreground">
                {tx(g.label)} <span className="ml-1 font-normal tabular-nums text-faint">{tx(g.rows.length)}</span>
              </div>
              <div className="flex flex-wrap gap-1.5">
                {g.rows.map((b) => {
                  const i = picks.indexOf(b.ticker);
                  const on = i >= 0;
                  return (
                    <button
                      key={b.ticker}
                      type="button"
                      onClick={() => togglePick(b.ticker)}
                      aria-pressed={on}
                      title={tx(on ? tx("Drop {0} from the matchup", {0: b.name}) : tx("Add {0} to the matchup", {0: b.name}))}
                      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-[3px] text-[12.5px] transition-colors duration-150 ${
                        on
                          ? "font-medium text-foreground"
                          : "border-border text-muted-foreground hover:border-faint hover:text-foreground"
                      }`}
                      style={
                        on
                          ? {
                              borderColor: PICK_COLORS[i],
                              background: `color-mix(in srgb, ${PICK_COLORS[i]} 9%, var(--card))`,
                            }
                          : undefined
                      }
                    >
                      {on && (
                        <span
                          aria-hidden
                          className="inline-block size-2 shrink-0 rounded-full"
                          style={{ background: PICK_COLORS[i] }}
                        />
                      )}
                      {tx(b.name)}
                    </button>
                  );
                })}
              </div>
            </div>
          ))}
        </div>
        </BenchWrap>
      </section>

      {/* ---- the vitals, over the frame ---- */}
      <SectorMetrics title="The peer frame">
        <Vital
          label={tx("In the matchup")}
          value={String(picks.length)}
          unit={tx(" of {0}", {0: frameBanks.length})}
          note={
            <>
              {picks.map((t, i) => (
                <span key={t}>
                  {tx(i > 0 && " · ")}
                  <b className="font-semibold text-foreground">{tx(nameOf(t))}</b>
                </span>
              ))}
            </>
          }
        />
        <Vital
          label={tx("Median ROE (TTM)")}
          value={medOf("roe") != null ? ((medOf("roe") as number) * 100).toFixed(1) : "—"}
          unit="%"
          series={medianSeries("roe")}
          decimals={1}
          note={
            bestOf("roe") ? (
              <>{tx("Highest: ")}<b className="font-semibold text-foreground">{tx(bestOf("roe")!.name)}</b>{" "}
                {tx((((rawOf(bestOf("roe")!.ticker, "roe") ?? 0) as number) * 100).toFixed(1))}%
              </>
            ) : (
              "TTM net income ÷ 5-quarter avg equity"
            )
          }
        />
        <Vital
          label={tx("Median NPL")}
          value={medOf("npl_ratio") != null ? ((medOf("npl_ratio") as number) * 100).toFixed(2) : "—"}
          unit="%"
          series={medianSeries("npl_ratio")}
          note={
            bestOf("npl_ratio") ? (
              <>{tx("Cleanest:")}{" "}
                <b className="font-semibold text-foreground">{tx(bestOf("npl_ratio")!.name)}</b>{" "}
                {tx((((rawOf(bestOf("npl_ratio")!.ticker, "npl_ratio") ?? 0) as number) * 100).toFixed(2))}%
              </>
            ) : (
              "stage-3 ÷ total loans"
            )
          }
        />
        <Vital
          label={tx("Median NIM")}
          value={medOf("nim") != null ? ((medOf("nim") as number) * 100).toFixed(2) : "—"}
          unit="%"
          series={medianSeries("nim")}
          note="TTM net interest ÷ average assets"
        />
        <Vital
          label={tx("Median cost of risk")}
          value={
            medOf("cost_of_risk") != null
              ? ((medOf("cost_of_risk") as number) * 100).toFixed(2)
              : "—"
          }
          unit="%"
          series={medianSeries("cost_of_risk")}
          note={
            bestOf("cost_of_risk") ? (
              <>{tx("Lowest:")}{" "}
                <b className="font-semibold text-foreground">{tx(bestOf("cost_of_risk")!.name)}</b>{" "}
                {tx((((rawOf(bestOf("cost_of_risk")!.ticker, "cost_of_risk") ?? 0) as number) * 100).toFixed(2))}%
              </>
            ) : (
              "|TTM ECL flow| ÷ avg gross loans"
            )
          }
        />
        <Vital
          label={tx("Concentration (HHI)")}
          value={conc ? conc.hhi.toFixed(0) : "—"}
          format="raw"
          decimals={0}
          note={
            conc ? (
              <>
                <b className="font-semibold text-foreground">{tx(conc.leader.b.name)}</b>{tx(" holds")}{" "}
                {tx((conc.leader.s * 100).toFixed(1))}{tx("% of the frame’s assets.")}</>
            ) : (
              "Σ share² × 10,000"
            )
          }
        />
      </SectorMetrics>

      {/* ---- the scorecard, opened by the read ---- */}
      <SectorSection
        id="scorecard"
        title={tx("Scorecard")}
        description={
          <>
      {read.widest && (
        <p>{tx("Across ")}<span className="font-mono tabular-nums">{tx(read.judged)}</span>{tx(" directional metrics,")}{" "}
          <b className="font-semibold">{tx(nameOf(read.ranked[0]))}</b>{tx(" takes")}{" "}
          <span className="font-mono tabular-nums">{tx(read.wins.get(read.ranked[0]) ?? 0)}</span>
          {read.ranked[1] && (
            <>
              {" "}{tx("and ")}<b className="font-semibold">{tx(nameOf(read.ranked[1]))}</b>{" "}
              <span className="font-mono tabular-nums">{tx(read.wins.get(read.ranked[1]) ?? 0)}</span>
            </>
          )}{tx(". The set splits widest on")}{" "}
          <b className="font-semibold">{tx((read.widest as { m: MetricDef }).m.label)}</b> —{" "}
          <span className="font-mono tabular-nums">
            {tx(formatMetricValue(
              (read.widest as { spread: number }).spread,
              (read.widest as { m: MetricDef }).m.unit,
              (read.widest as { m: MetricDef }).m.decimals,
            ).replace("%", "pp"))}
          </span>{" "}{tx("between ")}{tx(nameOf((read.widest as { hi: string }).hi))}{tx(" and")}{" "}
          {tx(nameOf((read.widest as { lo: string }).lo))}{tx(", which is")}{" "}
          <span className="font-mono tabular-nums">
            {tx(Math.round((read.widest as { rel: number }).rel * 100))}%
          </span>{" "}{tx("of the entire range across the frame.")}</p>
      )}
            <p className="mt-1 text-[13px] text-faint">
              {tx("Each metric on its own axis: every bank in the frame is a tick, the median is marked, your picks are dots.")}
            </p>
          </>
        }
      >
      <div className="rounded-[10px] border border-border bg-card px-5 pb-4 pt-3">
      {compact && (
        <p className="mb-2 text-[12px] text-muted-foreground">
          {tx("Differences are in each row’s unit (points for ratios).")}{" "}
          {narrow && picks.length > 2 && tx("A phone shows the first two picks’ columns. Every pick is still a dot on each axis.")}
        </p>
      )}
      <ScrollX label={tx("Scorecard — scrolls horizontally")}>
        <div className={compact ? "min-w-0" : "min-w-[820px]"}>
          {/* header */}
          <div
            className="grid items-end border-b border-border pb-1.5"
            style={{ gridTemplateColumns: gridCols }}
          >
            {!compact && <div className="text-[12px] font-medium text-faint">{tx("Metric")}</div>}
            <div className="text-[12px] font-medium text-faint">{tx("Where they sit in the frame")}</div>
            {shown.map((t, i) => (
              <div key={t} className="pl-2.5 text-right">
                <div
                  className="text-[12.5px] font-semibold"
                  style={{ color: PICK_COLORS[i] }}
                >
                  {tx(t)}
                </div>
                <div className="truncate text-[11.5px] leading-tight text-muted-foreground">
                  {tx(nameOf(t))}
                </div>
              </div>
            ))}
            <div className="pl-3 text-right text-[12px] font-medium text-faint">
              {compact ? (picks.length === 2 ? "Δ" : tx("Spread")) : tx(picks.length === 2 ? `Δ ${picks[0]}−${picks[1]}` : "Set spread")}
            </div>
          </div>

          {METRIC_FAMILIES.map((fam: MetricFamily) => {
            const rows = metrics.filter((m) => m.family === fam);
            if (!rows.length) return null;
            return (
              <div key={fam}>
                <div className="border-b border-border pb-1.5 pt-5">
                  <span className="text-[13px] font-semibold text-foreground">
                    {tx(fam)}
                  </span>
                  <span className="ml-2 text-[12px] text-faint">
                    {tx(rows.length)}{tx(" metric")}{tx(rows.length > 1 ? "s" : "")}
                  </span>
                </div>

                {rows.map((m) => {
                  const ci = metrics.findIndex((x) => x.key === m.key);
                  const c = cols.get(m.key)!;
                  const arrow =
                    m.direction === "higher_better"
                      ? "↑"
                      : m.direction === "higher_worse"
                        ? "↓"
                        : "";
                  const dirNote =
                    m.direction === "neutral"
                      ? "no good side"
                      : m.direction === "higher_better"
                        ? "higher is better"
                        : "lower is better";

                  // Axis: clip to the Tukey whiskers so one freak value can't
                  // flatten the field — but never clip a PICK out of view.
                  const pickVals = picks
                    .map((t) => snapshot.get(t)?.[ci] ?? null)
                    .filter((v): v is number => v != null);
                  let lo = c.min;
                  let hi = c.max;
                  const iqr = c.q3 - c.q1;
                  if (!m.log && iqr > 0) {
                    lo = Math.min(Math.max(c.min, c.q1 - 1.5 * iqr), ...pickVals);
                    hi = Math.max(Math.min(c.max, c.q3 + 1.5 * iqr), ...pickVals);
                  }
                  const outLo = frameBanks.filter((b) => {
                    const v = snapshot.get(b.ticker)?.[ci];
                    return v != null && v < lo;
                  });
                  const outHi = frameBanks.filter((b) => {
                    const v = snapshot.get(b.ticker)?.[ci];
                    return v != null && v > hi;
                  });
                  const at = (v: number) => leftOf(axisPos(v, lo, hi, m.log));

                  const cut = (list: BoardBank[]) =>
                    list
                      .map((b) => `${b.name} ${formatMetricValue(snapshot.get(b.ticker)![ci], m.unit, m.decimals)}`)
                      .join(" · ");

                  // Δ (two picks) or the set's spread (three or four).
                  let tail: ReactNode = <span className="text-muted-foreground">—</span>;
                  if (picks.length === 2) {
                    const a = snapshot.get(picks[0])?.[ci] ?? null;
                    const b = snapshot.get(picks[1])?.[ci] ?? null;
                    if (a != null && b != null) {
                      const d = a - b;
                      const sa = c.scores.get(picks[0]);
                      const sb = c.scores.get(picks[1]);
                      const tone =
                        m.direction === "neutral" || Math.abs(d) < 1e-12 || sa == null || sb == null
                          ? "text-muted-foreground"
                          : sa > sb
                            ? "text-positive"
                            : "text-negative";
                      tail = (
                        <span className={tone}>
                          {tx(d > 0 ? "+" : d < 0 ? "−" : "")}
                          {compact
                            ? tx(bareValue(formatMetricValue(Math.abs(d), m.unit, m.decimals)))
                            : tx(formatMetricValue(Math.abs(d), m.unit, m.decimals).replace("%", "pp"))}
                        </span>
                      );
                    }
                  } else if (pickVals.length >= 2) {
                    tail = (
                      <span className="text-muted-foreground">
                        {compact
                          ? tx(bareValue(formatMetricValue(Math.max(...pickVals) - Math.min(...pickVals), m.unit, m.decimals)))
                          : tx(formatMetricValue(
                          Math.max(...pickVals) - Math.min(...pickVals),
                          m.unit,
                          m.decimals,
                        ).replace("%", "pp"))}
                      </span>
                    );
                  }

                  return (
                    <div
                      key={m.key}
                      className="grid items-center border-b border-hair py-2.5"
                      style={{ gridTemplateColumns: gridCols }}
                    >
                      <div className={compact ? "pb-1" : "pr-3.5"} style={compact ? { gridColumn: "1 / -1" } : undefined}>
                        <div className="text-[13.5px] font-medium leading-tight text-foreground">
                          {tx(m.label)}
                          <span className="ml-1 font-normal text-faint" title={tx(dirNote)}>
                            {tx(arrow)}
                          </span>
                          {/* The formula sits behind the icon: printed under
                              every label it turned the column into a wall of text. */}
                          <InfoTip label={tx("About {0}", { 0: tx(m.label) })} className="ml-1.5">
                            {tx(m.rule)}
                            <span className="mt-1 block text-faint">{tx(dirNote)}</span>
                          </InfoTip>
                        </div>
                      </div>

                      {/* the strip */}
                      <div className="relative h-11 px-1.5">
                        {c.n >= 2 ? (
                          <>
                            <div className="absolute inset-x-1.5 top-6 h-px bg-hair" />
                            <div
                              className="absolute top-[19px] h-[11px] rounded-[1px] bg-hair"
                              style={{
                                left: at(c.q1),
                                width: `calc(${axisPos(c.q3, lo, hi, m.log) - axisPos(c.q1, lo, hi, m.log)}% - ${
                                  ((axisPos(c.q3, lo, hi, m.log) - axisPos(c.q1, lo, hi, m.log)) / 100) * 12
                                }px)`,
                              }}
                            />
                            {frameBanks.map((b) => {
                              const v = snapshot.get(b.ticker)?.[ci];
                              if (v == null || picks.includes(b.ticker)) return null;
                              const clipped = v < lo || v > hi;
                              return (
                                <div
                                  key={b.ticker}
                                  title={tx(`${b.name} · ${formatMetricValue(v, m.unit, m.decimals)}${
                                    clipped ? " — beyond the axis" : ""
                                  }`)}
                                  className={`absolute w-px bg-context ${
                                    clipped ? "top-[22px] h-[5px] opacity-55" : "top-5 h-[9px]"
                                  }`}
                                  style={{ left: at(v) }}
                                />
                              );
                            })}
                            <div
                              className="absolute top-4 h-[17px] w-px bg-faint"
                              style={{ left: at(c.med) }}
                            />
                            <div
                              className="absolute -top-0.5 whitespace-nowrap text-[11px] tabular-nums text-faint"
                              style={{
                                left: at(c.med),
                                transform:
                                  axisPos(c.med, lo, hi, m.log) < 12
                                    ? "translateX(0)"
                                    : axisPos(c.med, lo, hi, m.log) > 88
                                      ? "translateX(-100%)"
                                      : "translateX(-50%)",
                              }}
                            >{tx("median ")}{tx(formatMetricValue(c.med, m.unit, m.decimals))}
                            </div>
                            {picks.map((t, i) => {
                              const v = snapshot.get(t)?.[ci];
                              if (v == null) return null;
                              const r = c.ranks.get(t);
                              return (
                                <div
                                  key={t}
                                  title={tx(`${nameOf(t)} · ${formatMetricValue(v, m.unit, m.decimals)}${
                                    r ? tx(" · rank {0}/{1}", {0: r, 1: c.n}) : ""
                                  }`)}
                                  className="absolute top-[18px] -ml-[5.5px] size-[11px] rounded-full border-[1.5px] border-card"
                                  style={{ left: at(v), background: PICK_COLORS[i] }}
                                />
                              );
                            })}
                            <div className="absolute left-1.5 top-8 text-[11px] tabular-nums text-faint">
                              {outLo.length > 0 && (
                                <>
                                  <span className="cursor-help text-faint" title={tx("beyond the axis — {0}", {0: cut(outLo)})}>
                                    ‹{tx(outLo.length)}
                                  </span>
                                  <span className="mx-[3px] text-faint">·</span>
                                </>
                              )}
                              {tx(formatMetricValue(lo, m.unit, m.decimals))}
                            </div>
                            <div className="absolute right-1.5 top-8 text-[11px] tabular-nums text-faint">
                              {tx(formatMetricValue(hi, m.unit, m.decimals))}
                              {outHi.length > 0 && (
                                <>
                                  <span className="mx-[3px] text-faint">·</span>
                                  <span className="cursor-help text-faint" title={tx("beyond the axis — {0}", {0: cut(outHi)})}>
                                    ›{tx(outHi.length)}
                                  </span>
                                </>
                              )}
                            </div>
                          </>
                        ) : (
                          <div className="absolute left-1.5 top-5 text-[11.5px] text-faint">{tx("only ")}{tx(c.n)}{tx(" bank")}{tx(c.n === 1 ? "" : "s")}{tx(" filed this in the frame")}</div>
                        )}
                      </div>

                      {/* the picks' values */}
                      {shown.map((t, i) => {
                        const v = snapshot.get(t)?.[ci] ?? null;
                        const r = c.ranks.get(t);
                        return (
                          <div key={t} className="pl-2.5 text-right">
                            <div
                              className="text-[14px] font-semibold tabular-nums leading-tight"
                              style={{ color: v == null ? "var(--faint)" : PICK_COLORS[i] }}
                            >
                              {(() => {
                                const text = formatMetricValue(v, m.unit, m.decimals);
                                const [num, unit] = compact ? splitMoney(text) : [text, null];
                                return unit
                                  ? <>{tx(num)}<span className="block text-[11.5px] font-normal">{tx(unit)}</span></>
                                  : tx(text);
                              })()}
                            </div>
                            <div className="mt-0.5 text-[11.5px] tabular-nums leading-snug text-faint">
                              {tx(v == null ? "not filed" : `${r}/${c.n}`)}
                            </div>
                          </div>
                        );
                      })}

                      <div className="whitespace-nowrap pl-3 text-right text-[13px] tabular-nums max-sm:pl-1">
                        {tx(tail)}
                      </div>
                    </div>
                  );
                })}
              </div>
            );
          })}
        </div>
      </ScrollX>

      <p className="mt-4 max-w-[110ch] border-t border-hair pt-3 text-[12px] leading-relaxed text-faint">{tx("Axis runs the peer frame’s range, clipped to the Tukey whiskers (q₁/q₃ ± 1.5 × IQR) where a lone freak value would otherwise flatten the field — clipped peers are counted at the edge (")}<span className="text-faint">‹3</span>{tx("), and a pick is never clipped out of view. Shaded band is the interquartile range. Assets use a log axis. Ranks are the same percentile rule the grid below colours by.")}</p>
      </div>
      </SectorSection>

      {/* ---- the evidence ---- */}
      <Depth>
        <HeatmapView
          metrics={metrics}
          banks={frameBanks}
          periods={periods}
          panel={panel}
          period={readAt}
          picks={picks}
          frameLabel={FRAME_LABELS[frame]}
          view={view}
          onView={setView}
          metricKey={metricKey}
          onMetric={setMetricKey}
        />
        {tx(marketShare)}
      </Depth>
    </>
  );
}
