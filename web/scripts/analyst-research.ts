/**
 * Analyst V2 — the research entry point (CI and local).
 *
 * Same staging seam as V1's analyst-run.ts: node:sqlite over the R2-pulled
 * snapshots, bulletin + analyst DBs attached, main shadowing stale copies.
 *
 * Modes:
 *   --scout      deterministic anomaly scout only → scout.json + evidence.jsonl
 *   --research   scout + bounded hypothesis loop + verifier → full artifact set
 *                (LLM keys are CI secrets; locally this degrades to --scout
 *                 unless keys are present)
 *
 * Usage:
 *   npx tsx scripts/analyst-research.ts --bank ALBRK --period 2025Q1 --kind unconsolidated --scout
 *   npx tsx scripts/analyst-research.ts --bank ALBRK --period 2025Q1 --kind unconsolidated --research --out-dir ../data/research
 */
import { appendFileSync, existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { DatabaseSync } from "node:sqlite";

import type { Queryable } from "../app/lib/analyst/data";
import { hasBase } from "../app/lib/analyst/v2/base";
import { EvidenceLog } from "../app/lib/analyst/v2/evidence";
import { runScout } from "../app/lib/analyst/v2/scout";
import type { ContextRegistry } from "../app/lib/analyst/v2/sector";
import { snapshotIdOf, type FilingTextStore, type ToolContext } from "../app/lib/analyst/v2/tools";

function arg(name: string): string | undefined {
  const i = process.argv.indexOf(`--${name}`);
  return i >= 0 ? process.argv[i + 1] : undefined;
}
const has = (name: string) => process.argv.includes(`--${name}`);

function openStaging(root: string): Queryable {
  const db = new DatabaseSync(resolve(root, "data/bank_audit.db"), { readOnly: true });
  const attach = (file: string, alias: string) => {
    try {
      db.exec(`ATTACH DATABASE 'file:${resolve(root, file).replace(/\\/g, "/")}?mode=ro' AS ${alias}`);
    } catch {
      console.warn(`analyst-research: ${file} not attached — its tables read as gaps`);
    }
  };
  attach("data/bddk_data.db", "bulletin");
  attach("data/analyst.db", "analyst");
  // the 26 footnote lanes + their per-filing verdicts (build-analyst-tables.yml)
  attach("data/bank_audit_tables.db", "notes");
  // the analyst's base and the report tables under it (docs/ANALYST_BASE.md)
  attach("data/analyst_base.db", "base");
  attach("data/bank_report_tables.db", "reports");
  return {
    all: async <T>(sql: string, binds: unknown[] = []) =>
      db.prepare(sql).all(...(binds as (string | number | null)[])) as T[],
  };
}

function loadFilingText(root: string, bank: string, period: string, kind: string): FilingTextStore | null {
  const p = resolve(root, `data/filing_text_${bank}_${period}_${kind}.json`);
  if (!existsSync(p)) return null;
  try {
    return JSON.parse(readFileSync(p, "utf-8")) as FilingTextStore;
  } catch {
    console.warn(`analyst-research: ${p} unreadable — source-page tools disabled`);
    return null;
  }
}

/** The Türkiye context registry (hand-edited JSON in the repo, outside web/). */
function loadContextRegistry(root: string): ContextRegistry | null {
  const p = resolve(root, "data/context/turkiye_baglam.json");
  if (!existsSync(p)) {
    console.warn(`analyst-research: ${p} missing — get_context_registry will report context as unknown`);
    return null;
  }
  try {
    return JSON.parse(readFileSync(p, "utf-8")) as ContextRegistry;
  } catch {
    console.warn(`analyst-research: ${p} unreadable — get_context_registry disabled`);
    return null;
  }
}

async function main(): Promise<number> {
  const bank = arg("bank");
  const period = arg("period");
  const kind = arg("kind") ?? "unconsolidated";
  const root = arg("root") ?? resolve(process.cwd(), "..");
  const outDir = resolve(arg("out-dir") ?? resolve(root, "data/research"));
  if (!bank || !period) {
    console.error("required: --bank TICKER --period YYYYQN [--kind ...] [--scout|--research]");
    return 2;
  }
  mkdirSync(outDir, { recursive: true });

  const tag = `${bank}_${period}_${kind}`;
  // The job log of a public repository is public. What the run found goes into
  // this file, which the workflow encrypts (scripts/analyst/seal.py); the
  // console gets counts only.
  const logFile = resolve(outDir, `log_${tag}.txt`);
  writeFileSync(logFile, "", "utf-8");
  const keep = (line: string) => appendFileSync(logFile, line + "\n", "utf-8");

  const db = openStaging(root);
  const ctx: ToolContext = {
    db,
    snapshot: await snapshotIdOf(db),
    log: new EvidenceLog(),
    defaults: { bank, period, kind },
    filingText: loadFilingText(root, bank, period, kind),
    contextRegistry: loadContextRegistry(root),
    hasBase: await hasBase(db),
  };
  console.log(`analyst base: ${ctx.hasBase ? "attached" : "not there — the older comparison and note tools are used"}`);

  const scout = await runScout(ctx);
  writeFileSync(resolve(outDir, `scout_${tag}.json`), JSON.stringify(scout, null, 2), "utf-8");
  console.log(
    `scout: ${scout.total_candidates} candidates (top ${scout.candidates.length} kept) → scout_${tag}.json`,
  );
  for (const c of scout.candidates.slice(0, 10)) {
    keep(`  [${c.score.toFixed(1)}] ${c.source} ${c.statement ?? ""} ${c.row ?? c.metric ?? ""} — ${c.description.slice(0, 110)}`);
  }

  // The backdrop comes from public series: it may stand in the open log, and a gap in it must.
  const { runTool } = await import("../app/lib/analyst/v2/tools");
  const macro = await runTool(ctx, "get_regulatory_or_macro_context", {});
  const around = await runTool(ctx, "get_context_registry", {});
  for (const r of (macro.data as { series: { name: string; end: number | null; end_quarter_before: number | null; average: number | null }[] }).series) {
    console.log(`macro: ${r.name}: ${r.end ?? "none"} at the end of ${period} (${r.end_quarter_before ?? "none"} a quarter before), average ${r.average ?? "none"}`);
  }
  const ctxData = around.data as { regime?: { title: string } | null; changes?: unknown[] } | null;
  console.log(`context registry: regime "${ctxData?.regime?.title ?? "unknown"}", ${ctxData?.changes?.length ?? 0} changes in the window`);

  // Spending is a decision of the person who pays, so it is never a default.
  if (has("research") && !(Number(process.env.ANALYST_MAX_USD) > 0)) {
    console.error("--research needs ANALYST_MAX_USD, the most this investigation may spend on the model");
    return 2;
  }
  if (has("research")) {
    const { runResearch } = await import("../app/lib/analyst/v2/loop");
    const { verifyFindings } = await import("../app/lib/analyst/v2/verifier");
    const research = await runResearch(ctx, scout, process.env as Record<string, string | undefined>);
    const verification = verifyFindings(research.findings, ctx.log, { bank, period, kind }, { sectorGate: ctx.sectorGate, baseGate: ctx.baseGate, agenda: ctx.agenda });
    writeFileSync(resolve(outDir, `research_trace_${tag}.jsonl`), research.traceJsonl, "utf-8");
    // The plan is the audit trail for what the run committed to and what it
    // actually closed — a lead left open is unfinished work, and that has to
    // survive the run rather than only existing in the prompt.
    writeFileSync(resolve(outDir, `plan_${tag}.json`), JSON.stringify(research.plan, null, 2), "utf-8");
    writeFileSync(resolve(outDir, `hypotheses_${tag}.json`), JSON.stringify(research.hypotheses, null, 2), "utf-8");
    writeFileSync(resolve(outDir, `findings_${tag}.json`), JSON.stringify(research.findings, null, 2), "utf-8");
    writeFileSync(resolve(outDir, `agenda_${tag}.json`), JSON.stringify({ topics: ctx.agenda ?? [], outcome: research.agenda }, null, 2), "utf-8");
    writeFileSync(resolve(outDir, `verification_${tag}.json`), JSON.stringify(verification, null, 2), "utf-8");
    writeFileSync(resolve(outDir, `run_metrics_${tag}.json`), JSON.stringify(research.metrics, null, 2), "utf-8");
    const { renderSummary } = await import("../app/lib/analyst/v2/render");
    writeFileSync(resolve(outDir, `analyst_summary_${tag}.md`), renderSummary(research, verification, ctx.log), "utf-8");
    console.log(
      `research: ${research.findings.length} finding(s), ${research.metrics.turns} turns, ` +
        `${research.metrics.tool_calls} tool calls, abstained=${research.abstained} → ${outDir}`,
    );
    const u = research.metrics.usage;
    console.log(
      `model use: ${u.calls} calls, ${u.input_tokens.toLocaleString("en")} tokens in (${u.cached_tokens.toLocaleString("en")} from cache), ${u.output_tokens.toLocaleString("en")} out, ` +
        (u.cost_usd == null ? "cost not reported" : `$${u.cost_usd.toFixed(4)}${u.calls_without_cost ? ` and ${u.calls_without_cost} calls without a reported cost` : ""}`),
    );
    const count = (o: string) => research.agenda.filter((t) => t.outcome === o).length;
    console.log(`topics that had to be answered: ${research.agenda.length} (written ${count("written")}, set aside ${count("set_aside")}, failed the checks ${count("failed_checks")}, unanswered ${count("unanswered")})`);
    for (const t of research.agenda) keep(`  topic ${t.place} ${t.topic}: ${t.outcome}${t.finding_id ? ` ${t.finding_id}` : ""}${t.reason ? ` — ${t.reason.slice(0, 300)}` : ""}`);
    // One line per step, the findings and the abstain reason.
    for (const line of research.traceJsonl.trim().split("\n")) {
      if (!line) continue;
      const t = JSON.parse(line) as { turn: number; action: string | null; detail?: string; error?: string; raw_reply_head?: string };
      keep(`  trace t${t.turn} ${t.action ?? "-"}: ${(t.detail ?? "").slice(0, 160)}${t.error ? ` [error: ${String(t.error).slice(0, 120)}]` : ""}`);
      if (t.action !== "tool" && t.raw_reply_head) keep(`      reply: ${t.raw_reply_head.slice(0, 220)}`);
    }
    for (const l of research.plan) {
      keep(`  lead ${l.lead_id} [${l.status}] ${l.question.slice(0, 160)}${l.resolution ? ` → ${l.resolution.slice(0, 160)}` : ""}`);
    }
    for (const f of research.findings) {
      keep(`  finding ${f.finding_id} [${f.topic_id ?? "own"}] (${f.confidence ?? "?"}): ${f.thesis.slice(0, 900)}`);
      keep(`    why it matters: ${f.materiality_rationale.slice(0, 500)}`);
      for (const c of f.claims) keep(`    ${c.claim_kind} ${c.subject.period} ${c.subject.metric ?? c.subject.row ?? "?"}: ${JSON.stringify(c.change ?? c.comparison ?? c.derivation ?? {})} value=${c.value ?? "-"}`);
      for (const c of f.caveats ?? []) keep(`    caveat: ${String(c).slice(0, 300)}`);
    }
    if (research.abstain_reason) keep(`abstain reason: ${research.abstain_reason.slice(0, 600)}`);
    const failed = verification.findings.filter((f: { verdict: string }) => f.verdict === "fail").length;
    console.log(`verification: ${verification.findings.length - failed}/${verification.findings.length} findings pass`);
  }

  writeFileSync(resolve(outDir, `evidence_${tag}.jsonl`), ctx.log.toJsonl(), "utf-8");
  return 0;
}

main().then(
  (code) => process.exit(code),
  (err) => {
    console.error(err);
    process.exit(1);
  },
);
