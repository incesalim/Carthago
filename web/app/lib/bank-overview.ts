/**
 * The bank page's Overview, computed (2026-12-20 redesign).
 *
 * Every number the Overview prints comes from here, on ONE peer basis: the
 * bank's licence class (bank-brief.ts `peerClassOf`), falling back to all banks
 * when the class is too thin to rank in. Four pieces:
 *
 *  - `peerTable`      — each headline metric: value, 8-quarter path, change,
 *                       the field at the latest quarter, median, middle half, rank.
 *  - `pickHero`       — which of those metrics has the strongest story
 *                       (a run of moves the wrong way, an extreme rank, a gap).
 *  - `profitStructure`— trailing-twelve-month P&L per ₺100 of average assets,
 *                       the bank against the per-line peer median. Lines are cut
 *                       from the same reconciled bridge as the Financials view,
 *                       so they add up to ROA exactly.
 *  - `balanceMix` / `stageTable` — what the balance sheet holds and how it is
 *                       funded, and the loan stages with their coverage.
 *
 * Medians are taken per line and are NOT additive; the page says so.
 */
import type { BankMetricRow, MetricKey } from "./heatmap";
import type { BankStages, PlRow } from "./audit";
import type { BsLine } from "./bank-overview-data";
import { peerClassOf } from "./bank-brief";
import { derivePlRows } from "./pl-basis";
import { buildInterestFlow, buildWaterfall } from "./pl-shape";
import { buildProfitBridge } from "./profit-bridge";
import { ordOf, periodFromOrd } from "./period-math";

export type PeerUniverse = "deposit" | "participation" | "devinv" | "all";

const median = (xs: number[]): number | null => {
  if (!xs.length) return null;
  const s = [...xs].sort((a, b) => a - b);
  const m = Math.floor(s.length / 2);
  return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
};
const quantile = (xs: number[], q: number): number | null => {
  if (!xs.length) return null;
  const s = [...xs].sort((a, b) => a - b);
  const p = (s.length - 1) * q;
  const lo = Math.floor(p);
  const hi = Math.ceil(p);
  return s[lo] + (s[hi] - s[lo]) * (p - lo);
};
const shift = (period: string, n: number): string | null => {
  const o = ordOf(period);
  return o == null ? null : periodFromOrd(o + n);
};

/**
 * The peer universe for `ticker`: its licence class when at least `minField`
 * banks of the class have a value at `period` on `has`, else all banks.
 */
export function universeFor(
  ticker: string,
  members: string[],
  minField = 8,
): { universe: PeerUniverse; banks: Set<string> } {
  const cls = peerClassOf(ticker) as PeerUniverse | null;
  const inClass = cls ? members.filter((t) => peerClassOf(t) === cls) : [];
  if (cls && inClass.length >= minField) return { universe: cls, banks: new Set(inClass) };
  return { universe: "all", banks: new Set(members) };
}

// ─────────────────────────────────────────────────────────── peer table ──

export interface PeerSpec {
  key: MetricKey;
  group: "scale" | "capital" | "quality" | "returns" | "liquidity";
  /** Stored value × scale = displayed value (fractions → %). */
  scale: number;
  dec: number;
  higherIsBetter: boolean;
  /** "pp": changes in points; "growth": changes in % (size). */
  change: "pp" | "growth";
  /** Strip axis window; values beyond are clamped to the edge. */
  lo: number;
  hi: number;
  log?: boolean;
  /** Regulatory line drawn on the strip. */
  threshold?: number;
}

