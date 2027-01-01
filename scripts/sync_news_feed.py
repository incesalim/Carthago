"""Refresh the headline feed on /news: official sources, plus newspaper links.

Hourly on weekdays (refresh-news-feed.yml, started by the web Worker's cron
trigger because GitHub's own schedule runs hours late). Reads each source,
turns what passes its rules into one-line headlines and writes only new or
changed lines straight to D1. It never touches the pipeline snapshot.

Sources: KAP (every bank, plus other companies' debt trouble), TCMB's weekly
figures from EVDS, TCMB and BDDK announcements, Resmî Gazete banking acts, and
Bloomberg HT / Dünya / Anadolu Ajansı as headline + link, collected but not shown on the site.

A source that fails does not stop the others. `news_feed_sources` keeps the
count of failures in a row; the run that reaches the source's limit sends one
Telegram alert, and the run that recovers sends another.

  python scripts/sync_news_feed.py            # the hourly run
  python scripts/sync_news_feed.py --dry-run  # print the lines, write nothing
  python scripts/sync_news_feed.py --kap-days 30   # backfill
"""
from __future__ import annotations

import argparse
import re
import sys
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from notify import notify  # noqa: E402
from src.news.bank_tagger import match_banks  # noqa: E402
from src.news.feed import kap_rules, weekly_data  # noqa: E402
from src.news.feed.model import FeedLine  # noqa: E402
from src.news.feed.store import D1, SOURCE_SQL, UPSERT_SQL, line_params  # noqa: E402
from src.news.loader import NewsItem  # noqa: E402
from src.news.sources import bddk, kap, press, resmi_gazete, tcmb  # noqa: E402

ISTANBUL = timezone(timedelta(hours=3))
ANNOUNCEMENT_DAYS = 7      # how far back an announcement list is read
ALERT_AFTER = 6            # failures in a row: half a working day of hourly runs


@dataclass(frozen=True)
class Feed:
    key: str
    label: str
    read: Callable[[], tuple[list[FeedLine], int]]   # lines, items the source held
    alert_after: int = ALERT_AFTER


class SourceLate(RuntimeError):
    """The source answers but has not published everything that is due.

    Carries the lines it did publish: a missing securities table must not hold
    back the reserves figure."""

    def __init__(self, message: str, lines: list[FeedLine]) -> None:
        super().__init__(message)
        self.lines = lines


# BDDK announces each issue of its academic journal among its decisions.
_NOT_NEWS = re.compile(r"Dergisi")


def announcement_lines(items: list[NewsItem], outlet: str, now: datetime) -> list[FeedLine]:
    """Regulator announcements → lines. These sources print a date and no time.

    One dated today is placed at the moment we first saw it, so it enters the
    top of the feed; the stored time never changes afterwards (store.UPSERT_SQL
    leaves published_at alone). An older one goes to noon of its day.
    """
    today = now.astimezone(ISTANBUL).date()
    out = []
    for it in items:
        if _NOT_NEWS.search(it.title):
            continue
        day = datetime.fromisoformat(it.published_at).date()
        if not 0 <= (today - day).days <= ANNOUNCEMENT_DAYS:
            continue
        at = now if day == today else datetime(day.year, day.month, day.day, 9, tzinfo=timezone.utc)
        out.append(FeedLine(
            source=it.source, external_id=it.external_id,
            published_at=at.isoformat(timespec="seconds"), has_time=False, outlet=outlet,
            title=it.title, url=it.url, bank_tickers=tuple(sorted(match_banks(it.title)))))
    return out


def read_kap(days_back: int) -> tuple[list[FeedLine], int]:
    rows = kap.fetch_rows(days_back)
    return kap_rules.lines_from_rows(rows), len(rows)


def read_tcmb(now: datetime) -> tuple[list[FeedLine], int]:
    years = sorted({now.year, (now - timedelta(days=ANNOUNCEMENT_DAYS)).year})
    items = tcmb.fetch(years=years)
    return announcement_lines(items, "TCMB", now), len(items)


def read_bddk(now: datetime) -> tuple[list[FeedLine], int]:
    items = bddk.fetch(limit=60)
    return announcement_lines(items, "BDDK", now), len(items)


def read_gazette(now: datetime) -> tuple[list[FeedLine], int]:
    items, stats = resmi_gazete.fetch(days_back=2, today=now.astimezone(ISTANBUL).date())
    return announcement_lines(items, "Resmî Gazete", now), stats["acts"]


def read_weekly(now: datetime) -> tuple[list[FeedLine], int]:
    """TCMB's Thursday figures. Raises SourceLate an hour after they are due."""
    from src.scrapers import evds_client as evds   # needs pandas; the tests do not

    start = (now - timedelta(days=45)).date().isoformat()
    series, n = {}, 0
    for code in weekly_data.CODES:
        df = evds.fetch_series(code, start, now.date().isoformat(), evds.FREQ_WEEKLY, cache=False)
        rows = [weekly_data.Obs(d.date(), float(v))
                for d, v in zip(df["date"], df["value"]) if v == v]
        series[code] = sorted(rows, key=lambda o: o.day)
        n += len(rows)
    latest = min((s[-1].day for s in series.values() if s), default=None)
    due = weekly_data.expected_week(now)
    stamp = weekly_data.release_time(now) if latest == due else now.isoformat(timespec="seconds")
    lines = weekly_data.lines_from_series(series, stamp)
    if n and weekly_data.expected_week(now - timedelta(hours=1)) > (latest or due):
        raise SourceLate(f"{due} haftası bekleniyordu, EVDS'teki son hafta {latest}", lines)
    return lines, n


