/**
 * Analyst V2 — sector-first reading.
 *
 * A good bank analyst's first question about any moved ratio is "did this
 * happen to everyone?". The 2026Q1 V1 memos never asked it: they called a
 * ~3pp CET1 fall bank-specific "capital intensity" at GARAN and AKBNK while
 * 32 of 36 banks' CET1 fell the same quarter, because BDDK's fixed-FX-rate
 * RWA forbearance ended on 1 January 2026.
 *
 * Two deterministic pieces live here, both read by tools and by the verifier:
 *
 *  - sectorMove(): the bank's change in one metric against every peer's
 *    change over the same horizon — how many moved the same way, the fleet
 *    median and middle half, the bank's residual, and a classification
 *    (`sector_wide` / `mixed`) plus a reading sentence whose direction words
 *    are written HERE, never by the model.
 *  - contextForPeriod(): the Türkiye context registry entries
 *    (data/context/turkiye_baglam.json) that started, took effect or ended
 *    within the quarter or the quarter before it, plus the policy regime in
 *    force — so a rule change is on the table before a number is interpreted.
 *
 * The registry is loaded by the entry point (it lives outside web/) and
 * passed in through the ToolContext; nothing here touches the filesystem.
 */
import { PEER_EXCLUDED_TICKERS } from "../../bank_names";
import { ordOf, periodFromOrd } from "../../period-math";
import type { Queryable } from "../data";
import { licenceClassOf } from "../sections";

/* ---------------------------------------------------------------- metrics */

export const SECTOR_METRICS = [
  "cet1_ratio",
  "capital_adequacy_ratio",
  "total_rwa",
  "cet1_capital",
  "npl_ratio_pct",
  "stage2_ratio_pct",
  "stage3_coverage_pct",
  "lcr_total",
  "total_assets",
] as const;
export type SectorMetric = (typeof SECTOR_METRICS)[number];

export const HORIZONS = ["qoq", "yoy"] as const;
export type Horizon = (typeof HORIZONS)[number];

interface MetricSpec {
  /** pp = change in percentage points of a ratio; pct = growth of an amount. */
  unit: "pp" | "pct";
  /** Türkiye context registry `affects` tags a rule change on this metric carries. */
  affects: string[];
  /** Claim subject metric/row spellings that mean this metric (folded, upper). */
  aliases: string[];
  /** Thesis wording that means this metric. */
  thesis: RegExp;
}

export const METRIC_SPECS: Record<SectorMetric, MetricSpec> = {
  cet1_ratio: {
    unit: "pp",
    affects: ["sermaye_yeterliligi", "risk_agirligi", "ozkaynak"],
    aliases: ["CET1", "CET1_RATIO", "CET1_RATIO_PCT", "CORE_CAPITAL_RATIO"],
    thesis: /\bCET ?1\b(?!\s*capital)|core (equity|capital) (tier ?1 )?ratio|common equity tier ?1 ratio/i,
  },
  capital_adequacy_ratio: {
    unit: "pp",
    affects: ["sermaye_yeterliligi", "risk_agirligi", "ozkaynak"],
    aliases: ["CAR", "CAPITAL_ADEQUACY_RATIO", "TOTAL_CAPITAL_RATIO"],
    thesis: /\bCAR\b|capital adequacy/i,
  },
  total_rwa: {
    unit: "pct",
    affects: ["risk_agirligi", "sermaye_yeterliligi", "kur"],
    aliases: ["RWA", "TOTAL_RWA", "RISK_WEIGHTED_ASSETS"],
    thesis: /\bRWA\b|risk[- ]weighted assets/i,
  },
  cet1_capital: {
    unit: "pct",
    affects: ["ozkaynak", "sermaye_yeterliligi"],
    aliases: ["CET1_CAPITAL", "CORE_CAPITAL"],
    thesis: /\bCET ?1 capital\b|core capital\b(?! ratio)/i,
  },
  npl_ratio_pct: {
    unit: "pp",
    affects: ["takipteki_krediler", "yeniden_yapilandirma"],
    aliases: ["NPL_RATIO_PCT", "NPL_RATIO", "NPL", "STAGE3_RATIO_PCT"],
    thesis: /\bNPL ratio\b|non-performing loan ratio/i,
  },
  stage2_ratio_pct: {
    unit: "pp",
    affects: ["asama2", "yeniden_yapilandirma"],
    aliases: ["STAGE2_RATIO_PCT", "STAGE2_RATIO", "STAGE_2_RATIO"],
    thesis: /\bstage[- ]?2 (ratio|share|loans)\b/i,
  },
  stage3_coverage_pct: {
    unit: "pp",
    affects: ["karsiliklar", "takipteki_krediler"],
    aliases: ["STAGE3_COVERAGE_PCT", "STAGE3_COVERAGE", "COVERAGE", "NPL_COVERAGE"],
    thesis: /\b(stage[- ]?3 |npl )?coverage\b/i,
  },
  lcr_total: {
    unit: "pp",
    affects: ["likidite", "zorunlu_karsilik"],
    aliases: ["LCR", "LCR_TOTAL"],
    thesis: /\bLCR\b|liquidity coverage/i,
  },
  total_assets: {
    unit: "pct",
    affects: [],
    aliases: ["TOTAL_ASSETS"],
    thesis: /\btotal assets\b|balance[- ]sheet growth/i,
  },
};

