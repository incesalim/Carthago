#!/usr/bin/env python
"""Every figure in the graduated note tables, looked up on its PDF page.

Each bank_audit_*_full row carries the page it was read from. This opens the
filing's PDF from R2 (PyMuPDF, the repo's only PDF engine), reads every
number printed on that page and the pages either side, and asks whether the
stored figure is among them — at the printed scale (a filing in millions
prints canonical thousands ÷ 1,000), sign ignored (outflows are stored as
the magnitude the "(-)" label declares).

What it proves: the figure exists in the source, at that scale, near that
page — so a figure that was mis-scaled, invented by a parse, or taken from
the wrong filing fails. What it cannot prove: that the figure sits in the
right ROW or COLUMN; the anchor and continuity checks in
validate_note_tables.py carry that.

Derived cells are not looked up: securities `current` / `prior` where the
filing printed the TL / FC halves (the stored total is their sum), and the
consumer-loan `total` column the builder may complete.

Writes note_table_pdf (lane, bank, period, kind, cells, not_found,
example) into the tables DB; validate_note_tables.py reads it as its PDF
check. Read-only on R2.

    python scripts/analyst/check_note_tables_pdf.py --tables-db data/bank_audit_tables.db [--bank GARAN]
"""
from __future__ import annotations

import argparse
import re
import sqlite3
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from src.audit_reports.units import UNIT_SCALE  # noqa: E402

TABLES_DB = REPO / "data" / "bank_audit_tables.db"
STRUCTURAL = {"page", "block_id", "row_order", "instance_no", "template_row",
              "band_order", "col_order", "logical_row", "share_factor"}
# Cells the builders compute rather than read.
DERIVED = {("securities", "current"), ("securities", "prior")}
_NUM = re.compile(r"\(?-?\d[\d.,]*\d\)?|\d")

DDL = """
DROP TABLE IF EXISTS note_table_pdf;
CREATE TABLE note_table_pdf (
    lane         TEXT NOT NULL,
    bank_ticker  TEXT NOT NULL,
    period       TEXT NOT NULL,
    kind         TEXT NOT NULL,
    cells        INTEGER NOT NULL,
    not_found    INTEGER NOT NULL,
    example      TEXT,             -- the first figure not found, with its page
    PRIMARY KEY (lane, bank_ticker, period, kind)
);
"""


def _readings(tok: str) -> set[float]:
    """Both readings of a printed number: Turkish (1.234,5) and English (1,234.5)."""
    t = tok.strip("()-")
    out = set()
    for grp, dec in ((".", ","), (",", ".")):
        s = t.replace(grp, "")
        if s.count(dec) > 1:
            continue
        try:
            out.add(round(abs(float(s.replace(dec, "."))), 4))
        except ValueError:
            pass
    return out


def page_numbers(doc, page: int) -> set[float]:
    vals: set[float] = set()
    for p in (page - 1, page, page + 1):
        if 1 <= p <= len(doc):
            for tok in _NUM.findall(doc[p - 1].get_text("text")):
                vals |= _readings(tok)
    return vals


def _found(v: float, scale: int, nums: set[float]) -> bool:
    a = abs(v)
    for x in ({a, a / scale} if scale > 1 else {a}):
        # whole-number rounding only for sizeable figures: "12" is on every page
        if any(round(x, d) in nums for d in ((4, 3, 2, 1, 0) if x >= 100 else (4, 3, 2, 1))):
            return True
    return False


def cells(tab: sqlite3.Connection, bank: str | None):
    """{(b, p, k): [(lane, value, page, unit, col)]}"""
    out: dict[tuple, list] = defaultdict(list)
    for (t,) in tab.execute("SELECT name FROM sqlite_master WHERE type='table' "
                            "AND name LIKE 'bank_audit_%_full' ORDER BY name"):
        lane = t.removeprefix("bank_audit_").removesuffix("_full")
        info = [(r[1], (r[2] or "").upper()) for r in tab.execute(f"PRAGMA table_info({t})")]
        names = [c for c, _ in info]
        if "page" not in names:
            continue
        num = [c for c, d in info if d in {"REAL", "NUMERIC", "INTEGER"} and c not in STRUCTURAL]
        unit = "source_unit" if "source_unit" in names else "NULL"
        split = "current_tl" in names
        sel = f"SELECT bank_ticker, period, kind, page, {unit}, {', '.join(num)}" + \
              (", current_tl, prior_tl" if split and "current_tl" not in num else "") + f" FROM {t}"
        args: tuple = ()
        if bank:
            sel += " WHERE bank_ticker = ?"
            args = (bank,)
        for r in tab.execute(sel, args):
            b, p, k, page, u = r[:5]
            vals = dict(zip(num, r[5:5 + len(num)]))
            for c, v in vals.items():
                if v is None or v == 0 or page is None:
                    continue
                if (lane, c) in DERIVED and split and (vals.get("current_tl") is not None
                                                       or vals.get("prior_tl") is not None):
                    continue
                out[(b, p, k)].append((lane, v, int(page), u, c))
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tables-db", default=str(TABLES_DB))
    ap.add_argument("--bank")
    ap.add_argument("--pdf-dir", help="read <BANK>_<PERIOD>_<kind>.pdf from here instead of R2")
    args = ap.parse_args()

    import fitz  # PyMuPDF

    tab = sqlite3.connect(args.tables_db)
    work = cells(tab, args.bank)
    keys = {}
    if not args.pdf_dir:
        from src.audit_reports import r2_storage
        keys = {(b, p, k): key for b, p, k, key in r2_storage.list_audit_pdfs()}
    rows, no_pdf = [], 0
    with tempfile.TemporaryDirectory() as tmp:
        for n, (part, items) in enumerate(sorted(work.items()), start=1):
            b, p, k = part
            try:
                if args.pdf_dir:
                    path = Path(args.pdf_dir) / f"{b}_{p}_{k}.pdf"
                else:
                    if part not in keys:
                        no_pdf += 1
                        continue
                    path = Path(tmp) / "f.pdf"
                    r2_storage.download_to(keys[part], path)
                doc = fitz.open(path)
            except Exception as e:  # noqa: BLE001 — one unreadable PDF must not sink the run
                print(f"{b} {p} {k}: PDF unreadable ({type(e).__name__}: {e})", file=sys.stderr)
                no_pdf += 1
                continue
            cache: dict[int, set] = {}
            tally: dict[str, list] = defaultdict(lambda: [0, 0, None])
            for lane, v, page, unit, col in items:
                if page not in cache:
                    cache[page] = page_numbers(doc, page)
                scale = UNIT_SCALE.get(unit or "", 1) or 1
                t = tally[lane]
                t[0] += 1
                if not _found(v, scale, cache[page]):
                    t[1] += 1
                    t[2] = t[2] or f"{col}={v:g} p.{page}"
            doc.close()
            for lane, (c, nf, ex) in tally.items():
                rows.append((lane, b, p, k, c, nf, ex))
            if n % 100 == 0:
                print(f"  {n}/{len(work)} filings", flush=True)
    tab.executescript(DDL)
    tab.executemany("INSERT INTO note_table_pdf VALUES (?,?,?,?,?,?,?)", rows)
    tab.commit()
    total = sum(r[4] for r in rows)
    missing = sum(r[5] for r in rows)
    print(f"PDF check: {len(work) - no_pdf} filings, {total:,} figures, "
          f"{missing:,} not found on their page ({missing / max(total, 1):.2%}); "
          f"{no_pdf} filings without a readable PDF")
    return 0


if __name__ == "__main__":
    sys.exit(main())
