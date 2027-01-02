"""Tables the page capture takes for text, and blocks that hold two of them."""

from __future__ import annotations

import re
import sqlite3

from src.audit_reports import note_table_dataset as D
from src.audit_reports import note_table_grid as G
from src.audit_reports import note_table_unread as U
from src.audit_reports.note_table_unread import empty_rows, printed_unread, said_none

WIDTH = 4.0  # of one character, for the places of made-up figures


def amount(text: str):
    return float(text.replace(".", "")) if re.fullmatch(r"[\d.]+", text) and text.count(".") < 2 else text


def page(*printed, blocks=()):
    """`printed`: text, or (name, {right edge: figure}). Returns what `_unseen` and `_two_in_one` are given."""
    lines, cells, y = {}, {}, {}
    for ln, x in enumerate(printed):
        name, figures = (x, {}) if isinstance(x, str) else x
        lines[ln] = (" ".join([name, *figures.values()]), name, None, None)
        y[ln] = 100.0 + 12 * ln
        if figures:
            cells[1, ln] = [(None, right - WIDTH * len(f), float(right), amount(f)) for right, f in figures.items()]
    for number, first, last, columns in blocks:
        for ln in range(first, last + 1):
            lines[ln] = (*lines[ln][:2], number, ln)
            cells[1, ln] = [(columns.index(c[2]) if c[2] in columns else None, *c[1:]) for c in cells.get((1, ln), ())]
    return lines, cells, [(n, a, z, len(c)) for n, a, z, c in blocks], y


def unseen(*printed, blocks=()):
    lines, cells, known, y = page(*printed, blocks=blocks)
    found = G._unseen(lines, 1, cells, known, y)
    return [(first, last, wide) for _, first, last, wide in found], lines, cells


def test_two_rows_and_rows_of_dashes_are_tables():
    """GARAN 2024Q2 prints its valuation of shares in two rows, EMLAK 2021Q3 three empty tables of the risk group."""
    found, *_ = unseen(
        "13.6 Hisse senedi karşılığı", ("Cari Dönem", {300: "1.250", 400: "98"}), ("Önceki Dönem", {300: "940", 400: "77"}),
        "Bankanın dahil olduğu risk grubuna ait krediler", ("Dönem başı bakiyesi", {250: "-", 300: "-", 350: "-"}), ("Dönem sonu bakiyesi", {250: "-", 300: "-", 350: "-"}),
    )
    assert found == [(1, 2, 2), (4, 5, 3)]


def test_one_column_needs_its_period_above_it():
    rows = [("Kar", {400: "27.218"}), ("Zarar", {400: "25.838"}), ("Kambiyo işlemlerinden", {400: "-"}), ("Net", {400: "1.379"})]
    found, _, cells = unseen("5. Ticari kar/zarar", "1 Ocak - 31 Aralık 2024", *rows)
    assert found == [(2, 5, 1)] and [cells[1, ln][0][0] for ln in (2, 3, 4, 5)] == [0, 0, 0, 0]
    assert unseen("İçindekiler", "Bölüm Sayfa", *rows)[0] == []  # a table of contents has page numbers and no period
    assert unseen("5. Ticari kar/zarar", "1 Ocak - 31 Aralık 2024", *rows[:3])[0] == []


def test_the_rows_of_dashes_below_a_block_of_one_column_belong_to_it():
    """DUNYAK 2024Q4: the capture ends the provisions at the last row that prints a figure."""
    printed = ["31 Aralık 2024", ("Genel", {400: "369.935"}), ("Özel", {400: "12"}), ("Menkul değerler", {400: "-"}), ("Diğer", {400: "-"}), ("Toplam", {400: "369.947"})]
    found, lines, cells = unseen(*printed, blocks=[(1, 1, 2, [400])])
    assert found == [(1, 5, 1)] and lines[5][2] == 1 and cells[1, 5][0][0] == 0


def test_text_that_ends_with_a_date_or_a_number_is_no_table():
    assert unseen("Rapor", ("Banka 2019 yılında", {300: "31.12.2019"}), ("Banka 2020 yılında", {300: "31.12.2020"}))[0] == []
    assert unseen(("Bakiye", {300: "15", 400: "20"}), "2. Başka bir başlık", ("Bakiye", {300: "15", 400: "20"}))[0] == []


