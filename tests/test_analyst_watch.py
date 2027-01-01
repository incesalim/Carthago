"""The analyst's checklist: the questions hold together, and every kind of alarm fires when it should and only then."""

import sqlite3
from collections import defaultdict
from pathlib import Path

import pytest

from src.analyst.base.items import ITEMS
from src.analyst.base.measures import MEASURES
from src.analyst.base.peers import LICENCE
from src.analyst.base.read import ordinal
from src.analyst.watch.alarms import COMBINED, SERIOUS, URGENT, WATCHED, Scale, View, _rank, alarms, pct, sector, tr
from src.analyst.watch.market import GROUP, PRICES, SHARES, load, of
from src.analyst.watch.questions import CANNOT_SEE, NO_LIQUIDITY_FLOOR, QUESTIONS, READERS
from src.analyst.watch.trial import halves, more_bad_loans, turned_to_loss

NOW = ordinal("2026Q3")
DEPOSIT = [b for b, licence in LICENCE.items() if licence == "deposit"]


def world(**ratios):
    """Calm banks: every ratio named moves a little, differently at each bank, for five years."""
    series = defaultdict(lambda: defaultdict(dict))
    for key, level in ratios.items():
        for i, bank in enumerate(DEPOSIT):
            for back in range(20):
                series[key][bank][NOW - back] = level * (1 + 0.01 * ((i * 7 + back * 3) % 5 - 2))
    return series


def raised(series, bank="ODEA", n=NOW):
    return {(a.rule, a.measures[0]): a for a in alarms(series, bank, n, Scale(series))}


def test_every_question_has_a_source_readers_and_ratios_that_exist():
    known = set(MEASURES) | {f"share_{s}" for s in SHARES} | set(PRICES) | set(GROUP)
    used = [name for q in QUESTIONS for name in q.combined]
    assert len({q.key for q in QUESTIONS}) == len(QUESTIONS)
    assert sorted(used) == sorted(COMBINED)  # each rule is asked once
    for q in QUESTIONS:
        assert q.source and q.ask.endswith("?") and (q.watch or q.combined) and set(q.readers) <= set(READERS)
        for w in q.watch:
            assert w.measure in known, w.measure
            assert (w.level is None) == (not w.level_by)
            assert not w.twin or w.twin in known
    assert set(SHARES) <= set(ITEMS) and set(PRICES.values()) <= set(MEASURES) and set(NO_LIQUIDITY_FLOOR) <= set(LICENCE)
    assert {r for q in QUESTIONS for r in q.readers} == set(READERS)
    assert CANNOT_SEE


def test_a_calm_bank_raises_nothing():
    assert raised(world(leverage_ratio=7, car=17, lcr=150, stage2_ratio=8, npl_coverage=70, operating_result=25, roe=20)) == {}


def test_a_broken_legal_floor_is_urgent_and_a_near_one_is_not():
    series = world(leverage_ratio=7)
    series["leverage_ratio"]["ODEA"][NOW] = 2.77
    a = raised(series)["limit", "leverage_ratio"]
    assert a.weight == URGENT and "%2,77" in a.text and "%3,00" in a.text
    series["leverage_ratio"]["ODEA"][NOW] = 3.5
    assert raised(series)["near_limit", "leverage_ratio"].weight == SERIOUS  # near, and lower than a year ago


def test_the_target_of_the_supervisor_is_no_law():
    series = world(car=17)
    series["car"]["ODEA"][NOW] = 9.5
    assert raised(series)["limit", "car"].weight == SERIOUS


def test_banks_without_deposits_have_no_liquidity_floor():
    series = world(lcr=150)
    for back in range(20):
        series["lcr"]["TSKB"][NOW - back] = 60.0
        series["lcr"]["FIBA"][NOW - back] = 60.0
    assert raised(series, "TSKB") == {}
    assert ("limit", "lcr") in raised(series, "FIBA")


