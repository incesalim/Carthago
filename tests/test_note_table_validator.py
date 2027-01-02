"""The verdict behind every figure of the statement and footnote dataset.

A small PDF is drawn here and read back, so the page check runs on real words
at real places. What these pin: a figure is `proven` only when a sum (or another
table, or another report) confirms it AND its row, column and period are named;
sums alone never prove, because two swapped columns keep every total; a figure
the page does not print is `doubtful`; percentages are never scaled; what is
stored is thousand TL whatever the report prints; null stays apart from 0.
"""

from __future__ import annotations

import io
import random
import sqlite3
import zipfile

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


def test_small_figures_of_the_next_row_do_not_move_a_row(tmp_path):
    """HSBC lists employer before employee; "3" stands in both rows, and both were called misread."""
    names = ["Nakit Krediler", "Gayrinakdi Krediler Personel", "Gayrinakdi Krediler Diger", "Toplam"]
    printed = [[44, 32, 21, 17], [4, 3, 6, 5], [3, 2, 5, 9], [51, 37, 32, 31]]  # the page prints rows 2 and 1 of the form
    doc = fitz.open()
    page = doc.new_page()
    write = lambda x, y, t: page.insert_text((x - fitz.get_text_length(t, "helv", 9), y), t, fontname="helv", fontsize=9)
    page.insert_text((50, 80), "Kredilere iliskin bilgiler", fontname="helv", fontsize=9)
    write(320, 100, "Cari Donem"), write(460, 100, "Onceki Donem")
    for x, t in zip(AT, ("TP", "YP", "TP", "YP")):
        write(x, 114, t)
    for n, (name, row) in enumerate(zip([names[i] for i in (0, 2, 1, 3)], printed)):
        page.insert_text((50, 130 + 14 * n), name, fontname="helv", fontsize=9)
        for x, v in zip(AT, row):
            write(x, 130 + 14 * n, str(v))
    doc.save(tmp_path / "s.pdf")
    B = table(rows=list(enumerate(names)))
    r = {**result([printed[i] for i in (0, 2, 1, 3)]), "labels": dict(enumerate(names))}
    seen = V.print_check(V.page_reader(str(tmp_path / "s.pdf")), B, r, END)
    assert all(z[0] and z[2] is not False for z in seen.values())


def test_a_column_is_found_by_figures_printed_twice_in_their_rows(tmp_path):
    """PASHA's consumer loans: "9   9   12   12" in every row, so no figure stood alone to place its column."""
    figures = [[9, 9, 12, 12], [4, 4, 5, 5], [0, 0, 0, 0], [13, 13, 17, 17]]
    pdf = draw(tmp_path / "e.pdf", figures)
    both = table()
    B = table(columns=both["columns"][:2], cols=[1, 2], core=[1, 2], at={c: both["at"][c] for c in (1, 2)})
    seen = V.print_check(V.page_reader(pdf), B, result([row[:2] for row in figures]), END)
    assert all(z[0] for z in seen.values())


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


def test_dates_printed_close_together_go_to_one_column_each():
    """AKBNK 2026Q2: three points between two dates, each a little left of its figures."""
    line = [(331, 386, "(01/01-30/06/2026)"), (389, 444, "(01/04-30/06/2026)"), (452, 507, "(01/01-30/06/2025)"), (514, 570, "(01/04-30/06/2025)")]
    assert V._over_columns(line, [375, 434, 497, 560]) == [[0], [1], [2], [3]]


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
        ("30 Haziran 2024 hesap dönemine ait konsolide finansal rapor", []),  # the same title (SKBNK)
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


def test_a_column_of_dashes_without_a_known_name_does_not_stop_the_repair(tmp_path):
    """KLNMA form-24: the bank's own name for a column it never uses kept two swapped columns where they were."""
    rows = [[4210, 1305, 0, 977, 3127], [2718, 604, 0, 451, 1893], [1536, 248, 0, 333, 1012]]
    better = risk_classes(tmp_path, ["Kurumsal alacaklar", "Tahsili gecikmis alacaklar", "Nakdi", "Diger alacaklar", "Hisse senedi yatirimlari"], rows)
    assert better and [better["cells"][0, c] for c in (1, 2, 4, 5)] == [4210, 1305, 3127, 977]


def test_nothing_moves_when_the_page_does_not_name_the_new_place(tmp_path):
    rows = [[4210, 1305, 88, 977, 3127], [2718, 604, 77, 451, 1893], [1536, 248, 66, 333, 1012]]
    assert risk_classes(tmp_path, ["Nakdi", "Nakdi", "Nakdi", "Nakdi", "Nakdi"], rows) is None


def two_blocks(tmp_path, below, read_from=2):
    """One table with the headings over the current period only; the prior rows were read from another column on."""
    path, doc = str(tmp_path / "blocks.pdf"), fitz.open()
    page, at = doc.new_page(width=700), [200 + 80 * n for n in range(len(CLASSES))]
    above = [[4210, 1305, 88, 977, 3127], [2718, 604, 77, 451, 1893], [1536, 248, 66, 333, 1012]]
    for x, heading in zip(at, CLASSES):
        for k, word in enumerate(heading.replace("ş", "s").replace("ı", "i").replace("ğ", "g").split()):
            page.insert_text((x - fitz.get_text_length(word, "helv", 8), 100 + 10 * k), word, fontname="helv", fontsize=8)
    for n, row in enumerate(above + below):
        y = 140 + 14 * n + 20 * (n >= len(above))
        page.insert_text((50, y), f"Sektor {'ABC'[n % 3]}", fontname="helv", fontsize=8)
        for x, v in zip(at, row):
            page.insert_text((x - fitz.get_text_length(money(v), "helv", 8), y), money(v), fontname="helv", fontsize=8)
    doc.save(path)
    form = {i: attrs(t, END) for i, t in enumerate(CLASSES, 1)}
    B = table(
        at=form, cols=list(form), core=list(form), row_periods=["cari"] * 3 + ["onceki"] * 3, period=None,
        columns=[dict(no=n, label=t, period=None, currency=None) for n, t in enumerate(CLASSES, 1)],
        rows=[(n, f"Sektor {'ABC'[n % 3]}") for n in range(6)],
    )
    cells = {(n, c): float(v) for n, row in enumerate(above) for c, v in enumerate(row, 1)}
    cells |= {(n, c + read_from - 1): float(v) for n, row in enumerate(below, 3) for c, v in enumerate(row, 1) if v}
    r = result() | {"cells": cells, "source": {k: (1, k[0]) for k in cells}, "labels": dict(B["rows"])}
    return V.right_block(V.page_reader(path), B, r, END)


