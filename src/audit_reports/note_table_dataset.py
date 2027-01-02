"""The structured dataset: every table of a filing in one layout, each figure with its verdict.

One filing goes through three steps. `read_checked` reads the tables from the
PDF, puts columns under the headings the page prints and asks the page about
every figure. `judged` weighs that together with the sums inside a table, the
same figure in other tables and the bank's other reports. `write_sqlite` and
`write_excel` store the result: a long table for queries, a workbook per filing
in the layout of the regulatory forms for reading.

Amounts are stored in thousand TL whatever the filing prints (`units.py`);
the printed value is kept beside them. Percentages and per-share figures are
never scaled. A cell the bank left out has no row; a printed dash is 0.
"""

from __future__ import annotations

import collections
import re
import sqlite3
from functools import partial
from pathlib import Path

from src.audit_reports import units
from src.audit_reports.note_table_checks import compare_reports, is_flow, table_status
from src.audit_reports.note_table_gaps import fill_gaps
from src.audit_reports.note_table_grid import load_grids
from src.audit_reports.note_table_validator import (
    beside,
    in_full,
    other_columns,
    judge,
    page_reader,
    print_check,
    right_block,
    right_cells,
    right_columns,
    right_period,
    right_rows,
    right_twin,
    turn_periods,
)
from src.audit_reports.note_table_review import apply_review, load_review, settle
from src.audit_reports.note_table_rules import load_rules
from src.audit_reports.note_table_topics import layout_rows, topic
from src.audit_reports.note_table_sentences import ITEMS, judge_sentences, read_sentences
from src.audit_reports.note_table_unread import empty_rows, printed_unread, said_none
from src.audit_reports.note_tables import PARTICIPATION_BANKS, READER_VERSION, _as_printed, _plain, read_tables, sim

KIND_LETTER = {"unconsolidated": "u", "consolidated": "c"}
PERIOD_TYPE = {"cari": "current", "onceki": "prior"}
_DATE = re.compile(r"\(?\s*(\d{1,2}[./]\d{1,2}[./]20\d\d|\d{1,2} [A-ZÇĞİÖŞÜa-zçğıöşü]+ 20\d\d)(\s*-\s*\d{1,2}[./]\d{1,2}[./]20\d\d)?\s*\)?")

SCHEMA = """
CREATE TABLE IF NOT EXISTS report_filings (
  bank_ticker TEXT NOT NULL, period TEXT NOT NULL, kind TEXT NOT NULL, bank_group TEXT NOT NULL,
  printed_unit TEXT, source_file TEXT NOT NULL, reader_version TEXT NOT NULL,
  tables_read INTEGER NOT NULL, figures_printed INTEGER NOT NULL, figures_in_layout INTEGER NOT NULL,
  figures_as_printed INTEGER NOT NULL, numbers_left_out INTEGER NOT NULL,
  drawn_pages INTEGER NOT NULL DEFAULT 0, figures_by_eye INTEGER NOT NULL DEFAULT 0, extracted_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (bank_ticker, period, kind));
-- numbers_left_out: row numbers, note references and numbers inside headings, not figures
-- drawn_pages: pages whose tables are pictures, read by the shape of their letters (drawn_tables.py)
-- figures_by_eye: figures a person's eye read where no program could; their evidence holds "eye"
CREATE TABLE IF NOT EXISTS report_filings_unread (
  bank_ticker TEXT NOT NULL, period TEXT NOT NULL, kind TEXT NOT NULL, reason TEXT NOT NULL,
  PRIMARY KEY (bank_ticker, period, kind));
CREATE TABLE IF NOT EXISTS report_tables_unread (
  bank_ticker TEXT NOT NULL, period TEXT NOT NULL, kind TEXT NOT NULL, table_id TEXT NOT NULL,
  state TEXT NOT NULL, source_page INTEGER NOT NULL, names_found REAL NOT NULL,
  PRIMARY KEY (bank_ticker, period, kind, table_id));
-- state "own columns": the bank prints the table in columns the layout does not have, kept whole in report_other_figures
-- state "printed": that share of the table's row names stands beside figures on the page, and the reader did not take them
-- state "none": the report gives the note's title and says there is nothing to report under it (names_found is 1)
-- state "similar": they stand in a table that report_other_figures keeps as the bank printed it, under no known name
CREATE TABLE IF NOT EXISTS report_sentence_figures (
  bank_ticker TEXT NOT NULL, period TEXT NOT NULL, kind TEXT NOT NULL, item TEXT NOT NULL, item_name TEXT NOT NULL,
  value REAL, year_end_before REAL, verdict TEXT NOT NULL, evidence TEXT NOT NULL, source_page INTEGER, sentence TEXT NOT NULL,
  PRIMARY KEY (bank_ticker, period, kind, item));
-- figures printed in the text and in no table: branches and staff as counts, the free provision in TL thousand.
-- value NULL: the bank names it without a figure; 0: it says that there is none; year_end_before: the sentence's own comparative
CREATE TABLE IF NOT EXISTS report_tables (
  table_id TEXT PRIMARY KEY, position INTEGER NOT NULL, table_name TEXT NOT NULL, section TEXT NOT NULL,
  layout TEXT NOT NULL, prior_of TEXT);
CREATE TABLE IF NOT EXISTS report_columns (
  table_id TEXT NOT NULL, column_no INTEGER NOT NULL, position INTEGER NOT NULL, label TEXT NOT NULL,
  period_type TEXT, currency TEXT, PRIMARY KEY (table_id, column_no));
CREATE TABLE IF NOT EXISTS report_rows (
  table_id TEXT NOT NULL, row_no INTEGER NOT NULL, position INTEGER NOT NULL, label TEXT NOT NULL,
  period_type TEXT, PRIMARY KEY (table_id, row_no));
CREATE TABLE IF NOT EXISTS report_figures (
  bank_ticker TEXT NOT NULL, period TEXT NOT NULL, kind TEXT NOT NULL, table_id TEXT NOT NULL,
  row_no INTEGER NOT NULL, column_no INTEGER NOT NULL, period_type TEXT,
  printed_value REAL NOT NULL, amount_tl_thousand REAL, verdict TEXT NOT NULL, evidence TEXT NOT NULL,
  source_page INTEGER NOT NULL,
  PRIMARY KEY (bank_ticker, period, kind, table_id, row_no, column_no)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS report_row_labels (
  bank_ticker TEXT NOT NULL, period TEXT NOT NULL, kind TEXT NOT NULL, table_id TEXT NOT NULL,
  row_no INTEGER NOT NULL, printed_label TEXT NOT NULL,
  PRIMARY KEY (bank_ticker, period, kind, table_id, row_no)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS report_rows_not_printed (
  bank_ticker TEXT NOT NULL, period TEXT NOT NULL, kind TEXT NOT NULL, table_id TEXT NOT NULL, row_no INTEGER NOT NULL,
  PRIMARY KEY (bank_ticker, period, kind, table_id, row_no)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS report_other_figures (
  bank_ticker TEXT NOT NULL, period TEXT NOT NULL, kind TEXT NOT NULL, block_no INTEGER NOT NULL,
  row_no INTEGER NOT NULL, column_no INTEGER NOT NULL, subject TEXT, heading TEXT, row_label TEXT, column_label TEXT,
  printed_value REAL NOT NULL, source_page INTEGER NOT NULL, table_id TEXT,
  PRIMARY KEY (bank_ticker, period, kind, block_no, row_no, column_no)) WITHOUT ROWID;
-- table_id: the layout's table these rows belong to, where that is known
DROP VIEW IF EXISTS report_figures_named;
CREATE VIEW report_figures_named AS
  SELECT f.bank_ticker, f.period, f.kind, t.section, t.table_name, r.label AS row_label, c.label AS column_label,
         f.period_type, f.printed_value, f.amount_tl_thousand, f.verdict, f.evidence, f.source_page,
         f.table_id, f.row_no, f.column_no
  FROM report_figures f JOIN report_tables t USING (table_id)
  JOIN report_rows r USING (table_id, row_no) JOIN report_columns c USING (table_id, column_no);
"""


