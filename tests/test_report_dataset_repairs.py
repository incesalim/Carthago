"""Tables banks print in a way of their own, found when the doubtful ones were compared with their pages.

Each test is one report's page drawn small. What they pin: a figure that the
reader lost or put in the wrong place is put right or stays doubtful; a sum the
bank itself got wrong does not make a figure doubtful, and only when everything
the page prints in that row or column was read.
"""

from __future__ import annotations

import fitz
import pytest
from test_note_table_validator import AT, COLUMNS, END, FIGURES, NAMES, RULES, draw, money, names_agree, page_of, result, table

from src.audit_reports import document_capture as C
from src.audit_reports import note_table_dataset as D
from src.audit_reports import note_table_grid as G
from src.audit_reports import note_table_validator as V
from src.audit_reports.note_table_headers import attrs
from src.audit_reports.note_tables import _assign, load_catalogue, mapcols, trim


def write(path, *printed):
    """A page with (x, y, text) each; x is the left edge, or a negative number for the right edge."""
    doc = fitz.open()
    page = doc.new_page(width=900)
    for x, y, text in printed:
        x = x if x >= 0 else -x - fitz.get_text_length(text, "helv", 9)
        page.insert_text((x, y), text, fontname="helv", fontsize=9)
    doc.save(path)
    return V.page_reader(str(path))


def words(text, left=50.0):
    out = []
    for w in text.split():
        out.append((left, left + 5 * len(w), w))
        left += 5 * len(w) + 3
    return out


# ---------------------------------------------------------------- the bank's own slips
def judged(pages, r, **more):
    seen: dict = {}
    printed = {(0, *k): v for k, v in V.print_check(pages, table(), r, END, seen).items()}
    r["full"] = V.in_full(seen) | more
    return {k[1:]: v for k, v in V.judge([table()], {0: r}, RULES, printed, {0: "A"}, {}).items()}


OUT = [*FIGURES[:3], [9464, *FIGURES[3][1:]]]  # the bank's total is 1,000 too high


def test_a_total_the_bank_got_wrong_is_no_misreading(tmp_path):
    """ICBCT 2025Q4 prints an interest-rate table that is 1,607,825 out."""
    seen = judged(V.page_reader(draw(tmp_path / "out.pdf", OUT)), result(OUT))
    assert seen[3, 1][0] == "read" and "down" in seen[3, 1][2]  # never proven, and the failed sum stays on record
    assert seen[3, 2][0] == "proven"


@pytest.mark.parametrize("read", [
    [[4210, 1305, 3127, 916], [2781, 604, 1893, 477], *FIGURES[2:]],  # a wrong digit
    [[None, 1305, 3127, 916], *FIGURES[1:]],  # a figure the reader lost (ISCTR 2024Q3)
    [FIGURES[1], FIGURES[0], *FIGURES[2:]][:2] + [[2536, 248, 1012, 359], FIGURES[3]],  # rows exchanged and a wrong digit
])
def test_a_sum_that_fails_because_of_the_reader_stays_doubtful(tmp_path, read):
    seen = judged(V.page_reader(draw(tmp_path / "ok.pdf")), result(read))
    assert seen[3, 1][0] == "doubtful"


def test_a_figure_read_from_a_picture_is_not_excused(tmp_path):
    r = result(OUT)
    x = dict(
        bank="TEST", period="2025Q4", kind="unconsolidated", results={0: r}, status={0: "A"}, drawn={1: []},
        printed={(0, *k): (True, True, True, True) for k in r["cells"]},
    )
    r["full"] = {k: {"down", "across"} for k in r["cells"]}
    D.judged([table()], [x], RULES)
    assert x["verdicts"][0, 3, 1][0] == "doubtful"
    x["drawn"], r["full"] = {}, {k: {"down", "across"} for k in r["cells"]}
    D.judged([table()], [x], RULES)
    assert x["verdicts"][0, 3, 1][0] == "read"


