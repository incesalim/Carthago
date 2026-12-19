#!/usr/bin/env python3
"""Read TCMB rule parameters with the model and gate them (src/news/rule_extract).

  --backtest OUT.json   every TCMB rule release in the local DB, oldest first,
                        through the model and the gates; writes a report and
                        NOTHING to the database. The report is compared with
                        the rule-based parsers' reading before the model's
                        figures may reach the page.

Which releases: rate decisions, macroprudential framework, liquidity
management and MPC summaries (titles in Turkish, TCMB's site since
2026-12-19). Runs in Actions (`extract-regulation-rules.yml`): OpenRouter is
not reachable from a workstation sandbox, and the DB is the D1 snapshot.
"""
from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from src.news import rule_extract  # noqa: E402

DB_PATH = REPO_ROOT / "data" / "bddk_data.db"

RULE_TITLES = re.compile(
    r"faiz oranlarına ilişkin|makro ?ihtiyati|likidite yönetim|para politikası kurulu (?:ara )?toplantı",
    re.I)


def releases(conn: sqlite3.Connection, since: str) -> list[tuple[str, str, str, str]]:
    rows = conn.execute(
        """SELECT external_id, published_at, title, body_text FROM news_items
            WHERE source = 'tcmb' AND language = 'tr' AND body_text IS NOT NULL
              AND body_text <> '' AND published_at >= ?
            ORDER BY published_at, external_id""", (since,)).fetchall()
    return [r for r in rows if RULE_TITLES.search(r[2].replace("İ", "i").lower())]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--backtest", metavar="OUT", required=True,
                    help="write the backtest report here (no DB writes)")
    ap.add_argument("--since", default="2022-01-01")
    ap.add_argument("--limit", type=int, default=None)
    args = ap.parse_args()

    with sqlite3.connect(str(DB_PATH)) as conn:
        todo = releases(conn, args.since)
    if args.limit:
        todo = todo[: args.limit]
    print(f"[extract] {len(todo)} TCMB rule releases since {args.since}")

    prior: dict[str, float] = {}
    report = []
    failed = flagged = 0
    for ext_id, published, title, body in todo:
        try:
            ext, model = rule_extract.extract(title, body)
        except Exception as e:  # one bad call must not end the backtest
            failed += 1
            print(f"  [FAIL] {ext_id}: {type(e).__name__}: {e}", flush=True)
            report.append({"id": ext_id, "date": published[:10], "title": title, "error": str(e)})
            continue
        probs = rule_extract.problems(ext, body, prior)
        flagged += bool(probs)
        report.append({"id": ext_id, "date": published[:10], "title": title, "model": model,
                       "extraction": ext, "problems": probs})
        if probs:
            print(f"  [flag] {ext_id} {published[:10]}: {'; '.join(probs)}", flush=True)
        else:
            # Only a release that passed moves the state the next one is checked against.
            prior = rule_extract.advance(prior, ext)
        time.sleep(0.2)

    Path(args.backtest).write_text(json.dumps(
        {"prompt_version": rule_extract.PROMPT_VERSION, "releases": report},
        ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[extract] done: {len(report)} releases, {flagged} flagged by the gates, "
          f"{failed} calls failed → {args.backtest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
