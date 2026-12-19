# Regulation tab — scheduled follow-ups & operational notes

_Last updated: 2026-12-13_

## FIXED (H): a status fact passed on someone else's word (2026-12-19)

The first bilingual briefing said "One-week repo auctions were resumed on
August 23, 2026" (DUY2026-35), although DUY2026-51 suspended them again on
2026-11-26, and still scored 100%. `repo_suspended` was matched on a keyword
alone, so "the easing cycle was **paused**" in the policy-rate bullet satisfied
it, and a status fact had no stale form, so nothing stripped the resumed
claim. **Fix:** the status word must share a line with "repo auction(s)"
(`all_keywords`; "repo auction rate" is the policy rate and does not count),
and a line asserting the opposite status without the current one is stale
(`stale_all_keywords`), stripped like a superseded number. A transition naming
both statuses stays.

## FIXED (G): the gate froze the page for seven weeks (2026-11-01 → 2026-12-13)

**Symptom.** `summarize-regulations.yml` failed every Sunday from 2026-11-01
to 2026-12-13 at the publication gate, so `/regulation`'s "What changed" kept
the 2026-10-25 briefing: SME cap 5% (5.5% since 2026-11-11), consumer caps 3%
(3.5%), "repo auctions active" (suspended again 2026-11-26) — on the same page
whose parsed caps table already showed the new values. Three causes, none of
them the model:

1. **The fact checklist never moved.** `FACTS` held the hand-verified values
   of 2026-08-16. After the 2026-10-22 cut and the 2026-11-11 cap changes a
   correct briefing scored 46%. Worse, the repair gates used the frozen list:
   the 2026-11-01 run stripped the correct "5% for SME loans" bullet as
   superseded and its pointed retry restored 4.5%. **Fix:**
   `briefing_facts.refresh_facts()` re-derives the corridor, the six loan caps
   and the repo-auction status from the feed on every run (generator and
   checker alike); RR facts keep the hand values.
2. **A fixed 330-day feed window.** ANO2025-59 (2 December 2025) aged out on
   2026-11-01, taking the precious-metal and other-FX-liability reserve ratios
   with it; the FX loan cap (31 January 2026) would have followed on
   2026-12-28. **Fix:** `feed_window_days()` reaches back to 1 November of the
   year before the baseline year (floor 330 days) until the next baseline is
   pinned.
3. **The empty-draft fallback carried a bad section forever.** TL Deposit
   Share came back empty from the model every week since 2026-09-27 (no
   TL-share release in the feed since 2025), so four figure-less bullets citing
   ANO2025-59 — an FX reserve-requirement release that says nothing about TL
   share — were re-published each week until their citation aged out and the
   citation gate failed the briefing. **Fix:** TL Deposit Share and Other
   Regulatory Actions are optional (`OPTIONAL_SECTIONS`): an empty draft leaves
   them out. Mandatory sections still fall back to last week, but only bullets
   whose citations resolve in this week's feed and assert no superseded value
   (`carry_over()`).

**Still manual:** the 2027 baseline. TCMB publishes "Monetary Policy for 2027"
in late December; dispatch this workflow with `baseline_url`/`baseline_year`
once it is out.

## FIXED (E): the fact checklist could see a bad briefing but not stop it

**Status:** fixed 2026-08-16, found because the owner said the snapshot "doesn't
work properly" the same morning the weekly run scored **69% (9/13)** — stored,
pushed, and live on `/regulation`, with a Telegram alert as the only trace.

**What the 69% actually was.** Of the four flagged facts, two were CHECKER
bugs and two were real briefing defects — worth separating, because fixing the
wrong half would have "improved" the score without touching the page:

- `loan_sme` MISSING — **checker bug**: the live bullet says "loans extended
  to **SMEs** is 4.5%", and `\bSME\b` cannot match the plural. → `\bSMEs?\b`.
- `loan_fx` CONTRADICTED — **checker bug**: the "superseded 1" it found was
  *"up to **1** month"* inside an RR bullet that mentions "foreign currency".
  The keyword now binds FX to *loans*, like `briefing_validate`'s subject.
- `loan_overdraft` CONTRADICTED — **real**: January's *"limit of 2% has been
  introduced"* printed beside May's *"1%, down from 2%"*.
- `repo_suspended` MISSING — **real**: no bullet mentioned the one-week repo
  auction suspension (in force since 2026-03-01 — it is why `/rates` shows
  effective funding at 40% against a 37% policy rate), while bullet 1 called
  the repo rate "the main policy instrument".

