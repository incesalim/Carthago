"""fetch_series never asks for more days than EVDS will answer.

Regression: 3-year windows (1,096 days) against a 1,000-row cap that drops the
oldest rows left USD/TRY empty from 2021-01-01 to 2021-04-06.
"""

from __future__ import annotations

import pandas as pd
import pytest

from src.scrapers import evds_client

CAP = 1000


@pytest.fixture
def evds(monkeypatch):
    """An EVDS that carries every calendar day and keeps only the newest 1,000."""
    calls = []

    def fetch_one(code, s, e, frequency, aggregation):
        days = pd.date_range(pd.to_datetime(s, format="%d-%m-%Y"),
                             pd.to_datetime(e, format="%d-%m-%Y"))
        calls.append(len(days))
        return pd.DataFrame({"date": days[-CAP:], "value": 1.0})

    monkeypatch.setattr(evds_client, "API_KEY", "test")
    monkeypatch.setattr(evds_client, "_fetch_one", fetch_one)
    return calls


@pytest.mark.parametrize("end", ["31-12-2018", "17-09-2020", "18-09-2020", "19-09-2020", "29-12-2026"])
def test_every_day_of_the_window_comes_back(evds, end):
    df = evds_client.fetch_series("TP.DK.USD.A", "01-01-2018", end, cache=False)
    want = pd.date_range("2018-01-01", pd.to_datetime(end, format="%d-%m-%Y"))
    assert list(df["date"]) == list(want)
    assert max(evds) <= CAP


def test_a_monthly_series_keeps_its_three_year_windows(evds):
    evds_client.fetch_series("TP.X", "01-01-2018", "29-12-2026",
                             frequency=evds_client.FREQ_MONTHLY, cache=False)
    assert evds[:2] == [1096, 1096]
