/**
 * Guardrails for the LLM-generated SQL the Telegram bot runs against D1.
 *
 * The DB is the SAME one the pipeline writes, so the ONLY acceptable statements
 * are read-only single SELECTs. Everything here is defence-in-depth against a
 * prompt-injected or hallucinated write: we never trust the model, we gate the
 * SQL. The whole dataset is already public via the dashboard, so the risks we
 * guard are (a) writes/DDL corrupting data and (b) runaway result size.
 */

/** Tables that exist but must not be exposed to a public querier.
 *
 * The `bist_*` trio is here for a different reason than the other two: those
 * rows are Yahoo-sourced, and Yahoo's terms forbid redistribution outright. The
 * feed was removed on 2026-08-01, but the stored history is still in D1 —
 * retaining it is not redistribution, SERVING it is. Dropping them from the
 * bot's schema prompt only makes the model unlikely to reach for them; this
 * makes it unable to. Delete these entries only alongside a licensed feed.
 *
 * `bot_queries` is the same argument applied to the users. It stores every
 * question anyone has ever asked this bot, verbatim; omitting it from the schema
 * prompt made the model unlikely to reach for it, which by the standard above is
 * the weaker half of the protection. One querier asking for it by name could
 * have read the others' questions back. */
const DENY_TABLES = new Set([
  "bot_usage",
  "bot_queries",
  "d1_migrations",
  "bist_prices",
  "bist_dividends",
  "bist_shares",
]);

/** Newspaper rows sit in two tables that also hold official lines, so the tables
 * cannot be denied outright. A query that names one gets a CTE of the same name
 * without those rows; SQLite resolves the bare name to the CTE, and naming the
 * real table through its schema is refused. Collected for our own use, not
 * served: the papers' terms ask for permission (Salim, 2026-12-24). */
const PRESS_TABLES = ["news_feed", "news_items"];

function hidePressRows(sql: string): string {
  const views = PRESS_TABLES
    .filter((t) => new RegExp(`\\b${t}\\b`, "i").test(sql))
    .map((t) => `${t} AS (SELECT * FROM main.${t} WHERE source NOT IN ('press', 'google_news'))`);
  if (views.length === 0) return sql;
  const own = sql.match(/^with\s+(recursive\s+)?/i);
  return own
    ? `WITH ${own[1] ?? ""}${views.join(", ")}, ${sql.slice(own[0].length)}`
    : `WITH ${views.join(", ")} ${sql}`;
}

// Data-modifying / DDL / dangerous verbs. Matched as whole words (case-insensitive)
// after comments are stripped. None is a table/column name in our schema, so a
// legitimate SELECT never contains them.
const FORBIDDEN = [
  "insert", "update", "delete", "drop", "alter", "create", "replace",
  "attach", "detach", "pragma", "vacuum", "reindex", "trigger", "grant",
  "revoke", "truncate", "into", "commit", "rollback", "savepoint",
];

const MAX_SQL_LEN = 2000;
export const DEFAULT_ROW_CAP = 200;

export type SanitizeResult =
  | { ok: true; sql: string; capImposed?: boolean }
  | { ok: false; error: string };

/**
 * Remove parenthesised groups so a clause can be tested at the TOP level only.
 *
 * `WHERE period IN (SELECT … ORDER BY period DESC LIMIT 8)` contains the word
 * LIMIT, but the outer query has none — testing the raw string let that pass
 * uncapped.
 */
function stripParenGroups(sql: string): string {
  let out = sql, prev = "";
  while (out !== prev) {
    prev = out;
    out = out.replace(/\([^()]*\)/g, " ");
  }
  return out;
}

