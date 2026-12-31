# Statements and footnotes as one dataset

Every table of a bank's BRSA report, read from the PDF alone, in the layout of
the reporting forms, each figure with a verdict. TBB's workbooks are only the
answer key of one accuracy test; no figure and no layout decision at run time
comes from them. Participation banks are read by the same code.

**State (2026-12-31): built, local files only.** No D1 table, no R2 object, no
workflow, nothing on the site. Publishing any of it needs Salim's go.

## How it runs

```bash
python scripts/graduations/build_note_dataset.py --capture-db <ledger.db ...> \
    --pdf-dir <dir with BANK_2025Q4_u.pdf> --out <dir> --excel --keep <dir>
```

Input is the capture ledger (`backfill_document_capture.py`) and its PDFs. Give
a bank's year-end and its later reports in one run, they confirm each other.
A filing takes about 16 CPU-seconds. `--keep` lets a stopped run continue.

| Step | Module |
|---|---|
| main statements, every printed period | `statement_tables.py` |
| footnotes, paired by the printed heading | `note_tables.py`, `note_table_headers.py`, `note_table_grid.py` |
| the 156 table layouts (names only, no figures) | `note_table_catalogue.json` |
| page check, evidence, verdict | `note_table_validator.py` |
| sums and links between tables, learned from the reports | `note_table_rules.py` → `note_table_rules.json` |
| planted errors, to measure the validator | `note_table_faults.py` |
| SQLite and Excel | `note_table_dataset.py` |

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

The page check reads the PDF again and does not use the reader's notes. Rules
are learned from the solo year-end reports of at least four banks and kept only
if they hold in the other reports; `--learn` repeats this.

## Tables of `bank_report_tables.db`

| Table | One row for |
|---|---|
| `report_filings` | a filing: unit, tables read, and where every printed number went (in the layout, kept as printed, or left out as a row number or note reference) |
| `report_tables`, `report_columns`, `report_rows` | the layout; `prior_of` marks the prior-period copy of a table |
| `report_figures` | a figure: `printed_value`, `amount_tl_thousand` (NULL for percentages and per-share values), `period_type`, `verdict`, `evidence`, `source_page` |
| `report_row_labels` | the bank's own words for a row |
| `report_other_figures` | tables, rows and columns the layout has no name for, as printed, without a verdict |
| `report_figures_named` (view) | figures with their names, for reading |

A cell the bank left empty has no row; a printed dash is 0.

## Measured (132 reports of 38 banks, 2025Q4 and 2026Q3)

| | proven | read | doubtful |
|---|---|---|---|
| deposit, development and investment banks | 68.3% | 28.2% | 3.5% |
| participation banks | 63.2% | 32.4% | 4.4% |

- **Planted errors** (16 reports, solo and consolidated, both groups): 95.8%
  of the spoiled figures turn `doubtful`; 0.24% stay `proven`. A wrong
  digit, a wrong sign and a lost figure are caught every time. What slips through is
  mostly two swapped columns or periods under a heading the page prints badly,
  and it lands in `read`.
- **Against TBB** (19 banks, 2025Q4 solo): 0.93% of `proven` figures differ. Of
  30 groups of differences looked up on the page, the PDF printed ours in 28.
- **By eye**: 200 random figures compared with the page image. All values and
  rows right; three column names wrong, none of them `proven`; their causes were fixed afterwards.
- **Where the printed numbers go**: 64% in the layout, 29% kept as
  printed, the rest row numbers and note references.

Consolidated reports and participation banks have no outside answer key; for
them the planted errors, the page check and the bank's next report are the test.

## Known gaps

- `DENIZ` 2025Q4 solo (the file is a KAP cover page), `PASHA` 2025Q4 and `QNBFB`
  2026Q3: no usable PDF.
- The equity statement is missing in nine reports: all four of ISCTR, both
  `AKBNK` 2026Q3, and one consolidated report each of EMLAK, ICBCT and TSKB.
- `TEB` loans by risk class: two columns are shifted (`form-04`, `form-05`,
  columns 16 and 17).
- About a third of the printed figures stand in tables, rows or columns the layout
  has no name for (segment results, fixed assets, provisions in the bank's own
  form). They are kept as printed but not named or checked.
- Interim reports print fewer tables than year-end ones, about 58 against 101.
