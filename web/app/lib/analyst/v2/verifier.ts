/**
 * Analyst V2 — the deterministic verifier. Checks MORE than numeric presence:
 * entity/period/kind association, comparison direction, arithmetic, evidence
 * resolution, failed-partition usage, contradictions, causal language and
 * unlabelled forecasts. Verdicts are per finding: pass / flag / fail — and a
 * fail is a reason with the numbers attached, never a vibe.
 *
 * The verifier can fully check the STRUCTURED claims; the thesis gets the
 * lexical + policy checks. That boundary is stated, not hidden: "automated
 * checks passed" is the strongest thing the UI may ever say.
 */
import { falseMedians, measuresTouched, standsInAnotherRow, topicProblem, type BaseGateEntry, type Topic } from "./base";
import type { EvidenceLog, EvidenceRecord } from "./evidence";
import type { ClaimSubject, Finding } from "./findings";
import { metricsTouched, type SectorGateEntry } from "./sector";

export interface CheckResult {
  check: string;
  ok: boolean;
  severity: "fail" | "flag";
  detail: string;
}

export interface FindingVerdict {
  finding_id: string;
  verdict: "pass" | "flag" | "fail";
  checks: CheckResult[];
}

export interface VerificationReport {
  findings: FindingVerdict[];
  summary: {
    total: number;
    pass: number;
    flag: number;
    fail: number;
    unsupported_numeric_claims: number;
    association_mismatches: number;
    contradictions: number;
    /** "fell from 1.62 to 4.51" — the words against their own numbers. */
    reversed_directions: number;
  };
}

const NUM_TOL_REL = 0.005;
const NUM_TOL_ABS = 0.011;

/** Tools whose evidence is inherently single-period — for these, the evidence
 *  period must MATCH the claim subject's period (the 2026Q1-value-on-a-2025Q1-row
 *  regression class). History/peer/recon tools legitimately span periods. */
const SINGLE_PERIOD_TOOLS = new Set([
  "get_statement_rows",
  "rank_statement_movements",
  "get_validation_status",
  "list_available_data",
  "get_existing_signals",
  "scan_measures",
  "get_topics",
  "compare_measure",
  "get_report_table",
  "list_report_tables",
]);

function collectNumbers(v: unknown, out: number[] = []): number[] {
  if (typeof v === "number" && Number.isFinite(v)) out.push(v);
  else if (Array.isArray(v)) for (const x of v) collectNumbers(x, out);
  else if (v && typeof v === "object") for (const x of Object.values(v)) collectNumbers(x, out);
  else if (typeof v === "string") {
    // Numbers embedded in strings (descriptions, payloads) count as present.
    for (const m of v.replace(/,/g, "").matchAll(/-?\d+(?:\.\d+)?/g)) out.push(parseFloat(m[0]));
  }
  return out;
}

function near(a: number, b: number): boolean {
  return Math.abs(a - b) <= Math.max(Math.abs(b) * NUM_TOL_REL, NUM_TOL_ABS);
}

/** Amounts are held in thousand TL; prose says "33.33 billion TL". */
const SCALES: [RegExp, number][] = [[/^(trillion|tn|trn)$/i, 1e9], [/^(billion|bn)$/i, 1e6], [/^(million|mn|mln)$/i, 1e3], [/^thousand$/i, 1]];
const PROSE_NUMBER_RE = /(-?\d+(?:\.(\d+))?)(?:[\s-]*(trillion|trn|tn|billion|bn|million|mln|mn|thousand|basis points?|bps?)\b)?/gi;

/** Numbers the evidence carries inside its sentences, as they stand there. */
function spokenNumbers(v: unknown, out: number[] = []): number[] {
  if (typeof v === "string") collectNumbers(v, out);
  else if (v && typeof v === "object") for (const x of Object.values(v)) spokenNumbers(x, out);
  return out;
}

/**
 * The numbers of a text that neither a claim nor the cited evidence holds.
 * A number with a scale word is compared as the amount it stands for, to the
 * precision it was written with: "33.33 billion TL" is 33,326,925 thousand TL,
 * "35.33 billion TL" is nothing.
 */
