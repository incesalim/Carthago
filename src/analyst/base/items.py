"""The quantities the analyst works with, and the cells they stand in.

An item has one or more routes: cells of one table that are added up. The
routes of an item are the same quantity printed in different tables, so they
confirm each other. `prior` is the comparative printed beside or below it.
A row is named by its number and the start of its label; `layout_problems`
compares the two with the dataset, so a renumbered layout stops the build
instead of moving a figure.
"""

from __future__ import annotations

from dataclasses import dataclass, field

Cell = tuple[str, int, int]  # table, row, column


@dataclass(frozen=True)
class Route:
    cells: tuple[Cell, ...]
    prior: tuple[Cell, ...] = ()
    quarter: tuple[Cell, ...] = ()  # the three-month column of an interim income statement
    quarter_prior: tuple[Cell, ...] = ()


@dataclass(frozen=True)
class Item:
    key: str
    name: str
    flow: bool = False  # cumulative since 1 January in the report
    unit: str = "tl_thousand"  # or pct
    magnitude: bool = False  # printed with or without a minus sign; only its size is meant
    routes: tuple[Route, ...] = field(default_factory=tuple)


ITEMS: dict[str, Item] = {}
LABELS: dict[tuple[str, int], str] = {}


def _add(key, name, *routes, **kw):
    if key in ITEMS:
        raise ValueError(key)
    ITEMS[key] = Item(key, name, routes=tuple(routes), **kw)


def _row(table: str, row: int, label: str) -> int:
    LABELS[table, row] = label
    return row


def _r(table, rows, cols, prior_cols=(), prior_table=None, prior_rows=None):
    """Cells of `rows` x `cols`; the comparative in other columns, rows or another table."""
    cells = tuple((table, r, c) for r in rows for c in cols)
    pc = prior_cols or (cols if prior_table or prior_rows else ())
    prior = tuple((prior_table or table, r, c) for r in (prior_rows or rows) for c in pc)
    return Route(cells, prior)


# ------------------------------------------------------------ balance sheet
def _sheet(table: str, key: str, name: str, row: int, label: str, currencies: bool = False, extra=(), magnitude=False):
    _row(table, row, label)
    _add(key, name, _r(table, [row], [4], [7]), *extra, magnitude=magnitude)
    if currencies:
        _add(f"{key}_tl", f"{name}, TL", _r(table, [row], [2], [5]))
        _add(f"{key}_fc", f"{name}, foreign currency", _r(table, [row], [3], [6]))


A, L = "stmt-assets", "stmt-liabilities"
_sheet(A, "assets", "Total assets", 56, "VARLIKLAR TOPLAMI", True,
       [_r("form-19", [_row("form-19", 472, "Toplam Varlıklar")], [8])])