**Why the in-run gate missed the overdraft pair:** `find_contradictions`
compared RAW value sets, and the transition bullet ({1,2}) *intersects* the
stale-bare bullet ({2}) — intersection read as agreement. It now strips each
bullet's own "down from X" values first and compares CURRENT values, so that
pair is the conflict a reader experiences.

**Why the regeneration retry could never help:** the calls run at temperature
0 with a fixed seed, so resending the identical prompt returns the identical
draft. Every regeneration now carries an addendum naming what was wrong.

**Shipped, end to end:**

1. The checklist moved to `src/news/briefing_facts.py` (the CLI
   `scripts/check_briefing_facts.py` imports it) so generator and checker
   share one instrument.
2. The generator gates on it per section: bullets asserting a superseded
   value without the current one are **stripped deterministically** (the
   checklist knows both values — no model involved), and omitted facts get
   **one pointed retry** whose addendum names the rule and its source but
   NEVER the value, so the checklist keeps measuring extraction, not echo.
   The pre-store score prints in the run log.
3. `check_briefing_facts.py --fail-under 0.75` became a **publication gate**
   in the workflow: a briefing under 75% is not pushed to D1 and not
   snapshotted to R2 — the page keeps last week's verified text, the run goes
   red, the alert names the facts. Stale-and-right beats fresh-and-wrong,
   now enforced rather than aspired to.

**Regression fixtures:** the 2026-08-16 production bullets, verbatim, in
`tests/test_briefing_facts.py` + `tests/test_briefing_validate.py` — including
the checker's own two false verdicts, pinned so neither can return.

## FIXED (F): citations were decorative — the model could cite anything

**Status:** fixed 2026-08-16, same afternoon as (E). The repaired 13/13
briefing attributed the policy corridor (37% / 40% / 35.5%) to the same-day
**Türkiye–Syria deposit-agreement release** — whose body contains no
percentage at all — while `ANO2026-28`, the actual Press Release on Interest
Rates, sat one id away. Right figures, wrong instrument, wrong date chip:
`buildChangelog` keys each bullet's date and link on its cited id, and
nothing verified the id states the figure.

**Shipped:** `src/news/briefing_citations.py`. Deterministic and
precision-first: a citation survives only if its body states every percentage
the bullet asserts as current (the bullet's own "down from X" values
excluded; matched numerically in `4%` / `37 percent` form — calibrated
against the production D1 bodies of ANO2026-21/-06/-28/-31). Repair is
strip-then-ask, never auto-repoint (picking "the newest release containing
40%" would re-derive supersession by content — the mechanism behind the
reverted supersession note): unsupported and hallucinated ids are stripped, a
figure-bearing bullet left uncited gets ONE re-citation retry, and if that
fails it is dropped — the page refuses uncited bullets anyway, and a figure
nobody can check must not ship. `check_briefing_facts.py` audits the stored
briefing against the same feed (`fetch_feed_items`, shared) and **any
miscited bullet fails the publication gate** like a missing section. Bullets
without percentages are only checked for the id existing: subject-matching
prose against 8,000-char bodies is the false-positive machine this lane
already rejected twice.

## FIXED (A): the weekly briefing was running with **no baseline**

**Status:** fixed 2026-07-19. Kept here because the *shape* of this bug —
shipped code path, un-shipped data pin, silent degradation — is the reusable
lesson.

**The fix, as shipped:**

1. `summarize-regulations.yml` gained optional `baseline_url` / `baseline_year`
   dispatch inputs, and runs `ingest_policy_baseline.py` **between** the R2
   snapshot pull and the snapshot upload. That placement is the whole point (see
   the trap below). Re-running with the same PDF is a content-hash no-op.
2. `summarize_regulations.py --require-baseline` (passed by the weekly run) now
   **fails** instead of generating an ungrounded briefing.
3. The workflow gained the standard Telegram failure alert; it previously had
   none, which is the other half of why this stayed invisible.

**Annual procedure** (TCMB publishes in late December): dispatch
`summarize-regulations.yml` with `baseline_year=YYYY` and `baseline_url` set to
the *Monetary Policy for YYYY* PDF. 2026's pin:
`https://www.tcmb.gov.tr/wps/wcm/connect/c2ac62b6-3112-4f33-a6ad-3817defff0be/December28.pdf?MOD=AJPERES&CACHEID=ROOTWORKSPACE-c2ac62b6-3112-4f33-a6ad-3817defff0be-pJACiUd`

