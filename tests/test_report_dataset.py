"""The report dataset since 2020: hand corrections, the status of every report, typed and drawn tables, statements cut by period.

What these pin: a hand correction speaks only about the reading it was made for
and lapses when the reader finds something else; an unread report is never a
report with zero figures; a main statement that lacks a period is never "clean";
a table read from the column of the year before is doubtful though every total holds.
"""

from __future__ import annotations

import json
import sqlite3

import fitz
import pytest
from test_note_table_validator import END, FIGURES, NAMES, draw, filing, result, table

from src.audit_reports import coded_fonts
from src.audit_reports import note_table_changes as C
from src.audit_reports import drawn_tables as W
from src.audit_reports import note_table_dataset as D
from src.audit_reports import note_table_review as R
from src.audit_reports import note_table_status as S
from src.audit_reports import note_table_validator as V
from src.audit_reports import statement_tables as M
from src.audit_reports.note_table_headers import attrs, periodof
from src.audit_reports.note_tables import load_catalogue
from src.audit_reports.turkish_filing import COPIES, FIRST_PERIOD


# ---------------------------------------------------------------- what a person settled
def reviewed(entry, r=None):
    r = r or result()
    x = dict(results={0: r}, printed={(0, *k): (True, False, True, True) for k in r["cells"]})
    lapsed = R.apply_review([table()], x, [{"table": "t", "page": 1, "seen": R.fingerprint(result()["cells"]), **entry}])
    return x, lapsed


def test_a_figure_typed_by_hand_replaces_the_one_read_and_says_so():
    x, lapsed = reviewed({"cells": [[0, 1, 4310.0]]})
    assert not lapsed and x["results"][0]["cells"][0, 1] == 4310 and x["eye"] == {(0, 0, 1)}
    x["verdicts"] = {(0, 0, 1): ("doubtful", {"row"}, {"down"}), (0, 0, 2): ("doubtful", set(), {"down"})}
    R.settle(x)
    assert x["verdicts"][0, 0, 1] == ("read", {"row", "eye"}, {"down"})  # never more than "read"
    assert x["verdicts"][0, 0, 2][0] == "doubtful"  # nobody looked at this one


def test_columns_moved_by_hand_take_their_figures_with_them():
    x, _ = reviewed({"columns": {"1": 2, "2": 1}})
    cells = x["results"][0]["cells"]
    assert (cells[0, 1], cells[0, 2], cells[0, 3]) == (1305, 4210, 3127) and len(cells) == 16
    assert all(answer[1] for answer in x["printed"].values())


def test_rows_moved_by_hand_take_their_names_and_a_named_row_is_no_longer_the_banks_own():
    r = result()
    r["extra"] = [dict(label="Diger", values={1: 7.0, 2: 8.0}, page=1, line=9), dict(label="Baska", values={3: 7.0}, page=1, line=10)]
    x, _ = reviewed({"rows": {"1": 2, "2": None}, "cells": [[1, 1, 7.0], [1, 2, 8.0]]}, r)
    got = x["results"][0]
    assert [got["cells"][2, c] for c in range(1, 5)] == FIGURES[1] and got["labels"][2] == NAMES[1] and got["labels"][1] == NAMES[1]
    assert (1, 3) not in got["cells"] and [e["label"] for e in got["extra"]] == ["Baska"]


def test_a_table_printed_as_a_picture_is_typed_whole_with_the_rows_the_form_lacks():
    x = dict(results={}, printed={}, unread={0: ("printed", 66, 1.0)})
    entry = {"table": "t", "page": 66, "seen": [0, 0], "cells": [[0, 1, 844496], [0, 2, 0]], "own": [[0, "Diğer", {"1": -1322, "2": -388}]]}
    assert R.apply_review([table()], x, [entry]) == []
    got = x["results"][0]
    assert got["cells"] == {(0, 1): 844496, (0, 2): 0} and got["source"][0, 1][0] == 66 and not x["unread"]
    assert [(e["label"], e["values"], e["after"]) for e in got["extra"]] == [("Diğer", {1: -1322, 2: -388}, 0)]


def test_a_correction_lapses_when_the_reader_finds_something_else():
    other = result([[1, *FIGURES[0][1:]], *FIGURES[1:]])
    x, lapsed = reviewed({"as_printed": True}, other)
    assert lapsed and not x["eye"] and x["results"][0]["cells"][0, 1] == 1


