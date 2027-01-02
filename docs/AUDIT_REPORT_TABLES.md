# Statements and footnotes as one dataset

Every table of a bank's BRSA report, read from the PDF alone, in the layout of
the reporting forms, each figure with a verdict. TBB's workbooks are only the
answer key of one accuracy test; no figure and no layout decision at run time
comes from them. Participation banks are read by the same code.

**State (2027-01-01): built; every report since 2020 goes to R2
`state/report-tables/`** (`build-report-dataset.yml`, approved by Salim). No D1
table and nothing on the public site; either needs Salim's go. `/admin/coverage`,
"All report tables", shows for every report whether it was read right.

## How it runs

```bash
# every report since 2020, in Actions (R2 credentials needed)
python scripts/graduations/build_note_dataset.py --fetch --excel --out <dir>
# from a capture ledger and PDFs on disk
python scripts/graduations/build_note_dataset.py --capture-db <ledger.db ...> \
    --pdf-dir <dir with BANK_2025Q4_u.pdf> --out <dir> --excel --keep <dir>
```

`--fetch` takes the PDF from R2 and captures its text for the time it is read.
Where R2 holds an English translation, a file whose tables are pictures, or nothing
(all of 2020 and 2021, all of `TSKB`, some of `AKBNK` and `FIBA`, `DENIZ` 2025Q4), it takes
the Turkish original from the regulator's public registry (`turkish_filing.py`); the reader
knows Turkish names only. Seven filings the registry lists but does not deliver as a PDF come
from the bank's own page (`BANK_PAGES`), and 45 whose registry copy is a scan, an error page or
another report from the Banks Association's archive of the banks' reports
(`bank_report_copies.json`): the bank's own document, never the association's tables. Some of
them are Word files, which LibreOffice turns into a PDF. A copy of every original taken from outside is kept in
R2 at `state/report-tables/sources/<BANK>/<PERIOD>_<kind>.pdf` (`--originals` stores the ones still missing and reads nothing)
and is used when its source does not answer. The name is never that of an acquired report, so no extraction takes it for one.

Three kinds of files hide their text and are read in their own way:

- Fonts that do not say which sign is which letter (`TAKAS` 2022Q1, `AKBNK` 2020Q1; `TFKB` 2022Q3 for the Turkish letters only, "AlÕnan"):
  the list is put back (`coded_fonts.py`).
- Tables drawn as outlines or cut into pictures (`FIBA`): each shape is compared with labelled letters, and the words
  are written into the file unseen, so every later check works as on any report (`drawn_tables.py`). A shape that resembles no letter is left out.
- Tables that are one photograph each (`FIBA`, most of its notes on capital, liquidity and credit risk since 2023Q4): cut into words,
  every figure read seven times by Tesseract with another stretch or contrast, and kept only when six readings say the same
  (`pictured_tables.py`). The readings so far stand in `pictured_tables.json`, the figures in doubt looked up on the page; each belongs to
  one picture, so another copy of the report does not get them. A new quarter is read during the run and leaves a doubtful figure empty;
  `scripts/graduations/read_pictured_tables.py` then adds it to the file. A few older ones were typed in by eye (`typed_tables.json`).

What a person settled by looking at the page stands in `note_table_review.json`: a figure, a
column order, or "read right although the checks contradict it", each with the page and the
reason. Such a figure is `read` with `eye` in its evidence. The entry holds the count and the
sum of what the reader had found; if that changes, it lapses and the log of the run names it.

Give a bank's year-end and its later reports in one run, they confirm each
other. A filing takes about 16 CPU-seconds. `--keep` lets a stopped run continue.