_sheet(A, "cash_cb", "Cash and central bank", 9, "1.1.1.Nakit Değerler")
_sheet(A, "banks", "Banks", 10, "1.1.2.Bankalar")
_sheet(A, "money_market", "Money market placements", 11, "1.1.3.Para Piyasalarından")
_sheet(A, "sec_fvtpl", "Securities at fair value through profit or loss", 13, "1.2.Gerçeğe Uygun")
_sheet(A, "sec_fvoci", "Securities at fair value through OCI", 17, "1.3.Gerçeğe Uygun", True)
_sheet(A, "derivative_assets", "Derivative assets", 21, "1.4.Türev")
_sheet(A, "loans", "Loans, gross", 25, "2.1.Krediler", True)
_sheet(A, "leasing", "Lease receivables", 26, "2.2.Kiralama")
_sheet(A, "factoring", "Factoring receivables", 27, "2.3.Faktoring")
_sheet(A, "sec_amortised", "Securities at amortised cost", 28, "2.4.İtfa Edilmiş", True)
_sheet(A, "ecl_stock", "Expected loss allowances on amortised-cost assets", 31, "2.5.Beklenen Zarar", magnitude=True)
_sheet(A, "amortised_assets", "Financial assets at amortised cost, net of allowances", 24, "II. İTFA EDİLMİŞ")
_sheet(A, "subsidiaries", "Equity investments", 37, "IV. ORTAKLIK")
_sheet(A, "intangibles", "Intangible assets", 48, "VI. MADDİ OLMAYAN")
_sheet(A, "funds_and_projects", "Other assets at fair value through profit or loss (funds, property projects, partnerships)", 16, "1.2.3.Diğer")
_sheet(A, "deferred_tax", "Deferred tax asset", 53, "IX. ERTELENMİŞ")
_sheet(L, "deposits", "Deposits (participation banks: funds collected)", 7, "I. MEVDUAT", True, [
    _r("form-56", [_row("form-56", 20, "Toplam")], [9], [9], "form-57", [_row("form-57", 37, "Toplam")]),
    _r("ek-10", [_row("ek-10", 43, "Toplam (I+II")], [9], [9], "ek-10-onceki"),
])
_sheet(L, "borrowings", "Loans received", 8, "II. ALINAN", True)
_sheet(L, "money_market_debt", "Money market debt", 9, "III. PARA", True)
_sheet(L, "issued", "Securities issued", 10, "IV. İHRAÇ", True)
_sheet(L, "subordinated", "Subordinated debt", 34, "XIV. SERMAYE")
_sheet(L, "provisions", "Provisions", 23, "X. KARŞILIKLAR")
_sheet(L, "other_provisions", "Other provisions (free provisions stand here)", 28, "10.5.Diğer")
_sheet(L, "equity", "Equity", 38, "XVI. ÖZKAYNAKLAR")
_sheet(L, "paid_in_capital", "Paid-in capital", 39, "16.1.Ödenmiş")
_sheet(L, "liabilities", "Total liabilities and equity", 55, "YÜKÜMLÜLÜKLER TOPLAMI")


# --------------------------------------------------------- income statement
def _income(key, name, row, label, *extra, magnitude=False):
    t = "stmt-income"
    _row(t, row, label)
    first = Route(((t, row, 2),), ((t, row, 3),), ((t, row, 4),), ((t, row, 5),))
    _add(key, name, first, *extra, flow=True, magnitude=magnitude)


_income("int_income", "Interest (profit share) income", 6, "I. FAİZ GELİRLERİ", magnitude=True)
_income("int_loans", "Interest on loans", 7, "1.1.Kredilerden",
        _r("form-72", [_row("form-72", 1011, "Toplam")], [1, 2], [3, 4]), magnitude=True)
_income("int_reserves", "Interest on required reserves", 8, "1.2.Zorunlu", magnitude=True)
_income("int_banks", "Interest from banks", 9, "1.3.Bankalardan", magnitude=True)
_income("int_money_market", "Interest from money markets", 10, "1.4.Para", magnitude=True)
_income("int_securities", "Interest on securities", 11, "1.5.Menkul",
        _r("form-74", [_row("form-74", 30, "Toplam")], [1, 2], [3, 4]), magnitude=True)
_income("int_leasing", "Lease interest income", 15, "1.6.Finansal", magnitude=True)
_income("int_other", "Other interest income", 16, "1.7.Diğer", magnitude=True)
_income("int_expense", "Interest (profit share) expense", 17, "II. FAİZ GİDERLERİ", magnitude=True)
_income("int_deposits", "Interest on deposits", 18, "2.1.Mevduata",
        _r("form-79", [_row("form-79", 78, "Genel Toplam")], [8], [8], "form-79-onceki"),
        _r("ek-227", [_row("ek-227", 13, "Genel toplam")], [8], [8], "ek-227-onceki"), magnitude=True)
_income("int_borrowings", "Interest on loans received", 19, "2.2.Kullanılan",
        _r("form-76", [_row("form-76", 47, "Toplam")], [1, 2], [3, 4]), magnitude=True)
