"""What a person's eye settled where the checks of the note reader could not.

`note_table_review.json` holds, for a filing ("ANADOLU_2020Q4_u") and a table, one of

    cells       [[row no, column no, figure], …]: the figure as the page prints it, where the reader
                took another one, or where the bank's own print is broken ("17.859,889")
    columns     {"2": 1, "1": 4}: the figures read under column 2 belong to column 1, and so on
    rows        {"17": 18, "18": 19}: the same for rows; a row read by mistake goes to null
    as_printed  true: the table was compared with its page; it is read right although the checks
                contradict it (a wrong year in the bank's heading, a total the bank cut off)

    own         [[row no, "Diğer", {"1": -1322}], …]: a row the form does not have, printed after that one

with the page looked at and the reason. A note the reader did not find at all is typed
whole as `cells`, with `seen` [0, 0] (two figures in a table of blanks, ISCTR). `seen` is
what the reader had found at that time: how many figures other than zero, and the sum of their sizes. If the reader
finds something else one day, the entry no longer speaks about what is there: it is
left out and named in the log, and the table is doubtful again.

A figure settled here carries "eye" in its evidence.
"""

from __future__ import annotations

import json
from pathlib import Path

REVIEW = Path(__file__).with_name("note_table_review.json")
_SEEN_BY_EYE = (True, True, True, True)  # it is there, under its column, on its row, of its period


def load_review(path: Path = REVIEW) -> dict[str, list[dict]]:
    return json.loads(path.read_text(encoding="utf-8"))


def fingerprint(cells: dict) -> list[float]:
    """How many figures other than zero a table holds, and the sum of their sizes."""
    sizes = [abs(v) for v in cells.values() if v]
    return [len(sizes), round(sum(sizes), 2)]


def apply_review(T: list[dict], x: dict, entries: list[dict]) -> list[str]:
    """Put the corrections of one filing into it, before it is judged; returns what no longer fits.

    `x["eye"]` then holds every (table index, row, column) a person answered for.
    """
    if "eye" in x:
        return []
    index, stale = {B["id"]: i for i, B in enumerate(T)}, []
    eye: set[tuple[int, int, int]] = set()
    for e in entries:
        i = index[e["table"]]
        r = x["results"].get(i) or {"cells": {}}
        if not r["cells"] and e["seen"] == [0, 0]:  # a note the reader did not find, typed from its page
            r = x["results"][i] = dict(why="okundu", page=e["page"], coverage=1.0, heading=1.0, how=["el"], cells={}, labels={}, source={}, headings={}, extra=[], used=set())
            x.setdefault("status", {})[i] = "B"
            x.get("unread", {}).pop(i, None)
        if fingerprint(r["cells"]) != e["seen"]:
            only_typed = "cells" in e and set(e) <= {"table", "page", "seen", "why", "cells"}
            if only_typed and all(r["cells"].get((no, c)) == v for no, c, v in e["cells"]):
                eye |= {(i, no, c) for no, c, _ in e["cells"]}  # the reader has come to read what was typed
                continue
            stale.append(f"{e['table']}: reviewed with {e['seen']}, now {fingerprint(r['cells'])}")
            continue
        columns, rows = ({int(a): b for a, b in e.get(what, {}).items()} for what in ("columns", "rows"))
        if columns or rows:
            for part in (r["cells"], r["source"]):
                moved = {(rows.get(no, no), columns.get(c, c)): v for (no, c), v in part.items()}
                part.clear()
                part.update({k: v for k, v in moved.items() if k[0] is not None})
            r["labels"] = {rows.get(no, no): label for no, label in r["labels"].items() if rows.get(no, no) is not None}
            for i_, no, c in [k for k in x["printed"] if k[0] == i]:
                del x["printed"][i_, no, c]
            x["printed"].update({(i, *k): _SEEN_BY_EYE for k in r["cells"]})
            eye |= {(i, *k) for k in r["cells"]}
            r.pop("full", None)  # it speaks of the old places
        for no, c, v in e.get("cells", ()):
            r["cells"][no, c] = v
            r["source"].setdefault((no, c), (e["page"], 0))
            x["printed"][i, no, c] = _SEEN_BY_EYE
            eye.add((i, no, c))
        by_row: dict = {}
        for no, c, v in e.get("cells", ()):
            by_row.setdefault(no, {})[c] = v
            r["labels"].setdefault(no, dict(T[i]["rows"])[no])
        if by_row:  # a row of the form that was kept as the bank's own
            r["extra"] = [x_ for x_ in r["extra"] if not any(x_["values"].items() <= mine.items() for mine in by_row.values())]
        place = {no: a for a, (no, _) in enumerate(T[i]["rows"])}
        for no, label, values in e.get("own", ()):  # a table printed as a picture (FIBA)
            values = {int(c): v for c, v in values.items()}
            r["extra"].append(dict(label=label, names=(label,), values=values, page=e["page"], line=0, after=place[no], at=None))
        if e.get("as_printed"):
            eye |= {(i, *k) for k in r["cells"]}
    x["eye"] = eye
    return stale


def settle(x: dict) -> None:
    """After the checks: a doubt about a figure a person looked at is settled, and says by whom."""
    for k in x.get("eye", ()):
        if k in x["verdicts"]:
            verdict, for_, against = x["verdicts"][k]
            x["verdicts"][k] = ("read" if verdict == "doubtful" else verdict, for_ | {"eye"}, against)