OF_A_FILING = (
    "report_filings", "report_filings_unread", "report_tables_unread", "report_rows_not_printed", "report_sentence_figures",
    "report_figures", "report_row_labels", "report_other_figures",
)  # fmt: skip


# ---------------------------------------------------------------- one filing
def _heading_of_the_same_name(T: list[dict], results: dict) -> None:
    """ "Kaldıraç oranı", a heading, over "15 Kaldıraç oranı (%)": the ratio stood in the heading's row in one report of
    ten, where nobody looks for it. Figures belong to the second of two rows with one name."""
    for i, r in results.items():
        rows = T[i]["rows"]
        for (head, name), (no, same) in zip(rows, rows[1:]):
            if name != same:
                continue
            for c in sorted(c for n, c in r["cells"] if n == head):
                for part in ("cells", "source"):
                    if (head, c) in r.get(part, {}):
                        value = r[part].pop((head, c))
                        r[part].setdefault((no, c), value)
            if head in r.get("labels", {}):
                label = r["labels"].pop(head)
                r["labels"].setdefault(no, label)


def read_checked(capture_db: str, pdf: str, bank: str, period: str, kind: str, T: list[dict]) -> dict:
    """One filing: its tables, and what the page itself says about every figure."""
    end = (int(period[:4]), int(period[-1]) * 3)
    G = load_grids(capture_db, pdf, bank, period, kind)
    results = read_tables(T, G, bank in PARTICIPATION_BANKS)
    fill_gaps(T, G, results, load_rules())
    _heading_of_the_same_name(T, results)
    pages = page_reader(pdf)
    status, printed, taken = {}, {}, set()
    for i in [i for i, r in results.items() if r["cells"]]:
        right_period(pages, T, i, results, end)
    for i, r in results.items():
        if r["cells"] and (better := right_twin(pages, T, i, results, end)):
            r.update(better)
    for i, r in results.items():
        if not r["cells"]:
            continue
        status[i] = table_status(T[i], r)[0]
        by_order = T[i]["id"] == "form-22" or r.get("how") == ["sıra"]
        put_right = partial(right_columns, unsure=status[i] == "C")
        if sure := T[i]["id"] == "ek-kur" and r.get("how") == ["başlık"]:
            put_right, status[i] = None, "B"  # its headings of three lines were read word by word (`_currency_effect`)
        for repair in (turn_periods if by_order else None, right_block, put_right, right_cells, right_rows):
            for _ in range(4):  # a column put in its place shows where the next one stands
                better = repair and repair(pages, T[i], r, end)
                if not better or better["cells"] == r["cells"]:
                    break
                r.update(better)
                status[i] = "B"
        _amounts_in_full(pages, T[i], r)
        seen: dict = {}
        answers = print_check(pages, T[i], r, end, seen)
        if sure:  # the page check takes such a heading for one line: it has no say on the columns; the other reports do
            answers = {k: (yes, named or None, *rest) for k, (yes, named, *rest) in answers.items()}
        if status[i] == "C" and other_columns(r, answers, seen):  # kept under the bank's own headings below
            r.update(cells={}, source={}, extra=[], used=set(), named={at: ("", G[at[0]]["rows"][at[1]]["variants"]) for at in r["used"]})
            continue
        taken |= r["used"]
        printed |= {(i, no, c): x for (no, c), x in answers.items()}
        r["beside"], r["full"] = beside(seen), in_full(seen)
    _ratios_in_full(T, results)
    own = _own_columns(T, G, results, taken)
    other = [*_added_rows(T, results), *_unnamed_columns(T, G, results), *own, *_as_printed(G, taken)]
    filing, side = (bank, period, kind), "K" if bank in PARTICIPATION_BANKS else "M"
    none = said_none(T, results, capture_db, filing, side)
    unread = printed_unread(T, G, results, taken, capture_db, filing, side)
    # a note of one row: the number of the page under "…: Bulunmamaktadır." looked like its figure (AKBNK)
    unread = unread | {i: x for i, x in none.items() if i not in unread or unread[i][0] == "similar" or len(T[i]["rows"]) < 2 and unread[i][1] == x[1]}
    unread |= {block["table"]: ("own columns", block["page"], 1.0) for block in own}
    absent = empty_rows(T, G, results, capture_db, filing)
    layouts, unit = layout_rows(T), units.resolve_unit(period, pdf)
    for block in other:
        block["subject"] = T[block["table"]]["name"] if "table" in block else topic(block, layouts)
    return dict(
        bank=bank, period=period, kind=kind, results=results, status=status, printed=printed, other=other, unread=unread, absent=absent,
        unit=unit, said=read_sentences(capture_db, (bank, period, kind), units.scale_factor(unit) if unit else None), source_file=Path(pdf).name,
        figures_printed=sum(bool(v) for g in G for row in g["rows"] for v in row["cells"] or ()),
    )