export const PEER_SPECS: PeerSpec[] = [
  { key: "total_assets", group: "scale", scale: 1, dec: 2, higherIsBetter: true, change: "growth", lo: 1e6, hi: 2e10, log: true },
  { key: "car", group: "capital", scale: 1, dec: 1, higherIsBetter: true, change: "pp", lo: 8, hi: 40, threshold: 12 },
  { key: "cet1", group: "capital", scale: 1, dec: 1, higherIsBetter: true, change: "pp", lo: 6, hi: 40 },
  { key: "npl_ratio", group: "quality", scale: 100, dec: 2, higherIsBetter: false, change: "pp", lo: 0, hi: 8 },
  { key: "npl_coverage", group: "quality", scale: 100, dec: 1, higherIsBetter: true, change: "pp", lo: 30, hi: 100 },
  { key: "roe", group: "returns", scale: 100, dec: 1, higherIsBetter: true, change: "pp", lo: -10, hi: 50 },
  { key: "nim", group: "returns", scale: 100, dec: 2, higherIsBetter: true, change: "pp", lo: 0, hi: 15 },
  { key: "cost_income", group: "returns", scale: 100, dec: 1, higherIsBetter: false, change: "pp", lo: 20, hi: 110 },
  { key: "lcr", group: "liquidity", scale: 1, dec: 0, higherIsBetter: true, change: "pp", lo: 80, hi: 400, threshold: 100 },
];

export interface PeerRow {
  spec: PeerSpec;
  period: string;
  value: number;
  /** The bank's last 8 quarters (displayed units), oldest first; null = not filed. */
  series: { period: string; value: number | null }[];
  qoq: number | null;
  yoy: number | null;
  /** Every peer's value at `period`, the bank included. */
  field: { ticker: string; value: number }[];
  median: number;
  q1: number;
  q3: number;
  /** 1 = best. */
  rank: number;
  n: number;
  universe: PeerUniverse;
  /** Consecutive latest quarters moving the WRONG way / the right way. */
  worseStreak: number;
  betterStreak: number;
  /** The field's median and middle half per quarter of `series`. The bank is in it, as it is in `median`:
   *  left out, the chart and the sentence beside it printed two different medians for one quarter. */
  bands: { period: string; lo: number | null; mid: number | null; hi: number | null }[];
}

function streak(values: (number | null)[], up: boolean): number {
  let n = 0;
  for (let i = values.length - 1; i > 0; i--) {
    const c = values[i];
    const p = values[i - 1];
    if (c == null || p == null) break;
    if (up ? c > p : c < p) n++;
    else break;
  }
  return n;
}

export function peerTable(panel: BankMetricRow[], ticker: string, period: string, minField = 8): PeerRow[] {
  const out: PeerRow[] = [];
  const periods = Array.from({ length: 8 }, (_, i) => shift(period, i - 7)).filter((p): p is string => p != null);
  for (const spec of PEER_SPECS) {
    const at = (p: string) =>
      panel
        .filter((r) => r.period === p && r[spec.key] != null)
        .map((r) => ({ ticker: r.bank_ticker, value: (r[spec.key] as number) * spec.scale }));
    const now = at(period);
    const { universe, banks } = universeFor(ticker, now.map((r) => r.ticker), minField);
    const field = now.filter((r) => banks.has(r.ticker));
    const me = field.find((r) => r.ticker === ticker);
    if (!me || field.length < minField) continue;
    const vals = field.map((r) => r.value);
    const ordered = [...field].sort((a, b) => (spec.higherIsBetter ? b.value - a.value : a.value - b.value));
    const own = new Map(panel.filter((r) => r.bank_ticker === ticker).map((r) => [r.period, r[spec.key] == null ? null : (r[spec.key] as number) * spec.scale]));
    const series = periods.map((p) => ({ period: p, value: own.get(p) ?? null }));
    const change = (back: number) => {
      const prev = series[series.length - 1 - back]?.value ?? null;
      if (prev == null) return null;
      if (spec.change === "growth") return prev > 0 ? (me.value / prev - 1) * 100 : null;
      return me.value - prev;
    };
    const values = series.map((s) => s.value);
    const bands = periods.map((p) => {
      const v = at(p).filter((r) => banks.has(r.ticker)).map((r) => r.value);
      return v.length < minField
        ? { period: p, lo: null, mid: null, hi: null }
        : { period: p, lo: quantile(v, 0.25), mid: median(v), hi: quantile(v, 0.75) };
    });
    out.push({
      spec,
      period,
      value: me.value,
      series,
      qoq: change(1),
      yoy: change(4),
      field,
      median: median(vals) as number,
      q1: quantile(vals, 0.25) as number,
      q3: quantile(vals, 0.75) as number,
      rank: ordered.findIndex((r) => r.ticker === ticker) + 1,
      n: field.length,
      universe,
      worseStreak: streak(values, !spec.higherIsBetter),
      betterStreak: streak(values, spec.higherIsBetter),
      bands,
    });
  }
  return out;
}