/** Share of reporting banks moving the bank's way above which a move is
 *  sector-wide, and the minimum number of reporters for any such call. */
export const SECTOR_WIDE_SHARE = 0.7;
export const MIN_REPORTERS = 8;
/** Below this absolute change a bank counts as flat (pp, or % growth). */
const FLAT_EPS = 0.05;

/* ------------------------------------------------------------ fleet reads */

type FleetValues = Map<SectorMetric, Map<string, number>>;

const num = (v: unknown): number | null => (typeof v === "number" && Number.isFinite(v) ? v : null);

/** Every bank's value of every sector metric at one period/kind, TAKAS out. */
export async function fleetValues(db: Queryable, period: string, kind: string): Promise<FleetValues> {
  const out: FleetValues = new Map(SECTOR_METRICS.map((m) => [m, new Map<string, number>()]));
  const put = (m: SectorMetric, bank: string, v: number | null) => {
    if (v != null && !PEER_EXCLUDED_TICKERS.has(bank)) out.get(m)!.set(bank, v);
  };
  const [cap, stages, liq, assets] = await Promise.all([
    db.all<Record<string, unknown>>(
      "SELECT bank_ticker, cet1_ratio, capital_adequacy_ratio, total_rwa, cet1_capital FROM bank_audit_capital " +
        "WHERE period = ? AND kind = ? AND period_type = 'current'",
      [period, kind],
    ).catch(() => []),
    db.all<Record<string, unknown>>(
      "SELECT bank_ticker, stage2_amount, stage3_amount, total_amount, stage3_coverage FROM bank_audit_stages " +
        "WHERE period = ? AND kind = ? AND period_type = 'current'",
      [period, kind],
    ).catch(() => []),
    db.all<Record<string, unknown>>(
      "SELECT bank_ticker, lcr_total FROM bank_audit_liquidity WHERE period = ? AND kind = ? AND period_type = 'current'",
      [period, kind],
    ).catch(() => []),
    db.all<Record<string, unknown>>(
      "SELECT bank_ticker, MAX(amount_total) AS total FROM bank_audit_balance_sheet " +
        "WHERE period = ? AND kind = ? AND hierarchy = '' AND statement IN ('assets','liabilities') GROUP BY bank_ticker",
      [period, kind],
    ).catch(() => []),
  ]);
  for (const r of cap) {
    const b = String(r.bank_ticker);
    put("cet1_ratio", b, num(r.cet1_ratio));
    put("capital_adequacy_ratio", b, num(r.capital_adequacy_ratio));
    const rwa = num(r.total_rwa);
    put("total_rwa", b, rwa != null && rwa > 0 ? rwa : null);
    const c = num(r.cet1_capital);
    put("cet1_capital", b, c != null && c > 0 ? c : null);
  }
  for (const r of stages) {
    const b = String(r.bank_ticker);
    const total = num(r.total_amount);
    if (total != null && total > 0) {
      const s3 = num(r.stage3_amount);
      const s2 = num(r.stage2_amount);
      put("npl_ratio_pct", b, s3 != null ? (s3 / total) * 100 : null);
      put("stage2_ratio_pct", b, s2 != null ? (s2 / total) * 100 : null);
    }
    const cov = num(r.stage3_coverage);
    put("stage3_coverage_pct", b, cov != null ? cov * 100 : null);
  }
  for (const r of liq) put("lcr_total", String(r.bank_ticker), num(r.lcr_total));
  for (const r of assets) {
    const t = num(r.total);
    put("total_assets", String(r.bank_ticker), t != null && t > 0 ? t : null);
  }
  return out;
}

