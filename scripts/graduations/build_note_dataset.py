#!/usr/bin/env python
"""Statements and footnotes of bank reports → one checked dataset (SQLite, and Excel in the forms' layout).

    python scripts/graduations/build_note_dataset.py --capture-db data/bank_audit_capture.db \
        --pdf-dir data/audit_pdfs --out data/_note_dataset --excel

Reads the capture ledger (`scripts/backfill_document_capture.py`; several files
may be given) and the PDFs it was made from (`<bank>_<period>_<u|c>.pdf`).
Every figure gets a verdict: `proven`, `read` or `doubtful`
(`src/audit_reports/note_table_validator.py`). Writes local files only: never
D1, never R2. Give a bank's year-end and its later reports in one run: the
later report's prior-period columns confirm the year-end.

`--learn` first learns the sums and links again from the solo year-end reports
of the run, keeps those that also hold in its other reports, and rewrites
`note_table_rules.json`.
"""

from __future__ import annotations

import argparse
import json
import pickle
import sqlite3
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from src.audit_reports import note_table_dataset as D  # noqa: E402
from src.audit_reports import note_table_rules as L  # noqa: E402
from src.audit_reports.note_tables import PARTICIPATION_BANKS, load_catalogue  # noqa: E402


def captured(databases: list[Path]) -> list[tuple[Path, str, str, str]]:
    out: dict = {}  # a filing captured in two files is read once, from the later file
    for path in databases:
        con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        found = con.execute("select distinct bank_ticker, period, kind from bank_audit_document_pages").fetchall()
        con.close()
        out.update({f: (path, *f) for f in found})
    return [out[f] for f in sorted(out)]


def read_one(job: tuple) -> dict:
    """One filing, or its copy from an earlier run of the same code."""
    database, pdf, bank, period, kind, kept = job
    if kept and kept.exists():
        return pickle.loads(kept.read_bytes())
    x = D.read_checked(str(database), str(pdf), bank, period, kind, load_catalogue())
    if kept:
        kept.write_bytes(pickle.dumps(x))
    return x


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--capture-db", type=Path, nargs="+", default=[REPO / "data" / "bank_audit_capture.db"])
    ap.add_argument("--pdf-dir", type=Path, required=True)
    ap.add_argument("--bank", default="", help="comma-separated tickers; default all captured")
    ap.add_argument("--period", default="", help="comma-separated, e.g. 2025Q4,2026Q3; default all captured")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--excel", action="store_true", help="also write one workbook for each filing")
    ap.add_argument("--learn", action="store_true", help="learn the rules again and rewrite note_table_rules.json")
    ap.add_argument("--keep", type=Path, help="directory for the filings as read, to continue a stopped run")
    ap.add_argument("--jobs", type=int, default=4)
    args = ap.parse_args()

    banks, periods = ({v for v in text.split(",") if v} for text in (args.bank, args.period))
    jobs, missing = [], 0
    if args.keep:
        args.keep.mkdir(parents=True, exist_ok=True)
    for database, bank, period, kind in captured(args.capture_db):
        if banks and bank not in banks or periods and period not in periods:
            continue
        name = f"{bank}_{period}_{D.KIND_LETTER[kind]}"
        pdf = args.pdf_dir / f"{name}.pdf"
        if not pdf.exists():
            print(f"{name}: no PDF")
            missing += 1
            continue
        jobs.append((database, pdf, bank, period, kind, args.keep / f"{name}.pkl" if args.keep else None))
    if not jobs:
        print("no captured filing matches")
        return 1
    T = load_catalogue()
    with ProcessPoolExecutor(args.jobs) as pool:
        filings = list(pool.map(read_one, jobs))
    if args.learn:
        solo = [x for x in filings if x["kind"] == "unconsolidated" and x["period"].endswith("Q4")]
        rest = [x["results"] for x in filings if not any(x is y for y in solo)]
        rules = L.prove(L.learn(T, [dict(bank=x["bank"], results=x["results"]) for x in solo]), T, rest)
        L.RULES.write_text(json.dumps(rules, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    D.judged(T, filings, L.load_rules())

    args.out.mkdir(parents=True, exist_ok=True)
    D.write_sqlite(args.out / "bank_report_tables.db", T, filings)
    total: dict[str, Counter] = {"deposit": Counter(), "participation": Counter()}
    unknown = 0
    for x in filings:
        seen = Counter(v[0] for (i, no, c), v in x["verdicts"].items() if x["results"][i]["cells"][no, c])
        total["participation" if x["bank"] in PARTICIPATION_BANKS else "deposit"] += seen
        unknown += x["unit"] is None
        read = sum(bool(r["cells"]) for r in x["results"].values())
        print(
            f"{x['bank']} {x['period']} {x['kind']}: {read} tables, {sum(seen.values())} of {x['figures_printed']} printed"
            f" figures in the layout (proven {seen['proven']}, read {seen['read']}, doubtful {seen['doubtful']}), unit {x['unit']}"
        )
        if args.excel and read:
            name = f"{x['bank']}_{x['period']}_{x['kind']}.xlsx"
            D.write_excel(args.out / "excel" / x["period"] / name, T, x)
    for group, seen in total.items():
        n = sum(seen.values()) or 1
        print(f"{group}: {n} figures, " + ", ".join(f"{k} {seen[k] / n:.1%}" for k in ("proven", "read", "doubtful")))
    return 1 if missing or unknown else 0


if __name__ == "__main__":
    raise SystemExit(main())