def test_the_second_block_goes_under_the_headings_of_the_first(tmp_path):
    """HALKB prints both periods one under the other with one set of headings; the prior block was one column off."""
    below = [[3105, 0, 71, 0, 0], [2016, 0, 62, 0, 0], [1207, 0, 53, 0, 0]]
    better = two_blocks(tmp_path, below)
    assert better and [better["cells"].get((3, c)) for c in (1, 2, 3, 4, 5)] == [3105, None, 71, None, None]
    assert [better["cells"][0, c] for c in (1, 2, 3, 4, 5)] == [4210, 1305, 88, 977, 3127]


def test_a_second_block_in_its_place_stays(tmp_path):
    assert two_blocks(tmp_path, [[3105, 0, 71, 0, 0], [2016, 0, 62, 0, 0], [1207, 0, 53, 0, 0]], read_from=1) is None


# ---------------------------------------------------------------- a run in parts
def test_reading_goes_on_after_the_processes_are_replaced(tmp_path):
    """The first full run stopped for ever at the 33rd report: four processes had each read their eight."""
    from scripts.graduations import build_note_dataset as B

    jobs = [((tmp_path / "none.db", tmp_path / "none.pdf"), f"B{n}", "2026Q3", "unconsolidated", None) for n in range(5)]
    assert [x["bank"] for x in B.read_all(jobs, workers=1, each=2)] == ["B0", "B1", "B2", "B3", "B4"]


def test_a_bank_is_read_in_one_part_and_the_parts_carry_equal_work():
    from collections import Counter

    from scripts.graduations import build_note_dataset as B

    filings = Counter({"AKBNK": 38, "TEB": 38, "ING": 38, "ENPARA": 5, "TAKAS": 19, "ATBANK": 19})
    parts = [B.shard(filings, n, 3) for n in range(3)]
    assert sorted(b for p in parts for b in p) == sorted(filings)
    assert sorted(sum(filings[b] for b in p) for p in parts) == [43, 57, 57]
    assert B.shard(filings, 0, 1) == set(filings) and B.shard(Counter({"TEB": 1}), 1, 2) == set()