/** Remove `/* … *​/` and `-- …` comments so they can't hide keywords or `;`. */
function stripSqlComments(sql: string): string {
  return sql
    .replace(/\/\*[\s\S]*?\*\//g, " ")
    .replace(/--[^\n\r]*/g, " ");
}

/**
 * Validate that `raw` is a single read-only SELECT/WITH statement and return a
 * capped, executable form. Rejects anything that could write, run multiple
 * statements, touch a denied table, or is over-long.
 */
export function sanitizeSelect(
  raw: string,
  rowCap: number = DEFAULT_ROW_CAP,
): SanitizeResult {
  if (!raw || !raw.trim()) return { ok: false, error: "empty query" };

  // Work on a comment-free copy for all safety checks.
  let sql = stripSqlComments(raw).trim();
  // SQLite/D1 has no ILIKE; models emit it often. Rewriting to LIKE is safe
  // (ILIKE would only ever error) and keeps the query working.
  sql = sql.replace(/\bilike\b/gi, "LIKE");
  if (sql.length > MAX_SQL_LEN) {
    return { ok: false, error: "query too long" };
  }

  // Strip a single trailing semicolon; any remaining one means multi-statement.
  sql = sql.replace(/;\s*$/, "");
  if (sql.includes(";")) {
    return { ok: false, error: "only a single statement is allowed" };
  }

  if (!/^\s*(with|select)\b/i.test(sql)) {
    return { ok: false, error: "only SELECT / WITH queries are allowed" };
  }

  const lower = sql.toLowerCase();
  for (const kw of FORBIDDEN) {
    if (new RegExp(`\\b${kw}\\b`).test(lower)) {
      return { ok: false, error: `disallowed keyword: ${kw}` };
    }
  }
  for (const t of DENY_TABLES) {
    if (new RegExp(`\\b${t}\\b`).test(lower)) {
      return { ok: false, error: `table not available: ${t}` };
    }
  }

  if (/\bmain\b["'`\]]?\s*\./.test(lower)) {
    return { ok: false, error: "name tables without a schema prefix" };
  }
  sql = hidePressRows(sql);

  // Row cap. Two things went wrong here before:
  //
  //  1. The LIMIT test ran against the WHOLE statement, so a LIMIT inside a
  //     subquery suppressed the outer cap entirely.
  //  2. When the cap DID apply, it silently truncated the population and the
  //     caller reported the truncated count as if it were the whole result. On
  //     a real "NPL ratio since 2024, all banks" query that is 327 rows cut to
  //     200 — dropping Ziraat, VakıfBank, Yapı Kredi, TEB and TSKB with no
  //     error and no warning.
  //
  // So: look for a TOP-LEVEL limit only, clamp the model's own to rowCap, and
  // fetch ONE extra row so the caller can tell "exactly full" from "there was
  // more" and say so.
  const topLevel = stripParenGroups(sql);
  const own = topLevel.match(/\blimit\s+(\d+)/i);
  if (own) {
    const asked = parseInt(own[1], 10);
    if (asked > rowCap) {
      sql = sql.replace(/\blimit\s+\d+(?![\s\S]*\blimit\b)/i, `LIMIT ${rowCap + 1}`);
      return { ok: true, sql, capImposed: true };
    }
    return { ok: true, sql, capImposed: false };
  }
  return { ok: true, sql: `${sql} LIMIT ${rowCap + 1}`, capImposed: true };
}

/** Fold Turkish letters to ASCII so "Garanti"/"GARANTİ"/"İş" compare cleanly. */
function foldTr(s: string): string {
  return s
    .replace(/[İIı]/g, "i").replace(/[Şş]/g, "s").replace(/[Ğğ]/g, "g")
    .replace(/[Üü]/g, "u").replace(/[Öö]/g, "o").replace(/[Çç]/g, "c")
    .toLowerCase();
}

/**
 * Bank tickers the SQL pins to literal values, e.g. `bank_ticker IN ('A','B')`
 * or `p.bank_ticker = 'A' OR p.bank_ticker = 'B'`.
 */
export function enumeratedTickers(sql: string): string[] {
  const out = new Set<string>();
  const clean = stripSqlComments(sql);
  for (const m of clean.matchAll(
    /bank_ticker\s+in\s*\(([^)]*)\)/gi,
  )) {
    for (const lit of m[1].matchAll(/'([^']+)'/g)) out.add(lit[1].toUpperCase());
  }
  // NOT IN narrows just as effectively, and a LIKE chain or a VALUES list is the
  // same choice wearing a different hat.
  for (const m of clean.matchAll(/bank_ticker\s+not\s+in\s*\(([^)]*)\)/gi)) {
    for (const lit of m[1].matchAll(/'([^']+)'/g)) out.add(lit[1].toUpperCase());
  }
  for (const m of clean.matchAll(/bank_ticker\s*(?:=|<>|!=|like)\s*'([^'%_]+)'/gi)) {
    out.add(m[1].toUpperCase());
  }
  return [...out];
}

