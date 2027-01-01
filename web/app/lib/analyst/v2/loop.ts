/**
 * Analyst V2 — the bounded, hypothesis-driven research loop.
 *
 * The model decides what to examine next; the harness decides what is true.
 * A validated JSON action protocol (no provider function-calling assumed):
 * each turn the model returns exactly one action — call a tool, update the
 * hypothesis ledger, emit a structured finding, abstain, or conclude.
 * Protocol violations get ONE repair message and count as spent turns; three
 * consecutive violations abort into abstention. Everything is traced.
 *
 * Abstention is a first-class success outcome: "nothing material, and here is
 * what was checked" beats a manufactured story every time.
 */
import { chatComplete, type ChatUsage } from "../../llm";
import { agendaOf, baseGate, type Topic } from "./base";
import type { EvidenceRecord } from "./evidence";
import { FINDING_SCHEMA_PROMPT, findingProblems, tidyFinding, type Finding } from "./findings";
import { STATEMENTS } from "./registry";
import type { ScoutResult } from "./scout";
import { runTool, toolCatalog, ToolError, type ToolContext } from "./tools";
import { verifyFindings } from "./verifier";
import { allSectorMoves, buildSectorGate } from "./sector";

/**
 * A committed line of inquiry. The plan is the model's own answer to "what am I
 * going to check, and where would it show up" — made BEFORE it starts pulling
 * data, and then held against it.
 *
 * Distinct from a hypothesis on purpose. A hypothesis is a claim about the world
 * that evidence can support or reject; a lead is a piece of WORK the run has
 * committed to doing. Conflating them is how "I never looked" gets recorded as
 * "unresolved".
 */
export interface Lead {
  lead_id: string;
  /** What examining this would establish. */
  question: string;
  /** Where its counterparts would show — statement names from the registry. */
  statements: string[];
  status: "open" | "closed";
  /** Required to close: what settled it, or why it was dropped. */
  resolution?: string;
}

export interface Hypothesis {
  hypothesis_id: string;
  statement: string;
  status: "open" | "supported" | "rejected" | "unresolved";
  materiality: "high" | "medium" | "low";
  confidence: "high" | "medium" | "low";
  supporting_evidence_ids: string[];
  counterevidence_ids: string[];
  open_questions: string[];
}

/** What became of a topic the run had to answer for. */
export interface TopicOutcome {
  topic: string;
  place: number;
  outcome: "written" | "set_aside" | "failed_checks" | "unanswered";
  finding_id?: string;
  reason?: string;
}

export interface ResearchResult {
  findings: Finding[];
  agenda: TopicOutcome[];
  plan: Lead[];
  hypotheses: Hypothesis[];
  abstained: boolean;
  abstain_reason: string | null;
  metrics: {
    turns: number;
    tool_calls: number;
    protocol_errors: number;
    duration_ms: number;
    model: string | null;
    aborted: string | null;
    usage: ChatUsage & { calls: number; calls_without_cost: number; per_call: number[][] };
  };
  traceJsonl: string;
}

// Raised 22→32 after the ALBRK round-3 run: with the case file in place the
// model spent every turn productively (18 distinct queries, zero repeats)
// and hit the budget mid-synthesis — turns, not discipline, were binding.
const MAX_TURNS = 32;
/** Dollars per million tokens of the lead model, 2027-01-01. */
const LIST_USD = { input: 0.2, output: 1.2 };
const WALL_MS = 14 * 60_000;
const RESULT_CHARS = 9_000;
const MAX_CONSECUTIVE_PROTOCOL = 3;
const MAX_UNCHANGED_PLANS = 3;
const MAX_FINDINGS = 3;
/** Versions of one finding the verifier looks at before its story is given up, on record. */
const MAX_ATTEMPTS = 4;
/** How often an exit with unanswered topics is refused before the run ends with them on record. */
const MAX_EXIT_BLOCKS = 3;
/**
 * Tool calls one "tools" action may carry. The loop is budgeted in TURNS, so
 * strictly-one-call-per-turn made turn economy the ceiling on breadth: measured
 * rounds spent 8 straight turns on one line's filing-text trail and 9 more
 * re-delivering evicted evidence, out of 32. A counterpart sweep — the method
 * this prompt actually teaches — is by construction a set of INDEPENDENT reads,
 * so it should cost one turn, not four.
 *
 * Held at 4 deliberately. Turn budget × batch size is the new worst case for the
 * case file, and DIGEST_BUDGET was sized when that product was 32: a run that
 * batches hard can now evict where it previously never did. Eviction degrades
 * gracefully (stub + re-call re-delivers) but costs turns, which is the very
 * thing this buys. Raise it only against a measured eval run, not on the
 * reasoning that more must be better.
 */
const MAX_BATCH = 4;
/**
 * Total byte budget for the evidence-on-file digest. Every delivered record
 * stays visible in the prompt — a memoryless last-result-only loop was
 * measured (ALBRK head-to-head) driving models to re-fetch the same table
 * 16 turns straight, because data vanished the turn after delivery. Oldest
 * non-seed records are evicted to a stub when over budget; a re-call after
 * eviction re-delivers.
 *
 * Sized so a full 32-turn run NEVER evicts in practice: at 45KB, 8KB pages
 * overflowed the file mid-run and the model spent 9 turns re-delivering its
 * own evicted evidence (measured, round 6). Raised from 150KB on 2027-01-01:
 * an eviction also rewrites the cached part of the prompt, so it costs money too.
 */
const DIGEST_BUDGET = 200_000;

const SECTOR_AND_NOTES = `0c. SECTOR FIRST. Before you interpret ANY moved capital, asset-quality or
   liquidity ratio, ask whether it happened to everyone: compare_sector_move
   gives the fleet's change beside the bank's, and get_context_registry gives
   the rule changes, forbearances and shocks of the quarter. A move most banks
   shared is a sector or regulatory story first; only the residual against
   the fleet median belongs to this bank. Findings that skip this on a
   sector-wide move are rejected by the verifier.
0d. FOOTNOTES. list_note_tables / get_note_table give the detailed notes
   (deposit maturity, sector loans, securities, derivatives, liquidity,
   related parties, NPL and stage movements). Read only what the verdict
   allows: a quarantined or missing table means that detail is UNKNOWN —
   say so, never estimate it. A figure from an arithmetic_only table must
   be marked as checked only by the note's own sums.`;

