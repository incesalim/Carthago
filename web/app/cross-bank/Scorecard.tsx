"use client";

/**
 * The Compare scorecard ("Karne"): the picks against the peer frame, one
 * section, one type scale.
 *
 * Rebuilt 2026-12-19 after Salim found the old one tiring and its type at odds
 * with the "peer frame" vital cards above it. The cards are gone: their medians
 * are the Group median column here, the frame's size, assets and concentration
 * are one context line. Each pick gets a summary card (a fingerprint of its
 * quintile tiles, strong/weak counts, best and weakest metric); each value sits
 * in the same five-step `scoreToTile` cell the Tüm seriler heatmap uses, so the
 * two surfaces speak one colour language. The strip keeps distance to scale but
 * carries no text of its own.
 */
import type { ReactNode } from "react";
import { useText } from "@/i18n/use-text";
import { METRIC_FAMILIES, type MetricDef } from "@/app/lib/heatmap";
import {
  formatMetricBare,
  formatMetricValue,
  metricUnitLabel,
  NO_DATA_FILL,
  scoreToTile,
} from "@/app/lib/heatmap-normalize";
import { InfoTip } from "@/app/components/ui";
import { ScrollX } from "@/app/components/ui/scroll-x";
import HeatmapLegend from "./HeatmapLegend";
import { PICK_COLORS, type BoardBank } from "./picks";
import BankMark from "@/app/components/BankMark";