_income("int_money_market_debt", "Interest on money market debt", 20, "2.3.Para", magnitude=True)
_income("int_issued", "Interest on securities issued", 21, "2.4.İhraç", magnitude=True)
_income("nii", "Net interest (profit share) income", 24, "III. NET FAİZ")
_income("fees", "Net fees and commissions", 25, "IV. NET ÜCRET")
_income("fees_received", "Fees and commissions received", 26, "4.1.Alınan", magnitude=True)
_income("fees_paid", "Fees and commissions paid", 29, "4.2.Verilen", magnitude=True)
_income("dividends", "Dividend income", 32, "V. TEMETTÜ")
_income("trading", "Trading profit or loss, net", 33, "VI. TİCARİ",
        _r("form-81", [_row("form-81", 1098, "Ticari Kâr/Zarar (Net)")], [1], [2]))
_income("trading_securities", "Capital market transactions, net", 34, "6.1.Sermaye")
_income("trading_derivatives", "Derivative transactions, net", 35, "6.2.Türev")
_income("trading_fx", "Foreign exchange, net", 36, "6.3.Kambiyo")
_income("other_income", "Other operating income", 37, "VII. DİĞER")
_income("gross_operating", "Gross operating profit", 38, "VIII. FAALİYET")
# costs: a positive figure is a cost whatever sign the bank prints (see read.income_signs)
_income("ecl", "Expected loss provisions, charge", 39, "IX. BEKLENEN")
_income("other_provision_cost", "Other provisions, charge", 40, "X. DİĞER KARŞILIK")
_income("personnel", "Personnel cost", 42, "XI. PERSONEL")
_income("other_opex", "Other operating cost", 43, "XII. DİĞER")
_income("operating_profit", "Net operating profit", 44, "XIII. NET")
_income("merger_gain", "Gain from mergers", 45, "XVI. BİRLEŞME")
_income("associates", "Result of equity-accounted companies", 46, "XV. ÖZKAYNAK")
_income("monetary", "Net monetary position", 47, "XVI. NET PARASAL")
_income("pre_tax", "Profit before tax", 48, "XVII. SÜRDÜRÜLEN")
_income("tax", "Tax charge", 49, "XVIII. SÜRDÜRÜLEN")
_income("net_continuing", "Net profit of continuing operations", 53, "XIX. SÜRDÜRÜLEN")
_income("net_discontinued", "Net profit of discontinued operations", 67, "XXIV. DURDURULAN")
_income("net_profit", "Net profit", 68, "XXV. DÖNEM", _r("form-01", [_row("form-01", 6, "I. DÖNEM")], [1], [2]))


# ------------------------------------------------- flows from the footnotes
def _flow(key, name, *routes, magnitude=True):
    _add(key, name, *routes, flow=True, magnitude=magnitude)


_flow("int_loans_tl", "Interest on loans, TL", _r("form-72", [1011], [1], [3]))
_flow("int_loans_fc", "Interest on loans, foreign currency", _r("form-72", [1011], [2], [4]))
_flow("int_loans_npl", "Interest on non-performing loans", _r("form-72", [_row("form-72", 10, "Takipteki")], [1, 2], [3, 4]))
_flow("int_deposits_tl", "Interest on deposits, TL",
      _r("form-79", [_row("form-79", 71, "Toplam")], [8], [8], "form-79-onceki"),
      _r("ek-227", [_row("ek-227", 1013, "Toplam (Türk")], [8], [8], "ek-227-onceki"))
_flow("int_deposits_fc", "Interest on deposits, foreign currency",
      _r("form-79", [_row("form-79", 77, "Toplam")], [8], [8], "form-79-onceki"),
      _r("ek-227", [_row("ek-227", 12, "Toplam")], [8], [8], "ek-227-onceki"))
