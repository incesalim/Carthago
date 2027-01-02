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
LOST, MOST_TABLES = 4, 200  # so many figures of one note no longer on their page: the note is named; and how many notes are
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
    x = {"both": len(A & B), "gone": sorted(A - B), "added": sorted(B - A), "statements": [], "fewer": [], "notes": []}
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
        left: dict = collections.defaultdict(collections.Counter)
        for at, (v, page) in ca.items():
            if v and not (at in cb and cb[at][0]) and not at[0].startswith("stmt-"):
                left[at[0], page][v] += 1
        for (table, page), some in left.items():
            if (k := sum((some & (pa[page] - pb[page])).values())) >= LOST:
                x["notes"].append((*key, table, page, k))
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
    for *k, table, page, lost in sorted(x["notes"], key=lambda q: -q[-1])[:MOST_TABLES]:
        lines.append(f"lost from a note: {' '.join(k)} {table} p.{page}: {lost} figures")
    show = lambda v: "-" if v is None else f"{v:,.10g}"  # noqa: E731
    lines += [f"changed: {b} {p} {k[0]} {t} row {r} column {c} p.{page}: {show(v)} -> {show(w)}" for b, p, k, t, r, c, v, w, page in x["statements"][:MOST_LINES]]
    if len(x["statements"]) > MOST_LINES:
        lines.append(f"changed: {len(x['statements']) - MOST_LINES} more figures of main statements")
    return lines


def _quarter(period: str) -> int:
    return int(period[:4]) * 4 + int(period[5])


def gaps(path: Path, most: int = 200) -> list[str]:
    """Rows with a figure in the report before and in the one after, and with nothing at all in the one between.

    A bank that has nothing to say in a row prints a dash there, which is read as 0. A row that is not there although
    the quarters on both sides have it may have been missed by the reader: each is worth a look at the page.
    """
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    out: collections.Counter = collections.Counter()
    example: dict = {}
    for (bank,) in con.execute("SELECT DISTINCT bank_ticker FROM report_filings").fetchall():
        rows: dict = collections.defaultdict(lambda: collections.defaultdict(dict))  # (kind, table) -> quarter -> row -> has a figure
        for kind, table, period, no, some in con.execute(
            "SELECT kind, table_id, period, row_no, MAX(printed_value <> 0) FROM report_figures WHERE bank_ticker = ? GROUP BY 1, 2, 3, 4", (bank,)
        ):
            rows[kind, table][_quarter(period)][no] = bool(some)
        for (kind, table), at in rows.items():
            for q in at:
                before, after = at.get(q - 1, {}), at.get(q + 1, {})
                missed = [no for no in before if before[no] and after.get(no) and no not in at[q]]
                if missed:
                    key = bank, f"{(q - 1) // 4}Q{(q - 1) % 4 + 1}", kind, table
                    out[key], example[key] = len(missed), missed
    con.close()
    lines = [f"rows with a figure in the reports before and after and none here: {sum(out.values())} in {len(out)} tables"]
    return lines + [f"gap: {' '.join(k)}: rows {', '.join(map(str, example[k][:12]))}{' ...' if n > 12 else ''}" for k, n in out.most_common(most)]


def column_gaps(path: Path, most: int = 120) -> list[str]:
    """Columns that the two nearest reports of the same bank fill and that are empty in this one: a whole period or currency
    was lost (the prior year of ISCTR's own funds 2025Q4, whose heading stood under a sentence with a figure)."""
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    out = []
    for (bank,) in con.execute("SELECT DISTINCT bank_ticker FROM report_filings ORDER BY 1").fetchall():
        filled: dict = collections.defaultdict(lambda: collections.defaultdict(dict))  # (kind, table) -> quarter -> column -> figures
        for kind, table, period, column, n in con.execute(
            "SELECT kind, table_id, period, column_no, SUM(printed_value <> 0) FROM report_figures WHERE bank_ticker = ? GROUP BY 1, 2, 3, 4", (bank,)
        ):
            filled[kind, table][_quarter(period)][column] = n
        for (kind, table), at in filled.items():
            for q, here in at.items():
                near = [at[k] for k in (q - 1, q + 1) if k in at]
                if len(near) < 2:
                    near += [at[k] for k in (q - 2, q + 2) if k in at][: 2 - len(near)]
                if len(near) < 2 or max(here.values()) < 4:
                    continue
                usual = {c for c in near[0] if all(x.get(c, 0) >= max(3, 0.5 * max(x.values())) for x in near)}
                if lost := sorted(c for c in usual if not here.get(c)):
                    out.append((max(here.values()), f"column gap: {bank} {(q - 1) // 4}Q{(q - 1) % 4 + 1} {kind} {table}: column {', '.join(map(str, lost))}"))
    con.close()
    lines = [f"columns filled in the two nearest reports and empty here: in {len(out)} tables"]
    return lines + [line for _, line in sorted(out, key=lambda x: (-x[0], x[1]))[:most]]


def own_columns(path: Path, most: int = 60) -> list[str]:
    """Tables kept in the bank's own columns, and for which banks: a heading read wrong shows as one bank with every quarter."""
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    held: dict = collections.defaultdict(collections.Counter)
    for table, bank, n in con.execute("SELECT table_id, bank_ticker, COUNT(*) FROM report_tables_unread WHERE state = 'own columns' GROUP BY 1, 2"):
        held[table][bank] = n
    con.close()
    tables = sorted(held.items(), key=lambda x: (-x[1].total(), x[0]))
    lines = [f"tables kept in the bank's own columns: {sum(c.total() for c in held.values())} of {len(held)} kinds"]
    return lines + [f"own columns: {t}: {c.total()}, " + ", ".join(f"{b} {n}" for b, n in c.most_common(14)) for t, c in tables[:most]]