export type HeroKind = "worse_streak" | "better_streak" | "worst" | "best" | "gap";

export interface HeroPick {
  row: PeerRow;
  kind: HeroKind;
  streak: number;
}

/**
 * The metric the Overview opens on. A run of three or more quarters moving the
 * wrong way beats everything (that is the story a reader must not miss), then
 * a last or first place, then a two-quarter wrong-way run or a long right-way
 * run, then the widest gap to the median in middle-half widths. Size is never
 * the hero: "the largest bank" is the record line's job. Ties keep table order.
 */
export function pickHero(rows: PeerRow[], forced?: string | null): HeroPick | null {
  const pool = rows.filter((r) => r.spec.key !== "total_assets");
  const score = (r: PeerRow): [number, HeroKind, number] => {
    if (r.worseStreak >= 3) return [100 + r.worseStreak, "worse_streak", r.worseStreak];
    if (r.rank === r.n) return [90, "worst", 0];
    if (r.rank === 1) return [80, "best", 0];
    if (r.worseStreak === 2) return [70, "worse_streak", 2];
    if (r.betterStreak >= 4) return [60 + r.betterStreak, "better_streak", r.betterStreak];
    const iqr = r.q3 - r.q1 || 1;
    return [Math.min(50, Math.abs(r.value - r.median) / iqr), "gap", 0];
  };
  const pick = (r: PeerRow): HeroPick => {
    const [, kind, k] = score(r);
    return { row: r, kind, streak: k };
  };
  if (forced) {
    const f = rows.find((r) => r.spec.key === forced);
    if (f) return pick(f);
  }
  let best: PeerRow | null = null;
  let bestScore = -1;
  for (const r of pool) {
    const s = score(r)[0];
    if (s > bestScore) {
      best = r;
      bestScore = s;
    }
  }
  return best ? pick(best) : null;
}

// ──────────────────────────────────────────────────── profit structure ──

export const PROFIT_LINES = ["nii", "fees", "other", "provisions", "opex", "other_items", "tax"] as const;
export type ProfitLine = (typeof PROFIT_LINES)[number];
export type ProfitVector = Record<ProfitLine | "roa", number>;

/** Bridge columns → the seven lines (₺ thousands). Null when the bridge does not reconcile. */
export function profitLines(rows: PlRow[] | null, roles?: Record<string, string>): ProfitVector | null {
  if (!rows) return null;
  const b = buildProfitBridge(buildWaterfall(rows, roles), null);
  if (!b) return null;
  const v = (id: string) => b.columns.find((c) => c.id === id)?.value ?? 0;
  const net = b.columns.find((c) => c.id === "net_profit");
  if (!net) return null;
  return {
    nii: v("nii"),
    fees: v("net_fees"),
    other: v("other_income"),
    provisions: v("provisions"),
    opex: v("personnel") + v("other_opex"),
    other_items: v("other_items"),
    tax: v("tax"),
    roa: net.value,
  };
}

const avgAssets = (assets: Map<string, number | null>, period: string, quarters: number): number | null => {
  let s = 0;
  for (let i = 0; i < quarters; i++) {
    const p = shift(period, -i);
    const v = p ? assets.get(p) : null;
    if (v == null || !(v > 0)) return null;
    s += v;
  }
  return s / quarters;
};

