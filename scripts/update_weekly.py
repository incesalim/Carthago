"""Incremental weekly BDDK refresh.

The weekly JSON API always returns the most recent 13 weeks anchored at
`tarih=today`. Running one pass of every (item × bank × currency) at the
current anchor picks up any new weeks automatically. INSERT OR REPLACE
handles overlaps idempotently.

Also covers small gaps: if a week was missed (Monitor stopped, etc.) the
overlapping 13-week window usually heals it.

A longer hole stays: the normal run only ever looks at the newest 13 weeks.
`--fill-from/--fill-to` closes one, fetching only the series that miss weeks
in the range, so an interrupted fill can simply be run again.

Run: python scripts/update_weekly.py
     python scripts/update_weekly.py --fill-from 2023-02-17 --fill-to 2023-07-28
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.scrapers.weekly_api_scraper import (          # noqa: E402
    BDDKWeeklyAPIScraper, MONTHLY_TO_WEEKLY_CODE, PRIMARY_WEEKLY_CODES,
    CATEGORY_NAMES, SUTUN_TO_CURRENCY, columns_for, to_api_date,
)
from src.scrapers._http import PAUSE, in_parallel       # noqa: E402

DB_PATH = ROOT / "data" / "bddk_data.db"
CATALOGUE_FILE = ROOT / "scripts" / "_weekly_catalogue.json"

# How far to look for charts in a table. The bulletin's largest prints 45; the
# old bound of 59 was assumed, not measured, and a 46th chart in that table
# would have been invisible. A table is closed after this many empty ids in a
# row, which is what keeps the probe from walking to the bound every run.
PROBE_ITEM_LIMIT = 200
PROBE_MISS_STOP = 40


def _chart_is_live(d: dict) -> bool:
    """True for anything that returns dates. Zeros are data.

    An undefined id and a retired id — 9.0.1 … 9.0.10 are the pre-2023
    numbering of the FX-position rows — both come back with empty axes, and
    that is the whole test. A chart returning twelve zeros is NOT excluded:
    FX-protected deposits (4.0.12) are zero across the current window because
    the stock has wound down, and a first version of this probe dropped it and
    four charts of table 7 with it, which would have ended each series at its
    last non-zero week instead of showing the decline.

    The tenth table (the maturity split, all zero since 11.12.2020) is kept out
    by not being in CATEGORY_NAMES, not by a rule here.
    """
    return bool(d.get("XEkseni"))


def _probe_table(cat: int) -> list[tuple[str, str]]:
    """The charts one table prints today, as (id, name)."""
    anchor = datetime.today().strftime("%d.%m.%Y")
    charts: list[tuple[str, str]] = []
    misses = 0
    for item in range(1, PROBE_ITEM_LIMIT + 1):
        cid = f"{cat}.0.{item}"
        # A request that fails raises: read as "no such chart", it would leave
        # the chart out of the week without a word.
        d = BDDKWeeklyAPIScraper.fetch(cid, anchor, 3, "10001")
        if _chart_is_live(d):
            misses = 0
            charts.append((cid, d.get("Baslik", "").split(" (TRY)")[0].strip()))
        else:
            misses += 1
            if misses >= PROBE_MISS_STOP:
                break
        time.sleep(PAUSE)
    return charts


def _probe_catalogue() -> dict:
    """Ask BDDK which charts each table prints, today."""
    cats = list(CATEGORY_NAMES)
    return dict(zip(cats, in_parallel(_probe_table, [(c,) for c in cats])))


def _ensure_catalogue() -> dict:
    """The catalogue of live charts per table, probing BDDK when needed.

    The file is a local cache and nothing more: a fresh checkout (every CI
    run) has none and probes. A file that predates a table is regenerated
    rather than trusted — adding categories 8 and 9 would otherwise have
    changed nothing on a machine that already held the seven.
    """
    if CATALOGUE_FILE.exists():
        try:
            raw = json.loads(CATALOGUE_FILE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raw = None
        if raw is not None and set(raw) == {str(c) for c in CATEGORY_NAMES}:
            return {int(k): [(c, n) for c, n in v] for k, v in raw.items()}

    print("Catalogue missing or stale — probing BDDK …", flush=True)
    catalogue = _probe_catalogue()
    CATALOGUE_FILE.write_text(
        json.dumps({str(k): v for k, v in catalogue.items()},
                   ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"Catalogue saved with {sum(len(v) for v in catalogue.values())} items "
          f"across {len(catalogue)} tables.", flush=True)
    return catalogue


def _latest_week_in_db(scraper) -> str | None:
    row = scraper.conn.execute(
        "SELECT MAX(period_date) FROM weekly_series"
    ).fetchone()
    return row[0] if row and row[0] else None


def _latest_week_on_api(anchor_tarih: str) -> str | None:
    """One probe call to see the newest available Friday on BDDK."""
    xs = BDDKWeeklyAPIScraper.fetch("1.0.1", anchor_tarih, 3, "10001").get("XEkseni", [])
    if not xs:
        return None
    d, m, y = xs[-1].split(".")
    return f"{int(y):04d}-{int(m):02d}-{int(d):02d}"


def plan_fill(conn, start: date, end: date) -> list[tuple[str, str, str, str, int]]:
    """The calls that close a hole: (anchor, category, item_id, weekly bank code, sutun).

    A series belongs in the hole if the table carries it in the first week
    after `end`; anything newer than that would only leave an island of dates.
    A 13-week window needs a call when the series lacks a date that any other
    series holds in it, so complete series cost nothing.
    """
    after = conn.execute(
        "SELECT MIN(period_date) FROM weekly_series WHERE period_date > ?",
        (end.isoformat(),),
    ).fetchone()[0]
    if after is None:
        raise SystemExit(f"no stored week after {end}; use the normal refresh")
    series = conn.execute(
        "SELECT category, item_id, bank_type_code, currency FROM weekly_series "
        "WHERE period_date = ? ORDER BY category, item_id, bank_type_code, currency",
        (after,),
    ).fetchall()
    sutun_of = {v: k for k, v in SUTUN_TO_CURRENCY.items()}
    calls = []
    anchors = BDDKWeeklyAPIScraper.plan_anchors(start, end)
    for i, anchor in enumerate(anchors):
        low = max(start, anchors[i + 1]) if i + 1 < len(anchors) else start
        op = ">" if low != start else ">="
        held: dict[tuple, set[str]] = {}
        for item, bank, cur, d in conn.execute(
            "SELECT item_id, bank_type_code, currency, period_date FROM weekly_series "
            f"WHERE period_date {op} ? AND period_date <= ?",
            (low.isoformat(), anchor.isoformat()),
        ):
            held.setdefault((item, bank, cur), set()).add(d)
        dates = set().union(*held.values()) if held else set()
        for cat, item, bank, cur in series:
            if not dates or held.get((item, bank, cur), set()) != dates:
                calls.append((to_api_date(anchor), cat, item,
                              MONTHLY_TO_WEEKLY_CODE[bank], sutun_of[cur]))
    return calls


def fill(start: date, end: date) -> int:
    """Fetch the weeks missing between two dates. Returns the failed calls."""
    scraper = BDDKWeeklyAPIScraper(DB_PATH)
    scraper.open()
    try:
        calls = plan_fill(scraper.conn, start, end)
        print(f"Filling {start} to {end}: {len(calls):,} calls", flush=True)
        scraper.fetch_all([(item, slug, tarih, sutun, taraf)
                           for tarih, slug, item, taraf, sutun in calls], report_every=250)
        left = len(plan_fill(scraper.conn, start, end))
        print(f"Fill done. {scraper.stats}  series still incomplete: {left}", flush=True)
        return scraper.stats["errors"]
    finally:
        scraper.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--fill-from", type=date.fromisoformat)
    parser.add_argument("--fill-to", type=date.fromisoformat)
    args = parser.parse_args()
    if bool(args.fill_from) != bool(args.fill_to):
        parser.error("--fill-from and --fill-to go together")
    if args.fill_from:
        fill(args.fill_from, args.fill_to)
        return

    scraper = BDDKWeeklyAPIScraper(DB_PATH)
    scraper.open()
    try:
        # Heal before the early-exit probe so historical gaps close even on
        # runs where BDDK has published nothing new.
        healed = scraper.heal_missing_totals()
        if healed:
            print(f"Healed {healed} missing TOTAL rows (TL+FX).", flush=True)

        anchor = datetime.today().date()
        tarih = anchor.strftime("%d.%m.%Y")

        # ---- Early-exit probe ----
        db_latest = _latest_week_in_db(scraper)
        api_latest = _latest_week_on_api(tarih)
        print(f"DB latest week:  {db_latest}", flush=True)
        print(f"API latest week: {api_latest}", flush=True)
        if db_latest and api_latest and db_latest >= api_latest:
            print("No new week published by BDDK — nothing to scrape.", flush=True)
            return

        t0 = time.time()
        units = [(cid, CATEGORY_NAMES[cat], tarih, sutun, taraf)
                 for cat, items in _ensure_catalogue().items() for cid, _name in items
                 for taraf in PRIMARY_WEEKLY_CODES for sutun in columns_for(cat)]
        print(f"Refreshing latest 13 weeks — {len(units):,} calls", flush=True)
        scraper.fetch_all(units)

        healed = scraper.heal_missing_totals()
        if healed:
            print(f"Healed {healed} missing TOTAL rows (TL+FX) post-scrape.",
                  flush=True)

        print(f"\nWeekly update complete. "
              f"Elapsed {(time.time()-t0)/60:.1f}m  "
              f"rows={scraper.stats['rows_inserted']:,}  "
              f"empty={scraper.stats['empty']}  err={scraper.stats['errors']}",
              flush=True)
    finally:
        scraper.close()


if __name__ == "__main__":
    main()
