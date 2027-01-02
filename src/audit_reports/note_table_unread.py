"""Which tables of the layout does a report print that were not read from it?

A table that is missing from the dataset is one of two things: the bank does not give the
note, or it does and the reader did not recognise it. The report's own text tells them
apart. The names of the table's rows are looked for in the lines that print a figure or a
dash and belong to no table already read, on two pages in a row; most of them there means
that the table stands on that page. What the words cannot tell (a page that is a picture, a
bank's own wording) is left to `note_table_status`, which asks the bank's other reports.
"""

from __future__ import annotations

import collections
import functools
import math
import re
import sqlite3

from src.audit_reports.note_table_headers import low

PRINTED = 0.6  # share of a table's row names, weighted by how rare they are; looked up in 290 reports on 2027-01-02
_HAS_ITS_OWN = {"form-85-onceki"}  # the prior period of form-85 is form-86
_FIGURE_LAST = re.compile(r"(?:\(?\d[\d.,]*\)?%?|[-–—]+)\s*$")


def _name(text: str | None) -> str:
    return re.sub(r"[^a-z]", "", low(text or ""))


@functools.lru_cache(maxsize=2)
def _layout(names: tuple[tuple[str, ...], ...]) -> tuple[list[frozenset[str]], dict[str, float]]:
    """The rows' names as letters only, cut to what fits one printed line, and the weight of each."""
    rows = [frozenset(x[:34] for x in map(_name, table) if len(x) >= 4) for table in names]
    spread = collections.Counter(x for table in rows for x in table)
    return rows, {x: math.log(1 + len(names) / n) for x, n in spread.items()}


def _titled(title: str, lines: list[str]) -> bool:
    """Do two lines in a row hold most of the words of a note's title?"""
    words = [w[:8] for w in map(_name, title.split()) if len(w) >= 5]
    return any(sum(w in a + b for w in words) >= 0.6 * len(words) for a, b in zip(lines, [*lines[1:], ""]))


def printed_unread(
    T: list[dict], G: list[dict], results: dict[int, dict], used: set, capture_db: str, filing: tuple[str, str, str], side: str
) -> dict[int, tuple[str, int, float]]:
    """Catalogue index → (state, page, share of its names found) for the tables that were not read and whose rows are printed.

    `used` are the rows of G given to a table. "printed": the dataset does not have these lines. "similar": it has them, as a
    table of the bank's own under the bank's own headings: this note under another name, or another note with the same row names.
    """
    kept = {(grid["page"], row["line"]) for grid in G for row in grid["rows"] if row["cells"]}
    taken = {(G[g]["page"], G[g]["rows"][row]["line"]) for g, row in used}
    con = sqlite3.connect(f"file:{capture_db}?mode=ro", uri=True)
    pages, numbers = collections.defaultdict(list), collections.defaultdict(list)
    for page, ln, text in con.execute(
        "select page, line_order, text from bank_audit_document_lines where bank_ticker=? and period=? and kind=? order by 1, 2", filing
    ):
        pages[page].append((_name(text), bool(_FIGURE_LAST.search((text or "").strip())), (page, ln) in taken))
        numbers[page].append(ln)
    con.close()
    around = {page: [lns[max(0, k - 1) : k + 2] for k in range(len(lns))] for page, lns in numbers.items()}
    beside = {}
    for page, lines in pages.items():
        # a name of two lines has its figures on either; the line of another table gives it none
        figures = [any(f and not t for _, f, t in lines[max(0, k - 1) : k + 2]) for k in range(len(lines))]
        held = [any((page, ln) in kept for ln in near) for near in around[page]]
        beside[page] = [(name, h) for (name, _, t), f, h in zip(lines, figures, held) if f and not t]
    rows, weight = _layout(tuple(tuple(row[1] for row in B["rows"]) for B in T))
    whole_page = {page: "|".join(name for name, _ in names) for page, names in beside.items()}
    out = {}
    for i, B in enumerate(T):
        if results.get(i, {}).get("cells") or B.get("only", side) != side or len(rows[i]) < 2 or B.get("id") in _HAS_ITS_OWN:
            continue
        whole = sum(weight[x] for x in rows[i])
        found = {page: sum(weight[x] for x in rows[i] if x in text) for page, text in whole_page.items()}
        best = max(found, key=lambda p: (found[p], -p), default=None)
        if best is None or found[best] + max(found.get(best - 1, 0), found.get(best + 1, 0)) < PRINTED * whole:
            continue
        near = [(page, *line) for page in (best - 1, best, best + 1) for line in beside.get(page, ())]
        hits = [(k, x) for k, (_, name, _) in enumerate(near) for x in rows[i] if -1 < name.find(x) <= 3]  # after "a)", "iii."
        reach = 2 * len(B["rows"]) + 8  # lines: names of two, and the headings of a second part
        runs = [({x for k, x in hits if first <= k < first + reach}, first) for first, _ in hits]
        names, first = max(runs, key=lambda r: (sum(weight[x] for x in r[0]), -r[1]), default=(set(), 0))
        share = sum(weight[x] for x in names) / whole
        if share >= PRINTED and len(rows[i]) < 5 and not _titled(B["name"], [name for p in (near[first][0] - 1, near[first][0]) for name, *_ in pages.get(p, ())]):
            continue  # "Kamu", "Özel", "ABD Doları", "Avro": words of any page, until its title stands there too (KUVEYT, AKTIF)
        if share >= PRINTED:
            there = [near[k][2] for k, _ in hits if first <= k < first + reach]
            out[i] = ("similar" if 2 * sum(there) >= len(there) else "printed", near[first][0], round(share, 2))
    return out