export interface ProfitStructure {
  period: string;
  universe: PeerUniverse;
  n: number;
  /** Per ₺100 of average assets, TTM. `roa` reconciles: Σ lines = roa. */
  me: ProfitVector;
  median: ProfitVector;
  /** Rank by contribution to profit (1 = adds most / costs least), and field size per line. */
  rank: Record<ProfitLine | "roa", { rank: number; n: number }>;
  /** Average assets ÷ average equity (= ROE ÷ ROA, both TTM). */
  leverage: { me: number | null; median: number | null };
  roe: { me: number | null; median: number | null };
}

/**
 * TTM P&L per ₺100 of five-quarter average assets for every bank in the
 * universe, and this bank against the per-line median. `plByBank` must hold the
 * three YTD legs of the TTM (period, prior Q4, prior same quarter).
 */
export function profitStructure(
  panel: BankMetricRow[],
  plByBank: Record<string, Record<string, PlRow[]>>,
  rolesByBank: Record<string, Record<string, Record<string, string>>>,
  ticker: string,
  period: string,
  minField = 8,
): ProfitStructure | null {
  const assets = new Map<string, Map<string, number | null>>();
  const ratio = new Map<string, { roe: number | null; roa: number | null }>();
  for (const r of panel) {
    let m = assets.get(r.bank_ticker);
    if (!m) assets.set(r.bank_ticker, (m = new Map()));
    m.set(r.period, r.total_assets);
    if (r.period === period) ratio.set(r.bank_ticker, { roe: r.roe, roa: r.roa });
  }
  const per100 = new Map<string, ProfitVector>();
  for (const [bank, byP] of Object.entries(plByBank)) {
    const avg = avgAssets(assets.get(bank) ?? new Map(), period, 5);
    if (avg == null) continue;
    const lines = profitLines(derivePlRows(byP, period, "ttm"), rolesByBank[bank]?.[period]);
    if (!lines) continue;
    const v = {} as ProfitVector;
    for (const k of Object.keys(lines) as (keyof ProfitVector)[]) v[k] = (lines[k] / avg) * 100;
    per100.set(bank, v);
  }
  const me = per100.get(ticker);
  if (!me) return null;
  const { universe, banks } = universeFor(ticker, [...per100.keys()], minField);
  const field = [...per100.entries()].filter(([t]) => banks.has(t));
  if (field.length < minField) return null;
  const med = {} as ProfitVector;
  const rank = {} as ProfitStructure["rank"];
  for (const k of [...PROFIT_LINES, "roa"] as (ProfitLine | "roa")[]) {
    const vals = field.map(([, v]) => v[k]);
    med[k] = median(vals) as number;
    // Every line is signed so that higher = more profit (expenses are negative).
    const better = vals.filter((x) => x > me[k] + 1e-12).length;
    rank[k] = { rank: better + 1, n: vals.length };
  }
  const lev = (t: string) => {
    const r = ratio.get(t);
    return r?.roe != null && r.roa != null && r.roa !== 0 ? r.roe / r.roa : null;
  };
  const levs = field.map(([t]) => lev(t)).filter((x): x is number => x != null && x > 0);
  const roes = field.map(([t]) => ratio.get(t)?.roe).filter((x): x is number => x != null);
  const myRoe = ratio.get(ticker)?.roe;
  return {
    period,
    universe,
    n: field.length,
    me,
    median: med,
    rank,
    leverage: { me: lev(ticker), median: median(levs) },
    roe: { me: myRoe == null ? null : myRoe * 100, median: roes.length ? (median(roes) as number) * 100 : null },
  };
}

export interface QuarterSlice extends ProfitVector {
  period: string;
}

