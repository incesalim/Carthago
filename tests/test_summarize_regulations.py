"""Feed window and empty-section fallback of scripts/summarize_regulations.py.

Both pinned to the failure of 2026-11-01 → 2026-12-13, when the weekly
briefing was rejected seven runs in a row: the fixed 330-day window aged out
ANO2025-59 (2 December 2025), and the empty-draft fallback kept re-publishing
four TL Deposit Share bullets that cited it.
"""

from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
for p in (REPO, REPO / "scripts"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from summarize_regulations import carry_over, feed_window_days  # noqa: E402

TODAY = datetime(2026, 12, 13, tzinfo=timezone.utc)


def test_window_reaches_back_to_the_baseline_year():
    days = feed_window_days(330, {"year": 2026}, today=TODAY)
    start = TODAY.toordinal() - days
    # 1 November 2025 is inside the window, so ANO2025-59 (2 December) is too.
    assert start < datetime(2025, 11, 1).toordinal() + 1
    assert days > 330


def test_window_never_shrinks_below_the_floor():
    assert feed_window_days(330, {"year": 2026}, today=datetime(2026, 1, 5, tzinfo=timezone.utc)) == 330
    assert feed_window_days(330, None, today=TODAY) == 330


TL_SHARE = [{"text": "The growth target for the share of Turkish lira deposits of legal persons is reintroduced.",
             "source_ids": ["tcmb:ANO2025-59"]}]
RR = [
    {"text": "RR ratios for precious metal deposit accounts are 30% for demand deposits and 26% for longer maturities.",
     "source_ids": ["tcmb:ANO2025-59"]},
    {"text": "RR ratios for FX deposits are 32% and 28%.", "source_ids": ["tcmb:ANO2099-01"]},
]
FEED = {"tcmb:ANO2025-59": {"id": "tcmb:ANO2025-59", "title": "Press Release on Macroprudential Framework",
                            "body": "| Precious metal deposit accounts | | |\n| - Demand | 28% | 30% |\n"
                                    "| - With longer maturities | 24-28% | 26% |"}}


def test_optional_section_is_never_carried_over():
    assert carry_over("Regulations for TL Deposit Share",
                      {"Regulations for TL Deposit Share": TL_SHARE}, FEED) == []


def test_carried_bullets_must_still_cite_something_in_the_feed():
    kept = carry_over("Regulations on RRs", {"Regulations on RRs": RR}, FEED)
    assert [b["text"] for b in kept] == [RR[0]["text"]]
