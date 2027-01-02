"""The footnote reader: a figure is accepted only under the heading the bank printed.

What these pin: heading meaning (period, currency, bucket, group, weight),
columns paired by heading and not by position, a swapped or contradicting
heading never read as the standard order, null apart from a printed dash, the
prior-period copy kept apart, rows the catalogue does not name kept as printed,
and the publication status refusing a table whose total does not hold.
"""

from __future__ import annotations

import pytest

from src.audit_reports import note_table_checks as K
from src.audit_reports import note_table_grid as grids
from src.audit_reports import note_tables as N
from src.audit_reports.note_table_grid import (
    _complete_periods,
    _headers,
    _heading_text,
    _join_halves,
    _label,
    _name_variants,
    subject_of,
)
from src.audit_reports.note_table_headers import (
    amounts_follow,
    attrs,
    bare,
    bucket,
    currency,
    group,
    headerlike,
    headerlines,
    periodof,
    phrases,
    sim,
    toks,
)

END = (2025, 12)


def grid(headings, rows, context="", page=1, period=None):
    """One printed table: headings are column texts, rows are (label, cells)."""
    cols = {i: attrs(t, END) for i, t in enumerate(headings)}
    made = [dict(label=label, cells=cells, header=1, line=i, variants=(label,)) for i, (label, cells) in enumerate(rows)]
    head = dict(cols=cols, period=period, text=" ".join(headings))
    return dict(
        page=page, block=1, n_cols=len(headings), rows=made, headers={1: head}, context=context, titled=True
    )


def table(columns, rows, heading, **more):
    """One catalogue table, the way `load_catalogue` returns it."""
    at = {i + 1: attrs(t, END) for i, t in enumerate(columns)}
    named = {a["period"] for a in at.values()} & {"cari", "onceki"}
    return {
        "id": "t",
        "name": heading,
        "section": "Aktif dipnotları",
        "period": None if len(named) == 2 else "cari",
        "heading": [heading],
        "at": at,
        "cols": list(at),
        "core": list(at),
        "rows": list(enumerate(rows)),
        "size": len(rows),
        "row_periods": [None if len(named) == 2 else "cari"] * len(rows),
        "sums": {"rows": True, "columns": True},
        "ratios": {"rows": [], "columns": []},
        **more,
    }


NAMES = ["Yurtiçi", "Yurtdışı", "Yurtdışı Merkez ve Şubeler", "Toplam"]
TITLE = "Bankalar hesabına ilişkin bilgiler"
BANKS = table(["Cari Dönem TP", "Cari Dönem YP", "Önceki Dönem TP", "Önceki Dönem YP"], NAMES, TITLE)


def read_one(B, *grids):
    return N.read_tables([B], list(grids), participation=False)[0]


# ---------------------------------------------------------------- headings
@pytest.mark.parametrize(
    "text, expected",
    [
        ("1 Aya Kadar", "<30"),
        ("3-12 Ay", "<360"),
        ("1 Yıla Kadar", "<360"),
        ("5 Yıl ve Üzeri", ">1800"),
        ("Vadesiz", "vadesiz"),
        ("Toplam", None),
    ],
)
def test_bucket(text, expected):
    assert bucket(text) == expected


def test_currency_and_period():
    assert currency("Cari Dönem YP") == "yp"
    assert currency("Diğer YP") == "dyp"
    assert currency("Türk Lirası") == "tp" and currency("MİLYON TÜRK LİRASI 30 Eylül 2026 Toplam") is None  # a unit, not a currency
    assert currency("Bin TL Cari Dönem YP") == "yp"
    assert periodof("31 Aralık 2024", END) == "onceki"
    assert periodof("31 Aralık 2025", END) == "cari"
    assert periodof("Cari Dönem Önceki Dönem", END) == "iki"


def test_stacked_period_words_stay_with_their_column():
    """KUVEYT 2026Q3: "Önceki" stands above "Dönem", beside a one-line "Cari Dönem"."""
    words = {
        1: [(150, 175, "Önceki"), (250, 275, "Önceki")],
        2: [(95, 112, "Cari"), (114, 135, "Dönem"), (150, 175, "Dönem"), (195, 212, "Cari")]
        + [(214, 235, "Dönem"), (250, 275, "Dönem")],
    }
    ext = {0: (100, 135), 1: (145, 180), 2: (200, 235), 3: (245, 280)}
    text = _heading_text([1, 2], words, ext, [0, 1, 2, 3])
    periods = [periodof(" ".join(text[k]), END) for k in range(4)]
    assert periods == ["cari", "onceki", "cari", "onceki"]
    assert periodof("Güvence limitini aşan Önceki Cari Dönem Dönem", END) == "onceki"


def test_merged_group_heading_names_no_single_group():
    assert attrs("III. Grup: Tahsil İmkanı Sınırlı")["group"] == "g3"
    assert attrs("IV. Grup: Tahsili Şüpheli V. Grup: Zarar Niteliğindeki")["group"] is None


def test_a_row_of_dashes_is_not_a_heading():
    words = [(0, 20, "Diğer"), (100, 104, "-"), (150, 154, "-"), (200, 204, "-")]
    assert not headerlike(words)
    assert headerlike([(100, 110, "TP"), (150, 160, "YP"), (200, 210, "TP"), (250, 260, "YP")])


@pytest.mark.parametrize(
    "line, expected",
    [
        ("Doğrudan Krediler | 974 | 93 | 795 | 54", True),  # ALBRK: read as column names, with the row below it
        ("Tahsil İmkanı Sınırlı Krediler İçin Ayrılanlar | 3 | 5", True),
        ("Cari Dönem (Net): 30 Eylül 2026 | 1 | 1 | 1", True),
        ("Karşılık Tutarı (-) | 40 | 74", True),
        ("Diğer (*) | (174) | (103)", True),
        ("4.2.2 Diğer (5.4.12) | 7 | 7 | 2 | 2", True),  # PASHA 2026Q3, income statement: the row was lost
        ("Diğer (2) | -299 | -99", True),  # TSKB
        ("ABD Doları | %10 | (58) | (121)", True),  # KUVEYT, VAKIFK
        ("Ticari Mevduat | 3 | 19 | 40 | 72", True),  # COLENDI: they rise, and name no columns
        ("Dönem | 1 | 2 | 3 | 4 | 1 | 2 | 3 | 4", False),
        ("Risk Ağırlığı | 0 | 10 | 20 | 50 | 100", False),
        ("Risk Sınıfları | (1) | (2) | (1) | (2)", False),
        ("Döviz Kuru | (1) | (2)", False),
        ("Vadesiz | 1-3 Ay | 3-12 Ay | Toplam", False),
        ("Cari Dönem | 2026 | 2025", False),
        ("Konsolide Olmayan Finansal Rapor | 25", False),
        ("Toplam 5", False),  # a note mark beside its word
        ("| 12 | 40 | 7", False),
    ],
)
def test_small_amounts_are_told_from_column_names(line, expected):
    """In million TL the first rows of a table may print nothing above 999."""
    words, x = [], 50.0
    for part in line.split("|"):
        for w in part.split():
            words.append((x, x + 4 * len(w), w))
            x += 4 * len(w) + 2.5
        x += 40
    assert amounts_follow(words) is expected
    assert not (expected and headerlike(words))


# ---------------------------------------------------------------- columns
ROWS = [("Yurtiçi", [10.0, 200.0, 30.0, 400.0]), ("Yurtdışı", [0.0, 7.0, None, 9.0])]
ROWS += [("Yurtdışı Merkez ve Şubeler", [1.0, 1.0, 1.0, 1.0]), ("Toplam", [11.0, 208.0, 31.0, 410.0])]


def test_reads_under_the_printed_heading():
    heads = ["Cari Dönem TP", "Cari Dönem YP", "Önceki Dönem TP", "Önceki Dönem YP"]
    r = read_one(BANKS, grid(heads, ROWS, TITLE))
    assert r["why"] == "okundu"
    assert [r["cells"][0, c] for c in (1, 2, 3, 4)] == [10, 200, 30, 400]
    assert r["source"][0, 1] == (1, 0)


def test_swapped_periods_follow_the_heading_not_the_position():
    heads = ["Önceki Dönem TP", "Önceki Dönem YP", "Cari Dönem TP", "Cari Dönem YP"]
    r = read_one(BANKS, grid(heads, ROWS, TITLE))
    assert [r["cells"][0, c] for c in (1, 2, 3, 4)] == [30, 400, 10, 200]


def test_a_contradicting_heading_is_not_read():
    r = read_one(BANKS, grid(["1 Aya Kadar", "3 Aya Kadar", "6 Aya Kadar", "Toplam"], ROWS, TITLE))
    assert r["cells"] == {}
    assert r["why"] != "okundu"


def test_missing_stays_missing_and_a_dash_is_zero():
    heads = ["Cari Dönem TP", "Cari Dönem YP", "Önceki Dönem TP", "Önceki Dönem YP"]
    r = read_one(BANKS, grid(heads, ROWS, TITLE))
    assert (1, 3) not in r["cells"]
    assert r["cells"][1, 1] == 0


def test_other_column_is_not_a_risk_weight():
    other, weight = attrs("Diğer"), attrs("%250")
    assert N.conflict(other, weight)
    assert not N.conflict(attrs("Diğerleri"), other)


def test_unlabelled_columns_are_held_back():
    r = read_one(BANKS, grid(["", "", "", ""], ROWS, TITLE))
    status, reasons = K.table_status(BANKS, {**r, "cells": r["cells"] or {(0, 1): 1.0}})
    assert status == "C" and "başlık doğrulanmadı" in reasons


