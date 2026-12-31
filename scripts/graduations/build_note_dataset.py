#!/usr/bin/env python
"""Statements and footnotes of bank reports → one checked dataset (SQLite, and Excel in the forms' layout).

    python scripts/graduations/build_note_dataset.py --capture-db data/bank_audit_capture.db \
        --pdf-dir data/audit_pdfs --out data/_note_dataset --excel

Reads the capture ledger (`scripts/backfill_document_capture.py`; several files
may be given) and the PDFs it was made from, in a directory (`<bank>_<period>_<u|c>.pdf`)
or in R2. `build-report-dataset.yml` runs it over every report since 2022.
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
import tempfile
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from itertools import groupby
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from src.audit_reports import note_table_dataset as D  # noqa: E402
from src.audit_reports import note_table_rules as L  # noqa: E402
from src.audit_reports.note_tables import load_catalogue  # noqa: E402


def captured(databases: list[Path]) -> list[tuple[Path, str, str, str]]:
    out: dict = {}  # a filing captured in two files is read once, from the later file
    for path in databases:
        con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        found = con.execute("select distinct bank_ticker, period, kind from bank_audit_document_pages").fetchall()
        con.close()
        out.update({f: (path, *f) for f in found})
    return [out[f] for f in sorted(out)]


def read_one(job: tuple) -> dict:
    """One filing, or its copy from an earlier run of the same code. `pdf` is a path, or an R2 key as text."""
    database, pdf, bank, period, kind, kept = job
    if kept and kept.exists():
        return pickle.loads(kept.read_bytes())
    try:
        with tempfile.TemporaryDirectory(prefix="note-dataset-") as scratch:
            if isinstance(pdf, str):
                from src.audit_reports import r2_storage

                key, pdf = pdf, Path(scratch) / f"{bank}_{period}_{kind}.pdf"
                r2_storage.download_to(key, pdf)
            x = D.read_checked(str(database), str(pdf), bank, period, kind, load_catalogue())
    except Exception as e:  # one unreadable PDF must not sink the run; the caller counts and reports it
        return dict(bank=bank, period=period, kind=kind, failed=f"{type(e).__name__}: {e}")
    if kept:
        kept.write_bytes(pickle.dumps(x))
    return x


def finish(filings: list[dict], T: list[dict], rules: dict, out: Path, excel: bool) -> int:
    """Judge the filings together (a bank's reports confirm each other) and store them; returns how many failed."""
    for x in filings:
        if "failed" in x:
            print(f"{x['bank']} {x['period']} {x['kind']}: FAILED {x['failed']}")
    good = [x for x in filings if "failed" not in x]
    D.judged(T, good, rules)
    D.write_sqlite(out / "bank_report_tables.db", T, good)
    for x in good:
        seen = Counter(v[0] for (i, no, c), v in x["verdicts"].items() if x["results"][i]["cells"][no, c])
        read = sum(bool(r["cells"]) for r in x["results"].values())
        print(
            f"{x['bank']} {x['period']} {x['kind']}: {read} tables, {sum(seen.values())} of {x['figures_printed']} printed"
            f" figures in the layout (proven {seen['proven']}, read {seen['read']}, doubtful {seen['doubtful']}), unit {x['unit']}",
            flush=True,
        )
        if excel and read:
            D.write_excel(out / "excel" / x["period"] / f"{x['bank']}_{x['period']}_{x['kind']}.xlsx", T, x)
    return len(filings) - sum(bool(x["unit"]) for x in good)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--capture-db", type=Path, nargs="+", default=[REPO / "data" / "bank_audit_capture.db"])
    source = ap.add_mutually_exclusive_group(required=True)
    source.add_argument("--pdf-dir", type=Path)
    source.add_argument("--from-r2", action="store_true", help="download each PDF from R2 for the time it is read")
    ap.add_argument("--bank", default="", help="comma-separated tickers; default all captured")
    ap.add_argument("--period", default="", help="comma-separated, e.g. 2025Q4,2026Q3; default all captured")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--excel", action="store_true", help="also write one workbook for each filing")
    ap.add_argument("--learn", action="store_true", help="learn the rules again and rewrite note_table_rules.json")
    ap.add_argument("--keep", type=Path, help="directory for the filings as read, to continue a stopped run")
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--allow-failed", type=float, default=0.0, help="share of filings that may fail, e.g. 0.02")
    args = ap.parse_args()

    banks, periods = ({v for v in text.split(",") if v} for text in (args.bank, args.period))
    jobs, failed = [], 0
    stored = {}
    if args.from_r2:
        from src.audit_reports import r2_storage

        stored = {(bank, period, kind): key for bank, period, kind, key in r2_storage.list_audit_pdfs()}
    if args.keep:
        args.keep.mkdir(parents=True, exist_ok=True)
    for database, bank, period, kind in captured(args.capture_db):
        if banks and bank not in banks or periods and period not in periods:
            continue
        name = f"{bank}_{period}_{D.KIND_LETTER[kind]}"
        pdf = stored.get((bank, period, kind)) if args.from_r2 else args.pdf_dir / f"{name}.pdf"
        if not pdf or isinstance(pdf, Path) and not pdf.exists():
            print(f"{name}: no PDF")
            failed += 1
            continue
        jobs.append((database, pdf, bank, period, kind, args.keep / f"{name}.pkl" if args.keep else None))
    if not jobs:
        print("no captured filing matches")
        return 1
    T = load_catalogue()
    args.out.mkdir(parents=True, exist_ok=True)
    total = len(jobs) + failed
    with ProcessPoolExecutor(args.jobs) as pool:
        read = pool.map(read_one, jobs)  # in the order of the jobs: bank by bank
        if args.learn:
            read = list(read)
            good = [x for x in read if "failed" not in x]
            solo = [x for x in good if x["kind"] == "unconsolidated" and x["period"].endswith("Q4")]
            rest = [x["results"] for x in good if not any(x is y for y in solo)]
            rules = L.prove(L.learn(T, [dict(bank=x["bank"], results=x["results"]) for x in solo]), T, rest)
            L.RULES.write_text(json.dumps(rules, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
        rules = L.load_rules()
        for _, filings in groupby(read, key=lambda x: x["bank"]):
            failed += finish(list(filings), T, rules, args.out, args.excel)
    print("\n".join(D.summary(args.out / "bank_report_tables.db")))
    print(f"{total - failed} of {total} filings stored with a known unit, {failed} not")
    return 1 if failed > args.allow_failed * total else 0


if __name__ == "__main__":
    raise SystemExit(main())
