"""Under a large change: the note that adds up to the line, the odd rows, the new sentences. On made-up reports."""

import sqlite3

import pytest

from src.analyst.base.read import ordinal, period_of
from src.analyst.roots.report import _effect, _status, bank_file, money, quote, render
from src.analyst.roots.roots import Dig, Root, dig, leading
from src.analyst.roots.scan import scan
from src.analyst.roots.tables import Node, Part, Report, Reports, changes, compare, found_breakdown
from src.analyst.roots.text import Pair, Sentence, body, new_sentences, number, pairs, sentences, worth
from src.audit_reports.note_table_dataset import SCHEMA

KIND = "unconsolidated"
NOW = ordinal("2026Q3")


# ------------------------------------------------------------------ text
def test_numbers_are_read_as_either_side_prints_them():
    assert [number(x) for x in ("1.234", "1,234", "12,5", "(8.000)", "13.60")] == [1234, 1234, 12.5, -8000, 13.6]


def test_an_amount_with_its_comparative_is_a_pair_in_the_reports_unit():
    s = Sentence(100, "Diğer faaliyet gelirleri", "Diğer faaliyet gelirleri içerisinde 8.000 TL (30 Eylül 2025: 11.000 TL) serbest karşılık iptali bulunmaktadır.")
    (p,) = pairs(s, 1000.0)
    assert (p.now, p.then) == (8_000_000, 11_000_000)
    assert "serbest karşılık iptali" in p.what


def test_a_list_and_its_bracket_are_paired_by_position():
    s = Sentence(1, "", "Cari dönemde 10 TL satış ve 20 TL iptal geliri (30 Eylül 2025: 3 TL satış ve 4 TL iptal geliri) elde edilmiştir.")
    assert [(p.now, p.then) for p in pairs(s, 1.0)] == [(10, 3), (20, 4)]


def test_an_amount_alone_is_no_pair():
    assert pairs(Sentence(1, "", "Banka 500 TL tutarında kredi satmıştır."), 1.0) == []


def test_a_sentence_over_two_pages_keeps_its_first_page_and_its_heading():
    pages = [["5. Diğer faaliyet gelirlerine ilişkin bilgiler\nBanka'nın cari dönem diğer faaliyet gelirlerinin önemli bir bölümü geçmiş yıllarda ayrılan karşılıkların\niptalinden kaynaklanan gelirler ile"],
             ["aktiflerin satışından elde edilen gelirlerden oluşmaktadır."]]
    (s,) = sentences(pages)
    assert s.page == 1 and s.heading.startswith("Diğer faaliyet gelir") and s.text.endswith("oluşmaktadır.")


def test_the_activity_report_at_the_end_is_not_a_note():
    pages = [["x"]] * 9 + [["Ara Dönem Faaliyet Raporu"]]
    found = [Sentence(3, "", "a"), Sentence(10, "", "b")]
    assert body(found, pages) == found[:1]


def test_a_sentence_is_new_only_if_no_report_said_it_with_other_figures():
    old = Sentence(5, "", "30 Haziran 2026 tarihi itibarıyla Banka 120 TL tutarında serbest karşılık ayırmış bulunmaktadır ve giderlere yansıtmıştır.")
    again = Sentence(5, "", "30 Eylül 2026 tarihi itibarıyla Banka 450 TL tutarında serbest karşılık ayırmış bulunmaktadır ve giderlere yansıtmıştır.")
    fresh = Sentence(52, "", "İçsel derecelendirmeye dayalı yaklaşıma 31 Temmuz 2026 dönemi itibarıyla geçiş yapılmıştır.")
    assert new_sentences([again, fresh], [[old]]) == [fresh]
    assert worth(fresh) == 3


@pytest.mark.parametrize("text", [
    "TCMB para politikası duruşunda değişikliğe giderek yöntem değişikliği yapmıştır.",  # the world, not the bank
    "Geçiş Sürecinde Ana Sermaye ve Katkı Sermaye Toplamından İndirilecek Unsurlar",  # the name of a row
    "Sayın Ahmet Genel Müdür Yardımcılığı görevine atanmıştır ve sermaye artırımı yapılmıştır.",
])
def test_dull_sentences_are_left_out(text):
    assert worth(Sentence(1, "", text)) == 0


