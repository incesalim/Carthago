"""TÜİK national-accounts parser: the revised-year marker must not drop a year."""

import pandas as pd
import pytest

from src.tuik import parser as P
from src.tuik.client import TuikClient


def _table(year_cell):
    # Shape of TÜİK's chain-volume table: name in col0, year in col1,
    # Q1-Q4 index in cols 2-5, a gap, then the y/y columns.
    nan = float("nan")
    return pd.DataFrame(
        [
            ["Hizmetler", 2025, 214.66, 209.35, 222.84, 248.84, nan, -1.41, 3.12, 2.53, 1.89],
            ["Services", year_cell, 220.54, 210.36, 227.67, nan, nan, 2.74, 0.48, 2.17, nan],
        ]
    )


def test_revised_year_marker_is_parsed():
    rows = P.parse_na_index(_table("2026(r)"), P.CONSUMPTION)
    got = {(r.period_date, r.value) for r in rows if r.period_date.startswith("2026")}
    assert got == {("2026-01-01", 220.54), ("2026-04-01", 210.36), ("2026-07-01", 227.67)}


def test_plain_year_still_parsed():
    rows = P.parse_na_index(_table("2026"), P.CONSUMPTION)
    assert sum(r.period_date.startswith("2026") for r in rows) == 3


def test_year_cell_variants():
    assert P._year("2026(r)") == 2026
    assert P._year(" 2026 (R) ") == 2026
    assert P._year(2026.0) == 2026
    assert P._year("Services") is None
    assert P._year("2026-01") is None
    assert P._year(True) is None


# --- foreign trade totals ---------------------------------------------------

def _trade(oct24_exports=30.0, unit="(Bin ABD $ -Thousand US $)", ytd="Ocak-Ekim/January-October"):
    """TÜİK's "Foreign trade by months and years", cut to what the parser reads."""
    nan = float("nan")
    names = zip(P._MONTHS_TR, P._MONTHS_EN)
    rows = [["Genel ticaret sistemine göre dış ticaret", nan, nan, nan, nan, nan],
            [nan, nan, nan, nan, nan, unit],
            [nan] * 6, [nan] * 6,
            [nan, 2024, 360.0, nan, nan, 600.0],
            [ytd, "2024 (r)", 300.0, nan, nan, 500.0],
            [nan, 2025, 310.0, nan, nan, 510.0]]
    for m, (tr, en) in enumerate(names, start=1):
        rows.append([f"{tr.capitalize()} - {en}", "2024 (r)",
                     oct24_exports if m == 10 else 30.0, nan, nan, 50.0])
        rows.append([nan, 2025, 31.0 if m <= 10 else nan, nan, nan, 51.0 if m <= 10 else nan])
    return pd.DataFrame(rows)


@pytest.fixture()
def no_history(tmp_path):
    path = tmp_path / "h.csv"
    path.write_text("year,month,exports,imports,bulletin\n", encoding="utf-8")
    return path


def test_foreign_trade_reads_months_and_skips_the_totals(no_history):
    rows = P.parse_foreign_trade(_trade(), no_history)
    got = {(r.code, r.period_date): r.value for r in rows}
    assert len(got) == 2 * 22  # 12 months of 2024, 10 of 2025, no unpublished months
    assert got[("TUIK.TRADE.EXPORTS", "2024-10-01")] == 30.0
    assert got[("TUIK.TRADE.IMPORTS", "2025-10-01")] == 51.0


def test_a_year_to_date_block_is_never_a_month(no_history):
    # "Ocak-Ekim" alone starts with a month name and a dash too.
    assert P.parse_foreign_trade(_trade(ytd="Ocak-Ekim"), no_history) \
        == P.parse_foreign_trade(_trade(), no_history)


def test_a_month_that_breaks_the_annual_total_is_refused(no_history):
    # What EVDS served for October 2024: the "other goods" figure as the total.
    with pytest.raises(ValueError, match="exports 2024"):
        P.parse_foreign_trade(_trade(oct24_exports=0.26), no_history)


def test_another_unit_is_refused(no_history):
    with pytest.raises(ValueError, match="USD thousand"):
        P.parse_foreign_trade(_trade(unit="(Milyon ABD $ -Million US $)"), no_history)


def test_committed_trade_history_is_complete_and_matches_the_report():
    rows = P.csv.DictReader(P.FOREIGN_TRADE_HISTORY.open(encoding="utf-8"))
    got = {(int(r["year"]), int(r["month"])): (float(r["exports"]), float(r["imports"])) for r in rows}
    assert sorted(got) == [(y, m) for y in range(2018, 2025) for m in range(1, 13)]
    # Albaraka's Q2-2022 report: 12-month exports 246.0, imports 322.6 (USD bn).
    window = [got[k] for k in sorted(got) if (2021, 7) <= k <= (2022, 6)]
    assert round(sum(v[0] for v in window) / 1e6, 1) == 246.0
    assert round(sum(v[1] for v in window) / 1e6, 1) == 322.6


class _Portal(TuikClient):
    """A theme tree whose press link is stale, as foreign trade's was."""
    def __init__(self):
        super().__init__()
        self._tree, self._press = [("x", "y")], [("Trade / Press Releases / T", "/en/press/1")]

    def _press_data(self, page):
        table = {"title": "Foreign trade by months and years"}
        return {"/en/press/1": {"lastPress": {"url": "/en/press/2"}, "tables": [{**table, "url": "/old"}]},
                "/en/press/2": {"tables": [{**table, "url": "/new"}]}}[page]


def test_a_stale_press_link_is_followed_to_the_current_bulletin():
    assert _Portal().find_press_url("Trade", "months and years") == "/new"
