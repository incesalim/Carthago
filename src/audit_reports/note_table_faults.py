"""Plant known errors in correctly read tables and count how many the validator lets through.

A validator is only as good as the errors it stops, and that can be measured: take
a report, spoil some figures the way a reader could, judge it again, and look at
the verdict on each spoiled figure. The kinds below copy how readers fail:

  digit          one digit of a figure is wrong
  sign           a figure in brackets is read as positive, or the other way round
  zero           a printed figure is read as a dash
  column         one figure and its neighbour in the row change places
  columns        two whole columns change places
  period         current and prior period change places (columns, or a table and its twin)
  row            two neighbouring rows change places
  slip           every row from some point on carries the figures of the row below
  scale          a whole table is a thousand times too large

Each spoiled figure keeps the place on the page it was read from, as it would in a
real slip, so the validator gets no help from an impossible source.
"""

from __future__ import annotations

import random

KINDS = ("digit", "sign", "zero", "column", "columns", "period", "row", "slip", "scale")
_PARTS = ("cells", "source", "labels")


def _copy(result: dict) -> dict:
    return {**result, **{k: dict(result[k]) for k in _PARTS}}


def _move(result: dict, moves: dict) -> dict:
    """Take the figures (and where they were read) of cell `moves[k]` for every cell k."""
    out = _copy(result)
    for k in ("cells", "source"):
        for to, start in moves.items():
            out[k].pop(to, None)
            if start in result[k]:
                out[k][to] = result[k][start]
    return out


def _wrong_digit(v: float, rng: random.Random) -> float:
    text = f"{abs(v):.10g}"
    at = rng.choice([n for n, d in enumerate(text) if d.isdigit() and (n or len(text) == 1)] or [0])
    text = text[:at] + rng.choice([d for d in "0123456789" if d != text[at]]) + text[at + 1 :]
    return float(text) * (-1 if v < 0 else 1)


def plant(kind: str, table: dict, results: dict[int, dict], i: int, rng: random.Random) -> dict[int, dict]:
    """{table index: spoiled result} for one error in table i; empty when the table cannot have this error."""
    r = results[i]
    cells, cols = r["cells"], table["cols"]
    figures = [k for k, v in cells.items() if v]
    if len(figures) < 3:
        return {}
    if kind in ("digit", "sign", "zero"):
        k = rng.choice(figures)
        out = _copy(r)
        out["cells"][k] = _wrong_digit(cells[k], rng) if kind == "digit" else -cells[k] if kind == "sign" else 0.0
        return {i: out}
    if kind == "scale":
        out = _copy(r)
        out["cells"] = {k: v * 1000 for k, v in cells.items()}
        return {i: out}
    if kind == "column":
        near_by = [(k, (k[0], d)) for k in figures for d in cols if abs(cols.index(d) - cols.index(k[1])) == 1]
        a, b = rng.choice([p for p in near_by if p[1] in cells] or [(figures[0], figures[0])])
        return {i: _move(r, {a: b, b: a})} if a != b else {}
    rows = [no for no, _ in table["rows"] if any((no, c) in cells for c in cols)]
    if kind in ("columns", "period"):
        at = table["at"]
        if kind == "columns":
            swaps = [{a: b, b: a} for a, b in zip(cols, cols[1:])]
        else:
            alike = lambda c: tuple(at[c][x] for x in ("currency", "bucket", "group", "weight", "total"))  # noqa: E731
            swap = {}  # "Dokuz Ay" and "Üç Ay" are alike in both periods: the first goes with the first
            for c in cols:
                one, other = ([d for d in cols if alike(d) == alike(c) and at[d]["period"] == p] for p in ("cari", "onceki"))
                swap |= dict(zip(one, other)) | dict(zip(other, one)) if len(one) == len(other) else {}
            swaps = [swap] if len(swap) == len(cols) else []
            if not swaps and "twin" in table and results[table["twin"]]["cells"]:
                j = table["twin"]
                return {i: {**results[j]}, j: {**r}}
        if not swaps:
            return {}
        swap = rng.choice(swaps)
        return {i: _move(r, {(no, c): (no, d) for no in rows for c, d in swap.items()})}
    if len(rows) < 4:
        return {}
    at = rng.randrange(len(rows) - 2)
    moved = {rows[at]: rows[at + 1], rows[at + 1]: rows[at]} if kind == "row" else dict(zip(rows[at:], rows[at + 1 :]))
    out = _move(r, {(a, c): (b, c) for a, b in moved.items() for c in cols})
    out["labels"] |= {a: r["labels"][b] for a, b in moved.items() if b in r["labels"]}
    return {i: out}


def spoiled(before: dict, after: dict) -> list[tuple]:
    """Cells whose figure is now wrong (equal figures that changed places are no error)."""
    return [
        k for k, v in after["cells"].items()
        if k in before["cells"] and abs(v - before["cells"][k]) > 0.005 or k not in before["cells"] and v
    ]