def test_prior_copy_is_the_table_printed_below():
    current = table(["TP", "YP", "Toplam"], NAMES, TITLE)
    prior = {**current, "id": "t-onceki", "twin": 0, "period": "onceki", "row_periods": ["onceki"] * 4}
    rows = [(label, cells[:3]) for label, cells in ROWS]
    later = [(label, [5.0, 6.0, 11.0]) for label in NAMES]
    heads = ["TP", "YP", "Toplam"]
    first = grid(heads, rows, TITLE + " Cari Dönem", period="cari")
    second = grid(heads, later, TITLE + " Önceki Dönem", page=2, period="onceki")
    r = N.read_tables([current, prior], [first, second], participation=False)
    assert r[0]["page"] == 1 and r[1]["page"] == 2
    assert r[1]["cells"][0, 3] == 11


def test_a_name_printed_over_two_lines_is_kept_whole():
    g = grid(["Cari Dönem TP", "Cari Dönem YP", "Önceki Dönem TP", "Önceki Dönem YP"], ROWS, TITLE)
    g["rows"][2].update(label="Merkez ve Şubeler", variants=("Merkez ve Şubeler", "Yurtdışı Merkez ve Şubeler"))
    assert read_one(BANKS, g)["labels"][2] == "Yurtdışı Merkez ve Şubeler"


def test_rows_the_catalogue_does_not_name_are_kept():
    heads = ["Cari Dönem TP", "Cari Dönem YP", "Önceki Dönem TP", "Önceki Dönem YP"]
    rows = ROWS[:2] + [("Yatırım vekâleti", [3.0, 4.0, 5.0, 6.0])] + ROWS[2:]
    r = read_one(BANKS, grid(heads, rows, TITLE))
    assert [(e["after"], e["label"], e["values"][2]) for e in r["extra"]] == [(1, "Yatırım vekâleti", 4)]
    assert all(label != "Yatırım vekâleti" for label in r["labels"].values())


def test_participation_tables_are_not_sought_in_other_banks():
    only = {**BANKS, "only": "K"}
    heads = ["Cari Dönem TP", "Cari Dönem YP", "Önceki Dönem TP", "Önceki Dönem YP"]
    g = grid(heads, ROWS, TITLE)
    assert N.read_tables([only], [g], participation=False)[0]["cells"] == {}
    assert N.read_tables([only], [g], participation=True)[0]["cells"]


# ---------------------------------------------------------------- publication status
def result(cells, **more):
    return {"cells": cells, "how": ["başlık"], "coverage": 1.0, **more}


SUMS = table(["TP", "YP", "Toplam"], ["A", "B", "Toplam"], "x")
GOOD = {(0, 1): 1000.0, (0, 2): 500.0, (0, 3): 1500.0, (1, 1): 2000.0, (1, 2): 0.0, (1, 3): 2000.0}
GOOD |= {(2, 1): 3000.0, (2, 2): 500.0, (2, 3): 3500.0}


def test_status_a_needs_heading_and_totals():
    assert K.table_status(SUMS, result(GOOD)) == ("A", [])


def test_status_c_when_a_total_fails():
    status, reasons = K.table_status(SUMS, result(GOOD | {(0, 3): 9000.0, (1, 3): 9000.0}))
    assert status == "C" and "satır toplamı tutmuyor" in reasons


def test_status_c_when_the_heading_is_unconfirmed_even_if_totals_hold():
    status, reasons = K.table_status(SUMS, result(GOOD, how=["sıra"]))
    assert status == "C" and reasons == ["başlık doğrulanmadı"]


def test_status_b_without_a_total_to_test():
    plain = table(["Cari Dönem", "Önceki Dönem"], ["A", "B"], "x")
    assert K.table_status(plain, result({(0, 1): 5000.0, (1, 1): 7000.0})) == ("B", [])


def test_learned_table_needs_its_column_names_printed():
    """Seen at AKBNK: total loans by region, under a bare "Cari Dönem", read as non-performing loans."""
    npl = table(["Takipteki Krediler", "Özel Karşılık"], NAMES, "Bölgelere göre takipteki alacak", id="ek-1")
    named = {1: ("Takipteki Krediler", ""), 2: ("Üçüncü Aşama Karşılık", "")}
    assert K.unnamed_columns(npl, named) == []
    bare = named | {1: ("Cari Dönem 31 Aralık 2025", "")}
    assert K.unnamed_columns(npl, bare) == [1]
    status, reasons = K.table_status(npl, result({(0, 1): 5000.0, (0, 2): 700.0}, headings=bare))
    assert status == "C" and reasons == ["sütun adı raporda başka"]
    stock = table(["Cari Dönem", "Önceki Dönem"], NAMES, "Temerrüt stokundaki değişim", id="ek-2")
    assert K.unnamed_columns(stock, {1: ("Cari Dönem", ""), 2: ("Karşılık ve değer düşüklüğü", "")}) == [2]
    assert K.unnamed_columns({**npl, "id": "form-41"}, bare) == []  # form columns were checked independently


def test_next_report_in_millions_matches_with_rounding():
    B = table(["Cari Dönem", "Önceki Dönem"], ["A", "B", "C"], "x")
    before = {0: result({(0, 1): 1_234_567.0, (1, 1): 9_876_543.0, (2, 1): 5_000_000.0})}
    after = {0: result({(0, 2): 1235.0, (1, 2): 9877.0, (2, 2): 6000.0})}
    assert [x["same"] for x in K.compare_reports([B], before, after)] == [True, True, False]


def test_a_rate_near_another_is_not_the_same_rate():
    B = table(["Cari Dönem", "Önceki Dönem"], ["Krediler", "Mevduat"], "x", ratios={"columns": [], "rows": [0]})
    for rate, later, same in ((5.31, 5.19, False), (5.31, 5.31, True), (15, 14, False), (0, 0.17, False)):  # GARAN 2020Q4
        got = K.compare_reports([B], {0: result({(0, 1): rate})}, {0: result({(0, 2): later})})
        assert [x["same"] for x in got] == [same]


def test_flows_are_not_compared_across_reports():
    B = table(["Cari Dönem", "Önceki Dönem"], ["Dönem Başı Bakiyesi", "Dönem Sonu"], "x")
    assert K.prior_columns([B], 0) is None


# ---------------------------------------------------------------- the catalogue itself
def test_catalogue_is_consistent_and_holds_no_figures():
    T = N.load_catalogue()
    assert len({B["id"] for B in T}) == len(T)
    for B in T:
        assert B["name"] and B["rows"] and B["cols"], B["id"]
        assert set(B["core"]) <= set(B["cols"])
        assert len({no for no, _ in B["rows"]}) == len(B["rows"])
        assert all(set(c) <= {"no", "label", "period", "currency", "bucket", "group", "weight", "total", "tokens", "optional", "measure", "title", "alias"} for c in B["columns"])
        if "twin" in B:
            assert "twin" not in T[B["twin"]]
    assert sum(B.get("only") == "K" for B in T) >= 3


def test_a_participation_banks_name_for_deposits_fills_the_form_row():
    B = {**table(COLS := ["EURO", "Toplam"], ["Bankalar", "Bankalar Mevduatı", "Döviz Tevdiat Hesabı", "Toplam"], "Kur riski"), "id": "form-10"}
    row = lambda after, label, v: dict(after=after, label=label, values={1: v, 2: v}, page=5, line=9)  # noqa: E731
    r = result({(0, 1): 1.0, (3, 1): 9.0})
    r["labels"], r["source"] = {}, {}
    r["extra"] = [row(0, "Bankalar katılım fonu", 2.0), row(0, "Katılım fonu YP", 3.0), row(3, "Mevduat", 4.0)]
    N._settle(B, r)
    assert r["cells"][1, 1] == 2 and r["cells"][2, 2] == 3 and r["source"][1, 1] == (5, 9)
    assert [e["label"] for e in r["extra"]] == ["Mevduat"] and len(COLS) == 2


def test_the_same_rows_for_associates_and_subsidiaries_go_by_the_title_above_them():
    heads = ["Cari Dönem", "Önceki Dönem"]
    rows = ["Dönem Başı Değeri", "Alışlar", "Satışlar", "Dönem Sonu Değeri"]
    figures = [(r, [100.0 + n, 200.0 + n]) for n, r in enumerate(rows)]
    ours = table(heads, rows, "İştiraklere ilişkin bilgiler", id="a")
    theirs = table(heads, rows, "Bağlı ortaklıklara ilişkin bilgiler", id="b")
    g = {**grid(heads, figures, "Hareket tablosu"), "about": {"owned": 1}}
    read = N.read_tables([ours, theirs], [g], participation=False)
    assert not read[0]["cells"] and read[1]["cells"]


def test_the_nearest_title_says_whose_table_it_is():
    said = grids._subject_so_far({}, ["1.7 İştiraklere ilişkin bilgiler", "Bulunmamaktadır."])
    assert said == {"owned": 0}
    said = grids._subject_so_far(said, ["1.8 Bağlı ortaklıklara ilişkin bilgiler"])
    assert grids._subject_so_far(said, ["İştirakler ve bağlı ortaklıklara ilişkin bilgiler"]) == {"owned": 1}
    said = grids._subject_so_far(said, ["b. Alım satım amaçlı türev finansal borçlara ilişkin negatif farklar tablosu"])
    assert said == {"owned": 1, "derivatives": 1}


def test_a_name_may_start_lines_before_its_figures():
    rows = [dict(label=t, cells=c) for t, c in (("Bölgesel Yönetimlerden veya", None), ("Yerel Yönetimlerden", None), ("Alacaklar", [1.0]))]
    grids._name_variants(rows)
    assert "Bölgesel Yönetimlerden veya Yerel Yönetimlerden Alacaklar" in rows[2]["variants"]


