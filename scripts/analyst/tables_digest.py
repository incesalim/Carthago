#!/usr/bin/env python
"""Per-filing fingerprint of the graduated audit-note tables, for comparing
two builds of data/bank_audit_tables.db without moving either file.

The analyst's note tables are minted in Actions (build-analyst-tables.yml)
and also exist in an older local build. Neither copy can be downloaded where
the other lives, so each side prints this digest and the two are diffed:
one line per (table, period, kind) with

  rows      the row count
  exact     a hash over every column of every row (any change at all)
  values    a hash over the sorted multiset of figures only — the money and
            ratio cells, rounded to 2 decimals, NULLs kept as NULL. Page,
            block and row-order columns are left out, so a filing captured
            from a different copy of the same PDF (pages shifted, blocks
            renumbered) still matches here when every printed figure agrees.

Read-only, stdlib only.

    python scripts/analyst/tables_digest.py --tables-db data/bank_audit_tables.db --bank GARAN
    python scripts/analyst/tables_digest.py --compare a.tsv b.tsv
"""
from __future__ import annotations

import argparse
import hashlib
import sqlite3
import sys
from collections import defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
TABLES_DB = REPO / "data" / "bank_audit_tables.db"

# Integer columns that say WHERE a row sits in the filing, not what it says.
STRUCTURAL = {"page", "block_id", "row_order", "instance_no", "logical_row",
              "template_row", "col_no", "line_no", "row_no", "position"}


def _figure_columns(con: sqlite3.Connection, table: str) -> list[str]:
    cols = []
    for _cid, name, decl, *_ in con.execute(f"PRAGMA table_info({table})"):
        if name in STRUCTURAL or name in {"bank_ticker", "period", "kind"}:
            continue
        if (decl or "").upper() in {"REAL", "NUMERIC", "INTEGER"}:
            cols.append(name)
    return cols


def digest(db: str, bank: str | None) -> list[tuple[str, str, str, int, str, str]]:
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    tables = [t for (t,) in con.execute(
        "SELECT name FROM sqlite_master WHERE type='table' "
        "AND name LIKE 'bank_audit_%_full' ORDER BY name")]
    out = []
    for t in tables:
        cols = [r[1] for r in con.execute(f"PRAGMA table_info({t})")]
        if not {"bank_ticker", "period", "kind"} <= set(cols):
            continue
        figs = _figure_columns(con, t)
        where, args = ("WHERE bank_ticker = ?", (bank,)) if bank else ("", ())
        exact: dict[tuple[str, str], list[str]] = defaultdict(list)
        values: dict[tuple[str, str], list[str]] = defaultdict(list)
        cur = con.execute(f"SELECT * FROM {t} {where}", args)
        names = [d[0] for d in cur.description]
        ip, ik = names.index("period"), names.index("kind")
        fidx = [names.index(c) for c in figs]
        for row in cur:
            key = (row[ip], row[ik])
            exact[key].append(repr(row))
            for i in fidx:
                v = row[i]
                values[key].append("NULL" if v is None else f"{float(v):.2f}")
        for (period, kind) in sorted(exact):
            e = hashlib.sha256("\n".join(sorted(exact[(period, kind)])).encode()).hexdigest()[:12]
            v = hashlib.sha256("\n".join(sorted(values[(period, kind)])).encode()).hexdigest()[:12]
            out.append((t.removeprefix("bank_audit_").removesuffix("_full"), period, kind,
                        len(exact[(period, kind)]), e, v))
    return out


def _load(path: str) -> dict[tuple[str, str, str], tuple[int, str, str]]:
    rows = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        parts = line.split("\t")
        if len(parts) != 6 or parts[0] == "table":
            continue
        rows[(parts[0], parts[1], parts[2])] = (int(parts[3]), parts[4], parts[5])
    return rows


def compare(a_path: str, b_path: str) -> int:
    """Summarise two digests per table. Periods only one side has are
    reported apart from disagreements: a newer build covering a later
    quarter is expected, a changed figure in a shared quarter is not."""
    a, b = _load(a_path), _load(b_path)
    shared_periods = {k[1] for k in a} & {k[1] for k in b}
    per_table: dict[str, dict[str, list]] = defaultdict(lambda: defaultdict(list))
    for key in sorted(set(a) | set(b)):
        t, period, kind = key
        if key in a and key in b:
            ra, rb = a[key], b[key]
            if ra[1] == rb[1]:
                per_table[t]["identical"].append(key)
            elif ra[2] == rb[2]:
                per_table[t]["same_figures"].append(key)
            else:
                per_table[t]["differ"].append((key, ra[0], rb[0]))
        elif period in shared_periods:
            per_table[t]["only_a" if key in a else "only_b"].append(key)
        else:
            per_table[t]["new_period_a" if key in a else "new_period_b"].append(key)
    print("table\tidentical\tsame_figures\tdiffer\tonly_a\tonly_b\tnew_period_a\tnew_period_b")
    for t in sorted(per_table):
        d = per_table[t]
        print("\t".join([t] + [str(len(d[c])) for c in (
            "identical", "same_figures", "differ", "only_a", "only_b", "new_period_a", "new_period_b")]))
    for t in sorted(per_table):
        for (key, na, nb) in per_table[t]["differ"]:
            print(f"DIFFER\t{t}\t{key[1]}\t{key[2]}\trows {na} vs {nb}")
        for key in per_table[t]["only_a"]:
            print(f"ONLY_A\t{t}\t{key[1]}\t{key[2]}")
        for key in per_table[t]["only_b"]:
            print(f"ONLY_B\t{t}\t{key[1]}\t{key[2]}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tables-db", default=str(TABLES_DB))
    ap.add_argument("--bank")
    ap.add_argument("--compare", nargs=2, metavar=("A", "B"))
    args = ap.parse_args()
    if args.compare:
        return compare(*args.compare)
    print("table\tperiod\tkind\trows\texact\tvalues")
    for row in digest(args.tables_db, args.bank):
        print("\t".join(str(x) for x in row))
    return 0


if __name__ == "__main__":
    sys.exit(main())
