# Carthago design system

Status: **ACTIVE — "Front Page", adopted 2026-11-30.** Rollout is phased:

1. **Foundation** (done): tokens, Familjen Grotesk, the top-bar shell, entity
   colours, light and dark.
2. **Home page** (built 2026-12-10 as a live overview): a "Data as of" bar
   (`components/DataAsOf.tsx`: month, year chips, compare with previous month
   or a year ago, all plain links), six tiles, a computed "What changed" list
   and four registry-captioned trends. PR 109's opening block and chapters
   were not merged; *The opening block* and *Chapters* below remain the
   reference for the chapter pages.
   **Rebuilt 2026-12-12 on direction A (white front page):** one computed
   finding leads with its chart and source; a band of measures; "Who moved?";
   findings and releases. Shared frame in `app/components/front/`; Asset
   Quality is the first chapter on it.
3. **Sector pages**: the eight sector routes move from the 2026-09-13
   workspace to chapters. Mocked up on real data before any build (asset
   quality first), because the canvas only designed the home page.
4. **Everything else**: banks, compare, economy and the remaining routes —
   the bank page is mocked up alongside phase 3 for the same reason.

A phase is a change of STRUCTURE — what the page says first, how it is ordered,
which mark carries which comparison — not a repaint. Phase 1 alone looked like
a reskin for exactly that reason.

Until a route's phase lands it keeps its current layout on the new tokens: the
sector workspace contract below still governs the eight sector routes, and
other routes keep the open-document conventions. "The Desk" (2026-07-11) and
"Editorial" (cream + serif + terracotta) are retired.

## Identity in one sentence

**A front page for the banking sector**: a white page with one ultramarine
opening that states the finding, then chapters — each a computed headline, one
chart that draws it, and the figures behind it. Type and rules do the work;
colour is spent once, on the brand and the measure.

## Identity rules

1. **A white page, a cool ground.** Documents and chapters sit directly on the
   white page (`--card`); analytical workspaces that group many panels paint
   the cool ground (`--background`) and use white panels. Panels group related
   analysis — never boxes inside boxes. Hierarchy comes from the type scale,
   2px ink rules over figure captions, and hairlines (`border-hair`).
