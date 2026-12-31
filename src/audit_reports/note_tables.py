"""Read every footnote table of a BRSA report from the PDF alone.

The 26 `bank_audit_*_full` lanes each know one table. This reader knows the
whole note section at once: `note_table_catalogue.json` lists the names of the
rows and columns of 151 tables (89 from the BRSA reporting form, the rest
learned from what the banks print, including the participation banks' own fund
tables), and the reader looks for each of them in the captured document.

  1. `note_table_grid.load_grids` rebuilds the printed tables with their rows
     and the heading above every column.
  2. Each catalogue table is aligned with each printed table by row names.
  3. Columns are paired by what the headings say, never by position alone; a
     heading that contradicts the catalogue leaves the table unread.
  4. What the catalogue does not know is kept as printed (`other_tables`, and
     `extra_rows` inside a known table), so a bank's own layout is not lost.

No outside figures enter: the catalogue holds names, not numbers. A figure the
bank did not print stays missing (`null`), a printed dash is 0.

`note_table_checks.py` decides which tables are safe to publish.
"""

from __future__ import annotations

import collections
import functools
import itertools
import json
import math
import re
from pathlib import Path

from src.audit_reports.note_table_grid import load_grids, subject_of
from src.audit_reports.note_table_headers import attrs, low, sim, toks
from src.audit_reports.statement_tables import read_statements

READER_VERSION = "note-tables-7"
CATALOGUE = Path(__file__).with_name("note_table_catalogue.json")
_BOTH = ("cari", "onceki")
PARTICIPATION_BANKS = frozenset("ALBRK KUVEYT TFKB ZIRAATK VAKIFK EMLAK HAYATK TOMK DUNYAK ADILK".split())


def load_catalogue(path: Path = CATALOGUE) -> list[dict]:
    """The catalogue with its column headings parsed; JSON has no sets or int keys."""
    tables = json.loads(path.read_text(encoding="utf-8"))["tables"]
    index = {t["id"]: i for i, t in enumerate(tables)}
    for t in tables:
        t["at"] = {}
        for c in t["columns"]:
            a = {k: c.get(k) for k in ("period", "currency", "bucket", "group", "weight")}
            t["at"][c["no"]] = {
                **a,
                "text": c["label"],
                "total": bool(c.get("total")),
                "ambiguous": False,
                "tokens": frozenset(c.get("tokens", ())),
            }
        t["cols"] = [c["no"] for c in t["columns"]]
        t["core"] = [c["no"] for c in t["columns"] if not c.get("optional")]
        t["row_periods"] = [r.get("period") for r in t["rows"]]
        t["ratios"] = {  # percentages and per-share figures: never scaled, and the only ones with decimals
            "columns": {c["no"] for c in t["columns"] if c.get("measure") == "ratio"},
            "rows": {r["no"] for r in t["rows"] if r.get("measure") == "ratio"},
        }
        t["size"] = sum(not r.get("added") for r in t["rows"])  # rows only some banks print count for no bank
        at = {r["no"]: a for a, r in enumerate(t["rows"])}
        t["under"] = {at[r["no"]]: at[r["under"]] for r in t["rows"] if "under" in r}
        t["rows"] = [(r["no"], r["label"]) for r in t["rows"]]
        if "prior_of" in t:
            t["twin"] = index[t["prior_of"]]
    return tables


_SIDES = (  # the two sides of a name, and whether one of them alone is another row than both
    (re.compile(r"\balim"), re.compile(r"\bsatim"), True),
    (re.compile(r"\balinan\b"), re.compile(r"\b(odenen|verilen)\b"), False),
    (re.compile(r"\balacaklar\b"), re.compile(r"\bborclar\b"), False),
)


def opposed(name: str, printed: str) -> bool:
    """Do two row names that look alike say the opposite, or one of them only half of the other?

    "Vadeli döviz alım işlemleri" is not the form's "alım satım işlemleri", "Ödenen faiz" not "Alınan faiz".
    """
    a, b = _sides(name), _sides(printed)
    if a == b:
        return False
    codes = [re.match(r"\d+(?:\.\d+)+", text.strip()) for text in (name, printed)]
    same_code = all(codes) and codes[0][0] == codes[1][0]  # "2.1.1" stays 2.1.1, whichever half of its name is printed
    return any(
        any(x) and any(y) and x != y and (half and not same_code or not (x[0] and y[0] or x[1] and y[1]))
        for x, y, (*_, half) in zip(a, b, _SIDES)
    )


@functools.lru_cache(None)
def _sides(name: str) -> tuple[tuple[bool, bool], ...]:
    text = low(name)
    return tuple((bool(one.search(text)), bool(other.search(text))) for one, other, _ in _SIDES)


def _likeness(TB, rows, known=None, table_id="", way=None):
    """How alike each template row (first index) and each printed row (second) are."""
    known = {} if known is None else known  # variants of a printed row -> its likeness to every template row
    out = []
    for r in rows:
        names = r["ways"][way] if way is not None and "ways" in r else r["variants"]
        v = (*names, bool(r["cells"]))
        if v not in known:
            known[v] = [max([0.0 if opposed(t[1], x) else sim(t[1], x) for x in v[:-1]]) for t in TB]
            for a, (_, name) in enumerate(TB) if table_id in _RENAMED and r["cells"] else ():
                if _other_names(table_id, name) and any(is_other_name(table_id, name, x) for x in v[:-1]):
                    known[v][a] = max(known[v][a], 0.8)
        out.append(known[v])
    return list(zip(*out))


def align(TB, rows, s0=0, like=None):
    """local alignment of template rows with printed rows (order kept)"""
    n, m = len(TB), len(rows) - s0
    if m <= 0:
        return 0, []
    like = like or _likeness(TB, rows)
    H = [[0.0] * (m + 1) for _ in range(n + 1)]
    P = [[0] * (m + 1) for _ in range(n + 1)]
    best = (0, 0, 0)
    for i in range(1, n + 1):
        t = like[i - 1]
        for j in range(1, m + 1):
            s = t[s0 + j - 1]
            d = H[i - 1][j - 1] + (s if s >= 0.5 else -0.6)
            u = H[i - 1][j] - 0.12
            l = H[i][j - 1] - 0.12
            x = max(0, d, u, l)
            H[i][j] = x
            P[i][j] = 0 if x == 0 else 1 if x == d else 2 if x == u else 3
            if x > best[0]:
                best = (x, i, j)
    s, i, j = best
    out = []
    while i and j and H[i][j] > 0:
        if P[i][j] == 1:
            out.append((i - 1, s0 + j - 1))
            i -= 1
            j -= 1
        elif P[i][j] == 2:
            i -= 1
        else:
            j -= 1
    out.reverse()
    return s, [(a, b) for a, b in out if like[a][b] >= 0.5]