export function untracedNumbers(text: string, claimed: number[], evidence: EvidenceRecord[]): string[] {
  const held = [...claimed];
  const spoken: number[] = [];
  for (const e of evidence) { collectNumbers(e.data, held); spokenNumbers(e.data, spoken); }
  const loose: string[] = [];
  for (const m of text.replace(/,(?=\d)/g, "").matchAll(PROSE_NUMBER_RE)) {
    const n = Math.abs(parseFloat(m[1]));
    const word = m[3];
    if (word && /^b(asis|p)/i.test(word)) {
      if (!held.some((v) => near(n, Math.abs(v)) || Math.abs(n / 100 - Math.abs(v)) <= 0.0051)) loose.push(m[0]);
      continue;
    }
    if (word) {
      const scale = SCALES.find(([re]) => re.test(word))![1];
      const rounding = 0.5 * 10 ** -(m[2]?.length ?? 0) * scale * 1.001;
      const ok = held.some((v) => { const a = Math.abs(v); return Math.abs(n * scale - a) <= Math.max(rounding, a * NUM_TOL_REL); })
        // A sentence or a page of the report may give the amount in its own words or in million TL.
        || spoken.some((v) => near(n, Math.abs(v)) || Math.abs(n * scale - Math.abs(v) * 1e3) <= rounding);
      if (!ok) loose.push(m[0]);
      continue;
    }
    if (n < 3) continue; // ordinals and quarter counts
    if (n >= 2020 && n <= 2030 && Number.isInteger(n)) continue;
    if (!held.some((v) => near(n, Math.abs(v)) || (Math.abs(v) <= 2 && near(n, Math.abs(v) * 100)))) loose.push(m[1]);
  }
  return loose;
}

/** Where a number the cited evidence lacks does stand, so that a repair is one step. */
function standsIn(value: number, log: EvidenceLog, bank: string): string {
  if (Math.abs(value) < 1) return "";
  const at = log.all().filter((e) => (!e.provenance.bank || e.provenance.bank === bank) && signedIn(value, collectNumbers(e.data)));
  return at.length && at.length <= 4 ? ` — it stands in ${at.map((e) => `${e.evidence_id} (${e.tool})`).join(", ")}: cite that` : "";
}

const foldTr = (s: string) => s.replace(/İ/g, "I").replace(/ı/g, "i").toUpperCase();

/** Row-objects inside evidence data whose identity matches the claim's row
 *  (label contains-either-way after folding, or exact hierarchy). */
function subjectRows(v: unknown, row: string, out: unknown[] = []): unknown[] {
  if (Array.isArray(v)) for (const x of v) subjectRows(x, row, out);
  else if (v && typeof v === "object") {
    const r = v as Record<string, unknown>;
    const label = typeof r.item_name === "string" ? foldTr(r.item_name) : null;
    const target = foldTr(row);
    if ((label && (label.includes(target) || target.includes(label))) || r.hierarchy === row) out.push(v);
    else for (const x of Object.values(r)) subjectRows(x, row, out);
  }
  return out;
}

type MatchTier = "signed_scoped" | "signed" | "abs_only" | "none";

/** The ×100 bridge exists ONLY for stored fractions claimed as percents
 *  (stage coverages: 0.6349 → "63.49%"). Gating it to fraction-sized numbers
 *  matters: unrestricted, an evidence value of 100 would validate any claim
 *  near ±10,000 through the relative tolerance. */
function signedIn(value: number, nums: number[]): boolean {
  return nums.some((n) => near(value, n) || (Math.abs(n) <= 2 && near(value, n * 100)));
}

/**
 * How the claimed value relates to the cited evidence. Signed match within
 * the claim's own row beats signed-anywhere beats opposite-sign-only — the
 * old boolean accepted a number found anywhere at either sign, which lets a
 * direction-inverted claim through on magnitude alone. abs_only is kept as
 * a distinct tier (not a pass) because P&L deduction lines legitimately
 * print positive under "(-)" labels: the verdict downgrades, never silently
 * passes.
 */
