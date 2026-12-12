/**
 * Bad-loan formation by bank — how fast new non-performing loans arrive, and
 * how much of that the bank collects back, from the audited NPL roll-forward
 * (SERVER fetch + pure math).
 *
 *   formation rate  = new NPLs (additions, groups III+IV+V) annualised
 *                     ÷ average gross loans (year-end before, period end)
 *   net formation   = (additions − collections) on the same basis
 *
 * The movement tables are year-to-date flows, so a Q3 figure covers nine
 * months and is annualised ×4/3; Q4 is the full year. Gross loans are the
 * staging note's total (Stage 1+2+3) at the period end and at the prior year
 * end — the `prior` row of the same filing where printed, otherwise the
 * previous Q4 filing. Reducing flows are stored signed either way per bank
 * layout, so their magnitudes are used (credit-risk.ts does the same).
 * Amounts are thousand TL as filed.
 */
import { cachedAll } from "./db";
import { peersOnly } from "./bank_names";
import { passesValidationSql } from "./validation-gate";

export interface FormationInput {
  bank_ticker: string;
  period: string;
  additions: number | null;
  collections: number | null;
  writeOffs: number | null;
  sold: number | null;
  loans: number | null;
  loansPriorYearEnd: number | null;
}

export interface FormationRow {
  bank_ticker: string;
  period: string;
  /** Annualised new NPLs ÷ average gross loans, %. */
  rate: number;
  /** Annualised (new NPLs − collections) ÷ average gross loans, %. */
  netRate: number | null;
  /** Collections as a share of new NPLs, %. */
  collectedShare: number | null;
  /** Year-to-date ₺ thousand, as filed. */
  additions: number;
  collections: number | null;
  disposals: number | null;
}

export function quarterOf(period: string): number | null {
  const m = /^\d{4}Q([1-4])$/.exec(period);
  return m ? Number(m[1]) : null;
}

export function formationRow(r: FormationInput): FormationRow | null {
  const q = quarterOf(r.period);
  if (q == null || r.additions == null || r.loans == null || r.loans <= 0) return null;
  const avg = r.loansPriorYearEnd != null && r.loansPriorYearEnd > 0 ? (r.loans + r.loansPriorYearEnd) / 2 : null;
  if (avg == null) return null;
  const annual = 4 / q;
  const collections = r.collections == null ? null : Math.abs(r.collections);
  const disposals = r.writeOffs == null && r.sold == null ? null : Math.abs(r.writeOffs ?? 0) + Math.abs(r.sold ?? 0);
  return {
    bank_ticker: r.bank_ticker,
    period: r.period,
    rate: ((r.additions * annual) / avg) * 100,
    netRate: collections == null ? null : (((r.additions - collections) * annual) / avg) * 100,
    collectedShare: collections == null || r.additions <= 0 ? null : (collections / r.additions) * 100,
    additions: r.additions,
    collections,
    disposals,
  };
}

function priorQ4(period: string): string {
  return `${Number(period.slice(0, 4)) - 1}Q4`;
}

interface MoveAgg {
  bank_ticker: string;
  period: string;
  additions: number | null;
  collections: number | null;
  write_offs: number | null;
  sold: number | null;
}
interface StageTotal {
  bank_ticker: string;
  period: string;
  period_type: string;
  total_amount: number | null;
}

/** Every bank's formation rate per quarter since `since` (YYYYQn). */
export async function nplFormation(kind = "unconsolidated", since = "2022Q1"): Promise<FormationRow[]> {
  const sinceYear = `${Number(since.slice(0, 4)) - 1}Q4`;
  const [moves, stages] = await Promise.all([
    cachedAll<MoveAgg>(
      `SELECT bank_ticker, period,
              SUM(additions) AS additions, SUM(ABS(collections)) AS collections,
              SUM(ABS(write_offs)) AS write_offs, SUM(ABS(sold)) AS sold
         FROM bank_audit_npl_movement m
        WHERE m.kind = ? AND m.period_type = 'current' AND m.period >= ?${passesValidationSql("m", "npl_movement")}
        GROUP BY bank_ticker, period`,
      [kind, since],
    ),
    cachedAll<StageTotal>(
      `SELECT bank_ticker, period, period_type, total_amount
         FROM bank_audit_stages s
        WHERE s.kind = ? AND s.period >= ?${passesValidationSql("s", "stages")}`,
      [kind, sinceYear],
    ),
  ]);
  const cur = new Map<string, number | null>();
  const prior = new Map<string, number | null>();
  for (const s of stages) {
    const k = `${s.bank_ticker}|${s.period}`;
    (s.period_type === "current" ? cur : prior).set(k, s.total_amount);
  }
  const out: FormationRow[] = [];
  for (const m of peersOnly(moves)) {
    const k = `${m.bank_ticker}|${m.period}`;
    const row = formationRow({
      bank_ticker: m.bank_ticker,
      period: m.period,
      additions: m.additions,
      collections: m.collections,
      writeOffs: m.write_offs,
      sold: m.sold,
      loans: cur.get(k) ?? null,
      loansPriorYearEnd: prior.get(k) ?? cur.get(`${m.bank_ticker}|${priorQ4(m.period)}`) ?? null,
    });
    if (row) out.push(row);
  }
  return out.sort((a, b) => a.period.localeCompare(b.period) || a.bank_ticker.localeCompare(b.bank_ticker));
}

/** One bank's history plus its place in the latest quarter's field. Rank 1 is
 *  the fastest formation; the field is every peer bank with a rate that quarter. */
export function formationForBank(
  rows: FormationRow[],
  ticker: string,
): { own: FormationRow[]; rank: number; field: number } | null {
  const own = rows.filter((r) => r.bank_ticker === ticker);
  const latest = own.at(-1);
  if (!latest) return null;
  const field = rows.filter((r) => r.period === latest.period).sort((a, b) => b.rate - a.rate);
  return { own, rank: field.findIndex((r) => r.bank_ticker === ticker) + 1, field: field.length };
}
