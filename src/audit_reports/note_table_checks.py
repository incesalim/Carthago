"""Which footnote tables are safe to publish, judged from the filings alone.

  A  the printed heading confirms every column, and the table's own totals hold
  B  the printed heading confirms every column; the table has no total to test
  C  held back: a heading is unconfirmed, a total fails, or the row names match weakly

Totals alone are not enough (they still hold when two columns are swapped), so
no table passes without its heading. The third check needs the bank's next
report: `compare_reports` sets the current column of one filing against the
prior-period column of a later one.
"""

from __future__ import annotations

import collections
import re

from src.audit_reports.note_table_headers import MON, coltoks, low, toks

_FLOW = re.compile(r"hareket|donem basi|donem ici|girisler|cikislar")
_FLOW_SECTIONS = {"Gelir tablosu dipnotları", "Kapsamlı gelir", "Kâr dağıtımı"}
# Learned tables that state a flow of the period, not a balance at its end.
_FLOW_TABLES = {"ek-114", "ek-227", "ek-288", "ek-296", "ek-382", "ek-509", "ek-696"}

_MONTHS = frozenset(m[:6] for m in MON)
_AUDITED = frozenset({"bagims", "denetd", "denetl", "gecmem", "gecmis", "sinirl"})
_RAT = frozenset({"agirli", "risk", "tutarl"})  # "RAT", as banks abbreviate risk-weighted amounts


def near(a: float, b: float) -> bool:
    return abs(a - b) <= max(2, 2e-6 * abs(b))


def row_sums(B: dict, cells: dict) -> float | None:
    """Share of rows whose printed total column equals its parts; None when there is nothing to test."""
    ok = n = 0
    for period in {a["period"] for a in B["at"].values()}:
        cols = [c for c in B["cols"] if B["at"][c]["period"] == period]
        totals = [c for c in cols if B["at"][c]["total"]]
        if len(totals) != 1 or len(cols) < 3:
            continue
        parts = [c for c in cols if c != totals[0]]
        for no in {no for no, _ in cells}:
            total = cells.get((no, totals[0]))
            if total is None or not total and not any(cells.get((no, c)) for c in parts):
                continue
            n += 1
            ok += near(sum(cells.get((no, c)) or 0.0 for c in parts), total)
    return ok / n if n >= 2 else None


def _adds_up(above: list[float], total: float) -> bool:
    """Is `total` the sum of a run of the rows above it, or of their parents only?"""
    for start in range(len(above)):
        acc = above[start]
        for v in above[start + 1 :]:
            acc += v
            if near(acc, total):
                return True
    i, acc = 0, 0.0
    while i < len(above):  # skip children that add up to the parent before them
        parent, children, j = above[i], 0.0, i + 1
        while j < len(above) and parent and abs(children) < abs(parent) - 2:
            children += above[j]
            j += 1
        acc += parent
        i = j if parent and near(children, parent) and j > i + 1 else i + 1
    return near(acc, total)


def column_sums(B: dict, cells: dict) -> float | None:
    """Share of printed total rows that equal rows above them; None when there is nothing to test."""
    names = {no: low(label) for no, label in B["rows"]}
    rows = [no for no, _ in B["rows"] if any((no, c) in cells for c in B["cols"])]
    ok = n = 0
    for k, no in enumerate(rows):
        if "toplam" not in names[no] and "net bakiye" not in names[no]:
            continue
        for c in B["cols"]:
            total = cells.get((no, c)) or 0.0
            above = [cells.get((r, c)) or 0.0 for r in rows[:k]]
            if abs(total) < 1000 or sum(1 for v in above if v) < 2:
                continue
            n += 1
            ok += _adds_up(above, total)
    return ok / n if n else None


def unnamed_columns(B: dict, headings: dict) -> list[int]:
    """Columns of a learned table whose printed heading says nothing that tells them from the others.

    A learned table's column names come from one bank. Another bank may print a
    different figure in the same place under a bare "Cari Dönem", or one column
    more, and the totals still hold. So the words that set a column apart (those
    not in every column's name) must be printed above it. The BRSA form tables
    are exempt: their columns were checked against an independent key.
    """
    if B["id"].startswith("form-"):
        return []
    names = {c: B["at"][c]["tokens"] for c in B["cols"]}
    common = frozenset.intersection(*names.values()) if len(names) > 1 else frozenset()
    title = toks(" ".join([B["name"], *B["heading"]])) | _MONTHS | _AUDITED
    out = []
    for c, (printed, _) in headings.items():
        a = B["at"][c]
        if not names[c] - _MONTHS and len(coltoks(printed) - title) >= 2:
            out.append(c)  # the catalogue knows only the period, the bank prints another name
            continue
        words = names[c] - common - {"diger", "toplam", "euro", "usd", "yen"} - _MONTHS
        if not words or a["bucket"] or a["weight"] or a["group"]:
            continue
        seen = toks(printed) | (_RAT if "rat" in toks(printed) else frozenset())
        if not words & seen:
            out.append(c)
    return out