def test_two_tables_of_one_block_with_the_same_names_are_parted():
    """BURGAN 2021Q4: write-offs by sector under bad loans by sector, each with columns of its own."""
    sectors = ["Tarım", "Sanayi", "İnşaat", "Hizmetler", "Toplam"]
    first = [(s, {300: f"1.{n}00", 400: f"{n}00"}) for n, s in enumerate(sectors, 1)]
    second = [(s, {280: "-", 380: "-"}) for s in sectors]
    lines, cells, blocks, _ = page(*first, "Kayıttan düşülen", *second, blocks=[(1, 0, 10, [280, 300, 380, 400])])
    parted = G._two_in_one(lines, 1, cells, blocks)
    assert [(a, z) for _, a, z, _ in parted] == [(0, 4), (6, 10)] and lines[5][2] is None and lines[6][2] != lines[4][2]
    other = [(s, {280: "-", 380: "-"}) for s in ("Avro", "Dolar", "Yen", "Sterlin", "Genel toplam")]
    lines, cells, blocks, _ = page(*first, "Kurlar", *other, blocks=[(1, 0, 10, [280, 300, 380, 400])])
    assert G._two_in_one(lines, 1, cells, blocks) == blocks  # other names: the rows alone tell them apart


def row(label, *cells):
    return {"label": label, "cells": list(cells) if cells else None, "header": 1, "variants": (label,), "lines": ((0, 0),)}


def test_balances_named_by_their_dates_open_and_close_the_movement():
    """ALNTF: "31 Aralık 2019 … 31 Mart 2020"; the first date above the columns is a row's, not theirs."""
    def movement(last="31 Mart 2020"):
        return [row("31 Aralık 2019", 111), row("Dönem içinde intikal", 26), row("Tahsilat", -9), row("Satılan", 0), row(last, 42)]

    headers = {1: {"period": "onceki", "cols": {0: {"text": "III. Grup", "period": "onceki"}}}}
    rows = movement()
    G._dated_balances(rows, headers, (2020, 3))
    assert "Önceki Dönem Sonu Bakiyesi" in rows[0]["variants"] and "Dönem Sonu Bakiyesi" in rows[4]["variants"]
    assert headers[1]["period"] == headers[1]["cols"][0]["period"] == "cari"
    rows = movement("Bakiye")
    G._dated_balances(rows, headers, (2020, 3))
    assert rows[0]["variants"] == ("31 Aralık 2019",)


def test_the_number_of_a_title_is_not_its_figure():
    rows = [row("4. İtfa edilmiş maliyeti üzerinden değerlenen", 4.0), row("4. Borçlanma senetleri", 125.0)]
    G._only_its_number(rows)
    assert rows[0]["cells"] is None and rows[1]["cells"] == [125.0]


def test_a_block_number_is_never_used_twice():
    found, lines, _ = unseen(
        "1. Bir", ("a satırı", {300: "1", 400: "2"}), ("b satırı", {300: "1", 400: "2"}),
        "2. İki", ("c satırı", {300: "1", 400: "2"}), ("d satırı", {300: "1", 400: "2"}),
    )
    assert len(found) == 2 and len({x[2] for x in lines.values() if x[2]}) == 2
    assert all(re.fullmatch(r"\d+", str(x[2])) for x in lines.values() if x[2])


# ---------------------------------------------------------------- printed, and not read
ROWS = ["Sermaye Tahsisli Krediler", "Tazmin Edilen Teminatlar", "Birikmis Temettu Tutari", "Iskonto Edilen Senetler"]
OTHERS = ["Nakit Karsiliklar", "Yolda Bekleyenler", "Kasa Fazlasi", "Muhtelif Alacaklar"]
LAYOUT = [dict(name=name, rows=list(enumerate(names))) for name, names in (("Serbest karşılıklar", ROWS), ("Diğer aktifler", OTHERS))]


def capture(path, *pages):
    """A capture with the printed lines of each page, as `note_table_grid` and the check read them."""
    con = sqlite3.connect(path)
    con.execute("create table bank_audit_document_lines (bank_ticker, period, kind, page, line_order, text)")
    con.executemany(
        "insert into bank_audit_document_lines values ('AKBNK', '2025Q4', 'unconsolidated', ?, ?, ?)",
        [(page, ln, text) for page, lines in enumerate(pages, 1) for ln, text in enumerate(lines, 1)],
    )
    con.commit()
    con.close()
    return str(path)


def unread(db, results=None, G=(), used=(), layout=LAYOUT):
    return printed_unread(layout, list(G), results or {}, set(used), db, ("AKBNK", "2025Q4", "unconsolidated"), "u")