for n, (row, label) in {1: (106, "12 Aylık"), 2: (107, "Kredi Riskinde"), 3: (108, "Temerrüt")}.items():
    _flow(f"ecl_stage{n}", f"Expected loss charge, stage {n}", _r("form-82", [_row("form-82", row, label)], [1], [2]), magnitude=False)
_flow("oci", "Other comprehensive income", _r("form-01", [_row("form-01", 7, "II. DİĞER")], [1], [2]), magnitude=False)
_flow("oci_fvoci", "OCI from securities at fair value", _r("form-01", [_row("form-01", 16, "2.2.2.Gerçeğe")], [1], [2]), magnitude=False)

G = [1, 2, 3]  # groups III, IV and V of non-performing loans
for key, name, row, label in (
    ("npl_added", "New non-performing loans", 236, "Dönem İçinde İntikal"),
    ("npl_collected", "Collections from non-performing loans", 239, "Dönem İçinde Tahsilat"),
    ("npl_written_off", "Non-performing loans written off", 240, "Kayıttan"),
    ("npl_sold", "Non-performing loans sold", 241, "Satılan"),
):
    _flow(key, name, _r("form-42", [_row("form-42", row, label)], G, G, "form-42-onceki"))

# ---------------------------------------------------------------- cash flow
def _cash(key, name, row, label):
    _row("stmt-cash", row, label)
    _flow(key, name, _r("stmt-cash", [row], [2], [3]))


_cash("cash_interest_in", "Interest collected in cash", 9, "1.1.1.Alınan Faizler")
_cash("cash_interest_out", "Interest paid in cash", 10, "1.1.2.Ödenen Faizler")
_row("stmt-equity", 40, "V. Nakden")
_flow("capital_paid_in", "Capital paid in by the owners in cash", _r("stmt-equity", [40], [2, 3]))

# ------------------------------------------------------------ asset quality
_add("npl", "Non-performing loans, gross",
     _r("form-42", [_row("form-42", 246, "Dönem Sonu")], G, G, "form-42-onceki"),
     _r("ek-554", [_row("ek-554", 0, "1 Krediler")], [1], [1], "ek-554-onceki"))
_add("npl_opening", "Non-performing loans at the start of the year", _r("form-42", [_row("form-42", 235, "Önceki Dönem")], G, G, "form-42-onceki"))
for n, g in ((1, "III"), (2, "IV"), (3, "V")):
    _add(f"npl_group{n + 2}", f"Non-performing loans, group {g}", _r("form-42", [246], [n], [n], "form-42-onceki"))
_add("npl_provisions", "Provisions for non-performing loans (stage 3)",
     _r("form-42", [_row("form-42", 247, "Karşılık")], G, G, "form-42-onceki"),
     _r("form-40", [_row("form-40", 216, "Toplam")], [1], [2]), magnitude=True)
_row("form-41", 226, "Yeniden Yapılandırılan"), _row("form-41", 229, "Yeniden Yapılandırılan")
_add("npl_restructured", "Non-performing loans that had been restructured", _r("form-41", [226], G, G, None, [229]))
_row("form-32", 98, "Toplam")
for key, name, cols in (
    ("loans_standard", "Standard loans (stage 1)", [1]),
    ("loans_watch", "Loans under close monitoring (stage 2)", [2, 3, 4]),
    ("loans_restructured", "Restructured loans under close monitoring", [3, 4]),
):
    _add(key, name, _r("form-32", [98], cols, cols, "form-32-onceki"))
for key, name, row, label in (
    ("card_loans", "Individual credit cards", 94, "Kredi Kartları"),
    ("export_loans", "Export loans", 90, "İhracat"),
    ("financial_sector_loans", "Loans to the financial sector", 92, "Mali Kesime"),
    ("consumer_loans", "Consumer loans", 93, "Tüketici"),
):
    c = [1, 2, 3, 4]
    _add(key, f"{name}, performing", _r("form-32", [_row("form-32", row, label)], c, c, "form-32-onceki"))
    _add(f"{key}_watch", f"{name} under close monitoring", _r("form-32", [row], [2, 3, 4], [2, 3, 4], "form-32-onceki"))
