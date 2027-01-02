/**
 * Analyst V2 — tools over the analyst's base (docs/ANALYST_BASE.md).
 *
 * `scripts/analyst/build_base.py` turns the statement and footnote dataset into
 * ratios, positions and bridges; this module only reads them. Arithmetic and
 * direction words come from there, never from the model. The raw tables of the
 * report are one call further down. Doubtful figures are withheld at both
 * levels, and a figure that only one reading supports says so.
 */
import type { Queryable } from "../data";
import { contextForPeriod, type ContextRegistry } from "./sector";
import type { ToolContext, ToolSpec } from "./tools";

const KINDS = ["consolidated", "unconsolidated"] as const;
const BANK = { name: "bank", type: "string", pattern: /^[A-Z]{2,8}$/, description: "ticker (defaults to the run's bank)" } as const;
const PERIOD = { name: "period", type: "string", pattern: /^\d{4}Q[1-4]$/, description: "YYYYQN (defaults to the run's period)" } as const;
const KIND = { name: "kind", type: "string", enum: KINDS, description: "consolidation basis (defaults to the run's kind)" } as const;
const KEY = /^[a-z0-9_]+$/;

export const THEMES = ["profitability", "yields", "asset_quality", "loan_book", "sectors", "funding", "liquidity_and_market_risk", "capital"] as const;
export const BRIDGE_KEYS = ["net_profit", "net_interest_income", "roe", "cet1_ratio", "npl_ratio", "npl_stock", "assets", "funding"] as const;
const SPANS = ["qoq", "yoy"] as const;

/** Tools the base replaces: same question, fewer banks, metrics or tables. */
export const SUPERSEDED = new Set(["compare_sector_move", "compare_with_peers", "list_note_tables", "get_note_table"]);

const UNPROVEN = "verdict 'read' = one reading of the page, nothing else confirms it: mark such a figure as unconfirmed when you use it";
const AMOUNTS = "amounts are thousand TL; null = not printed or withheld, never zero";

type Row = Record<string, unknown>;
const num = (v: unknown): number | null => (typeof v === "number" && Number.isFinite(v) ? v : null);
const r2 = (v: unknown): number | null => (num(v) == null ? null : Number((v as number).toFixed(2)));
const fold = (s: string) => s.replace(/İ/g, "I").replace(/ı/g, "i").normalize("NFD").replace(/[̀-ͯ]/g, "").toUpperCase();

export async function hasBase(db: Queryable): Promise<boolean> {
  try {
    return (await db.all<{ n: number }>("SELECT COUNT(1) AS n FROM base_measures", []))[0].n > 0;
  } catch {
    return false;
  }
}

const back = (period: string, n: number): string => {
  const o = Number(period.slice(0, 4)) * 4 + Number(period[5]) - 1 - n;
  return `${Math.floor(o / 4)}Q${(o % 4) + 1}`;
};

const pagesIn = (sources: unknown[]): number[] =>
  [...new Set(sources.flatMap((s) => [...String(s ?? "").matchAll(/p\.(\d+(?:,\d+)*)/g)].flatMap((m) => m[1].split(",").map(Number))))].sort((a, b) => a - b);

/* ---------------------------------------------------- what the quarter is about */

/** One topic of the quarter, as src/analyst/base/agenda.py ranked it by its effect on return on equity or CET1. */
export interface Topic {
  topic: string;
  name: string;
  place: number;
  must: boolean;
  score: number;
  span: "qoq" | "yoy";
  measures: string[];
  bridges: string[];
  reading: string;
}

export async function agendaOf(db: Queryable, bank: string, period: string, kind: string): Promise<Topic[]> {
  const rows = await db.all<Row>(
    "SELECT * FROM base_agenda WHERE bank_ticker = ? AND period = ? AND kind = ? ORDER BY place", [bank, period, kind]).catch(() => [] as Row[]);
  const list = (v: unknown) => String(v ?? "").split(",").filter(Boolean);
  return rows.map((r) => ({
    topic: String(r.topic), name: String(r.name), place: Number(r.place), must: r.must === 1, score: Number(r.score),
    span: r.span === "qoq" ? "qoq" : "yoy", measures: list(r.measures), bridges: list(r.bridges), reading: String(r.reading),
  }));
}