/**
 * Reject SQL that decides FOR ITSELF which banks to answer about.
 *
 * The bot was asked to rank all banks by branch productivity and answered for
 * eight, having written its own `IN (…)` list of roughly ten tickers. It then
 * reported the gaps *within its own list* ("GARAN and HALKB have no data") as
 * though they were gaps in the dataset — so a partial answer read as an
 * exhaustive one. Twenty-seven banks had the data.
 *
 * The rule: if the query pins bank_ticker to two or more literals and the user
 * named none of them, the model chose the population rather than the database.
 * A question that DOES name banks ("compare Garanti and Akbank") is untouched,
 * and a single-bank query is always allowed.
 *
 * `names` maps ticker -> display name so "Garanti" in the question satisfies
 * 'GARAN' in the SQL.
 */
export function checkTickerEnumeration(
  sql: string,
  question: string,
  names: Record<string, string> = {},
): SanitizeResult {
  const tickers = enumeratedTickers(sql);
  if (tickers.length < 2) return { ok: true, sql };

  const q = foldTr(question);
  const mentioned = tickers.filter((t) => {
    if (q.includes(foldTr(t))) return true;
    const name = names[t];
    // Match on the distinctive first word ("Garanti" for "Garanti BBVA"), which
    // is how people actually refer to these banks.
    return !!name && q.includes(foldTr(name.split(/\s+/)[0]));
  });
  // EVERY pinned ticker must have been named. Accepting the list because ONE
  // matched is bug #2 with a one-word bypass: "how does Garanti compare with
  // the other banks?" + IN ('GARAN','AKBNK','ISCTR','HALKB','YKBNK') answers
  // for 5 of 38 and reads as exhaustive.
  if (mentioned.length === tickers.length) return { ok: true, sql };
  const unnamed = tickers.filter((t) => !mentioned.includes(t));

  return {
    ok: false,
    error:
      `the query hardcodes bank tickers the question never named ` +
      `(${unnamed.slice(0, 5).join(", ")}${unnamed.length > 5 ? "…" : ""}). Do not ` +
      `choose which banks to include — let the WHERE clause select them, so ` +
      `every bank with data is covered`,
  };
}

/**
 * Pull an executable query out of an LLM reply. Prefers a ```sql fenced block;
 * falls back to a bare statement that starts with SELECT/WITH. Returns null if
 * the reply carries no query (i.e. it's a plain-text answer).
 */
export function extractSql(text: string): string | null {
  const fenced = text.match(/```(?:sql)?\s*([\s\S]*?)```/i);
  if (fenced && fenced[1].trim()) return fenced[1].trim();
  const m = text.match(/\b(with|select)\b[\s\S]+/i);
  if (m && /\bfrom\b/i.test(m[0])) return m[0].trim();
  return null;
}

/** Format D1 result rows as a compact monospace table for Telegram / the LLM. */
export function formatTable(
  rows: Record<string, unknown>[],
  maxRows = 20,
  maxCell = 40,
): string {
  if (!rows.length) return "(no rows)";
  const cols = Object.keys(rows[0]);
  const cell = (v: unknown): string => {
    if (v === null || v === undefined) return "";
    let s = typeof v === "number" ? String(v) : String(v);
    if (s.length > maxCell) s = s.slice(0, maxCell - 1) + "…";
    return s;
  };
  const shown = rows.slice(0, maxRows);
  const widths = cols.map((c) =>
    Math.max(c.length, ...shown.map((r) => cell(r[c]).length)),
  );
  const line = (vals: string[]) =>
    vals.map((v, i) => v.padEnd(widths[i])).join("  ").trimEnd();
  const out = [line(cols), line(widths.map((w) => "-".repeat(w)))];
  for (const r of shown) out.push(line(cols.map((c) => cell(r[c]))));
  if (rows.length > maxRows) out.push(`… (+${rows.length - maxRows} more rows)`);
  return out.join("\n");
}

/** Sector-aggregate tables, all keyed by the overlapping bank_type_code. */
const SECTOR_TABLES = [
  "balance_sheet", "income_statement", "loans", "deposits",
  "financial_ratios", "other_data", "weekly_series",
];

