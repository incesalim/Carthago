"""The row a sum asks for: a printed row the reader left out, found by what the total lacks without it.

A name the form does not know ("1 Yıla Kadar" for "1 yıldan az"), a name that a long list cuts off ("2.1.10. Taah.")
or a first row that stands apart leaves a form row empty. The total of the table then does not hold, and the row that
is missing is printed between its neighbours with exactly the difference in every column. Figures alone do not name a
row: the name has to be like the form's, or carry its number, and no other free row may fit as well.
"""

from __future__ import annotations

import collections
import re

from src.audit_reports.note_table_validator import near
from src.audit_reports.note_tables import _alike, is_other_name, more_or_less, opposed

_NUMBER = re.compile(r"\W*((?:\d{1,2}|[IVX]{1,5})(?:\.\d{1,2})*)\b\.?\s*\D")


def _number(name: str) -> str | None:
    """The outline number a name begins with, when it has more than one level ("2.1.10")."""
    m = _NUMBER.match(name)
    return m[1] if m and "." in m[1] else None


def _fits(form_name: str, table: str, names: tuple[str, ...]) -> float:
    """How well a printed row's name suits an empty form row; 0 when it cannot be that row."""
    if more_or_less(form_name, names[0]) or opposed(form_name, names[0]):
        return 0.0
    if (no := _number(form_name)) and any(_number(x) == no for x in names) or any(is_other_name(table, form_name, x) for x in names):
        return 1.0
    return max(_alike(form_name, x) for x in names)


def _lacking(rule: dict, table: dict, cells: dict) -> tuple[list[int], dict[int, float]]:
    """The empty rows of a sum, and what each column lacks to its total."""
    filled = {no for no, _ in cells}
    empty = [no for no in rule["parts"] if no not in filled]
    signs = dict(zip(rule["parts"], rule.get("signs") or [1] * len(rule["parts"])))
    gap = {}
    for c in table["cols"]:
        if (rule["total"], c) in cells:
            gap[c] = cells[rule["total"], c] - sum(s * cells[no, c] for no, s in signs.items() if (no, c) in cells)
    return ([no for no in empty if signs[no] == 1], gap) if empty else ([], {})


def _columns(grid: dict, r: dict, cells: dict[int, dict[int, float]]) -> dict[int, dict[int, int]]:
    """Which printed column each form column was read from, for every heading of a printed block: header -> {form: printed}."""
    header = {row["line"]: row["header"] for row in grid["rows"] if row["cells"]}
    seen: dict = collections.defaultdict(lambda: collections.defaultdict(list))
    for (no, c), (page, line) in r["source"].items():
        if page == grid["page"] and line in header:
            seen[header[line]][c].append((cells[line], r["cells"][no, c]))
    out: dict = {}
    for h, columns in seen.items():
        last, out[h] = -1, {}
        for c in sorted(columns):
            fits = [j for j in range(grid["n_cols"]) if all(j in row and row[j] == v for row, v in columns[c])]
            if fits:
                last = out[h][c] = next((j for j in fits if j > last), fits[0])
    return out


def _free_rows(r: dict, G: list[dict], taken: set) -> list[dict]:
    """Rows with figures in the printed blocks of this table that no form row took, with their figures by form column."""
    pages = {page for page, _ in r["source"].values()}
    out = []
    for g, grid in enumerate(G):
        if grid["page"] not in pages:
            continue
        cells = {row["line"]: {j: v for j, v in enumerate(row["cells"]) if v is not None} for row in grid["rows"] if row["cells"]}
        columns = _columns(grid, r, cells)
        if not columns:
            continue
        first = next(q for q, row in enumerate(grid["rows"]) if row["cells"])
        for q, row in enumerate(grid["rows"]):
            if not row["cells"] or (g, q) in taken:
                continue
            at = columns.get(row["header"]) or next(iter(columns.values()))  # a name between two lines made a heading of its own
            values = {c: cells[row["line"]][j] for c, j in at.items() if j in cells[row["line"]]}
            names = row.get("variants") or (row["label"],)
            out.append(dict(at=(grid["page"], row["line"]), row=(g, q), names=names, values=values, first=q == first))
    return out


def fill_gaps(T: list[dict], G: list[dict], results: dict[int, dict], rules: dict) -> list[tuple]:
    """Put into each table the row its total asks for. Returns (table id, row no, printed name) of every row added."""
    done = []
    taken = {at for r in results.values() for at in r.get("used", ()) if r["cells"]}
    for i, r in results.items():
        if not r["cells"]:
            continue
        for rule in rules.get(T[i]["id"], {}).get("down", ()):
            if rule.get("soft"):
                continue
            empty, gap = _lacking(rule, T[i], r["cells"])
            wanted = {c: v for c, v in gap.items() if not near(v, 0, 3)}
            if not empty or not (len(wanted) >= 2 or any(abs(v) >= 1000 for v in wanted.values())):
                continue
            place = {no: r["source"][no, c] for no, c in r["source"]}
            names, order = dict(T[i]["rows"]), [no for no, _ in T[i]["rows"]]
            found = []
            for row in _free_rows(r, G, taken - {e["at"] for e in r["extra"]}):
                if not wanted.keys() <= row["values"].keys() or not all(near(row["values"].get(c) or 0, v, 2) for c, v in gap.items()):
                    continue
                for no in empty:
                    k = order.index(no)
                    above = [place[x] for x in order[:k] if x in place and x in rule["parts"]]
                    below = [place[x] for x in order[k + 1 :] if x in place and x in rule["parts"]]
                    if (not above or max(above) < row["at"]) and (not below or row["at"] < min(below)):
                        fit = _fits(names[no], T[i]["id"], row["names"])
                        if row["first"] and no == rule["parts"][0] and len(wanted) >= 2:
                            fit = max(fit, 0.5)  # the first row under "Varlıklar:", its own name left out (ANADOLU 2025Q4)
                        found.append((fit, no, row))
            found.sort(key=lambda z: -z[0])
            if not found or found[0][0] < 0.45 or len(found) > 1 and found[1][0] > found[0][0] - 0.1:
                continue
            _, no, row = found[0]
            for c, v in row["values"].items():
                r["cells"][no, c], r["source"][no, c] = v, row["at"]
            r["labels"][no] = max(row["names"], key=lambda x: _alike(names[no], x))
            r["extra"] = [e for e in r["extra"] if (e["page"], e["line"]) != row["at"]]
            r["used"] = frozenset(r["used"]) | {row["row"]}
            taken.add(row["row"])
            done.append((T[i]["id"], no, r["labels"][no]))
    return done