# ---------------------------------------------------------------- headings
def test_a_period_whose_name_and_year_disagree_says_nothing():
    """ODEA 2025Q4 heads last year's funding table "Cari Dönem - 31 Aralık 2024"."""
    assert V._period_marks(words("Cari Dönem - 31 Aralık 2024"), END) == []
    assert V._period_marks(words("Cari Dönem - 31 Aralık 2025"), END) == ["cari"]
    assert V._period_marks(words("Önceki Dönem - 31 Aralık 2024"), END) == ["onceki"]


def test_both_periods_over_the_columns_on_lines_of_their_own():
    """ING 2021Q4: "Cari" and "Önceki" head two pairs of columns in turn, and the prior pair is the table."""
    columns = {n: dict(no=n, label="Risk tutarı", period="onceki") for n in (1, 2)}
    lines = [[(376, 400, "Önceki"), (402, 430, "dönem")], [(300, 330, "Cari"), (332, 350, "dönem")], [(330, 350, "1.000"), (405, 430, "2.000")]]
    assert V._headings_agree(page_of(*lines), 2, {1: 350.0, 2: 430.0}, columns, END) == {1: {}, 2: {}}
    lines[:1] = []
    assert V._headings_agree(page_of(*lines), 1, {1: 350.0, 2: 430.0}, columns, END) == {1: {"period": False}, 2: {"period": False}}


def test_the_short_name_between_two_named_columns():
    """ISCTR heads one equity column "Diğer (2)", a piece of the form's name, beside one whose name is long."""
    form = {
        1: "Yeniden sınıflandırılacak: Yabancı para çevrim farkları", 2: "Yeniden sınıflandırılacak: Gerçeğe uygun değer farkı",
        3: "Yeniden sınıflandırılacak: Diğer", 4: "Kâr Yedekleri",
    }
    columns = {n: dict(no=n, label=t, at=attrs(t, END)) for n, t in form.items()}
    page = page_of(
        [(75, 125, "Yabancı"), (130, 160, "Para"), (175, 215, "Değerleme"), (283, 305, "Diğer"), (307, 318, "(2)"), (380, 392, "Kâr"), (394, 430, "Yedekleri")],
        [(150, 160, "x")],
    )
    names, _ = V._columns_agree(page, 1, {1: 110.0, 2: 200.0, 3: 300.0, 4: 400.0}, [130.0, 220.0, 320.0, 420.0], columns, {}, {}, END)
    assert names[1] and names[4] and names.get(3) is not False


def test_a_table_with_other_columns_is_not_forced_into_the_form(tmp_path):
    """ZIRAAT splits its fixed assets into classes the form does not have; the rows are the same."""
    path = draw(tmp_path / "own.pdf", currencies=("TP", "YP", "TP", "YP"))
    B = table(columns=[dict(no=n, label=t, period=None, currency=None) for n, t in enumerate(("Binalar", "Araçlar", "Arsalar", "Demirbaşlar"), 1)])
    B["at"] = {c["no"]: attrs(c["label"], END) for c in B["columns"]}
    printed = [(-x, 100, t) for x, t in zip(AT, ("Gemiler", "Ucaklar", "Yazilim", "Toplam"))]
    printed += [(50, 130 + 14 * n, t.replace("ı", "i")) for n, t in enumerate(NAMES)]
    printed += [(-x, 130 + 14 * n, money(v)) for n, row in enumerate(FIGURES) for x, v in zip(AT, row)]
    seen: dict = {}
    answers = V.print_check(write(path, *printed), B, result(), END, seen)
    assert V.other_columns(result(), answers, seen)
    seen = {}
    answers = V.print_check(V.page_reader(draw(tmp_path / "form.pdf")), table(), result(), END, seen)
    assert not V.other_columns(result(), answers, seen)


