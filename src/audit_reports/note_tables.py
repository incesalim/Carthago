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
import json
import math
import re
from pathlib import Path

from src.audit_reports.note_table_grid import load_grids
from src.audit_reports.note_table_headers import attrs, low, sim, toks
from src.audit_reports.statement_tables import read_statements

READER_VERSION = "note-tables-3"
CATALOGUE = Path(__file__).with_name("note_table_catalogue.json")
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
        t["rows"] = [(r["no"], r["label"]) for r in t["rows"]]
        if "prior_of" in t:
            t["twin"] = index[t["prior_of"]]
    return tables


def align(TB, rows, s0=0):
    """local alignment of template rows with printed rows (order kept)"""
    n, m = len(TB), len(rows) - s0
    if m <= 0:
        return 0, []
    H = [[0.0] * (m + 1) for _ in range(n + 1)]
    P = [[0] * (m + 1) for _ in range(n + 1)]
    best = (0, 0, 0)
    for i in range(1, n + 1):
        t = TB[i - 1][1]
        for j in range(1, m + 1):
            r = rows[s0 + j - 1]
            s = max(sim(t, v) for v in r["variants"])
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
    return s, [(a, b) for a, b in out if max(sim(TB[a][1], v) for v in rows[b]["variants"]) >= 0.5]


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


def _candidate(
    B: dict, G: list[dict], rows: list[dict], pairs: list, coverage: float, heading: float
) -> dict:
    """One reading of catalogue table B: which printed column is which, and how sure that is."""
    groups: dict = {}
    for a, b in pairs:
        if rows[b]["cells"]:
            groups.setdefault((rows[b]["grid"], rows[b]["header"]), []).append((a, b))
    maps, how, mapped = {}, [], 0
    for (g, h), pp in groups.items():
        header = G[g]["headers"][h]
        use, M, labels = usable(rows, pp if len(pp) > 1 else pairs, G[g]["n_cols"])
        use = trim(use, M, len(B["cols"]), header, labels)
        period = collections.Counter(B["row_periods"][a] for a, _ in pp).most_common(1)[0][0]
        columns, why = mapcols(B, header, use, period)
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


def _candidates(B: dict, G: list[dict], segments: list, weights: dict) -> list[dict]:
    """Every place in the filing where the row names of catalogue table B are printed."""
    size, found = len(B["rows"]), []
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
                if "karsi taraf kredi riski" in low(text[-260:]) and not counterparty and size > 8:
                    heading -= 0.4
                start = 0
                for _ in range(4):  # the same row names may be printed again further down
                    s, pairs = align(B["rows"], rows, start)
                    if not pairs or s < 0.5:
                        break
                    start = pairs[-1][1] + 1
                    pairs = rescue(B["rows"], rows, pairs)
                    if s / size < (0.3 if size >= 8 else 0.45) or not any(rows[b]["cells"] for _, b in pairs):
                        continue
                    x = _candidate(B, G, rows, pairs, s / size, heading)
                    x["score"] -= 0.02 * join
                    found.append(x)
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


def _assign(T: list[dict], found: list[list[dict]], taken: set) -> tuple[dict[int, dict], set]:
    """Give each printed row to one catalogue table: best match first, form tables before learned ones."""
    chosen: dict[int, dict] = {}
    used: set = set(taken)
    for learned in (False, True):
        phase = [i for i, B in enumerate(T) if bool(B.get("extra")) == learned]
        open_ = [i for i in phase if "twin" not in T[i]]
        while open_:
            picks = [(x["score"], -i, x) for i in open_ if (x := _pick(found[i], used))]
            if not picks:
                break
            _, i, x = max(picks, key=lambda z: z[:2])
            chosen[-i] = x
            used |= x["used"]
            open_.remove(-i)
        for i in (i for i in phase if "twin" in T[i]):  # the prior-period copy stands below the current one
            current = chosen.get(T[i]["twin"])
            below = [
                x
                for x in found[i]
                if _free(x, used)
                and (not current or x["start"] > current["start"] and x["page"] - current["page"] <= 4)
            ]
            if below and current and below[0]["score"] >= current["score"] - 0.4:
                x = min(
                    (x for x in below if x["score"] >= below[0]["score"] - 0.06), key=lambda x: x["start"]
                )
                chosen[i] = x
                used |= x["used"]
    return chosen, used


def _is_strong(x: dict, size: int) -> bool:
    """Enough evidence that this is the table, not a lookalike. Short tables need more."""
    heading, coverage = x["heading"], x["coverage"]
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
    for b in range(min(matched), stop + 1):
        r = rows[b]
        after = names.get(b, after)
        columns = x["maps"].get((r["grid"], r["header"])) if r["cells"] else None
        if b in matched or not columns or r["at"] in used:
            continue
        values = {
            c: r["cells"][j] for c, j in columns.items() if j < len(r["cells"]) and r["cells"][j] is not None
        }
        if values:
            out.append(dict(after=after, label=r["label"], values=values, page=G[r["grid"]]["page"], line=r["line"]))
    return out


# Other names of form rows, mostly the participation banks' words for deposits: (tables, form row, printed name)
_FUNDS = r"(ozel cari|katilim fon|katilma hesap|toplanan fon)"
OTHER_NAMES = [
    ({"form-10", "form-19", "form-23"}, "Bankalar Mevduatı", re.compile(rf"^bankalar.*{_FUNDS}|{_FUNDS}.*\bbankalar")),
    ({"form-10"}, "Döviz Tevdiat Hesabı", re.compile(rf"^(diger )?{_FUNDS}")),
    ({"form-19", "form-23"}, "Diğer Mevduat", re.compile(rf"^(diger )?{_FUNDS}")),
    ({"form-10", "form-19", "form-23"}, "Krediler", re.compile(r"^(verilen )?krediler\b")),
    ({"form-10", "form-19"}, "Verilen Krediler", re.compile(r"^(verilen )?krediler\b")),
    ({"form-10", "form-19"}, "Türev Finansal Araçlardan Alacak", re.compile(r"^turev finansal araclardan alacak")),
    ({"form-19"}, "Toplam Aktifler", re.compile(r"^toplam varliklar$")),
    ({"form-23"}, "Verilen Krediler", re.compile(r"^(verilen )?krediler\b")),
    ({"form-25"}, "TCMB", re.compile(r"^t\.? ?c\.? ?merkez bankasi")),
    ({"form-64"}, "BMV", re.compile(r"^bsmv\b|^banka(cilik)? ve sigorta muamele")),
    ({"ek-4", "ek-4-onceki"}, "Toplanan Fonlar", re.compile(r"^mevduat\b")),
]


def is_other_name(table_id: str, row: str, printed: str) -> bool:
    return any(table_id in tables and row == name and known.search(low(printed)) for tables, name, known in OTHER_NAMES)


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
    chosen, used = _assign(T, found, statement_rows)
    for i, B in enumerate(T):
        if i in out:
            continue
        x = chosen.get(i)
        if not x:
            out[i] = dict(why="bulunamadı", cells={})
            continue
        strong = _is_strong(x, len(B["rows"]))
        r = dict(
            page=x["page"],
            coverage=round(x["coverage"], 2),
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
        parts = [x]
        if x["full"] < 1:  # the other period is printed as a separate table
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
