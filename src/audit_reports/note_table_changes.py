"""What a new run of the dataset reads otherwise than the one before it.

`publish_note_dataset.py merge` compares the two before it puts the new one in
the place of the old, and prints the result to the log of the run. A figure is
looked for twice: where it stands in the layout (table, row, column), and on
its printed page whatever its row. The second tells a figure that is no longer
read from one that only moved to another row.
"""

from __future__ import annotations

import collections
import sqlite3
from pathlib import Path

FEWER = 0.02  # of a report's figures gone and not replaced: named in the log
MOST_LINES = 400  # changed figures of main statements that are written out
SIDES = ("old", "new")


def _filing(con: sqlite3.Connection, key: tuple) -> tuple[dict, dict]:
    """(cell -> (figure, page), page -> the sizes of its figures) of one report, in the layout and out of it."""
    where = "bank_ticker = ? AND period = ? AND kind = ?"
    cells, pages = {}, collections.defaultdict(collections.Counter)
    for table, no, c, v, page in con.execute(f"SELECT table_id, row_no, column_no, printed_value, source_page FROM report_figures WHERE {where}", key):
        cells[table, no, c] = (v, page)
        pages[page][v] += v != 0
    for v, page in con.execute(f"SELECT printed_value, source_page FROM report_other_figures WHERE {where}", key):
        pages[page][v] += v != 0
    return cells, pages


def kind_of(old: float, new: float) -> str:
    if old == -new:
        return "sign"
    small, large = sorted((abs(old), abs(new)))
    if small and abs(large - small * 1000) < 1:
        return "thousands mark"
    return "other"


def compare(old: Path, new: Path) -> dict:
    """Counts over the reports that both hold; the changed figures of main statements are listed one by one."""
    a, b = (sqlite3.connect(f"file:{p}?mode=ro", uri=True) for p in (old, new))
    A, B = ({tuple(k) for k in con.execute("SELECT bank_ticker, period, kind FROM report_filings")} for con in (a, b))
    x = {"both": len(A & B), "gone": sorted(A - B), "added": sorted(B - A), "statements": [], "fewer": []}
    n, pages, filings = collections.Counter(), set(), set()
    for key in sorted(A & B):
        (ca, pa), (cb, pb) = _filing(a, key), _filing(b, key)
        for at in ca.keys() | cb.keys():
            v, w = (c[at][0] if at in c else None for c in (ca, cb))
            if not v and not w:
                continue  # a dash read as 0 on one side and as nothing on the other
            name = "same" if v == w else "left the cell" if not w else "came to the cell" if not v else kind_of(v, w)
            n[name] += 1
            if name != "same":
                filings.add(key)
                if at[0].startswith("stmt-"):
                    x["statements"].append((*key, *at, v, w, (cb if at in cb else ca)[at][1]))
        lost = found = 0
        for page in pa.keys() | pb.keys():
            gone, came = pa[page] - pb[page], pb[page] - pa[page]
            if gone or came:
                pages.add((*key, page))
            for name, turn in (("sign", lambda v, w: v == -w), ("thousands mark", lambda v, w: kind_of(v, w) == "thousands mark")):
                for v in list(gone.elements()):
                    w = next((w for w in came if came[w] > 0 and turn(v, w)), None)
                    if w is not None:
                        gone[v] -= 1
                        came[w] -= 1
                        n[f"printed: {name}"] += 1
            lost += sum(gone.values())
            found += sum(came.values())
        printed = sum(sum(p.values()) for p in pa.values())
        n["printed"] += sum(sum(p.values()) for p in pb.values())
        n["printed: no longer read"] += lost
        n["printed: read for the first time"] += found
        if lost - found > FEWER * max(1, printed):
            x["fewer"].append((*key, printed, lost, found))
    for con in (a, b):
        con.close()
    return x | {"counts": dict(n), "pages": len(pages), "filings": len(filings)}


def report(x: dict) -> list[str]:
    n = collections.Counter(x["counts"])
    count = lambda *names: ", ".join(f"{n[name]} {name.split(': ')[-1]}" for name in names)  # noqa: E731
    lines = [
        f"compared with the dataset before: {x['both']} reports in both, {len(x['added'])} added, {len(x['gone'])} gone",
        f"changed: figures on the page: {n['printed']} read; " + count(*(f"printed: {k}" for k in ("sign", "thousands mark", "no longer read", "read for the first time"))) + f", on {x['pages']} pages",
        "changed: cells of the layout: " + count("same", "sign", "thousands mark", "other", "left the cell", "came to the cell") + f", in {x['filings']} reports",
    ]
    lines += [f"gone: {' '.join(k)}" for k in x["gone"]]
    lines += [f"fewer figures: {' '.join(k)}: {lost} of {printed} no longer read, {found} new" for *k, printed, lost, found in x["fewer"]]
    show = lambda v: "-" if v is None else f"{v:,.10g}"  # noqa: E731
    lines += [f"changed: {b} {p} {k[0]} {t} row {r} column {c} p.{page}: {show(v)} -> {show(w)}" for b, p, k, t, r, c, v, w, page in x["statements"][:MOST_LINES]]
    if len(x["statements"]) > MOST_LINES:
        lines.append(f"changed: {len(x['statements']) - MOST_LINES} more figures of main statements")
    return lines
