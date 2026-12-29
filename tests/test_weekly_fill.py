"""plan_fill — which calls close a hole in the weekly bulletin.

Regression: 2023-02-17 … 2023-04-28 held only the deposit items, and
2023-05-05 … 2023-07-28 only 50 of 124, while BDDK's API returns every week.
"""

from __future__ import annotations

from datetime import date, timedelta

import update_weekly  # on sys.path via pyproject pythonpath
from src.scrapers.weekly_api_scraper import BDDKWeeklyAPIScraper

START, END = date(2023, 2, 17), date(2023, 7, 28)


def _weeks(a: date, b: date):
    while a <= b:
        yield a.isoformat()
        a += timedelta(weeks=1)


def _db(tmp_path, rows):
    s = BDDKWeeklyAPIScraper(tmp_path / "t.db")
    s.open()
    s.conn.executemany(
        "INSERT INTO weekly_series (period_date, category, item_id, item_name, "
        "bank_type_code, currency, value) VALUES (?, ?, ?, 'x', '10003', 'FX', 1)", rows)
    return s


def test_only_the_series_and_windows_with_missing_weeks_are_fetched(tmp_path):
    rows = [(d, "mevduat", "4.0.1") for d in _weeks(START, date(2023, 8, 4))]
    # Loans come back on 5 May: only the April window misses them.
    rows += [(d, "krediler", "1.0.1") for d in _weeks(date(2023, 5, 5), date(2023, 8, 4))]
    # NPLs come back on 4 August: both windows.
    rows += [("2023-08-04", "takipteki_alacaklar", "2.0.1")]
    s = _db(tmp_path, rows)
    calls = update_weekly.plan_fill(s.conn, START, END)
    s.close()
    # 10003 (private deposit banks) is 10010 on the weekly API; FX is column 2.
    assert calls == [
        ("28.07.2023", "takipteki_alacaklar", "2.0.1", "10010", 2),
        ("28.04.2023", "krediler", "1.0.1", "10010", 2),
        ("28.04.2023", "takipteki_alacaklar", "2.0.1", "10010", 2),
    ]


def test_nothing_to_do_once_every_week_is_held(tmp_path):
    rows = [(d, "krediler", "1.0.1") for d in _weeks(START, date(2023, 8, 4))]
    s = _db(tmp_path, rows)
    assert update_weekly.plan_fill(s.conn, START, END) == []
    s.close()


def test_an_item_the_table_does_not_carry_afterwards_is_left_out(tmp_path):
    s = _db(tmp_path, [("2023-05-05", "krediler", "1.0.99"), ("2023-08-04", "krediler", "1.0.1")])
    assert {c[2] for c in update_weekly.plan_fill(s.conn, START, END)} == {"1.0.1"}
    s.close()