def test_a_correction_the_reader_has_caught_up_with_stands():
    now = result([[4310, *FIGURES[0][1:]], [9, *FIGURES[1][1:]], *FIGURES[2:]])  # ICBCT 2022Q4 form-75, FIBA 2025Q3 form-87
    x, lapsed = reviewed({"cells": [[0, 1, 4310.0]]}, now)
    assert not lapsed and x["eye"] == {(0, 0, 1)}


def test_every_stored_correction_names_a_table_a_page_and_a_reason():
    known = {B["id"]: B for B in load_catalogue()}
    for name, entries in R.load_review().items():
        bank, period, kind = name.split("_")
        assert bank.isupper() and period >= FIRST_PERIOD and kind in "uc"
        for e in entries:
            assert e["table"] in known and e["page"] > 0 and len(e["why"]) > 15 and len(e["seen"]) == 2
            assert sum(k in e for k in ("cells", "columns", "rows", "as_printed")) >= 1
            assert {c for _, c, _ in e.get("cells", ())} <= set(known[e["table"]]["cols"])
            assert {no for no, *_ in e.get("cells", ())} | set(e.get("rows", {}).values()) - {None} <= {no for no, _ in known[e["table"]]["rows"]}


# ---------------------------------------------------------------- the status of every report
MAIN = [
    *(table(id=t, statement=s) for t, s in (("stmt-assets", "balance"), ("stmt-liabilities", "balance"), ("stmt-income", "income"), ("stmt-cash", "cash"))),
    table(id="stmt-equity", period="cari"), table(id="stmt-equity-onceki", period="onceki"), table(id="form-00"),
]


def stored(tmp_path, *filings, unread=()):
    db = tmp_path / "d.db"
    D.write_sqlite(db, MAIN, list(filings), list(unread))
    return S.status(db)


def whole(period="2026Q3", without=(), doubt=(), **more):
    results = {i: result() for i in range(len(MAIN)) if i not in without}
    results |= {i: result([[None, None, a, b] if i == 5 else [a, b, None, None] for a, b, *_ in FIGURES]) for i in (4, 5)}
    x = filing(MAIN[0], result()) | dict(period=period, results=results, status=dict.fromkeys(results, "A"), other=[]) | more
    x["verdicts"] = {
        (i, *k): ("doubtful" if (i, *k) in doubt else "proven", {"eye"} if more.get("eye") else {"down"}, set())
        for i, r in results.items() for k in r["cells"]
    }
    return x


def test_each_report_has_one_state(tmp_path, monkeypatch):
    monkeypatch.setattr(S, "MOST_DOUBTFUL", 0.05)
    lost = dict(bank="KLNMA", period="2020Q2", kind="consolidated", failed="ValueError: pictures")
    got = stored(
        tmp_path, whole("2026Q3"), whole("2026Q2", doubt={(0, 0, 1)}), whole("2026Q1", without=(3,)),
        whole("2025Q3", doubt={(0, no, c) for no in range(4) for c in (1, 2, 3)}), whole("2025Q2", eye=True), unread=[lost],
    )
    seen = {f["period"]: f for f in got["filings"]}
    assert {p: f["state"] for p, f in seen.items()} == {
        "2026Q3": "clean", "2026Q2": "doubts", "2026Q1": "check", "2025Q3": "check", "2025Q2": "hand", "2020Q2": "unread",
    }
    assert seen["2026Q1"]["missing"] == [["stmt-cash", "current"], ["stmt-cash", "prior"]]
    assert seen["2026Q2"]["doubts"] == [["stmt-assets", 1, 1]] and seen["2026Q2"]["tables_in_doubt"] == 1
    assert "figures" not in seen["2020Q2"] and "pictures" in seen["2020Q2"]["reason"]
    assert json.loads(json.dumps(got))["schema"] == S.SCHEMA and "stmt-cash" in got["tables"]
    lines = S.summary(got)
    assert lines[0].startswith("6 reports: 1 clean, 1 hand, 1 doubts, 2 check, 1 unread") and len(lines) == 6 and "stmt-cash current" in lines[2]
    assert lines[3:5] == ["notes printed and not read: 0 in 0 reports", "notes expected and not found: 0 in 0 reports"]
    assert lines[5] == "main statement in doubt: AKBNK stmt-assets: 2025Q3 u 12 p.1; 2026Q2 u 1 p.1"