async function agendaTool(ctx: ToolContext, a: Row) {
  const rows = await ctx.db.all<Row>(
    "SELECT * FROM base_agenda WHERE bank_ticker = ? AND period = ? AND kind = ? ORDER BY place", [a.bank, a.period, a.kind]).catch(() => [] as Row[]);
  return {
    data: {
      how_to_read: "parts of the return on equity and the CET1 ratio, largest effect first. score 1 = as large as the swing that three in four bank-quarters stay under. own_part = beyond the median bank",
      topics: rows.map((r) => ({
        topic: r.topic, place: r.place, must_answer: r.must === 1, score: r2(r.score), effect: r2(r.effect), unit: r.unit, over: r.span,
        median: r2(r.median), own_part: r2(r.own_part), shared_by_most_banks: r.shared === 1, verdict: r.verdict, measures: r.measures, bridges: r.bridges,
      })),
    },
    warnings: rows.length ? [UNPROVEN, "an order of size, not of causes"] : ["the base ranks no topics for this report"],
    tables: ["base_agenda"], rows: rows.length,
  };
}

/** How a text names each topic. */
const TOPIC_WORDS: Record<string, RegExp> = {
  margin: /margin|net interest income|net profit share|\bNII\b|\bNIM\b|spread/i,
  fees: /\bfees?\b|commission/i,
  trading: /trading|derivative|foreign exchange|\bFX\b|dividend|swap/i,
  other_income: /other operating income|other income|provisions? (released?|reversals?)|reversal|release/i,
  credit_cost: /loss charge|cost of risk|expected (credit )?loss|credit loss|\bECL\b|impairment/i,
  other_provisions: /provision/i,
  operating_cost: /cost|expense|personnel/i,
  below_the_line: /monetary|associate|merger|equity-accounted/i,
  tax: /\btax/i,
  discontinued: /discontinu/i,
  capital: /capital|CET ?1|risk-weighted/i,
  bad_loans: /non-performing|\bNPLs?\b|bad loan|stage[- ]?3|coverage/i,
  equity_outside_profit: /equity/i,
};

/** Why a finding does not speak about the topic it names, or null. */
export function topicProblem(topic: Topic, text: string, evidence: { tool: string; args: Record<string, unknown> }[]): string | null {
  if (!(TOPIC_WORDS[topic.topic] ?? /./).test(text)) return `the text does not speak about ${topic.name}`;
  const read = evidence.some((e) => topic.measures.includes(String(e.args.measure)) || topic.bridges.includes(String(e.args.bridge)));
  return read ? null : `no claim cites ${topic.name}: cite compare_measure or get_measure_history for ${topic.measures.slice(0, 3).join(", ")}, or explain_change for ${topic.bridges[0]}`;
}

/* ------------------------------------------------------------- the tools */