# ---------------------------------------------------------------- rows
def test_figures_of_the_row_below_the_empty_one_go_there(tmp_path):
    """KUVEYT 2025Q4: the figures of "Diğer yükümlülükler" were given to the empty row above it."""
    names = ["Operasyonel mevduat", "Birbirlerine bagli varliklar", "Diger yukumlulukler", "Toplam istikrarli fon"]
    figures = {0: FIGURES[0], 2: FIGURES[2], 3: FIGURES[3]}
    printed = [(-x, y, t) for y, group in ((100, ("Cari", "Cari", "Onceki", "Onceki")), (114, ("TP", "YP", "TP", "YP"))) for x, t in zip(AT, group)]
    printed += [(50, 130 + 14 * n, t) for n, t in enumerate(names)]
    printed += [(-x, 130 + 14 * n, money(v)) for n, row in figures.items() for x, v in zip(AT, row)]
    pages = write(tmp_path / "rows.pdf", *printed)
    B = table(rows=list(enumerate(names)))
    cells = {(1 if n == 2 else n, c): float(v) for n, row in figures.items() for c, v in enumerate(row, 1)}
    r = result() | {"cells": cells, "source": {k: (1, k[0]) for k in cells}, "labels": {0: names[0], 1: names[2], 3: names[3]}}
    better = V.right_rows(pages, B, r, END)
    assert better and {no for no, _ in better["cells"]} == {0, 2, 3} and better["cells"][2, 1] == 1536


def test_names_go_with_the_figures_they_stand_nearer_to():
    """GARAN centres the figures beside names of two lines, and "Şarta bağlı ..." begins every one of them."""
    lines = [
        ("Nitelikli alacaklar bankalar", 100, False), ("", 105, True), ("kurumsal portföy", 110, False),
        ("Nitelikli alacaklar bankalar", 127, False), ("", 132, True), ("perakende portföy", 137, False),
    ]
    page = type("P", (), {"lines": [dict(tokens=V._words(t), y=float(y), data=d) for t, y, d in lines]})
    assert V._set_apart(page, 1)[0] == V._words("Nitelikli alacaklar bankalar kurumsal portföy")
    assert V._set_apart(page, 4)[0] == V._words("Nitelikli alacaklar bankalar perakende portföy")
    names = {0: "Nitelikli alacaklar bankalar kurumsal portföy", 1: "Nitelikli alacaklar bankalar perakende portföy"}
    assert V._rows_agree(page, {0: 1, 1: 4}, names) == {0: True, 1: True}
    assert V._rows_agree(page, {0: 4, 1: 1}, names) == {0: False, 1: False}


def test_rows_with_even_gaps_are_named_as_before():
    names = {0: "Nakit krediler", 1: "Menkul kıymetler"}
    assert names_agree([("Nakit krediler", True), ("Menkul kıymetler", True)], names, {0: 0, 1: 1}) == {0: True, 1: True}


SIX = (200, 280, 360, 440, 520, 600)


def six(rows):
    """Six columns; a row whose figures begin on a line of their own, over the line with the name."""
    out = []
    for n, (name, row, apart) in enumerate(rows):
        y = 130 + 16 * n
        out.append((50, y, name))
        out += [(-x, y - (6 if k in apart else 0), money(v)) for k, (x, v) in enumerate(zip(SIX, row))]
    return out


def test_a_row_printed_on_two_lines_is_one_row(tmp_path):
    """EXIM 2025Q4 prints "2 Sanayi" with one figure, and the others on a line of their own above it."""
    rows = [("Tarim", range(1101, 1107), ()), ("Sanayi", range(2101, 2107), (0, 1, 2, 3, 4)), *((f"Hizmet {t}", range(3001 + k, 3007 + k), ()) for k, t in zip((0, 100, 200, 300), "ABCD"))]
    P = write(tmp_path / "two.pdf", *six(rows))(1)
    line = next(x for x in P.lines if "sanayi" in x["tokens"])
    assert len(line["figures"]) == 6 and len(P.lines) == 6
    cut = [dict(label="", cells=[None, 2.0, 3.0, 4.0, 5.0, 6.0], header=1, line=1), dict(label="Sanayi", cells=[1.0, *[None] * 5], header=1, line=2)]
    G._join_line_above(cut, 6)
    assert len(cut) == 1 and cut[0]["label"] == "Sanayi" and cut[0]["cells"] == [1, 2, 3, 4, 5, 6]
    two = [dict(label="", cells=[None, 2.0, 3.0, None, None, 6.0], header=1, line=1), dict(label="Sanayi", cells=[1.0, *[None] * 5], header=1, line=2)]
    G._join_line_above(two, 6)
    assert len(two) == 2  # two cells stay empty: nothing says that the lines belong together