def test_a_note_whose_rows_stand_beside_figures_is_printed(tmp_path):
    db = capture(tmp_path / "a.db", ["1 Ocak 2025"], ["a) Serbest karşılıklar", *(f"{n} 1.250 -" for n in ROWS[:3]), ROWS[3]])
    assert unread(db) == {0: ("printed", 2, 1.0)}
    assert unread(db, {0: {"cells": {(0, 1): 1.0}}}) == {}  # it was read
    few = capture(tmp_path / "b.db", ["a) Muhtelif borçlar", *(f"{n} 1.250 -" for n in ROWS)])
    assert unread(few) == {}  # four names any note may hold, and not under this one's title


def test_names_without_figures_or_far_apart_are_no_table(tmp_path):
    told = capture(tmp_path / "a.db", [f"{n} hakkında açıklama yapılmıştır." for n in ROWS])
    assert unread(told) == {}
    filler = [f"Başka satır {n} 15" for n in range(30)]
    spread = capture(tmp_path / "b.db", [x for n in ROWS for x in (f"{n} 1.250 -", *filler)])
    assert unread(spread) == {}


def test_a_note_of_one_row_or_without_a_title_is_sought_too(tmp_path):
    """AKBNK: three notes of one row; the provisions of the first two stages stand under the loans by class, without a title."""
    layout = [dict(name="Borçlanma araçlarına verilen faizler", rows=[(1, "Borçlanma Araçlarına Verilen Faizler")]), LAYOUT[1]]
    db = capture(tmp_path / "a.db", ["3. Borçlanma araçlarına verilen faizler:", "Cari Dönem Önceki Dönem", "Borçlanma Araçlarına Verilen Faizler 794 429"])
    assert unread(db, layout=layout) == {0: ("printed", 1, 1.0)}
    stages = [dict(id="form-33", name="Birinci ve ikinci aşama karşılıkları", rows=[(1, "12 Aylık Beklenen Zarar Karşılığı"), (2, "Kredi Riskinde Önemli Artış")]), LAYOUT[1]]
    rows = ["12 Aylık Beklenen Zarar Karşılığı 5 -", "Kredi Riskinde Önemli Artış - 7"]
    loans, expenses = (capture(tmp_path / f"{n}.db", [title, *rows]) for n, title in enumerate(("Standart Nitelikli Krediler Yakın İzlemedeki Krediler", "Karşılık giderleri")))
    assert [[*unread(db, layout=stages)] for db in (loans, expenses)] == [[0], []]


def test_a_participation_bank_pays_a_share_of_profit():
    assert U._in_words_of("K", "Verilen kâr payı, KAR PAYLARI") == "Verilen faiz, faizler" and U._in_words_of("M", "kar payı") == "kar payı"


def test_a_line_another_table_was_read_from_is_no_sign_of_this_one(tmp_path):
    db = capture(tmp_path / "a.db", ["Serbest karşılıklar", *(f"{n} 1.250 -" for n in ROWS)])
    G = [dict(page=1, rows=[dict(line=ln, cells=[1.0]) for ln in (2, 3, 4, 5)])]
    assert unread(db, G=G, used={(0, 0), (0, 1), (0, 2), (0, 3)}) == {}
    assert unread(db, G=G) == {0: ("similar", 1, 1.0)}  # kept as the bank printed it


def test_a_note_for_consolidated_reports_is_not_sought_in_the_others(tmp_path):
    db = capture(tmp_path / "a.db", ["Serbest karşılıklar", *(f"{n} 1.250 -" for n in ROWS)])
    assert unread(db, layout=[LAYOUT[0] | {"only": "c"}, LAYOUT[1]]) == {}


# ---------------------------------------------------------------- a note in the bank's own columns
def own(why="sütunlar eşleşmedi", heading=0.9, taken=(), cells=None, form=3):
    rows = [dict(cells=[7.0, None, 0.0], header=1), dict(cells=[3.0, None, 4.0], header=1), dict(cells=[10.0, None, 4.0], header=1)]
    G = [dict(page=61, n_cols=3, rows=rows, headers={1: dict(cols={0: {"text": "Cari Dönem TP"}, 2: {"text": ""}})})]
    named = {(0, k): (name, (name.lower(), "x")) for k, name in enumerate(("Ortaklardan", "Diğerlerinden", "Toplam"))}
    taken = set(taken)
    return D._own_columns([dict(name="Temettü", rows=list(enumerate("abc"[:form])))], G, {0: dict(cells=cells or {}, named=named, why=why, heading=heading)}, taken), taken