def test_a_slow_slide_is_seen_though_no_single_quarter_is():
    series = world(stage2_ratio=8)
    for back, v in enumerate((9.6, 9.2, 8.8, 8.4, 8.0)):
        series["stage2_ratio"]["ODEA"][NOW - back] = v
    a = raised(series)["build_up", "stage2_ratio"]
    assert "hemen her çeyrek" in a.text


def test_a_jump_is_seen_and_a_move_the_good_way_is_not():
    series = world(stage2_ratio=8)
    for back, v in enumerate((12.0, 8.0, 8.1, 8.2, 8.0)):
        series["stage2_ratio"]["ODEA"][NOW - back] = v
    series["stage2_ratio"]["FIBA"][NOW] = 4.0
    assert ("jump", "stage2_ratio") in raised(series)
    assert raised(series, "FIBA") == {}


def test_standing_still_while_others_improve_is_no_alarm():
    series = world(stage2_ratio=8)
    for bank in DEPOSIT:
        if bank != "ODEA":
            series["stage2_ratio"][bank][NOW] -= 2
    series["stage2_ratio"]["ODEA"][NOW] = series["stage2_ratio"]["ODEA"][NOW - 1] + 0.01
    assert raised(series) == {}


def test_a_move_most_banks_made_is_told_about_the_sector():
    series = world(cet1_ratio=12)
    for bank in DEPOSIT:
        for back in range(4):
            series["cet1_ratio"][bank][NOW - back] -= 0.6
    assert [x.measure for x in sector(series, NOW)] == ["cet1_ratio"]


def test_the_past_alone_sets_the_scale():
    """What is large at a quarter may not depend on that quarter or a later one."""
    series = world(stage2_ratio=8)
    before = Scale(series)
    w = next(w for q in QUESTIONS for w in q.watch if w.measure == "stage2_ratio")
    limit = before.limit(w, "ODEA", NOW - 1, 1)
    series["stage2_ratio"]["FIBA"][NOW - 1] = series["stage2_ratio"]["FIBA"][NOW] = 40.0
    assert Scale(series).limit(w, "ODEA", NOW - 1, 1) == limit


def test_profit_from_elsewhere_hides_a_loss_from_banking():
    series = world(operating_result=25, roe=20)
    series["operating_result"]["ODEA"][NOW], series["roe"]["ODEA"][NOW] = -3.0, 6.0
    found = raised(series)
    assert found["profit_made_elsewhere", "operating_result"].weight == URGENT
    assert ("limit", "operating_result") not in found  # told once


def test_capital_room_that_lasts_two_years_at_the_present_pace():
    def at(room, then):
        series = world(capital_headroom=6, growth_over_capital=10)
        series["capital_headroom"]["ODEA"][NOW], series["capital_headroom"]["ODEA"][NOW - 4] = room, then
        return COMBINED["growth_on_thin_capital"](View(series, "ODEA", NOW))
    assert at(1.0, 4.0)[0] == SERIOUS and at(3.0, 5.0)[0] == WATCHED
    assert at(5.0, 6.0) is None and at(-1.0, 2.0) is None  # far off; or broken already, which is a limit


@pytest.mark.parametrize(("share", "gap", "words", "weight"), [
    (1.5, 3.0, "payı fiyatla alıyor", WATCHED), (1.5, -3.0, "fiyat dışında", WATCHED),
    (0.5, 3.0, "yine de kaybediyor", SERIOUS), (0.5, -3.0, "pahalı mevduatı bırakıyor", WATCHED)])
def test_share_of_deposits_is_read_with_its_price(share, gap, words, weight):
    series = world()
    series[f"share_deposits_tl@{NOW}"]["ODEA"] = {NOW: share, NOW - 4: 1.0}
    series["price_deposits_tl"]["ODEA"] = {NOW: gap, NOW - 1: -gap}
    assert COMBINED["price_and_share_deposits"](View(series, "ODEA", NOW)) is None  # dear one quarter and cheap the next is no price policy
    series["price_deposits_tl"]["ODEA"][NOW - 1] = gap
    hit = COMBINED["price_and_share_deposits"](View(series, "ODEA", NOW))
    assert words in hit[3] and hit[0] == weight