_add("loans_abroad", "Loans abroad", _r("form-38", [_row("form-38", 200, "Yurtdışı")], [1], [2]))
_add("housing_loans", "Housing loans, TL", _r("form-35", [_row("form-35", 116, "Konut")], [3], [3], "form-35-onceki"))
_add("general_purpose_loans", "General purpose loans, TL", _r("form-35", [_row("form-35", 118, "İhtiyaç")], [3], [3], "form-35-onceki"))
_add("overdrafts", "Individual overdrafts, TL", _r("form-35", [_row("form-35", 157, "Kredili")], [3], [3], "form-35-onceki"))
_add("instalment_commercial", "Instalment commercial loans and corporate cards", _r("form-36", [_row("form-36", 187, "Toplam")], [3], [3], "form-36-onceki"))

# Sectors, printed in the second and fourth quarter only.
SECTORS = {
    "agriculture": ("Agriculture", 213, 149, "Tarım"),
    "manufacturing": ("Manufacturing", 219, 155, "İmalat"),
    "energy": ("Electricity, gas, water", 220, 156, "Elektrik"),
    "construction": ("Construction", 221, 157, "İnşaat"),
    "trade": ("Wholesale and retail trade", 223, 159, "Toptan"),
    "tourism": ("Hotels and restaurants", 224, 160, "Otel"),
    "transport": ("Transport and communication", 225, 161, "Ulaştırma"),
    "real_estate": ("Real estate and leasing", 227, 163, "Gayrimenkul"),
}
for s, (name, r8, r5, label) in {**SECTORS, "all": ("All sectors", 232, 168, "Toplam")}.items():
    _row("form-08", r8, label), _row("form-05", r5, label)
    for key, what, col in (("stage2", "stage 2 loans", 1), ("stage3", "stage 3 loans", 2), ("ecl", "expected loss allowance", 4)):
        _add(f"sector_{s}_{key}", f"{name}: {what}", _r("form-08", [r8], [col], [col], "form-08-onceki"))
    _add(f"sector_{s}_exposure", f"{name}: risk exposure", _r("form-05", [r5], [20], [20], "form-05-onceki"))

# ------------------------------------------------------------------ funding
for key, name, c56, c10 in (
    ("deposits_demand", "Demand deposits", [1], [1]),
    ("deposits_to_1m", "Deposits up to one month (without demand)", [2, 3], [2]),
    ("deposits_1_3m", "Deposits of one to three months", [4], [3]),
    ("deposits_over_1y", "Deposits of one year and over", [7], [7]),
):
    _add(key, name, _r("form-56", [20], c56, c56, "form-57", [37]), _r("ek-10", [43], c10, c10, "ek-10-onceki"))
_add("deposits_gold", "Precious metal deposits",
     _r("form-56", [_row("form-56", 13, "Kıymetli")], [9], [9], "form-57", [_row("form-57", 30, "Kıymetli")]),
     _r("ek-10", [_row("ek-10", 36, "IX.Kıymetli")], [9], [9], "ek-10-onceki"))
_add("deposits_savings", "Savings deposits, TL", _r("form-56", [_row("form-56", 6, "Tasarruf")], [9], [9], "form-57", [_row("form-57", 23, "Tasarruf")]))
_add("deposits_commercial", "Commercial deposits, TL", _r("form-56", [_row("form-56", 11, "Tic.")], [9], [9], "form-57", [_row("form-57", 28, "Tic.")]))
_add("deposits_banks", "Interbank deposits", _r("form-56", [_row("form-56", 14, "Bankalar")], [9], [9], "form-57", [_row("form-57", 31, "Bankalar")]))
_row("form-58", 43, "Tasarruf Mevduatı"), _row("form-58", 44, "Tasarruf Mevduatı Niteliğini Haiz DTH")
_add("deposits_insured", "Household deposits under insurance", _r("form-58", [43, 44], [1], [2]))
_add("deposits_over_limit", "Household deposits above the insurance limit", _r("form-58", [43, 44], [3], [4]))

