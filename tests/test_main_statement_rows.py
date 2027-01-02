"""Rows of the main statements that were lost, and figures the banks misprinted (found 2027-01-02).

A row nobody read leaves no figure to doubt: the total of a balance sheet, the net profit of TEB 2025Q2 and the lease
liabilities of three participation banks were missing or stood in another row. Each test is the lines of one report.
"""

from __future__ import annotations

import re
import sqlite3

import pytest

from src.audit_reports import note_table_grid as G
from src.audit_reports import statement_tables as S
from src.audit_reports.note_table_headers import headerlike, odd_marks, parted


# ---------------------------------------------------------------- figures with the wrong marks
@pytest.mark.parametrize(
    "text, value",
    [
        ("3.872,238", 3872238), ("(33.,639)", -33639), ("158..727", 158727), ("23,.075.773", 23075773),
        ("1.234,56", None), ("12,345", None), ("1.234.567", None), ("1.000,5", None), ("31.12.2023", None),
    ],
)  # fmt: skip
def test_mixed_and_doubled_marks_are_amounts_in_full(text, value):
    assert odd_marks(text) == value


def test_two_figures_without_a_blank_are_two():
    """ALBRK 2023Q2: "304.009.803120.914.499" is the TL and the currency column."""
    left, right = parted((0.0, 100.0, "304.009.803120.914.499"))
    assert (left[2], right[2]) == ("304.009.803", "120.914.499") and left[1] == right[0] == 50.0
    assert parted((0, 9, "4,949,10524,510,933"))[1][2] == "24,510,933"
    assert parted((0, 9, "1.234.567")) is None


def cells_of(*lines):
    """lines: (text of the line, [(column, text, value)])"""
    con = sqlite3.connect(":memory:")
    con.execute("create table bank_audit_document_lines (page, line_order, text, block_id)")
    con.execute("create table bank_audit_document_cells (page, line_order, cell_index, col_index, x0, x1, text, is_numeric, value)")
    for ln, (text, cells) in enumerate(lines):
        con.execute("insert into bank_audit_document_lines values (1,?,?,1)", (ln, text))
        for n, (col, t, v) in enumerate(cells):
            con.execute("insert into bank_audit_document_cells values (1,?,?,?,?,?,?,1,?)", (ln, n, col, 100 * n, 100 * n + 40, t, v))
    got = G._cells_by_line(con)
    return [[v for *_, v in got[1, ln]] for ln in range(len(lines))]


USUAL = [(f"Satır {n}", [(1, "7,865", 7865.0), (2, "12,004", 12004.0)]) for n in range(4)]


def test_a_bracket_the_bank_forgot_to_close_is_a_minus_except_in_a_sentence():
    *_, table, sentence = cells_of(
        *USUAL,
        ("Diğer (23,476 1,005", [(1, "(23,476", 23476.0), (2, "1,005", 1005.0)]),
        ("net (155,234 TL olarak) ayrılmıştır", [(1, "(155,234", 155234.0)]),
    )
    assert table == [-23476.0, 1005.0] and sentence == [155234.0]


def test_one_figure_with_the_other_mark_is_an_amount_where_the_column_holds_amounts():
    """ANADOLU 2020Q3: "(18.771)" among figures like 7,865; earnings per share and ratios keep their decimals."""
    *_, slip, share, ratio = cells_of(
        *USUAL,
        ("Diğer (18.771) 1,005", [(1, "(18.771)", -18771.0), (2, "1,005", 1005.0)]),
        ("Hisse başına kâr 5.331", [(1, "5.331", 5331.0)]),
        ("Sermaye yeterliliği oranı 2.632", [(1, "2.632", 2632.0)]),
    )
    assert slip[0] == -18771.0 and share == [5.331] and ratio == [2.632]


# ---------------------------------------------------------------- names over several lines
def line(text, label=None, row=1, block=1):
    return (text, text if label is None else label, block, row)