# ---------------------------------------------------------------- tables
def block(*rows):
    from src.analyst.roots.tables import Row
    return Report(1.0, {}, {1: ("Diğer faaliyet gelirleri", 99, [Row(label, {1: a, 2: b}) for label, a, b in rows])}, set())


def test_a_breakdown_counts_only_if_it_adds_up_in_both_columns():
    good = block(("Karşılık iptali", 800, 1100), ("Aktif satışı", 150, 300), ("Diğer", 50, 100), ("Toplam", 1000, 1500))
    parts = found_breakdown(good, 1000, 1500)
    assert [(p.label, p.now, p.page) for p in parts] == [("Karşılık iptali", 800, 99), ("Aktif satışı", 150, 99), ("Diğer", 50, 99)]
    bad = block(("Karşılık iptali", 800, 1100), ("Aktif satışı", 150, 400), ("Diğer", 50, 100), ("Toplam", 1000, 1500))
    assert found_breakdown(bad, 1000, 1500) is None


def test_parts_of_a_part_carry_the_page_too():
    r = block(("Kredi kartı", 700, 500), ("Promosyon", 400, 100), ("Diğer kart", 300, 400), ("Kira", 300, 500), ("Toplam", 1000, 1000))
    card = found_breakdown(r, 1000, 1000)[0]
    assert [c.page for c in card.children] == [99, 99]


def test_a_quarter_is_the_difference_of_two_reports():
    trees = {NOW: [Node("İptal", 90, 50)], NOW - 1: [Node("İptal", 30, 20)], NOW - 2: [Node("iptal", 10, 5)]}
    (p,) = changes(trees, NOW, 1, True)
    assert (p.now, p.then, p.span) == (60, 20, "quarter")
    (p,) = changes(trees, NOW, 4, True)  # last year's quarter stands in the comparatives
    assert (p.now, p.then, p.span) == (60, 30, "quarter")


def test_without_the_earlier_report_the_months_so_far_are_compared():
    (p,) = changes({NOW: [Node("İptal", 90, 50)]}, NOW, 1, True)
    assert (p.now, p.then, p.span) == (90, 50, "ytd")
    assert changes({NOW: [Node("İptal", 90, 50)]}, NOW, 1, True, beside=False) == []


def test_a_part_that_left_the_table_is_still_a_part():
    parts = {p.label: p.change for p in compare([Node("Konut", 10, 0)], [Node("Konut", 8, 0), Node("Taşıt", 5, 0)])}
    assert parts == {"Konut": 2, "Taşıt": -5}


def test_leading_shows_the_parts_of_a_part_instead_of_it():
    parts = [Part("Pazarlama", 20, 10, 1, "quarter", 0, ""), Part("Promosyon", 19, 9, 1, "quarter", 1, "Pazarlama"), Part("Kira", 5, 5, 1, "quarter", 0, "")]
    shown, share = leading(parts)
    assert [p.label for p in shown] == ["Promosyon"] and share == 1


