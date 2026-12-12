/**
 * Keep partitions that fail their own validation out of rankings and sector
 * aggregates (SERVER ONLY).
 *
 * `bank_audit_validation` is written beside every extraction by
 * src/audit_reports/validator.py, one row per (bank, period, kind, statement).
 * Until Dec 2026 the bank page drew a ⚠ from it and nothing else did: the
 * scorecard ranked, coloured and averaged a figure the pipeline itself had
 * flagged. QNBFB 2025Q3 ranked with a 6.2% Stage-3 coverage that was the NPL
 * interest-accrual note, not the NPL book.
 *
 * A failing partition is dropped from the metrics that statement feeds — never
 * replaced with a guess. The cell renders "—", the same as an undisclosed one,
 * and the bank page still shows the stored row with its ⚠.
 */
import { cachedAll } from "./db";

/** The validation statements the scorecard and sector aggregates read. */
export type GatedStatement = "stages" | "liquidity" | "capital" | "profit_loss" | "assets" | "npl_movement";

/** SQL fragment for a `WHERE` on a bank_audit_* table aliased `alias`: true when
 *  that row's partition does NOT fail `statement`. Pure string — the statement
 *  name is a fixed literal from the type above, never user input. */
export function passesValidationSql(alias: string, statement: GatedStatement): string {
  return ` AND NOT EXISTS (SELECT 1 FROM bank_audit_validation v
                            WHERE v.bank_ticker = ${alias}.bank_ticker AND v.period = ${alias}.period
                              AND v.kind = ${alias}.kind AND v.statement = '${statement}'
                              AND v.checks_failed > 0)`;
}

/** `bank|period|statement` keys of failing partitions for one kind. Degrades to
 *  an empty set if the table is unreachable — the gate must never take a page
 *  down, and an empty set is exactly the pre-gate behaviour. */
export async function failingPartitions(
  kind: string,
  statements: readonly GatedStatement[],
): Promise<Set<string>> {
  if (statements.length === 0) return new Set();
  try {
    const rows = await cachedAll<{ bank_ticker: string; period: string; statement: string }>(
      `SELECT bank_ticker, period, statement FROM bank_audit_validation
        WHERE kind = ? AND checks_failed > 0
          AND statement IN (${statements.map(() => "?").join(",")})`,
      [kind, ...statements],
    );
    return new Set(rows.map((r) => `${r.bank_ticker}|${r.period}|${r.statement}`));
  } catch {
    return new Set();
  }
}

export const failKey = (ticker: string, period: string, statement: GatedStatement) =>
  `${ticker}|${period}|${statement}`;