def _amounts_in_full(pages, B: dict, r: dict) -> None:
    """An amount printed "58,241" beside others printed "57.575" was read as 58.241 (DUNYAK 2022Q2, TAKAS).

    Both marks group the thousands there. Only where every amount with decimals in the table has three of them and the page
    prints the figure so; a sensitivity to exchange rates may print the rates themselves (41,503).
    """
    ratios = B["ratios"]
    broken = {k: v for k, v in r["cells"].items() if v % 1 and k[1] not in ratios["columns"] and k[0] not in ratios["rows"]}

    def grouped(k: tuple, v: float) -> bool:
        both = {round(abs(v), 6), round(abs(v) * 1000, 6)}
        return abs(v) >= 1 and any(both <= f[2] for line in pages(r["source"][k][0]).lines for f in line["figures"])

    if broken and B["id"] != "ek-kur" and all(grouped(k, v) for k, v in broken.items()):
        r["cells"].update({k: float(round(v * 1000)) for k, v in broken.items()})


def _ratios_in_full(T: list[dict], results: dict[int, dict]) -> None:
    """A percentage printed with three decimals, "2,804", was read as 2804 (ATBANK's capital buffers).

    Only in the tables whose ratios cannot reach 1,000%; a small bank's liquidity ratio can.
    """
    for i, r in results.items():
        if T[i]["id"] not in ("form-03", "form-13", "form-14"):
            continue
        ratios = T[i]["ratios"]
        for (no, c), v in r["cells"].items():
            most = 100 if T[i]["id"] == "form-03" and 91 <= no <= 94 else 1000  # a buffer of "0,304"
            if (no in ratios["rows"] or c in ratios["columns"]) and abs(v) >= most and not v % 1:
                r["cells"][no, c] = v / 1000


def _added_rows(T: list[dict], results: dict[int, dict]) -> list[dict]:
    """Rows a bank printed inside a known table that the layout does not have, as blocks of their own."""
    out = []
    for i, r in results.items():
        if r["cells"] and r["extra"]:
            columns = [c for c in T[i]["columns"] if any(c["no"] in e["values"] for e in r["extra"])]
            out.append(
                dict(
                    page=r["extra"][0]["page"], context=f"{T[i]['name']}: bankanın eklediği satırlar", table=i,
                    columns=[dict(label=column_title(c)) for c in columns],
                    rows=[dict(label=e["label"], values=[e["values"].get(c["no"]) for c in columns]) for e in r["extra"]],
                )
            )
    return out


def _form(B: dict) -> str | None:
    """The form of a table, the same for its prior-period copy."""
    return B.get("prior_of") or B.get("id")


def _unnamed_columns(T: list[dict], G: list[dict], results: dict[int, dict]) -> list[dict]:
    """Columns the bank printed beside a known table and the layout does not name, as blocks of their own.

    Row numbers ("1.1") and note references ("(3)") printed in a column are not figures and are left out.
    """
    out = []
    for i, r in results.items():
        if not r["cells"]:
            continue
        known = [r, *(x for j, x in results.items() if j != i and x["cells"] and _form(T[j]) == _form(T[i]) and x["used"] & r["used"])]  # both periods in one row
        kept = collections.Counter(abs(v) for x in known for v in x["cells"].values())
        kept.update(abs(v) for x in known for e in x["extra"] for v in e["values"].values() if v is not None)
        spare: dict = collections.defaultdict(dict)
        for g, k in sorted(r["used"]):
            for m, v in enumerate(G[g]["rows"][k]["cells"] or ()):
                if not v:
                    continue
                if kept[abs(v)]:
                    kept[abs(v)] -= 1
                else:
                    spare[g, m][k] = v
        by_grid: dict = collections.defaultdict(list)
        for (g, m), found in spare.items():
            values = list(found.values())
            counted = len(values) > 3 and all(a < b for a, b in zip(values, values[1:]))  # 1, 2, 3 … are row numbers
            weight = not counted and re.search(r"%\s*\d", _own_heading(G[g], list(found), m))  # "%35" holds 315 and its total
            amounts_ = [
                v for k, v in found.items()
                if abs(v) >= 1000 or (v % 1 or weight) and not _numbering(G[g]["rows"][k]["label"], v)
            ]
            if len(amounts_) >= max(2, 0.5 * len(found)):
                by_grid[g].append(m)
        for g, columns in by_grid.items():
            lines = sorted({k for m in columns for k in spare[g, m]})
            out.append(
                dict(
                    page=G[g]["page"], context=f"{T[i]['name']}: düzende adı olmayan sütunlar", table=i,
                    columns=[dict(label=_own_heading(G[g], lines, m) or f"Sütun {m + 1}") for m in columns],
                    rows=[dict(label=G[g]["rows"][k]["label"], values=[spare[g, m].get(k) for m in columns]) for k in lines],
                )
            )
    return out