# ---------------------------------------------------------------- columns
def test_figures_printed_in_the_middle_of_their_columns(tmp_path):
    """EMLAK: dashes, 106 and 30,196,261 stand one under the other by their middles, not by their right edges."""
    figures = [[4210, 1305, 3127, 916], [27180604, 0, 1893, 477], [0, 248, 10121012, 0], [5, 21570000, 6032, 17520752]]
    printed = [(x - 8, y, t) for y, group in ((100, ("Cari", "Cari", "Onceki", "Onceki")), (114, ("TP", "YP", "TP", "YP"))) for x, t in zip(AT, group)]
    printed += [(50, 130 + 14 * n, t.replace("ı", "i")) for n, t in enumerate(NAMES)]
    printed += [(x - fitz.get_text_length(money(v), "helv", 9) / 2, 130 + 14 * n, money(v)) for n, row in enumerate(figures) for x, v in zip(AT, row)]
    seen = V.print_check(write(tmp_path / "middle.pdf", *printed), table(), result(figures), END)
    assert all(yes for yes, *_ in seen.values())
    spans = {1: {0: [(289, 291), (284, 296)], 1: [(275, 306), (276, 305)]}}
    rows = [dict(cells=[106.0, None], header=1), dict(cells=[None, 30196261.0], header=1)]
    G._join_split_columns(rows, spans)
    assert [r["cells"] for r in rows] == [[106, None], [30196261, None]]


def test_a_column_the_page_does_not_print_gives_up_its_figures(tmp_path):
    """ANADOLU prints no column for securitisations; what it prints there is market risk."""
    form = ["Kredi riski", "Karşı taraf riski", "Menkul kıymetleştirme", "Piyasa riski"]
    printed = [(-x, 110, t) for x, t in zip((260, 345, 430), ("Kredi riski", "Karsi taraf riski", "Piyasa riski"))]
    printed += [(50, 130 + 14 * n, t.replace("ı", "i")) for n, t in enumerate(NAMES)]
    printed += [(-x, 130 + 14 * n, money(v)) for n, row in enumerate(FIGURES) for x, v in zip((260, 345, 430), row)]
    pages = write(tmp_path / "three.pdf", *printed)
    B = table(columns=[dict(no=n, label=t, period=None, currency=None) for n, t in enumerate(form, 1)], period="cari")
    B["at"] = {n: attrs(t, END) for n, t in enumerate(form, 1)}
    r = result([row[:3] for row in FIGURES])
    better = V.right_columns(pages, B, r, END, unsure=True)
    assert better and {c for _, c in better["cells"]} == {1, 2, 4} and better["cells"][0, 4] == 3127


def test_row_numbers_with_two_of_them_exchanged_are_no_column():
    """ICBCT 2021Q4 numbers its risk classes 1 to 15, 17, 16, 18: that was read as the 0% column."""
    numbers = [*range(1, 16), 17, 16, 18]
    M = [[float(n), 1000.0 * n, 2000.0 * n] for n in numbers]
    assert trim([0, 1, 2], M, 2, {"cols": {0: attrs("%0")}}) == [1, 2]
    M = [[float(n * 7 % 19), 1000.0 * n, 2000.0 * n] for n in numbers]
    assert 0 in trim([0, 1, 2], M, 3, {"cols": {0: attrs("%0")}})


