"""One line of the headline feed (D1 `news_feed`, migration 0063)."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class FeedLine:
    source: str
    external_id: str
    published_at: str            # ISO-8601 UTC
    has_time: bool               # False = the source gives a date only
    outlet: str
    title: str
    url: str
    title_en: str | None = None
    bank_tickers: tuple[str, ...] = ()
