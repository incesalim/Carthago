/**
 * Data behind the Asset Quality journey (overhaul build spec, 2026-12-11):
 * the sector balance-sheet amounts that make up provision coverage, and the
 * audited stage table summed across banks with a matched panel for any
 * year-on-year claim.
 *
 * Both are read without the request's "Data as of" cut (see `uncut`) and cut
 * by the page, which needs the full calendar.
 */

import { peerExclusionSql } from "./bank_names";
import { cachedAll } from "./db";
import { uncut } from "./front-data";
import { passesValidationSql } from "./validation-gate";

// ───────────────────────────────────────────── balance sheet ──
/** One month of BDDK Table 1 for the sector, million TL. */
export interface ProvisionMonth {
  period: string; // YYYY-MM
  loans: number | null; // item 10, Krediler
  npl: number | null; // item 11, Takipteki Alacaklar (gross)
  ecl1: number | null; // item 13, Stage 1
  ecl2: number | null; // item 14, Stage 2
  ecl3: number | null; // item 15, Stage 3
}

const T01_ITEMS: Record<number, keyof Omit<ProvisionMonth, "period">> = { 10: "loans", 11: "npl", 13: "ecl1", 14: "ecl2", 15: "ecl3" };

/**
 * Table 1 items 10, 11, 13, 14 and 15 for the whole sector. The row whose
 * `currency` is 'TL' carries the lira, FX and total columns; `amount_total` is
 * the published total. Stage 3 ÷ NPL reproduces Table 15's coverage ratio
 * (checked over 58 months, largest gap 0.02 points); loans ÷ NPL does NOT
 * reproduce the NPL ratio, whose denominator is BDDK's own cash-loan total.
 */
export async function loadProvisionAmounts(): Promise<ProvisionMonth[]> {
  const rows = await uncut(() => cachedAll<{ year: number; month: number; item_order: number; amount_total: number | null }>(
    `SELECT year, month, item_order, amount_total
       FROM balance_sheet
      WHERE bank_type_code = '10001' AND currency = 'TL' AND item_order IN (10, 11, 13, 14, 15)
      ORDER BY year, month, item_order`,
  ));
  const by = new Map<string, ProvisionMonth>();
  for (const r of rows) {
    const period = `${r.year}-${String(r.month).padStart(2, "0")}`;
    const row = by.get(period) ?? { period, loans: null, npl: null, ecl1: null, ecl2: null, ecl3: null };
    const k = T01_ITEMS[r.item_order];
    if (k) row[k] = r.amount_total == null || !Number.isFinite(r.amount_total) ? null : Number(r.amount_total);
    by.set(period, row);
  }
  return [...by.values()].sort((a, b) => a.period.localeCompare(b.period));
}

// ───────────────────────────────────────────── audited stages ──
/** One quarter of the audited stage table, summed across banks (thousand TL). */
export interface StageQuarter {
  period: string; // YYYYQn
  /** Share set: banks printing Stage 2 and a positive gross total. */
  n: number;
  s2: number;
  s3: number | null;
  tot: number;
  /** Gross loans of the share-set banks that also print Stage 3 (the Stage 3 share's denominator). */
  tot3: number | null;
  /** Stage 2 coverage set: banks printing Stage 2 loans and their provisions. */
  s2e: number | null;
  e2: number | null;
  n2e: number;
  /** Stage 3 coverage set. */
  s3e: number | null;
  e3: number | null;
  n3e: number;
  /** Matched panel: share-set banks that are also in the share set a year earlier, now and then. */
  nm: number;
  s2m: number | null;
  totm: number | null;
  s2mp: number | null;
  totmp: number | null;
}

interface StageBankRow {
  bank_ticker: string;
  period: string;
  stage2_amount: number | null;
  stage3_amount: number | null;
  total_amount: number | null;
  stage2_ecl: number | null;
  stage3_ecl: number | null;
}

const yearBefore = (q: string) => `${Number(q.slice(0, 4)) - 1}${q.slice(4)}`;