def test_row_numbers_that_only_some_names_begin_with():
    """TFKB centres "4" beside a name of two lines and prints "7 Kurumsal alacaklar" on one."""
    numbers = [4, 6, 7, 8, 11, 16, 17]
    labels = ["bankalarından alacaklar", "Bankalardan", "7 Kurumsal alacaklar", "8 Perakende", "Tahsili gecikmiş", "16 Hisse senedi", "17 Diğer"]
    M = [[float(n), 1000.0 * n, 2000.0 * n] for n in numbers]
    assert trim([0, 1, 2], M, 3, {"cols": {0: attrs("Cari Dönem %0")}}, labels) == [1, 2]
    labels[2] = "5 Kurumsal alacaklar"  # a name that begins with another number: no numbering
    assert 0 in trim([0, 1, 2], M, 3, {"cols": {0: attrs("Cari Dönem %0")}}, labels)


def test_columns_the_heading_cannot_tell_apart_are_taken_in_their_order():
    """ISCTR names two columns of the balance sheet map alike and runs two others together; it was left unread."""
    B = next(t for t in load_catalogue() if t["id"] == "ek-4")
    printed = [
        "Konsolidasyon Kapsamındaki TMS Uyarınca Değerlenmiş Tutar", "Yasal Konsolidasyon Kapsamındaki TMS Uyarınca Değerlenmiş Tutar",
        "Kredi Riskine Tabi", "Karşı Taraf Kredi Riskine Tabi", "Menkul Kıymet Pozisyonları Piyasa Riskine Tabi",
        "Sermaye Yükümlülüğüne Tabi Olmayan veya Sermayeden İndirilen",
    ]
    heading = {"cols": {k: attrs(t) for k, t in enumerate(printed)}, "period": None}
    columns, how = mapcols(B, heading, list(range(6)))
    assert how == "sıra+" and list(columns.values()) == list(range(6))


@pytest.mark.parametrize("under, period", [(("Oran",), None), (("Vadesiz", "Kisa Vadeli", "Uzun Vadeli", "Toplam"), "cari")])
def test_a_small_table_under_this_one_says_nothing_about_its_period(under, period):
    """ALBRK prints "Önceki Dönem  Oran" over four lines right under the prior year's funding ratio."""
    at = (300, 360, 420, 480)
    row = lambda y, *names: [(x - 30, x, t) for x, t in zip(at[-len(names):], names)]  # noqa: E731
    words_ = {1: row(1, "Vadesiz", "Kisa Vadeli", "Uzun Vadeli", "Toplam"), 9: [(50, 120, "Onceki Donem"), *row(9, *under)]}
    lines = {k: (" ".join(w[2] for w in v), 50, 500, 100.0 + 12 * k) for k, v in words_.items()}
    spans = {1: {k: [(x - 30, x)] * 4 for k, x in enumerate(at)}, 2: {4 - len(under) + k: [(x - 30, x)] * 4 for k, x in enumerate(at[-len(under):])}}
    seen = G._headers({1: [1], 2: [9]}, spans, lines, words_, 0, END)
    assert seen[1]["period"] == period


# ---------------------------------------------------------------- lines and sums
def test_a_number_at_the_end_of_a_name_is_no_row_of_figures(tmp_path):
    """SKBNK: "... toplam risk tutarı (4 ve 5", and on the next line "inci satırların toplamı) 2,522,016"."""
    P = write(tmp_path / "end.pdf", (50, 100, "toplam risk tutari (4 ve 5"), (50, 112, "inci satirlarin toplami)"), (-400, 112, "2.522.016"))(1)
    assert [x["data"] for x in P.lines] == [False, True]


def test_rounded_gaps_add_up_to_nothing():
    """ICBCT: the seven liquidity gaps, each rounded, miss their total "-" by a few thousand."""
    rules = {"t": {"down": [], "across": [{"total": 4, "parts": [1, 2, 3]}]}}
    near = {(0, 1): 500000.0, (0, 2): -300000.0, (0, 3): -199993.0, (0, 4): 0.0}
    assert [holds for _, holds, _ in V.identities(rules, table(), near)] == [False]  # three parts: too few to tell
    five = table(cols=[1, 2, 3, 4, 5])
    rules = {"t": {"down": [], "across": [{"total": 5, "parts": [1, 2, 3, 4]}]}}
    near = {(0, 1): 500000.0, (0, 2): -300000.0, (0, 3): -300000.0, (0, 4): 100007.0, (0, 5): 0.0}
    assert [holds for _, holds, _ in V.identities(rules, five, near)] == [True]
    assert [holds for _, holds, _ in V.identities(rules, five, near | {(0, 4): 101000.0})] == [False]