def test_a_second_pair_of_equal_row_names_needs_its_own_heading():
    B = {"rows": [(1, "Kur farkı"), (2, "Menkul değerlerden"), (3, "Kur farkı")], "under": {2: 1}}
    assert N._under_heading(B, [(1, 4), (2, 5)]) == [(1, 4), (2, 5)]
    assert N._under_heading(B, [(2, 5)]) == [(0, 5)]


def test_flows_are_compared_with_the_same_months_of_the_next_year():
    flow = {**BANKS, "section": "Gelir tablosu dipnotları"}
    assert K.prior_columns([flow], 0) is None
    assert K.prior_columns([flow], 0, flows=True) == (0, {1: 3, 2: 4})
    assert K.prior_columns([BANKS], 0, flows=True) is None


def test_a_block_cut_into_other_columns_keeps_the_heading_by_where_its_columns_end():
    """GARAN 2025Q4: the leverage table prints "Cari, Önceki", and its second half has one column fewer."""
    first = {**grid(["", "Cari Dönem", "Önceki Dönem"], [("A", [1.0, 5.0, 6.0])]), "edges": [80.0, 456.0, 546.0]}
    second = {**grid(["", ""], [("B", [7.0, 8.0])]), "edges": [455.0, 545.5], "titled": False}
    grids._carry_headers([first, second])
    assert [second["headers"][1]["cols"][j]["period"] for j in (0, 1)] == ["cari", "onceki"]


# ---------------------------------------------------------------- rows and columns of another meaning
@pytest.mark.parametrize(
    ("name", "printed", "expected"),
    [
        ("Vadeli Döviz Alım Satım Taahhütleri", "Vadeli Döviz Alım Taahhütleri", True),
        ("2.1.1.Vadeli Aktif Değerler Alım Satım Taahhütleri", "2.1.1 Vadeli Aktif Değerler Alım Taahhütleri", False),
        ("3.2.1.1.Vadeli Döviz Alım İşlemleri", "3.2.1.1 Vadeli Döviz Satım İşlemleri", True),
        ("Vadeli Döviz Alım-Satım İşlemleri", "Vadeli döviz alım satım işlemleri", False),
        ("Alınan Faizler", "Ödenen Faizler", True),
        ("Alınan Nakit Teminatlar", "Verilen Nakit Teminatlar", True),
        ("Alınan ve Verilen Teminatlar", "Alınan Teminatlar", False),
        ("Türev Finansal Araçlardan Alacaklar", "Türev Finansal Araçlardan Borçlar", True),
        ("Diğer Alacaklar", "Diğer", False),
    ],
)
def test_rows_that_say_the_opposite_or_one_half(name, printed, expected):
    assert N.opposed(name, printed) is expected and N.opposed(printed, name) is expected


def test_the_buying_side_does_not_fill_the_row_of_both_sides():
    """AKTIF lists forwards bought and sold one by one: the first stood as proven under "Alım Satım"."""
    form = ["Vadeli Döviz Alım Satım İşlemleri", "Swap Para Alım Satım İşlemleri", "Para Opsiyonları", "Diğer", "Toplam"]
    B = table(["Cari Dönem", "Önceki Dönem"], form, "Türev işlemlere ilişkin bilgiler")
    rows = [(label, [float(n + 3), float(n + 5)]) for n, label in enumerate(form)]
    rows[0] = ("Vadeli Döviz Alım İşlemleri", rows[0][1])
    cells = read_one(B, grid(["Cari Dönem", "Önceki Dönem"], rows, B["name"]))["cells"]
    assert (0, 1) not in cells and cells[1, 1] == 4


def test_columns_split_by_currency_are_not_those_of_a_form_that_names_none():
    """HSBC's interest rates per currency were read as fair values: both list the same assets."""
    B = table(["Defter Değeri", "Gerçeğe Uygun Değer"], NAMES, TITLE)
    rows = [(label, cells[:2]) for label, cells in ROWS]
    assert read_one(B, grid(["Defter Değeri", "Gerçeğe Uygun Değer"], rows, TITLE))["cells"][0, 1] == 10
    r = read_one(B, grid(["Defter Değeri TP", "Gerçeğe Uygun Değer YP"], rows, TITLE))
    assert r["cells"] == {}


def test_a_doubtful_reading_leaves_rows_to_the_prior_copy_that_fits_them():
    """DENIZ's interest-rate gaps of the prior period were lost to the table of fair values."""
    doubtful, sure = dict(ok=False, score=0.6, used={(0, 1), (0, 2)}), dict(ok=True, score=0.9, used={(0, 2)})
    assert N._is_claimed(doubtful, [[sure]])
    assert not N._is_claimed({**doubtful, "ok": True}, [[sure]])
    assert not N._is_claimed(doubtful, [[{**sure, "used": {(5, 2)}}]])
    assert not N._is_claimed(doubtful, [[{**sure, "score": 0.5}], []])


def test_a_lookalike_that_is_not_kept_takes_no_rows_of_the_other_period():
    """DUNYAK's assets given as collateral lost their prior period to the table of dividends, itself not kept."""
    names = ["Hisse Senetleri", "Bono, Tahvil ve Benzeri Menkul Kıymetler", "Diğer"]
    weak = table(["Cari Dönem", "Önceki Dönem"], ["Hisse Senetleri", "Diğer", "İştirakler", "Bağlı Ortaklıklar"], "Temettü gelirleri")
    heads = ["Cari Dönem TP", "Cari Dönem YP", "Önceki Dönem TP", "Önceki Dönem YP"]
    kept = table(heads, names, "Teminata verilen menkul kıymetler", extra=True)  # the forms choose first
    title = "Teminata verilen menkul kıymetler"
    blocks = [
        grid([f"{when} TP", f"{when} YP"], [(n, [v + k, v + 9 + k]) for k, n in enumerate(names)], title)
        for when, v in (("Cari Dönem", 10.0), ("Önceki Dönem", 50.0))
    ]
    r = N.read_tables([{**weak, "id": "w"}, kept], blocks, participation=False)
    assert r[0]["cells"] == {}
    assert [r[1]["cells"][0, c] for c in (1, 2, 3, 4)] == [10, 19, 50, 59]


def test_the_last_quarter_beside_the_year_to_date_is_left_out():
    """HAYATK's comprehensive income prints both spans, each with its prior period: nothing was read."""
    spans = ("01.01.2025 30.09.2025", "01.01.2024 30.09.2024", "01.07.2025 30.09.2025", "01.07.2024 30.09.2024")
    heads = [f"{when} {span}" for when, span in zip(("Cari Dönem", "Önceki Dönem") * 2, spans)]
    B = table(["Cari Dönem", "Önceki Dönem"], NAMES, TITLE)
    rows = [(label, [40.0 + n, 30.0 + n, 20.0 + n, 10.0 + n]) for n, label in enumerate(NAMES)]
    r = read_one(B, grid(heads, rows, TITLE))
    assert [r["cells"][n, c] for n in (0, 3) for c in (1, 2)] == [40, 30, 43, 33]


def test_a_column_number_is_not_the_first_month_of_a_quarter():
    assert N._starts("Cari Dönem 1 Temmuz - 30 Eylül 2026") == 7
    assert N._starts("Merkezi Yönetimlerden Alacaklar 1 10") is None


def test_one_currency_is_not_read_as_the_whole():
    """ATBANK splits a form's "Cari Dönem" into TP and YP: the YP half stood as the amount."""
    B = table(["Cari Dönem", "Önceki Dönem"], NAMES, TITLE)
    header = grid(["Cari Dönem TP", "Cari Dönem YP", "Önceki Dönem TP", "Önceki Dönem YP"], ROWS)["headers"][1]
    assert N._by_currency(B, header, {1: 1}) and N._by_currency(B, header, {1: 0, 2: 2})
    whole = grid(["Cari Dönem TP", "Önceki Dönem TP"], ROWS)["headers"][1]  # nothing but TL: nothing is left out
    assert not N._by_currency(B, whole, {1: 0, 2: 1})


def test_the_banks_row_numbers_are_no_figures():
    """GARAN's equity gains: 1, 2, 3 under a heading of its own ("Cari Dönem") stood as realised gains."""
    header = {"cols": {j: attrs("Cari Dönem" if j == 0 else name, END) for j, name in enumerate(["", "TP", "YP", "Toplam"])}}
    figures = [[n + 1.0, 100.0 * n, 7.0, 100.0 * n + 7] for n in range(4)]
    assert N.trim([0, 1, 2, 3], figures, 4, header) == [1, 2, 3]
    figures[1][0] = 250.0  # a column of figures stays
    assert N.trim([0, 1, 2, 3], figures, 4, header) == [0, 1, 2, 3]


def test_the_title_between_two_tables_of_one_block_belongs_to_the_second():
    """ALNTF prints its hedging derivatives right under its leases; the first "Toplam" was taken and the table dropped."""
    names = ["Toplam", "Gerçeğe Uygun Değer Riskinden", "Nakit Akış Riskinden", "Yurt Dışındaki Net Yatırım Riskinden"]
    B = table(["Cari Dönem TP", "Cari Dönem YP"], names, "Riskten korunma amaçlı türev finansal borçlar")
    g = grid(["Cari Dönem TP", "Cari Dönem YP"], [])
    row = lambda label, cells, header: dict(label=label, cells=cells, header=header, line=0, variants=(label,))
    g["headers"] = {1: grid(["Brüt", "Net"], [])["headers"][1], 2: g["headers"][1]}
    g["rows"] = [row("1 Yıldan Az", [255.0, 188.0], 1), row("Toplam", [977.0, 825.0], 1)]
    g["rows"] += [row("e. Riskten korunma amaçlı türev finansal borçlar", None, 1)]
    g["rows"] += [row(n, [v, v + 1], 2) for n, v in zip([*names[1:], names[0]], (3.0, 25.0, 6.0, 34.0))]
    r = read_one(B, g)
    assert [r["cells"][n, 1] for n in range(4)] == [34, 3, 25, 6]


