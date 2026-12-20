#!/usr/bin/env python3
"""Read TCMB rule parameters with the model and gate them (src/news/rule_extract).

  --backtest OUT.json   every TCMB rule release in the local DB, oldest first,
                        through the model and the gates; writes a report and
                        NOTHING to the database.
  --store [--alert]     the daily lane (refresh-news-daily.yml): reads only the
                        releases that are new or whose body or prompt changed,
                        stores each in regulation_rule_reads (model reading,
                        gate failures, the parser's reading, the comparison)
                        and alerts on a model/parser disagreement. /regulation
                        shows agreement, marks a gated model-only figure and
                        keeps the parser's figure on a disagreement.

Which releases: rate decisions, macroprudential framework, liquidity
management and MPC summaries (titles in Turkish, TCMB's site since
2026-12-19). Runs in Actions (`extract-regulation-rules.yml`): OpenRouter is
not reachable from a workstation sandbox, and the DB is the R2 snapshot.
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


def _line(status: str, ext_id: str, published: str, cmp: dict, mv: dict, parser: dict,
          probs: list[str]) -> str:
    detail = {k: v for k, v in cmp.items() if v and k != "agree"}
    return (f"  [{status}] {ext_id} {published[:10]} agree={len(cmp['agree'])}"
            + "".join(f" {k}={','.join(f'{f}:{mv.get(f)}/{parser.get(f)}' for f in v)}"
                      for k, v in detail.items())
            + (f" | {'; '.join(probs)}" if probs else ""))


def stored(conn: sqlite3.Connection) -> dict[str, tuple[str, dict, list[str]]]:
    """{external_id: (body_hash, extraction, problems)} already read."""
    rows = conn.execute(
        "SELECT external_id, body_hash, extraction_json, problems_json "
        "FROM regulation_rule_reads WHERE source = 'tcmb'").fetchall()
    return {r[0]: (r[1], json.loads(r[2]), json.loads(r[3])) for r in rows}


def store(conn: sqlite3.Connection, ext_id: str, published: str, body_hash: str, model: str,
          ext: dict, probs: list[str], parser: dict, cmp: dict) -> None:
    conn.execute(
        """INSERT OR REPLACE INTO regulation_rule_reads
             (source, external_id, published_at, body_hash, model, prompt_version,
              extraction_json, problems_json, parser_json, compare_json, fetched_at)
           VALUES ('tcmb', ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)""",
        (ext_id, published, body_hash, model, rule_extract.PROMPT_VERSION,
         rule_extract.to_json(ext), json.dumps(probs, ensure_ascii=False),
         json.dumps(parser, sort_keys=True), json.dumps(cmp, sort_keys=True)))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--backtest", metavar="OUT",
                      help="read every release again and write a report here (no DB writes)")
    mode.add_argument("--store", action="store_true",
                      help="read only new or changed releases and store them in regulation_rule_reads")
    ap.add_argument("--since", default="2022-01-01")
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--max-calls", type=int, default=200,
                    help="--store: model calls per run at most (the rest wait for the next run)")
    ap.add_argument("--alert", action="store_true",
                    help="--store: Telegram alert on a model/parser disagreement or failed calls")
    args = ap.parse_args()

    with sqlite3.connect(str(DB_PATH)) as conn:
        if args.store:
            from src.news import schema
            schema.init_schema(conn)
        todo = releases(conn, args.since)
        if args.limit:
            todo = todo[: args.limit]
        have = stored(conn) if args.store else {}
        print(f"[extract] {len(todo)} TCMB rule releases since {args.since}"
              + (f"; {len(have)} already read" if args.store else ""))

        # The value in force before each release, for the continuity gate. Seeded
        # from the PARSER where it reads the release and from the model only where
        # it does not: chaining the model's own state let one rejected release
        # (e.g. 2023-08-24) leave every later policy rate "continuity"-flagged.
        prior: dict[str, float] = {}
        report = []
        failed = flagged = calls = 0
        disagreements: list[str] = []
        tally = {k: 0 for k in ("agree", "disagree", "model_only", "parser_only")}
        per_fact: dict[str, dict[str, int]] = {}
        for ext_id, published, title, body in todo:
            parser = parsed(ext_id, published, title, body)
            bh = rule_extract.body_hash(body)
            fresh = not (args.store and ext_id in have and have[ext_id][0] == bh)
            if not fresh:
                ext, probs = have[ext_id][1], have[ext_id][2]
                model = ""
            elif args.store and calls >= args.max_calls:
                continue    # read on a later run; the chain below simply skips it
            else:
                calls += 1
                try:
                    ext, model = rule_extract.extract(title, body)
                except Exception as e:  # one bad call must not end the run
                    failed += 1
                    print(f"  [FAIL] {ext_id}: {type(e).__name__}: {e}", flush=True)
                    report.append({"id": ext_id, "date": published[:10], "title": title, "error": str(e)})
                    continue
                # A reading with none of the figures the parser found is read
                # once more with another seed: the same request does not always
                # return the same answer, and an empty one is the common miss.
                if parser and not rule_extract.model_values(ext) and calls < args.max_calls:
                    calls += 1
                    try:
                        again, model2 = rule_extract.extract(title, body, seed=rule_extract.SEED + 1)
                        if rule_extract.model_values(again):
                            ext, model = again, model2
                            print(f"  [retry] {ext_id}: second read found figures", flush=True)
                    except Exception as e:
                        print(f"  [retry] {ext_id}: {type(e).__name__}: {e}", flush=True)
                probs = rule_extract.problems(ext, body, prior)
                time.sleep(0.2)
            mv = rule_extract.model_values(ext)
            cmp = rule_extract.compare(mv, parser)
            if fresh:
                flagged += bool(probs)
                for k, fids in cmp.items():
                    tally[k] += len(fids)
                    for fid in fids:
                        per_fact.setdefault(fid, {"agree": 0, "disagree": 0, "model_only": 0, "parser_only": 0})[k] += 1
                if cmp["disagree"]:
                    disagreements.append(
                        f"{ext_id} ({published[:10]}): "
                        + ", ".join(f"{f} model {mv[f]:g} / parser {parser[f]:g}" for f in cmp["disagree"]))
                if args.store:
                    store(conn, ext_id, published, bh, model, ext, probs, parser, cmp)
                    conn.commit()
                else:
                    report.append({"id": ext_id, "date": published[:10], "title": title, "model": model,
                                   "extraction": ext, "problems": probs, "parser": parser, "compare": cmp})
                # One line per release, so the log alone carries the result (the
                # artifact host is not reachable from every sandbox that reads it).
                print(_line("flag" if probs else "pass", ext_id, published, cmp, mv, parser, probs), flush=True)
            prior = rule_extract.advance(prior, ext) if not probs else prior
            prior.update(in_force(parser, published))

    if per_fact:
        print("[extract] by fact (agree / disagree / model only / parser only):")
        for fid, c in sorted(per_fact.items()):
            print(f"  {fid:<16} {c['agree']:>4} {c['disagree']:>4} {c['model_only']:>4} {c['parser_only']:>4}")
    if args.backtest:
        Path(args.backtest).write_text(json.dumps(
            {"prompt_version": rule_extract.PROMPT_VERSION, "releases": report},
            ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[extract] done: {calls if args.store else len(report)} read, {flagged} flagged by the gates, "
          f"{failed} calls failed; values agree {tally['agree']}, disagree {tally['disagree']}, "
          f"model only {tally['model_only']}, parser only {tally['parser_only']}"
          + (f" → {args.backtest}" if args.backtest else ""))
    if args.store and args.alert and (disagreements or failed):
        from notify import notify  # scripts/ is on sys.path when run as a script
        msg = "⚠️ TCMB rule reading (DeepSeek vs parser)\n"
        if disagreements:
            msg += ("Disagreements; /regulation keeps the parser's figure:\n- "
                    + "\n- ".join(disagreements) + "\n")
        if failed:
            msg += f"{failed} model call(s) failed; they are retried on the next run.\n"
        notify(msg)
    return 0


if __name__ == "__main__":
    sys.exit(main())