# ---------------------------------------------------------------- capture
def captured(rows):
    return [(100.0 + 12 * n, [(x0, x1, t) for x0, x1, t in row]) for n, row in enumerate(rows)]


def test_a_page_title_does_not_end_the_table_under_it():
    """ISCTR 2024Q3: "30 Eylül 2024 Tarihli ... 32" opened the block, and its "30" stood left of every name."""
    title = [(50, 60, "30"), (62, 90, "Eylül"), (92, 110, "2024"), (112, 140, "Tarihli"), (380, 390, "32")]
    row = lambda name, *v: [(50, 120, name), *((x - 40, x, t) for x, t in zip((230, 310, 390), v))]  # noqa: E731
    lines = captured([title, row("Bankalar", "8.412.847", "4.192.964", "30.653.525"), row("(*)"), row("Alacaklar"), row("Gerçeğe"), row("Krediler", "1.294.237", "9.469.431", "8.069.394")])
    assert C._only_blank_rows(lines, [0, 1], 5, frozenset())
    wide = captured([title, row("Bankalar", "8.412.847", "4.192.964", "30.653.525"), [(50, 300, "Uzun bir cümle")], row("Alacaklar"), row("Gerçeğe"), row("Krediler", "1.294.237", "9.469.431", "8.069.394")])
    assert not C._only_blank_rows(wide, [0, 1], 5, frozenset())


@pytest.mark.parametrize("line, figures", [
    ("(****) - 68.129 415.299 (1.250)", True), ("(*) 31.12.2025 itibarıyla 1.250 TL", False), ("(**) Beklenen zarar karşılıkları", False), ("(*) 1.250", False),
])
def test_figures_after_a_note_mark_are_a_row(line, figures):
    """ODEA 2021Q4: the name of a row fills its line, and the note mark and the figures stand on the next one."""
    assert bool(C._ONLY_FIGURES.match(line)) is figures


def test_columns_of_the_drawn_table_are_the_ones_of_the_form():
    assert len(COLUMNS) == len(AT)


# ---------------------------------------------------------------- which period, and which heading
def movements(tmp_path, second="Cari Donem Sonu: 31 Aralik 2024", step=12):
    """AKBNK's movement table: this year's block, and under it last year's with "Cari Dönem" over its rows again."""
    rows = [("Dönem başı", 3118, 4705), ("İktisap edilenler", 1647, 6541), ("Transfer edilenler", 8243, 2114)]
    printed, y = [], 100
    for heading, more in (("Cari Donem Sonu: 31 Aralik 2025", 0), (second, 1000)):
        printed.append((50, y, heading))
        for n, (name, *values) in enumerate(rows, 1):
            y += 12 if n < 2 else step
            printed += [(50, y, name), *((-x, y, money(v + more)) for x, v in zip((300, 400), values))]
        y += 40
    return write(tmp_path / f"{len(second)}-{step}.pdf", *printed)


def test_the_year_under_the_same_words_tells_the_prior_block(tmp_path):
    page = movements(tmp_path)(1)
    heads = [line["words"] for line in page.lines if any(w[2] == "Sonu:" for w in line["words"])]
    assert [V._period_marks(words, END) for words in heads] == [["cari"], ["onceki"]]
    alone = write(tmp_path / "alone.pdf", (50, 100, "Cari Donem Sonu: 31 Aralik 2024"))(1)
    assert V._period_marks(alone.lines[0]["words"], END) == []  # alone, the name or the year may be the slip


