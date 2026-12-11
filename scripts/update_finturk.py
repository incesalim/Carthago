"""BDDK FinTürk (province × bank group, quarterly) → `bddk_province_stats`.

Reads the quarters FinTürk offers and loads the ones this database lacks, plus
the newest two it holds (BDDK revises recent quarters). With an empty table
that is the whole history since 2007-12: about 76 quarters × 7 requests, a few
minutes. Every quarter must pass the identities in src/finturk/scraper.py
before it is written, and the writer compares before writing, so a re-run that
finds nothing new writes nothing.

Run: python scripts/update_finturk.py [--db PATH] [--period YYYY-MM ...]
                                      [--recheck N]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.finturk import scraper                                     # noqa: E402

DB_PATH = ROOT / "data" / "bddk_data.db"


def plan(offered: list[str], held: list[str], recheck: int) -> list[str]:
    """Quarters to read: every offered one not held, plus the newest `recheck`
    held ones still offered. Oldest first."""
    held_set = set(held)
    missing = [p for p in offered if p not in held_set]
    recent = [p for p in sorted(held_set & set(offered))][-recheck:] if recheck else []
    return sorted(set(missing) | set(recent))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=str(DB_PATH))
    ap.add_argument("--period", action="append", default=[],
                    help="read only this quarter (YYYY-MM); repeatable")
    ap.add_argument("--recheck", type=int, default=2,
                    help="how many of the newest held quarters to re-read (default 2)")
    args = ap.parse_args()

    conn = scraper.open_db(args.db)
    session = scraper.open_session()
    try:
        offered = scraper.parse_periods(scraper.fetch_page(session))
        periods = sorted(args.period) if args.period else plan(
            offered, scraper.held_periods(conn), args.recheck)
        print(f"[finturk] source offers {len(offered)} quarters "
              f"({offered[0]} … {offered[-1]}); reading {len(periods)}", flush=True)
        totals = {"new": 0, "changed": 0, "same": 0}
        refused = []
        for period in periods:
            try:
                rows, problems = scraper.scrape_period(session, period)
            except scraper.FinturkError as exc:
                refused.append(period)
                print(f"[finturk] {period}: refused — {exc}", file=sys.stderr, flush=True)
                continue
            if problems:
                refused.append(period)
                print(f"[finturk] {period}: {len(problems)} identity breaks, not written; first: "
                      f"{problems[0]}", file=sys.stderr, flush=True)
                continue
            counts = scraper.store_rows(conn, rows)
            conn.commit()
            for k in totals:
                totals[k] += counts[k]
            print(f"[finturk] {period}: {len(rows)} rows new={counts['new']} "
                  f"changed={counts['changed']} same={counts['same']}", flush=True)
    finally:
        session.close()
        conn.close()
    print(f"[finturk] done: new={totals['new']} changed={totals['changed']} "
          f"same={totals['same']} refused={len(refused)}", flush=True)
    # A partial failure leaves the clean quarters stored; every quarter failing
    # is an error, so a dead source is not a quiet "0 new".
    return 1 if periods and len(refused) == len(periods) else 0


if __name__ == "__main__":
    sys.exit(main())