/** The same two rules where the analyst's base is attached (docs/ANALYST_BASE.md). */
const WITH_BASE = `0b2. THE TOPICS OF THE QUARTER come first. They are ranked by their effect on
   return on equity and on the CET1 ratio, and the ones marked MUST are already
   in your plan under their topic key. Answer them in order: write a finding
   with that topic_id, or close the lead with the figures that show why a reader
   does not need it. "Other topics matter more" is not a reason; a move every
   bank shared is still a finding if it is large, told as a sector story.
   What you discover yourself comes after them, with topic_id null.
0c. START FROM THE BASE. scan_measures is already on file: about 130 ratios of
   this bank beside every other bank's, with the change over a quarter and a
   year and a verdict for each figure. Choose leads from it by theme
   (profitability, yields, asset_quality, loan_book, sectors, funding,
   liquidity_and_market_risk, capital); a theme scan costs one call.
   For each lead climb the same ladder: the ratio (compare_measure) → its path
   (get_measure_history) → its parts (explain_change) → the printed table
   behind it (list_report_tables, get_report_table).
   SECTOR FIRST: a move of class sector_wide is a sector or regulatory story;
   only the bank's own part against the median belongs to this bank. Findings
   that skip compare_measure on such a move are rejected by the verifier.
   Use the measure key as the claim's subject.metric.
0c2. THE QUARTER AROUND THE BANK is on file: rates, inflation and the lira
   (get_regulatory_or_macro_context), the policy regime and the rule changes
   and shocks of the quarter (get_context_registry). Before you interpret a
   topic, ask which of them bears on it and which way it should have pushed
   every bank; then whether this bank went with it or against it. Name the
   backdrop in the finding where it matters, with its figure (as a claim that
   cites the record) or its registry title. It is a reading, not a proof: write "in a quarter when the policy
   rate fell 3 points", not "because the policy rate fell", unless a bridge
   or a printed table shows the link.
0d. WHAT A FIGURE IS WORTH. proven = confirmed by arithmetic, another table or
   another report. read = seen once: you may use it, but say it is not
   confirmed. Withheld or missing = UNKNOWN: say so, never estimate it. The
   parts of explain_change are arithmetic, not causes: a cause needs the table
   or the text that shows it.
0e. WHAT A FINDING SAYS. "Above the median" is a description, not a finding.
   Say what changed and by how much, how much of it most banks shared, which
   part of the bridge or which printed line carries it, and what it is worth
   in TL or in points. One finding per lead that held, each with its own claims.
0f. SCALE. Amounts are THOUSAND TL: 1,000,000 is 1 billion TL and 1,000,000,000
   is 1 trillion TL. Count the digits before you write bn or tn.
   In the thesis and the rationale write "20.3 billion TL", never "20,252,000
   thousand TL"; the claims keep the exact figure.
0h. TURNS. The evidence for every MUST topic is on file from the start. Read it,
   fetch in one or two batches what is missing, and write the first finding by
   turn 6. Write one topic, then go to the next. The ledger needs no turn of its
   own: add "hypotheses":[...] to any other action.
0g. ONE STORY, ONE FINDING. Non-performing loans, their inflow and their coverage
   are one story. The next finding is about another lead.`;

const SYSTEM = `You are a bank research analyst investigating ONE bank, ONE quarter, ONE
consolidation basis, over audited-filing data that has already been extracted
into structured tables. You work in turns. Each turn you output EXACTLY ONE
JSON object (no markdown fences, no prose outside it) — one of:

{"action":"plan","leads":[{"lead_id":"L1","question":"what examining this would establish","statements":["equity_change","profit_loss"],"status":"open"}]}
{"action":"tool","tool":"<name>","args":{...}}
{"action":"tools","calls":[{"tool":"<name>","args":{...}},{"tool":"<name>","args":{...}}]}
{"action":"hypotheses","set":[{"hypothesis_id":"H1","statement":"...","status":"open|supported|rejected|unresolved","materiality":"high|medium|low","confidence":"high|medium|low","supporting_evidence_ids":[],"counterevidence_ids":[],"open_questions":["..."]}]}
{"action":"finding","finding":{...FINDING object...}}
{"action":"abstain","reason":"nothing material — and what was checked"}
{"action":"conclude","reason":"investigation complete"}

TOOLS (read-only; args validated; results carry evidence_id, warnings and the
partition's validation status):
__TOOL_CATALOG__

__FINDING_SCHEMA__

METHOD — this is an investigation, not a report:
0. Everything you have retrieved stays ON FILE in the EVIDENCE ON FILE
   section of each turn — you NEVER need to re-fetch anything. A repeated
   identical call returns only a pointer to the file. If an entry was
   evicted for space, re-calling the tool re-delivers it.
0b. PLAN FIRST. Your FIRST action is "plan": 2–5 leads drawn from __LEAD_SOURCE__, each naming the statements, themes or measures where its counterparts would show.
   Decide what is worth checking BEFORE you start pulling data — chosen up
   front, the leads compete with each other on materiality; chosen one query
   at a time, whatever you just read always looks like the most interesting
   thing. Re-issue "plan" whenever the evidence changes what is worth doing:
   drop a lead by setting status "closed" with a resolution saying what settled
   it or why you are dropping it. You cannot conclude with a lead still open —
   test it or close it, and "closed: looked, nothing there" is a fine answer.
   An open lead you never examined is not an unresolved hypothesis, it is
   unfinished work.
__SECTOR_AND_NOTES__
1. Start from __LEAD_SOURCE__, but they are LEADS, not conclusions.
   Work BREADTH-FIRST: a real economic event leaves matching fingerprints in
   MORE THAN ONE statement (P&L ↔ balance sheet ↔ equity ↔ notes), so before
   going deep on any single line, rank movements on the major statements and
   look for its counterparts. A large number whose counterpart trail you
   cannot find is more likely an extraction or presentation artifact than a
   story. If a hypothesis resists confirmation after several probes, mark it
   unresolved and test the NEXT lead — do not tunnel.
1b. BATCH INDEPENDENT READS. Use "tools" (up to __MAX_BATCH__ calls) whenever the
   next queries do not depend on each other's results — reading four statements
   to look for one event's counterparts is ONE turn, not four. They run
   concurrently and all land on file together. Use single "tool" only when what
   you ask next genuinely depends on what the last result said. Turns, not
   queries, are the scarce resource here: a counterpart sweep you batch is a
   counterpart sweep you can afford.
2. Keep the hypothesis ledger current ("hypotheses" action) — every idea you
   are working on, with status and open questions.
3. For your preferred explanation, actively SEEK COUNTEREVIDENCE before
   emitting a finding: check the other statements, the filing text, the
   validation status. An extraction defect and a real event look identical
   until reconciled.
4. Numbers: only ever cite numbers you have SEEN in a tool result, and cite
   the evidence_id that contains them (the id is shown WITH the result — note
   which id held which number as you go). In tables, ∅ means null =
   not-disclosed, never zero.
5. A validation-failing partition can still carry a story — but say so.
6. Emit at most __MAX_FINDINGS__ findings, most material first. Each finding is verified
   deterministically AT EMISSION: if a cited number is not in the cited
   evidence, you get the failing checks back. Repair exactly what they name;
   leave out a number you cannot place. After __MAX_ATTEMPTS__ versions the story is given up. If nothing clears the bar, abstain — a documented "ordinary
   quarter" is a correct result.
7. Budget: you have a limited number of turns (shown each turn). Repeating an
   identical tool call returns a short notice, never new data — results are
   cached and complete. Spend turns broadening the investigation instead.`;