/** Column statistics over one metric across the framed banks. */
export interface Col {
  /** 0..1 percentile score per ticker (1 = best, or largest when neutral), null when not filed. */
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

/** Top and bottom two fifths: the cells that read green or red. */
const STRONG = 0.6;
const WEAK = 0.4;

/** Position (0..100) of `v` on an axis running lo→hi, log-scaled for size. */
function axisPos(v: number, lo: number, hi: number, log?: boolean): number {
  if (hi === lo) return 50;
  const p = log
    ? ((Math.log10(v) - Math.log10(lo)) / (Math.log10(hi) - Math.log10(lo))) * 100
    : ((v - lo) / (hi - lo)) * 100;
  return Math.max(0, Math.min(100, p));
}

/** The strip is inset 6px each side; land an axis-% on the inset axis. */
function leftOf(p: number): string {
  return `calc(6px + ${p}% - ${(p / 100) * 12}px)`;
}

function Dot({ color, size = 10 }: { color: string; size?: number }) {
  return (
    <span
      aria-hidden
      className="inline-block shrink-0 rounded-full"
      style={{ width: size, height: size, background: color }}
    />
  );
}

export default function Scorecard({
  metrics,
  cols,
  picks,
  frameBanks,
  snapshot,
  nameOf,
  context,
}: {
  metrics: MetricDef[];
  cols: Map<string, Col>;
  picks: string[];
  frameBanks: BoardBank[];
  snapshot: Map<string, (number | null)[]>;
  nameOf: (ticker: string) => string;
  /** The frame in one line (quarter, size, assets, HHI). */
  context: ReactNode;
}) {
  const tx = useText();
  const directional = metrics.filter((m) => m.direction !== "neutral");
  const ciOf = (m: MetricDef) => metrics.findIndex((x) => x.key === m.key);

  // ---- the pick summaries ---------------------------------------------------
  const summaries = picks.map((t) => {
    const scored = directional
      .map((m) => ({ m, s: cols.get(m.key)?.scores.get(t) ?? null }))
      .filter((e): e is { m: MetricDef; s: number } => e.s != null);
    const strong = scored.filter((e) => e.s >= STRONG).length;
    const weak = scored.filter((e) => e.s < WEAK).length;
    // Ties break on metric order, so the line is stable between renders.
    const best = scored.reduce<{ m: MetricDef; s: number } | null>((a, e) => (!a || e.s > a.s ? e : a), null);
    const worst = scored.reduce<{ m: MetricDef; s: number } | null>((a, e) => (!a || e.s < a.s ? e : a), null);
    return { t, strong, weak, best, worst };
  });
  const rankText = (m: MetricDef, t: string) => {
    const c = cols.get(m.key);
    const r = c?.ranks.get(t);
    return r ? `${r}/${c!.n}` : "";
  };

  return (
    <div className="rounded-[10px] border border-border bg-card">
      <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1 px-5 pb-3 pt-4 text-[13px] text-muted-foreground">
        <span className="max-w-[72ch] leading-relaxed">
          {tx("Where your picks stand on every metric against the peer frame. A cell’s colour is the bank’s rank in the frame: dark green is the best fifth, dark red the worst fifth.")}
        </span>
        <span>{context}</span>
      </div>

      {/* one card per pick */}
      <div className="grid grid-cols-2 border-y border-hair lg:grid-cols-4">
        {summaries.map(({ t, strong, weak, best, worst }, i) => (
          <div
            key={t}
            className={`min-w-0 px-5 py-4 ${i % 2 === 1 ? "border-l border-hair" : ""} ${
              i >= 2 ? "max-lg:border-t max-lg:border-hair" : ""
            } ${i >= 1 ? "lg:border-l lg:border-hair" : ""}`}
          >
            <div className="flex items-center gap-2">
              <Dot color={PICK_COLORS[i]} />
              <BankMark ticker={t} size={20} />
              <span className="truncate text-[15px] font-semibold text-foreground">{tx(nameOf(t))}</span>
              <span className="text-[12px] text-faint">{tx(t)}</span>
            </div>
            {/* fingerprint: one tile per directional metric, grouped by family */}
            <div className="mb-2.5 mt-3 flex flex-wrap gap-[5px]" aria-hidden>
              {METRIC_FAMILIES.map((fam) => {
                const rows = directional.filter((m) => m.family === fam);
                if (!rows.length) return null;
                return (
                  <span key={fam} className="flex gap-[2px]">
                    {rows.map((m) => {
                      const tile = scoreToTile(cols.get(m.key)?.scores.get(t) ?? null);
                      return (
                        <span
                          key={m.key}
                          title={tx(`${tx(m.label)}: ${rankText(m, t) || tx("not filed")}`)}
                          className={`block h-[18px] w-2.5 rounded-[2px] ${tile ? "" : "border border-hair"}`}
                          style={{ background: tile?.bg ?? NO_DATA_FILL }}
                        />
                      );
                    })}
                  </span>
                );
              })}
            </div>
            <div className="flex flex-wrap items-baseline gap-x-3.5 whitespace-nowrap text-[13px] text-muted-foreground">
              <span>
                <b className="mr-1 text-[20px] font-semibold tabular-nums text-foreground">{tx(strong)}</b>
                {tx("strong")}
              </span>
              <span>
                <b className="mr-1 text-[20px] font-semibold tabular-nums text-foreground">{tx(weak)}</b>
                {tx("weak")}
              </span>
              <span className="text-faint">{tx("of {0} metrics", { 0: directional.length })}</span>
            </div>
            <div className="mt-2 text-[12.5px] leading-[1.6] text-muted-foreground">
              {best && (
                <div className="truncate" title={tx(best.m.label)}>
                  {tx("Best:")} <span className="font-medium text-foreground">{tx(best.m.label)}</span>{" "}
                  <span className="tabular-nums">{tx(rankText(best.m, t))}</span>
                </div>
              )}
              {worst && (
                <div className="truncate" title={tx(worst.m.label)}>
                  {tx("Weakest:")} <span className="font-medium text-foreground">{tx(worst.m.label)}</span>{" "}
                  <span className="tabular-nums">{tx(rankText(worst.m, t))}</span>
                </div>
              )}
            </div>
          </div>
        ))}
      </div>

      <div className="flex flex-wrap items-center gap-x-5 gap-y-1.5 px-5 pb-1 pt-3.5">
        <HeatmapLegend mode="both" />
        <span className="text-[12.5px] text-muted-foreground">
          {tx("Strong = top 40% of the frame · weak = bottom 40%")}
        </span>
      </div>

      <ScrollX label={tx("Scorecard — scrolls horizontally")}>
        <table className="w-full min-w-[560px] table-fixed border-separate border-spacing-0">
          <colgroup>
            <col className="w-[150px] sm:w-[250px]" />
            {picks.map((t) => (
              <col key={t} className="w-[78px] sm:w-[92px]" />
            ))}
            <col className="w-[76px]" />
            <col className="max-lg:hidden" />
          </colgroup>
          <thead>
            <tr className="text-[12.5px] font-medium text-muted-foreground">
              <th scope="col" className="sticky left-0 z-[1] border-b border-border bg-card pb-2.5 pl-5 pt-3.5 text-left align-bottom font-medium">
                {tx("Metric")}
              </th>
              {picks.map((t, i) => (
                <th key={t} scope="col" className="border-b border-border px-1 pb-2.5 pt-3.5 text-center align-bottom font-medium">
                  <span className="flex items-center justify-center gap-1.5 text-[13px] font-semibold text-foreground">
                    <Dot color={PICK_COLORS[i]} size={9} />
                    {tx(t)}
                  </span>
                  <span className="mt-0.5 block truncate text-[11.5px] font-normal text-faint">{tx(nameOf(t))}</span>
                </th>
              ))}
              <th scope="col" className="border-b border-border px-1 pb-2.5 pt-3.5 text-center align-bottom font-medium">
                {tx("Group median")}
              </th>
              <th scope="col" className="border-b border-border pb-2.5 pl-4 pt-3.5 text-left align-bottom font-medium max-lg:hidden">
                {tx("Spread in the frame")}
              </th>
            </tr>
          </thead>
          <tbody>
            {METRIC_FAMILIES.map((fam) => {
              const rows = metrics.filter((m) => m.family === fam);
              if (!rows.length) return null;
              return [
                <tr key={`h-${fam}`}>
                  <td
                    colSpan={picks.length + 3}
                    className="border-b border-border pb-2 pl-5 pt-5 text-[12px] font-semibold uppercase tracking-[0.06em] text-faint"
                  >
                    <span className="sticky left-5">{tx(fam)}</span>
                  </td>
                </tr>,
                ...rows.map((m) => {
                  const ci = ciOf(m);
                  const c = cols.get(m.key)!;
                  const neutral = m.direction === "neutral";
                  const dirNote = neutral
                    ? "no good side"
                    : m.direction === "higher_better"
                      ? "higher is better"
                      : "lower is better";
                  const unit = metricUnitLabel(m.unit);
                  return (
                    <tr key={m.key}>
                      <td className="sticky left-0 z-[1] border-b border-hair bg-card py-1 pl-5 pr-3 text-[14px] font-medium leading-tight text-foreground">
                        {tx(m.label)}
                        {unit && <span className="ml-1.5 text-[12px] font-normal text-faint">{tx(unit)}</span>}
                        <InfoTip label={tx("About {0}", { 0: tx(m.label) })} className="ml-1.5">
                          {tx(m.rule)}
                          <span className="mt-1 block text-faint">{tx(dirNote)}</span>
                        </InfoTip>
                      </td>
                      {picks.map((t) => {
                        const v = snapshot.get(t)?.[ci] ?? null;
                        const tile = v == null ? null : scoreToTile(c.scores.get(t) ?? null, neutral);
                        const r = c.ranks.get(t);
                        return (
                          <td key={t} className="h-[46px] border-b border-hair px-[3px] py-1">
                            <div
                              className="flex h-[38px] flex-col items-center justify-center rounded-[4px] leading-[1.1]"
                              style={
                                tile
                                  ? { background: tile.bg, color: tile.fg }
                                  : { background: NO_DATA_FILL, color: "var(--faint)" }
                              }
                            >
                              <span className="text-[14.5px] font-semibold tabular-nums">
                                {/* already in the reader's locale: tx() would re-read 3.880 as 3,880 */}
                                {formatMetricBare(v, m.unit, m.decimals, tx.locale)}
                              </span>
                              <span className="mt-0.5 text-[11px] tabular-nums opacity-75">
                                {tx(v == null ? "not filed" : r ? `${r}/${c.n}` : "")}
                              </span>
                            </div>
                          </td>
                        );
                      })}
                      <td className="border-b border-hair text-center text-[14px] tabular-nums text-muted-foreground">
                        {c.n ? formatMetricBare(c.med, m.unit, m.decimals, tx.locale) : "—"}
                      </td>
                      <td className="border-b border-hair pl-4 pr-5 max-lg:hidden">
                        <Strip m={m} ci={ci} c={c} picks={picks} frameBanks={frameBanks} snapshot={snapshot} nameOf={nameOf} />
                      </td>
                    </tr>
                  );
                }),
              ];
            })}
          </tbody>
        </table>
      </ScrollX>

      <p className="max-w-[110ch] px-5 pb-4 pt-3 text-[12px] leading-relaxed text-faint">
        {tx("Spread: the grey line is the frame’s range, clipped to q₁/q₃ ± 1.5 × IQR so one freak value can’t flatten it (clipped banks are counted at the ends, ‹ ›); the shaded band is the middle half, the dark tick the median, the dots your picks. Assets use a log axis. Ranks are among the banks that filed the metric, by the same percentile rule the heatmap below colours by.")}
      </p>
    </div>
  );
}

/** Distance to scale, with no text of its own: range, middle half, median, picks. */
function Strip({
  m,
  ci,
  c,
  picks,
  frameBanks,
  snapshot,
  nameOf,
}: {
  m: MetricDef;
  ci: number;
  c: Col;
  picks: string[];
  frameBanks: BoardBank[];
  snapshot: Map<string, (number | null)[]>;
  nameOf: (ticker: string) => string;
}) {
  const tx = useText();
  if (c.n < 2) {
    return <span className="text-[12px] text-faint">{tx("only {0} filed", { 0: c.n })}</span>;
  }
  // Clip to the Tukey whiskers so one freak value can't flatten the field,
  // but never clip a pick out of view.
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
  const pos = (v: number) => axisPos(v, lo, hi, m.log);
  const fmt = (v: number) => formatMetricValue(v, m.unit, m.decimals);
  const out = (side: "lo" | "hi") =>
    frameBanks.filter((b) => {
      const v = snapshot.get(b.ticker)?.[ci];
      return v != null && (side === "lo" ? v < lo : v > hi);
    });
  const outLo = out("lo");
  const outHi = out("hi");
  const cut = (list: BoardBank[]) =>
    list.map((b) => `${b.name} ${fmt(snapshot.get(b.ticker)![ci] as number)}`).join(" · ");

  // Picks that would sit on one another step to a lane above, then below.
  const LANES = [0, -8, 8];
  const placed: { p: number; lane: number }[] = [];
  const dots = picks
    .map((t, i) => ({ t, i, v: snapshot.get(t)?.[ci] ?? null }))
    .filter((e): e is { t: string; i: number; v: number } => e.v != null)
    .sort((a, b) => a.v - b.v)
    .map((e) => {
      const p = pos(e.v);
      let lane = 0;
      while (lane < LANES.length - 1 && placed.some((q) => q.lane === lane && Math.abs(q.p - p) < 3.2)) lane++;
      placed.push({ p, lane });
      return { ...e, p, lane };
    });

  return (
    <div className="relative h-[30px]">
      {outLo.length > 0 && (
        <span
          className="absolute -left-3.5 top-[7px] cursor-help text-[11px] tabular-nums text-faint"
          title={tx("beyond the axis — {0}", { 0: cut(outLo) })}
        >
          ‹{tx(outLo.length)}
        </span>
      )}
      <div className="absolute inset-x-1.5 top-[14px] h-[2px] bg-hair" />
      <div
        className="absolute top-[10px] h-[10px] rounded-[2px]"
        style={{
          left: leftOf(pos(c.q1)),
          width: `calc(${pos(c.q3) - pos(c.q1)}% - ${((pos(c.q3) - pos(c.q1)) / 100) * 12}px)`,
          background: "color-mix(in oklch, var(--foreground) 8%, var(--card))",
        }}
      />
      {frameBanks.map((b) => {
        const v = snapshot.get(b.ticker)?.[ci];
        if (v == null || picks.includes(b.ticker) || v < lo || v > hi) return null;
        return (
          <div
            key={b.ticker}
            title={tx(`${b.name} · ${fmt(v)}`)}
            className="absolute top-[11px] h-2 w-px bg-context"
            style={{ left: leftOf(pos(v)) }}
          />
        );
      })}
      <div
        className="absolute top-[6px] h-[18px] w-[1.5px] bg-foreground"
        style={{ left: leftOf(pos(c.med)) }}
        title={tx("median {0}", { 0: tx(fmt(c.med)) })}
      />
      {dots.map(({ t, i, v, p, lane }) => (
        <div
          key={t}
          title={tx(`${nameOf(t)} · ${fmt(v)}`)}
          className="absolute -ml-[5px] size-[10px] rounded-full border-[1.5px] border-card"
          style={{ left: leftOf(p), top: 10 + LANES[lane], background: PICK_COLORS[i] }}
        />
      ))}
      {outHi.length > 0 && (
        <span
          className="absolute -right-3.5 top-[7px] cursor-help text-[11px] tabular-nums text-faint"
          title={tx("beyond the axis — {0}", { 0: cut(outHi) })}
        >
          {tx(outHi.length)}›
        </span>
      )}
    </div>
  );
}