function evidenceMatch(
  value: number, evidence: EvidenceRecord[], row?: string | null,
): { tier: MatchTier; scopedAvailable: boolean } {
  const scoped: number[] = [];
  const all: number[] = [];
  for (const e of evidence) {
    collectNumbers(e.data, all);
    if (row) for (const r of subjectRows(e.data, row)) collectNumbers(r, scoped);
  }
  if (row && scoped.length && signedIn(value, scoped)) return { tier: "signed_scoped", scopedAvailable: true };
  if (signedIn(value, all)) return { tier: "signed", scopedAvailable: !!row && scoped.length > 0 };
  if (all.some((n) => near(value, -n) || (Math.abs(n) <= 2 && near(value, -n * 100)))) return { tier: "abs_only", scopedAvailable: !!row && scoped.length > 0 };
  return { tier: "none", scopedAvailable: !!row && scoped.length > 0 };
}

/** Permissive presence (any sign) — for thesis tracing and derivation inputs,
 *  where prose conventions ("decreased by 6,719,898") legitimately drop signs. */
function numberInEvidence(value: number, evidence: EvidenceRecord[]): boolean {
  return evidenceMatch(value, evidence).tier !== "none";
}

const CAUSAL_RE = /\b(because|due to|driven by|caused by|led to|as a result of|thanks to|stems? from)\b/i;
const FORECAST_RE = /\b(will|is expected to|by next|within (one|two|three|\d) quarters?|forecast|is likely to|should (fall|rise|reach))\b/i;

const UP = "rose|risen|increased|grew|grown|climbed|went up|jumped|gained";
const DOWN = "fell|fallen|decreased|declined|dropped|shrank|went down|lost|slid";
const MOVE_RE = new RegExp(`\\b(${UP}|${DOWN})\\b`, "gi");
const FROM_TO_RE = /\bfrom\s+(-?\d[\d,]*(?:\.\d+)?)\s*(%|pp|percent|trillion|tn|billion|bn|million|mn|thousand)?((?:(?!\bfrom\b)[\s\S]){0,50}?)\bto\s+(-?\d[\d,]*(?:\.\d+)?)\s*(%|pp|percent|trillion|tn|billion|bn|million|mn|thousand)?/gi;

/** "fell from 1.62 to 4.51": phrases whose verb says the opposite of their own numbers. */
export function wrongDirections(text: string): string[] {
  const out: string[] = [];
  for (const m of text.matchAll(FROM_TO_RE)) {
    const a = parseFloat(m[1].replace(/,/g, "")), b = parseFloat(m[4].replace(/,/g, ""));
    if (a === b || (m[2] && m[5] && m[2] !== m[5])) continue;
    const verb = [...text.slice(Math.max(0, m.index - 70), m.index).matchAll(MOVE_RE)].at(-1)?.[1].toLowerCase();
    if (!verb) continue;
    if (UP.split("|").includes(verb) !== b > a) out.push(`${verb} from ${m[1]} to ${m[4]}`);
  }
  return out;
}

