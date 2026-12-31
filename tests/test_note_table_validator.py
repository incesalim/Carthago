"""The verdict behind every figure of the statement and footnote dataset.

A small PDF is drawn here and read back, so the page check runs on real words
at real places. What these pin: a figure is `proven` only when a sum (or another
table, or another report) confirms it AND its row, column and period are named;
sums alone never prove, because two swapped columns keep every total; a figure
the page does not print is `doubtful`; percentages are never scaled; what is
stored is thousand TL whatever the report prints; null stays apart from 0.
"""

from __future__ import annotations

import random
import sqlite3

import fitz
import pytest

from src.audit_reports import note_table_dataset as D
from src.audit_reports import note_table_faults as F
from src.audit_reports import note_table_rules as L
from src.audit_reports import note_table_validator as V
from src.audit_reports.note_table_headers import attrs
from src.audit_reports.note_tables import load_catalogue

END = (2025, 12)
NAMES = ["Nakit Krediler", "Gayrinakdi Krediler", "Menkul Kıymetler", "Toplam"]
COLUMNS = ["Cari Dönem TP", "Cari Dönem YP", "Önceki Dönem TP", "Önceki Dönem YP"]
FIGURES = [[4210, 1305, 3127, 916], [2718, 604, 1893, 477], [1536, 248, 1012, 359], [8464, 2157, 6032, 1752]]
RULES = {"t": {"down": [{"total": 3, "parts": [0, 1, 2], "signs": [1, 1, 1]}], "across": []}, "links": []}
AT = (260, 330, 400, 470)


def money(v):
    return f"{v:,}".replace(",", ".") if v else "-"


def draw(path, figures=FIGURES, currencies=("TP", "YP", "TP", "YP")):
    doc = fitz.open()
    page = doc.new_page()

    def right(x, y, text):
        page.insert_text((x - fitz.get_text_length(text, "helv", 9), y), text, fontname="helv", fontsize=9)

    page.insert_text((50, 80), "Kredilere iliskin bilgiler", fontname="helv", fontsize=9)
    right(320, 100, "Cari Donem"), right(460, 100, "Onceki Donem")
    for x, text in zip(AT, currencies):
        right(x, 114, text)
    for n, (name, row) in enumerate(zip(("Nakit Krediler", "Gayrinakdi Krediler", "Menkul Kiymetler", "Toplam"), figures)):
        page.insert_text((50, 130 + 14 * n), name, fontname="helv", fontsize=9)
        for x, v in zip(AT, row):
            right(x, 130 + 14 * n, money(v))
    doc.save(path)
    return str(path)


def table(**more):
    at = {i + 1: attrs(t, END) for i, t in enumerate(COLUMNS)}
    return {
        "id": "t", "name": "Kredilere ilişkin bilgiler", "section": "Aktif dipnotları", "period": None, "source": "form",
        "heading": ["Kredilere ilişkin bilgiler"], "at": at, "cols": list(at), "core": list(at),
        "columns": [dict(no=n, label=t, period=at[n]["period"], currency=at[n]["currency"]) for n, t in enumerate(COLUMNS, 1)],
        "rows": list(enumerate(NAMES)), "row_periods": [None] * len(NAMES), "ratios": {"columns": set(), "rows": set()},
        "sums": {"rows": True, "columns": True}, **more,
    }


def result(figures=FIGURES):
    cells = {(no, c): float(v) for no, row in enumerate(figures) for c, v in enumerate(row, 1) if v is not None}
    return dict(
        cells=cells, source={k: (1, k[0]) for k in cells}, labels=dict(enumerate(NAMES)), extra=[], used=set(),
        page=1, how=[], headings={},
    )


def verdicts(pdf, r, B=None, rules=RULES, status="A", reports=None):
    B = B or table()
    printed = {(0, *k): v for k, v in V.print_check(V.page_reader(pdf), B, r, END).items()}
    return {k[1:]: v for k, v in V.judge([B], {0: r}, rules, printed, {0: status}, reports or {}).items()}


@pytest.fixture()
def pdf(tmp_path):
    return draw(tmp_path / "x.pdf")


def test_named_and_summed_figures_are_proven(pdf):
    seen = verdicts(pdf, result())
    assert {v for v, *_ in seen.values()} == {"proven"}
    assert {"down", "row", "column", "period"} <= seen[0, 1][1]


