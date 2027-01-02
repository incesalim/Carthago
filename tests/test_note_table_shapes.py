"""Notes the banks print in a shape of their own: one period where the form has two, the currency sensitivity by
effect and period, a title inside the block, a name that goes on below its figures."""

from __future__ import annotations

import pytest

from src.audit_reports import note_table_grid as G
from src.audit_reports import note_tables as N
from src.audit_reports import statement_tables as S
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


def test_the_reconciliation_of_own_funds_keeps_its_own_columns():
    """ATBANK 2021Q4: balance sheet value, adjustment and value in the own funds form; three columns and no periods."""
    lines = {n: (f"Katkı sermaye {n} 10 0 10", f"Katkı sermaye {n}", 1, None) for n in range(1, 9)}
    cells = {(1, n): [(k, right - 30, right, 10.0) for k, right in enumerate((400.0, 460.0, 520.0))] for n in lines}
    blocks, y = [(1, 1, 8, 3)], {n: 12.0 * n for n in range(9)}
    assert G._own_funds(dict(lines), 1, dict(cells), blocks, y) != blocks
    lines |= {-2: ("Düzeltme formundaki", "", None, None), -1: ("Cari Dönem Bilanço değeri etkisi değeri", "Cari Dönem", None, None)}  # as the heading wraps
    assert G._own_funds(lines, 1, cells, blocks, y) == blocks


def test_the_title_of_the_balances_with_banks():
    title = N._ALSO_TITLED["form-28"]
    assert title.search("bankalara iliskin bilgiler") and title.search("bankalar ve yurtdisi bankalar hesabina iliskin bilgiler")
    assert not title.search("iliskili bankalara verilen kredilere iliskin bilgiler")


NAME = "Kurumca uygun görülen borçlanma araçları ve bunlara ilişkin ihraç primleri"


def made(*printed):
    return [dict(label=n, cells=c, inline=False, header=1, line=i) for i, (n, c) in enumerate(printed)]


def test_figures_after_a_letter_and_a_name_keep_their_columns():
    """The capture kept "a)" of "a) Sermaye koruma tamponu oranı (%) 2,50 2,50" (DUNYAK 2026Q2)."""
    lines, cells, _ = own_funds([("10", 500.0)] * 6)
    lines = {n: (*x[:2], None, None) for n, x in lines.items()}
    lines[6] = ("a) Sermaye koruma tamponu oranı (%) 2,50", "a)", None, None)
    lines[7] = ("Geçici Madde 4 borçlanma araçları (1 Ocak 2018 ve 1 Ocak 2022 arasında uygulanmak üzere) -", "Geçici Madde 4 borçlanma araçları (1 Ocak 2018 ve 1 Ocak 2022 arasında uygulanmak üzere)", None, None)
    cells |= {(1, 6): [(None, 470.0, 500.0, 2.5)], (1, 7): [(None, 495.0, 500.0, "-")]}
    G._own_funds(lines, 1, cells, [], {n: 12.0 * n for n in lines})
    assert cells[1, 6][0][0] == 0 and cells[1, 7][0][0] == 0


def test_figures_halfway_between_two_lines_are_of_both():
    """KUVEYT 2026Q1: a name of two lines with its figures in the middle is one row, not the first line and a row of its own."""
    lines, cells, _ = own_funds([("10", 500.0)] * 6)
    lines |= {7: ("Tebliğ uyarınca hesaplanan", "Tebliğ uyarınca hesaplanan", None, None), 8: ("-", "", None, None), 9: ("aşan kısmı", "aşan kısmı", None, None), 10: ("Katkı sermaye 10 10", "Katkı sermaye 10", None, None)}
    cells |= {(1, 8): [(None, 495.0, 500.0, "-")], (1, 10): [(None, 470.0, 500.0, 10.0)]}
    G._own_funds(lines, 1, cells, [], {**{n: 12.0 * n for n in range(7)}, 7: 84.0, 8: 90.0, 9: 96.0, 10: 110.0})
    assert lines[7][1] == "Tebliğ uyarınca hesaplanan aşan kısmı" and cells[1, 7][0][3] == "-" and not {8, 9} & lines.keys()