def test_a_row_that_nearly_every_report_has_is_missed(tmp_path, monkeypatch):
    """ING 2025Q4 had no "II. İTFA EDİLMİŞ MALİYETİ İLE ÖLÇÜLEN FİNANSAL VARLIKLAR", and nothing said so."""
    monkeypatch.setattr(S, "USUAL_ROW", 0.6)
    lame, empty = whole("2026Q2"), whole("2026Q1")
    for x in (lame, empty):
        for part in (x["results"][0]["cells"], x["results"][0]["source"], x["results"][0]["labels"]):
            for k in [k for k in part if (k[0] if isinstance(k, tuple) else k) == 1]:
                del part[k]
        x["verdicts"] = {k: v for k, v in x["verdicts"].items() if k[:2] != (0, 1)}
    empty["results"][0]["blank"] = {1: "a name and no figure"}
    got = stored(tmp_path, whole(), whole("2025Q4"), whole("2025Q3"), lame, empty)
    state = {f["period"]: (f["state"], f["lost"]) for f in got["filings"]}
    name = MAIN[0]["rows"][1][1]
    assert state["2026Q2"] == ("check", [["stmt-assets", name]]) and state["2026Q1"] == ("clean", []) == state["2026Q3"]
    assert any(line.startswith("row not read: AKBNK 2026Q2") and name in line for line in S.summary(got))
    told = stored(tmp_path, lame | {"absent": {(0, 1)}})  # the report does not print it (DUNYAK)
    assert {f["period"]: f["state"] for f in told["filings"]} == dict.fromkeys(state, "clean")
    both = tmp_path / "both.db"
    D.merge(both, [tmp_path / "d.db"])
    con = sqlite3.connect(both)
    assert con.execute("select period, table_id, row_no from report_rows_not_printed").fetchall() == [("2026Q2", "stmt-assets", 1)]
    got = stored(tmp_path, lame)  # read again, and the row is missed again
    assert {f["period"] for f in got["filings"] if f["state"] == "check"} == {"2026Q2"}
    monkeypatch.setattr(S, "ROW_NOT_PRINTED", {("AKBNK", "2026Q2", "unconsolidated", "stmt-assets", 1)})
    assert all(f["state"] == "clean" for f in S.status(tmp_path / "d.db")["filings"])


def test_a_balance_without_its_total_column_needs_a_look(tmp_path):
    """COLENDI 2026Q2: the total of the off-balance items was not read, and every other figure was right."""
    x = whole("2026Q2")
    x["results"][6] = result([row[:3] for row in FIGURES])
    x["verdicts"] = {k: v for k, v in x["verdicts"].items() if k[0] != 6 or k[2] < 4}
    lame = next(f for f in stored(tmp_path, whole(), x)["filings"] if f["period"] == "2026Q2")
    assert lame["state"] == "check" and lame["missing"] == [["form-00", "prior"]]


def test_a_report_with_far_fewer_tables_than_usual_needs_a_look(tmp_path):
    got = stored(tmp_path, *(whole(f"202{y}Q3") for y in range(4, 7)), whole("2023Q3") | {"results": {0: result()}})
    assert [f["state"] for f in got["filings"] if f["period"] == "2023Q3"] == ["check"]


# ---------------------------------------------------------------- the column of the year before
def test_figures_that_repeat_the_report_of_the_year_before_were_read_from_its_column(pdf_of):
    """Every total holds in the prior column too: only the earlier report tells."""
    B = table()
    before = filing(B, result([[row[2], row[3], 7, 7] for row in FIGURES])) | {"period": "2025Q4"}
    now = filing(B, result([[row[2], row[3], row[2], row[3]] for row in FIGURES]))
    sound = filing(B, result())
    assert D.read_from_the_prior_column([B], [before, now]) == {1: {0}}
    assert not D.read_from_the_prior_column([B], [before, sound])
    # one page of the two (ISCTR 2021Q3): the table as a whole does not repeat the earlier report, that page does
    rows = [*FIGURES, *([n * 100 + 7, n * 90 + 3, n * 80 + 1, n * 70 + 9] for n in range(4, 12))]
    long = table() | {"rows": [(n, f"Satır {n}") for n in range(12)], "row_periods": [None] * 12}
    before = filing(long, result([[row[2], row[3], 7, 7] for row in rows])) | {"period": "2025Q4"}
    now = filing(long, result([row if n > 3 else [row[2], row[3], row[0], row[1]] for n, row in enumerate(rows)]))
    now["results"][0]["source"] = {k: (1 if k[0] < 4 else 2, k[0]) for k in now["results"][0]["cells"]}
    sound = filing(long, result(rows)) | {"period": "2026Q2"}
    assert not D.read_from_the_prior_column([long], [before, now], pages := {}) and pages[1] == {(0, 1)}
    assert not D.read_from_the_prior_column([long], [now, sound], pages := {})  # no year-end at hand: the next quarter prints it too
    assert pages == {0: {(0, 1)}, 1: set()}
    r = result()
    printed = {(0, *k): v for k, v in V.print_check(V.page_reader(pdf_of), B, r, END).items()}
    judged = V.judge([B], {0: r}, {"links": []}, printed, {0: "A"}, {}, {0})
    assert judged[0, 0, 1][0] == "doubtful" and "stale" in judged[0, 0, 1][2] and judged[0, 0, 3][0] != "doubtful"


