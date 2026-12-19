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
import { type MetricDef, type MetricKey } from "@/app/lib/heatmap";
import {
  formatMetricValue,
  median,
  normalizeColumn,
  quantile,
} from "@/app/lib/heatmap-normalize";
import { Depth } from "@/app/components/desk";
import { SectorSection } from "@/app/components/sector-report";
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
import Scorecard, { type Col } from "./Scorecard";
import BankMark from "@/app/components/BankMark";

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
    return { hhi, leader: shares[0], total };
  }, [frameBanks, snapshot]);

  const togglePick = (ticker: string) => {
    setPicks((cur) => {
      const i = cur.indexOf(ticker);
      if (i >= 0) return cur.length > 1 ? cur.filter((t) => t !== ticker) : cur;
      if (cur.length < MAX_PICKS) return [...cur, ticker];
      return [...cur.slice(1), ticker]; // a fifth pick retires the first
    });
  };


  const nameOf = (t: string) => byTicker.get(t)?.name ?? t;

  // ---- render --------------------------------------------------------------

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
                      <BankMark ticker={b.ticker} size={16} className={on ? "" : "-ml-1"} />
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

      {/* ---- the scorecard: the picks against the frame ---- */}
      <SectorSection id="scorecard" title={tx("Scorecard")}>
        <Scorecard
          metrics={metrics}
          cols={cols}
          picks={picks}
          frameBanks={frameBanks}
          snapshot={snapshot}
          nameOf={nameOf}
          context={
            <>
              {tx(readAt)} · {tx("Peer frame")}{" "}
              <b className="font-semibold text-foreground">{tx("{0} banks", { 0: frameBanks.length })}</b>
              {conc && (
                <>
                  {" "}· {tx("total assets")}{" "}
                  <b className="font-semibold text-foreground">{tx(formatMetricValue(conc.total, "trn", 1))}</b>
                  {" "}· {tx("concentration (HHI)")}{" "}
                  <b className="font-semibold tabular-nums text-foreground">{tx(conc.hhi.toFixed(0))}</b>
                </>
              )}
            </>
          }
        />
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