def _own_columns(T: list[dict], G: list[dict], results: dict[int, dict], taken: set) -> list[dict]:
    """A table of the layout that the bank prints in other columns: whole, under the bank's own headings.

    ALBRK splits "Cari Dönem" of its dividends and of the loans to its subsidiaries into TP and YP. The rows are
    then known and the columns are not; the rows taken are added to `taken`.
    """
    out = []
    for i, r in sorted(results.items(), key=lambda x: -x[1].get("heading", 0)):
        rows = sorted(r.get("named") or ())
        if r["cells"] or not rows or taken & set(rows) or "çelişiyor" in r["why"] and r["heading"] < 0.5:
            continue
        taken |= set(rows)
        for g in sorted({at[0] for at in rows}):
            mine = [k for at, k in rows if at == g and G[g]["rows"][k]["cells"]]
            use = [m for m in range(G[g]["n_cols"]) if any(G[g]["rows"][k]["cells"][m] is not None for k in mine)]
            heads = G[g]["headers"].get(G[g]["rows"][mine[0]]["header"], {}).get("cols", {}) if mine else {}
            if len(mine) < min(2, len(T[i]["rows"])):
                continue
            out.append(
                dict(
                    page=G[g]["page"], context=f"{T[i]['name']}: bankanın kendi sütunları", table=i,
                    columns=[dict(label=(heads.get(m) or {}).get("text", "").strip()[:160] or f"Sütun {m + 1}") for m in use],
                    rows=[
                        dict(label=max(said, key=lambda v: sim(name, v)) if name else said[0], values=[G[g]["rows"][k]["cells"][m] for m in use])
                        for k in mine for name, said in [r["named"][g, k]]
                    ],
                )
            )
    return out


def _own_heading(grid: dict, lines: list[int], m: int) -> str:
    """What the page prints over column m of these rows, if it is a name."""
    head = grid["headers"].get(grid["rows"][lines[0]].get("header")) or {"cols": {}}
    text = (head["cols"].get(m) or {}).get("text", "").strip()
    return text if (sum(x.isalpha() for x in text) >= 3 or re.search(r"%\s*\d", text)) and len(text) <= 160 else ""


def _numbering(label: str, v: float) -> bool:
    found = re.match(r"\s*(\d+(?:\.\d+)?)", label)
    return bool(found) and float(found.group(1)) == abs(v)


def same_in_other_reports(T: list[dict], filings: list[dict]) -> dict[int, dict]:
    """Filing number -> (table, row, column) -> does another report of the bank print the same figure?

    The prior-period columns of a report repeat the last year-end; a figure that
    equals its twin in any later report counts as confirmed. Flows are repeated
    by the report of the same months of the next year. There a difference is not
    held against the figure: banks move income between rows, and some of these
    tables print their opening balances against the year-end.
    """
    out: dict = collections.defaultdict(dict)
    place = {(x["bank"], x["kind"], x["period"]): n for n, x in enumerate(filings)}
    for (bank, kind, period), a in place.items():
        year, quarter = int(period[:4]) + 1, period[4:]
        for later in ("Q1", "Q2", "Q3", "Q4"):
            b = place.get((bank, kind, f"{year}{later}"))
            for flows in (False, True) if b is not None else ():
                if later != quarter if flows else quarter != "Q4":
                    continue
                for z in compare_reports(T, filings[a]["results"], filings[b]["results"], flows):
                    if flows and not z["same"]:
                        continue
                    out[b][tuple(z["there"])] = z["same"]
                    out[a][z["here"]] = out[a].get(z["here"], False) or z["same"]
    return out


def _repeats(pairs: list[tuple[float, float]], of_all: float = 0.5) -> bool:
    """Are these figures of one report, pair by pair, those of the other? A page with few rows needs nearly `of_all` of
    them: the ratios set by law stand in every report (FIBA)."""
    ratios = [p for p in pairs if p[0] % 1]
    sums = [p for p in pairs if not p[0] % 1 and p[0] >= 100]
    for some, least in ((sums, 5), (ratios, 3)):
        same = [v for v, w in some if abs(v - w) < 0.005 or v >= 1000 and abs(v - w / 1000) <= 0.51]
        if len(set(same)) >= least and len(same) >= 0.8 * len(some) and len(same) >= of_all * len(pairs):
            return True
    return False