def test_a_title_beside_its_letter_is_kept_whole():
    lines = {3: ("e. Riskten korunma amaçlı türev finansal borçlar", "e.", None, None)}
    assert _label("i", [3], 1, lines, {}, {}) == lines[3][0]


def test_the_period_may_stand_high_above_a_long_heading():
    """EMLAK's prior funding ratio has ten short heading lines under "Önceki Dönem 31.12.2024": both periods took it."""
    parts = ["Aya Kadar", "3 Ay", "Uzun", "1 Yıl", "Ay", "Vadesiz", "Yıl", "Kadar", "Diğer", "Toplam"]
    texts = dict(enumerate(["Önceki Dönem 31.12.2024", *parts], 1))
    lines = {n: (t, t, None, None) for n, t in texts.items()}
    words = {n: [(300 + 30 * k, 325 + 30 * k, w) for k, w in enumerate(t.split())] for n, t in texts.items()}
    head = _headers({1: list(texts)}, {1: {k: [(300 + 40 * k, 330 + 40 * k)] for k in range(6)}}, lines, words, 1, END)[1]
    assert head["period"] == "onceki" or {c["period"] for c in head["cols"].values()} == {"onceki"}


@pytest.mark.parametrize(
    "form, printed",
    [
        ("Yurtiçi", "Yurt içi"),
        ("Yurtdışı Şubelerde Bulunan Hesaplar", "Yurt Dışı Şubelerde Bulunan Hesaplar"),
        ("T.C. Merkez Bankası Kredileri", "TCMB Kredileri"),
        ("T.C. Merkez Bnk.", "T.C. Merkez Bankası"),
    ],
)
def test_one_name_written_two_ways(form, printed):
    assert sim(form, printed) == 1.0


def rescued(names, printed):
    """Which form row each printed row goes to; `printed` holds (label, other readings of the label)."""
    rows = [dict(label=label, cells=[1.0], variants=(label, *more)) for label, *more in printed]
    form = list(enumerate(names))
    return dict(N.rescue(form, rows, [(0, 0), (len(names) - 1, len(rows) - 1)]))


def test_a_name_printed_over_two_lines_finds_its_row_out_of_order():
    """ALBRK prints "İşletme / Kredileri(**)" after the import loans; the form has it first. Its total did not close."""
    names = ["İhtisas Dışı Krediler", "İşletme Kredileri", "İhracat Kredileri", "İthalat Kredileri", "Toplam"]
    printed = [("İhracat Kredileri",), ("İthalat Kredileri",), ("Kredileri(**)", "İşletme Kredileri(**)"), ("Toplam",)]
    assert rescued(names, printed) == {1: 2, 2: 0, 3: 1, 4: 3}


def test_the_longer_name_of_a_row_decides():
    """TOMK: the second line of "... Gelire Yansıtılan / Finansal Varlıklar" is no "Finansal Varlıklar" row."""
    long = "Kapsamlı Gelire Yansıtılan Finansal Varlıklar"
    names = ["Finansal Varlıklar", "Bankalar", long, "Verilen Krediler"]
    printed = [("Bankalar",), ("Finansal Varlıklar", long), ("Verilen Krediler",)]
    assert rescued(names, printed) == {1: 0, 2: 1, 3: 2}


def test_a_row_number_does_not_hide_a_name():
    """GARAN: the first line of row 5, "Gerçek kişi mevduat", was taken for row 2 because that one carries its number."""
    names = ["Yüksek kaliteli varlıklar", "Gerçek kişi mevduat", "Teminatsız borçlar", "Toplam"]
    printed = [("1 Yüksek kaliteli varlıklar",), ("2 Gerçek kişi mevduat",), ("Gerçek kişi mevduat",), ("Toplam",)]
    assert 1 not in rescued(names, printed)  # printed twice: the order of the rows decides, not the name


def test_a_table_that_reached_its_total_takes_nothing_from_the_next_block():
    """YKBNK's consumer loans took "Taksitli", "Taksitsiz" and "Toplam" from the commercial cards printed below."""
    names = ["Konut Kredisi", "Taşıt Kredisi", "İhtiyaç Kredisi", "Diğer Krediler", "Kredi Kartları-TP", "Taksitli Alışveriş"]
    names += ["Taksitsiz Alışveriş", "Personel Kredileri", "Personel Kredi Kartları", "Taksitli Harcama", "Kredili Mevduat", "Toplam"]
    B = table(["Kısa Vadeli", "Uzun Vadeli"], names, "Tüketici kredileri ve bireysel kredi kartları")
    first = [n for n in names if n != "Taksitli Harcama"]
    G = [
        grid(["Kısa Vadeli", "Uzun Vadeli"], [(n, [1000.0 + k, 2000.0 + k]) for k, n in enumerate(first)], B["name"]),
        grid(["Kısa Vadeli", "Uzun Vadeli"], [(n, [9000.0 + k, 8000.0 + k]) for k, n in enumerate(["Taksitli Harcama", "Toplam"])]),
    ]
    r = N.read_tables([B], G, False)[0]
    assert r["cells"][11, 1] == 1010 and (9, 1) not in r["cells"]


def test_of_two_rows_with_another_name_the_one_that_begins_alike_wins():
    """EMLAK prints "... ile Bankalardan / Toplanan Fonlar" above "Diğer Özel Cari Hesap ve Katılma Hesapları"."""
    printed = [dict(label=n, cells=[1.0], variants=(n,)) for n in ("Toplanan Fonlar", "Diğer Özel Cari Hesap ve Katılma Hesapları")]
    like = N._likeness([(0, "Diğer Mevduat")], printed, table_id="form-19")
    assert like[0][1] > like[0][0] >= 0.8


def test_a_column_between_two_known_ones_is_found():
    """ZIRAATK and HSBC: "Kredi riskine tabi" was left out without a word, its heading had too little in common."""
    alike = lambda i, j: True
    assert sorted(N._fill_between([(0, 0), (2, 2), (4, 3)], 6, 5, alike)) == [(0, 0), (1, 1), (2, 2), (4, 3), (5, 4)]
    assert N._fill_between([(0, 0), (2, 2)], 3, 3, lambda i, j: False) == [(0, 0), (2, 2)]
    assert N._fill_between([(0, 2), (2, 0)], 3, 3, alike) == [(0, 2), (2, 0)]  # another order: nothing is between


def test_the_heading_says_which_column_is_one_too_many():
    """DENIZ prints the balance twice, as published and under the banking rules; an empty column was dropped instead."""
    names = ["Finansal tablolarda raporlanan tutar", "Kredi riskine tabi", "Karşı taraf riskine tabi", "Piyasa riskine tabi"]
    rows = ["Nakit değerler", "Bankalar", "Krediler", "Maddi duran varlıklar", "Diğer aktifler", "Toplam varlıklar"]
    B = table(names, rows, "Bilanço ile risk tutarlarının eşleştirilmesi")
    printed = [names[0], "Yasal konsolidasyon kapsamındaki tutar", *names[1:]]
    figures = [[5000.0 + k, 6000.0 + k, 7000.0 + k, 0.0, 800.0 * k] for k in range(6)]
    r = read_one(B, grid(printed, list(zip(rows, figures)), B["name"]))
    assert [r["cells"][3, c] for c in (1, 2, 3, 4)] == [5003, 7003, 0, 2400]


@pytest.mark.parametrize(
    "form, printed",
    [
        ("Takipteki Krediler", "Donuk Alacaklar"),
        ("Risk Ağırlıklı Tutar", "RAT"),
        ("Özel Karşılık", "3. Aşama BKZK"),
        ("Özel Karşılık", "Üçüncü Aşama Karşılıklar"),
    ],
)
def test_one_column_under_two_names(form, printed):
    assert attrs(form)["tokens"] == attrs(printed)["tokens"]


def test_a_known_period_alone_fills_no_column_between():
    """KLNMA prints "Krediler, Donuk alacaklar, Beklenen zarar karşılıkları, Toplam (net)": no column was written off."""
    B = table(["Takipteki Krediler", "Özel Karşılık", "Aktiften Silinen Tutar"], NAMES, "Sektörlere göre takipteki krediler")
    printed = grid(["Krediler", "Donuk Alacaklar", "Beklenen Zarar Karşılıkları", "Toplam (Net)"], ROWS, B["name"], period="cari")
    cells = read_one(B, printed)["cells"]
    assert cells[0, 1] == ROWS[0][1][1] and (0, 3) not in cells


def test_two_periods_are_not_the_two_subjects_of_a_form():
    """BURGAN's loans by region and AKBNK's filled the table of provisions by region, whose rows are the same."""
    B = table(["Takipteki Alacak Tutarı", "Özel Karşılık"], NAMES, TITLE)
    rows = [(label, cells[:2]) for label, cells in ROWS]
    assert read_one(B, grid(["31 Aralık 2025", "31 Aralık 2024"], rows, TITLE))["cells"] == {}
    assert read_one(B, grid(["Takipteki Krediler", "3. Aşama Karşılık"], rows, TITLE))["cells"][0, 2] == rows[0][1][1]