def _figures_first(rows: list[dict], like: list) -> list:
    """A line without figures is no row of its own where it only starts the name of the row below it."""
    like = [list(t) for t in like]
    for q, r in enumerate(rows):
        if not r["cells"] or not q or rows[q - 1]["cells"]:
            continue
        best = max(t[q] for t in like)
        named = [a for a, t in enumerate(like) if t[q] == best]
        if best < 0.5 or len(named) > 1:  # a heading and a row of the form may have one name
            continue
        a = named[0]
        for b in range(q - 1, max(-1, q - 4), -1):
            if rows[b]["cells"]:
                break
            if like[a][b] < 0.95:  # else it is that very row, a heading over this one
                like[a][b] = 0.0
    return like


def _one_way(TB: list, rows: list[dict], like: list, known: dict, table_id: str) -> list:
    """The likeness with long names read the same way in every row, if the table makes sense like that."""
    if not any("ways" in r for r in rows):
        return like
    ways = [_likeness(TB, rows, known, table_id, way) for way in range(3)]
    scores = [align(TB, rows, 0, x)[0] for x in ways]
    best = max(range(3), key=scores.__getitem__)
    return ways[best] if scores[best] >= 0.9 * align(TB, rows, 0, like)[0] else like


def idf(T):
    """Weight of each heading word: rare words identify a table."""
    n = len(T)
    c = collections.Counter(t for B in T for t in toks(" ".join(B["heading"])))
    return {t: math.log(1 + n / x) for t, x in c.items()}


def hscore(B, text, W):
    """Share of the catalogue heading found in the text printed above a table."""
    H = toks(" ".join(B["heading"]))
    X = toks(text)
    z = sum(W[t] for t in H)
    return sum(W[t] for t in H if t in X) / z if z else 0


def conflict(a, b, bper=None):
    """True when two headings cannot name the same column."""
    pa, pb = a["period"] or a.get("bper"), b["period"] if b["period"] in ("cari", "onceki") else bper
    if pa in ("cari", "onceki") and pb in ("cari", "onceki") and pa != pb:
        return True
    for k in ("currency", "bucket", "group", "weight"):
        x, y = a[k], b[k]
        if k == "group" and "%" in (x, y) and x != y and (x and y):
            return True
        if x and y and x != y:
            if k == "bucket" and x[0] + y[0] in ("<>", "><") or k != "bucket":
                return True
            if k == "bucket":
                return True
    if (a["weight"] and not b["weight"] and (b["total"] or b["tokens"] == frozenset({"diger"}))) or (
        b["weight"] and not a["weight"] and (a["total"] or a["tokens"] == frozenset({"diger"}))
    ):
        return True
    if (
        a["total"] != b["total"]
        and (a["bucket"] or b["bucket"] or a["currency"] or b["currency"])
        and (a["total"] and (b["bucket"] or b["currency"]) or b["total"] and (a["bucket"] or a["currency"]))
    ):
        return True
    return False


def evid(a, b, bper=None):
    """How strongly two headings agree."""
    pa, pb = a["period"] or a.get("bper"), b["period"] if b["period"] in ("cari", "onceki") else bper
    s = 0.0
    if pa and pa == pb:
        s += 1
    for k in ("currency", "bucket", "group", "weight"):
        if a[k] and a[k] == b[k]:
            s += 1
    if a["total"] and b["total"]:
        s += 1
    if a["tokens"] and b["tokens"]:
        s += 2 * len(a["tokens"] & b["tokens"]) / (len(a["tokens"]) + len(b["tokens"]))
    return s