def test_without_a_sum_a_printed_figure_is_only_read(pdf, tmp_path):
    no_rules = {"links": []}
    other = [*FIGURES[:3], [v + 5000 for v in FIGURES[3]]]
    pages = draw(tmp_path / "other.pdf", other)
    assert {v for v, *_ in verdicts(pages, result(other), rules=no_rules).values()} == {"read"}
    assert {v for v, *_ in verdicts(pdf, result(), rules=no_rules).values()} == {"proven"}  # the total adds up


def test_a_wrong_digit_is_doubtful(pdf):
    r = result()
    r["cells"][0, 1] = 4310.0
    assert verdicts(pdf, r)[0, 1][0] == "doubtful"


@pytest.mark.parametrize("order", [(1, 0, 2, 3), (2, 3, 0, 1)])
def test_swapped_columns_keep_every_total_and_are_still_caught(pdf, order):
    """TL read as FC, or the prior period read as the current one: the sums hold, the headings do not."""
    seen = verdicts(pdf, result([[row[n] for n in order] for row in FIGURES]))
    assert all(seen[no, c][0] == "doubtful" for no in range(4) for c in (1, 2))


def test_swapped_rows_are_caught_by_the_row_name(pdf):
    seen = verdicts(pdf, result([FIGURES[1], FIGURES[0], *FIGURES[2:]]))
    assert seen[0, 1][0] == seen[1, 1][0] == "doubtful"


def test_columns_go_under_the_headings_the_page_prints(tmp_path):
    """The bank prints FC before TL; the reader took the form's usual order."""
    pdf = draw(tmp_path / "y.pdf", currencies=("YP", "TP", "YP", "TP"))
    better = V.right_columns(V.page_reader(pdf), table(), result(), END)
    assert better and better["cells"][0, 1] == 1305 and better["cells"][0, 2] == 4210


def test_an_amount_with_decimals_is_doubtful(pdf):
    r = result()
    B = table()
    printed = {(0, *k): (True, True, True, True) for k in r["cells"]}
    r["cells"][0, 1] = 42.1
    assert V.judge([B], {0: r}, RULES, printed, {0: "A"}, {})[0, 0, 1][0] == "doubtful"
    ratio = table(ratios={"columns": {1}, "rows": set()})
    assert "scale" not in V.judge([ratio], {0: r}, {"links": []}, printed, {0: "A"}, {})[0, 0, 1][2]


@pytest.mark.parametrize("kind", F.KINDS)
def test_no_planted_error_is_called_proven(pdf, kind):
    good, B = result(), table()
    for seed in range(5):
        spoiled = F.plant(kind, B, {0: good}, 0, random.Random(seed))
        if not spoiled:
            continue
        seen = verdicts(pdf, spoiled[0], B)
        assert all(seen[k][0] != "proven" for k in F.spoiled(good, spoiled[0]))


def test_rules_are_learned_from_the_reports_and_the_weak_ones_dropped():
    rng = random.Random(3)

    def bank(n, honest=True):
        rows = [[rng.randint(1000, 90000) for _ in COLUMNS] for _ in range(3)]
        total = [sum(c) if honest else sum(c) + 5000 for c in zip(*rows)]
        return dict(bank=f"B{n}", results={0: result([*rows, total])})

    rules = L.learn([table()], [bank(n) for n in range(8)])
    assert any(r["total"] == 3 and sorted(r["parts"]) == [0, 1, 2] for r in rules["t"]["down"])
    left = L.prove(rules, [table()], [bank(n, honest=False)["results"] for n in range(8)])
    assert not left.get("t", {}).get("down")


# ---------------------------------------------------------------- the dataset
def filing(B, r, unit="milyon", **more):
    return dict(
        bank="AKBNK", period="2026Q3", kind="unconsolidated", results={0: r}, status={0: "A"}, printed={}, unit=unit,
        verdicts={(0, *k): ("proven", {"down"}, set()) for k in r["cells"]}, source_file="x.pdf", figures_printed=20, origin="x.pdf",
        other=[dict(page=9, context="Başka tablo", columns=[dict(label="A")], rows=[dict(label="satır", values=[7.0])])], **more,
    )


