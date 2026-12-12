/**
 * Deposit stickiness and related-party lending, from the per-filing summaries
 * of three audit notes (D1 bank_audit_note_summary, written by
 * scripts/build_note_summaries.py) — SERVER fetch + pure math.
 *
 *   deposits by maturity   dep_total and five buckets off the deposit-maturity
 *                          note's grand-total row (demand, up to 1 month incl.
 *                          7-day notice, 1–3 months, 3–12 months, over 1 year
 *                          incl. accumulating accounts)
 *   deposit insurance      saving deposits inside / above the insurance limit
 *   risk group             closing loans to the bank's own risk group, cash by
 *                          party and non-cash, against gross loans (staging
 *                          total) and total regulatory capital
 *
 * A metric the filing did not print has no row, and stays null here. Amounts
 * are thousand TL as filed.
 */
import { cachedAll } from "./db";
import { peersOnly } from "./bank_names";
import { passesValidationSql } from "./validation-gate";

type MetricMap = Record<string, number>;

export interface DepositProfileRow {
  bank_ticker: string;
  period: string;
  total: number;
  /** Shares of total deposits, %. */
  demand: number;
  upTo1m: number;
  m1to3: number;
  m3to12: number;
  over1y: number;
  /** demand + up to 1 month, %. */
  withinMonth: number;
  /** Saving deposits inside the insurance limit, % of saving deposits; null when not printed. */
  insured: number | null;
}

export interface RelatedLendingRow {
  bank_ticker: string;
  period: string;
  /** Thousand TL. */
  cash: number;
  nonCash: number | null;
  subsidiaries: number | null;
  shareholders: number | null;
  otherGroup: number | null;
  /** Cash risk-group loans, % of gross loans; null without the loan book. */
  pctLoans: number | null;
  /** Cash + non-cash risk-group loans, % of total regulatory capital. */
  pctCapital: number | null;
}

export function depositProfile(bank_ticker: string, period: string, m: MetricMap): DepositProfileRow | null {
  const total = m.dep_total;
  if (total == null || total <= 0) return null;
  const pct = (k: string) => ((m[k] ?? 0) / total) * 100;
  const cov = m.ins_saving_covered;
  const exc = m.ins_saving_exceeding;
  return {
    bank_ticker,
    period,
    total,
    demand: pct("dep_demand"),
    upTo1m: pct("dep_m1"),
    m1to3: pct("dep_m1_3"),
    m3to12: pct("dep_m3_12"),
    over1y: pct("dep_y1_plus"),
    withinMonth: pct("dep_demand") + pct("dep_m1"),
    insured: cov != null && exc != null && cov + exc > 0 ? (cov / (cov + exc)) * 100 : null,
  };
}

export function relatedLending(
  bank_ticker: string,
  period: string,
  m: MetricMap,
  loans: number | null,
  capital: number | null,
): RelatedLendingRow | null {
  const cash = m.rg_loans_cash;
  if (cash == null) return null;
  const nonCash = m.rg_loans_noncash ?? null;
  return {
    bank_ticker,
    period,
    cash,
    nonCash,
    subsidiaries: m.rg_loans_cash_associates_subsidiaries ?? null,
    shareholders: m.rg_loans_cash_shareholders ?? null,
    otherGroup: m.rg_loans_cash_other_risk_group ?? null,
    pctLoans: loans != null && loans > 0 ? (cash / loans) * 100 : null,
    pctCapital: capital != null && capital > 0 ? ((cash + (nonCash ?? 0)) / capital) * 100 : null,
  };
}

interface SummaryRow {
  bank_ticker: string;
  period: string;
  metric: string;
  amount: number;
}

async function metricsByFiling(kind: string, prefix: string, since: string): Promise<Map<string, MetricMap>> {
  const rows = await cachedAll<SummaryRow>(
    `SELECT bank_ticker, period, metric, amount FROM bank_audit_note_summary
      WHERE kind = ? AND metric LIKE ? AND period >= ?`,
    [kind, `${prefix}%`, since],
  );
  const out = new Map<string, MetricMap>();
  for (const r of peersOnly(rows)) {
    const k = `${r.bank_ticker}|${r.period}`;
    const m = out.get(k) ?? {};
    m[r.metric] = r.amount;
    out.set(k, m);
  }
  return out;
}

const byPeriod = <T extends { period: string; bank_ticker: string }>(a: T, b: T) =>
  a.period.localeCompare(b.period) || a.bank_ticker.localeCompare(b.bank_ticker);

/** Every bank's deposit maturity profile (with insured share where printed). */
export async function depositProfiles(kind = "unconsolidated", since = "2022Q1"): Promise<DepositProfileRow[]> {
  const [dep, ins] = await Promise.all([metricsByFiling(kind, "dep_", since), metricsByFiling(kind, "ins_", since)]);
  const out: DepositProfileRow[] = [];
  for (const [k, m] of dep) {
    const [bank, period] = k.split("|");
    const row = depositProfile(bank, period, { ...m, ...(ins.get(k) ?? {}) });
    if (row) out.push(row);
  }
  return out.sort(byPeriod);
}

/** Every bank's risk-group lending, against its loan book and capital. */
export async function relatedLendingRows(kind = "unconsolidated", since = "2022Q1"): Promise<RelatedLendingRow[]> {
  const [rg, loans, capital] = await Promise.all([
    metricsByFiling(kind, "rg_", since),
    cachedAll<{ bank_ticker: string; period: string; total_amount: number | null }>(
      `SELECT bank_ticker, period, total_amount FROM bank_audit_stages s
        WHERE s.kind = ? AND s.period_type = 'current' AND s.period >= ?${passesValidationSql("s", "stages")}`,
      [kind, since],
    ),
    cachedAll<{ bank_ticker: string; period: string; total_capital: number | null }>(
      `SELECT bank_ticker, period, total_capital FROM bank_audit_capital c
        WHERE c.kind = ? AND c.period_type = 'current' AND c.period >= ?${passesValidationSql("c", "capital")}`,
      [kind, since],
    ),
  ]);
  const loanOf = new Map(loans.map((r) => [`${r.bank_ticker}|${r.period}`, r.total_amount]));
  const capOf = new Map(capital.map((r) => [`${r.bank_ticker}|${r.period}`, r.total_capital]));
  const out: RelatedLendingRow[] = [];
  for (const [k, m] of rg) {
    const [bank, period] = k.split("|");
    const row = relatedLending(bank, period, m, loanOf.get(k) ?? null, capOf.get(k) ?? null);
    if (row) out.push(row);
  }
  return out.sort(byPeriod);
}