/* ------------------------------------------------------------ the reading */

export interface SectorMove {
  metric: SectorMetric;
  horizon: Horizon;
  unit: "pp" | "pct";
  bank: string;
  period: string;
  base_period: string;
  kind: string;
  /** null when the bank has no value at either end. */
  bank_change: number | null;
  bank_direction: "up" | "down" | "flat" | null;
  fleet: {
    reporting_banks: number;
    up: number;
    down: number;
    flat: number;
    share_same_direction_as_bank: number | null;
    median_change: number | null;
    p25_change: number | null;
    p75_change: number | null;
  };
  licence_class: { name: string; reporting_banks: number; median_change: number | null };
  /** bank_change − fleet median. */
  residual_vs_median: number | null;
  position: "in_middle_half" | "moved_more_than_most" | "moved_less_than_most" | "against_the_fleet" | null;
  classification: "sector_wide" | "mixed" | "insufficient_data";
  reading: string;
}

function quantile(sorted: number[], q: number): number | null {
  if (!sorted.length) return null;
  const pos = (sorted.length - 1) * q;
  const lo = Math.floor(pos);
  const hi = Math.ceil(pos);
  return sorted[lo] + (sorted[hi] - sorted[lo]) * (pos - lo);
}

const r2 = (v: number | null): number | null => (v == null ? null : Number(v.toFixed(2)));
const dirOf = (c: number): "up" | "down" | "flat" => (Math.abs(c) < FLAT_EPS ? "flat" : c > 0 ? "up" : "down");

function changeOf(unit: "pp" | "pct", now: number, base: number): number | null {
  if (unit === "pp") return now - base;
  return base > 0 ? (now / base - 1) * 100 : null;
}

export function basePeriodOf(period: string, horizon: Horizon): string {
  const o = ordOf(period);
  if (o == null) throw new Error(`bad period ${period}`);
  return periodFromOrd(o - (horizon === "qoq" ? 1 : 4));
}

/**
 * Pure: the classification from two fleet snapshots. Exported for tests so
 * the thresholds are pinned without a database.
 */
