"""Rows a report prints and the reader left out or cut in two (found 2027-01-01 by totals that did not hold).

Each test is the lines of one report, made small: the row comes back whole, and
where the page does not say that the lines belong together nothing is joined.
"""

from __future__ import annotations

import collections

import pytest
from test_note_tables import END, grid, read_one, table
from test_report_dataset_repairs import under, write

from src.audit_reports import note_table_grid as G
from src.audit_reports import note_table_validator as V
from src.audit_reports import note_tables as N
from src.audit_reports.note_table_gaps import fill_gaps
from src.audit_reports.note_table_headers import dated_alone, mended, periodof, unglued, years_before


NAMES = ["Yurt içi", "Avrupa Birliği", "1 yıldan az", "Toplam"]


def rows_of(*printed):
    return [dict(label=label, cells=list(cells), header=1, line=i) for i, (label, cells) in enumerate(printed)]


# ---------------------------------------------------------------- one row printed on two lines
WHOLE = ("III. Yeni Bakiye (I+II)", (1357723.0, 0.0, -82815.0, 250906.0, 15206084.0))


def test_a_row_number_with_half_of_the_figures_goes_with_the_name_below():
    """FIBA 2025Q4, equity: "IV." with four figures, and a little lower "Toplam Kapsamlı Gelir" with the fifth."""
    rows = rows_of(WHOLE, ("IV.", (0.0, 0.0, -25880.0, None, 5465338.0)), ("Toplam Kapsamlı Gelir", (None, None, None, -474427.0, None)))
    G._join_number_lines(rows)
    assert [r["label"] for r in rows] == [WHOLE[0], "IV. Toplam Kapsamlı Gelir"]
    assert rows[1]["cells"] == [0.0, 0.0, -25880.0, -474427.0, 5465338.0]


@pytest.mark.parametrize(
    "upper, lower",
    [
        (("IV.", (0.0, 0.0, 1.0, None, None)), ("Toplam Kapsamlı Gelir", (None, None, None, 2.0, None))),  # a cell stays empty
        (("IV.", (0.0, 0.0, 1.0, None, 3.0)), ("V. Nakden", (None, None, None, 2.0, None))),  # the next row has its own number
        (("Diğer", (0.0, 0.0, 1.0, None, 3.0)), ("Toplam", (None, None, None, 2.0, None))),  # two names
        (("IV.", (0.0, 0.0, 1.0, 9.0, 3.0)), ("Toplam", (None, None, None, 2.0, None))),  # both have the column
    ],
)
def test_lines_that_may_be_two_rows_stay_two(upper, lower):
    rows = rows_of(WHOLE, upper, lower)
    G._join_number_lines(rows)
    assert len(rows) == 3


@pytest.mark.parametrize("small", [False, True])
def test_the_page_check_sees_the_uneven_row_as_one(tmp_path, small):
    """The same row on the page; in million TL (FIBA 2026Q3) a figure of the lower line is a small one."""
    at = [300, 370, 440, 510, 580, 650]
    printed = [(50, 100 + 14 * n, f"Satir{'abcde'[n]} adi") for n in range(5)]
    printed += [(-x, 100 + 14 * n, f"{n + 1}.{100 + k}") for n in range(5) for k, x in enumerate(at)]
    printed += [(50, 170, "IV."), *((-x, 170, f"7.{200 + k}") for k, x in enumerate(at) if k != 3)]
    printed += [(70, 174, "Toplam Kapsamli Gelir"), (-at[3], 174, "(474)" if small else "(474.427)")]
    page = write(tmp_path / "uneven.pdf", *printed)(1)
    (line,) = [x for x in page.lines if "kapsam" in x["tokens"]]
    assert len(line["figures"]) == 6 and len(page.lines) == 6


@pytest.mark.parametrize("rest, lines", [("Etkisi", 5), ("2.3. Diger", 6)])
def test_a_name_that_goes_on_below_takes_its_dashes_along(tmp_path, rest, lines):
    """ZIRAATK 2025Q4, equity: "2.2 ... Yapilan Degisikliklerin -" and under it "Etkisi" with the other fourteen dashes."""
    at = [300, 370, 440, 510, 580, 650]
    printed = [(50, 100 + 14 * n, f"Satir{'abcd'[n]} adi") for n in range(4)] + [(-x, 100 + 14 * n, "1.234") for n in range(4) for x in at]
    printed += [(50, 156, "2.2. Yapilan Degisikliklerin"), (-at[5], 156, "-"), (50, 162, rest), *((-x, 162, "-") for x in at[:5])]
    page = write(tmp_path / "below.pdf", *printed)(1)
    assert len(page.lines) == lines and (lines == 6 or len(page.lines[-1]["figures"]) == 6)


def test_a_number_in_an_open_bracket_is_part_of_the_name(tmp_path):
    """Every year-end report: "23 Özkaynaklardan indirim ... tutarlar (%250" over "risk ağırlığına tabi)  -  -  -"."""
    printed = [(50, 100, "23 Ozkaynaklardan indirim tutarlari (%250"), (50, 110, "risk agirligina tabi)"), (-400, 110, "-"), (-470, 110, "-")]
    printed += [(50, 140, "Borclanma araclari (net)"), (-400, 140, "250")]
    page = write(tmp_path / "bracket.pdf", *printed)(1)
    assert [x["data"] for x in page.lines] == [False, True, True]


def test_dashes_in_columns_the_form_does_not_have_are_printed_zeros(tmp_path):
    """PASHA prints %150, %200, %250 and "Diğer" where the form has three columns: which dash is whose does not matter."""
    figures = [[4210, 0, 3127], [2718, 0, 1893], [1012, 0, 9121], [7940, 0, 14141]]

    def answers(beside):
        printed = [(50, 130 + 14 * n, t) for n, t in enumerate(NAMES)]
        printed += [(-x, 130 + 14 * n, t) for n, row in enumerate(figures) for x, t in ((300, f"{row[0]}"), (360, "-"), (420, beside), (480, f"{row[2]}"))]
        T = table(["Cari Dönem TP", "Cari Dönem YP", "Cari Dönem Toplam"], NAMES, "Vade") | {"columns": [dict(no=c, label="") for c in (1, 2, 3)]}
        cells = {(no, c): float(v) for no, row in enumerate(figures) for c, v in enumerate(row, 1)}
        r = dict(cells=cells, source={k: (1, k[0]) for k in cells}, labels=dict(enumerate(NAMES)), extra=[], used=set(), page=1, how=[], headings={})
        return [V.print_check(write(tmp_path / f"{beside}.pdf", *printed), T, r, END)[no, 2][0] for no in range(4)]

    assert answers("-") == [True] * 4
    assert answers("555") == [False] * 4  # one of the two holds a figure: the zero may be wrong


def test_words_the_file_hides_beside_a_row_are_not_its_name(tmp_path):
    """AKBNK: "11.3 Diğer - - -" goes on with "Dönem Sonu Bakiyesi" past the edge of the page, and "280.664B." is a figure and a letter."""
    at = [300, 370, 440, 510]
    printed = [(50, 100, "Diger"), *((-x, 100, "-") for x in at), (530, 100, "Sonu Bakiyesi")]
    printed += [(50, 120, "Swap"), *((-x, 120, "3.072") for x in at[:3]), (480, 120, "280.664B."), (530, 120, "EMANET")]
    page = write(tmp_path / "hidden.pdf", *printed)(1)
    assert [len(x["figures"]) for x in page.lines] == [4, 4]
    assert [set(x["tokens"]) for x in page.lines] == [{"diger"}, {"swap"}]


def test_columns_that_stand_apart_again_and_again_are_one_row():
    """ZIRAATK 2022Q4: half the cells of every box are set in its middle, a line below the name."""
    halves = [x for n in range(3) for x in ((f"Ad {n}", (1.0, None, 3.0, None, 5.0, None)), (f"{n} devam", (None, 2.0, None, 4.0, None, 6.0)))]
    rows = rows_of(*halves)
    G._join_repeated_halves(rows, 6)
    assert [r["label"] for r in rows] == [f"Ad {n} {n} devam" for n in range(3)] and all(None not in r["cells"] for r in rows)
    for other in (rows_of(*halves[:4]), rows_of(*halves, ("Yarım", (1.0, None, None, None, None, None)))):
        n = len(other)
        G._join_repeated_halves(other, 6)
        assert len(other) == n  # twice is chance; a table with other half rows tells nothing


def test_one_row_with_its_figures_raised_is_joined_when_it_stands_clear():
    """ICBCT 2025Q4: only "Diğer" has its figures a few points above its name."""
    step = [("Nakit", 100, 100), ("Bankalar", 116, 116), ("Diger", 128, 132), ("Krediler", 146, 146)]
    lines, drawn, cells, y = {}, {}, collections.defaultdict(list), {}
    n = 0
    for name, top, low in step:
        figures = [(k, 260 + 70 * k, 300 + 70 * k, 1000.0 + k) for k in range(4)]
        words = [(a, b, "1.000") for _, a, b, _ in figures]
        for at, text, w in [(top, "1.000 " * 4, words), (low, name, [(50, 90, name)])] if top != low else [(top, f"{name} 1.000", [(50, 90, name), *words])]:
            lines[n], drawn[n], y[n] = (text.strip(), name if name in text else "", "b", None), w, at
            if len(w) > 1:
                cells[1, n] = figures
            n += 1
    G._names_under_figures(lines, drawn, cells, 1, y)
    assert len(lines) == 4 and any(t.startswith("Diger 1.000") for t, *_ in lines.values())
    assert len(under([("Nakit Degerler",), ("Bankalar", "2.467.667", "-")])) == 3  # two figures, nothing after it: not clear


# ---------------------------------------------------------------- figures and names taken for headings
@pytest.mark.parametrize("figures, heading", [("6 146 25 106", False), ("1 2 3 4", True), ("0 20 50 50 75", True), ("1 2 1 2", True)])
def test_four_small_numbers_are_a_heading_only_when_they_count(figures, heading):
    """FIBA form-74 in million TL: "Uygun Değer Farkı 6 146 25 106" ("uygun" holds "gun")."""
    words = [(50, 130, "Uygun Değer Farkı"), *((200 + 50 * k, 210 + 50 * k, v) for k, v in enumerate(figures.split()))]
    lines = {1: (f"Uygun Değer Farkı {figures}", "Uygun Değer Farkı", 1, None)}
    assert G._rising(figures.split()) is heading
    if not heading:
        assert not G._numbered_heading_lines({("r", 1): [1]}, lines, {1: words})