async function scan(ctx: ToolContext, a: Row) {
  const theme = a.theme as string | undefined;
  const rows = await ctx.db.all<Row>(
    `SELECT s.*, m.theme, m.name, m.unit FROM base_standings s JOIN base_measures m USING (measure)
     WHERE s.bank_ticker = ? AND s.period = ? AND s.kind = ?${theme ? " AND m.theme = ?" : ""}`,
    theme ? [a.bank, a.period, a.kind, theme] : [a.bank, a.period, a.kind],
  );
  const score = (r: Row) => Math.max(num(r.qoq_unusual) ?? 0, num(r.yoy_unusual) ?? 0, Math.min(Math.abs(num(r.distance) ?? 0), 4) * 0.8);
  const held = rows.filter((r) => num(r.value) != null).sort((x, y) => score(y) - score(x));
  const shown = theme ? held : held.slice(0, 32);
  const data = {
    how_to_read: "sorted by how unusual: against the other banks' change, the bank's own past and its peers' level. class: sector_wide = most banks moved the same way, mixed = they did not",
    measures: shown.map((r) => ({
      measure: r.measure, theme: r.theme, value: r2(r.value), unit: r.unit, rank: r.rank == null ? null : `${r.rank}/${r.banks}`,
      median: r2(r.median), peer_median: r2(r.peer_median),
      qoq: r2(r.qoq_change), qoq_fleet: r2(r.qoq_median), qoq_class: r.qoq_class,
      yoy: r2(r.yoy_change), yoy_fleet: r2(r.yoy_median), yoy_class: r.yoy_class,
      unusual: r2(score(r)), verdict: r.verdict,
    })),
    without_a_value: theme ? rows.filter((r) => num(r.value) == null).map((r) => `${r.measure}: ${r.missing}`) : undefined,
  };
  const warnings = [UNPROVEN];
  if (!held.length) warnings.push("the base holds nothing for this report");
  if (!theme && held.length > shown.length) warnings.push(`the ${shown.length} most unusual of ${held.length} measures; name a theme for all of its measures`);
  for (const r of shown) if (r.note) warnings.push(`${r.measure}: ${r.note}`);
  return { data, warnings, tables: ["base_standings"], rows: shown.length };
}

/** `what:item:quarters back` → the figures a measure was made of, with their pages. */
async function inputsOf(ctx: ToolContext, bank: string, period: string, kind: string, spec: string) {
  const parts = spec.split(",").filter(Boolean).map((p) => p.split(":"));
  const out = [];
  for (const [what, item, n] of parts.slice(0, 24)) {
    const at = back(period, Number(n));
    const f = (await ctx.db.all<Row>(
      `SELECT f.*, i.name FROM base_figures f JOIN base_items i USING (item) WHERE f.bank_ticker = ? AND f.kind = ? AND f.item = ? AND f.period = ?`,
      [bank, kind, item, at]))[0];
    if (!f) continue;
    const q = what === "quarter", y = what === "year";
    out.push({
      item: f.name, period: at, covers: q ? "the quarter" : y ? "four quarters" : "quarter end",
      value: q ? f.quarter_amount : y ? f.year_amount : f.amount, verdict: q ? f.quarter_verdict : y ? f.year_verdict : f.verdict,
      source: (q ? f.quarter_source : f.source) ?? null, note: (q ? f.quarter_note : f.note) || null,
    });
  }
  return out;
}

async function compare(ctx: ToolContext, a: Row) {
  const key = a.measure as string;
  const m = (await ctx.db.all<Row>("SELECT * FROM base_measures WHERE measure = ?", [key]))[0];
  if (!m) return unknownMeasure(ctx, key);
  const fleet = await ctx.db.all<Row>(
    "SELECT * FROM base_standings WHERE measure = ? AND period = ? AND kind = ? AND value IS NOT NULL ORDER BY value DESC", [key, a.period, a.kind]);
  const mine = (await ctx.db.all<Row>(
    "SELECT * FROM base_standings WHERE measure = ? AND period = ? AND kind = ? AND bank_ticker = ?", [key, a.period, a.kind, a.bank]))[0];
  const groups = await ctx.db.all<Row>(
    "SELECT bank_group, value, banks FROM base_groups WHERE measure = ? AND period = ? AND kind = ?", [key, a.period, a.kind]);
  const inputs = mine?.inputs ? await inputsOf(ctx, a.bank as string, a.period as string, a.kind as string, String(mine.inputs)) : [];
  const warnings = [UNPROVEN, AMOUNTS];
  if (mine && num(mine.value) == null) warnings.push(`${a.bank} has no value: ${mine.missing}`);
  if (!mine) warnings.push(`${a.bank} has no report in the base for ${a.period} ${a.kind}`);
  const tags = String(m.affects ?? "").split(",").filter(Boolean);
  return {
    data: {
      measure: key, name: m.name, unit: m.unit, formula: m.formula, what_it_says: m.explanation,
      reading: mine?.reading ?? null,
      context: tags.length ? contextOf(ctx.contextRegistry, a.period as string, tags) : [],
      medians: mine ? { all_banks: r2(mine.median), peers: r2(mine.peer_median), change_over_a_quarter: r2(mine.qoq_median), change_over_a_year: r2(mine.yoy_median) } : null,
      banks_added_up_not_a_median: groups.map((g) => ({ group: g.bank_group, value: r2(g.value), banks: g.banks })),
      inputs,
      fleet: fleet.map((r) => ({ bank: r.bank_ticker, value: r2(r.value), qoq: r2(r.qoq_change), yoy: r2(r.yoy_change), peers: r.peers, verdict: r.verdict })),
    },
    warnings, tables: ["base_standings", "base_groups", "base_figures"], rows: fleet.length, sourcePages: pagesIn(inputs.map((i) => i.source)),
  };
}

