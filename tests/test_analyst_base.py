"""The analyst's base: formulas, signs, missing figures, bridges and the second reader, on made-up reports."""

import json
import re
import sqlite3
from pathlib import Path

import pytest

from src.analyst.base import agenda, checks
from src.analyst.base.bridges import BRIDGES, explain
from src.analyst.base.evaluate import Missing, Scope, added_up, evaluate, run
from src.analyst.base.items import ITEMS, layout_problems, used_cells
from src.analyst.base.measures import AFFECTS, MEASURES
from src.analyst.base.peers import LARGE, LICENCE
from src.analyst.base.position import Positions
from src.analyst.base.read import PROVEN, READ, WRONG_COLUMN, Base, Figure, Report, ordinal
from src.analyst.base.repeated import repeated_tables
from src.analyst.base.store import write

REPO = Path(__file__).resolve().parents[1]
KIND = "unconsolidated"
INCOME = {  # a statement that adds up, per quarter
    "int_loans": 60, "int_reserves": 5, "int_banks": 4, "int_money_market": 3, "int_securities": 20, "int_leasing": 2, "int_other": 1, "int_income": 95,
    "int_expense": 55, "nii": 40, "fees_received": 15, "fees_paid": 5, "fees": 10, "dividends": 1, "trading_securities": 2, "trading_derivatives": -6, "trading_fx": 1,
    "trading": -3, "other_income": 4, "gross_operating": 52, "ecl": 8, "other_provision_cost": 1, "personnel": 9, "other_opex": 10, "operating_profit": 24,
    "merger_gain": 0, "associates": 1, "monetary": 0, "pre_tax": 25, "tax": 5, "net_continuing": 20, "net_discontinued": 0, "net_profit": 20,
}


def report(bank: str, period: str, grow: float = 1.0, costs: int = 1, **changes) -> Report:
    """Every cell holds something; the income statement adds up. `changes` are items, None takes them out."""
    r = Report((bank, period, KIND), "bin")
    for i, cell in enumerate(sorted(used_cells())):
        r.cells[cell] = (1000.0 + 7 * (i % 13) * grow, PROVEN, 1)
    q = int(period[-1])
    values = {k: v * grow * q * (costs if k in ("ecl", "other_provision_cost", "personnel", "other_opex") else 1) for k, v in INCOME.items()}
    values |= {"assets": 20000 * grow, "liabilities": 20000 * grow, "equity": 2000 * grow} | changes
    for key, value in values.items():
        route = ITEMS[key].routes[0]
        for j, cell in enumerate(route.cells):
            if value is None:
                r.cells.pop(cell)
            else:
                r.cells[cell] = (value if j == 0 else 0.0, PROVEN, 1)
        if value is not None:
            for other in ITEMS[key].routes[1:]:  # second tables agree
                for j, cell in enumerate(other.cells):
                    r.cells[cell] = (value if j == 0 else 0.0, PROVEN, 1)
        if route.quarter:
            for cell in (*route.quarter, *route.quarter_prior, *route.prior):
                r.cells.pop(cell, None)
            if value is not None and q > 1:
                r.cells[route.quarter[0]] = (value / q, PROVEN, 1)
    for item in ITEMS.values():  # comparatives would contradict the made-up growth
        for route in item.routes:
            for cell in set(route.prior) - used_now():
                r.cells.pop(cell, None)
    return r


def used_now() -> set:
    return {c for i in ITEMS.values() for route in i.routes for c in (*route.cells, *route.quarter)}


def base_of(*reports: Report) -> Base:
    return Base({r.filing: r for r in reports})


def year(bank="GARAN", start="2025Q3", n=6, **kw) -> list[Report]:
    first = ordinal(start)
    return [report(bank, f"{(first + i) // 4}Q{(first + i) % 4 + 1}", 1 + 0.05 * i, **kw) for i in range(n)]


def test_every_formula_uses_known_items_in_the_right_way():
    base, n = base_of(*year()), ordinal("2026Q4")
    for m in MEASURES.values():
        try:
            value = evaluate(m, Scope(base, ("GARAN", KIND), n))
        except Missing:
            continue
        assert value.verdict in (PROVEN, READ), m.key
        if m.group:
            run(m.group, Scope(base, ("GARAN", KIND), n))
    tags = {t for e in json.loads((REPO / "data/context/turkiye_baglam.json").read_text())["events"] for t in e.get("affects", [])}
    assert {t for ts in AFFECTS.values() for t in ts} <= tags


def test_quarter_and_four_quarters():
    base, unit, n = base_of(*year()), ("GARAN", KIND), ordinal("2026Q3")
    assert run("q(nii)", Scope(base, unit, n)).value == pytest.approx(40 * 1.2)  # as printed for the three months
    # this year so far, plus last year, less last year's same part
    assert run("ttm(nii)", Scope(base, unit, n)).value == pytest.approx(3 * 40 * 1.2 + 4 * 40 * 1.05 - 3 * 40)