def test_the_first_name_may_begin_four_lines_above_its_figures():
    """SKBNK, ATBANK: "Nakit Değerler (Kasa, …) ve" on four lines over the block; the row had no name and was lost."""
    above = {1: "Nakit Değerler (Kasa, Efektif Deposu,", 2: "Yoldaki Paralar, Satın Alınan", 3: "Çekler) ve Türkiye", 4: "Cumhuriyeti Merkez"}
    lines = {k: (t, t, None, None) for k, t in above.items()} | {5: ("Bankası 12.345", "Bankası", "b", None)}
    rows, *_ = G._block_rows(1, 1, list(above), {("b", 1): [5]}, {}, lines, {}, {(1, 5): [(0, 300, 330, 12345.0)]}, END)
    (row,) = [r for r in rows if r["cells"]]
    assert row["begun"][-1].startswith("Nakit Değerler (Kasa") and row["begun"][-1].endswith("Cumhuriyeti Merkez")


def test_a_short_end_of_a_numbered_name_takes_the_line_above():
    """SKBNK: "Kredi Kartları ve … Promosyon Uyg." over "2.1.10. Taah." is row 2.1.10 of the form."""
    rows = [
        dict(label="Kredi Kartları ve Bankacılık Hizmetlerine İlişkin Promosyon Uyg.", cells=None, inline=True, header=1, line=0),
        dict(label="2.1.10. Taah.", cells=[4656.0, 0.0], header=1, line=1),
    ]
    G._name_variants(rows)
    assert rows[1]["variants"][0] == "2.1.10. Kredi Kartları ve Bankacılık Hizmetlerine İlişkin Promosyon Uyg. Taah."


def test_words_without_blanks_between_them():
    """SKBNK 2023Q2 solo, off-balance sheet: 86 rows, no name recognised, the whole statement missing."""
    assert unglued("1.1. TeminatMektupları") == "1.1. Teminat Mektupları"
    assert unglued("DevletİhaleKanunuKapsamınaGirenler") == "Devlet İhale Kanunu Kapsamına Girenler"
    for text in ("Banka Kredileri", "TP YP Toplam", "GARANTİ ve KEFALETLER", "TFRS 9"):
        assert unglued(text) == text


# ---------------------------------------------------------------- a third date beside the two
SPLIT = [f"{p} {c}" for p in ("Cari Dönem", "Önceki Dönem") for c in ("TP", "YP", "Toplam")]
OFF = [f"{name} taahhütleri" for name in ("Teminat", "Akreditif", "Kabul", "Swap", "Opsiyon", "Forward")]


@pytest.mark.parametrize("slip, expected", [(0, 36), (500, 0)])
def test_opening_balances_after_a_restatement_are_not_the_two_periods(slip, expected):
    """KUVEYT 2020Q4 consolidated prints 2020, 2019 and 1 January 2019; the statement was left out whole."""
    figures = [[v for k in range(3) for v in (1000.0 * (n + 1) + k, 200.0 + k, 1000.0 * (n + 1) + 200 + 2 * k)] for n in range(6)]
    figures[2][8] += slip  # not three balances then: nothing says what the nine columns are
    G9 = grid([""] * 10, [(name, [None, *row]) for name, row in zip(OFF, figures)], context="Nazım hesaplar tablosu")
    r = read_one(table(SPLIT, OFF, "Nazım hesaplar tablosu"), G9)
    assert len(r["cells"]) == expected
    assert not expected or [r["cells"][0, c] for c in range(1, 7)] == figures[0][:6]


# ---------------------------------------------------------------- the row a total asks for
AMOUNTS = {0: (5000.0, 700.0), 1: (3000.0, 200.0), 2: (1500.0, 90.0), 3: (9500.0, 990.0)}
RULES = {"t": {"down": [dict(total=3, parts=[0, 1, 2])], "across": []}}


def with_a_gap(printed="1 Yıldan Kısa", amounts=AMOUNTS[2]):
    """The table as read: row 2 of the form empty, and its line on the page under another name."""
    T = [table(["Cari Dönem", "Önceki Dönem"], NAMES, "Vade")]
    lines = [(NAMES[0], AMOUNTS[0]), (NAMES[1], AMOUNTS[1]), (printed, amounts), (NAMES[3], AMOUNTS[3])]
    page = grid(["Cari Dönem", "Önceki Dönem"], [(n, list(v)) for n, v in lines])
    cells = {(no, c): v for no, row in AMOUNTS.items() if no != 2 for c, v in enumerate(row, 1)}
    r = dict(cells=cells, source={k: (1, k[0]) for k in cells}, labels={no: NAMES[no] for no in (0, 1, 3)}, extra=[], used=frozenset({(0, 0), (0, 1), (0, 3)}))
    return T, [page], {0: r}


def test_the_printed_row_with_exactly_the_difference_is_the_missing_one():
    T, printed, results = with_a_gap()
    assert fill_gaps(T, printed, results, RULES) == [("t", 2, "1 Yıldan Kısa")]
    assert (results[0]["cells"][2, 1], results[0]["cells"][2, 2]) == AMOUNTS[2] and results[0]["source"][2, 1] == (1, 2)
    assert (0, 2) in results[0]["used"]


@pytest.mark.parametrize(
    "printed, amounts",
    [
        ("1 Yıldan Kısa", (1500.0, 95.0)),  # one column is not the difference
        ("Diğer alacaklar", AMOUNTS[2]),  # the figures fit, the name is another row's: the bank's own
        ("1 yıldan fazla", AMOUNTS[2]),  # the opposite name
    ],
)
def test_figures_alone_or_a_name_alone_fill_nothing(printed, amounts):
    T, pages, results = with_a_gap(printed, amounts)
    assert fill_gaps(T, pages, results, RULES) == [] and (2, 1) not in results[0]["cells"]


def test_a_table_whose_total_holds_is_left_alone():
    T, pages, results = with_a_gap()
    results[0]["cells"] |= {(3, 1): 8000.0, (3, 2): 900.0}
    assert fill_gaps(T, pages, results, RULES) == []
    assert N.READER_VERSION != "note-tables-12"


# ---------------------------------------------------------------- numbers and names broken on the page
@pytest.mark.parametrize(
    "texts, whole",
    [
        (["88.", "459"], 88459.0),  # KLNMA 2021Q3, deferred tax asset
        (["(7", ".322.171)"], -7322171.0),  # AKBNK 2023Q4
        (["17.990", "459"], None),  # two figures
        (["88.", "45"], None),
    ],
)
def test_a_blank_inside_a_number_makes_no_two_figures(texts, whole):
    words = [(50.0, 80.0, "Vergi"), (100.0, 110.0, texts[0]), (112.0, 125.0, texts[1])]
    cells = [(2, 100.0, 110.0, 88.0), (3, 112.0, 125.0, 459.0)]
    G._mend(cells, list(texts))
    assert len(mended(words)) == (3 if whole is None else 2)
    assert cells == ([(3, 100.0, 125.0, whole)] if whole else [(2, 100.0, 110.0, 88.0), (3, 112.0, 125.0, 459.0)])


def test_a_number_kept_as_text_counts_once():
    """AKBNK 2023Q4: the capture took "7 .322.171" as text, and its "7" once more on its own."""
    cells = [(0, 290.0, 327.0, 7322171.0), (None, 519.3, 523.9, 7.0), (3, 519.3, 558.6, "7 .322.171")]
    G._mend(cells, ["7.322.171", "7", "7 .322.171"])
    assert cells == [(0, 290.0, 327.0, 7322171.0), (3, 519.3, 558.6, 7322171.0)]


def test_the_number_of_a_row_is_no_half_of_a_figure():
    assert len(mended([(50.0, 56.0, "1."), (58.0, 70.0, "100"), (90.0, 99.0, "250")])) == 3


def test_the_last_word_of_a_name_goes_to_the_row_above():
    """ODEA 2021Q2, equity: "2.2 Etkisi" stood before "III. Yeni Bakiye", and the row was nobody's."""
    def line(text, name, row):
        return (text, name, 1, row)

    lines = {
        1: line("2.1 Hataların Düzeltilmesinin Etkisi - -", "2.1 Hataların Düzeltilmesinin Etkisi", 1),
        2: line("Muhasebe Politikasında Yapılan Değişikliklerin - -", "Muhasebe Politikasında Yapılan Değişikliklerin", 2),
        3: line("2.2 Etkisi", "2.2 Etkisi", 3),
        4: line("III. Yeni Bakiye (I+II) 3.288 (2.198)", "III. Yeni Bakiye (I+II)", 3),
    }
    assert G._logical_rows(lines, {}, 1, 1, 4)["r", 3] == [4]
    lines[2] = line("2.2 Muhasebe Politikasında Yapılan - -", "2.2 Muhasebe Politikasında Yapılan", 2)  # a whole row: nothing moves
    assert all(3 not in v for k, v in G._logical_rows(lines, {}, 1, 1, 4).items() if k == ("r", 2))


def test_the_same_table_of_the_year_before_is_the_prior_one():
    """AKBNK 2023Q4, fixed assets: "Cari Dönem Sonu: 31 Aralık 2022" heads the second table of the page."""
    lines = {1: "Cari Dönem Sonu: 31 Aralık 2023", 9: "Cari Dönem Sonu: 31 Aralık 2022"}
    assert years_before(lines) == {9}
    assert years_before({9: lines[9]}) == set()  # alone, the year may be the bank's slip


def test_the_current_table_may_stand_on_the_page_above():
    """ODEA 2021Q1: both sheets of the liquidity ratio are headed "Cari Dönem"; DENIZ 2024Q4 prints the numbers of its columns behind it."""
    above, prior = {5: "Cari Dönem- 31 Mart 2021"}, {5: "Cari Dönem- 31 Aralık 2020"}
    assert years_before(prior, above) == {5} and years_before(prior, {}) == set() and years_before(above, prior) == set()
    numbers = " ".join(map(str, range(1, 18)))
    assert years_before({6: f"Cari Dönem: 31 Aralık 2023 {numbers} TL YP Toplam"}, {6: f"Cari Dönem: 31 Aralık 2024 {numbers} TL YP Toplam"}) == {6}
    assert years_before({6: "Cari dönemde 31 Aralık 2023 tarihli genel kurul kararı ile sermaye artırılmıştır"}, {6: "Cari Dönem: 31 Aralık 2024"}) == set()


def test_a_day_alone_over_a_table_is_its_period():
    """ODEA 2021Q4, credit risk by sector: "31 Aralık 2021" over one page and "31 Aralık 2020" over the next."""
    now, before = {5: "31 Aralık 2021", 6: "Risk Profili"}, {5: "31 Aralık 2020", 6: "Risk Profili"}
    assert dated_alone(before, now, END_2021) == {5: "onceki"} and dated_alone(now, {}, END_2021) == {5: "cari"}
    assert dated_alone(before, {}, END_2021) == {}  # a page header with the wrong year is the bank's slip
    assert dated_alone({1: "31 Aralık 2020 tarihinde sona eren yıl"}, now, END_2021) == {}