def test_a_known_note_in_other_columns_is_kept_under_the_banks_headings():
    (block,), taken = own()
    assert (block["page"], block["table"], block["context"]) == (61, 0, "Temettü: bankanın kendi sütunları")
    assert [c["label"] for c in block["columns"]] == ["Cari Dönem TP", "Sütun 3"]  # the empty middle column is none
    assert [(r["label"], r["values"]) for r in block["rows"]] == [("ortaklardan", [7.0, 0.0]), ("diğerlerinden", [3.0, 4.0]), ("toplam", [10.0, 4.0])]
    assert taken == {(0, 0), (0, 1), (0, 2)}


def test_rows_of_another_table_or_under_another_heading_are_not_kept_twice():
    assert own(taken={(0, 1)})[0] == [] and own(cells={(0, 1): 7.0})[0] == []
    assert own(why="başlık çelişiyor", heading=0.1)[0] == []


def test_a_note_of_one_row_in_other_columns_is_kept_too():
    """ALBRK splits the profit share paid to its subsidiaries by currency, ALNTF does not split its interest on bonds."""
    G = [dict(page=5, n_cols=2, rows=[dict(cells=[5.0, 7.0], header=1)], headers={})]
    results = {0: dict(cells={}, named={(0, 0): ("Verilen", ("verilen", "x"))}, why="başlık belirsiz", heading=0.9)}
    assert [len(D._own_columns([dict(name="Faiz", rows=list(enumerate(rows)))], G, results, set())) for rows in ("a", "ab")] == [1, 0]


NOTES = [
    dict(id="form-51", name="Borsaya kote edilen iştirakler"), dict(id="form-49", name="İştiraklere ilişkin bilgiler"),
    dict(id="form-56", name="Mevduatın vade yapısına ilişkin bilgiler"), dict(id="form-60", name="Alım satım amaçlı türev finansal borçlara ilişkin negatif farklar tablosu"),
    dict(id="form-63", name="Riskten korunma amaçlı türev finansal borçlara ilişkin negatif farklar tablosu"), dict(id="form-88", name="Risk grubu ile yapılan vadeli işlemler ve opsiyonlar"),
    dict(id="form-80", name="Temettü gelirlerine ilişkin açıklamalar"), dict(id="form-80-onceki", name="Temettü gelirlerine ilişkin açıklamalar", prior_of="form-80"),
]


def none(tmp_path, *lines, results=None):
    db = capture(tmp_path / f"{len(list(tmp_path.iterdir()))}.db", list(lines))
    return {NOTES[i]["id"] for i in said_none(NOTES, results or {}, db, ("AKBNK", "2025Q4", "unconsolidated"), "M")}


def test_the_bank_says_that_it_has_nothing_to_give(tmp_path):
    assert none(tmp_path, "f) Borsaya kote edilen iştirakler: Bulunmamaktadır (31 Aralık 2024: Bulunmamaktadır).", "g) Diğer") == {"form-51"}
    assert none(tmp_path, "Toplam 75.998 75.998", "Borsaya kote edilen iştirakler", "Yoktur.", "Yurt içi krediler", "Krediler 3.860 3.339") == {"form-51"}
    title = ("1.3. Ana Ortaklık Banka’nın dahil olduğu risk grubu ile yaptığı vadeli işlemler ile opsiyon", "sözleşmeleri ile benzeri diğer sözleşmelere ilişkin bilgiler")
    assert none(tmp_path, *title, "Bulunmamaktadır.") == {"form-88"}
    assert none(tmp_path, "3. Temettü gelirlerine ilişkin açıklamalar", "Bankalarca Kamuya Açıklanacak Finansal Tablolar Hakkında", "Tebliğ’in 25’inci maddesi uyarınca hazırlanmamıştır.") == {"form-80", "form-80-onceki"}
    assert none(tmp_path, "f) Borsaya kote edilen iştirakler: Bulunmamaktadır.", results={0: {"cells": {(0, 1): 1.0}}}) == set()  # it was read


def test_a_title_without_a_number_that_ends_in_none(tmp_path):
    """AKBNK prints the title and the word on one line, under a table whose last row has figures."""
    assert none(tmp_path, "Diğer 1.250 3.860", "Borsaya kote edilen iştiraklere ilişkin bilgiler: Bulunmamaktadır.", "105") == {"form-51"}


