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

from src.news import briefing_facts, rule_extract  # noqa: E402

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


# The eight-week cap regime began 16 August 2025; before it caps were monthly.
CAP_REGIME_START = "2025-08-16"
_CAP_KEYS = {"loan_general": "gpl", "loan_vehicle": "vehicle", "loan_overdraft": "overdraft",
             "loan_sme": "sme", "loan_nonsme": "nonsme", "loan_fx": "fx"}
_RATE_KEYS = {"policy_rate": "policy_rate", "on_lending": "overnight_lending",
              "on_borrowing": "overnight_borrowing"}


def parsed(ext_id: str, published: str, title: str, body: str) -> dict[str, float]:
    """The rule-based parser's reading of one release: {fact id: new value}."""
    out: dict[str, float] = {}
    item = {"id": ext_id, "date": published[:10], "title": title, "body": body}
    for fid, _prev, cur, _it in briefing_facts._observations_tr(item):
        if fid in _CAP_KEYS or fid in _RATE_KEYS:
            out[fid] = float(cur)
    return out


def in_force(parser: dict[str, float], published: str) -> dict[str, float]:
    """The parser's values as continuity keys (rule_extract's naming)."""
    period = "eight_week" if published[:10] >= CAP_REGIME_START else "monthly"
    out = {_RATE_KEYS[f]: v for f, v in parser.items() if f in _RATE_KEYS}
    out.update({f"cap:{_CAP_KEYS[f]}:{period}": v for f, v in parser.items() if f in _CAP_KEYS})
    return out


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

    # The value in force before each release, for the continuity gate. Seeded
    # from the PARSER where it reads the release and from the model only where
    # it does not: chaining the model's own state let one rejected release
    # (e.g. 2023-08-24) leave every later policy rate "continuity"-flagged.
    prior: dict[str, float] = {}
    report = []
    failed = flagged = 0
    tally = {k: 0 for k in ("agree", "disagree", "model_only", "parser_only")}
    per_fact: dict[str, dict[str, int]] = {}
    for ext_id, published, title, body in todo:
        parser = parsed(ext_id, published, title, body)
        try:
            ext, model = rule_extract.extract(title, body)
        except Exception as e:  # one bad call must not end the backtest
            failed += 1
            print(f"  [FAIL] {ext_id}: {type(e).__name__}: {e}", flush=True)
            report.append({"id": ext_id, "date": published[:10], "title": title, "error": str(e)})
            continue
        probs = rule_extract.problems(ext, body, prior)
        flagged += bool(probs)
        mv = rule_extract.model_values(ext)
        cmp = rule_extract.compare(mv, parser)
        for k, fids in cmp.items():
            tally[k] += len(fids)
            for fid in fids:
                per_fact.setdefault(fid, {"agree": 0, "disagree": 0, "model_only": 0, "parser_only": 0})[k] += 1
        report.append({"id": ext_id, "date": published[:10], "title": title, "model": model,
                       "extraction": ext, "problems": probs, "parser": parser, "compare": cmp})
        # One line per release, so the log alone carries the result (the
        # artifact host is not reachable from every sandbox that reads it).
        detail = {k: v for k, v in cmp.items() if v and k != "agree"}
        print(f"  [{'flag' if probs else 'pass'}] {ext_id} {published[:10]} "
              f"agree={len(cmp['agree'])}"
              + "".join(f" {k}={','.join(f'{f}:{mv.get(f)}/{parser.get(f)}' for f in v)}"
                        for k, v in detail.items())
              + (f" | {'; '.join(probs)}" if probs else ""), flush=True)
        prior = rule_extract.advance(prior, ext) if not probs else prior
        prior.update(in_force(parser, published))
        time.sleep(0.2)

    print("[extract] by fact (agree / disagree / model only / parser only):")
    for fid, c in sorted(per_fact.items()):
        print(f"  {fid:<16} {c['agree']:>4} {c['disagree']:>4} {c['model_only']:>4} {c['parser_only']:>4}")
    Path(args.backtest).write_text(json.dumps(
        {"prompt_version": rule_extract.PROMPT_VERSION, "releases": report},
        ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[extract] done: {len(report)} releases, {flagged} flagged by the gates, "
          f"{failed} calls failed; values agree {tally['agree']}, disagree {tally['disagree']}, "
          f"model only {tally['model_only']}, parser only {tally['parser_only']} → {args.backtest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