def build_feeds(now: datetime, kap_days: int, gazette_read_today: bool) -> list[Feed]:
    feeds = [
        Feed("kap", "KAP", lambda: read_kap(kap_days)),
        # Sooner than the rest, because these figures are the point of a Thursday.
        # Not at the second miss: some runners cannot reach any .gov.tr host (the
        # first real run, 2026-12-24) and the next hour's runner usually can.
        Feed("tcmb_data", "TCMB haftalık verisi", lambda: read_weekly(now), alert_after=4),
        Feed("tcmb", "TCMB duyuruları", lambda: read_tcmb(now)),
        Feed("bddk", "BDDK duyuruları", lambda: read_bddk(now)),
    ]
    # One issue a day, dozens of pages to read: once a day is enough, and the
    # two-day window picks up an extra issue printed later.
    if not gazette_read_today:
        feeds.append(Feed("resmigazete", "Resmî Gazete", lambda: read_gazette(now)))
    for f in press.feeds():
        feeds.append(Feed(f"press:{f['name']}", f["outlet"], lambda f=f: press.fetch_feed(f)))
    return feeds


def outcome(feed: Feed, before: dict | None, error: str | None, now: datetime) -> tuple[list, str | None]:
    """The feed's state row after this attempt, and the alert to send, if any."""
    prior = before or {}
    failures = int(prior.get("failures") or 0)
    stamp = now.isoformat(timespec="seconds")
    if error is None:
        alert = (f"✅ Haber akışı: {feed.label} yeniden okunuyor"
                 if failures >= feed.alert_after else None)
        return [feed.key, feed.label, stamp, stamp, 0, None], alert
    failures += 1
    alert = (f"⚠️ Haber akışı: {feed.label} {failures} kontroldür okunamıyor. {error}"
             if failures == feed.alert_after else None)
    return [feed.key, feed.label, stamp, prior.get("ok_at"), failures, error[:300]], alert


def kap_window(before: dict | None, now: datetime) -> int:
    """Days to read: two, or back to the last good read after an outage."""
    ok_at = (before or {}).get("ok_at")
    if not ok_at:
        return 7
    return max(2, min(14, (now - datetime.fromisoformat(ok_at)).days + 2))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="print the lines, write nothing")
    ap.add_argument("--kap-days", type=int, default=None, help="KAP look-back in days (backfill)")
    args = ap.parse_args()

    now = datetime.now(timezone.utc)
    d1 = D1()
    state = {} if args.dry_run else {r["feed"]: r for r in d1.query("SELECT * FROM news_feed_sources")}
    gazette_ok = (state.get("resmigazete") or {}).get("ok_at")
    gazette_today = bool(gazette_ok) and (
        datetime.fromisoformat(gazette_ok).astimezone(ISTANBUL).date() == now.astimezone(ISTANBUL).date())

    lines: list[FeedLine] = []
    states: list[list] = []
    alerts: list[str] = []
    failed = 0
    feeds = build_feeds(now, args.kap_days or kap_window(state.get("kap"), now), gazette_today)
    for feed in feeds:
        got: list[FeedLine] = []
        error = None
        try:
            got, held = feed.read()
            if not held:
                error = "kaynak boş yanıt verdi"
            print(f"[{feed.key}] {held} items, {len(got)} lines", flush=True)
        except SourceLate as e:
            got, error = e.lines, str(e)
        except Exception as e:  # noqa: BLE001 — one source must not stop the others
            error = f"{type(e).__name__}: {e}"
        if error:
            failed += 1
            print(f"[{feed.key}] FAILED: {error}", flush=True)
        lines += got
        row, alert = outcome(feed, state.get(feed.key), error, now)
        states.append(row)
        if alert:
            alerts.append(alert)

    if args.dry_run:
        for ln in sorted(lines, key=lambda x: x.published_at, reverse=True):
            print(f"{ln.published_at[:16]} {ln.outlet:14} {ln.title}  {','.join(ln.bank_tickers)}")
        print("\n== bank filings the KAP rules hide ==")
        for title, n in kap_rules.hidden_bank_filings(kap.fetch_rows(args.kap_days or 7)):
            print(f"{n:4d}  {title}")
        return 0

    written = d1.run_many(UPSERT_SQL, [line_params(ln) for ln in lines])
    written += d1.run_many(SOURCE_SQL, states)
    print(f"{len(lines)} lines read, {written} D1 rows written, {failed} of {len(feeds)} sources failed")
    for text in alerts:
        notify(text)
    # Every source down is our own fault (network, code), so the run goes red.
    return 1 if failed == len(feeds) else 0


if __name__ == "__main__":
    raise SystemExit(main())