def read_from_the_prior_column(T: list[dict], filings: list[dict], pages: dict | None = None) -> dict[int, set[int]]:
    """Filing number -> tables whose current figures are those of the earlier report for the comparative date.

    Every total holds in either column, and a page whose heading the checker cannot read says
    nothing: DUNYAK's income statement of 2025Q3 was read from the column of 2024Q3. A table
    that repeats the earlier report figure by figure was read from its prior-period column.

    `pages` takes the single pages of which that is true: the second page of a table has no heading, and the own funds of
    ISCTR 2021Q3, KUVEYT 2021Q1 and TSKB 2022Q2 had their periods exchanged on one page alone.
    """
    out: dict = collections.defaultdict(set)
    place = {(x["bank"], x["kind"], x["period"]): n for n, x in enumerate(filings)}
    for (bank, kind, period), n in place.items():
        year = int(period[:4]) - 1
        for i, B in enumerate(T):
            now = filings[n]["results"].get(i, {}).get("cells")
            before = place.get((bank, kind, f"{year}{period[4:] if is_flow(B) else 'Q4'}"))
            if not now or before is None or "twin" in B:
                continue
            then = filings[before]["results"].get(i, {}).get("cells") or {}
            block = dict(zip([no for no, _ in B["rows"]], B["row_periods"]))
            of_page, source = collections.defaultdict(list), filings[n]["results"][i].get("source", {})
            for k, v in now.items():
                if v and then.get(k) and (B["at"][k[1]]["period"] or block.get(k[0]) or "cari") == "cari":
                    of_page[source.get(k, (None,))[0]].append((abs(v), abs(then[k])))
            if _repeats([p for some in of_page.values() for p in some]):
                out[n].add(i)
            if pages is not None:
                pages.setdefault(n, set()).update((i, page) for page, some in of_page.items() if _repeats(some, 0.8))
        for quarter in ("Q1", "Q2", "Q3", "Q4") if pages is not None else ():  # the other reports of the year print the same year-end
            other = place.get((bank, kind, f"{period[:4]}{quarter}"))
            of_page = collections.defaultdict(list)
            for z in compare_reports(T, filings[n]["results"], filings[other]["results"], False) if other not in (None, n) else ():
                i, *k = z["here"]
                v = filings[n]["results"][i]["cells"][tuple(k)]
                if v:
                    of_page[i, filings[n]["results"][i]["source"][tuple(k)][0]].append((abs(v), abs(v) if z["same"] else -1))
            pages.setdefault(n, set()).update(at for at, some in of_page.items() if _repeats(some, 0.8))
    return out


def judged(T: list[dict], filings: list[dict], rules: dict) -> None:
    """Put the verdict of every figure into each filing under `verdicts`."""
    review = load_review()
    for x in filings:
        for lapsed in apply_review(T, x, review.get(f"{x['bank']}_{x['period']}_{KIND_LETTER[x['kind']]}", [])):
            print(f"{x['bank']} {x['period']} {x['kind']}: look again, {lapsed}")
    judge_sentences(filings)
    reports = same_in_other_reports(T, filings)
    stale = read_from_the_prior_column(T, filings, pages := {})
    for n, x in enumerate(filings):
        for i, page in sorted(pages.get(n, ())):
            print(f"{x['bank']} {x['period']} {x['kind']}: look again, {T[i]['id']} p.{page} repeats the earlier report; periods exchanged?")
    for n, x in enumerate(filings):
        for r in x["results"].values() if x.get("drawn") else ():  # a figure read from a picture may be misread: its sums count
            r["full"] = {k: v for k, v in r.get("full", {}).items() if k in r["source"] and r["source"][k][0] not in x["drawn"]}
        x["verdicts"] = judge(T, x["results"], rules, x["printed"], x["status"], reports.get(n, {}), stale.get(n, ()))
        settle(x)


# ---------------------------------------------------------------- names
def column_title(column: dict) -> str:
    """The column's name without the dates of the filing the layout was written from."""
    text = _DATE.sub(" ", column.get("title") or column["label"])
    text = re.sub(r"\s+", " ", text).strip(" -–")
    period = {"cari": "Cari Dönem", "onceki": "Önceki Dönem"}.get(column.get("period") or "", "")
    if period and not re.search(r"d[öÖ]nem", text, re.IGNORECASE):
        text = f"{period} {text}"
    return text.strip()


def row_title(label: str) -> str:
    return re.sub(r"\s+", " ", _DATE.sub(" ", label) if label.lower().startswith("dönem ") else label).strip(" :")


def printed_row(label: str, printed: str) -> str:
    """The bank's own words for the row; the form's where the page left only "IV." or "(Net)" on the line."""
    words = re.sub(r"\([^)]*\)?|\b[IVX]+\b|[\W\d_]", "", printed)
    own = re.sub(r"\([^)]*\)?|\b[IVX]+\b|[\W\d_]", "", label)
    return row_title(printed if len(words) >= 3 or len(own) < 3 else label)


def _period_of(B: dict, no: int, c: int, block: dict) -> str | None:
    return PERIOD_TYPE.get(B["at"][c]["period"] or block.get(no) or B["period"] or "")


def _is_ratio(B: dict, no: int, c: int) -> bool:
    return c in B["ratios"]["columns"] or no in B["ratios"]["rows"]


def evidence(for_: set, against: set) -> str:
    """'across column row !print': what speaks for the figure, and after "!" what against it."""
    return " ".join([*sorted(for_), *(f"!{x}" for x in sorted(against))])


def amounts(T: list[dict], x: dict):
    """Yield (table index, row, column, printed value, amount in thousand TL or None) for one filing."""
    scale = units.scale_factor(x["unit"]) if x["unit"] else None
    for i, r in x["results"].items():
        for (no, c), v in sorted(r["cells"].items()):
            yield i, no, c, v, None if scale is None or _is_ratio(T[i], no, c) else v * scale