**Measured effect** on the same 87-item feed: context ~32k → ~44.6k tokens, and
26 → **30** bullets across the five sections (an earlier attempt produced 32 —
run-to-run LLM variance, so read the direction, not the digit). The gains landed
where theory said they would: the *cumulative* regimes, whose rules are in force
but were not re-announced during the window — **TL Deposit Share 1 → 3**, **Loan
Growth Caps 5 → 7**. The newsy sections (Monetary Policy Stance, Other Actions)
barely moved, which is the expected signature: they were already well served by
the feed alone.

Live in D1 as of `generated_at 2026-07-19T19:31:17Z`.

### What actually went wrong (keep this)

**Status when found:** live degradation since **2026-05-29** — the day the
feature landed (5e8a2b3). Not a regression: the baseline was **never once**
populated in production. Verified across every run from 2026-05-29 to
2026-07-19, all logging:

```
[briefing] WARNING: no baseline — run scripts/ingest_policy_baseline.py
```

**The trap that made it stick:** `ingest_policy_baseline.py` writes to the local
staging DB, but the briefing reads the **R2 snapshot**, and only
`summarize-regulations.yml` pulls that snapshot and uploads it back. So the
documented command — run locally, exactly as the docstring showed — produced a
database nothing in production ever read. It looked done and wasn't.

**Why nobody noticed for seven weeks:** the run warned and carried on, and an
ungrounded briefing still reads plausibly — it is only missing rules that were
never re-announced, which is invisible unless you know what should be there. A
warning nobody is paged for is not a guard.

**Found** while benchmarking DeepSeek on this task — an unrelated errand; see
[knowledge/openrouter-deepseek-eval-2026-07-19.md](knowledge/openrouter-deepseek-eval-2026-07-19.md).

## FIXED (C): the briefing quoted a decision log as current policy

**Status:** fixed 2026-07-20. Full account:
[knowledge/regulation-consistency-plan-2026-07-20.md](knowledge/regulation-consistency-plan-2026-07-20.md) §5.

`Annex 1: Monetary Policy Decisions Made in YYYY` of the TCMB annual document is a
**dated changelog** — its Table 5 records the FX loan limit falling 1.5% → 1% →
0.5% across three separate entries. The context introduced the whole document as
*"annex tables list every rule in force"*, so the model transcribed log rows as
policy and the briefing printed **three generations of the same cap at once**
(SME at 2.5% monthly, at 5%, and at 4.5%). The model was following instructions.

**Shipped:** `split_baseline()` separates Annex 1 into a clearly-labelled
`DECISION HISTORY (NOT CURRENT)` block; the prompt gains a one-value-per-rule
rule; `temperature 0` + a fixed `BRIEFING_SEED`; `PROMPT_VERSION` → v14.

**Measured** (`scripts/check_briefing_facts.py`, 3 runs each on the read-only
bench): fact score went from a **46–77% swing** across six stored briefings to a
flat **85 / 85 / 85%**.

⚠️ **Two traps recorded for whoever works here next.**
1. A fact checklist that asks only *"is the correct number present?"* scores the
   broken briefing **92%**. The defect is contradiction, so the superseded value
   must be scored too — **per bullet**, or "reduced from 4% to 3%" false-positives.
2. **MPC Meeting Summaries are not noise.** They were slated for exclusion as
   commentary; they are currently the only carrier of the correct loan caps,
   because the macroprudential release that published them was truncated. Any
   future item-classifier must treat them as a source.

## FIXED (D): stored news bodies were frozen without their tables

**Status:** fixed 2026-07-20 (TCMB); BDDK refreshed the same day.

`fetch_body` gained table extraction on 2026-05-29 (`a09caf9`), but
`_backfill_bodies` only selects rows that are `NULL` or under 30 chars — a body
that is **present but truncated is never re-fetched**. Every TCMB item scraped
before that date kept a table-less body, so `ANO2026-21` held 342 chars ending at
the heading `Growth Limits (For Eight Weeks)` while the live page carried the
five-row table beneath it. Nothing ever failed.

**Shipped:** `refresh-news-daily.yml` gains `refresh_bodies` + `body_source`
inputs (the `--refresh-bodies` flag existed and had no way to be run), an R2
backup of all 717 bodies before the first overwrite, and a shrink guard in
`update_body`. TCMB run: 264 re-fetched, 0 failures, **tables in D1 2 → 59**.

**Prevention:** `scripts/check_body_freshness.py` runs daily in `healthcheck.yml`
— it samples the newest items, re-extracts with current code, and alerts when a
live page yields materially more than we hold. This is the check that would have
surfaced the bug in May rather than two months later.

## Scheduled follow-up (B): add BDDK Tebliğ source for CAR + Credit Card rules

**Status:** scheduled / not started.

