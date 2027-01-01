"""Temporary: part of the report tables, packed small, to work on away from R2."""
import json
import lzma
import sqlite3
import sys
from array import array
from pathlib import Path

con = sqlite3.connect("data/bank_report_tables.db")
out = Path("data/research")
out.mkdir(parents=True, exist_ok=True)
filings = con.execute("SELECT * FROM report_filings WHERE kind='unconsolidated' ORDER BY 1,2").fetchall()
ix = {(f[0], f[1]): i for i, f in enumerate(filings)}
cells, cx = {}, []
cols = {k: array(t) for k, t in (("f", "H"), ("c", "H"), ("v", "d"), ("d", "B"), ("p", "H"))}
periods = ("2025Q2", "2025Q3", "2025Q4", "2026Q1", "2026Q2", "2025Q1", "2024Q4")
q = f"""SELECT bank_ticker, period, table_id, row_no, column_no, printed_value, verdict, source_page FROM report_figures
WHERE kind='unconsolidated' AND (coalesce(period_type,'current')='current' OR period IN {periods}) AND NOT (period IN ('2026Q3')) ORDER BY table_id, row_no, column_no, bank_ticker, period"""
for b, p, t, r, c, v, d, pg in con.execute(q):
    k = (t, r, c)
    if k not in cells:
        cells[k] = len(cx)
        cx.append([t, r, c])
    cols["f"].append(ix[b, p])
    cols["c"].append(cells[k])
    cols["v"].append(v)
    cols["d"].append({"proven": 0, "read": 1, "doubtful": 2}[d])
    cols["p"].append(pg)
print(len(cols["v"]), "figures", len(cx), "cells")
other = con.execute(f"SELECT bank_ticker, period, block_no, row_no, column_no, subject, heading, row_label, column_label, printed_value, source_page FROM report_other_figures WHERE kind='unconsolidated' AND period IN {periods[:5]} ORDER BY 1,2,3,4,5").fetchall()
pack = json.dumps({"filings": filings, "cells": cx, "other": other}, ensure_ascii=False).encode()
(out / "meta.json.xz").write_bytes(lzma.compress(pack, preset=9))
vals = cols["v"]
cols["v"] = None
ints = [v == int(v) and abs(v) < 2**40 for v in vals]
(out / "v.xz").write_bytes(lzma.compress("\n".join(str(int(v)) if i else repr(v) for v, i in zip(vals, ints)).encode(), preset=9))
for k, a in cols.items():
    if a is not None:
        (out / f"{k}.xz").write_bytes(lzma.compress(a.tobytes(), preset=9))
print({p.name: p.stat().st_size for p in out.iterdir()})
sys.stdout.flush()
