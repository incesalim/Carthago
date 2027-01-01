"""What a line of the statements is made of, one level down, from the notes of the same report.

A breakdown counts only if its parts add up to the line, in this period's column
and in last year's: then it is the breakdown of that line and of no other, and a
part that one report leaves out was zero there.
"""

from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass, field
from difflib import SequenceMatcher

from src.analyst.base.read import period_of
from src.analyst.roots.text import fold

Unit = tuple[str, str]  # bank, kind


@dataclass
class Node:
    label: str
    now: float  # since 1 January, or the stock; TL thousand
    then: float  # the comparative printed beside it
    children: list["Node"] = field(default_factory=list)
    page: int = 0


@dataclass
class Row:
    label: str
    values: dict[int, float]


@dataclass
class Report:
    """One filing: the cells of its known tables, and the blocks the bank laid out itself."""

    scale: float
    cells: dict[tuple[str, int, int], tuple[float, int]]
    blocks: dict[int, tuple[str, int, list[Row]]]
    doubtful: set[tuple[str, int, int]]


class Reports:
    def __init__(self, con: sqlite3.Connection):
        self.con = con
        self.cache: dict[tuple[str, str, int], Report | None] = {}
        self.labels = {(t, r): label for t, r, label in con.execute("SELECT table_id, row_no, label FROM report_rows")}

    def get(self, unit: Unit, n: int) -> Report | None:
        at = (*unit, n)
        if at not in self.cache:
            self.cache[at] = self._read(unit, n)
        return self.cache[at]

    def _read(self, unit: Unit, n: int) -> Report | None:
        where = "bank_ticker = ? AND period = ? AND kind = ?"
        key = (unit[0], period_of(n), unit[1])
        filing = self.con.execute(f"SELECT printed_unit FROM report_filings WHERE {where}", key).fetchone()  # noqa: S608
        if filing is None:
            return None
        scale = 1000.0 if filing[0] == "milyon" else 1.0
        cells, doubtful = {}, set()
        for t, r, c, v, verdict, page in self.con.execute(
                f"SELECT table_id, row_no, column_no, coalesce(amount_tl_thousand, printed_value), verdict, source_page FROM report_figures WHERE {where}", key):  # noqa: S608
            if verdict == "doubtful":
                doubtful.add((t, r, c))
            else:
                cells[t, r, c] = (v, page)
        blocks: dict[int, tuple[str, int, dict[int, Row]]] = {}
        for b, r, c, subject, heading, label, v, page in self.con.execute(
                f"SELECT block_no, row_no, column_no, subject, heading, row_label, printed_value, source_page FROM report_other_figures WHERE {where} ORDER BY 1, 2, 3", key):  # noqa: S608
            block = blocks.setdefault(b, (heading or subject or "", page, {}))
            block[2].setdefault(r, Row(label or "", {})).values[c] = v * scale
        return Report(scale, cells, {b: (h, p, [rows[r] for r in sorted(rows)]) for b, (h, p, rows) in blocks.items()}, doubtful)


# ------------------------------------------------ a block into a sum
def _nest(rows: list[tuple[str, float, float]], near) -> list[Node]:
    """Rows into a tree: a row that the next rows add up to, in both columns, is their parent."""
    out, i = [], 0
    while i < len(rows):
        label, x, y = rows[i]
        node, a, b = Node(label, x, y), 0.0, 0.0
        if abs(x) + abs(y) > 0:
            for j in range(i + 1, len(rows)):
                a, b = a + rows[j][1], b + rows[j][2]
                if j > i + 1 and near(a, x, j - i) and near(b, y, j - i):
                    node.children = _nest(rows[i + 1: j + 1], near)
                    i = j
                    break
        out.append(node)
        i += 1
    return out


def _nearly(unit: float):
    return lambda a, b, parts: abs(a - b) <= unit * (1 + parts / 2)


def _paged(nodes: list[Node], page: int) -> None:
    for node in nodes:
        node.page = page
        _paged(node.children, page)