/** This bank's single quarters, annualised (×4) per ₺100 of the quarter's average assets. */
export function quarterSlices(
  plRows: Record<string, PlRow[]>,
  roles: Record<string, Record<string, string>>,
  assets: Map<string, number | null>,
  periods: string[],
): QuarterSlice[] {
  const out: QuarterSlice[] = [];
  for (const p of periods) {
    const avg = avgAssets(assets, p, 2);
    const lines = avg == null ? null : profitLines(derivePlRows(plRows, p, "q"), roles[p]);
    if (!lines || avg == null) continue;
    const v = { period: p } as QuarterSlice;
    for (const k of Object.keys(lines) as (keyof ProfitVector)[]) v[k] = ((lines[k] * 4) / avg) * 100;
    out.push(v);
  }
  return out;
}

// ─────────────────────────────────────────────────────── balance sheet ──

export const ASSET_PARTS = ["loans", "securities", "cash", "other_assets"] as const;
export const LIAB_PARTS = ["deposits", "borrowed", "money_market", "issued", "other_liab", "equity"] as const;
export type MixPart = (typeof ASSET_PARTS)[number] | (typeof LIAB_PARTS)[number];
export type MixVector = Record<MixPart, number> & { ldr: number | null; equityToAssets: number; loans_abs: number; securities_abs: number; deposits_abs: number; total: number };

const up = (s: string) => s.toLocaleUpperCase("tr-TR");
const ASSET_ROMANS = new Set(["I.", "II.", "III.", "IV.", "V.", "VI.", "VII.", "VIII.", "IX.", "X."]);

/** Which funding bucket a liabilities roman line is, read off its NAME — the
 *  romans shift between the deposit and participation templates (equity is
 *  XVI. on one, XIV. on the other) and some filers print English names. */
export function liabilityBucket(name: string): (typeof LIAB_PARTS)[number] {
  const n = up(name);
  if (/ÖZKAYNAK|EQUITY/.test(n)) return "equity";
  if (/MEVDUAT|KATILIM FON|TOPLANAN FON|DEPOSIT|FUNDS COLLECTED/.test(n)) return "deposits";
  if (/ALINAN KREDİ|FUNDS BORROWED|SERMAYE BENZERİ|SUBORDINATED/.test(n)) return "borrowed";
  if (/PARA PİYASA|MONEY MARKET/.test(n)) return "money_market";
  if (/İHRAÇ EDİLEN|ISSUED/.test(n)) return "issued";
  return "other_liab";
}

/** One bank's mix at one quarter, as fractions of total assets. */
export function mixOf(lines: BsLine[]): MixVector | null {
  const a = lines.filter((l) => l.statement === "assets");
  const total = a.filter((l) => ASSET_ROMANS.has(l.hierarchy)).reduce((s, l) => s + (l.amount ?? 0), 0);
  if (!(total > 0)) return null;
  const amt = (h: string) => a.find((l) => l.hierarchy === h)?.amount ?? null;
  const ac = amt("II.");
  const cash = amt("1.1");
  if (ac == null || cash == null) return null;
  // Securities at amortised cost: the "other financial assets" child of II. —
  // 2.4 on the deposit template, 2.3 on the participation one. By name.
  const acOther = a
    .filter((l) => /^2\.[0-9]$/.test(l.hierarchy) && /D[İI]ĞER|OTHER/.test(up(l.item_name)))
    .reduce((s, l) => s + (l.amount ?? 0), 0);
  const grossLoans = amt("2.1");
  const loans = ac - acOther;
  const securities = (amt("1.2") ?? 0) + (amt("1.3") ?? 0) + acOther;
  const liab: Record<(typeof LIAB_PARTS)[number], number> = { deposits: 0, borrowed: 0, money_market: 0, issued: 0, other_liab: 0, equity: 0 };
  for (const l of lines) if (l.statement === "liabilities") liab[liabilityBucket(l.item_name)] += l.amount ?? 0;
  if (!(liab.equity > 0)) return null;
  const named = liab.deposits + liab.borrowed + liab.money_market + liab.issued + liab.equity;
  return {
    loans: loans / total,
    securities: securities / total,
    cash: cash / total,
    other_assets: (total - loans - securities - cash) / total,
    deposits: liab.deposits / total,
    borrowed: liab.borrowed / total,
    money_market: liab.money_market / total,
    issued: liab.issued / total,
    equity: liab.equity / total,
    other_liab: (total - named) / total,
    ldr: liab.deposits > 0 && grossLoans != null ? grossLoans / liab.deposits : null,
    equityToAssets: liab.equity / total,
    loans_abs: grossLoans ?? loans,
    securities_abs: securities,
    deposits_abs: liab.deposits,
    total,
  };
}

