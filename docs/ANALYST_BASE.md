# The analyst's base

What Analyst V2 ([ANALYST_V2.md](ANALYST_V2.md)) stands on: every bank's ratios by quarter, its place among the other banks,
and the split of each important change. All of it is derived from the statement and footnote dataset
([AUDIT_REPORT_TABLES.md](AUDIT_REPORT_TABLES.md): 38 banks, 2022Q1 on, every figure with a verdict and a page).

```
bank_report_tables.db (R2)  →  items  →  measures  →  positions
                                  └──→  bridges
                    production lanes, BDDK totals, planted errors  →  checks
```

Code in `src/analyst/base/`, run by `scripts/analyst/build_base.py`. It takes about a minute, so nothing is stored: `analyst-research.yml` builds it on the runner from
one R2 read before the analyst starts. No D1, no KV, no R2 write, no model. The file (some 180 MB) is not put in the run's artifact, which is public.

## Layers

| Layer | What | File |
|---|---|---|
| Items | 216 quantities, each tied to the cells it stands in, some in two tables. A row is named by number and label, and the build stops if the dataset's layout changes. | `items.py`, `read.py` |
| Measures | 157 ratios in eight themes, written once as formulas: `400 * q(nii) / avg(...)`. `q` is one quarter, `ttm` four, `avg` the mean of two quarter ends, `avg5` of five. Each says what it does **not** tell. | `measures.py`, `evaluate.py` |
| Positions | Each ratio against all banks, against the closest peers (large deposit, smaller deposit, participation, development) and against the bank's own past; sector-wide or not; a score for how unusual it is; a sentence written by code. Banks are also added up first and then divided, over the banks that print every input. | `position.py`, `peers.py` |
| Bridges | The change of eight figures split into parts that add up to it: net profit by line, net interest income by volume and rate, ROE, CET1 ratio, NPL ratio and stock, assets, funding. What the parts leave open is a step of its own. | `bridges.py` |
| Topics | What the quarter was about: fourteen possible topics, ranked by what each did to return on equity or capital. | `agenda.py` |

The themes are profitability, yields, asset quality, loan book, economic sectors, funding, liquidity and market risk, capital.

## Topics of the quarter

The same rule ranks the topics of every report, so that the analyst starts from the same ones in every run.

- **Effect.** The steps of the ROE bridge give margin, fees, trading, other income, expected loss charge, other provisions, operating cost, tax and the rest in points of annualised ROE;
  capital is the change of the CET1 ratio; bad loans and watch-list (stage 2) loans have scales of their own, because they hurt profit only later. Each is measured over a quarter and over a year, and the larger one counts.
- **Own part.** Of each effect, the part beyond the median bank's. A move every bank shared still counts at half its size: it is a story, but a sector one.
- **Scale.** Divided by what is a large swing for that topic among the bank's peers (the 75th percentile over all quarters). A score of 1 is a large swing.
- **One story, once.** When margin and trading offset each other (swap cost moving between the two lines), they are told as one topic under the larger one. Tax counts only beyond the 30% that follows from the profit itself.
- **Must.** The first three with a score of at least 1. Of 1,208 reports (solo and consolidated counted apart) some 160 have none: an ordinary quarter.

Capital figures the dataset withholds are taken from the production table for the ranking, marked `read` (832 figures).
`build_base.py --agenda topics.csv` writes the whole ranking.

## What a figure is worth

- `proven`: the dataset proved it, or arithmetic against other items did, or a second table, a later report or the production lane prints the same.
- `read`: one reading of the page and nothing more. It may be used, with a warning. One `read` input makes the ratio `read`.
- `doubtful` in the dataset: never used. Where the total and the other lines of the income statement give the line exactly, that result is taken.
- Missing: the ratio has no value and says which input is missing. A missing line is zero in one case only: the printed total leaves nothing for it.
- A ratio on a base too small to mean anything (foreign currency loan yield of a bank without such loans) has no value either.

- A table read from its comparative column is withheld. Its sums hold, so only the bank's earlier report shows it: at least four in five of its
  amounts (or of its ratios, judged apart) repeat that report. Found at Dünya Katılım 2025Q3, where the figures had passed as `proven`; the same rule cleared every difference in the capital ratios (SKBNK, KLNMA).
- Every table that repeats an earlier report is kept in `base_repeated` with the quarter it repeats, for the checklist to name.

Costs are positive whatever sign the bank prints; the sums of the income statement settle it, and a statement that does not add up yields no costs.

## How we know it is right

The checks run with every build and stand in the run's log and in `base_checks`. `base_only=true` on `analyst-research.yml` runs them alone, lists the misses and plants errors.

Measured on 1,208 reports, 2027-01-01 (run 53137922840, about a minute):

| Check | Result | What a miss means |
|---|---|---|
| Same item in two tables of one report | 99.11% of 12,054 | one table misread, or two definitions |
| Figure against the same date in a later report | 97.31% of 69,718 | a restatement or a misreading |
| Printed three-month figure against the difference of two cumulative ones | 98.96% of 27,590 | the same |
| Tables that do not repeat the earlier report | 99.76% of 9,214 | 22 tables read from the comparative column; withheld |
| Production lanes, 21 items | net profit, leverage, standard loans and the capital ratios 100%; the others 98.1 to 99.9% | either side may be wrong: seen both ways |
| Solo assets of our banks against the BDDK sector total | 18 of 18 quarters, last share 97.5% | a missing or misread bank |
| The parts of a change add up to it | 97.57% of 4,367 | the bank's own statement does not add up |
| Planted wrong digits found by this layer alone | 41% of 400 | the dataset's own checks run before and are not counted here |

The last row is the honest limit: a wrong digit in a figure nothing else prints can pass this layer. That is why `proven` needs a second source or arithmetic, and why `read` is marked.

Of the values, 102,803 ratios are `proven`, 19,364 `read` and 44,537 have none (the item is not printed, mostly interim reports and bank types).
In 73 places a ratio jumps for one quarter and returns; those carry a warning.

## Known limits

- Ratios follow from what the reports print. Stage 2 thresholds differ between banks, so changes say more than levels.
- The margin with derivative and FX result takes in trading gains. It is not the swap-adjusted margin banks present.
- The interest sensitivity is a rough estimate from the repricing table: every item in the middle of its band, all rates moving alike.
- Sector exposure is printed in the second and fourth quarter only, and it is risk exposure, not loans.
- Interim reports of most banks leave out average rates, fair values of amortised-cost securities and, at participation banks, the repricing table.
- Own funds move for more reasons than profit: the CET1 bridge keeps dividends, deductions and relief measures in one step.
- Consolidated banks are compared with banks that print consolidated reports, so that fleet is smaller.

## Adding a ratio

One `_m(...)` line in `measures.py`. If it needs a new quantity, one line in `items.py` with the row label; `tests/test_analyst_base.py` checks the label against the
catalogue and evaluates every formula. Then run `analyst-research.yml` with `base_only=true` and look at its coverage and at the values of a few banks.