_row("form-62", 82, "Kısa"), _row("form-62", 84, "Toplam")
_add("borrowings_short", "Loans received, short term", _r("form-62", [82], [1, 2], [3, 4]))
_add("borrowings_note", "Loans received, all maturities (note)", _r("form-62", [84], [1, 2], [3, 4]))
_row("form-15", 400, "Gerçek kişi mevduat ve perakende mevduat"), _row("form-15", 403, "Gerçek kişi mevduat ve perakende mevduat dışında")
_add("retail_funding", "Deposits of households and small firms (quarter average)", _r("form-15", [400], [1]))
_add("wholesale_funding", "Unsecured funding from large customers and banks (quarter average)", _r("form-15", [403], [1]))

# --------------------------------------------------- liquidity and maturity
_add("lcr", "Liquidity coverage ratio", _r("form-16", [_row("form-16", 423, "LİKİDİTE")], [3]), unit="pct")
_add("lcr_fc", "Liquidity coverage ratio, foreign currency", _r("form-16", [423], [4]), unit="pct")
_add("hqla", "High quality liquid assets", _r("form-16", [_row("form-16", 421, "TOPLAM YÜKSEK")], [3]))
_add("net_outflows", "Net cash outflows", _r("form-16", [_row("form-16", 422, "TOPLAM NET")], [3]))
_add("nsfr", "Net stable funding ratio", _r("form-20", [_row("form-20", 543, "Net İstikrarlı")], [5]), unit="pct")
_add("stable_funding", "Available stable funding", _r("form-20", [_row("form-20", 522, "Mevcut")], [5]))
_add("stable_funding_needed", "Required stable funding", _r("form-20", [_row("form-20", 542, "Gerekli")], [5]))
_row("form-19", 484, "Likidite Açığı")
for n, name in ((1, "demand"), (2, "up to one month"), (3, "one to three months"), (4, "three to twelve months")):
    _add(f"liquidity_gap{n}", f"Liquidity gap, {name}", _r("form-19", [484], [n], [n], None, [_row("form-19", 495, "Likidite Açığı")]))
_row("form-11", 319, "Toplam Pozisyon")
for n, name in ((1, "up to one month"), (2, "one to three months"), (3, "three to twelve months")):
    _add(f"repricing_gap{n}", f"Repricing gap, {name}", _r("form-11", [319], [n], [n], "form-12", [_row("form-12", 349, "Toplam Pozisyon")]))
_row("form-10", 274, "Net Bilanço"), _row("form-10", 275, "Net Nazım"), _row("form-10", 283, "Net Bilanço"), _row("form-10", 284, "Net Nazım")
_add("fx_on_balance", "Net on-balance foreign currency position", _r("form-10", [274], [4], [4], None, [283]))
_add("fx_off_balance", "Net off-balance foreign currency position", _r("form-10", [275], [4], [4], None, [284]))
_add("held_to_maturity_book", "Amortised-cost securities, book value", _r("form-23", [_row("form-23", 636, "İtfa")], [1], [2]))
_add("held_to_maturity_fair", "Amortised-cost securities, fair value", _r("form-23", [636], [3], [4]))

# ------------------------------------------------------------------ capital
K = "form-03"
for key, name, row, label, unit in (
    ("cet1", "Common equity tier 1 capital", 42, "Çekirdek Sermaye Toplamı", "tl_thousand"),
    ("at1", "Additional tier 1 capital", 59, "İlave Ana Sermaye Toplamı", "tl_thousand"),
    ("tier2", "Tier 2 capital", 73, "Katkı Sermaye Toplamı", "tl_thousand"),
    ("own_funds", "Own funds", 84, "Toplam Özkaynak", "tl_thousand"),
    ("cet1_ratio", "CET1 ratio", 87, "Çekirdek Sermaye Yeterliliği", "pct"),
    ("tier1_ratio", "Tier 1 ratio", 88, "Ana Sermaye Yeterliliği", "pct"),
    ("car", "Capital adequacy ratio", 89, "Sermaye Yeterliliği", "pct"),
    ("buffer_requirement", "Combined buffer requirement", 91, "Toplam ilave", "pct"),
):
    _add(key, name, _r(K, [_row(K, row, label)], [1], [2]), unit=unit)
