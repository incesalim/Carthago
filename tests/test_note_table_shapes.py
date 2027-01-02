"""Notes the banks print in a shape of their own: one period where the form has two, the currency sensitivity by
effect and period, a title inside the block, a name that goes on below its figures."""

from __future__ import annotations

import pytest

from src.audit_reports import note_table_grid as G
from src.audit_reports import note_tables as N
from src.audit_reports.note_table_headers import headerlike
from tests.test_note_tables import grid, read_one, table

CATALOGUE = {t["id"]: t for t in N.load_catalogue()}
LIRA_FALLS = "TL’nin aşağıdaki para birimlerine karşılık %10 değer kaybının özkaynaklara ve kar veya zarar tablosuna etkisi"
EFFECTS = ["31 Aralık 2025 Gelir tablosu", "31 Aralık 2025 Özkaynak (*)", "31 Aralık 2024 Gelir tablosu", "31 Aralık 2024 Özkaynak (*)"]
CURRENCIES = [("USD", [1.0, 2.0, 3.0, 4.0]), ("EUR", [5.0, 6.0, 7.0, 8.0]), ("Diğer para birimleri", [0.0, 0.0, -1.0, -1.0]), ("Toplam, net", [6.0, 8.0, 9.0, 11.0])]


def sensitivity(headings, rows, context=LIRA_FALLS):
    return read_one(CATALOGUE["ek-kur"], grid(headings, rows, context))["cells"]


def test_the_effects_on_profit_and_equity_go_to_their_period():
    """HALKB, VAKBN, DENIZ and twenty more print profit beside equity; the form has the periods side by side."""
    cells = sensitivity(EFFECTS, CURRENCIES)
    assert [cells[0, c] for c in (2, 3, 4, 5)] == [1.0, 3.0, 2.0, 4.0] and cells[1, 2] == 5.0 and (0, 1) not in cells


def test_only_the_case_of_a_dearer_currency_is_read():
    """ATBANK prints the table twice: for a dearer lira the signs are the other way round."""
    assert sensitivity(EFFECTS, CURRENCIES, LIRA_FALLS.replace("kaybının", "artışının")) == {}
    both = [f"{h} %10 {way}" for h in EFFECTS for way in ("artış", "azalış")]
    doubled = [(name, [v for x in cells for v in (x, -x)]) for name, cells in CURRENCIES]
    cells = sensitivity(both, doubled, "yabancı paralar TL karşısında %10 değer kazansaydı / kaybetseydi net karda ve özkaynakta değişimler")
    assert [cells[0, c] for c in (2, 3, 4, 5)] == [1.0, 3.0, 2.0, 4.0]


@pytest.mark.parametrize(("text", "rises"), [
    ("TL’nin yabancı paralar karşısında %10 değer kaybetmesi varsayımı altında", True),
    ("TL’nin yüzde 10 değer kaybı/artışı varsayımı altında. TL’nin yüzde 10 değer artışı varsayımı ile", False),
    ("yabancı paralar, TL karşısında %10 değer kazansaydı/kaybetseydi", True),
    ("Kur riskine ilişkin açıklamalar", False),
])  # fmt: skip
def test_which_currency_rises(text, rises):
    assert N._foreign_currency_rises(text) is rises


def test_the_first_of_two_rows_of_one_currency_is_the_rise():
    rows = [("USD", [10.0, -5.0, -6.0, -5.0, -6.0]), ("USD", [None, 5.0, 6.0, 5.0, 6.0]), ("EURO", [10.0, 2.0, 3.0, 2.0, 3.0]), ("EURO", [None, -2.0, -3.0, -2.0, -3.0])]
    heads = [c["label"] for c in CATALOGUE["ek-kur"]["columns"]]
    cells = sensitivity(heads, rows, "Kur riskine duyarlılık Döviz kurundaki % değişim Kâr/zarar üzerindeki etki Özkaynak üzerindeki etki")
    assert (cells[0, 2], cells[1, 2]) == (-5.0, 2.0)