def test_a_dash_beside_the_first_line_of_a_long_name():
    """ODEA 2026Q1 and COLENDI 2025Q3: a dash on the first line, the figures on the last."""
    first = "Sermaye Koruma ve Döngüsel Sermaye Tamponlarına İlişkin Yönetmeliğin 4’üncü maddesinin birinci fıkrası uyarınca"
    rows = made((first, [0.0, None]), ("hesaplanacak ilave tutarın oranı", [3.52, 6.81]))
    G._own_funds_names(rows)
    assert rows[0]["cells"] is None and rows[1]["cells"] == [3.52, 6.81]
    second = "Şerefiye veya diğer maddi olmayan duran varlıklar ve bunlara ilişkin yükümlülüklerin Bankaların"
    rows = made((second, [None, 0.0]), ("Özkaynaklarına İlişkin Yönetmelik uyarınca indirilmeyen", None), ("kısmı (-)", [0.0, None]))
    G._own_funds_names(rows)
    assert rows[0]["cells"] is None and rows[2]["cells"] == [0.0, 0.0]
    for below in ([("Toplam", [1.0, 2.0])], [("Ortaklık paylarının %10 veya daha azına", None), ("kaynaklanan tutar", [0.0, 0.0])]):
        rows = made((first, [None, 0.0]), *below)  # the dash of a heading
        G._own_funds_names(rows)
        assert rows[0]["cells"] == [None, 0.0]


def test_a_name_printed_again_without_figures_begins_the_next_row():
    """KLNMA 2020Q2: "… ihraç primleri 1.145.595", "… ihraç primleri" and "(Geçici Madde 4 kapsamında olanlar) -"."""
    form = table(["Cari Dönem"], ["Ödenmiş sermaye", NAME, f"{NAME} (Geçici Madde 4 kapsamında olanlar)", "İlave Ana Sermaye Toplamı"], "Özkaynak kalemlerine ilişkin bilgiler")
    rows = [("Ödenmiş sermaye", [5.0]), (NAME, [1145595.0]), (NAME, None), ("(Geçici Madde 4 kapsamında olanlar)", [0.0]), ("İlave Ana Sermaye Toplamı", [1145595.0])]
    g = grid(["Cari Dönem"], rows, "Özkaynak kalemlerine ilişkin bilgiler")
    g["rows"][3]["variants"] = (rows[3][0], f"{NAME} {rows[3][0]}")
    assert read_one(form, g)["cells"] == {(0, 1): 5.0, (1, 1): 1145595.0, (2, 1): 0.0, (3, 1): 1145595.0}


def test_the_net_profit_below_the_shares_of_the_group_and_the_minorities():
    """TAKAS 2025 prints 25.1 and 25.2 first and then "XXV. DÖNEM NET KARI/ZARARI"."""
    names = ["XXIV. DURDURULAN FAALİYETLER DÖNEM NET K/Z", "XXV. DÖNEM NET KARI/ZARARI (XIX+XXIV)", "25.1 Grubun Karı/Zararı", "25.2 Azınlık Payları Karı/Zararı (-)", "Hisse Başına Kâr / Zarar"]
    form = [dict(code=S._code(n), name=S._name(n), no=i, added=False) for i, n in enumerate(names)]
    printed = [names[0], names[2], names[3], f"{names[1]} IV-(10)", names[4]]
    rows = [dict(code=S._code(n), names=[S._name(n)], grid=0, row=dict(cells=[1.0])) for n in printed]
    assert [(a, b) for a, b, _ in S._pair_rows(form, rows)] == [(0, 0), (1, 3), (2, 1), (3, 2), (4, 4)]


def page_of(*printed, gap=12.0):
    """Lines of text, each with the right edges of the figures it ends with: what the capture hands to the page rules."""
    lines, cells, y = {}, {}, {}
    for n, (text, edges) in enumerate(printed):
        tail = text.split()[-len(edges) :] if edges else []
        lines[n] = (text, text, None, None)
        y[n] = gap * n
        cells[1, n] = [(None, x - 30.0, float(x), t if t in G.DASH else float(t.replace(".", "").replace("(", "-").rstrip(")"))) for t, x in zip(tail, edges)]
    return lines, cells, y


def test_a_title_both_periods_and_one_row_are_a_table():
    """ISCTR prints only its listed subsidiaries; VAKBN and BURGAN the interest from associates, under dates."""
    for title, periods in (
        ("ğ.6. Borsaya kote konsolide edilen bağlı ortaklıklar (1):", "Cari Dönem Önceki Dönem"),
        ("İştirak ve bağlı ortaklıklardan alınan faiz gelirlerine ilişkin bilgiler", "Cari Dönem – 31 Mart 2025 Önceki Dönem - 31 Mart 2024"),
        ("4. İştirak ve bağlı ortaklıklardan alınan faiz gelirlerine ilişkin bilgiler:", "31 Mart 2021 31 Mart 2020"),
    ):
        lines, cells, y = page_of((title, ()), (periods, ()), ("Alınan Faizler 6.333 6.065", (300, 400)), ("Bir cümle burada başlar.", ()))
        assert [b[1:] for b in G._unseen(lines, 1, cells, [], y)] == [(2, 2, 2)]
        assert [c[0] for c in cells[1, 2]] == [0, 1]
    lines, cells, y = page_of(("Riskin tutarı aşağıdadır.", ()), ("Cari Dönem Önceki Dönem", ()), ("Alınan Faizler 6.333 6.065", (300, 400)))
    assert G._unseen(lines, 1, cells, [], y) == []  # no title over it