def test_amounts_are_thousand_tl_ratios_as_printed_and_null_is_not_zero(tmp_path):
    figures = [[4210, 0, 3127, None], *FIGURES[1:]]
    B = table(ratios={"columns": {3}, "rows": set()})
    path = tmp_path / "d.db"
    for _ in range(2):  # writing a filing again replaces it
        D.write_sqlite(path, [B], [filing(B, result(figures))])
    con = sqlite3.connect(path)
    got = dict(((c, p), (v, a)) for c, p, v, a in con.execute(
        "select column_no, period_type, printed_value, amount_tl_thousand from report_figures where row_no=0"))
    assert got == {(1, "current"): (4210, 4_210_000), (2, "current"): (0, 0), (3, "prior"): (3127, None)}
    assert con.execute("select count(*), sum(printed_value) from report_other_figures").fetchone() == (1, 7)
    assert con.execute("select count(*) from report_figures_named").fetchone()[0] == 15


def test_summary_counts_the_later_reports_agreement(tmp_path):
    x = filing(table(), result())
    x["verdicts"][0, 0, 1] = ("proven", {"report"}, set())
    x["verdicts"][0, 0, 2] = ("read", set(), {"report"})
    D.write_sqlite(tmp_path / "d.db", [table()], [x])
    (line,) = D.summary(tmp_path / "d.db")
    assert "1 filings" in line and "later report agrees on 50.0% of 2" in line


def test_an_unknown_unit_gives_no_amount(tmp_path):
    D.write_sqlite(tmp_path / "d.db", [table()], [filing(table(), result(), unit=None)])
    con = sqlite3.connect(tmp_path / "d.db")
    assert con.execute("select count(amount_tl_thousand), count(printed_value) from report_figures").fetchone() == (0, 16)


def test_workbook_marks_what_is_not_proven(tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    x = filing(table(), result())
    x["verdicts"][0, 0, 1] = ("doubtful", set(), {"print"})
    D.write_excel(tmp_path / "x.xlsx", [table()], x)
    book = openpyxl.load_workbook(tmp_path / "x.xlsx")
    sheet = book[book.sheetnames[1]]
    assert sheet["B5"].value == 4_210_000 and sheet["B5"].fill.fgColor.rgb.endswith("F6C7C3")
    assert sheet["C5"].fill.fill_type is None and book.sheetnames[-1] == "Diğer tablolar"


def test_a_bare_outline_number_falls_back_to_the_form():
    assert D.printed_row("IV. İHRAÇ EDİLEN MENKUL KIYMETLER (Net)", "IV. (Net)").startswith("IV. İHRAÇ")
    assert D.printed_row("I. MEVDUAT", "I. TOPLANAN FONLAR (5.2.1.)") == "I. TOPLANAN FONLAR (5.2.1.)"


def test_column_names_carry_no_dates_of_one_filing():
    dated = [D.column_title(c) for B in load_catalogue() for c in B["columns"]]
    assert all(dated) and not [t for t in dated if "20" in t and any(y in t for y in ("2024", "2025", "2026"))]


def test_committed_rules_name_known_tables_and_rows():
    T = {B["id"]: B for B in load_catalogue()}
    rules = L.load_rules()
    assert len(rules["links"]) > 300
    for name, r in rules.items():
        if name == "links":
            continue
        rows = {no for no, _ in T[name]["rows"]}
        assert all({x["total"], *x["parts"]} <= rows for x in r.get("down", ()))
        assert all({x["total"], *x["parts"]} <= set(T[name]["cols"]) for x in r.get("across", ()))


def test_a_report_that_cannot_be_read_does_not_stop_the_run(tmp_path, capsys):
    from scripts.graduations import build_note_dataset as B

    lost = B.read_one(((tmp_path / "none.db", tmp_path / "none.pdf"), "AKBNK", "2026Q3", "unconsolidated", None))
    assert "failed" in lost
    assert B.finish([lost, filing(table(), result())], [table()], RULES, tmp_path, excel=False) == 1
    assert "FAILED" in capsys.readouterr().out


# ---------------------------------------------------------------- periods, totals and repeats
def words(text):
    """A printed line as the page reader gives it: (left, right, word) from left to right."""
    return [(10.0 * n, 10.0 * n + 8, w) for n, w in enumerate(text.split())]


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("Cari Dönem Önceki Dönem", ["cari", "onceki"]),
        ("Özel cari hesap ve katılma", []),  # a kind of deposit, not a period
        ("Cari Dönem Vadesiz Geçmiş Dönem Dönem Net", ["cari"]),  # equity columns after the period
        ("01.01.2025 - 31.12.2025 01.01.2024 - 31.12.2024", ["cari", "onceki"]),  # a span is named by its end
        ("31 Aralık 2025 31Aralık 2024", ["cari", "onceki"]),
        ("2025 2024", ["cari", "onceki"]),  # the days stand on the line above
        ("31 Aralık 2025 tarihinde sona eren hesap dönemine ait", []),  # the title over every page
        ("1 Merkezi yönetimlerden 20.258 1.024", []),
    ],
)
def test_periods_named_by_a_heading_line(line, expected):
    assert V._period_marks(words(line), END) == expected