def table_status(B: dict, r: dict) -> tuple[str, list[str]]:
    """Publication status of one read table and the reasons that hold it back.

    `B["sums"]` says whether the table's totals mean anything: in some printed
    tables the "total" is not the sum of the rows shown (measured per table).
    """
    across = row_sums(B, r["cells"]) if B["sums"]["rows"] else None
    down = column_sums(B, r["cells"]) if B["sums"]["columns"] else None
    reasons = []
    if any(how != "başlık" for how in r["how"]):
        reasons.append("başlık doğrulanmadı")
    if unnamed_columns(B, r.get("headings", {})):
        reasons.append("sütun adı raporda başka")
    if across is not None and across < 0.9:
        reasons.append("satır toplamı tutmuyor")
    if down is not None and down < 0.5:
        reasons.append("sütun toplamı tutmuyor")
    if r["coverage"] < 0.7:
        reasons.append("satır eşleşmesi zayıf")
    if reasons:
        return "C", reasons
    return ("A" if (across or 0) >= 0.9 or (down or 0) >= 0.95 else "B"), []


# ---------------------------------------------------------------- the next report
def is_flow(B: dict) -> bool:
    """Flows are printed against the same months of last year, so year-ends cannot be compared."""
    return (
        B["section"] in _FLOW_SECTIONS
        or B["id"].removesuffix("-onceki") in _FLOW_TABLES
        or B["id"] in ("form-85", "form-86", "form-87", "form-88")
        or any(_FLOW.search(low(label)) for _, label in B["rows"])
    )


def prior_columns(T: list[dict], i: int, flows: bool = False) -> tuple[int, dict[int, int]] | None:
    """Where the next report prints this table's current columns again: (table index, column map).

    `flows`: ask it for the tables of flows, which the report of the same months of the next year repeats.
    """
    B = T[i]
    if is_flow(B) != flows or "twin" in B:
        return None

    def meaning(c):
        return tuple(B["at"][c][k] for k in ("currency", "bucket", "group", "weight", "total"))

    current = [c for c in B["cols"] if B["at"][c]["period"] == "cari"]
    prior = [c for c in B["cols"] if B["at"][c]["period"] == "onceki"]
    if current and len(current) + len(prior) == len(B["cols"]):
        if [meaning(c) for c in current] == [meaning(c) for c in prior]:
            return i, dict(zip(current, prior))
        return None
    twin = next((j for j, X in enumerate(T) if X.get("twin") == i), None)
    if B["period"] == "cari" and twin is not None and T[twin]["cols"] == B["cols"]:
        return twin, {c: c for c in B["cols"]}
    return None


def is_ratio(B: dict, no: int, c: int) -> bool:
    return c in B["ratios"]["columns"] or no in B["ratios"]["rows"]


def compare_reports(T: list[dict], year_end: dict[int, dict], later: dict[int, dict], flows: bool = False) -> list[dict]:
    """Figures of a year-end report against the prior-period columns of a later one.

    A difference is not proof of a reading error: banks restate and reclassify.
    A later report may print millions where the earlier one printed thousands;
    the scale that fits most figures is used, with room for rounding.
    """
    pairs = []
    for i, B in enumerate(T):
        target = prior_columns(T, i, flows)
        if not target or not year_end[i]["cells"] or not later[target[0]]["cells"]:
            continue
        j, columns = target
        shift = T[j]["rows"][0][0] - B["rows"][0][0]
        for (no, c), v in year_end[i]["cells"].items():
            there = (no + shift, columns.get(c))
            w = later[j]["cells"].get(there)
            if w is not None and (v or w):
                pairs.append((i, no, c, abs(v), abs(w), j, *there))

    def same(v, w, scale, ratio=False):
        if ratio or v % 1 or w % 1:  # 5.31 is not 5.19: the average interest rates of GARAN
            return abs(v - w) < 0.011
        return abs(v - w * scale) <= (1.01 if scale == 1 else 5 * scale) or v < 2000 and abs(v - w) < 0.011

    scale = max((1, 1000), key=lambda s: sum(same(p[3], p[4], s) for p in pairs if p[3] and p[4]))
    return [
        dict(
            table=T[i]["id"], row=no, column=c, year_end=v, later=w * scale, same=same(v, w, scale, is_ratio(T[i], no, c)),
            here=(i, no, c), there=there,
        )
        for i, no, c, v, w, *there in pairs
    ]


def summarize(comparison: list[dict]) -> dict[str, tuple[int, int]]:
    """(same, compared) per table id."""
    out: dict = collections.defaultdict(lambda: [0, 0])
    for x in comparison:
        out[x["table"]][0] += x["same"]
        out[x["table"]][1] += 1
    return {k: tuple(v) for k, v in out.items()}