END_2021 = (2021, 12)


def test_the_line_over_the_first_row_says_the_period_not_the_dates_of_the_table_above():
    """KLNMA 2023Q4: the days of the highest and lowest ratio of 2022 stand right over "Cari Dönem (31.12.2023)"."""
    def heads(period=None):
        return {1: dict(period=period, text="", cols={j: dict(period="onceki", text="18.11.2022") for j in range(4)})}

    def rows(name):
        return [dict(label=name, cells=None), dict(label="Nakit çıkışları", cells=None), dict(label="Mevduat", cells=[1.0, 2.0, 3.0, 4.0])]

    H = heads()
    G._period_of_its_own(rows("Cari Dönem (31.12.2023)"), H)
    assert H[1]["period"] == "cari" and {c["period"] for c in H[1]["cols"].values()} == {None}
    for name, headers in (("Cari Dönem ve Önceki Dönem", heads()), ("Cari Dönem (31.12.2023)", heads("onceki"))):
        before = {**headers[1]}
        G._period_of_its_own(rows(name), headers)
        assert headers[1] == before


def test_a_date_with_the_month_in_three_letters():
    assert periodof("31.Ara.24", (2025, 3)) == "onceki" and periodof("31.Mar.25", (2025, 3)) == "cari"


def test_a_risk_weight_is_no_remaining_maturity():
    """HSBC 2021Q2: five of the nine risk weights of one table were taken for the five maturities of another."""
    names = ["Merkezi yönetimler", "Bankalar", "Kurumsal", "Perakende", "Toplam"]
    maturities = table(["1 ay", "1-3 ay", "3-6 ay", "6-12 ay", "1 yıl üzeri"], names, "Kalan vadelerine göre dağılım")
    rows = [(n, [0.0, 0.0, 25766.0 + k, 91766.0, 72098.0]) for k, n in enumerate(names)]
    assert not read_one(maturities, grid(["%0", "%10", "%20", "%50", "%100"], rows, "Cari Dönem", period="cari")).get("cells")
    assert read_one(maturities, grid(["1 ay", "1-3 ay", "3-6 ay", "6-12 ay", "1 yıl üzeri"], rows, "Cari Dönem", period="cari"))["cells"]


@pytest.mark.parametrize(
    "table_id, title, yes",
    [
        ("form-60", "2. Türev finansal yükümlülüklere ilişkin negatif farklar tablosu: 30 Eylül 2023 TP YP", True),
        ("form-60", "Riskten korunma amaçlı türev finansal yükümlülüklere ilişkin negatif farklar tablosu: TP YP", False),
        ("form-65", "Primlere ilişkin bilgiler: Cari Dönem Önceki Dönem", True),
        ("form-82", "5. Beklenen zarar karşılık giderleri: Cari Dönem Önceki Dönem", True),
        ("ek-taahhut", "Gayri kabili rücu nitelikteki taahhütlerin türü ve miktarı: Cari Dönem", True),
        ("ek-taahhut", "Gayri kabili rücu taahhütlerin türü değişmiştir. Bakiyesi aşağıdadır", False),
    ],
)
def test_titles_that_name_a_note_in_other_words(table_id, title, yes):
    assert bool(N._ALSO_TITLED[table_id].search(G.low(title))) is yes


def test_the_number_of_a_note_beside_half_a_name_is_no_figure(tmp_path):
    """YKBNK 2020Q4: "III. SATIŞ AMAÇLI ... İLİŞKİN 1.15" over "DURAN VARLIKLAR (Net) 709.869 -"."""
    printed = []
    for n, name in enumerate(["Maddi duran varliklar", "Maddi olmayan varliklar", "Cari vergi varligi"]):
        printed += [(50, 100 + 14 * n, name), (280, 100 + 14 * n, f"1.1{n + 3}"), (350, 100 + 14 * n, "4.474.095"), (430, 100 + 14 * n, "4.474.095")]
    printed += [(50, 142, "Satis amacli elde tutulan"), (280, 142, "1.16"), (50, 150, "Duran varliklar (Net)"), (350, 150, "709.869"), (430, 150, "709.869")]
    lines = write(tmp_path / "note.pdf", *printed)(1).lines
    assert [line["data"] for line in lines] == [True, True, True, False, True]


def test_the_dashes_of_a_row_join_its_figures_a_little_lower():
    """ALNTF 2025Q4, risk weights: ten dashes on the line of the name, the two figures beside the row's number."""
    def rows(dashes=0.0, number=2):
        return [
            dict(label="Bölgesel yönetimlerden veya yerel", cells=[None, dashes, 0.0, 0.0, 0.0, None, None], header=1, variants=()),
            dict(label="yönetimlerden alacaklar", cells=[2.0, None, None, None, None, 3172639.0, 3172639.0], header=1, number=number, variants=()),
        ]

    R = rows()
    G._join_dashes(R, 7)
    assert [(r["label"], r["cells"]) for r in R] == [("Bölgesel yönetimlerden veya yerel yönetimlerden alacaklar", [2.0, 0.0, 0.0, 0.0, 0.0, 3172639.0, 3172639.0])]
    for R in (rows(dashes=5.0), rows(number=None)):  # a figure of its own, or no number that says the two are one
        G._join_dashes(R, 7)
        assert len(R) == 2


def test_a_row_number_printed_again_in_the_prior_table_moves_nothing():
    """BURGAN 2025Q4: both tables number their rows; the third row of the current one went to the third row of the prior one."""
    names = ["Nitelikli karşı taraf", "Başlangıç teminatı", "Tezgahüstü türevler", "Diğer türevler", "Repo işlemleri", "Netleştirme grupları"]
    form = [(k, name) for k, name in enumerate(names)]
    rows = [dict(label=f"{k % 6 + 1} {names[k % 6]}", cells=[1.0, 2.0], number=k % 6 + 1, variants=(names[k % 6],)) for k in range(12)]
    rows[2]["variants"] = rows[8]["variants"] = ("(i)",)
    pairs = [(k, k) for k in range(6)]
    assert N._by_number(form, rows, pairs) == pairs
    alone = [dict(r) for r in rows[:6]]
    alone[2]["cells"] = [3.0, None]  # the number of the row and nothing else
    assert N._by_number(form, alone, [p for p in pairs if p[0] != 2]) == [p for p in pairs if p[0] != 2]
    assert N._by_number(form, rows[:6], [p for p in pairs if p[0] != 2]) == pairs


def test_a_row_only_some_banks_print_does_not_count_where_it_is_missing():
    """SKBNK 2021Q4, row 13 "Teminatlımenkulkıymetler": FIBA alone prints "Menkul kıymetleştirme pozisyonları" after it."""
    names = ["Merkezi yönetimler", "Bölgesel yönetimler", "İdari birimler", "Kurumsal alacaklar", "İpotek teminatlı menkul", "Menkul kıymetleştirme", "Kısa vadeli alacaklar", "Diğer alacaklar"]
    form = [(k, name) for k, name in enumerate(names)]
    printed = [n for n in names if n != "Menkul kıymetleştirme"]
    rows = [dict(label=f"{k + 1} {n}", cells=[1.0, 2.0], number=k + 1, variants=(n,)) for k, n in enumerate(printed)]
    rows[4]["variants"] = ("Teminatlımenkul",)
    pairs = [(0, 0), (1, 1), (2, 2), (3, 3), (6, 5), (7, 6)]
    assert N._by_number(form, rows, pairs) == pairs
    assert N._by_number(form, rows, pairs, (), {5}) == sorted([*pairs, (4, 4)])


def test_a_row_number_on_the_first_line_of_a_name_joins_the_figures_under_it():
    """YKBNK 2025Q2, net stable funding: "18" stands between the two lines of its name and was read as a figure of the first."""
    first = dict(label="Teminatı birinci kalite likit varlık olan, kredi", cells=[18.0, None, None, None, None, None], header=1, number=None)
    second = dict(label="kuruluşları veya finansal kuruluşlardan alacaklar", cells=[None, 0.0, 0.0, 5.0, 0.0, 2.0], header=1, number=None)
    rows = [dict(first, cells=list(first["cells"])), dict(second, cells=list(second["cells"]))]
    G._join_dashes(rows, 6)
    assert [(r["label"], r["cells"]) for r in rows] == [(f"{first['label']} {second['label']}", [18.0, 0.0, 0.0, 5.0, 0.0, 2.0])]
    other = dict(second, label="Canlı alacaklar", cells=list(second["cells"]))  # a row of its own begins with a capital
    rows = [dict(first, cells=list(first["cells"])), other]
    G._join_dashes(rows, 6)
    assert len(rows) == 2


def test_the_title_tells_the_two_risk_weight_tables_apart():
    """KLNMA, EXIM, ATBANK and ICBCT 2020Q2: one was stored as the other, the names of their rows being nearly the same."""
    credit, counterparty = "Risk sınıflarına ve risk ağırlıklarına göre alacaklar", "Risk sınıfları ve risk ağırlıklarına göre karşı taraf kredi riski"
    assert G.weights_so_far({}, [f"6. Standart Yaklaşım: {credit} :"]) == {"weights": 0}
    assert G.weights_so_far({"weights": 0}, [f"8. {counterparty}", "Cari Dönem"]) == {"weights": 1}
    assert G.weights_so_far({}, ["KKR3 – Risk sınıfları ve risk ağırlıklarına göre KKR:"]) == {"weights": 1}
    assert G.weights_so_far({}, ["Risk sınıfları ve risk ağırlıklarına göre", "karşı taraf kredi riski"]) == {"weights": 1}  # on two lines
    assert G.weights_so_far({"weights": 0}, ["Karşı taraf kredi riski için kullanılan teminatlar"]) == {}  # neither: nothing is ruled out
    assert G.weights_so_far({"weights": 0}, ["(*) Karşı taraf kredi riski hariç"]) == {"weights": 0}
    rows = [dict(label="Toplam", cells=[1.0, 2.0])]
    for about, mine, other in ((1, 0, True), (0, 0, False), (None, 0, False), (0, 1, True)):
        g = dict(about={} if about is None else {"weights": about}, rows=rows)
        assert N._another_subject({"weights": mine}, rows, 0, 0, g, 0, False) is other


def _page(rows, step=10.0):
    """Lines of a page: (height, text, figures by column, block)."""
    lines, words, cells, y = {}, {}, {}, {}
    for ln, (at, text, figures, block) in enumerate(rows, 1):
        lines[ln], y[ln] = (f"{text} {' '.join('-' if v == '-' else f'{v:g}' for v in figures.values())}".strip(), text, block, ln), at
        words[ln] = [(20.0 + 10 * k, 28.0 + 10 * k, w) for k, w in enumerate(text.split())]
        cells[1, ln] = [(k if block is not None else None, 200.0 + 40 * k, 220.0 + 40 * k, v) for k, v in figures.items()]
        words[ln] += [(200.0 + 40 * k, 220.0 + 40 * k, "-" if v == "-" else f"{v:g}") for k, v in figures.items()]
    return lines, words, cells, y


