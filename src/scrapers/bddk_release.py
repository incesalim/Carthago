"""Has BDDK published a bulletin newer than the one we hold?

The release hour is not announced and moves with holidays, so the watcher
(scripts/watch_bddk.py, every 15 minutes on weekdays) asks BDDK itself. One
request per bulletin while nothing is new. When a new period shows up, several
tables must all carry it before it counts as published: update_weekly.py and
update_monthly.py treat a period as done once any of it is stored, so a load
started on half a release would leave it half.
"""
from __future__ import annotations

import time
from datetime import date

import requests

from src.scrapers._http import bddk_verify
from src.scrapers.bddk_probe import MONTHLY_PROBE_URL
from src.scrapers.weekly_api_scraper import HEADERS, URL, parse_bddk_date, to_api_date

# Loans, NPL, securities, deposits, other balance sheet, custody, FX position;
# then loans and deposits of participation banks (weekly code 10004).
WEEKLY_CHECKS = [("1.0.1", "10001"), ("2.0.1", "10001"), ("3.0.1", "10001"), ("4.0.1", "10001"),
                 ("5.0.1", "10001"), ("7.0.1", "10001"), ("9.0.11", "10001"),
                 ("1.0.1", "10004"), ("4.0.1", "10004")]
# Balance sheet, income, loans, deposits, capital adequacy, ratios, foreign branches.
MONTHLY_TABLES = [1, 2, 3, 9, 12, 15, 17]


def _post(url: str, data: dict, tries: int = 3) -> dict:
    for attempt in range(tries):
        try:
            r = requests.post(url, headers=HEADERS, data=data, timeout=25, verify=bddk_verify())
            r.raise_for_status()
            return r.json()
        except (requests.RequestException, ValueError):
            if attempt == tries - 1:
                raise
            time.sleep(3 * (attempt + 1))
    raise AssertionError("unreachable")


def _latest_week(chart: str, bank: str, today: date, post) -> str | None:
    """The newest week a chart carries a figure for, as YYYY-MM-DD."""
    reply = post(URL, {"dil": "tr", "tarih": to_api_date(today), "id": chart, "parabirimi": "TRY",
                       "sutun": "3", "tarafKodu": bank, "gun": "90"})
    weeks = [parse_bddk_date(x).isoformat()
             for x, y in zip(reply.get("XEkseni") or [], reply.get("YEkseni") or []) if y is not None]
    return max(weeks, default=None)


def _month_has(table: int, year: int, month: int, post) -> bool:
    reply = post(MONTHLY_PROBE_URL, {"tabloNo": str(table), "yil": str(year), "ay": str(month),
                                     "paraBirimi": "TL", "taraf[0]": "10001"})
    return bool(((reply.get("Json") or {}).get("data") or {}).get("rows"))


def new_week(ours: str, today: date, post=_post) -> str | None:
    """The week BDDK has in full and we do not, or None."""
    first = _latest_week(*WEEKLY_CHECKS[0], today, post)
    if not first or first <= ours:
        return None
    late = [c for c in WEEKLY_CHECKS[1:] if (_latest_week(*c, today, post) or "") < first]
    if late:
        print(f"week {first}: not complete yet, missing in {late}")
        return None
    return first


def new_month(ours: str, today: date, post=_post) -> str | None:
    """The month after ours (YYYY-MM) if BDDK has it in full, or None."""
    year, month = (int(p) for p in ours.split("-"))
    year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    if (year, month) > (today.year, today.month) or not _month_has(MONTHLY_TABLES[0], year, month, post):
        return None
    late = [t for t in MONTHLY_TABLES[1:] if not _month_has(t, year, month, post)]
    if late:
        print(f"month {year}-{month:02d}: not complete yet, tables {late} are empty")
        return None
    return f"{year}-{month:02d}"
