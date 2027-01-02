# Admin control center

## Redesign around four operator questions (2026-12-19)

`/admin` was rebuilt from the operator's questions instead of a list of panels:
**what needs me, did the jobs run, is the data current, what does it cost**.
A tab bar (`AdminHeader` in `web/app/admin/admin-ui.tsx`) joins five pages:

| Tab | Route | Holds |
|---|---|---|
| Overview | `/admin` | verdict sentence · **Needs you** · Automatic jobs · Data on the site + What lands next · Cost and load · Readers · Audit filings · Tools |
| Coverage | `/admin/coverage` | filing season + **What was read from the reports**, one list at a time: **All report tables** (every report since 2020: read right, completed by hand, in doubt, needs a look, not read; not used on the site yet) or **Data used on the site** (the audit coverage matrix of D1, since 2022; `?list=site`) |
| Documents | `/admin/documents` | the complete-audit-documents corpus reader (moved off the overview) |
| Signals | `/admin/signals` | unchanged workspace, now under the shared header |
| Agents | `/admin/agents` | rebuilt: verdict, at-a-glance table, one card per agent with its run control |

**Job state comes from each workflow's own run history**
(`listWorkflowRuns(file)` → `GET /actions/workflows/{file}/runs`). The old
Pipeline panel and Agents page read the newest 25/50 runs of the whole repo
(`listRuns`), which CI and deploys fill, so healthy jobs showed "no runs" and
agents with 20 runs showed "never dispatched". `listRuns` now carries a warning.
The public `/api/pipeline/runs` (the `/pipeline` graph's badges) had the same bug;
since 2026-12-20 it reads each graph workflow's latest run and keeps the answer in
the Worker's edge cache for 5 minutes, so repeat hits never reach GitHub.

**The scheduled-job list is hand-authored** in `web/app/lib/admin-jobs.ts`
(`SCHEDULED_JOBS`: label, group, crons, Turkey-time schedule text).
`admin-jobs.test.ts` reads `.github/workflows/*.yml` and fails if a scheduled
workflow or one of its crons is missing or different, so it cannot drift.
A job is **failing** when its latest finished run failed (a run in progress does
not hide that), **missed** when no run started within `MISSED_GRACE_HOURS` (24 h)
of a cron slot — GitHub started scheduled runs 5–19 h late in December 2026 — and
the row shows how late GitHub started the last scheduled run. A job whose latest
run passed by hand but whose recent scheduled runs failed is shown as passing
with a warning that the next scheduled run will tell.

**Needs you** (`web/app/lib/admin-attention.ts`) lists only what will not fix
itself: failing or missed jobs, sources that are late with no failing job to
explain them, audit statements failing their checks (grouped per bank and
statement, linked to Coverage), and D1 writes above 50 % / 80 % of the 50M cycle
allowance. Empty means nothing needs the operator.

**Cost and load** (`web/app/lib/cf-usage.ts`) reads Cloudflare GraphQL
(`d1AnalyticsAdaptiveGroups` for the bddk-data database, `workersInvocationsAdaptive`
for the `carthago` Worker) with the existing `CF_ANALYTICS_TOKEN` / `CF_ACCOUNT_TAG`;
no new secret. The billing cycle runs from the 11th to the 10th. If the token
cannot read a dataset the panel says "not readable" — never a zero. Billed
amounts stay in the Cloudflare dashboard (Billing link).

**Audit "missing" is split**: cells in lanes that are not built yet (under 5 %
filled sector-wide) are counted separately from real gaps in built lanes.

Removed from the overview: the Pipeline, Traffic, Filing season, Document corpus
and Coverage matrix panels and the Presentation section (the deck's Generate PDF
and Preview links are under Tools; the deck itself is unchanged).
`GET /api/admin/runs` is gone (only the Pipeline panel used it).
Small admin type was raised to the DESIGN.md floor (labels 11–12 px, nothing a
reader needs below 13 px).

Signals: two duplicates were removed from the overview topic —
`overview:npl-streak` (same as `asset-quality:npl_ratio_streak`) and
`overview:funding-stretch` (same as `deposits:funding-stretch`).

## Signals research workspace (2026-09-13)

Choose **Signals** from the authenticated control center to open
`/admin/signals`. It collects sector research leads for source inspection and
analyst review before a material finding is incorporated into an article.
Topic, evaluation-state and text filters, condition/source details and filtered
JSON export remain available.

The page and `GET /api/admin/sector-signals` independently require the existing
admin authorization before loading any signal data. Responses are private and
uncached. The workspace is excluded from public navigation and the sitemap;
`/signals` redirects to it, and `/api/sector-signals` no longer exists. This does
not add an analyst run, automatic publication, a new credential or a data write.

**How long a signal has held (2026-12-20).** Each signal now carries `history`
(previous state, consecutive observations in the current state, first date of the
run) and `novelty` (`new` / `persisting` / `cleared` / `unknown`). It is computed
by **replay** (`web/app/lib/sector-signals/history.ts`): the evaluators are pure,
so the inputs are cut just before the signal's own observation date and the rule
is evaluated again, step by step, up to 120 observations back. No table and no
D1 write; full history from day one. It reads today's data vintage, so a revised
old figure changes the replayed past. Inputs that are only a latest snapshot (the
stage ladder, the per-bank capital table) have no history, and those signals read
`unknown` rather than borrowing the present.

The Signals page uses it (`signalAge` / `groupByAge` in
`web/app/admin/signals/model.ts`). The Triggered tab splits into **Started this
period** and **Running**, each with the most recent start first. Every triggered
card shows "Since <date> · N readings" ("or earlier" when the replay ran out of
data first), and a just-cleared signal shows "Ended this period". "New" follows
the signal's own clock. A monthly or quarterly signal is new only when it started
at its latest print. A weekly or daily one is new when it started under 31 days
before its latest observation. A start that is only where the data begins reads
as unknown, never as new.

## Capital tables with their qualifications (2026-09-13)

“Read disclosure and qualifications” opens the enclosing printed disclosure
from a source-table fragment, including its continuation pages, original grids
and surrounding explanations. Each grid links to its PDF page and preserves
printed units and page context. The reader supports qualified numeric addresses
and Roman-numbered groups, and labels incomplete intervals explicitly. Grouping
does not change cell values or grant table-boundary or financial approval.

## Wide equity tables and note links (2026-09-13)

After a scoped source refresh, supported equity grids retain all amount columns,
grouped OCI headers and separate period bands. Both current and prior rows keep
their printed dipnote references. The source reader displays the complete grid
and opens the addressed note, including child passages. Native-cell checks
remain distinct from unverified table boundaries and analytical coverage.

## Framed-table source columns (2026-09-13)

After a scoped capture refresh, the source-table reader also displays grids
derived from a printed frame, currency headings and native word alignment. All
amount columns, prior-period headings and note references remain present. The
view keeps baseline bands (including wrapped labels) and remains unreviewed;
checked native cells do not upgrade financial coverage or certify logical rows.

## Source tables and dipnotes (2026-09-13)

Open an audit coverage cell and choose **Read source tables and dipnotes**. The
drawer widens and reads the filing's retained source. The same reader is in
**Complete audit documents**. Filter by suggested table family or physical page;
choose all candidates to inspect tables whose family has not been identified.
The IFRS-9 stages lane points to its underlying credit-quality disclosure.

Tables retain every detected column, printed period labels, page units and raw
blank/dash/zero/absent states. A **Read note** link moves focus to the referenced
note and its embedded tables, source qualifications and original PDF citation.
The download exports all candidates and source-addressed passages, independently
of the selected filter. Named source-reviewed assignments are distinguished from
unreviewed physical rows. Candidates with unassigned columns can be shown using
the explicit toggle; they are always retained in the JSON.

Roman dipnot columns and fully numbered English Footnotes columns use their
printed addresses. A whole-group reference such as GARAN's 5.6 opens the entire
cash-flow note, including nested explanations and beginning/end cash tables.

Native-cell checks do not certify a complete table or report. Rejected cells,
open or competing note intervals, and contradictory printed addresses stay
visible. For example, TOMK 2023Q3's P&L points to V-IV while its page 43
continuation prints III; the reader does not silently change that address.
Numerical coverage statuses and the later prose coverage redesign are separate.

A protected `/admin` page in the dashboard that consolidates **pipeline/data
health**, **manual refresh triggers**, and **site traffic** into one view.

- URL: `https://<dashboard-host>/admin` (not linked from the public nav).
- **Safe-by-default**: until an auth method is configured the page is locked —
  it is never publicly readable.
- Two auth modes (auto-selected): **password** (default, works on the free
  `workers.dev` URL) and **Cloudflare Access** (only when on a custom domain).
- Everything degrades gracefully: health works as soon as you can log in; the
  Pipeline and Traffic panels show a "not configured" hint until their tokens
  are added.

Regulator-sourced origin observations retain the original search result and
exact bank/period/basis row. The source comparison labels these links explicitly
and offers the retained listing as a checked download. Earlier bank-site
observations stay in the origin history, and acquisitions are unchanged.

## Selected LCR totals (2026-09-13)

The liquidity registry label now describes ratios and selected LCR totals.
The existing analyst statement/history tools expose total/FC HQLA, weighted
cash inflows/outflows and capped net cash outflows with literal/page/column/unit
evidence. Amounts are thousand TL; ratios remain percent. Historical NULL fields
have not been backfilled. These eight fields are not complete liquidity-table
coverage. Source contradictions or ambiguous columns fail the existing lane's
publication check; TOMK 2024Q1's comparative FC table is one source contradiction.
The published pilot covers only GARAN 2022Q4 and AKBNK 2026Q2, both
consolidated: 32 additional amounts across four period rows, plus two restored
AKBNK comparative LCR values. The label was confirmed in live D1; the current
in-app admin session requires sign-in. See PROJECT_STATE.md for receipts.

## Structured prose reader (2026-09-08)

In **Complete audit documents**, choose a filing and open **Read and search
structured prose across this report**. Search covers the full report and its
heading context; filters select a printed section and optionally include table
text and page furniture. Short disclosures remain visible. Original line breaks,
source-page inspection, PDF citations and complete structured JSON export are
available. The export includes passages outside the current search/filter.

Printed note numbers held in separate PDF fragments are shown with their
uniquely aligned headings. Search also matches these addresses (for example,
`3.24`); the JSON retains both source fragments and their explicit relationship.

The reader verifies wording against every native source span before displaying
the report. Section/heading relationships, paragraph boundaries and reading order
remain candidates with visible flags. Missing native text is reported rather
than called an empty disclosure. PDF links are bound to the source hash; a
changed source returns a reload message rather than a citation to a different
edition. The older D1 prose coverage lane remains unpopulated and links here.

## Broader extraction scope (2026-09-08)

Equity and capital are examples; the repair scope includes all 19 registered
extractors plus structured prose and unserved report tables. See the all-lane map
in [AUDIT_DOCUMENT_PLAN.md](AUDIT_DOCUMENT_PLAN.md#all-lane-repair-map-2026-09-08).
Credit-quality coverage refers to closing balances; liquidity, FX and repricing
refer to selected ratios or summary rows. A passing cell does not certify a
complete source table. The deployed liquidity increment preserves LCR current/prior
headings and literal/page evidence. Its two verified filings are TOMK 2024Q1 solo
and GARAN 2022Q4 consolidated; complete liquidity tables remain outside this lane.
Production D1 readback is verified. The registry labels were also checked in the
authenticated admin session on 2026-09-08, alongside the structured prose reader.
The prose reader is live: TOMK 2023Q3 solo, GARAN 2022Q4 consolidated and AKBNK
2026Q2 consolidated passed production source checks. Search, section filtering
and full-report JSON export were exercised in the signed-in browser.

## Code map

The existing audit coverage matrix measures predefined analytical lanes. A green
cell does not certify that every table or passage in the filing was captured.
The matrix now states explicitly that summary lanes cover selected disclosures;
the capital registry label also says “selected figures”. The equity parser can
retain a complete source row that fails arithmetic, which remains a validation
problem rather than disappearing from the statement. Capital-buffer percentages
have field-level literal/page evidence in `buffer_source_json`. Migration 0048
and the TOMK 2023Q3 solo pilot are live (2026-09-07); the five buffer disclosures
were checked in both period columns against the original PDF. Other historical
capital disclosures have not been populated or certified by this pilot.
The separate complete-document corpus is under active implementation in
[AUDIT_DOCUMENT_PLAN.md](AUDIT_DOCUMENT_PLAN.md). Its source preservation and
candidate structure run through `build-document-corpus.yml`. The **Complete audit
documents** panel reads its private R2 catalog, with separate registered,
acquired, source-preserved, structured, failed, stale and fully-verified counts.
Choose a bank, filing and PDF page to inspect table candidates, paragraph and
heading candidates, every source text block, review flags, the original PDF and
source-evidence JSON. Narrative candidates retain source span references and
tentative page-scoped heading paths; document section context is kept separately.
Text inside detected tables is labelled explicitly.
The prose reading view can arrange text by its source position, connect uniquely
aligned list markers and preserve column groups. Areas without a unique order
are flagged. The stored-order view remains available; missing, duplicate or
unknown layout references automatically fall back to every original text element.
Heading context and paragraph boundaries still require source review.

**Report sections and printed contents** shows source body-banner links alongside
the complete printed contents entries. A printed folio is linked only when a
unique footer occurrence is found; missing or repeated folios remain unresolved
or ambiguous. Wrapped titles and declared page ranges stay literal. Matching
body titles and repeated section-index titles are identified separately. When
contents references disagree with body locations, both remain visible with
links to their source pages. The section headings printed in the contents are
also available separately, preserving wording that differs from body headings
even when body boundaries remain unresolved. These are navigation candidates, not approval of
the report's meaning. Earlier captures without this view remain readable.

Alternative table interpretations remain available for review without cutting
the source paragraphs beneath their inferred header rectangles. Roman headings
aligned on a page remain sibling candidates even when their font sizes differ.

Content review notes retain open questions about figures printed in the report.
Each passage links to the original page; PDF/native revision, exact page bytes,
span occurrences, wording and bounding boxes are checked before display.
These checks validate source references, not the reviewer's interpretation or
a choice of corrected value. The private `artifact=reviews` response includes
the full references for analyst use. No notes means no registered review, not
no source discrepancies.

Tall ruled body cells can expose a separate source-line view with the original
column positions and merged headers. Use the checkbox to return to physical
cells. Blank positions mean no text on that line; no zero is inferred. Wrapped
labels remain separate lines and accounting-row associations require review.
When a label cell spans several physical rows, the line view keeps the group
together in its original columns and displays its closing balance once. Turning
the checkbox off restores the original cell spans.
When one PDF word crosses a ruled cell border, character ranges retain the exact
pieces belonging to each cell. Hover over the cell to inspect those references.
**Boundary review** lists the original words and the affected rows and columns.
It remains visible even when every character has a source reference: a row
number touching a label and a clipped alphabetic word require different review.
The source-line view carries these same fragments without restoring the whole
word into both cells. Earlier captures keep their original word references.
**Printed period headings** separately shows explicitly printed period labels
at their original column positions, including a header whose missing dividers
put both dates into one physical cell. Original cells remain visible below and
source-word references are retained. Competing heading bands require review;
this view does not fill missing dates from a neighbouring page. Empty printed
cells and positions with no physical cell have distinct labels, alongside
literal dashes and disclosed zero.
**Source-reviewed tables** shows registered complete-table transcriptions above
the candidate views. The API rechecks the current PDF identity, exact native
and structured page hashes, literal grid, merged/absent slots, context text and
each explicit logical-row assignment. A reviewed table may split one large
physical cell band into its printed rows; every source character must be retained
exactly once, and split rows keep their original physical-row reference. A complete
reviewed grid can also separate combined period columns and assign wrapped or
displaced source lines to explicitly checked rows. It retains all original grid
boundaries and source-word coordinates; the displayed column count describes
this reviewed view. The original physical table remains in the download. Numbered
row groups are also checked against the independent literal transcription.
Reviewed source anomalies may retain otherwise empty rows with unassigned marks.
The source-review explanation is displayed with each named table; these marks
are not silently assigned to an adjacent financial row.
It exposes only named reviewed tables;
the whole-report verification count remains separate. Hover a cell to inspect
source-word/character references. **Download reviewed tables and source
references** returns this page's logical rows alongside its original physical
tables. Blank cells, absent cells, dashes and zero remain distinct. A changed
source or capture fails review loading instead of borrowing an older review.
Some partially ruled tables also offer a **Printed rules and text positions**
alternative with complete grouped headings and literal period columns. It keeps
blank cells separate from covered merged-header slots; all earlier candidates
remain available for comparison. This reconstruction still requires source review.
Where printed column numbers match a complete adjacent note sequence, **Numbered
source explanations** shows each full paragraph and its column reference beneath
the table. These are suggested source relationships; ambiguous matches remain
unlinked, and the original markers and paragraphs stay in the text view.
The complete physical text remains accessible underneath. Table counts
are detector candidates, potentially overlapping; they are never a completeness
denominator. Reading order, headers and narrative roles remain unreviewed.

The added TOMK 2023Q3 equity review displays 20 rows and 17 columns, with six
numbered explanation columns and the original four physical rows retained.
The daily exchange-rate review shows both currencies and all six body rows.
FX exposure retains current/prior row groups; liquidity reviews preserve the
bank's literal values and blank slots. The large current-liquidity table's
clipped row numbers remain unresolved. These are named table reviews, not
whole-report approval. Updated receipts must finish publication before the
additional tables appear live.

The narrative repair identifies oversized numerical envelopes containing two or
more separate ruled tables. Such envelopes cannot claim the prose between those
tables. Numerical and other speculative rectangles remain visible as
**Overlapping table candidates**. Standalone numerical tables keep their existing
membership pending source review. Roman heading prefixes stored separately from their titles stay with
the title when supported by the source style and block. These are candidate
relationships: uncertain table overlaps remain visible for review.

`AUDIT_DOCUMENTS` binds the existing `bddk-audit-reports` bucket to the Worker.
`/api/admin/document-corpus` requires the existing admin session before any
storage access and returns private, uncached responses. Storage keys are derived
from validated filing indexes and PDF hashes, never accepted from a request.
Page previews stream compressed JSONL and verify the exact page bytes against
their stored manifest. A missing connection, missing artifact or invalid checksum
is an unavailable/error state, never zero coverage. Large full-report artifacts
are streamed as downloads. Older captures remain downloadable but need a new
capture before page previews are available.
New source evidence also retains PDF-declared structure and a separate literal
glyph word view when image replacement text changes extraction. These are in the
page evidence JSON. Replacement-text coordinates and native table boundaries
remain unverified; the source's table tags can describe only column fragments.
The candidate table viewer also supports **PDF-linked label positions**: an
alternative for replacement text explicitly paired with an image in the PDF's
structure. It keeps raw labels and source piece IDs; full JSON retains the
original span/image/node links. These positions and table headers remain
unverified. Akbank and Albaraka 2026Q1 solo samples were published and independently
checked; live Akbank page 9 review confirms the alternative labels and figures.

The page viewer also reads separately stored image/outline recovery through
`/api/admin/document-recovery`. It shows source-linked OCR lines, differing or
missing OCR/outline readings, retained image-bearing OCR PDFs and full evidence.
The API accepts only the current source revision and checks artifact bytes before
returning them. A failed latest attempt remains visible alongside earlier retained
candidates. Recovery does not clear source review flags or mark values verified.
`recover-document-corpus.yml` runs manually and is configured to follow completed
source capture, limited to its successfully published filing/PDF revisions. Published FIBA 2025Q3 solo
pages 10/11/13 and ISCTR 2025Q1 consolidated page 11 have passed independent
artifact/source checks and live admin review. Whole-document accuracy, broader
recovery coverage remain pending; the automatic trigger still needs cloud validation.
The new recovery-table view keeps image and outline alternatives in each cell,
shows unresolved outlines explicitly and preserves unassigned header text.
Its source-pixel columns and inferred rows remain candidates. Independent
checks of four cloud sample pages pass the 59 selected cell associations.
Publication is independently verified for the four FIBA/ISCTR sample pages;
live FIBA page 13 shows the 64-row/six-column grid and the retained 717.417 versus
7.417 disagreement. Earlier packets still expose their original lines.
For pages without a ruled grid, a further candidate uses repeated amount
alignment. Its wrapped lines remain separate physical rows; absent text is
shown as `[no text observed]`, distinct from zero and unresolved outlines.
Recovered OCR blocks keep their line/word IDs and table membership. Full text
comparisons show the source transcription beside differing OCR, including
Turkish diacritics. Takasbank pages 1/13 are published and independently checked;
all three sample filings pass unchanged receipt replays with 25 object versions
unchanged. Neither a matching passage nor a receipt approves the rest of a page.
A further view shows text recovered from embedded fonts whose PDF Unicode maps
are empty. Source font/glyph/character/position bindings, original text and
alternatives remain in full evidence; the viewer exposes physical blocks and
side-by-side original/font readings. Unbound or ambiguous characters remain
unresolved. Font and OCR comparisons against complete source transcriptions are
separate; a matching font reading does not erase an OCR disagreement. The new
font view has passed independent cloud and publication checks on Takasbank pages
1/13. Live page 1 shows dotted İstanbul, the original image-reading disagreement
and 60 source-bound recovered characters; eight object versions stay unchanged
in the filing-receipt replay.

The audit vitals label is **Audit core statements / Loaded**: it reports the
balance-sheet and income-statement extraction flag. It does not certify all
lanes or a complete document. The former **Audit reports / Clean** wording was
misleading and has been corrected in code (2026-09-06).

| Piece | File |
|---|---|
| Auth (password session + Access JWT) | `web/app/lib/admin-auth.ts` |
| Login / logout endpoints | `web/app/api/admin/{login,logout}/route.ts` |
| Env reader | `web/app/lib/cf-env.ts` |
| D1 health queries | `web/app/lib/admin-health.ts` |
| GitHub Actions client | `web/app/lib/github.ts` |
| Web Analytics client | `web/app/lib/cf-analytics.ts` |
| Overview page + shared header + buttons + login form | `web/app/admin/{page,admin-ui,RunButton,PurgeCacheButton,LoginForm}.tsx` |
| Scheduled jobs (roster, cron, state) | `web/app/lib/{admin-jobs,cron}.ts` |
| Needs-you items | `web/app/lib/admin-attention.ts` |
| Cloudflare usage (D1 + Worker) | `web/app/lib/cf-usage.ts` |
| Coverage / Documents tabs | `web/app/admin/{coverage,documents}/page.tsx` |
| The one list area and its two options | `web/app/admin/coverage/CoverageLists.tsx` |
| Coverage matrix + drawer | `web/app/admin/coverage/{CoverageMatrix,CoverageDrawer,status}.{tsx,ts}` |
| Coverage queries | `web/app/lib/coverage.ts` |
| Report tables (statement and footnote dataset) | `web/app/admin/coverage/ReportTables.tsx`, `web/app/lib/report-dataset.ts` (one R2 object, `state/report-tables/status.json`; no D1) |
| Every table of one report, with its state and page | `web/app/admin/coverage/TableList.tsx`, `web/app/api/admin/report-tables/route.ts` (`state/report-tables/tables/<BANK>.json`, read when a cell is opened; no D1) |
| Dispatch / coverage / purge-cache endpoints | `web/app/api/admin/{dispatch,coverage,purge-cache}/route.ts` |
| Presentation deck (route + data + HTML builder) | `web/app/api/presentation/route.ts`, `web/app/lib/presentation-data.ts`, `web/app/lib/presentation-deck.ts`, `web/public/fonts/` |
| Telegram webhook self-register | `web/app/api/admin/telegram-register/route.ts` |
| Telegram bot test harness (gated by `BOT_TEST_KEY`; 404s while unset) | `web/app/api/admin/bot-ask/route.ts` |
| Web Analytics RUM beacon (rendered manually — see §3) | `web/app/components/Beacon.tsx` |
| **Agent register** (page + diagram + run controls) | `web/app/admin/agents/{page,AgentFlow,AgentRunControls}.tsx` |
| Agent roster (hand-authored, CI-gated) | `web/app/lib/agents-registry.ts` |
| Agent list / dispatch endpoints | `web/app/api/admin/agents/{route,dispatch/route}.ts` |

The report view also exposes an independent official-source comparison through
`/api/admin/document-origin`: observation time, exact-byte agreement or revision
difference, opening-page identity, missing acquisitions and related archive PDFs
still awaiting capture. Links open the retained official PDF, raw HTTP response
and comparison receipt. The reader checks receipt hashes, filing/source bindings
and artifact checksums; anonymous access is forbidden. A source comparison can
be read before core capture exists. A mismatch with the currently displayed source
revision remains explicit. Byte agreement never clears semantic review. Other PDFs
in the same archive expand into their own page reader, with original/native
structure links and the same recovered-text/disagreement display. The member's
name, byte hash, transport and parent-report relationship are verified before
reading its separate index. An absent attachment never falls back to the primary
report. The signed Anadolubank declaration's two independently found OCR
word/diacritic differences remain visible.

### Managing audit reports (the intended workflow)

Audit discovery and extraction run automatically each day during the quarterly filing
windows. `refresh-audit.yml` takes a valid new PDF all the way from the bank's site
or BDDK's registry through R2,
extraction, validation, one D1 batch and the snapshot. This panel remains the control surface
for targeted repairs and for manual checks outside those windows.

- **Filing season panel** (`web/app/admin/FilingSeason.tsx`, `web/app/lib/filing-season.ts`) —
  one level above the matrix: per bank, has the **in-window quarter** been published, and in
  what form? Read-time derivation, no new table or workflow. The tracked window mirrors
  `refresh-audit.yml`'s schedule (Q4: Jan 20 → Mar 15; Q1/Q2/Q3: the 20th of month+1 → the
  end of month+2); between windows the panel keeps showing the last opened one. Each bank's
  expected filing shape (unconsolidated/consolidated) comes from its **prior-period**
  `bank_audit_expected` rows, so a bank that has filed nothing this quarter still appears.
  States, worst → best: **no signal** (nothing anywhere — deliberately *not* "not published";
  unlisted banks may never emit a KAP signal), **results out · audit report pending** (a
  `bank_earnings` KAP `results_filing` row exists for the period but no BRSA PDF is in R2 —
  the bank released results while the report is still unpublished, or it is on
  neither the bank's page nor BDDK's registry as a PDF), **acquired / extraction pending or failed**
  (PDF in R2), **extracted**. The KAP evidence links to the filing. Kind chips mark each of
  unco/cons separately; a failed extraction shows ✕.
- **Coverage matrix** (`/admin/coverage?list=site`, "Data used on the site"; it mounts, and reads D1, only when that
  option is chosen) — a **per-statement-type summary table** plus an **errors & missing
  sidebar**, both fed by one `?summary=1` round-trip (`coverageSummary` + `coverageProblems`).
  Each row is a statement type with its cell counts — **ok / manual / error / missing / N/A**
  (present and valid, hand-corrected, present but failing a structural identity check,
  expected-but-absent, or not expected) — and a coverage bar; a `✓` marks a type that has a
  validator. Rows are grouped by the **report section** each table is printed in
  (`registry.section` → §2 financial statements / §5 notes / §4 risk & capital / §1 general
  information / §7 auditor's report), primary statements first.

  > Until 2026-07-17 the groups were **core** vs **"footnotes & §4"**, split on
  > `registry.is_core` — which put OCI, changes-in-equity, cash-flow and off-balance under
  > "footnotes". All four are **§2 primary statements**. `is_core` is a *severity* flag ("an
  > empty lane here means the extraction failed, fail the whole report"), true only for BS
  > assets / BS liabilities / P&L; the other four are `is_core=False` so a single unreadable
  > note-page can't discard a good BS+P&L extraction. Don't read `is_core` as "primary
  > statement" — group on `section`.

  **What the counts do and don't assert.** **error** covers two cases: a structural check
  failed, *or* the validator verified nothing at all (every check skipped). The second used to
  fall through to **ok**, which is how 262 cells read green with nothing checked — see
  `_cell_status` in `scripts/sync_audit_expected.py`. Cells a human has deliberately excused
  (the curated skip lists in `scripts/revalidate_audit_db.py` — a source that genuinely doesn't
  foot, verified against the PDF) also have zero passes but stay **ok**.

  **All 19 registered lanes have a validator.** `free_provision` remains conditional, but is
  no longer unverified: an empty row is **N/A only when no independent evidence contradicts
  it**. A modified audit-opinion basis that names the reserve turns that absence into an
  `error`; existing rows get a value-range check and reconcile their stated comparative to
  the prior year's Q4 current stock. The same matcher feeds the corpus-wide alert check.
  `docs/knowledge/validator-robustness-audit-2026-07-17.md` measures how much each lane's
  green is actually worth.

  Some lanes require more than their own result. `registry.validation_gate()` is the shared
  relationship graph: either balance-sheet side requires `assets`, `liabilities` and `cross`;
  credit quality and derived stages require both `credit_quality` and `stages`. Coverage,
  overwrite protection, targeted-repair rollback and the drawer all consume that same gate.
  For the eight source-captured normalized/summary lanes, the lane's own validation row also
  absorbs the capture checks once a manifest exists. A near-full table with an unfamiliar
  numeric source row therefore becomes an ordinary `error` cell with
  `capture_unmapped_rows` in `failed_detail`; a source table detected while zero normalized
  rows were stored becomes `capture_rows_missed`. Selected-summary detail is retained and
  counted in `bank_audit_capture_manifest` but does not become a false error merely because
  the analytical schema is intentionally narrower. Historical cells acquire this behavior
  as `backfill-audit-source-capture.yml` reaches them.
  The kind control (**unconsolidated / consolidated / both**) re-aggregates the counts; a
  header tally shows total errors + missing for the current mode. Click a row to filter the
  sidebar to that lane. New quarters fold into the counts automatically when acquired (the
  expected universe is the profile census **∪** the R2 PDF list).
- **Errors & missing sidebar** — lists every `error`/`missing` cell (the actionable ones) as
  `bank · period · kind`, errors first, with a status toggle (**error / missing / both**,
  defaulting to errors) and a bank-substring filter. The list is capped at 300 rendered rows
  (the count badge still shows the true total) so the long missing tail (profile, repricing)
  can't bloat the DOM. Click a cell to open the drawer.
- **Cell drawer** — extraction counts/note and every result in the lane's relationship gate
  (including dependent `failed_detail`, not just the lane's own row),
  and a context hint: a PDF-present *missing* cell with **no extraction row** says "acquired, not
  yet extracted — click Re-extract"; one that's been extracted but has an empty statement says
  "likely scanned-image — hand-transcribe." The drawer's **Re-extract** dispatches
  `reextract-statement.yml` for just that `bank` + `period` + `kind` + statement.
- **Run buttons** (since 2026-12-19) — **Acquire audit PDFs** (`acquire-audit.yml`, no inputs)
  is under Tools on the overview; **Audit reports** (`refresh-audit.yml`, optional bank) is a
  row of the Automatic jobs table; the analyst runs from
  `/admin/agents`.

Data comes from `bank_audit_coverage` / `bank_audit_expected` / `bank_audit_statement_types`,
rebuilt by `scripts/sync_audit_expected.py` (in both the acquire and extract workflows).

Audit **health** remains completeness-based rather than cron-age-based: reports publish
quarterly, so it reads `fresh` when every extracted partition succeeded, else `late`.

## Agents (`/admin/agents`)

The register of every model-driven lane: what question each one answers and for
whom, its workflow stage by stage, and a Run control. The Agents tab of the control
center; same `requireAdmin()` gate, `noindex`.

**The roster is hand-authored** in `web/app/lib/agents-registry.ts`. One
`AgentDef` per agent carries its audience and question, the `stages` + `edges`
the diagram draws, and the `inputs` that generate *both* the run form and its
server-side validation. Adding an agent is one registry entry — there is no
second place to update.

The diagram colours stages by what they are — **deterministic** (finds and
proves), **model** (investigates and writes), **guard** (decides what survives),
**output** — because where judgment enters is the thing worth seeing at a
glance. Dashed edges are return paths: loop, retry, reject.

### Running one

Press Run. The confirm dialog names the inputs and **what the run persists** —
artifacts, or D1. Dispatch goes to `POST /api/admin/agents/dispatch`, which
validates against the agent's declared inputs (unknown keys rejected, patterns
and option sets enforced, declared defaults filled) before forwarding to GitHub.
Run status is read server-side and refreshes a few seconds after dispatch.

Needs `GITHUB_DISPATCH_TOKEN` (§2) — without it the roster still reads and the
Run controls are disabled with a setup hint.

Three deliberate omissions:

- **`analyst-daily.yml`'s `push` input is not exposed.** It is a publishing
  decision, not an agent parameter, and it rebuilds three D1 tables wholesale
  (~9,030 billed rows). Dispatch it from Actions when you mean it. A test pins
  this — `agents-registry.test.ts` fails if `push` ever appears in a run form.
- **Worker-resident agents have no Run button.** The Q&A bot answers per
  request; there is nothing to trigger. Exercise it via
  `/api/admin/bot-ask?key=<BOT_TEST_KEY>&q=…`, which returns the reply plus the
  full query trace.

- **A retired agent has no Run button** and the dispatch route refuses it. The
  first-generation **Analyst memo** is retired since 2027-01-01; its history stays
  readable. Dispatch `analyst-daily.yml` from GitHub to run it for a comparison.

**Research analyst**: as its form stands, Run is the free scan of every bank
(`base_only` and `roots` on, no model; about 15 minutes, the result is the sealed
artifact). To investigate one bank with a model, turn the scan off, name the bank
and set a spending cap. The figures in its diagram (ratios, questions, kinds of
event) are pinned to the code by `tests/test_agents_registry.py`.

### The gate

`scripts/check_agents_registry.py` (CI, stdlib-only) diffs the registry against
`.github/workflows/`: every `workflowFile` must exist, and every declared input
must be a real `workflow_dispatch` input of that file. Without it a renamed
input surfaces as a GitHub 422 only when someone presses Run — or, worse,
silently stops being sent and the workflow quietly applies its own default.

> Its own first version reported `OK: 3 dispatchable agent(s), 0 declared
> input(s)` — green while parsing nothing, because stage entries carry an `id:`
> too and every agent block ended before its `inputs:` array. The negative tests
> in `tests/test_agents_registry.py` exist so the gate's ability to *fail* stays
> tested.

## Presentation deck (PDF)

The **Sector deck** card has three links: **PDF · Türkçe** and **PDF · English**
open `GET /api/presentation?lang=…&print=1` in a new tab and fire the browser
print dialog once the fonts load (choose **Save as PDF**); **Preview** opens the
Turkish deck without printing, with a TR/EN switch in its toolbar.

What it is: the monthly sector outlook as nine 16:9 slides — cover (both
bulletin dates), key findings (the home page's six measures), a scorecard by
bank group, one slide per chapter (credit, funding, asset quality, capital,
profitability) and sources. `web/app/lib/presentation-data.ts` builds the
content with `analyseAt` from `web/app/lib/front-data.ts`, the function the
home page calls, at the same view month and against a year earlier; nothing in
the deck computes its own figure, so it cannot disagree with the site.
`web/app/lib/presentation-deck.ts` lays it out (Front Page tokens, Familjen
Grotesk from `web/public/fonts/`). The Worker can't run headless Chrome, so the
browser's print-to-PDF is the render step (`scripts/generate_presentation.py`
prints the same HTML headlessly for an unattended PDF). Query params:
`?lang=tr|en`, `?asof=YYYY-MM`, `?tabs=credit,capital` (chapters; the old slugs
deposits/liquidity/market-risk fold into funding), `?title=…`, `?print=1`. Not
admin-gated — it returns the same public figures as the home page.

## Purge cache (making a refresh show up immediately)

The **Purge cache** button in the Data-health section header clears the dashboard's
data cache so a just-refreshed source appears in the graphs within a minute.

Why it's needed: D1 reads are cached ~1h in R2 (`cachedAll` → `unstable_cache`,
`DATA_REVALIDATE_SECONDS` in `web/app/lib/db.ts`) to keep repeat page views off D1.
So when a manual refresh lands a new bulletin / EVDS / weekly row in D1, the charts
keep serving the pre-refresh render until that window rolls over. The data isn't
missing — only the cached page is stale.

The button drops the cached entries (`POST /api/admin/purge-cache`); pages then
re-read D1 lazily on the next view. The endpoint empties the
`carthago-page-cache` R2 bucket in batched, cursor-paginated rounds (the client loops
until done). A data centre may hold an entry for up to a minute more (the regional
cache in `web/open-next.config.ts`). No tag cache is configured, so `revalidateTag` is
a no-op here; deleting the objects directly is the lever. Safe — it only clears a cache.
Entries of past deploys are removed by the bucket's own 7-day rule, not by this button. A `web/**`
deploy also busts the cache (new build id → new keys) but needs a code push.

## Setup

### 1. Set the admin password (unlocks the page)

This is all that's needed to open `/admin` on the current `workers.dev` URL.

Cloudflare dashboard → **Workers & Pages → `carthago` →
Settings → Variables and Secrets → Add** → name `ADMIN_PASSWORD`, type **Secret**,
value = a password you choose → **Save**. (Or CLI: `cd web; npx wrangler secret
put ADMIN_PASSWORD`.)

Then visit `/admin`, enter the password, and you're in. The session lasts ~12h;
"Sign out" clears it.

A Cloudflare rule blocks an address that tries passwords too fast: see "Password tries
on /admin" in [OPERATIONS.md](OPERATIONS.md).

### 2. GitHub token (enables run status + trigger buttons)

Fine-grained PAT scoped to `incesalim/turkish-banking-sector`, **Actions: Read
and write** → add as a secret named `GITHUB_DISPATCH_TOKEN` (same Variables and
Secrets screen, or `npx wrangler secret put GITHUB_DISPATCH_TOKEN`).

### 3. Cloudflare Web Analytics (optional — Readers and Cost panels)

Enable Web Analytics for the site, create an account API token with **Account
Analytics: Read** (the Cost and load panel also reads D1 and Workers analytics
with it), then set:
- vars `CF_ANALYTICS_SITE_TAG`, `CF_ANALYTICS_SITE_TOKEN`, `CF_ACCOUNT_TAG`
  (in `web/wrangler.jsonc`)
- secret `CF_ANALYTICS_TOKEN`

> Cloudflare returns two different identifiers for one Web Analytics site:
> `site_tag` is the GraphQL filter (`CF_ANALYTICS_SITE_TAG`), while `site_token` is
> the public client-beacon token (`CF_ANALYTICS_SITE_TOKEN`). They are not
> interchangeable: using the token as `siteTag` produces a successful but empty
> GraphQL result. List both with `GET /accounts/{account_id}/rum/site_info/list`.
> The beacon is rendered explicitly in `web/app/components/Beacon.tsx`, so the
> site's RUM mode in the dashboard (Web Analytics → Manage site) must be **"Enable
> with JS Snippet installation"**, not "Enable". By December 2026 the edge injection
> *did* fire on the Worker response, so "Enable" put a second, edge-injected beacon
> on every page beside ours; Cloudflare supports one snippet per page, and RUM read
> 0 for at least 30 days. Switched 2026-12-15.

### 4. Cloudflare Access (optional — only on a custom domain)

On `workers.dev`, Cloudflare Access can only gate the **whole** subdomain, which
would lock the public dashboard too — so we use the password instead. If you
later put the dashboard on a **custom domain**, you can switch to Access:
create a self-hosted Access app over `/admin` + `/api/admin`, allow your email,
then set vars `CF_ACCESS_TEAM_DOMAIN` + `CF_ACCESS_AUD`. When both are present
the panel uses Access automatically (and ignores the password).

Local dev: set `ADMIN_DEV_BYPASS=1` (e.g. in `web/.dev.vars`) to skip auth.

## Per-bank audit trigger

The **Audit reports** card has a bank dropdown. Leave it on **All banks** for
the normal full sweep (every bank, every quarter — idempotent), or pick a single
ticker to scrape + extract just that bank's **latest published quarter** — handy
outside a filing window or when you do not want to wait for the next daily check.

It forwards a `bank` input to `refresh-audit.yml`. Because a per-bank trigger
means "grab the quarter this bank just published", the workflow also adds
`--latest-period`, so it runs `sync_audit_reports.py --only-bank TICKER
--latest-period` (newest quarter only, not the bank's full history). The ticker
list mirrors `data/banks/audit_report_urls.json` (`AUDIT_BANKS` in
`web/app/lib/github.ts`) and is validated server-side in the dispatch route, so
only a known ticker can ever reach the workflow.

### Auto-discovery and the registry fallback

Some banks **auto-discover** new quarters straight from their IR page, so you
just trigger and the newest report is found, scraped, and ingested with no
hand-edit. Currently 13 banks: **ALBRK, ANADOLU, EMLAK, EXIM, FIBA, HALKB, ING,
PASHA, TEB, TFKB, TSKB, VAKIFK, ZIRAAT** (`DISCOVERY_BANKS` in
`src/audit_reports/discovery.py`).

The engine (`discovery.py`) is generic and config-anchored: for each bank it
learns the URL's quarter-end date encoding and a filename "skeleton" from that
bank's existing config entries, then matches new links on the page — which picks
the right document (full report vs tables-only / TR vs EN) and assigns the
consolidated/unconsolidated kind. It's fail-safe: any error falls back to the
static config. It is also brittle to a renamed file: 2026Q3 was missed for
three of the thirteen because the filename changed by one token.

The other 25 banks need no hand-added URL. Since 2026-11-27 the scraper also
reads **BDDK's own registry** (BdrUyg) — the regulator's listing of every
report filed with it — and downloads whatever neither the config nor discovery
names (`src/audit_reports/bddk_registry_source.py`; the three sources and
their precedence are in [OPERATIONS.md](OPERATIONS.md) §Get a newly published
audit report). They are not on discovery because some are JavaScript-rendered
(AKBNK, GARAN, YKBNK, ISCTR, VAKBN, ICBCT, ALNTF), some serve opaque file-id
URLs with no date (HSBC, KLNMA, ODEA, QNBFB), and a few don't validate cleanly
yet (AKTIF, BURGAN, KUVEYT, SKBNK).

A hand-added URL is now needed only for a report that is neither a PDF in the
registry nor discoverable on the bank's page — **QNB**, which files Word +
Excel with the regulator. For 2026Q3 it had uploaded its PDFs without linking
them from the page; they were found by probing document IDs above the linked
slots and bound by hand.

**Adding / re-checking a bank:** run `python scripts/diagnostics/validate_discovery.py`
(uses the config as a test oracle — a bank passes when it reproduces its latest
period with no recent-period URL mismatch), then add the passing tickers to
`DISCOVERY_BANKS`. Re-run it if a bank redesigns its IR page.

> Note: to re-process an *older* period for one bank, run the script directly
> with `--only-bank TICKER` (no `--latest-period`).

## How health status is derived

Each source reports its latest data period, last ingest timestamp, and a row
count. The colour (Fresh / Late / Stale) compares time-since-last-ingest against
the source's expected cron cadence (daily for EVDS/news, weekly for
bulletins/audit/regulation): `≤1.5×` cadence = Fresh, `≤3×` = Late, else Stale.

Audit extraction success/failure and per-bank structural-validation detail are
**not** separate panels — they're surfaced cell-by-cell in the **coverage
matrix** (extraction status, failing identity checks per `bank × period × kind`,
with the drill-down drawer). The per-row identities checked are TL+FC=Total,
parent = Σ children, TOTAL = Σ roman sections, assets = liabilities+equity; the
same `bank_audit_validation` data drives the ⚠ markers on `/banks/[ticker]`
period columns.

The complete-document viewer preserves merged ruled-table cells when the stored
cell geometry supports one complete grid. It shows the source heading and,
where an explicit continued title and ordered column identifiers agree, offers
a link to the preceding physical fragment. Competing fragments remain labelled
ambiguous. Continuation links are candidates for review and do not combine rows
or approve header meanings, financial values or units.

Related PDFs expose their own source-period observations when an identity receipt
has been captured. The archive's reporting period is context, not a substitute for
the attachment's date. A retained conflicting claim remains visible alongside the
original PDF and source pages. Receipt hashes and exact native/container bindings
are checked; malformed or substituted reviews fail instead of clearing a conflict.


The official-source comparison has a retained-observation selector. A later
matching download does not hide earlier different PDFs or unavailable sources.
Each observation opens its own verified receipt, original response, official PDF
and regulator listing when present. Related archive members are resolved through
that exact observation rather than whichever download happened most recently.

A different-PDF observation offers a separate edition browser when capture exists:
original PDF page, native page evidence, page/full structure and selected recovered
text. It displays capture absence explicitly, never substituting the acquired
filing. The version difference still needs interpretation; this view does not
label it a correction, translation or replacement or promote its tables to series.


The source-line toggle also identifies columns projected across merged body
cells using printed headings and borders. The expanded view shows each projected
column separately; switching it off restores the original merged-cell display.
Isolated amounts or dashes keep their physical line instead of acquiring an
inferred row label. Header and numerical meanings still require review.


Delivered repair `e7c4770` passes CI `34142657725`; deployment `34142801505`
succeeded. All five fresh read-only probes (`34142688368`, `34142698600`,
`34142707866`, `34142716947`, `34142726635`) succeeded. Independent
downloaded-artifact checks pass all 93 registered cases across eight reports
and reproduce 47 unique complete-table reviews. Every original/native byte
and the entire fresh structure equal retained replay on all 384 pages of
the four comparison reports. Proof: `underline-cloud-independent-verification.json`
under `docs/knowledge/2026-09-06-document-corpus/`. Scoped publication
`34143241702` queues TOMK 2023Q3 unconsolidated (62 cases / 37 tables)
behind the existing corpus runs. Its live display remains unverified.


TOMK 2023Q3 source review now also covers the complete leverage table on PDF
page 36 and risk-weighted-assets table on page 37: 49 additional physical
rows / 223 slots. Their original 1.670.348 leverage assets, six section rows,
25 risk row numbers, grouped headings and every blank/dash are retained.
Ten complete risk-management and hedging paragraphs on those pages have
independent wording, source-bound and nearest-heading checks. The readable
`output/audit-corpus/TOMK_2023Q3_unconsolidated/risk-prose-reviewed.html`
and JSON include retained text, original spans, heading spans and page links.
Full heading hierarchy remains open. Narrative annotations with stored text
now reject a mismatch between that text and its expected fingerprint.
The local collection has 49 unique reviewed tables / 781 reviewed rows /
4,100 slots (488 original physical rows / 2,128 slots). There are 105
registered source cases across eight reports; TOMK has 74 cases / 39 tables.
This adds annotations without changing extraction engine c9134d44. The
earlier cloud proof and queued publication keep their 93-case / 47-table
snapshot. All 105 current cases pass locally against identical, independently
verified fresh cloud artifacts from the earlier e7c4770 probes. This is an
annotation replay against those sources, not a new cloud extraction. Receipt:
`risk-prose-cloud-source-verification.json` in the internal evidence directory.
The isolated staged source passes 2,927 Python tests (two skipped), 865 web
tests, all nine standalone gates, Python/web lint, web types and mobile
lint/types/design-token checks. Delivered review code is `370da26`; scoped
publication `34144411936` queues its TOMK 2023Q3 unconsolidated receipt
(74 cases / 39 unique complete tables) behind the existing corpus jobs. The
local prose output was visually checked through its final hedging paragraph.
The new receipt remains unverified live, and no whole report is certified complete.