@pytest.fixture()
def pdf_of(tmp_path):
    return draw(tmp_path / "x.pdf")


def test_a_percentage_with_three_decimals_is_no_amount():
    T = [table(id="form-03", ratios={"columns": set(), "rows": {2, 92}})]
    r = {0: {"cells": {(2, 1): 16804.0, (92, 1): 304.0, (0, 1): 16804.0, (2, 2): 15.3}}}
    D._ratios_in_full(T, r)
    assert r[0]["cells"] == {(2, 1): 16.804, (92, 1): 0.304, (0, 1): 16804.0, (2, 2): 15.3}


# ---------------------------------------------------------------- headings of the older reports
def test_the_rule_of_2014_names_no_period():
    for text in ("Cari Dönem 1/1/2014 Öncesi Uygulamaya İlişkin Tutar", "Cari Dönem"):
        assert periodof(text, (2020, 12)) == periodof("Cari Dönem", (2020, 12))
    assert periodof("Geçmiş Dönem | Dönem Net", END) is None and periodof("Geçmiş Dönem", END)


def words(text, gap=12.0):
    out, x = [], 60.0
    for w in text.split():
        out.append((x, x + 5 * len(w), w))
        x += 5 * len(w) + gap
    return out


@pytest.mark.parametrize(
    ("line", "marks"),
    [
        ("30/06/2020", []),  # within the year, and not its end: an application date, a board meeting
        ("30/09/2020", ["cari"]),
        ("31/12/2019", ["onceki"]),
        ("Cari Hesaba Giden", []),
    ],
)
def test_a_date_within_the_year_is_neither_period(line, marks):
    assert V._period_marks([(0, *w) for w in words(line)], (2020, 9)) == marks or V._period_marks(words(line), (2020, 9)) == marks


def test_a_line_of_risk_weights_is_no_row_of_figures():
    assert not V._is_row(words("%0 %2 %10 %20 %35 %50"))


def test_maturities_run_together_are_two_phrases():
    line, x = [], 60.0
    for w in "1-5 Yıl 5 Yıl ve Üzeri".split():
        line.append((x, x + 5 * len(w), w))
        x += 5 * len(w) + 2.5
    assert [" ".join(w[2] for w in p) for p in V._phrases(line)] == ["1-5 Yıl", "5 Yıl ve Üzeri"]


def test_a_word_and_a_date_that_disagree_settle_nothing():
    """ICBCT 2020Q4: "Cari Dönem" stands over the date of the prior period. One of the two is a typo."""
    mine = [(1, "cari"), (2, "cari")]
    date, word = words("31.12.2024"), words("Cari Dönem")
    assert V._marks_agree(iter([date, word]), "period", mine, END) == {}
    assert V._marks_agree(iter([date]), "period", mine, END) == {1: False, 2: False}


# ---------------------------------------------------------------- statements with each period on its own page
def rows_of(codes, *cells):
    return [dict(code=code, row=dict(cells=list(v)), grid=0) for code, v in zip(codes, cells)]


def heads(*texts):
    return dict(cols={j: attrs(t, END) for j, t in enumerate(texts)}, text=" ".join(texts), context="", period=None)


def test_one_period_to_a_page_gives_one_column():
    rows = rows_of(("I", "II"), [900], [300])
    assert M._cash_columns(rows, [0], heads("Önceki Dönem"), None) == {3: 0}
    assert M._income_columns(rows, [0], heads("Cari Dönem"), set()) == {2: 0}
    assert M._cash_columns(rows, [0], heads("Tutar"), None) is None  # no period named: not read


def test_the_quarter_beside_the_year_to_date_is_the_smaller_one():
    rows = rows_of(("I", "II"), [900, 320], [300, 110])
    assert M._income_columns(rows, [0, 1], heads("Cari Dönem", "Cari Dönem"), set()) == {2: 0, 4: 1}
    rows = rows_of(("I", "II"), [320, 900], [110, 300])
    assert M._income_columns(rows, [0, 1], heads("Önceki Dönem", "Önceki Dönem"), set()) == {5: 0, 3: 1}