def found_breakdown(report: Report, now: float, then: float) -> list[Node] | None:
    """The bank's own table whose last row is this line in both columns and whose rows add up to it."""
    near = _nearly(report.scale)
    best: list[Node] | None = None
    if max(abs(now), abs(then)) < 20 * report.scale:
        return None
    for heading, page, rows in report.blocks.values():
        columns = sorted({c for r in rows for c in r.values})
        for c, d in zip(columns, columns[1:]):
            start = 0
            for i, row in enumerate(rows):
                x, y = row.values.get(c), row.values.get(d)
                if x is None or not near(abs(x), abs(now), 0) or not near(abs(y or 0.0), abs(then), 0):
                    continue
                # the line itself may stand first, its parts below it
                parent = _nest([(r.label, r.values.get(c, 0.0), r.values.get(d, 0.0)) for r in rows[i:]], near)[0]
                if len(parent.children) >= 2 and (best is None or _leaves(parent.children) > _leaves(best)):
                    best = parent.children
                    _paged(best, page)
                for begin in range(start, max(start, i - 1)):
                    above = [(r.label, r.values.get(c, 0.0), r.values.get(d, 0.0)) for r in rows[begin:i]]
                    for tree in (_nest(above, near), [Node(*r) for r in above]):
                        if near(abs(sum(t.now for t in tree)), abs(x), len(tree)) and near(abs(sum(t.then for t in tree)), abs(y or 0.0), len(tree)):
                            _paged(tree, page)
                            if len(tree) >= 2 and (best is None or _leaves(tree) > _leaves(best)):
                                best = tree
                            break
                start = i + 1
    return best


def _leaves(tree: list[Node]) -> int:
    return sum(_leaves(t.children) if t.children else 1 for t in tree)


Layout = list  # of a row number, or (row number, Layout) for a row with parts
OPEX: Layout = [140, 141, 142, 143, 144, 145, 146, 147, 148, 149, 150, (151, [152, 153, 154, 155]), 156, 157]
LOSS: Layout = [(105, [106, 107, 108]), (109, [110, 111]), (112, [113, 114, 115]), 116]


def form_breakdown(reports: Reports, report: Report, table: str, layout: Layout, total: int, extra: str = "", line: tuple[float, float] | None = None) -> list[Node] | None:
    """A table of the reporting form, with the rows the bank added to it (`extra` names its subject)."""
    near = _nearly(report.scale)

    def cell(r: int) -> tuple[float, float, int]:
        a, b = report.cells.get((table, r, 1)), report.cells.get((table, r, 2))
        return a[0] if a else 0.0, b[0] if b else 0.0, (a or b or (0, 0))[1]

    def node(part) -> Node:
        r, below = part if isinstance(part, tuple) else (part, [])
        x, y, page = cell(r)
        kids = [k for p in below if (k := node(p)).now or k.then]
        if kids and not (x or y):
            x, y = sum(k.now for k in kids), sum(k.then for k in kids)
        closed = near(sum(k.now for k in kids), x, len(kids)) and near(sum(k.then for k in kids), y, len(kids))
        return Node(reports.labels[table, r], x, y, kids if closed else [], page)

    if line and len(first := node(layout[0]).children) > 1 and near(abs(sum(k.now for k in first)), abs(line[0]), 3) and near(abs(sum(k.then for k in first)), abs(line[1]), 3):
        return first  # the line of the income statement is the first part of the table by itself
    tree = [t for p in layout if (t := node(p)).now or t.then]
    x, y, _ = cell(total)
    if not tree or not (x or y):
        return None
    if near(sum(t.now for t in tree), x, len(tree)) and near(sum(t.then for t in tree), y, len(tree)):
        return tree
    for heading, page, rows in report.blocks.values() if extra else ():
        if extra in fold(heading) and "bankanın eklediği" in heading:
            more = tree + [Node(r.label, r.values.get(0, 0.0), r.values.get(1, 0.0), [], page) for r in rows]
            if near(sum(t.now for t in more), x, len(more)) and near(sum(t.then for t in more), y, len(more)):
                return more
    return None