export interface BalanceMix {
  period: string;
  universe: PeerUniverse;
  n: number;
  me: MixVector;
  prev: MixVector | null;
  median: Record<MixPart | "ldr" | "equityToAssets" | "loanGrowth" | "depositGrowth", number | null>;
  loanGrowth: number | null;
  depositGrowth: number | null;
}

export function balanceMix(lines: BsLine[], ticker: string, period: string, minField = 8): BalanceMix | null {
  const prior = shift(period, -4);
  const byBank = new Map<string, { now?: BsLine[]; prev?: BsLine[] }>();
  for (const l of lines) {
    const e = byBank.get(l.bank_ticker) ?? {};
    if (l.period === period) (e.now ??= []).push(l);
    else if (l.period === prior) (e.prev ??= []).push(l);
    byBank.set(l.bank_ticker, e);
  }
  const mixes = new Map<string, { now: MixVector; prev: MixVector | null }>();
  for (const [t, e] of byBank) {
    const now = e.now ? mixOf(e.now) : null;
    if (now) mixes.set(t, { now, prev: e.prev ? mixOf(e.prev) : null });
  }
  const mine = mixes.get(ticker);
  if (!mine) return null;
  const { universe, banks } = universeFor(ticker, [...mixes.keys()], minField);
  const field = [...mixes.entries()].filter(([t]) => banks.has(t)).map(([, m]) => m);
  if (field.length < minField) return null;
  const growth = (m: { now: MixVector; prev: MixVector | null }, k: "loans_abs" | "deposits_abs") =>
    m.prev && m.prev[k] > 0 ? (m.now[k] / m.prev[k] - 1) * 100 : null;
  const med = (f: (m: { now: MixVector; prev: MixVector | null }) => number | null) =>
    median(field.map(f).filter((x): x is number => x != null && Number.isFinite(x)));
  const median_ = {} as BalanceMix["median"];
  for (const k of [...ASSET_PARTS, ...LIAB_PARTS]) median_[k] = med((m) => m.now[k]);
  median_.ldr = med((m) => m.now.ldr);
  median_.equityToAssets = med((m) => m.now.equityToAssets);
  median_.loanGrowth = med((m) => growth(m, "loans_abs"));
  median_.depositGrowth = med((m) => growth(m, "deposits_abs"));
  return {
    period,
    universe,
    n: field.length,
    me: mine.now,
    prev: mine.prev,
    median: median_,
    loanGrowth: growth(mine, "loans_abs"),
    depositGrowth: growth(mine, "deposits_abs"),
  };
}

export interface StageRow {
  stage: 1 | 2 | 3;
  share: number | null;
  shareMedian: number | null;
  shareRank: { rank: number; n: number } | null;
  coverage: number | null;
  coverageMedian: number | null;
  coverageRank: { rank: number; n: number } | null;
}

/** Stage shares of gross loans and their coverage, in %, against the peer medians.
 *  Ranks: a lower stage-2/3 share is better, a higher coverage is better. */