def test_row_codes_captured_as_a_column_are_no_figures():
    rows = rows_of(("1.1", "1.2", "1.3", "1.4", "1.5"), *([float(f"1.{n}"), 100.0 * n, 90.0 * n] for n in range(1, 6)))
    assert M._figures(rows) == [1, 2]


# ---------------------------------------------------------------- tables that are not written
def test_words_typed_by_eye_stand_where_the_page_prints_them(tmp_path, monkeypatch):
    path = tmp_path / "f.pdf"
    doc = fitz.open()
    doc.new_page().insert_text((50, 60), "Kar veya zarar tablosu")
    doc.save(path)
    frame = dict(page=1, box=[40, 90, 500, 130], high=6, left=50, columns=[300, 400], rows=[[100, "Faiz Gelirleri", "1.234", "-"], [112, "Faiz Giderleri", "(56)", "7"]])
    monkeypatch.setattr(W, "typed_tables", lambda name: {1: [frame]} if name == "FIBA_2020Q1_u" else {})
    assert W.write_words(path, "FIBA_2020Q1_u")
    with fitz.open(path) as doc:
        at = {w[4]: w for w in doc[0].get_text("words")}
    assert {"Gelirleri", "1.234", "-", "(56)", "7"} <= at.keys()
    assert abs(at["1.234"][2] - 300) < 1.5 and abs(at["7"][2] - 400) < 1.5 and abs(at["(56)"][3] - at["7"][3]) < 1
    assert W.write_words(path, "FIBA_2020Q2_u") == {}


def test_typed_tables_have_a_figure_or_a_gap_for_every_column():
    for name in json.loads(W.TYPED.read_text(encoding="utf-8")):
        for tables in W.typed_tables(name).values():
            for t in tables:
                assert t["box"][0] < t["box"][2] and t["columns"] == sorted(t["columns"])
                assert all(len(row) - 2 <= len(t["columns"]) for row in t["rows"]), name


def test_look_alikes_are_settled_by_their_neighbours():
    def word(text):
        return [W.Letter(10 * n, 0, 10 * n + 8, 20 if c not in ".," else 3, c, 1.0) for n, c in enumerate(text)]

    assert W._spelled(word("1O5.2o7"), 20) == "105.207"
    assert W._spelled(word("KREDlLER"), 20) != "KRED1LER"


def test_a_font_without_names_gets_them_back(tmp_path):
    path = tmp_path / "t.pdf"
    doc = fitz.open()
    doc.new_page().insert_text((50, 60), "Bilanço")
    doc.save(path)
    before = path.read_bytes()
    assert coded_fonts.name_characters(path) == 0 and path.read_bytes() == before  # a sound file is not touched
    assert "".join(coded_fonts._MICROSOFT[ord(c)] for c in "%LODQ") == "Bilan"


# ---------------------------------------------------------------- where the reports come from
def test_copies_are_the_banks_own_reports():
    assert len(COPIES) > 40 and all(p >= FIRST_PERIOD for _, p, _ in COPIES)
    assert all(url.startswith("https://") and url.split("#")[0].endswith((".zip", ".pdf")) for url in COPIES.values())


def test_a_table_can_be_looked_at_beside_its_page(tmp_path):
    """`--show`: the PDFs in R2 can only be opened from a run, so the run prints the page and what it read."""
    from scripts.graduations import build_note_dataset as B

    pdf, doc = tmp_path / "x.pdf", fitz.open()
    doc.new_page().insert_text((50, 100), "I. KAR PAYI GELIRLERI 4.835.660 926.892")
    doc.save(pdf)
    i = next(n for n, t in enumerate(B.load_catalogue()) if t["id"] == "stmt-income")
    x = {"results": {i: {"page": 1, "cells": {(0, 2): 4835660.0, (0, 3): 926892.0}, "labels": {0: "I. KAR PAYI GELIRLERI"}}}}
    lines = B.page_beside(pdf, x, "stmt-income")
    assert "I. KAR PAYI GELIRLERI 4.835.660 926.892" in lines and lines[-1] == "0 I. KAR PAYI GELIRLERI | 2: 4,835,660, 3: 926,892"
    assert B.page_beside(pdf, x, "stmt-cash") == ["stmt-cash: not read (None)"]