def test_a_total_that_equals_the_rows_above_it_confirms_them_even_with_a_row_the_form_lacks():
    r = result([[4210], [2718], [1536], [9464]])
    r["source"] = {(0, 1): (1, 0), (1, 1): (1, 1), (2, 1): (1, 2), (3, 1): (1, 4)}
    assert list(V.own_totals(r)) == []
    r["extra"] = [{"page": 1, "line": 3, "label": "Diğer", "values": {1: 1000.0}}]
    assert {k for keys in V.own_totals(r) for k in keys} == {(0, 1), (1, 1), (2, 1), (3, 1)}


def test_a_figure_two_tables_print_for_the_same_thing_and_period_is_confirmed():
    a, b = table(), table(id="u", name="Başka bir tablo")
    ra, rb = result(), result()
    rb["source"] = {k: (2, k[1]) for k in rb["cells"]}
    both = set(V.printed_twice([a, b], {0: ra, 1: rb}))
    assert (0, 0, 1) in both and (1, 0, 1) in both
    assert (0, 0, 4) not in both  # 916: three digits meet by chance
    rb["cells"] = {(no, {1: 3, 3: 1, 2: 4, 4: 2}[c]): v for (no, c), v in rb["cells"].items()}
    rb["source"] = {k: (2, k[1]) for k in rb["cells"]}
    assert (0, 0, 1) not in set(V.printed_twice([a, b], {0: ra, 1: rb}))  # the other period


def test_a_date_before_the_first_column_and_a_narrow_column_elsewhere_do_not_shift_the_headings():
    line = [(80.0, 95.0, "31"), (96.0, 118.0, "2025"), (166.0, 169.0, "1"), (203.0, 207.0, "2"), (215.0, 219.0, "3")]
    assert V._over_columns(line, [160.0, 200.0, 208.0]) == [[], [], [0], [1], [2]]
    # GARAN 2026Q3: the last two columns stand 42 apart, the others 60 to 70; "3 Aya Kadar" stays one phrase
    line = [(248.0, 252.0, "3"), (255.0, 267.0, "Aya"), (270.0, 292.0, "Kadar"), (315.0, 319.0, "6"), (322.0, 334.0, "Aya")]
    assert V._over_columns(line, [170.0, 219.0, 290.0, 351.0, 410.0, 467.0, 509.0]) == [[2], [2], [2], [3], [3]]


CLASSES = ["Kurumsal alacaklar", "Tahsili gecikmiş alacaklar", "Menkul kıymetler", "Hisse senedi yatırımları", "Diğer alacaklar"]


def risk_classes(tmp_path, headings, rows):
    """A page with one figure column per heading, and the table read from it in the form's order."""
    path, doc = str(tmp_path / "classes.pdf"), fitz.open()
    page = doc.new_page(width=700)
    at = [200 + 80 * n for n in range(len(headings))]
    for x, heading in zip(at, headings):
        for k, word in enumerate(heading.split()):
            page.insert_text((x - fitz.get_text_length(word, "helv", 8), 100 + 10 * k), word, fontname="helv", fontsize=8)
    for n, row in enumerate(rows):
        page.insert_text((50, 140 + 14 * n), f"Sektor {'ABCDEF'[n]}", fontname="helv", fontsize=8)
        for x, v in zip(at, row):
            page.insert_text((x - fitz.get_text_length(money(v), "helv", 8), 140 + 14 * n), money(v), fontname="helv", fontsize=8)
    doc.save(path)
    form = {i: attrs(t, END) for i, t in enumerate(CLASSES, 1)}
    B = table(
        at=form, cols=list(form), core=list(form), row_periods=[None] * len(rows), period="cari",
        columns=[dict(no=n, label=t, period=None, currency=None) for n, t in enumerate(CLASSES, 1)],
        rows=[(n, f"Sektor {'ABCDEF'[n]}") for n in range(len(rows))],
    )
    cells = {(n, c): float(v) for n, row in enumerate(rows) for c, v in enumerate(row[: len(CLASSES)], 1)}
    r = result() | {"cells": cells, "source": {k: (1, k[0]) for k in cells}, "labels": dict(B["rows"])}
    return V.right_columns(V.page_reader(path), B, r, END)


