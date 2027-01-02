"""Start the bulletin load as soon as BDDK publishes a new period.

Dispatched every 15 minutes on weekdays by the web Worker's cron trigger
(watch-bddk.yml). The Worker cannot ask BDDK itself: BDDK's incomplete
certificate chain makes a Worker's fetch fail with 526 (tried 2027-01-02).

  1. Read the newest week and month in D1 (two one-row reads, no writes).
  2. Ask BDDK whether it has a newer one, complete (src/scrapers/bddk_release.py).
  3. If so, wait five minutes and ask again: the answer must be the same.
  4. Dispatch refresh-bddk-bulletins.yml for that bulletin only, unless a run for
     the same period started in the last three hours, and send a Telegram line.

Usage:
  python scripts/watch_bddk.py
  python scripts/watch_bddk.py --dry-run [--have-week 2026-12-18] [--have-month 2026-10]
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

import requests  # noqa: E402
from notify import notify  # noqa: E402

from src.scrapers.bddk_release import new_month, new_week  # noqa: E402

LOAD = "refresh-bddk-bulletins.yml"
CONFIRM_SECONDS = 300
RETRY_AFTER = timedelta(hours=3)
TURKEY = timezone(timedelta(hours=3))
MONTHS = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül",
          "Ekim", "Kasım", "Aralık"]


def held() -> tuple[str, str]:
    """The newest week and month readers can see."""
    from src.news.feed.store import D1

    d1 = D1()
    week = d1.query("SELECT MAX(period_date) AS w FROM weekly_series")[0]["w"]
    m = d1.query("SELECT year, month FROM balance_sheet ORDER BY year DESC, month DESC LIMIT 1")[0]
    return str(week)[:10], f"{m['year']}-{m['month']:02d}"


def releases(week: str, month: str) -> dict[str, str]:
    today = datetime.now(TURKEY).date()
    found = {"weekly": new_week(week, today), "monthly": new_month(month, today)}
    return {k: v for k, v in found.items() if v}


def github(path: str, body: dict | None = None) -> dict:
    req = urllib.request.Request(
        f"https://api.github.com/repos/{os.environ['GITHUB_REPOSITORY']}/actions/workflows/{LOAD}/{path}",
        data=json.dumps(body).encode() if body else None,
        headers={"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}",
                 "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        raw = r.read()
    return json.loads(raw) if raw else {}


def already_started(runs: list[dict], release: str, now: datetime) -> bool:
    """A run for this release that began in the last three hours. Its title
    carries the release (run-name in the workflow). Older ones do not count, so
    a load that failed is tried again, but not every 15 minutes."""
    return any(r["display_title"].endswith(release)
               and now - datetime.fromisoformat(r["created_at"]) < RETRY_AFTER for r in runs)


def message(kind: str, period: str) -> str:
    if kind == "weekly":
        d = date.fromisoformat(period)
        what = f"haftalık bülten, {d.day} {MONTHS[d.month - 1]} {d.year} haftası"
    else:
        year, month = period.split("-")
        what = f"aylık bülten, {MONTHS[int(month) - 1]} {year}"
    return f"📊 BDDK yayımladı: {what}. Yükleme başladı."


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true", help="start nothing, send nothing, do not wait")
    ap.add_argument("--have-week", help="pretend this is our newest week (dry run only)")
    ap.add_argument("--have-month", help="pretend this is our newest month (dry run only)")
    args = ap.parse_args()
    if (args.have_week or args.have_month) and not args.dry_run:
        ap.error("--have-week and --have-month need --dry-run")

    week, month = held() if not (args.have_week and args.have_month) else ("", "")
    week, month = args.have_week or week, args.have_month or month
    print(f"ours: week {week}, month {month}")
    try:
        found = releases(week, month)
        if found and not args.dry_run:
            print(f"new: {found}; asking again in {CONFIRM_SECONDS} s")
            time.sleep(CONFIRM_SECONDS)
            again = releases(week, month)
            found = {k: v for k, v in found.items() if again.get(k) == v}
    except requests.RequestException as e:
        # BDDK is down or slow. The next check is 15 minutes away and the
        # scheduled loads stand behind it, so this is no failure of ours.
        print(f"::warning::BDDK did not answer: {e}")
        return 0
    if not found:
        print("nothing new to load")
        return 0

    for kind, period in found.items():
        release = f"{kind} {period}"
        if args.dry_run:
            print(f"would start: {release} | {message(kind, period)}")
            continue
        if already_started(github("runs?per_page=30")["workflow_runs"], release, datetime.now(timezone.utc)):
            print(f"{release}: a load started in the last three hours")
            continue
        github("dispatches", {"ref": "master", "inputs": {
            "release": release,
            "skip_monthly": str(kind != "monthly").lower(),
            "skip_weekly": str(kind != "weekly").lower()}})
        print(f"started: {release}")
        notify(message(kind, period))
    return 0


if __name__ == "__main__":
    sys.exit(main())