def test_the_table_above_gives_the_title_of_the_next_one_back():
    """ALNTF: the block of one note ran on over the numbered title of the next, whose table has a single row."""
    lines, cells, y = page_of(
        ("c) Alınan faizler 1.000 2.000", (300, 400)), ("Toplam 1.000 2.000", (300, 400)),
        ("ç) İştirak ve bağlı ortaklıklardan alınan faiz gelirleri:", ()), ("Cari Dönem Önceki Dönem", ()), ("Alınan Faizler 6.333 6.065", (300, 400)),
    )
    for ln in range(4):
        lines[ln] = (*lines[ln][:2], 1, None)
    assert [b[1:] for b in G._unseen(lines, 1, cells, [(1, 0, 3, 2)], y)] == [(0, 1, 2), (4, 4, 2)]
    lines, cells, y = page_of(("Alınan faizler 1.000 2.000", (300, 400)), ("Cari Dönem Önceki Dönem", ()), ("Alınan Faizler 6.333 6.065", (300, 400)))
    lines[0], lines[1] = (*lines[0][:2], 1, None), (*lines[1][:2], 1, None)
    assert [b[1:] for b in G._unseen(lines, 1, cells, [(1, 0, 1, 2)], y)] == [(0, 1, 2)]  # no title between the two


def test_the_mark_of_a_note_before_the_figures_is_no_figure():
    """HALKB: "Yurtiçi Borsalara Kote Edilenler (1) 1.710.255 2.240.689" over a row of two dashes."""
    lines, cells, y = page_of(("e) Borsaya kote edilen bağlı ortaklıklar:", ()), ("Cari Dönem Önceki Dönem", ()), ("Yurtiçi Borsalara Kote Edilenler (1) 1.710.255 2.240.689", (300, 400)), ("Yurtdışı Borsalara Kote Edilenler - -", (300, 400)))
    assert [b[1:] for b in G._unseen(lines, 1, cells, [], y)] == [(2, 3, 2)]


def test_one_column_under_its_risk_weighted_amount():
    """HALKB and ING print the market risk as one column, with a heading of its own."""
    rows = [("Faiz oranı riski 2.747.538", (300,)), ("Hisse senedi riski 1.039.825", (300,)), ("Kur riski 4.811.413", (300,)), ("Emtia riski -", (300,))]
    for head in ("RAT", "Risk ağırlıklı tutarlar"):
        lines, cells, y = page_of((head, ()), *rows)
        assert [b[1:] for b in G._unseen(lines, 1, cells, [], y)] == [(1, 4, 1)]


def test_a_hyphen_of_its_own_is_a_minus_sign():
    """ISCTR prints some minus signs as U+2010; the capture took such a figure for text and its row out of the table."""
    assert G._MINUS.sub("-", "Net Nakit Akışı \u2010171.340.162 (\u201077.786)") == "Net Nakit Akışı -171.340.162 (-77.786)"
    assert G._MINUS.sub("-", "1\u20103 Ay, COVID\u201019") == "1\u20103 Ay, COVID\u201019"
    lines, cells, _ = page_of(("I. Bankacılık 441.713.423 88.433.300", (461, 542)), ("B. YATIRIM FAALİYETLERİ", ()), ("II. Yatırım -171.340.162 -77.786.425", (461, 542)), ("2.1 İktisap 5.000 6.000", (461, 542)), ("2.2 Satış 5.000 6.000", (461, 542)))
    for n in (0, 3, 4):
        lines[n] = (*lines[n][:2], 1, n)
        cells[1, n] = [(k, *c[1:]) for k, c in enumerate(cells[1, n])]
    assert G._odd_signs(lines, 1, cells, [(1, 0, 4, 2)], [2]) == [(1, 0, 4, 2)]
    assert lines[2][2] == 1 and [c[0] for c in cells[1, 2]] == [0, 1]


