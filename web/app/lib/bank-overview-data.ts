/**
 * Fleet reads for the bank page's Overview (SERVER ONLY, 2026-12-20).
 *
 * The Overview compares one bank with its licence-class peers on the profit
 * structure (per ₺100 of average assets), the balance-sheet mix and the loan
 * stages. Those need the same few lines for every bank, so each is ONE cached
 * select shared by all bank pages on the same quarter (cachedAll → KV), never a
 * per-bank fan-out. Pure maths lives in bank-overview.ts.
 */
import { cachedAll } from "./db";
import type { PlRow, BankStages } from "./audit";

type Kind = "consolidated" | "unconsolidated";

/** Filed P&L rows for every bank, `{bank: {period: rows}}`. */
export async function fleetPlRows(kind: Kind, periods: string[]): Promise<Record<string, Record<string, PlRow[]>>> {
  if (periods.length === 0) return {};
  const rows = await cachedAll<PlRow & { bank_ticker: string; period: string }>(
    `SELECT bank_ticker, period, item_order, hierarchy, item_name, footnote, amount
       FROM bank_audit_profit_loss
      WHERE kind = ? AND period IN (${periods.map(() => "?").join(",")}) AND hierarchy != ''
      ORDER BY bank_ticker, period, item_order`,
    [kind, ...periods],
  );
  const out: Record<string, Record<string, PlRow[]>> = {};
  for (const { bank_ticker, period, ...row } of rows) ((out[bank_ticker] ??= {})[period] ??= []).push(row);
  return out;
}

/** `bank_audit_pl_roles` for every bank, `{bank: {period: {role: hierarchy}}}`. */
export async function fleetPlRoles(kind: Kind, periods: string[]): Promise<Record<string, Record<string, Record<string, string>>>> {
  if (periods.length === 0) return {};
  const rows = await cachedAll<{ bank_ticker: string; period: string; hierarchy: string; role: string }>(
    `SELECT bank_ticker, period, hierarchy, role
       FROM bank_audit_pl_roles
      WHERE kind = ? AND period IN (${periods.map(() => "?").join(",")})`,
    [kind, ...periods],
  );
  const out: Record<string, Record<string, Record<string, string>>> = {};
  for (const r of rows) ((out[r.bank_ticker] ??= {})[r.period] ??= {})[r.role] = r.hierarchy;
  return out;
}

export interface BsLine {
  bank_ticker: string;
  period: string;
  statement: "assets" | "liabilities";
  hierarchy: string;
  item_name: string;
  amount: number | null;
}

/** The roman lines of both sides plus the asset sub-lines the mix needs
 *  (1.1–1.4 and the amortised-cost children 2.x), for every bank. */
export async function fleetBsLines(kind: Kind, periods: string[]): Promise<BsLine[]> {
  if (periods.length === 0) return [];
  return cachedAll<BsLine>(
    `SELECT bank_ticker, period, statement, hierarchy, item_name, amount_total AS amount
       FROM bank_audit_balance_sheet
      WHERE kind = ? AND period IN (${periods.map(() => "?").join(",")})
        AND statement IN ('assets', 'liabilities')
        AND hierarchy != ''
        AND (hierarchy NOT GLOB '*[0-9]*' OR (statement = 'assets' AND hierarchy GLOB '[12].[0-9]'))`,
    [kind, ...periods],
  );
}

/** TFRS 9 stages for every bank at one quarter. */
export async function fleetStages(kind: Kind, period: string): Promise<BankStages[]> {
  return cachedAll<BankStages>(
    `SELECT bank_ticker, period, kind, period_type,
            stage1_amount, stage2_amount, stage3_amount, total_amount,
            stage1_ecl, stage2_ecl, stage3_ecl, total_ecl,
            stage1_coverage, stage2_coverage, stage3_coverage
       FROM bank_audit_stages
      WHERE kind = ? AND period = ? AND period_type = 'current'`,
    [kind, period],
  );
}