TWO = table(["Cari Dönem", "Önceki Dönem"], ["Hisse Senedi Karşılığı", "İmtiyazlı Hisse Senedi Karşılığı"], "Ödenmiş sermayenin gösterimi")


def test_one_column_of_a_note_of_two_periods_is_the_period_over_it():
    rows = [("Hisse Senedi Karşılığı", [440.0]), ("İmtiyazlı Hisse Senedi Karşılığı", [0.0])]
    assert read_one(TWO, grid(["Cari Dönem"], rows, "Ödenmiş sermayenin gösterimi"))["cells"] == {(0, 1): 440.0, (1, 1): 0.0}
    assert read_one(TWO, grid(["Önceki Dönem"], rows, "Ödenmiş sermayenin gösterimi"))["cells"] == {(0, 2): 440.0, (1, 2): 0.0}


def test_the_marks_of_a_footnote_over_columns_are_no_figures():
    words = lambda text: [(i * 20.0, i * 20.0 + 15, w) for i, w in enumerate(text.split())]  # noqa: E731
    assert headerlike(words("Gelir tablosu Özkaynak (1) Gelir tablosu Özkaynak (1)"))
    assert not headerlike(words("Değer azalışı (1) (1)"))
    assert not headerlike(words("Hisse senedi 1.250 Hisse senedi 1.250"))


def test_what_is_not_pledged_is_told_from_what_is():
    """ATBANK, EXIM: "teminata verilen ... bulunmamaktadır", and the securities themselves below it without a title."""
    assert G.subject_of("verilen/bloke edilen menkul değeri bulunmamaktadır (31 Aralık 2023: Bulunmamaktadır).")["pledged"] == 0
    about = G._subject_so_far({}, ["Teminata verilen/bloke edilen finansal varlıklar"])
    assert about["pledged"] == 1
    assert G._subject_so_far(about, ["Yapısal pozisyon olarak tutulan finansal varlıklar bulunmamaktadır."])["pledged"] == 0


def test_a_long_name_goes_on_below_its_figures():
    """KUVEYT prints the figures of a name of four lines on the first of them."""
    printed = (
        ("Kanunun 57 nci maddesinin birinci fıkrasındaki sınırı aşan tutarlar ile bankanın alacaklarından", [10144.0, 7898.0]),
        ("dolayı edinmek zorunda kaldıkları gayrimenkullerden beş yıl", None),
        ("geçmesine rağmen elden çıkarılamayanlar", None),
        ("Kurulca belirlenecek diğer hesaplar", [1456.0, 623.0]),
    )
    rows = [dict(label=n, cells=c, inline=False, header=1, line=i) for i, (n, c) in enumerate(printed)]
    G._name_variants(rows)
    assert any(v.endswith("beş yıl geçmesine rağmen elden çıkarılamayanlar") for v in rows[0]["variants"])


def own_funds(figures):
    lines = {n: (f"Katkı sermaye {n} {v}", f"Katkı sermaye {n}", None, None) for n, (v, _) in enumerate(figures)}
    cells = {(1, n): [(None, right - 30, right, float(v))] for n, (v, right) in enumerate(figures)}
    return lines, cells, G._own_funds(lines, 1, cells, [], {n: 12.0 * n for n in lines})


def test_a_figure_a_little_beside_its_column_belongs_to_it():
    """EMLAK 2020Q4: two totals in bold end five points to the right of the others."""
    _, cells, found = own_funds([("10", 500.0)] * 6 + [("2885", 505.0), ("77", 530.0)])
    assert len(found) == 1 and cells[1, 6][0][0] == 0 and (1, 7) not in cells or cells[1, 7][0][0] is None


def test_the_title_of_the_balances_with_banks():
    title = N._ALSO_TITLED["form-28"]
    assert title.search("bankalara iliskin bilgiler") and title.search("bankalar ve yurtdisi bankalar hesabina iliskin bilgiler")
    assert not title.search("iliskili bankalara verilen kredilere iliskin bilgiler")