def test_what_a_new_bank_does_not_print_is_no_fault_of_the_reader(tmp_path, monkeypatch):
    """HAYATK's first reports of 2023: three times fewer tables than today's, and no prior period to print."""
    few = {"results": {i: result([[a, b, None, None] for a, b, *_ in FIGURES]) for i in range(5)}}
    old = whole("2020Q1", bank="AAA")
    later = [whole(f"202{y}Q{q}", bank="NEWBK") for y in (4, 5) for q in (1, 2, 3)]
    got = stored(tmp_path, old, *later, whole("2023Q3", bank="NEWBK") | few)
    first = next(f for f in got["filings"] if f["period"] == "2023Q3")
    assert first["state"] == "check" and ["stmt-cash", "prior"] in first["missing"] and first["usual_tables"] == first["tables"] == 5
    monkeypatch.setattr(S, "NOT_PRINTED", {("NEWBK", "2023Q3"): {tuple(m) for m in first["missing"]}})
    assert next(f for f in S.status(tmp_path / "d.db")["filings"] if f["period"] == "2023Q3")["state"] == "clean"


NOTE = len(MAIN)  # a note of the layout after the main statements
WITH_NOTE = [*MAIN, table(id="form-64", name="Özkaynaklar"), table(id="form-64-onceki", name="Özkaynaklar", period="onceki", twin=NOTE)]


def noted(period, *more, bank="AKBNK", **fields):
    """A report whose main statements are whole, with the notes of `more` read."""
    x = whole(period, bank=bank)
    for i in more:
        x["results"][i], x["status"][i] = result(), "A"
        x["verdicts"] |= {(i, *k): ("proven", {"down"}, set()) for k in x["results"][i]["cells"]}
    return x | fields


def test_a_note_that_is_not_read_is_printed_expected_or_not_given(tmp_path):
    """173 reports had no own funds in the dataset and nothing said so: a table that is not read leaves no doubt behind."""
    year = [noted(f"2025Q{q}", NOTE) for q in (1, 2, 3, 4)]
    between = noted("2024Q3")  # Q1 of 2024 and of 2025 have the note: this one should
    seen = noted("2024Q4", unread={NOTE: ("printed", 42, 0.8)})
    db = tmp_path / "d.db"
    D.write_sqlite(db, WITH_NOTE, [noted("2024Q1", NOTE), between, seen, *year])
    got = S.status(db)
    of = {f["period"]: f for f in got["filings"]}
    assert (of["2024Q3"]["lost_tables"], of["2024Q3"]["unread_tables"]) == ([["form-64", None]], []) and of["2024Q3"]["state"] == "clean"
    assert (of["2024Q4"]["lost_tables"], of["2024Q4"]["unread_tables"]) == ([], [["form-64", 42]]) and of["2024Q4"]["state"] == "doubts"
    assert not of["2025Q4"]["lost_tables"] and not of["2025Q4"]["unread_tables"] and got["tables"]["form-64"] == "Özkaynaklar"
    lines = S.summary(got)
    assert "note printed and not read: form-64 Özkaynaklar (1): AKBNK 1: 2024Q4 u p.42" in lines
    assert "note expected and not found: form-64 Özkaynaklar (1): AKBNK 1: 2024Q3 u" in lines


def test_a_note_every_other_bank_gives_and_one_never_does_is_named_by_bank(tmp_path):
    banks = [noted("2025Q4", NOTE, bank=f"BNK{n}{x}") for n in range(5) for x in "AB"]
    db = tmp_path / "d.db"
    D.write_sqlite(db, WITH_NOTE, [*banks, noted("2025Q4", bank="ALONE")])
    got = S.status(db)
    assert got["never_read"] == [dict(bank="ALONE", table="form-64", reports=1, first="2025Q4", last="2025Q4")]
    assert not any(f["lost_tables"] for f in got["filings"])


def test_a_note_in_the_banks_own_columns_is_held(tmp_path):
    own = dict(page=61, context="Özkaynaklar: bankanın kendi sütunları", table=NOTE, columns=[dict(label="TP"), dict(label="YP")],
               rows=[dict(label="satır", values=[7.0, 0.0]), dict(label="toplam", values=[7.0, 9.0])])  # fmt: skip
    x = noted("2025Q3", other=[own], unread={NOTE: ("own columns", 61, 1.0)})
    db = tmp_path / "d.db"
    D.write_sqlite(db, WITH_NOTE, [noted("2025Q1", NOTE), x, noted("2026Q1", NOTE)])
    got = S.status(db)
    assert [(f["lost_tables"], f["unread_tables"], f["state"]) for f in got["filings"]] == [([], [], "clean")] * 3
    con = sqlite3.connect(db)
    assert con.execute("SELECT DISTINCT table_id, source_page FROM report_other_figures").fetchall() == [("form-64", 61)]
    assert ["form-64", "own", 61, 3, 0, 0, 0, 0] in S.table_lists(db, got)["AKBNK"]["reports"]["2025Q3 unconsolidated"]
    both = tmp_path / "both.db"
    D.merge(both, [db])
    assert sqlite3.connect(both).execute("SELECT table_id, state, source_page FROM report_tables_unread").fetchall() == [("form-64", "own columns", 61)]