def test_a_heading_counts_over_rows_that_follow_it_without_a_break(tmp_path):
    page = movements(tmp_path)(1)
    last = len(page.lines) - 1
    assert V._without_a_break(page, last, END)
    page = movements(tmp_path, step=30)(1)  # the rows stand apart: another table may begin between them
    assert not V._without_a_break(page, last, END)
    asked = {1: {"period": "cari", "currency": None}, 2: {"period": "cari", "currency": None}}
    page = movements(tmp_path)(1)
    assert V._headings_agree(page, last, {1: 300.0, 2: 400.0}, asked, END) == {1: {"period": False}, 2: {"period": False}}


def test_a_note_under_the_table_above_is_no_period():
    lines = [words("31 Aralık 2024 (*)"), words("(*) Cari dönem içerisinde bir sınıflama bulunmamaktadır")]
    mine = [(1, "onceki"), (2, "onceki")]
    assert V._marks_agree(iter(lines), "period", mine, END) == {1: True, 2: True}
    lines[1] = words("Cari Dönem")  # a name and a date that contradict each other say nothing
    assert V._marks_agree(iter(lines), "period", mine, END) == {}


def test_a_period_over_the_first_rows_gives_way_to_the_dates_over_the_columns():
    """BURGAN: "Önceki Dönem   31 Aralık 2025   31 Aralık 2024", and "Cari Dönem" as the name of a row."""
    head = [*words("Önceki Dönem"), *words("31 Aralık 2025", 360), *words("31 Aralık 2024", 460)]
    lines = [words("Cari Dönem"), head]
    assert V._beside_the_columns(iter(lines), [(1, "cari"), (2, "onceki")], 420.0, END) == {1: True, 2: True}


def test_the_first_rows_name_in_the_line_of_the_headings(tmp_path):
    """YKBNK prints "A. Bilanço dışı ...   TP   YP   Toplam" over a row of the same name."""
    printed = [(50, 86, "Kredilere ilişkin bilgiler"), (-320, 100, "Cari Dönem"), (-460, 100, "Önceki Dönem")]
    printed += [(50, 114, "Nakit Krediler Bölüm"), *((-x, 114, t) for x, t in zip(AT, ("TP", "YP", "TP", "YP")))]
    for n, (name, row) in enumerate(zip(NAMES, FIGURES)):
        printed += [(50, 130 + 14 * n, name), *((-x, 130 + 14 * n, money(v)) for x, v in zip(AT, row))]
    seen = V.print_check(write(tmp_path / "first.pdf", *printed), table(), result(), END)
    assert {z[1] for z in seen.values()} == {True}


def test_the_second_block_of_a_page_may_stand_a_little_aside():
    """AKTIF prints the prior period's gap under the current one, its columns 4 to 12 points to the right."""
    named = {1: True, 2: True, 3: True}
    heads = {(4, "cari"): (named, {1: 233, 2: 279, 3: 324}, False), (4, "onceki"): ({}, {1: 242, 2: 289, 3: 328}, False)}
    assert V._carried((4, "onceki"), heads) == named
    heads[4, "onceki"] = ({}, {1: 253, 2: 299, 3: 344}, False)  # as near to the next column
    assert V._carried((4, "onceki"), heads) == {}


def test_a_first_row_keeps_its_own_name_beside_a_heading():
    """FIBA: "I. MEVDUAT" stands as near to "TP YP Toplam" as the names of other rows to their figures."""
    lines = [("31 Aralık 2025 itibarıyla", 90, False), ("TP YP Toplam", 101, False), ("I. MEVDUAT", 112, True), ("II. KREDİLER", 124, True)]
    page = type("P", (), {"lines": [dict(tokens=V._words(t), y=float(y), data=d) for t, y, d in lines]})
    assert V._words("I. MEVDUAT") in V._set_apart(page, 2)