def test_the_prior_period_may_stand_beside_the_current_one():
    """AKBNK, HALKB: both periods in one table; the form has a copy for each and only the current one was read."""
    current = table(["Risk Tutarı", "Ortalama Tutar"], NAMES, TITLE)
    prior = {**current, "id": "t-onceki", "twin": 0, "period": "onceki", "row_periods": ["onceki"] * 4}
    heads = ["Cari Dönem Risk Tutarı", "Cari Dönem Ortalama Tutar", "Önceki Dönem Risk Tutarı", "Önceki Dönem Ortalama Tutar"]
    r = N.read_tables([current, prior], [grid(heads, ROWS, TITLE)], participation=False)
    assert [r[i]["cells"][0, c] for i in (0, 1) for c in (1, 2)] == ROWS[0][1]


def test_the_total_stands_below_the_rows_only_the_bank_prints():
    """ALNTF lists nine more risk classes between "Perakende alacaklar" and "Toplam"."""
    form = list(enumerate(["Merkezi yönetimlerden alacaklar", "Kurumsal alacaklar", "Perakende alacaklar", "Diğer alacaklar", "Toplam"]))
    own = [f"{n} teminatlı pozisyonlar" for n in ("Gayrimenkul", "İpotek", "Menkul", "Hisse", "Fon", "Takas", "Emtia", "Kur", "Altın")]
    names = ["Merkezi yönetimlerden alacaklar", "Kurumsal alacaklar", "Perakende alacaklar", *own, "Diğer alacaklar", "Toplam"]
    rows = [dict(label=n, cells=[1.0], variants=(n,), grid=0, header=1) for n in names]
    short = [(0, 0), (1, 1), (2, 2)]
    assert N._down_to_total(form, rows, short) == [*short, (3, 12), (4, 13)]
    rows[5]["header"] = 2  # another table begins before the total
    assert N._down_to_total(form, rows, short) == short


@pytest.mark.parametrize("third, kept", [("Alınan Kâr Payı ve Komisyon Gelirleri", True), ("Ödenen kar payı gideri", False)])
def test_the_row_under_the_balance_tells_loans_from_borrowings(third, kept):
    """KUVEYT's borrowings from its risk group were read as the loans given to it."""
    B = {"id": "form-85", "rows": [(11, "Dönem Başı Bakiyesi"), (12, "Dönem Sonu Bakiyesi"), (13, "Alınan Faiz ve Komisyon Gelirleri")]}
    rows = [dict(label=n, grid=0) for n in ("Dönem Başı Bakiyesi", "Dönem Sonu Bakiyesi", third)]
    assert N._another_balance(B, rows, [(0, 0), (1, 1)]) is not kept


def test_the_two_words_of_a_period_may_stand_apart():
    """SKBNK: "Önceki  Dönem" fell apart over two columns and the prior figures went to the current period."""
    assert [p[2] for p in phrases([(425, 448, "Önceki"), (452, 476, "Dönem")])] == ["Önceki Dönem"]
    assert len(phrases([(425, 448, "Serbest"), (453, 476, "Tutar")])) == 2


def test_a_group_name_shorter_than_its_columns_stands_over_all_of_them():
    ext = {0: (335, 367), 1: (391, 423), 2: (446, 473), 3: (496, 522)}
    words = {1: [(352, 355, "I"), (357, 369, "inci"), (371, 388, "Grup"), (458, 464, "II"), (465, 475, "nci"), (477, 494, "Grup")]}
    text = _heading_text([1], words, ext, [0, 1, 2, 3])
    assert [text[k] for k in range(4)] == [["I inci Grup"]] * 2 + [["II nci Grup"]] * 2


def test_opening_balances_are_dated_the_first_of_january():
    cols = {k: attrs(t, (2025, 12)) for k, t in enumerate(["01.01.2025", "01.01.2024"])}
    _complete_periods(cols, [0, 1])
    assert [cols[k]["period"] for k in (0, 1)] == ["cari", "onceki"]


def test_a_space_in_g_nakdi_keeps_it_non_cash():
    assert [group(t) for t in ("Nakdi", "G.Nakdi", "G. Nakdi", "Gayri Nakdi")] == ["nakdi", "gnakdi", "gnakdi", "gnakdi"]


def test_a_name_and_its_figures_on_two_lines_are_one_row():
    def rows(*pairs):
        return [dict(label=n, cells=list(c), header=1) for n, c in pairs]

    full = [(f"Sektör {k}", (1.0,) * 6) for k in range(6)]
    halves = [("Serbest Meslek", (None, 1.0, None, None, 7.0, None)), ("Hizmetleri", (4.0, None, 3.0, 0.0, None, 0.0))]
    joined = rows(*full, *halves)
    _join_halves(joined, 6)
    assert (joined[-1]["label"], joined[-1]["cells"]) == ("Serbest Meslek Hizmetleri", [4.0, 1.0, 3.0, 0.0, 7.0, 0.0])
    names = [("Diğer yükümlülükler", halves[0][1]), ("Türev yükümlülükler", halves[1][1])]
    apart = rows(*full, *names)
    _join_halves(apart, 6)
    assert len(apart) == 8  # two names, not one
    sparse = rows(*full[:2], *halves, *halves)
    _join_halves(sparse, 6)
    assert len(sparse) == 6  # a table with empty cells anyway tells nothing


def test_shortened_sector_names():
    assert sim("Ulş. Ve Hab.", "Ulaştırma ve Haberleşme") == 1 and sim("Eğt. Hizm.", "Eğitim Hizmetleri") > 0.9


def test_a_word_between_two_columns_goes_with_its_phrase():
    ext = {0: (290, 309), 1: (325, 348)}
    words = {1: [(286, 290, "1"), (292, 302, "aya")], 2: [(313, 316, "3"), (318, 328, "aya"), (330, 348, "kadar")]}
    text = _heading_text([1, 2], words, ext, [0, 1])
    assert (" ".join(text[0]), " ".join(text[1])) == ("1 aya", "3 aya kadar")


def test_lease_receivables_and_liabilities_are_two_subjects():
    assert subject_of("Kiralama işlemlerinden alacaklara ilişkin bilgiler (net)") == {"leases": 0}
    assert subject_of("Kiralama işlemlerinden doğan yükümlülüklere ilişkin açıklamalar") == {"leases": 1}


# ---------------------------------------------------------------- rows printed inside a table the form also has
def named_rows(*printed, begun=()):
    """Printed lines (name, cells or None) with the names their neighbours give them."""
    rows = [dict(label=n, cells=c, inline=c is None, header=1, line=i, grid=0) for i, (n, c) in enumerate(printed)]
    if begun:
        next(r for r in rows if r["cells"])["begun"] = list(begun)
    _name_variants(rows)
    return rows


@pytest.mark.parametrize(
    "printed, name",
    [
        ("14 Toplam risk tutarı (3, 6, 9 ve 12’nci satırların toplamı)", "Toplam risk tutarı"),
        ("II. TAAHHÜTLER 5.3.1", "II. TAAHHÜTLER"),
        ("II. TAAHHÜTLER (5,III,1)", "II. TAAHHÜTLER"),
        ("5 Diğer değişimler (Tahsil edilen tutarlar ve kur farkı)", "Diğer değişimler"),
        ("Gerçek Kişilere Kullandırılan Krediler (Brüt)", "Gerçek Kişilere Kullandırılan Krediler (Brüt)"),
        ("31 Aralık 2025 (Net)", "31 Aralık 2025 (Net)"),
        ("3 Aya Kadar Vadeli Bankalar", "3 Aya Kadar Vadeli Bankalar"),
    ],
)
def test_a_remark_is_no_part_of_a_name(printed, name):
    """62 leverage tables of 133 kept "Toplam risk tutarı" as a row of the bank's own, GARAN its commitments."""
    assert bare(printed) == name
    assert N._alike(name, printed) >= 0.9


def test_the_whole_is_not_the_rest_of_it():
    assert N._alike("Diğer finansal varlıklar", "Finansal Varlıklar") < 0.9 < N._alike("Finansal varlıklar", "Finansal Varlıklar")
    assert N._alike("Diğer Mevduat", "Diğ. Mevduat") >= 0.5
    pair = ("Gerçeğe uygun değer farkı diğer kapsamlı gelire yansıtılan varlıklar", "Gerçeğe Uygun Değer Farkı K/Z’a Yansıtılan F.V.")
    assert N._alike(*pair) == 0


def test_a_breakdown_stands_right_under_the_row_it_breaks_down():
    """ISCTR breaks down every movement by kind of loan; the form does so for the loans sold, and took the last one."""
    form = ["İntikal", "Satılan", "Ticari Krediler", "Bireysel Krediler", "Dönem Sonu"]
    names = ["İntikal", "Ticari Krediler", "Bireysel Krediler", "Satılan", "Ticari Krediler", "Bireysel Krediler"]
    names += ["Kur Etkisi", "Ticari Krediler", "Bireysel Krediler", "Dönem Sonu"]
    rows = [dict(label=n, cells=[1.0]) for n in names]
    B = {"rows": list(enumerate(form)), "parts": {2: 1, 3: 1}}
    assert N._parts(B, rows, [(0, 0), (1, 3), (2, 7), (3, 8), (4, 9)]) == [(0, 0), (1, 3), (2, 4), (3, 5), (4, 9)]


def test_a_line_belongs_to_the_name_it_completes():
    """ALNTF: "Krediler" took the line below it, and the securities under it went to the derivatives."""
    form = ["İtfa Edilmiş Maliyeti ile Ölçülen Finansal Varlıklar", "Türev Finansal Varlıklar", "Krediler"]
    rows = named_rows(("Krediler ve alacaklar", [1.0]), ("İtfa Edilmiş Maliyeti ile Ölçülen", None), ("Finansal Varlıklar (net)", [2.0]))
    names = N._names(list(enumerate(form)), rows, {})
    assert names[2] == ("İtfa Edilmiş Maliyeti ile Ölçülen Finansal Varlıklar (net)",)
    assert names[0] == ("Krediler ve alacaklar",)