def test_a_missing_figure_raises_nothing_and_is_no_zero():
    series = world(leverage_ratio=7)
    del series["leverage_ratio"]["ODEA"][NOW]
    assert raised(series) == {}


def test_numbers_are_written_as_a_turkish_reader_writes_them():
    assert (tr(1234.5), pct(-3.25, 2), pct(40, 0)) == ("1.234,5", "-%3,25", "%40")


def amounts(now: dict, before: dict | None = None, back: int = 1):
    """One bank's amounts, in billion TL, now and `back` quarters ago."""
    series = world()
    for when, values in ((NOW, now), (NOW - back, before or {})):
        for key, v in values.items():
            series[key]["ODEA"][when] = v
    return series


def rule(name: str, series):
    return COMBINED[name](View(series, "ODEA", NOW))


def test_among_the_worst_and_worse_than_a_year_ago():
    q, w = next((q, w) for q in QUESTIONS for w in q.watch if w.measure == "npl_coverage")
    series = world(npl_coverage=70)
    mine = series["npl_coverage"]["ODEA"]
    mine[NOW], mine[NOW - 4] = 40.0, 43.6
    a = _rank(q, w, "ODEA", series, NOW)
    assert a.rule == "rank" and a.weight == WATCHED and "tanesinden kötü" in a.text
    mine[NOW - 4] = 40.4  # as low a year ago: nothing new
    assert _rank(q, w, "ODEA", series, NOW) is None
    mine[NOW], mine[NOW - 4] = 72.0, 90.0  # worse than it was, and not among the worst
    assert _rank(q, w, "ODEA", series, NOW) is None


def test_far_from_every_other_bank_is_an_alarm_without_a_move():
    series = world(funds_and_projects_to_equity=2)
    for back in range(20):
        series["funds_and_projects_to_equity"]["ODEA"][NOW - back] = 70.0
    assert raised(series)["apart", "funds_and_projects_to_equity"].weight == WATCHED


@pytest.mark.parametrize("back, words", [(1, "bir çeyrekte"), (4, "geçen yılın aynı çeyreğine göre")])
def test_what_ate_the_gain_in_interest_income(back, words):
    before = {"q:nii": 10.0, "q:trading": -1.0, "q:ecl": 2.0, "q:operating_profit": 5.0}
    now = {"q:nii": 20.0, "q:trading": -9.0, "q:ecl": 3.5, "q:operating_profit": 5.5}
    text = rule("margin_gain_lost", amounts(now, before, back))[3]
    assert words in text and text.index("ticari zarar 8,0") < text.index("kredi karşılığı 1,5")
    assert rule("margin_gain_lost", amounts({**now, "q:operating_profit": 9.0}, before, back)) is None  # enough of it was kept


def test_profit_that_rests_on_income_that_may_not_come_back():
    assert "kalmazdı" in rule("profit_rests_on_other_income", amounts({"ytd:other_income": 4.0, "ytd:pre_tax": 3.7}))[3]
    assert rule("profit_rests_on_other_income", amounts({"ytd:other_income": 1.0, "ytd:pre_tax": 3.7})) is None
    assert rule("profit_rests_on_other_income", amounts({"ytd:pre_tax": 3.7})) is None  # not printed is not nought


def test_profit_made_by_tax_and_capital_put_in_by_the_owners():
    assert rule("profit_made_by_tax", amounts({"ytd:pre_tax": -0.5, "ytd:net_profit": 0.2}))[0] == SERIOUS
    assert rule("profit_made_by_tax", amounts({"ytd:pre_tax": 0.5, "ytd:net_profit": 0.2})) is None
    paid = {"ytd:capital_paid_in": 2.0, "end:cet1": 10.0, "end:rwa": 100.0, "cet1_ratio": 10.0}
    weight, _, _, text = rule("capital_from_owners", amounts(paid))
    assert weight == WATCHED and "%8,0" in text
    assert rule("capital_from_owners", amounts({**paid, "ytd:capital_paid_in": 0.1})) is None