# ------------------------------------------------------------ a database
@pytest.fixture
def con():
    c = sqlite3.connect(":memory:")
    c.executescript(SCHEMA)
    c.executemany("INSERT INTO report_tables VALUES (?, ?, ?, 'x', 'form', ?)", [
        ("stmt-assets", 1, "Varlıklar", None), ("stmt-liabilities", 2, "Yükümlülükler", None), ("stmt-income", 3, "Gelir", None), ("form-69", 4, "Gayrinakdi krediler", None), ("form-11", 5, "Vade", None)])
    c.executemany("INSERT INTO report_columns VALUES (?, ?, ?, ?, ?, ?)", [
        ("form-69", 1, 1, "Cari Dönem", "current", None), ("form-69", 2, 2, "Önceki Dönem", "prior", None), ("form-11", 7, 1, "Toplam", "current", None),
        ("stmt-assets", 4, 1, "Toplam", "current", None), ("stmt-liabilities", 4, 1, "Toplam", "current", None)])
    c.executemany("INSERT INTO report_rows VALUES (?, ?, ?, ?, NULL)", [
        ("form-69", 1, 1, "Teminat mektupları"), ("form-69", 2, 2, "Akreditifler"), ("form-11", 1, 1, "Bankalar"), ("stmt-assets", 56, 1, "Toplam"), ("stmt-liabilities", 38, 1, "Özkaynaklar"),
        ("stmt-income", 37, 1, "VII. DİĞER FAALİYET GELİRLERİ")])
    for i in range(12):
        for n in range(NOW - 11, NOW + 1):
            q = period_of(n)
            c.execute(
                "INSERT INTO report_filings (bank_ticker, period, kind, bank_group, printed_unit, source_file, reader_version, tables_read,"
                " figures_printed, figures_in_layout, figures_as_printed, numbers_left_out, extracted_at)"
                " VALUES (?, ?, ?, 'mevduat', 'bin', 'f', 'v', 1, 1, 1, 1, 0, '')", (f"B{i}", q, KIND))
            wobble = 1 + ((i * 7 + n * 3) % 5) / 100
            for t, r, col, v in (("stmt-assets", 56, 4, 1e6), ("stmt-liabilities", 38, 4, 1e5), ("form-69", 1, 1, 5e4 * wobble), ("form-69", 2, 1, 2e4 * wobble), ("form-11", 1, 7, 2e4 * wobble)):
                put(c, f"B{i}", q, t, r, col, v)
            put(c, f"B{i}", q, "form-69", 1, 2, 5e4)
            put(c, f"B{i}", q, "form-69", 2, 2, 2e4)
    return c


def put(c, bank, period, table, row, col, v, verdict="proven"):
    prior = "prior" if (table, col) == ("form-69", 2) else "current"
    c.execute("INSERT OR REPLACE INTO report_figures VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '', 7)", (bank, period, KIND, table, row, col, prior, v, v, verdict))


def test_an_ordinary_quarter_has_no_odd_row(con):
    assert scan(con, KIND, NOW) == []


def test_a_jump_is_found_once_and_only_in_tables_that_name_something(con):
    put(con, "B3", "2026Q3", "form-69", 2, 1, 7e4)
    put(con, "B3", "2026Q3", "form-11", 1, 7, 9e4)  # the same book by maturity jumps all the time
    (o,) = scan(con, KIND, NOW)
    assert (o.bank, o.row, o.now, o.page) == ("B3", "Akreditifler", 7e4, 7) and not o.restated and o.against is None


def test_the_row_the_money_came_from_stands_beside_it(con):
    put(con, "B3", "2026Q3", "form-69", 2, 1, 6.5e4)
    put(con, "B3", "2026Q3", "form-69", 1, 1, 5e3)
    (o,) = scan(con, KIND, NOW)
    assert {o.row, o.against[0]} == {"Akreditifler", "Teminat mektupları"}


def test_a_comparative_that_was_rewritten_is_a_new_layout_not_a_move(con):
    put(con, "B3", "2026Q3", "form-69", 2, 1, 7e4)
    put(con, "B3", "2026Q3", "form-69", 2, 2, 6.8e4)  # it says last year end was 68, the year-end report said 20
    (o,) = scan(con, KIND, NOW)
    assert o.restated


def test_a_doubtful_figure_is_no_finding(con):
    put(con, "B3", "2026Q3", "form-69", 2, 1, 7e4, "doubtful")
    assert scan(con, KIND, NOW) == []


def other_income(con, bank="B3"):
    for period, now, then, parts in (("2026Q2", 300, 900, ((200, 700), (100, 200))), ("2026Q3", 1000, 1000, ((850, 750), (150, 250)))):
        put(con, bank, period, "stmt-income", 37, 2, now)
        put(con, bank, period, "stmt-income", 37, 3, then)
        for r, (label, x, y) in enumerate((("Karşılık iptalleri", *parts[0]), ("Aktif satışı", *parts[1]), ("Toplam", now, then))):
            for col, v in ((1, x), (2, y)):
                con.execute("INSERT INTO report_other_figures VALUES (?, ?, ?, 1, ?, ?, 'gelir', 'Diğer faaliyet gelirleri', ?, '', ?, 99, NULL)", (bank, period, KIND, r, col, label, v))


