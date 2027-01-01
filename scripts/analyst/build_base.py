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
import csv
import re
import sqlite3
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.analyst.base import checks as C  # noqa: E402
from src.analyst.base.items import layout_problems  # noqa: E402
from src.analyst.base.measures import MEASURES  # noqa: E402
from src.analyst.base.position import Positions  # noqa: E402
from src.analyst.base.read import Base, Figure, load, period_of  # noqa: E402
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
    ap.add_argument("--agenda", type=Path, help="write every bank's topics, in order of effect, to this CSV")
    args = ap.parse_args()
    started = time.time()
    con = reader(args.tables)
    labels = {(t, r): label for t, r, label in con.execute("SELECT table_id, row_no, label FROM report_rows")}
    if problems := layout_problems(labels):
        raise SystemExit("the layout of the dataset has changed:\n" + "\n".join(problems))
    reports = load(con)
    base = Base(reports)
    found = [C.routes(reports), C.repeated(base), C.quarters(base), C.column(base)]
    if args.production:
        found += C.second_reader(base, reader(args.production))
    if args.bulletin:
        found.append(C.regulator(base, reader(args.bulletin)))
    found.append(C.closes(base))
    if args.planted:
        found.append(C.planted(reports, args.planted))
    positions = Positions(base)
    built_from = con.execute("SELECT max(extracted_at) FROM report_filings").fetchone()[0]
    counts = write(args.out, base, positions, found, built_from)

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
    have, why = Counter(key for _, key, n, _ in positions.standings if newest - 4 < n), defaultdict(Counter)
    for (_, key, n, _), reason in positions.missing.items():
        if newest - 4 < n:
            why[key][re.sub(r" \d{4}Q\d", "", reason)] += 1
    print("measures with a value in under 85% of the reports of the last four quarters, and why")
    for key in MEASURES:
        without = sum(why[key].values())
        if without > 0.15 * (without + have[key]):
            print(f"  {key} {100 * have[key] / (without + have[key]):.0f}%: " + "; ".join(f"{r} ({c})" for r, c in why[key].most_common(3)))
    topics = reader(args.out)
    must = Counter(c for (c,) in topics.execute("SELECT sum(must) FROM base_agenda GROUP BY bank_ticker, period, kind"))
    print("agenda: reports by number of topics that must be answered for: " + ", ".join(f"{k}: {v}" for k, v in sorted(must.items())))
    if args.agenda:
        args.agenda.parent.mkdir(parents=True, exist_ok=True)
        with args.agenda.open("w", encoding="utf-8", newline="") as f:
            rows = topics.execute("SELECT bank_ticker, period, kind, place, must, topic, round(score, 2), span, round(effect, 2), round(median, 2), shared, verdict FROM base_agenda WHERE place <= 6 ORDER BY 1, 3, 2, 4")
            csv.writer(f).writerows([[c[0] for c in rows.description], *rows])
    for (kind, key, n, bank), s in positions.standings.items():
        if args.misses and "this one quarter" in s.point.note:
            print(f"  jumped: {bank} {period_of(n)} {kind} {key} {s.point.value:,.2f}")


if __name__ == "__main__":
    main()