def _scaled(B: dict, c: int, v: float | None, x: dict) -> float | None:
    if v is None or not x["unit"] or c in B["ratios"]["columns"] or v % 1:
        return v
    return v * units.scale_factor(x["unit"])


def typed(x: dict) -> dict[int, set[float]]:
    """Page -> the sizes of the figures that were typed in by eye there."""
    out = {}
    for page, texts in (x.get("drawn") or {}).items():
        digits = [re.sub(r"[^\d,]", "", t).replace(",", ".") for t in texts]
        out[page] = {float(d) for d in digits if d}
    return out


# ---------------------------------------------------------------- SQLite
def write_sqlite(path: Path, T: list[dict], filings: list[dict], unread: list[dict] = ()) -> None:
    """Add the filings to the dataset; a filing that is already there is replaced as a whole.

    `unread` are the filings that could not be read: the dataset names them, a gap is not an absence.
    """
    con = sqlite3.connect(path)
    con.executescript(SCHEMA)
    con.executemany(
        "INSERT OR REPLACE INTO report_filings_unread VALUES (?,?,?,?)",
        [(x["bank"], x["period"], x["kind"], x["failed"]) for x in unread],
    )
    for name in ("report_tables", "report_columns", "report_rows"):
        con.execute(f"DELETE FROM {name}")
    for i, B in enumerate(T):
        layout = "form" if B["source"] == "form" else "learned"
        prior_of = T[B["twin"]]["id"] if "twin" in B else None
        con.execute("INSERT INTO report_tables VALUES (?,?,?,?,?,?)", (B["id"], i, B["name"], B["section"], layout, prior_of))
        con.executemany(
            "INSERT INTO report_columns VALUES (?,?,?,?,?,?)",
            [
                (B["id"], c["no"], n, column_title(c), PERIOD_TYPE.get(c.get("period") or B["period"] or ""), c.get("currency"))
                for n, c in enumerate(B["columns"])
            ],
        )
        con.executemany(
            "INSERT INTO report_rows VALUES (?,?,?,?,?)",
            [(B["id"], no, n, row_title(t), PERIOD_TYPE.get(p or "")) for n, ((no, t), p) in enumerate(zip(B["rows"], B["row_periods"]))],
        )
    blocks = [dict(zip((no for no, _ in B["rows"]), B["row_periods"])) for B in T]
    for x in filings:
        key = (x["bank"], x["period"], x["kind"])
        for name in OF_A_FILING:
            con.execute(f"DELETE FROM {name} WHERE bank_ticker=? AND period=? AND kind=?", key)
        rows, labels, by_eye, seen = [], {}, typed(x), 0
        for i, no, c, v, amount in amounts(T, x):
            verdict, for_, against = x["verdicts"][i, no, c]
            r = x["results"][i]
            if v and ("eye" in for_ or abs(v) in by_eye.get(r["source"][no, c][0], ())):
                for_, seen = for_ | {"eye"}, seen + 1
            rows.append(
                (*key, T[i]["id"], no, c, _period_of(T[i], no, c, blocks[i]), v, amount, verdict,
                 evidence(for_, against), r["source"][no, c][0])
            )
            labels[T[i]["id"], no] = r["labels"].get(no, "")
        for i, r in x["results"].items():  # a row the bank names and leaves empty: its name is kept, it has no figures
            labels |= {(T[i]["id"], no): said for no, said in r.get("blank", {}).items() if (T[i]["id"], no) not in labels}
        con.executemany(f"INSERT INTO report_figures VALUES ({','.join('?' * 12)})", rows)
        con.executemany(
            "INSERT INTO report_row_labels VALUES (?,?,?,?,?,?)", [(*key, t, no, s) for (t, no), s in labels.items() if s]
        )
        other = [
            (*key, b, n, m, block.get("subject"), block["context"], row["label"], block["columns"][m]["label"], v, block["page"],
             T[block["table"]]["id"] if "table" in block else None)
            for b, block in enumerate(x["other"])
            for n, row in enumerate(block["rows"])
            for m, v in enumerate(row["values"])
            if v is not None
        ]
        con.executemany(f"INSERT INTO report_other_figures VALUES ({','.join('?' * 13)})", other)
        con.executemany(
            "INSERT INTO report_tables_unread VALUES (?,?,?,?,?,?,?)",
            [(*key, T[i]["id"], *found) for i, found in sorted(x.get("unread", {}).items())],
        )
        con.executemany("INSERT INTO report_rows_not_printed VALUES (?,?,?,?,?)", [(*key, T[i]["id"], no) for i, no in sorted(x.get("absent", ()))])
        con.executemany(
            "INSERT INTO report_sentence_figures VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            [(*key, f["item"], ITEMS[f["item"]], f["value"], f["before"], f["verdict"], f["evidence"], f["page"], f["sentence"]) for f in x.get("said", ())],
        )
        con.execute(
            "INSERT INTO report_filings (bank_ticker, period, kind, bank_group, printed_unit, source_file, reader_version,"
            " tables_read, figures_printed, figures_in_layout, figures_as_printed, numbers_left_out, drawn_pages, figures_by_eye)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (*key, "participation" if x["bank"] in PARTICIPATION_BANKS else "deposit", x["unit"], x.get("origin", x["source_file"]),
             READER_VERSION, sum(bool(r["cells"]) for r in x["results"].values()), x["figures_printed"],
             layout := sum(bool(r[7]) for r in rows), printed := sum(bool(o[10]) for o in other),
             max(0, x["figures_printed"] - layout - printed), len(x.get("drawn") or ()), seen),
        )
    con.commit()
    con.close()


