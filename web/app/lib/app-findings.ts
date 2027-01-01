/**
 * The website's computed findings, shaped for the mobile app's wire format
 * (contracts/app-api-v1.ts). Nothing is derived here: headlines, changes, runs,
 * medians and ranks come from the engines the pages render from (findings.ts,
 * macro.ts, bank-overview.ts), so the app and the site cannot print a different
 * sentence or figure for the same measure. Pure: no D1, no React.
 */
import type { BankPeers, Finding, PeerMetric, Text2, WirePoint } from "./app-api-contract.generated";
import { peerTable, pickHero, type PeerRow } from "./bank-overview";
import { GROUP, MEDIAN_OF, MET, UNI_PL, heroHeadline, uniCount } from "./bank-overview-copy";
import { GROUP_LABEL, STREAK_MIN, groupSentence, headline, type Analysis, type GroupId, type Locale, type Pt } from "./findings";
import type { BankMetricRow } from "./heatmap";
import { MACRO_STREAK_MIN, analyseMacro, macroHeadline, MACRO } from "./macro";

/** Five years of history plus the point a year before the first one shown. */
const KEEP = { M: 61, W: 261, Q: 21 } as const;

/** Six decimals: far below anything printed, a third of the bytes. */
const r6 = (v: number) => Math.round(v * 1e6) / 1e6;
const wire = (p: Pt): WirePoint => ({ t: p.period, v: p.value == null ? null : r6(p.value) });
const both = (f: (l: Locale) => string): Text2 => ({ en: f("en"), tr: f("tr") });
const join = (...parts: string[]) => parts.filter(Boolean).join(" ");

export function sectorFinding(a: Analysis): Finding {
  const { m } = a;
  const on = a.streak.n >= STREAK_MIN[m.freq];
  return {
    id: m.id, freq: m.freq, unit: "pct", dp: m.dp, chgDp: m.chgDp,
    label: m.label, metric: m.metric, def: m.def, source: m.table,
    headline: both((l) => headline(a, l).text),
    note: both((l) => join(groupSentence(a, l), m.def[l])),
    last: a.last ? wire(a.last) : null,
    year: a.year ? wire(a.year) : null,
    chgPrev: a.mom, chgYear: a.yoy,
    run: on && a.sec[a.streak.baseIdx] ? { n: a.streak.n, dir: a.streak.dir, from: a.sec[a.streak.baseIdx].period } : null,
    series: a.sec.slice(-KEEP[m.freq]).map(wire),
    ref: a.cpi ? { label: { en: "Average inflation", tr: "Ortalama enflasyon" }, series: a.cpi.series.slice(-KEEP.M).map(wire) } : null,
    groups: a.groups
      .filter((g): g is typeof g & { now: number; prior: number; change: number } => g.eligible && g.now != null && g.prior != null && g.change != null)
      .map((g) => ({ id: g.group, label: GROUP_LABEL[g.group as GroupId], now: r6(g.now), prior: r6(g.prior), change: r6(g.change) })),
  };
}

export function macroFinding(id: string, series: readonly Pt[]): Finding {
  const m = MACRO[id];
  const a = analyseMacro(m, series);
  const on = a.streak.n >= MACRO_STREAK_MIN[m.freq];
  return {
    id, freq: m.freq, unit: m.unit, dp: m.dp, chgDp: m.chgDp,
    label: m.label, metric: m.metric, def: m.def, source: m.source, note: m.note,
    headline: both((l) => macroHeadline(a, l).text),
    last: a.last ? wire(a.last) : null,
    year: a.year ? wire(a.year) : null,
    chgPrev: a.chgPrev, chgYear: a.chgYear,
    run: on && a.sec[a.streak.baseIdx] ? { n: a.streak.n, dir: a.streak.dir, from: a.sec[a.streak.baseIdx].period } : null,
    series: a.sec.slice(-KEEP[m.freq]).map(wire),
    ref: null, groups: [],
  };
}

function peerMetric(r: PeerRow, rows: PeerRow[]): PeerMetric {
  const { spec } = r;
  const hero = pickHero(rows, spec.key)!;
  const words = MET[spec.key]!;
  const k = Math.max(r.worseStreak, r.betterStreak);
  const from = k >= 2 ? r.series[r.series.length - 1 - k]?.period : undefined;
  const rising = (r.betterStreak >= r.worseStreak) === spec.higherIsBetter;
  return {
    key: spec.key, group: spec.group, groupLabel: GROUP[spec.group], label: words.name, def: words.def,
    headline: both((l) => heroHeadline(hero, l)),
    unit: spec.key === "total_assets" ? "tl" : "pct", dp: spec.dec,
    value: r.value, chg: spec.change, qoq: r.qoq, yoy: r.yoy,
    rank: r.rank, n: r.n, higherIsBetter: spec.higherIsBetter,
    median: r.median, q1: r.q1, q3: r.q3, lower: r.field.filter((p) => p.value < r.value).length,
    lo: spec.lo, hi: spec.hi, log: spec.log === true, threshold: spec.threshold ?? null,
    field: r.field.map((p) => r6(p.value)),
    series: r.series.map(wire),
    bands: r.bands.map((b) => ({ t: b.period, lo: b.lo, mid: b.mid, hi: b.hi })),
    run: from ? { n: k, dir: rising ? 1 : -1, from } : null,
  };
}

/** The bank page's "Among peers" at `period`; null when no metric can be ranked. */
export function bankPeers(panel: BankMetricRow[], ticker: string, period: string): BankPeers | null {
  const rows = peerTable(panel, ticker, period).filter((r) => MET[r.spec.key]);
  const hero = pickHero(rows);
  if (!hero) return null;
  const { n, universe } = hero.row;
  return {
    period,
    universe: both((l) => uniCount(n, universe, l)),
    universeName: UNI_PL[universe],
    medianOf: MEDIAN_OF[universe],
    hero: hero.row.spec.key,
    rows: rows.map((r) => peerMetric(r, rows)),
  };
}