/** Pure: sum per-bank stage rows into quarters, with the matched panel. */
export function sumStages(rows: readonly StageBankRow[]): StageQuarter[] {
  const byQ = new Map<string, StageBankRow[]>();
  for (const r of rows) {
    if (!/^\d{4}Q[1-4]$/.test(r.period)) continue;
    (byQ.get(r.period) ?? byQ.set(r.period, []).get(r.period)!).push(r);
  }
  const inShare = (r: StageBankRow) => r.stage2_amount != null && r.total_amount != null && r.total_amount > 0;
  const shareBanks = new Map<string, Map<string, StageBankRow>>();
  for (const [q, rs] of byQ) shareBanks.set(q, new Map(rs.filter(inShare).map((r) => [r.bank_ticker, r])));
  const sum = (xs: (number | null)[]) => (xs.length ? xs.reduce<number>((a, b) => a + (b ?? 0), 0) : null);
  const out: StageQuarter[] = [];
  for (const q of [...byQ.keys()].sort()) {
    const share = [...(shareBanks.get(q)?.values() ?? [])];
    if (!share.length) continue;
    const c2 = (byQ.get(q) ?? []).filter((r) => r.stage2_amount != null && r.stage2_ecl != null);
    const c3 = (byQ.get(q) ?? []).filter((r) => r.stage3_amount != null && r.stage3_ecl != null);
    const prior = shareBanks.get(yearBefore(q));
    const matched = prior ? share.filter((r) => prior.has(r.bank_ticker)) : [];
    const s3rows = share.filter((r) => r.stage3_amount != null);
    out.push({
      period: q,
      n: share.length,
      s2: sum(share.map((r) => r.stage2_amount)) as number,
      s3: s3rows.length ? sum(s3rows.map((r) => r.stage3_amount)) : null,
      tot: sum(share.map((r) => r.total_amount)) as number,
      tot3: s3rows.length ? sum(s3rows.map((r) => r.total_amount)) : null,
      s2e: sum(c2.map((r) => r.stage2_amount)), e2: sum(c2.map((r) => Math.abs(r.stage2_ecl as number))), n2e: c2.length,
      s3e: sum(c3.map((r) => r.stage3_amount)), e3: sum(c3.map((r) => Math.abs(r.stage3_ecl as number))), n3e: c3.length,
      nm: matched.length,
      s2m: matched.length ? sum(matched.map((r) => r.stage2_amount)) : null,
      totm: matched.length ? sum(matched.map((r) => r.total_amount)) : null,
      s2mp: matched.length ? sum(matched.map((r) => prior!.get(r.bank_ticker)!.stage2_amount)) : null,
      totmp: matched.length ? sum(matched.map((r) => prior!.get(r.bank_ticker)!.total_amount)) : null,
    });
  }
  return out;
}

/**
 * Solo (unconsolidated) audited stage tables, current period, peers only
 * (Takasbank out), and partitions failing their own stages validation left
 * out — the same perimeter as credit-risk.ts stageAgg.
 */
export async function loadStagePanel(kind = "unconsolidated"): Promise<StageQuarter[]> {
  const peers = peerExclusionSql("s.bank_ticker");
  const rows = await uncut(() => cachedAll<StageBankRow>(
    `SELECT bank_ticker, period, stage2_amount, stage3_amount, total_amount, stage2_ecl, stage3_ecl
       FROM bank_audit_stages s
      WHERE s.kind = ? AND s.period_type = 'current'${peers.clause}${passesValidationSql("s", "stages")}
      ORDER BY period, bank_ticker`,
    [kind, ...peers.params],
  ));
  return sumStages(rows);
}

/** The quarter that ends a month at or before `month` (YYYY-MM) — "2026-10" → "2026Q3". */
export const quarterEndingBy = (month: string) => {
  const y = Number(month.slice(0, 4)), q = Math.floor(Number(month.slice(5, 7)) / 3);
  return q === 0 ? `${y - 1}Q4` : `${y}Q${q}`;
};
/** Last month of a quarter — "2026Q3" → "2026-09". */
export const quarterEnd = (q: string) => `${q.slice(0, 4)}-${String(Number(q.slice(5)) * 3).padStart(2, "0")}`;