/**
 * The three partitions of the sector. Each re-covers its parent in full, so
 * mixing codes from two of them — or adding anything to 10001 — double-counts.
 */
const BANK_TYPE_PARTITIONS: Record<string, string[]> = {
  licence: ["10002", "10003", "10004"],
  ownership: ["10005", "10006", "10007"],
  depositSplit: ["10008", "10009", "10010"],
};

/** Literal bank_type_code values the SQL pins, however it spells the filter. */
function enumeratedBankTypes(sql: string): string[] {
  const clean = stripSqlComments(sql);
  const out = new Set<string>();
  for (const m of clean.matchAll(/bank_type_code\s+in\s*\(([^)]*)\)/gi)) {
    for (const lit of m[1].matchAll(/'(\d+)'/g)) out.add(lit[1]);
  }
  for (const m of clean.matchAll(/bank_type_code\s*=\s*'(\d+)'/gi)) out.add(m[1]);
  return [...out];
}

/**
 * True when a set of bank_type_codes spans more than one view of the sector.
 *
 * 10001 IS the whole sector, so pairing it with anything counts those banks
 * twice; and the three partitions each cover the sector independently, so
 * drawing from two of them does the same.
 */
function mixesPartitions(codes: string[]): boolean {
  if (codes.length < 2) return false;
  if (codes.includes("10001")) return true;
  const hit = Object.values(BANK_TYPE_PARTITIONS)
    .filter((part) => codes.some((c) => part.includes(c))).length;
  return hit > 1;
}

/**
 * Reject an aggregate over the sector tables that doesn't pin bank_type_code.
 *
 * The codes are THREE overlapping partitions of one sector, plus 10001 which is
 * the sector itself. Summing across them counts the same banks repeatedly:
 * asked for the sector's total assets, the bot summed all ten and answered
 * 198,874,433 million TL against a true 51,760,765 — 3.8x too high, and entirely
 * plausible-looking. No error, no warning; the arithmetic was correct and the
 * population was wrong.
 *
 * Allowed: a single-group filter (`bank_type_code = '10001'`), an explicit IN
 * list, or GROUP BY bank_type_code — all of which keep the groups apart.
 * Rejected: SUM/AVG/TOTAL over a sector table with the column unconstrained.
 */