def mapcols(B, h, use, tper=None):
    """template column -> printed column for one header; None when the header contradicts every reading.
    returns (map, how) with how = 'başlık' (header confirms), 'sıra' (no header information), or a reason"""
    A = [dict(B["at"][c], bper=tper or B["period"]) for c in B["cols"]]
    P = [h["cols"].get(k) or attrs("") for k in use]
    hp = h["period"]
    n, m = len(A), len(P)
    ok = [[not conflict(a, p, hp) for p in P] for a in A]
    ev = [[evid(a, p, hp) for p in P] for a in A]
    known = sum(
        1
        for p in P
        if p["period"]
        or p["weight"]
        or p["currency"]
        or p["bucket"]
        or p["group"]
        or p["total"]
        or p["tokens"]
    ) + (m if hp else 0)
    if any(a["currency"] for a in A) and any(p.get("ambiguous") for p in P):
        return None, "başlık belirsiz"
    if n == m and all(ok[i][i] for i in range(n)):
        # a different order must not fit better
        s = sum(ev[i][i] for i in range(n))
        onlyper = (
            max(collections.Counter(a["period"] or a["bper"] for a in A).values()) > 1
            and sum(
                ev[i][i]
                - (
                    1
                    if (A[i]["period"] or A[i]["bper"])
                    == (P[i]["period"] if P[i]["period"] in ("cari", "onceki") else hp)
                    and hp
                    or P[i]["period"]
                    and P[i]["period"] == (A[i]["period"] or A[i]["bper"])
                    else 0
                )
                for i in range(n)
            )
            < 0.5 * n
        )
        if s >= 0.6 * n and not onlyper:
            return dict(zip(B["cols"], use)), "başlık"
        if not known or not any(max(r) >= 1 for r in ev):
            return dict(zip(B["cols"], use)), "sıra"
        return dict(zip(B["cols"], use)), "sıra+"
    if (
        n != m
        and len(B["core"]) == m
        and m > 1
        and all(not conflict(dict(B["at"][c], bper=tper or B["period"]), p, hp) for c, p in zip(B["core"], P))
        and not any(max(r) >= 1.5 for r in ev)
    ):
        return dict(zip(B["core"], use)), "sıra"
    # order preserving first, then any order; only pairs with positive evidence that are the unique best
    best = [[(0.0, ())] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            c = [best[i - 1][j], best[i][j - 1]]
            if ok[i - 1][j - 1] and ev[i - 1][j - 1] >= 0.6:
                x = best[i - 1][j - 1]
                c.append((x[0] + ev[i - 1][j - 1], x[1] + ((i - 1, j - 1),)))
            best[i][j] = max(c, key=lambda z: z[0])
    s, p = best[n][m]
    q = []
    left = set(range(m))
    for i, j in sorted(
        ((i, j) for i in range(n) for j in range(m) if ok[i][j] and ev[i][j] >= 1),
        key=lambda z: -ev[z[0]][z[1]],
    ):
        if j in left and i not in {a for a, _ in q}:
            q.append((i, j))
            left.discard(j)
    s2 = sum(ev[i][j] for i, j in q)
    if s2 > s + 0.5:
        p = q
    p = [
        (i, j)
        for i, j in p
        if sum(1 for x in range(m) if ok[i][x] and ev[i][x] >= ev[i][j] - 1e-6) == 1
        and (sum(1 for y in range(n) if ok[y][j] and ev[y][j] >= ev[i][j] - 1e-6) == 1)
        or n == m
    ]
    if not p:
        return None, "başlık çelişiyor" if known else f"sütun {m}≠{n}"
    if len(p) < min(n, m) * 0.5:
        return None, "başlık yetersiz"
    return {B["cols"][i]: use[j] for i, j in p}, "başlık"


def _by_currency(B: dict, header: dict, columns: dict) -> bool:
    """The page splits these columns by currency and the form does not: another table with rows of the same names.

    ODEA's balance sheet (TP, YP, Toplam) looks like the table of risk amounts, HSBC's
    interest rates (Avro, ABD Doları) like the table of fair values.
    """
    if any(B["at"][c]["currency"] for c in columns):
        return False
    last = [" ".join((header["cols"].get(k) or {}).get("text", "").split()[-2:]) for k in columns.values()]
    return len({attrs(text)["currency"] for text in last} - {None}) > 1


def usable(rows, pairs, n):
    """Printed columns that carry figures in the matched rows; note references dropped."""
    M = [rows[b]["cells"] for a, b in pairs if rows[b]["cells"]]
    use = [j for j in range(n) if any(j < len(c) and c[j] is not None for c in M)]
    for j in list(use):
        v = [c[j] for c in M if j < len(c) and c[j] is not None]
        if len(M) >= 4 and len(v) <= 0.34 * len(M) and all(0 < abs(x) <= 60 and x == int(x) for x in v):
            use.remove(j)
    return use, M, [rows[b]["label"] for a, b in pairs if rows[b]["cells"]]


def trim(use, M, k, h, labels=None):
    """drop printed row numbers, outline codes and note references"""
    use = list(use)
    hc = h["cols"]
    if labels and len(use) > 1:  # the outline code itself was captured as a figure
        q = [
            (c[use[0]], re.match(r"\s*(\d+(?:\.\d+)?)", l))
            for c, l in zip(M, labels)
            if c[use[0]] is not None
        ]
        if len(q) >= 2 and sum(bool(m) and abs(float(m[1]) - v) < 1e-6 for v, m in q) >= 0.7 * len(q):
            use = use[1:]
    hc = h["cols"]
    sig = lambda j: tuple(
        (hc.get(j) or {}).get(x) for x in ("period", "currency", "bucket", "group", "weight", "total")
    )
    cnt = collections.Counter(map(sig, use))
    named = lambda j: any(sig(j)) and not (len(use) > k and (cnt[sig(j)] > 1 or j == use[0]))
    if len(use) > 1 and not named(use[0]):
        v = [c[use[0]] for c in M if c[use[0]] is not None]
        o = [abs(c[j]) for c in M for j in use[1:] if c[j]]
        if (
            len(v) >= 2
            and all(0 <= x <= 120 and x == int(x) for x in v)
            and sum(q > p for p, q in zip(v, v[1:])) >= 0.8 * (len(v) - 1)
        ):
            use = use[1:]
        elif v and o and max(map(abs, v)) < 20 and sorted(o)[len(o) // 2] > 1000 and len(use) > k:
            use = use[1:]
    for j in list(use):
        if len(use) <= k:
            break
        v = [c[j] for c in M if c[j] is not None]
        if not named(j) and (not any(v) or len(v) <= max(1, len(M) * 0.4) and all(abs(x) < 100 for x in v)):
            use.remove(j)
    return use


def rescue(TB, rows, p):
    """a printed row whose name is exactly a template row's name wins over an approximate neighbour"""
    nm = lambda s: re.sub(
        r"\W+", "", re.sub(r"\(\W*\d{0,2}\W*\)", "", re.sub(r"^\s*[\divx]+([.\)]\d*)+\s*", "", low(s)))
    )
    if not p:
        return p
    lo, hi = p[0][1], p[-1][1]
    a0, a1 = p[0][0], p[-1][0]
    pn = collections.defaultdict(list)
    tn = collections.defaultdict(list)
    for j in range(max(0, lo - 2), min(len(rows), hi + 3)):
        if rows[j]["cells"]:
            pn[nm(rows[j]["label"])].append(j)
    for a in range(max(0, a0 - 2), min(len(TB), a1 + 3)):
        tn[nm(TB[a][1])].append(a)
    out = {a: b for a, b in p}
    for n, A in tn.items():
        if len(n) < 4 or len(A) != 1 or len(pn.get(n, [])) != 1:
            continue
        a, b = A[0], pn[n][0]
        if out.get(a) == b:
            continue
        for x in [x for x, y in out.items() if y == b]:
            del out[x]
        out[a] = b
    for a, b in list(out.items()):  # printed name belongs exactly to another template row
        n = nm(rows[b]["label"])
        if rows[b]["cells"] and n in tn and a not in tn[n] and nm(TB[a][1]) != n:
            del out[a]
    return sorted(out.items())


# ---------------------------------------------------------------- finding the tables
def _segments(grid: dict) -> list[tuple[int, int]]:
    """Row ranges of a printed block that stand under one heading each."""
    rows = grid["rows"]
    cuts, current = [0], None
    for i, r in enumerate(rows):
        if r["cells"] is None:
            continue
        if current is not None and r["header"] != current:
            k = i
            while k > 0 and rows[k - 1]["cells"] is None:
                k -= 1
            cuts.append(k)
        current = r["header"]
    cuts.append(len(rows))
    return [(a, b) for a, b in zip(cuts, cuts[1:]) if b > a]


def _halves(B: dict) -> dict[int, int]:
    """For a layout that lists the same rows for this and then the prior period: each row's counterpart."""
    if "halves" not in B:
        by_name: dict = collections.defaultdict(lambda: {"cari": [], "onceki": []})
        for a, (_, label) in enumerate(B["rows"]):
            if B["row_periods"][a] in _BOTH:
                by_name[label][B["row_periods"][a]].append(a)
        pairs = [p for n in by_name.values() for p in zip(n["cari"], n["onceki"])]
        B["halves"] = {a: b for a, b in pairs} | {b: a for a, b in pairs}
    return B["halves"]


def _right_half(B: dict, G: list[dict], rows: list[dict], pairs: list) -> list:
    """The row names repeat, so only the period printed above a block tells which half it belongs to."""
    other = _halves(B)
    if not other:
        return pairs
    taken, out = {a for a, _ in pairs}, []
    for a, b in pairs:
        r = rows[b]
        if r["cells"] and a in other and other[a] not in taken:
            header = G[r["grid"]]["headers"][r["header"]]
            stated = {header["period"], *(c["period"] for c in header["cols"].values())} & set(_BOTH)
            if len(stated) == 1 and B["row_periods"][a] not in stated:
                a = other[a]
        out.append((a, b))
    return sorted(out)


def _candidate(
    B: dict, G: list[dict], rows: list[dict], pairs: list, coverage: float, heading: float
) -> dict:
    """One reading of catalogue table B: which printed column is which, and how sure that is."""
    pairs = _right_half(B, G, rows, pairs)
    groups: dict = {}
    for a, b in pairs:
        if rows[b]["cells"]:
            groups.setdefault((rows[b]["grid"], rows[b]["header"]), []).append((a, b))
    maps, how, mapped = {}, [], 0
    for (g, h), pp in groups.items():
        header = G[g]["headers"][h]
        alike = [(a, b) for a, b in pairs if G[rows[b]["grid"]]["n_cols"] == G[g]["n_cols"]]
        use, M, labels = usable(rows, pp if len(pp) > 1 else alike, G[g]["n_cols"])
        use = trim(use, M, len(B["cols"]), header, labels)
        period = collections.Counter(B["row_periods"][a] for a, _ in pp).most_common(1)[0][0]
        columns, why = mapcols(B, header, use, period)
        if columns and _by_currency(B, header, columns):
            columns, why = None, "para birimi sütunları"
        if columns:
            maps[g, h] = columns
            mapped += len(pp)
        how.append(why)
    ok = mapped >= 0.5 * sum(len(pp) for pp in groups.values())
    full = max((len(m) for m in maps.values()), default=0) / len(B["cols"])
    confirmed = sum(w == "başlık" for w in how) / len(how)
    score = coverage + 0.5 * heading - (0 if ok else 0.25) + 0.06 * confirmed + 0.04 * full
    start = rows[pairs[0][1]]["at"]
    return dict(
        score=score,
        start=start,
        pairs=pairs,
        rows=rows,
        coverage=coverage,
        heading=heading,
        maps=maps,
        how=how,
        used=frozenset(rows[b]["at"] for _, b in pairs if rows[b]["cells"]),
        page=G[start[0]]["page"],
        full=full,
        ok=ok,
    )


def _under_heading(B: dict, pairs: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """A row that belongs to a second heading ("Kur farkı" again) is the first of its name where that heading is not printed."""
    found = {a for a, _ in pairs}
    out = []
    for a, b in pairs:
        if a in B.get("under", ()) and B["under"][a] not in found:
            first = next(k for k, (_, name) in enumerate(B["rows"]) if name == B["rows"][a][1])
            if first in found:
                continue
            a = first
        out.append((a, b))
    return sorted(out)


_OWNED = re.compile(r"^(diger )?mali (olmayan )?(istirak|bagli ortakl)")


def _another_subject(whose: dict[str, int], rows: list[dict], first: int, last: int, g: dict, a0: int) -> bool:
    """Do the table's own rows, or else the title nearest above it, name the other table of a pair?"""
    said = [subject_of(r["label"]).get("owned") for r in rows[max(0, first - 1) : last + 3] if _OWNED.search(low(r["label"]))]
    above = g.get("about") or {}
    for r in [*g["rows"][:a0], *rows[:first]]:
        if not r["cells"]:
            above = above | subject_of(r["label"])
    if said.count(0) != said.count(1):
        above = above | {"owned": int(said.count(1) > said.count(0))}
    return any(above.get(pair, one) != one for pair, one in whose.items())


_INSIDE = 0.5


def _candidates(B: dict, G: list[dict], segments: list, weights: dict) -> list[dict]:
    """Every place in the filing where the row names of catalogue table B are printed."""
    size, found, known = B["size"], [], {}
    whose = subject_of(B["name"]) if size <= 14 else {}
    counterparty = "karsi taraf" in low(" ".join(B["heading"]) + B["name"])
    for gi, g in enumerate(G):
        n = len(g["rows"])
        for a0, b0 in ([(0, n)] if len(segments[gi]) != 1 else []) + segments[gi]:
            max_joins = (4 if size >= 60 else 3 if size >= 40 else 2) if b0 == n else 1
            rows: list[dict] = []
            for join in range(max_joins):  # a long table goes on in the next blocks
                k = gi + join
                if join and (
                    size < 10
                    or k >= len(G)
                    or G[k]["page"] - G[k - 1]["page"] > 1
                    or G[k]["n_cols"] != g["n_cols"]
                ):
                    break
                part = range(a0, b0) if join == 0 else range(len(G[k]["rows"]))
                rows = rows + [dict(G[k]["rows"][q], grid=k, at=(k, q)) for q in part]
                first = next((r for r in rows if r["cells"]), None)
                if not first:
                    break
                above = " ".join(r["label"] for r in g["rows"][max(0, a0 - 4) : a0] if r["cells"] is None)
                header = g["headers"].get(first["header"])
                text = (g["context"] if a0 == 0 else header["text"] if header else "") + " " + above
                heading = hscore(B, text, weights)
                if a0 == 0:  # the title may stand inside the block, over its first row of figures, among other words
                    title = " ".join(r["label"] for r in itertools.takewhile(lambda r: r["cells"] is None, rows))
                    heading = max(heading, _INSIDE * hscore(B, f"{text} {title}", weights))
                if "karsi taraf kredi riski" in low(text[-260:]) and not counterparty and size > 8:
                    heading -= 0.4
                like = _likeness(B["rows"], rows, known, B["id"])
                if sum(map(max, like)) / size < (0.3 if size >= 8 else 0.45):
                    continue  # no alignment can reach the coverage asked for below
                like = _figures_first(rows, _one_way(B["rows"], rows, like, known, B["id"]))
                start = 0
                for _ in range(4):  # the same row names may be printed again further down
                    s, pairs = align(B["rows"], rows, start, like)
                    if not pairs or s < 0.5:
                        break
                    start = pairs[-1][1] + 1
                    pairs = _under_heading(B, rescue(B["rows"], rows, pairs))
                    if s / size < (0.3 if size >= 8 else 0.45) or not any(rows[b]["cells"] for _, b in pairs):
                        continue
                    if whose and _another_subject(whose, rows, pairs[0][1], pairs[-1][1], g, a0):
                        continue
                    x = _candidate(B, G, rows, pairs, s / size, heading)
                    x["score"] -= 0.02 * join
                    found.append(x)
    if B.get("hand"):  # its row names also stand in other tables: only the printed heading can tell
        found = [x for x in found if x["ok"] and set(x["how"]) == {"başlık"} and ("twin" in B or _is_strong(x, size))]
    return sorted(found, key=lambda x: -x["score"])


def _free(x: dict, used: set) -> bool:
    return len(x["used"] & used) < 0.3 * len(x["used"])


def _pick(found: list[dict], used: set) -> dict | None:
    """The best reading still free; among near equals the one printed first (current before prior)."""
    found = [x for x in found if _free(x, used)]
    if not found:
        return None
    top = found[0]
    near = [
        x
        for x in found
        if x["score"] >= top["score"] - 0.06
        and x["ok"] == top["ok"]
        or x["ok"]
        and x["score"] >= top["score"] - 0.22
        and x["coverage"] >= top["coverage"] - 0.12
        and abs(x["page"] - top["page"]) <= 2
        and x["start"] < top["start"]
        and len(x["pairs"]) >= 0.8 * len(top["pairs"])
    ]
    start = min(x["start"] for x in near)
    return max((x for x in near if x["start"] == start), key=lambda x: x["score"])


def _window(G: list[dict], after: tuple | None, before: tuple | None, used: set) -> list[dict]:
    """Free printed rows between two places of a filing, at most a few blocks and one page turn at a time."""
    if after:
        start, stop, step = after[0], (before[0] if before else len(G) - 1), 1
    else:
        start, stop, step = before[0], 0, -1
    out, page = [], G[start]["page"]
    for k in range(start, stop + step, step):
        if abs(G[k]["page"] - page) > 1 or abs(k - start) > 5:
            break
        page = G[k]["page"]
        rows = [
            dict(r, grid=k, at=(k, q))
            for q, r in enumerate(G[k]["rows"])
            if (k, q) not in used and (not after or (k, q) > after) and (not before or (k, q) < before)
        ]
        out = out + rows if step == 1 else rows + out
    return out


def _go_on(B: dict, x: dict, G: list[dict], used: set) -> None:
    """Find the rest of a long table that the page breaks cut into blocks of their own."""
    form = B["rows"]
    x["more"] = []
    if len(form) < 12:
        return
    at = {a: x["rows"][b]["at"] for a, b in x["pairs"]}
    tried: set = set()
    while True:
        known = sorted(at)
        runs = [(a + 1, b) for a, b in zip([-1, *known], [*known, len(form)]) if b - a > 3]
        run = next((r for r in runs if r not in tried), None)
        if not run:
            return
        tried.add(run)
        lo, hi = run
        after, before = at.get(lo - 1), at.get(hi)
        if after and before and before < after:
            continue
        rows = _window(G, after, before, used)
        if not any(r["cells"] for r in rows):
            continue
        score, pairs = align(form[lo:hi], rows)
        filled = [b for _, b in pairs if rows[b]["cells"]]
        if score < 2.4 or len(filled) < 3:
            continue
        inside = [r for r in rows[min(filled) : max(filled) + 1] if r["cells"]]
        if len(filled) < 0.6 * len(inside):
            continue
        part = _candidate(B, G, rows, [(a + lo, b) for a, b in pairs], score / len(form), x["heading"])
        if not part["ok"]:
            continue
        x["more"].append(part)
        used |= part["used"]
        at |= {a: rows[b]["at"] for a, b in part["pairs"]}


def _assign(T: list[dict], G: list[dict], found: list[list[dict]], taken: set) -> tuple[dict[int, dict], set]:
    """Give each printed row to one catalogue table: best match first, form tables before learned ones."""
    chosen: dict[int, dict] = {}
    used: set = set(taken)
    order = [0 if not B.get("extra") else 1 if "twin" in B and not T[B["twin"]].get("extra") else 2 for B in T]
    for step in (0, 1, 2):  # the forms, their prior-period copies, then the layouts learned from filings
        phase = [i for i, o in enumerate(order) if o == step]
        open_ = [i for i in phase if "twin" not in T[i]]
        while open_:
            picks = [(x["score"], -i, x) for i in open_ if (x := _pick(found[i], used))]
            if not picks:
                break
            _, i, x = max(picks, key=lambda z: z[:2])
            chosen[-i] = x
            if _is_strong(x, T[-i]["size"]) and not _is_claimed(x, [found[j] for j in phase if "twin" in T[j]]):
                used |= x["used"]  # a lookalike keeps no other table from its rows
            open_.remove(-i)
        for i in (i for i in phase if "twin" in T[i]):  # the prior-period copy stands below the current one
            current = chosen.get(T[i]["twin"])
            below = [
                x
                for x in found[i]
                if _free(x, used)
                and (not current or x["start"] > current["start"] and x["page"] - current["page"] <= 4)
            ]
            alike = [x for x in below if x["ok"] and _repeats(x, current)]  # "Önceki Dönem" may be all its heading
            if current and (below and below[0]["score"] >= current["score"] - 0.4 or alike):
                best = below if below[0]["score"] >= current["score"] - 0.4 else alike
                x = min((x for x in best if x["score"] >= best[0]["score"] - 0.06), key=lambda x: x["start"])
                chosen[i] = x
                if _stands(T, i, chosen):
                    used |= x["used"]
            elif current:
                whole = current["used"].union(*(z["used"] for z in current.get("more", ())))
                two = _one_up(T[T[i]["twin"]], current, found[T[i]["twin"]], found[i], used - whole)
                if two:
                    chosen[T[i]["twin"]], chosen[i] = two
                    used = (used - whole) | two[0]["used"] | two[1]["used"]
                    if T[i]["twin"] not in phase:
                        _go_on(T[T[i]["twin"]], two[0], G, used)
        for i in sorted((i for i in phase if i in chosen), key=lambda i: chosen[i]["start"]):
            _go_on(T[i], chosen[i], G, taking := set(used))
            if _stands(T, i, chosen):
                used |= taking
    return chosen, used


def _is_claimed(x: dict, prior: list[list[dict]]) -> bool:
    """A reading whose columns contradict its form, over rows that a prior-period copy, chosen later, fits better.

    DENIZ's interest-rate gaps of the prior period were lost to the table of fair values that way.
    """
    return not x["ok"] and any(z["ok"] and z["score"] > x["score"] and z["used"] & x["used"] for found in prior for z in found)


def _one_up(B: dict, taken: dict, mine: list[dict], prior: list[dict], used: set) -> tuple[dict, dict] | None:
    """The current table and its prior-period copy, when the copy was taken for the current table.

    Nothing like the table stands below the one taken, but another one stands above it: EMLAK breaks
    the current table over two blocks, so the prior one below it looks more complete.
    """
    above = [
        x
        for x in mine
        if x["ok"] and x["start"] < taken["start"] and taken["page"] - x["page"] <= 2 and _free(x, used)
        and not x["used"] & taken["used"] and x["score"] >= taken["score"] - 0.4 and _is_strong(x, B["size"])
    ]
    same = [x for x in prior if x["ok"] and x["used"] & taken["used"] and _free(x, used)]
    if not above or not same:
        return None
    return max(above, key=lambda x: x["score"]), max(same, key=lambda x: x["score"])


def _whole(x: dict) -> float:
    """Share of the layout's rows found, the parts after page breaks included."""
    return min(1.0, x["coverage"] + sum(z["coverage"] for z in x.get("more", ())))


def _repeats(x: dict, current: dict | None) -> bool:
    """The prior-period copy of a table that was read: the same rows once more, right below it."""
    if not current:
        return False
    a, b = {a for a, _ in x["pairs"]}, {a for a, _ in current["pairs"]}
    return len(a & b) >= max(3, 0.8 * len(a | b)) and 0 <= x["page"] - current["page"] <= 2


def _is_strong(x: dict, size: int) -> bool:
    """Enough evidence that this is the table, not a lookalike. Short tables need more."""
    heading, coverage = x["heading"], _whole(x)
    confirmed = all(w == "başlık" for w in x["how"])
    return (
        heading >= 0.34
        and (size > 2 or heading >= 0.6)
        or size >= 14
        and coverage >= 0.7
        or confirmed
        and (
            size >= 6
            and coverage >= 0.8
            or size >= 3
            and (coverage >= 0.8 or coverage >= 0.73 and heading >= 0.18)
            or size < 3
            and coverage >= 0.995
        )
    )


def _stands(T: list[dict], i: int, chosen: dict[int, dict]) -> bool:
    """The table chosen for layout i is that table: by itself, or as the copy of a current table that is."""
    x, size, current = chosen[i], T[i]["size"], chosen.get(T[i].get("twin"))
    return _is_strong(x, size) or bool(current) and _repeats(x, current) and _is_strong(current, size)


def _extra_rows(x: dict, G: list[dict], used: set) -> list[dict]:
    """Rows the bank prints inside a known table that the catalogue does not name."""
    rows, matched = x["rows"], {b for _, b in x["pairs"]}
    last = max(matched)
    stop = last
    if "toplam" not in low(rows[last]["label"]):  # the table runs on to its total
        for b in range(last + 1, min(len(rows), last + 13)):
            if rows[b]["cells"] and "toplam" in low(rows[b]["label"]):
                stop = b
                break
    out, after = [], None
    names = {b: a for a, b in x["pairs"]}
    start = min(matched)
    group = lambda b: (rows[b]["grid"], rows[b]["header"])  # noqa: E731
    for edge, step in ((start, -1), (stop, 1)):  # the same printed block, when most of it is this table
        mine = [b for b in range(len(rows)) if group(b) == group(edge) and rows[b]["cells"]]
        if sum(b in matched for b in mine) >= max(4, 0.5 * len(mine)):
            while 0 <= edge + step < len(rows) and group(edge + step) == group(edge) and rows[edge + step]["at"] not in used:
                edge += step
            start, stop = (edge, stop) if step < 0 else (start, edge)
    for b in range(start, stop + 1):
        r = rows[b]
        after = names.get(b, after)
        columns = x["maps"].get((r["grid"], r["header"])) if r["cells"] else None
        if b in matched or not columns or r["at"] in used:
            continue
        values = {
            c: r["cells"][j] for c, j in columns.items() if j < len(r["cells"]) and r["cells"][j] is not None
        }
        if values:
            out.append(dict(after=after, label=r["label"], values=values, page=G[r["grid"]]["page"], line=r["line"], at=r["at"]))
    return out


# Other names of form rows, mostly the participation banks' words for deposits: (tables, form row, printed name)
_FUNDS = r"(ozel cari|katilim fon|katilma hesap|toplanan fon)"
_EQUITY_METHOD = re.compile(r"ozkaynak yontemine gore deger")
OTHER_NAMES = [
    ({"form-10", "form-19", "form-23"}, "Bankalar Mevduatı", re.compile(rf"^bankalar.*{_FUNDS}|{_FUNDS}.*\bbankalar")),
    ({"form-10"}, "Net Nazım Hesap Pozisyonu", re.compile(r"^net bilanco disi pozisyon")),
    ({"form-10"}, "Döviz Tevdiat Hesabı", re.compile(rf"^(diger )?{_FUNDS}")),
    ({"form-19", "form-23"}, "Diğer Mevduat", re.compile(rf"^(diger )?{_FUNDS}")),
    ({"form-10", "form-19", "form-23"}, "Krediler", re.compile(r"^(verilen )?krediler\b")),
    ({"form-10", "form-11", "form-12", "form-19"}, "Verilen Krediler", re.compile(r"^(verilen )?krediler\b")),
    ({"form-10", "form-19"}, "Türev Finansal Araçlardan Alacak", re.compile(r"^turev finansal araclardan alacak")),
    ({"form-19"}, "Toplam Aktifler", re.compile(r"^toplam varliklar$")),
    ({"form-23"}, "Verilen Krediler", re.compile(r"^(verilen )?krediler\b")),
    ({"stmt-assets"}, "4.1.1.Özkaynak Yöntemine Göre Muhasebeleştirilenler", _EQUITY_METHOD),
    ({"stmt-assets"}, "4.3.1.Özkaynak Yöntemine Göre Muhasebeleştirilenler", _EQUITY_METHOD),
    ({"form-02"}, "1.4.YASAL YEDEK AKÇELER (-)", re.compile(r"birinci tertip yasal yedek")),
    ({"form-32", "form-32-onceki"}, "Diğer", re.compile(r"^diger krediler\b")),
    ({"form-35", "form-35-onceki"}, "Toplam", re.compile(r"^toplam tuketici kredi")),
    ({"form-69"}, "Toplam", re.compile(r"^toplam gayrinakdi kredi")),
    ({"form-71", "form-71-onceki"}, "Toplam", re.compile(r"^toplam gayrinakdi kredi")),
    ({"ek-10", "ek-10-onceki"}, "Katılım Bankası", re.compile(r"^katilim bankalari")),
    ({"form-25"}, "TCMB", re.compile(r"^t\.? ?c\.? ?merkez bankasi")),
    ({"form-64"}, "BMV", re.compile(r"^bsmv\b|^banka(cilik)? ve sigorta muamele")),
    ({"ek-4", "ek-4-onceki"}, "Toplanan Fonlar", re.compile(r"^mevduat\b")),
    (
        {"form-10", "form-11", "form-12", "form-13", "form-14", "form-19", "form-23"},
        "Nakit",
        re.compile(r"^nakit deger|^(satin alinan )?cekler\W.*merkez b|^(t\.? ?c\.? ?)?merkez (bankasi|bnk)|^tcmb\b"),
    ),
    ({"form-16", "form-18"}, "TOPLAM YÜKSEK KALİTELİ", re.compile(r"toplam yklv")),
    ({"form-15", "form-17"}, "İstikrarlı mevduat", re.compile(r"^\W*\d* ?istikrarli (toplanan|katilim) fon")),
    ({"form-15", "form-17"}, "Operasyonel mevduat", re.compile(r"^\W*\d* ?operasyonel (toplanan|katilim) fon")),
    ({"form-79", "form-79-onceki"}, "DTH", re.compile(r"^doviz tevdiat")),
    ({f"form-{n}{s}" for n in ("05", "08", "70") for s in ("", "-onceki")}, "Diğer", re.compile(r"^\d* ?diger$")),
    ({f"form-{n}{s}" for n in ("05", "08", "70") for s in ("", "-onceki")}, "Sağlık ve Sosyal Hizmetler", re.compile(r"^(saglik ve )?sosyal hizm")),
]
_RENAMED = set().union(*(tables for tables, *_ in OTHER_NAMES))


@functools.lru_cache(None)
def _other_names(table_id: str, row: str) -> tuple[re.Pattern, ...]:
    """What else banks call a form row. The row is given by its name, or by how a long one begins."""
    return tuple(
        known
        for tables, name, known in OTHER_NAMES
        if table_id in tables and (row == name or len(row) > len(name) + 12 and row.startswith(name))
    )


def is_other_name(table_id: str, row: str, printed: str) -> bool:
    """Is `printed` another name of a form row?"""
    return any(known.search(low(printed)) for known in _other_names(table_id, row))


def _settle(B: dict, r: dict) -> None:
    """Put a bank's own row under the form row it is another name of, if that row is empty and in the right place."""
    form = B["rows"]
    filled = {no for no, _ in r["cells"]}
    left, last = [], -1
    for e in r["extra"]:
        after = max(last, -1 if e["after"] is None else e["after"])
        room = []
        for a in range(after + 1, len(form)):
            if form[a][0] in filled:
                break
            room.append(a)
        at = next((a for a in room if is_other_name(B["id"], form[a][1], e["label"])), None)
        if at is None:
            left.append(e)
            continue
        no, last = form[at][0], at
        filled.add(no)
        r["labels"][no] = e["label"]
        for c, v in e["values"].items():
            r["cells"][no, c], r["source"][no, c] = v, (e["page"], e["line"])
    r["extra"] = left


def read_tables(T: list[dict], G: list[dict], participation: bool) -> dict[int, dict]:
    """Read catalogue tables T from printed tables G; one result per catalogue index.

    `why` is "okundu" when the table was read, otherwise the reason it was not.
    `cells` maps (row no, column no) to the printed figure; `source` gives the
    page and line it came from.
    """
    weights = idf(T)
    segments = [_segments(g) for g in G]
    side = "K" if participation else "M"
    out = read_statements(T, G)  # the main statements first: their rows are not footnotes
    statement_rows = {at for r in out.values() for at in r.get("used", ())}
    found = [
        _candidates(B, G, segments, weights) if B.get("only", side) == side and i not in out else []
        for i, B in enumerate(T)
    ]
    chosen, used = _assign(T, G, found, statement_rows)
    for i, B in enumerate(T):
        if i in out:
            continue
        x = chosen.get(i)
        if not x:
            out[i] = dict(why="bulunamadı", cells={})
            continue
        strong = _stands(T, i, chosen)
        r = dict(
            page=x["page"],
            coverage=round(_whole(x), 2),
            heading=round(x["heading"], 2),
            how=x["how"],
            why="zayıf eşleşme" if not strong else "okundu" if x["ok"] else "/".join(sorted(set(x["how"]))),
            cells={},
            labels={},
            source={},
            headings={},  # column no -> (words printed above it, everything printed above the table)
            extra=[],
            used=x["used"],
        )
        out[i] = r
        if not x["ok"]:
            continue
        parts = [x, *x["more"]]
        r["used"] = x["used"].union(*(z["used"] for z in x["more"]))
        if strong and x["full"] < 1:  # the other period is printed as a separate table
            have = {c for m in x["maps"].values() for c in m}
            others = [
                z
                for z in found[i]
                if z["ok"]
                and abs(z["page"] - x["page"]) <= 1
                and not z["used"] & x["used"]
                and not z["used"] & used
                and z["coverage"] >= x["coverage"] - 0.2
                and z["start"] > x["start"]
                and not have & {c for m in z["maps"].values() for c in m}
            ]
            if others:
                z = min(others, key=lambda z: z["start"])
                parts.append(z)
                used |= z["used"]
                r["used"] |= z["used"]
        if not strong:
            continue
        for z in parts:
            for a, b in z["pairs"]:
                row = z["rows"][b]
                columns = z["maps"].get((row["grid"], row["header"]))
                if not row["cells"] or not columns:
                    continue
                no = B["rows"][a][0]
                # a name printed over two lines: the reading closest to the catalogue's name
                r["labels"].setdefault(no, max(row["variants"], key=lambda v: sim(B["rows"][a][1], v)))
                header = G[row["grid"]]["headers"][row["header"]]
                above = f"{G[row['grid']]['context']} {header['text']}"
                for c, j in columns.items():
                    r["headings"].setdefault(c, ((header["cols"].get(j) or {}).get("text", ""), above))
                    v = row["cells"][j] if j < len(row["cells"]) else None
                    if v is not None and (no, c) not in r["cells"]:
                        r["cells"][no, c] = v
                        r["source"][no, c] = (G[row["grid"]]["page"], row["line"])
            r["extra"] += _extra_rows(z, G, used)
        r["used"] = r["used"] | {e["at"] for e in r["extra"]}
        _settle(B, r)
    return out


# ---------------------------------------------------------------- output
def _plain(v: float) -> float | int:
    return int(v) if v == int(v) else v


def _as_printed(G: list[dict], taken: set) -> list[dict]:
    """Every printed table, or part of one, that no catalogue table claimed: the bank's own layout."""
    out = []
    for gi, g in enumerate(G):
        for a, b in _segments(g):
            rows = [(q, g["rows"][q]) for q in range(a, b)]
            free = [r for q, r in rows if r["cells"] and (gi, q) not in taken]
            if len(free) < 2:
                continue
            header = g["headers"][free[0]["header"]]
            use = [j for j in range(g["n_cols"]) if any(r["cells"][j] is not None for r in free)]
            printed = [header["cols"].get(j) or attrs("") for j in use]
            out.append(
                dict(
                    page=g["page"],
                    context=(g["context"] if a == 0 else header["text"])[-200:].strip(),
                    columns=[dict(label=c["text"], period=c["period"] or header["period"]) for c in printed],
                    rows=[
                        dict(
                            label=r["label"],
                            values=[None if r["cells"][j] is None else _plain(r["cells"][j]) for j in use],
                        )
                        for r in free
                    ],
                )
            )
    return out


def read_filing(
    capture_db: str, pdf: str, bank: str, period: str, kind: str, catalogue: list[dict] | None = None
) -> dict:
    """All footnote tables of one filing as one JSON-ready document."""
    from src.audit_reports.note_table_checks import table_status

    T = catalogue or load_catalogue()
    G = load_grids(capture_db, pdf, bank, period, kind)
    results = read_tables(T, G, bank in PARTICIPATION_BANKS)
    tables, unread, taken = [], [], set()
    for i, B in enumerate(T):
        r = results[i]
        if not r["cells"]:
            if B.get("only") in (None, "K" if bank in PARTICIPATION_BANKS else "M"):
                unread.append(dict(id=B["id"], name=B["name"], reason=r["why"]))
            continue
        taken |= r["used"]
        status, reasons = table_status(B, r)
        named = {no: label for no, label in B["rows"]}
        cols = [c for c in B["columns"] if any(k == c["no"] for _, k in r["cells"])]
        pages = {no: page for (no, _), (page, _) in r["source"].items()}
        extra = collections.defaultdict(list)
        for e in r["extra"]:
            extra[e["after"]].append(e)
        rows = []
        for a, (no, _) in enumerate(B["rows"]):
            if no in pages:
                values = [r["cells"].get((no, c["no"])) for c in cols]
                rows.append(
                    dict(
                        no=no,
                        name=named[no],
                        label=r["labels"][no],
                        page=pages[no],
                        values=[None if v is None else _plain(v) for v in values],
                    )
                )
            for e in extra.get(a, ()):  # printed by the bank, unknown to the catalogue
                values = [e["values"].get(c["no"]) for c in cols]
                rows.append(
                    dict(
                        no=None,
                        name=None,
                        label=e["label"],
                        page=e["page"],
                        values=[None if v is None else _plain(v) for v in values],
                    )
                )
        tables.append(
            dict(
                id=B["id"],
                name=B["name"],
                section=B["section"],
                page=r["page"],
                status=status,
                reasons=reasons,
                columns=[
                    dict(
                        no=c["no"],
                        label=c["label"],
                        printed=r["headings"][c["no"]][0],  # the bank's own words above the column
                        period=c.get("period") or B["period"],
                    )
                    for c in cols
                ],
                rows=rows,
            )
        )
    return dict(
        bank=bank,
        period=period,
        kind=kind,
        reader=READER_VERSION,
        tables=tables,
        other_tables=_as_printed(G, taken),
        unread=unread,
    )