def test_the_middle_line_of_a_name_belongs_to_the_row():
    """EMLAK: "14.3 Kâr veya Zararda …" / "Birikmiş" / "Diğer Kapsamlı Gelirler 2.987": the capture left the middle out."""
    lines = {
        1: line("14.3 Kâr veya Zararda Yeniden Sınıflandırılmayacak"),
        2: line("Birikmiş", row=None, block=None),
        3: line("Diğer Kapsamlı Gelirler veya Giderler 2.987", "Diğer Kapsamlı Gelirler veya Giderler"),
    }
    words = {ln: [(0.0, 9.0, w) for w in lines[ln][0].split()] for ln in lines}
    assert list(G._logical_rows(lines, words, 1, 1, 3).values()) == [[1, 2, 3]]
    for middle, whole in (("(2)", [[1, 2, 3]]), ("2.1 Krediler", None)):  # a note mark (TSKB); a row of its own
        lines[2] = line(middle, row=None, block=None)
        words[2] = [(0.0, 9.0, w) for w in middle.split()]
        got = list(G._logical_rows(lines, words, 1, 1, 3).values())
        assert got == whole if whole else [1, 2, 3] not in got


def test_the_heading_of_the_next_part_is_not_in_the_row_above():
    """AKBNK 2026Q3: "2.9Diğer" / "(26.902) (2.450)" / "C. FİNANSMAN FAALİYETLERİNE İLİŞKİN …" were one row."""
    lines = {1: line("2.9Diğer"), 2: line("(26.902) (2.450)", ""), 3: line("C.FİNANSMAN FAALİYETLERİNE İLİŞKİN NAKİT AKIŞLARI")}
    words = {ln: [(0.0, 9.0, w) for w in lines[ln][0].split()] for ln in lines}
    assert sorted(G._logical_rows(lines, words, 1, 1, 3).values()) == [[1, 2], [3]]


@pytest.mark.parametrize(
    "above, expected",
    [
        (("VII. KİRALAMA İŞLEMLERİNDEN", "VII."), "VII. KİRALAMA İŞLEMLERİNDEN YÜKÜMLÜLÜKLER"),
        (("XII. SERMAYE BENZERİ BORÇLANMA (5.2.11.) - 11,300,231 11,300,231", "XII."), "XII. SERMAYE BENZERİ BORÇLANMA YÜKÜMLÜLÜKLER"),
        (("1.1 Nakit ve", "1.1 Nakit ve"), "1.1 Nakit ve YÜKÜMLÜLÜKLER"),
    ],
)
def test_a_name_of_two_lines_keeps_its_first_line(above, expected):
    lines = {1: line(*above), 2: line("YÜKÜMLÜLÜKLER 158 -", "YÜKÜMLÜLÜKLER")}
    assert G._label("r", [1, 2], 1, lines, {}, {(1, 1): [], (1, 2): []}) == expected


def rows_of(*printed):
    return [dict(label=label, cells=None if cells is None else list(cells), header=1, line=i) for i, (label, cells) in enumerate(printed)]


CODED = [(f"{n}.{m} Satırın adı", (1000.0 + n, 2000.0, 3000.0 + m, 4000.0)) for n in (1, 2, 3) for m in (1, 2, 3, 4)]


def test_figures_without_a_name_take_the_numbered_name_under_them():
    """TEB 2025Q2: "(IV-8) 6,567,571 …" stood four points above "XXV. DÖNEM NET KARI/ZARARI" and the net profit was nobody's."""
    rows = rows_of(*CODED, ("(IV-8)", (6567571.0, 5830418.0, 3869985.0, 2489739.0)), ("XXV. DÖNEM NET KARI/ZARARI", None), ("25.1 Grubun Kârı", (1.0, 2.0, 3.0, 4.0)))
    G._join_coded(rows, 4)
    assert [r["label"] for r in rows[-2:]] == ["XXV. DÖNEM NET KARI/ZARARI", "25.1 Grubun Kârı"] and rows[-2]["cells"][0] == 6567571.0
    rows = rows_of(*[(name[4:], cells) for name, cells in CODED], ("(IV-8)", (6.0, 5.0, 3.0, 2.0)), ("XXV. DÖNEM NET", None), ("25.1 Grubun", (1.0, 2.0, 3.0, 4.0)))
    G._join_coded(rows, 4)
    assert rows[-3]["label"] == "(IV-8)"  # where the rows carry no numbers nothing says so