def test_the_first_name_may_begin_above_the_block():
    rows = named_rows(("Bankası", [1.0]), begun=("Çekler) ve T.C. Merkez", "Nakit Değerler (Kasa, Çekler) ve T.C. Merkez"))
    assert "Nakit Değerler (Kasa, Çekler) ve T.C. Merkez Bankası" in rows[0]["variants"]


def test_half_a_name_is_no_name():
    rows = named_rows(("Diğer Kapsamlı Gelire", None), ("Yansıtılan Finansal Varlıklar", [1.0]))
    assert rows[1]["variants"] == ("Diğer Kapsamlı Gelire Yansıtılan Finansal Varlıklar",)


def test_long_names_are_read_one_way_and_the_rest_in_their_own():
    """ZIRAATK: "Alacaklar" between two names of three lines each belongs to the one above it."""
    form = ["Merkezi yönetimlerden alacaklar", "Bölgesel yönetimlerden alacaklar", "İdari birimlerden alacaklar"]
    printed = [("Merkezi yönetimlerden şarta bağlı", None), ("Alacaklar", [1.0]), ("Bölgesel yönetimlerden şarta bağlı", None)]
    printed += [("Alacaklar", [2.0]), ("İdari birimlerden şarta bağlı", None), ("Alacaklar", [3.0])]
    form, rows = list(enumerate(form)), named_rows(*printed)
    like = N._figures_first(rows, N._one_way(form, rows, N._likeness(form, rows), {}, "t"))
    assert N.align(form, rows, 0, like)[1] == [(0, 1), (1, 3), (2, 5)]


def settled(form, labels, *extra):
    r = {"labels": dict(labels), "cells": {(no, 1): 1.0 for no in labels}, "source": {}, "extra": []}
    r["extra"] = [dict(after=after, label=name, values={1: v}, page=1, line=9, at=(0, 9)) for after, name, v in extra]
    N._settle({"id": "t", "rows": list(enumerate(form))}, r)
    return r


def test_a_row_printed_out_of_order_finds_its_place():
    """FIBA lists its commitments in an order of its own."""
    form = ["Vadeli alım satım taahhütleri", "Çekler için ödeme taahhütleri", "Kredi kartı limit taahhütleri", "Toplam"]
    r = settled(form, {0: form[0], 3: form[3]}, (0, "Kredi Kartı Limit Taahhütleri", 5.0), (0, "Çekler İçin Ödeme Taahhütleri", 7.0))
    assert (r["cells"][2, 1], r["cells"][1, 1], r["extra"]) == (5.0, 7.0, [])


def test_a_row_stays_in_its_part_of_the_form():
    form = ["Varlıklar", "Senetler", "Türev Araçlar", "Yükümlülükler", "Senetler", "Türev Araçlar", "Fonlar"]
    r = settled(form, {0: form[0], 3: form[3], 4: form[4], 5: form[5]}, (5, "Senetler", 5.0))
    assert (1, 1) not in r["cells"] and [e["label"] for e in r["extra"]] == ["Senetler"]


def test_two_rows_in_one_stay_the_banks_own():
    """ZIRAAT prints the central bank and the banks in one row; under "T.C. Merkez Bankası" it would say something else."""
    assert N.more_or_less("T.C. Merkez Bankası", "T.C. Merkez Bankası ve Diğer Bankalar (*)")
    assert not N.more_or_less("T.C. Merkez Bankası", "T.C. Merkez Bankası")
    assert N.more_or_less("Gayrimenkul İpoteğiyle Teminatlandırılmış Alacaklar", "9 İkamet amaçlı gayrimenkul ipoteği ile teminatlandırılan alacaklar")
    names = ["Kasa", "T.C. Merkez Bankası", "Menkul Kıymetler", "Toplam"]
    rows = [("Kasa", [1.0, 2.0]), ("T.C. Merkez Bankası ve Bankalar", [3.0, 4.0]), ("Menkul Kıymetler", [5.0, 6.0]), ("Toplam", [9.0, 12.0])]
    r = read_one(table(["Cari Dönem", "Önceki Dönem"], names, TITLE), grid(["Cari Dönem", "Önceki Dönem"], rows, TITLE))
    assert (1, 1) not in r["cells"] and [(e["label"], e["values"]) for e in r["extra"]] == [("T.C. Merkez Bankası ve Bankalar", {1: 3.0, 2: 4.0})]


def test_a_long_table_goes_on_with_the_nearer_rows():
    """GARAN: the second half of the current funding ratio came from the prior period's table two pages on."""
    names = [f"{w} fonlama kalemi" for w in "Birinci İkinci Üçüncü Dördüncü Beşinci Altıncı Yedinci Sekizinci Dokuzuncu Onuncu Tek Çift".split()]
    heads, B = ["Cari Dönem", "Önceki Dönem"], table(["Cari Dönem", "Önceki Dönem"], names, TITLE)
    rows = lambda v, part: [(n, [v, v]) for n in part]  # noqa: E731
    first, near, far = (grid(heads, rows(v, part), TITLE, page) for v, part, page in ((1.0, names[:6], 1), (2.0, names[6:], 2), (3.0, names[6:], 3)))
    x = max(N._candidates(B, [first], [N._segments(first)], N.idf([B])), key=lambda x: x["score"])
    N._go_on(B, x, [first, near, far], set(x["used"]))
    assert [z["page"] for z in x["more"]] == [2]


def test_a_part_that_comes_to_the_last_row_ends_the_table():
    """KLNMA 2022Q2: one of six risk weights is not printed; the prior table overleaf has it and gave its figures to all six."""
    names = [f"{w} fonlama kalemi" for w in "Birinci İkinci Üçüncü Dördüncü Beşinci Altıncı Yedinci Sekizinci Dokuzuncu Onuncu Tek Çift".split()]
    heads, B = ["Cari Dönem", "Önceki Dönem"], table(["Cari Dönem", "Önceki Dönem"], names, TITLE)
    rows = lambda v, part: [(n, [v, v]) for n in part]  # noqa: E731
    near_rows = [n for n in names[6:] if n != names[8]]
    first, near, far = (grid(heads, rows(v, part), TITLE, page) for v, part, page in ((1.0, names[:6], 1), (2.0, near_rows, 2), (3.0, names[6:], 3)))
    x = max(N._candidates(B, [first], [N._segments(first)], N.idf([B])), key=lambda x: x["score"])
    N._go_on(B, x, [first, near, far], set(x["used"]))
    assert [z["page"] for z in x["more"]] == [2]


def test_of_two_readings_the_one_that_passes_no_row_over():
    """ANADOLU: guarantees and letters of credit were printed between the rows read and the heading, and nobody took them."""
    def reading(score, *pairs, ok=True):
        return {"score": score, "ok": ok, "pairs": list(pairs), "rows": [{"at": (0, q)} for q in range(8)]}

    short, whole, other = reading(0.93, (0, 7), (6, 5)), reading(0.9, (0, 7), (1, 1), (2, 2), (6, 5)), reading(0.9, (0, 0), (6, 5))
    N._whole_first(found := [short, whole, other])
    assert max(found, key=lambda x: x["score"]) is whole and other["score"] == 0.9
    N._whole_first(found := [reading(0.93, (0, 7)), reading(0.5, (0, 7), (1, 1)), reading(0.9, (0, 7), (1, 1), ok=False)])
    assert [x["score"] for x in found] == [0.93, 0.5, 0.9]  # much weaker, or contradicted by its heading


def test_the_figures_stand_beside_the_last_word_of_the_name():
    """ALNTF 2022Q2: "Yurtiçinde Yerleşik" over "Kişiler 3.362.305 …"; the form's "Yurtiçinde Yer. K." took the line above the figures."""
    form = [(7, "Döviz Tevdiat Hesabı"), (8, "Yurtiçinde Yer. K."), (9, "Yurtdışında Yer.K"), (10, "Teminat")]
    printed = [("Döviz Tevdiat Hesabı", 1.0), ("Yurtiçinde Yerleşik", None), ("Kişiler", 2.0), ("Yurtdışında Yerleşik", None), ("Kişiler", 3.0), ("Teminat", None), ("Nakit", 4.0)]
    rows = [{"label": name, "cells": None if v is None else [v], "grid": 0} for name, v in printed]
    assert N._on_the_line_below(form, rows, [(0, 0), (1, 1), (2, 3), (3, 5)]) == [(0, 0), (1, 2), (2, 4), (3, 5)]


def test_a_table_that_goes_on_is_not_dated_by_the_one_below_it():
    """GARAN: rows from the page before, over a small table of prior months, counted as the current period."""
    lines = {5: ("Oran 31 Ekim 2024", "Oran 31 Ekim 2024", None, None)}
    words = {5: [(300, 320, "Oran"), (322, 330, "31"), (332, 350, "Ekim"), (352, 370, "2024")]}
    spans = {1: {k: [(300 + 40 * k, 330 + 40 * k)] for k in range(6)}, 2: {0: [(300, 330)]}}
    assert _headers({1: [], 2: [5]}, spans, lines, words, 1, END)[1]["period"] is None


@pytest.mark.parametrize("title, read", [("İhraç edilen menkul kıymetlere ilişkin bilgiler", True), ("Alım satım amaçlı varlıklar", False)])
def test_a_form_with_common_names_needs_its_title(title, read):
    assert N._is_titled("ek-806", title, []) is read
    assert N._is_titled("form-22", title, [])  # a form with names of its own does not


