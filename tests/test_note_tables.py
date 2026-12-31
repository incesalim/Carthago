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
from src.audit_reports import note_tables as N
from src.audit_reports.note_table_grid import _heading_text
from src.audit_reports.note_table_headers import attrs, bucket, currency, headerlike, periodof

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
    from src.audit_reports import note_table_grid as grids

    said = grids._subject_so_far({}, ["1.7 İştiraklere ilişkin bilgiler", "Bulunmamaktadır."])
    assert said == {"owned": 0}
    said = grids._subject_so_far(said, ["1.8 Bağlı ortaklıklara ilişkin bilgiler"])
    assert grids._subject_so_far(said, ["İştirakler ve bağlı ortaklıklara ilişkin bilgiler"]) == {"owned": 1}
    said = grids._subject_so_far(said, ["b. Alım satım amaçlı türev finansal borçlara ilişkin negatif farklar tablosu"])
    assert said == {"owned": 1, "derivatives": 1}


def test_a_name_may_start_lines_before_its_figures():
    from src.audit_reports import note_table_grid as grids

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
    from src.audit_reports import note_table_grid as grids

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