def test_a_provision_buffer_that_was_used_up():
    series = amounts({"end:other_provisions": 1.0, "end:equity": 100.0})
    for back, v in enumerate((6.0, 9.0, 9.0), 1):
        series["end:other_provisions"]["ODEA"][NOW - back] = v
    assert "9,0 milyar TL" in rule("buffer_used_up", series)[3]


def test_a_table_printed_again_and_a_flow_that_shrank_are_said():
    assert "2025 3. çeyrek" in rule("table_not_renewed", amounts({"repeated:form-15": NOW - 4}))[3]
    assert rule("flow_restated", amounts({"ytd:npl_added": 3.0}, {"ytd:npl_added": 4.0}))[0] == WATCHED
    assert rule("flow_restated", amounts({"ytd:npl_added": 5.0}, {"ytd:npl_added": 4.0})) is None


def test_the_group_is_named_only_where_it_is_thinner_than_the_bank():
    series = world(capital_headroom=4, group_headroom=4)
    for bank in DEPOSIT:
        series["group_headroom"][bank] = dict(series["capital_headroom"][bank])
    series["group_headroom"]["ODEA"][NOW] = 0.4
    assert raised(series)["near_limit", "group_headroom"].weight == SERIOUS
    series["capital_headroom"]["ODEA"][NOW] = 0.4
    assert ("near_limit", "group_headroom") not in raised(series)


def base_file(path: Path) -> sqlite3.Connection:
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE base_standings (bank_ticker, period, kind, measure, value, note)")
    con.execute("CREATE TABLE base_repeated (bank_ticker, period, kind, table_id, earlier, same, compared)")
    con.execute("CREATE TABLE base_figures (bank_ticker, period, kind, item, amount, verdict, quarter_amount, quarter_verdict)")
    return con


def test_a_bank_that_did_not_report_moves_nobodys_share(tmp_path):
    con = base_file(tmp_path / "b.db")
    periods = ("2025Q3", "2025Q4", "2026Q1", "2026Q2", "2026Q3")
    rows = [(b, p, "unconsolidated", "loans_tl", 100.0, "proven", None, None) for b in DEPOSIT[:10] for p in periods if (b, p) != (DEPOSIT[0], "2026Q3")]
    con.executemany("INSERT INTO base_figures VALUES (?,?,?,?,?,?,?,?)", rows)
    at = of(load(con), "share_loans_tl", NOW)
    assert DEPOSIT[0] not in at
    assert at[DEPOSIT[1]][NOW] == pytest.approx(at[DEPOSIT[1]][NOW - 4]) == pytest.approx(100 / 9)


def test_capital_room_is_counted_with_the_buffer_every_bank_holds_where_none_is_printed(tmp_path):
    con = base_file(tmp_path / "b.db")
    con.executemany("INSERT INTO base_standings VALUES ('ODEA', '2026Q3', 'unconsolidated', ?, ?, '')", [("cet1_ratio", 8.44), ("tier1_ratio", 8.44), ("car", 9.53)])
    assert load(con)["capital_headroom"]["ODEA"][NOW] == pytest.approx(9.53 - 8 - 2.5)


def test_the_halves_share_no_bank():
    a, b = halves(LICENCE)
    assert not a & b and abs(len(a) - len(b)) <= 4


def test_trouble_is_read_from_what_came_after():
    series = world(npl_ratio_before_exits=3, operating_result=20)
    n = NOW - 4
    assert more_bad_loans(series, "ODEA", n) is False and turned_to_loss(series, "ODEA", n) is False
    series["npl_ratio_before_exits"]["ODEA"][NOW - 1] = 5.0
    series["operating_result"]["ODEA"][NOW] = -1.0
    assert more_bad_loans(series, "ODEA", n) is True and turned_to_loss(series, "ODEA", n) is True
    assert more_bad_loans(series, "ODEA", NOW - 3) is None  # a year has not passed
