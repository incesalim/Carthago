# Analyst V2 — agentic discovery over deterministic evidence

V2 replaces V1's predetermined analytical brain (fixed sections, binding story
gates, one-shot memo) with an investigation: a deterministic scout surfaces
what moved, a bounded research loop lets the model decide what to examine
next through typed read-only tools, findings come back as structured
machine-checkable claims, and a deterministic verifier — not the model —
decides what survives. V1 stays intact as the regression baseline and as an
evidence-pack generator.

**Governing principle:** deterministic evidence and verification; agentic
discovery and investigation.

**Status: evaluation phase.** Artifact-only, no D1 writes, no schedule, no
automatic publishing. Publishing integration requires the evaluation corpus
to pass and explicit human approval.

## Architecture

### Sector research input

The admin-only `/admin/signals` workspace collects the conditions previously displayed as monitoring flags
on the sector pages. The shared `web/app/lib/sector-signals/` collectors return
JSON-serializable observations with stable `sector:code` identities, numeric
facts and units, source/basis, observation dates, calculation conditions and
three evaluation states: active, clear and unavailable. A missing input is not
a clear condition. The page exports its filtered view; `GET /api/admin/sector-signals`
returns the complete current collection and explicitly names failed topics.
Both authorize the existing admin session before collecting any observations.
Responses are private and uncached. Signals are absent from public navigation
and the sitemap; `/signals` redirects to the protected workspace, and the former
public `/api/sector-signals` endpoint is removed.

These are research leads. An analyst must inspect sources and counterevidence
before incorporating a material finding into an article. This collection does
not invoke the analyst or publish prose. Its `latest-available` basis and
per-fact dates must not be treated as a historical V2 database snapshot; the
existing snapshot-based tool loop is unchanged.

```mermaid
flowchart TD
    S["R2 snapshots (audit + bulletin + analyst state)\n+ filing PDF per-page text"] --> B
    B["ANOMALY SCOUT (deterministic)\nper-row QoQ/YoY + own-history z-scores\ncontribution shares · sign flips · breakpoints\nreconciliation breaks · validation flags · V1 signals"] --> C["ranked candidates\n(leads, never conclusions)"]
    C --> P["COMMITTED PLAN\n2–5 leads, each naming where\ncounterparts would show\nclosing one requires a resolution"]
    P --> L
    subgraph L ["RESEARCH LOOP (bounded: turns · wall-clock · result size)"]
        M["model picks ONE action per turn\n(JSON protocol, no native function calling)"] -->|"tool / tools (≤4, concurrent)"| T["typed read-only tools\nfull statement matrices · row history\nmovement ranking · peers · reconciliations\nfiling text/pages · signals · commentary · macro"]
        T --> E["EvidenceRecord\nstable id · provenance · validation status\nnull ≠ zero warnings"]
        E --> M
        M -->|hypotheses| H["hypothesis ledger\nopen/supported/rejected/unresolved\n+ counterevidence ids + open questions"]
        H --> M
        M -->|finding| F["STRUCTURED finding\nclaims with subject/value/comparison/\nchange/derivation + evidence ids"]
        M -->|"abstain / conclude\n(blocked once while a lead is open)"| X["stop"]
    end
    F --> V{"DETERMINISTIC VERIFIER"}
    V -- pass/flag --> R["rendered summary\n(survivors only)"]
    V -- fail --> D["excluded, reasons named\n(artifacts keep everything)"]
```

## The tool contract

Nineteen tools with the analyst's base attached, sixteen without it
(`web/app/lib/analyst/v2/base.ts` and `tools.ts`), all read-only, all
parameter-bound, all allowlisted through the statement registry
(`registry.ts` — every table, column, row identity and reading caveat; the
corpus rules live with the data, not in prompt prose):

`list_available_data · get_validation_status · get_statement_rows ·
get_row_history · rank_statement_movements · compare_with_peers ·
compare_sector_move · get_context_registry ·
reconcile_statements · search_filing_text · get_source_page ·
list_note_tables · get_note_table ·
get_existing_signals · get_management_commentary ·
get_regulatory_or_macro_context`

