#!/usr/bin/env python
"""The statement and footnote dataset → the analyst's base (ratios, positions, bridges).

    python scripts/analyst/build_base.py --tables data/bank_report_tables.db --out data/analyst_base.db
    python scripts/analyst/build_base.py ... --production data/bank_audit.db --bulletin data/bddk_data.db --planted 400

Reads one SQLite file, writes another, touches no service. With `--production`
the production lanes confirm or contradict the figures first; with `--bulletin`
the banks are added up against BDDK's sector total. See docs/ANALYST_BASE.md.
"""

from __future__ import annotations

import argparse
import sqlite3
import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.analyst.base import checks as C  # noqa: E402
from src.analyst.base.items import layout_problems  # noqa: E402
from src.analyst.base.measures import MEASURES  # noqa: E402
from src.analyst.base.position import Positions  # noqa: E402
from src.analyst.base.read import Base, Figure, load  # noqa: E402
from src.analyst.base.store import write  # noqa: E402


def reader(path: Path) -> sqlite3.Connection:
    if not path.exists():
        raise SystemExit(f"{path} is not there")
    return sqlite3.connect(path)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--tables", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--production", type=Path)
    ap.add_argument("--bulletin", type=Path)
    ap.add_argument("--planted", type=int, default=0, help="how many errors to plant to see what the base catches")
    ap.add_argument("--misses", type=int, default=0, help="how many misses of each check to print")
    args = ap.parse_args()
    started = time.time()
    con = reader(args.tables)
    labels = {(t, r): label for t, r, label in con.execute("SELECT table_id, row_no, label FROM report_rows")}
    if problems := layout_problems(labels):
        raise SystemExit("the layout of the dataset has changed:\n" + "\n".join(problems))
    reports = load(con)
    base = Base(reports)
    found = [C.routes(reports), C.repeated(base), C.quarters(base)]
    if args.production:
        found += C.second_reader(base, reader(args.production))
    if args.bulletin:
        found.append(C.regulator(base, reader(args.bulletin)))
    found.append(C.closes(base))
    if args.planted:
        found.append(C.planted(reports, args.planted))
    positions = Positions(base)
    counts = write(args.out, base, positions, found)

    print(f"{len(reports)} reports, {time.time() - started:.0f} s, {args.out.stat().st_size / 1e6:.0f} MB: " + ", ".join(f"{k} {v:,}" for k, v in counts.items()))
    print("items:", dict(Counter(f.verdict if isinstance(f, Figure) else f for s in base.series.values() for f in s.values()).most_common(8)))
    verdicts = Counter(s.point.verdict for s in positions.standings.values())
    print(f"measures: {dict(verdicts)}, without a value {len(positions.missing):,}, jumped for one quarter {sum('this one quarter' in s.point.note for s in positions.standings.values())}")
    print("checks")
    for c in found:
        print("  " + c.line())
        for miss in c.misses[: args.misses]:
            print("      " + miss)
    newest = max(n for _, _, n, _ in positions.standings)
    have = Counter(key for _, key, n, _ in positions.standings if newest - 4 < n)
    filings = len({(u, n) for u, by in base.own.items() for n in by if newest - 4 < n})
    print("coverage over the last four quarters, share of reports with a value")
    for key in MEASURES:
        print(f"  {key} {100 * have[key] / filings:.0f}%", end="")
    print()


if __name__ == "__main__":
    main()