def merge(path: Path, parts: list[Path]) -> None:
    """One dataset out of the parts of a run; the parts hold different banks and the same layout."""
    con = sqlite3.connect(path)
    con.executescript(SCHEMA)
    for n, part in enumerate(parts):
        con.execute("ATTACH ? AS part", (str(part),))
        for name in ("report_tables", "report_columns", "report_rows"):
            if not n:
                con.execute(f"INSERT INTO {name} SELECT * FROM part.{name}")
            elif con.execute(f"SELECT * FROM part.{name} EXCEPT SELECT * FROM main.{name}").fetchone():
                raise ValueError(f"{part.name}: another layout than the first part ({name})")
        for name in OF_A_FILING:
            con.execute(f"INSERT INTO {name} SELECT * FROM part.{name}")
        con.commit()
        con.execute("DETACH part")
    con.close()


def replace_banks(path: Path, part: Path) -> set[str]:
    """Put the banks of `part` in the place of what the dataset holds of them; returns the banks.

    Every other bank stays as it is, so the layout may have gained tables, columns and rows since, and lost none. A report
    the dataset holds and the part does not is no reason to lose it: nothing is changed then.
    """
    con = sqlite3.connect(path)
    con.executescript(SCHEMA)
    con.execute("ATTACH ? AS part", (str(part),))
    banks = {b for (b,) in con.execute("SELECT bank_ticker FROM part.report_filings UNION SELECT bank_ticker FROM part.report_filings_unread")}
    of_them = f"bank_ticker IN ({','.join('?' * len(banks))})"
    key = "bank_ticker, period, kind"
    lost = con.execute(
        f"SELECT {key} FROM main.report_filings WHERE {of_them} EXCEPT SELECT {key} FROM part.report_filings", [*banks]
    ).fetchall()
    if lost:
        raise ValueError(f"held before and not read now: {', '.join(' '.join(x) for x in lost)}")
    for name, key in (("report_tables", "table_id"), ("report_columns", "table_id, column_no"), ("report_rows", "table_id, row_no")):
        if gone := con.execute(f"SELECT {key} FROM main.{name} EXCEPT SELECT {key} FROM part.{name}").fetchone():
            raise ValueError(f"the layout no longer has {gone} ({name}): every bank must be read again")
        con.execute(f"DELETE FROM main.{name}")
        con.execute(f"INSERT INTO main.{name} SELECT * FROM part.{name}")
    for name in OF_A_FILING:
        con.execute(f"DELETE FROM main.{name} WHERE {of_them}", [*banks])
        con.execute(f"INSERT INTO main.{name} SELECT * FROM part.{name}")
    con.commit()
    con.close()
    return banks


def summary(path: Path) -> list[str]:
    """One line for each period and bank group: how much was read and what the verdicts say.

    `later report` is the share of figures that another report of the bank repeats,
    out of those it prints again; a period that no later year-end covers has none.
    """
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    seen: dict = collections.defaultdict(collections.Counter)
    for period, group, verdict, same, other, n in con.execute(
        "SELECT f.period, r.bank_group, f.verdict, f.evidence GLOB '*report*' AND NOT f.evidence GLOB '*!report*',"
        " f.evidence GLOB '*!report*', count(*) FROM report_figures f JOIN report_filings r USING (bank_ticker, period, kind)"
        " WHERE f.printed_value <> 0 GROUP BY 1, 2, 3, 4, 5"
    ):
        c = seen[period, group]
        c[verdict] += n
        c["same"] += n * same
        c["other"] += n * other
    out = []
    for period, group, filings, tables in con.execute(
        "SELECT period, bank_group, count(*), avg(tables_read) FROM report_filings GROUP BY 1, 2 ORDER BY 1, 2"
    ).fetchall():
        c = seen[period, group]
        n = sum(c[v] for v in VERDICT_NAMES) or 1
        again = c["same"] + c["other"]
        out.append(
            f"{period} {group}: {filings} filings, {tables:.0f} tables each, {n} figures, "
            + ", ".join(f"{v} {c[v] / n:.1%}" for v in VERDICT_NAMES)
            + (f", later report agrees on {c['same'] / again:.1%} of {again}" if again else "")
        )
    for bank, table, filings, n, first, last in con.execute(  # where the next round of repairs has most to gain
        "SELECT bank_ticker, table_id, count(DISTINCT period || kind), count(*), min(period), max(period) FROM report_figures"
        " WHERE verdict = 'doubtful' AND printed_value <> 0 GROUP BY 1, 2 ORDER BY 4 DESC, 1, 2 LIMIT 40"
    ):
        out.append(f"most doubtful: {bank} {table}: {n} figures in {filings} filings, {first} to {last}")
    for item, n, proven, doubtful in con.execute(
        "SELECT item_name, count(*), sum(verdict = 'proven'), sum(verdict = 'doubtful') FROM report_sentence_figures GROUP BY item ORDER BY 1"
    ):
        out.append(f"in the text: {item}: {n} reports, {proven} proven, {doubtful} doubtful")
    out += [
        "in the text, doubtful: %s %s %s %s: %s (%s) p.%s" % x
        for x in con.execute("SELECT bank_ticker, period, kind, item, value, evidence, source_page FROM report_sentence_figures WHERE verdict = 'doubtful' ORDER BY 1, 4, 2")
    ]
    out += ["not read: %s %s %s, %s" % x for x in con.execute("SELECT * FROM report_filings_unread ORDER BY 1, 2, 3")]
    con.close()
    return out