# ------------------------------------------------ the change of each part
@dataclass
class Part:
    label: str
    now: float
    then: float
    page: int
    span: str  # "quarter": this quarter against the one compared; "ytd": since January against the same months last year; "stock"
    depth: int = 0
    within: str = ""

    @property
    def change(self) -> float:
        return self.now - self.then


def _plain(label: str) -> str:
    s = re.sub(r"\(\*+\)|[^\w\s]|\b\d+\b", " ", fold(label))
    return " ".join(s.split())


def _flat(tree: list[Node], path: tuple[str, ...] = ()) -> dict[tuple[str, ...], Node]:
    out: dict[tuple[str, ...], Node] = {}
    for t in tree:
        at = (*path, _plain(t.label))
        while at in out:
            at = (*at[:-1], at[-1] + " +")
        out[at] = t
        out |= _flat(t.children, at)
    return out


def _find(path: tuple[str, ...], flat: dict[tuple[str, ...], Node]) -> Node | None:
    if path in flat:
        return flat[path]
    close = [(SequenceMatcher(None, " ".join(path), " ".join(p)).ratio(), p) for p in flat if len(p) == len(path)]
    best = max(close, default=(0, ()))
    return flat[best[1]] if best[0] >= 0.85 else None


def changes(trees: dict[int, list[Node] | None], n: int, back: int, flow: bool, beside: bool = True) -> list[Part]:
    """Parts of a line at quarter `n` against `back` quarters earlier, from the breakdown each report prints.

    A quarter is the difference of two reports. `beside` says that the comparative
    printed in the table is the same months of last year; then two reports are enough
    for last year's quarter too, and where the earlier one has no breakdown that adds
    up, the months so far stand against last year's. Otherwise last year's own reports
    are needed.
    """
    here = trees.get(n)
    if not here:
        return []
    flat = {m: _flat(t) for m, t in trees.items() if t}
    # (report, column, sign) whose sum is the quarter, and the one it is compared with
    def quarter(m: int) -> list[tuple[int, str, int]]:
        own = [(m, "now", 1)] + ([(m - 1, "now", -1)] if m % 4 else [])
        if m == n - 4 and beside:
            return [(m_ + 4, "then", sign) for m_, _, sign in own]
        return own

    now, then, span = quarter(n), quarter(n - back), "quarter"
    if not flow:
        now, then, span = [(n, "now", 1)], [(n, "then", 1)], "stock"
    elif any(m not in flat for m, _, _ in now + then):
        if not beside:
            return []
        now, then, span = [(n, "now", 1)], [(n, "then", 1)], "ytd"

    def total(path, terms) -> float:
        return sum(sign * getattr(node, side) for m, side, sign in terms if (node := _find(path, flat[m])))

    out, seen = [], []
    for m in dict.fromkeys([n, *(m for m, _, _ in now + then)]):
        for path, node in flat[m].items():
            if m != n and any(_find(path, {p: node}) for p in seen):
                continue
            seen.append(path)
            under = next((x.label for p, x in flat[m].items() if p == path[:-1]), "") if len(path) > 1 else ""
            out.append(Part(" ".join(node.label.split()), total(path, now), total(path, then), node.page if m == n else 0, span, len(path) - 1, " ".join(under.split())))
    return out


def compare(now: list[Node], then: list[Node]) -> list[Part]:
    """Two stocks of one line, each from its own report."""
    a, b = _flat(now), _flat(then)

    def part(path, node: Node, x: float, y: float, flat: dict) -> Part:
        under = " ".join(flat[path[:-1]].label.split()) if len(path) > 1 else ""
        return Part(" ".join(node.label.split()), x, y, node.page, "stock", len(path) - 1, under)

    out = [part(path, t, t.now, o.now if (o := _find(path, b)) else 0.0, a) for path, t in a.items()]
    return out + [part(path, t, 0.0, t.now, b) for path, t in b.items() if _find(path, a) is None]