In Actions all banks are read in sixteen parts on as many machines (`--shard 2/16`; a bank
is never split); named banks get a machine each, so a correction to a dozen of them takes as long as the one with the most reports. Each part goes to R2 `parts/`, then `publish_note_dataset.py merge`
makes one dataset of them, compares it with the one it replaces
(`note_table_changes.py`: figures no longer read, read for the first time or
changed, in the log; also rows (`gap:`) and whole columns (`column gap:`) that the quarters before and after have and this one lacks, and the notes that stand
only under the bank's own columns although the layout has them, `own columns:`) and removes the parts. If a part fails, "Re-run failed
jobs" repeats that part only. PyMuPDF keeps some 70 MB a report, so the four reading
processes are replaced after every 32 reports.

| Step | Module |
|---|---|
| main statements, every printed period | `statement_tables.py` |
| footnotes, paired by the printed heading | `note_tables.py`, `note_table_headers.py`, `note_table_grid.py` |
| the 173 table layouts (names only, no figures) | `note_table_catalogue.json` |
| the printed row a failing total asks for | `note_table_gaps.py` |
| page check, evidence, verdict | `note_table_validator.py` |
| sums and links between tables, learned from the reports | `note_table_rules.py` → `note_table_rules.json` |
| planted errors, to measure the validator | `note_table_faults.py` |
| the subject of a table that has no layout | `note_table_topics.py` |
| SQLite and Excel | `note_table_dataset.py` |
| corrections made by hand | `note_table_review.py` → `note_table_review.json` |
| figures a report states in a sentence: branches, staff, free provision | `note_table_sentences.py` |
| why a table of the layout was not read | `note_table_unread.py` |
| one line for each report: there, read right, in doubt; the tables of each | `note_table_status.py` → `status.json`, `tables/<BANK>.json`, shown in `/admin/coverage` |

## The verdict

| Verdict | Meaning | Use |
|---|---|---|
| `proven` | The page prints it there, its row, column and period are named, **and** a sum, another table or another report confirms it | yes |
| `read` | The page prints it there and nothing contradicts it, but nothing else can test it | yes, knowing that |
| `doubtful` | The page, a heading or a sum contradicts it | no |

Sums alone never prove a figure: two swapped columns keep every total.
`evidence` lists what speaks for the figure (`across column row`) and, after
`!`, against it. A later report that prints another figure (`!report`) is
usually a restatement, so the figure drops to `read`, not to `doubtful`.

What can confirm a figure (`evidence`): a learned sum (`down`, `across`), the total
printed under its own rows (`down`), the same figure in another table under the
same name (`other`) or the same subject and period (`twice`), the bank's next or
previous report (`report`).

One report may group thousands with a dot on some pages and with a comma on others (`TFKB`
prints statements as 35.425 and footnotes as 35,425): the mark is decided page by page. Where one table mixes them
(57.575 beside 58,241, `DUNYAK` 2022Q2), an amount with three decimals is a full amount (`_amounts_in_full`).

The figures follow the page, not the reader's first guess. If the printed headings
name other columns, a row stands in other columns than the rest, or a whole table is
headed with the other period, it is moved (`right_columns`, `right_cells`,
`right_period`). A move is made only if the page names the new place and no doubt is left.

How a heading confirms a column, when its words do not stand over the figures:

- Halves printed one under the other are checked apart; a table that runs over to the
  next page keeps the names it was given on the first one.
- Columns between two named ones are named by position, if there are as many as the form has.
- A heading line that prints all the names one after the other, in the form's order, names them all.
- Two names of one thing count as one: "Donuk alacaklar" and "Takipteki krediler", "RAT" and "Risk ağırlıklı tutar",
  "3. aşama karşılık" and "Özel karşılık", "TCMB" and "T.C. Merkez Bankası" (`ONE_NAME`, `_WRITTEN` in `note_table_headers.py`).
- Two periods over the columns are never two subjects of a form, nor two currencies: such a table is another one with
  the same row names, and is left to the form it fits (`_by_period`, `_by_currency`).
- The prior period may stand beside the current one in the same rows; its copy of the form is filled from there (`_beside`).
- "Cari Dönem … 31 Aralık 2020" over a table is the prior period if the same words stand over a table of 2021 on this page or the page above (`years_before`: `AKBNK`, `ODEA`, `DENIZ`).
  So is a day alone, "31 Aralık 2020", over a table whose heading names no period (`dated_alone`). Without the other table the year may be the bank's slip, and nothing is moved.
- A line "Cari Dönem (31.12.2023)" right over the first row wins over the dates of another table above it (`_period_of_its_own`, `KLNMA`).
- A risk weight is never a remaining maturity, though both tables print the same risk classes (`conflict`, `HSBC`).
- Credit risk (`form-24`) and counterparty risk (`ek-46`) by risk weight name their rows alike: the last title above says which of the two a table is (`weights_so_far`).
- A table whose figures are nearly all below 100 and have decimals is none of a form of amounts (`_in_percent`: average interest rates of `ALNTF` under the row names of fair values).
- A table of one row is taken only under its title and both periods: inside another block, over the next note or as text (`_row_before_title`, `one_row`). "T.C." begins no title.
- The provisions of stage 1 and 2 (`form-33`) stand among the loans by class and, with the same two row names, among the expenses of the year: the words over the columns tell them apart (`_SUBJECTS`).
  They are read by their pattern, each stage in the column of its own class and a dash or nothing in the other (`_by_stage`): banks print them as the last rows of the loans, over two
  lines, with "Genel Karşılıklar" or a row of their own between, and with no period over two columns, which then are of this one.
- A column only this bank prints may close a sum across the row (`ISCTR` accruals), if it
  closes at least four rows in five of those that failed.

How two tables with the same rows are told apart:

- A form that has a double must be announced by its title: lease receivables and lease liabilities, assets held for sale,
  investment property and intangible assets print the same movement rows (`_TITLED`). Words that only one of two doubles
  prints decide between them (`_TOLD`, `_SIDES`).
- Where a page prints a period over the figures, that period decides. A table that only continues over a
  "prior period" table takes no period from its place on the page.

How a row finds its place in a form:

- A name may run over up to three printed lines, above or below its figures. A line belongs to the row whose name it completes; the reading
  in which most rows of figures have a name is taken (`_names`, `_one_way`).
- Figures may stand a few points above the name of their row (`TSKB` 2022Q2, `ICBCT`): they go to the name below when it is clearly the nearer
  one, at least twice on the page (`_names_under_figures`). By their order alone a whole table slides by one row, and its sums still hold.
- Where the page draws a rule under every row, the rules decide: all lines between two of them are one row, wherever the name and the figures stand in the cell
  (`_between_rules`; `FIBA` own funds, `GARAN` maturities). Used only when at least six spaces hold figures, and 80% of them one figure per column.
- One row printed uneven on two lines is one row: a number with half of the figures over the name with the others (`FIBA`, equity: `_join_number_lines`); so are dashes
  on the line of the name over figures beside its number (`ALNTF`), and a number on the first line of a name over the figures on its second (`YKBNK`: `_join_dashes`),
  and dashes a few points over the figures of the same row (`ALNTF`: `_one_row_of_figures`). Figures a few points above or below the last line of their name
  are of that name (`_names_under_figures`, `_figures_under_names`, `KLNMA`). Rows the capture left outside the table come back where each figure stands in a column (`_rows_beside`),
  or the same columns set apart again and again (`ZIRAATK` 2022Q4: `_join_repeated_halves`). Joined only when together they fill the columns of the rows beside them.
- A total that does not hold asks for the missing row: a printed line no form row took, between the right neighbours, with exactly the difference in every
  column and a name like the form's or its number (`fill_gaps`). Figures alone, or a name alone, fill nothing.
- Small numbers are figures unless they count like column names ("1 2 3 4", "0 20 50 100"): in million TL whole rows had been taken for headings.
- Words the file keeps without blanks ("TeminatMektupları", `SKBNK` 2023Q2) are parted at the capital letter (`unglued`).
- Figures that the page prints in the middle of their columns (`EMLAK`) are matched by their middles.
- The last rows of a table are kept when only one of their cells is filled, and a numbered list right under a table does not cost the table.
- Rows with the same name in the current and the prior table are told apart by the rows that follow them.
- Remarks and numbers in a name do not count: "Toplam risk tutarı (3, 6, 9 ve 12'nci satırların toplamı)" is "Toplam risk tutarı" (`bare`).
- A row the bank prints in another order than the form, or under a second name, fills the empty row of the form if no other row could (`_settle`).
- A row that holds two rows of the form, or only half of one, stays the bank's own: "T.C. Merkez Bankası ve Diğer Bankalar", or "İkamet amaçlı" and
  "Ticari amaçlı" where the form has one row for mortgages (`more_or_less`). Its figure would be wrong under either name.

How a broken table gets its headings:

- A block without a heading of its own takes the one above it. On the same page the columns are matched by where they end
  (`_by_edges`), on the next page by their number. A piece of a row's name over a block is no heading (`_goes_on_below`).
- The second half of a long table is looked for near the first, in the same period. It may print one column fewer, or its
  derivatives centred between columns (`_between_columns`).
- A heading that was lost is taken from the prior-period copy of the same table printed right below (`_heading_of_the_twin`).

How a note printed in another shape is read:

- One column where the form has two periods: the period over it, or the report's own (`_one_period`).
- The currency sensitivity (`ek-kur`) has the effect on profit and on equity for each period, in any order. Only the case of a
  dearer foreign currency is read, and the page must say so (`_currency_effect`); its first column is filled only where the bank prints the percentage.
- The capital adequacy table without a grid, and tables the page capture takes for text, are found by where their figures end (`_own_funds`, `_unseen`): two rows, one column, dashes only, or a title,
  both periods and a single row. A title the block above took for its own last line is given back.
- A note printed under another title than the form's is known by it (`_ALSO_TITLED`), and may then hold fewer of the form's rows. The last three rows of the liquidity ratio have a form of their own and no
  title: they stand with the table they close (`_UNDER`).
- Rows whose name the bank leaves blank or words differently are told by their printed number, where the numbers around them fit and the row stands between
  them (`_by_number`: the prior table below numbers its rows the same way).
- The sign U+2010 before a figure is a minus (`ISCTR`).
- A table the page shows as a picture (`FIBA`, associates, 29 tables of 2023 to 2026) and a few figures in a table of blanks (`ISCTR`) are typed from the page into `note_table_review.json`, with the rows of the
  bank's own under `own`.

How the main statements are read (`statement_tables.py`): a third date beside the two (opening balances after a restatement, `KUVEYT` 2020Q4) is left out; each period may stand on its own page; nine months and the last three
may be the only two columns; an equity part the bank prints without a figure keeps its place. The other comprehensive income
statement has no layout of its own and is kept as printed.

Errors of the bank itself. When a sum fails but every figure of it is read in full and the page prints them so, the slip is the
bank's: the figures stay `read` and the evidence names the failed sum (`in_full`). A figure read from a picture never gets this benefit.

The page check reads the PDF again and does not use the reader's notes. Rules
are learned from the solo year-end reports of at least four banks and kept only
if they hold in the other reports; `--learn` repeats this.

A table whose current figures repeat the bank's earlier report for the comparative date was read
from the prior-period column and is `doubtful` (`stale`), although every total holds in either column. The same is asked of
every page alone, and against the bank's other reports of the year, which print the same year-end: the log of a run names
those pages ("periods exchanged?"). On a second page without a heading this is the only sign.

## The state of a report

`status.json` beside the dataset, one line for a report, the first that fits:

| State | Meaning |
|---|---|
| `unread` | no table could be read; the reason is named |
| `check` | a main statement lacks a period (one the bank does not print is in `NOT_PRINTED`, looked up on the page) or its TL, FC or total column, lacks a row that 95% of the reports of its group (deposit or participation banks) have and most of the bank's own do (one it names and leaves empty keeps its name without a figure; one whose name is nowhere in the statement, while every row of figures there has its place, is in `report_rows_not_printed`: both by `empty_rows`; `ROW_NOT_PRINTED` holds what was looked up on the page), has fewer than 70% of the tables the bank's reports of that kind usually hold (a new bank's first four reports aside), or one figure in fifty or more is `doubtful` |
| `doubts` | some figures are `doubtful`; the tables are named with their page |
| `hand` | nothing is doubtful, and a person's eye read or settled some of the figures |
| `clean` | nothing is doubtful |

### Which tables a report lacks, and why

A note that was never read leaves nothing to doubt, so its absence is looked for (173 of 1,211 reports lacked the capital
adequacy table until 2027-01-02 and no check said so). `tables/<BANK>.json` lists every table of each report:

| In the list | Meaning |
|---|---|
| read, with its figures proven, read, doubtful or settled by eye | the table is in the dataset |
| `own` | the bank prints the note with columns of its own; kept as printed in `report_other_figures` under the note's `table_id` |
| `unread` | the names of its rows stand on that page, over figures that belong to no table: printed and not read |
| `expected` | the bank prints the note in its other reports of that kind of quarter and this one seems to lack it; with a page where a table with the same row names is kept as printed |
| `none` | the report prints the note's title and says there is nothing to give ("Bulunmamaktadır", or not due at this quarter); the page is that sentence's |
| (not listed) | nothing speaks for it being in the report |

`PRINTED` (60% of the row names, weighted by how rare they are, on two pages in a row) was set on 290 reports. Rows that many notes
share must stand near the note's title; so must a note of one row. A note read in none of a bank's reports is found by this check alone, as `expected` has nothing to compare it with. `none` needs the title in both directions (every word of it printed, no other subject in it), a sentence of
refusal before the next title and no amount between; 115 cases were looked up on their pages. A note a report leaves out is recorded in `_LEFT_OUT` after a look at it.

The capital, leverage, liquidity and funding tables have rows set by law: one that this report lacks and the others of its group have is
listed too (`partial`, `lost_rows`), unless the bank names it and leaves it empty.

## Tables of `bank_report_tables.db`

| Table | One row for |
|---|---|
| `report_filings` | a filing: unit, tables read, and where every printed number went (in the layout, kept as printed, or left out as a row number or note reference) |
| `report_filings_unread` | a filing that could not be read, with the reason: its absence from the other tables is a gap, not a bank that did not report |
| `report_tables`, `report_columns`, `report_rows` | the layout; `prior_of` marks the prior-period copy of a table |
| `report_figures` | a figure: `printed_value`, `amount_tl_thousand` (NULL for percentages and per-share values), `period_type`, `verdict`, `evidence`, `source_page` |
| `report_row_labels` | the bank's own words for a row |
| `report_other_figures` | tables, rows and columns the layout has no name for, as printed, without a verdict; `subject` says what they are about |
| `report_sentence_figures` | a figure the report states in its text and in no table: branches (in Türkiye, abroad, total), staff, free provision; with the sentence, the page, the year-end before and a verdict (branches also stand in the year-end note by country: `note` in the evidence) |
| `report_tables_unread` | a table of the layout that was not read although its rows are printed: `printed`, `own columns` or `similar`, with the page; or that the report says it has nothing to give: `none` |
| `report_rows_not_printed` | a row of a main statement that the report does not print (`DUNYAK` has no "Beklenen zarar karşılıkları giderleri"): no figure is missing there |
| `report_figures_named` (view) | figures with their names, for reading |

A cell the bank left empty has no row; a printed dash is 0.

## Measured (133 reports of 38 banks, 2025Q4 and 2026Q3)

| | proven | read | doubtful |
|---|---|---|---|
| deposit, development and investment banks | 83.4% | 16.2% | 0.4% |
| participation banks | 83.2% | 16.4% | 0.4% |

- **Planted errors** (188,906 in 18 reports, solo and consolidated, both groups):
  97.1% of the spoiled figures turn `doubtful`; 0.27% stay `proven`. A wrong
  digit, a wrong sign and a lost figure are caught every time. What
  slips through is mostly two swapped columns or periods under a heading the page
  prints badly, and it lands in `read`.
- **Against TBB** (19 banks, 2025Q4 solo): 0.9% of `proven` figures differ, 1.9%
  of `read`, 4.8% of `doubtful`. The largest groups of `proven` differences were
  looked up on the page: the PDF prints ours (TBB shifts or swaps columns, or the
  bank prints percentages rounded another way).
- **Older reports** (12 reports, 2022Q4 to 2025Q2, which the rules never saw):
  81.9% `proven`, 0.8% `doubtful`; 46 solo reports gave 82.0% and 0.7% with an earlier version.
- **Doubts against the page image**: 12 tables with doubtful figures (before the last
  round of fixes): ten were read right and the page check had not understood the
  heading, two had real errors.
- **By eye** (an earlier version): 200 random figures compared with the page image. All
  values and rows right; three column names wrong, none of them `proven`; their
  causes were fixed afterwards.
- **Where the printed numbers go**: 75% in the layout; most of the rest is kept as
  printed, with a subject for about nine figures in ten; the others are row numbers and
  note references.

Consolidated reports and participation banks have no outside answer key; for
them the planted errors, the page check and the bank's next report are the test.

## Known gaps

- Of the 1,706 reports since 2020, one is not read: `ANADOLU` 2020Q2 consolidated. It is a scan of paper without a text layer, in the registry and in the archive alike.
- Reports the registry does not list for a bank and quarter are not in the dataset: it follows the registry, and
  `status.json` shows no cell for them.
- `PASHA` 2025Q4 and `QNBFB` 2026Q3 have no usable PDF in the measured set.
- Tables, rows and columns of the bank's own (segment results, provisions in the
  bank's own form) are kept as printed with a subject, without a verdict.
- `doubtful` is cautious: many of these figures are read right, but the heading over
  them is broken over lines in a way the page check cannot settle (`form-19`,
  `form-21`, the equity statement of AKBNK 2026Q3 consolidated).
- A bank may print a figure the form has no place for, such as risk weight %2 in `form-07` (`KLNMA`): it is kept as printed.
- When a page breaks a table so that its last rows stand in a block of their own, those rows
  may be kept as printed instead of in the layout (`VAKBN` `form-04`, `ALNTF` `ek-46`; about ten tables in the 133 reports).
- Interim reports print fewer tables than year-end ones (median 73 against 115).
- Rates printed as a range ("1.26-2.52", `GARAN` interest rates by currency) are kept as printed: the form holds one figure a cell.