**Why:** The `/regulation` "Current Regulatory Snapshot" (generated by
`scripts/summarize_regulations.py`, per-category architecture) currently
**skips** two BBVA-style sections — **"Regulations for CARs"** and
**"Regulations on Credit Cards"** — via the constant `UNSOURCED_CATEGORIES`
in `scripts/summarize_regulations.py`.

They are skipped because their rules are **not in any feed we scrape**:
- Our news scrapers cover TCMB press releases (`src/news/sources/tcmb.py`) and
  BDDK Duyuru announcements (`src/news/sources/bddk.py`).
- Capital-Adequacy forbearances / risk-weights and **post-2023** credit-card
  maximum-interest-rate / limit rules are published in **BDDK Tebliğ /
  Resmî Gazete**, which we do not ingest.
- When forced to produce those sections, the LLM leaked reserve-requirement
  rules into CARs or fabricated credit-card tier tables. Skipping is the honest
  interim behaviour.

**Goal:** add a source for that data so both sections can be re-enabled with
real, source-cited content.

**Suggested approach:**
1. Find the authoritative source:
   - Credit-card max interest rates: TCMB publishes the periodic card rate
     table (`tcmb.gov.tr`, "azami faiz oranları"); also BDDK Tebliğ.
   - CAR: BDDK capital-adequacy communiqués (sermaye yeterliliği), incl. the
     FX-rate-fixing forbearances and HTC&S treatment.
2. Add a scraper mirroring `src/news/sources/` (body extraction via
   `src/news/_htmltext.extract_body`), **or** extend the baseline ingestion
   (`scripts/ingest_policy_baseline.py`) to also pin these documents.
3. Ensure the extracted rules reach the summarizer context (as feed
   `news_items` or as additional baseline content).
4. Re-enable: remove the two names from `UNSOURCED_CATEGORIES` (or run with
   `--include-unsourced`), regenerate via the `summarize-regulations.yml`
   workflow, and verify on the live page that the sections show real,
   source-cited rules — not leaked RR rules or invented numbers.

**Validate against:** BBVA Research's "Monetary stance … macro-prudential
measures" page — `data/external_reports/Turkiye_Banking_Sector_Outlook_April26.pdf`
(page 4) — which has the correct current CAR + Credit Card content.

**Testing note:** the briefing LLM (Kimi) runs only in CI via
`.github/workflows/summarize-regulations.yml` (`KIMI_API_TOKEN` secret); there
is **no local key**, so test by dispatching that workflow and inspecting the
`regulation_briefings` row in D1 / the live page.

---

## Operational notes (current design)

### Cadence / automation
| Pipeline | Workflow | Schedule |
|---|---|---|
| Raw feed (scrape TCMB/BDDK + bodies) | `refresh-news-daily.yml` | Daily, 04:00 UTC |
| Snapshot summary | `summarize-regulations.yml` | Weekly, Sun 06:00 UTC |

- The summary **skips regeneration when its inputs are unchanged** (hash of
  feed items + baseline + `PROMPT_VERSION`, stored in the local-only
  `briefing_input_state` table). Quiet weeks = no Kimi calls.
- Force a run with `python scripts/summarize_regulations.py --force` or by
  bumping `PROMPT_VERSION` (which busts the hash).

### Yearly manual step — re-pin the annual baseline
The snapshot is grounded on TCMB's annual **"Monetary Policy for YYYY"** PDF
(its annex tables = the regime at year start). Auto-discovery isn't reliable
(the doc isn't in any scrapable feed/index), so each **December** when TCMB
publishes the new year's document, run:

```
python scripts/ingest_policy_baseline.py --year <YYYY> --url "<PDF URL>"
# then re-upload the R2 snapshot, or let the next pipeline run carry it
python scripts/ingest_policy_baseline.py --list   # verify
```

Idempotent (skips if the content hash is unchanged). The 2026 baseline is
already ingested.

### Where things live
- Summarizer: `scripts/summarize_regulations.py` (per-category calls, grounded
  on baseline, `UNSOURCED_CATEGORIES` gate, input-hash skip guard).
- Baseline ingest: `scripts/ingest_policy_baseline.py`; table `regulation_baseline`.
- Body/table/list extraction: `src/news/_htmltext.py`.
- Schema: `src/news/schema.py` (`news_items`, `regulation_briefings`,
  `regulation_baseline`, `briefing_input_state`).
- UI: `web/app/regulation/page.tsx` (snapshot + chips) and
  `web/app/regulation/RawFeeds.tsx` (sidebar drawer with table/list rendering).
- `regulation_baseline` and `briefing_input_state` are **Python-only** — not in
  `push_to_d1.py` SYNC_TABLES, so they travel only in the R2 SQLite snapshot.
</content>