# ---------------------------------------------------------------- Excel
VERDICT_NAMES = {"proven": "kanıtlı", "read": "okundu", "doubtful": "şüpheli"}
_KIND_NAMES = {"unconsolidated": "Konsolide olmayan", "consolidated": "Konsolide"}


def _sheet_name(n: int, name: str) -> str:
    text = re.sub(r"[\[\]:*?/\\']", " ", name)
    text = f"{n:03d} {re.sub(r'\s+', ' ', text).strip()}"
    text = text if len(text) <= 31 else text[:32].rsplit(" ", 1)[0]
    return text


def write_excel(path: Path, T: list[dict], x: dict) -> None:
    """One filing as a workbook: a contents sheet, then one sheet for each table in the order of the forms."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    head, fills = PatternFill("solid", fgColor="1F3A5F"), {
        "read": PatternFill("solid", fgColor="FFF4CC"), "doubtful": PatternFill("solid", fgColor="F6C7C3"),
    }
    white, bold, wrap = Font(color="FFFFFF", bold=True), Font(bold=True), Alignment(wrap_text=True, vertical="center")
    book = Workbook()
    first = book.active
    first.title = "İçindekiler"
    first.append([f"{x['bank']} {x['period']} {_KIND_NAMES[x['kind']]}"])
    first.append(["Tutarlar bin TL. Yüzdeler ve hisse başına değerler basıldığı gibi. Kaynak: bankanın bağımsız denetim raporu."])
    first.append(["Beyaz: kanıtlı (toplam, başka tablo veya başka raporla doğrulandı). Sarı: sayfadan okundu, ikinci kanıtı yok. Kırmızı: şüpheli, kullanmayın. Gri eğik satır: bankanın eklediği, doğrulanmadı."])
    first.append([])
    first.append(["No", "Tablo", "Bölüm", "PDF sayfası", "Kanıtlı", "Okundu", "Şüpheli"])
    amount = {(i, no, c): (v if a is None else a) for i, no, c, v, a in amounts(T, x)}
    for i, r in x["results"].items():
        if not r["cells"]:
            continue
        B, n = T[i], first.max_row - 4
        sheet = book.create_sheet(_sheet_name(n, B["name"]))
        seen = collections.Counter(x["verdicts"][i, no, c][0] for (no, c), v in r["cells"].items() if v)
        first.append([n, B["name"], B["section"], r["page"], seen["proven"], seen["read"], seen["doubtful"]])
        link = first.cell(first.max_row, 2)
        link.hyperlink, link.font = f"#'{sheet.title}'!A1", Font(color="1F3A5F", underline="single")
        cols = [c for c in B["columns"] if any(k == c["no"] for _, k in r["cells"])]
        sheet.append([B["name"]])
        sheet.append([f"{x['bank']} {x['period']} {_KIND_NAMES[x['kind']]}, PDF sayfa {r['page']}, bin TL"])
        sheet.append([])
        sheet.append(["", *(column_title(c) for c in cols)])
        for cell in sheet[4]:
            cell.fill, cell.font, cell.alignment = head, white, wrap
        added = collections.defaultdict(list)
        for e in r["extra"]:
            added[e["after"]].append(e)
        for position, (no, label) in enumerate(B["rows"]):
            sheet.append([printed_row(label, r["labels"].get(no) or ""), *(amount.get((i, no, c["no"])) for c in cols)])
            for c, cell in zip(cols, sheet[sheet.max_row][1:]):
                if cell.value is None:
                    continue
                cell.value = _plain(cell.value)
                cell.number_format = "#,##0" if isinstance(cell.value, int) else "#,##0.00"
                verdict = x["verdicts"][i, no, c["no"]][0]
                if cell.value and verdict in fills:
                    cell.fill = fills[verdict]
            for e in added.get(position, ()):  # a row of the bank's own: printed, not checked
                sheet.append([f"+ {row_title(e['label'])}", *(_scaled(T[i], c["no"], e["values"].get(c["no"]), x) for c in cols)])
                for cell in sheet[sheet.max_row]:
                    cell.font, cell.number_format = Font(italic=True, color="666666"), "#,##0.##"
        sheet["A1"].font = bold
        sheet.freeze_panes = "B5"
        sheet.column_dimensions["A"].width = 58
        for n in range(len(cols)):
            sheet.column_dimensions[get_column_letter(n + 2)].width = 18
    loose = [b for b in x["other"] if not b["context"].endswith("eklediği satırlar")]  # those stand in their table
    if loose:
        sheet = book.create_sheet("Diğer tablolar")
        sheet.append(["Raporda basılı olup düzene bağlanmamış tablolar; basıldığı birimde, doğrulanmadı."])
        loose.sort(key=lambda b: (b.get("subject") is None, b.get("subject") or "", b["page"]))
        for block in loose:
            sheet.append([])
            sheet.append([f"{block.get('subject') or 'Konusu belirlenemeyen tablo'} (sayfa {block['page']}): {block['context']}"])
            sheet.cell(sheet.max_row, 1).font = bold
            sheet.append(["", *(c["label"] for c in block["columns"])])
            for row in block["rows"]:
                sheet.append([row["label"], *row["values"]])
        sheet.column_dimensions["A"].width = 58
    first["A1"].font = Font(bold=True, size=14)
    for cell in first[5]:
        cell.fill, cell.font = head, white
    for letter, width in zip("ABCDEFG", (6, 70, 26, 12, 10, 10, 10)):
        first.column_dimensions[letter].width = width
    first.freeze_panes = "A6"
    path.parent.mkdir(parents=True, exist_ok=True)
    book.save(path)