def test_a_dash_beside_the_name_and_the_rest_of_the_row_under_it():
    """VAKBN 2021Q2, equity: "V. Nakden Gerçekleştirilen -" over the other fifteen figures of the row."""
    rows = rows_of(*CODED, ("V. Nakden Gerçekleştirilen", (None, None, 0.0, None)), ("Sermaye Artırımı", (1405622.0, 5579361.0, None, 6984983.0)))
    G._join_coded(rows, 4)
    assert rows[-1]["label"] == "V. Nakden Gerçekleştirilen Sermaye Artırımı" and rows[-1]["cells"] == [1405622.0, 5579361.0, 0.0, 6984983.0]


def test_a_numbered_name_on_three_lines():
    """EMLAK 2024Q3: "14.4 Kâr veya Zararda …" / "Diğer" / "Kapsamlı Gelirler …  395.094": the row was nobody's."""
    rows = rows_of(*CODED, ("3.5 Kâr veya Zararda Sınıflandırılacak", (0.0, None, None, None)), ("Diğer", None), ("Kapsamlı Gelirler veya Giderler", (None, 395094.0, 2.0, 3.0)))
    G._join_coded(rows, 4)
    assert rows[-1]["label"].split() == "3.5 Kâr veya Zararda Sınıflandırılacak Diğer Kapsamlı Gelirler veya Giderler".split()
    assert rows[-1]["cells"] == [0.0, 395094.0, 2.0, 3.0] and len(rows) == len(CODED) + 1


def test_a_stray_dash_beside_the_first_line_gives_way_to_the_figure_under_it():
    """TSKB 2023Q3: "16.4 Diğer -" over "Kâr Yedekleri 5 - 7 8"."""
    rows = rows_of(*CODED, ("3.5 Diğer Sermaye", (0.0, None, None, None)), ("Yedekleri", (5.0, 0.0, 7.0, 8.0)))
    G._join_coded(rows, 4)
    assert rows[-1]["label"] == "3.5 Diğer Sermaye Yedekleri" and rows[-1]["cells"] == [5.0, 0.0, 7.0, 8.0]
    two = [(f"1.{n}. Satırın adı", (float(n), 10.0)) for n in range(1, 12)]  # the profit distribution: a row of dashes is a row
    rows = rows_of(*two, ("1.12 Zorunlu yasal fonlar (-)", (0.0, 0.0)), ("B. Dağıtılabilir net dönem kârı", (100882.0, 90621.0)))
    G._join_coded(rows, 2)
    assert len(rows) == 13


def test_a_line_with_nothing_but_a_note_number_is_the_rest_of_the_name():
    """VAKIFK 2021Q4: "Değer Farkı Kar Zarara Yansıtılan Kısmı (2)" stood under the figures of 6.1 and passed for a row."""
    rows = rows_of(*[(f"{n}. Satırın adı", (-float(n), 1000.0, 2000.0)) for n in (1, 2, 3)], ("6.1 Türev", (None, 256292.0, 220497.0)), ("Değer Farkı Kısmı", (-2.0, None, None)))
    G._only_a_note(rows)
    assert rows[-1]["cells"] is None and rows[-1]["inline"] and rows[-2]["cells"][1] == 256292.0
    rows = rows_of(("Kur farkı", (-500.0, 1.0)), ("Faiz farkı", (-700.0, 2.0)), ("Diğer farklar", (-2.0, None)))  # a column of amounts
    G._only_a_note(rows)
    assert rows[-1]["cells"] == [-2.0, None]


def test_a_numbered_row_that_is_only_called_other_is_no_heading():
    words = lambda text: [(60.0 * n, 60.0 * n + 20, t) for n, t in enumerate(text.split())]  # noqa: E731
    assert not headerlike(words("2.9 Diğer -")) and not headerlike(words("3.6 Diğer (+/-) - 8"))
    assert headerlike(words("Cari Dönem Önceki Dönem"))


# ---------------------------------------------------------------- the closing row
FORM = [dict(code=c, name=n) for c, n in (("I", "mevduat"), ("II", "alinan krediler"), ("XVI", "ozkaynaklar"), ("16.6", "donem net kar veya zarari"), ("", "yukumlulukler toplami"))]