export function checkSectorAggregation(sql: string): SanitizeResult {
  const clean = stripSqlComments(sql);
  const lower = clean.toLowerCase();

  const touchesSector = SECTOR_TABLES.some((t) =>
    new RegExp(`\\b(?:from|join)\\s+${t}\\b`, "i").test(lower),
  );
  if (!touchesSector) return { ok: true, sql };

  // Only aggregation can conflate the groups; a plain SELECT of many rows can't.
  if (!/\b(?:sum|avg|total)\s*\(/i.test(lower)) return { ok: true, sql };

  const codes = enumeratedBankTypes(clean);
  const grouped = /group\s+by[^;]*\bbank_type_code\b/i.test(lower);

  // An IN list is NOT automatically safe: IN ('10001','10002','10003','10004')
  // sums the sector on top of its own licence partition — exactly 2.00x — and
  // reads as a careful, explicit filter.
  if (mixesPartitions(codes)) {
    return {
      ok: false,
      error:
        `it aggregates over bank_type_code ${codes.join(", ")}, which span more ` +
        "than one view of the SAME sector. 10001 is already the whole sector, " +
        "and 10002-10004 (by licence), 10005-10007 (by ownership) and " +
        "10008-10010 each re-cover it, so this counts banks twice. Pick ONE " +
        "code, or one partition, or GROUP BY bank_type_code",
    };
  }

  if (!codes.length && !grouped) {
    return {
      ok: false,
      error:
        "it aggregates a sector table without constraining bank_type_code. Those " +
        "codes are overlapping partitions of the SAME sector, so summing across " +
        "them counts banks two or three times. Use bank_type_code='10001' for the " +
        "whole sector (it is already the total), or GROUP BY bank_type_code",
    };
  }

  // Pinning the bank type is not enough: these tables interleave line items with
  // subtotals and a grand total, so SUM over an unconstrained item column adds
  // the balance sheet to itself — 8.1x on balance_sheet, 2x on loans. Correct
  // arithmetic, wrong population, no error.
  const rowPinned =
    /\b(?:item_order|item_name|is_subtotal|category|item_id)\b\s*(?:=|\bin\b|\blike\b|\bis\b)/i.test(lower) ||
    /group\s+by[^;]*\b(?:item_order|item_name|category|item_id)\b/i.test(lower);
  if (!rowPinned) {
    return {
      ok: false,
      error:
        "it sums a sector table across ALL line items. These tables hold leaf " +
        "lines, subtotals AND a grand total together, so this adds the balance " +
        "sheet to itself (8x on balance_sheet, 2x on loans). Read the labelled " +
        "total row instead — e.g. item_name='TOPLAM AKTİFLER' — or filter " +
        "is_subtotal=0, or GROUP BY item_name",
    };
  }

  return { ok: true, sql };
}

/** Turkish thousand separators: 43520620 -> "43.520.620". Decimals keep a comma. */
export function formatTrNumber(v: number): string {
  const neg = v < 0;
  const abs = Math.abs(v);
  const whole = Math.trunc(abs);
  const frac = abs - whole;
  let s = String(whole).replace(/\B(?=(\d{3})+(?!\d))/g, ".");
  if (frac > 0) {
    // Two decimals is right for money but destroys a fraction: stage coverage is
    // stored as 0.0083, and toFixed(2) makes that "0,01" — or, once trailing
    // zeros are stripped, the malformed "0,". Keep enough significant digits
    // that small values survive, and never emit a bare separator.
    const decimals = abs >= 1 ? 2 : Math.min(6, Math.max(2, -Math.floor(Math.log10(frac)) + 1));
    const fracStr = frac.toFixed(decimals).slice(2).replace(/0+$/, "");
    if (fracStr) s += "," + fracStr;
  }
  return (neg ? "-" : "") + s;
}

/**
 * Render query rows as a numbered list, from the DATA rather than from prose.
 *
 * Takes the first non-numeric column as the label and the first numeric one as
 * the value — which covers the shape this matters for (ticker + figure). Returns
 * null when the rows aren't that shape, so the caller leaves the answer alone.
 */
const LIST_LINE = /^\s*(?:\d+\s*[.)\]]|\(\d+\)|[-–—•·▪‣◦*])\s*\S/;

/** Labels the model typed in its list, for comparing against candidate rows. */
function typedLabels(lines: string[]): string[] {
  const out: string[] = [];
  for (const l of lines) {
    if (!LIST_LINE.test(l)) continue;
    const body = l.replace(/^\s*(?:\d+\s*[.)\]]|\(\d+\)|[-–—•·▪‣◦*])\s*/, "");
    const label = body.split(/\s+[—–:-]\s+|\s{2,}/)[0].trim();
    if (label) out.push(label.toUpperCase());
  }
  return out;
}

/**
 * Render query rows as a numbered list, from the DATA rather than from prose.
 *
 * `valueCol` should be the column the answer is actually ABOUT — normally the
 * one the query sorted by. Picking the first numeric column instead prints the
 * wrong figure under a right-looking caption: for
 * `SELECT bank_ticker, period, stage3_amount, total_amount, npl_pct … ORDER BY
 * npl_pct DESC` it emits the absolute Stage-3 amount under "ranked by NPL
 * ratio", correctly ordered and entirely wrong.
 */
export function renderDataList(
  rows: Record<string, unknown>[],
  valueCol?: string,
): string | null {
  if (!rows.length) return null;
  const cols = Object.keys(rows[0]);
  const isNum = (c: string) =>
    rows.some((r) => typeof r[c] === "number") &&
    rows.every((r) => r[c] === null || typeof r[c] === "number");
  const numeric = cols.filter(isNum);
  const value = valueCol && numeric.includes(valueCol) ? valueCol : numeric[0];
  const label = cols.find((c) => c !== value && !isNum(c)) ?? cols.find((c) => c !== value);
  if (!value || !label) return null;

  return rows
    .map((r, i) => {
      const v = r[value];
      const shown = typeof v === "number" ? formatTrNumber(v) : "—";
      return `${i + 1}. ${String(r[label] ?? "")} — ${shown}`;
    })
    .join("\n");
}