interface TraceLine {
  turn: number;
  raw_reply_head: string;
  action: string | null;
  detail: string;
  evidence_id?: string;
  error?: string;
}

function extractJson(text: string): unknown | null {
  const start = text.indexOf("{");
  if (start < 0) return null;
  let depth = 0;
  let inStr = false;
  let esc = false;
  for (let i = start; i < text.length; i++) {
    const ch = text[i];
    if (esc) { esc = false; continue; }
    if (ch === "\\") { esc = true; continue; }
    if (ch === '"') inStr = !inStr;
    if (inStr) continue;
    if (ch === "{") depth++;
    if (ch === "}") {
      depth--;
      if (depth === 0) {
        try {
          return JSON.parse(text.slice(start, i + 1));
        } catch {
          return null;
        }
      }
    }
  }
  return null;
}

type Primitive = string | number | boolean | null;

function isPrimitive(v: unknown): v is Primitive {
  return v == null || ["string", "number", "boolean"].includes(typeof v);
}

function cell(v: unknown): string {
  if (v == null) return "∅";
  return String(v).replace(/\|/g, "¦").replace(/\s+/g, " ");
}

/**
 * Render an array of row-objects as a pipe-table instead of verbose JSON —
 * one nesting level of plain objects is flattened into dotted columns. The
 * stored EvidenceRecord keeps full JSON; this only compresses what the model
 * SEES, so a 14-column statement matrix fits the result window whole.
 * `∅` marks null (not-disclosed — never zero).
 */
export function tablify(rows: unknown[]): string | null {
  if (rows.length < 3) return null;
  const flat: Record<string, Primitive>[] = [];
  for (const r of rows) {
    if (typeof r !== "object" || r == null || Array.isArray(r)) return null;
    const out: Record<string, Primitive> = {};
    for (const [k, v] of Object.entries(r as Record<string, unknown>)) {
      if (isPrimitive(v)) out[k] = v;
      else if (typeof v === "object" && !Array.isArray(v) && Object.values(v as object).every(isPrimitive)) {
        for (const [k2, v2] of Object.entries(v as Record<string, Primitive>)) out[`${k}.${k2}`] = v2;
      } else return null;
    }
    flat.push(out);
  }
  const cols: string[] = [];
  for (const r of flat) for (const k of Object.keys(r)) if (!cols.includes(k)) cols.push(k);
  const lines = [`TABLE ${flat.length} rows · cols: ${cols.join("|")} · ∅=null(not disclosed)`];
  for (const r of flat) lines.push(cols.map((c) => cell(c in r ? r[c] : null)).join("|"));
  return lines.join("\n");
}

function renderData(data: unknown): string {
  if (Array.isArray(data)) {
    const t = tablify(data);
    if (t) return t;
  }
  if (data != null && typeof data === "object" && !Array.isArray(data)) {
    const parts: string[] = [];
    for (const [k, v] of Object.entries(data as Record<string, unknown>)) {
      const t = Array.isArray(v) ? tablify(v) : null;
      parts.push(t ? `${k}:\n${t}` : `${k}: ${JSON.stringify(v)}`);
    }
    return parts.join("\n");
  }
  return JSON.stringify(data);
}

function compactEvidence(rec: EvidenceRecord): string {
  const head = JSON.stringify({
    evidence_id: rec.evidence_id,
    tool: rec.tool,
    args: rec.args,
    warnings: rec.warnings,
    validation_warnings: rec.validation_warnings,
    rows_returned: rec.rows_returned,
  });
  const s = `${head}\nDATA:\n${renderData(rec.data)}`;
  return s.length > RESULT_CHARS ? s.slice(0, RESULT_CHARS) + `…(truncated of ${s.length} chars — narrow the query)` : s;
}

const RESEARCH_CHAIN = [
  "openrouter/gpt-5.6-luna-pro",
  "openrouter/deepseek-v4-flash",
  "cerebras/gpt-oss-120b",
  "groq/openai/gpt-oss-120b",
];

/**
 * The research chain, optionally with one of its own members moved to the
 * front (ANALYST_RESEARCH_LEAD, a workflow input) — for measuring a lead
 * change without editing code. An unknown name is ignored, never added.
 */
export function researchChain(lead: string | undefined): string[] {
  const l = (lead ?? "").trim();
  if (!l || !RESEARCH_CHAIN.includes(l)) return [...RESEARCH_CHAIN];
  return [l, ...RESEARCH_CHAIN.filter((p) => p !== l)];
}

/**
 * The scout's lines as the briefing carries them. With the base attached the
 * ratios come from there, so the scout only adds single statement lines: at
 * most three per statement, and not the year's opening equity, which "moves"
 * every quarter because it restates the last year end.
 */
export function scoutLines(scout: ScoutResult, hasBase?: boolean): ScoutResult["candidates"] {
  if (!hasBase) return scout.candidates.slice(0, 28);
  const taken = new Map<string, number>();
  return scout.candidates
    .filter((c) => {
      if (c.statement === "equity_change" && /beginning of|dönem başı/i.test(c.row ?? "")) return false;
      const key = c.statement ?? c.source;
      taken.set(key, (taken.get(key) ?? 0) + 1);
      return (taken.get(key) ?? 0) <= 3;
    })
    .slice(0, 12);
}