def printed(*rows):
    return [dict(grid=0, code=S._code(label), names=[S._name(label)], row=dict(label=label, cells=list(cells))) for label, cells in rows]


BODY = [("I. MEVDUAT", (1.0, 2.0, 3.0)), ("II. ALINAN KREDİLER", (1.0, 2.0, 3.0)), ("XVI. ÖZKAYNAKLAR", (1.0, 2.0, 3.0)), ("16.6 Dönem Net Kâr veya Zararı", (1.0, 2.0, 3.0))]


@pytest.mark.parametrize("last", ["", "PASİF TOPLAMI", "YÜKÜMLÜLÜKLER TOPLAMI İlişikteki açıklama ve dipnotlar bu finansal tabloların", "İlişikteki açıklama ve"])
def test_the_total_is_read_also_when_its_name_is_lost_or_another(last):
    pairs = S._pair_rows(FORM, printed(*BODY, (last, (3.0, 6.0, 9.0))))
    assert pairs[-1][:2] == (4, 4)
    pairs = S._pair_rows(FORM, printed(*BODY, ("16.7 Azınlık Payları", (1.0, 1.0, 2.0)), ("", (3.0, 6.0, 9.0))))
    assert pairs[-1][:2] == (4, 5)  # a row of the bank's own before it (ANADOLU 2020)


def test_a_row_with_a_name_or_without_its_figures_is_not_the_total():
    assert len(S._pair_rows(FORM, printed(*BODY, ("Nazım hesaplar", (3.0, 6.0, 9.0))))) == 4
    assert len(S._pair_rows(FORM, printed(*BODY, ("", (None, None, 5.0))))) == 4


def test_whole_numbers_are_no_earnings_per_share():
    """AKBNK 2026Q3: "(IV-g) (17) (15)" under the net profit are the minorities' share."""
    form = [*FORM[:3], dict(code="XXV", name="donem net kari/zarari"), dict(code="", name="hisse basina kar / zarar")]
    body = [*BODY[:3], ("XXV. DÖNEM NET KARI/ZARARI", (5.0, 6.0, 7.0))]
    assert len(S._pair_rows(form, printed(*body, ("(IV-g)", (-17.0, -15.0, -3.0))))) == 4
    assert S._pair_rows(form, printed(*body, ("0,11543 0,02332 0,1", (0.11543, 0.02332, 0.1))))[-1][:2] == (4, 4)


def test_a_note_reference_hides_no_name():
    """ICBCT 2020Q4: "1.1.9 Diğer (5.VI.3)  515,105  3,064" found no row."""
    assert S._name("1.1.9 Diğer (5.VI.3)") == "diger"


def test_a_row_the_bank_names_and_leaves_empty_keeps_its_name():
    B = dict(rows=[(1, "I. MEVDUAT"), (2, "II. ALINAN KREDİLER"), (3, "2.1.Hataların Düzeltilmesinin Etkisi"), (4, "III. DİĞER")])
    rows = [dict(label="II. ALINAN KREDİLER", cells=None), dict(label="2.1 Hataların Düzeltilmesinin Etkisi", cells=[2.1, None]), dict(label="III. DİĞER", cells=[None, 5.0])]
    r = dict(cells={(1, 2): 5.0}, source={(1, 2): (9, 3)})
    assert S._blank_rows(B, r, [dict(page=9, rows=rows), dict(page=10, rows=[dict(label="III. DİĞER", cells=None)])]) == {
        2: "II. ALINAN KREDİLER", 3: "2.1 Hataların Düzeltilmesinin Etkisi",
    }


def _cells(con_rows, lines):
    con = sqlite3.connect(":memory:")
    con.execute("create table bank_audit_document_cells(page,line_order,cell_index,col_index,x0,x1,text,is_numeric,value)")
    con.execute("create table bank_audit_document_lines(page,line_order,text,block_id)")
    con.executemany("insert into bank_audit_document_lines values(1,?,?,1)", lines)
    con.executemany("insert into bank_audit_document_cells values(1,?,?,?,?,?,?,1,?)", con_rows)
    return G._cells_by_line(con)


