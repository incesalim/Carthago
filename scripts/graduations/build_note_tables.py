#!/usr/bin/env python
"""Read every footnote table of the chosen filings from their PDFs → one JSON per filing.

    python scripts/graduations/build_note_tables.py --capture-db data/bank_audit_capture.db \
        --bank KUVEYT --period 2025Q4 --pdf-dir data/audit_pdfs --out data/_note_tables

Reads the capture ledger (`scripts/backfill_document_capture.py`) and the PDF it
was made from; the PDF is taken from `--pdf-dir` (`<bank>_<period>_<u|c>.pdf`).
Writes local files only: never D1, never R2. The reader and its rules are in
`src/audit_reports/note_tables.py`, the A/B/C publication status in
`note_table_checks.py`. `--next-period` compares each filing with the
prior-period columns of a later one (the third check) and prints the result.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from src.audit_reports import units  # noqa: E402
from src.audit_reports.note_table_checks import compare_reports  # noqa: E402
from src.audit_reports.note_table_grid import load_grids  # noqa: E402
from src.audit_reports.note_tables import (  # noqa: E402
    PARTICIPATION_BANKS,
    load_catalogue,
    read_filing,
    read_tables,
)


def pdf_path(pdf_dir: Path, bank: str, period: str, kind: str) -> Path:
    return pdf_dir / f"{bank}_{period}_{'c' if kind == 'consolidated' else 'u'}.pdf"


def filings(capture_db: Path, banks: set[str], period: str | None, kind: str) -> list[tuple[str, str]]:
    con = sqlite3.connect(f"file:{capture_db}?mode=ro", uri=True)
    found = con.execute(
        "select distinct bank_ticker, period from bank_audit_document_pages where kind=? order by 1, 2", (kind,)
    ).fetchall()
    con.close()
    return [(b, p) for b, p in found if (not banks or b in banks) and (not period or p == period)]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--capture-db", type=Path, default=REPO / "data" / "bank_audit_capture.db")
    ap.add_argument("--pdf-dir", type=Path, required=True)
    ap.add_argument("--bank", default="", help="comma-separated tickers; default all captured")
    ap.add_argument("--period", help="e.g. 2025Q4; default all captured")
    ap.add_argument("--kind", choices=("unconsolidated", "consolidated"), default="unconsolidated")
    ap.add_argument("--next-period", help="a later report to check --period against, e.g. 2026Q3")
    ap.add_argument("--out", type=Path, help="directory for the JSON files; without it only the summary prints")
    args = ap.parse_args()

    catalogue = load_catalogue()
    banks = {b for b in args.bank.split(",") if b}
    todo = filings(args.capture_db, banks, args.period, args.kind)
    if not todo:
        print("no captured filing matches")
        return 1
    failed = 0
    for bank, period in todo:
        pdf = pdf_path(args.pdf_dir, bank, period, args.kind)
        if not pdf.exists():
            print(f"{bank} {period}: no PDF at {pdf}")
            failed += 1
            continue
        doc = read_filing(str(args.capture_db), str(pdf), bank, period, args.kind, catalogue)
        doc["unit"] = units.resolve_unit(period, str(pdf))  # None = unknown: do not publish
        status = Counter(t["status"] for t in doc["tables"])
        figures = sum(v not in (None, 0) for t in doc["tables"] for r in t["rows"] for v in r["values"])
        print(
            f"{bank} {period}: {len(doc['tables'])} tables (A {status['A']}, B {status['B']}, C {status['C']}),"
            f" {figures} non-zero figures, {len(doc['other_tables'])} tables as printed, unit {doc['unit']}"
        )
        later = pdf_path(args.pdf_dir, bank, args.next_period, args.kind) if args.next_period else None
        if later and later.exists():
            side = bank in PARTICIPATION_BANKS
            both = [
                read_tables(catalogue, load_grids(str(args.capture_db), str(f), bank, p, args.kind), side)
                for f, p in ((pdf, period), (later, args.next_period))
            ]
            compared = compare_reports(catalogue, *both)
            print(f"  {sum(x['same'] for x in compared)} of {len(compared)} figures equal in {args.next_period}")
            doc["next_report"] = dict(
                period=args.next_period, compared=len(compared), different=[x for x in compared if not x["same"]]
            )
        if args.out:
            args.out.mkdir(parents=True, exist_ok=True)
            target = args.out / f"{bank}_{period}_{args.kind}.json"
            target.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