export function verifyFindings(
  findings: Finding[],
  log: EvidenceLog,
  run: { bank: string; period: string; kind: string },
  opts: { sectorGate?: SectorGateEntry[]; baseGate?: BaseGateEntry[]; agenda?: Topic[] } = {},
): VerificationReport {
  const verdicts: FindingVerdict[] = [];
  let unsupported = 0;
  let mismatches = 0;
  let contradictions = 0;
  let reversed = 0;

  // Cross-finding contradiction ledger: metric-key → asserted directions.
  const directionByKey = new Map<string, { finding_id: string; op: string; value: number; rhs: number }[]>();

  // Near-duplicate ledger: claim signatures + thesis tokens of processed findings.
  const seenSignatures: { finding_id: string; claims: Set<string>; tokens: Set<string>; numbers: number[] }[] = [];

  for (const f of findings) {
    const checks: CheckResult[] = [];
    const push = (check: string, ok: boolean, severity: "fail" | "flag", detail: string) =>
      checks.push({ check, ok, severity, detail });

    /* F1 — the finding is about the run's partition. */
    const fMatch = f.bank === run.bank && f.period === run.period && f.kind === run.kind;
    if (!fMatch) mismatches++;
    push("finding_partition", fMatch, "fail", fMatch ? "matches run" : `finding says ${f.bank}/${f.period}/${f.kind}, run is ${run.bank}/${run.period}/${run.kind}`);

    const allEvidenceNumbers: EvidenceRecord[] = [];
    const failedPartitionCited: string[] = [];

    for (const c of f.claims ?? []) {
      const tag = `claim ${c.claim_id}`;

      /* C1 — evidence resolves. */
      const evidence = (c.evidence_ids ?? []).map((id) => log.get(id)).filter((e): e is EvidenceRecord => !!e);
      const missing = (c.evidence_ids ?? []).filter((id) => !log.has(id));
      push(`${tag}: evidence_resolves`, missing.length === 0, "fail", missing.length ? `unknown evidence ids: ${missing.join(", ")}` : `${evidence.length} record(s)`);
      if (!evidence.length) continue;
      allEvidenceNumbers.push(...evidence);

      /* C2 — association: bank/kind always; period for single-period tools. */
      for (const e of evidence) {
        const s = c.subject as ClaimSubject;
        // compare_measure holds every bank; whose row a number stands in is checked at C3b.
        if (e.provenance.bank && s.bank && e.provenance.bank !== s.bank && e.tool !== "compare_measure") {
          mismatches++;
          push(`${tag}: entity_association`, false, "fail", `evidence ${e.evidence_id} is about ${e.provenance.bank}, claim about ${s.bank}`);
        }
        if (e.provenance.kind && s.kind && e.provenance.kind !== s.kind) {
          mismatches++;
          push(`${tag}: kind_association`, false, "fail", `evidence ${e.evidence_id} is ${e.provenance.kind}, claim ${s.kind}`);
        }
        if (SINGLE_PERIOD_TOOLS.has(e.tool) && e.provenance.period && s.period && e.provenance.period !== s.period) {
          mismatches++;
          push(`${tag}: period_association`, false, "fail", `evidence ${e.evidence_id} (${e.tool}) is ${e.provenance.period}, claim asserts ${s.period}`);
        }
        if (e.validation_warnings.length) failedPartitionCited.push(`${e.evidence_id}: ${e.validation_warnings[0]}`);
      }

      /* C3 — the asserted number exists in the cited evidence: signed, and
         preferably inside the claim's own row. */
      if (typeof c.value === "number") {
        const m = evidenceMatch(c.value, evidence, (c.subject as ClaimSubject)?.row);
        if (m.tier === "none") {
          unsupported++;
          push(`${tag}: value_in_evidence`, false, "fail", `${c.value} appears in NONE of the cited evidence${standsIn(c.value, log, run.bank)}`);
        } else if (m.tier === "abs_only") {
          push(`${tag}: value_in_evidence`, false, "flag", `${c.value} matches only with the OPPOSITE sign — check the sign convention before publishing`);
        } else if (m.tier === "signed" && m.scopedAvailable) {
          push(`${tag}: value_in_evidence`, false, "flag", `${c.value} found in cited evidence but NOT within the named row '${(c.subject as ClaimSubject)?.row}'`);
        } else {
          push(`${tag}: value_in_evidence`, true, "fail", `${c.value} found${m.tier === "signed_scoped" ? " in the named row" : ""}`);
        }
      }

      /* C3b — the number belongs to the claim's own bank, quarter and measure,
         not to a neighbour in the same table. */
      if (typeof c.value === "number") {
        const wrong = evidence.find((e) => standsInAnotherRow(e.tool, e.data, c.subject as ClaimSubject, c.value as number, near));
        if (wrong) {
          mismatches++;
          push(`${tag}: own_row`, false, "fail", `${c.value} stands in ${wrong.evidence_id} (${wrong.tool}) under another bank, quarter or measure than ${c.subject.bank}/${c.subject.period}/${c.subject.metric ?? "?"}`);
        }
      }

      /* C4 — comparison direction actually holds. */
      if (c.claim_kind === "comparison" && c.comparison && typeof c.value === "number") {
        const rhs = c.comparison.rhs_value;
        if (typeof rhs === "number") {
          const opOk =
            (c.comparison.op === "gt" && c.value > rhs) ||
            (c.comparison.op === "ge" && c.value >= rhs) ||
            (c.comparison.op === "lt" && c.value < rhs) ||
            (c.comparison.op === "le" && c.value <= rhs) ||
            (c.comparison.op === "eq" && near(c.value, rhs));
          push(`${tag}: comparison_direction`, opOk, "fail", `${c.value} ${c.comparison.op} ${rhs} is ${opOk}`);
          const rm = evidenceMatch(rhs, evidence);
          if (rm.tier === "none") push(`${tag}: comparison_rhs_in_evidence`, false, "fail", `rhs ${rhs} not in cited evidence${standsIn(rhs, log, run.bank)}`);
          else if (rm.tier === "abs_only") push(`${tag}: comparison_rhs_in_evidence`, false, "flag", `rhs ${rhs} matches only with the opposite sign`);
          else push(`${tag}: comparison_rhs_in_evidence`, true, "fail", "rhs found");
          const key = `${c.subject.bank}|${c.subject.period}|${c.subject.kind}|${c.subject.metric ?? c.subject.row ?? ""}`;
          const list = directionByKey.get(key) ?? [];
          list.push({ finding_id: f.finding_id, op: c.comparison.op, value: c.value, rhs });
          directionByKey.set(key, list);
        }
      }

      /* C5 — change arithmetic foots and endpoints are evidenced. */
      if (c.claim_kind === "change" && c.change) {
        const { from_value, to_value, delta } = c.change;
        const foots = near(from_value + delta, to_value);
        push(`${tag}: change_arithmetic`, foots, "fail", `${from_value} + ${delta} ${foots ? "=" : "≠"} ${to_value}`);
        const absent = [from_value, to_value].filter((n) => !numberInEvidence(n, evidence));
        const endpoints = absent.length === 0;
        if (!endpoints) unsupported++;
        push(`${tag}: change_endpoints_in_evidence`, endpoints, "fail", endpoints ? "both endpoints found" : absent.map((n) => `${n} is not in the cited evidence${standsIn(n, log, run.bank)}`).join("; "));
      }

      /* C6 — derivation inputs are evidenced. */
      if (c.derivation) {
        const allIn = c.derivation.inputs.every((n) => numberInEvidence(n, evidence));
        push(`${tag}: derivation_inputs`, allIn, allIn ? "flag" : "fail", allIn ? "inputs found" : "a derivation input is not in cited evidence");
      }
    }

    /* T1 — thesis/rationale numbers trace to claims or evidence. */
    {
      const text = `${f.thesis} ${f.materiality_rationale}`;
      const claimed = (f.claims ?? []).flatMap((c) => [
        ...(typeof c.value === "number" ? [c.value] : []),
        ...(c.comparison?.rhs_value != null ? [c.comparison.rhs_value] : []),
        ...(c.change ? [c.change.from_value, c.change.to_value, c.change.delta] : []),
        ...(c.derivation?.inputs ?? []),
      ]);
      const loose = untracedNumbers(text, claimed, allEvidenceNumbers);
      if (loose.length) unsupported += loose.length;
      push("thesis_numbers_traced", loose.length === 0, "fail", loose.length ? `numbers with no claim/evidence: ${loose.join(", ")}` : "all traced");
    }

    /* T1b — "median" means the median, not the ratio of all banks added up. */
    {
      const wrong = falseMedians(`${f.thesis} ${f.materiality_rationale}`, allEvidenceNumbers, near);
      if (wrong.length) {
        push("median_is_a_median", false, "fail", `${wrong.join(", ")} is called a median, but the cited evidence gives it as the ratio of the banks added up — use the figure under "medians", or call it the ratio of all banks together`);
      }
    }

    /* T1c — the verb agrees with the numbers beside it. */
    {
      const wrong = wrongDirections(`${f.thesis} ${f.materiality_rationale}`);
      if (wrong.length) {
        reversed += wrong.length;
        push("direction_of_words", false, "fail", `the words contradict their own numbers: ${wrong.join("; ")}`);
      }
    }

    /* T1d — a finding filed under a topic of the quarter speaks about that topic. */
    if (f.topic_id && opts.agenda?.length) {
      const topic = opts.agenda.find((t) => t.topic === f.topic_id);
      const why = topic ? topicProblem(topic, f.thesis, allEvidenceNumbers) : `there is no topic '${f.topic_id}'; the topics are ${opts.agenda.map((t) => t.topic).join(", ")}, or null`;
      push("answers_its_topic", !why, "fail", why ?? "cites its topic");
    }

    /* T2 — causal language needs connective machinery. */
    if (CAUSAL_RE.test(f.thesis) || CAUSAL_RE.test(f.materiality_rationale)) {
      const hasConnective = (f.claims ?? []).some((c) => c.claim_kind === "reconciliation" || c.derivation);
      const sev = f.classification === "observed_fact" ? "fail" : "flag";
      push("causal_language_supported", hasConnective, sev, hasConnective ? "reconciliation/derivation present" : `causal wording without a reconciliation or derivation claim (classification: ${f.classification})`);
    }

    /* T3 — forecasts must be labelled scenarios with assumptions. */
    if (FORECAST_RE.test(f.thesis) || FORECAST_RE.test(f.materiality_rationale)) {
      const ok = f.classification === "scenario";
      push("forecast_labelled", ok, "fail", ok ? "scenario" : "forward-looking language outside a scenario classification");
      if (ok) {
        push("scenario_assumptions", (f.caveats ?? []).length > 0, "flag", (f.caveats ?? []).length ? "assumptions present" : "scenario without disclosed assumptions");
      }
    }

    /* T4 — failed partitions must be caveated. */
    if (failedPartitionCited.length) {
      const caveated = (f.caveats ?? []).some((c) => /valid|extract|defect|failing/i.test(c));
      push("failed_partition_caveated", caveated, "fail", caveated ? "caveat present" : `cites evidence from failing partitions without a caveat (${failedPartitionCited[0]})`);
    }

    /* S1 — sector first. A finding about a metric the bank moved WITH the
       fleet (sector_wide in the run's gate) must cite the sector comparison
       for that metric, and — where the context registry holds a rule change
       bearing on it in the window — the registry too. The 2026Q1 memos called
       a 32-of-36-banks CET1 fall a bank-specific capital problem; this check
       makes that class unpublishable. Citation is structural (evidence ids
       in claims or counterevidence), not wording. */
    if (opts.sectorGate?.length) {
      const touched = metricsTouched(f.claims ?? [], `${f.thesis} ${f.materiality_rationale}`);
      const cited = new Set<string>([
        ...(f.claims ?? []).flatMap((c) => c.evidence_ids ?? []),
        ...(f.counterevidence ?? []).flatMap((c) => c.evidence_ids ?? []),
      ]);
      const citedRecs = [...cited].map((id) => log.get(id)).filter((e): e is EvidenceRecord => !!e);
      for (const metric of touched) {
        const gates = opts.sectorGate.filter((g) => g.metric === metric);
        if (!gates.length) continue;
        const sectorCited = citedRecs.some((e) => e.tool === "compare_sector_move" && e.args.metric === metric);
        push(`sector_move_cited: ${metric}`, sectorCited, "fail", sectorCited
          ? "sector comparison cited"
          : `${metric} moved with the fleet (${gates.map((g) => g.horizon).join("/")}) — cite compare_sector_move for it and separate the sector effect from the bank-specific residual. ${gates[0].reading}`);
        const ctxIds = [...new Set(gates.flatMap((g) => g.context_ids))];
        if (ctxIds.length) {
          const ctxCited = citedRecs.some((e) => e.tool === "get_context_registry");
          push(`context_cited: ${metric}`, ctxCited, "fail", ctxCited
            ? "context registry cited"
            : `the context registry holds ${ctxIds.join(", ")} in this quarter's window, bearing on ${metric} — cite get_context_registry and weigh it before attributing the move to the bank`);
        }
      }
    }

    /* S2 — the same rule over the base's measures. compare_measure carries the
       fleet's move and the rule changes of the quarter in one record. */
    if (opts.baseGate?.length) {
      const touched = measuresTouched(f.claims ?? [], `${f.thesis} ${f.materiality_rationale}`);
      const cited = [
        ...(f.claims ?? []).flatMap((c) => c.evidence_ids ?? []),
        ...(f.counterevidence ?? []).flatMap((c) => c.evidence_ids ?? []),
      ].map((id) => log.get(id));
      for (const g of opts.baseGate.filter((x) => touched.has(x.measure))) {
        const ok = cited.some((e) => e?.tool === "compare_measure" && e.args.measure === g.measure);
        push(`sector_move_cited: ${g.measure}`, ok, "fail", ok
          ? "sector comparison cited"
          : `${g.measure} moved with most banks (${g.horizons.join("/")}) — cite compare_measure for it, in a claim or as counterevidence, and separate the sector's move from the bank's own part. ${g.reading}`);
      }
    }

    /* Interpretation presented as fact: fact-classified finding with hedged
       thesis language is fine; interpretation language inside observed_fact —
       heuristic flag only. */
    if (f.classification === "observed_fact" && /\b(suggests|likely|probably|appears to|may have)\b/i.test(f.thesis)) {
      push("fact_vs_interpretation", false, "flag", "hedged language inside observed_fact — consider interpretation");
    }

    /* T6 — near-duplicate of an earlier finding (same claims retold, or the
       same thesis reworded) adds noise, not information: the later one fails. */
    {
      const claimSig = new Set(
        (f.claims ?? []).map((c) => `${c.claim_kind}|${c.subject?.statement ?? ""}|${foldTr(String(c.subject?.row ?? ""))}|${c.value ?? ""}`),
      );
      const tokens = new Set(foldTr(f.thesis ?? "").split(/[^A-Z0-9]+/).filter((w) => w.length > 3));
      // The same figures under other claim kinds and words: one ALBRK run wrote its
      // bad-loan story three times. Distinct stories of one bank share one or two
      // figures, not most of them.
      const numbers = [...new Set((f.claims ?? []).flatMap((c) => [c.value, c.change?.from_value, c.change?.to_value, c.change?.delta]))]
        .filter((n): n is number => typeof n === "number" && n !== 0);
      const dup = seenSignatures.find((s) => {
        const sameNumbers = numbers.filter((n) => s.numbers.some((x) => near(n, x))).length;
        if (sameNumbers >= 4 && sameNumbers >= 0.6 * Math.min(numbers.length, s.numbers.length)) return true;
        const shared = [...claimSig].filter((k) => s.claims.has(k)).length;
        const jaccard = shared / (new Set([...claimSig, ...s.claims]).size || 1);
        const tokShared = [...tokens].filter((t) => s.tokens.has(t)).length;
        const overlap = tokShared / (Math.min(tokens.size, s.tokens.size) || 1);
        return jaccard >= 0.5 || overlap >= 0.75;
      });
      push("duplicate_finding", !dup, "fail", dup ? `near-duplicate of ${dup.finding_id} — it says the same again. Write up another supported hypothesis, or conclude` : "distinct");
      seenSignatures.push({ finding_id: f.finding_id, claims: claimSig, tokens, numbers });
    }

    const anyFail = checks.some((c) => !c.ok && c.severity === "fail");
    const anyFlag = checks.some((c) => !c.ok && c.severity === "flag");
    verdicts.push({ finding_id: f.finding_id, verdict: anyFail ? "fail" : anyFlag ? "flag" : "pass", checks });
  }

  /* T5 — cross-finding contradictions on the same subject+metric. */
  for (const [key, list] of directionByKey) {
    for (let i = 0; i < list.length; i++) {
      for (let j = i + 1; j < list.length; j++) {
        const a = list[i];
        const b = list[j];
        const up = (op: string) => op === "gt" || op === "ge";
        if (near(a.value, b.value) && near(a.rhs, b.rhs) && up(a.op) !== up(b.op)) {
          contradictions++;
          for (const hit of [a, b]) {
            const v = verdicts.find((x) => x.finding_id === hit.finding_id);
            v?.checks.push({ check: "cross_finding_contradiction", ok: false, severity: "fail", detail: `conflicting directions on ${key}` });
            if (v) v.verdict = "fail";
          }
        }
      }
    }
  }

  return {
    findings: verdicts,
    summary: {
      total: verdicts.length,
      pass: verdicts.filter((v) => v.verdict === "pass").length,
      flag: verdicts.filter((v) => v.verdict === "flag").length,
      fail: verdicts.filter((v) => v.verdict === "fail").length,
      unsupported_numeric_claims: unsupported,
      association_mismatches: mismatches,
      contradictions,
      reversed_directions: reversed,
    },
  };
}