def test_the_longer_reading_takes_the_rows_of_a_summary():
    """AKBNK: "Maddi duran varlıklar özeti" is the last three rows of the table of movements."""
    T = [dict(id="ek-1", size=3, extra=True, rows=[]), dict(id="ek-2", size=8, extra=True, rows=[])]
    rows = {(0, q) for q in range(8)}

    def reading(score, used, **more):
        pairs = [(n, q) for n, (_, q) in enumerate(sorted(used))]
        return dict(score=score, used=used, ok=True, how=["başlık"], heading=0.5, coverage=1.0, full=1, page=1, start=min(used), pairs=pairs) | more

    G_ = [dict(page=1, n_cols=2, rows=[dict(cells=None, label="")] * 8, headers={}, context="")]
    found = [[reading(1.4, {(0, 5), (0, 6), (0, 7)})], [reading(0.9, rows)]]
    for x in (x for f in found for x in f):
        x |= dict(maps={}, rows=[], more=[])
    chosen, _ = _assign(T, G_, found, set())
    assert chosen[1]["used"] == rows


# ---------------------------------------------------------------- rows at the end of a table
def rows_read(path, rows, at=(300, 400, 500), **more):
    """What the capture keeps in tables of a page of (name, figures…) rows, one line each."""
    printed = []
    for n, (name, *figures) in enumerate(rows):
        printed += [(50, 100 + 12 * n, name), *((-x, 100 + 12 * n, v) for x, v in zip(at, figures) if v)]
    write(path, *printed)
    page = C.capture_document(path, **more).pages[0]
    return [line.text for line in page.lines if line.block_id]


LOANS = [
    ("Krediler (Brüt)", "8.181.404", "9.451.895", "16.665.202"), ("Karsilik (-)", "4.351.824", "6.094.765", "14.388.123"),
    ("Krediler (Net)", "3.829.580", "3.357.130", "2.277.079"),
]


def test_last_rows_with_one_figure_are_kept(tmp_path):
    """ISCTR prints "Diğer Krediler" for the fifth group only, under three rows without figures."""
    rows = [*LOANS, ("Bankalar (Brüt)",), ("Karsilik (-)",), ("Bankalar (Net)",), ("Diger Krediler", "", "", "130.995"), ("Karsilik (-)", "", "", "112.974")]
    assert any("112.974" in t for t in rows_read(tmp_path / "a.pdf", rows, small=True))
    assert not any("112.974" in t for t in rows_read(tmp_path / "b.pdf", rows))  # the shared capture is as it was
    said = [*LOANS, ("Bu tutarin icindeki karsilik geçen yil sonu itibariyla 112.974",)]
    assert not any("112.974" in t for t in rows_read(tmp_path / "c.pdf", said, small=True))


def test_a_list_under_the_table_does_not_cost_the_table(tmp_path):
    """BURGAN names the seventeen columns of its table in a numbered list right under the total."""
    at = (250, 310, 370, 430, 490)
    table_rows = [(name, "8.181.404", "-", "9.451.895", "-", "16.665.202") for name in ("Yurtiçi", "Avrupa", "ABD", "Toplam")]
    rows = [*table_rows, *((f"{n}. Alacak sinifi",) for n in range(1, 14))]
    assert len([t for t in rows_read(tmp_path / "a.pdf", rows, at, small=True) if "9.451.895" in t]) == 4


def test_a_note_mark_is_not_the_first_figure_of_a_row():
    """TSKB: "Tutar (1)   51.646.695", and the names of the next row stand under the "(1)"."""
    row = lambda name, *v: [(50, 75, name), (78, 90, "(1)"), *((x - 40, x, t) for x, t in zip((230, 310, 390), v))]  # noqa: E731
    lines = captured([row("Tutar", "51.646.695", "21.699.368", "17.509.688"), [(50, 95, "Azaltımı")], [(50, 99, "Sonrası")], [(50, 70, "Riski")], row("Tutar", "51.646.696", "21.699.368", "21.877.857")])
    assert C._only_blank_rows(lines, [0], 4, frozenset())


def test_rows_are_put_right_beside_a_figure_the_page_does_not_print(tmp_path):
    """The check also notes where it found a misread figure; that note is not about a name (the first long run fell over it)."""
    r = result()
    r["cells"][0, 1] = 1305.0
    assert V.right_rows(V.page_reader(draw(tmp_path / "x.pdf")), table(), r, END) is None