**The base (2027-01-01).** `analyst-research.yml` builds [the analyst's base](ANALYST_BASE.md)
before the loop starts, and seven tools read it and the report tables under it:
`scan_measures` (138 ratios of the bank beside all others, the unusual ones first) ·
`compare_measure` (one ratio at every bank, sector-wide or not, the rule changes that bear on it, the inputs with pages) ·
`get_measure_history` · `explain_change` (a change split into parts that add up) ·
`list_report_tables` · `get_report_table` (any of the 172 tables) · `get_report_row_history`.
They replace `compare_with_peers`, `compare_sector_move`, `list_note_tables` and `get_note_table`, which
are offered only when the base is not there. The run opens with the scan, the year's profit bridge and the quarter's CET1 bridge
on file. Each figure carries its own verdict: doubtful ones are withheld, unconfirmed ones are marked.

**Footnote tables behind a verdict (2026-12-20).** `list_note_tables` /
`get_note_table` read the 26 graduated note lanes (deposit maturity, sector
loans, securities, derivatives, LCR/NSFR templates, risk weights, related
parties, NPL / stage movements, …) from the R2 snapshot
`state/analyst/bank_audit_tables.db.gz` (built by `build-analyst-tables.yml`,
attached as `notes`; absent = "unavailable", never an empty answer). Every
read goes through `note_table_status`, stamped per (lane, bank, period, kind)
by `scripts/analyst/validate_note_tables.py`: `verified` rows come back;
`arithmetic_only` rows come back with a warning the analyst must repeat (only
the note's own sums vouch); `contradicts`, `missing` and unvalidated tables
return no figures, only the reason — the detail is unknown and the prompt
(rule 0d) forbids estimating it. The lane name is an allowlist, so no table
name the model writes reaches SQL.

**Sector first (2026-12-20).** `compare_sector_move` sets the bank's change in
one metric (CET1, CAR, RWA, CET1 capital, NPL ratio, Stage 2 share, Stage 3
coverage, LCR, total assets; QoQ or YoY) beside every bank's change: how many
moved the same way, the fleet median and middle half, the bank's residual, and
`sector_wide` (≥70% of ≥8 reporters moved the bank's way) or `mixed`, with the
reading written by code, not the model. `get_context_registry` returns the
`data/context/turkiye_baglam.json` entries dated, effective or ending in the
quarter or the one before (so a 31 December forbearance end shows in Q1), plus
the regime in force; the entry point loads the file and an unloaded registry
reads as *unknown*, never as *no rule changed*. Both exist because the 2026Q1
V1 memos called a CET1 fall bank-specific while 32 of 36 banks' CET1 fell the
same quarter, when BDDK's fixed-FX RWA forbearance ended (`sector.ts`). The
loop computes the bank's sector-wide moves once, prints them in the briefing,
and the verifier holds every finding to them (check S1 below).

Every result is an **EvidenceRecord**: deterministic id (fnv1a over tool +
canonical args + snapshot id), snapshot/tables/bank/period/kind/source-pages
provenance, the partition's validation warnings, and missing-data warnings
(NULL is warned about, never zeroed). Identical calls dedupe to the same id.

The registry deliberately exposes what V1 curated away — most importantly the
complete `equity_change` matrix (all fourteen component columns per movement
row), plus OCI and cash flow whole.

## The findings model

Everything verifiable is a **Claim**:

```
{ claim_id, claim_kind: value|comparison|change|reconciliation,
  subject: { bank, period, kind, statement?, row?, metric? },
  value?, unit?,
  comparison?: { op, rhs_value },
  change?: { from_period, from_value, to_value, delta },
  derivation?: { formula, inputs[] },
  evidence_ids[] }
```

A **Finding** carries claims plus: classification (`observed_fact` /
`interpretation` / `scenario`), thesis (numbers there must trace to claims or
cited evidence), materiality rationale, confidence, counterevidence
considered, caveats, missing data, source pages. Claimless findings are
rejected at emission time — unverifiable prose never enters the pipeline.

## The verifier

Deterministic, per finding (`verifier.ts`):

| Check | Catches |
|---|---|
| evidence resolution | citing ids that don't exist |
| entity/kind association | a number that belongs to another bank/basis |
| period association (single-period tools) | a 2026Q1 value asserted on a 2025Q1 row |
| value-in-evidence | any number not present in the cited evidence |
| comparison direction | "3.22% is higher than 3.49%" |
| comparison rhs-in-evidence | a fabricated comparator |
| change arithmetic | from + delta ≠ to |
| derivation inputs | computed figures with unevidenced inputs |
| thesis number tracing | prose numbers with no claim behind them |
| causal-language policy | "because/driven by" without a reconciliation or derivation claim (fails an observed_fact) |
| forecast policy | forward-looking language outside a labelled scenario; scenarios need disclosed assumptions |
| failed-partition caveat | using a validation-failing partition without saying so |
| cross-finding contradiction | two findings asserting opposite directions on the same subject |
| sector first (S1) | a finding on a metric the bank moved *with* the fleet that cites no `compare_sector_move` for it, or no `get_context_registry` when the registry holds a rule change bearing on it in the window |
| sector first (S2) | the same over the base's 138 ratios: a finding on a ratio that moved with most banks must cite `compare_measure` for it |
| own row | a number that is in the cited evidence, but under another bank, quarter or ratio |

All sixteen are pinned by regression tests, including the five error classes
the V1 guard provably passed. Verdicts: pass / flag / fail; the renderer
prints survivors only; the UI's strongest permitted wording is **"automated
checks passed"** — the verifier proves structure and association, not truth.

## The loop

JSON action protocol — one object per turn: `plan` / `tool` / `tools` /
`hypotheses` / `finding` / `abstain` / `conclude`. Lenient balanced-brace extraction (no
provider function-calling assumed); a protocol violation gets one repair
message and costs the turn; three consecutive violations abort into
abstention. A plan re-committed unchanged with no tool call in between gets a "PLAN UNCHANGED" nudge
naming a concrete next call; three unchanged in a row abort (`plan_stall`) —
each turn is stateless at temperature 0, so an unchanged plan is a fixed
point (GARAN 2026Q3, 2026-12-20: 27 identical plans, no tool call). Budgets: 32 turns, 14 minutes wall-clock, 9KB per rendered
result, ≤3 findings, 4 tool calls per turn. **Abstention is a first-class
success** — "ordinary quarter, here is what was checked."

Seven mechanisms exist because a five-round measured arc on the Albaraka
acceptance case (2026-08-04) showed each one's absence failing in a specific
way — the last two were added 2026-08-17 against the same measured record:

- **The case file.** Every delivered evidence record stays visible in the
  prompt (compact rendering, oldest non-seed entries evicted to a stub;
  re-calling after eviction re-delivers). A last-result-only loop was
  measured driving the model to re-fetch one table 16 turns straight —
  it re-asked because the data had genuinely left its context. The budget is
  **150KB** (`DIGEST_BUDGET`), sized so a full 32-turn run never evicts in
  practice: at the original 45KB, 8KB pages overflowed the file mid-run and
  the model spent 9 turns re-delivering its own evicted evidence (measured,
  round 6). 150KB ≈ 40k tokens still fits the smallest fallback model's
  context with headroom.
- **Tablified results.** Row arrays render as pipe-tables (`∅` = null =
  not-disclosed, one nesting level flattened), so a 14-column equity matrix
  that overflowed the old window as verbose JSON now arrives whole. Stored
  evidence stays lossless JSON; only the model's view is compressed.
- **One question, one id.** Declared arg defaults (`period_type=current`)
  are materialized before the evidence id is hashed — omitted-vs-explicit
  spellings of the same query no longer mint two ids.
- **Emission-time verification.** Every finding runs through the full
  deterministic verifier the moment it is emitted; a failing finding bounces
  back with its named checks and ONE repair chance (global cap 4 bounces).
  Measured: a finding carrying right numbers with a wrong evidence pointer —
  dead at publication in round 1 — becomes a one-turn fix.
- **Breadth pressure.** The method prompt teaches counterpart-fingerprint
  doctrine (a real event marks more than one statement; a number with no
  counterpart trail is more likely an artifact than a story), and six
  consecutive probes of one area append a nudge — measured round 4 spending
  8 straight turns on a single line's filing-text trail.
- **A committed plan, separate from the hypothesis ledger** (`plan`, ≤8 leads).
  The first action is 2–5 leads drawn from the scout, each naming the statements
  where its counterparts would show; the plan is rendered every turn with, per
  open lead, which of its own named statements are still unread. Chosen up front
  the leads compete on materiality; chosen one query at a time, whatever was just
  read always looks like the most interesting thing. Two rules carry it: closing
  a lead needs a resolution (one closed without it is **re-opened**, not
  rejected — the rest of the plan is still good), and **both exits are gated
  once** while a lead is open, `abstain` as well as `conclude`, since gating only
  one leaves the other as the way around. A lead is work, not a claim: an open
  lead never examined is unfinished work, which is a different record from an
  unresolved hypothesis. The gate fires once per run by design — an agent that
  cannot leave is worse than one that leaves early.
- **Parallel tool calls** (`tools`, ≤4 per turn, run concurrently, all landing
  on file together). The prompt asks for a counterpart sweep across statements,
  but a strictly-one-call-per-turn protocol priced that sweep at four of the
  thirty-two turns — the harness was charging for the method it taught. Per-call
  failure is isolated and identical calls inside a batch are deduped before
  dispatch. ⚠️ The tradeoff is real and unmeasured: turn budget × batch size is
  the new worst case for the case file, and `DIGEST_BUDGET` was sized when that
  product was 32, so a hard-batching run can now evict where it never did.
  Eviction degrades gracefully but costs turns — the thing this buys. Raise the
  cap only against an eval run.

The hypothesis ledger (id, statement, status, materiality, confidence,
supporting/counter evidence ids, open questions) is the model's to maintain
and is persisted whole.

Model chain: `gpt-5.6-luna-pro` (paid, 1.05M context, $0.10/M in) →
`deepseek-v4-flash` (paid, pinned DeepInfra→Cohere, seeded) → the free OSS
chain; nemotron excluded (measured reasoning-leak). `lead_model` on the
workflow moves another member to the front.

> Luna-pro leads this loop again since 2026-12-20. From 2026-08-17 deepseek-flash
> led every lane; on GARAN 2026Q3 consolidated it produced 0 findings in 4 trials
> (re-sent an unchanged plan, never closed a lead), while one luna-pro run closed
> all 4 leads with 2 verified findings (run 50625346703). The loop is budgeted in
> turns, so the lead model sets the discovery ceiling. Other lanes keep
> deepseek-flash.

## Artifacts (per run of `analyst-research.yml`)

```
scout_<B>_<P>_<K>.json            ranked candidates + suppressed count
evidence_<B>_<P>_<K>.jsonl        every evidence record, full provenance
research_trace_<B>_<P>_<K>.jsonl  every turn: action, result id, errors
plan_<B>_<P>_<K>.json             the committed leads, closed with reasons or left open
hypotheses_<B>_<P>_<K>.json       the final ledger
findings_<B>_<P>_<K>.json         structured findings as emitted
verification_<B>_<P>_<K>.json     per-finding checks and verdicts
analyst_summary_<B>_<P>_<K>.md    rendered survivors (+ named failures)
run_metrics_<B>_<P>_<K>.json      turns, tool calls, protocol errors, duration, model
```

## Evaluation

The corpus lives in `data/analyst_eval/cases.json` — real cases with expected
findings, acceptable alternatives, forbidden claims, required evidence kinds
and known limitations; `scripts/analyst/eval_research.py` scores a run's
artifacts against a case. Metrics: unsupported-claim rate,
entity/period/kind mismatch rate, evidence resolution rate, material-story
precision/recall, correct-abstention rate, contradiction rate, cost/runtime,
stability across repeats.

Minimum bar before any publishing integration: zero unsupported numerical
claims, zero association mismatches, every factual claim resolving to
evidence, no unlabelled forecasts, no failed-partition use without a warning
— and human approval per finding until the corpus demonstrates dependable
performance.

## Operating procedure

```
gh workflow run analyst-research.yml -f banks=ALBRK -f period=2025Q1 -f kind=unconsolidated
gh workflow run analyst-research.yml -f banks=TEB -f period=2025Q2 -f scout_only=true
```

Locally, `npx tsx web/scripts/analyst-research.ts --bank X --period Y --scout`
runs everything except the LLM loop and the filing-text tools (R2 creds and
LLM keys are CI secrets).

## Known limitations

- The verifier proves **structure, association and arithmetic** — not
  semantics. A wrong word about a right number inside the thesis can pass;
  the claim schema shrinks that surface, it does not eliminate it.
- The discovery ceiling moved with each measured harness fix, and the
  acceptance case now **passes**: on the seventh Albaraka run the agent
  found the free-provision story cold — the ₺7.0bn reversal, the stock
  drawdown, the auditor's qualified conclusion as its basis, the profit
  impact — as verified PASS findings with zero unsupported claims, claims
  spanning four lanes. The chastening lesson stands with it: six of the
  seven rounds failed because the HARNESS starved the model (truncated
  tables, a memoryless loop, duplicate evidence ids, boolean queries
  silently matching nothing, pages clipped to 1,400 chars, a case file
  that evicted mid-run) — diagnose from run artifacts before concluding a
  model can't do something. Still beyond reach: the multi-statement sukuk
  reclassification narrative (equity exit → subordinated arrival → capital
  mix shift); its evidence gets touched, the synthesis doesn't fire. The
  publication bar, not the discovery bar, gates any publishing integration.
- Equity-matrix boundary detection (opening/closing rows) is heuristic where
  filers template-shift labels; the reconciliation tool reports its method
  and the researcher is instructed to trust arithmetic over labels.
- `search_filing_text`/`get_source_page` need the per-run PDF pre-extract;
  absent it they degrade to a stated warning, never a silent gap.
- Peer stage comparisons still carry the stage-definition caveat except where
  both banks' disclosed thresholds are held (24/38 banks).