export function stageTable(stages: BankStages[], ticker: string, minField = 8): { rows: StageRow[]; universe: PeerUniverse; total: number | null } | null {
  const usable = stages.filter((s) => s.total_amount != null && s.total_amount > 0 && s.stage1_amount != null);
  const me = usable.find((s) => s.bank_ticker === ticker);
  if (!me) return null;
  const { universe, banks } = universeFor(ticker, usable.map((s) => s.bank_ticker), minField);
  const field = usable.filter((s) => banks.has(s.bank_ticker));
  if (field.length < minField) return null;
  const share = (s: BankStages, k: 1 | 2 | 3) => {
    const a = k === 1 ? s.stage1_amount : k === 2 ? s.stage2_amount : s.stage3_amount;
    return a == null ? null : (a / (s.total_amount as number)) * 100;
  };
  const cover = (s: BankStages, k: 1 | 2 | 3) => {
    const c = k === 1 ? s.stage1_coverage : k === 2 ? s.stage2_coverage : s.stage3_coverage;
    return c == null ? null : c * 100;
  };
  const rankOf = (vals: (number | null)[], v: number | null, higherBetter: boolean) => {
    if (v == null) return null;
    const xs = vals.filter((x): x is number => x != null);
    return { rank: xs.filter((x) => (higherBetter ? x > v : x < v)).length + 1, n: xs.length };
  };
  const rows: StageRow[] = ([1, 2, 3] as const).map((k) => {
    const shares = field.map((s) => share(s, k));
    const covers = field.map((s) => cover(s, k));
    return {
      stage: k,
      share: share(me, k),
      shareMedian: median(shares.filter((x): x is number => x != null)),
      shareRank: k === 1 ? null : rankOf(shares, share(me, k), false),
      coverage: cover(me, k),
      coverageMedian: median(covers.filter((x): x is number => x != null)),
      coverageRank: k === 1 ? null : rankOf(covers, cover(me, k), true),
    };
  });
  return { rows, universe, total: me.total_amount };
}

// ─────────────────────────────────────────────── net interest bridge ──

/** One bank (or the universe's sum) on the NII identity, per ₺100 of average
 *  assets: NII = loan yield × loan share + securities yield × securities share
 *  + other interest income − deposit cost × deposit share − other funding. */
export interface NiiComp {
  loanY: number;
  loanSh: number;
  secY: number;
  secSh: number;
  oth: number;
  depC: number;
  depSh: number;
  othF: number;
  nii: number;
}
export const NII_STEPS = ["loan_rate", "loan_mix", "sec_rate", "sec_mix", "oth", "dep_rate", "dep_mix", "othF"] as const;
export type NiiStep = (typeof NII_STEPS)[number];

export interface NiiBridge {
  universe: PeerUniverse;
  /** Banks summed into the total. */
  n: number;
  total: NiiComp;
  me: NiiComp;
  /** Per-bank median NII per ₺100 (not the start of the bridge: medians do not decompose). */
  median: number | null;
  /** The largest seven banks of the universe by assets, when this bank is one of them. */
  top: { median: number; rank: number; n: number } | null;
  /** Additive: Σ steps = me.nii − total.nii. */
  steps: { id: NiiStep; value: number }[];
}

interface NiiRaw { I: number; II: number; L: number; S: number; D: number; aL: number; aS: number; aD: number; ata: number }

function compOf(x: NiiRaw): NiiComp {
  const p = (v: number) => (v / x.ata) * 100;
  return {
    loanY: x.aL > 0 ? (x.L / x.aL) * 100 : 0,
    loanSh: x.aL / x.ata,
    secY: x.aS > 0 ? (x.S / x.aS) * 100 : 0,
    secSh: x.aS / x.ata,
    oth: p(x.I - x.L - x.S),
    depC: x.aD > 0 ? (x.D / x.aD) * 100 : 0,
    depSh: x.aD / x.ata,
    othF: p(x.II - x.D),
    nii: p(x.I - x.II),
  };
}

/**
 * The bridge from the universe's TOTAL (Σ interest ÷ Σ average assets) to this
 * bank, rate and mix separated, each step changing one factor. A median cannot
 * start it: yield × share equals the interest amount only in aggregate.
 * `bsLines` must carry the five quarter-ends of the trailing year.
 */