function contextOf(reg: ContextRegistry | null | undefined, period: string, tags: string[]) {
  if (!reg) return "the context registry is not loaded: rule changes are unknown, not absent";
  return contextForPeriod(reg, period, tags).changes.slice(0, 6).map((c) => ({
    id: c.id, title: c.title, when: c.why_in_window.join(", "), summary: c.summary.slice(0, 320), analyst_note: c.analyst_note, verification: c.verification,
  }));
}

const MEDIAN_RE = /(-?\d+(?:[.,]\d+)?)\s*(?:%|percentage points?|points?|pp|times)?\s+(?:(?!above|below|over|under|than|from|versus)[\w-]+\s+){0,3}median|median(?:\s+(?:of|at|is|was))?[\s:(]+(-?\d+(?:[.,]\d+)?)/gi;

/**
 * Numbers a text calls a median although the cited comparison gives them as the
 * ratio of all banks added up: 3.58 for non-performing loans was written up as
 * "the all-bank median", which was 2.79.
 */
export function falseMedians(text: string, evidence: { tool: string; data: unknown }[], near: (a: number, b: number) => boolean): number[] {
  const medians: number[] = [], added: number[] = [];
  for (const e of evidence) {
    if (e.tool === "compare_measure") {
      const d = e.data as { medians?: Record<string, number | null> | null; banks_added_up_not_a_median?: { value: number | null }[] } | null;
      for (const v of Object.values(d?.medians ?? {})) if (v != null) medians.push(v);
      for (const g of d?.banks_added_up_not_a_median ?? []) if (g.value != null) added.push(g.value);
    }
    if (e.tool === "get_measure_history") {
      const rows = Object.values((e.data ?? {}) as Record<string, unknown>).find(Array.isArray) as Row[] | undefined;
      for (const r of rows ?? []) {
        for (const k of ["median", "peer_median"]) if (num(r[k]) != null) medians.push(num(r[k])!);
        if (num(r.all_banks) != null) added.push(num(r.all_banks)!);
      }
    }
  }
  const named = [...text.matchAll(MEDIAN_RE)].map((m) => parseFloat((m[1] ?? m[2]).replace(",", ".")));
  return named.filter((n) => added.some((v) => near(n, v)) && !medians.some((v) => near(n, v)));
}

async function unknownMeasure(ctx: ToolContext, key: string) {
  const all = await ctx.db.all<{ measure: string }>("SELECT measure FROM base_measures", []);
  const word = key.split("_")[0];
  const near = all.map((m) => m.measure).filter((m) => m.includes(word));
  return { data: null, warnings: [`there is no measure '${key}'. ${near.length ? `Close names: ${near.slice(0, 12).join(", ")}` : "scan_measures lists them by theme"}`], tables: [], rows: 0 };
}

async function history(ctx: ToolContext, a: Row) {
  const key = a.measure as string;
  const m = (await ctx.db.all<Row>("SELECT * FROM base_measures WHERE measure = ?", [key]))[0];
  if (!m) return unknownMeasure(ctx, key);
  const rows = await ctx.db.all<Row>(
    `SELECT s.*, g.value AS all_banks FROM base_standings s
     LEFT JOIN base_groups g ON g.measure = s.measure AND g.period = s.period AND g.kind = s.kind AND g.bank_group = 'all banks'
     WHERE s.measure = ? AND s.bank_ticker = ? AND s.kind = ? AND s.period <= ? ORDER BY s.period`,
    [key, a.bank, a.kind, a.period]);
  const warnings = [UNPROVEN];
  for (const r of rows) if (r.note) warnings.push(`${r.period}: ${r.note}`);
  if (m.flow) warnings.push("the result of a single quarter: compare with the same quarter a year earlier before calling a move a trend");
  return {
    data: {
      measure: key, name: m.name, unit: m.unit, what_it_says: m.explanation,
      quarters: rows.map((r) => ({
        period: r.period, value: r2(r.value), median: r2(r.median), peer_median: r2(r.peer_median), all_banks: r2(r.all_banks),
        rank: r.rank == null ? null : `${r.rank}/${r.banks}`, verdict: r.verdict, missing: r.missing,
      })),
    },
    warnings, tables: ["base_standings", "base_groups"], rows: rows.length,
  };
}

async function explain(ctx: ToolContext, a: Row) {
  const b = (await ctx.db.all<Row>(
    "SELECT * FROM base_bridges WHERE bank_ticker = ? AND period = ? AND kind = ? AND bridge = ? AND span = ?",
    [a.bank, a.period, a.kind, a.bridge, a.span]))[0];
  if (!b) return { data: null, warnings: ["the base has no report for this bank and quarter"], tables: [], rows: 0 };
  if (b.missing) return { data: { bridge: a.bridge, steps: null }, warnings: [`no bridge: ${b.missing}. Do not split the change yourself`], tables: ["base_bridges"], rows: 0 };
  const steps = [...(JSON.parse(String(b.steps)) as [string, number][]), [String(b.rest_name), b.rest as number] as [string, number]];
  return {
    data: {
      bridge: b.bridge, name: b.name, unit: b.unit, from_period: back(a.period as string, a.span === "qoq" ? 1 : 4), to_period: a.period,
      from: r2(b.start_value), to: r2(b.end_value), change: r2((b.end_value as number) - (b.start_value as number)),
      reading: b.reading, steps: steps.map(([step, amount]) => ({ step, amount: r2(amount) })), verdict: b.verdict,
    },
    warnings: ["the steps add up to the change; they are arithmetic, not causes", "a step is positive when it raises the result", ...(b.verdict === "proven" ? [] : [UNPROVEN])],
    tables: ["base_bridges"], rows: steps.length,
  };
}

async function listTables(ctx: ToolContext, a: Row) {
  const rows = await ctx.db.all<Row>(
    `SELECT t.table_id, t.table_name, COUNT(1) AS figures, SUM(f.verdict = 'read') AS unconfirmed, SUM(f.verdict = 'doubtful') AS withheld, MIN(f.source_page) AS page
     FROM reports.report_figures f JOIN reports.report_tables t USING (table_id)
     WHERE f.bank_ticker = ? AND f.period = ? AND f.kind = ? GROUP BY t.table_id ORDER BY t.position`,
    [a.bank, a.period, a.kind]).catch(() => null);
  if (!rows) return { data: null, warnings: ["the report tables are not loaded in this run"], tables: [], rows: 0 };
  let hits = rows;
  const matched = new Map<string, string[]>();
  if (a.query) {
    const q = fold(String(a.query));
    const labels = await ctx.db.all<Row>("SELECT table_id, label FROM reports.report_rows", []);
    for (const l of labels) if (fold(String(l.label)).includes(q)) matched.set(String(l.table_id), [...(matched.get(String(l.table_id)) ?? []), String(l.label).slice(0, 60)]);
    hits = rows.filter((r) => fold(String(r.table_name)).includes(q) || matched.has(String(r.table_id)));
  }
  return {
    data: hits.map((r) => ({
      table: r.table_id, name: String(r.table_name).slice(0, 80), page: r.page, figures: r.figures, unconfirmed: r.unconfirmed, withheld: r.withheld,
      ...(a.query ? { rows: (matched.get(String(r.table_id)) ?? []).slice(0, 4).join(" ; ") } : {}),
    })),
    warnings: hits.length ? ["names and rows are Turkish, as the reports print them"] : [rows.length ? "no table or row carries that text; try a shorter Turkish word" : "this report is not in the dataset"],
    tables: ["report_tables", "report_figures"], rows: hits.length,
  };
}

const TABLE_ROWS = 90;

async function table(ctx: ToolContext, a: Row) {
  const where = "bank_ticker = ? AND period = ? AND kind = ? AND table_id = ?";
  const cells = await ctx.db.all<Row>(
    `SELECT row_no, column_no, coalesce(amount_tl_thousand, printed_value) AS v, verdict, source_page FROM reports.report_figures WHERE ${where}`,
    [a.bank, a.period, a.kind, a.table]).catch(() => null);
  if (!cells) return { data: null, warnings: ["the report tables are not loaded in this run"], tables: [], rows: 0 };
  if (!cells.length) return { data: null, warnings: ["this report has no such table; list_report_tables gives the ids"], tables: [], rows: 0 };
  const name = (await ctx.db.all<Row>("SELECT table_name FROM reports.report_tables WHERE table_id = ?", [a.table]))[0]?.table_name;
  const columns = await ctx.db.all<Row>("SELECT column_no, label, period_type, currency FROM reports.report_columns WHERE table_id = ? ORDER BY position", [a.table]);
  const labels = await ctx.db.all<Row>("SELECT row_no, label, period_type FROM reports.report_rows WHERE table_id = ? ORDER BY position", [a.table]);
  const at = new Map(cells.map((c) => [`${c.row_no}|${c.column_no}`, c]));
  const used = columns.filter((c) => cells.some((x) => x.column_no === c.column_no));
  const like = a.row_like ? fold(String(a.row_like)) : null;
  let withheld = 0;
  const pages = new Set<number>();
  const rows = labels.filter((l) => !like || fold(String(l.label)).includes(like)).flatMap((l) => {
    const out: Row = { row: l.row_no, item_name: String(l.label).slice(0, 110), ...(l.period_type ? { of: l.period_type } : {}) };
    const unconfirmed: unknown[] = [];
    let any = false;
    for (const c of used) {
      const f = at.get(`${l.row_no}|${c.column_no}`);
      if (f?.verdict === "doubtful") withheld++;
      const v = !f || f.verdict === "doubtful" ? null : (f.v as number);
      out[`c${c.column_no}`] = v;
      if (v != null) { any = true; pages.add(f!.source_page as number); if (f!.verdict !== "proven") unconfirmed.push(`c${c.column_no}`); }
    }
    out.unconfirmed = unconfirmed.join(",") || null;
    return any ? [out] : [];
  });
  const warnings = [AMOUNTS, "unconfirmed = columns where only one reading supports the figure"];
  if (withheld) warnings.push(`${withheld} doubtful figures are withheld: their value is unknown, do not work it out`);
  if (rows.length > TABLE_ROWS) warnings.push(`the first ${TABLE_ROWS} of ${rows.length} rows; narrow with row_like`);
  return {
    data: { table: a.table, name, columns: used.map((c) => ({ column: `c${c.column_no}`, label: c.label, of: c.period_type, currency: c.currency })), rows: rows.slice(0, TABLE_ROWS) },
    warnings, tables: ["report_figures"], rows: rows.length, sourcePages: [...pages].sort((x, y) => x - y),
  };
}

async function rowHistory(ctx: ToolContext, a: Row) {
  const rows = await ctx.db.all<Row>(
    `SELECT period, coalesce(amount_tl_thousand, printed_value) AS v, verdict, source_page FROM reports.report_figures
     WHERE bank_ticker = ? AND kind = ? AND table_id = ? AND row_no = ? AND column_no = ? AND period <= ? ORDER BY period`,
    [a.bank, a.kind, a.table, a.row, a.column, a.period]).catch(() => null);
  if (!rows) return { data: null, warnings: ["the report tables are not loaded in this run"], tables: [], rows: 0 };
  const label = (await ctx.db.all<Row>("SELECT label FROM reports.report_rows WHERE table_id = ? AND row_no = ?", [a.table, a.row]))[0]?.label;
  const column = (await ctx.db.all<Row>("SELECT label, period_type FROM reports.report_columns WHERE table_id = ? AND column_no = ?", [a.table, a.column]))[0];
  return {
    data: {
      table: a.table, item_name: label, column: column?.label, of: column?.period_type,
      quarters: rows.map((r) => ({ period: r.period, value: r.verdict === "doubtful" ? null : r.v, verdict: r.verdict === "doubtful" ? "withheld" : r.verdict, page: r.source_page })),
    },
    warnings: [AMOUNTS, UNPROVEN, "income statement and movement figures run from 1 January, so they start again every first quarter"],
    tables: ["report_figures"], rows: rows.length,
  };
}

const MEASURE = { name: "measure", type: "string", required: true, pattern: KEY, description: "a measure key from scan_measures" } as const;
const TABLE = { name: "table", type: "string", required: true, pattern: /^[a-z0-9-]+$/, description: "a table id from list_report_tables" } as const;

export const BASE_TOOLS: ToolSpec[] = [
  {
    name: "get_topics", ownVerdicts: true,
    description: "What moved the bank's return on equity and CET1 ratio, largest effect first, with the median bank's move and the bank's own part. Already on file for the run's own report.",
    params: [BANK, PERIOD, KIND], run: agendaTool,
  },
  {
    name: "scan_measures", ownVerdicts: true,
    description: "Where the bank stands: its ratios with rank, fleet and peer medians, change over a quarter and a year beside the other banks' change, and a verdict. Without a theme the most unusual ones across all themes; with a theme every ratio of it and why a ratio has no value.",
    params: [BANK, PERIOD, KIND, { name: "theme", type: "string", enum: THEMES, description: "optional theme" }], run: scan,
  },
  {
    name: "compare_measure", ownVerdicts: true,
    description: "One ratio at every bank: a reading (level, rank, sector-wide or not, the bank's own part), the rule changes of the quarter that bear on it, the sector and peer groups added up, and the figures it was made of with their pages. Call it before you interpret a move.",
    params: [BANK, PERIOD, KIND, MEASURE], run: compare,
  },
  {
    name: "get_measure_history", ownVerdicts: true,
    description: "One ratio of the bank quarter by quarter up to the period, beside the fleet median, the peer median and all banks added up.",
    params: [BANK, PERIOD, KIND, MEASURE], run: history,
  },
  {
    name: "explain_change", ownVerdicts: true,
    description: "The change of a figure over a quarter or a year split into parts that add up to it: profit by line, net interest income by volume and rate, return on equity, CET1 ratio (profit, risk-weighted assets, rest), NPL ratio and stock (inflow, collections, write-offs, sales, loan growth), assets, funding.",
    params: [BANK, PERIOD, KIND, { name: "bridge", type: "string", required: true, enum: BRIDGE_KEYS, description: "what to explain" }, { name: "span", type: "string", enum: SPANS, default: "yoy", description: "qoq or yoy" }], run: explain,
  },
  {
    name: "list_report_tables", ownVerdicts: true,
    description: "The statement and footnote tables of the report (up to 173), with how many figures are unconfirmed or withheld. query searches table names and row labels, in Turkish (e.g. 'konut', 'risk grubu', 'swap').",
    params: [BANK, PERIOD, KIND, { name: "query", type: "string", description: "optional Turkish word" }], run: listTables,
  },
  {
    name: "get_report_table", ownVerdicts: true,
    description: "The figures of one table of the report as printed, with pages. For detail behind a ratio: maturities, sectors, related parties, securities, derivatives, fees, costs, provisions.",
    params: [BANK, PERIOD, KIND, TABLE, { name: "row_like", type: "string", description: "optional text the row label must contain" }], run: table,
  },
  {
    name: "get_report_row_history", ownVerdicts: true,
    description: "One cell of a report table through all reports of the bank up to the period.",
    params: [BANK, PERIOD, KIND, TABLE, { name: "row", type: "number", required: true, description: "row number" }, { name: "column", type: "number", required: true, description: "column number, without the c" }], run: rowHistory,
  },
];

/* ---------------------------------------------------- sector-first gate */

export interface BaseGateEntry {
  measure: string;
  horizons: string[];
  reading: string;
}

/** The measures this bank moved together with most banks: a finding about one of them must cite compare_measure. */
export async function baseGate(db: Queryable, bank: string, period: string, kind: string): Promise<BaseGateEntry[]> {
  const rows = await db.all<Row>(
    `SELECT measure, qoq_class, yoy_class, reading, qoq_unusual, yoy_unusual FROM base_standings
     WHERE bank_ticker = ? AND period = ? AND kind = ? AND (qoq_class = 'sector_wide' OR yoy_class = 'sector_wide')`,
    [bank, period, kind]);
  return rows.map((r) => ({
    measure: String(r.measure), reading: String(r.reading),
    horizons: [r.qoq_class === "sector_wide" ? "qoq" : "", r.yoy_class === "sector_wide" ? "yoy" : ""].filter(Boolean),
  }));
}

/** How the thesis and the production tables name the headline measures. */
const WORDS: [string, RegExp][] = [
  ["cet1_ratio", /\bCET ?1\b(?!\s*capital)|common equity tier ?1 ratio/i],
  ["car", /\bCAR\b|capital adequacy/i],
  ["npl_ratio", /\bNPL ratio\b|non-performing loan ratio/i],
  ["stage2_ratio", /\bstage[- ]?2 (ratio|share|loans)\b|close monitoring/i],
  ["npl_coverage", /\bcoverage ratio\b|(NPL|stage[- ]?3) coverage/i],
  ["lcr", /\bLCR\b|liquidity coverage/i],
  ["nim", /\bNIM\b|net interest margin/i],
  ["cost_of_risk", /\bcost of risk\b/i],
  ["roe", /\bROE\b|return on equity/i],
];

export function measuresTouched(claims: { subject?: { metric?: string; row?: string } }[], text: string): Set<string> {
  const out = new Set<string>();
  for (const c of claims) for (const raw of [c.subject?.metric, c.subject?.row]) if (raw) out.add(raw.trim().toLowerCase().replace(/[\s-]+/g, "_"));
  for (const [measure, words] of WORDS) if (words.test(text)) out.add(measure);
  return out;
}

/* ------------------------------------------ whose number is this, really */

/** Tools that put several banks, quarters or measures side by side, and the field that tells them apart. */
const SIDE_BY_SIDE: Record<string, ["bank" | "period" | "measure", (s: { bank: string; period: string; metric?: string }) => string | undefined]> = {
  compare_measure: ["bank", (s) => s.bank],
  get_measure_history: ["period", (s) => s.period],
  get_report_row_history: ["period", (s) => s.period],
  scan_measures: ["measure", (s) => s.metric],
};

/**
 * A number can be in the evidence and still belong to another bank, quarter or
 * ratio. True when the value stands in someone else's row and not in the row of
 * the claim's own subject. A figure outside the rows (a median, a step) is not
 * judged here.
 */
export function standsInAnotherRow(
  tool: string, data: unknown, subject: { bank: string; period: string; metric?: string; row?: string }, value: number, near: (a: number, b: number) => boolean,
): boolean {
  const rule = SIDE_BY_SIDE[tool];
  if (!rule || !data || typeof data !== "object") return false;
  if (/median|peer|sector|fleet|group|all banks|average/i.test(`${subject.metric ?? ""} ${subject.row ?? ""}`)) return false;
  const [field, of] = rule;
  const own = of(subject);
  const rows = Object.values(data as Row).filter(Array.isArray).flat().filter((r): r is Row => !!r && typeof r === "object" && typeof (r as Row)[field] === "string");
  const mine = rows.filter((r) => r[field] === own);
  if (!mine.length) return false;
  const holds = (r: Row) => Object.values(r).some((v) => typeof v === "number" && near(value, v));
  return !mine.some(holds) && rows.some((r) => r[field] !== own && holds(r));
}