def test_every_table_of_a_report_is_listed_with_its_state(tmp_path):
    x = noted("2025Q4", NOTE, NOTE + 1, unread={})
    x["verdicts"] |= {(0, 0, 1): ("doubtful", set(), {"down"}), (1, 0, 1): ("read", {"eye"}, set()), (2, 0, 1): ("read", set(), set())}
    y = noted("2025Q2", unread={NOTE: ("printed", 42, 0.7)})
    db = tmp_path / "d.db"
    D.write_sqlite(db, WITH_NOTE, [noted("2025Q1", NOTE), noted("2025Q3", unread={NOTE: ("similar", 55, 0.9)}), y, x, noted("2026Q1", NOTE)])
    lists = S.table_lists(db, S.status(db))
    assert list(lists) == ["AKBNK"] and json.loads(json.dumps(lists["AKBNK"]))["schema"] == "report-tables-1"
    reports = lists["AKBNK"]["reports"]
    state = {t[0]: t[1] for t in reports["2025Q4 unconsolidated"]}
    assert [state[t] for t in ("stmt-assets", "stmt-liabilities", "stmt-income", "stmt-cash", "form-64")] == ["doubtful", "hand", "read", "verified", "verified"]
    assert reports["2025Q4 unconsolidated"][0][3:] == [16, 15, 1, 0, 0]
    assert ["form-64", "unread", 42, 0, 0, 0, 0, 0] in reports["2025Q2 unconsolidated"]
    assert ["form-64", "expected", 55, 0, 0, 0, 0, 0] in reports["2025Q3 unconsolidated"]
    at = [t[0] for t in reports["2025Q4 unconsolidated"]]
    assert at.index("form-64-onceki") == at.index("form-64") + 1
    assert lists["AKBNK"]["tables"]["form-64-onceki"][0] == "Özkaynaklar (önceki dönem)"


def test_a_row_of_a_note_set_by_law_that_was_not_read_is_named(tmp_path, monkeypatch):
    """TAKAS 2026Q3 had 78 of the 103 rows of its own funds, without the total, and every figure it had was proven."""
    monkeypatch.setattr(S, "USUAL_ROW", 0.6)
    monkeypatch.setattr(S, "BY_LAW", ("form-64",))
    short = noted("2025Q3", NOTE)
    for part in (short["results"][NOTE]["cells"], short["results"][NOTE]["source"]):
        for k in [k for k in part if k[0] == 1]:
            del part[k]
    short["verdicts"] = {k: v for k, v in short["verdicts"].items() if k[:2] != (NOTE, 1)}
    db = tmp_path / "d.db"
    D.write_sqlite(db, WITH_NOTE, [noted("2025Q1", NOTE), noted("2025Q2", NOTE), short, noted("2025Q4", NOTE)])
    got = S.status(db)
    name = WITH_NOTE[NOTE]["rows"][1][1]
    assert [(f["state"], f["lost"], f["lost_rows"]) for f in got["filings"]] == [("clean", [], []), ("clean", [], []), ("doubts", [], [["form-64", name]]), ("clean", [], [])]
    entry = next(t for t in S.table_lists(db, got)["AKBNK"]["reports"]["2025Q3 unconsolidated"] if t[0] == "form-64")
    assert entry[1] == "partial" and entry[7] == 1
    lines = S.summary(got)
    assert "rows of notes set by law not read: 1 in 1 reports" in lines and any(x.startswith("row of a note not read: AKBNK 2025Q3") and name in x for x in lines)


def test_the_periods_a_bank_does_not_print_are_statements_the_status_asks_for():
    assert all(absent <= set(S.STATEMENTS) and period >= FIRST_PERIOD for (_, period), absent in S.NOT_PRINTED.items())