export function niiBridge(
  panel: BankMetricRow[],
  plByBank: Record<string, Record<string, PlRow[]>>,
  bsLines: BsLine[],
  ticker: string,
  period: string,
  minField = 8,
): NiiBridge | null {
  const quarters = Array.from({ length: 5 }, (_, i) => shift(period, -i)).filter((p): p is string => p != null);
  if (quarters.length < 5) return null;
  const assets = new Map<string, Map<string, number | null>>();
  for (const r of panel) {
    let m = assets.get(r.bank_ticker);
    if (!m) assets.set(r.bank_ticker, (m = new Map()));
    m.set(r.period, r.total_assets);
  }
  const lines = new Map<string, BsLine[]>();
  for (const l of bsLines) {
    const k = `${l.bank_ticker}|${l.period}`;
    const a = lines.get(k);
    if (a) a.push(l);
    else lines.set(k, [l]);
  }
  const raw = new Map<string, NiiRaw>();
  for (const [bank, byP] of Object.entries(plByBank)) {
    const ata = avgAssets(assets.get(bank) ?? new Map(), period, 5);
    const rows = derivePlRows(byP, period, "ttm");
    if (ata == null || !rows) continue;
    const f = buildInterestFlow(rows);
    if (!f.renderable) continue;
    const src = (id: string) => f.sources.find((n) => n.id === id)?.value ?? 0;
    const dst = (id: string) => f.dests.find((n) => n.id === id)?.value ?? 0;
    let aL = 0, aS = 0, aD = 0, ok = true;
    for (const q of quarters) {
      const m = mixOf(lines.get(`${bank}|${q}`) ?? []);
      if (!m) { ok = false; break; }
      aL += m.loans_abs / 5;
      aS += m.securities_abs / 5;
      aD += m.deposits_abs / 5;
    }
    if (!ok) continue;
    raw.set(bank, { I: f.income, II: f.expense, L: src("src_1.1"), S: src("src_1.5"), D: dst("dst_2.1"), aL, aS, aD, ata });
  }
  const mine = raw.get(ticker);
  if (!mine) return null;
  const { universe, banks } = universeFor(ticker, [...raw.keys()], minField);
  const field = [...raw.entries()].filter(([t]) => banks.has(t));
  if (field.length < minField) return null;
  const sum: NiiRaw = { I: 0, II: 0, L: 0, S: 0, D: 0, aL: 0, aS: 0, aD: 0, ata: 0 };
  for (const [, x] of field) for (const k of Object.keys(sum) as (keyof NiiRaw)[]) sum[k] += x[k];
  const a = compOf(sum);
  const z = compOf(mine);
  const steps: { id: NiiStep; value: number }[] = [
    { id: "loan_rate", value: ((z.loanY - a.loanY) * z.loanSh) },
    { id: "loan_mix", value: (z.loanSh - a.loanSh) * a.loanY },
    { id: "sec_rate", value: (z.secY - a.secY) * z.secSh },
    { id: "sec_mix", value: (z.secSh - a.secSh) * a.secY },
    { id: "oth", value: z.oth - a.oth },
    { id: "dep_rate", value: -(z.depC - a.depC) * z.depSh },
    { id: "dep_mix", value: -(z.depSh - a.depSh) * a.depC },
    { id: "othF", value: -(z.othF - a.othF) },
  ];
  const niis = field.map(([, x]) => compOf(x).nii);
  const latestAssets = (t: string) => assets.get(t)?.get(period) ?? 0;
  const top7 = field.map(([t]) => t).sort((x, y) => (latestAssets(y) as number) - (latestAssets(x) as number)).slice(0, 7);
  let top: NiiBridge["top"] = null;
  // "The largest seven" only means something in a wide field (the deposit banks).
  if (field.length >= 15 && top7.includes(ticker)) {
    const v = top7.map((t) => compOf(raw.get(t) as NiiRaw).nii);
    top = { median: median(v) as number, rank: v.filter((x) => x > z.nii).length + 1, n: v.length };
  }
  return { universe, n: field.length, total: a, me: z, median: median(niis), top, steps };
}