def test_the_first_name_of_the_own_funds_stands_over_its_figures():
    """FIBA 2026Q3: without "sermaye" the figures went to the row below it, and every row after it slid."""
    printed = [("Hisse senedi", None), ("", "129"), ("Yedek akçeler", None), ("", "17653"), ("Kâr", None), ("", "5734"), ("Net Dönem Kârı", None), ("", "5873"), ("Geçmiş Yıllar Kârı", None), ("", "139")]
    lines, cells, y = {0: ("sermaye", "sermaye", None, None), 1: ("1358", "", None, None)}, {(1, 1): [(None, 480.0, 500.0, 1358.0)]}, {0: 0.0, 1: 4.6}
    for n, (name, figure) in enumerate(printed, 2):
        lines[n] = (name or figure, name, None, None)
        y[n] = 15.3 * (n // 2) + (4.6 if figure else 0)
        if figure:
            cells[1, n] = [(None, 480.0, 500.0, float(figure))]
    G._own_funds(lines, 1, cells, [], y)
    assert cells[1, 0][0][3] == 1358 and cells[1, 2][0][3] == 129 and cells[1, 10][0][3] == 139


def test_figures_alone_between_two_numbered_rows():
    """KUVEYT: the figures of row 32 stand over its name; GARAN: "5 dışında kalan teminatsız borçlar" goes on from the row above."""
    rows = made(("31 Yukarıda yer almayan diğer varlıklar", [1.0, 2.0]), ("", [3.0, 4.0]), ("32 Bilanço dışı borçlar", None))
    G._figures_above_their_name(rows)
    assert rows[1]["cells"] is None and rows[2]["cells"] == [3.0, 4.0]
    rows = made(("Gerçek kişi mevduat ve perakende mevduat", [100.0, 90.0]), ("5 dışında kalan teminatsız borçlar", [5.0, None]))
    G._numbers_alone(rows)
    assert rows[1]["cells"] is None and rows[1]["label"] == "dışında kalan teminatsız borçlar"


def test_rows_left_outside_their_block():
    """ISCTR: "17 Canlı alacaklar" between two rows of blanks, which the capture left out of the table."""
    row = ("Alacaklar 1.000 2.000 3.000 4.000", (200, 300, 400, 500))
    lines, cells, y = page_of(("17 Canlı alacaklar 494.245 1.117.250 429.231 848.722", (200, 300, 400, 500)), row, row, row)
    for n in (1, 2, 3):
        lines[n] = (*lines[n][:2], 1, n)
        cells[1, n] = [(k, *c[1:]) for k, c in enumerate(cells[1, n])]
    assert G._rows_beside(lines, 1, cells, [(1, 1, 3, 4)], y) == [(1, 0, 3, 4)] and lines[0][2] == 1
    lines[0], cells[1, 0] = ("Toplam 5 6 7 8", "Toplam", None, None), [(None, x - 9.0, x, 5.0) for x in (230.0, 330.0, 430.0, 530.0)]
    assert G._rows_beside(lines, 1, cells, [(1, 1, 3, 4)], y) == [(1, 1, 3, 4)]  # under none of its columns


FUNDING = ["Yüksek kaliteli likit varlıklar", "Operasyonel mevduat", "Canlı alacaklar", "Teminatı birinci kalite likit varlık olan alacaklar", "Teminatsız alacaklar", "Perakende müşterilerden alacaklar", "İkamet amaçlı gayrimenkul ipoteği", "Diğer varlıklar"]


def test_the_printed_number_names_a_row_whose_name_stands_around_it():
    """GARAN 2025Q4: the name of row 18 stands over and under its figures, and row 19 has its number alone beside them."""
    form = [(520 + i, name) for i, name in enumerate(FUNDING)]
    rows = [dict(label=f"{15 + i} {name}", cells=[float(i)], number=15 + i, variants=(name,)) for i, name in enumerate(FUNDING)]
    rows[3] |= dict(label="kredi kuruluşları", variants=("kredi kuruluşları",))
    rows[4] |= dict(label="", variants=("",))
    pairs = [(a, a) for a in range(8) if a not in (3, 4)] + [(3, 4)]
    assert N._by_number(form, rows, pairs) == [(a, a) for a in range(8)]
    rows[6]["number"] = 16  # numbers that do not rise prove nothing
    assert N._by_number(form, rows, pairs) == pairs


def test_a_name_left_without_figures_is_told_from_a_row_not_read():
    """ISCTR prints "9 Teminatlı borçlar" with nothing beside it."""
    form = dict(rows=[(1, "Operasyonel mevduat"), (2, "Teminatlı borçlar"), (3, "Diğer nakit çıkışları")])
    r = dict(cells={(1, 1): 5.0, (3, 1): 7.0}, source={(1, 1): (4, 0), (3, 1): (4, 2)})
    page = dict(page=4, rows=[dict(label="7 Operasyonel mevduat", cells=[5.0]), dict(label="9 Teminatlı borçlar", cells=None), dict(label="10 Diğer nakit çıkışları", cells=[7.0])])
    assert N._left_blank(form, r, [page]) == {2: "Teminatlı borçlar"}
    page["rows"][1]["cells"] = [3.0]
    assert N._left_blank(form, r, [page]) == {}