# ---------------------------------------------------------------- one run beside the one before it
def test_a_new_run_says_what_it_reads_otherwise(tmp_path):
    cells = result()["cells"]
    (sign, mark, gone, moved), free = sorted(k for k, v in cells.items() if v)[:4], (99, 1)

    def run(name, change, *periods):
        filings = [whole(p) for p in periods]
        first = filings[0]["results"][0]
        change(first["cells"])
        filings[0]["verdicts"][0, *free] = ("read", set(), set())
        first["source"][free] = first["source"][moved]
        D.write_sqlite(tmp_path / name, MAIN, filings, [])
        return tmp_path / name

    def otherwise(c):
        c[sign], c[mark] = -c[sign], c[mark] * 1000
        del c[gone]
        c[free] = c.pop(moved)

    old, new = run("old.db", lambda c: None, "2026Q3", "2026Q2"), run("new.db", otherwise, "2026Q3", "2026Q1")
    x = C.compare(old, new)
    assert x["both"] == 1 and [k[1] for k in x["gone"]] == ["2026Q2"] and [k[1] for k in x["added"]] == ["2026Q1"]
    n = x["counts"]
    assert (n["sign"], n["thousands mark"], n["left the cell"], n["came to the cell"]) == (1, 1, 2, 1)
    assert (n["printed: sign"], n["printed: thousands mark"], n["printed: no longer read"], n["printed: read for the first time"]) == (1, 1, 1, 0)
    lines = C.report(x)
    assert lines[1].endswith("1 sign, 1 thousands mark, 1 no longer read, 0 read for the first time, on 1 pages")
    assert sum("stmt-assets row" in line for line in lines) == 5
    same = C.compare(old, old)
    assert same["filings"] == same["pages"] == 0 and len(C.report(same)) == 3


def test_a_note_that_lost_its_figures_and_a_row_missing_between_two_quarters_are_named(tmp_path):
    note = [{**MAIN[0], "id": "form-99"}, *MAIN[1:]]
    rows = sorted({no for (no, _), v in result()["cells"].items() if v})

    def run(name, change, *periods):
        filings = [whole(p) for p in periods]
        change(filings[1]["results"][0]["cells"])
        D.write_sqlite(tmp_path / name, note, filings, [])
        return tmp_path / name

    def without(c):
        for k in [k for k in c if k[0] in rows[:2]]:
            del c[k]

    quarters = "2025Q4", "2026Q1", "2026Q2"
    old, new = run("old.db", lambda c: None, *quarters), run("new.db", without, *quarters)
    lost = [line for line in C.report(C.compare(old, new)) if line.startswith("lost from a note")]
    assert len(lost) == 1 and "2026Q1" in lost[0] and "form-99" in lost[0]
    assert C.gaps(old)[0].endswith(": 0 in 0 tables")
    assert C.gaps(new)[1].endswith(f"rows {rows[0]}, {rows[1]}")


    def half(c):  # the prior year's column
        for k in [k for k in c if k[1] == 3]:
            del c[k]

    assert C.column_gaps(old) == ["columns filled in the two nearest reports and empty here: in 0 tables"]
    assert C.column_gaps(run("half.db", half, *quarters))[1].endswith("2026Q1 unconsolidated form-99: column 3")
    assert C.own_columns(old)[0].startswith("tables kept in the bank's own columns: 0")


def test_another_name_of_a_statement_row():
    assert M._name("5.1 Kredi Müşterilerinin Fonu") == M._name("5.1.Müstakrizlerin Fonları")  # ICBCT 2026Q3


def test_the_ratio_does_not_stay_in_the_row_of_its_heading():
    """ "Kaldıraç oranı" over "15 Kaldıraç oranı (%)": one report in ten had the leverage ratio in the heading's row."""
    from src.audit_reports.note_table_dataset import _heading_of_the_same_name

    T = [{"rows": [(1, "Toplam risk tutarı"), (2, "Kaldıraç oranı"), (3, "Kaldıraç oranı")]}]
    alone = {"cells": {(1, 1): 9.0, (2, 1): 14.89}, "source": {(1, 1): (5, 1), (2, 1): (5, 2)}, "labels": {2: "15 Kaldıraç oranı (%)"}}
    both = {"cells": {(2, 1): 0.0, (3, 1): 5.32}, "source": {(2, 1): (5, 1), (3, 1): (5, 2)}, "labels": {2: "Kaldıraç oranı", 3: "15 Kaldıraç"}}
    for r, cells, label in ((alone, {(1, 1): 9.0, (3, 1): 14.89}, "15 Kaldıraç oranı (%)"), (both, {(3, 1): 5.32}, "15 Kaldıraç")):
        _heading_of_the_same_name(T, {0: r})
        assert r["cells"] == cells and r["source"].keys() == cells.keys() and r["labels"] == {3: label}