export function classifyMove(
  metric: SectorMetric,
  horizon: Horizon,
  bank: string,
  period: string,
  kind: string,
  now: Map<string, number>,
  base: Map<string, number>,
  classOf: (t: string) => string = licenceClassOf,
): SectorMove {
  const unit = METRIC_SPECS[metric].unit;
  const basePeriod = basePeriodOf(period, horizon);
  const changes = new Map<string, number>();
  for (const [b, v] of now) {
    const prev = base.get(b);
    if (prev == null) continue;
    const c = changeOf(unit, v, prev);
    if (c != null && Number.isFinite(c)) changes.set(b, c);
  }
  const all = [...changes.values()].sort((a, b) => a - b);
  const up = all.filter((c) => dirOf(c) === "up").length;
  const down = all.filter((c) => dirOf(c) === "down").length;
  const flat = all.length - up - down;
  const median = quantile(all, 0.5);
  const p25 = quantile(all, 0.25);
  const p75 = quantile(all, 0.75);
  const cls = classOf(bank);
  const inClass = [...changes.entries()].filter(([b]) => classOf(b) === cls).map(([, c]) => c).sort((a, b) => a - b);

  const mine = changes.get(bank) ?? null;
  const myDir = mine == null ? null : dirOf(mine);
  const same = myDir == null || myDir === "flat" ? null : myDir === "up" ? up : down;
  const share = same == null || !all.length ? null : same / all.length;

  let classification: SectorMove["classification"] = "insufficient_data";
  if (all.length >= MIN_REPORTERS && mine != null) {
    classification = share != null && share >= SECTOR_WIDE_SHARE ? "sector_wide" : "mixed";
  }

  let position: SectorMove["position"] = null;
  if (mine != null && median != null && p25 != null && p75 != null) {
    if (mine >= p25 && mine <= p75) position = "in_middle_half";
    else if (dirOf(median) !== "flat" && myDir !== "flat" && myDir !== dirOf(median)) position = "against_the_fleet";
    else if (Math.abs(mine) > Math.abs(median)) position = "moved_more_than_most";
    else position = "moved_less_than_most";
  }

  const residual = mine != null && median != null ? mine - median : null;
  const u = unit === "pp" ? " pp" : "%";
  const fmt = (v: number | null) => (v == null ? "n/a" : `${v > 0 ? "+" : ""}${v.toFixed(2)}${u}`);
  const verb = (d: "up" | "down" | "flat") =>
    unit === "pp" ? (d === "up" ? "rose" : d === "down" ? "fell" : "was flat") : d === "up" ? "grew" : d === "down" ? "shrank" : "was flat";
  let reading: string;
  if (classification === "insufficient_data") {
    reading = mine == null
      ? `${bank} has no ${metric} at ${basePeriod} and ${period}; no sector comparison is possible.`
      : `Only ${all.length} banks report ${metric} at both ${basePeriod} and ${period}; too few for a sector reading.`;
  } else {
    const head = `${metric} ${verb(myDir!)} at ${same ?? 0} of ${all.length} banks between ${basePeriod} and ${period}` +
      ` (fleet median ${fmt(r2(median))}, middle half ${fmt(r2(p25))} to ${fmt(r2(p75))}). ${bank}: ${fmt(r2(mine))}`;
    const where = {
      in_middle_half: "inside the middle half of the fleet",
      moved_more_than_most: "a larger move than most banks",
      moved_less_than_most: "a smaller move than most banks",
      against_the_fleet: "against the direction most banks moved",
    }[position ?? "in_middle_half"];
    reading = classification === "sector_wide"
      ? `${head}, ${where}. This is a sector-wide move: explain it at sector level first (check the context registry for a rule change); only the residual of ${fmt(r2(residual))} against the median is ${bank}-specific.`
      : `${head}, ${where}. The fleet did not move together (${up} up, ${down} down, ${flat} flat), so a bank-specific explanation is admissible.`;
  }

  return {
    metric, horizon, unit, bank, period, base_period: basePeriod, kind,
    bank_change: r2(mine),
    bank_direction: myDir,
    fleet: {
      reporting_banks: all.length, up, down, flat,
      share_same_direction_as_bank: share == null ? null : Number(share.toFixed(3)),
      median_change: r2(median), p25_change: r2(p25), p75_change: r2(p75),
    },
    licence_class: { name: cls, reporting_banks: inClass.length, median_change: r2(quantile(inClass, 0.5)) },
    residual_vs_median: r2(residual),
    position,
    classification,
    reading,
  };
}

export async function sectorMove(
  db: Queryable, bank: string, period: string, kind: string, metric: SectorMetric, horizon: Horizon,
): Promise<SectorMove> {
  const basePeriod = basePeriodOf(period, horizon);
  const [now, base] = await Promise.all([fleetValues(db, period, kind), fleetValues(db, basePeriod, kind)]);
  return classifyMove(metric, horizon, bank, period, kind, now.get(metric)!, base.get(metric)!);
}

/** Every metric × horizon for the run's bank, from four fleet reads. */
export async function allSectorMoves(db: Queryable, bank: string, period: string, kind: string): Promise<SectorMove[]> {
  const [now, q, y] = await Promise.all([
    fleetValues(db, period, kind),
    fleetValues(db, basePeriodOf(period, "qoq"), kind),
    fleetValues(db, basePeriodOf(period, "yoy"), kind),
  ]);
  const out: SectorMove[] = [];
  for (const m of SECTOR_METRICS) {
    out.push(classifyMove(m, "qoq", bank, period, kind, now.get(m)!, q.get(m)!));
    out.push(classifyMove(m, "yoy", bank, period, kind, now.get(m)!, y.get(m)!));
  }
  return out;
}

/* --------------------------------------------------- the context registry */

export interface ContextEvent {
  id: string;
  date: string;
  effective?: string | null;
  end?: string | null;
  kind?: string;
  issuer?: string;
  title: string;
  summary: string;
  affects?: string[];
  analyst_note?: string;
  verification?: string;
  sources?: { type?: string; ref?: string; url?: string }[];
}

export interface ContextRegime {
  id: string;
  start: string;
  end: string | null;
  title: string;
  summary: string;
  watch?: string;
}

export interface ContextRegistry {
  as_of?: string;
  regimes: ContextRegime[];
  events: ContextEvent[];
}

const QUARTER_START: Record<string, string> = { "1": "01-01", "2": "04-01", "3": "07-01", "4": "10-01" };
const QUARTER_END: Record<string, string> = { "1": "03-31", "2": "06-30", "3": "09-30", "4": "12-31" };