_add("rwa", "Risk-weighted assets", _r(K, [_row(K, 85, "Toplam Risk")], [1], [2]), _r("ek-14", [_row("ek-14", 24, "25 Toplam")], [1], [2]))
_add("rwa_credit", "Credit RWA with counterparty risk", _r("ek-14", [_row("ek-14", 0, "1 Kredi riski"), _row("ek-14", 3, "4 Karşı")], [1], [2]))
_add("rwa_market", "Market risk RWA", _r("ek-14", [_row("ek-14", 15, "16 Piyasa")], [1], [2]))
_add("rwa_operational", "Operational risk RWA", _r("ek-14", [_row("ek-14", 18, "19 Operasyonel")], [1], [2]))
_add("leverage_ratio", "Leverage ratio", _r("form-22", [_row("form-22", 623, "Kaldıraç")], [2], [1]), unit="pct")
_add("leverage_exposure", "Leverage exposure", _r("form-22", [_row("form-22", 621, "Toplam risk")], [2], [1]))

# ---------------------------------------------------- off balance, related
_add("guarantees", "Guarantees and non-cash loans", _r("form-00", [_row("form-00", 6, "I. GARANTİ")], [4], [7]),
     _r("form-69", [_row("form-69", 12, "Toplam")], [1], [2]))
_add("commitments", "Irrevocable commitments", _r("form-00", [_row("form-00", 26, "2.1.Cayılamaz")], [4], [7]))
_add("card_limits", "Undrawn card limits", _r("form-00", [_row("form-00", 35, "2.1.9.Kredi")], [4], [7]))
_add("forward_deals", "Commitments to buy or sell assets at a later date", _r("form-00", [_row("form-00", 27, "2.1.1.Vadeli")], [4], [7]))
_add("derivatives_notional", "Derivatives, notional", _r("form-00", [_row("form-00", 43, "III. TÜREV")], [4], [7]))
_add("related_loans", "Cash loans to the bank's own risk group", _r("form-85", [_row("form-85", 12, "Dönem Sonu")], [1, 3, 5]))
_add("related_guarantees", "Non-cash loans to the bank's own risk group", _r("form-85", [12], [2, 4, 6]))
_add("related_deposits", "Deposits of the bank's own risk group", _r("form-87", [_row("form-87", 31, "Dönem Sonu")], [1, 3, 5], [2, 4, 6]))

# The average rates a bank prints for its money items (participation banks print none).
for key, name, row, label in (("rate_loans", "Average rate on loans", 361, "Verilen"), ("rate_deposits", "Average rate on deposits", 365, "Diğer Mevduat")):
    _row("form-13", row, label)
    for cur, col in (("tl", 4), ("usd", 2), ("eur", 1)):
        _add(f"{key}_{cur}", f"{name}, {cur.upper()} (printed)", _r("form-13", [row], [col]), unit="pct")


def used_cells() -> set[Cell]:
    return {c for i in ITEMS.values() for r in i.routes for c in (*r.cells, *r.prior, *r.quarter, *r.quarter_prior)}


def layout_problems(labels: dict[tuple[str, int], str]) -> list[str]:
    """Rows whose label in the dataset is not the one an item expects."""
    return [
        f"{t} row {r}: expected '{want}', found {labels.get((t, r))!r}"
        for (t, r), want in sorted(LABELS.items())
        if not (labels.get((t, r)) or "").strip().startswith(want)
    ]