export async function runResearch(
  ctx: ToolContext,
  scout: ScoutResult,
  env: Record<string, string | undefined>,
): Promise<ResearchResult> {
  const t0 = Date.now();
  const deadlineAt = t0 + WALL_MS;
  // Sector-first: which of the bank's headline moves the fleet shared, built
  // once — shown to the model in the briefing and held against every finding
  // by the verifier. A failed read leaves the gate empty, never blocks a run.
  if (ctx.hasBase && ctx.baseGate === undefined) {
    ctx.baseGate = await baseGate(ctx.db, ctx.defaults.bank, ctx.defaults.period, ctx.defaults.kind);
    ctx.sectorGate = [];
  }
  if (ctx.hasBase && ctx.agenda === undefined) {
    ctx.agenda = await agendaOf(ctx.db, ctx.defaults.bank, ctx.defaults.period, ctx.defaults.kind);
  }
  const musts: Topic[] = (ctx.agenda ?? []).filter((t) => t.must);
  // Room for one discovery beside the topics that have to be answered.
  const maxFindings = Math.max(MAX_FINDINGS, musts.length + 1);
  if (ctx.sectorGate === undefined) {
    try {
      const moves = await allSectorMoves(ctx.db, ctx.defaults.bank, ctx.defaults.period, ctx.defaults.kind);
      ctx.sectorGate = buildSectorGate(moves, ctx.contextRegistry, ctx.defaults.period);
    } catch {
      ctx.sectorGate = [];
    }
  }
  const trace: TraceLine[] = [];
  const findings: Finding[] = [];
  // The model plans around the topics, it cannot plan them away: which story the
  // note leads with used to depend on the run (ALBRK 2026Q3 once left out the
  // fall of its margin from 4.51% to 1.62%).
  const topicLeads = (): Lead[] => musts.map((t) => ({
    lead_id: t.topic, question: t.reading, statements: [...t.bridges.slice(0, 1), ...t.measures.slice(0, 2)], status: "open",
  }));
  let plan: Lead[] = topicLeads();
  const usage = { calls: 0, calls_without_cost: 0, input_tokens: 0, cached_tokens: 0, cache_write_tokens: 0, output_tokens: 0, cost_usd: null as number | null, per_call: [] as number[][] };
  // Each turn is stateless (system + one user message) at temperature 0, so a
  // plan re-committed unchanged reproduces almost the same next prompt and the
  // model can settle into a fixed point: GARAN 2026Q3 re-sent one plan for 27
  // turns and burned the whole budget without a tool call. Count repeats, say
  // so with a concrete next step, and stop after MAX_UNCHANGED_PLANS.
  let lastPlanKey = "";
  let unchangedPlans = 0;
  // The exit gate fires ONCE for the model's own leads, and up to
  // MAX_EXIT_BLOCKS times while a topic of the quarter has no answer. Holding
  // it there forever would starve the model, and an agent that cannot leave is
  // worse than one that leaves early: what it left is on record.
  let exitBlocks = 0;
  // Same rule for work that held but was never written down: the first GARAN run
  // on the base closed four leads as supported and emitted one finding.
  let unwrittenAsked = 0;
  let hypotheses: Hypothesis[] = [];
  let abstained = false;
  let abstainReason: string | null = null;
  let aborted: string | null = null;
  let toolCalls = 0;
  let protocolErrors = 0;
  let consecutiveProtocol = 0;
  let model: string | null = null;

  // Seed evidence, delivered into the persistent case file.
  const seedAvail = await runTool(ctx, "list_available_data", {});
  const seedValidation = await runTool(ctx, "get_validation_status", {});
  toolCalls += 2;
  // With the base attached the run opens on the bank's standing and on the two
  // bridges every reader asks for first, instead of on loose statement lines.
  const seedBase = ctx.hasBase
    ? await Promise.all([
        runTool(ctx, "scan_measures", {}),
        runTool(ctx, "explain_change", { bridge: "net_profit", span: "yoy" }),
        runTool(ctx, "explain_change", { bridge: "cet1_ratio", span: "qoq" }),
        // No run on 2027-01-01 asked for the macro backdrop by itself.
        runTool(ctx, "get_regulatory_or_macro_context", {}),
        runTool(ctx, "get_context_registry", {}),
        // Every topic that must be answered opens with its comparison and its
        // parts on file, so each run starts from the same evidence.
        ...(ctx.agenda?.length ? [runTool(ctx, "get_topics", {})] : []),
        ...musts.flatMap((t) => [
          ...(t.measures.length ? [runTool(ctx, "compare_measure", { measure: t.measures[0] })] : []),
          ...(t.bridges.length ? [runTool(ctx, "explain_change", { bridge: t.bridges[0], span: t.span })] : []),
        ]),
      ])
    : [];
  toolCalls += seedBase.length;
  const examinedStatements = new Set<string>();
  for (const rec of seedBase) for (const k of ["measure", "bridge"]) if (typeof rec.args[k] === "string") examinedStatements.add(rec.args[k] as string);
  const findingRepairs = new Map<string, number>();
  const givenUp = new Map<string, string>();
  // Tunnel-vision detector: consecutive tool calls probing one area (a
  // statement, or the filing text) earn a breadth nudge — measured round 4
  // spending 8 straight turns on one line's filing-text trail.
  const recentFocus: string[] = [];
  const FOCUS_WINDOW = 6;

  // The case file: every delivered record stays visible each turn. The model
  // never has to re-fetch; only over-budget entries fall back to a stub.
  const digest = new Map<string, string>();
  const stubOf = new Map<string, string>();
  const evictedStubs = new Map<string, string>();
  const seedIds = new Set([seedAvail, seedValidation, ...seedBase].map((r) => r.evidence_id));
  const deliver = (rec: EvidenceRecord) => {
    digest.set(rec.evidence_id, compactEvidence(rec));
    stubOf.set(rec.evidence_id, `${rec.evidence_id} ${rec.tool}(${JSON.stringify(rec.args)})`);
    evictedStubs.delete(rec.evidence_id);
    let size = [...digest.values()].reduce((s, v) => s + v.length, 0);
    for (const [id, v] of digest) {
      if (size <= DIGEST_BUDGET) break;
      if (seedIds.has(id) || id === rec.evidence_id) continue;
      evictedStubs.set(id, stubOf.get(id) ?? id);
      digest.delete(id);
      size -= v.length;
    }
  };
  deliver(seedAvail);
  deliver(seedValidation);
  seedBase.forEach(deliver);

  /**
   * Run one or more tool calls and fold every result into the case file.
   * A batch runs CONCURRENTLY; a single call takes the identical path, so the
   * one-call behaviour (repeat pointer, focus nudge, trace shape) is unchanged.
   *
   * Per-call failure is isolated: one bad tool name does not discard the three
   * good reads beside it. Identical (tool, args) inside one batch are deduped
   * before dispatch — they resolve to the same evidence id, so concurrent twins
   * would both miss the log cache and run the same query twice for one row.
   * Two DIFFERENT spellings of the same query (omitted vs explicit default) still
   * race, because the id is only known after arg validation; the loser is then
   * reported as a repeat, which is correct but costs one wasted query.
   */
  const executeCalls = async (
    calls: { tool: string; args: Record<string, unknown> }[],
    turnNo: number,
    head: string,
  ): Promise<string> => {
    const seenKeys = new Set<string>();
    const unique = calls.filter((c) => {
      const k = `${c.tool}:${JSON.stringify(c.args ?? {})}`;
      if (seenKeys.has(k)) return false;
      seenKeys.add(k);
      return true;
    });
    const settled = await Promise.all(
      unique.map(async (c) => {
        try {
          return { c, rec: await runTool(ctx, c.tool, c.args ?? {}) };
        } catch (e) {
          return { c, err: e instanceof ToolError ? e.message : String(e).slice(0, 200) };
        }
      }),
    );
    const lines: string[] = [];
    let lastFocus = "";
    for (const s of settled) {
      const label = `${s.c.tool}(${JSON.stringify(s.c.args ?? {})})`;
      if ("err" in s) {
        protocolErrors++;
        lines.push(`TOOL ERROR (${s.c.tool}): ${s.err}`);
        trace.push({ turn: turnNo, raw_reply_head: head, action: "tool", detail: s.c.tool, error: s.err });
        continue;
      }
      const rec = s.rec;
      toolCalls++;
      for (const k of ["statement", "measure", "theme", "bridge", "table"]) if (typeof rec.args[k] === "string") examinedStatements.add(rec.args[k] as string);
      if (digest.has(rec.evidence_id)) {
        const unexamined = Object.keys(STATEMENTS).filter((st) => !examinedStatements.has(st));
        lines.push(
          `REPEAT CALL: ${rec.evidence_id} is already ON FILE above — read it there; re-requesting cannot show more. ` +
            `Examine something new` +
            (unexamined.length ? ` (statements not yet read: ${unexamined.slice(0, 10).join(", ")})` : "") + `.`,
        );
        trace.push({ turn: turnNo, raw_reply_head: head, action: "tool", detail: `repeat ${label}`, evidence_id: rec.evidence_id });
      } else {
        deliver(rec);
        lines.push(`${rec.evidence_id} delivered — now ON FILE above.`);
        trace.push({ turn: turnNo, raw_reply_head: head, action: "tool", detail: label, evidence_id: rec.evidence_id });
      }
      lastFocus = typeof rec.args.statement === "string"
        ? (rec.args.statement as string)
        : ["search_filing_text", "get_source_page"].includes(s.c.tool) ? "filing_text" : s.c.tool;
      recentFocus.push(lastFocus);
      if (recentFocus.length > FOCUS_WINDOW) recentFocus.shift();
    }
    let out = lines.join("\n");
    // Evaluated once per TURN, not once per call: a batch that sweeps four
    // statements is the opposite of tunnelling and must not trip the detector.
    if (recentFocus.length === FOCUS_WINDOW && new Set(recentFocus).size === 1 && turnNo < MAX_TURNS - 2) {
      out += ` NOTE: your last ${FOCUS_WINDOW} queries all probed ${lastFocus} — a real event leaves counterparts elsewhere; test a different lead, or emit what is already supported.`;
    }
    return out;
  };

  /**
   * The plan as the model sees it each turn. Per open lead it names which of
   * the statements that lead itself nominated have still not been read — the
   * cheapest honest coverage signal available, and it reuses state the loop
   * already keeps for the repeat detector.
   */
  const renderPlan = (): string => {
    if (!plan.length) return `PLAN: none committed — your first action must be "plan".`;
    const open = plan.filter((l) => l.status === "open");
    const lines = plan.map((l) => {
      if (l.status === "closed") return `  [${l.lead_id}] CLOSED — ${l.resolution ?? ""}`;
      const unread = l.statements.filter((s) => !examinedStatements.has(s));
      return `  [${l.lead_id}] OPEN — ${l.question}` +
        (unread.length ? ` · not yet read: ${unread.join(", ")}` : ` · every statement it named has been read`);
    });
    return `PLAN (${open.length} open of ${plan.length}; you cannot conclude or abstain while any is open):\n${lines.join("\n")}`;
  };

  const system = SYSTEM
    .replaceAll("__LEAD_SOURCE__", ctx.hasBase ? "the base scan (unusual ratios and moves) and the scout candidates" : "the scout candidates")
    .replace("__SECTOR_AND_NOTES__", ctx.hasBase ? WITH_BASE : SECTOR_AND_NOTES)
    .replace("__TOOL_CATALOG__", toolCatalog(ctx.hasBase))
    .replace("__FINDING_SCHEMA__", FINDING_SCHEMA_PROMPT)
    .replace("__MAX_FINDINGS__", String(maxFindings))
    .replace("__MAX_ATTEMPTS__", String(MAX_ATTEMPTS))
    .replaceAll("__MAX_BATCH__", String(MAX_BATCH));
  const briefing =
    `INVESTIGATION: ${ctx.defaults.bank} ${ctx.defaults.period} ${ctx.defaults.kind} · snapshot ${ctx.snapshot.id}\n\n` +
    (ctx.agenda?.length
      ? `TOPICS OF THE QUARTER — by effect on return on equity and CET1 (score 1 = a large swing for a bank):\n` +
        ctx.agenda.slice(0, 7).map((t) => `  [${t.topic}] ${t.must ? "MUST be answered" : "optional"} · score ${t.score.toFixed(1)} · ${t.reading}`).join("\n") +
        (musts.length ? "" : `\n  No topic reaches a score of 1: this may well be an ordinary quarter.`) + `\n\n`
      : "") +
    `SCOUT — ranked movements (leads, not conclusions; scores are surprise-weighted):\n` +
    scoutLines(scout, ctx.hasBase).map((c) => `  [${c.score}] ${c.source} ${c.statement ?? ""} ${c.row ?? c.metric ?? ""} — ${c.description} :: ${JSON.stringify(c.values)}`).join("\n") +
    (ctx.sectorGate?.length
      ? `\n\nSECTOR-WIDE MOVES — this bank moved WITH the fleet on these; any finding about them must cite compare_sector_move (and get_context_registry where a rule change is listed) and explain the sector effect before the bank-specific residual:\n` +
        ctx.sectorGate.map((g) => `  [${g.metric} ${g.horizon}] ${g.reading}` + (g.context_ids.length ? ` · registry entries in window: ${g.context_ids.join(", ")}` : "")).join("\n")
      : "");

  // Where the unchanging part of the previous prompt ended: what the provider cached.
  let cachedTo = 0;
  let lastResult = "(seed evidence is on file above — begin the investigation)";
  let turn = 0;

  // ANALYST_MAX_USD: stop before the call that could cross it. A call whose cost
  // the provider does not report counts at list price, never as free.
  const maxUsd = Number(env.ANALYST_MAX_USD) || Infinity;
  let spent = 0, dearest = 0;

  while (turn < MAX_TURNS) {
    if (spent + dearest > maxUsd) { aborted = "spending_cap"; break; }
    if (Date.now() > deadlineAt) { aborted = "wall_clock"; break; }
    turn++;
    const stable =
      `${briefing}\n\n` +
      `EVIDENCE ON FILE (your case file — everything retrieved so far; cite these evidence_ids):\n` +
      [...digest.values()].join("\n---\n");
    const user =
      stable +
      (evictedStubs.size ? `\n[evicted for space — re-call to re-deliver: ${[...evictedStubs.values()].join(" · ")}]` : "") +
      `\n\n${renderPlan()}\n\n` +
      `HYPOTHESIS LEDGER (yours to maintain):\n${JSON.stringify(hypotheses)}\n\n` +
      // The theses, not a count: each turn starts without memory, and a model told
      // only "1 finding" wrote the same story again three times.
      `FINDINGS ALREADY WRITTEN (${findings.length}; do not write these again):` +
      (findings.length ? `\n${findings.map((f) => `  [${f.finding_id}] ${f.thesis}`).join("\n")}` : " none") + `\n\n` +
      `LAST ACTION RESULT:\n${lastResult}\n\n` +
      `Turns remaining: ${MAX_TURNS - turn}. Output exactly one action JSON object.`;

    let reply: { text: string; model: string; usage?: ChatUsage };
    try {
      reply = await chatComplete(env, [
        { role: "system", content: system },
        { role: "user", content: user, cacheAt: [cachedTo, stable.length].filter((n) => n <= stable.length) },
      ], {
        session: `${ctx.defaults.bank}-${ctx.defaults.period}-${ctx.defaults.kind}-${t0}`,
        temperature: 0,
        maxTokens: 1700,
        timeoutMs: 120_000,
        deadline: deadlineAt,
        // Luna-pro leads THIS loop again (2026-12-20, measured). deepseek-flash
        // led every lane from 2026-08-17; on GARAN 2026Q3 consolidated it went
        // 0 findings in 4 trials, re-sending an unchanged plan and never closing
        // a lead, while one luna-pro run closed all 4 leads and emitted 2
        // findings that passed verification (run 50625346703). Multi-turn
        // investigation is where model capability binds; other lanes keep
        // deepseek-flash. lead_model (ANALYST_RESEARCH_LEAD) still overrides.
        providerOrder: researchChain(env.ANALYST_RESEARCH_LEAD),
      });
    } catch (e) {
      aborted = `llm_error: ${e instanceof Error ? e.message.slice(0, 200) : String(e)}`;
      break;
    }
    cachedTo = stable.length;
    model = reply.model;
    usage.calls++;
    if (reply.usage) {
      usage.input_tokens += reply.usage.input_tokens;
      usage.cached_tokens += reply.usage.cached_tokens;
      usage.cache_write_tokens += reply.usage.cache_write_tokens;
      usage.output_tokens += reply.usage.output_tokens;
      usage.per_call.push([reply.usage.input_tokens, reply.usage.cached_tokens, reply.usage.output_tokens]);
    }
    const u = reply.usage;
    const cost = u?.cost_usd ?? ((u?.input_tokens ?? 120_000) * LIST_USD.input + (u?.output_tokens ?? 5_000) * LIST_USD.output) / 1e6;
    spent += cost;
    dearest = Math.max(dearest, cost);
    if (reply.usage?.cost_usd != null) usage.cost_usd = (usage.cost_usd ?? 0) + reply.usage.cost_usd;
    else usage.calls_without_cost++;

    const parsed = extractJson(reply.text) as { action?: string } | null;
    const head = reply.text.slice(0, 220).replace(/\s+/g, " ");

    if (!parsed || typeof parsed.action !== "string") {
      protocolErrors++;
      consecutiveProtocol++;
      trace.push({ turn, raw_reply_head: head, action: null, detail: "no parseable action object" });
      lastResult = `PROTOCOL ERROR: your reply carried no single JSON action object. Reply with exactly one of the documented action shapes.`;
      if (consecutiveProtocol >= MAX_CONSECUTIVE_PROTOCOL) { aborted = "protocol"; break; }
      continue;
    }
    consecutiveProtocol = 0;

    const a = parsed as Record<string, unknown> & { action: string };
    if (a.action !== "hypotheses" && Array.isArray(a.hypotheses)) hypotheses = (a.hypotheses as Hypothesis[]).slice(0, 12);
    if (a.action === "plan") {
      const raw = Array.isArray(a.leads) ? a.leads : null;
      if (!raw || raw.length === 0) {
        protocolErrors++;
        lastResult = `PROTOCOL ERROR: "plan" needs a non-empty "leads" array of {"lead_id","question","statements","status"} objects.`;
        trace.push({ turn, raw_reply_head: head, action: "plan", detail: "malformed", error: "no leads" });
        continue;
      }
      const plan0 = plan;
      plan = raw.slice(0, 8).map((r) => {
        const o = (r ?? {}) as Record<string, unknown>;
        return {
          lead_id: String(o.lead_id ?? ""),
          question: String(o.question ?? ""),
          statements: Array.isArray(o.statements) ? o.statements.map(String) : [],
          status: o.status === "closed" ? "closed" : "open",
          resolution: typeof o.resolution === "string" ? o.resolution : undefined,
        } satisfies Lead;
      });
      // A topic of the quarter stays in the plan whatever the model sends, and
      // one that has its finding stays closed.
      const had = new Map([...topicLeads(), ...plan0].map((l) => [l.lead_id, l]));
      const sent = new Map(plan.map((l) => [l.lead_id, l]));
      plan = [
        ...musts.map((t) => (givenUp.has(t.topic) || findings.some((f) => f.topic_id === t.topic) ? had.get(t.topic)! : sent.get(t.topic) ?? had.get(t.topic)!)),
        ...plan.filter((l) => !musts.some((t) => t.topic === l.lead_id)),
      ];
      // Closing a lead without saying what settled it is exactly how "I never
      // looked" disappears from the record. Re-open rather than reject: the rest
      // of the plan is still good, and a rejected action costs a whole turn.
      const reopened = plan.filter((l) => l.status === "closed" && !(l.resolution ?? "").trim());
      for (const l of reopened) l.status = "open";
      const openCount = plan.filter((l) => l.status === "open").length;
      lastResult =
        `plan committed — ${plan.length} leads, ${openCount} open.` +
        (reopened.length
          ? ` ⚠ ${reopened.map((l) => l.lead_id).join(", ")} were closed with no resolution and have been RE-OPENED: closing a lead requires saying what settled it.`
          : "") +
        ` Investigate.`;
      const planKey = JSON.stringify(plan.map((l) => [l.lead_id, l.status, l.question, l.resolution ?? ""]));
      unchangedPlans = planKey === lastPlanKey ? unchangedPlans + 1 : 0;
      lastPlanKey = planKey;
      if (unchangedPlans > 0) {
        const next = plan.find((l) => l.status === "open");
        const unread = next ? next.statements.filter((st) => !examinedStatements.has(st)) : [];
        const noteToolsUsed = trace.some((t) => t.action === "tool" && /^(repeat )?(list_note_tables|get_note_table|list_report_tables|get_report_table)/.test(t.detail ?? ""));
        const suggestion = next
          ? (unread.length
              ? `get_statement_rows on ${unread[0]} for ${next.lead_id}`
              : `close ${next.lead_id} with a resolution from the evidence on file, or call a reconcile/compare tool for it`)
          : "conclude";
        lastResult =
          `PLAN UNCHANGED (${unchangedPlans}× in a row) — re-committing the same plan advances nothing. ` +
          `Your next action must be "tool"/"tools", "finding", or a plan that CLOSES a lead with its resolution. ` +
          `Suggested: ${suggestion}` +
          (noteToolsUsed ? "" : `; ${ctx.hasBase ? "list_report_tables" : "list_note_tables"} shows which footnote tables this filing has`) +
          `.` +
          (unchangedPlans >= MAX_UNCHANGED_PLANS - 1 ? " One more unchanged plan ends the run." : "");
      }
      trace.push({
        turn, raw_reply_head: head, action: "plan",
        detail: `${plan.length} leads, ${openCount} open` + (reopened.length ? `, ${reopened.length} re-opened` : "") +
          (unchangedPlans ? `, unchanged ×${unchangedPlans}` : ""),
      });
      if (unchangedPlans >= MAX_UNCHANGED_PLANS) { aborted = "plan_stall"; break; }
      continue;
    }
    if (a.action === "tool" || a.action === "tools") {
      // Re-stating the plan after new evidence is normal; only plans with no
      // work between them are the fixed point the stall guard is for.
      lastPlanKey = "";
      unchangedPlans = 0;
    }
    if (a.action === "tool") {
      lastResult = await executeCalls(
        [{ tool: String(a.tool ?? ""), args: (a.args as Record<string, unknown>) ?? {} }],
        turn,
        head,
      );
      continue;
    }
    if (a.action === "tools") {
      const raw = Array.isArray(a.calls) ? a.calls : null;
      if (!raw || raw.length === 0) {
        protocolErrors++;
        lastResult = `PROTOCOL ERROR: "tools" needs a non-empty "calls" array of {"tool":"<name>","args":{...}} objects.`;
        trace.push({ turn, raw_reply_head: head, action: "tools", detail: "malformed", error: "no calls" });
        continue;
      }
      const calls = raw.slice(0, MAX_BATCH).map((r) => {
        const o = (r ?? {}) as Record<string, unknown>;
        return { tool: String(o.tool ?? ""), args: (o.args as Record<string, unknown>) ?? {} };
      });
      lastResult = await executeCalls(calls, turn, head);
      // Truncate rather than reject: the calls that fit still ran, and telling
      // the model which ones were dropped is cheaper than spending the turn on
      // a protocol error that returns no evidence at all.
      if (raw.length > MAX_BATCH) {
        lastResult += `\nNOTE: ${raw.length} calls requested but ${MAX_BATCH} is the per-turn maximum — the first ${MAX_BATCH} ran, the rest were dropped. Re-request any you still need.`;
      }
      continue;
    }
    if (a.action === "hypotheses") {
      const set = Array.isArray(a.set) ? (a.set as Hypothesis[]) : null;
      if (!set) {
        protocolErrors++;
        lastResult = `PROTOCOL ERROR: "hypotheses" needs a "set" array.`;
        trace.push({ turn, raw_reply_head: head, action: "hypotheses", detail: "malformed", error: "no set" });
        continue;
      }
      hypotheses = set.slice(0, 12);
      lastResult = `hypothesis ledger updated (${hypotheses.length} entries). Continue.`;
      trace.push({ turn, raw_reply_head: head, action: "hypotheses", detail: `${hypotheses.length} entries` });
      continue;
    }
    if (a.action === "finding") {
      const problems = findingProblems(a.finding);
      if (problems.length) {
        protocolErrors++;
        lastResult = `FINDING REJECTED (structural): ${problems.join("; ")}. Fix and resubmit — a finding without machine-checkable claims cannot be verified.`;
        trace.push({ turn, raw_reply_head: head, action: "finding", detail: "rejected", error: problems.join("; ") });
        continue;
      }
      const cand = tidyFinding(a.finding as Finding, (id) => ctx.log.fullId(id));
      const story = cand.topic_id || cand.finding_id;
      if (givenUp.has(story)) {
        lastResult = `FINDING REJECTED: ${story} was given up after ${MAX_ATTEMPTS} versions. Go to the next open topic, or conclude.`;
        trace.push({ turn, raw_reply_head: head, action: "finding", detail: `given up ${story}` });
        continue;
      }
      if (findings.length >= maxFindings) {
        lastResult = `FINDING REJECTED: ${maxFindings} findings are written, which is the most a run may hold. Conclude.`;
        trace.push({ turn, raw_reply_head: head, action: "finding", detail: "over budget" });
        continue;
      }
      const twin = cand.topic_id ? findings.find((f) => f.topic_id === cand.topic_id) : undefined;
      if (twin) {
        lastResult = `FINDING REJECTED: ${twin.finding_id} already answers the topic ${cand.topic_id}. Answer the next open topic, or conclude.`;
        trace.push({ turn, raw_reply_head: head, action: "finding", detail: `topic ${cand.topic_id} twice` });
        continue;
      }
      // Deterministic verification AT EMISSION (same verifier that gates the
      // final report) — a wrong number or wrong evidence pointer comes back
      // as a named failing check with ONE repair chance, instead of silently
      // dying at publication.
      const verdict = verifyFindings([...findings, cand], ctx.log, ctx.defaults, { sectorGate: ctx.sectorGate, baseGate: ctx.baseGate, agenda: ctx.agenda }).findings.at(-1);
      if (verdict && verdict.verdict === "fail") {
        const failed = verdict.checks.filter((c) => !c.ok && c.severity === "fail").map((c) => `${c.check} — ${c.detail}`).slice(0, 6);
        const attempts = (findingRepairs.get(story) ?? 0) + 1;
        findingRepairs.set(story, attempts);
        if (attempts >= MAX_ATTEMPTS) {
          givenUp.set(story, failed.join("; ").slice(0, 300));
          const lead = plan.find((l) => l.lead_id === story);
          if (lead) Object.assign(lead, { status: "closed", resolution: `given up: no version passed the checks` });
          lastResult = `FINDING ${cand.finding_id} GIVEN UP (version ${attempts} failed too): ${failed.join("; ")}. Go to the next open topic, conclude, or abstain.`;
          trace.push({ turn, raw_reply_head: head, action: "finding", detail: `rejected_by_verifier ${cand.finding_id}`, error: failed.join("; ").slice(0, 300) });
        } else {
          lastResult =
            `FINDING ${cand.finding_id} FAILED VERIFICATION (version ${attempts} of ${MAX_ATTEMPTS}): ${failed.join("; ")}. ` +
            `Resubmit it now with exactly these points repaired: correct the value, cite the evidence that holds it, or leave the number out.`;
          trace.push({ turn, raw_reply_head: head, action: "finding", detail: `verifier_repair ${cand.finding_id}`, error: failed.join("; ").slice(0, 300) });
        }
        continue;
      }
      findings.push(cand);
      const answered = plan.find((l) => l.lead_id === cand.topic_id);
      if (answered) Object.assign(answered, { status: "closed", resolution: `written as ${cand.finding_id}` });
      lastResult = `finding ${cand.finding_id} accepted (verification ${verdict?.verdict ?? "pass"}). ${findings.length >= maxFindings ? "Finding budget reached — conclude or abstain." : "Continue, or conclude."}`;
      trace.push({ turn, raw_reply_head: head, action: "finding", detail: cand.finding_id });
      continue;
    }
    if (a.action === "abstain" || a.action === "conclude") {
      // Both exits, not just conclude: gating only one would leave the other as
      // the way out, and "abstained" on work never started is the exact record
      // this is here to prevent.
      const stillOpen = plan.filter((l) => l.status === "open");
      const unanswered = stillOpen.some((l) => musts.some((t) => t.topic === l.lead_id));
      if (stillOpen.length && exitBlocks < (unanswered ? MAX_EXIT_BLOCKS : 1) && turn < MAX_TURNS) {
        exitBlocks++;
        lastResult =
          `CANNOT ${a.action.toUpperCase()} YET — ${stillOpen.length} lead(s) you committed to are still open: ` +
          stillOpen.map((l) => `${l.lead_id} (${l.question})`).join("; ") + `. ` +
          `Test them, or re-issue "plan" closing each with a resolution. ` +
          `"Looked, nothing there" is a valid resolution — leaving it open is not.`;
        trace.push({ turn, raw_reply_head: head, action: a.action, detail: `blocked — ${stillOpen.length} open leads` });
        continue;
      }
      // Asked twice at most: one ALBRK run answered the first time with the story
      // it had already told, and left with four other supported ones unwritten.
      const supported = hypotheses.filter((h) => h.status === "supported" && h.materiality !== "low");
      const held = supported.length;
      const room = Math.min(held, maxFindings) - findings.length;
      if (room > 0 && unwrittenAsked < 2 && turn < MAX_TURNS - 3) {
        unwrittenAsked++;
        lastResult =
          `BEFORE YOU ${a.action.toUpperCase()} — your ledger holds ${held} supported hypotheses and you have emitted ${findings.length} finding(s). ` +
          `They are: ${supported.map((h) => `${h.hypothesis_id} (${String(h.statement).slice(0, 140)})`).join("; ")}. ` +
          `Emit a finding for the next one that matters to a reader and is not written yet, or set its materiality to "low" in the ledger. ` +
          `If none of the rest is worth a reader's time, ${a.action} again.`;
        trace.push({ turn, raw_reply_head: head, action: a.action, detail: `asked — ${held} supported, ${findings.length} written` });
        continue;
      }
      if (a.action === "abstain") {
        abstained = findings.length === 0;
        abstainReason = String(a.reason ?? "");
        trace.push({ turn, raw_reply_head: head, action: "abstain", detail: abstainReason.slice(0, 200) });
      } else {
        trace.push({ turn, raw_reply_head: head, action: "conclude", detail: String(a.reason ?? "").slice(0, 200) });
      }
      break;
    }
    protocolErrors++;
    consecutiveProtocol++;
    lastResult = `PROTOCOL ERROR: unknown action '${a.action}'.`;
    trace.push({ turn, raw_reply_head: head, action: a.action, detail: "unknown action" });
    if (consecutiveProtocol >= MAX_CONSECUTIVE_PROTOCOL) { aborted = "protocol"; break; }
  }

  if (turn >= MAX_TURNS && !aborted) aborted = "turn_budget";
  if (aborted && findings.length === 0 && !abstainReason) {
    abstained = true;
    abstainReason = `aborted (${aborted}) before any finding — treat as abstention`;
  }

  // The reader meets the largest effect first, whatever order the run wrote in.
  const placeOf = (f: Finding) => ctx.agenda?.find((t) => t.topic === f.topic_id)?.place ?? Infinity;
  findings.sort((x, y) => (placeOf(x) === placeOf(y) ? 0 : placeOf(x) - placeOf(y)));
  const agenda = musts.map((t): TopicOutcome => {
    const written = findings.find((f) => f.topic_id === t.topic);
    const lead = plan.find((l) => l.lead_id === t.topic);
    return {
      topic: t.topic, place: t.place,
      ...(written ? { outcome: "written", finding_id: written.finding_id } : givenUp.has(t.topic) ? { outcome: "failed_checks", reason: givenUp.get(t.topic) } : lead?.status === "closed" ? { outcome: "set_aside", reason: lead.resolution } : { outcome: "unanswered" }),
    };
  });

  return {
    findings,
    agenda,
    plan,
    hypotheses,
    abstained,
    abstain_reason: abstainReason,
    metrics: {
      turns: turn,
      tool_calls: toolCalls,
      protocol_errors: protocolErrors,
      duration_ms: Date.now() - t0,
      model,
      aborted,
      usage,
    },
    traceJsonl: trace.map((t) => JSON.stringify(t)).join("\n") + "\n",
  };
}