/** The quarter's window, opened one quarter back: a rule that took effect or
 *  ended on 1 January shows in the Q1 filing, and one announced in late Q4
 *  usually acts in Q1. `end` dates are inclusive last days, so a forbearance
 *  ending 2025-12-31 falls in the window that opens 2025-10-01. */
export function contextWindow(period: string): { from: string; to: string } {
  const o = ordOf(period);
  if (o == null) throw new Error(`bad period ${period}`);
  const prev = periodFromOrd(o - 1);
  return { from: `${prev.slice(0, 4)}-${QUARTER_START[prev.slice(5)]}`, to: `${period.slice(0, 4)}-${QUARTER_END[period.slice(5)]}` };
}

export interface ContextHit {
  id: string;
  title: string;
  why_in_window: string[];
  kind: string | null;
  issuer: string | null;
  affects: string[];
  summary: string;
  analyst_note: string | null;
  verification: string | null;
  source_refs: string[];
}

export function contextForPeriod(
  reg: ContextRegistry, period: string, affects?: string[] | null,
): { window: { from: string; to: string }; regime: ContextRegime | null; changes: ContextHit[] } {
  const w = contextWindow(period);
  const inW = (d: string | null | undefined) => !!d && d >= w.from && d <= w.to;
  const want = affects && affects.length ? new Set(affects) : null;
  const changes: ContextHit[] = [];
  for (const e of reg.events ?? []) {
    const why: string[] = [];
    if (inW(e.date)) why.push(`dated ${e.date}`);
    if (inW(e.effective)) why.push(`effective ${e.effective}`);
    if (inW(e.end)) why.push(`ended ${e.end}`);
    if (!why.length) continue;
    if (want && !(e.affects ?? []).some((a) => want.has(a))) continue;
    changes.push({
      id: e.id,
      title: e.title,
      why_in_window: why,
      kind: e.kind ?? null,
      issuer: e.issuer ?? null,
      affects: e.affects ?? [],
      summary: e.summary.slice(0, 700),
      analyst_note: e.analyst_note ?? null,
      verification: e.verification ?? null,
      source_refs: (e.sources ?? []).map((s) => s.ref ?? "").filter(Boolean).slice(0, 4),
    });
  }
  changes.sort((a, b) => a.id.localeCompare(b.id));
  // The one in force at the quarter's end. The window opens a quarter earlier, and
  // the first match in it used to be a regime that was already over (2025Q1).
  const regime = (reg.regimes ?? []).filter((r) => r.start <= w.to && (r.end == null || r.end >= w.from)).at(-1) ?? null;
  return { window: w, regime, changes };
}

/* ------------------------------------------------------------- the gate */

/** What the verifier needs to hold a finding to the sector-first rule: for
 *  each metric the run's bank moved with the fleet, which registry entries
 *  in the window bear on it. Built once per run. */
export interface SectorGateEntry {
  metric: SectorMetric;
  horizon: Horizon;
  reading: string;
  context_ids: string[];
}

export function buildSectorGate(moves: SectorMove[], reg: ContextRegistry | null | undefined, period: string): SectorGateEntry[] {
  return moves
    .filter((m) => m.classification === "sector_wide")
    .map((m) => ({
      metric: m.metric,
      horizon: m.horizon,
      reading: m.reading,
      context_ids: reg ? contextForPeriod(reg, period, METRIC_SPECS[m.metric].affects).changes.map((c) => c.id) : [],
    }));
}

const foldUp = (s: string) => s.replace(/İ/g, "I").replace(/ı/g, "i").toUpperCase().replace(/[\s-]+/g, "_");

/** Which sector metrics a finding talks about: claim subjects first, thesis wording second. */
export function metricsTouched(
  claims: { subject?: { metric?: string; row?: string } }[], thesis: string,
): Set<SectorMetric> {
  const out = new Set<SectorMetric>();
  for (const c of claims) {
    for (const raw of [c.subject?.metric, c.subject?.row]) {
      if (!raw) continue;
      const k = foldUp(raw);
      for (const m of SECTOR_METRICS) if (METRIC_SPECS[m].aliases.includes(k) || k === foldUp(m)) out.add(m);
    }
  }
  for (const m of SECTOR_METRICS) if (METRIC_SPECS[m].thesis.test(thesis)) out.add(m);
  return out;
}
