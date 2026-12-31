#!/usr/bin/env python3
"""Refresh the macro series TÜİK publishes itself, from its keyed SDMX service.

CPI and its groups, the core indices, domestic PPI, labour, industrial
production and the unit-value indices, stored in `evds_series` under their EVDS
codes, plus the CPI contributions EVDS does not carry (`TUIK.CONTRIB.*`).
EVDS is read beside TÜİK for every code: `src/tuik/official.choose` says which
values may be written. Only values that changed are written.

    python scripts/update_tuik_series.py --dry-run    # counts, writes nothing

Needs TUIK_API_KEY and EVDS_API_KEY. Runs from refresh.py, in Actions: TÜİK's
hosts do not answer everywhere.
"""
from __future__ import annotations

import argparse
import os
import sqlite3
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
DB = ROOT / "data" / "bddk_data.db"

from src.scrapers import evds_client as evds  # noqa: E402
from src.scrapers.evds_scraper import SERIES, init_schema  # noqa: E402
from src.tuik import official as T  # noqa: E402
from src.tuik.sdmx import Flow, SdmxError, TuikSdmx  # noqa: E402

META = {s.code: (s.label, s.category) for s in SERIES if s.code in T.CODES}


def reason(e: Exception) -> str:
    """Short, and never a URL: a request error can quote headers or a query."""
    status = getattr(getattr(e, "response", None), "status_code", None)
    return str(e) if isinstance(e, (SdmxError, LookupError)) else f"HTTP {status}" if status else type(e).__name__


def from_tuik(api: TuikSdmx, spec: T.Read) -> list[dict[str, str]]:
    return api.data(Flow(spec.flow, "1.0", "", "", "", ""), spec.key, start=T.START)


def from_evds(code: str) -> T.Series:
    df = evds.fetch_series(code, start="01-01-2018", end=datetime.now().strftime("%d-%m-%Y"),
                           frequency=evds.FREQ_MONTHLY)
    df = df.dropna(subset=["value"])
    if df.empty:
        raise LookupError("empty response for the whole history")
    return {f"{d:%Y-%m-%d}": float(v) for d, v in zip(df["date"], df["value"])}


def tuik_answers(key: str) -> tuple[dict[str, T.Series], dict[str, str], dict[str, T.Series], list[str]]:
    """(series, why a code is missing, contributions, problems)"""
    got: dict[str, T.Series] = {}
    why: dict[str, str] = {}
    if not key.strip():
        return got, dict.fromkeys(T.CODES, "TUIK_API_KEY is empty"), {}, []
    api = TuikSdmx(key)
    try:
        api.login()
    except (SdmxError, requests.RequestException) as e:
        return got, dict.fromkeys(T.CODES, f"sign-in: {reason(e)}"), {}, []
    for spec in T.READS:
        try:
            series, bad = T.read(from_tuik(api, spec), spec)
        except (SdmxError, requests.RequestException, ValueError, KeyError) as e:
            series, bad = {}, dict.fromkeys(spec.codes, f"{spec.flow}: {reason(e)}")
        got |= series
        why |= bad
    try:
        parts, problems = T.contributions(from_tuik(api, T.CONTRIBUTIONS))
    except (SdmxError, requests.RequestException, ValueError, KeyError) as e:
        parts, problems = {}, [f"CPI contributions: {reason(e)}"]
    return got, why, parts, problems


def evds_answers() -> tuple[dict[str, T.Series], dict[str, str]]:
    got: dict[str, T.Series] = {}
    why: dict[str, str] = {}
    for code in sorted(T.CODES):
        try:
            got[code] = from_evds(code)
        except (requests.RequestException, LookupError, RuntimeError, ValueError) as e:
            why[code] = reason(e)
    return got, why