/** The column an ORDER BY sorts on — the one the answer is really about. */
function orderByColumn(sql: string): string | undefined {
  const m = stripSqlComments(sql).match(/order\s+by\s+([a-z_][a-z0-9_]*)/i);
  return m ? m[1].toLowerCase() : undefined;
}

/**
 * Replace the model's hand-typed list with one rendered from the actual rows,
 * keeping everything else it wrote (caption, units, caveats).
 *
 * The model retypes every figure into prose, so a long ranking is 38 chances to
 * drop a digit, and two runs of the same question formatted differently because
 * the provider chain answered from different models. Rendering the list from the
 * rows makes both impossible.
 *
 * Three things keep it honest, each learned from a real failure:
 *  • LABEL OVERLAP — `rows` is whatever the LAST query returned, which is not
 *    always the query the answer is about. Without this check a follow-up
 *    "SELECT period, COUNT(*)" replaced a 38-bank ranking with a list of periods
 *    under the ranking's caption.
 *  • RESPECTING A DELIBERATE TOP-N — if the model listed 5 of 38 rows on
 *    purpose, render the first 5, not all 38, or the list contradicts the
 *    caption above it.
 *  • valueCol from ORDER BY — see renderDataList.
 */
export function substituteDataList(
  prose: string,
  rows: Record<string, unknown>[],
  minRows = 5,
  sql?: string,
): string {
  if (rows.length < minRows) return prose;
  // Strip PAIRED emphasis only. Stripping every '*' also ate leading bullets,
  // which made "* ZIRAAT — 1000" undetectable and left that model's figures
  // untouched while another model's were re-rendered.
  const lines = prose.replace(/\*\*/g, "").replace(/`/g, "").split("\n");
  const listLines = lines.filter((l) => LIST_LINE.test(l));
  if (listLines.length < 3) return prose;

  const value = sql ? orderByColumn(sql) : undefined;
  const rendered = renderDataList(rows, value);
  if (!rendered) return prose;

  // Do the rows actually correspond to what the model listed?
  const typed = typedLabels(lines);
  const rowText = JSON.stringify(rows).toUpperCase();
  const hits = typed.filter((t) => t.length > 1 && rowText.includes(t)).length;
  if (!typed.length || hits / typed.length < 0.5) return prose;

  // A deliberate top-N stays a top-N.
  const slice = typed.length < rows.length ? rows.slice(0, typed.length) : rows;
  const finalList = renderDataList(slice, value);
  if (!finalList) return prose;

  const before: string[] = [];
  const after: string[] = [];
  let seen = false;
  for (const l of lines) {
    if (LIST_LINE.test(l)) { seen = true; continue; }
    (seen ? after : before).push(l);
  }
  return [
    before.join("\n").trim(),
    finalList,
    after.join("\n").trim(),
  ].filter(Boolean).join("\n\n");
}

export function numbersIn(text: string): number[] {
  const out: number[] = [];
  for (const m of text.replace(/,/g, "").matchAll(/-?\d+(?:\.\d+)?/g)) {
    out.push(parseFloat(m[0]));
  }
  return out;
}

/**
 * Figures written in TURKISH notation, as the bot's own replies are:
 * '.' groups thousands and ',' is the decimal separator.
 *
 * Parsing those as English splits every correct figure into fragments —
 * "51.760.765" reads as 51.760 and 765, neither of which is in the data. That
 * made the invented-number guard fire on every well-formed answer, spend its one
 * correction round on noise, and then wave through the genuinely wrong figure
 * that followed (%36,21 where the truth was %35,96).
 *
 * Dates and periods are blanked first: "2025-05" and "2026Q1" are labels, not
 * quantities, and flagging them is the same false positive in another costume.
 */
export interface ProseFigure {
  value: number;
  /** Digits printed after the decimal comma — i.e. how far it was rounded. */
  decimals: number;
  /** Written with a `%` adjacent. Turkish puts it first (`%16,2`), English last. */
  isPercent: boolean;
  /** The other reading of the one ambiguous form — a single separator with
   *  exactly three digits after it and at most three before (`9.561`, `1,234`).
   *  `value` is the Turkish reading (9561, 1.234); `alt` is the other one
   *  (9.561, 1234), so a check can accept the figure if EITHER is in the data.
   *  Absent for every unambiguous form. */
  alt?: { value: number; decimals: number };
}

/**
 * Split a written figure into integer and fractional digits, in EITHER notation.
 *
 * The bot answers in the language of the question, so its own replies are not
 * reliably Turkish: an English answer writes `2.3%` and `51,760,765`, a Turkish
 * one writes `%2,3` and `51.760.765` — the two conventions are exact mirrors.
 * Assuming Turkish read every English decimal as a thousands group, turning
 * "2.3%" into 23 and waving through a ratio that was an order of magnitude out.
 *
 * The rule needs no language detection: a thousands separator always leaves
 * groups of exactly three digits behind it, and a decimal separator almost never
 * does. Where both characters appear the LAST one is the decimal point. The one
 * genuinely ambiguous form is a single separator with exactly three digits after
 * it (`1.234`), which is read as Turkish — the convention this corpus is in.
 */
function splitProseNumber(body: string): { int: string; frac: string } {
  const groupsAllThree = (sep: string): boolean => {
    const parts = body.split(sep);
    return parts.length > 1 && parts.slice(1).every((p) => p.length === 3);
  };
  const asDecimal = (sep: string) => {
    const i = body.indexOf(sep);
    return { int: body.slice(0, i), frac: body.slice(i + 1) };
  };
  const dots = body.includes(".");
  const commas = body.includes(",");

  if (dots && commas) {
    const dec = body.lastIndexOf(".") > body.lastIndexOf(",") ? "." : ",";
    const grp = dec === "." ? "," : ".";
    const i = body.lastIndexOf(dec);
    return { int: body.slice(0, i).split(grp).join(""), frac: body.slice(i + 1) };
  }
  // A lone separator is a thousands mark only if EVERY group after it is a
  // triple. For commas we additionally require two of them, so the ambiguous
  // `1,234` keeps its Turkish decimal reading.
  if (commas) {
    return groupsAllThree(",") && (body.match(/,/g) ?? []).length >= 2
      ? { int: body.split(",").join(""), frac: "" }
      : asDecimal(",");
  }
  if (dots) {
    return groupsAllThree(".")
      ? { int: body.split(".").join(""), frac: "" }
      : asDecimal(".");
  }
  return { int: body, frac: "" };
}

export function figuresInProse(text: string): ProseFigure[] {
  const masked = text
    .replace(/\d{4}-\d{2}(?:-\d{2})?/g, " ")   // 2025-05, 2026-05-31
    .replace(/\d{4}\s*Q\d/gi, " ");            // 2026Q1
  const out: ProseFigure[] = [];
  // Must END on a digit, so the '.' in a numbered list ("1. ZIRAAT") and a
  // clause comma ("…, 2. VAKBN") are not swallowed as separators.
  for (const m of masked.matchAll(/-?\d(?:[\d.,]*\d)?/g)) {
    const raw = m[0];
    const neg = raw.startsWith("-");
    const { int, frac } = splitProseNumber(neg ? raw.slice(1) : raw);
    const n = parseFloat(`${int || "0"}.${frac || "0"}`);
    if (!Number.isFinite(n)) continue;
    const start = m.index ?? 0;
    const body = neg ? raw.slice(1) : raw;
    const amb = /^\d{1,3}([.,])\d{3}$/.exec(body);
    let alt: ProseFigure["alt"];
    if (amb) {
      // splitProseNumber read `.` as thousands and `,` as decimal; flip it.
      const other = amb[1] === "." ? parseFloat(body) : parseFloat(body.replace(",", ""));
      alt = { value: neg ? -other : other, decimals: amb[1] === "." ? 3 : 0 };
    }
    out.push({
      ...(alt ? { alt } : {}),
      value: neg ? -n : n,
      decimals: frac.length,
      isPercent:
        /%\s*$/.test(masked.slice(0, start)) ||
        /^\s*%/.test(masked.slice(start + raw.length)),
    });
  }
  return out;
}

export function numbersInProse(text: string): number[] {
  return figuresInProse(text).map((f) => f.value);
}

/**
 * Figures in a Turkish-formatted answer that appear nowhere in the data.
 *
 * `allowed` comes from the JSON rows, where numbers are plain — so the two
 * sides are parsed differently on purpose.
 *
 * TWO classes are checked, for different reasons:
 *
 *  - **Amounts ≥ 1000.** Copied verbatim from a row, so they must match closely.
 *    Ranks, list numbers and small counts are legitimately absent from the rows,
 *    and flagging them is what turns a guard into noise — hence the floor.
 *
 *  - **Anything written as a percentage**, at any magnitude. The floor exempted
 *    every ratio, and a ratio is the most-asked question shape: `%16,2`, "NPL
 *    ratio is 2.3%" and "ROE was 38,5%" all went out unchecked. A percentage is
 *    never a list index or a bank count, so it can be checked without the noise
 *    the floor exists to prevent.
 *
 * A percentage is matched at ×1 AND ×100, because the corpus stores ratios both
 * ways and the answer is right against either: `npl_coverage` is a FRACTION
 * (0.0083 is 0.83%) while `cet1`/`car`/`lcr` are already POINTS (17.06 is
 * 17.06%). Tolerance is half a unit in the last printed place, so a figure the
 * model rounded to the ~2 decimals its prompt allows still matches the value it
 * was rounded from — without that, every correctly-rounded ratio would trip the
 * guard, which is the exact failure that made the Turkish-notation bug so costly.
 */
export function unsupportedFigures(answer: string, allowed: number[]): number[] {
  const near = (n: number, a: number, tol: number): boolean =>
    Math.abs(a - n) <= tol ||
    // Sign-blind both ways: the data may store an outflow negative and the
    // prose write it positive (already accepted), or — as in the movement
    // tables the analyst prints, collections as "-12.345" — the other way
    // round. Sign and direction are the direction gate's job, not this one's.
    Math.abs(Math.abs(a) - Math.abs(n)) <= tol ||
    Math.abs(a - n) / Math.max(Math.abs(a), 1) < 0.0001;

  const pctOk = (value: number, decimals: number): boolean => {
    const tol = Math.max(0.5 * 10 ** -decimals, 1e-9);
    return allowed.some((a) => near(value, a, tol) || near(value, a * 100, tol));
  };
  return figuresInProse(answer)
    .filter((f) => {
      // `9.561` is 9561 in Turkish and 9.561 in English; the analyst memos
      // are English and print three-decimal ratios. Either reading being in
      // the data clears it (the 2026-12-20 dry run dropped every memo's peer
      // table over VAKBN's CET1 "9.561"); neither reading still flags.
      if (f.alt) {
        const { value: v, decimals: d } = f.alt;
        if (f.isPercent ? pctOk(v, d) : allowed.some((a) => near(v, a, Math.max(0.5 * 10 ** -d, 1e-9)))) {
          return false;
        }
      }
      if (f.isPercent) {
        const tol = Math.max(0.5 * 10 ** -f.decimals, 1e-9);
        return !allowed.some(
          (a) => near(f.value, a, tol) || near(f.value, a * 100, tol),
        );
      }
      return (
        Math.abs(f.value) >= 1000 && !allowed.some((a) => near(f.value, a, 0.01))
      );
    })
    .map((f) => f.value);
}

/**
 * Numbers in `answer` that don't (approximately) appear in `allowed` and aren't
 * bound to a label (e.g. "Stage-3", "CET1", "1-year"). Used only to flag a
 * synthesized sentence as possibly-approximate — the raw data table shown
 * alongside is the ground truth.
 */
export function inventedNumbers(answer: string, allowed: number[]): string[] {
  const DASHES = "-‐‑‒–—";
  const clean = answer.replace(/,/g, "");
  const out: string[] = [];
  for (const m of clean.matchAll(/-?\d+(?:\.\d+)?/g)) {
    const start = m.index ?? 0;
    // label-bound on the left? (e.g. "Stage-3")
    let j = start - 1;
    while (j >= 0 && DASHES.includes(clean[j])) j -= 1;
    if (j >= 0 && /[a-z]/i.test(clean[j])) continue;
    // label-bound on the right? (e.g. "1-year")
    const end = start + m[0].length;
    if (end < clean.length && DASHES.includes(clean[end]) && /[a-z]/i.test(clean[end + 1] ?? "")) {
      continue;
    }
    const n = parseFloat(m[0]);
    const known = allowed.some(
      (a) => Math.abs(a - n) < 0.01 || Math.abs(Math.abs(a) - n) < 0.01,
    );
    if (!known) out.push(m[0]);
  }
  return out;
}