def test_figures_a_little_under_their_name_are_of_that_name():
    """KLNMA 2020Q2: "2 alacaklar", its dashes 4 points lower, the next name 9 points below them: every row slid by one."""
    rows = [(0.0, "Risk sınıfları", {}, 1)]
    for k in range(1, 7):
        rows += [(12.5 * k, f"{k} alacaklar", {}, 1), (12.5 * k + 3.7, "", dict.fromkeys(range(8), float(k) * 7), 1)]
    lines, words, cells, y = _page(rows)
    G._figures_under_names(lines, words, cells, 1, y)
    assert [lines[ln][1] for ln in sorted(lines)] == ["Risk sınıfları", *(f"{k} alacaklar" for k in range(1, 7))]
    assert all(lines[ln][0].startswith(f"{k} alacaklar {7 * k} ") for k, ln in enumerate(sorted(lines)[1:], 1))
    lines, words, cells, y = _page(rows[:7])  # three times on a page is no habit
    G._figures_under_names(lines, words, cells, 1, y)
    assert len(lines) == 7


def test_the_dashes_over_the_figures_of_one_row_are_of_that_row():
    """ALNTF 2025Q4: "- - - - - - -" and 4 points lower "34  34", then the name "Perakende alacaklar"."""
    full = dict.fromkeys(range(9), "-")
    rows = [(20.0 * k, f"Satır {k}", full, 1) for k in range(1, 6)]
    rows += [(122.0, "", {k: "-" for k in range(9) if k not in (4, 8)}, 1), (126.0, "", {4: 34.0, 8: 34.0}, 1), (130.0, "Perakende alacaklar", {}, 1)]
    lines, words, cells, y = _page(rows)
    G._one_row_of_figures(lines, words, cells, 1, y)
    assert 6 not in lines and [c[3] for c in cells[1, 7]] == ["-", "-", "-", "-", 34.0, "-", "-", "-", 34.0]
    G._names_under_figures(lines, words, cells, 1, y)  # a single such row may lie otherwise: asked for twice, or clear of its neighbours
    lines, words, cells, y = _page([*rows[:5], (122.0, "", {0: "-", 1: "-"}, 1), (126.0, "", {4: 34.0, 8: 34.0}, 1)])
    G._one_row_of_figures(lines, words, cells, 1, y)
    assert 6 in lines  # the two do not fill the columns


def test_rows_with_every_column_filled_go_back_to_their_block():
    """KLNMA 2021Q4: the first rows stood outside the capture's block, all dashes but three; the names of three lines between them."""
    full = {k: "-" for k in range(1, 11)}
    rows = [(10.0, "1 alacaklar", full | {1: 1779770.0, 10: 6348981.0}, None), (20.0, "Bölgesel", {}, None), (30.0, "yönetimlerden", {}, None)]
    rows += [(40.0, "2 alacaklar", full, None), (50.0, "girişimlerden", {}, 1), *((60.0 + 10 * k, f"{k} alacaklar", full, 1) for k in range(3, 6))]
    lines, words, cells, y = _page(rows)
    assert G._rows_beside(lines, 1, cells, [(1, 5, 8, 11)], y) == [(1, 1, 8, 11)]
    assert lines[1][2] == lines[4][2] == 1 and lines[2][2] is None and [c[0] for c in cells[1, 4]] == list(range(1, 11))
    lines, words, cells, y = _page([(10.0, "%0 %10 %20", {k: "-" for k in range(1, 5)}, None), *rows[4:]])
    assert G._rows_beside(lines, 1, cells, [(1, 2, 5, 11)], y) == [(1, 2, 5, 11)]  # fewer columns: another table


def test_the_number_of_a_row_beside_the_last_line_of_its_name():
    rows = [
        dict(label="Merkezi yönetimlerden", cells=None, header=1),
        dict(label="veya merkez 1 bankalarından alacaklar", cells=[1.0, 5.0], header=1, number=1),
        dict(label="Basel 3 kapsamında tutar", cells=[1.0, 5.0], header=1, number=7),
    ]
    G._name_variants(rows)
    assert "Merkezi yönetimlerden veya merkez bankalarından alacaklar" in rows[1]["variants"]
    assert rows[2]["label"] == "Basel 3 kapsamında tutar"


def test_the_words_tell_two_periods_apart_when_the_bank_prints_one_date_twice():
    """HSBC 2020Q4: "31 Aralık 2019" under "Cari Dönem" and under "Önceki Dönem": both tables were the prior one."""
    def periods(first, second):
        texts = {1: first[0], 2: first[1], 4: second[0], 5: second[1]}
        lines = {ln: (t, t, 1, None) for ln, t in texts.items()}
        words = {ln: [(20.0 + 40 * k, 55.0 + 40 * k, w) for k, w in enumerate(t.split())] for ln, t in texts.items()}
        spans = {1: {0: [(200.0, 240.0)], 1: [(300.0, 340.0)]}, 2: {0: [(200.0, 240.0)], 1: [(300.0, 340.0)]}}
        waiting = {1: [1, 2], 2: [4, 5]}
        return [h["period"] for h in G._headers(waiting, spans, lines, words, 1, (2020, 12)).values()]

    assert periods(("Cari Dönem", "31 Aralık 2019"), ("Önceki Dönem", "31 Aralık 2019")) == ["cari", "onceki"]
    assert periods(("Cari Dönem", "31 Aralık 2020"), ("Önceki Dönem", "31 Aralık 2019")) == ["cari", "onceki"]


def test_a_sentence_under_a_table_gives_the_next_one_no_period():
    """ODEA 2025Q2: "… ortalaması %143,39’dir (31 Aralık 2024: …)" made the lower half of the current table the prior one's."""
    def period(line):
        lines, words = {1: (line, line, 1, None)}, {1: [(20.0 + 40 * k, 55.0 + 40 * k, w) for k, w in enumerate(line.split())]}
        return G._headers({1: [1]}, {1: {0: [(600.0, 640.0)], 1: [(700.0, 740.0)]}}, lines, words, 1, (2025, 6))[1]["period"]

    assert period("Üç aylık ortalaması %143,39’dir (31 Aralık 2024") is None
    assert period("31 Aralık 2024 itibarıyla bakiye") == "onceki"


def test_a_note_number_between_the_two_lines_of_a_statement_row():
    """VAKBN 2023Q1: "1.2 Gerçeğe … Finansal", "V-I-2", "Varlıklar 3.731.966 …": rows 1.2 and 1.3 of the balance sheet were lost."""
    row = lambda label, *v: {"label": label, "cells": list(v) if v else None, "line": 0, "page": 1}  # noqa: E731
    rows = [row(f"1.1.{k} Kalem", 1.0, 2.0, 3.0) for k in range(1, 12)]
    rows += [row("1.2 Gerçeğe Uygun Değer Farkı Kar Zarara Yansıtılan Finansal"), row("V-I-2"), row("Varlıklar", 5.0, 6.0, 11.0)]
    rows += [row("1.2.1 Devlet Borçlanma Senetleri", 5.0, 6.0, 11.0)]
    G._join_coded(rows, 3)
    assert [r["label"] for r in rows[12:]] == ["Varlıklar", "1.2.1 Devlet Borçlanma Senetleri"]  # the halves are joined next


