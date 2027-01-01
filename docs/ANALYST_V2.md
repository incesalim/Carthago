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

Twenty tools with the analyst's base attached, sixteen without it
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
before the loop starts, and eight tools read it and the report tables under it:
`get_topics` (the quarter's topics, ranked, with the effect behind each) ·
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

## The topics of the quarter

Which story a note led with used to depend on the run: one Albaraka 2026Q3 run left out the fall of the margin from 4.51% to 1.62%. Since 2027-01-01 the base
ranks the quarter's [topics](ANALYST_BASE.md#topics-of-the-quarter) by their effect on return on equity and on the CET1 ratio, and the loop is bound to them:

- Every topic marked `must` (at most three) is a lead from the first turn, with its comparison and its bridge on file. A plan cannot drop it.
- It ends as a finding with that `topic_id` or as a lead closed with a reason. The exit is refused three times while one is open. What stays open is on record in `agenda_<tag>.json`: `written`, `set_aside`, `failed_checks` or `unanswered`.
- One finding per topic, and findings are printed in the order of the effect, whatever order they were written in. One more may be the analyst's own discovery.
- The verifier checks that a finding filed under a topic speaks about it and cites its ratio or bridge.

## The quarter around the bank

Since 2027-01-01 two records are on file from the first turn of every run, because no measured run had asked for the first one by itself:

- **Macro backdrop** (`get_regulatory_or_macro_context`): policy rate, CBRT funding cost, TL deposit rate, commercial and consumer loan rates, yearly CPI and USD/TRY, each at the quarter's end and as its average, against a quarter and a year before. Before, it held three figures at the quarter's end, without their change.
- **Context registry** (`get_context_registry`): the policy regime in force at the quarter's end, and the rule changes and shocks of the window (85 dated events). `compare_measure` also attaches the ones that bear on its ratio.

The analyst names the backdrop where it bears on a topic, as a reading and not as a cause. How much a rate move should have moved each bank's margin is not computed yet; that belongs to the forward-looking stage.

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
| thesis number tracing | prose numbers with no claim behind them; "33.33 billion TL" is read as the amount it stands for, to the precision it was written with |
| direction of words | "fell from 1.62 to 4.51" |
| answers its topic | a finding filed under a topic it does not speak about |
| causal-language policy | "because/driven by" without a reconciliation or derivation claim (fails an observed_fact) |
| forecast policy | forward-looking language outside a labelled scenario; scenarios need disclosed assumptions |
| failed-partition caveat | using a validation-failing partition without saying so |
| cross-finding contradiction | two findings asserting opposite directions on the same subject |
| sector first (S1) | a finding on a metric the bank moved *with* the fleet that cites no `compare_sector_move` for it, or no `get_context_registry` when the registry holds a rule change bearing on it in the window |
| sector first (S2) | the same over the base's 138 ratios: a finding on a ratio that moved with most banks must cite `compare_measure` for it |
| own row | a number that is in the cited evidence, but under another bank, quarter or ratio |

All eighteen are pinned by regression tests, including the five error classes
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
result, ≤3 findings (one more than the topics that must be answered, if that is more), 4 tool calls per turn. **Abstention is a first-class
success** — "ordinary quarter, here is what was checked."

Seven mechanisms exist because a five-round measured arc on the Albaraka
acceptance case (2026-08-04) showed each one's absence failing in a specific
way — the last two were added 2026-08-17 against the same measured record:

- **The case file.** Every delivered evidence record stays visible in the
  prompt (compact rendering, oldest non-seed entries evicted to a stub;
  re-calling after eviction re-delivers). A last-result-only loop was
  measured driving the model to re-fetch one table 16 turns straight —
  it re-asked because the data had genuinely left its context. The budget is
  **200KB** (`DIGEST_BUDGET`; 45KB, then 150KB before), sized so a full run never
  evicts in practice: at 45KB the model spent 9 turns re-delivering its own
  evicted evidence (measured, round 6), and an eviction also rewrites the cached
  part of the prompt, which is billed in full again.
- **Tablified results.** Row arrays render as pipe-tables (`∅` = null =
  not-disclosed, one nesting level flattened), so a 14-column equity matrix
  that overflowed the old window as verbose JSON now arrives whole. Stored
  evidence stays lossless JSON; only the model's view is compressed.
- **One question, one id.** Declared arg defaults (`period_type=current`)
  are materialized before the evidence id is hashed — omitted-vs-explicit
  spellings of the same query no longer mint two ids.
- **Emission-time verification.** Every finding runs through the full
  deterministic verifier the moment it is emitted; a failing finding bounces
  back with its named checks, and where the missing number does stand. Four versions of one story, then it is given up, on record.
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

Model chain: `gpt-5.6-luna-pro` (paid, 1.05M context, $0.20/M in, $1.20/M out on 2027-01-01) →
`deepseek-v4-flash` (paid, pinned DeepInfra→Cohere, seeded) → the free OSS
chain; nemotron excluded (measured reasoning-leak). `lead_model` on the
workflow moves another member to the front.

> Luna-pro leads this loop again since 2026-12-20. From 2026-08-17 deepseek-flash
> led every lane; on GARAN 2026Q3 consolidated it produced 0 findings in 4 trials
> (re-sent an unchanged plan, never closed a lead), while one luna-pro run closed
> all 4 leads with 2 verified findings (run 50625346703). The loop is budgeted in
> turns, so the lead model sets the discovery ceiling. Other lanes keep
> deepseek-flash.

## What a run leaves behind, and who can read it

The repository is public, so its job logs and artifacts are too. Everything a run finds is packed, encrypted for the public certificate
`data/analyst_eval/reader.pem` and only then uploaded (`research.sealed`) and printed into the log (`scripts/analyst/seal.py`). The log itself shows counts: turns, model use and
cost, topics answered, cases passed. The private key is not in the repository and not a secret of it; whoever holds it opens a saved log with

```
python scripts/analyst/seal.py --open job.log --key reader.key --out folder
```

A lost key means a new pair: replace the certificate, and older packs stay closed. Inside the pack, per run (`run1/`, `run2/` …):

```
agenda_<B>_<P>_<K>.json           the topics that had to be answered and what became of each
scout_<B>_<P>_<K>.json            ranked candidates + suppressed count
evidence_<B>_<P>_<K>.jsonl        every evidence record, full provenance
research_trace_<B>_<P>_<K>.jsonl  every turn: action, result id, errors
plan_<B>_<P>_<K>.json             the committed leads, closed with reasons or left open
hypotheses_<B>_<P>_<K>.json       the final ledger
findings_<B>_<P>_<K>.json         structured findings as emitted
verification_<B>_<P>_<K>.json     per-finding checks and verdicts
analyst_summary_<B>_<P>_<K>.md    rendered survivors (+ named failures)
run_metrics_<B>_<P>_<K>.json      turns, tool calls, duration, tokens and cost as the provider reports them
log_<B>_<P>_<K>.txt               the step-by-step account
score.json                        an evaluation case's score, all runs
```

## Evaluation

`data/analyst_eval/cases.json` holds twenty real cases: 12 banks' quarters added on 2027-01-01 to the first eight. What each expects was read from the production tables
(income statement, stages, capital), not from the ranking under test, otherwise the ranking would be marking its own work. A case names `expected_topics` (one of each group must be answered),
words that must or must not appear, and whether an abstention is right; one case is a quarter without a large topic.

`scripts/analyst/eval_research.py` scores every run of a case and then the runs against each other. The bar for the first stage:

- no number without support, no wrong bank, quarter or basis, no wrong direction among the verified findings,
- every topic of the quarter answered or set aside with a reason, and the expected ones written,
- the same first topic in all three runs of a case.

These are bars for evaluation. Nothing is published without human approval, whatever the score.

**Measured so far (2027-01-01).** The ranking alone, without a model: in 20 of 20 cases the expected topics are among those that must be answered, and the quiet quarter has none.
This says less than it sounds: the hand that wrote the ranking chose the cases, all of them large known events, and it says nothing about what the ranking does not look for. Read side by side with seven reports the same day, the analyst had seen 21 of 68 findings ([ANALYST_WATCH.md](ANALYST_WATCH.md)).
With the model, one case (ALBRK 2026Q3) was run before and after the repairs below; the twenty cases three times each have **not** been run, because of their cost:

| ALBRK 2026Q3 | Turns | Topics written | Tokens in | Cost |
|---|---|---|---|---|
| Before | 32, budget spent | 2 of 3 | 4.40 mn | $0.63 |
| After | 11, concluded | 3 of 3 | 1.22 mn | $0.14 |

Most turns had gone into findings rejected for being written the way the prompt asks: "332 million TL" was looked up as the number 332. The verifier now reads the amount,
says where a missing number stands, completes an evidence id copied without its last character, and gives a story up after four versions.

## What it costs

Every run records tokens and cost as the provider reports them. Nothing calls a model unless the run names an amount (`max_usd`, or `ANALYST_MAX_USD` locally); the loop stops before the call that could
cross it (`spending_cap`), and a call without a reported cost counts at list price. The credit is a person's money: **ask before a run with a model**. The base, the ranking of topics and the scout cost nothing.

## Operating procedure

```
gh workflow run analyst-research.yml -f banks=ALBRK -f period=2025Q1 -f kind=unconsolidated                 # no model
gh workflow run analyst-research.yml -f banks=ALBRK -f period=2025Q1 -f kind=unconsolidated -f max_usd=0.3  # with the model
gh workflow run analyst-research.yml -f cases=albrk_margin_fall -f max_usd=0.3   # one evaluation case
gh workflow run analyst-research.yml -f cases=all -f repeat=1 -f max_usd=4       # every case once
gh workflow run analyst-research.yml -f base_only=true                          # the base alone
gh workflow run analyst-research.yml -f base_only=true -f roots=true -f period=2026Q3   # causes and odd rows, every bank, no model
```

Each bank or case is a job of its own, six at a time. Locally, `npx tsx web/scripts/analyst-research.ts --bank X --period Y --scout`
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