def test_two_columns_printed_the_other_way_round_beside_a_column_of_dashes(tmp_path):
    """TEB prints "Diğer alacaklar" before "Hisse senedi yatırımları"."""
    rows = [[4210, 1305, 0, 977, 3127], [2718, 604, 0, 451, 1893], [1536, 248, 0, 333, 1012]]
    better = risk_classes(tmp_path, ["Kurumsal alacaklar", "Tahsili gecikmis alacaklar", "Menkul kiymetler", "Diger alacaklar", "Hisse senedi yatirimlari"], rows)
    assert better and [better["cells"][0, c] for c in (1, 2, 3, 4, 5)] == [4210, 1305, 0, 3127, 977]


def test_nothing_moves_when_the_page_does_not_name_the_new_place(tmp_path):
    rows = [[4210, 1305, 88, 977, 3127], [2718, 604, 77, 451, 1893], [1536, 248, 66, 333, 1012]]
    assert risk_classes(tmp_path, ["Nakdi", "Nakdi", "Nakdi", "Nakdi", "Nakdi"], rows) is None


# ---------------------------------------------------------------- a run in parts
def test_a_bank_is_read_in_one_part_and_the_parts_carry_equal_work():
    from collections import Counter

    from scripts.graduations import build_note_dataset as B

    filings = Counter({"AKBNK": 38, "TEB": 38, "ING": 38, "ENPARA": 5, "TAKAS": 19, "ATBANK": 19})
    parts = [B.shard(filings, n, 3) for n in range(3)]
    assert sorted(b for p in parts for b in p) == sorted(filings)
    assert sorted(sum(filings[b] for b in p) for p in parts) == [43, 57, 57]
    assert B.shard(filings, 0, 1) == set(filings) and B.shard(Counter({"TEB": 1}), 1, 2) == set()


def test_the_parts_of_a_run_become_one_dataset_and_leave_r2(tmp_path, monkeypatch):
    from scripts.graduations import publish_note_dataset as P

    store = {}
    monkeypatch.setattr(P.r2_storage, "upload_file", lambda path, key, content_type: store.update({key: path.read_bytes()}))
    monkeypatch.setattr(P.r2_storage, "download_to", lambda key, dest: dest.write_bytes(store[key]))
    monkeypatch.setattr(P.r2_storage, "delete", store.pop)
    for n, bank in enumerate(("AKBNK", "TEB")):
        out = tmp_path / str(n)
        (out / "excel" / "2026Q3").mkdir(parents=True)
        (out / "excel" / "2026Q3" / f"{bank}.xlsx").write_bytes(b"book")
        D.write_sqlite(out / P.DATABASE, [table()], [filing(table(), result()) | {"bank": bank}])
        P.put_part(out, "x", n)
    assert len(store) == 4
    P.merge(tmp_path / "whole", "x", 2)
    assert sorted(store) == ["x/bank_report_tables.db.gz", "x/excel-2026.zip"]
    con = sqlite3.connect(tmp_path / "whole" / P.DATABASE)
    assert con.execute("select bank_ticker, count(*) from report_figures_named group by 1").fetchall() == [("AKBNK", 16), ("TEB", 16)]

    other = tmp_path / "other.db"
    D.write_sqlite(other, [table(id="u")], [filing(table(), result()) | {"bank": "ING"}])
    with pytest.raises(ValueError, match="another layout"):
        D.merge(tmp_path / "bad.db", [tmp_path / "0" / P.DATABASE, other])
