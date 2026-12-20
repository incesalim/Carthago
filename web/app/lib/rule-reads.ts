/**
 * DeepSeek's reading of the TCMB rule releases, as a second reader beside the
 * rule-based parsers in regulation.ts.
 *
 * Salim (2026-12-19): "Bence bu işi de yapay zekâya havale etmeliyiz.
 * DeepSeek'e." The model reads each release once (scripts/
 * extract_regulation_rules.py --store, daily) and its reading passes three
 * gates before anything here trusts it alone: every number must be in the
 * release's text, a stated previous value must match the value in force, and
 * keys/ranges come from closed lists (src/news/rule_extract.py). The model does
 * not signal doubt, so the page decides structurally:
 *
 *   - parser and model agree       → the figure, marked as confirmed
 *   - parser and model disagree    → the parser's figure, and the page says the
 *                                    model read something else (Telegram alert)
 *   - only the model has a figure  → shown only if its reading passed every
 *                                    gate, and marked as a model reading
 *
 * Rates and 8-week caps are compared by value. Reserve-ratio cells only get a
 * ✓ when the model read the same (previous → new) pair: the model's row labels
 * are the release's wording, so a cell it did not match gets no mark.
 *
 * Backtest over 144 releases since 2022 (2026-12-19): 79 values agree, 0
 * disagree; 25 found by the model only, 15 by the parser only.
 */
import { cachedAll } from "./db";
import { CAP_REGIME_START, type CapKey } from "./regulation";

export interface RuleRead {
  externalId: string;
  /** YYYY-MM-DD. */
  date: string;
  /** policy_rate, on_lending, on_borrowing, cap:<CapKey> → the value the release sets. */
  facts: Record<string, number>;
  /** True when the reading passed every gate. */
  passed: boolean;
  /** Reserve-ratio cells the release sets, as (previous, new) pairs. */
  reserves: { prev: number | null; next: number }[];
}

export type Verdict =
  | { state: "agree"; date: string }
  | { state: "disagree"; model: number; date: string }
  | { state: "model_only"; model: number; date: string };

const CAP_KEYS: readonly CapKey[] = ["gpl", "vehicle", "overdraft", "sme", "nonsme", "fx"];

const num = (v: unknown): number | null => (typeof v === "number" && Number.isFinite(v) ? v : null);

/**
 * The facts one extraction states, named as the page names them. Only the
 * eight-week caps count, and only from the regime start: the page shows no
 * other cap, so a monthly cap from 2024 has nothing to be compared with.
 */
export function readFacts(extraction: unknown, date: string): Record<string, number> {
  const out: Record<string, number> = {};
  if (!extraction || typeof extraction !== "object") return out;
  const ext = extraction as Record<string, unknown>;
  const rate = (k: string, as: string) => {
    const v = ext[k];
    const n = v && typeof v === "object" ? num((v as Record<string, unknown>).new) : null;
    if (n != null) out[as] = n;
  };
  rate("policy_rate", "policy_rate");
  rate("overnight_lending", "on_lending");
  rate("overnight_borrowing", "on_borrowing");
  if (date >= CAP_REGIME_START && Array.isArray(ext.growth_caps)) {
    for (const c of ext.growth_caps as Record<string, unknown>[]) {
      if (!c || c.period !== "eight_week" || !CAP_KEYS.includes(c.key as CapKey)) continue;
      const n = num(c.new);
      if (n != null) out[`cap:${c.key}`] = n;
    }
  }
  return out;
}

/**
 * The model's verdict on one figure the page shows. `parserDate` is the day of
 * the release the parser took the figure from. The latest release in which the
 * model states the fact is what is compared: if that release is older than the
 * parser's, the model said nothing about the parser's release and there is no
 * verdict; if it is newer, the model has seen a statement the parser missed.
 */
export function verdict(
  reads: RuleRead[],
  fact: string,
  parserValue: number | null,
  parserDate: string | null,
): Verdict | null {
  let any: RuleRead | null = null;
  let gated: RuleRead | null = null;
  for (const r of reads) {
    if (!(fact in r.facts)) continue;
    if (!any || r.date >= any.date) any = r;
    if (r.passed && (!gated || r.date >= gated.date)) gated = r;
  }
  if (parserValue == null) {
    // A gated reading older than the parser's release is a superseded value.
    if (!gated || (parserDate != null && gated.date < parserDate)) return null;
    return { state: "model_only", model: gated.facts[fact], date: gated.date };
  }
  if (!any || (parserDate != null && any.date < parserDate)) return null;
  const m = any.facts[fact];
  return Math.abs(m - parserValue) < 1e-9
    ? { state: "agree", date: any.date }
    : { state: "disagree", model: m, date: any.date };
}

/**
 * The reserve ratios the model read from one release. Its row labels are the
 * release's own wording and do not map onto the parser's cells one to one, so
 * a cell is confirmed by its (previous → new) pair; a cell without a matching
 * pair gets no mark rather than a guessed disagreement.
 */
export function readReserves(extraction: unknown): { prev: number | null; next: number }[] {
  if (!extraction || typeof extraction !== "object") return [];
  const rows = (extraction as Record<string, unknown>).reserve_ratios;
  if (!Array.isArray(rows)) return [];
  const out: { prev: number | null; next: number }[] = [];
  for (const r of rows as Record<string, unknown>[]) {
    const next = num(r?.new);
    const prev = num(r?.prev);
    if (next == null || next < 0 || next > 100) continue;
    out.push({ prev, next });
  }
  return out;
}

/** ✓ when the model read this reserve cell's change from the same release. */
export function reserveVerdict(
  read: RuleRead | undefined,
  cell: { prev: number; next: number },
): Verdict | null {
  if (!read) return null;
  const same = (a: number, b: number) => Math.abs(a - b) < 1e-9;
  const hit = read.reserves.some((r) => same(r.next, cell.next) && (r.prev == null || same(r.prev, cell.prev)));
  return hit ? { state: "agree", date: read.date } : null;
}

/** Totals for the method note. */
export function readTotals(reads: RuleRead[]): { releases: number; passed: number } {
  return { releases: reads.length, passed: reads.filter((r) => r.passed).length };
}

export async function ruleReads(): Promise<RuleRead[]> {
  try {
    const rows = await cachedAll<{
      external_id: string;
      published_at: string;
      extraction_json: string;
      problems_json: string;
    }>(
      `SELECT external_id, published_at, extraction_json, problems_json
         FROM regulation_rule_reads WHERE source = 'tcmb' ORDER BY published_at`,
    );
    return rows.map((r) => {
      const date = r.published_at.slice(0, 10);
      let ext: unknown = null;
      let problems: unknown = ["unreadable"];
      try {
        ext = JSON.parse(r.extraction_json);
        problems = JSON.parse(r.problems_json);
      } catch {
        // a row that does not parse is a reading nothing may rest on
      }
      return {
        externalId: r.external_id,
        date,
        facts: readFacts(ext, date),
        passed: Array.isArray(problems) && problems.length === 0,
        reserves: readReserves(ext),
      };
    });
  } catch {
    // The table arrives with migration 0062; a page without the second reader
    // is the page as it was, not an error.
    return [];
  }
}