def label_of(code: str) -> tuple[str, str]:
    if code in META:
        return META[code]
    span, group = code.removeprefix("TUIK.CONTRIB.CPI_").split("_")
    cpi_group = META[f"TP.TUKFIY2025.{group}"][0].removeprefix(f"CPI {group} ")
    return f"CPI contribution, {'monthly' if span == 'M' else 'annual'} (pp): {cpi_group}", "tuik_contrib"


def changed_rows(conn: sqlite3.Connection, code: str, values: T.Series) -> list[tuple]:
    """Rows whose value, label or category is not what we hold. A stored
    8.799999999999999 counts as changed once: what is written is always tidy."""
    label, category = label_of(code)
    held = {d: (v, la, c) for d, v, la, c in conn.execute(
        "SELECT period_date, value, label, category FROM evds_series WHERE code = ?", (code,))}
    return [(code, d, T.tidy(v), label, category) for d, v in sorted(values.items())
            if d not in held or held[d][1:] != (label, category) or not T.same(held[d][0], v)
            or held[d][0] != T.tidy(held[d][0])]


def grouped(problems: dict[str, list[str]]) -> list[str]:
    """One line per cause: an outage is one alert, not 38."""
    by_cause = defaultdict(list)
    for code, texts in problems.items():
        for text in texts:
            by_cause[text].append(code)
    return [f"{codes[0]}{f' and {len(codes) - 1} more' if len(codes) > 1 else ''}: {text}"
            for text, codes in by_cause.items()]


def run(conn: sqlite3.Connection, key: str, dry_run: bool = False) -> list[str]:
    """Write what changed; return the failures."""
    # Different hosts, so side by side. Neither touches the database.
    with ThreadPoolExecutor(2) as pool:
        first, second = pool.submit(tuik_answers, key), pool.submit(evds_answers)
        (tuik, why, parts, other), (backup, no_backup) = first.result(), second.result()

    problems: dict[str, list[str]] = {}
    rows: list[tuple] = []
    for code in sorted(T.CODES):
        stored = {d: v for d, v in conn.execute(
            "SELECT period_date, value FROM evds_series WHERE code = ? AND value IS NOT NULL", (code,))}
        choice = T.choose(tuik.get(code), why.get(code, ""), backup.get(code), stored)
        if choice.problems:
            problems[code] = choice.problems
        notes = choice.notes + ([f"no backup, EVDS: {no_backup[code]}"] if code in no_backup else [])
        new = changed_rows(conn, code, choice.values)
        rows += new
        print(f"  [{'err' if choice.problems else 'ok'}]  {code:24} {META[code][0]:44} "
              f"to {max(choice.values, default='-')[:7]} → {len(new)} rows"
              + (f"  ({'; '.join(notes)})" if notes else ""), flush=True)
    for code in sorted(parts):
        rows += changed_rows(conn, code, parts[code])
    print(f"  CPI contributions: {len(parts)} series, "
          f"{sum(r[0].startswith('TUIK.CONTRIB.') for r in rows)} rows")
    for r in rows[:40]:
        print("   ", *r[:3])
    if rows and not dry_run:
        conn.executemany(
            "INSERT OR REPLACE INTO evds_series(code, period_date, value, label, category) "
            "VALUES (?, ?, ?, ?, ?)", rows)
        conn.commit()
    print(f"\nTÜİK series: {len(rows)} rows {'would be written' if dry_run else 'written'}")
    return grouped(problems) + other


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true", help="count what would be written, write nothing")
    ap.add_argument("--failures-file", default="", help="append one line per cause of a failed series")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    conn = sqlite3.connect(str(DB))
    try:
        init_schema(conn)
        failures = run(conn, os.environ.get("TUIK_API_KEY", ""), args.dry_run)
    finally:
        conn.close()
    for line in failures:
        print(f"  [failed] {line}", file=sys.stderr)
    if failures and args.failures_file:
        # Exit 0, as evds_scraper does: what arrived must still be published, and
        # the workflow fails on this file last.
        with open(args.failures_file, "a", encoding="utf-8") as fh:
            fh.write("".join(f"TÜİK {line}\n" for line in failures))
        return 0
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