def test_the_rules_of_a_page_tell_which_lines_are_one_row():
    """FIBA 2023Q4: the figures stand at the foot of their cell, as near to the next name as to their own, and the own
    funds slid by a row. GARAN 2025Q4: in the middle of a name of two lines, whose second line went to the next row."""
    rows, rules = [(0.0, "Cari Dönem", {}, None)], [7.0]
    for k in range(1, 7):
        rows += [(20.0 * k, f"{k}. satır", {}, 1), (20.0 * k + 9.5, "", {0: 7.0 * k, 1: "-"}, 1)]
        rules.append(20.0 * k + 18)
    rows += [(140.0, "Uzun bir adın ilk satırı", {}, 1), (145.0, "", {0: 5.0, 1: 6.0}, 1), (150.0, "ve ikincisi", {}, 1), (170.0, "Dipnot", {}, 1)]
    rules.append(165.0)
    lines, words, cells, y = _page(rows)
    lines[3] = (*lines[3][:2], None, None)  # the capture left the first row out of its table
    cells[1, 3] = [(None, *c[1:]) for c in cells[1, 3]]
    blocks = G._between_rules(lines, words, cells, 1, y, [(1, 4, 16, 2)], lambda: rules)
    assert blocks == [(1, 3, 16, 2)] and lines[3][2] == 1 and [c[0] for c in cells[1, 3]] == [0, 1]
    assert [lines[ln][0] for ln in sorted(lines)] == [
        "Cari Dönem", *(f"{k}. satır {7 * k} -" for k in range(1, 7)), "Uzun bir adın ilk satırı ve ikincisi 5 6", "Dipnot",
    ]
    assert all(len(cells[1, ln]) == 2 for ln in sorted(lines)[1:-1])
    for other in ([7.0, 165.0], [7.0, *(20.0 * k + 18 for k in (2, 4, 6)), 165.0]):  # rules round the table, or under every second row
        lines, words, cells, y = _page(rows)
        G._between_rules(lines, words, cells, 1, y, [(1, 2, 16, 2)], lambda other=other: other)
        assert len(lines) == len(rows)
    # FIBA 2023Q3: a dash in the last column beside the name, the figure of the first one at the foot of the cell
    beside = [(h, name, {**cells, 1: "-"} if name and h % 20 == 0 and h < 140 else {0: 7.0} if not name and h < 140 else cells, block) for h, name, cells, block in rows]
    lines, words, cells, y = _page(beside)
    G._between_rules(lines, words, cells, 1, y, [(1, 2, 16, 2)], lambda: rules)
    assert [lines[ln][0] for ln in sorted(lines)][1:3] == ["1. satır 7 -", "2. satır 7 -"]
    # TFKB 2021Q4: "% 99" is two words, and stands in the list of figures twice; the density went into the name
    lines, words, cells, y = _page(rows)
    for ln in [ln for ln in lines if len(cells.get((1, ln), ())) == 2]:
        x1 = words[ln][-1][1] + 30
        words[ln] += [(x1 - 20, x1 - 16, "%"), (x1 - 8, x1, "99")]
        cells[1, ln] += [(2, x1 - 20, x1, "% 99"), (2, x1 - 8, x1, 99.0)]
        lines[ln] = (*lines[ln][:3], 7)
    for ln in (4, 6):  # the number of the row in a column of its own, in some rows only
        cells[1, ln] = [(5, words[ln][0][0], words[ln][0][1], float(ln // 2)), *cells.get((1, ln), ())]
    G._between_rules(lines, words, cells, 1, y, [(1, 2, 16, 3)], lambda: rules)
    assert lines[3][1] == "1. satır" and [c[3] for c in cells[1, 3] if G._is_number(c[3])] == [7.0, 99.0]
    assert all(c[0] != 5 for c in cells[1, 5]) and sum(c[0] is None for c in cells[1, 5]) == 1
    assert lines[3][3] is None  # the capture's number of the row held the heading above it too (TSKB)


def test_a_dash_on_the_first_line_of_a_name_goes_with_the_figures_on_its_second():
    """FIBA 2025Q2, risk weights: the 75% column stands a few points higher, and seven rows were lost or held their dash alone."""
    def row(label, *cells):
        return dict(label=label, cells=[None if c is None else float(c) for c in cells] if cells else None, header=1)

    one, rest = [None] * 6, [0, 0, 0, 0]
    rows = [
        row("4 Kurumsal alacaklar", 5, *rest, 5, 0),
        row("5 Uluslararası teşkilatlardan alacaklar", *one[:5], 0, None),
        row("6 Bankalardan ve aracı kurumlardan", *[0] * 7),  # the dashes of row 5 stand on this line
        row("alacaklar", 0, 7, 0, 0, 0, None, 7),
        row("9 İkamet amaçlı gayrimenkul ipoteği ile", *one[:5], 0, None),
        row("teminatlandırılan alacaklar", 0, 0, 3, 0, 0, None, 3),
        row("11 Tahsili gecikmiş alacaklar", *[0] * 7),
        row("Toplam", 5, 7, 3, 0, 0, 5, 20),
        row("13 Hisse senedi yatırımları", *[1] * 7),
    ]
    G._join_first_lines(rows)
    assert [(r["label"][:12], r["cells"]) for r in rows] == [
        ("4 Kurumsal a", [5, 0, 0, 0, 0, 5, 0]), ("5 Uluslarara", [0] * 7), ("6 Bankalarda", [0, 7, 0, 0, 0, 0, 7]),
        ("9 İkamet ama", [0, 0, 3, 0, 0, 0, 3]), ("11 Tahsili g", [0] * 7), ("Toplam", [5, 7, 3, 0, 0, 5, 20]), ("13 Hisse sen", [1] * 7),
    ]  # fmt: skip
    assert rows[2]["label"].endswith("kurumlardan alacaklar")
    few = [row("Birinci satır burada", None, 0), row("ikinci satır", 4, None)]
    G._join_first_lines(few)
    assert len(few) == 2  # a small table
    assert G._without_numbers("10 11 12 13 14 Tahsili gecikmiş alacaklar") == "Tahsili gecikmiş alacaklar"
    assert G._without_numbers("31 12 2025 Bakiyesi") == "31 12 2025 Bakiyesi"
    assert G._without_numbers("1 2 3 4 5 6 TP YP Toplam") == "1 2 3 4 5 6 TP YP Toplam"


def test_a_note_under_the_table_does_not_end_its_subject():
    """ISCTR 2022Q4: "(*) Diğer alacaklar: … karşı tarafa olan riskler tablosunda …" stood between the two periods of the
    counterparty table, and the prior one was stored as the risk weights of all loans. FIBA 2021Q2 names the subject first."""
    assert G.weights_so_far({"weights": 1}, ["(*) Diğer alacaklar: d.7. Merkezi karşı tarafa olan riskler tablosunda raporlanan tutarları içerir."]) == {"weights": 1}
    assert G.weights_so_far({"weights": 0}, ["3. Karşı taraf kredi riski (KKR) standart yaklaşım - Risk sınıfları ve risk ağırlıklarına göre"]) == {"weights": 1}
    assert {N._WEIGHTS[x] for x in ("ek-38", "ek-38-onceki", "form-06", "ek-49", "form-24-onceki")} == {0}  # the same risk classes, never counterparty risk
    assert N._WEIGHTS["ek-46"] == N._WEIGHTS["ek-46-onceki"] == 1


def test_one_row_before_the_next_title_is_a_table_of_its_own():
    """ING 2024Q1, QNBFB 2023Q4: interest on securities issued, one row, began the block of the deposits below it."""
    both, money, row = (20.0, "Cari dönem Önceki dönem", {}, None), (30.0, "TP YP TP YP", {}, None), {1: "-", 2: "-", 3: 22830.0, 4: "-"}
    below = [(60.0 + 10 * k, f"Satır {k}", {1: 5.0, 2: 6.0, 3: 7.0}, 1) for k in range(3)]
    page = [(10.0, "2.3. Menkul kıymetlere verilen faizlere ilişkin bilgiler", {}, None), both, money, (40.0, "Verilen faizler", row, 1), (50.0, "2.4. Mevduata ödenen faiz", {}, 1)]
    lines, _, cells, y = _page([*page, *below])
    blocks = G._row_before_title(lines, 1, cells, [(1, 4, 8, 9)])
    assert blocks == [(1, 5, 8, 9)] and lines[4][2] is None and lines[6][2] == 1
    assert [b[1:] for b in G._unseen(lines, 1, cells, blocks, y)] == [(4, 4, 4), (5, 8, 9)]
    lines, _, cells, y = _page([page[0], both, (40.0, "Verilen faizler", {1: 128317.0, 2: 32752.0}, 1), (50.0, "c) İhraç edilenlere ilişkin bilgiler", {}, 1), (60.0, "verilen faiz 2.888 TL’dir", {}, 1)])
    blocks = G._row_before_title(lines, 1, cells, [(1, 3, 5, 2)])
    assert blocks == [] and [b[1:] for b in G._unseen(lines, 1, cells, blocks, y)] == [(3, 3, 2)]  # a sentence follows, no table
    lines, _, cells, _ = _page([*page[:3], (40.0, "Verilen faizler", row, 1), (45.0, "Diğer", row, 1), page[4], *below])
    assert G._row_before_title(lines, 1, cells, [(1, 4, 9, 9)]) == [(1, 4, 9, 9)]  # two rows: the capture sees such a table itself
    lines, _, cells, _ = _page([*page[:3], (40.0, "Bankalara", row, 1), (50.0, "T.C. Merkez Bankasına", {}, 1), *below])
    assert G._row_before_title(lines, 1, cells, [(1, 4, 8, 9)]) == [(1, 4, 8, 9)]  # the first row of a longer table (ISCTR)


def test_two_notes_of_one_row_in_one_block_are_parted():
    """AKTIF 2020Q4: one block of three columns held both; of the second only the foreign currency was left. AKBNK: dates under the periods."""
    both, two = "Cari dönem Önceki dönem", {1: 50183.0, 2: 71589.0}
    first = [(10.0, "2.2. Ortaklıklara verilen faizlere ilişkin bilgiler", {}, 1), (20.0, both, {}, None), (30.0, "Ortaklıklara verilen", two, 1), (40.0, "Toplam", two, 1)]
    second = [(50.0, "2.3. Menkul kıymetlere verilen faizlere ilişkin bilgiler", {}, 1), (60.0, both, {}, None), (70.0, "TP YP TP YP", {}, 1)]
    lines, _, cells, y = _page([*first, *second, (80.0, "Kıymetlere verilen", {0: 820.0, 1: 22.0, 2: 952.0, 3: 24.0}, 1)])
    blocks = G._row_before_title(lines, 1, cells, [(1, 1, 8, 3)])
    assert blocks == [] and [b[1:] for b in G._unseen(lines, 1, cells, blocks, y)] == [(3, 4, 2), (8, 8, 4)]
    longer = [(80.0 + 10 * k, f"Satır {k}", {0: 5.0, 1: 6.0, 2: 7.0}, 1) for k in range(3)]
    lines, _, cells, _ = _page([*first, *second, *longer])
    assert [b[1:] for b in G._row_before_title(lines, 1, cells, [(1, 1, 10, 3)])] == [(5, 10, 3)]  # the long one stays as it was
    lines, _, cells, y = _page([first[0][:3] + (None,), (20.0, both, {}, None), (30.0, "30 Haziran 2026 30 Haziran 2025", {}, None), (40.0, "Verilen faizler", two, None)])
    assert [b[1:] for b in G._unseen(lines, 1, cells, [], y)] == [(4, 4, 2)]


def test_one_row_note_ends_at_any_title():
    """GARAN: "5.4.2.2" has one row and the next note is a sentence; ANADOLU, ATBANK: the next title has no number. EMLAK: a Toplam under the row."""
    both, deposits = "Cari dönem Önceki dönem", [(60.0 + 10 * k, f"Satır {k}", {1: 5.0, 2: 6.0, 3: 7.0}, 1) for k in range(3)]
    note = [(10.0, "5.4.2.2 Ortaklıklara verilen faizlere ilişkin bilgiler", {}, 1), (20.0, both, {}, 1), (30.0, "Verilen faizler", {2: 3084.0, 4: 7975.0}, 1)]
    for title in ("5.4.2.3 Menkul kıymetlere verilen faiz giderlerine ilişkin bilgiler", "Mevduata ödenen faizin vade yapısına göre gösterimi"):
        lines, _, cells, y = _page([*note, (40.0, title, {}, 1), *deposits])
        blocks = G._row_before_title(lines, 1, cells, [(1, 1, 7, 10)])
        assert [b[1:] for b in blocks] == [(4, 7, 10)] and [b[1:] for b in G._unseen(lines, 1, cells, blocks, y)] == [(3, 3, 2), (4, 7, 10)]
    row = {0: 108019.0, 1: "-", 2: "-", 3: "-"}
    page = [(10.0, both, {}, None), (20.0, "TP YP TP YP", {}, None), (30.0, "Verilen kâr payları", row, 1), (40.0, "Toplam", row, 1), (50.0, "3. Net ücret gelirleri", {}, 1)]
    lines, _, cells, _ = _page([*page, *((60.0 + 10 * k, f"Satır {k}", {0: 5.0, 1: 6.0}, 1) for k in range(3))])
    assert G._row_before_title(lines, 1, cells, [(1, 3, 8, 2)]) == [(1, 5, 8, 2)]


STAGES = ("12 Aylık Beklenen Zarar Karşılığı", "Kredi Riskinde Önemli Artış")
OVER_THE_STAGES = [(1.0, "Cari Dönem Önceki Dönem", {}, None), (2.0, "Standart Nitelikli Yakın İzlemedeki Standart Nitelikli Yakın İzlemedeki", {}, None), (3.0, "Krediler Krediler Krediler Krediler", {}, None)]


def _staged(rows, blocks=()):
    lines, words, cells, _ = _page([*OVER_THE_STAGES, *rows])
    blocks, staged = G._by_stage(lines, words, 1, cells, list(blocks), END)
    return blocks, staged, {lines[ln][1]: {c[0]: c[3] for c in cells[1, ln]} for ln in lines if lines[ln][2] in staged}


def test_the_first_two_stages_with_a_blank_for_the_other():
    """ISCTR: each stage has its figure in a column of its own, for both periods, and nothing in the other's."""
    a, b = (10.0, STAGES[0], {0: 2866422.0, 2: 2566751.0}, None), (20.0, STAGES[1], {1: 8765631.0, 3: 7809169.0}, None)
    blocks, staged, rows = _staged([a, b])
    assert [x[1:] for x in blocks] == [(4, 5, 4)] and staged == {blocks[0][0]: "iki"}
    assert rows == {STAGES[0]: {0: 2866422.0, 2: 2566751.0}, STAGES[1]: {1: 8765631.0, 3: 7809169.0}}
    assert _staged([a, (20.0, STAGES[1], {0: 1.0, 2: 2.0}, None)])[:2] == ([], {})  # one under the other: the expenses of the year
    lines, words, cells, _ = _page([a, b])
    assert G._by_stage(lines, words, 1, cells, [], END) == ([], {})  # no class of loans over them


def test_the_first_two_stages_out_of_the_table_above_them():
    """YKBNK, ICBCT: the last rows of the loans by class, in a block whose columns are not theirs."""
    loans = [(4.0 + k, f"Kredi {k}", {0: 5.0 + k, 1: 6.0, 2: 7.0}, 1) for k in range(3)]
    heading = [(10.0 + ln[0], *ln[1:3], 1) for ln in OVER_THE_STAGES]
    both = {0: 430713.0, 1: "-", 2: 394194.0, 3: "-"}, {0: "-", 1: 962767.0, 2: "-", 3: 894153.0}
    page = [*loans, *heading, *((20.0 + k, name, row, 1) for k, (name, row) in enumerate(zip(STAGES, both)))]
    blocks, staged, rows = _staged([*page, (30.0, "Toplam", {0: 430713.0, 1: 962767.0, 2: 394194.0, 3: 894153.0}, 1)], [(1, 4, 12, 3)])
    assert blocks[0] == (1, 4, 6, 3) and blocks[1][1:] == (10, 12, 4) and list(rows) == [*STAGES, "Toplam"]  # the loans keep their block
    between = (20.5, "Diğer varlıklar için ayrılan", {0: 3.0, 1: "-", 2: 4.0, 3: "-"}, 1)  # a row of the bank's own (KUVEYT)
    blocks, _, rows = _staged([*page[:7], between, page[7]], [(1, 4, 12, 3)])
    assert blocks[1][1:] == (10, 12, 4) and rows["Diğer varlıklar için ayrılan"] == {0: 3.0, 1: "-", 2: 4.0, 3: "-"}


def test_the_first_two_stages_printed_over_two_lines():
    """ODEA, AKBNK: the figures of the second period on a line of their own. KLNMA: the number of the page is no figure of the last row."""
    a, b = [(10.0, STAGES[0], {0: 11.0, 1: "-"}, None), (14.0, "", {2: 12.0, 3: "-"}, None)], [(20.0, STAGES[1], {0: "-", 1: 21.0}, None), (24.0, "", {2: "-", 3: 22.0}, None)]
    blocks, _, rows = _staged([*a, *b])
    assert blocks[0][3] == 4 and rows == {STAGES[0]: {0: 11.0, 1: "-", 2: 12.0, 3: "-"}, STAGES[1]: {0: "-", 1: 21.0, 2: "-", 3: 22.0}}
    whole = [(10.0, STAGES[0], {0: 11.0, 1: "-"}, None), (20.0, STAGES[1], {0: "-", 1: 21.0}, None)]
    blocks, _, rows = _staged([*whole, (30.0, "", {2: 106.0}, None)])
    assert blocks[0][3] == 2 and rows == {STAGES[0]: {0: 11.0, 1: "-"}, STAGES[1]: {0: "-", 1: 21.0}}


def test_the_first_two_stages_with_their_dashes_out_of_line():
    """KLNMA 2021Q2: a dash stands where no figure of its column does; with as many entries in each row the order tells."""
    lines, words, cells, _ = _page([*OVER_THE_STAGES, (10.0, STAGES[0], {0: 151034.0, 2: "-", 3: 132139.0, 4: "-"}, None), (20.0, STAGES[1], {1: "-", 2: 189914.0, 3: "-", 4: 61508.0}, None)])
    blocks, _ = G._by_stage(lines, words, 1, cells, [], END)
    assert blocks[0][3] == 4 and [[c[0] for c in cells[1, ln]] for ln in (4, 5)] == [[0, 1, 2, 3]] * 2


def test_a_column_of_dashes_printed_higher_than_its_rows():
    """TSKB 2024Q4: the dash of "Yeniden yapılandırma kapsamında yer almayanlar" 4 points over each row; the column was lost."""
    rows = []
    for k in range(6):
        rows += [(15.0 * k, "", {1: "-"}, None), (15.0 * k + 4, f"Satır {k}", {0: 10.0 + k, 2: 3.0, 3: "-"}, 1)]
    lines, words, cells, y = _page(rows)
    assert G._lifted_dashes(lines, words, cells, 1, y) == [2, 4, 6, 8, 10, 12]
    assert lines[2][0] == "Satır 0 10 - 3 -" and lines[1] == ("", "", None, None) and [c[3] for c in cells[1, 2]] == [10.0, "-", 3.0, "-"]
    lines, words, cells, y = _page(rows[:8])
    assert G._lifted_dashes(lines, words, cells, 1, y) == []  # four rows are no way of printing


def test_dashes_of_a_column_the_table_has_stay_in_their_rows():
    """VAKBN 2021Q2 consolidated: the equity table lost its rows to the dashes of a column other rows fill with figures."""
    rows = []
    for k in range(6):
        rows += [(15.0 * k, "", {1: "-"}, 1), (15.0 * k + 4, f"Satır {k}", {0: 10.0 + k, 2: 3.0, 3: "-"}, 1)]
    full = [(100.0 + 10 * k, f"Bakiye {k}", {0: 1.0, 1: 2.0, 2: 3.0, 3: 4.0}, 1) for k in range(3)]
    lines, words, cells, y = _page([*rows, *full])
    assert G._lifted_dashes(lines, words, cells, 1, y) == [] and lines[2][0] == "Satır 0 10 3 -"
    lines, words, cells, y = _page([*rows, *full[:2]])  # two rows against six are no column of its own
    assert G._lifted_dashes(lines, words, cells, 1, y) == [2, 4, 6, 8, 10, 12]


def test_rates_of_interest_are_no_amounts():
    """ALNTF 2023Q1: the prior rates of interest were stored as the fair values of the same balance sheet names."""
    pairs = [(0, 0), (1, 1), (2, 2)]
    assert N._in_percent([dict(cells=[None, 5.08, 0.0]), dict(cells=[6.81, 9.0, 17.33]), dict(cells=[0.56, 2.05, 17.57])], pairs)
    assert not N._in_percent([dict(cells=[2467.0, 31.0]), dict(cells=[12.0, 9.0]), dict(cells=[0.0, None])], pairs)  # small amounts of a small bank
    assert not N._in_percent([dict(cells=None), dict(cells=[0.0, 0.0]), dict(cells=[None, 1.5])], pairs)
    codes = [dict(cells=[1.1 + k if k < 2 else None, 0.0, 0.0, 0.0]) for k in range(6)]
    assert not N._in_percent(codes, [(k, k) for k in range(6)])  # "1.1." and "2.1." beside dashes (HAYATK)


def test_gayri_nakdi_is_one_word_of_the_title():
    table_71 = next(t for t in N.load_catalogue() if t["id"] == "form-71")
    weights = N.idf(N.load_catalogue())
    title = "I ve II’nci grupta sınıflandırılan {} kredilere ilişkin bilgiler"
    assert N.hscore(table_71, title.format("gayri nakdi"), weights) == N.hscore(table_71, title.format("gayrinakdi"), weights) > 0.6


def test_the_period_and_the_sum_printed_over_the_first_two_stages():
    """BURGAN, KLNMA: "Genel Karşılıklar" stands over the two and is their sum; with two columns only a date may tell the period."""
    rows = [(9.0, "Genel Karşılıklar", {0: 11.0, 1: 21.0}, None), (10.0, STAGES[0], {0: 11.0, 1: "-"}, None), (20.0, STAGES[1], {0: "-", 1: 21.0}, None)]
    blocks, staged, found = _staged(rows)
    assert list(found) == ["Genel Karşılıklar", *STAGES] and blocks[0][1:] == (4, 6, 2)
    for over, period in (("31.12.2024 Standart Nitelikli Yakın İzlemedeki", "onceki"), ("Krediler", None)):
        lines, words, cells, _ = _page([(1.0, over, {}, None), *OVER_THE_STAGES[1:], *rows[1:]])
        said = list(G._by_stage(lines, words, 1, cells, [], (2025, 12))[1].values())
        assert said == [period]
    heads = {1: dict(cols={}, period=None, text="")}
    G._stage_columns(heads, 2, "onceki")
    assert heads[1]["period"] == "onceki" and [c["class"] for c in heads[1]["cols"].values()] == ["Standart Nitelikli Krediler", "Yakın İzlemedeki Krediler"]
    G._stage_columns(heads, 2, None)
    assert heads[1]["period"] == "cari"
    G._stage_columns(heads, 4, "onceki")
    assert heads[1]["period"] is None and [c["period"] for c in heads[1]["cols"].values()] == ["cari", "cari", "onceki", "onceki"]
    assert N.trim([0, 1], [[5.0, 0.0], [0.0, 0.0]], 2, heads[1]) == [0, 1]  # a column of dashes is a column here (TAKAS)


def test_an_empty_row_is_no_part_of_the_next_main_row():
    """ZIRAATK 2020: "23.3 Ertelenmiş Vergi Gelir Etkisi (-)" without a figure hid the name of "XXIV. …" under it."""
    empty, main = "23.3 Ertelenmiş Vergi Gelir Etkisi (-)", "XXIV. DURDURULAN FAALİYETLER DÖNEM NET K/Z"
    lines, words, _, y = _page([(0.0, empty, {}, 1), (10.0, main, {0: "-", 1: "-"}, 1)])
    lines[2] = (*lines[2][:3], lines[1][3])  # the capture holds them for one row
    assert sorted(G._logical_rows(lines, words, 1, 1, 2, y).values()) == [[1], [2]]
    lines[1] = ("DURDURULAN FAALİYETLER VERGİ KARŞILIĞI", "DURDURULAN FAALİYETLER VERGİ KARŞILIĞI", *lines[1][2:])
    assert [*G._logical_rows(lines, words, 1, 1, 2, y).values()] == [[1, 2]]  # a name of two lines


def test_the_total_printed_as_one_word():
    rows = [dict(label=x, cells=[1.0], page=1, line=k) for k, x in enumerate(("PASİFTOPLAMI", "PASİF TOPLAMI", "Diğer"))]
    G._name_variants(rows)
    assert [r["label"] for r in rows] == ["PASİF TOPLAMI", "PASİF TOPLAMI", "Diğer"]


def test_participation_banks_receive_profit_shares_from_their_associates():
    """TFKB, EMLAK, VAKIFK: "alınan kar payları" is their name of the interest received; dividends are another note."""
    titled = lambda text: bool(N._ALSO_TITLED["form-75"].search(N.low(text)))  # noqa: E731
    assert titled("İştirak ve bağlı ortaklıklardan alınan kâr paylarına ilişkin bilgiler:")
    assert titled("d) İştirak ve Bağlı Ortaklıklardan Alınan Kar Payları")
    assert not titled("3. Temettü gelirlerine ilişkin açıklamalar") and not titled("Bankalardan alınan kâr payları")


def test_the_period_of_two_columns_is_the_last_one_named_above():
    """ENPARA: the rows end the loans of "Önceki Dönem:"; ATBANK: a title stands between the two; ALNTF: "3. Önceki dönem(*)"; QNBFB: the classes once."""
    rows, classes = [(10.0, STAGES[0], {0: 11.0, 1: "-"}, None), (20.0, STAGES[1], {0: "-", 1: 21.0}, None)], (5.0, "Standart Nitelikli Krediler Yakın İzlemedeki Krediler", {}, None)
    loans = [(1.0, "Önceki Dönem:", {}, None), (2.0, "Diğer", {0: 5.0, 1: 6.0}, None), (3.0, "Toplam", {0: 5.0, 1: 6.0}, None)]

    def periods(*page):
        lines, words, cells, _ = _page(list(page))
        return [*G._by_stage(lines, words, 1, cells, [], END)[1].values()]

    assert periods(*loans, classes, *rows) == ["onceki"]
    assert periods((0.5, "Cari Dönem Önceki Dönem", {}, None), *loans[1:], classes, *rows) == [None]
    assert periods(*loans, (4.0, "yeniden yapılandırılan kredilere ilişkin bilgiler", {}, None), classes, *rows) == [None]
    assert periods((4.0, "3. Önceki dönem(*)", {}, None), classes, *rows) == ["onceki"]
    again = [(at + 30, *row) for at, *row in rows]
    assert periods(classes, (6.0, "Cari Dönem", {}, None), *rows, (25.0, "Önceki Dönem", {}, None), *again) == ["cari", "onceki"]
    heads = {1: dict(cols={}, period=None, text="Önceki Dönem")}
    G._stage_columns(heads, 2, "onceki")
    assert N._is_titled("form-33-onceki", "", [], heads[1]["text"])


def test_the_marked_one_of_two_weights_of_fifty_is_the_secured_one():
    """FIBA 2020-2023: "50%  %50(*)", and under the table "(*) Gayrimenkul İpoteğiyle Teminatlandırılanlar"."""
    def weights(*names):
        cols = {k: G.attrs(n) for k, n in enumerate(names)}
        G._two_weights_of_fifty(cols)
        return [cols[k]["weight"] for k in cols]

    assert weights("%35(*)", "50%", "%50(*)", "75%") == ["35", "50", "50i", "75"]
    assert weights("50%", "%50", "75%") == ["50", "50", "75"]  # nothing tells them apart


def test_the_same_names_under_two_periods_split_in_the_middle():
    """FIBA 2020Q4: "Cari Dönem" and "Önceki Dönem" over four columns, the second name nearer to the second column than the first."""
    def periods(*names):
        cols = {k: G.attrs(n) for k, n in enumerate(names)}
        G._complete_periods(cols, list(cols))
        return [c["period"] for c in cols.values()]

    asked, weighted = "Risk tutarı (Kredi riski azaltımı teknikleri kullanımı sonrası)", "Risk ağırlıklı tutarlar"
    printed = (f"Cari Dönem {asked}", f"Önceki Dönem {weighted}", f"Önceki Dönem {asked}", f"Önceki Dönem {weighted}")
    assert periods(*printed) == ["cari", "cari", "onceki", "onceki"]
    assert periods("Cari Dönem Kredi değerleme ayarlamaları", *printed) == ["cari", "cari", "cari", "onceki", "onceki"]  # the numbers of the rows
    assert periods("Cari Dönem Alış", "Önceki Dönem Satış", "Önceki Dönem Vade", "Önceki Dönem Satış") == ["cari", "onceki", "onceki", "onceki"]


def test_a_guarantee_letter_in_one_currency_is_no_other_letter():
    """Rows 1649 and 1650 of `ek-508`, which few banks print, had taken the table of letters by kind (ALNTF 2020Q3)."""
    assert N._alike("TP Teminat Mektupları", "TL teminat mektupları") == 1.0
    assert N._alike("TP Teminat Mektupları", "YP teminat mektupları") == 0.0
    assert N._alike("YP Teminat Mektupları", "Avans teminat mektupları") == 0.0
    assert N._alike("TP Teminat Mektupları", "Teminat mektupları") == 0.0


def test_half_of_the_derivatives_is_neither_all_of_them_nor_another_row():
    """ISCTR prints "Türev Finansal Yükümlülüklerin Gerçeğe Uygun Değer Farkı Kar Zarara Yansıtılan Kısmı" in two notes of year end."""
    half = "Türev Finansal Yükümlülüklerin Gerçeğe Uygun Değer Farkı Kar Zarara Yansıtılan Kısmı"
    assert N.more_or_less("Gerçeğe Uygun Değer Farkı Kâr Zarara Yansıtılan Finansal Yükümlülükler", half)
    assert N.more_or_less("Türev Finansal Yükümlülükler", half)
    assert not N.more_or_less("Türev Finansal Yükümlülükler", "Türev Finansal Yükümlülükler")
    assert not N.more_or_less("Gerçeğe Uygun Değer Farkı Kâr Zarara Yansıtılan Finansal Yükümlülükler", "Gerçeğe uygun değer farkı kar zarara yansıtılan finansal yükümlülükler")


def test_a_title_may_shorten_counterparty_credit_risk():
    """TFKB 2025Q4: "Standart Yaklaşım- Risk Sınıfları ve Risk Ağırlıklarına Göre KKR" was too little of a title to be sure of its table."""
    form = {"heading": ["Standart yaklaşım - Risk sınıfları ve risk ağırlıklarına göre karşı taraf kredi riski"]}
    weights = N.idf([form, {"heading": ["Kaldıraç oranı"]}])
    assert N.hscore(form, "4.4. Standart Yaklaşım- Risk Sınıfları ve Risk Ağırlıklarına Göre KKR", weights) == 1.0


def test_a_row_joined_by_the_rules_does_not_end_the_table_found_under_it():
    """ALNTF 2020Q2: "Kanunun 50 ve 51 inci maddeleri … 1.833 1.396" over a name of three lines, whose first two went into the third."""
    page = [(10.0, "Aykırı olarak kullanılan krediler", {1: 1833.0, 2: 1396.0}, None), (20.0, "Kanunun 57 nci maddesinin birinci", {}, None), (30.0, "fıkrası", {1: "-", 2: "-"}, None)]
    lines, _, cells, y = _page([*page, (40.0, "Diğer hesaplar", {1: 5.0, 2: "-"}, None)])
    del lines[2]
    assert [b[1:] for b in G._unseen(dict(lines), 1, dict(cells), [], y)] == [(1, 4, 2)]
    del y[2]  # a line nobody knows of stood between them
    assert [b[1:] for b in G._unseen(dict(lines), 1, dict(cells), [], y)] == [(3, 4, 2)]


def test_the_number_beside_the_middle_of_a_name_stands_in_front_of_it():
    """DUNYAK 2023Q2: "Kiralama işlemlerinden IX. 5-II-5 yükümlülükler" was no row of the balance sheet."""
    printed = [(103, 143, "KİRALAMA"), (145, 204, "İŞLEMLERİNDEN"), (75, 84, "IX."), (269, 285, "5-II-5"), (103, 170, "YÜKÜMLÜLÜKLER")]
    assert " ".join(w[2] for w in G._number_in_front(printed)) == "IX. KİRALAMA İŞLEMLERİNDEN YÜKÜMLÜLÜKLER 5-II-5"
    plain = [(103, 143, "Uzun"), (145, 160, "bir"), (103, 130, "ad"), (135, 150, "2")]
    assert G._number_in_front(plain) == plain


def test_own_funds_pages_without_a_period_keep_the_order_of_their_columns():
    """KUVEYT 2021Q1: the second page has one figure more in the prior year's column, and that column was taken for the first."""
    def page(*rows):
        return {"page": 34, "block": G._UNFOUND, "n_cols": 2, "context": "", "edges": [440.0, 536.0], "headers": {1: {"cols": {}, "period": None}},
                "rows": [{"label": f"Satır {k}", "cells": list(r)} for k, r in enumerate(rows)]}

    grids = [page((2078038.0, 1851633.0), (0.0, 2592281.0))]
    G._own_funds_columns(grids)
    assert grids[0]["rows"][0]["cells"][:2] == [2078038.0, 1851633.0] and grids[0]["edges"][:2] == [440.0, 536.0]


def test_figures_of_one_numbered_name_a_little_under_it():
    """TSKB 2026Q3: "2.9 Diğer", four points lower "-18 -35", then "C. …": once on the page is enough where the name is numbered."""
    def page(name):
        rows = [(0.0, "2.8 Satılan Finansal", {1: 7.0, 2: 9.0}, 1), (12.0, name, {}, 1), (16.0, "", {1: -18.0, 2: -35.0}, 1), (28.0, "C. Finansman Faaliyetleri", {1: 1.0, 2: 2.0}, 1)]
        lines, words, cells, y = _page(rows)
        G._figures_under_names(lines, words, cells, 1, y)
        return lines

    assert sorted(page("2.9 Diğer")) == [1, 3, 4] and page("2.9 Diğer")[3][1] == "2.9 Diğer"
    assert sorted(page("Diğer kalemler")) == [1, 2, 3, 4]


def test_one_figure_halfway_between_the_two_lines_of_its_name():
    """AKTIF 2026Q2, cash flow: "2.6 Elden Çıkarılan … Finansal", "37.787" between the lines, "Varlıklar 32.855"."""
    def page(first, second="Varlıklar", middle=None):
        rows = [(0.0, "2.5 Satın Alınan Finansal", {1: 7.0, 2: 9.0}, 1), (12.0, first, {}, 1), (16.0, "", middle or {1: 37787.0}, 1), (20.0, second, {2: 32855.0}, 1), (32.0, "2.7 Başka", {1: 1.0, 2: 2.0}, 1)]
        lines, words, cells, y = _page(rows)
        G._figure_between_halves(lines, words, cells, 1, y)
        return lines, [c[3] for c in cells[1, 2]]

    lines, figures = page("2.6 Elden Çıkarılan Finansal")
    assert sorted(lines) == [1, 2, 5] and lines[2][1] == "2.6 Elden Çıkarılan Finansal Varlıklar" and figures == [37787.0, 32855.0]
    lines, _ = page("Gerçeğe Uygun Değer Farkı", "2.2.2 Gelirleri")  # the number beside the second line of the name
    assert lines[2][1] == "2.2.2 Gerçeğe Uygun Değer Farkı Gelirleri"
    assert len(page("Elden Çıkarılan Finansal")[0]) == 5  # without a number nothing says that the lines are one row
    assert len(page("2.6 Elden Çıkarılan Finansal", middle={2: 37787.0})[0]) == 5  # the column is taken


def test_a_figure_cut_in_two_by_its_narrow_column():
    """EXIM 2025Q2: "1.101.608.37" over "Toplam Varlıklar … 2" was read as 2, "(341.925.685" over ")" as no figure at all."""
    def page(top, rest):
        lines, words, cells, y = _page([(0.0, "Diğer", {1: 5.0, 2: 6.0}, 1), (10.0, "", {}, None), (19.0, "Toplam Varlıklar", {1: 7.0, 2: 2.0}, 1)])
        words[2], words[3][-1], cells[1, 3][-1] = [(260.0, 300.0, top)], (296.0, 300.0, rest), (2, 296.0, 300.0, 2.0)
        if rest == ")":
            del cells[1, 3][-1]
        lines[2], lines[3] = (top, "", None, None), (f"Toplam Varlıklar 7 {rest}", "Toplam Varlıklar", 1, None)
        G._broken_figures(lines, words, cells, 1, y)
        return lines, [c[3] for c in cells[1, 3]]

    lines, figures = page("1.101.608.37", "2")
    assert 2 not in lines and figures == [7.0, 1101608372.0] and lines[3][0] == "Toplam Varlıklar 7 1.101.608.372"
    assert page("(341.925.685", ")")[1] == [7.0, -341925685.0]
    assert 2 in page("1.101.608.372", "2")[0]  # a whole figure
    assert 2 in page("1.101.608.37", "24")[0]  # four digits after the dot


def test_a_row_under_its_own_number_is_the_row_of_that_number():
    """ALNTF: "1.3 Akreditifler III-a-2,i" between 1.2 and 1.4 was left out, its name too short beside the reference."""
    names = [f"1.{k} Gayrinakdi kalem {'abcdefghijklmnopq'[k] * 6}" for k in range(1, 17)]
    form = list(enumerate(names, 1))
    rows = [dict(label=n, cells=[1.0], grid=0) for n in names]
    rows[2]["label"] = "1.3 Gayrinakdi III-a-2,i"
    pairs = [(a, a) for a in range(16) if a != 2]
    assert N._by_code(form, rows, pairs) == [(a, a) for a in range(16)]
    rows[2]["label"] = "1.3 Taahhütler ve cayılabilir krediler bütünü"  # another name altogether
    assert N._by_code(form, rows, pairs) == pairs
    rows[2]["label"] = "1.3.1 Gayrinakdi III-a-2,i"  # a part of it
    assert N._by_code(form, rows, pairs) == pairs
    bare = [(n, name.split(" ", 1)[1]) for n, name in form]
    rows[2]["label"] = "1.3 Gayrinakdi III-a-2,i"
    assert N._by_code(bare, rows, pairs) == pairs
    assert [N._code_of(t) for t in ("1.3.Akreditifler", "XIV. Net", "III Dönem", "2025.12", "5.1 Diğer", "Diğer")] == ["1.3", "XIV", "III", None, "5.1", None]


def test_a_sentence_over_the_heading_is_no_row_of_the_own_funds():
    """ISCTR 2025Q4: "… standart oranı ise %16,04 seviyesindedir." hid the heading under it, and the prior year's column was lost."""
    lines = {0: ("standart oranı ise %16,04 seviyesindedir.",) * 2 + (None, None), 1: ("Cari Dönem Önceki Dönem", "Cari Dönem", None, None)}
    cells = {(1, 0): [(None, 438.0, 471.0, 16.04)]}
    for n in range(2, 9):
        lines[n] = (f"Katkı sermaye {n} 10 20", f"Katkı sermaye {n}", None, None)
        cells[1, n] = [(None, 450.0, 471.0, 10.0), (None, 514.0, 535.0, 20.0)]
    assert G._own_funds(lines, 1, cells, [], {n: 12.0 * n for n in lines}) == [(G._UNFOUND, 2, 8, 2)]
    lines[9], cells[1, 9] = ("Hisse senedi ihraç primleri - -", "Hisse senedi ihraç primleri", None, None), [(None, 466.0, 471.0, "-"), (None, 530.0, 535.0, "-")]
    assert G._own_funds(lines, 1, cells, [], {n: 12.0 * n for n in lines}) == [(G._UNFOUND, 2, 9, 2)]  # a row of dashes ends in no word


def test_the_period_of_an_own_funds_page_is_the_one_over_most_rows():
    """ZIRAAT 2022Q1: numbers in the sentences above the table had headings of their own, and the prior year's dashes came in its place."""
    row = lambda label, h, *cells: {"label": label, "cells": list(cells), "header": h}  # noqa: E731
    col = lambda text, period: {**G.attrs(text), "text": text, "period": period}  # noqa: E731
    names = [row(f"Katkı sermaye kurulca belirlenecek {k}", 2, 10.0 + k, 0.0) for k in range(8)]
    names[0]["label"] = "Bankanın tasfiyesi halinde alacak hakkı"
    now = {"page": 41, "block": 1, "n_cols": 2, "context": "", "edges": [470.0, 535.0], "rows": [row("tarihinden itibaren", 1, None, 252.0), *names],
           "headers": {1: {"cols": {0: col("Cari Dönem", "cari"), 1: col("Önceki Dönem", "onceki")}, "period": None},
                       2: {"cols": {0: col("Cari Dönem", "cari"), 1: col("1/1/2014 Öncesi", "cari")}, "period": None}}}
    then = {**now, "page": 42, "block": G._UNFOUND, "rows": [dict(r) for r in names],
            "headers": {2: {"cols": {0: col("Önceki Dönem", "onceki"), 1: col("1/1/2014 Öncesi", "onceki")}, "period": None}}}
    G._own_funds_columns([now, then])
    shown = [[(c["period"], r["cells"][j]) for j, c in sorted(g["headers"][r["header"]]["cols"].items()) if r["cells"][j]] for g in (now, then) for r in g["rows"][-1:]]
    assert shown == [[("cari", 17.0)], [("onceki", 17.0)]]


def test_a_page_without_the_amount_of_before_2014_has_no_column_of_the_other_period():
    """TEB 2020Q1: the second page of the current period has one column; the empty one beside it was read as the prior period's, whose pages then stayed out."""
    row = lambda k, *cells: {"label": f"Katkı sermaye kurulca belirlenecek {k}", "cells": list(cells), "header": 1}  # noqa: E731
    head = lambda *texts: {1: {"cols": {j: {**G.attrs(t), "text": t, "period": "cari"} for j, t in enumerate(texts)}, "period": None}}  # noqa: E731
    page = dict(block=G._UNFOUND, context="")
    one = {**page, "page": 33, "n_cols": 2, "edges": [470.0, 535.0], "headers": head("Cari Dönem", "1/1/2014 Öncesi"), "rows": [row(k, 10.0 + k, 0.0 if k else 5.0) for k in range(8)]}
    two = {**page, "page": 34, "n_cols": 1, "edges": [470.0], "headers": head("Cari Dönem"), "rows": [row(k, 20.0 + k) for k in range(8)]}
    G._own_funds_columns([one, two])
    assert [[c["period"] for _, c in sorted(g["headers"][1]["cols"].items())] for g in (one, two)] == [["cari", "2014"]] * 2


def test_the_end_of_a_name_and_the_next_title_on_one_line():
    """SKBNK 2023Q1: the available buffer, 7.04, was read as the figure of the title under it."""
    rows = [
        {"label": "Sermaye Koruma ve Döngüsel Sermaye Tamponlarına İlişkin Yönetmeliğin 4 üncü maddesinin birinci fıkrası", "cells": [None, 0.0]},
        {"label": "uyarınca hesaplanacak ilave çekirdek sermaye tutarının risk ağırlıklı varlıklar tutarına oranı (%) Uygulanacak İndirim Esaslarında Aşım", "cells": [7.04, 0.0]},
    ]
    G._own_funds_run_on(rows)
    assert [r["cells"] for r in rows] == [[7.04, 0.0], [None, 0.0]]
    assert rows[0]["label"].endswith("oranı (%)") and rows[1]["label"] == "Uygulanacak İndirim Esaslarında Aşım"


def test_other_currencies_over_a_column_of_dashes():
    """ALNTF: "Diğer YP" over narrow dashes, its "YP" went to "TL", and the interest rates by currency were kept apart in every report."""
    words = {1: [(304, 324, "Avro"), (349, 368, "ABD"), (370, 395, "Doları"), (413, 434, "Diğer"), (436.7, 448.7, "YP"), (490, 502, "TL")]}
    ext = {0: (317, 320), 1: (367, 384), 2: (433.6, 436.6), 3: (490, 511)}
    text = G._heading_text([1], words, ext, [0, 1, 2, 3])
    assert [" ".join(text[k]) for k in range(4)] == ["Avro", "ABD Doları", "Diğer YP", "TL"]


def test_undistributed_is_a_column_of_its_own():
    """ZIRAATK 2021Q4: "5 Yıl ve" over "Üzeri", two points before "Dağıtılamayan": both columns took the words of both."""
    words = {1: [(262, 265, "1"), (267, 278, "Aya"), (423, 426, "5"), (428, 437, "Yıl"), (438, 444, "ve"), (446, 487, "Dağıtılamayan")],
             2: [(260, 278, "Kadar"), (386, 394, "1-5"), (396, 404, "Yıl"), (429, 444, "Üzeri"), (482, 491, "(**)")]}
    ext = {0: (251, 277), 1: (377, 403), 2: (414, 444), 3: (464, 490)}
    text = G._heading_text([1, 2], words, ext, [0, 1, 2, 3])
    assert [" ".join(text[k]) for k in range(4)] == ["1 Aya Kadar", "1-5 Yıl", "5 Yıl ve Üzeri", "Dağıtılamayan (**)"]