def test_a_column_of_liras_with_three_decimals_keeps_them():
    """TEB prints its shareholders' TL as 1,212,414,500.002: five of the column's six figures have the other mark last."""
    printed = ["1,212,414,500.002", "518,342,498.520", "467,879,148.835", "5,253,352.000", "500,500.643", "2,204,390,000"]
    values = [float(t.replace(",", "")) for t in printed]
    out = _cells([(k, 0, 0, 100, 160, t, v) for k, (t, v) in enumerate(zip(printed, values))], [(k, f"Ortak {t}") for k, t in enumerate(printed)])
    assert [out[1, k][0][3] for k in range(6)] == values
    # one such figure among others is a slip of the marks: 2.681,499 is 2,681,499 (ANADOLU)
    printed = ["206,675", "2,473,626", "2.681,499"]
    out = _cells([(k, 0, 0, 100, 160, t, 0.0) for k, t in enumerate(printed)], [(k, t) for k, t in enumerate(printed)])
    assert out[1, 2][0][3] == 2681499


def test_zeros_behind_the_other_mark_count_only_if_the_row_adds_up_with_them():
    """EXIM 2026Q1: 101.322 + 417.394 + 804.120,000 + 61.837 makes 1.384.673, so the zeros are decimals."""
    row = ["101.322", "417.394", "804.120,000", "61.837", "1.384.673"]
    def read(row):
        cells = [(0, k, k, 50 * k, 50 * k + 40, t, float(t.replace(".", "").replace(",", "."))) for k, t in enumerate(row)]
        return [c[3] for c in _cells(cells, [(0, " ".join(row))])[1, 0]]
    assert read(row)[2] == 804120
    assert read([*row[:4], "804.700.553"])[2] == 804120000


@pytest.mark.parametrize("line, beside, value", [
    ("Diğer 18.771", "", 18771),
    ("18.771 9,104", "Diğer", 18771),
    ("3.1 Hisse senedi sahiplerine 0.125", "", 0.125),  # earnings per share at the foot of the profit distribution table (AKTIF, ZIRAAT)
    ("2.500 2.500", "a) Sermaye koruma tamponu oranı (%)", 2.5),  # TSKB prints the ratio's name on the line above
    ("Yönetmeliğin 4 üncü maddesinin birinci 8.615", "fıkrası uyarınca hesaplanacak tutarın risk ağırlıklı varlıklar tutarına oranı (%)", 8.615),  # GARAN
])
def test_a_single_figure_with_the_other_mark_is_an_amount_unless_its_row_is_a_ratio(line, beside, value):
    lines = ["Nakit 7,865", "Krediler 1,204,557", "Menkul 33,120", line, beside]
    cells = [(k, c, c, 300 + 80 * c, 340 + 80 * c, t, 0.0) for k, text in enumerate(lines) for c, t in enumerate(re.findall(r"\d+[.,]\d{3}[\d.,]*", text))]
    cells = [(*x[:6], float(x[5].replace(",", "")) if "," in x[5] else float(x[5].replace(".", ""))) for x in cells]
    got = _cells(cells, [(k, text) for k, text in enumerate(lines) if text])
    assert got[1, 3][0][3] == value


def test_only_lines_close_together_make_one_name():
    """A sentence, the heading of the columns and the first row stand 20 points apart; the lines of one name about 10."""
    name = {1: ("6.1 Türev Finansal Yükümlülüklerin Gerçeğe Uygun", "", 1, 7), 2: ("Değer Farkı Kâr Zarara Yansıtılan", "", None, None), 3: ("Kısmı 34 5.857", "Kısmı", 1, 7)}
    words = {1: [(60, 90, "6.1")], 2: [(75, 90, "Değer"), (95, 120, "Farkı")], 3: [(75, 90, "Kısmı")]}
    assert G._logical_rows(name, words, 1, 1, 3, {1: 100, 2: 108, 3: 116})["r", 7] == [1, 2, 3]
    assert [1, 2, 3] not in G._logical_rows(name, words, 1, 1, 3, {1: 100, 2: 122, 3: 144}).values()
