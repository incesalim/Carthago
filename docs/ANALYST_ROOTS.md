# Under a large change, and beside it

What the reports themselves say is behind a bank's largest changes, and what moved without anybody looking. No model, no D1, no cost beyond reading R2.
It is the first of three steps: this one finds what code can find; a cheap model may later be asked only about what it leaves **open**; a strong model only judges a file already prepared.
A model's finding is worth its price only if it is not on this page already.

```
the base's topics (ANALYST_BASE.md)  →  roots: the note that adds up to the line, the bank's own sentence  →  told / named / open
every other row of the notes         →  scan:  unusual for the bank and for the other banks                →  rows nobody looked at
the text of the report               →  text:  sentences no earlier report prints                          →  new facts
                                     →  events: who left, what the auditor qualified, what was sold or bought →  rows with a kind and a day
```

Code in `src/analyst/roots/`, run by `scripts/analyst/find_roots.py`; `analyst-research.yml` with `base_only=true` and `roots=true` runs it for every bank that filed `period`.
A research run writes the same page for its bank. The output is encrypted like every other result of that workflow.

## Roots

- **A breakdown has to prove itself.** A table of the note is the breakdown of a line only if its parts add up to it in this period's column and in the comparative. Banks lay these notes out as they like, so this is the only test that holds for all of them.
- **A quarter is the difference of two reports**, for the parts as for the line. Where the earlier report's note does not add up, the months since January stand against the same months of last year, and the page says so.
- **The margin and the capital ratio have no such note.** Their parts come from the base's bridges: volume and rate by product, profit and risk-weighted assets by kind.
- **Sentences with an amount and last year's beside it** ("8.000 TL (30 Eylül 2025: 11.000 TL)") are read as figures, in the unit the report prints.
- **Status.** `told`: a sentence of the report speaks about it. `named`: parts with names of their own carry at least half of the change. `open`: the largest part is "other", or only says that more loans went bad or more were made. Open is the list a model may be paid for.

## Odd rows

The 59 tables whose rows name a product, a customer, a counterparty or an instrument. Tables that cut the same book by maturity, currency or risk weight are left out, and so are derivative legs: their cells jump whenever a contract comes nearer.
Lira and foreign currency are looked at together. A row is odd if all of these hold:

| Test | Limit |
|---|---|
| Large for the bank | 3% of equity for a stock, 0.5% for a quarter's flow |
| Unusual for the bank | 4 times the change it stays under in three of four quarters, and the largest of its history (at least six earlier changes) |
| Unusual that quarter | 4 times the other banks' usual distance from the median change (at least eight other banks) |

Changes are measured against total assets, so inflation does not make every row odd. Doubtful figures and rows no longer printed are not judged.
If another row of the table moved the other way by about as much, it stands beside the finding: that is where the money came from.
If the comparative in the new report is not what the bank printed at the time, the bank laid the table out anew; the row is kept, marked as a change of classification, and comes last.

## Events

What stands only in sentences. A report has 500 to 1,000 sentences, nearly all of them the same every quarter, so the text as it stands is of no use to an analyst. `events.py` turns each sentence that reports an event into a row: kind, day, page, the sentence, and whether an earlier report had it. Rules only.

| Kind | Told by |
|---|---|
| opinion, auditor | the basis of a qualified opinion; "another audit firm" audited the year before |
| deal, capital, subsidiary | shares bought, sold or transferred, a merger, a listing; the bank's own capital raised; money put into its companies |
| people | chairman, board, general manager, deputies, committees: left, came, died |
| npl_exit | bad loans sold or written off, and what that did to the ratio |
| funding, rating, dividend, legal | loans signed, issues, redemptions; ratings; the general meeting's decision on profit; penalties and lawsuits |
| rule | the bank's own sentence on what a rule did to its capital ratio |
| valuation, restated, after | projects not revalued; last year's figures rearranged; anything dated after the period end |

- Most kinds count only with a day in the last year. Without one a sentence is the bank's history or its habit; a deal or an appointment without a day counts where an earlier report shows that it is new.
- The same event is recognised by its day and its words, or by its figures where it has no day. So bad loans sold "since January" are news each time the amount grew.
- Unlike the notes, the interim activity report at the end is read here: ratings and resignations often stand only there.
- `roots_<period>.md` lists them bank by bank, `events_<period>.md` by kind across the banks.

## New sentences

Compared with the previous quarter, the last year end and the same quarter of last year, without figures and dates; 60% of the words in common is the same sentence. Kept are those on a provision, a change of method, a merger or transfer, a penalty or lawsuit, a sale of bad loans, capital, an issue, or an inflation estimate, and those among the events after the balance sheet date. The interim activity report at the end of the PDF is not read.

## What it cannot do

- It says what the change consists of and what the bank says about it. It does not say why customers stopped paying.
- Interim reports print bad loans by kind of movement and customer, not by sector. Sectors are in the year-end reports only.
- Events: the lowest week of the liquidity ratio (a table, not a sentence) and departures told only by a table of names are not found. The sentence is quoted, not judged: a fine of 1.7 billion TL and a committee seat are both an event.
- Sentences are only as good as the PDF's text layer; where R2 holds the English translation (TSKB) the Turkish original comes from BDDK's registry, and a bank without either keeps its tables and loses its sentences.

## Measured, 2026Q3, unconsolidated (2027-01-01)

- 38 banks in three to ten minutes on the runner (the longer when BDDK's site is slow; its downloads stop after five minutes together). 56 topics to answer for: in 6 the report itself speaks about the cause, in 25 the notes name the part, 25 stay open.
- The open ones are mostly new bad loans (the notes give the amount, not the borrower) and a growing loan book under the capital ratio.
- 238 printed figures of the page (parts, pairs, odd rows) looked up on their PDF page: every one there, the 40 sums over columns apart, which no page prints. The 48 odd rows of an earlier version were read on the page one by one; what that showed is now a rule (rewritten comparatives, rows not printed).
- Known case: VAKBN 2025Q1, the release of 11 billion TL of free provisions. Found in the first topic, with the bank's sentence and page. The model had needed about $0.14 to $0.63 for a bank.
- A cause most banks shared: BDDK's decision 11286 of 13 November 2025 ended the fixed exchange rate for risk weights and the relief on securities losses from 1 January 2026. It is quoted only under a ratio that fell over a span in which the relief ended: three banks' pages.
- **Events**, 36 reports of 2026Q3 at hand: 203, of which 82 no earlier report had. Four banks drawn by lot (`PASHA`, `EMLAK`, `TEB`, `KLNMA`) were read and their 25 events written down before the first rule: the first version found 18, the present one 20 (missed: a listing decided more than a year ago, the registered-capital system, the second part of an old loan, a capital increase of an equity stake, a postponed meeting). That gain came after seeing the misses, so 18 is the fair score. Of 60 events drawn from the other 56 reports, read one by one, 58 were events. Sentences with a day of the last year that no rule took were read in six other reports drawn by lot: three bank events among them, the rest laws and the auditor's date.