def test_a_line_is_followed_into_its_note(con):
    other_income(con)
    d = dig(Reports(con), ("B3", KIND), NOW, "other_income", 4, [])
    (p, *_) = d.roots[0].parts
    assert (p.label, p.now, p.then, p.span, p.page) == ("Karşılık iptalleri", 650, 50, "quarter", 99)
    assert _status(d, []) == "named"


# ---------------------------------------------------------------- report
def test_what_the_notes_leave_open_is_said_to_be_open():
    def one(label):
        return Dig([Root("t", "t", "w", [Part(label, 10, 1, 1, "quarter", 0, "")], 1.0)])
    assert [_status(one(x), []) for x in ("Diğer", "4.1.2.Diğer", "Dönem İçinde İntikal (+)", "Promosyon giderleri")] == ["open", "open", "open", "named"]
    assert _status(Dig(), []) == "open"
    assert _status(Dig(said=[Sentence(1, "", "x")]), []) == "told"


def test_figures_are_said_the_turkish_way():
    assert [money(v) for v in (8_000_000, 1_234_500_000, 65_000, -2_640_000, 0)] == ["8,0 milyar", "1.234 milyar", "65 milyon", "-2,6 milyar", "0"]
    assert _effect("bad_loans", -0.36).startswith("kredilere oranı 0,36 puan arttı")
    assert _effect("fees", 2.849) == "yıllık özkaynak kârlılığını 2,85 puan artırdı"


def test_a_quote_says_which_unit_its_amounts_are_in():
    assert quote("kâr 751 TL artacaktır", True) == "kâr 751 [milyon] TL artacaktır"
    assert quote("sermaye 5.000.000.000,00 TL (tam) olmuştur", True) == "sermaye 5.000.000.000,00 TL (tam) olmuştur"
    assert quote("kâr 751 TL artacaktır", False) == "kâr 751 TL artacaktır"


def test_one_page_per_bank_with_where_each_figure_stands(con):
    other_income(con)
    put(con, "B3", "2026Q3", "form-69", 2, 1, 7e4)
    base = sqlite3.connect(":memory:")
    base.execute("CREATE TABLE base_agenda (bank_ticker, period, kind, topic, place, must, score, effect, span, median)")
    base.execute("INSERT INTO base_agenda VALUES ('B3', '2026Q3', ?, 'other_income', 1, 1, 3.0, 4.2, 'yoy', 0.1)", (KIND,))
    f = bank_file(Reports(con), base, "B3", KIND, "2026Q3", scan(con, KIND, NOW), None, {})
    page = render(f)
    assert "Karşılık iptalleri" in page and "(s. 99)" in page
    assert "Akreditifler (Gayrinakdi krediler)" in page and "metni okunamadı" in page


def test_the_end_of_a_relief_explains_only_a_fall_that_spans_it():
    from src.analyst.roots.report import _fits

    def d():
        return Dig(said=[Sentence(30, "", "BDDK'nın 13 Kasım 2025 tarihli ve 11286 sayılı kararı uyarınca"), Sentence(52, "", "içsel derecelendirmeye geçiş yapılmıştır")])

    n = ordinal("2026Q3")
    assert len(_fits(d(), "capital", -3.1, n, 4).said) == 2
    assert [len(_fits(d(), "capital", e, n, back).said) for e, back in ((3.1, 4), (-0.5, 1))] == [1, 1]


def test_amounts_named_in_a_tax_sentence_are_parts_not_reasons():
    pair = Pair("net faiz gelirinden", 600.0, 500.0, Sentence(1, "", "x"))
    assert _status(Dig(words=[pair]), [], "tax") == "named"
    assert _status(Dig(words=[pair]), [], "other_income") == "told"