def test_a_missing_figure_gives_no_ratio_and_is_never_zero():
    base = base_of(report("GARAN", "2026Q3", equity=None))
    with pytest.raises(Missing, match="Equity 2026Q3: not printed"):
        evaluate(MEASURES["leverage_times"], Scope(base, ("GARAN", KIND), ordinal("2026Q3")))


def test_a_doubtful_figure_is_not_used_and_an_unconfirmed_one_says_so():
    r = report("GARAN", "2026Q3")
    cell = ITEMS["equity"].routes[0].cells[0]
    r.cells[cell] = (r.cells[cell][0], "doubtful", 1)
    assert base_of(r).at(("GARAN", KIND), ordinal("2026Q3"), "equity") == "doubtful"
    r.cells[cell] = (r.cells[cell][0], "read", 1)
    assert evaluate(MEASURES["leverage_times"], Scope(base_of(r), ("GARAN", KIND), ordinal("2026Q3"))).verdict == READ


def test_costs_are_positive_whatever_sign_the_bank_prints():
    n = ordinal("2026Q3")
    for sign in (1, -1):
        base = base_of(report("GARAN", "2026Q3", costs=sign))
        assert base.at(("GARAN", KIND), n, "personnel").value == 27


def test_an_income_statement_that_does_not_add_up_yields_no_costs():
    base = base_of(report("GARAN", "2026Q3", personnel=5000))
    assert base.at(("GARAN", KIND), ordinal("2026Q3"), "personnel") == "the income statement does not add up"


def test_a_line_left_out_is_zero_only_where_the_total_leaves_nothing_for_it():
    sheet = {"loans": 100.0, "leasing": 10.0, "factoring": None, "sec_amortised": 50.0, "ecl_stock": 6.0}
    n, unit = ordinal("2026Q3"), ("GARAN", KIND)
    f = base_of(report("GARAN", "2026Q3", amortised_assets=154.0, **sheet)).at(unit, n, "factoring")
    assert (f.value, f.verdict) == (0.0, PROVEN) and "not printed" in f.note
    assert base_of(report("GARAN", "2026Q3", amortised_assets=5154.0, **sheet)).at(unit, n, "factoring") == "not printed"


def test_bridges_add_up():
    base, unit, n = base_of(*year()), ("GARAN", KIND), ordinal("2026Q4")
    for key in BRIDGES:
        for back in (1, 4):
            b = explain(base, unit, n, back, key)
            assert not isinstance(b, str), (key, back, b)
            assert sum(v for _, v in b.steps) + b.rest == pytest.approx(b.end - b.start)
    assert explain(base, unit, n, 4, "net_profit").rest == pytest.approx(0, abs=1e-6)


def topics_of(base):
    made = {(unit, n, key, back): b for unit, by in base.own.items() for n in by for key in BRIDGES for back in (1, 4) if not isinstance(b := explain(base, unit, n, back, key), str)}
    return agenda.build(base, made)[0]


def test_the_largest_effect_on_profit_leads_the_agenda():
    """Ten banks run alike; one of them loses most of its margin. That bank's first topic is the margin, the others have none."""
    def quarters(bank):
        for i, p in enumerate(("2025Q2", "2025Q3", "2025Q4", "2026Q1", "2026Q2", "2026Q3")):
            lost = 30 * int(p[-1]) if (bank, p) == ("GARAN", "2026Q3") else 0
            f = 1 + 0.05 * i
            base = {k: INCOME[k] * f * int(p[-1]) - lost for k in ("nii", "gross_operating", "operating_profit", "pre_tax", "net_continuing", "net_profit")}
            yield report(bank, p, f, int_expense=INCOME["int_expense"] * f * int(p[-1]) + lost, cet1_ratio=15.0, rwa=1e6, **base)
    topics = topics_of(base_of(*(r for b in sorted(LARGE) for r in quarters(b))))
    n = ordinal("2026Q3")
    first = topics["GARAN", KIND, n][0]
    assert (first.topic, first.must, first.place) == ("margin", True, 1)
    assert first.effect < -2 and "took" in first.reading and "the median bank" in first.reading
    assert not first.shared and not any(e.must for e in topics["AKBNK", KIND, n])