2. **Ultramarine is the brand and the measure.** `--primary` (#2236D4) marks
   what navigates — links, routes, focus — and the opening block; the same hue
   (`--data`) is the hero mark in charts. It is never decoration: no
   ultramarine eyebrows, borders or fills that are not one of those jobs. In
   running prose a link carries an underline, so a link and a highlighted
   figure can never look alike.
3. **Green/red state data direction only** (`--positive` #16714D / `--negative`
   #A93F3E). Amber (`--warning` #825D0E) marks thresholds and
   representative-data flags.
4. **Aligned figures are tabular; the rest are not.** Tables, readout rails,
   stacked end-labels and any column of numbers take tabular figures
   (`tabular-nums`, or the legacy `font-mono` class, which now means exactly
   that). Headline figures and prose keep the face's natural figures.
   Reader-facing labels and notes are 11–14px; do not shrink prose to fit.
5. **One family: Familjen Grotesk.** No serif, no monospace — `--font-serif`
   and `--font-mono` resolve to the same face so legacy classes degrade. A
   replacement face must pass three checks, because the site prints the lira
   sign on almost every figure: it draws **U+20BA ₺** as the lira sign; it
   covers ı İ ş Ş ğ Ğ ç Ç ö Ö ü Ü â; and its `tnum` feature does not widen
   `.` `,` `%`. Measured 2026-11-30: Instrument Sans (the previous face) has no
   ₺ at all, so the live site drew every lira sign in a fallback font;
   Schibsted Grotesk draws ₺ as a barred "£" and widens punctuation under
   `tnum`; Onest also widens punctuation. Glyph sheet:
   `docs/design/mockups/2026-11-30-redesign/lira-glyph-check.png` (local).
6. **Explain the data in the reader's language.** Sources, reporting dates,
   definitions and scenario assumptions stay available. Implementation plans,
   database names, code identifiers and release commentary do not become page
   headings or analytical copy. Research signals live in the admin-only
   `/admin/signals` workspace; their criteria and sources remain inspectable there.
7. **A claim is computed, or it does not print.** A sentence that asserts a
   **direction**, a **level** or a **ranking** is a claim about the data, not a
   label — and the series that settles it is almost always the chart's own `data`
   prop. Build it with `direction()` / `claim()` / `firstClaim()` / `signed()`
   (`lib/prose.ts`) or `seriesFinding()`, and fall back to the **topic** when the
   data won't support a finding: `title={claim(…) ?? "Loan / deposit by group"}`.
   Never type a direction word, a superlative, a universal ("every group"), or a
   `+` in front of a value that can go negative.
   Two gates enforce this — `prose-regression.test.ts` (feeds every insight
   builder sign-inverted fixtures and fails if a falling word survives a rising
   series) and `scripts/check_prose_claims.py` (CI). See
   [docs/knowledge/prose-claims-audit.md](../docs/knowledge/prose-claims-audit.md).
   Front Page leans on this harder than any earlier system: its headlines ARE
   claims, so every chapter headline is built, never typed.
8. **Visual emphasis follows analytical importance.** The main measure, primary
   chart and supporting comparisons must be distinguishable. Do not force every
   chart into the same dimensions or make every heading a long computed claim.

## Tokens (globals.css is the source of truth)

| Role | Light | Dark |
| --- | --- | --- |
| `--card` (the page) | `#FFFFFF` | `#12151F` |
| `--background` (cool ground) | `#F6F7F9` | `#0B0E16` |
| `--muted` (subtotal rows; darkest light surface) | `#EDEFF3` | `#1B1F2B` |
| `--foreground` (ink) | `#10131A` | `#E8EAF0` |
| `--muted-foreground` | `#4E5562` | `#A9B0BE` |
| `--faint` (captions/axes) | `#61687A` | `#878FA0` |
| `--border` (panel edges, rules) | `#DCDFE5` | `#2A3040` |
| `--hair` (row hairlines) | `#ECEEF2` | `#1E2331` |
| `--primary` (brand, links, focus) | `#2236D4` | `#8D9BFF` |
| `--data` (chart hero, KPI figures) | `#2236D4` | `#8D9BFF` |
| `--context` (the non-hero mark) | `#A9B0BC` | `#4B5263` |
| `--positive` / `--negative` | `#16714D` / `#A93F3E` | `#4FB98A` / `#E0716B` |
| `--warning` (thresholds) | `#825D0E` | `#D9A83F` |
| `--block` (the opening block's field) | `#2236D4` | `#1D2DB0` |
| `--block-foreground` / `--block-muted` (text on it) | `#FFFFFF` / `#D3D8FF` | `#FFFFFF` / `#D3D8FF` |

**LOCKSTEP RULE:** three files copy these values because they cannot read CSS
variables, and all of them change in the same commit as `globals.css`:
`app/lib/chart-theme.ts` (Recharts bakes colours into SVG attributes),
`TOKEN_PAIRS` in `app/components/ui/chart-export.tsx` (the PNG export swaps a
dark capture back to light), and `mobile/src/theme/tokens.ts` (`npm run
check:tokens` diffs it). `scripts/check_contrast.py` enforces the half that
matters most — `axis` and `inkMuted` render TEXT (tick labels, series names),
so they must EQUAL `--faint` and `--muted-foreground`, not merely resemble them.

**A TEXT COLOUR CLEARS 4.5:1, ON EVERY SURFACE IT SITS ON, IN BOTH THEMES.** Not
a taste question and not checked by eye — `check_contrast.py` computes it in CI
for every `text-*` token, against the page, the ground AND the muted row fill
(the darkest surface, and the pairing that fails first). `--faint` once shipped
at **2.43:1** under 8–10px type on 210 call sites; the 2026-07-12 evaluation
scored accessibility 6.5/10 on the back of it. The ordering
`ink > secondary > quiet`, with a real gap between the last two, is asserted in
`tests/test_contrast.py`. A colour used as text needs a declared background, so
a **chart series colour can never be a label colour**: series names use text
ink with a coloured mark beside them. Marks answer to a different rule (3:1,
WCAG 1.4.11) and are left alone. Tinted chips are checked against the
composite: the ground is `#F6F7F9`, not the `#F4F5F8` first tried, because
`text-warning` on `bg-warning/15` over it fell to 4.45:1.

**Entity colours** come from `chart-series.ts`, resolved through
`seriesColor()` in `chart-theme.ts`, and keep their identity across
weekly/monthly sources, chart types and viewport widths:

| Entity | Light | Dark |
| --- | --- | --- |
| Sector | ultramarine `#2236D4` | `#5063D9` |
| State / public | blue `#3A81D7` | `#7099DC` |
| Domestic private | teal `#37A585` | `#42AE8E` |
| Foreign | amber `#BD8040` | `#C68956` |
| Participation | plum `#8E4771` | `#9A587F` |
| Development & investment | olive `#556E1C` | `#637C2D` |

They were chosen by search against the dataviz skill's `validate_palette.js`,
and pass it for **every pair, not just neighbours**: light CVD ΔE 9.3 and
normal-vision ΔE 17.2; dark ΔE 8.1 and 15.2. Re-run it before changing any of
them. In dark, the categorical sector mark (`#5063D9`) is deeper than the hero
line and KPI figures (`--data` `#8D9BFF`): the lighter step is needed for text
contrast but falls outside the categorical lightness band. A hero changes line
weight, not entity colour. Slot 6 is no longer a neutral: the old slate
failed the validator against plum and state blue, so the series that shared it
— previous/prior periods, gross reserves, on-balance-sheet FX, the longest
maturity bucket — now draw in olive. A series that should recede belongs on
`t.context`, not on a palette slot. Reserve levels keep their own hierarchy:
gross dashed in context ink (`t.contextActive`), net in state blue, net
excluding swaps in the hero ultramarine; pale fills describe the gaps, never
replace a measurable outline. Stage
2/watchlist uses warning, and Stage 3/NPL uses negative. The six categorical
tokens also mirror `mobile/src/theme/tokens.ts`.

**Every chart with a time axis drops a hover crosshair** — one vertical hairline
at the hovered date (`crosshairCursor(t)` from `chart-theme.ts`), so the reader
can carry the tooltip's value back to the axis. Recharts draws one by default but
hard-codes `#ccc`, which is off-palette on the light page and glaring on the
dark one; pass the helper to `<Tooltip cursor>` instead of taking the default.
Categorical bar charts (`BarByBank`) keep the band highlight (`t.cursor`): a line
down the middle of a bar reads as a gridline, a band reads as "this column".

**The plot starts where the heading starts.** A chart on the page has no card to
indent it, so a fat left gutter parks the mark to the right of its own title and
the page loses its left edge. Recharts invites exactly that: a `<YAxis>` has a
DEFAULT width of 60px, and that width sits ON TOP OF `margin.left` — the two
stack. Every value y-axis therefore takes `width={Y_AXIS_WIDTH}` (`"auto"` — the
axis sizes itself to its own ticks) and `left: PLOT_MARGIN_LEFT` (a thin margin,
so the leftmost x-tick label, which is centred on its tick, can't clip at the SVG
edge), both from `chart-theme.ts`. Never hand a value y-axis a hard-coded width:
"₺1,234 bn" and "0%" do not need the same room, and the guess is wrong for one of
them. A CATEGORY y-axis (BarByBank's bank names) is content, not scale furniture —
it keeps its own explicit width.

### Measure and proportion (2026-12-12)

One column for the whole site: `--page-max` is 1280px, the width of the front
frame, so the header, the openings and every report below them share one left
and right edge. Wider screens get margin, not wider charts. Inside it, size each
mark to its content, as a well-made financial page does:

- **A line chart keeps a chart's proportions**, about 1.8:1 to 2.8:1 for the
  plot. Never a full-width 4:1 ribbon: on a full-width card the readout or rail
  stands beside the plot (`SectorTrend` does this from a 900px card with a
  rail, from 1000px with one to three series; `TimeSeriesChart` and
  `TrendChart` from a 1000px card via `.chart-split`), and beside a rail the plot takes
  the rail’s height, 320–480px, instead of leaving an empty band under it.
- **A bar list caps its track** (`Attribution` at 880px), so a value is never
  a screen-width away from its label.
- **Reading text is 15px**, secondary lines and readout labels 14px, notes and
  sources 13px, axis ticks 13px. Nothing a reader needs is set smaller.
- Six key figures take three columns, two rows; prose stops at 80ch.
- **Look at the whole page, not the chart.** No card alone in a row meant for
  two or three (a lone last card takes the row), no blank half-rows, and cards
  in a row share one height. Panels in a set divide evenly: two or four go two
  across, never three with one left over. A side table is a card the height of
  its chart. Check by screenshot at desktop width before calling a page done.
- **Switching what a block shows never changes its height.** The front frame's
  lead lays the other measures' headline, figure, lede, links and source line
  into the same cells as invisible copies (`Lead` `alts`, `FrontChart`
  `holdHint`/`holdSources`), so each row is as tall as its tallest version and
  the band below never jumps. A new switchable block does the same; measure
  every option at 1440, 1100, 900 and 390px before calling it steady.

### Sector chart dimensions

The sector workspace sets one plot-height contract: full-width histories 320px,
comparison-grid histories 280px, narrow charts (container up to 540px) 260px,
and individual small-multiple panels 180px. Shared wrappers consume
`--sector-chart-height` through `data-chart-plot="history"` or `"facet"`; outside
sector pages their existing height prop is the fallback. Legends/readouts and
source notes stay outside the fixed plot so wrapped text does not shrink data.
Four-series facets get a full-width card rather than a tall half-width card
beside a single plot. Categorical rows, waterfalls and sparklines retain the
space their marks need; the history-height rule does not apply to them.

## The chart kit and the metric registry (2026-12-10)

Charts are drawn by the shared components in `app/components/`, led by
`SectorTrend`; `scripts/check_chart_kit.py` fails a new route-local recharts
import and any smoothed curve (`type="monotone"` draws values that were never
published). Route-local charts that predate the kit sit on a shrink-only list.

A figure shown in more than one place is defined once in
`app/lib/metric-registry.ts`: label, format, precision, cadence, calculation
window, basis and source. Pass `metric="roe"` to `SectorTrend` and it takes the
format from there and prints the built caption ("%, monthly, trailing 12 months,
from the published YTD ratio · net profit / average equity · BDDK monthly bulletin,
Table 15") as its source line. Don't type a basis into a chart description
when the registry has it, and don't add a `ChartFoot` under a `SectorTrend`
whose rail already shows the latest values and their change.

## Choosing the mark (read this BEFORE adding a chart)

**The mark answers the question the title asks.** A finding the mark cannot draw
is a finding the chart has not made — if the title says "−₺0.40 trn in the week"
and that move is three pixels of the plot, the title is a claim the reader must
take on trust. Pick the form from the question, then check it against these.

- **Composition is a share chart; a stack is not a trend chart.** For "who holds
  the book", default `StackedArea` to shares (bands to 100%): it is the only
  inflation-neutral view — a band can only grow by taking share. Levels stay
  reachable (the size of the book is a real question), but they stop being what
  the reader meets first. Only the bottom band of a stack has a flat baseline, so
  a stack can never show four trends: when each series' own shape is the point,
  use small multiples with a shared scale.
- **Name the growth basis and choose it for the analytical question.** Use
  nominal balances for balance-sheet size and composition, constant-FX growth
  for lending momentum, and inflation-adjusted comparisons where purchasing
  power changes the interpretation. Constant FX is not real growth. Preserve
  access to existing real comparisons and disclose the deflator's lag, but do
  not force a second real chart beside every nominal balance or make real
  contraction the default headline for every sector analysis.
- **A weekly Δ gets a Δ mark**, not a level chart with a Δ in the title: a signed
  strip (per group, zero-centred) beside the level, with the 4w/13w columns that
  say whether one week is noise.
- **Colour follows the entity, never the code table.** One group, one colour, on
  weekly and monthly charts alike. Pass the original English label to
  `seriesColor()` when resolving bulletin codes: weekly and monthly codes can
  mean different groups. Resolve fallback positions before range filtering.
  Consumer products, maturity brackets and currency groups follow this same
  registry in bars, stacks, line histories and small multiples.
- **Values live beside the mark, not on top of it.** Prefer a readout rail —
  a fixed column, populated at rest, updated on hover — to a floating tooltip
  that occludes the bands it describes and takes its numbers away on blur.
  Line charts (`SectorTrend`, `TrendChart`, `TimeSeriesChart`) share one
  interaction (2026-12-11): `usePlotFocus` maps the pointer, mouse or finger,
  to a period through the plot's own gridline; the readout heading reads
  "Latest · date" at rest and the focused date otherwise, with a crosshair and
  a dot on each line. A finger keeps the reading after it lifts. Each readout
  entry pairs the colour with the series name, so a colour is never the only
  key.
- **Nothing moves under the pointer** (2026-12-19). Any text that changes as
  the pointer crosses a plot (a readout's date, value, change or lag note) sits
  in `SteadyText` with every string it can show as `sizes`: it reserves the
  width of the longest, never wraps, and a note kind the series can show keeps
  its line when it has nothing to say. A slot that grew a line pushed entries
  onto a new row and the plot jumped (22–87px on four sector pages). The daily
  `hover-shift` job in `healthcheck.yml` (`web/scripts/check-hover-shift.mjs`)
  moves a real mouse across every chart and table and fails if anything moves.
- **Bands are separated by the surface, not by a border** — a 2px gap in the
  surface colour between stacked fills; no outlines.

Worked example, on real rows, with the arithmetic:
`2026-07-12-composition-chart.html`, in the local design archive
(`docs/design/` — kept on disk, not versioned; see the register there).

**Comparison surfaces** (`/cross-bank`, `/banks`) add two rules of their own:

- **Rank is not distance.** A rank-coloured cell hides how FAR apart two banks
  are. Where the page's job is to compare, put the metric on a real value axis
  (the `/cross-bank` scorecard: peer ticks + IQR band + median + the picks as
  dots) and let the grid be evidence, not argument. The grid's colour is five
  named steps (`scoreToTile`: each a fifth of the banks shown, full token at the
  ends with `--card` ink, 22% tints inside) — a continuous ramp capped at a 26%
  tint (until 2026-12-19) left most cells the same pale pink and sorted
  nothing. Cells print bare locale-formatted figures; the header states the
  unit once. The scorecard (`Scorecard.tsx`, rebuilt 2026-12-19) prints each
  pick's value in that same tile beside the strip, so the two surfaces share
  one colour language; the strip itself carries no text. It replaced the
  "peer frame" vital cards: their medians are the Group median column and the
  frame's size, assets and HHI one context line, so the section has one type
  scale.
- **A rank needs a stated peer set.** Any rank, median or axis must name the
  population it was computed over, and the reader must be able to change it
  (the peer frame). Ranking a ₺11bn digital bank against a ₺8.7trn state bank
  without saying so is a lie of omission.

## Sector workspace (2026-09-13)

The eight routes (`/`, `/credit`, `/deposits`, `/liquidity`, `/asset-quality`,
`/capital`, `/profitability`, `/market-risk`) share a financial analytics workspace
inside the navigation shell, as does `/funding` (2026-12-11). Funding and liquidity
is the chapter for deposits, liquidity and the repricing gap; `/deposits`,
`/liquidity` and `/market-risk` stay as its detail pages, off the menu, with a
breadcrumb back to the chapter (`parent` in `app/lib/sector-pages.ts`). This
contract holds until phase 3 moves them to chapters. This replaces the old no-boxes sector
brief. Use the cool ground (`--background`), white analytical panels, fine full borders and
8–10px corners. Panels identify related analysis; avoid boxes inside boxes.

`sector-report.tsx` owns the report shell, `SectorOpening`, `SectorMetrics`,
`SectorGrid` and `SectorPanel`. Route server components retain the queries and
calculations. `sector-contents.tsx` owns reading position; `SectorTrend` owns chart
interaction. Static topic names and related routes live in `sector-pages.ts`.
Database concepts and implementation plans never become visitor-facing headings.

The opening combines a compact title/date header, one labelled period
selector and current indicators, then leads straight into the first charts.
Topic navigation takes no room in the page: `SectorContents` is a side rail of
short stacked lines in the left margin, just beside the content column, one
per section, set high (about a ninth of the window below the bar). It is
hidden at the top of the page and appears once the reader scrolls into the
sections; the current section's line is longer and in the accent colour, its
name shows beside it while the page moves, and hover, keyboard focus or a tap
(phones) opens every name. No panel behind the names, and nothing in the rail
lies over the content; the page keeps its centred column (a left gutter that
pushed the content right was tried and rejected 2026-12-15: it broke the
proportions). Where the margin has room for the names (from 1800px) they open
into it, to the left of the lines. Narrower, only the lines show; each names
its section in its tooltip, and a touch screen opens the list on a tap. The same rail carries a bank page's five views (`BankTabs`); there
it is shown from the top, since the views are the page's navigation, and the
current view's line is the long blue one. Pages that open with the front
frame (home, the chapter journeys) pass `front`: its lead and "Who moved?"
are the rail's first two lines. A single dated assessment follows those charts: a readable lead
paragraph and all supporting notes grouped under short financial-topic headings.
Keep the lead and notes together, never split them into a banner and a later
block. Use a neutral panel, normal-weight prose with a bounded line length and
topic links; do not repeat the KPI row or collapse substantive analysis.
The history selector changes
charts, not the latest-period indicators. Four indicators use
four columns when there is room, six use six only on wide desktop; use two
columns on phones. Align metric labels and figures. Preserve essential dates
and basis notes, but consolidate text that repeats the adjacent indicator.

Each chapter answers a financial question. Loans pair nominal/real growth with
the currency-and-inflation waterfall; deposits separate currency and maturity;
liquidity separates regulatory ratios from funding; asset quality connects
stages, flows and coverage; capital connects adequacy, components and leverage;
profitability starts with returns and margins; market risk separates currency
positions, repricing and scenarios. Use the financial terms themselves, never
internal Now/Drivers/Evidence labels. Cross-links belong after the analysis.

Use 32–36px page titles, 22–24px chapter headings, 17–18px chart titles, 14–15px
explanatory copy and 13px source notes. Familjen Grotesk carries prose and headline
figures; compact data comparisons take tabular figures. Normal chart axes use 14px,
constrained facets 12px. Full series names and exact values belong in HTML outside
the plot. Do not shrink or truncate them to make a chart fit. Use 20–24px panel
padding and a regular 16–20px gap; choose panel proportions from the actual content.

`SectorTrend` supports combined histories for crossings/comparison and shared-scale
facets for individual bank-group histories. It pairs histories with full-name
current comparisons, using a right rail only when the container has room. All
groups remain available, with keyboard/pointer highlighting, clear null gaps,
lagging disclosure dates, exact values, data tables and CSV/image exports.
Ranges use rounded data-driven ticks. A line axis may crop with readable labels;
bars/areas preserve a zero baseline. Explicit regulatory/analytical references
must appear as labelled drawn lines and be included in the domain. Distinguish
BDDK's 12% capital target from the 8% statutory minimum. Regulatory constants come
from the existing domain definitions; do not invent new thresholds for design.

Signed bars/waterfalls explain contributions and rate scenarios; product
composition uses shares plus an amount view. Credit SME contributions remain a
subset of commercial lending, never an additional summand. Distinct LCR, NSFR
and leverage scales use separate plots. Retain group deltas explicitly when
replacing a chart whose old component supplied them by default.

Preserve every distinct measure, series, breakdown, table, scenario, reporting
basis, source, filter and export. Exact repetitions may be consolidated. Duplicate
historical/high-low tables may use a labelled disclosure while their histories,
latest levels and original comparisons remain available. Substantive analysis
stays in the normal reading flow. Keep daily, weekly, monthly and audited
quarterly bases distinct; `null` never becomes zero. Threshold methodology may
use a disclosure. Signal conditions, observations and evaluation states live
in the admin-only `/admin/signals` research workspace; sector pages retain their analyses.

Validate actual desktop and phone rendering: no page-wide horizontal overflow,
clipped labels, orphan half-rows, narrow value columns or gratuitous empty panels.
Verify real source-backed data, charts, range controls, group filters, tooltips,
exports and keyboard focus. Content preservation and passing tests are necessary;
neither replaces visual inspection. Research rationale and before/after inventory
are private in `docs/knowledge/2026-09-13-dashboard-research/` and
`docs/knowledge/2026-09-13-sector-redesign/`.

**The mark has to fit the data, not the idea.** A decomposition that sums to a
total is a stacked area — *unless a component can go negative*, in which case a
stack silently misstates the total. `/liquidity`'s reserve buffer is the case in
point: the CBRT's own net FX is negative for 42 of 150 weeks, so it is drawn as
three lines (gross / net / net-excl-swaps) with the two gaps shaded and a zero
line (`app/liquidity/ReserveBuffer.tsx`, Recharts range areas). Check the range
of every component before choosing a stack.

**Every figure has an observation contract.** At page level, `<DeskHeader>`
prints an `ObservationRail`; whenever the clock changes inside the page,
`<CadenceBand>` repeats the hand-off. An observation names at least its cadence
and date, and adds the relevant window and basis. Role labels (`current`,
`structure`, `audited`, `early-warning`) say why several clocks legitimately
coexist. Daily, weekly, monthly and quarterly figures must never look like one
simultaneous snapshot merely because they fit in one row.

When unlike-frequency series enter one calculation, use `alignLatest()` from
`app/lib/cadence.ts`: cut all inputs at the earliest latest observation, then
take each input's last value at or before that common cutoff. Preserve `null`;
never convert missing data to zero or nowcast a slower series merely to fill the
latest weekly date.

**Never mix cadences in one Δ column or vital band.** A weekly Movers table takes
weekly rows only; a daily series (net CBRT funding) gets its own daily band. A
monthly published funding ratio and a weekly computed TL ratio are separate
bands even when both are loan-to-deposit measures. Pair the "prev" row off a
SINGLE-series array — long-form rows (`{period, bank_type_code, value}`) put
another group at `.at(-2)`, not last week.

**Compare like with like — the same BASIS, not just the same cadence.** The same
quantity often exists twice: sector CAR is 16.34% in the BDDK monthly bulletin and
16.02% in the audited Σ/Σ filings. Subtracting one from the other (`/capital`: is
the hybrid stack bigger than the buffer?) silently flatters or damns the answer.
Compute both sides on one basis and print which.

**When a metric legitimately has several bases, one module owns them and every
label names its own.** Loan-to-deposit exists three ways here — BDDK's published
TL+FC monthly ratio, our computed TL-only weekly ratio by ownership group, and a
bank's own audited quarterly one — and all three once printed as "Loan / deposit",
so `/deposits` showed a comfortable 91% while `/liquidity`, one click away,
flagged 97%. `app/lib/ldr.ts` now holds the label, the source-and-cadence note,
the threshold and the pointer to the sibling figure for each; surfaces import,
never retype. Different thresholds are fine and often right (the TL book is
judged at 95, the blend at 100) — the flag prints which basis its rule tests.

**One metric, one number — never print a home-made version of a published one.**
If the source publishes the metric, that figure IS the page's figure. A derived
effect is applied to it as a **delta**, not computed as a rival. (`/profitability`
nearly shipped a hand-rolled ROE of 25.8% — net profit ÷ average equity — in the
band beside BDDK's published 24.7%. The demand-book counterfactual is now a cost
in pp *against* the published ratio.) Two numbers for one thing is a bug even when
both are right.

**A cumulative source must be de-cumulated before it is read as a month.** The
BDDK income statement is year-to-date (net profit 0.09 → 0.17 → 0.29 → 0.36), and
every ratio built from it — ROE, ROA, NIM, OPEX — is a YTD figure annualized. For
"what happened this month", subtract last month's YTD, and remember **January IS
the year to date**. A YTD average cannot show that May's net interest income rose
₺98bn while the profit fell.

**Derived aggregates reconcile against the source's own total, and fail loudly.**
A bridge assembled from fixed `item_order` positions drifts silently the day the
source renumbers a line. Check the sum against the reported total on every render
(`|bridge − reported| > tolerance`) and print a data-quality flag INSTEAD of the
chart when it breaks. A page that must survive a cron cannot fail quietly.

**Print the step, don't average it.** A twelve-month "drift" that spans a
discontinuity is not a trend, and extrapolating it is arithmetic dressed as a
forecast. `/capital` detects the break from the series (`detectStep` — a move
3× the typical one), splits the year into the step and everything else, sizes the
buffer against the POST-step slope, and names the window it used. When a page
cannot attribute a break, it says so.

## Shell (do not re-implement per page)

`app/layout.tsx` renders a white page with `Nav.tsx` on top and nothing beside
it — no rail, no sheet. Pages start directly with `<main>` and set their own
measure (`max-w-*`); a page that wants a full-bleed band simply leaves that band
unconstrained.

`Nav.tsx` is one bar (2026-12-12, overhaul direction A):

- **The masthead** (60px): the mark, five routes (Sector, Banks, Compare,
  Markets, More), the search box and the language and theme controls. Compare
  is one page and links straight to it; the other four open a **menu card**
  anchored under the button, never a full-width sheet: each page with a
  one-line `blurb`, pages with sub-pages listed beneath their name. The current
  route carries a 3px ultramarine underline. The card opens on a 90ms hover
  rest or a click, fades in over 150ms with a 4px rise (none under reduced
  motion), swaps in place when the pointer moves to another button, and
  closes 180ms after the pointer leaves, when the page scrolls, on Escape
  (focus returns to its button), on an outside press and on navigation.
- **Search** is always visible: on a desktop at the right of the bar ("/"
  focuses it), on a phone between the mark and the menu button, with results
  as a full-width sheet under the bar. Banks by ticker, name or alias in either
  spelling; measures by their common names (NPL/TGA, CAR/SYR…) to their
  chapter; pages by title (`lib/site-search.ts`).
- There is **no per-section page row** any more. An item with sub-pages
  (Economy, Non-bank, News) keeps one sub-page row under the bar.

The bar is **pinned on every page and every screen**; a sub-page row scrolls with the page.
`Nav.tsx` publishes its height as `--nav-h`; a page's own sticky toolbar docks
at `top: var(--nav-h)` (`PageHeader`), and
`html` sets `scroll-padding-top` to it so anchors land below. Pin at most one
page layer under it. Chapters and bank pages pin nothing under the bar: their
section rail (`SideRail`) is fixed at the window's side, not under the bar. Never pin a second element at `top: 0`.

The section list lives once, in `SECTIONS`. The most specific matching href
wins, so `/non-bank/share-of-banking` marks "Share of Banking", not also the
`/non-bank` overview beside it.

## The front frame: how a page opens (2026-12-26)

Every page with measures opens the same way, on white: the dateline, one computed
finding as the headline with its figure and chart, a band of the page's measures
(a click makes one lead), the sources and where to go next. The body follows on the
cool ground. Home and the sector chapters build it with `ChapterJourney`; the economy
section and the data pages with `EconomyFrame`.

A data page outside the economy section (`/digital`, `/funds`, `/non-bank`, `/rates`,
`/regions`, `/deposits`, `/liquidity`, `/market-risk`) brings:

- its own registry and `EconomySpec` in `lib/<page>-measures.ts` (4 or 6 measures, so
  the band has no hole on a tablet), with `crumbs`, `anchors` and `next`;
- chart titles of about 45 characters at most: on a phone the title and the cadence
  share two lines;
- a body of `SectorSection`s inside `<div data-sector-report data-chapter>`, each
  opening with sentences computed from the series, a chart beside its table, and long
  tables in `FullTable`.

A page whose subject is a list or a tool rather than a measure (`/banks`, `/cross-bank`,
`/ownership`, `/actions`, `/products`, `/regulation`, `/news`, `/pipeline`, a call
transcript) opens with `ListPage` (`components/front/ListFront.tsx`): the same dateline and
type, the page's name over one computed statement, what the page is and how fresh it is
beside it, and four or six summary figures as a band that does not switch anything. The bank page
keeps its own opening (`Overview.tsx`) on the same white through `<SectorReport front>`:
the whole overview, and the head alone on the other tabs. Prose pages (`/data`, `/methodology`, `/about`, `/privacy`) use `TextPage` from the same file.

Do not open a page with `ReportHeader` and a `SectorMetrics` card: that is the older
frame. Only `/lab` and the unpublished `_franchise` still use it.

## The opening block (designed 2026-11-30, not built)

The home page opens on a full-bleed, square-cornered ultramarine block: a
dated line, a headline that states the finding, the hero chart drawn in white
with its first and last values labelled, and a row of headline figures, each
with its own date. The draft is `<Opening>` in
`app/components/front-page/FrontPage.tsx` on the `design/front-page` branch
(PR 109). Rules:

- The headline is two computed claims (rule 7), never typed —
  `openingClaims()` in `app/lib/front-page.ts`: the year's nominal loan growth
  (weekly) and the run of the NPL ratio (monthly). When the data does not
  support a finding, the block falls back to the topic.
- Every figure in the row names its cadence and date — weekly, monthly and
  audited figures sit side by side and must not read as one snapshot.
- Colours are the `--block` tokens: `--block` `#2236D4` light / `#1D2DB0`
  dark (deeper, so it doesn't glare on the night page), `--block-foreground`
  white (8.25:1 / 10.2:1), `--block-muted` `#D3D8FF` for captions (5.9:1 /
  7.3:1). Add both pairs to `check_contrast.py` when the block is built. Nothing else on the site sits
  on a coloured field.

## Chapters (designed 2026-11-30, not built; phases 3–4 reuse them)

Below the opening, a page is a column of chapters beside a contents list
(above it below `lg`). Each chapter (draft: `<Chapter>` in
`app/components/front-page/FrontPage.tsx`, PR 109) is in this order:

1. **The finding as the heading** — "Every bank group's NPL ratio is higher
   than a year ago", not "NPL ratio". Computed by a builder in
   `app/lib/front-page.ts` from the same rows the figure draws. A builder
   returns the chapter's topic instead when the rows don't support a finding,
   and every branch is a whole sentence template, so the Turkish catalogue can
   phrase each case without slotting a direction word into it.
2. **A computed lede** — two to four sentences with the operands: dates,
   levels, the group that moved most. A sentence whose operands are missing is
   left out, never printed with a dash.
3. **The evidence** — one figure: a `TrendFigure` line, small multiples
   (`<Panels>`/`<Panel>`, one shared domain when the panels compare the same
   ratio, own scales when they don't — and the caption says which), share bars
   (`<ShareBars>`) or a table (`<DataTable>`) where a reader compares banks.
4. **A caption and the way on** — source, basis, what a break or a grey line
   means, then the link to the full analysis page.

`TrendFigure` is hand-drawn SVG, not Recharts, because this grammar wants tick
labels on their gridlines, the heading's operands marked on the line, named
reference lines and a shared domain across panels. One axis, recessive grid,
no legend box (context series are grey and named in the tooltip), a break at
any null or a gap over 1.6 cadence steps, and a crosshair tooltip on hover and
on arrow keys.

Measure: the page uses the top bar's own width and gutters (`WRAP`, 1440px with
16/24/36px gutters), so the content lines up with the bar; ledes cap at 68ch.

Reference: direction C in the 2026-11-30 canvas (see *Process*).

## The brand mark

A **compass** in navy→blue gradient: an open "C" ring, a pointer needle, a centre
hub, two orbital dots that read as an "i", and a lower swoosh. Navigation for the
Turkish banking sector, inside the initial.

Brand palette — used by the mark and the social card **only**. It is not a UI
palette: the UI's blue is ultramarine (`--primary`). The mark predates Front
Page and has not been redrawn; its navy and mid blue sit comfortably beside
ultramarine. `scripts/make_brand_assets.py` still grounds the social card on
the retired paper colour (`#F7F8F6`) until the mark is revisited.

| | | |
|---|---|---|
| `#0D1B2A` | ink navy | wordmark, deepest gradient stop |
| `#1F2E4A` | deep navy | hub, needle |
| `#2D5B8C` | mid blue | ring, swoosh, tagline |
| `#7FA0BF` | light blue | gradient highlight |
| `#E6EEF6` | pale | — |

**The source of truth is a single PNG: [`scripts/brand/carthago-mark.png`](../scripts/brand/carthago-mark.png)**
— the mark keyed to transparency. Every asset (`favicon.ico`, `icon.png`,
`apple-icon.png`, `opengraph-image.png`, `twitter-image.png`, `public/logo.png`) is
**composited from it** by [`scripts/make_brand_assets.py`](../scripts/make_brand_assets.py),
so the mark can never drift between uses. To change the logo, replace that one PNG and
re-run the script — never hand-edit a generated asset. `favicon.ico` must stay RGBA or
the Next build rejects it.

Everything is transparent so the mark blends with whatever is behind it — the browser
tab bar, the white page, the dark page — rather than sitting in a box. The compass
still has navy elements (ring, hub, needle) that sink into the dark page, so the nav
swaps to **`public/logo-dark.png`** in dark mode: the same mark tonally lifted (each
pixel's lightness raised toward white, hue and chroma preserved) so it reads on the dark page.
Both variants come out of the generator; the swap is a `dark:hidden` / `hidden dark:block`
pair in `Nav.tsx`. `apple-icon.png` is the one exception to transparency (opaque white
square): iOS renders transparency as black.

## Process

Design work starts from a named direction and this file — not inline tweaks.
For a new direction, produce divergent prototypes on real data first. The
canvas that chose this system shows three directions on real D1 rows, with C,
"Front Page", picked:
<https://claude.ai/artifact/Dt2ABBVLBH3Ax3kM6qijW2>. Iterate by naming the
defect, verify by screenshot against this file.

**File the artefact.** Every mockup goes in `docs/design/mockups/` as
`YYYY-MM-DD-<slug>.html` (or a dated folder) plus desktop/mobile screenshots,
and gets a row in `docs/design/MOCKUPS.md` — the register of what was designed
and whether it shipped — **in the same change**. That whole archive is **local
only** (gitignored): it ran to ~16MB of superseded iterations and serves no
reader of the public code. Filing the artefact still matters — design work is
expensive to redo and cheap to forget — it just lives on your disk, not in the
repo. Never put a mockup in `web/public/`: that directory is served, so it
deploys to carthago.app.