def test_notes_the_banks_title_otherwise(tmp_path):
    """ING prints "… türev finansal araçlara ilişkin negatif farklar tablosu" and "Sermaye benzeri kredilere ilişkin bilgiler"."""
    for title in ("7.1. Riskten korunma amaçlı türev finansal araçlara ilişkin negatif farklar tablosu", "e. Riskten korunma amaçlı türev finansal borçlara ilişkin bilgiler"):
        assert none(tmp_path, title, "Bulunmamaktadır (31 Aralık 2022: Bulunmamaktadır).") == {"form-63"}
    assert none(tmp_path, "7. Riskten korunma amaçlı türev finansal varlıklara ilişkin pozitif farklar tablosu", "Bulunmamaktadır.") == set()  # the assets


def test_something_else_it_has_not_is_no_missing_note(tmp_path):
    assert none(tmp_path, "a) Mevduatın vade yapısına ilişkin bilgiler:", "Banka’nın 7 gün ihbarlı mevduatı bulunmamaktadır.", "Tasarruf mevduatı 1.250.000 98.000") == set()
    assert none(tmp_path, "6. Riskten korunma amaçlı türev finansal borçlara ilişkin negatif farklar tablosu", "Bulunmamaktadır.") == {"form-63"}  # not form-60
    far = "Banka’nın konsolide sermaye yeterliliği standart oranına dahil edilen iştiraklerinden kaynaklanan gereksinimi yoktur."
    assert none(tmp_path, "9. İştiraklere ilişkin bilgiler", far) == set()
    before = "3. Temettü gelirlerine ilişkin açıklamalar: Bulunmamaktadır (31 Aralık 2024: 125 TL)."
    assert none(tmp_path, before) == {"form-80"}  # the year before had some


# ---------------------------------------------------------------- rows of a main statement without a figure
EQUITY = ["I. Önceki Dönem Sonu Bakiyesi", "II. Yapılan Düzeltmeler", "V. Nakden Gerçekleştirilen Sermaye Artırımı", "VII. Ödenmiş Sermaye Enflasyon Farkı", "Dönem Sonu Toplam Bakiyesi"]


def without_figures(tmp_path, *printed):
    """`printed`: the lines of the statement's page; a line that ends in a figure was read under the row it names."""
    db = capture(tmp_path / f"{len(list(tmp_path.iterdir()))}.db", list(printed))
    at = {no: ln for ln, text in enumerate(printed, 1) for no, name in enumerate(EQUITY) if text.startswith(name) and text[-1].isdigit()}
    rows = [dict(line=ln, label=text, cells=[1.0, 2.0] if text[-1].isdigit() else None) for ln, text in enumerate(printed, 1)]
    used = {(0, ln - 1) for ln in at.values()}
    r = dict(cells={(no, 1): 1.0 for no in at}, source={(no, 1): (1, ln) for no, ln in at.items()}, labels={no: EQUITY[no] for no in at}, extra=[], used=used)
    layout = [dict(id="stmt-equity", name="Özkaynak", rows=list(enumerate(EQUITY)))]
    absent = empty_rows(layout, [dict(page=1, rows=rows)], {0: r}, db, ("AKBNK", "2025Q4", "unconsolidated"))
    return r.get("blank", {}), absent


def test_a_row_the_bank_left_empty_and_a_row_it_does_not_print(tmp_path):
    """ISCTR 2020 prints "V. …" without a figure, DUNYAK no "BEKLENEN ZARAR KARŞILIKLARI GİDERLERİ" at all: neither was lost."""
    first, second, last = f"{EQUITY[0]} 4.500.000 120", f"{EQUITY[1]} 10 20", f"{EQUITY[4]} 4.500.010 140"
    blank, absent = without_figures(tmp_path, first, second, EQUITY[2], last)
    assert blank == {2: EQUITY[2]} and absent == {(0, 3)}
    blank, absent = without_figures(tmp_path, first, second, "V. Nakden Gerçekleştirilen Sermaye Artırımı (*) 75 80", last)
    assert blank == {} and absent == {(0, 3)}  # its figures were printed and read
    # the same name after the last row, as in a note under the table, says nothing about the row
    blank, _ = without_figures(tmp_path, first, second, last, "(*) Açıklama 5.4'te verilmiştir", EQUITY[2])
    assert blank == {}


def test_a_row_is_not_called_unprinted_while_figures_are_left_over(tmp_path):
    first, last = f"{EQUITY[0]} 4.500.000 120", f"{EQUITY[4]} 4.500.010 140"
    assert without_figures(tmp_path, first, "Sermye artrm 75 80", last) == ({}, set())  # a garbled name may be the row sought
    assert without_figures(tmp_path, first, EQUITY[1][:-1] + " 10", *EQUITY[2:4], last)[1] == set()
    assert (0, 4) not in without_figures(tmp_path, first)[1]  # a total that is not there is always worth a look