def test_a_pair_told_apart_by_its_title_only_needs_one():
    rows = [dict(label="1 Yıldan Az", cells=[1.0, 2.0])]
    whose = subject_of("Kiralama işlemlerinden alacaklar")
    assert N._another_subject(whose, rows, 0, 0, {"rows": rows, "about": {}}, 0, told=True)
    assert not N._another_subject(whose, rows, 0, 0, {"rows": rows, "about": {}}, 0, told=False)
    assert not N._another_subject(whose, rows, 0, 0, {"rows": rows, "about": {"leases": 0}}, 0, told=True)


# ---------------------------------------------------------------- halves of a table, and the columns of the second
def test_figures_centred_between_two_columns_belong_to_the_next():
    """GARAN, VAKBN and ISCTR print the derivatives of the funding ratio once for all maturities."""
    M = [[1.0, 2.0, None, 3.0, 9.0], [1.0, 2.0, None, 3.0, 9.0], [1.0, 5.0, None, 3.0, 9.0], [None, 0.0, 7.0, None, 7.0], [None, None, 8.0, None, 8.0]]
    assert N._between_columns([0, 1, 2, 3, 4], M, {}) == (2, 3)
    assert N._moved(dict(label="Türev varlıklar", cells=M[3]), 2, 3)["cells"] == [None, 0.0, None, 7.0, 7.0]
    one, heads = M[:3] + M[4:], {k: {"bucket": b} for k, b in enumerate(["vadesiz", "<180", "<360", "<360", None])}
    assert N._between_columns([0, 1, 2, 3, 4], one, {}) is None
    assert N._between_columns([0, 1, 2, 3, 4], one, heads) == (2, 3)  # TSKB: one row, under its neighbour's heading
    M[3][1] = 4.0  # a row with a figure of its own beside it: a column like any other
    assert N._between_columns([0, 1, 2, 3, 4], M, {}) is None


def test_the_number_of_a_title_may_stand_in_a_column():
    """QNBFB: "3. Temettü gelirlerine ilişkin açıklamalar", its 3 read as a figure."""
    title = dict(label="3. Temettü gelirlerine ilişkin açıklamalar", cells=[3.0, None])
    assert N._is_titled("form-80", "", [title])
    assert not N._is_titled("form-80", "", [dict(label="3. Temettü gelirleri", cells=[3.0, 5.0])])


def test_each_period_in_a_block_of_its_own_fills_its_columns():
    """TAKAS and TSKB print the fair values of each period in a table of its own; the better titled one may be the later."""
    B = table(["Defter Değeri Cari Dönem", "Defter Değeri Önceki Dönem"], [n for n, _ in ROWS], TITLE)
    top = grid(["Defter Değeri Cari Dönem"], [(n, [c[0]]) for n, c in ROWS], "")
    below = grid(["Defter Değeri Önceki Dönem"], [(n, [c[1]]) for n, c in ROWS], TITLE)
    top["n_cols"] = below["n_cols"] = 1
    r = read_one(B, top, below)
    assert (r["cells"][0, 1], r["cells"][0, 2]) == tuple(ROWS[0][1][:2])


def test_a_reading_with_known_columns_is_worth_more_than_one_without():
    """ALNTF: a table of other risk weights scored a little better and could not be read at all."""
    x = dict(score=0.9, ok=False, used=frozenset({(1, 1)}), coverage=0.8, full=0.0, page=1, start=(1, 0), pairs=[(0, 0)])
    x["heading"] = 0.5
    y = dict(x, score=0.85, ok=True, used=frozenset({(2, 1)}), full=1.0, page=5, start=(2, 0))
    assert N._pick([x, y], set()) is y
    assert N._pick([x, dict(y, score=0.7)], set()) is x
    assert N._pick([x, dict(y, heading=0.0)], set()) is x  # EMLAK: another table, its columns known by chance
    assert N._pick([dict(x, other_period=True), dict(y, heading=0.0)], set())["start"] == (2, 0)  # EXIM


def test_a_heading_is_handed_down_by_where_the_columns_stand():
    """SKBNK: the second block of a page counts as many columns as the first, but from another place."""
    heads = ["", "Vadesiz", "6 Aydan Kısa", "", "1 Yıldan Uzun"]
    top, below = (grid(h, [("Diğer", [1.0] * 5)], TITLE) for h in (heads, [""] * 5))
    top["edges"], below["edges"], below["titled"] = [91, 320, 370, None, 420], [91, None, 320, 370, 420], False
    grids._carry_headers([top, below])
    cols = below["headers"][1]["cols"]
    assert [cols[k]["bucket"] for k in (2, 3, 4)] == ["vadesiz", "<180", ">360"]


@pytest.mark.parametrize(
    "edges, kept",
    [
        ([90, 193, 222, 264, 306, 338], True),
        ([None, 193, 222, 264, 306, 338], True),
        ([90, 200, 260, 310, 350, 400], False),
    ],
)
def test_a_piece_of_a_name_over_a_block_is_no_heading(edges, kept):
    """EMLAK: "kurumlardan olan kısa vadeli alacaklar ile kısa" stood over the last rows of the risk weights."""
    top = grid(["", "%0", "%10", "%20", "%50", "%75"], [("Bankalardan alacaklar", [1.0] * 6)], TITLE)
    below = grid(["", "kurumlardan olan kısa vadeli alacaklar ile kısa", "", "", "", ""], [("Toplam", [1.0] * 6)], TITLE)
    top["edges"], below["edges"] = [91, 193, 222, 264, 306, 338], edges
    grids._carry_headers([top, below])
    assert (below["headers"][1]["cols"][1]["weight"] == "0") is kept


@pytest.mark.parametrize("over, edges, kept", [("işlemleri", [475, 548], True), ("Nakdi", [420, 548], False), ("Türk Parası", [475, 548], False)])
def test_a_heading_among_the_rows_does_not_end_the_periods(over, edges, kept):
    """FIBA 2020Q2, leverage: "Menkul kıymet veya emtia teminatlı finansman işlemleri" ends over the first column, and the two periods of
    the rows below it were exchanged: the form has the prior one first."""
    top, below = grid(["Cari Dönem", "Önceki Dönem"], [("Varlıklar", [1.0, 2.0])], TITLE), grid([over, ""], [("Risk tutarı", [3.0, 4.0])], TITLE)
    top["edges"], below["edges"], below["titled"] = [475, 548], edges, False
    grids._carry_headers([top, below])
    assert ([c["period"] for _, c in sorted(below["headers"][1]["cols"].items())] == ["cari", "onceki"]) is kept


def test_a_lost_heading_is_taken_from_the_copy_of_the_prior_period():
    """EMLAK: five lines of a row's name stand between the risk weights and the figures of the current period."""
    rows = [(f"{k}. sınıf alacaklar", [1.0] * 4) for k in range(1, 7)]
    weights = ["Önceki Dönem %0", "%10", "%20", "%50"]
    one, two = grid([""] * 4, rows, TITLE), {**grid(weights, rows, TITLE), "page": 2}
    grids._heading_of_the_twin([one, two])
    assert one["headers"][1]["period"] == "cari"
    assert [(c["weight"], c["period"]) for c in one["headers"][1]["cols"].values()] == [(w, None) for w in ("0", "10", "20", "50")]
    other = grid([""] * 4, [(f"Başka kalem {k}", [1.0] * 4) for k in "abcdef"], TITLE)
    grids._heading_of_the_twin([other, two])
    assert other["headers"][1]["period"] is None


def test_two_columns_for_each_period_name_none():
    """TEB splits its derivatives into trading and hedging; the form has one column a period."""
    B = table(["Türev işlemler Cari Dönem", "Türev işlemler Önceki Dönem"], [n for n, _ in ROWS], TITLE)
    heads = ["Alım Satım Cari Dönem", "Türev işlemler Önceki Dönem", "Türev işlemler Cari Dönem", "Riskten Korunma Önceki Dönem"]
    assert read_one(B, grid(heads, [(n, [1.0, 2.0, 3.0, 4.0]) for n, _ in ROWS], TITLE))["cells"] == {}


def test_levels_are_not_carrying_amounts_of_the_same_period():
    """ANADOLU: the same row names over book and fair values filled the levels of fair value."""
    B = table(["1. Seviye", "2. Seviye", "3. Seviye"], [n for n, _ in ROWS], TITLE)
    heads = ["Kayıtlı Değeri Cari Dönem", "Gerçeğe Uygun Değer Cari Dönem"]
    assert read_one(B, grid(heads, [(n, [1.0, 2.0]) for n, _ in ROWS], TITLE))["cells"] == {}


def test_one_date_over_lira_and_foreign_currency_dates_both():
    """DUNYAK: "31 Aralık 2024" falls apart over "TP" and "YP"; the first is no current period."""
    cols = {0: attrs("31 TP", END), 1: attrs("Aralık 2024 YP", END)}
    _complete_periods(cols, [0, 1])
    assert [c["period"] for c in cols.values()] == ["onceki", "onceki"]
    cols = {0: attrs("Nominal", END), 1: attrs("31 Aralık 2024", END)}
    _complete_periods(cols, [0, 1])
    assert [c["period"] for c in cols.values()] == ["cari", "onceki"]


def test_a_new_period_under_old_headings_dates_their_columns():
    """BURGAN: "31 Aralık 2025" between the rows, under columns first dated 30 September 2026."""
    lines = {5: ("Vadesiz 31 Aralık 2025 Toplam", "", None, None), 9: ("31 Aralık 2024", "31 Aralık 2024", None, None)}
    words = {5: [(300, 340, "Vadesiz"), (352, 360, "31"), (362, 380, "Aralık"), (382, 400, "2025"), (420, 460, "Toplam")], 9: [(20, 90, "31 Aralık 2024")]}
    spans = {h: {k: [(300 + 60 * k, 340 + 60 * k)] for k in range(3)} for h in (1, 2)}
    second = _headers({1: [5], 2: [9]}, spans, lines, words, 1, END)[2]
    assert second["period"] == "onceki" and not any(c["period"] == "cari" for c in second["cols"].values())