def test_margin_and_trading_result_that_offset_each_other_are_one_topic():
    """Swap cost moved from the trading result to the margin: no story by itself."""
    def quarters():
        for i, p in enumerate(("2025Q2", "2025Q3", "2025Q4", "2026Q1", "2026Q2", "2026Q3")):
            q, f = int(p[-1]), 1 + 0.05 * i
            moved = 20 * q if p == "2026Q3" else 0
            yield report("GARAN", p, f, cet1_ratio=15.0, rwa=1e6, nii=INCOME["nii"] * q * f - moved, int_expense=INCOME["int_expense"] * q * f + moved,
                         trading=INCOME["trading"] * q * f + moved, trading_derivatives=INCOME["trading_derivatives"] * q * f + moved)
    by = {e.topic: e for e in topics_of(base_of(*quarters()))["GARAN", KIND, ordinal("2026Q3")]}
    told = max(by["margin"], by["trading"], key=lambda e: e.score)
    assert abs(told.effect) < 0.5 and abs(told.gross) > 2 and "together" in told.reading
    assert min(by["margin"].score, by["trading"].score) < 0.1


def test_a_group_is_added_up_before_the_ratio_is_taken():
    reports = [report(b, "2026Q3", assets=a, liabilities=a, equity=e) for b, a, e in (("GARAN", 1000, 100), ("AKBNK", 3000, 100), ("TEB", 6000, 200))]
    base = base_of(*reports)
    scopes = [Scope(base, unit, ordinal("2026Q3")) for unit in base.own]
    value, banks = added_up(MEASURES["leverage_times"], scopes)
    assert (value.value, banks) == (25.0, 3)
    assert added_up(MEASURES["lcr"], scopes) is None  # a printed ratio has no sum


def test_a_move_most_banks_share_is_sector_wide():
    banks = sorted(LARGE)
    reports = [report(b, p, 1.1 if p == "2026Q3" else 1, assets=20000, liabilities=20000, equity=e) for i, b in enumerate(banks) for p, e in (("2026Q2", 2000), ("2026Q3", 2500 if i else 1900))]
    standings = Positions(base_of(*reports)).standings
    n = ordinal("2026Q3")
    shared, alone = (standings[KIND, "leverage_times", n, b] for b in (banks[1], banks[0]))
    assert shared.moves[1].kind == "sector_wide" and "a sector-wide move" in shared.reading and "it fell" in shared.reading
    assert alone.moves[1].kind == "mixed" and "it rose" in alone.reading
    assert alone.moves[1].unusual > shared.moves[1].unusual


def production() -> sqlite3.Connection:
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE bank_audit_capital (bank_ticker, period, kind, period_type, cet1_capital, total_rwa, cet1_ratio, tier1_ratio, capital_adequacy_ratio, total_buffer_requirement_ratio)")
    con.execute("CREATE TABLE bank_audit_liquidity (bank_ticker, period, kind, period_type, lcr_total, lcr_fc, nsfr, leverage_ratio)")
    con.execute("CREATE TABLE bank_audit_stages (bank_ticker, period, kind, period_type, stage1_amount, stage2_amount, stage3_amount, stage3_ecl)")
    con.execute("CREATE TABLE bank_audit_profit_loss (bank_ticker, period, kind, hierarchy, amount)")
    con.execute("CREATE TABLE bank_audit_balance_sheet (bank_ticker, period, kind, statement, amount_total)")
    return con


def test_the_second_reader_confirms_contradicts_and_settles():
    con = production()
    con.execute("INSERT INTO bank_audit_capital VALUES ('GARAN', '2026Q3', ?, 'current', 150, 1000, 15.0, 99.0, NULL, NULL)", (KIND,))
    base = base_of(report("GARAN", "2026Q3", cet1=150.0, rwa=1000.0, cet1_ratio=12.0, tier1_ratio=16.0))
    found = {c.name: c for c in checks.second_reader(base, con)}
    at = lambda k: base.at(("GARAN", KIND), ordinal("2026Q3"), k)  # noqa: E731
    assert at("cet1").verdict == PROVEN
    assert at("cet1_ratio").value == 15.0 and "misread" in at("cet1_ratio").source  # 150 over 1000 says which reading is right
    assert at("tier1_ratio").verdict == READ and "99.00" in at("tier1_ratio").note
    assert found["second reader, cet1_ratio"].good == 0


def test_a_capital_figure_the_dataset_withheld_comes_from_production_as_read_once():
    con = production()
    con.execute("INSERT INTO bank_audit_capital VALUES ('GARAN', '2026Q3', ?, 'current', 150, 1000, 15.0, 15.5, 18.0, NULL)", (KIND,))
    base = base_of(report("GARAN", "2026Q3", cet1_ratio=None))
    checks.second_reader(base, con)
    f = base.at(("GARAN", KIND), ordinal("2026Q3"), "cet1_ratio")
    assert (f.value, f.verdict) == (15.0, READ) and "production" in f.source


def test_a_level_that_leaves_for_one_quarter_is_marked():
    banks = sorted(LARGE)
    reports = [report(b, p, lcr=900.0 if (b, p) == ("GARAN", "2026Q2") else 150.0, hqla=150.0, net_outflows=100.0) for b in banks for p in ("2026Q1", "2026Q2", "2026Q3")]
    points = Positions(base_of(*reports)).points
    assert "came back" in points[KIND, "lcr", ordinal("2026Q2")]["GARAN"].note
    assert not points[KIND, "lcr", ordinal("2026Q3")]["GARAN"].note


