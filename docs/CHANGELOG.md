# Changelog

Dated history of pipeline and dashboard changes, newest first. Each entry
records what changed, what it was measured against, and what it left open.
For the current state of the system see [PROJECT_STATE.md](PROJECT_STATE.md).

Entries before 2026-09 are in [changelog/2026-06-to-08.md](changelog/2026-06-to-08.md).

### 2027-01-02 — The BDDK bulletins load when BDDK publishes, not on a fixed evening

BDDK gives no release hour. The weekly load ran on Friday evening (23:00 to 00:30 Turkey time in practice, GitHub's schedule being late), while the new week was already out on each of the three Thursdays a
run looked. `watch-bddk.yml` now asks every 15 minutes on weekdays and starts the load once the new period stands in several tables, twice, five minutes apart. Started by the web Worker's cron trigger; the
old schedule stays as the fallback and says on Telegram when it found a release first.

### 2027-01-02 — The bulletin load asks BDDK four questions at a time

Nearly all of a load's time went into asking BDDK one request after another with a half-second wait: 170 requests and about 4 minutes for a month, some 3,080 and 41 to 45 minutes for a week, against 40
seconds for the D1 push. Four connections at once (`_http.in_parallel`), each with a quarter-second pause, left BDDK's answer times unchanged. Measured from a cloud container: a month in 24 seconds,
360 weekly requests in 44. The rows written to D1 are the same. The chart list is asked for only when a week is new. A request that still fails now stops the run before the month or week reaches D1; before,
the table was left out and the period counted as loaded.

### 2027-01-02 — The page cache moves from Workers KV to R2, and old builds' entries expire

Cache keys carry the build id and nothing removed the entries of earlier deploys: KV held 11.4 GB in 204k keys, $0.50 per GB a month, and grew with every release. The cache is now in the R2 bucket
`carthago-page-cache` (OpenNext's recommended store, $0.015 per GB) with a one-minute regional cache in front, and a lifecycle rule deletes entries 7 days after they were written. `/admin`'s *Purge cache*
empties the bucket. Details: OPERATIONS, "Page cache bucket".

### 2027-01-02 — Statement and footnote dataset: notes nobody had read, figures printed in sentences, a list of tables for every report

The comparison with the site's audit tables showed 173 of 1,211 reports without the capital adequacy table. The reader had never asked whether a note is missing, only whether the notes it read are right.

- **Every table that is not read now has a reason** (`note_table_unread.py`, `note_table_status.py`): its row names stand on a page and the lines belong to no table ("printed"), they stand in a table kept
  with the bank's own columns ("own columns", "similar"), or the bank does not give the note. A note is expected when the bank prints it in its other reports of the same kind of quarter. The log of a run
  lists them by note, bank and page; `status.json` holds them per report.
- **Read for the first time**: the capital adequacy table printed without a grid, each period on pages of its own (`_own_funds`); two-row tables, tables of dashes and one-column tables the page capture takes
  for text (`_unseen`); two tables in one block (`_two_in_one`); a note of two periods of which the bank prints one (`_one_period`); a title that stands inside a block, over its first row; the securities
  under "teminata verilen ... bulunmamaktadır"; the balances with banks under their other title.
- **The currency sensitivity note of every bank** (`_currency_effect`): most banks print the effect on profit beside the effect on equity, the form has the two periods side by side. Read only for a
  dearer foreign currency, as the words over the table or its columns say; a table for a dearer lira has the other sign and stays as printed (`ATBANK` prints both).
- **"There is none" is an answer** (`said_none`): a report that prints a note's title and says "Bulunmamaktadır", or that the note is not due at this quarter, lacks nothing. 39 notes that reports leave out
  without a word were looked up and recorded (`AKTIF`, `DUNYAK`, `ISCTR`, `KUVEYT`, `TAKAS`).
- **Rows set by law**: in the capital, leverage, liquidity and funding tables a row that the other reports have and this one lacks is listed (`partial`). It brought back rows of `DENIZ`, `SKBNK`, `ALNTF`,
  `ANADOLU`, `ODEA`, `FIBA`, `KUVEYT` and `GARAN`.
- **Found by asking what is missing**: the guarantees and acceptances of `AKBNK`, irrevocable commitments of `BURGAN` and `FIBA`, derivative liabilities of `ICBCT`, tables of a single row (`ALNTF`, `BURGAN`,
  `VAKBN`, `ISCTR`), prior tables headed "Cari Dönem" of the year before (`ODEA`, `FIBA`, `DENIZ`), the risk weights of `VAKIFK`, figures with the minus sign U+2010 (`ISCTR`, with the cash flow of 2023).
- **Wrong tables found the same way**: `HSBC` and `PASHA` had counterparty risk by weight in the form for remaining maturities; `ODEA` 2021Q4 had the loans by sector of 2020 as the current ones.
  Credit risk and counterparty risk by weight stood for one another in `KLNMA`, `EXIM`, `ATBANK` and `ICBCT` 2020Q2: the title above now says which it is (`weights_so_far`).
- **Names and figures at different heights**: rows slid by one or were lost where the figures stand a few points under, over or beside the last line of their name (`KLNMA`, `ALNTF`, `YKBNK`).
- **Typed from the page**: 29 tables on associates that `FIBA` prints as pictures, and 56 other tables corrected, confirmed or typed by hand, all in `note_table_review.json`.
- **Figures printed in sentences** (`note_table_sentences.py` → `report_sentence_figures`): branches in Türkiye, abroad and in total, staff, and the free provision, each with its page, its sentence and the
  year-end figure the bank sets beside it. They are checked against the bank's next report, its other report of the quarter and their own sum. No form of the Banks Association has them.
- **`/admin/coverage` lists every table of a report** (`TableList.tsx`, `/api/admin/report-tables`, `tables/<BANK>.json` in R2): verified, read without a second check, doubtful, settled by eye, printed but
  not read, expected and not found, not in the report; with its page, and the figures of the sentences below. One R2 object is read when a cell is opened, none with the page.
- **Every original R2 lacked is kept there** (`--originals`, `state/report-tables/sources/<BANK>/<PERIOD>_<kind>.pdf`; 851 files, 2027-01-02, approved by Salim): the Turkish reports of 2020 and 2021 and the
  originals of translations and picture files. They are never listed as acquired reports (`r2_storage.list_audit_pdfs` skips `state/`), so no extraction takes them.
- **The branch count of `ISCTR`'s interim reports** was read as 1, the one branch of a subsidiary in the Netherlands; `bank_profile.py` now reads "1.201 şubenin 1.179'u yurt içi". The stored rows of 2026Q2 and
  2026Q3 still hold the 1.
- Output version `note-tables-15`.

### 2027-01-02 — Statement and footnote dataset: notes no report had ever been read for

The check for missing notes asks a bank's other reports, so a note that was read in none of them stayed silent, and it skipped notes of a single row. A count of the notes read in no report of a sample showed the rest.

- **Provisions of the first two stages** (`form-33`, and its prior period as a table of its own, `form-33-onceki`): nearly every bank prints them under its loans by class and no report had them. The layout's row names
  carried an instruction of the reporting form ("Sadece karşılık ayıran bankalar …"). Read also where each stage has its figure in a column of its own and nothing in the other's (`ISCTR`, `BURGAN`: `_by_stage`).
  The same two rows among the expenses of the year are another note. Every line was compared with the page in the 859 reports at hand.
- **Empty rows of the main statements**: 82 reports were in `check` for a row that most others print. Nearly all of them name the row and leave it empty, or do not print it at all (`report_rows_not_printed`, `empty_rows`);
  the rest were read now ("PASİFTOPLAMI" as one word at `TSKB`, a row of `ZIRAATK` hidden by the empty one over it) or stay in `check`.
- **Profit shares from associates**: participation banks title `form-75` "alınan kâr payları", and no report of theirs had it (`TFKB`, `HAYATK` in the layout; `EMLAK`, `VAKIFK`, `ALBRK` by currency, with the bank's columns).
- **Notes of one row**: interest paid on securities issued (`form-78`), received from and paid to subsidiaries (`form-75`, `form-77`), where the page capture takes them for text (`one_row`), for the first row of the
  next note (`_row_before_title`: `ING`, `QNBFB`) or puts two of them in one block (`AKTIF`). By currency where the form has none, or the other way round, they are kept with the bank's columns (`ALBRK`, `ALNTF`).
- **The check covers both**: notes of one row, notes printed under no title of their own (`_OVER_ITS_COLUMNS`), and the words of participation banks ("kâr payı" for "faiz").
- **Prior counterparty risk by weight** stood in the credit risk form of `ISCTR` (2022Q4 and three more), `QNBFB` and `TAKAS`; a note under a table no longer ends its subject, and the forms for credit risk refuse a table titled
  counterparty risk. **Average interest rates** stood as the prior fair values of `ALNTF` 2023Q1 and Q2: a table of rates is refused where the form has amounts (`_in_percent`).
- Also read: loans by class of `TSKB` whose column of dashes is printed higher than its rows (`_lifted_dashes`), securities and derivatives of `ICBCT`, dividends of `VAKBN`, premiums of `TAKAS`, non-cash loans of `ANADOLU`.
- "Bulunmamaktadır" is understood under three more titles (`form-63`, `form-66`, `ek-121`).
- Typed from the page: earnings per share of `AKBNK` 2020Q4 and 2026Q3 (printed on the line of another row), two interest notes of `ICBCT` ("2.293" for 2,293), and rows of dashes with garbled names.
- **The tables `FIBA` prints as photographs** (`pictured_tables.py`, `read_pictured_tables.py`, `pictured_tables.json`): 292 pictures in 31 reports whose other pages have text, unread until now.
  Tesseract reads every figure seven times at different widths and sharpness; a figure counts when six readings agree, every other one was looked at on the page, and in a blurred picture all of them
  were, because there the readings can agree on a wrong digit. The kept file holds the result for the reports so far. A new quarter's pictures are read in the run itself, where a figure in doubt stays
  empty and a blurred picture is left out. The sums and the other checks of each note apply as everywhere.
- **Each bank's prior-period columns were set against its earlier reports**, which no check had done for `FIBA`, and every kind of difference was looked up on the page. Four faults of reading came out, all in
  tables whose sums had been in doubt: commas printed as words of their own were lost (interest rates, liquidity and leverage ratios a hundred times too high in about twelve reports), columns of "--" were set
  aside as sideways text, pieces of ruled or blurred lines were read as dashes, and the own funds of the year-end reports stood one row too low.
- **The rules of a page tell which lines are one row** (`_between_rules`): where a table has a rule under each row, the name's lines and the figures between two rules are one row, wherever the figures stand in the cell.
  It settled rows of `GARAN` that held the figures of the row above (remaining maturities, sources of the differences with the capital calculation, 2025Q4), and brought back rows and whole tables that the
  page capture had left out (`KUVEYT` 2023Q2 credit risk by weight, 50 figures before, 180 now) and the figures printed across merged columns in the funding table. In `TFKB` 2021Q4 the
  rows' own numbers had been stored as a risk weight, and a row was missing. Tried on 79 reports of 25 other banks: over 700 more figures, and every figure that went away was
  looked up on its page; on 66 further reports of 37 banks over 200 more, and nothing lost.
- From a second look at `FIBA`, quarter against quarter: seven rows of the risk weight tables that had lost their figures or held one dash (`_join_first_lines`), the leverage table's two periods exchanged
  in four consolidated reports of 2020 and 2021 (`_only_a_row_over_it`), pieces of dotted rules that the text of three reports gives as dashes (`_less_rule_pieces`), and the row of securitisation
  positions, which only `FIBA` prints in the two risk weight tables (added as row 1648, so their columns add up now). Three photographed tables with unreadable names typed from the page.
- From a list of the tables nearly every `FIBA` report has and a few lack: the two columns of 50% (plain and secured by property) in 22 risk weight tables (`_two_weights_of_fifty`), the counterparty and
  collateral tables of nine reports whose empty cells are ".." in the text of the page (`_dashes_read_as_dots`), the 2021Q2 capital table one row off (`_less_rule_pieces`), and some fifteen tables typed from
  the page. Guarantee letters in TL and in foreign currency (`FIBA`, `GARAN`) and the undivided legal reserve (`FIBA`, `SKBNK`) have rows of their own (1649 to 1651).
- A figure printed against its name ("toplamı)59.813.332") stands in its column again (`_figures_off_names`, one word in every thirty reports or so), and the same column names printed under two periods split
  in the middle when a period's name stands nearer to the other period's first column (`_complete_periods`; `FIBA` valuation adjustments, `ING` deferred tax).
- A table that goes on over the page with other columns takes its headings by where the columns stand, no longer by their number (`_carry_headers`, `GARAN` 2026Q3 funding table).
- **The leverage ratio is in one row in every report** (`form-22` row 623): one report in ten had it in the row of the heading above, where the analyst base does not look.
- Also: the equity table of `VAKBN` 2021Q2, which the second publish had lost; notes that end in "Bulunmamaktadır" on the line of their title (23); 17 one-row notes and 6 liquidity and funding tables typed from the page.
- Output version `note-tables-17` (`note-tables-16` without this and the photographs).

### 2027-01-02 — Statement and footnote dataset: periods exchanged on one page, and one bank at a time

Some 130 more reports of all banks were read before and after the changes, and every figure that went away or changed was looked up on its page.

- **Own funds with their two periods exchanged** on the pages that name no period (`_own_funds_columns`): `KUVEYT` 2021Q1, `ISCTR` 2021Q3 and `TSKB` 2022Q2 among the reports tried. The order of the columns was guessed from
  which one had more figures; now the page's own order stays.
- **A check for it in every report**: a page whose current figures are those of the last year-end, or what the bank's other reports of the year print as the year before, is named in the log of a run
  ("periods exchanged?"; `read_from_the_prior_column`, until now only for a table as a whole).
- **One bank can be read again alone**: `build-report-dataset.yml` with `bank` and `publish` puts the named banks in their place in the dataset (`note_table_dataset.replace_banks`) and leaves the others as they
  are, in minutes. It refuses when a report held before was not read this time, or when the layout lost a row. The `trial/` copies are gone. All banks are read in sixteen parts instead of eight.
- Also: rows lost beside a name of several lines (`ALNTF` 2020Q2), a total printed under "1 2 3 … 16" (`DUNYAK` 2021Q4), a row number beside the middle of its name (`_number_in_front`, `DUNYAK` 2023Q2), guarantee letters of one
  currency taken for all of them (`ALNTF`), half of the derivatives in the row of all (`ISCTR`, `ING`), "KKR" spelled out in a title (`TFKB` 2025Q4), and rows added later that took figures of another (`ICBCT` 2023Q4).
- **Two cash flow statements came back** (`EMLAK` 2022Q1 consolidated, `VAKIFK` 2020Q4): the third publish had lost them, because their two columns took the headings of the equity statement on the page before (`_carry_headers`).
- **Doubts that were the check's own mistake**: the running title "31 Aralık 2020 tarihli ... finansal rapor" taken for the current period (`ISCTR`, 1,192 figures of the own funds tables), the mark of a note taken for a figure
  (`TFKB`), and in `FIBA` the commas that stand as words of their own and the ratios printed half a line below their name (some 1,400 figures of the own funds and interest rate tables). The figures themselves had been read right.
- The same search, table by table through the longest lists of doubts, found **wrong figures** too: the last page of `TEB`'s own funds with its periods exchanged (seven reports of 2020 and early 2021: the column of the rule of 2014 had been
  given a period, `_own_funds_columns`), the non-cash loans by sector of `HAYATK` a second time as the prior risk profile (15 reports), and the prior effect on equity of `BURGAN`'s currency sensitivity taken from the current one
  (12 reports: the repair step moved a column that had been right; it may no longer put one printed column in two places, `_same_columns`).
- The fair value levels of `ANADOLU` 2020Q4 and 2021Q4 stood as the prior period's, with other columns, and the current ones were missing: a line of text stands between the headings and the first row (`_levels_over_a_subheading`).
- **A rate is compared with the other reports digit by digit** (`compare_reports`): 5.31 and 5.19 counted as the same figure, rounding of a lira. In the 17 solo reports of `ISCTR` 16 of 65,534 verdicts change, no figure does.
- **A typed figure the reader has come to read itself stands** instead of being reported for a second look (`ICBCT` `form-75`, `FIBA` `form-87`).
- **Named banks of `build-report-dataset.yml` are read on a machine each** (up to sixteen) instead of one after the other on one; the other banks stay as the dataset has them.
- **The comparison with the site's tables runs again**: it stopped at the figures out of sentences, which have no row to add up (`note_table_site._row_sums`).
- **Lost rows of the report dataset, found by the list of gaps** (a row the reports before and after have): a part that comes to the
  form's last row ends the table there (`KLNMA`: in at least six reports the last risk weights were the other period's, from the page
  overleaf); a note number between the two lines of a statement row is passed over (`VAKBN`, `ANADOLU`: rows 1.2 and 1.3 of the balance
  sheet were missing in seven reports); a sentence under a table gives the next one no period (`ODEA` 2025Q2: the lower half of the
  funding ratio); of two readings of one place the one that skips no row is taken (`ANADOLU`: guarantees in the non-cash loans); a name that ends on
  the line of its figures takes them (`ALNTF`: residents and non-residents of the foreign currency deposits).
  The rest was typed from the page, each block checked against its printed totals: funding ratios of `HALKB` 2024Q3 and `ALNTF` 2024Q2,
  maturities of `HSBC` 2021Q4 and `ZIRAATK` 2023Q4 and 2026Q2, off-balance totals of `AKBNK` at three year-ends, the leverage ratio of `DUNYAK`
  2024Q3, and single rows of `EMLAK`, `TFKB`, `ALNTF` and `AKTIF`.
- **More rows and tables that came back after the comparison with the site's tables**: a statement row whose name was not recognised is paired by
  the number printed before it (`_by_code`: two non-cash rows of `ALNTF`, total comprehensive income of `DENIZ`, 19 reports each); a name on three
  lines whose figures stand on the middle one (`_join_coded`); a figure its narrow column cuts in two (`_broken_figures`, totals of `EXIM`);
  a line ending in "T.C." no longer hides the heading under it (the prior repricing table of `EXIM`); "Diğer YP" over a column of dashes
  (the average interest rates of `ALNTF`, until now only with the bank's own columns); the prior column of the own funds where a sentence stands over the table
  (`ISCTR` 2025Q4, `ZIRAAT` 2022Q1) and the last page of the current one (`TEB` 2020Q1); the headings of the remaining maturities of `ZIRAATK`; and a ratio of `SKBNK` that stood under the title of the next part (`_own_funds_run_on`).
- **Branches**: the consolidated reports of `ISCTR` gave the 9 branches of its bank in Germany as its own, those of `TSKB` the branches of its subsidiaries, and the year-end reports of `ISCTR` and `QNBFB`
  the domestic branches as the total. The year-end note that lists branches by country (`year_end_note`) now gives them, and the split where a bank only says a total (`VAKBN`, `ZIRAAT`, `HALKB`, `KUVEYT`);
  elsewhere it is a second check, `note` in the evidence: 408 of 423 counts agree.
- **Two more lists in the log of a run**: `column gap:` names a table of a report that lacks a whole column its neighbours in time have, `own columns:` the notes kept
  with the bank's own columns although the layout has them, by bank (`note_table_changes.column_gaps`, `own_columns`).
- Every page of 297 reports was put into rows and columns by the code before and after: the only figures that went away were reference marks and numbers of sentences.
- Six more reports have rows typed or moved by eye (`AKBNK` 2026Q3, `ATBANK` and `AKTIF` 2026Q1, `VAKIFK` 2023Q4, `HAYATK` 2023Q3, `EMLAK` 2025Q1).
- The set-up of each reading machine has a time limit and starts again when the package server stalls: one machine had waited 23 minutes for it.
- And more needless doubts: balances named by a date ("31 Aralık 2025 249 27 397", `ALNTF`, `ODEA`), a table printed for both signs (`ATBANK`), a ratio alone on its line (`AKTIF`), the prior table headed "Cari Dönem: 31 Aralık 2023" (`DENIZ`
  2024Q4, `ODEA` 2021Q1).
- **The log of a publish names more losses** (`note_table_changes.py`): notes that lost four or more figures no longer read on their page, until now only main statements, and rows with a figure in the quarters before and
  after and nothing in the one between (`gaps`).
- Output version `note-tables-18`.

### 2027-01-02 — /ownership rebuilt

- The force-directed network is replaced by an area chart of who owns the banks (width = share of assets, height = stake), the largest owners and their countries, a register that opens to all shareholders and
  companies, a bank by line-of-business matrix, and the institutions banks own together. `OwnershipNetwork`, `OwnershipRadial`, their libs and the `d3-force` dependency are removed.
- Holder names are attributed to owners in `web/app/lib/ownership-registry.json`. The old exact-match aliases split Kredi Kayıt Bürosu into three entities and missed VakıfBank in JCR Avrasya.
- KAP is still read every Saturday and the page follows it. `healthcheck.py` now reports a shareholder of 1% or more that the registry does not know.

### 2027-01-02 — The site's audit tables beside the report dataset

- **`compare-report-dataset.yml`** (manual) puts every figure of the audit tables the site uses beside the same figure of the report dataset: the seven statements row by row, capital, liquidity,
  currency position, repricing, non-performing loans and loans by sector cell by cell (`note_table_site.py`). Both come from R2; no D1 row is read and nothing is written. Two programs that read the same
  pages independently are the strongest check either has: each difference is an error of one of them, or a difference of definition.
- The regulator's list of reports is asked three times before a part of a dataset run gives up; one slow answer had ended a whole part.

### 2027-01-02 — Statement and footnote dataset: main rows nobody had read, misprinted figures

The third published run left 219 of about 13,000 main statements with a doubtful figure. All were compared with their pages, and the comparison showed a second
kind of error that no check saw: a row that was never read leaves nothing to doubt.

- **Main rows that were missing**: the total of the balance sheet in `AKBNK`'s 2026 reports (its name runs off the page), `ANADOLU` 2020, `EXIM`, `VAKIFK` and the consolidated `TSKB` reports
  ("PASİF TOPLAMI"); `ING` 2025Q4 "II. İTFA EDİLMİŞ MALİYETİ …"; lease liabilities of `TFKB` 2025Q4; names over three lines whose middle one the capture leaves out (`EMLAK` 1.2, 1.3, 16.3 and 16.4,
  `TSKB`); "1.1.9 Diğer (5.VI.3)" in `ICBCT`'s cash flow; rows called only "Diğer" with one dash.
- **Main rows that stood elsewhere**: `TEB` 2025Q2's net profit (row 25.1 stood in its place), lease liabilities under factoring (`DUNYAK` 2025Q2, 2026Q1) and derivatives one or two rows too high (`VAKIFK`
  2021Q4 to 2022Q4), the capital increase of `VAKBN` 2021Q2, `ODEA` 2021Q2's "III. Yeni Bakiye", and `ICBCT` 2020Q1's net profit, which the bank numbers like the row before it.
- **Misprinted figures** are read as the amounts they are: a bracket never closed ("(23,476") is a minus, mixed or doubled marks ("3.872,238", "(33.,639)") are whole numbers, two figures printed without a
  blank ("304.009.803120.914.499") are two, a blank inside a figure ("88. 459") is none. In a sentence, in earnings per share and in ratios nothing changes.
- **New check in the status of every report** (`note_table_status.py`, `lost`): a row of a main statement that 95% of the reports of its group have and this one lacks puts it in the state `check`, on
  `/admin/coverage` too. A row the bank names and leaves empty keeps its name in `report_row_labels` and has no figure. The log of a run also lists the rows a bank never has.
- **The prior year's table of `AKBNK`'s year-end reports** (fixed assets, headed "Cari Dönem Sonu: 31 Aralık 2022") is the prior period's now.
- **Twelve more tables corrected or confirmed by hand**, each with its reason in `note_table_review.json`.
- **Ratios stay ratios.** The rule for a figure with the other mark ("18.771" in a report that writes "7,865") takes it for an amount only where the line or the lines beside it speak of no ratio, no
  percentage and no earnings per share. Three decimals in a column that prints them throughout (`TEB`'s shareholders, in TL) stay decimals.
- **Compared figure by figure** before it went out: 789 reports read with the published code and with this one, 2.9 million figures. 399 figures on the pages differ: 205 thousands marks, 56 lost minus signs,
  62 note numbers and 1 half figure that were no amounts, 29 row codes of rows read for the first time, 20 glued pairs, 11 broken figures, 15 figures never read before. Every new figure stands on its
  printed page. The comparison also found what the new rules had first made worse (`TEB`, `EXIM`, `AKTIF`, `ZIRAAT`, `ISCTR`, `TSKB`, `GARAN`, headings joined to the row below them); all of it was put right.
- **Every run is compared with the one before it** (`note_table_changes.py`): reports added and gone, figures no longer read or read for the first time, changed signs and marks, and every changed figure of
  a main statement, in the log of the merge step.
- **`/admin/coverage` shows one list at a time**: "All report tables (since 2020)" or "Data used on the site (since 2022)", with a sentence on what each is (`CoverageLists.tsx`, `?list=site`).
- Output version `note-tables-14`.

### 2027-01-01 — /admin/agents shows the analyst as it is

- **Research analyst** names its checklist, causes and events beside the model's investigation, with today's counts; a test compares them with the code.
- Its form offers the free scan of every bank, and that is what Run does unless it is turned off.
- **Analyst memo**, the first generation, is marked "Not in use" instead of "Live": no Run button, no alarm for its old failure, and the dispatch route refuses it.

### 2027-01-01 — What stands only in sentences becomes rows the analyst can search

Salim: the text of the reports is in the system as a heap and not fit to give to the analyst. It is sorted now ([ANALYST_ROOTS.md](ANALYST_ROOTS.md)).

- **`src/analyst/roots/events.py`**: each sentence that reports an event becomes a row with its kind (15), day and page, and whether an earlier report had it. Rules only, no model, nothing stored.
- `find_roots.py` shows them on the bank's page and, by kind across the banks, in `events_<period>.md`.
- **Measured**: of 25 events written down by hand before the first rule 18 were found at once, 20 after the misses were seen; 58 of 60 drawn at random were events.
- An amount a report in million TL prints in full ("1.713.897.558 TL") is no longer labelled as millions.
- Left open: the lowest week of the liquidity ratio, departures told only by a table of names.

### 2027-01-01 — The checklist looks at cash, the group and who stands worst; its success rate is corrected

Of 68 findings of a human reading the analyst still missed 26. Those the dataset can show are covered now ([ANALYST_WATCH.md](ANALYST_WATCH.md)).

- **36 questions, 101 ratios** (32 and 86): whether the report's own figures are this quarter's, money tied up in other companies and projects, where the money went, whether the interest booked is collected (cash flow statement).
- **The group's capital and leverage** from the consolidated report, where it is thinner than the bank's.
- **Tables a bank did not renew** (`base_repeated`): (nearly) every cell equal to an earlier report's. 13 since 2020, the liquidity table more often than any other; no ratio is taken from them.
- **Standing** (`rank`, `apart`): among the worst tenth and worse than a year ago, or far outside the others. A slide spread over years is never a rare change.
- **Correction.** The warnings' success had been measured on 2023 to 2025 only: 31 of 72. Over 2021 to 2025 it is 48 of 183 (26%), two and a half times the usual, not three.
- **A second blind reading**, three banks of 2026Q2 drawn by lot: 22 of 42 findings seen before anything was changed for them.
- Left open: what stands only in sentences.

### 2027-01-01 — The analyst gets a checklist taken from sources, and alarms that were tested

Salim asked whether the signals were right, whether they covered enough, and whether what an analyst looks at had been chosen with care. It had not: fourteen topics, all about changes, picked by eye ([ANALYST_WATCH.md](ANALYST_WATCH.md)).

- **`src/analyst/watch/`**: 32 questions with their source (EBA's risk dashboard and recovery indicators, CAMELS and OCC's red flags, Basel d330, Moody's, Fitch, the failure literature, Turkish regulation, sell-side notes) and their readers (management, strategy, sales, investors, lenders, supervisor). Legal floors, published bad levels, slow slides, jumps and rules that read several ratios together. Market share and price beside it for strategy and sales.
- **No hand-set threshold for a change**: it is placed among the same changes of the peer group in the three years before.
- **Eight new ratios** in the base (146): room above the nearest capital floor, result from banking proper, profit made elsewhere, loans against capital, guarantees, card limits, trading loss over net interest income, foreign currency borrowed.
- **Measured** on banks that had no part in the scale: 89 to 90% of slow slides and 72% of jumps still there two quarters later; of the warnings "more bad loans" and "a loss" 31 of 72 came true (43%) where 16% and 11% is usual. *(Corrected the same day: over all years 48 of 183, 26%, see the entry above.)* Growth and market funding, the literature's strongest signs, showed nothing dependable in our four years.
- **Against a human reading** of seven reports: 21 of 68 findings seen before, 42 now.
- `analyst-research.yml` goes through the list in every run (no model).
- Left open: facts that are only in a sentence (chairman, auditor's qualification, capital put into a subsidiary), the lowest week of the liquidity ratio, large customers.

### 2027-01-01 — Statement and footnote dataset: lost rows come back, doubts about dashes go

The totals that did not hold were followed to their pages. Behind most of them stood a row the reader had lost:

- **A row printed uneven on two lines.** `FIBA`'s equity statements (2025Q4, 2026Q3) had no "Toplam Kapsamlı Gelir" but for one figure: its number stood with half of the figures a little
  above its name with the other half. Such lines are one row now, for the reader and for the page check.
- **Small figures taken for column headings** in reports in million TL: `PASHA` (income statement and cash flow), `HAYATK`, `TSKB`, `KUVEYT`, `VAKIFK`, `COLENDI`, `FIBA`, `ISCTR`. 28 rows in 78 reports.
- **First rows whose name begins up to four lines above** ("Nakit Değerler (Kasa, …) ve …": `SKBNK`, `ATBANK`, `ANADOLU`), and names cut off by the next line (`SKBNK` 2.1.10, 1 yıla kadar).
- **The total names the missing row** (`note_table_gaps.py`): a printed line nobody took, in the right place, with exactly the difference in every column and a fitting name. `DENIZ`'s income
  statement got its two "Diğer" rows this way.
- **Two off-balance sheets were missing whole**: `SKBNK` 2023Q2 solo (a file without blanks between the words) and `KUVEYT` 2020Q4 consolidated (a third date beside the two). The state `check` had named both.
- **`FIBA` 2024Q4 consolidated, risk by region**: set by hand, the dashes of three rows are printed over each other.
- **`HALKB` 2026Q2 solo was absent from the second published run** because the bank's site timed out. Reports that come from a bank's own site are now kept in R2 `state/report-tables/sources/` and read from there when the site does not answer.
- **Doubts about dashes.** Four in five doubtful cells were zeros: empty columns the form does not have (`PASHA` %25 and %250), a name that goes on below its figures, a number in an open
  bracket ("(%250"), text `AKBNK` hides beyond the edge of the page. They are checked as printed now.
- **The log of a run lists every main statement with a doubtful figure**, with its page.
- **Measured**: in 18 reports read before and after, no figure was lost, 10 came back, and `doubtful` fell from 102 to 72 of 62,620. Of 67,485 planted errors 97.4% are caught and 0.27% stay `proven`.
- Output version `note-tables-13`.
- Left open: banks that set the cells of one row at different heights (`KLNMA` and `BURGAN`, the table of carrying amounts under TMS).

### 2027-01-01 — Statement and footnote dataset: a missing column is seen, wrong doubts in the notes

The doubts left after the second trial run were sorted by cause. Most were figures read right; these were not:

- **The closing row of an equity statement** was compared with the opening balance of the next table when both print the same amounts: in `TEB`'s prior-year
  statement the last two columns had slid by one and nothing had noticed. It is looked up beside its own table now.
- **Off-balance sheet columns.** `HAYATK` 2023Q3 and `DUNYAK` 2024Q2 and 2024Q3 had taken the prior year's figures for the current total, and `COLENDI` 2026Q2 and 2026Q3 had no current
  total ("Milyon TL" over a column is the unit, not the currency). TL, FC and total are now completed by their order and by their sums.
- **`ICBCT`'s list of five days' exchange rates** no longer stands as the sensitivity to exchange rates.
- **Five more tables corrected by hand** (`ANADOLU` 2021Q3 and `EMLAK` 2021Q3: misprinted marks, a name column typed one line too low): 34 in all.
- **State `check` also means a missing column**: a balance sheet or off-balance sheet without its TL, FC or total column in one period.
- **Page check.** It no longer doubts a period named in a page title (`SKBNK`), a heading made of dates only (`HSBC`, `ISCTR`), names broken over many lines (`ZIRAATK`), one word per column
  set aside (`BURGAN`), and names told apart by white space (`GARAN`, `KUVEYT`).
- **Measured**: in 18 reports read before and after, no figure was lost and `doubtful` fell from 136 to 102 of 62,585.
- Output version `note-tables-12`.
- Left open: many of the doubts that remain are the banks' own misprints, or two tables of one report that contradict each other. They stay flagged.

### 2027-01-01 — What is behind a large change is found in the notes, without a model

Salim's test for the analyst: a detail that was missed, or the root cause of a large change. Most of that is arithmetic and text search, so code does it first ([ANALYST_ROOTS.md](ANALYST_ROOTS.md)).

- **`src/analyst/roots/`**: goes from a topic to the note that adds up to it and the sentence next to the amount; lists rows that moved far outside their own history; lists sentences the bank's last three reports do not have. `scripts/analyst/find_roots.py` writes a page per bank, `analyst-research.yml` runs it with `roots` (no model call, findings encrypted).
- **Measured on 2026Q3**: 38 banks, 56 topics: in 6 the report speaks about the cause, in 25 the notes name the part, 25 stay open. Known case VAKBN 2025Q1 (11 billion TL of free provisions released) is found with its sentence and page.
- **Thrown out after reading the first list**: rows a bank stopped printing counted as zero, comparatives it rewrote counted as change, macro forecasts quoted as causes, the end of BDDK's relief quoted under a ratio that rose.
- Left open: why a large new bad loan arose is rarely in an interim report; those topics are what a cheap model or another source would have to answer.

### 2027-01-01 — The analyst answers the quarter's largest topics, and no run spends without a cap

Which story a note led with depended on the run: one left out the fall of Albaraka's margin from 4.51% to 1.62%.

- **Topics are ranked by code** (`src/analyst/base/agenda.py`): fourteen possible ones, by effect on return on equity and CET1, the bank's own part against the median, on the scale of its peers. In 20 of 20 evaluation cases the expected topics are in the first three; the expectations were read from the production tables, and the cases were chosen by the same hand (see the checklist entry above for a harder test).
- **The analyst has to answer them**: a finding or a reason, in the order of the effect. What stays open is on record.
- **The verifier reads amounts as they are written.** "332 million TL" used to be looked up as 332, so right findings were sent back again and again. One Albaraka run went from $0.63 and two of three topics to $0.14 and three of three. It also catches a verb that contradicts its numbers and a finding filed under a topic it does not speak about.
- **Nothing readable in public**: what a run finds is encrypted before it reaches the log or the artifact.
- **Spending**: `max_usd` replaces `scout_only`. 0 is the default and calls no model; a run stops at its cap. Tokens and cost are recorded per run.
- **The macro backdrop and the context registry are on file from the start**: seven series with their change over a quarter and a year, and the regime in force at the quarter's end. The registry used to name a regime that was already over for quarters right after a change (2025Q1). Every run prints the series it found.
- Left open: the evaluation of all twenty cases with the model, three runs each, waits for a decision on its cost. Logs and artifacts of the runs before the encryption stay public until they expire.

### 2027-01-01 — The analyst works on a base derived from the statement and footnote dataset

Analyst V2 had loose statement rows and a handful of ratios to start from. `scripts/analyst/build_base.py` now derives, from the 1,208 stored reports,
205 quantities, 138 ratios by quarter, each bank's place among all banks and its closest peers, and bridges that split eight figures into
the parts of their change ([ANALYST_BASE.md](ANALYST_BASE.md)). `analyst-research.yml` builds it on the runner in about a minute; nothing is stored and nothing touches D1.

- **Figures carry their proof.** 102,803 ratios rest on proven figures only, 19,364 on at least one figure read once (marked), 44,537 have no value and say why. Doubtful figures are never used.
- **Checked against something else every time it is built.** Production lanes agree in 98.1 to 100% on 21 items, later reports in 97.3%, the sector's assets match BDDK's total in all 18 quarters.
- **22 tables read from the comparative column are withheld.** Their sums hold, so only the earlier report shows it.
- **Seven tools** replace four older ones: the bank's scan, one ratio across all banks, its history, the bridges, and every printed table.
- **The verifier** asks for the sector comparison on any of the 138 ratios that moved with most banks, and refuses a number that belongs to another bank, quarter or ratio.
- **The loop** opens on the scan instead of loose rows, asks for a finding when a supported hypothesis was not written up, refuses a story told twice, and refuses the ratio of all banks together called a median.
- **Trials on 2026Q3.** GARAN went from one finding to three, each verified. ALBRK found the quarter's margin fall, 4.51% to 1.62%; the net profit share income behind it matches the production table.

Left open: a wrong digit that no other figure contradicts passes (41% of planted errors are caught by this layer alone); the analyst still runs by hand and writes an artifact only.

### 2027-01-01 — The two first-generation analyst memos are off the site

`/banks/GARAN` and `/banks/AKBNK`, consolidated view, had printed a 2026Q1 memo since 2026-08-04: in English, two quarters
old, and reading a fall in capital ratios that most banks shared as the bank's own. Salim chose to remove them. The section
now shows the audit opinion alone for every bank and no longer reads `analyst_notes` or `analyst_signals`; the rows stay in D1.

### 2027-01-01 — Statement and footnote dataset: 2020 and 2021, every report's state in the admin page

Salim asked for the reports that could not be read, for 2020 and 2021, and to see in `/admin/coverage` which reports are read right.

- **2020 and 2021.** `build-report-dataset.yml` now reads every report since 2020Q1: 1,706 instead of 1,221. The older ones come from the
  regulator's registry for the time they are read; nothing of them is stored apart from the tables. The dashboard's own D1 tables still begin in 2022.
- **The reports that could not be read.** All thirteen are read now. Where the registry's copy is a scan, an error page or another report, the bank's own
  document comes from the Banks Association's archive (`bank_report_copies.json`, 45 files; the document only, no figure of the association). `FIBA`'s
  photographed tables are typed in by eye (`typed_tables.json`). One report of 2020 stays unread: `ANADOLU` 2020Q2 consolidated, a scan of paper.
- **`/admin/coverage`, section "Report tables".** One cell for each report: read right, doubts, check, settled by hand, unread; a click names the tables in doubt with their page.
  It reads `status.json`, which the run writes beside the dataset.
- **Hand corrections** have a place of their own, `note_table_review.json`, each with the page and the reason; an entry lapses when the reader finds something else.
- **Errors that had been called `proven`.** Seen when the same reports were read again and compared table by table: `AKBNK` fixed assets (last year's movements, printed
  under a second "Cari Dönem", stood as the current ones), `ISCTR` deposits by maturity, `EMLAK` loans by sector (columns).
- **Rows and tables that were missing.** The last rows of a table when only one of their cells is filled; tables with a numbered list right under them
  (`BURGAN`, `ALNTF`, `ZIRAATD`); the columns of the balance sheet map (`ISCTR`); the counterparty credit risk tables of `QNBFB`, `ODEA`, `TSKB` and `KLNMA`. In 145 reports
  the capture gives about 1,950 more printed lines.
- **Page check.** A total that does not hold is the bank's own slip when every figure of the sum is read in full and the page prints it so: the figures stay `read` and
  say so. A small table under this one tells nothing about its period (`ALBRK`).
- **Tables that had slid by one row.** `TSKB` 2022Q2 and `ICBCT` print the figures a few points above the name of their row. The page check had
  called them doubtful (109 and 58 figures); they are read on their own rows now (7 left).
- **The 53 reports of the trial run in state `check`** were gone through page by page. Causes that recur were fixed in the reader: Turkish letters without
  a name (`TFKB` 2022Q3), signs set apart (`TSKB` 2026Q2), a note reference after a short name (`TAKAS` lost one income row every quarter), an
  income statement with one period or with nine and three months only (`DUNYAK`; the three months had stood as the prior year), an
  equity part without a figure (`EXIM` 2024Q2), a "Cari Dönem" typed over the prior year's movements (`TSKB` 2023Q2), and amounts printed with a
  comma among others with a dot, read a thousand times too small and called doubtful (`TAKAS` 2026Q3 cash flow, `DUNYAK` 2022Q2). Twenty-nine tables are
  corrected or confirmed by hand.
- **Names behind a long Roman numeral** ("XVIII. …") were lost in statements printed with the numbering of an older form: in `EMLAK` 2020Q4 the prior year's
  net profit stood in the row of another line. The name decides the row now.
- **The second trial run** read 1,705 of the 1,706 reports; `doubtful` figures fell from 18,535 to 11,018 in the same reports. Comparing both runs table by table showed
  one real loss: `VAKIFK`'s assets by remaining maturity had been taken for the assets by repricing date (`form-11` must now name interest or profit share). The
  page check passes over a row number that stands alone between two lines of a name (`VAKIFK`, `ZIRAATK`, `ODEA`, stable funding), and an income
  statement whose prior period began within the quarter is read (`HAYATK` 2023Q3).
- **State of a new bank's reports.** A prior period the bank does not print is no fault of the reader (`NOT_PRINTED`), nor are the few tables of its first year.
- **A look at a page that only R2 holds.** `build-report-dataset.yml` takes `period` and `show`: a preview prints the page and the figures read from it.
- Output version `note-tables-11`.

### 2027-01-01 — Statement and footnote dataset: headings beside their figures, misprinted lists

The third full run (1,208 reports, 3.43 million figures, 86.4% `proven`, 13.1% `read`, 0.5% `doubtful`) named the tables whose
doubts come back in many reports. About twenty reports with the most doubts were compared with the page; what was a fault of the reader or of the page
check is fixed, what the bank's own page contradicts stays `doubtful`. On the 133 measured reports 371 figures that stood in no table
found their place, 7 partial ones left it, and `doubtful` went from 0.5% to 0.4%. The fourth full run (53074346010) stored the same
1,208 reports with this reader: 3,429,960 figures, 86.5% `proven`, 13.1% `read`, 0.4% `doubtful`; a later report of the bank repeats 96.7% of the 1.41 million figures it prints again. Of 263,886 planted errors 97.2% were caught and 0.24% stayed `proven`, as before.

- **Wrong figures corrected.** `QNBFB` 2022Q2 and Q3 consolidated off-balance sheet ("TP", "YP" and "Toplam" printed beside their figures: the columns had
  slid by one); `ANADOLU` fair value levels (the prior table held current figures); `EMLAK` interest rate form (filled with amounts from the currency risk table).
- **Rows and tables that were missing.** The leverage totals of `AKTIF` ("(4 ve 5 inci satırların toplamı)"), the capital ratio rows of `TSKB`, the
  liquidity gap of `FIBA` (it prints "Net Lidite"), and the liquidity coverage table of `TSKB`: the weeks of the lowest and highest ratio, printed just above it, had dated its columns.
- **Page check.** A table over three pages keeps its headings (`VAKIFK`, `TSKB`, `SKBNK` own funds); names centred over right-aligned figures are read where they stand
  (`GARAN`, `EXIM`, `ALNTF` `ek-49`; tried only when the first reading leaves columns unnamed: 371 figures gained their heading in 145 reports, none lost it); the list of risk classes
  `ING` numbers 18 to 34 under columns 1 to 17; "Önceki Dönem Sonu Bakiyesi" on a line of its own is a row, not a period (`ALNTF`); words
  printed over one another deny no column (`AKBNK` 2026Q3 consolidated equity statement).
- Output version `note-tables-9`.

### 2027-01-01 — Statement and footnote dataset: small figures, blank cells, second names

The second full run listed the doubts that come back in many reports; each cause was looked up on the page and fixed
in the reader, the capture or the page check. On 133 reports of 2025Q4 and 2026Q3: 396,905 figures became 418,260, of which
83.2% `proven`, 16.3% `read` and 0.5% `doubtful` (82.2, 17.2 and 0.6 before). Of 262,800 planted errors 97.2% were caught and 0.24% stayed
`proven`. Against TBB (19 banks, 2025Q4 solo) 0.9% of `proven` and 1.9% of `read` figures differ; the larger new groups (`BURGAN`, `EXIM`, `YKBNK`, `ISCTR`) were looked up, and the PDF prints ours.

- **Million TL.** Since 2026Q2 the reports print millions, and tables of small figures ("3", "41") were not captured, or
  their first rows were taken for headings. Twelve small banks' reports: 591 tables became 748.
- **Blank cells.** `ISCTR` prints no dash in an empty cell; a few blank rows cut a table in two and the first half was lost.
  Rows of names alone, left of the columns, now belong to the table (`capture_document(small=True)`, this dataset only).
- **Names.** "Yurt içi" is "Yurtiçi", "TCMB" is "T.C. Merkez Bankası", and a name printed over two lines finds its row even where the bank
  prints it in another place (`ALBRK` "İşletme Kredileri", "Sağlık ve Sosyal Hizmetler" in many sector tables).
  `ODEA`, `VAKBN` and `VAKIFK` had their loans by region in the table of non-performing loans by region.
- **Blocks.** A table that has reached its total takes nothing from the next one (`YKBNK` consumer loans had the commercial cards'
  "Taksitli", "Taksitsiz" and "Toplam"); a total below many risk classes of the bank's own is found (`ALNTF`); a title between two tables of one block belongs to the second.
- **Columns.** The consolidated `ek-4` prints one column more than the form: the headings say which. A column between two known
  ones is no longer left out without a word (`HSBC`, `ZIRAATK`), and one whose words disagree is no longer filled (`KLNMA`: "Toplam (net)" had
  become "Aktiften silinen tutar", "Krediler" the non-performing loans). The last quarter beside the year to date, row numbers
  under a heading and one of two currencies are not read as the form's column. `SKBNK`'s "Önceki  Dönem" fell apart over two columns
  and prior figures stood in the current period.
- **Another table with the same rows.** Loans by region in two periods filled the provisions by region (`AKBNK`, `BURGAN`, `FIBA`); the
  borrowings, derivatives or deposits of a participation bank's risk group filled the loans given to it (`KUVEYT`, `VAKIFK`, `HAYATK`).
- **Prior period beside the current one.** Where both stand in the same rows, the form's prior copy was never filled (`AKBNK`, `HALKB`, `KLNMA`, `SKBNK`).
- **Profit share by maturity** (`ek-227`): the layout had joined "Toplam" with the next heading, "Yabancı para", and no
  participation bank's Turkish-lira total was read.
- **Rows of dashes.** A small table counts by its rows of figures or dashes in columns, not by rows that end in a figure: 436 more tables
  are seen in 145 reports, 318 of them in 2026Q3.
- **Page check.** It reads headings glued together (`AKBNK` equity statement), the minus sign U+2010 (`ISCTR`), a heading a little beside its two
  columns (`FIBA` `ek-49`), a deduction printed without its minus (`QNBFB` leverage), a bank's own capital rate (`TOMK` 12.5%), a row name cut short (`ANADOLU` liquidity ratio) and a date after a name (`TEB`).
- **Rows that stood outside their table.** Some rows of a read table were kept as the bank's own, without a verdict, because the bank adds a remark or a number
  to the name or prints it in another place: "Toplam risk tutarı" of the leverage ratio (62 of 133 reports), the total of commitments (13),
  "Krediler" and the investment agency pools of participation banks, fair value levels (`ICBCT`, `TEB`, `TFKB`), receivables sold (`ISCTR`).
  They now fill the form's row, if no other row of the form could be meant.
- **Rows that hold two rows** ("T.C. Merkez Bankası ve Diğer Bankalar") or half of one (`DENIZ` "İkamet amaçlı", `ZIRAAT` "Ticari amaçlı" mortgages) stay the bank's own.
- **Names on several lines.** A name that begins above the block or ends below its figures (`ZIRAATK`, `ZIRAAT`, `ANADOLU` maturity tables) finds its row.
- **Funding ratio (`form-20`, `form-21`).** A long table broken over blocks took its second half from the prior period in `GARAN` 2025Q4 and 2026Q3 consolidated, `KUVEYT` 2025Q4
  and `VAKIFK` 2025Q4; the rows were right, the period was not. The nearest blocks come first now. 17 of 133 prior tables had been read only half.
- **Look-alikes with the same rows.** Lease liabilities stood under lease receivables in about 25 banks; assets held for sale and investment property stood
  under intangible or tangible assets. They have tables of their own (four new, 172 in all), and a form that has a double needs its title on the page.
- **Second halves.** The lower part of a broken table counts its columns from another place, or prints the derivatives once for all maturities, a little
  beside each: the funding ratio was read only half in the 2026Q3 reports of `GARAN`, `VAKBN`, `HALKB` and `ISCTR`, and one column short in `SKBNK`.
- **Headings handed down.** A block without a heading takes the one above it by where its columns stand on the page, not by their number, and a piece of a row's name
  over a block is no heading (`EMLAK` risk weights; its whole current table had lost its heading and takes that of the prior copy below it). "31 Aralık 2025" between the rows of one table dates the rows below it (`BURGAN`, `ZIRAAT` maturities: eight
  prior-period rows were left out). `EXIM` 2026Q3 funding ratios, `FIBA` risk by region and the summary of tangible assets of `ISCTR` were not read at all.
- **One table for each period** fills both halves of the form whichever of them has the better title (`TAKAS`, `TSKB` fair values), and "31 Aralık 2024" printed over "TP" and "YP"
  dates both (`DUNYAK` derivatives).
- **Not read on purpose:** two printed columns for each of the form's two (`TEB` derivatives for trading and for hedging), and book values under the levels of fair value (`ANADOLU`).
- **Columns of single banks.** `KUVEYT` prints more maturities than the form; `ALBRK`'s counterparty risk table puts two tables beside each other.
- Repairs of a table are repeated until nothing moves. Output version `note-tables-8`.

### 2026-12-31 — Statement and footnote dataset: look-alike tables and rows

The first full run (1,207 reports, 3.28 million figures, 85.7% `proven`, 0.7% `doubtful`) showed
which doubts come back in many reports. Their causes are fixed; the 135 measured reports were read with
the old and the new reader and compared table by table.

- A table whose columns are split by currency is no longer read as a form that names no currency
  (`HSBC` interest rates stood as fair values, `ODEA` 2026Q3 balance sheet as risk amounts).
- A row that says the opposite of the form's row, or only one half of it, is no longer put there
  ("alım" under "alım satım", "ödenen" under "alınan"). Some of these figures were `proven` under the
  wrong name: `AKTIF` and `ING` `ek-40`, `VAKIFK` `ek-taahhut`. A row with the form's own outline number stays.
- A look-alike that is not kept takes no rows from other tables: about 25 tables that were lost
  are back (`ek-49-onceki` in 15 reports, `form-12` of `GARAN`, `form-14` of `FIBA`).
- When a page heads only the first of two periods printed one under the other, the second is put under the
  same headings (`right_block`; `HALKB` `form-04`, 36 doubts and 25 missing figures).
- `KLNMA` "Diğer krediler" goes to "Diğer", not to credit cards. `SKBNK` "Serbest olmayan" is
  the form's "Ayrılmış".
- `HALKB` 2026Q2 solo, a Word file in the registry, is taken from the bank's page.
- On the 133 reports: 396,905 figures (1,094 more), 82.2% `proven`, 0.6% `doubtful`; of 248,807 planted errors
  97.4% are caught, 0.21% stay `proven`. Output version `note-tables-7`.

### 2026-12-31 — Statement and footnote dataset: tables under the other period

Found by following the doubts that were left in the 133 measured and 46 older reports.

- Tables standing in the wrong period are now moved also when the form numbers the prior
  rows anew (`ANADOLU` 2022Q3 `form-11`), when one block has a row more than the other
  (`VAKBN` 2023Q4 and 2025Q4 `form-04`), or when a column prints no figure (`ODEA` 2022Q4 `form-05`).
- A dash the reader missed no longer moves its neighbours to the next column (`FIBA` `ek-49`).
  That also uncovered two shifted columns, now put right (`FIBA` 2023Q4 `form-24`, `ICBCT` 2025Q4 `form-04`).
- The first row's name, when it begins on the line above its figures, is no longer taken for
  a heading ("Önceki Dönem Sonu" over the `VAKBN` equity statement) and no longer hides the
  headings above it (`ICBCT` `form-10`).
- On the 133 reports: 82.1% `proven`, 0.6% `doubtful`; of 247,381 planted errors 97.3% are caught, 0.22% stay `proven`.

### 2026-12-31 — Statement and footnote dataset: what the first full reading showed

In the first reading of all reports since 2022 in Actions one of the eight parts stopped,
because four of its 150 reports could not be opened, so nothing was merged. In the 1,059
reports measured then (that part included, one that was still running left out) 85.5% of 2.83
million figures were `proven` and 0.84% `doubtful`.

- `TFKB` changes the thousands mark from page to page. Whole statements were read as
  decimals (35.425 for 35,425) and marked `doubtful`. The mark is now decided page by
  page: in four of its reports the doubts fall from 1,244 to 37. Single pages of `ATBANK`, `ICBCT` and
  `VAKBN` had the same fault.
- Six reports the regulator's registry lists but does not deliver as a PDF are read from the
  bank's own page (`HAYATK` 3, `QNBFB` 2, `COLENDI` 1). When R2's copy holds its tables as pictures the registry's
  copy is read (`FIBA` 2022Q1).
- A report that cannot be read is named with its reason in `report_filings_unread` instead of standing in
  the dataset with no tables. A part may miss 5% of its reports, the whole 2%.
- Columns shifted by one are put right also beside a column of dashes the page does not name
  (`FIBA`, `TFKB`, `ANADOLU`, `COLENDI`, `EXIM`, `KLNMA`, `ALNTF`), and never at the price of a figure under an undoubted heading. Output version `note-tables-6`.

### 2026-12-31 — Statement and footnote dataset: most doubts were the checker's own

Salim asked why the errors could not be removed completely. Twelve doubtful tables
were compared with the page image: ten were read right and the page check had not
understood the heading; two had real errors. One is fixed (`form-57`, ALNTF), the
other stays marked `doubtful` (`ek-281`, ING).

- Measured on the same 133 reports: `doubtful` falls from 3.1% to 0.7%, `proven` rises
  from 78.2% to 82.0%. The check is no looser: of 247,210 planted errors 97.3% are
  caught (96.9% before) and 0.22% stay `proven` (0.23% before). 46 older
  reports the rules never saw give the same shares.
- The page check now follows halves printed one under the other, headings on the page
  before, phrases over two columns, names run together on one line, foreign
  currency names, abbreviations and names broken with a hyphen.
- Tables under the other period's heading, rows read into other columns and columns
  that were left out are put where the page prints them (`right_period`,
  `right_cells`, `right_columns`).
- Numbers inside a name ("Geçici Madde 4 hükümlerine") are no longer figures, and a
  row's first figure no longer sticks to its name.
- A figure printed once and read into two columns is `doubtful`; the prior copy of a
  table no longer takes "Cari Dönem" in a column name for its period.
- `--learn` keeps a known sum until the reports deny it. Output version `note-tables-5`.
- The full run in eight parts stood still: on the runner's Python 3.12 a process that
  reached its eight reports was never replaced (`max_tasks_per_child`; repeated on
  3.12.3, not on the 3.13 it had been tested with). The whole pool is now replaced
  after 32 reports, and a part stops after 60 minutes, not 120.

### 2026-12-31 — TÜİK is read every day, and a macro row is billed once

- `refresh-evds-daily.yml` reads TÜİK's series and tables on every run, so new
  inflation or labour figures no longer wait for Saturday. It adds about two
  minutes to a run; a day without a release writes nothing.
- The daily push sends only the rows its own run wrote (2 hours, was 30). The old
  window sent each row again the next day: on 31 December 16 new rows were billed
  as 1,224 writes.
- TÜİK not answering on a weekday is a warning in the run. Saturday's run still
  fails and alerts on it.

### 2026-12-31 — The full run of the statement and footnote dataset is split into eight parts

- The first run over all 1,204 reports lost its machine after 97 minutes with nothing
  stored. Each reading process grew by some 70 MB a report (measured on eight
  large reports), so four of them outgrew the machine's memory.
- A reading process is now replaced after eight reports, and
  `build-report-dataset.yml` reads the banks on eight machines; a failed part is
  re-run alone. `publish_note_dataset.py` merges the parts in R2.

### 2026-12-31 — Inflation page: what each group adds to inflation

- `/economy/inflation` shows TÜİK's contribution of the 13 main groups to the
  annual and the monthly rate, in points, with a computed sentence naming the
  three largest. In November 2026 food, transport and housing made 60% of 30.1.
- Each group's own monthly change stays beneath, now with insurance and finance,
  which was stored but left out of the list.
- Series read from TÜİK are labelled "TÜİK"; GDP and trade by use keep "via EVDS".
- Chart-spec `economy.inflation_cpi_contributions` checks the stored figures.
- The first load wrote 384 rows, as the rehearsal had counted (1,688 billed with
  the daily and Excel rows in the same push).

### 2026-12-31 — 38 macro series read from TÜİK itself, EVDS as the second witness

Salim chose this after the comparison in [METRICS.md](METRICS.md) (§14): EVDS
withdrew 17 of these codes in December and holds an older industrial production
vintage for 12 months of 2021 and 2022.

- `scripts/update_tuik_series.py` writes CPI, core, domestic PPI, labour,
  industrial production and unit values from TÜİK's keyed service under their
  EVDS codes. `evds_scraper` skips them, so there is one writer.
- Values that differ only in the printed digits are not written. On the
  comparison data the switch changes 12 rows and adds 286 (CPI contributions).
- TÜİK sends some values with binary noise (8.799999999999999). They are stored
  as 8.8; the first day's rows are tidied by the next run.
- An outage is one line in the alert; months not held yet then come from EVDS.
- `probe-tuik-sdmx.yml` gained `rehearse`: the refresh step on a copy of the
  snapshot, counting rows, writing nothing.

### 2026-12-31 — Statement and footnote dataset: more figures in the layout, more of them proven

Measured on the same 133 reports as before.

- 69% of the printed numbers stand in the layout (was 64%), 78% of them are
  `proven` (was 67%), 3.1% `doubtful`. Of 237,933 planted errors 96.9% are caught,
  0.23% stay `proven`.
- Twelve new layouts (fair value levels, currency sensitivity, commitments, loans in
  arrears by sector, provisions, derivatives by term) and the rows the
  forms lack; the equity statements and cash flows that could not be read.
- New evidence: a total printed under its own rows, the same figure in two tables, the
  same quarter of the next year.
- Figures follow the printed headings when a bank prints the columns in another order
  or adds one: about 30 tables of 10 banks were wrong (`TEB`, `DENIZ`,
  `KUVEYT`, `YKBNK`, `ZIRAAT`, `ING`, `HAYATK` and others).
- Also fixed: associates read as subsidiaries, derivative assets as liabilities, a
  table cut in two with its periods exchanged (`GARAN` leverage).
- English translations and missing PDFs are replaced by the Turkish original from
  the BDDK registry (`turkish_filing.py`); `--from-r2` became `--fetch`.
- Tables without a layout carry a `subject`.

### 2026-12-31 — The statement and footnote dataset runs over every report since 2022

Salim approved one run over the full history, stored in R2 (no D1, no site).

- `build-report-dataset.yml` (manual): capture ledger and PDFs from R2, one
  checked SQLite file and a zip of workbooks per year to `state/report-tables/`.
- `build_note_dataset.py --from-r2` works bank by bank, so a bank's reports
  confirm each other; an unreadable PDF is reported and does not stop the run.
  A summary by period closes the log.
- Tested on 46 solo reports of 2022Q1 to 2026Q2 that the rules never saw:
  verdict shares as in the first run; of 132,133 errors planted in 20 of them
  97.3% are caught and 0.20% stay `proven`.

### 2026-12-31 — Statements and footnotes as one dataset, a verdict for every figure (not published)

Salim's goal: statements and footnotes in the layout of the forms, taken
correctly from the PDFs, stored as structured data, participation banks
included. Design, tables and limits: [AUDIT_REPORT_TABLES.md](AUDIT_REPORT_TABLES.md).

- `statement_tables.py` reads the five main statements with every printed
  period into the same layout as the notes.
- `note_table_validator.py` gives each figure `proven`, `read` or `doubtful`. It
  reads the page again and needs a sum, another table or another report **and**
  a named row, column and period for `proven`. The sums and links are learned
  from the reports (`note_table_rules.json`), not typed in.
- `right_columns` puts figures under the headings the page prints; about 45
  tables in 132 reports had them under a neighbour.
- Other names of form rows are known ("Bankalar katılım fonu" = "Bankalar
  Mevduatı"), 1,950 more figures in the layout; the 184 that TBB can check are all right.
- `build_note_dataset.py` writes SQLite and one workbook per filing. Run on 132
  reports of 38 banks: 359,459 non-zero figures, 67% proven, 29% read, 4%
  doubtful. Of 110,959 planted errors 95.8% are caught, 0.24% stay `proven`.
- Removed the learned table `ek-279`, a copy of `form-71-onceki` that carried
  the wrong period. The catalogue holds 156 tables.
- Open: history before 2025Q4 and where to keep the dataset (R2), both waiting
  for Salim's go.

### 2026-12-31 — Footnote reader: a learned table must print its column names

Found while drawing a sample page from the output. A table learned from one
bank's filing could match another bank's table under a bare "Cari Dönem": at
AKBNK 2025Q4 total loans by region were read as non-performing loans, at YKBNK
and ALBRK fixed-asset columns were off by one. Totals hold in both cases.

- `unnamed_columns`: the words that tell a learned table's columns apart must
  stand above them, otherwise status C ("sütun adı raporda başka"). The 89 form
  tables are exempt, they were checked against TBB.
- A period stacked as "Önceki" over "Dönem" stays with its own column; the RWA
  overview (GB1) now reads its prior-period column at 24 of 28 banks.
- Each column carries the bank's own heading (`printed`); a row name printed
  over two lines is kept whole. Output version `note-tables-2`.
- 28 banks' 2025Q4 solo reports: figures against TBB unchanged (84.8% found,
  98.2% equal). Still not published.

### 2026-12-31 — A reader for every footnote table, from the PDF alone (not published)

Salim wants the depth of TBB's per-bank workbooks, taken from the banks' own
PDFs and with the participation banks included.

- `src/audit_reports/note_tables.py` reads 151 known tables in one pass and keeps
  what it does not know as printed. Columns are paired by the printed heading,
  never by position. CLI: `scripts/graduations/build_note_tables.py`, one JSON
  per filing, local files only.
- Against TBB's workbooks (answer key only): 19 banks' 2025Q4 solo reports 84%
  of figures found, 98.2% equal; 23 other reports of 2022-2026 never used while
  building it 85% and 98.3%. In a sample of 36 of the tuned banks' differing
  figures the PDF printed our figure in about 30.
- Participation banks have no such key. Their 2025Q4 figures were compared with
  the prior-period columns of the 2026Q3 reports: 91% of 3,272 equal.
- Open: publishing (storage, page, schedule) waits for Salim; the risk-class
  tables of banks with their own class list are kept as printed, not mapped.

### 2026-12-29 — Credit/GDP chart: the March 2023 hole is filled

Salim asked why /credit's "New credit as a share of GDP" line breaks in early
2024. Each point needs the loan balance four quarters earlier, and
`weekly_series` holds no loan rows for the 11 weeks 2023-02-17 to 2023-04-28.
BDDK's API does return those weeks: the hole is in our table, not in the
bulletin, as the chart's note claimed.

- `computeCreditToGdp` takes a quarter end with no weekly print from the monthly
  bulletin (Table 3 total, Table 4 households, firms = the difference). On month
  ends that were also weekly dates (2021-12 to 2026-07) the two agree within
  0.1% on every leg. Only 2023-03 is filled; the note under both charts names it.
- 2024 Q1 reads 8.4% for all loans, between 2023 Q4 and 2024 Q2.
- The hole itself: 2023-02-17 to 2023-04-28 missed all but 4-5 items and
  2023-05-05 to 2023-07-28 missed 74 of 124. `refresh-bddk-bulletins` takes a
  `weekly_fill` range that fetches only the missing weeks (OPERATIONS.md). Run
  the same day: 40,745 rows, no failed call, every week now at 2,217 rows, and
  36 sampled cells equal to BDDK's API. The monthly fill and its note switched
  off by themselves; 2024 Q1 stays at 8.4%.

### 2026-12-29 — USD/TRY was missing for the first quarter of 2021

With the period set to All, the credit/GDP chart also broke at 2021 Q1 and 2022
Q1, and the FX-adjusted growth lines around them. EVDS answers at most 1,000 rows
and drops the oldest. The exchange-rate series carry every calendar day, so each
3-year request (1,096 days) lost its first 96: USD and EUR had no value for
2018-01-01 to 04-06 and 2021-01-01 to 04-06. Daily series are now
asked for 990 days at a time (`evds_client.CHUNK_DAYS_DAILY`). The daily EVDS run asks for the whole history, so it
writes the missing days itself, about 260 rows.

### 2026-12-26 — Foreign trade totals come from TÜİK, not EVDS

The chart check failed on 25 and 26 December: 12-month imports for June 2022
read 353.3 USD bn against 322.6. The stored value was wrong. In the 2026-12-24
refresh EVDS rewrote all 106 months of `TP.ITHALATBEC.9999` with another series
and put October 2024's "other goods" in as that month's total exports. Against
TÜİK's bulletin, 12-month imports to October 2026 read 366.6 instead of 380.8,
and the trade deficit 80.9 instead of 95.1.

- `parse_foreign_trade` reads both totals from the bulletin's months-and-years
  table. Each bulletin holds two years; 2018 to 2024 are in
  `src/tuik/foreign_trade_history.csv`, taken from the December bulletins. From
  2019 the months sum to TÜİK's annual totals exactly, 2018 within 0.2%.
- A bulletin whose months miss its annual total, or that is in another unit, is
  refused: the stored rows stay and the run fails.
- The theme tree linked foreign trade's June bulletin while October's was out.
  `find_press_url` now follows the page's own link to the latest one.
- `refresh-evds-daily` can read the TÜİK tables on a manual run (`tuik`).

### 2026-12-26 — The call-transcript job no longer runs on a schedule

alphaspread.com still answers 403 to every bank, so the Saturday run could only
fail. It is manual until there is another source. Stored calls are unaffected.

### 2026-12-25 — /digital redesigned, and its figures checked

The page now opens with one computed finding and its chart, lets the reader
switch between six measures, and groups the rest under six questions. Text is in
both languages; the old page showed English labels to Turkish readers.

The stored figures were compared with their sources. TBB's 37 quarterly workbooks:
the row count and the sum of all 28,348 stored values match in every one of the 39
quarters, and the 11,260 values the page could draw on match one by one. The
acquisition workbook: all 567 match. TKBB's live dashboard: 678 of the 699 values
compared match, and the 21 others are one revised quarter. What changed:

- **Remote share of new customers** counted bulk payroll and institution
  sign-ups as remote. It read 60% for November 2026, down 3.8 points on the
  year. Without them it is 55.7%, up 3.0 points.
- **Growth in lira values** was nominal. Mobile transfer value is up 27.3% on the
  year and down 2.8% after inflation (2026-Q3).
- **April 2022** in TBB's acquisition workbook repeats April 2023. The page uses
  the figures TBB's own 2022 editions gave.
- **TKBB revisions** were missed. 2026-Q1 transaction counts were revised after
  2026-Q2 came out (total +2.7%, internet +20.5%), and the weekly run only read
  the newest quarter again. It now reads the newest four; unchanged rows are not
  rewritten.
- **TKBB transaction values** are no longer shown; the source series jumps.

Left open: counts in sections III.4, III.6 and IV are stored in D1 under the unit
`volume_bn_try`. The page reads them as counts; the parser and the stored rows
still carry the wrong unit.

### 2026-12-24 — Labour and domestic PPI read from EVDS's new codes

EVDS renamed `TP.TIG03/06/08` to `TP.MEA.TOPLAM.TIG03/06/08` and the 14
`TP.TUFE1YI.*` codes to `TP.YURTICIUFE.*`. The scraper polls the new codes, a
manual `refresh-data` run loaded their history, and the pages and chart specs
now read them. Same series, same base; PROJECT_STATE's known issues has the
comparison. The old codes' rows are kept, unread.

### 2026-12-24 — A macro series that stops arriving now fails the run

The weekly refresh had been logging HTTP 400 for the labour series since
2026-11-28 and, on 2026-12-19, for the whole domestic PPI family too, and
finishing green each time. Three changes:

- `refresh-data` and `refresh-evds-daily` publish what arrived, then fail and
  name what did not. An empty history counts as a failure. Timeouts, 429 and 5xx
  are retried twice first; the last 25 daily runs had no fetch failure at all,
  so the alert should stay quiet.
- TÜİK moved its Excel links to `/statistical-table/<uuid>/download`. The client
  only knew the old form, so on 2026-12-19 it found none of its four tables. It
  now reads both forms, and an unrecognised one raises an error that says so.
- The D-PPI main industrial groupings left TÜİK's theme tree but are still
  attached to the monthly press release, on the same 2003=100 index; they are
  read from there. The stored series stop at September 2026, and
  `/economy/inflation` showed those figures beside November's without a date:
  energy +3.55% on the month where TÜİK's November release says −0.35%. The
  groupings and the sector bars now each state their own month.

Checked against D1: all history TÜİK serves for the groupings and the GDP detail
equals the stored rows, so the next run writes only October and November, ten
rows. The replacement EVDS codes are a separate change.

### 2026-12-20 — Analyst research loop: luna-pro leads again

Measured on GARAN 2026Q3 consolidated with the footnote tools wired.
deepseek-v4-flash went 0 findings in 4 trials: it re-sent an unchanged plan
and never closed a lead, even after the stall guard. One gpt-5.6-luna-pro run
(lead_model input, PR 264) closed all 4 leads, read the filing text, source
pages and note-table list, and emitted 2 findings that passed verification
(run 50625346703). Luna-pro is the default lead for this loop only; the other
lanes keep deepseek-flash. The job log now prints each finding's thesis.

### 2026-12-20 — Analyst research loop: break the unchanged-plan fixed point

The first trial with the footnote tools wired (GARAN 2026Q3 consolidated)
abstained on the turn budget: after 10 tool calls in four turns, the model
re-sent the same 5-lead plan for 27 turns and never reached the footnotes.
Each turn is one stateless prompt at temperature 0, and an unchanged plan
returned the same "plan committed" result, so the prompt barely changed. An
unchanged plan now gets a "PLAN UNCHANGED" result with a concrete next call
(first unread statement of the first open lead, plus list_note_tables if not
yet used); three in a row end the run as `plan_stall` instead of spending the
remaining turns. The job log also prints the step trace (PR 260), since run
artifacts are not always retrievable.

### 2026-12-20 — Note-table continuity: one year reference can vouch, not condemn

Second fleet run: 944 contradicting filings (13,562 verified, 6,062
arithmetic-only). About two thirds were continuity, and the commonest shape
was a balance note compared with the same quarter last year because last
year-end's copy of that note was not read (DENIZ 2025Q1 cash: 0% against
2024Q1, while the figures are on the page). A prior block now condemns only
when both year references print its kind of table; with one, a ≥90% match
still vouches. Row-identity failures left are single rows (a digit or a
million off, a sign, a label carrying the cells) and stay quarantined.

### 2026-12-20 — Fleet note-table run: unlabelled columns count, prose rows dropped

The first fleet run (1,211 filings; 1,634,740 figures, 99.8% found on their
page; 13,388 verified, 6,039 arithmetic-only, 1,141 contradicting, 1,314
missing) quarantined 319 deposit-maturity filings. AKBNK showed why: its
"6 Ay - 1 Yıl" / "1 Yıl ve Üstü" columns match no band pattern and are
stored with band NULL, which the builder's gate sums and the validator
skipped. The validator now counts them (AKBNK: 23 broken filings → 11).
What was left was real: the KKM paragraph under the table taken for a row;
`build_deposit_maturity_full._is_prose` drops such sentences (a row whose
cells slid into its label ends in a figure and stays, so it is quarantined,
never dropped). The verdict detail now carries the broken row's Σ and total,
and the job log lists every contradicting filing.

### 2026-12-20 — Bank Overview rebuilt: one peer basis, profit structure, balance-sheet mix

`/banks/[ticker]` (Overview) drops the vitals cards, Where it stands, Trends,
What changed, Flags, the margin engine, Franchise and In depth for four blocks
(`Overview.tsx`, maths in `lib/bank-overview.ts`, fleet selects in
`lib/bank-overview-data.ts`), all on the licence-class peer basis:
a computed lead on the metric with the strongest story (`pickHero`: a run of
3+ quarters the wrong way, then a first/last rank, then the widest gap) with the
bank's line on the peers' middle half (FrontChart gained a `band` prop);
"Among peers" (value, change, 8-quarter path, the field as dots, rank; a row
switches the lead via `?m=`); "How the profit is made" (TTM P&L per ₺100 of
five-quarter average assets from the same reconciled bridge as Financials, so
it adds to ROA; per-line medians; ROA → leverage → ROE → real ROE; quarterly
stacked columns; an NII bridge from the class TOTAL to the bank, rate vs mix,
additive); "Balance sheet, funding and loan quality" (mix vs median, stages and
coverage vs median, coverage over time). Liability buckets are read by item NAME:
the romans shift between the deposit and participation templates. The views are
a visible tab bar (the side rail only named them from 1800px). Checked against
the approved mockup on 2026Q3 filings (ZIRAAT ROA 1.94 vs median 1.85, opex
rank 1 of 23, NII 5.13 vs total 5.04).

### 2026-12-20 — Bank Financials: single-quarter view and one profit bridge

`/banks/[ticker]?view=financials` gets a Period control (Quarter / Year to date /
Last 12 months / Full year) for the income statement and cash flow; Quarter is
the default and is YTD minus the previous YTD (`web/app/lib/pl-basis.ts`; a line
missing from either leg stays null). The waterfall and the interest flow are
merged into one vertical bridge (`ProfitBridge.tsx`, `profit-bridge.ts`) whose
first two columns split interest income/expense by source; it follows the
selected column (`?at=`) and its title names the basis and months. Type is
13/14px throughout, no mono. Balance sheet keeps Quarter-end / Year-end only.
### 2026-12-20 — Note-table verdicts tuned on GARAN; EPS comma repair; the analyst reads the notes

Three GARAN runs of `build-analyst-tables.yml` (contradicting filings 160 → 99
→ 29) and a 30-cell visual sample against the PDFs.

- Continuity was the noise: a note holding a balance next to a flow (GARAN's
  deposit maturity + interest-expense tables) was half "missing" against one
  reference filing; 2026Q2+ filings print in millions and failed against their
  thousand-TL predecessors; 2022 filings have no 2021 to answer to; P&L notes
  were looked for in filings that never printed them; LCR/NSFR prior columns
  are averages over windows the filings choose differently. Now: per printed
  block, same family/measure/context/portfolio, best of last year-end / same
  quarter last year / previous quarter, coarser unit, judged only where a
  year-based reference prints the table, LCR/NSFR skipped; under 50% over ≥10
  figures contradicts, 50–90% is `weak`.
- Coverage: a semi-annual Pillar 3 table is no longer "missing" every Q1/Q3.
- Visual sample, 30 random cells: 29 right; ODEA 2025Q4 EPS stored -414 for a
  printed (0,414). The lost decimal comma still divided at factor 1,000, so the
  repair never ran; `build_eps_full.expected_factor` now reads the share unit
  off the label and lets the repaired reading win when it divides at exactly
  that factor (ODEA, AKTIF, BURGAN 2026Q2: 13 rows). The PDF lookup cannot see
  this kind of error ("0,414" is on the page either way).
- Left as real (quarantined): GARAN deposit maturity 2023Q4 unconsolidated
  (the demand figure merged into the label), 2022Q3/2023Q3 consolidated and
  2024Q1/Q2 unconsolidated (a wrapped label split one row in two). GARAN's
  derivative note equals its PDF but the balance sheet's FVTPL FC line is
  larger (2024Q2: 4,470,366 vs 4,698,491) — a filing difference, kept as a
  contradiction rather than waived.
- Analyst V2: `list_note_tables` / `get_note_table` read the snapshot through
  `note_table_status` only (prompt rule 0d: quarantined = unknown, never
  estimated; arithmetic_only figures flagged). `analyst-research.yml` pulls
  `state/analyst/bank_audit_tables.db.gz` when it exists.

### 2026-12-20 — A verdict per filing on the note tables before the analyst reads them

Salim asked whether the 26 note tables are right, and what happens if they are
not. Until now each lane's mint gate (its own arithmetic) was the only per-filing
check; the anchors to the validated main tables existed as fleet-level
percentages in each builder's dry run, and a table that disagreed was stored like
any other. GARAN's 2022Q4 deposit table passed its gate with a row glued in from
16 pages later.

- `audit_narrow_vs_wide.audit()` takes `seen=` and records every comparison it
  makes, agreements included, per (wide lane, filing).
- `scripts/analyst/validate_note_tables.py` stamps `note_table_status`:
  verified / arithmetic_only / contradicts / missing, from those anchors plus
  OV1 row 25 vs total RWA and leverage row 15 vs the leverage ratio, every-row
  identities on the lanes gated at 90% of rows, prior-column continuity across
  filings, and coverage.
- `scripts/analyst/check_note_tables_pdf.py` looks every figure up on its PDF
  page (both number conventions, printed scale, sign ignored).
- Both run inside `build-analyst-tables.yml`; the analyst will read only
  `verified` figures. Quarantined tables go to the reader-fix / source-defect
  route the main tables use.

### 2026-12-20 — Figure guard: `9.561` and signed movement rows stop false-failing

The 2026Q3 V1 dry run lost the peer table from all three memos because VAKBN's
CET1 was printed "9.561" (English, three decimals) and `figuresInProse` reads a
lone `.` before three digits as Turkish thousands (9561). `ProseFigure` now
carries the other reading of that one ambiguous form (`alt`), and
`unsupportedFigures` clears it if either reading is in the data; neither still
flags. The match is also sign-blind both ways now (AKBNK's NPL movement table,
collections printed negative, was dropped). Shared with the site bot's guard.
### 2026-12-20 — Transcript job fails on a source outage instead of passing

`refresh-transcripts-weekly.yml` stayed green while alphaspread returned 403
for all eight banks (no call stored after 2026Q2). `update_transcripts.py`
still treats one unreachable bank or quarter as a warning, but exits 2 when the
index is unreachable for half or more of the banks in scope. Expect the
Saturday run to go red until a replacement source is chosen.
### 2026-12-20 — The graduated note tables get an Actions build (one-bank trial first)

The 26 `bank_audit_*_full` lanes (full own-funds template, OV1/CR4/risk
weights, LCR/NSFR/leverage, loans by type, consumer loans, securities by
portfolio, derivatives, NPL movements, deposits by maturity, risk-group loans,
sector concentration, §4 matrices, …) existed only in a local build that stops
at 2026Q2, so no analyst read any of them. `build-analyst-tables.yml` mints
them from the R2 capture ledger (topped up with missing filings, as
`build-note-summaries.yml` already does for three of them), prints coverage and
a per-filing digest (`scripts/analyst/tables_digest.py`), and on `publish`
uploads the tables DB to R2 `state/analyst/`. It never writes D1. Salim chose a
one-bank trial (GARAN) before the fleet run; the digest is diffed against the
local build first.

### 2026-12-20 — Analyst V2 reads the sector first; V1 mix wording follows the sign

The 2026Q1 V1 memos on the bank page called a ~3pp CET1 fall at GARAN and
AKBNK a bank-specific capital problem. In D1 (solo, 2025Q4 → 2026Q1) CET1 fell
at 32 of 36 banks, aggregate CET1 12.85% → 10.60% and RWA +23.5% in a quarter,
because BDDK's fixed-FX RWA forbearance ended on 1 January 2026 (decision
11286, already in `data/context/turkiye_baglam.json`, which no analyst read).
A no-publish V1 run for 2026Q3 the same day repeated the misreading.

- Analyst V2 gains `compare_sector_move` (bank's change vs every bank's,
  `sector_wide` at ≥70% of ≥8 reporters, reading written by code) and
  `get_context_registry` (registry entries dated, effective or ending in the
  quarter or the one before). The loop prints the bank's sector-wide moves in
  its briefing; the verifier fails a finding on such a metric that cites
  neither (check S1). `web/app/lib/analyst/v2/sector.ts`, tests in
  `sector.test.ts` against the real registry.
- Eval corpus: `isctr_2026q1_forbearance_end`.
- V1 `prompt.ts`: the coverage decomposition labelled mix "new NPL landing in
  lightly-provisioned buckets" whatever its sign, so GARAN's negative mix
  (bucket shift raised coverage) was read as the cause of the fall. The
  wording now follows the signs.
- Left open: V1 is not wired to the registry or the sector reading; neither
  lane publishes. Design and data-gap plan: the "Gerçek bir banka analisti"
  doc (internal).

### 2026-12-19 — Sector deck rebuilt on the home page's engine, in Turkish

The admin deck still wore the retired navy + serif look, said "BDDK · Sector
Analytics", came in English only, and contradicted itself: the cover's loan
growth was 34.6% and the credit slide's headline 32.7%.

- Cause: the cover tiles read the monthly balance sheet (`totalLoansYoY`,
  October 2026 on October 2025) and raw year-to-date ratios, while the slides
  printed the legacy per-tab reads (weekly bulletin, week to 11 December 2026;
  trailing-12-month NIM and ROE). Both figures were right for their own source
  and date; neither date was on the slide. Same split for deposits (29.1% vs
  25.3%), ROE (25.2% vs 27.1%) and NIM (5.03% vs 5.13%).
- Fix: `presentation-data.ts` now builds every figure with `analyseAt`, the
  function the home page calls, and names the bulletin date beside it; the
  reads and `metrics.ts` calls are gone from the deck. `presentation-data.test.ts`
  asserts the deck's analysis equals the home page's for every measure.
- Structure, for the reader of a monthly sector outlook: cover with both
  bulletin dates, six key findings, bank-group scorecard, five chapter slides
  (headline, three-year chart, Who moved?, the chapter's other measures), sources.
  Front Page tokens and Familjen Grotesk (`web/public/fonts/`); TR default, EN via
  `?lang=en`; `?asof=` for a past month.
- Checked: rendered all 70 view months from January 2021 to October 2026 in both
  languages (real series from `/api/v1`) and measured every slide for text
  outside the slide, truncated labels, headlines over two lines and content
  running into the footer: none.

### 2026-12-19 — Bank statements are nominal: TAS-29 claims corrected

METRICS, PROJECT_STATE and the `valuation.ts` header said bank book and
earnings were TAS-29 (hyperinflation) restated. BDDK decisions 10744 (FY2023),
11021 (2025) and 11340 (repealing 10825's 1.1.2025 start) kept banks off
inflation accounting, so the statements are nominal.

- Corrected the three places; METRICS row 49 (net monetary position) now says
  the line exists in the template but is 0 in practice.
- Checked what leans on the claim: nothing live. The valuation page that showed
  the caveat has been a 404 since the BIST lane went (2026-08-01);
  `valuation.ts` is imported only by its test. The `profitability:real-roe`
  signal Fisher-deflates published ROE by 12-month CPI, which is right for
  nominal statements (it would double-count only if they were restated).
- D1: of 1,160 net-monetary-position rows in `bank_audit_profit_loss`, 1,158
  are 0; the two others are FIBA consolidated 2024Q1 (44,226) and 2025Q3
  (232,821), with unconsolidated 0 — likely a subsidiary's figure, not checked
  against the PDF.

### 2026-12-19 — Charts no longer jump under the pointer

Salim saw charts change shape when the pointer moved over them, on many pages:
readout text grew a line and pushed the plot down.

- Measured first: a sweep that moves a real mouse across every chart and table
  on 27 live pages (1440px and 390px) found 22–87px jumps on /credit, /funding,
  /liquidity and /deposits (SectorTrend's rail: change notes and values grew
  and pushed entries onto a new row) and 7px on bank pages and /credit facets
  on a phone (SmallMultiplesTrend's panel readout). No table moved on its own.
- Fix: `SteadyText` (`web/app/components/steady-text.tsx`) reserves the width
  of the longest text a slot can show and never wraps. SectorTrend,
  SmallMultiplesTrend and ChartReadout (TrendChart, TimeSeriesChart) size every
  heading, value and note from all their periods; `sectorReader` reads a
  series at any period without re-sorting, and `useRangeFilter` now returns
  stable `filtered`/`predicate` so the sizes are computed once, not per move.
- Guard: `web/scripts/check-hover-shift.mjs`, run daily as the `hover-shift`
  job in `healthcheck.yml` (desktop TR, phone EN); fails on any move over 1px.

### 2026-12-19 — Turkey context registry: global events, profile, data notes

Salim asked how the registry compares with BIS MaRCo's knowledge base (which
ships as an empty template) and said the context cannot ignore global
developments, while staying simple for the analyst agent.

- 8 global events in the same `events` list and schema, titled "Küresel:",
  admitted only with a transmission channel to Turkish banking shown in a TCMB
  MPC summary or a series we hold (Brent, banks' external debt, non-resident
  flows). Fed/ECB decisions cite the institution's own release (new source type
  `yabanci_kurum`); Turkish issuers stay Turkish-only (test-enforced).
- `profile`: seven sourced lines on Turkey's structure (policy framework,
  administrative steering of credit, nominal accounting, dollarisation,
  external funding, energy imports, bank groups), MaRCo's economy-profile
  idea kept to what an analyst needs.
- `data_coverage` gains four data notes (units, sector-level rates, P&L row
  numbering, null ≠ 0). No concept→series map: the EVDS registry and
  METRICS.md already hold it, a copy would drift.

### 2026-12-19 — Turkey context registry (Türkiye bağlam kaydı)

Salim asked for a dated reference of Turkish policy regimes, regulations and
structural breaks, with sources, so an analyst can tell a regulation effect from
bank performance.

- `data/context/turkiye_baglam.json`: 77 events (2005 background, 2018 → Dec
  2026 in detail), six contiguous policy regimes from 2018-08, the EVDS policy
  rate path and Carthago's data-coverage start dates. Every event cites Turkish
  originals (BDDK board decisions and press PDFs, Resmî Gazete, TCMB press
  release numbers) and is marked `dogrulandi` (issuer text read, 61) or
  `ikincil` (16). Guide and known gaps: [TURKIYE_BAGLAM.md](TURKIYE_BAGLAM.md).
- `tests/test_turkiye_baglam.py` guards its shape: ids, ISO dates, sort order,
  vocabulary, at least one primary source per verified entry, no English-page
  URLs, contiguous regimes.
- Not wired into any code yet (analyst V2, `/regulation` are next steps). Found
  while writing it: METRICS.md, PROJECT_STATE.md and `valuation.ts` say bank
  statements are TAS-29 restated; BDDK decisions 10744, 11021 and 11340 say
  banks did not apply TAS-29 for 2023–2025. Left for a separate fix.

### 2026-12-14 — Weekly chapters load their full history

Salim: choosing 5Y or All in the chart-period selector showed nothing older,
because the older weeks were never loaded.

- `/credit`, `/deposits` and `/liquidity` capped their weekly loaders at 156
  weeks (levels) or 104 weeks (growth), so every weekly chart stopped near
  2023-12 or 2024-12 whatever the selector said. They now pass `WEEKS_ALL`
  (`metrics.ts`) and get the bulletin back to 2019-11. The selector windows
  client-side, so the default 3Y view is unchanged; growth charts that showed
  2 years under 3Y now show the full 3.
- `/credit`'s USD/TRY fetch goes 4 → 8 years so the FX-adjusted series covers
  the longer loan history. `/liquidity`'s EVDS block (CBRT funding, reserves,
  residents' FC) goes 3 → 8 years, `FWD_YEARS_BACK` 8 → 10 to stay deeper, and
  its funding-detail loaders drop their 60-month and 3-year cuts.
- The 2023 weekly hole (11 missing loan weeks, 24 in `diger_bilanco`) is now
  inside the All window; growth is paired by date, so it reads as a gap in the
  data, not a wrong figure. Deposits (`weeklyGrowthByOwnership`'s row-offset
  LAG) have no missing week, checked in D1.

### 2026-12-15 — Side rail: content centred again; names only where they fit

Salim on the gutter below: everything moved right and the proportions look
broken. Reverted: no `--rail-pad`, the page keeps its centred column. The rail
stays in the margin and never covers content: from 1800px the names open into
the margin left of the lines (all on hover, the current one while
scrolling); narrower, only the lines show, with the section name as each
line's tooltip; a touch screen still opens the list on a tap.

### 2026-12-15 — The side rail never covers the content

Salim (photo of /credit at his laptop width): the lines and names must not lie
over the charts. Below ~1760px the names had opened over the content on a
page-colour wash. Now a page with the rail keeps a left gutter: 272px from
1200px wide until the centred column has that margin anyway (1824px), set as
`--rail-pad` in globals.css and applied by `.report` and the front frame. The
lines sit against the content and the names open into the gutter; the current
name shows there while scrolling. Below 1200px the gutter only fits the lines
and the names show on hover or tap.

### 2026-12-15 — Side rail on the home page and over the front frame

Salim: no side markers on Overview (home). Home never had a topic strip, so
it had no rail. `SectorContents` takes `front`: the front frame's lead
(`#front-headline`, "Summary") and "Who moved?" (`#who-moved`) become the
first two lines. Home lists those, "Other findings" (`#findings`) and, on the
latest view, Balance sheet structure and Operating network. The five chapter
journeys (Capital, Profitability, Credit, Funding, Asset quality) pass `front`
too, so their rail covers the page from the top instead of starting at the
report sections.

### 2026-12-14 — Chapter topic strip becomes a side rail

Salim, on the /regulation strip: replace it with stacked lines at the side that
show up as you scroll.

- `SectorContents` (all 24 chapter and report pages) no longer draws a pinned
  strip under the header. It is a fixed rail of short lines at the right edge:
  hidden at the top of the page and over a chapter's opening frame, shown once
  the reader scrolls into the sections. The current section's line is longer
  and blue; its name shows beside it while scrolling; hover, focus or a tap on
  a phone opens every section name.
- The chart-period control stays, right-aligned under the header, unpinned.
  Anchors now land just under the site bar (no strip to clear).
- Bank-page tabs (`BankTabs`) at first kept their pinned strip (views, not topics).
- Same day, after Salim saw it live ("on the left, a bit higher, close to the
  tables; the white box isn't nice"): the rail moved to the left margin beside
  the content column, sits higher, and the names open with no card behind them
  (into the margin on wide screens, on a fading page-colour wash otherwise).
- Then, Salim: "the other pages should be like this too". The bank page's view
  strip (Overview, Financials, Risk and capital, Ownership, News and filings) is
  now the same rail, shown from the top; its period control sits under the
  header. On chapters the rail now appears as soon as the reader scrolls
  (before, only once the sections began under the opening frame); above the
  first section no line is highlighted. The dead strip CSS is gone.

### 2026-12-13 — External balance-sheet series loaded; chart specs added

- The Saturday refresh loaded the eleven new EVDS series (TP.FDVY*, TP.ODEROLL.K1–K4,
  TP.BRUTDBORCOZEL.G3/G17/G30) from 2018; latest values match the EVDS3 read of
  2026-12-12. /economy#corporate-fx and /funding#external are live.
- Chart-spec entries `economy.corporate_fx_position`, `funding.external_rollover`,
  `funding.bank_external_debt` added to the catalog.

### 2026-12-12 — Page layout: no lone cards, no holes, rows of one height

Salim, on Credit after the proportions pass: the layout still looked broken.
A whole-page audit (every grid row at 1920px, every chapter) found cards left
alone in two- or three-column rows, rows of uneven card heights and floating
side tables.

- Report grids: cards in a row stretch to one height (source line at the
  foot); a lone last card takes the full row.
- `SectorTrend` facets: two or four panels go two across at 220px, never three
  across with one left over; an odd last panel in a two-across grid spans the row.
- `StackedArea`: on a wide card its legend stands beside the plot.
- `ChartRow` (chart + "The read" table on Rates and Economy): the table is a
  card the height of the chart, 300px wide, 14px text, not a 12px list
  floating on the page.
- DESIGN.md: layout rules added to "Measure and proportion".
- Follow-up after the live check: four facets still split 3 + 1 (a span rule
  out-ranked the four-panel override), and stretched cards left a blank band
  under the shorter chart. Now the line chart in a stretched card fills its
  height (`TimeSeriesChart`, `TrendChart`, `StackedArea`, compact
  `SectorTrend`), and five facets split their last row 3 + 2.

### 2026-12-12 — Proportions, second pass

- Capital: the four-bar 12-month waterfall (1234×280) now takes the wide
  column, with the levels and the attribution note beside it.
- Two-across small multiples on a full-width card: panels 220px tall, not
  605×180 strips.
- Profitability, NIM components: the group and period selectors move under the
  heading (they squeezed the title into a four-line column); the stacked bars
  keep their own 380px instead of the 320px history height.
- Asset quality: the NPL formation bars cap at 820px (eight bars ran 1234px).

### 2026-12-12 — One 1280px column, charts with a chart's proportions, larger text

- The site column (`--page-max`) is 1280px everywhere, not 1560px: the header,
  bank pages, Compare, Economy and every report now line up with the front
  frame. Six key figures sit three to a row.
- `SectorTrend`: beside a rail the plot takes the rail's height (320–440px)
  instead of a 320px strip over an empty band; a full-width card with one to
  three series puts its readout beside the plot from 1000px, so the plot is
  about 2.6:1, not a 3.9:1 ribbon. `TimeSeriesChart` and `TrendChart` do the
  same from a 1000px card (`.chart-split` in globals.css): Economy's reserves
  chart was 1514×320.
- Report text one step up: reading text 15px, secondary lines and readout
  labels 14px, readout notes 13px. DESIGN.md gains a "Measure and proportion"
  section.

### 2026-12-12 — Charts no longer jump as the pointer crosses the first periods

- Small multiples: the change line under each facet title ("+1.3 pp on the
  week · +2.4 pp over 13 weeks") vanished at a period with nothing to compare
  against, so every plot jumped up a line and back. The line is now always
  there (empty when there is nothing to say) and never wraps.
- Rail and readout notes (a lagging series' own date) keep their line once
  one has shown, so the plot under a readout holds still.

### 2026-12-12 — Credit vs the economy, the lending survey, and ROE against inflation

From the TCMB report review (Financial Stability Report, Nov 2026; Inflation
Report 2026-IV): three charts TCMB publishes that the site could compute from
data it already holds.

- /credit#economy: new credit over four quarters as a share of four-quarter
  nominal GDP (total, households, firms), with FX loans valued at the
  quarter-end rate so a lira move is not counted as lending; and household and
  firm loan stocks as a share of GDP. Weekly bulletin items 1.0.1/1.0.2/1.0.12
  at the last print of each quarter (null when none falls in its last 21 days),
  EVDS TP.GSYIH20.BY.B1GQ and TP.DK.USD.A. `lib/credit-economy.ts`.
- /credit#survey: TCMB Bank Loan Tendency Survey (TP.BKEA S001, S058, S024,
  S094), already in D1 and charted nowhere. Positive = easing / stronger demand.
- /profitability#returns: banks' assets grouped by each bank's TTM ROE against
  annual CPI (loss / below CPI / up to 10 pp above / more), latest quarter and a
  year earlier, plus the asset share below inflation over time. Takasbank
  excluded; a quarter counts once four in five of the usual banks have filed.
  `lib/roe-distribution.ts`.
- New EVDS series (`evds_scraper.py`, METRICS.md): non-financial companies' FX
  position (`TP.FDVY01/12/37/40`), external debt rollover ratios
  (`TP.ODEROLL.K1–K4`), banks' external loans and bonds by maturity
  (`TP.BRUTDBORCOZEL.G3/G17/G30`). /economy#corporate-fx and /funding#external
  chart them once the Saturday EVDS run loads the rows; until then the
  sections are hidden.
- Lending survey sign checked against 2018-Q3 and 2023-Q3: positive = eased
  standards / stronger demand (METRICS.md).

### 2026-12-12 — Regulation: loan growth against the caps; caps read from every TCMB release

- /regulation#caps now charts sector loan growth over a rolling eight weeks
  against the cap in force on each date: consumer general-purpose & vehicle,
  TL SME, TL non-SME and FX loans (in US dollars). Weekly bulletin, sector;
  the base is the print nearest 56 days back (±3 days, for holiday weeks);
  overdraft is left out because its cap applies to limits, which BDDK does
  not publish. Mirrors TCMB FSR (Nov 2026) Table IV.1.1 and charts IV.1.5–6.
- The caps table was stale: it read only the latest MPC summary that
  restates every cap in prose, so the 11 Nov 2026 release (a table raising
  four caps) was invisible and the page kept June's ratios. Caps are now
  parsed from every TCMB document since the eight-week regime began
  (16 Aug 2025) in all three forms TCMB uses (table, bullets, summary
  clause), restatements within 60 days are de-duplicated, and each cap runs
  back to the regime start at the "former ratio" its first change states
  (`capChanges`, `capTimelines` in `lib/regulation.ts`, tests on the real
  bodies).
- `SmallMultiplesTrend` takes optional per-panel `limits`: a dashed step line,
  with the panel reading the value against it ("Cap 3.5% · 0.4 pp above").

### 2026-12-12 — Compare metric definitions in Turkish

- The scorecard's metric families and definition lines (e.g. "stage-3 ÷
  total loans (audited)") had no Turkish; 22 keys added to tr.json.

### 2026-12-12 — Compare scorecard fits a tablet

- Below 1024px the scorecard uses the stacked layout (metric name over its
  row), so at 768px every pick's column is on screen instead of behind a
  sideways scroll. Phones still show two picks' columns.

### 2026-12-12 — Compare: right on first paint, no wrapped values on a phone

- The server reads the matchup from the URL too, so a bank page's "Compare
  with peers" paints that bank at once instead of the default four swapping
  out after load. The phone's chips and collapsed bench are CSS, not JS.
- Phone scorecard: money values stack the unit under the number, and the Δ
  column prints the bare number in the row's unit (a note says so), so no
  value breaks across lines.

### 2026-12-12 — Charts hold steady when the pointer moves between them

- Small multiples: moving from one plot to the next crossed a gap or a facet
  title, which cleared the reading (every value snapped back to the latest
  period, then forward again) and faded the other five plots. The reading now
  holds while the pointer stays inside the chart, and a facet title no longer
  fades the other plots (`use-plot-focus.ts`, `SectorTrend.tsx`).
- Isolating a series eases the other lines down over 160ms instead of
  cutting them (none under reduced motion).

### 2026-12-12 — Bank page to Compare (overhaul brief, section 4)

- Bank page header: ticker, institution type, latest quarter and reporting
  basis on the record line, and a "Compare with peers" link that opens
  /cross-bank with the bank already picked (`?banks=AKBNK`). The generic
  description line is gone.
- Compare keeps its state in the URL: `banks`, `frame`, `q` (quarter), `view`
  and `m` (over-time metric), defaults left out, invalid values dropped. Back
  and shared links reopen the same matchup.
- The board reads the latest quarter every pick filed, at or before the one
  chosen, and says so when it steps back. A Quarter control covers the last
  twelve quarters.
- On a phone the scorecard shows two picks' columns on a narrower grid with
  the metric name on its own line; every pick stays a dot on each axis.

### 2026-12-12 — Banks list: phone header no longer covers the first group

- Below lg the register sits in a horizontal scroller, which is the sticky
  container there; the header's site-bar offset pushed it down over the State
  group row. It now pins at 0 below lg and under the site bar on desktop.

### 2026-12-12 — Masthead and search (overhaul direction A)

- One 60px masthead: the mark, five routes (Sector, Banks, Compare, Markets, More; Compare links straight to its page), a search box and the language switch. The per-section link row under the bar is gone; its pages are in each menu, and sector links still carry `?asof`. A page with sub-pages (Economy, Non-bank, News) keeps its one sub-page row.
- Search (`lib/site-search.ts`, `components/search/SiteSearch.tsx`) finds banks by ticker, name, alias, Turkish or unaccented spelling; measures by their common names in both languages (NPL/TGA, CAR/SYR, ROE, NIM, LDR, LCR, inflation/TÜFE…) and sends them to their chapter; pages by title. Combobox keyboard model, "/" to focus. On a phone the box sits in the bar and the results open as a full-width sheet; language and theme move into the menu.
- Banks list: the list and its filter come first (filter within 200px of the top on a 390px phone), the key indicators after it; on a phone the table shows the bank and one figure chosen from a menu; filter, arrangement, sort and that figure are kept in the URL so Back returns to the same list. `ReportHeader` takes an optional description and drops a lone crumb that repeats the title.
### 2026-12-11 — Bank ownership: residual and total rows read once, never as free float

- **Raw labels (D1, read-only).** The shareholder grid carries four aggregate spellings: `TOPLAM` (18 banks), `Toplam (Total)` (12), `Diğer (Other)` (12), `Diğer` (6). The bank page, the Ownership tab and the `/ownership` graph each had their own regex for them; they now share one reader, `web/app/lib/kap-labels.ts` (`isTotalRow`, `isResidualHolder`, `disclosedShareholders`, `largestDisclosedShareholder`), which folds Turkish and ASCII spellings, whitespace and an English gloss, and matches exactly so a genuine name ("Diğer Holding A.Ş.", "TOTAL S.A.") is never dropped.
- **Not free float.** The "Diğer" row is what the named holders leave of 100%. It is now "Other shareholders, not named" with a note that it is not a measure of free float (the earlier entry today read it *as* free float; that framing is withdrawn). `kap_ownership` holds no `free_float` item rows at present, so the site shows no free-float figure.
- **Bank page.** "Owner" is now "Largest disclosed shareholder", ranked by disclosed share: the residual and total never rank, a missing ratio is unknown rather than 0, a 0% holder is never crowned, and holders tied at the top are all named. A totals-only or residual-only grid says no shareholder is named; a bank with no KAP rows says so without claiming it did not file.
- **Ownership tab.** "Disclosed shareholders" (KAP's grid also names index funds below 5%, and the non-listed form names every holder), with the KAP filing date; holders largest first (PASHA files its 71.7% holder last); a missing ratio prints "—" with no bar; a positive share under 0.05% prints "<0.1%", not "0.0%"; Turkish figures read "%40,8". Holder names keep initialisms in capitals (BIST, HSBC, LLC) and a name filed in mixed case keeps its own casing.

### TSKB and ALBRK equity tables: BDDK's Turkish copies replace the English ones (2026-12-12)

- **Source switch (7 filings).** TSKB consolidated 2022Q1, 2023Q1, 2023Q3, 2024Q1, 2024Q2, 2024Q3 and ALBRK 2025Q1 unconsolidated were stored as the banks' English translations, whose equity-change tables do not read. At Salim's request `audit_report_urls.json` now points them at BDDK's registry zips, with the previous URL under `_source_url_history`.
- **Replacing a stored PDF.** `scrape_to_r2` never replaces a valid stored report, so a corrected URL changed nothing in R2. `scripts/replace_audit_source.py` (`reextract-statement.yml` input `replace_source`) replaces exact partitions only. It requires a `_source_url_history` entry, a valid report of the key's basis, and a candidate that fully validates and fixes every statement the stored partition fails. The old object is kept under `superseded/`. `statement` now also takes a comma-separated list.
- **TSKB AT1 on the section heading (Turkish copies).** 2022Q1 and 2023Q1 print the AT1 amount on the "İLAVE ANA SERMAYE" heading and nil on the total row. The heading figure is taken only when CET1 + AT1 equals the printed Tier 1 exactly and AT1 shows no deductions: 2,916,300 and 3,816,000.
- **NPL footnote markers in parentheses.** TSKB prints "Kayıttan Düşülen (-) (1) - - 84.611". The source-cell check now treats "(1)" as a footnote marker when the disclosure carries the matching "(1) …" note, as it already did for a bare "1".
- **ALBRK 2025Q1 unco (filing misprint).** Rows 11.2 and 11.3 print totals of 13,072 for components of 13,702. Row XI and the closing row foot on the components. `_EQ_SOURCE_DEFECTS` waives exactly those two failures.
- **TSKB 2022Q1 cons cash flow is no longer waived.** The English copy prints V as 5,027,208 against I+II+III+IV = 5,011,183, which is why it sat in `_CF_SKIP`. The Turkish copy prints 5,011,183 and foots, so the waiver is removed and the statement is validated (2 checks pass).
- **SKBNK 2022Q4 unco capital (also switched).** The English copy drops the AT1 and Tier-2 rows, so the prior column read zero RWA. The Turkish copy reads CET1 2,873,826 / Tier 1 2,890,059 for 2021Q4, matching the three later 2022 filings. Its NPL and sector tables first failed on the Turkish copy and were kept from the English copy; both now read from the Turkish copy after the two fixes below. OCI stays from the English copy: the Turkish OCI statement prints no hierarchy numbers, so it extracts no rows.
- **Not switched: GARAN 2026Q3 unco, TSKB 2026Q3 cons/unco.** Neither BDDK's Turkish 2026Q3 copies nor the banks' English copies print a loans-by-sector table, so switching would fix nothing. Their red sector checks were a validator false alarm, fixed below.
- **Sector capture false alarm (GARAN 2026Q3 unco, TSKB 2026Q3 cons/unco).** These interim reports print no loans-by-sector table in either language ("not prepared in compliance with Article 25"). The broad sector + stage anchor landed on loan-type, off-balance and interest tables, and `capture_rows_missed` flagged 26–68 of their rows as missed sector cells. The capture now drops those rows only after a full extraction found no sector row, no selected page carries a cash-loan sector heading (the non-cash concentration note does not count), and no line names three BRSA sectors. A capture-only run keeps the old classification.
- **NPL, TSKB 2026Q3 unco (English copy).** "Exchange rate differences of non-performing" wraps onto "loans - - -". The FX row now joins that exact continuation.
- **Sector capture stops at the provision-movement note.** SKBNK 2022Q4 prints "Değer Ayarlamaları ve Kredi Karşılıkları Değişimine İlişkin Bilgiler" (3. Aşama Karşılık …) under its sector table, and those rows were captured as unknown sector cells. Lines after that caption ("Movements in value adjustments and provisions" in English) are no longer sector rows, up to the next caption that names sectors (ATBANK prints "Sektörlere göre nakdi kredi dağılımı" right after it, and that table keeps its capture). When the caption itself is missing, the rows stay as conservative unknown evidence.
- **Sector labels with a header prefix (SKBNK 2022Q4 Turkish).** "Sektörler/Karşı Taraflar (İkinci Aşama) (Üçüncü Aşama) Karşılıkları Tarım" was stored as an unknown sector. A header prefix is now stripped only when what follows is a known sector label.
- **NPL "Diğer (-)" sign.** SKBNK 2022Q4 Turkish prints "Diğer (-) - - 15,010": an outflow under a minus label with an unsigned cell. The other-movement row now takes outflow sign under a "(-)" label, in both the extractor and the NPL source check.
- **Staff count (profile) read from the income statement.** After the SKBNK 2022Q4 unco switch, `profile_cons_lt_unco` flagged its consolidated row: the Turkish copy's unconsolidated staff read 333,960, the "Beklenen Zarar Karşılıkları Giderleri" cell printed right above "Personel Giderleri". The real figure is "3,427 çalışanı". COLENDI 2026Q3 had the same fault (77, from "77 (166) Personel Giderleri"; it prints "çalışan sayımız 182'dir"). The number-before pattern now skips statement words (Giderleri, Temettü, Pay, Kredi, ve Hizmet), and "çalışan sayımız N" is read. Old vs new over 245 filings changes only SKBNK 2022Q4 TR (3,427), COLENDI 2026Q1 (129, as stored), 2026Q2 (154, newly read) and 2026Q3 (182).
- **ECL continuity check read "Expected Losses (-)" as no ECL.** After the switch, `check_audit_quality` reported "SKBNK 2023Q1 unco: ECL rows present at 2022Q4 but missing here". The rows were there: SKBNK's and YKBNK's English copies label them "Expected Losses (-)", which the check didn't match, so only the Turkish 2022Q4 quarter counted. The label match now includes it; on current D1 this adds SKBNK and YKBNK coverage and no new flag.
- **Measured (sector, NPL).** Old vs new over 245 filings: sector rows change only where they get more right (ATBANK 2022Q4 agri ECL 215 now read, matching its sub-sector; SKBNK 2022Q4 agri rows no longer unknown) or stay consistent with sibling rows (ATBANK 2025Q4 cons agri). Capture drops only provision-movement rows (13 banks' annual filings) and non-sector tables in filings with no sector table (TSKB, TAKAS 2024Q4). NPL rows over 236 filings change only for SKBNK 2022Q4. SKBNK 2022Q4 Turkish validates NPL 59/0 and sector 13/0. A branch-only Actions run of a full load and revalidate on the stored copies passes every statement for GARAN 2026Q3 unco and TSKB 2026Q3 cons/unco.
- **Measured.** A full load, capture and revalidate of the 7 Turkish copies passes every statement, except TSKB 2022Q1 NPL: its "Satılan" group-V cell is blank in the filing. Those NPL rows stay from the English copy, because `--require-passing` keeps them. Old vs new capital over 241 filings changes only TSKB 2022Q1 and 2023Q1 (Turkish copies).

### Stage provisions, sector stage coverage, KLNMA capital and balance sheet, VAKBN off-balance, KLNMA FX (2026-12-12)

- **Stage 1/2 provisions never read (YKBNK, EXIM, and one-digit cells).** `credit_quality`'s §7.2 provision rows missed YKBNK's English wording ("12-month provisions for expected credit losses" / "…for possible losses") and EXIM's "Increase in credit risk" without "Significant", and rejected a one-digit Stage-2 provision in Milyon TL filings (EXIM 2026Q2 "- 7", PASHA 2026Q2–Q3 "- 2", HAYATK 2026Q2 "- 6"). So `bank_audit_stages` held YKBNK (cons + solo) and EXIM Stage-2 books with no Stage-2 provision for 2022Q1–2026Q2. The bare EXIM label counts only at the start of a line followed by nothing but cells, and the one-digit floor applies only to a row that is nothing but cells, because policy prose repeats the labels ahead of "(1. Aşama)".
- **Derived total ECL.** `build_bank_audit_stages` summed whichever stage provisions it had, so YKBNK's "total ECL" was its Stage-3 provision alone, and the heatmap's provision intensity read it. Total ECL is now NULL when a stage has a book but no provision.
- **Site stage coverage divided unlike sets.** `credit-risk.ts` `stageAgg()` summed each Stage-2/3 ECL only where it was printed but each book over every bank, so YKBNK's and EXIM's books sat in the denominator with no provision over them. 2022Q1 Stage-2 cover read 16.2% against 18.5% like for like, and problem-book cover 28.9% against 32.0%. Each coverage leg, the problem-book cover and the migration scenario now divide one set of banks' provisions by the same banks' books. `n` counts the share set (35 in 2025Q3, not 37). Found by the overhaul prototype thread.
- **VAKBN 2022Q1/Q3 cons off-balance.** The filing prints "3.2.2.2. Vadeli Döviz Satım" under 3.2.1. `extractor._repair_child_before_parent` renames a child that appears before its own parent to the open parent's next code. It does this only when that code is unused and the parent's current and prior totals equal its children's sum exactly. Over 283 filings it renames 3.2.2.2 to 3.2.1.2 in VAKBN 2022Q1/Q3/Q4 cons and EXIM 2022Q3/2026Q2/2026Q3. Every rename was checked against the page.
- **KLNMA 2022Q1–Q3 cons FX position.** The currency header sits on staggered baselines ("ABD / Diğer" above "AVRO / Toplam"), so only EUR and Total were read and every row was skipped. `fx_position._stacked_header` folds in a neighbouring line made only of currency headings. Over 234 filings only these three change.
- **KLNMA 2022Q1–Q2 cons capital.** The current and prior tables sit on separate pages, and the prior page's "Ana Sermaye Toplamı" (6,555,814) was stored as current Tier 1. Tier 1 is now rebuilt as CET1 + AT1 when that agrees with the printed Tier-1 ratio × RWA within 0.5% and the read figure does not: 8,721,043 and 9,192,738. A zero RWA is a dash column, not a figure, so the 12 prior rows that stored one (KLNMA 2022Q1–Q2, SKBNK 2022) now store NULL. New check `cap_rwa_nonpositive` fails any RWA ≤ 0.
- **ZIRAATK 2026Q2 cons capital (filing misprint).** Own funds are printed as 76,844 less 48 on page 41, and the CAR (16.43%) agrees with that, yet the closing total prints 77,085. The figure is stored as printed. `revalidate_audit_db._CAP_SOURCE_DEFECTS` waives exactly that one composition failure and records the arithmetic.
- **Balance sheet: a short row swallowed the grand total.** In KLNMA 2025Q3 cons and COLENDI 2026Q3, "16.7 Azınlık Payları - - -" took "YÜKÜMLÜLÜKLER TOPLAMI" as its prior triplet, so the liabilities total was lost (prior minority interest read TRY 191bn at KLNMA). Neither the row merge nor the dash-fragment repair now absorbs a labelled total. KLNMA's 16.3 also printed its current FC dash on the wrapped label line, giving TL/FC/Total = 2,565 / 2,565 / 0. The dash goes back between the pair only when all six cells foot and the whole statement then reconciles to its total.
- **Measured.** Old vs new BS, off-balance and P&L over 234 filings: rows change only in those two liabilities statements and the six off-balance renames. Capital changes only in KLNMA 2022Q1–Q2 cons. Old vs new `credit_quality` over 234 filings: rows change only in the eight filings above, each checked against its page. YKBNK 2024Q1 cons reads 6,695,131 / 17,199,773 and EXIM 2022Q3 96,397 / 3,611.
- **Checked, not changed.** Audited Stage-3 cover is 61.5% for 2026Q3 against the BDDK bulletin's 74.3%. The banks' own III/IV/V tables give it: HALKB's gross 121,361 and GARAN's were read back from the filings. The gap is a difference of basis, not an extraction gap. TOMK prints Stage 1/2 provisions only as "Genel Karşılıklar", and the 2026Q3 row (5 / 36) does not agree with its balance sheet, so that row is left unread.

### Audit equity changes: printing slips, TAKAS's blank cells, and the filings' own misprints (2026-12-11)

- **Printing slips (KLNMA 2022Q2–2023Q2, TAKAS 2024Q4).** "(1000)" with no thousands separator, "158..727" with a doubled one, and "1,819.565" in a dot-grouped table each dropped or corrupted a row (TAKAS stored 1,819.565 as profit reserves). `_parse_row_tokens` regroups such a token only when the complete printed row then reconciles exactly and the existing read does not.
- **EMLAK 2026Q3 (Milyon TL).** A masked "(10)" or "(23)" is smaller than the row gate's 39-unit allowance, so the shifted read passed and put −3,963 under an OCI column. When both reads fit, the unmasked one now wins only if it reconciles exactly and the masked one does not.
- **TAKAS 2022Q3 prior block.** Row IV prints three values ~3pt above its label with the other cells blank, and TAKAS never prints "total excluding minority". The sparse-grid reader now joins a numeric line to the label-only row beneath it and fills that total from the components only when components + minority = grand total exactly (the rule `_try_fit` already applies).
- **Filings that don't foot (11 partitions).** ANADOLU 2025Q1/2026Q1, ATBANK 2023Q4, EMLAK 2023Q3/2024Q4 (cons + solo)/2025Q4, HAYATK 2023Q3, ICBCT 2023Q2 and TOMK 2024Q1/Q2 print rows that contradict their own totals or their OCI statement. `revalidate_audit_db._EQ_SOURCE_DEFECTS` records each failure with the page arithmetic. A failure is waived (counted as skipped) only when check, node, expected and actual all match, so changed data fails again.
- **NPL, HALKB English filings (6).** The R2 copies of HALKB 2023Q1–Q3 and 2024Q1–Q3 unconsolidated are the English reports, which wrap "…under non-" / "performing(+)" with no space. The re-extract after PR 160 rejected them; the continuation now accepts that.
- **Profile, DENIZ 2024Q1–Q2.** The activity report's KPI table prints its date header on the "Şube Sayısı" line, so each value pair sits one label late and the branch count (643) was stored as staff. `bank_profile._realign_kpi_table` moves the pairs back for that exact shape: personnel 12,696 and 12,599. Old vs new profile extraction over 283 filings changes only these two.
- **Measured.** Full load + capture + revalidate on the R2 copies (device archive; BDDK copies where the archive has none): KLNMA ×3, TAKAS ×2, EMLAK 2026Q3 and the HALKB six pass, and the 11 above pass with only their reviewed failures waived. Old vs new extraction over 280 filings: equity rows change only in those KLNMA, TAKAS and EMLAK 2026Q3 files, NPL rows only in the HALKB six.
- **Left open.** TSKB 2022Q1–2024Q3 (6) and ALBRK 2025Q1: production holds the English reports, whose text layer sets each row's values a row away from its label. The Turkish filings of the same partitions parse and foot.

### Audit NPL movement: layouts behind 30 of 35 failing partitions (2026-12-11)

- **HALKB (17 partitions).** The filing splits the transfer row as "Transfers from other categories of loans under non-" / "perfmorming (+) …" (its own typo). The wrapped-label merge accepted "Performing", "Loans" or bare cells as the continuation but not this, so the capture flagged an unmapped row and, in the unconsolidated filings, the extractor dropped transfers in, which broke the roll-forward. Both now read it.
- **COLENDI 2026Q1.** The opening row's dashes sit a few points above "Önceki Dönem Sonu Bakiyesi". The extractor, the capture and the source check (one shared `npl_disclosure.row_text`) now join a pure three-cell line to the balance label below it, so the opening balance is a stored 0, not NULL.
- **ING 2026Q3 (cons + solo).** "Kayıttan düşülen (-) - (9) 25": group V closes at 1,168 only with the 25 added back. A cell printed without parentheses in a parenthesised outflow row is now stored as a reversal (negative), per `npl_movement.outflow_cells`; it used to be stored +25 and subtracted. `check_npl_movement` reads outflows that way and still accepts the magnitude reading of rows extracted before (PASHA, TFKB, ING 2022–2026Q1 keep parenthesised signs).
- **HAYATK 2026Q2–Q3 (4).** "Satılan (-) 1 - - (65)": the "1" is a footnote marker ("1 65 TL tutarındaki …"). The source check now accepts a bare digit between label and cells when the disclosure prints a note starting with that digit.
- **GARAN 2023Q4, ALBRK 2026Q3, HSBC 2026Q1, KLNMA 2022Q1–Q2, TSKB 2026Q3.** The capture no longer calls a III/IV/V table a movement table on a lone "Diğer" row (GARAN's collateral table). It also drops nil rows it cannot trace: ALBRK's label-less "- - -", and HSBC's all-nil categories under a sale row whose V cell is blank. KLNMA's "Kayıttan Silinen" is now a write-off label.
- **Measured.** Full load + capture + revalidate per filing: 30 of the 35 failing partitions pass. Old vs new over 193 other filings: extracted rows change only in HALKB's three and ING 2026Q3. Capture changes in 10 filings, all of them the untraceable nil rows or the GARAN-style stock table. ISCTR's five partitions remain: its table leaves cells blank, and the source check has no blank-cell state yet.

### 2026-12-12 — Bank page: deposit maturity and lending to its own group

- First publish of `bank_audit_note_summary` (run 48969229173, Salim approved): 1,108 filings, 10,764 rows, 21,528 billed row writes; notes snapshot promoted. Deposit totals equal the audited balance-sheet deposits line for GARAN, HALKB, VAKBN, ZIRAAT, HSBC and TEB at 2026Q3.
- Risk & Capital tab: "How quickly deposits can leave" (due within a month, maturity buckets vs peer median, insured share of savings, trend with peer band). Ownership tab: "Lending to its own group" (cash risk-group loans % of loans, all risk-group loans % of capital, split by borrower, trend with peer band). `lib/note-summary.ts`, tested.
- Left open: the deposit-maturity note is refused or unread for 128 filings, including AKBNK, ISCTR and KUVEYT at the latest quarter.

### 2026-12-12 — Notes lane: per-filing summaries of three captured notes

- New table `bank_audit_note_summary` (migration `0058`) and its own publication lane `notes` (`TABLE_SETS["notes"]`, snapshot `state/bank_audit_notes.db.gz`), so the audit snapshot is never written by it.
- `scripts/build_note_summaries.py` reduces the deposit-maturity, deposit-insurance and risk-group graduated lanes (local only until now) to a few figures per filing: deposits by maturity bucket off the grand-total row (refused unless the bands meet the total within 0.5%), saving deposits inside / above the insurance limit, risk-group closing loans by party and cash / non-cash, risk-group deposits. A partition is rewritten only when its values change. Tested.
- `build-note-summaries.yml` (manual) rebuilds the document tables from the R2 capture ledger, mints the three notes and summarises; `publish` defaults to off. No publish run yet.
- First preview run (2026-12-12, no writes): 1,039 filings summarised (deposit maturity 655 kept / 124 refused, insurance 580, risk group 1,003), but the R2 ledger's latest quarter was 2026Q2: refresh-audit captures new filings into a run-local ledger only. The job now captures any extracted filing the ledger lacks into its local copy before summarising, and prints per-bank figures for review.

### 2026-12-12 — Bank page: new bad loans against peers

- The Risk & Capital tab adds "New bad loans" after the Capital block: the annualised formation rate (new NPLs ÷ average gross loans), the peer median and band each quarter since 2022, the bank's rank among the banks that filed the latest quarter, collections and write-offs/sales over the same months. `lib/npl-formation.ts`, tested.
- `passesValidationSql` now also gates on the `npl_movement` statement (3 failing partitions are left out).
- Measured against: Q3 2026 rates range from 0% (ATBANK, ICBCT, PASHA) to 19.1% (TOMK); GARAN 4.65%, ZIRAAT 1.65%, DENIZ 6.57%. Collections include repayments on older bad loans, so the collections share can pass 100% (ODEA 118%).

### 2026-12-12 — Capital: room to grow at the 12% target

- `/capital` gains a "Room to grow" section: per bank, the extra risk-weighted assets its capital could carry before the total capital ratio reaches BDDK's 12% target, capital vs RWA growth over the last two quarters, and how many quarters that pace would take to reach 12%. Sorted tightest first; the sector sum over the 35 banks with both quarters (Q3 2026: ₺12.7trn, 35% of today's RWA). `lib/capital-room.ts`, tested.
- The bank page's Risk & Capital tab adds one computed sentence under the capital figures, with its rank and a link to the full list.
- Measured against: the two-quarter window avoids the January 2026 RWA rule change (a year-on-year window shows RWA outgrowing capital at almost every bank, e.g. ZIRAAT +52% vs +30%). Not built on the per-bank buffer fields: they exist for one quarter (23 of 38 banks) and carry no D-SIB surcharge.

### 2026-12-11 — Bank page: key indicators inside the page column

- The bank page's vitals now sit in the chapter key-indicators card (`SectorMetrics`) inside the page column; the old full-bleed `Vitals` band broke out of the column on wide screens and stretched each card around one number.
- Every vital note is one plain, muted sentence (no amber or red emphasis). Ranks name their field: "2nd largest of the 37 banks that filed Q3 2026", so they no longer read against the Banks list's 38 (which also counts banks still on an earlier quarter).
- The CAR note says "12% target ratio" (BDDK's target, not the statutory minimum).
- Banks list: all five key indicators carry a quarterly sparkline (the three medians are now computed per quarter), and the median notes give the middle half of banks instead of repeating "Across 37 lending banks" three times. Takasbank's exclusion is said once.
- Bank page: plain section names (What changed, How it earns, Funding and loan book, Balance sheet / Income statement composition); a change that rounds to zero prints "0.00pp" uncoloured instead of a red "−0.00pp"; CAR change at the same 1 decimal as the ratio; stage amounts with thousands separators (₺3,201bn); the audit-opinion badge no longer prints a raw "2026Q3" and is translated.
- Bank Financials: statement tables in TL millions (were ten-digit TL thousands) with quarter headers ("Q3 2026", not "9/30/2026"); the first column is "Line item", left-aligned.
- Bank Risk and capital: sentence-case tiles with plain, uncoloured notes; the capital block names the 12% as BDDK's target ratio and drops the amber CAR; a one-panel small multiple (the rate-shock trend) now spans its card instead of half of it.
- Chart numbers use the typographic minus (−1.7%, not -1.7%), and a value that rounds to zero carries no sign.
- Bank Ownership: KAP's "Diğer (Other)" row is read as free float and its "Toplam (Total)" row no longer draws a 100% bar; holder names in title case (T.C. and T.A.O kept). News and filings: sentence-case section names; the transcript QA count ("unresolved speaker markers") is no longer shown to readers.
- Phone and Turkish: the Banks list keeps the bank column pinned while the figures scroll, hides the share bar and group-row gloss on a phone, and needs 600px instead of 820px; the earnings ladder puts label and value on one line with the bar under it, prints "%24,31" and "1,6 puan" in Turkish, and its notes and the stage rows are translated. Assets read "₺6.24 trn" as on the Banks list.

### Audit loans by currency: completeness check, extractor and validator (2026-12-11)

- **Completeness check.** 93 partitions (67 of them 2026Q3) failed `capture_rows_missed` on `loans_currency`: the lane's anchors match almost every notes page ("TL" is in every preamble, "kredi" and "sektör" in most prose), so the capture called segment tables, the OCI statement and liquidity tables "currency rows the extractor missed". A captured row now has to sit on a page with a TL-side and FC-side header on one line, carry a BRSA sector label and 2–8 cells, the page has to name three distinct sectors, and non-cash pages are out (`source_capture._currency_sector_rows`). Measured on 195 filings (the 107 staged ones, the 60 failing 2026Q3 filings and the 25 other failing ones from BDDK): old capture flagged 192, new capture flags 1, which is real.
- **Extractor.** That one is ATBANK: "Sektörlere göre nakdi kredi dağılımı", TP (%) YP (%) for both periods, printed under the provision-movement table. The extractor missed it (the title matches no sector heading, and the header sits below the first eight rows). It now reads it with the current and prior period from the side-by-side columns, ignores rows above the header and stops at the table's total, so the impaired-loans-by-sector table below cannot overwrite it. All eight ATBANK year-ends 2022Q4–2025Q4: 40 rows, 96 checks, 0 failures. No other filing of the 195 changes.
- **Validator.** `check_loans_currency` checked only the current period's footing at ±0.5%. It now checks both periods, each group total against its items, and each printed share against amount / total, at the rounding of the printed unit. A 100-lira misread of one prior-period item, which used to pass, now fails.

### 2026-12-11 — Banks list and bank page on the chapter frame

- **Banks list.** No logos (half were illegible squeezed wordmarks, five were placeholders) and no filings column (38 rows of the same quarter); a bank behind on filing says "Last filed Q2 2026" in amber under its name. Units sit in the column headers (₺ bn, %), the header stays pinned under the site bar, and a re-sort no longer remounts the table and jumps the page. Group rows say they carry total assets and median ratios. Key indicators are now indicators: combined assets, top-5 share, and the median ROE, NPL and capital adequacy of the lending banks; the filing count moves to the record line.
- **Bank page.** On the chapter frame: breadcrumb, title (the name once, no logo beside it), record line, and the bank's views as the chapter's pinned strip with the chart period at its right end. Tabs read Overview, Financials, Risk and capital, Ownership, News and filings; they stay on phones as one scrolling row.
- **Readable on the page.** Text floors at 12px across the bank page and the desk components; the peer strips are HTML that fill their column (no fixed-width SVG with 8px labels and a scrollbar on phones) with a neutral track; flags print their rule in plain words, not pseudo-code; reconciliation reads "n of m statements reconcile; not yet: …"; ranks name their field ("15th of 37 reporting banks", "8th of 23 deposit banks") and are locale-aware; "(§4)" and the duplicate assets rank are gone. Tested in `bank-brief.test.ts` and `Register.test.tsx`.

### Audit extractor: layout repairs for the newest filings (2026-12-11)

Partitions that failed their own validators on the 2026Q2/Q3 filings, fixed at
the reader rather than hidden:

- **Split rows.** When one period's figures sit a pixel or two off the label's
  baseline, the 3px line bucketing split one printed row in two and the parser
  stored the prior period as current (AKBNK 2026Q3 consolidated off-balance:
  12 failures). `_rejoin_split_value_rows` folds a values-only line back into
  the row above when its values sit within 6px and fill columns the row above
  leaves empty.
- **Small losses that look like footnotes.** Since filings print in millions,
  "(1)", "(7)", "(40)" are real cells: PASHA OCI, EMLAK/ZIRAATK equity, and the
  ODEA/KLNMA/COLENDI repricing position row lost them. Each lane now reads the
  bracket as a value only when that makes the row foot.
- **Detached minus signs** ("- 12.770", TSKB 2026Q2 cash flow) and **glued
  markers** ("1.1.1Alınan", AKBNK 2026Q3 cash flow/OCI page location), and a
  stray glyph before a marker ("c3.2.", EMLAK off-balance).
- ATBANK 2026Q2 unconsolidated cash flow is a typo in the filing (romans I and
  II misplaced, verified on p16); recorded in `_CF_SKIP` with the arithmetic.
- **Capital, prior period from the wrong column.** SKBNK and ZIRAAT (through
  2025) print "Current Period | Amounts related to treatment before 1/1/2014";
  the second column was stored as the prior period, so prior CET1, Tier 1 and
  RWA were 0 in 21 partitions (found by the cross-filing check). The prior is
  now read from the filing's own prior-period table. The same layout gives
  AKBNK 2022 and EXIM a prior row they never had; every new prior row's CET1 ÷
  RWA equals its printed CET1 ratio.
- **Liquidity, leverage current/prior swapped** where the row is set over two
  lines (ATBANK 2024Q4: "15 %7.16" above "Kaldıraç oranı %7.08"); page
  geometry now decides the column.
- ICBCT 2023Q4 restates its group IV NPL opening (15, printed twice; every
  other filing has 181): recorded in `_XF_RESTATED`.

Measured old code vs new code over 107 filings (2022Q3 and 2026Q2 for every
bank, plus the 2026Q3 failures): no lane's validation got worse anywhere. The
rows that changed were all recoveries, each checked against its sub-total;
this also restored OCI rows that had been silently missing at GARAN, ING,
BURGAN and EMLAK 2026Q2 and three KUVEYT 2022Q4 cash-flow rows. Capital and
liquidity were compared the same way over the same filings: only the cases
above changed. Tests:
`tests/test_extractor_layout_repairs.py`. Open: AKBNK 2026Q3 equity
(production copy passes; the fresh read does not) and COLENDI 2026Q3
liabilities.

### 2026-12-11 — Fixes from a live read of the new panels

- Funding, "Share of sector deposits by bank group": development and investment banks take no deposits, so their flat 0.0% line and row are dropped (the section says so). Two earlier data-driven filters (exact zero, then under 0.05% in every week) were replaced by excluding the group by name: these banks take no deposits by charter, which is the rule that should decide it. (The browser tab used to check them had served a stale copy of the page, so whether the second filter worked live is unknown.)
- Rates, Transmission: the pass-through bars and the "Change since" chart each take the full width (bars in two columns), instead of a short bar card beside a tall chart with empty space under it.

### 2026-12-11 — Every line chart on the same interaction

- `TrendChart`, `TimeSeriesChart` and `SmallMultiplesTrend` (Rates, Economy, Digital, Funds, Liquidity, the bank page, Asset quality) drop their floating tooltips and direct end labels for the kit's readout: names and latest values above the plot, following the cursor or finger to the period under it, with a crosshair and a dot per line. A finger keeps the reading after it lifts.
- One hook (`use-plot-focus.ts`) carries the pointer logic for all four charts, `SectorTrend` included. `plot-reading.ts` picks the value shown: the focused period, or the last value before it with its own date when series run at different cadences (tested).
- `TimeSeriesChart` moves to a time axis: a monthly series beside a daily one keeps calendar spacing instead of squeezing its months together (seen on a policy-rate chart in the lab).
- Axis ticks are 12px sans with calendar ticks (years, quarters or months); annotation notes 12px, not 9.5px mono; small-multiple panel names 13px, values 17px.
- Retired: `nearest-hover.tsx` and the end-label layer in `chart-end-labels.tsx`.
- **"Data as of" and weekly cards agree.** At the latest month nothing is cut, so weekly figures run weeks past it. The control now says so beside the month ("latest · weekly figures to 4 Dec 2026"), from the page's own coverage notes.
- **Small-multiple scales** use the kit's nice steps and include the peer band; padding never carries an all-positive series below zero (no "-0%" tick; tested). Consumer NPL by product gets a scale per panel, so housing and auto no longer lie flat under cards' 8%. A bank's own trends draw in one ink (`oneInk`): six colours for one bank's measures meant nothing.

### 2026-12-11 — Chart kit and type scale, redone together

- **Type scale.** Page frame and charts share six sizes: 36 page title, 24 section heading and headline figure, 17 card and panel titles, 14 body, 13 labels, 12 axes, notes and sources. Axis ticks drop from 14 to 12px so they are the quietest text in a card; chart values use the sans face with tabular figures instead of mono.
- **Interaction.** `SectorTrend` no longer floats a tooltip over the plot. The card's readout follows the pointer (mouse, pen or finger) and shows the hovered period, its value, the change on the previous period and over the stated window; a crosshair and dots mark the point. Focus comes from pointer events mapped through the plot's own gridline, so touch scrubbing works; a finger leaves the reading where it lifted. Single-series cards drop the legend line. Reference lines are labelled once, on the line. Group charts put each group's value and changes in its small multiple and drop the side rail. X axes tick year starts (or quarter starts on short ranges).
- **Actions.** The four hover-only icon pills become two visible, labelled buttons: Download (a menu: PNG, CSV, copy image) and Expand.
- **Frame.** Header rows and pages share one container (`.page-shell`, `--page-pad`, `--page-max`), so left and right edges line up. Only the main bar stays pinned; the section row scrolls with the page. Menu cards are one column; sections with sub-pages no longer list "Overview" twice.
- **Smaller fixes.** Single-measure rankings sort largest first and stop repeating the reporting period; the home ROE card title is a metric name with the computed comparison as its description; "100% reference" lines read "Loans equal deposits". Turkish indicators print the percent sign first, and "pp" translates as "puan".
- **Headers.** A chapter shows one date control ("Data as of"); the second date row ("Record … · W/E …", cadence dates) moves into the coverage notes. Header is one column; on a phone the year chips and the topic strip give way so the first figures reach the first screen. "Record" on other pages reads "Latest data". Menu and page names are sentence case ("Asset quality", "Markets and macro").
- `app/lab/chart-kit` (development only) renders the kit with synthetic series for review.

### Policy-rate pass-through on Rates (2026-12-11)

Rates' Transmission section now answers "how much of the central bank's move
has reached bank rates?": the current cycle is detected from the policy-rate
series, and deposit, commercial, consumer and housing rates are shown as a
share of the policy move since it began, plus their paths since then.
Tested in `pass-through.test.ts` (cycle detection with a reversal, no-move
series, base alignment); rendered locally on synthetic EVDS rows (the local D1
has none), then the rows were deleted. Open: check live after deploy.

### Bank-group shares of loans and deposits (2026-12-11)

Credit's "Bank groups" section and a new Funding "Bank groups" section show
who holds the sector's loans and deposits: state, domestic private, foreign,
participation and development banks as shares of the sector, weekly since
2019-11. The caption names the group whose share moved most in 52 weeks.
`groupShares` keeps a missing week null, never 0 (`group-share.test.ts`).
Open: check both chapters live after deploy.

### Rate shock on the bank page (2026-12-11)

A bank's market-risk tab now answers "what happens to this bank if rates
move?": a −5 to +5 point chooser sizes the 12-month change in net interest
income (₺ and % of capital) from the bank's own repricing ladder, next to its
peers' median, broken down by repricing bucket, with the +1 point figure's
history against the peer band. Uses the `/market-risk` sector rule per bank;
`peerBandsOf` generalises the peer band to any per-bank value. Tested in
`market-risk-shock.test.ts`; rendered on a preview page in light, dark and
Turkish. Open: check on a live bank page after deploy.

### 2026-12-11 — Rates on the chapter frame

- `/rates` moves onto SectorReport: key indicators with plain-sentence notes (no route links or coloured verdicts), then Policy and funding (corridor and sterilization), Transmission (loan and deposit rates, deposit ladder, each with its side read), Spreads (TL and FC) and The lira. The duplicate KPI card row is gone. Chart titles and series names are sentence case.
- The transmission sentence no longer names the cycle ("policy cuts reach deposit pricing first"); it states the policy rate's signed change on a year earlier.

### 2026-12-11 — Non-bank, Share of banking and Products on the chapter frame

- `/non-bank` and `/non-bank/share-of-banking` move onto SectorReport (header, contents, key indicators, sections in panels, Related, footer). The duplicate Stat row inside Depth is gone; vitals carry plain-sentence notes; a null segment share no longer draws as a zero bar.
- `/products` (still unlisted) moves onto the frame. Findings are computed from the matrix only (hand-typed counts and dated narrative removed); internal attribute codes and the source-file path are no longer shown to readers; the method notes are rewritten in plain sentences. Matrix drawer labels lose their mono caps.

### Peer bands on the bank page's trends (2026-12-11)

The six trend panels on a bank page now show the bank against its peers over
time, not only today: a grey band for the middle half of its licence class
each quarter and a dashed median, from the fleet panel the page already loads
(no new query). `SmallMultiplesTrend` takes optional `bands`; the CSV export
adds the three peer columns. Tested in `bank-brief.test.ts`; rendered in light
and dark on a preview page. Open: check on the live site after deploy.

### Audit validators measured, rounding fixed, cross-filing checks (2026-12-11)

Measured every audit validator by fault injection over the live snapshot
(`audit-extraction-gates.yml`, now with realistic misreads: neighbouring row,
wrong column, prior-period value, one misread digit; findings print to the job
log). Balance sheet and off-balance catch 92–100% of cell faults; cash flow,
liquidity ratios, credit quality, NPL movement, FX and loans by sector let
55–100% through. Two validator changes:

- Rounding floors follow the filing's printed unit, so a filing in millions no
  longer fails an identity on a 1,000 rounding gap (ATBANK, ANADOLU, FIBA,
  ALBRK, COLENDI 2026Q2–Q3).
- Cross-filing agreement for capital, liquidity, NPL movement and cash flow:
  the same year-end figure as printed by the bank's other filings. Misread-sized
  disagreements fail (YKBNK 2024Q1 prior NSFR stored as 1,938,198; SKBNK and
  ZIRAAT prior CET1/Tier 1 stored as 0; ICBCT 2023Q4 group IV opening);
  restatement-sized ones skip, because 43 of 45 PDF-checked flags were the
  bank's own comparatives, stored as printed. A whole-filing unit error is now
  caught in these lanes (capital 100% → 12% escaped, cash flow and NPL → ~0%).

`refresh-audit.yml` gained `revalidate=true` to apply a validator change to the
whole corpus without a new filing.

### Regions page: banking by province (2026-12-11)

`/regions` puts the FinTürk lane on the site: four key indicators, a province
map with eight measures and five bank groups, and İstanbul/Ankara/İzmir shares
of loans and deposits since 2007. Added to the Sector menu, sitemap and
pipeline graph. Checked against the full 2007-12 → 2026-09 history in a local
D1 (43,624 rows): 2026-09 sector loans sum to the national figure, and the
page renders on desktop, phone, dark and Turkish. Found while checking: BDDK
divided 2025's per-person figures by ~67.7m people instead of ~85m, unevenly
by province; the page flags that quarter instead of charting a false break.
Open: data appears after the Saturday refresh loads the history.

### Regulation on the chapter frame (2026-12-11)

`/regulation` opens like the chapters: "The state today" as the Key-indicators
panel, then sections for the loan growth caps, what changed, the policy rate
and reserves (two chart panels), the rules in force, what binds next with the
newly licensed banks, and the archive, each in panels. The old colophon is now
"How this page is compiled", in plain sentences, and still says the changelog
is summarised by an AI model with its match and conflict counts. The archive
no longer repeats its own heading under the section's.

### Economy and its five sub-pages on the chapter frame (2026-12-11)

`/economy`, `/economy/inflation`, `/budget`, `/foreign-trade`,
`/balance-of-payments` and `/economic-growth` open like the chapters. The
level figures (Economy) sit at the top of the Key-indicators panel through a
new `lead` slot on `SectorMetrics`; the computed read is the "Period
assessment" panel; the record table and Transmission sit side by side as
panels under "The record"; the flags are "Monitoring", each rule in plain
text with its criterion one click away. Section titles are sentence case and
links in notes say where they go ("Economy", "Inflation") instead of printing
a path.

### Ownership: "Diğer (Other)" is no longer an entity (2026-12-11)

The live read of `/ownership` showed "Diğer (Other)" as the most-shared
entity, "linking 12 banks". It is the residual row of the subsidiary and
shareholder tables, filed in a labelled form the residual check missed, and
only for shareholders. Both kinds now recognise `Diğer`, `Diğer (Other)` and
`Other` as residual, so it drops out of the network and the shared-entity
count. Also: Key-indicator notes share a baseline across a row, and Compare's
notes start with a capital.

### Digital, Funds and News on the chapter frame (2026-12-11)

`/digital`, `/funds` and `/news` open like the chapters: a breadcrumb, a plain
description, the record line, a contents strip with the period control (Digital
and Funds), Key indicators in one panel, each former numbered section as a
sentence-case section whose charts sit in panels, a Related directory and the
sector footer. The source details that the old mono-caps colophon carried stay
in each page's record line and section notes.

### Compare, Ownership and Actions on the chapter frame; readable labels site-wide (2026-12-11)

`/actions` (both the sector view and `?ticker=`) moves onto the frame: five
indicators, each filing table in a panel under a sentence-case section, and
"What this page cannot say yet" without code paths. `/ownership` follows the same frame: crumbs, Key indicators with plain-sentence
notes, the network in a panel, and a Related directory. `/cross-bank` opens like a chapter ("Compare banks", Banks / Compare crumbs,
the sector footer). The bank picker is a panel of toggle chips grouped by bank
type, each pick wearing its colour; the peer frame is a segmented control
beside it ("Their types" renamed "Same bank types"). The frame's medians sit in
a Key-indicators panel, and the scorecard is a section opened by its computed
read, drawn in a panel with sentence-case headers and 11–14px labels.

Site-wide, every reader-facing label set in 8–10px mono capitals (desk
headers, section meta, observation rails, table headers, standings, flags,
colophons, chart feet, and the same pattern in 28 page files) is now set at
11–12px in sentence case, as DESIGN.md's type rule already required. Admin and
lab pages are untouched.

### Banks list on the chapter frame (2026-12-11)

`/banks` opens like a chapter (`ReportHeader`, Key indicators, a section,
`ReportDirectory`, the sector footer) instead of the old desk header with
mono-caps scaffolding. Four indicators (banks, combined assets and top-5 share
with quarterly sparklines, latest quarter); "bank-quarters archived" and the
repeated read are gone. Combined assets now says why it differs from the
overview's bulletin total. The register is a panel: a segmented By group / By
size control, a real search field, sentence-case sortable headers, readable
rows, quarters as "Q3 2026", and a "New" tag on banks with under three years
of filings, whose ratios can be extreme.

### FinTürk lane: banking by province (2026-12-11)

New lane `src/finturk/` → `bddk_province_stats` (migration 0057), from BDDK's
FinTürk bulletin: loans, deposits, retail and sector credit, branches,
per-capita figures and gold for 81 provinces × 7 bank groups, quarterly since
2007-12. One wide row per quarter × province × group keeps the full history at
about 44k rows. Each quarter must pass the identities BDDK's numbers obey
exactly (0 misses in 4,509 cells on 2026-9, and the printed ratios match the
column quotients) before it is written. Runs in the Saturday refresh; the first
run backfills. Part of the new-data proposal Salim approved; it feeds the
Regions page and its map.

### Header and menus redesigned (2026-12-11)

The site header is one pinned piece on every page: the bar and the section
row no longer scroll away on desktop, and pages dock their own sticky toolbars
under it through `--nav-h` instead of replacing it at `top: 0`. The full-width
menu sheet (links spread across the screen, page dimmed, height changing per
section) is replaced by a card anchored under its button, with a line on what
each page holds, a 150ms fade, hover-intent timing and in-place swapping. Bank
pages pin only their tabs; on phones the sector toolbar scrolls with the page.
Salim asked for it after reading the live site.

### Bank page: real ROE and at-median reads (2026-12-11)

The peer read printed the Fisher real ROE as a gap in points ("7.9pp under
inflation" for Akbank, where the gap is 10.4pp); it now reads "Real return
−7.9%", matching the flag. A gap that rounds to zero reads "at the median"
instead of "0.0pp above the median".

### Redesign phase 6b: Data and methods (2026-12-11)

New `/data` page, the reference layer's front door and a "More" nav item:
each source with the latest period held and the date it was loaded (the same
status the /pipeline graph reads), the metric registry's definitions with a
link to each figure's home chapter (`MetricDef.home`, new), chart downloads
and the public API with its live coverage, and links into the methodology
notes. Methodology highlights it in the nav; the sector footer links it.

### Redesign phase 6a: bank page trends and descriptive reads (2026-12-11)

The bank Desk gains the plan's six trend panels (ROE, NIM, NPL, cost/income,
CAR, LCR), one per measure on its own scale (`SmallMultiplesTrend`
`independentScales`). The peer reads and flags state figures instead of
verdicts ("thinnest buffers", "worst book", "equity compounds a real loss",
"funding is not a constraint" are gone). Holder names with no Turkish letter
are cased in English (Garanti's owner no longer reads "Bılbao"), and the audit
badge names failing statements in words, not column codes.

### Redesign: fixes from reading the chapters live (2026-12-11)

- Deposit cost, the free-funding sizing and its research signal use trailing
  12-month flows (YTD + last December − the same month last year) instead of
  YTD × 12/month, so the series no longer jumps every January and sits on the
  same basis as the CPI 12-month average it is drawn against.
- Credit and Funding "What changed" follow the last weekly print at the latest
  view (it ran on the monthly calendar's month, two months behind the tiles).
- Quarters read "Q3 2025" in English everywhere a bare quarter is shown.
- Capital's leverage chart is a multiple (×), matching its tile. Profitability
  drops the ROA × leverage note (it printed a second ROE that disagreed with
  the first), stops the CPI line at the last ROE month, and dates the NIM low.
- Chart titles on Asset quality and Credit lose the old title case and "(%)"
  suffixes; SME notes and the cards note read as plain figures; the CPI-only
  real loan growth chart moves to Credit's reference block.

### Redesign phase 5a: Funding and liquidity chapter (2026-12-11)

New `/funding` chapter replaces Deposits, Liquidity and Market Risk in the
menu. It keeps the plan's seven figures: deposit growth nominal and real and by
group, the FC share of deposits, the demand share, TL and FC loan/deposit for
public and private banks, LCR and NSFR, net CBRT funding with its sign stated,
and the one-year repricing gap, plus What changed against a year earlier.
`/deposits`, `/liquidity` and `/market-risk` stay as its detail pages (titled
"... detail", breadcrumb back to the chapter, menu highlight on the chapter);
every existing link to them still works.

### Redesign phase 4d: Credit on the chapter template (2026-12-11)

What changed (52-week loan growth, FX-adjusted 13-week momentum, real
constant-FX growth, FX share, each against the same month a year earlier),
then momentum, growth contributions, bank groups, retail, SME and real growth.
The 4-week pace, bank-group currency detail, credit by activity and maturity,
card and overdraft detail, SME level and structure, and non-cash lending move
to "More from the bulletin". Period assessment and the period-changes table
are removed; group, retail and SME notes are reworded to state figures only.

### Redesign phase 4c: Profitability on the chapter template (2026-12-11)

What changed (ROE TTM, NIM, cost/income, CPI 12-month average), then returns
(ROE against inflation, ROE by group, bank comparisons), the income statement
(monthly profit and the bridge), margins and costs (fee coverage, NIM
components, cost/income, NIM by group) and the deposit cost against inflation.
ROA, opex/assets and fee share by group, the CPI tile, the profit components
and the demand-deposit sizing (levels, engine bars, the sizing note) move to
"More from the bulletin". Period assessment and the period-changes table are
gone; chart claims state levels and directions without verdicts ("costs eat",
"the free money is worth", "a YTD average cannot show that").

### Redesign phase 4b: Capital on the chapter template (2026-12-11)

Key indicators, What changed (CAR, audited CET1, RWA density, equity growth),
then capital adequacy by group with the 12-month bridge, composition (capital
stack and audited ratios), RWA density, leverage, and the bank comparisons.
The capital bridge, audited composition tiles, RWA by risk type, derivatives,
equity growth and total equity move to the collapsed "More from the bulletin"
block. Period assessment, period-changes table and the transmission panel's
place in the main flow are gone; leverage is shown as a multiple in the tiles.
Verdict wording ("lean hardest", "arithmetic dressed as a forecast", "most of
the ratio bought") is replaced with descriptions.

### Redesign phase 4a: Asset quality becomes the chapter template (2026-12-11)

The plan's chapter order on one page first: key indicators, **What changed**
(computed lines: NPL ratio, provision coverage, Stage 2 share, SME NPL ratio,
each a run of rises/falls or the change against a year ago; `metricChange` in
lib/overview.ts), then six figures in their sections (NPL and coverage by
group, NPL by consumer product and commercial/SME with the attribution of new
bad loans, credit stages, NPL formation and collections), then **More from the
bulletin**, a collapsed reference block holding the weekly stock, NPL by group
bars, retail and SME detail, consumer NPL composition, manufacturing and the
Stage 2 migration scenarios. Nothing is deleted. The Period assessment box and
the period-changes table are gone from this chapter, and the stages panel
states figures without verdicts ("the stronger warning", "the visible tip").

### Redesign phase 3d: "Data as of" follow-ups (2026-12-11)

- Snapshot panels (credit structure and Table 14, bulletin loan detail,
  deposit brackets and maturities, liquidity maturity ladder) picked the
  latest month with an unbounded `MAX()` subquery, so at a past month the cut
  dropped them and the panel went empty. The subqueries now take a ceiling
  (`asOfStamp100` / `asOfStamp12`, lib/request-as-of.ts) that is above any
  real stamp when no month is set.
- Asset quality's real NPL-stock tile said "awaits the CPI print" whenever the
  real figure was missing; at early months the missing input is 52 weeks of
  weekly stock, and the note now says so. Its note drops "just".
- Vitals bands reset the left padding of every row-start cell, so a second
  row (the bank page's NPL tile) no longer sits indented.

### Redesign phase 3c: every sector chapter follows "Data as of" (2026-12-11)

The seven chapters (credit, deposits, liquidity, asset quality, capital,
profitability, market risk) take `?asof=YYYY-MM` like the overview and show the
same bar (without the compare choice). The cut is one choke point:
`readAsOf()` (lib/as-of-server.ts) resolves the month against the Table 15
calendar and sets it for the request; `cachedAll` then drops every row dated
after that month (lib/request-as-of.ts: `period`, `period_date`, `date`, or
`year`+`month`/`quarter`). Rows are cut after the KV-cached read, so cache keys
and cached rows are unchanged, and with no `asof` nothing is cut. The section
row, the breadcrumb and the "Related sector analysis" links carry the month.
Left open: rows a query returns without any date (a "latest snapshot" with no
period column) are not cut; client-side fetches are not cut.

### Redesign phase 3b: fixes from a hands-on read of the live site (2026-12-11)

- **Trailing twelve months for ROE, ROA, NIM and opex/assets** on the home,
  /profitability and their Reads. Table 15 publishes these YTD-annualized, so
  every January printed one month annualized and the charts dipped with no
  event behind them. `ttmFromYtdAnnualized` (lib/profitability.ts) forms
  `ytd(m) + ytd(prior Dec) − ytd(prior year, m)` from the de-annualized ratios
  and leaves out any month whose inputs are missing. Sector signals and the
  app API still read the published ratio and say so.
- **Descriptive Reads.** Verdict clauses ("comfortable", "the book is genuinely
  deteriorating", "inflation passes through wages with a lag", "margins
  widening as funding reprices down") are gone from the chapter assessments;
  the figures and their m/m or y/y changes stay.
- **One date style.** `tx()` now shows a bare ISO month or day as "Oct 2026" /
  "Oct 30, 2026" in English too (Turkish already did), so chart axes and
  "Latest values" stop reading "2026-10" beside "Oct 2026".
- **Home:** chart titles no longer repeat the tile figure; deltas say "pp".
- **Bank page:** the owner line skipped only an exact "Toplam" row, so a KAP
  form labelled "Toplam (total)" showed as the owner at 100%.

### Redesign phase 3a: the live overview home with "Data as of" (2026-12-10)

The home page is now one month of the sector at a time. `?asof=YYYY-MM` reads
any month we hold, `?cmp=prev` compares with the month before (default: a year
ago), and the bar that sets both is plain links, so every view is a shareable
URL. Series are cut at the end of the month on the server before anything is
computed, so tiles, "What changed" and chart titles describe exactly what the
charts draw; a comparison is a calendar month, never "n observations back".
The page drops the bank-type scorecard, period-changes table, standings,
transmission panel and the Read (group comparisons live in the chapters).
Balance-sheet structure and the operating network stay, at the latest month
only. Checked by rendering against a seeded local D1 at the latest month and
at `?asof=2025-06&cmp=prev`.

### Audit quality: `ecl_bs` stops flagging lasting shifts; credit_quality repair run (2026-12-10)

The production repair (`reextract-statement.yml`, credit_quality, QNBFB/ISCTR/ATBANK/ODEA,
force + require_passing) replaced 98 partitions with 0 rejected and 133/133 passing.
Its quality scan raised 25 `ecl_bs` flags, 13 of them ATBANK quarters after the
bank's ratio rose from ~0.7 to ~0.9 in 2025 — a real shift the whole-history median
read as drift. `_stage_ecl_drift` now also requires the quarter to sit off the median
of its two neighbours either side, so a spike still alerts and a lasting shift does
not (tests in `test_audit_quality_checks.py`). Reading the other flags against their filings:

- GARAN 2023Q4 uncons: "5.1.1.4 Nakit ve nakit benzerleri beklenen zarar
  karşılıklarına ilişkin bilgiler" (cash ECL) was classified `loans_ecl` and
  replaced the loan provisions (S1 1.9m, S2/S3 0). `_classify_section` now sends a
  loans-ECL heading that itself names a non-loan asset to `other_ecl`; S1/S2/S3
  become 4.78m / 26.62m / 14.65m (S3 coverage 67.6%, neighbours 69.6% / 65.2%).
- FIBA 2025Q4 cons: the FC-only NPL note's banner reads "abancı para olarak
  kullandırılan" (sic), so `_NPL_FC_ONLY_HEADING` missed it and its 25.8m stood in
  for the 3.74bn book. The pattern takes `y?`; the existing gross override was
  already correct, and the provision now follows (2.49bn, coverage 66.6%).
- ANADOLU 2022Q1 cons: a defect in the filing. The movement table's Group V
  provision and net are transposed (376,921 / 681,435); the by-borrower table on
  the next page gives 676,241 + 4,700. Left as filed.
- FIBA 2024Q1 cons: stage ECL is in line with its neighbours; the suspect figure is
  the stored balance-sheet 2.5 row (the ratio implies ~0.77m against 1.16m / 1.30m
  either side). Not changed here.
- HAYATK 2024Q4, PASHA 2024Q2, ICBCT 2023Q3–2024Q1 read correctly (Group III NPL
  inflows with low provisions; ICBCT's BS 2.5 rose while loan ECL did not).

Fleet check: the two extractor changes, run over 221 unconsolidated filings plus
122 staged filings of every period and kind, change only GARAN 2023Q4 uncons and
FIBA 2025Q4 cons.

### Redesign phase 2c: registry captions on the sector pages, no repeated value strips (2026-12-10)

Fourteen `ChartFoot` strips under `SectorTrend` charts on Capital, Liquidity
and Deposits printed the same latest values and changes as the chart's own
"Latest values" rail; they are removed, and where only the strip carried the
comparison window, the chart now takes it (`deltaPeriods`). NPL ratio, NPL
coverage, capital adequacy, loan/deposit, and weekly loan and deposit growth
by group now print the registry caption instead of hand-typed basis lines.
Deposit growth's registry basis no longer claims development & investment
banks are excluded: the sector line includes them; only the group panels
leave them out. The home page keeps its strips until it is rebuilt.

### Redesign phase 2b: metric registry and chart-kit gate (2026-12-10)

`web/app/lib/metric-registry.ts` defines each shared figure once (format,
precision, cadence, window, basis, source) and builds its caption;
`SectorTrend` takes `metric=` and prints it. `/profitability` is the pilot:
its ROE, ROA, NIM, cost-to-assets, fee-share and cost/income charts now carry
the built caption instead of six hand-typed basis lines, and the `ChartFoot`
strips that repeated the chart's own "Latest values" rail are gone. A test
fails when a registered string has no Turkish entry. New CI gate
`check_chart_kit.py`: recharts only inside `web/app/components/` (five older
route-local charts grandfathered on a shrink-only list) and no smoothed
curves.

### Redesign phase 2a: the Front Page foundation (2026-12-10)

The foundation half of draft PR 109 (built 2026-11-30) is merged; its home
page is not. Every page now sits on the Front Page tokens: a white page and
cool ground instead of a sheet on a desk, ultramarine as brand, links and chart
hero, a re-stepped dark theme, and six entity colours that pass the colorblind
validator for every pair in both themes (closing the 2026-07-30 known issue).
Familjen Grotesk replaces Instrument Sans and IBM Plex Mono; it draws the lira
sign, which Instrument Sans did not (every ₺ was a fallback glyph). A top bar
with section panels and a current-section row replaces the left rail. The
mobile app takes the new colours. Page layouts are unchanged; the home page's
opening block and chapters stay on the PR 109 branch as reference for the
live overview in the 2026-12-10 redesign plan, so `/sector/ratios` keeps its
`?type=` redirect.

### Redesign phase 1b/1c: Turkish number formats, trailing-year cost/income (2026-12-10)

Turkish pages printed figures with English separators ("34.6%", "1,234.5",
"+0.3pp"). `formatUnitLabel` now also converts standalone figures and slot
values: `%34,6`, `1.234,5`, `+0,3 puan`, `8,9×`; years and quarter labels are
left alone, English is unchanged. Bank-page leftovers (Rank, Branches, Staff,
"upper half", "cost / income", the q/q notes) now go through `tx()`.

Cost / income on `/profitability` and in the `profitability:cost-income`
signal is now trailing twelve months (`costIncomeTtm`: YTD + prior December −
prior same month). The YTD ratio it replaced reset every January to one
month of costs against one month of income. A month whose prior-year inputs
are missing is left out, not zeroed, and the year-earlier comparison is the
same calendar month rather than "13 observations back". ROE and ROA stay
BDDK's published YTD-annualized ratios (one ROE per page); the chart now says
so and that they reset each January.

### The coverage-spine alert no longer fires through the quiet season (2026-12-10)

`refresh-audit.yml` has no schedule between Nov 30 and Jan 20, so the spine
marker's 10-day limit started paging daily on 2026-12-10 ("last sync 10.2d ago")
and would have until late January. The limit now counts from the workflow's
last scheduled day, read from its own cron lines, so a spine that stops
updating inside a filing window still alerts after 10 days.
### Redesign phase 1a: no scaffolding, fewer misleading charts (2026-12-10)

First step of the redesign plan (site review of 2026-12-10). Visitors no longer
see redesign notes: the reference divider reads "All series" with no "03" or
"carried over… restyled, not removed" label; a bank with no fact-checked memo
shows its audit opinion instead of an "Analysis pending … analyst-daily.yml"
placeholder; Regulation says "an AI model" instead of naming it; Admin and
Pipeline leave the public sidebar (the routes still work). Charts: lines are
drawn straight instead of monotone-smoothed; `ChartFoot` drops High/Low unless
a caller opts in with `rankGroups` (it was ranking LCR against leverage);
deposit GROWTH excludes development and investment banks, whose near-zero
deposits printed −100% and stretched every shared axis (levels still include
them); group growth is no longer coloured red for being below the sector; fund
hedge and precious-metal categories get distinct colours; the AUM index names
its base month. Open: TTM ratios, Turkish number formats, the data checks from
the review (LCR 2025 Q2 is with the audit-integrity work).

### One missing TÜİK table no longer blocks the rest (2026-12-10)

The manual refresh after the certificate fix reached the TÜİK step and stopped
there: the domestic PPI Main Industrial Groupings table (2003=100) is gone
from TÜİK's theme tree (only the archive and the non-domestic index remain),
`find_url` raised, and the GDP-detail rows parsed in the same run were never
written. `update_tuik.py` now collects each table on its own, writes what it
found, and still exits non-zero naming the missing table. The PPI MIG series
(`TUIK.PPI.MIG_*`) stop at their last stored month until the table's new home
is found; the `economy.inflation_ppi_mig` anchor (2026-05) still verifies.

### Stage-3 / ECL misreads fixed, provisions now checked against the balance sheet (2026-12-10)

An integrity review traced four published figures to the wrong table in the
filing (all unconsolidated unless noted):

- **QNBFB 2025Q3** S3 provision 2.31bn → **27.74bn** (coverage 6.2% → 74.2%). The
  FC note "6.10.3 … None" leaked its FC-only scope past the numbered heading
  "6.10.4", rejecting the real table; the "6.10.5 interest accruals" note won.
- **ISCTR 2025Q2** S3 provision 4.66bn → **33.58bn**, gross 7.23bn → **51.07bn**
  (same two causes, "f.8.3 / f.8.4 / f.8.5"). f.7 prints the 33.58bn total.
- **ISCTR 2025Q3** S1/S2 ECL 6.64 / 8.38bn → **11.00 / 26.73bn**: the §7.2 stock
  table wraps its values below the label, so the P&L *expense* note ("(Stage I)",
  Roman) won.
- **ATBANK, every quarter 2022–2026, both kinds**: the due-from-banks ECL table
  under "4. Bankalara ilişkin bilgiler" was read as the loan ECL, so S3 ECL was 0.
- Found by the new check: **ODEA unconsolidated, every quarter 2022–2026** stored
  the P&L expense note as its S1/S2 ECL stock (ratio to BS 2.5 was 0.40–0.48).

Extractor (`credit_quality.py`): numbered headings bound the FC-note scope; the
NPL interest-accrual note is excluded; the borrower-category NPL note is summed
across categories when every gross − provision = net identity and the printed
parent foot (it replaces a first-category read, never an independent closing
balance); §7.2 values wrapped onto the next line (either direction) are read and
expense-note candidates (a Stage-3 row right below) are refused; a generic ECL
heading under a banks/cash/securities note — including one carried from the
previous page — is not the loan ECL. Measured on 321 filings (all 221
unconsolidated 2025Q1–2026Q2, plus every ATBANK/ISCTR/ODEA/QNBFB filing from
2022): only the partitions above changed, apart from COLENDI 2026Q2 losing a
Stage-1 ECL that was also the expense note.

Validator: `check_stages` adds `stages_bs_ecl` — Σ stage ECL ÷ |BS 2.5| must sit in
[0.3, 1.05] when all three stage ECLs exist (`_STAGES_BS_ECL_BAND`, calibration
in its comment; a first cut at 0.5 rejected the corrected ATBANK consolidated 2023Q1/Q2, 0.49 and 0.385, in the repair dry run).
`check_audit_quality.py` adds alert-only `cov_drop` and `ecl_bs` scans for the
0.3–0.8 range the band cannot separate from structure (PASHA, ICBCT).

Web: the scorecard (`heatmapPanel`) and the sector stage, capital and liquidity
aggregates drop a partition's metrics when its own validation for that statement
fails (`validation-gate.ts`). Sector LCR is Σ HQLA ÷ Σ net outflows when ≥80% of
the asset weight discloses components, else the asset-weighted median; NSFR is
the asset-weighted median. The mean let COLENDI (2,316,303%) lift 2025Q2 to 403%.
The bank page's "automated checks passed" header now states the stored result.

Production: targeted `reextract-statement.yml` runs on `credit_quality` for the
affected banks; see the run links in the PR thread.

### BDDK's renewed certificate is trusted again (2026-12-10)

BDDK replaced its site certificate (the old leaf expired 2026-11-15) with one
issued by `GlobalSign GCC R46 OV TLS CA 2025`. The server still omits the
intermediate, and the bundled `src/scrapers/_ca/bddk_intermediates.pem` held
only the 2018 one, so every BDDK request failed TLS verification. The
manual `refresh-data.yml` run 48636455668 stopped at the weekly step before
any D1 or R2 write. The new intermediate is added beside the old; a request
that failed with `SSLError` against the old bundle now completes.

### The 2026Q3 validation flags: checks, parsers and one classifier (2026-11-30)

The quarter's flags below ("What the quarter's validation says") were read
against the filings, lane by lane. **In NPL movement and FX position, 51 of
the 56 failures were the check, not the data. All 12 free-provision failures
and six of the seven core-statement filings were extraction defects**, every
one in the new Milyon-TL filings or a bank's new layout. Code, tests and the measurements below are done. **D1 changes only when
the repairs at the end of this entry are dispatched**; until then the live
validation rows are the old ones.

**NPL movement, 45 partitions — mostly the source check, not the data.** The
source-cell check read a table's period from a "Cari/Önceki Dönem" caption.
Interim filings print one movement table with no caption, so the capture wrote
no cell evidence (`npl_source_cells_missing`, 21) or took a caption from the
table above it (`npl_source_cell_reference` on every row, 13 — AKBNK's
restructured-loans note says "Önceki Dönem"). It never passed on an interim
filing: all 45 2026Q2 failures are the same family. The extractor never used
captions (first movement block current, second prior), and
`npl_disclosure.MovementPeriods` now applies that rule for the capture writer
and the check alike, with a caption inside the disclosure still naming its
block. Four label shapes the check also misread: a bare-date balance row
(ODEA, ALNTF), a date inside the opening label (AKBNK "…: 31 Aralık 2025",
KLNMA "(31.12.2025)"), an opening label wrapped onto its own line that looked
like a caption (COLENDI), and parenthesised category amounts under an outflow
(ING, TFKB). Recaptured with the new code, 36 of the 45 pass.

Two were real: YKBNK's 2026Q3 tables close on "Cari Dönem Sonu Bakiyesi" and
carry "Yabancı para değerleme farkları", neither in the label taxonomy, so
`closing_balance` was NULL with every flow present
(`npl_movement_balance_missing`). Re-extracted locally, both partitions tie
(roll-forward 6/6) and their source cells pass 42/42 and 39/39.

Seven stay red, deliberately: ISCTR prints nil cells as blanks, so its
sparse rows never become three-cell data rows (2); HAYATK's prior "Satılan"
row carries a stray "1" before its cells (2); ALBRK consolidated has an
unlabelled dash row (1); and ING prints group V write-offs as +25 where the
other groups are in parentheses, and its printed closing ties only with that
sign, which the stored outflow convention cannot hold (2).

Q2 is not repaired by this. A fresh capture of 2026Q2 shows rows extracted
before `other_movement` existed (NULL where "-" is printed) and provisions in
the old signed convention (KLNMA, PASHA); a Q2 re-extract would align them.

**FX position, 11 — the check.** `fx_cross_period` compared the prior column
with the year-end in thousands at 0.5% or 2 thousand TL. From 2026Q2 the prior
column re-prints the year-end line by line in millions, so its total carries
~20 roundings: up to 2.733M across all 130 2026Q2/Q3 partitions (AKTIF). The
tolerance is now two printed units in one unit, five across a unit change
(`unit_scales`). Revalidated over all 1,212 partitions from 2020: 18 clear,
none turns red. TOMK unconsolidated is a sign correction by the filer — its
2025Q4 to 2026Q2 filings print the net off-balance position positive, the
2026Q3 filing re-prints 31 December 2025 as (2.763) — and joins
`_FX_XPERIOD_SKIP`. Its stored net off-balance for 2025Q4–2026Q2 is therefore
wrong-signed as printed; no check compares net off-balance with receivables
less payables, and none was added.

**Free provision, 12 — the classifier, and all 12 were real.** In millions a
stock under a thousand has no thousands group ("610 Milyon TL", AKTIF), Turkish
amounts carry "Milyon" where the patterns allowed only "bin", and ALBRK and
VAKIFK print the note row with a spaced "(*)". EMLAK's two rows held the
deferred-tax asset (3.900 / 2.955), read from the deferred-tax note's copy of
the label; the stock is 13.000 / 9.850. `free_provision.py` accepts a bare
amount only with "milyon" after it, rejects a candidate with "deferred tax" /
"ertelenmiş vergi" just before it or inside the deferred-tax note, and leaves
the subject pattern alone. Eight partitions now classify correctly; five
overrides cover the rest (FIBA ×2 1,167 / 1,092 and SKBNK unconsolidated
1,000 / 1,000, printed as "karşılığı"; QNBFB ×2 3,500 / 4,000, a reversal
beside the amount), each read in its own filing. All 12 pass on a copy of the
snapshot. Run old against new over every local filing, 2022Q1–2026Q2 (1,109),
no classification moves away from its filing: SKBNK's change to its stock
(below), EMLAK's and AKTIF 2026Q2's to their existing overrides.

The same reading of older filings found **SKBNK 2023Q2–2025Q4 (22
partitions) storing the deferred-tax asset or a period flow as the stock** —
2024Q4 consolidated 424,219 against a stock of 1,414,064 — and VAKIFK 2026Q2
unconsolidated storing 0 from a nil *expense* where the stock is 2,100. They
pass validation today and are not in this repair.

**Core statements, 7 filings (not 5; AKBNK and GARAN came from the 10-31
batch) — six parser defects and one check.**

- AKBNK consolidated prints markers alone under their rows ("2.5", "X.
  (II-h)"), which dropped amortised-cost provisions (assets II off by
  195,287) and roman X (liabilities). `_parse_bs_with_checks` rejoins a lone
  marker, and accepts a candidate that fails nothing and proves strictly more
  when the original fails nothing — the liabilities total has no label in the
  text layer. A failing original still needs the statement total.
- ATBANK consolidated prints the liabilities total's current triplet on the
  line above the label; the prior total was stored as current.
- GARAN unconsolidated: "5.4.6" split into "5.4" and "6", and 6 replaced
  Other Provisions of 1,854. Two-dot note references are dropped in the P&L
  candidate.
- ODEA unconsolidated: net profit read as 23 (the EPS line's 0,023) against a
  true 20. The P&L candidate gate checked identities in printed millions,
  where 3 is inside a tolerance meant for thousands. `extract(unit_scale=)`
  now gives it stored scale, from the loader, the targeted re-extract and the
  sync worker.
- TAKAS unconsolidated: "Toplam Ağırlıklı Tutarlar" lost "Risk", so
  `total_rwa` was dropped; its two row-triplet flags are the filing's own
  rounding (2.972 + 100 printed against 3.073) and `check_row_triplets` now
  allows one printed unit.
- YKBNK: a dotted note reference on an all-dash row ("1.12 - - - - - -") was
  read as TL 1.12, 1,120 in millions. Current code did this on **every**
  YKBNK filing back to 2022; stored history holds 0, so it bit only the newest
  extraction.

Measured by extracting 562 filings (all 68 of 2026Q3, every
2025Q4–2026Q2 filing, every filing of the six banks, a fifth of the rest)
with the committed and the changed code: the only differences are the seven
targeted filings and YKBNK's note-reference rows. Off-balance, OCI and cash
flow are identical.

**Repairs, to dispatch in this order** (`reextract-statement.yml`, a
`dry_run=true` first, `only_failing=true` unless partitions are named):

1. `npl_movement`, periods `2026Q3`, `require_passing=true` — re-extracts and
   recaptures; YKBNK's rows change, the others' facts roll back and only
   their capture and validation are kept.
2. `free_provision`, periods `2026Q3`, `require_passing=true`.
3. `profit_loss` for `GARAN:2026Q3:unconsolidated,ODEA:2026Q3:unconsolidated`;
   `capital` for `TAKAS:2026Q3:unconsolidated`; `bs_liabilities` for
   `ATBANK:2026Q3:consolidated`; `bs_assets` for `YKBNK:2026Q3:consolidated`
   — each `require_passing=true`.
4. AKBNK consolidated and YKBNK unconsolidated fail both sides of the balance
   sheet, and each side's gate includes the other: `bs_liabilities` with
   `require_passing=false` first (inspect the dry-run candidate), then
   `bs_assets` with `require_passing=true`.

FX and TAKAS's row triplets change no figure; they clear on the next
revalidation pass.

**Found by the dry runs: a targeted re-extract wrote hierarchy codes the UI
cannot match.** The loader canonicalises the key of displayed statements on
write ("1.1." → "1.1", "XI" → "XI.") because the bank page and the heatmap
match the exact code, and its comment says these cannot recur "because BS/PL
are frozen (never re-extracted)". `reextract_statement.py` re-extracts them
and wrote the raw code. YKBNK 2026Q3 prints "1.1.4." and "2.4.", so the repair
above would have written them. It now applies the loader's `_canon_hier`
(pinned in `tests/test_reextract_statement.py`). Earlier targeted runs left the
same defect in D1, read 2026-11-30: KUVEYT 2026Q1 consolidated (61 balance-sheet
and 39 P&L rows), HAYATK 2026Q2 P&L (76 rows, both bases), EXIM 2026Q2
unconsolidated assets (17), and one liabilities row each in EMLAK and ZIRAATK
2026Q2 consolidated. HSBC's one "X" row per P&L is the documented post-merger
collision and is not this. Repair: `force=true` on the named partitions per
statement (`bs_assets`, `bs_liabilities`, `profit_loss`), dry run first, to
confirm only the codes change.

### The regulation primary record is a lane (2026-11-27)

Two tables now hold what the rule-makers published, dated, from the primary
record — the piece the regulation briefing lacked when its own grounding gate
stopped it on 11-15 and 11-22.

**`tcmb_card_rate_caps`** — the maximum interest TCMB sets for credit-card and
overdraft-account transactions, from TCMB's own table: one row per effective
month × currency × debt tier × rate kind, eleven to a month. Read live on
2026-11-27: 12 months, 132 rows, no blank cell; a second pass wrote nothing.
The debt-band thresholds are values on each row, not column names, because
TCMB has moved them (25,000 → 30,000 TL). The page already shows a result:
every cap fell on 2026-12-01, the contractual rate on a small statement from
3.25% to 3.08% a month.

**`regulation_events`** — one row per Resmî Gazete document whose issuing body
names the central bank or the banking regulator. Each Saturday the last nine
days' listings are read and every document fetched.

**What the source turned out to be, measured over 75 days and 630 documents —
less than the plan assumed, and it should be planned against as it is:**

- **Central-bank communiqués barely appear.** Three documents named BDDK, all
  board decisions; none named TCMB. The Gazette's own search filters by
  institution but answers scripted requests with a 500. So the TCMB issuer
  rule is **untested against a live document**. It is verified only because
  the header parser was kept separate from the "is it ours" filter and so
  runs on any ministry's page — which is how two real defects were found
  before shipping: the issuing body wraps over two lines, and Word's export
  metadata was standing above the header.
- **BDDK board decisions are scanned images.** The PDF has no text layer.
  Those events carry a title, a date, the instrument inferred from the title
  and the link, and `summary IS NULL`. The NULL is the fact.
- A first version of the listing parser accepted only the whole issue's PDF
  and rejected every real document — it would have stored nothing, quietly.
  The tests caught it; so did they catch issuer patterns written without
  ignore-case, which matched no institution written in capitals.

Nothing on the dashboard reads either table, and the briefing does not yet
cite them: `UNSOURCED_CATEGORIES` still skips its two sections. With this
source as it is, the text those sections need is not always to be had from
the Gazette — TCMB's own legislation pages are the likely next source.

### A money-market rate and the credit-conditions survey are ingested (2026-11-27)

Two EVDS additions, each read from upstream before it was listed — 42 codes,
no duplicates, latest observations 2026-Q3 and 2026-11-26:

- **BIST overnight repo rate** (`TP.AOFOBAP`, business days): where the
  market's overnight print sits against the policy corridor, which is itself
  a one-week repo rate. Polled by the daily EVDS run.
- **Bank Loans Tendency Survey** (`bie_bkea`, quarterly): TCMB's survey of
  banks — 41 of its 128 series. Standards, pricing terms and demand for
  corporate and consumer lending, the drivers behind them, the next-quarter
  outlook, and banks' own funding conditions. Polled by the Saturday run.

Neither is charted yet. For the survey that is deliberate: which direction is
positive is stated in TCMB's report table, not in the EVDS metadata, so the
stored labels name the question and assert no direction —
`tests/test_evds_series_registry.py` keeps them neutral. Read the convention
off the report before drawing or describing a value as tightening or easing.

**The sovereign curve was not added, and the reason is a finding.** EVDS
publishes no 2-, 5- or 10-year government yield. Its government-paper group
(`bie_pydibs`) is 4,254 per-issue series — an indicative value and a coupon
rate for every GDDS and lease certificate — and a sample does not establish
what the value is (10.92 on 2026-10-01 for a two-year with a 15.03% coupon).
A curve would be a model fitted to those: benchmark selection, rollover as
issues mature, a price-to-yield convention. There is no independent published
figure in the repo to verify one against, so it is a design task with a
verification anchor to find first, not an ingestion.

### The public API labelled every weekly series 1,000× too small (2026-11-27)

`/api/v1/series` returned sector TL loans of **18,523,337.66** on 2026-11-06
with `"unit": "thousand TL"` — 18.5 billion lira, against 18.5 trillion. BDDK
prints the weekly bulletin in million TL (`Birim: Milyon TL` on its tables),
the scraper's own docstring said so, and `build_api_catalog.WEEKLY_UNIT` said
`thousand TL`. Every one of the ~2,200 weekly series carried it from the API's
launch, and `API.md` / `API_MANUAL.md` repeated it — next to a worked example
(`51,760,765` is 51.76 trillion) that only made sense in millions.

The values were always right and the dashboard was never affected: it uses
weekly values in ratios and growth rates, where the unit cancels. A consumer
who trusted `unit` was 1,000× short. `WEEKLY_UNIT` is now `million TL`, both
docs say so and tell pre-2026-11-27 consumers to rescale, and
`tests/test_weekly_categories.py` pins it. **It reached D1 the same evening**,
with the weekly refresh of 2026-11-27 (dispatch `46061691573`), which rebuilds
`api_series`: all 3,087 weekly series now read `million TL` on `/api/v1`.

Found by the probe for the item below, not by anything in the repo: no check
compared a stated unit with a printed one.

### Two more tables of the weekly bulletin are read (2026-11-27)

The bulletin has ten tables; the scraper read seven. A probe of the whole id
space on 2026-11-27 (1,300 calls, no rate limiting) found what the other three
hold:

- **Table 8 — securities held at banks, market value**
  (`saklanan_menkul_degerler`): 45 charts by holder (residents and
  non-residents; households, insurers, other corporates, banks, other
  financial) and instrument (government paper, Eurobonds, other), in TL / FX /
  total. Table 7, already read, is the same custody table at nominal value.
- **Table 9 — FX position** (`yp_pozisyonu`): 10 charts — on- and
  off-balance-sheet position, assets and liabilities on each, the **net
  general position**, **regulatory capital**, and FX-indexed assets and
  liabilities. Ids `9.0.1`–`9.0.10` are the same rows under a retired
  numbering (empty axes, last data 06.01.2023); the live ones are
  `9.0.11`–`9.0.20`.
- **Table 10 — the maturity split: not read.** Every cell has been `0.0`
  since 11.12.2020.

Two rules came out of it. **Not every table prints three columns**: table 9
has a single TOPLAM column, and asked for `sutun` 1 or 2 it answers with a
real title and a full series of `0.0` — "this leg does not exist", not a
disclosed zero. `columns_for()` is the rule and both the refresh loop and the
backfill use it; fetching all three would have written two rows of invented
zeros for every real one. **The catalogue is measured**: `update_weekly.py`
now probes every table in `CATEGORY_NAMES` (200 ids, stopping after 40 empty
in a row — the old bound of 59 was assumed, and table 8 prints 45) and
regenerates a local cache that predates a table.

**A rule that was tried and removed.** The first probe kept only charts with
a non-zero value, to keep table 10 out. Run against BDDK it retired five
charts of the tables already read — `4.0.12`, FX-protected deposits, now
zero across the window *because the stock has wound down*, and four of table
7 — which would have ended each series at its last non-zero week. Zeros are
data. Empty axes are the only test; table 10 stays out by not being listed.

The first run (dispatch `46061691573`, 2026-11-27 — triggered by hand because
GitHub was hours behind on the Friday cron) landed 12 weeks of both,
2026-09-04 → 2026-11-20: 9,720 and 720 rows, and the figures match BDDK's
page, including its identity assets − liabilities = on-balance-sheet
position. It measured 3,102 calls in 40 minutes with 0 errors — 44 minutes for
the refresh step, 47 end to end, inside the 90 — and wrote 209,939 rows to D1,
most of it the `api_series` rebuild. Older weeks need the existing
anchor-walking backfill: about 21,600 calls for table 9 alone back to 2019,
not run. The catalogue is 179 charts; a Friday refresh that scrapes goes from
~2,230 to ~3,100 calls, so the job's timeout went from 60 to 90 minutes
(measured 35–39 before). Nothing on the dashboard reads the new tables yet;
the sector's monthly FX position was already on `/market-risk`.

### Eight chart anchors re-based after upstream revisions (2026-11-27)

`verify_chart_spec.py --alert` had reported `62 pass · 2 fail` every day from
10-19 and `59 pass · 5 fail` from 11-14, all on April-2026 anchors transcribed
from Albaraka's monthly reports: the Treasury's December-2025 budget rows were
revised in October and TCMB re-released its balance-of-payments series on
11-14. The stored data was right — a fresh EVDS read matched D1 on all 144
underlying cells — and the anchors were what was old. Every anchor in the
three affected specs was recomputed from that upstream read, three of them
while still inside tolerance. The catalog's `source.note` records which
revision, when, and what the report printed before it, and the procedure is
in `REPRODUCING_CHARTS.md`. Rolling-12-month anchors will drift again the
next time a month inside their window is revised.

### The daily health check has a red tier and reads the regulator's registry (2026-11-27)

**The 2026Q3 gap below was reported, at the wrong volume.** From the end of
October the daily health check printed `2026Q3 published but not acquired: N
bank(s)` under `🟡 BDDK data health` — 17 banks on 11-16, the oldest 20 days —
on the same line as `TEFAS funds: stale`, and every run exited green. Nothing
in the check could say that this one mattered.

- **Red.** A filing that has gone ≥ `FILING_GAP_RED_DAYS` (10) unheld now leads
  the message as `🔴 BDDK data health` and **fails the run** (`main` returns 1;
  the steps after it in `healthcheck.yml` run on `if: always()`). The quarter's
  first KAP filing was 10-23, so 2026Q3 would have gone red on 11-02.
- **The registry as the second census.** `filing_gap_problem` read KAP's
  `results_filing` alone, which can only name banks that file on KAP: three of
  the 38 never do, and it said 17 against the 24 reports the regulator held.
  `registry_gap_rows` now reads BDDK's listing for its newest period and names
  every bank the lane holds no extraction of, tagged `registry`. The listing
  carries the reporting period, not the day of receipt, so those rows are aged
  from the quarter's first KAP filing, and an undated one is listed but can
  never be the red one. An unreadable registry leaves the KAP half standing.
  First live read: 7,744 listing rows, 38 banks listed for 2026Q3, 38 held, no
  gap on either side.
- **TEFAS was a structural false alarm.** Only the Saturday `refresh-data` run
  fetches TEFAS since the 2026-08-07 cadence change, so a Friday data date is
  8.1 days old when the next run starts — against a 120h limit. It went amber
  every Wed–Fri (6.7 days on 11-26) whatever the pipeline did. The limit is
  240h: it fires on the Monday after a missed Saturday run and on nothing else.
  The lane itself was not moved.

### Audit acquisition reads BDDK's registry (2026-11-27)

**2026Q3 is complete in D1: 38 of 38 banks, 68 partitions, every extraction
successful** — from 14 banks the day before. The run that closed it
(`refresh-audit.yml` dispatch `45897084707`) acquired 44 reports and extracted
45 partitions with 0 failures — the 45th is a standing retry, TAKAS 2022Q1 —
and wrote 75,286 rows to D1 in one batch: the new partitions and their coverage
rows, nothing re-stamped. The same-day reconcile found 0 errors across the 44,
and the cross-period watch reported no reporting-unit change. Every lane that
publishes interim periods holds 2026Q3 (read from D1): balance sheet 11,887
rows across 68 partitions, P&L 4,287, cash flow 2,882, equity change 2,200 (66
partitions), OCI 1,052, repricing 714 (51 — participation banks omit it), credit
quality 642, FX position 544, NPL movement 288 (67), opinion (65 partitions),
profile (63), free provision (16).

**What was wrong.** The scraper's targets were the hand-maintained URL config
plus IR-page discovery for 13 banks, so 24 banks had no Q3 target at all. All
24 had filed, and BDDK's own registry listed every filing — for up to 30 days —
while each daily run printed `new=0` and exited green. Discovery missed three
more whose only change was the filename (ANADOLU dropped `as`, PASHA dropped
`tr`, VAKIFK gained a `(1)`).

**The fix — a third target source.** `scrape_to_r2` reads the registry listing
once per run (`src/audit_reports/bddk_registry_source.py`) and adds every
(bank, period, basis) the config and discovery do not name. Precedence is the
config, then the bank's own page, then the regulator's copy; it only adds. The
census taken before shipping found no untargeted registry partition older than
2026Q3, so it backfills nothing. An unreadable listing adds nothing and raises
a `BDDK registry fallback unavailable` job warning.

Reading the registry for real needed three fixes in `fetch_pdf_bytes`, each
pinned by `tests/test_bddk_registry_source.py`:

- five zips (DUNYAK, EMLAK ×2, EXIM, VAKIFK) hold the PDF behind the 27-byte
  Java header already stripped for VAKIFK's own site — it was being stripped
  from the download, not from the member inside the zip;
- ANADOLU's zips gained a one-page "Sorumluluk Beyanı" that sorts ahead of the
  report: companions are set aside by name and, of what remains, the member
  that is a report wins;
- a zip with no PDF in it is `pending`, not a failure — QNB files `.docx` +
  `.xls` with the regulator, so the registry can never supply it.

**QNB is the one bank still bound by hand.** Its real 2026Q3 reports were on
its CMS, uploaded and never linked from the BRSA section (which still points at
4-page English convenience translations): `document-file-4713` (114pp,
consolidated) and `-4714` (110pp, unconsolidated), covers read 30 Eylül 2026.
Found by probing document IDs above the linked slots; recorded in the bank's
`_note`.

**What the quarter's validation says, none of it caused by the source.** The
banks loaded today carry the same kinds of flags as the 14 that arrived in
October. *(Diagnosed 2026-11-30, except `loans_currency`: see "The 2026Q3
validation flags" above.)*

- `loans_currency` fails `capture_rows_missed` on 67 of 68 partitions — for 1
  to 202 rows each, typically tens (GARAN consolidated: 202) — while its
  arithmetic checks pass 10/10 everywhere. **That is a defect in the check, not
  the data.** The
  lane's capture anchors accept any page holding "sektor"/"sector",
  "kredi"/"loan" and a two-letter fragment such as `tl`, `yp`, `tp`, `fc`,
  matched against space-stripped text — true of nearly every page in a filing —
  so balance-sheet and policy pages are captured and their numeric lines counted
  as missed. The lane dates from 2026-09-15, after 2026Q2 was captured, which is
  why it shows at scale this quarter; the two 2026Q2 partitions that carry a
  manifest for it fail the same way. Both loans lanes are `annual_only`, so nothing
  is published from them for an interim quarter and the flag is noise today —
  but it will meet the lane's first real publication when the 2026Q4 reports
  arrive. **Unfixed.**
- `npl_movement` fails identity checks on 45 of 68 partitions — the same count
  as 2026Q2, though only 31 filings are common to both.
- `free_provision` flags 12 partitions, ten of them "auditor qualified over a
  free provision but none was extracted", plus an EMLAK prior-field mismatch.
  Not investigated here.
- `fx_position` fails on the same ten filings as 2026Q2 plus TOMK unconsolidated.
- Five of today's filings fail a few checks on a core statement: ATBANK
  consolidated (liabilities, 1 of 90), ODEA unconsolidated (P&L, 2 of 12), TAKAS
  unconsolidated (assets 2 of 97, capital 1 of 18), YKBNK consolidated (assets,
  2 of 97) and unconsolidated (assets 4 of 97, liabilities 1 of 88).

**Also changed: the filing window now runs through month-end.** `refresh-audit.yml`
used to stop on the 20th of the month after the deadline month, and 2026Q3 filed
straight past it — ANADOLU on the last scheduled day, QNB's reports still
unlinked six days later — with nothing left to look until January. The May/Aug/Nov
cron now runs `1-31`, and `/admin`'s filing-season panel mirrors it. It is still
a window rather than year-round: one day costs about 28 minutes across nine jobs,
because the corpus and text-recovery follow-ups run on every completed refresh,
quiet or not, and year-round would add about 215 such days. Going year-round
wants those follow-ups gated on a refresh that actually changed something first.

### Admin coverage monitoring: vitals, grid, trend (2026-09-18)

The /admin coverage panel gained the four things its 2026-09-18 review found
missing, plus an interaction pass. **Spine visibility**: `push_to_d1` stamps
`source_freshness ('audit_spine', latest_period = lane count)` on every push
that ships the spine tables; the Coverage vitals strip renders "spine synced
Xh ago · N/M lanes in D1" and goes amber on a lane-parity gap, a missing
marker, or an >8-day-old sync — a registered-but-never-synced lane (the
risk_profile blind spot) is now stated instead of silently absent.
`healthcheck.py` alerts on the same three conditions daily
(`audit_spine_problem`) and snapshots one `coverage_trend` row per run
(migration 0055, direct wrangler write outside SYNC_TABLES per the 0028
precedent); the strip renders error/missing deltas ("errors 41→12 (8d)") with
direction tones. **Validation recency**: the drawer shows each gate's
`validated_at`, the strip the last validation pass. **Drawer**: the
per-partition coverage rows (always fetched, never rendered before) are now a
lane strip that retargets the drawer in place; failure rows show the machine
check name next to the human node; ←/→ walks the filtered problem list. **New
views**: a summary|grid toggle revives the bank×period dense grid on the
existing-but-unreachable `?type=&kind=` endpoint with the STATUS_CELL glyphs;
all filters live in the URL (shareable, back/forward); top problem banks are
one-click filterable; a Refresh action and a post-dispatch refetch back the
"coverage refreshes" toast. A minimal `web/vitest.config.ts` declares the
`@/` alias — Vitest resolves no tsconfig paths itself, so test-reached
components with value-level `@/` imports needed it.

### Release train live; wire-contract fix; risk_profile in D1 (2026-09-16)

The 2026-09-16 session committed and pushed everything that was sitting in
the working tree (mobile wire contract, sector chart pass, audit repair
hardening, the risk_profile lane, the recovered ceo-temp-web layout stash)
and the release train ran live for the first time with the new safeguards:
two pushes with red CI had their Deploys correctly **skipped**, and the
green `b78dd4ee` deployed with migration `0054_risk_profile.sql` applied to
D1 and the release smoke (overview, Akbank, public API metadata, mobile
handshake) passing — the exact behaviour the 2026-09-06 entry said remained
to be observed.

One CI-only bug surfaced and was fixed: the web compatibility suite imported
`negotiate()` from `../../mobile/src/api`, and Vitest 4's native
(rolldown/oxc) transform resolves tsconfig per file — mobile's tsconfig
extends `expo`, installed only in the mobile CI job, so the web job died
with `TSCONFIG_ERROR` while staying green on any machine with mobile deps
present. `contracts/compatibility-state.ts` is now canonical alongside
`app-api-v1.ts`, `sync_app_contract.py` generates package-local copies with
the import specifier rewritten per target, and nothing imports across a
package boundary. Investigation note:
`docs/knowledge/2026-09-16-vitest-cross-package-tsconfig.md`.

The risk_profile entry below is unchanged except that its migration is now
APPLIED to live D1 (still zero rows).

### Pillar 3 risk profile lane — wired, not yet populated (2026-09-16)

`bank_audit_risk_profile` (17 standardised-approach exposure classes + TL/FC/
Total per sector row, same taxonomy as loans_by_sector) is registered as a §5
annual-only narrow lane and wired end to end: extractor (`src/audit_reports/
risk_profile.py`, x-position header alignment with a text fallback), local
schema, D1 migration 0054, migration-0030 section backfill, units money
columns with a read-back test, `fetch_recent` routing, `reextract_statement`
support with the workflow/UI allowlist, and a first validator (`check_risk_
profile`: TL+FC=Total per row, Σ classes = Total when the full set was read
and a partial set may not exceed it, Σ top-level sectors = the total row,
child ≤ parent, unknown sector rows fail). **Zero partitions extracted so
far** — the table is empty in D1 until the next annual refresh or a deliberate
backfill populates it; the coverage spine will mark it missing until then,
which is the honest state. The wide-lane counterpart on the sector template
(`bank_audit_sector_full`, local-only) already reads this table's shape and is
the cross-check candidate once rows exist.

### Sector chart consistency (2026-09-14)

The eight sector routes share stable series colours across line histories,
composition stacks, categorical breakdowns and small multiples. English entity
labels disambiguate weekly/monthly bank-group codes; range filtering and mobile
layouts retain those identities. The categorical palette uses readable teal and
slate for domestic-private and development-investment groups, in lockstep with
CSS and mobile tokens. Stage 2/watchlist and Stage 3/NPL retain semantic warning
and negative colours.

Sector history plots use shared 320px full-width / 280px comparison / 260px narrow
heights and 180px facet plots, with readouts outside the fixed plot. Reserve
levels now use a labelled latest-value row, distinct outlines and restrained gap
fills. Consumer-credit and consumer-NPL facets have full-width comparison cards.
The underlying series, calculations, sources and exports are preserved.

### Sector report analytical coverage (2026-09-14)

The eight sector reports use the Garanti BBVA sector-outlook framework and the
private BDDK visualization catalogue to broaden analysis beyond headline ratios.
Credit now leads with constant-FX 13-week momentum, product and bank-group
distribution; real/constant-FX comparisons remain in a dedicated later section.
The assessment no longer automatically describes all lending growth as inflation
or asserts a real contraction when the input is positive.

New cached, read-only BDDK views cover balance-sheet composition and the operating
network; credit by economic sector, maturity, SME size/currency, overdrafts and
guarantees; deposit customer/currency/maturity and amount bands; published
liquidity gaps and selected funding sources; regulatory-capital and FX bridges;
manufacturing and SME credit risk; monthly profit and fee/OPEX coverage; and
securities accounting and non-derivative commitments. Existing analytical views,
data controls and sources remain accessible. Signals remain admin-only.

Cross-sections display their own reporting period and retain exact source-unit
values in data tables/CSV. T05 thousand-TL amounts convert to million TL;
incomplete identities stay unavailable, and monthly profit de-cumulation
preserves missing periods. No schema or ingestion change is needed. Source
mappings, deliberately deferred experiments and verification evidence are in
`docs/knowledge/2026-09-14-sector-analytics/` and its linked route investigations.

### NPL comparative cells and signed reclassifications (2026-09-14)

The existing NPL extractor reads bounded movement disclosures across pages,
including comparative tables. Signed `other_movement` keeps reclassifications
separate from debt sales, FX and accruals. Migration 0051 is deployed. Upserts
compare facts and retain unchanged timestamps.

Actions preview 34783477236 and publication 34783722932 at commit 42e8868 passed
for the two exact GARAN 2022Q4 filings. Independent readback matched all twelve
normalized group rows in D1 and the published R2 snapshot: three comparative rows
added and 15 NULL cells filled, preserving all 93 existing non-null numeric cells.
Each filing has six normalized rows, 30 mapped physical data rows (including
debt-sale categories), zero unmapped rows, and 110 passed checks with zero failed
or skipped. All 180 native source cells, their line/token references and linked
dipnote wording match the retained source. Only bounding-box coordinates are
compared at the native-word artifact's declared four-decimal precision.
Unrelated NPL partitions and timestamps, and the other twelve statement tables
for these filings, are unchanged. CI 34783464869 and deployment 34783582388 passed.

The existing R2 snapshot ledger retains native dash/zero states, displaced dash
glyphs and literal star-note references. GARAN's conflicting current/prior star
markers remain ambiguous, with separate candidates supported by the note's
wording and amounts. These links are retained pipeline evidence; their admin
reader integration remains pending. The revalidation path checks main cells,
category sums and both periods' movement identities at source precision.

The workflow's coverage follow-up revalidates the whole snapshot. The stronger
NPL gate now exposes 84 previously-green filings without changing their figures:
49 lack the new native-cell evidence, while 35 have comparative movement
mismatches (GARAN 6, HALKB 21, VAKBN 8). These are unresolved evidence/validation
failures, not a claim that all 84 contain wrong amounts. Source-only backfill
`only_failing` now selects NPL `npl_source_cells_missing` and
`npl_source_cell_reference` failures alongside `capture_*` failures. It
revalidates selected filings even when their retained evidence is unchanged,
logs each lane verdict, and pushes only metadata tables whose facts changed.
The 49-filing evidence backfill has not been dispatched; this code change
does not resolve the stored backlog or alter analytical figures.
Comparative repairs require individual source review and scoped Actions previews.

Both analyst paths carry the signed Other field. The report assembler also
retains FX, accruals, provision, net balance and PDF pages; a column total stays
unavailable when any BRSA group or contributing cell is missing. This repair
verifies these disclosures, not other bank layouts or complete reports. Evidence:
`docs/knowledge/2026-09-13-npl-completeness/`.

### Wrapped sector headers and independent completeness checks (2026-09-13)

The existing sector extractor retains column headers above and beside period
captions, including Turkish wrapped ECL headings. Explicit table starts keep
Stage references in preceding prose out of the column anchors. Both reporting
periods retain all three printed cells, including all-dash rows; the observed
Turkish real-estate abbreviation has an exact taxonomy entry. Source discovery
also retains heading-only pages and the closing disclosure independently of
extraction results. The source-cell validator checks these layouts independently
of the coordinate parser and rejects missing current cells or entire periods.

Actions preview 34780144337 at d52e1d0 rejected GARAN 2023Q4 solo and 2025Q4
consolidated candidates, protecting production from incorrect parsing. It also
exposed an existing 2025Q4 solo professional-services row containing education
figures and a missing separate education row. Commit 310cdf3 fixed those layouts;
preview 34780961260 and publication 34781104486 passed for the six exact GARAN
2023Q4–2025Q4 annual filings. Independent D1/R2 readback matched all 240 rows and
720 printed cells: 81 rows added, 80 NULL cells filled, and three misplaced
professional-services figures corrected. Each filing has 40 mapped source rows,
zero unmapped rows, and 134 passing checks with zero failures or skips. Other
statement data and unrelated sector partitions stayed unchanged; 78 unchanged
rows retained their timestamps. The existing manual coverage provenance for
2023Q4 solo was preserved. CI 34780947782 and deployment 34781067264 succeeded.
Earlier GARAN 2022Q4 publication also matches all 240 printed cells in D1/R2.
This verifies these sector disclosures, not complete reports or other lanes.
Evidence and current publication status:
`docs/knowledge/2026-09-13-sector-registered-garan/` and
`docs/knowledge/2026-09-13-pipeline-source-mapping/PLAN.md`.

### Unified sector assessments (2026-09-13)

All eight sector pages now present the dated assessment as a single panel after
the first chapter's charts. The opening headline banner and separate notes block
are replaced by one readable lead and topic-labelled notes. All prior headlines,
supporting text, figures and analysis links remain visible, with a responsive
one-, two- or three-column note layout. Charts and query calculations are unchanged.

`Insight.label` is optional presentation metadata; the cached headline hash and
numeric guards still use the original headline and note text. Other dashboard
routes keep their existing Takeaway styles. Signals remain admin-only. Design
and verification evidence: `docs/knowledge/2026-09-13-sector-assessment/`.

### Sector-loan cells, comparatives and source validation (2026-09-13)

The existing sector extractor now reads explicitly bounded three-column
Stage 2 / Stage 3 / ECL disclosures across adjacent pages. It requires the
printed period captions and column headers, preserves value-page citations,
and retains the established fallback for wider or unsupported source layouts.
The retained GARAN 2022Q4 fixtures contain 40 rows per filing and 240 printed
cells across both kinds. The pre-repair production snapshot omitted 20
consolidated comparative rows, all 40 solo Stage 3 cells and all 40 solo ECL
cells. The source-backed regression restores them without changing an existing
non-null amount; production execution remains a scoped Actions operation.

Source capture uses explicit numbered disclosure boundaries when both ends
are retained. Neighboring provisions and risk tables remain raw evidence;
missing boundaries keep conservative classification. Parent labels cannot
inherit a child key. The existing revalidation path independently compares
supported three-column source rows with both stored periods, including ECL,
using the source denomination. Missing rows, missing cells and conflicting
values fail the same lane gate that protects publication.

This is a bounded sector-table repair, not corpus-wide completeness. NPL
write-offs/reclassifications, other native table layouts, dipnote integration
and structured prose remain in the execution plan and Actions evidence:
`docs/knowledge/2026-09-13-pipeline-source-mapping/PLAN.md`.

### Standalone sector signals (2026-09-13)

The admin-only `/admin/signals` workspace collects the 33 existing monitoring conditions from the sector
overview, credit, deposits, liquidity, asset-quality, capital and profitability
pages. Those pages retain their charts and analyses; their monitoring sections
and navigation anchors are removed. Market risk had no such conditions.

Signals are plain data records in `web/app/lib/sector-signals/`, separate from
the React presentation. Stable IDs, original conditions, numerical facts, source
bases and reporting dates are preserved. Missing inputs are explicitly
unavailable, distinct from conditions evaluated as not triggered. The research
page supports topic/status/search filters, source inspection and filtered JSON
export; the read-only `/api/admin/sector-signals` endpoint exposes the full
collection and any failed topics after checking the existing admin session.
Both page and API authorize before querying data and return private, uncached
responses. Public navigation and the sitemap omit Signals. The former `/signals`
URL redirects to the protected workspace; the public API endpoint is removed.

The records are leads for analysts to investigate before using material findings
in articles. No automatic analyst execution or article publication is introduced.
The endpoint describes latest-available observations, not a historical Analyst
V2 snapshot. No schema or data write is needed. Release evidence is kept in
`docs/knowledge/2026-09-13-sector-signals/`; the admin access correction is recorded
in `docs/knowledge/2026-09-13-admin-signals/`.

### Refresh previews do not trigger corpus publication (2026-09-13)

Automatic document capture now requires a successful upstream run from this
repository and, for refreshes, the explicit `Refresh audit reports (publish)`
run title. Preview and older ambiguous refresh runs cannot start R2 capture
workers. Manual corpus dispatch and successful acquisition follow-ups remain
available. This closes a downstream escape from the refresh's `dry_run` flag.
Evidence and the cancelled pre-fix follow-ups:
`docs/knowledge/2026-09-13-audit-followup-containment/RESULTS.md`.

### Audit loads abort on validation crashes (2026-09-13)

The production audit loader now writes a filing's facts, P&L roles, source
evidence, validation results and extraction status within one savepoint. A
validator or persistence exception rolls back that filing and propagates to
the caller. It can no longer leave a successful extraction record over an
unchecked candidate or leak partial writes into a later caller commit.

The existing guards for settled statements, units and unchanged role/validation
timestamps remain in place. Ordinary failed financial checks remain recorded
for the existing publication gates; this change handles execution failure and
does not redefine a numerical pass. Regression checks cover six failure points,
with and without preceding caller work, including exact persisted-row recovery.
The existing Actions refresh workflow verifies scoped real filings after release.
Evidence: `docs/knowledge/2026-09-13-audit-load-atomicity/RESULTS.md`.

### Capital disclosure intervals and qualifications (2026-09-13)

The source-table reader now links table fragments to their enclosing printed
disclosure in risk and notes sections. Qualified numeric headings and Turkish
Roman groups both retain continuation pages, qualifications and embedded grids.
Each physical grid keeps its original columns, periods, units and cell states;
the reader does not concatenate unlike grids or approve financial interpretation.
Repeated report-section banners stay in their own page context. A missing
intervening page or unread closing boundary leaves the interval incomplete.

Source-backed tests cover GARAN 2022Q4 consolidated capital disclosure 4.1.1
(PDF pages 55–58, four grids) and TOMK 2023Q3 unconsolidated capital group IV-I
(pages 26–29, four grids). The GARAN interval includes the starred insurance
qualification and the regulatory-adjustment explanation with the printed
16.78% alternative ratio, alongside the table's 18.60% ratio. These are separate
source assertions, not a correction of one figure to the other.

This reader improvement uses existing retained structures and needs no corpus
re-extraction or analytical D1 write. Registered-corpus completeness, publication
validator repair and section-based prose coverage remain unfinished. Source
inspection and release evidence: `docs/knowledge/2026-09-13-capital-disclosures/RESULTS.md`.

### Wide equity source-table capture (2026-09-13)

The source capture now supports framed equity statements with explicit period
bands and one level of grouped amount headers. Native header wording and repeated
body positions establish the column inventory; no fixed bank coordinates or
accounting totals select the grid. Every literal amount, sign, dash, blank,
period range, unit and dipnote stays linked to native words. Ambiguous headers,
overlapping columns and unsupported period bands abstain.

The independently read GARAN 2022Q4 consolidated page 20 fixture has 18 columns,
544 printed amount cells, 34 numeric rows and separate 2021/2022 period labels.
Both OCI groups retain their three child columns. Both 5.5 references resolve to
the complete equity note on page 174 in reader tests. Source-corruption tests
cover whole-table, row/column, header, date, note, unit and word removal, plus
ambiguous inputs and distinct blank/dash/zero states. The tests also change page
position, row count and amount-column count to guard against a fixed template.

This is an unreviewed source grid, not approval of analytical D1 coverage or
full registered-corpus completeness. A scoped Actions capture is required for
older retained revisions. Other source formats, publication-validator repair
and structured prose coverage remain unfinished. Run receipts and source proof:
`docs/knowledge/2026-09-13-equity-tables/RESULTS.md`.

### Framed source-table columns (2026-09-13)

The existing capture engine now has a guarded path for tables whose outer frame
is retained but inner rulings are unavailable to the table detector. Printed
currency triplets establish every amount column; source-word alignment supplies
the cells. Unit, period, date and currency headers retain their merged spans,
and the dipnote column stays separate. No value is parsed or fitted to a sum.

Exact GARAN 2022Q4 consolidated native pages 15–17 exercise assets, liabilities
and off-balance sheet: 47, 49 and 86 body baseline bands, respectively, with all
eight columns. Wrapped labels remain separate baseline bands pending logical-row
review. Tests retain every source word and reject removal/alteration of complete
tables, rows, columns, notes, dates, units and word/geometry evidence. A third
disclosed period is also retained. The existing reader checks the resulting
grids and follows the assets 5.1.1 link to pp. 121–123.

This changes capture capability, not analytical D1 values or coverage approval.
Earlier preserved revisions need a scoped Actions capture to gain this view.
Equity, other unsupported formats, source completeness across the registered
corpus, publication validators and structured prose coverage remain unfinished.
Evidence and publication receipts: `docs/knowledge/2026-09-13-framed-tables/RESULTS.md`.

### Source tables and dipnotes (2026-09-13)

The existing admin coverage drawer and document browser now share a private
source-table reader. It retains all detected physical columns and literal cell
states, rechecks native word/character inventories and grid geometry, and reuses
the named source-reviewed row assignments only after checking their evidence.
Printed dipnot addresses link to section/group/note intervals, including their
tables and qualifications. Source-page units and PDF citations remain visible.
Unassigned legacy columns, rejected cells and unresolved or competing note
addresses remain explicit; suggested table families are not coverage proof.

Source-backed tests cover all six TOMK 2023Q3 assets dipnotes and prior figures
1,004,154 and 1,545. A read-only probe of its 51 retained pages returned 83
candidates (including alternatives), 47 with checked native cells and 26 note
intervals. This is a single-report probe, not a corpus completion claim. The PDF
itself prints a conflicting P&L continuation group on page 43; references to
V-IV-4 remain unresolved rather than being redirected to III-4.

The same reader supports GARAN's fully numbered hierarchy, including nested
5.1.1.1 and whole-group 5.6 references. Its retained 184-page 2022Q4 consolidated
report yields 498 candidates, 274 with checked native cells, 180 note intervals
and 22 resolved references. PDF-checked regression cases retain the cash-flow
note's prose and both beginning/end cash tables. Unassigned source columns and
unresolved references remain; these are diagnostic counts, not coverage totals.

This changes neither D1 financial rows nor coverage statuses. Full source-table
completion across the registered corpus, source-completeness publication gates
and the later structured prose coverage phase remain open. Evidence and release
receipts: `docs/knowledge/2026-09-13-table-dipnotes/RESULTS.md`.

### Audit measurement and repricing repair (2026-09-13)

Code `9fbb64f` passed CI `34765040683` and deployment `34765139227`.
The read-only `audit-extraction-gates.yml` run `34765053277` covered 1,146 filings,
19 lanes and 21,774 fresh baselines; all eight shards used the same source
snapshot, tested 261,917 isolated mutations and left their inputs unchanged.
For sampled value/sign/zero changes, the gates accepted 81.0% in cash flow,
45.4% in P&L and 55.0% in OCI. All 701 sampled footnote removals and eight source
JSON removals passed. These are mutation escape rates, not production error
estimates; failing, unproven and empty baselines are recorded separately.

The audit also found 39 repricing filings marked OK but missing all serving rows.
Read-only trial `34765080626` found 546 missing rows with no conflicting facts.
Scoped repair `34765320472` restored them and verified exact factual equality and
no-op replay. Independent D1 readback confirms all 12,143 existing rows and their
timestamps are unchanged, exactly 546 rows were added to the 39 named filings,
and 294 restored cells match the pre-repair audit. Repricing now has 12,689 rows.
This repairs publication drift; it does not complete the native source tables.
Detailed source/code evidence and per-lane results:
`docs/knowledge/2026-09-13-extraction-gate-audit/RESULTS.md`.
Full tables/dipnotes, source-completeness validators and structured prose coverage
remain the active sequence in AUDIT_DOCUMENT_PLAN.md.

### Audit completeness priority (2026-09-13)

The user's active order is: independently audit all listed extractors and actual
publication gates; fully capture their source tables with linked dipnotes; fix
validators against that source contract; then structure prose by sections and
passages. This supersedes selected-field expansion and prose-first priorities.
The new manual `audit-extraction-gates.yml` measures isolated corruptions in a
read-only snapshot's disposable copy. It records unproven/empty/failing baselines,
exceptions and sampling limits separately; it is not source-completeness proof.
Fresh review confirms that primary-statement comparative values are parsed but
not retained in serving tables, and TOMK 2023Q3 assets' dipnot markers remain in
item labels with NULL footnote fields. Summary-lane checks permit omitted detail.
No financial rows are changed by this diagnostic. Full table/note integration,
validator repairs and structured prose coverage remain active work. See
[AUDIT_DOCUMENT_PLAN.md](AUDIT_DOCUMENT_PLAN.md) for acceptance criteria.

Concise snapshot of what's in the system right now. Updated as data
coverage or known issues change.

> **Reading order:** [README.md](../README.md) → [ARCHITECTURE.md](ARCHITECTURE.md)
> → this file → [OPERATIONS.md](OPERATIONS.md). Metric definitions in
> [METRICS.md](METRICS.md); meta-knowledge about banking metrics (which are
> disclosed, standardized across banks, on a regular cadence, and reproducible
> from our data) in [BANKING_METRICS.md](BANKING_METRICS.md) — a 162-metric
> registry (`data/metric_knowledge/`, CLI `scripts/metric_knowledge.py`).
>
> Last verified: 2026-08-16. Dated change history → [CHANGELOG.md](CHANGELOG.md).

---

### Sector layout redesign (2026-09-13)

The eight sector routes now share a redesigned analytics workspace: compact
report/date headers, a labelled history selector, aligned current indicators,
a dated assessment and financial-topic panels. Neutral ground and white panels
replace the old continuous sheet. Each route groups related histories, breakdowns
and exact comparisons; all distinct analytical content remains available.

`SectorTrend` adds readable combined or faceted histories, full-name current
comparisons, rounded data-driven axes, explicit reference lines, null gaps,
lag dates and keyboard highlighting. The original range/data/export contracts
remain. Credit uses a responsive horizontal growth waterfall and contribution
bars; asset-quality stages/coverage and flows have readable external labels;
profitability uses a horizontal income waterfall; capital differentiates the
12% BDDK target from the 8% statutory minimum and preserves missing components.

The server queries/calculations and client presentation boundaries are retained.
Daily, weekly, monthly and audited sources keep their distinct bases. The new
sector design contract lives in `web/DESIGN.md`; private research and content
verification are in `docs/knowledge/2026-09-13-sector-redesign/`.

### Liquidity component expansion (2026-09-13)

The active direction is incremental expansion of the existing production lanes;
whole-corpus completeness is a longer-term aspiration, not the release gate.
The liquidity extractor now retains eight additional amounts: total/FC HQLA,
weighted cash outflows, weighted cash inflows and capped net cash outflows.
Four explicit TR/EN currency columns and current/prior headings determine the
assignment. Blank cells keep their positions; dashes remain NULL. The existing
unit context normalizes amounts to thousand TRY and leaves ratios untouched.
`lcr_components_source_json` carries literals, geometry, period and scale.
Missing/ambiguous rows in a recognized table fail validation. Unsupported table
layouts remain absent, not certified complete. Repeated or unchanged period
rows are not restamped. Analyst v2 statement/history tools and the SQL assistant
expose the added fields and their source evidence.

Six original tables across TOMK 2024Q1 solo, GARAN 2022Q4 consolidated and AKBNK
2026Q2 consolidated were visually checked: 48 selected monetary cells. The latter
filing is in millions. TOMK's prior FC net outflows are 33,346 against weighted
outflows of 25,188 in its own PDF; the new cash-flow bound flags this discrepancy.
TOMK is excluded from publication. Code `23b6d1c` passed CI `34758671451`;
deployment `34758762977` applied migration 0050. Read-only Actions trial
`34758685354` and publication `34758921549` both passed for exactly GARAN
2022Q4 consolidated and AKBNK 2026Q2 consolidated. Independent live D1 readback
matched all 32 new component amounts and their complete source evidence across
four period rows. AKBNK's missing prior LCR values are now 151.64% total and
250.24% FC. All other 2,160 liquidity rows, including their timestamps, were
unchanged; all previously populated ratios in the target rows were preserved.
Validation: 2,979 Python tests passed (2 skipped), 905 website tests passed,
all web/mobile checks and nine standalone gates passed. The live liquidity page
loads; the new registry label was confirmed in D1. The admin session has expired,
so this release does not claim a fresh authenticated admin UI check.
This does not add full LCR rows, NSFR/leverage components or a historical backfill.
Evidence: `docs/knowledge/2026-09-13-liquidity-components/`.

### Structured audit prose (2026-09-08)

The existing private document corpus now has a report-wide prose contract and
admin reader: `audit-prose-1`, served by `artifact=prose` on the existing
`/api/admin/document-corpus` route. It streams retained source and structure from
R2, verifies each page checksum and independently reconstructs every passage
from native source spans. Missing, duplicated, reordered or altered wording,
false heading references and false table-note text stop the response.

The contract retains raw line breaks, readable text, paragraph/list/heading/note
roles, printed section roles, heading references, source page/span/line/bounding
box addresses, language candidates, table references and possible continuations.
Explicit numbered headings can carry across pages within a section; uncertain
relationships remain marked. Table text and page furniture are retained in the
export and available through the reader's filter. Older captures fall back to
unclassified source lines; pages without native text are reported explicitly.

Separately positioned note numbers are linked to a uniquely adjacent heading
on the same source line. For example, GARAN's `3.24` now accompanies “Segment
reporting” and participates in the heading address across pages. Both original
fragments remain intact. Ambiguous marker matches stay unassigned; an absolute
decimal address never inherits an unrelated preceding note.

Read-only checks against current cloud artifacts cover TOMK 2023Q3 solo (51
pages, 6,830 spans, 1,387 elements) and GARAN 2022Q4 consolidated (184 pages,
25,713 spans, 7,061 elements). All 14 previously source-reviewed TOMK management
and risk passages match exactly, including short nil disclosures. This is source
fidelity and access, not a full-report semantic or paragraph-boundary approval.
Release verification: `8272089` and `6d00c53` passed CI and deployed successfully.
Authenticated production checks passed on both source-test filings plus AKBNK
2026Q2 consolidated (99 pages / 14,989 native spans), for 334 pages / 47,532
spans in total. Live search, section filtering and complete JSON downloads were
checked. The GARAN download equals the checked local contract exactly; the TOMK
download retains all 14 reviewed passages. Full checks passed: 2,962 Python tests
(2 skipped), 904 website tests, web/mobile lint and types, token checks and all
nine standalone gates.

The legacy 369,007-row local `bank_audit_prose` database has not been published;
no D1 migration, row writes or extraction backfill is required for this reader.
The analyst-facing contract is available for retrieval/export; automatic memo
generation has not been connected to this prose reader. Evidence and release
checks: `docs/knowledge/2026-09-08-structured-prose/`.

### Existing audit lanes: broader repair (2026-09-08)

The broader primary-statement source probe also found a shared parser defect:
TOMK 2023Q3 P&L and cash-flow reporting-date headers became a fake `30 EYLÜL`
financial row with amounts 202 and 3. The follow-up filters explicit calendar
headers before amount tokenization while retaining financial labels containing
dates or month names. Source-page fixtures exercise both statements. This code
repair has not re-extracted or published settled P&L/cash-flow partitions.

The active scope includes all 19 registered lanes, structured prose and unserved
report tables; equity/capital were examples. The code-based repair map is in
[AUDIT_DOCUMENT_PLAN.md](AUDIT_DOCUMENT_PLAN.md#all-lane-repair-map-2026-09-08).
The liquidity repair retains current/prior LCR headings, literal cells and actual
source pages in `lcr_source_json`; it fixes dropped comparative ratios, displaced
value bands and multi-group percentage literals. Explicit nil dashes remain NULL.
Identical liquidity upserts preserve timestamps. Source regressions reuse TOMK
2023Q3/2024Q1 and GARAN 2022Q4 consolidated originals. TOMK 2023Q3 remains excluded
from publication because its current LCR conflicts with the printed high/low table.
The validator also flags a retained LCR outside an unambiguously read, explicitly
headed Turkish dated high/low range; the TOMK 2023Q3 contradiction now fails this
check without changing its transcription.
Code `97e9a22` passed CI `34162563312`; deployment `34162680530` applied
migration 0049. Read-only trial `34162579549` passed both filings; publication
`34162893124` succeeded. D1 readback verifies exactly two filings / four rows
with LCR evidence: TOMK 2024Q1 solo and GARAN 2022Q4 consolidated. All eight
LCR values and complete literal/page/period JSON equal the original-PDF probes;
four previously missing comparative cells are filled. Existing current LCR,
NSFR, leverage and table-locator pages are unchanged. No other filing has LCR
evidence. Receipts: `broad-lane-live-verification.json` and source/baseline/after
files in `docs/knowledge/2026-09-06-document-corpus/`. The admin browser session
expired on reload, so authenticated visual confirmation is still outstanding.

Analyst tools also regain stored FX source pages and source pages in row histories;
repricing buckets, loan sectors and current/prior histories become addressable.
Admin/analyst descriptions now identify credit-quality closing balances and the
liquidity, FX and repricing summaries. These changes do not deliver full tables or
activate the prose corpus. The complete broader extraction objective remains open.

### Complete audit document corpus (2026-09-07; content verification in progress)

**Delivery direction, 2026-09-07:** further standalone corpus expansion is paused
at the user's request. Preserve the reviewed outputs and use them to improve the
existing analytical lanes. The first deployed increment (`d4923ee`) retains all 34 financial
rows on TOMK 2024Q1's equity page, including the printed +1,288 OCI closing cell
that fails arithmetic; the former parser returned 33 rows. TOMK 2023Q3's 17-row
matrix keeps all values and complete TMS/formula labels. Five capital-buffer
percentages, literal cells and their PDF pages are wired into the existing
capital loader and analyst tools. Migration 0048 and deployment `34149123973`
completed successfully. Capital dry-run `34149029119` passed; publication
`34149311548` updated only the TOMK 2023Q3 solo capital partition plus its
validation/source metadata and the regular coverage refresh. Both D1 rows and
all ten buffer cells were read back and match the independently reviewed PDF
and its literal/page evidence exactly. The nine headline capital figures are
unchanged. The existing parser also populated `capital_deductions` from NULL to
0 in both columns: original p28 shows nil deduction rows and identical pre/post
own-funds totals; this is derived normalization, not a literal printed zero.

Equity dry-run `34149047490` correctly rejected TOMK 2024Q1: the retained closing
row has a 2,576 component discrepancy, and row IV disagrees in sign with the
stored OCI statement. No equity D1 rows were changed and validation was not
relaxed. Other historical capital-buffer fields remain unpopulated. Isolated
release checks: 2,943 Python tests passed, two skipped; 872 web tests passed;
all required web/mobile and standalone checks passed. CI `34149001890` passed.
Independent receipts are in
`docs/knowledge/2026-09-06-document-corpus/existing-lane-live-verification.json`.
The legacy `build_capital_full.py` still builds a separate local table and is
not the website's capital-serving path. Its aggregate checks do not establish
full source-row coverage. See [AUDIT_DOCUMENT_PLAN.md](AUDIT_DOCUMENT_PLAN.md)
for the revised priority.

The first scope is **1,146 registered filings across 38 banks, 2022Q1–2026Q2**.
All have acquired PDFs, preserved originals/native evidence and published
candidate structure. **Zero whole filings have completed source-content verification.** Older
history and additional banks follow completion of this registered corpus.

The completed full refresh `34098885624` at `8d9e449` reconciles all 1,146
outcomes exactly once, with no missing/duplicate filings or metadata errors.
All PDF hashes and native counts agree with the independent source baseline:
**119,772 pages, 308,126,554 characters and 2,241,656 physical text blocks**.
There are **320,433 overlapping table candidates**, not that many distinct
printed tables. This is reconciliation of completed run metadata, not a new
byte-read of every published artifact or content certification. On the same
sources, pages with line/source mismatch observations fell from 747 to 175;
table-cell/source mismatch observations fell from 341 to 269. Named diagnostics
and original source limitations remain visible.

The authenticated admin separates registered, acquired, preserved, structured,
fully verified, failed and outdated filings. It serves original PDFs, source
page evidence and full structured reports. It shows physical/merged/absent cells,
source-linked table rows, printed period headings, narrative candidates, section
navigation and unresolved review notes. Blank text, dashes and disclosed zero
remain distinct. Its captured counts do not claim completeness of printed
content, reading order or financial meaning. Existing analytical lanes remain
unchanged; this work does not write their D1 partitions.

**Combined character/region publication `34112697713` finished at `3f3f763`
with 1,145 successful updates and one R2 read timeout.** All 1,146 outcomes
are present exactly once. Successful filings retain their original hashes,
native-artifact digests and text counts. ZIRAAT 2023Q4 solo retains its previous
published capture; its newer publication failed while reading storage.
Read-only fresh probe `34133959596` subsequently succeeds. Independent
download checks all 151 pages, source/structure accounting and identical
original/native artifact digests. This is not whole-report content approval. The running
period-heading fleet already selects that filing for another publication attempt.
It upgrades retained c6e429ce structures to ca66890e without repeating the entire
native capture. Independent original/fresh/replay comparisons cover all 267
EXIM/Garanti pages. Full downloaded-artifact probes across EXIM, Garanti and two
TOMK filings preserve all 384 native pages, physical blocks and narrative span
occurrences. Eight tables changed literal or empty-slot structure; all 241 slots
were checked against original source pages and registered as regressions.
CI `34110701474` and deployment `34110814831` pass.

**Period-heading publication `34116379265` is running at `a0a026a`.** The exact ca66890e-to-dda3201c adapter opens/extracts no PDF
pages. Independent readback of fresh cloud probes `34115439703`, `34115442398`,
`34115445430` and `34115448020` matches the entire locally replayed structures
on all 384 pages, with identical original/native records and 41 selected source
cases passing. The cloud probes have no supported retained R2 base; equality
is independently established against the actual local retained ca66890e
artifacts. CI `34115396870` and deployment `34115519475` pass. Header artifacts
are not yet published across the corpus. Neither running/queued fleet is
restarted for subsequent source annotations.

The source benchmark now contains **88 selected cases across eight reports**.
Four independently transcribed TOMK 2023Q3 capital fragments cover
all **321 physical slots on pages 26–29**. A separate, explicitly reviewed view
restores the word finansal, whose final letter physically crosses into an amount
cell, and separates page 26's dated labels inside a merged physical header.
Every source character remains present exactly once. Printed wording mistakes
and inconsistent bank figures are retained. A reviewed four-page connection
supplies page 29's period association from page 28, explicitly recording that
page 29 prints no dated heading. This relation is specific to the reviewed PDF.
The 107-row table, original physical cells, source references, connected context
and discrepancy notes are available locally as JSON and a readable HTML under
`output/audit-corpus/TOMK_2023Q3_unconsolidated/capital-disclosure-source-reviewed.*`.
It is a named disclosure review, not whole-report or financial-series approval.

Admin integration of reviewed tables is deployed at `2b601f3` (CI `34121426927`
and deployment `34121557991` passed), with review-record publication pending.
Read-only run `34121459005` independently reconciles exactly eight annotated
filings, all 63 cases at that commit and 21 complete table records. All those
records equal fresh benchmark replay against four retained full PDF evidence
packages. The additional ten-table review at `68ae767` passes CI `34123877149`
and independent cloud readback `34123893259`: all 51 TOMK native pages and the
entire structured extraction remain identical, all 42 TOMK cases pass, and its
21 table records exactly equal independent replay. Restricted publication `34124160052` was superseded before any job started
by the combined publication `34133467871` described below. The earlier
review-only publication `34122513206` was also cancelled while pending.
Passed complete-table annotations produce receipt records bound to
both exact stored page views. The private reader validates grid slots, context,
word occurrences, logical assignments and source/capture identity before serving
rows and downloads. Ten further TOMK note tables on pages 39–44 have since been
independently transcribed and checked locally: 82 rows and 272 physical slots.
Magnified original inspection corrected one manual wording error. The bank's
duplicated Cari Dönem header on its tax-loss table remains literal, alongside
the distinct printed dates. Wrong digits, dates, currencies, missing references,
covered slots and dash/zero substitutions fail the new checks. The ten new
tables and corrected report-level review description are included in the
combined publication `34133467871`; their live display is not yet verified.
The four independently captured reports now provide 49 reviewed tables in
`output/audit-corpus/reviewed-tables-index.html` and per-filing JSON, preserving
488 physical rows and 2,128 slots. The reviewed views contain 781 rows and
4,100 slots after explicit source-reviewed assignments. These include table headings and
are selected-review counts, not the corpus's printed-table total.

TOMK 2023Q3's complete P&L on PDF page 13 has now been independently transcribed
from the original image: 62 printed body rows, four columns and the dated header.
The physical extraction has only two rows, with the entire body in one band.
Explicit source-word assignments and literal numbered-line grouping recover the
62 rows while conserving every character occurrence. Two wrapped labels, the
bank's repeated XIII identifier, literal note `(11)` and the earnings-per-share
`Tam TL` unit remain intact. The admin reader independently checks row groups,
source occurrences, placement and complete literal wording before serving them.
The local `profit-loss-reviewed.html` is visually inspected; Python and Worker
corruption tests reject dropped, duplicated, reordered, misassigned and merged
rows. CI `34127002293` passes at `0b654f6`. Independent readback of read-only
probe `34127039166` confirms all 51 native pages and the entire structured
extraction are unchanged, all 43 TOMK cases pass, and all 22 complete-table
records exactly equal local replay against the pinned source annotations.
Single-filing publication `34127300076` was superseded before any job
started by combined publication `34133467871`. The P&L remains unverified
live. Its printed-row review changes no PDF extraction or analytical facts.

Further local source review covers complete TOMK comprehensive income (PDF
page 14), cash flow (page 16), five management tables and all four management
paragraphs (page 50). Cash flow retains 46 labelled body rows and three
otherwise empty rows bearing displaced prior-period dashes. The merged physical
amount band is retained alongside its independently reviewed dated columns.
Comprehensive income retains 16 body rows, a wrapped label and the bank's literal
Sınırlandırılmayacak wording. Management retains its printed Toplam Aktifler
label under liabilities and its 31 Aralık 2022 P&L comparison date.

The management review exposed a numerical candidate rectangle covering almost
the full page and misclassifying four paragraphs and three headings as table
text. The new narrative rule identifies envelopes around multiple separate ruled
tables and releases their intervening prose; uncertain overlaps stay linked.
An independently inspected Garanti balance-sheet region guards against broadly
reclassifying real financial-table labels as prose. Four complete
paragraph gold cases check wording, negation and the correct III/IV/V heading.
The retained dda3201c-to-35500cc8 adapter rebuilds narrative, reading layout,
table context and note links without extracting PDF pages. Local replay over
all 384 pages of the four retained reports preserves native evidence, every
table/cell and all other page fields; existing and new selected cases pass.
Code `c6e4a90` passes the full Python suite, 831 web tests, mobile checks and
all nine standalone gates. CI `34132777804` and deployment `34132920796` pass.
Independent downloads of fresh probes `34132813060`, `34132820844`,
`34132827954` and `34132840168` exactly match all 384 pages of retained
replay and original/native bytes. Probe `34132849295` covers the four other
annotated filings. All eight downloaded reports pass source/structure accounting
and exactly reproduce all 85 selected benchmark cases and 39 table records.
This validates the repair and selected reviews, not whole-report fidelity.

**Combined publication `34133467871` is queued at `c6e4a90` for all 1,146
registered filings**, after the running period-heading fleet.
The two superseded review-only jobs had no jobs or writes when cancelled.
The refreshed live admin reports 1,146 preserved/structured, zero fully verified
and one failed update. New narrative/review data has not yet been verified
there. All four completed region shards independently reconcile 1,146 unique
outcomes; the only unsuccessful update is the named Ziraat storage timeout.
Local reviewed prose is in `management-prose-reviewed.json`; a combined readable
page is `management-source-reviewed.html` under the TOMK 2023Q3 output directory.
Python-produced wire fixtures include original reviewed pages with explicit
empty placeholders elsewhere solely for protocol tests. They are not complete
report extracts. The new `annotated_only` capture input limits publication to
registered annotated filings and does not restart either running/queued fleet.

The complete TOMK 2023Q3 assets, liabilities and off-balance-sheet tables on
PDF pages 10–12 are independently transcribed and pass local source checks:
**163 reviewed rows and 1,304 slots**, retaining the 15 physical rows / 100
physical slots. Explicit reviewed grids separate each dated TP/YP/Toplam
heading and the off-balance sheet's combined amount bands. All physical
boundaries and every original word/character occurrence are retained. Assets
keeps both sets of six printed dashes beside the wrapped III label. Liabilities
explicitly joins the 14.6.2 label with its six amounts printed on the following
otherwise unlabelled baseline, while preserving those source coordinates.
The private reader validates the complete assignments and displays the reviewed
column count. Neither extraction engine `35500cc8` nor stored analytical facts
change. This additional three-table batch is queued separately from pending
full-corpus publication `34133467871`. Code `29c8af4` passes CI `34138492762`.
Independent downloaded readback of fresh probe `34138514206` verifies identical
original/native bytes on all 51 pages and exact equality of the entire structure
with retained replay. All 57 TOMK cases and 32 complete table records match
pinned local replay. Scoped publication `34138728663` queues that report's
updated review receipt after the existing fleets; live display remains unverified.
The isolated staged source passes 2,898 Python tests (two skipped), 858 web
tests, web/mobile lint and types, mobile token checks and all nine standalone
gates. Wrong values, dates, currencies, word occurrences, boundaries and spans
fail review validation. Receipt: `reviewed-grid-cloud-independent-verification.json`
under `docs/knowledge/2026-09-06-document-corpus/`. Whole-report content review
remains open.

TOMK 2023Q3 now has five further complete table reviews: the 17-column equity
statement (PDF page 15), daily rates (page 30), the combined
current/prior FX exposure table (page 31), the small liquidity high/low table
(page 33) and prior liquidity coverage (page 34). The existing prior-rate review also gains its explicit date context.
These add 97 reviewed rows / 740 slots, retaining 76 physical rows / 453 slots. The local collection now
contains 47 complete table records / 732 reviewed rows / 3,877 slots across
four reports; 93 selected cases are registered across eight reports. The
equity statement retains its six numbered column explanations and complete
closing balance. The high/low liquidity value remains the printed 80.980.325;
the large current table prints 809.080.325 and has clipped row numbers, so it
is still unresolved. Prior liquidity retains 142.085.400 and blank unweighted
slots. None of these reviews certifies a complete filing.

The daily-rate review exposed a missing full table: legacy numeric rows omitted
the currency headings and printed cell structure. The repaired horizontal-rule
candidate retains both printed bands, every source word and all original
alternatives. Independent row assignments recover all six body rows. It requires
matching column rules, separated source baselines, complete cell placement and
a distinct header; a TOMK 2024Q1 tax-table holdout rejects taking the last line
of a compound heading alone. The exact 35500cc8-to-c9134d44 retained adapter
rebuilds table-dependent views without opening or extracting PDF pages. Bounded
replay over all 384 pages of four retained reports changes tables only on
TOMK 2023Q3 page 30 and preserves every existing table and source byte.
Fresh cloud equality is independently proved below; publication is queued.
Existing period/narrative/review publication runs are not restarted. The
earlier reviewed-grid reader deployment `34138652324` has completed successfully.

The isolated staged source passes 2,920 Python tests (two skipped), 865 web
tests, all nine standalone gates, Python/web lint, web types and mobile
lint/types/design-token checks. Duplicate complete reviews of one table
are rejected, preventing selected coverage counts from being inflated.

Remaining work is every printed table's coverage and logical structure across
the corpus, complete prose ordering and analyst retrieval, whole-report source
review, and resolution or explicit enumeration of nonnative source limitations.
No successful run, consistent hash or selected benchmark certifies that end
state. Source identity, alternate editions and recovery evidence remain in the
separate corpus. Operational controls for `build-document-corpus.yml`,
`capture-document-edition.yml`, `capture-related-documents.yml`,
`review-document-origins.yml` and `recover-document-corpus.yml` are documented
in [OPERATIONS.md](OPERATIONS.md).

See [AUDIT_DOCUMENT_PLAN.md](AUDIT_DOCUMENT_PLAN.md) for the execution record.
Independent receipts are under `docs/knowledge/2026-09-06-document-corpus/`,
including `registered-base-refresh-independent-reconciliation.json`,
`registered-region-refresh-independent-reconciliation.json`,
`narrative-cloud-independent-verification.json`,
`region-direct-independent-verification.json` and
`period-header-cloud-independent-verification.json`.

### Architecture safeguards (2026-09-06; rolled out 2026-09-15/16, first live pass observed)

The working tree now implements exact-SHA release checks, build-before-migration
ordering, serialized release/audit locks and retained ingestion queues. Serving
schema changes come only from versioned migrations; 0047 supplies the two missing
extraction counters, with narrowly verified legacy adoption. Publishers require
explicit table ownership and read-only schema preflights. Supported snapshot
writers share verified candidate/committed checkpoints with unique run history.
Mobile now has a generated runtime contract, an uncached compatibility gate and
validated cache entries keyed by API origin and contract version.

Read-only D1 metadata captured on 2026-09-06 matches the migration-built serving
schema physically; the existing counters require only a 0047 migration-ledger
adoption. All six current mobile API responses pass the new validators. No D1/R2
write, workflow dispatch, deployment, commit or push was performed for this work.
Local verification passed 2,017 Python tests, 679 web tests, the production web
build, and iOS/Android Metro exports. Scoped Python lint and web/mobile checks
pass; full-root lint still reports pre-existing `PY` names in scratch scripts.
The separately added `build-document-corpus.yml` is now published and has passed
sample runs; the live workflow-state gate passes. Live queue/release behavior
was observed on 2026-09-16 (see the top entry): red-CI deploys skipped, the
green exact-SHA release applied migration 0054 and passed smoke. Operating and
recovery procedures are in OPERATIONS; implementation evidence is in
`docs/knowledge/architecture-implementation-plan-2026-09-06.md`.