def test_one_phrase_over_two_maturities_is_split():
    """BURGAN prints "5 Yıl ve Üzeri Dağıtılamayan" without a gap; the years over five were left out."""
    lines = {5: ("1-5 yıl 5 Yıl ve Üzeri Dağıtılamayan Toplam", "", None, None)}
    words = {5: [(300, 340, "1-5 yıl"), (355, 400, "5 Yıl ve Üzeri"), (402, 465, "Dağıtılamayan"), (480, 520, "Toplam")]}
    spans = {1: {k: [(300 + 60 * k, 340 + 60 * k)] for k in range(4)}}
    cols = _headers({1: [5]}, spans, lines, words, 1, END)[1]["cols"]
    assert [cols[k]["bucket"] for k in (1, 2)] == [">1800", "dagitilamayan"]


def test_as_many_currency_names_as_columns_name_one_each():
    """QNBFB: "TP YP Toplam" stands a little beside its figures, and two of the names fell on one column."""
    slid = [attrs(t, END) for t in ("Cari Dönem TP YP", "Cari Dönem", "Toplam Önceki Dönem", "TP YP", "", "Toplam")]
    for p, period in zip(slid, ["cari"] * 3 + ["onceki"] * 3):
        p["period"] = period
    named = N._one_name_each(slid)
    assert [(p["currency"], p["total"]) for p in named] == [(a["currency"], a["total"]) for a in map(attrs, ("TP", "YP", "Toplam"))] * 2
    assert [p["period"] for p in named] == ["cari"] * 3 + ["onceki"] * 3
    short = [attrs(t) for t in ("TP YP", "", "")]  # the third name was not printed: nobody knows which column is which
    assert N._one_name_each(short) is short


def test_amounts_do_not_fill_a_form_of_rates():
    """EMLAK: the balance sheet by currency has the same row names as the form of interest rates."""
    B = table(["Cari Dönem TP", "Cari Dönem YP"], NAMES, TITLE + " (%)")
    heads = ["Cari Dönem TP", "Cari Dönem YP"]
    assert read_one(B, grid(heads, [(n, [48250.0, 3912.0]) for n in NAMES], TITLE))["cells"] == {}
    assert read_one(B, grid(heads, [(n, [48.25, 3.9]) for n in NAMES], TITLE))["cells"][0, 1] == 48.25


def lines_of(*printed):
    return [dict(label=label, cells=cells, header=1, line=i, variants=(label,)) for i, (label, cells) in enumerate(printed)]


def test_the_number_of_a_row_alone_on_its_line_is_no_figure():
    """AKTIF: "6 Türev finansal araçlar toplam risk tutarı" / "(4 ve 5 inci satırların toplamı) 2,522,016 ..."."""
    rows = lines_of(("6 Toplam risk tutarı", [None, 6.0]), ("(4 ve 5 inci satırların toplamı)", [2522016.0, 2301554.0]), ("Diğer", [1.0, 2.0]))
    grids._numbers_alone(rows)
    _name_variants(rows)
    assert rows[0]["cells"] is None and any("Toplam risk tutarı" in v for v in rows[1]["variants"])
    kept = lines_of(("6 Ay", [None, 6.0]), ("Toplam", [1.0, 2.0]))  # the next line is a row of its own
    grids._numbers_alone(kept)
    assert kept[0]["cells"] == [None, 6.0]


def test_the_end_of_a_name_takes_no_line_below_it():
    """TSKB: "(%) Uygulanacak Tamponlar" holds the end of one name and the heading of the next part."""
    rows = lines_of(
        ("Çekirdek Sermaye Yeterliliği Oranı", None), ("(%) Uygulanacak Tamponlar", [12.5, 13.1]),
        ("Toplam ek sermaye gereksinimi oranı", None), ("(%)", [2.5, 2.5]), ("Başka satır", [1.0, 1.0]),
    )
    _name_variants(rows)
    assert "Çekirdek Sermaye Yeterliliği Oranı (%)" in rows[1]["variants"]
    assert not any("Uygulanacak" in v or "ek sermaye" in v for v in rows[1]["variants"])
    assert "Toplam ek sermaye gereksinimi oranı (%)" in rows[3]["variants"]


def heading_of(*printed, left=250):
    """Lines above a table, given as (words of the name column, words over the figures), the lowest last."""
    text, words = {}, {}
    for n, (name, over) in enumerate(printed):
        text[n] = (" ".join([name, *over]).strip(), "", None, None)
        words[n] = [(50, 60 + 4 * len(name), name)] * bool(name)
        for k, t in enumerate(over):
            words[n] += [(left + 90 * k + 25 * j + 5, left + 90 * k + 25 * j + 28, w) for j, w in enumerate(t.split())]
    return [text[n][0] for n in headerlines(list(text), text, words, END, left)[0]]


def test_a_long_first_row_ending_in_an_abbreviation_hides_no_heading():
    """EXIM 2025Q2: "… Satın Alınan Çekler) ve T.C." went on on the next line, and the page took the heading of the one before."""
    over = ("1 Aya Kadar", "1-3 Ay", "Toplam")
    assert heading_of(("Önceki Dönem", over), ("Varlıklar", ()), ("Çekler) ve T.C.", ()), ("Merkez Bankası", ()))[:1] == ["Önceki Dönem 1 Aya Kadar 1-3 Ay Toplam"]
    assert heading_of(("Önceki Dönem", over), ("Bir cümle biter.", ())) == []


def test_the_name_of_a_group_does_not_hide_the_heading_above_it():
    """ANADOLU: "Finansal Varlıklar:" stands between the levels and the first row, in the column of the names."""
    levels = ("", ["1. Seviye", "2. Seviye", "3. Seviye", "Toplam"])
    assert heading_of(("", ["31 Aralık 2025"]), levels, ("Finansal Varlıklar:", [])) == ["31 Aralık 2025", "1. Seviye 2. Seviye 3. Seviye Toplam"]


def test_the_weeks_of_the_lowest_ratio_date_no_column():
    """TSKB: "İlgili Hafta 20/12/2024 ... 10/11/2023" stands right above the headings of the liquidity ratio."""
    weeks = ("İlgili Hafta", ["20/12/2024", "13/12/2024", "24/11/2023", "10/11/2023"])
    assert heading_of(weeks, ("", ["Cari Dönem TP+YP", "YP", "TP+YP", "YP"])) == ["Cari Dönem TP+YP YP TP+YP YP"]


def test_a_misprinted_liquidity_gap_is_the_liquidity_gap():
    """FIBA prints "Net Lidite Fazlası/(Açığı)"."""
    assert toks("Net Lidite Fazlası") == toks("Net Likidite Fazlası")


def test_six_columns_headed_loosely_are_named_by_their_order_and_their_sums():
    """DUNYAK 2024Q2 heads the prior off-balance items "TP TP TP"; HAYATK 2023Q3 heads both periods "Cari Dönem"."""
    names = [f"{p} Dönem {k}" for p in ("Cari", "Önceki") for k in ("TP", "YP", "Toplam")]
    B = table(names, NAMES, TITLE)
    rows = [dict(cells=[None, 10.0 * n, n, 11.0 * n, 3.0 * n, 0.0, 3.0 * n]) for n in range(1, 7)]
    whole = {c: n for n, c in enumerate(B["cols"], 1)}
    first, second, total, *_ = B["cols"]
    assert N._tl_fc_total(B, {first: 1, second: 2, total: 6}, [1, 2, 3, 4, 5, 6], rows) == whole
    assert N._tl_fc_total(B, {first: 4, second: 5, total: 6}, [1, 2, 3, 4, 5, 6], rows) is None  # the prior period stands first
    rows[2] = dict(cells=[None, 30.0, 3.0, 99.0, 9.0, 0.0, 9.0])
    assert N._tl_fc_total(B, {first: 1, second: 2, total: 6}, [1, 2, 3, 4, 5, 6], rows) is None  # no sum, no names


# ---------------------------------------------------------------- which reading stands
def reading(**more):
    return dict(dict(ok=True, score=1.0, coverage=1.0, heading=0.0, how=["sıra"], page=51, pairs=[(0, 0)], used=frozenset({(1, 0)}), start=(1, 0)), **more)


def test_the_summary_of_the_liquidity_ratio_stands_with_its_table():
    """FIBA, ODEA: its three rows have no title of their own; on another page nothing says what they are."""
    T = [dict(id="form-15", size=22), dict(id="form-16", size=3)]
    whole = reading(coverage=0.9)
    assert N._stands(T, 1, {0: whole, 1: reading()})
    assert not N._stands(T, 1, {0: whole, 1: reading(page=60)}) and not N._stands(T, 1, {1: reading()})
    assert not N._stands(T, 1, {0: reading(ok=False), 1: reading()}) and not N._stands(T, 1, {0: whole, 1: reading(coverage=0.5)})


def test_a_reading_its_headings_contradict_leaves_the_rows_to_a_table_that_fits():
    """AKBNK: the sheet of non-cash loans by class kept the rows of the guarantees and acceptances."""
    wrong, right = reading(ok=False, score=0.7), reading(score=0.9)
    assert N._is_claimed(wrong, [[right]])
    assert not N._is_claimed(wrong, [[reading(score=0.9, used=frozenset({(7, 7)}))]])  # other rows
    assert not N._is_claimed(wrong, [[reading(score=0.6)]]) and not N._is_claimed(reading(), [[reading(score=1.5)]])