def test_the_file_holds_what_the_tools_read(tmp_path):
    base = base_of(*year())
    counts = write(tmp_path / "base.db", base, Positions(base), [checks.closes(base)], "then")
    assert counts["base_measures"] == len(MEASURES) and counts["base_bridges"] == 6 * 2 * len(BRIDGES)
    con = sqlite3.connect(tmp_path / "base.db")
    value, inputs = con.execute("SELECT value, inputs FROM base_standings WHERE measure = 'leverage_times' AND period = '2026Q3'").fetchone()
    assert value == 10 and inputs == "stock:assets:0,stock:equity:0"


def test_items_stand_where_the_reader_puts_them():
    tables = json.loads((REPO / "src/audit_reports/note_table_catalogue.json").read_text(encoding="utf-8"))["tables"]
    labels = {(t["id"], r["no"]): r["label"] for t in tables for r in t["rows"]}
    if problems := [p for p in layout_problems(labels) if "found None" not in p]:
        pytest.fail("\n".join(problems))


def test_the_licence_classes_are_those_of_the_site():
    text = (REPO / "web/app/lib/bank_names.ts").read_text(encoding="utf-8")
    block = text[text.index("BANK_TYPE_BY_TICKER"):]
    block = re.sub(r"//.*", "", block[: block.index("};")])
    names = {"10003": "participation", "10004": "development and investment"}
    assert {b: names.get(c, "deposit") for b, c in re.findall(r'(\w+): "(1000\d)"', block)} == LICENCE




def test_a_statement_read_from_the_comparative_column_is_withheld():
    reports = year(n=6)  # 2025Q3 to 2026Q4
    by = {r.filing[1]: r for r in reports}
    for cell, value in by["2025Q3"].cells.items():
        if cell[0] == "stmt-income":
            by["2026Q3"].cells[cell] = value  # its sums still hold
    base = base_of(*reports)
    unit = ("GARAN", "unconsolidated")
    assert base.at(unit, ordinal("2026Q3"), "nii") == WRONG_COLUMN
    assert isinstance(base.at(unit, ordinal("2026Q2"), "nii"), Figure)
    assert isinstance(base.at(unit, ordinal("2026Q3"), "assets"), Figure)
    assert [c[1:3] for c in base.checks["column"] if c[-1]] == [(ordinal("2026Q3"), "stmt-income")]


def test_sealed_research_is_read_back_from_a_job_log(tmp_path, monkeypatch):
    """Packing and the log format; the encryption itself is openssl's (a test may not start a process)."""
    from types import SimpleNamespace

    from scripts.analyst import seal

    monkeypatch.setattr(seal.subprocess, "run", lambda args, input, **kw: SimpleNamespace(stdout=bytes(b ^ 90 for b in input)))
    (tmp_path / "in" / "run1").mkdir(parents=True)
    (tmp_path / "in" / "run1" / "findings.json").write_text("the margin fell", encoding="utf-8")
    text = seal.seal(tmp_path / "in")
    assert "margin" not in text
    log = "\n".join("2027-01-01T12:56:29.1234567Z " + line for line in ["other output", *text.splitlines(), "more"])
    assert seal.unseal(log, tmp_path / "key", tmp_path / "out") == 1
    assert (tmp_path / "out" / "run1" / "findings.json").read_text(encoding="utf-8") == "the margin fell"


def test_a_table_left_over_from_an_earlier_quarter_is_found():
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE report_tables (table_id, prior_of)")
    con.execute("CREATE TABLE report_filings (bank_ticker, period, kind, printed_unit)")
    con.execute("CREATE TABLE report_figures (bank_ticker, period, kind, table_id, row_no, column_no, amount_tl_thousand, printed_value, period_type)")
    for period, unit, factor in (("2026Q1", "bin", 1.0), ("2026Q2", "milyon", 1.0), ("2026Q3", "milyon", 1.1)):
        con.execute("INSERT INTO report_filings VALUES ('FIBA', ?, 'unconsolidated', ?)", (period, unit))
        for row in range(12):
            value = (1_000_000 + 12_345 * row) * factor  # thousand TL
            printed = value if unit == "bin" else round(value / 1000)
            con.execute("INSERT INTO report_figures VALUES ('FIBA', ?, 'unconsolidated', 'form-15', ?, 1, NULL, ?, NULL)", (period, row, printed))
    found = repeated_tables(con, ["form-15"])
    assert [(r.period, r.earlier, r.same, r.compared) for r in found] == [("2026Q2", "2026Q1", 12, 12)]  # the unit changed, the figures did not