def books(files: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        for name, content in files.items():
            z.writestr(name, content)
    return buffer.getvalue()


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
    assert sorted(store) == ["x/bank_report_tables.db.gz", "x/excel-2026.zip", "x/status.json", "x/tables/AKBNK.json", "x/tables/TEB.json"]
    con = sqlite3.connect(tmp_path / "whole" / P.DATABASE)
    assert con.execute("select bank_ticker, count(*) from report_figures_named group by 1").fetchall() == [("AKBNK", 16), ("TEB", 16)]
    con.close()

    # one bank read again takes its place, with a new report of its own and a table the layout did not have
    def again(name, *periods, layout=(table(), table(id="u"))):
        out, x = tmp_path / name, filing(table(), result([[9, *FIGURES[0][1:]], *FIGURES[1:]])) | {"bank": "TEB"}
        (out / "excel" / "2026Q3").mkdir(parents=True)
        (out / "excel" / "2026Q3" / "TEB_2026Q3_unconsolidated.xlsx").write_bytes(b"new book")
        D.write_sqlite(out / P.DATABASE, list(layout), [x | {"period": p} for p in periods])
        P.put_part(out, "x", 0, update=True)
        P.merge(out, "x", 1, update=True)
        return sqlite3.connect(out / P.DATABASE)

    store["x/excel-2026.zip"] = books({"2026Q3/AKBNK_2026Q3_unconsolidated.xlsx": b"book", "2026Q3/TEB_2026Q3_unconsolidated.xlsx": b"book"})
    con = again("once", "2026Q3", "2026Q2")
    assert con.execute("select bank_ticker, period, count(*) from report_figures group by 1, 2").fetchall() == [("AKBNK", "2026Q3", 16), ("TEB", "2026Q2", 16), ("TEB", "2026Q3", 16)]
    assert con.execute("select bank_ticker, printed_value from report_figures where row_no = 0 and column_no = 1 and period = '2026Q3'").fetchall()[1] == ("TEB", 9.0)
    assert con.execute("select count(*) from report_tables").fetchone() == (2,) and not [k for k in store if "/parts/" in k]
    with zipfile.ZipFile(io.BytesIO(store["x/excel-2026.zip"])) as z:
        assert {n: z.read(n) for n in z.namelist()} == {"2026Q3/AKBNK_2026Q3_unconsolidated.xlsx": b"book", "2026Q3/TEB_2026Q3_unconsolidated.xlsx": b"new book"}
    held = dict(store)
    with pytest.raises(ValueError, match="held before and not read now: TEB 2026Q2"):
        again("fewer", "2026Q3")
    with pytest.raises(ValueError, match="every bank must be read again"):
        again("narrower", "2026Q3", "2026Q2", layout=[table()])
    assert {k: v for k, v in store.items() if "/parts/" not in k} == held

    other = tmp_path / "other.db"
    D.write_sqlite(other, [table(id="u")], [filing(table(), result()) | {"bank": "ING"}])
    with pytest.raises(ValueError, match="another layout"):
        D.merge(tmp_path / "bad.db", [tmp_path / "0" / P.DATABASE, other])


# ---------------------------------------------------------------- figures put where the page prints them
def test_a_column_the_reader_missed_is_added(tmp_path):
    pdf = draw(tmp_path / "a.pdf")
    r = result()
    for no in range(4):
        del r["cells"][no, 3], r["source"][no, 3]
    better = V.right_columns(V.page_reader(pdf), table(), r, END)
    assert better and [better["cells"][no, 3] for no in range(4)] == [3127, 1893, 1012, 6032]


def test_one_row_read_into_other_columns_is_put_right(pdf):
    r = result()
    for c in (1, 2, 3, 4):
        del r["cells"][2, c]
    r["cells"] |= {(2, 2): 1536.0, (2, 3): 248.0, (2, 4): 1012.0}
    r["source"] = {k: (1, k[0]) for k in r["cells"]}
    better = V.right_cells(V.page_reader(pdf), table(), r, END)
    assert better and [better["cells"].get((2, c)) for c in (1, 2, 3)] == [1536, 248, 1012]
    assert V.right_cells(V.page_reader(pdf), table(), result(), END) is None


def periods(tmp_path, heading):
    """One table of the current period and its twin for the prior one; the page is headed `heading`."""
    path, doc = str(tmp_path / "p.pdf"), fitz.open()
    page = doc.new_page()

    def right(x, y, text):
        page.insert_text((x - fitz.get_text_length(text, "helv", 9), y), text, fontname="helv", fontsize=9)

    right(330, 100, heading)
    for x, text in zip(AT, ("TP", "YP")):
        right(x, 114, text)
    for n, row in enumerate(FIGURES):
        page.insert_text((50, 130 + 14 * n), NAMES[n].replace("ı", "i"), fontname="helv", fontsize=9)
        for x, v in zip(AT, row[:2]):
            right(x, 130 + 14 * n, money(v))
    doc.save(path)
    form = {n: attrs(t, END) for n, t in enumerate(("TP", "YP"), 1)}
    common = dict(at=form, cols=[1, 2], core=[1, 2], columns=[dict(no=n, label=t, currency=t.lower()) for n, t in enumerate(("TP", "YP"), 1)])
    T = [table(period="cari", **common), table(id="t-onceki", period="onceki", twin=0, **common)]
    results = {0: result([row[:2] for row in FIGURES]), 1: result([])}
    return V.right_period(V.page_reader(path), T, 0, results, END), results


def test_a_table_headed_with_the_other_period_moves_to_its_twin(tmp_path):
    to, results = periods(tmp_path, "Onceki Donem")
    assert to == 1 and results[1]["cells"][0, 1] == 4210 and not results[0]["cells"]


def test_a_table_under_its_own_period_stays(tmp_path):
    to, results = periods(tmp_path, "Cari Donem")
    assert to is None and results[0]["cells"][0, 1] == 4210


# ---------------------------------------------------------------- headings
def test_two_halves_printed_one_under_the_other_are_checked_apart():
    side = {(no, c): (1, no) for no in range(3) for c in (1, 2, 3, 4)}
    assert V._stacked(side) == [{1, 2, 3, 4}]
    under = {(no, c): (1, no + (10 if c > 2 else 0)) for no in range(3) for c in (1, 2, 3, 4)}
    assert V._stacked(under) == [{1, 2}, {3, 4}]


def test_a_table_that_runs_over_keeps_the_names_of_its_columns():
    named = {1: True, 2: True, 3: True}
    heads = {(4, None): (named, {1: 100, 2: 200, 3: 300}, False), (5, None): ({}, {1: 104, 2: 204, 3: 304}, False)}
    assert V._carried((5, None), heads) == named
    heads[5, None] = ({}, {1: 104, 2: 260, 3: 304}, False)  # other columns
    assert V._carried((5, None), heads) == {}
    heads[5, None] = ({}, {1: 104, 2: 204, 3: 304}, True)  # its own heading says something else
    assert V._carried((5, None), heads) == {}


@pytest.mark.parametrize(
    ("line", "order", "expected"),
    [
        ("Takipteki Alacak Tutarı 3. Aşama Karşılık Aktiften Silinen Tutar", (0, 1, 2), True),
        ("Takipteki Alacak Tutarı 3. Aşama Karşılık Aktiften Silinen Tutar", (0, 2, 1), False),
        ("Tutar Tutar Tutar", (0, 1, 2), False),
    ],
)
def test_names_run_together_on_one_line_still_give_the_order(line, order, expected):
    names = ["Takipteki Alacak Tutarı", "3. Aşama Karşılık", "Aktiften Silinen Tutar"]
    assert V._in_one_line(line.split(), [names[n] for n in order]) is expected


def test_what_a_heading_says():
    assert "dagitilam" in V._facts("Dağıtıla- mayan", END)["words"]
    assert V._facts("ABD Doları %", END)["currency"] == "usd" and V._facts("Avro %", END)["currency"] == "eur"
    assert V._facts("TP %", END)["currency"] == "%"
    assert V._facts("Yeniden değerleme", END)["currency"] is None  # not Yen


def test_collateral_kept_apart_goes_by_another_name():
    """SKBNK heads "Ayrılmış" and "Ayrılmamış" with "Serbest Olmayan" and "Serbest"."""
    apart, loose, kept, free = (V._facts(t, END)["words"] for t in ("Ayrılmış", "Ayrılmamış", "Serbest Olmayan", "Serbest"))
    assert apart == kept and loose == free and apart != loose


def test_a_phrase_between_two_columns_heads_both_of_them():
    """GARAN: "önce alacak tutarı" over "Bilanço içi tutar" and "Bilanço dışı tutar"; ZIRAAT runs two names together."""
    middle = [234.0, 295.0, 347.0, 406.0, 461.0, 528.0]
    line = [(222.0, 238.0, "önce"), (241.0, 267.0, "alacak"), (270.0, 290.0, "tutarı")]
    assert V._over_columns(line, middle) == [[0, 1]] * 3
    line = [(386.0, 395.0, "1-5"), (397.0, 412.0, "Yıl"), (415.0, 418.0, "5"), (420.0, 430.0, "Yıl"), (432.0, 440.0, "ve"), (442.0, 470.0, "Üzeri")]
    assert V._over_columns(line, [209.0, 258.0, 306.0, 356.0, 406.0, 451.0, 506.0, 551.0])[0] == [4]


def test_two_phrases_over_single_columns_are_not_a_merged_heading():
    middle = [100.0 + 60 * n for n in range(8)]
    line = [(155.0, 158.0, "1"), (160.0, 172.0, "Aya"), (450.0, 470.0, "Yıl"), (472.0, 480.0, "ve")]
    assert V._over_columns(line, middle)[0] == [1]
    halves = [(170.0, 210.0, "Cari"), (410.0, 450.0, "Önceki")]
    assert V._over_columns(halves, middle) == [[0, 1, 2, 3], [4, 5, 6, 7]]


def test_a_number_inside_a_name_is_not_a_figure():
    from src.audit_reports import note_table_grid as G

    words = {
        1: [(50, 80, "Geçici"), (82, 110, "Madde"), (112, 116, "4"), (118, 170, "hükümlerine"), (300, 330, "4.210")],
        2: [(50, 60, "31"), (62, 90, "Aralık"), (92, 112, "2025"), (300, 330, "2.718")],
        3: [(50, 90, "Toplam"), (250, 254, "4"), (300, 330, "6.928")],
    }
    cells = {
        (7, 1): [(1, 112, 116, 4.0), (2, 300, 330, 4210.0)],
        (7, 2): [(1, 92, 112, 2025.0), (2, 300, 330, 2718.0)],
        (7, 3): [(1, 250, 254, 4.0), (2, 300, 330, 6928.0)],
    }
    G._numbers_in_names([1, 2, 3], words, cells, 7)
    assert [[v for *_, v in cells[7, n]] for n in (1, 2, 3)] == [[4210.0], [2718.0], [4.0, 6928.0]]


@pytest.mark.parametrize(
    ("table_id", "row", "printed"),
    [
        ("form-10", "Net Nazım Hesap Pozisyonu", "Net Bilanço Dışı Pozisyon"),
        ("form-35", "Toplam", "Toplam Tüketici Kredileri"),
        ("ek-10", "Katılım Bankası", "Katılım bankaları"),
        ("stmt-assets", "4.3.1.Özkaynak Yöntemine Göre Muhasebeleştirilenler", "4.3.1 Özkaynak Yöntemine Göre Değerlenenler"),
        ("form-02", "1.4.YASAL YEDEK AKÇELER (-)", "1.4. BİRİNCİ TERTİP YASAL YEDEK AKÇE (-)"),
        ("form-32", "Diğer", "Diğer Krediler"),
        ("form-69", "Toplam", "Toplam Gayrinakdi Krediler"),
    ],
)
def test_rows_banks_call_by_another_name(table_id, row, printed):
    from src.audit_reports.note_tables import is_other_name

    assert is_other_name(table_id, row, printed) and not is_other_name(table_id, row, "Krediler")
    assert row in dict((t, 1) for B in load_catalogue() if B["id"] == table_id for _, t in B["rows"])


def test_a_column_only_this_bank_prints_closes_the_sum_across():
    """ISCTR prints accruals between the terms and the total: the form's parts miss it by that column in every row."""
    B = table(cols=[1, 2, 3])
    rules = {"t": {"across": [{"total": 3, "parts": [1, 2], "signs": [1, 1]}]}}
    rows = [[100, 50, 157], [200, 30, 233], [40, 10, 59], [25, 5, 34], [365, 95, 483]]
    cells = {(n, c): float(v) for n, row in enumerate(rows) for c, v in enumerate(row, 1)}
    own = {n: {-1: float(row[2] - row[0] - row[1])} for n, row in enumerate(rows)}
    assert [holds for _, holds, _ in V.identities(rules, B, cells)] == [False] * 5
    assert [holds for _, holds, _ in V.identities(rules, B, cells, own)] == [True] * 5
    own[1][-1] += 500  # one row that does not close is still accused
    assert [holds for _, holds, _ in V.identities(rules, B, cells, own)] == [True, False, True, True, True]


def test_a_figure_glued_to_the_row_name_leaves_it():
    from src.audit_reports import note_table_grid as G

    rows = [
        dict(label="Yurtiçinde Yerleşik Kişiler 27.396.911", cells=[27396911.0, 0.0]),
        dict(label="≥2,5 yıl 16.708.194 2.089.216", cells=[16708194.0, 2089216.0]),
        dict(label="6 numaralı şablon 1.250", cells=[88.0]),
        dict(label="Başlık", cells=None),
    ]
    G._names_without_figures(rows)
    assert [r["label"] for r in rows] == ["Yurtiçinde Yerleşik Kişiler", "≥2,5 yıl", "6 numaralı şablon 1.250", "Başlık"]


def test_terms_percentages_and_row_numbers_beside_names_are_not_figures():
    from src.audit_reports import note_table_grid as G

    words, cells = {}, {}
    for n in range(1, 11):  # a table that numbers its rows
        words[n] = [(40.0, 46.0, str(n)), (50.0, 90.0, "Özkaynak"), (300.0, 330.0, "4.210")]
        cells[1, n] = [(0, 40.0, 46.0, float(n)), (1, 300.0, 330.0, 4210.0)]
    cells[1, 5] = cells[1, 5][:1]  # a row without figures keeps its number: it is a row of the table
    words[11] = [(290.0, 294.0, "6"), (296.0, 320.0, "Aydan"), (322.0, 340.0, "Kısa")]
    cells[1, 11] = [(1, 290.0, 294.0, 6.0)]
    words[12] = [(40.0, 52.0, "%35"), (54.0, 60.0, "ya"), (62.0, 80.0, "daha"), (300.0, 330.0, "2.718")]
    cells[1, 12] = [(0, 40.0, 52.0, 35.0), (1, 300.0, 330.0, 2718.0)]
    G._numbers_in_names(list(range(1, 13)), words, cells, 1)
    assert [v for *_, v in cells[1, 3]] == [4210.0] and [v for *_, v in cells[1, 5]] == [5.0]
    assert cells[1, 11] == [] and [v for *_, v in cells[1, 12]] == [2718.0]


def test_the_copy_below_is_not_taken_for_the_current_table():
    """EMLAK breaks the current table over two blocks: the prior one below it looked more complete."""
    from src.audit_reports import note_tables as N

    def place(start, score, used):
        return dict(ok=True, start=start, page=start, score=score, used=used, heading=0.8, coverage=0.5, how=["başlık"])

    current, copy = place(49, 0.98, {(1, 1), (1, 2)}), place(50, 1.35, {(2, 1), (2, 2)})
    as_prior = place(50, 1.39, {(2, 1), (2, 2)})
    assert N._one_up({"size": 34}, copy, [copy, current], [as_prior], set()) == (current, as_prior)
    assert N._one_up({"size": 34}, copy, [copy], [as_prior], set()) is None
    assert N._one_up({"size": 34}, copy, [copy, current], [as_prior], {(1, 1), (1, 2)}) is None  # another table's rows


def test_the_prior_copy_needs_no_title_of_its_own():
    """ "Önceki Dönem" is often all that stands over the copy: the same rows right below the current table are enough."""
    from src.audit_reports import note_tables as N

    pairs = [(n, n) for n in range(6)]
    current = dict(ok=True, page=54, start=54, pairs=pairs)
    assert N._repeats(dict(ok=True, page=55, start=55, pairs=pairs), current)
    assert not N._repeats(dict(ok=True, page=55, start=55, pairs=pairs[:2]), current)
    assert not N._repeats(dict(ok=True, page=59, start=59, pairs=pairs), current)


def test_a_figure_printed_once_does_not_fill_two_columns(pdf):
    """Read once for this period and once for the other, neither place is confirmed."""
    printed = V.print_check(V.page_reader(pdf), table(), result([[a, b, a, b] for a, b, *_ in FIGURES]), END)
    assert not any(z[0] for z in printed.values())


def test_the_planted_period_swap_exchanges_every_column_once():
    """An income statement prints the year and the quarter for both periods: four columns, two exchanges."""
    at = {n: attrs(t, END) for n, t in enumerate(["Cari Dönem", "Önceki Dönem", "Cari Dönem (son üç ay)", "Önceki Dönem (son üç ay)"], 1)}
    now = F.plant("period", table(at=at), {0: result()}, 0, random.Random(1))[0]["cells"]
    assert [now[0, c] for c in (1, 2, 3, 4)] == [FIGURES[0][n] for n in (1, 0, 3, 2)]


def test_the_prior_copy_is_not_the_current_period_its_column_name_says(tmp_path):
    """ "Cari Dönem Risk Tutarı" keeps its name in the prior copy; exchanged with the average it must not pass."""
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((250, 100), "Onceki Donem", fontsize=9), page.insert_text((370, 100), "Ortalama", fontsize=9)
    page.insert_text((250, 112), "Risk Tutari", fontsize=9), page.insert_text((370, 112), "Risk Tutari", fontsize=9)
    for n, (name, row) in enumerate(zip(NAMES, FIGURES)):
        page.insert_text((50, 130 + 14 * n), name, fontsize=9)
        for x, v in zip((260, 380), row):
            page.insert_text((x, 130 + 14 * n), money(v), fontsize=9)
    doc.save(tmp_path / "p.pdf")
    called = ["Cari Dönem Risk Tutarı", "Ortalama Risk Tutarı"]
    at = {1: attrs("Risk Tutarı", END), 2: attrs(called[1], END)}
    B = table(at=at, cols=[1, 2], core=[1, 2], columns=[dict(no=n, label=t, period=None) for n, t in enumerate(called, 1)])
    B |= dict(period="onceki", twin=7)
    pages = V.page_reader(str(tmp_path / "p.pdf"))
    swapped = V.print_check(pages, B, result([[b, a] for a, b, *_ in FIGURES]), END)
    assert not any(z[1] for z in swapped.values())
    assert all(z[0] for z in V.print_check(pages, B, result([[a, b] for a, b, *_ in FIGURES]), END).values())


def test_single_headings_are_not_taken_for_merged_ones():
    """QNBFB form-19: "1 Aya" and "5 yıl ve" are the upper halves of two names, not headings over four columns each."""
    middle = [100.0 * n for n in range(1, 9)]
    line = [(185, 198, "1"), (201, 215, "Aya"), (580, 590, "5"), (593, 605, "yıl"), (608, 618, "ve")]
    over = V._over_columns(line, middle)
    assert over[0] == over[1] == [1] and all(len(o) <= 1 for o in over)
    merged = [(130, 150, "Cari"), (153, 170, "Dönem"), (530, 550, "Önceki"), (553, 570, "Dönem")]
    assert V._over_columns(merged, middle)[0] == [0, 1, 2, 3]


# ---------------------------------------------------------------- which mark groups the thousands
def test_a_page_may_group_its_thousands_with_the_other_mark():
    """TFKB 2026Q2 prints statements as 35.425 and footnotes as 35,425: read as decimals, whole statements were wrong."""
    from src.audit_reports import note_table_grid as G

    notes = ["35,425", "1,204,118", "(7,310)", "12.5", "0.125"] * 10
    marks = G._group_marks({
        1: notes, 2: notes,
        3: ["35.425", "18.845", "(3.120)", "114", "29.993", "1.204"],  # a statement
        4: ["4.578", "(326)"],  # a short one between two others
        5: ["35.425", "18.845", "(3.120)", "114", "29.993", "1.204"],
        6: ["41.503", "48.711", "41.377", "48.602", "41.290", "48.533"],  # exchange rates
        7: ["0.125", "1.250", "0.875", "12.500", "3.100", "9.750"],  # ratios with three decimals
        8: ["4.578", "(326)"],  # alone among footnotes
    })
    assert marks == {1: ",", 2: ",", 3: ".", 4: ".", 5: ".", 6: ",", 7: ",", 8: ","}


# ---------------------------------------------------------------- filings that cannot be read
def test_a_filing_that_was_not_read_is_named_in_the_dataset_until_it_is(tmp_path):
    db = tmp_path / "d.db"
    lost = dict(bank="KLNMA", period="2025Q4", kind="unconsolidated", failed="ValueError: pictures")
    D.write_sqlite(db, [table()], [], [lost])
    assert D.summary(db)[-1] == "not read: KLNMA 2025Q4 unconsolidated, ValueError: pictures"
    whole = tmp_path / "whole.db"
    D.merge(whole, [db])
    assert sqlite3.connect(whole).execute("select * from report_filings_unread").fetchall() == [tuple(lost.values())]
    D.write_sqlite(db, [table()], [filing(table(), result()) | {k: lost[k] for k in ("bank", "period", "kind")}])
    assert sqlite3.connect(db).execute("select count(*) from report_filings_unread").fetchone() == (0,)


@pytest.mark.parametrize(("in_r2", "filed", "origin"), [(40, 0, "r2:a"), (2, 40, "bddk:b"), (2, 3, None)])
def test_the_registry_is_asked_when_the_tables_are_pictures(monkeypatch, in_r2, filed, origin):
    """FIBA 2022Q1: R2's copy gives 76 figures, the registry's 2,704. Where both are pictures the filing is not read."""
    from scripts.graduations import build_note_dataset as B

    def fetch(key, link, pdf):
        pdf.write_text("r2" if key else "bddk")
        return f"r2:{key}" if key else f"bddk:{link}"

    def read(database, pdf, *_):
        n = {"r2": in_r2, "bddk": filed}[open(pdf).read()]
        return {"results": {i: {"cells": {(0, 1): 1.0}} for i in range(n)}}

    monkeypatch.setattr(B, "fetch_turkish", fetch)
    monkeypatch.setattr(B, "capture", lambda *_: None)
    monkeypatch.setattr(B.D, "read_checked", read)
    x = B.read_one((("a", "b"), "TEST", "2022Q1", "unconsolidated", None))
    assert x.get("origin") == origin and ("failed" in x) == (origin is None)


# ---------------------------------------------------------------- a table on the other period's page
def moved_period(tmp_path, tables, results, heading="Onceki Donem", blank=False):
    """The four rows of FIGURES (two columns) under `heading`; `blank` adds a column that prints no figure."""
    path, doc = str(tmp_path / "m.pdf"), fitz.open()
    page = doc.new_page()

    def right(x, y, text):
        page.insert_text((x - fitz.get_text_length(text, "helv", 9), y), text, fontname="helv", fontsize=9)

    right(330, 100, heading)
    for x, text in zip(AT, ("TP", "YP", "Diger")[: 2 + blank]):
        right(x, 114, text)
    for n, row in enumerate(FIGURES):
        page.insert_text((50, 130 + 14 * n), NAMES[n].replace("ı", "i"), fontname="helv", fontsize=9)
        for x, v in zip(AT, row[:2]):
            right(x, 130 + 14 * n, money(v))
    doc.save(path)
    return V.right_period(V.page_reader(path), tables, 0, results, END)


TWO = dict(
    at={n: attrs(t, END) for n, t in enumerate(("TP", "YP"), 1)}, cols=[1, 2], core=[1, 2],
    columns=[dict(no=n, label=t, currency=t.lower()) for n, t in enumerate(("TP", "YP"), 1)],
)


def test_a_table_moves_to_a_twin_that_numbers_its_rows_anew(tmp_path):
    """ANADOLU 2022Q3: form-11 has rows 295 to 316, its prior copy form-12 the same names as 325 to 346."""
    T = [table(period="cari", **TWO), table(id="u", period="onceki", twin=0, rows=[(n + 30, t) for n, t in enumerate(NAMES)], **TWO)]
    results = {0: result([row[:2] for row in FIGURES]), 1: result([])}
    assert moved_period(tmp_path, T, results) == 1
    assert results[1]["cells"][30, 1] == 4210 and results[1]["labels"][33] == NAMES[3] and not results[0]["cells"]


def test_a_block_moves_to_the_rows_of_the_same_names_in_the_other_period(tmp_path):
    """VAKBN form-04: the prior block has a row more than the current one, so the rows cannot be paired by position."""
    rows = [*enumerate(NAMES), (10, "Dağıtılmayanlar"), *((n + 11, t) for n, t in enumerate(NAMES))]
    T = [table(rows=rows, row_periods=["cari"] * 4 + ["onceki"] * 5, **TWO)]
    results = {0: result([row[:2] for row in FIGURES])}
    assert moved_period(tmp_path, T, results) == 0
    assert results[0]["cells"][11, 1] == 4210 and results[0]["cells"][14, 2] == 2157 and (0, 1) not in results[0]["cells"]


def test_an_empty_column_does_not_keep_a_table_in_the_wrong_period(tmp_path):
    three = dict(
        at={**TWO["at"], 3: attrs("Kur farkı", END)}, cols=[1, 2, 3], core=[1, 2, 3],
        columns=[*TWO["columns"], dict(no=3, label="Kur farkı")],
    )
    T = [table(period="cari", **three), table(id="u", period="onceki", twin=0, **three)]
    results = {0: result([[*row[:2], 0] for row in FIGURES]), 1: result([])}
    assert moved_period(tmp_path, T, results, blank=True) == 1


# ---------------------------------------------------------------- lines above a table that head nothing
def headed(tmp_path, first, before="", at=50):
    """The first row's name begins on the line above its figures: `before`, then `first`."""
    path, doc = str(tmp_path / "h.pdf"), fitz.open()
    page = doc.new_page()

    def right(x, y, text):
        page.insert_text((x - fitz.get_text_length(text, "helv", 9), y), text, fontname="helv", fontsize=9)

    right(320, 90, "Cari Donem"), right(460, 90, "Cari Donem")
    for x, text in zip(AT, ("TP", "YP", "TP", "YP")):
        right(x, 104, text)
    page.insert_text((at, 118), before, fontname="helv", fontsize=8)
    for n, row in enumerate(FIGURES):
        page.insert_text((50, 130 + 14 * n), first if not n else NAMES[n].replace("ı", "i"), fontname="helv", fontsize=9)
        for x, v in zip(AT, row):
            right(x, 130 + 14 * n, money(v))
    doc.save(path)
    return V.page_reader(path)


def test_the_first_rows_own_name_is_not_the_heading_of_the_table(tmp_path):
    """VAKBN prints "Önceki Dönem Sonu" above "I. Bakiyesi 7.111.364 ...": the statement is still the current one."""
    rows = [(0, "Önceki Dönem Sonu Bakiyesi"), *list(enumerate(NAMES))[1:]]
    B = table(period="cari", rows=rows, **TWO)
    r = result([row[:2] for row in FIGURES]) | {"labels": dict(rows)}
    seen = V.print_check(headed(tmp_path, "Bakiyesi", "Onceki Donem Sonu"), B, r, END)
    assert all(yes for yes, *_ in seen.values())
    seen = V.print_check(headed(tmp_path, "Onceki Donem Sonu Bakiyesi", "Onceki Donem"), B, r, END)
    assert not any(yes for yes, *_ in seen.values())  # a period alone is a heading, not a name


def test_dashes_that_were_not_read_do_not_move_the_ones_beside_them(tmp_path):
    """FIBA ek-49: on most rows only the first of three printed dashes was read; it is still the first column's."""
    figures = [[0, 0, 0, v] for v in (4210, 2718, 1536, 8464)]
    r = result([figures[0], *([0, None, None, v[3]] for v in figures[1:])])
    path = draw(tmp_path / "d.pdf", figures)
    seen = V.print_check(V.page_reader(path), table(), r, END)
    assert all(seen[no, 1][0] for no in range(4))  # under "Cari Dönem", not under "Önceki Dönem" two columns on


def test_a_long_row_name_begun_above_its_figures_does_not_hide_the_headings(tmp_path):
    """ICBCT 2024Q2 form-10: the first row's name fills the line between the headings and the figures."""
    name = "bankanin dogrudan ve dolayli dahil oldugu risk grubuna"
    r = result([row[:2] for row in FIGURES])
    seen = V.print_check(headed(tmp_path, "kullandirdigi", name, at=40), table(period="cari", **TWO), r, END)
    assert all(called for _, called, *_ in seen.values())


def test_a_deduction_printed_without_its_minus_still_closes():
    """QNBFB prints "(Krediye dönüştürme oranları ile çarpımdan kaynaklanan düzeltme tutarı) 93.918.141"; others print a minus."""
    names = ["Brüt nominal tutar", "(Krediye dönüştürme oranları ile çarpımdan kaynaklanan düzeltme tutarı)", "Toplam risk"]
    B = dict(id="t", cols=[1], rows=list(enumerate(names)))
    rules = {"t": {"down": [dict(total=2, parts=[0, 1], seen=9)]}}
    for v, holds in ((-93918141.0, True), (93918141.0, True), (93981141.0, False)):
        cells = {(0, 1): 1780665615.0, (1, 1): v, (2, 1): 1686747474.0}
        assert [h for _, h, _ in V.identities(rules, B, cells)] == [holds]


def test_a_bank_with_a_higher_capital_rate_is_not_wrong():
    """TOMK must hold 12.5 percent, not 8: one rate has to fit (nearly) every row."""
    B = dict(id="t", cols=[1, 2], rows=[(n, str(n)) for n in range(5)])
    rules = {"t": {"across": [dict(total=2, parts=[1], times=0.08, seen=9)]}}
    weights = [7849241.0, 30672.0, 558289.0, 108746.0, 16000.0]
    cells = {(n, 1): w for n, w in enumerate(weights)} | {(n, 2): float(round(w * 0.125)) for n, w in enumerate(weights)}
    assert all(h for _, h, _ in V.identities(rules, B, cells))
    cells[0, 2] += 5000
    assert sorted(h for _, h, _ in V.identities(rules, B, cells)) == [False, True, True, True, True]


def test_a_note_mark_after_a_name_is_no_figure(tmp_path):
    """ISCTR: "Nakit Değerler (...," / figures / "... ve T.C. Merkez Bnk. (1)": the third line belongs to the name."""
    path, doc = tmp_path / "m.pdf", fitz.open()
    page = doc.new_page()
    page.insert_text((60, 200), "Merkez Bnk. (1)", fontsize=9)
    page.insert_text((60, 220), "Krediler", fontsize=9)
    page.insert_text((300, 220), "(1)", fontsize=9)
    doc.save(path)
    assert [line["data"] for line in V.page_reader(str(path))(1).lines] == [False, True]


def test_another_minus_sign_is_a_minus(tmp_path):
    """ISCTR writes its minus as U+2010; the row counted as not printed. The word check of one line is enough here."""
    assert V._NUMBER.match("‐275.181.912") and V._readings("‐275.181.912") == {275181912.0}
    assert "‐" in V.DASHES


def test_words_glued_over_two_columns_are_cut(tmp_path):
    """AKBNK's equity headings come as one word, "KârlarıDiğer": the letters stand far apart with no blank between."""
    path, doc = tmp_path / "g.pdf", fitz.open()
    page = doc.new_page()
    for n, (left, right) in enumerate([("Primleri", "Toplam"), ("Yedekleri", "Duran"), ("Sermaye", "Payları")]):
        writer = fitz.TextWriter(page.rect)
        writer.append((60, 100 + 20 * n), left, fontsize=9)
        writer.write_text(page)
        page.insert_text((180, 100 + 20 * n), right, fontsize=9)
    doc.save(path)
    page = fitz.open(path)[0]
    got = {w[4] for w in V._page_words(page)}
    assert {"Primleri", "Toplam", "Yedekleri", "Duran", "Sermaye"} <= got

    class Glued:  # the way the file gives them: the same letters, and words that run together
        def get_text(self, kind):
            if kind != "words":
                return page.get_text(kind)
            return [(60, 90, 200, 102, "PrimleriToplam"), (60, 110, 200, 122, "YedekleriDuran"), (60, 130, 200, 142, "SermayePayları")]

    assert {"Primleri", "Toplam", "Yedekleri", "Duran", "Sermaye"} <= {w[4] for w in V._page_words(Glued())}


def test_a_heading_a_little_beside_its_two_columns_names_both():
    """FIBA: "azaltımından önce alacak tutarı" ends at the second column's edge, 0.28 of the gap off the middle."""
    words = [(275, 300, "azaltımından"), (302, 338, "alacak"), (371, 400, "azaltımından"), (402, 436, "tutarı")]
    assert V._over_columns(words, [296, 343, 388, 443, 494, 552]) == [[0, 1], [0, 1], [2, 3], [2, 3]]


def test_a_word_said_twice_tells_a_column_from_its_group():
    """ "Risk ağırlıklı tutar ve yoğunluğu" stands over two columns; only the second is "... yoğunluğu" itself."""
    group = "Risk ağırlıklı tutar ve risk ağırlıklı tutar yoğunluğu "
    first, second = (V._facts(group + own, (2025, 12))["words"] for own in ("Risk ağırlıklı tutar", "Risk ağırlıklı tutar yoğunluğu"))
    assert first < second


def test_stray_words_at_the_right_edge_hide_no_figures(tmp_path):
    """AKBNK has "BİLANÇO DIŞI HESAP" behind the last column: every figure before it counted as part of the name."""
    path, doc = tmp_path / "e.pdf", fitz.open()
    page = doc.new_page()
    for x, t in ((60, "Avaller"), (200, "1.096.781.714"), (300, "680.414.540"), (420, "HESAP")):
        page.insert_text((x, 200), t, fontsize=9)
    doc.save(path)
    assert len(V.page_reader(str(path))(1).lines[0]["figures"]) == 2


def test_dates_over_the_columns_beat_a_period_over_the_row_names():
    """ICBCT prints "Cari Dönem" over the names and the two dates over the columns: one mark for two columns."""
    line = [(60, 100, "Cari"), (102, 130, "Dönem"), *((400 + 12 * n, 410 + 12 * n, t) for n, t in enumerate("31 Mart 2024 31 Aralık 2023".split()))]
    assert V._period_marks(line, (2024, 3)) == ["cari", "onceki"]
    both = [(60, 100, t) for t in "Cari Dönem 31 Mart 2024 Önceki Dönem 31 Aralık 2023".split()]
    assert V._period_marks(both, (2024, 3)) == ["cari", "onceki"]


def test_a_heading_that_comes_again_is_read_once():
    """YKBNK's prior table: the current one's heading stands above it, and "Yoğunluğu" was said twice of every column."""
    head = [["Yoğunluğu"], ["Tutar"] * 5, ["Bilanço", "İçi", "Bilanço", "Dışı", "Ağırlıklı"], ["Risk"]]
    assert V._repeated([*head, ["Önceki", "Dönem"], *head, ["Cari", "Dönem"]]) == 5
    assert V._repeated([*head, ["Cari", "Dönem"]]) == 5


def test_a_neighbours_heading_keeps_a_wide_one_to_its_own_column():
    """KUVEYT: "Geçmiş Dönem | Dönem Net Kar" stand over one column each; the second was read as the name of both."""
    middle = [560.0, 608.0, 648.0, 691.0]
    line = [(570, 596, "Geçmiş"), (598, 612, "Dönem"), (619, 633, "Dönem"), (635, 645, "Net"), (647, 656, "Kar")]
    assert V._over_columns(line, middle)[2:] == [[2], [2], [2]]


def test_wide_headings_that_all_stand_left_of_their_pairs_name_them():
    """ALNTF: three headings over six columns, each wider than its two columns."""
    line = [(201, 305, "azaltımından"), (321, 404, "sonra"), (425, 514, "yoğunluğu")]
    assert V._over_columns(line, [240.0, 300.0, 349.0, 406.0, 466.0, 532.0]) == [[0, 1], [2, 3], [4, 5]]


def test_a_date_after_a_name_is_no_figure(tmp_path):
    """TEB: "Dönem Sonu Bakiyesi 31.12.2025" stands over "(III+IV+...+XI)" and the figures: it is the row's name."""
    path, doc = tmp_path / "d.pdf", fitz.open()
    page = doc.new_page()
    page.insert_text((60, 200), "Dönem Sonu Bakiyesi 31.12.2025", fontsize=9)
    page.insert_text((60, 215), "31.12.2025", fontsize=9)
    doc.save(path)
    assert [line["data"] for line in V.page_reader(str(path))(1).lines] == [False, True]


def names_agree(printed, names, lines):
    """`printed` lines (name, has figures); `lines`: row -> the line it was read from."""
    page = type("P", (), {"lines": [dict(tokens=V._words(t), data=d, y=12.0 * n) for n, (t, d) in enumerate(printed)]})
    return V._rows_agree(page, lines, names)


def test_a_name_cut_short_is_not_the_other_row_it_begins_like():
    """ANADOLU prints "Gerçek kişi mevduat ve perakende mevduat" twice, the second time for "... dışında kalan ..."."""
    base = "Gerçek kişi mevduat ve perakende mevduat"
    names = {0: base, 1: "İstikrarlı mevduat", 2: f"{base} dışında kalan teminatsız borçlar", 3: "Operasyonel mevduat"}
    printed = [(base, True), ("İstikrarlı mevduat", True), (base, True), ("Operasyonel mevduat", True)]
    assert names_agree(printed, names, {0: 0, 1: 1, 2: 2, 3: 3})[2] is True
    assert names_agree(printed, names, {0: 0, 1: 1, 2: 3, 3: 2})[2] is not True


def test_opening_balances_of_two_years_are_two_periods():
    line = [(400, 440, "01.01.2025"), (470, 510, "01.01.2024")]
    assert V._period_marks(line, (2025, 12)) == ["cari", "onceki"]


def page_of(*printed):
    """A page whose lines hold (left, right, word)."""
    lines = [dict(words=sorted(line), figures=[], data=False, tokens=V._words(" ".join(w[2] for w in line))) for line in printed]
    return type("P", (), {"lines": lines})


def test_the_list_of_risk_classes_may_count_on_from_the_current_period():
    """ING numbers the classes under the prior table 18 to 34; its columns are headed 1 to 17."""
    names = ["Merkezi yönetimlerden alacaklar", "Yerel yönetimlerden alacaklar", "Kurumsal alacaklar", "Perakende alacaklar", "Diğer alacaklar"]
    listed = lambda start: page_of(*([(50, 60, f"{n}-"), *((70 + 40 * k, 105 + 40 * k, w) for k, w in enumerate(t.split()))] for n, t in enumerate(names, start)))  # noqa: E731
    assert list(V._legend(listed(1))) == list(V._legend(listed(18))) == [1, 2, 3, 4, 5]
    assert V._legend(listed(18))[3].startswith("Kurumsal")
    assert list(V._legend(listed(3))) == [3, 4, 5, 6, 7]  # the first lines were not read: no renumbering


def test_a_line_of_period_names_is_a_heading_not_a_sentence():
    """HSBC and ISCTR print "Cari Dönem Önceki Dönem" two or three times over, close together."""
    close = lambda text: [(30.0 * n, 30.0 * n + 27, w) for n, w in enumerate(text.split())]  # noqa: E731
    assert not V._is_prose(close("31 Aralık 2025 31 Aralık 2024 31 Aralık 2025 31 Aralık 2024"))
    assert not V._is_prose(close("Cari Dönem Önceki Dönem Cari Dönem Önceki Dönem"))
    assert V._is_prose(close("Cari dönem ve önceki dönem içinde böyle bir işlem yoktur"))


def test_the_opening_balance_over_its_figures_dates_nothing(tmp_path):
    """ALNTF: "Önceki Dönem Sonu Bakiyesi", its figures a hair lower and "I." below them: three lines, one row."""
    rows = [(0, "Önceki Dönem Sonu Bakiyesi"), *list(enumerate(NAMES))[1:]]
    r = result([row[:2] for row in FIGURES]) | {"labels": dict(rows)}
    seen = V.print_check(headed(tmp_path, "I.", "Onceki Donem Sonu Bakiyesi"), table(period="cari", rows=rows, **TWO), r, END)
    assert all(yes for yes, *_ in seen.values())


def test_names_centred_over_right_aligned_figures_are_read_where_they_stand():
    """GARAN: every name stands left of the middle of its figures, and the group names over two columns with it."""
    middle = [220.0, 288.0, 347.0, 408.0, 470.0, 532.0]
    group = [(192, 220, "Kredi"), (222, 260, "dönüşüm"), (262, 302, "oranı"), (316, 346, "Kredi"), (348, 384, "dönüşüm"), (386, 425, "oranı")]
    own = [(x - 38, x + 2, t) for x, t in zip(middle, ("İçi", "Dışı", "İçi", "Dışı", "Tutar", "Yoğunluk"))]
    stand = V._beside_figures([group, own], middle)
    assert [round(a - b) for a, b in zip(stand, middle)] == [-18] * 6
    assert V._over_columns(group, stand, centred=True) == [[0, 1]] * 3 + [[2, 3]] * 3
    assert V._over_columns(group, middle) != [[0, 1]] * 3 + [[2, 3]] * 3
    assert V._beside_figures([group], middle) == middle  # no line names the columns one by one


def test_words_printed_over_one_another_name_no_other_column():
    """AKBNK 2026Q3: the text layer of the equity statement runs the words of neighbouring columns into each other."""
    columns = {n: dict(no=n, label=t, at=attrs(t, END)) for n, t in enumerate(("Kar Yedekleri", "Geçmiş Dönem Karı", "Dönem Net Karı"), 1)}
    middle = {1: 200.0, 2: 300.0, 3: 400.0}

    def asked(*heading):
        return V._columns_agree(page_of(heading, [(150, 160, "x")]), 1, middle, [220.0, 320.0, 420.0], columns, {}, {}, END)

    apart = [(180, 200, "Dönem"), (202, 215, "Net"), (217, 230, "Karı"), (270, 300, "Geçmiş"), (302, 318, "Dönem"), (320, 334, "Karı"), (380, 395, "Kar"), (397, 430, "Yedekleri")]
    names, moved = asked(*apart)
    assert False in names.values() and moved
    piled = [(a - 9 * (k % 2), b + 9 * (k % 2), t) for k, (a, b, t) in enumerate(apart)]
    names, moved = asked(*piled)
    assert False not in names.values() and not moved


def test_the_third_page_of_a_table_keeps_the_headings_of_the_first(tmp_path):
    """VAKIFK: the own funds run over three pages; the second took the names of the first, the third had nobody to ask."""
    path, doc = str(tmp_path / "long.pdf"), fitz.open()
    names = [*NAMES, "Diger Alacaklar", "Genel Toplam"]
    figures = [*FIGURES, [911, 722, 633, 544], [9375, 2879, 6665, 2296]]
    for n in range(3):
        page = doc.new_page()
        for x, period, text in zip(AT, ("Cari", "Cari", "Onceki", "Onceki"), ("TP", "YP", "TP", "YP")) if not n else ():
            page.insert_text((x - 45, 100), f"{period} {text}", fontname="helv", fontsize=9)
        for k in (2 * n, 2 * n + 1):
            page.insert_text((50, 130 + 14 * k), names[k].replace("ı", "i"), fontname="helv", fontsize=9)
            for x, v in zip((x + 4 * c * n for c, x in enumerate(AT)), figures[k]):  # every page sets its columns a little wider
                page.insert_text((x - fitz.get_text_length(money(v), "helv", 9), 130 + 14 * k), money(v), fontname="helv", fontsize=9)
    doc.save(path)
    r = result(figures) | {"labels": dict(enumerate(names))}
    r["source"] = {(no, c): (1 + no // 2, no) for no, c in r["cells"]}
    B = table(rows=list(enumerate(names)), row_periods=[None] * 6)
    seen = V.print_check(V.page_reader(path), B, r, END)
    assert all(seen[no, c][:2] == (True, True) for no, c in r["cells"])
