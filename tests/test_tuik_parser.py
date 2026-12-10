"""TÜİK national-accounts parser: the revised-year marker must not drop a year."""

import pandas as pd

from src.tuik import parser as P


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
