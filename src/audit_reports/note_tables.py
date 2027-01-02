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

from src.audit_reports.note_table_grid import load_grids, subject_of, weights_so_far
from src.audit_reports.note_table_headers import MON, attrs, bare, low, sim, toks
from src.audit_reports.statement_tables import read_statements

READER_VERSION = "note-tables-18"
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
        t["added"] = {r["no"] for r in t["rows"] if r.get("added")}
        at = {r["no"]: a for a, r in enumerate(t["rows"])}
        t["under"] = {at[r["no"]]: at[r["under"]] for r in t["rows"] if "under" in r}
        t["parts"] = {at[r["no"]]: at[r["part_of"]] for r in t["rows"] if "part_of" in r}
        t["rows"] = [(r["no"], r["label"]) for r in t["rows"]]
        if "prior_of" in t:
            t["twin"] = index[t["prior_of"]]
    return tables


_SIDES = (  # the two sides of a name, and whether one of them alone is another row than both
    (re.compile(r"\balim"), re.compile(r"\bsatim"), True),
    (re.compile(r"\balinan\b"), re.compile(r"\b(odenen|verilen)\b"), False),
    (re.compile(r"\balacaklar\b"), re.compile(r"\bborclar\b"), False),
    (re.compile(r"\b(zarar\w*|k/z\W?a?) yansitilan"), re.compile(r"\bkapsamli gelir\w* yansitilan"), False),
    (re.compile(r"\b(yil|ay)\w* (daha )?(az|kisa)\b|\b(yila|aya) kadar\b"), re.compile(r"\b(yil|ay)\w* (daha )?(fazla|cok|uzun)\b|\b(yil|ay)\w* (ve )?uzeri"), False),
)


# rows that are alike and yet hold more or less than the form row: they stay the bank's own
_NOT_IT = (
    (re.compile(r"\bmerkez (bankasi|bnk)$|\btcmb$"), re.compile(r"(merkez (bankasi|bnk)|tcmb)\b.*\bbankalar$")),
    (re.compile(r"^gayrimenkul ipotegi"), re.compile(r"\b(ikamet|ticari) amacli\b")),
    (re.compile(r"\b(ikamet|ticari) amacli gayrimenkul"), re.compile(r"^(?!.*\b(ikamet|ticari) amacli\b).*gayrimenkul ipotegi")),
    (re.compile(r"^gercege uygun deger farki|^turev finansal (varlik|yukumluluk)l[ae]r$"), re.compile(r"^turev finansal (varlik|yukumluluk)l[ae]r[iı]n gercege uygun")),
    (re.compile(r"guvence hizmet|denetim disi diger"), re.compile(r"guvence hizmet.*\bve\b.*denetim disi")),
)


def more_or_less(name: str, printed: str) -> bool:
    """Is the printed row two rows of the form in one ("T.C. Merkez Bankası ve Diğer Bankalar"), or half of one?"""
    a, b = low(name).strip(), low(printed).strip(" *()0123456789")
    return any(one.search(a) and other.search(b) for one, other in _NOT_IT)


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


_LETTERS_IN = re.compile(r"\W*(?:(tp|tl|turk lirasi)|(yp|yabanci para)) teminat mektup")


def _alike(name: str, printed: str) -> float:
    """How alike the name of a form row and a printed name are, 0 to 1."""
    if letters := _LETTERS_IN.match(low(name)):  # "Avans teminat mektupları" are in neither currency (ALNTF)
        same = _LETTERS_IN.match(low(printed))
        return 1.0 if same and bool(same[1]) == bool(letters[1]) else 0.0
    s = sim(name, printed)
    if s < 0.94:
        own, short = bare(name), bare(printed)
        if own != name or short != printed:
            without = sim(own, short)
            s = max(s, 0.94 * without) if without >= 0.7 else s
    if s < 0.3:
        return s
    if opposed(name, printed):
        return 0.0
    # "Finansal varlıklar" are all of them, not the "Diğer finansal varlıklar"
    return s if _is_other(name) == _is_other(printed) else 0.8 * s


@functools.lru_cache(None)
def _is_other(name: str) -> bool:
    return re.match(r"dig(er\b|\.)", low(bare(name))) is not None


def _names(TB: list, rows: list[dict], known: dict) -> list[tuple]:
    """The names each printed row may have.

    Where the lines around a row make it exactly a row of the form, that is its name, and those lines are not free
    for the rows beside it: "Krediler" / "İtfa edilmiş maliyeti ile ölçülen" / "Finansal varlıklar (net)" are two rows.
    """
    names = [r["variants"] for r in rows]
    sure: dict[int, tuple[float, int]] = {}
    for q, r in enumerate(rows):
        if len(names[q]) > 1 and r["cells"] and "lines" in r:
            fit = [max(_vector(TB, x, known)) for x in names[q]]
            best = max(range(len(fit)), key=lambda v: fit[v])
            enough = 0.97 if r["lines"][best][1] else 0.9  # the line below more often starts the next name
            if best and fit[best] >= enough and fit[best] > fit[0] + 0.05:
                sure[q] = (fit[best], best)
    lines = lambda q, v: range(q - rows[q]["lines"][v][0], q + rows[q]["lines"][v][1] + 1)  # noqa: E731
    taken: dict[int, int] = {}
    for q, (_, best) in sorted(sure.items(), key=lambda t: (-t[1][0], t[0])):
        if not any(k in taken for k in lines(q, best)):
            names[q] = (names[q][best],)
            taken |= dict.fromkeys(lines(q, best), q)
    for q, r in enumerate(rows):
        if len(names[q]) > 1 and "lines" in r:
            names[q] = tuple(x for v, x in enumerate(names[q]) if not any(k in taken for k in lines(q, v) if k != q)) or names[q][:1]
    return names


def _vector(TB: list, printed: str, known: dict) -> list[float]:
    if printed not in known:
        known[printed] = [_alike(name, printed) for _, name in TB]
    return known[printed]


def _likeness(TB, rows, known=None, table_id="", way=None):
    """How alike each template row (first index) and each printed row (second) are."""
    known = {} if known is None else known  # a printed name, or all names of a printed row -> its likeness to every row
    out = []
    free = _names(TB, rows, known) if way is None else [r.get("ways", (r["variants"],) * 3)[way] for r in rows]
    for names, r in zip(free, rows):
        v = (*names, bool(r["cells"]))
        if v not in known:
            known[v] = [max(t) for t in zip(*(_vector(TB, x, known) for x in names))]
            for a, (_, name) in enumerate(TB) if table_id in _RENAMED and r["cells"] else ():
                same = [x for x in v[:-1] if is_other_name(table_id, name, x)] if _other_names(table_id, name) else []
                if same:  # "Diğer Mevduat" is "Diğer Özel Cari Hesap ..." before it is "Toplanan Fonlar"
                    first = low(name).split()[0]
                    sure = 1.0 if table_id == "ek-kur" else 0.9 if any(low(x).split()[:1] == [first] for x in same) else 0.8
                    known[v][a] = max(known[v][a], sure)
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
        if q and not r["cells"] and rows[q - 1]["cells"] and rows[q - 1]["label"] == r["label"]:
            for t in like:  # "… ihraç primleri 1.145.595" / "… ihraç primleri" / "(Geçici Madde 4 kapsamında olanlar) -" (KLNMA)
                t[q] = 0.0
        if not r["cells"] or not q or rows[q - 1]["cells"]:
            continue
        begun = []
        for b in range(q - 1, max(-1, q - 4), -1):
            if rows[b]["cells"]:
                break
            begun.append(b)
        named = _named(like, q)
        for b in begun:
            for a in named if len(named) == 1 else ():  # a heading and a row of the form may have one name
                if like[a][b] < 0.95:  # else it is that very row, a heading over this one
                    like[a][b] = 0.0
            if "ways" in r and len(its := _named(like, b)) == 1 and like[its[0]][q] >= 0.5 and like[its[0]][b] < 0.95:
                like[its[0]][b] = 0.0  # a long name on several lines, whose last word alone is like another row
    return like


def _named(like: list, q: int) -> list[int]:
    """The rows of the form a printed row is most like."""
    best = max(t[q] for t in like)
    return [a for a, t in enumerate(like) if t[q] == best] if best >= 0.5 else []


def _one_way(TB: list, rows: list[dict], like: list, known: dict, table_id: str) -> list:
    """The likeness with long names read the same way in every row, if the table makes sense like that."""
    if not any("ways" in r for r in rows):
        return like
    ways = [_figures_first(rows, _likeness(TB, rows, known, table_id, way)) for way in range(3)]
    read = [align(TB, rows, 0, x) for x in ways]
    named = [sum(x[a][b] for a, b in pairs if rows[b]["cells"]) for x, (_, pairs) in zip(ways, read)]
    best = max(range(3), key=lambda w: (round(named[w], 6), read[w][0]))
    if read[best][0] < 0.9 * align(TB, rows, 0, like)[0]:
        return like
    found = {b for _, b in read[best][1]}  # a row the common way leaves without a name is read in its own way
    sure = {q for q, names in enumerate(_names(TB, rows, known)) if len(names) == 1 and names != rows[q]["variants"]}
    own = [bool(r["cells"]) and q not in found or q in sure for q, r in enumerate(rows)]
    return [[o if mine else w for w, o, mine in zip(*x, own)] for x in zip(ways[best], like)]


def idf(T):
    """Weight of each heading word: rare words identify a table."""
    n = len(T)
    c = collections.Counter(t for B in T for t in toks(" ".join(B["heading"])))
    return {t: math.log(1 + n / x) for t, x in c.items()}


def hscore(B, text, W):
    """Share of the catalogue heading found in the text printed above a table."""
    H = toks(" ".join(B["heading"]))
    text = re.sub(r"\bKKR\b", "KKR karşı taraf kredi riski", text)  # "… Risk Ağırlıklarına Göre KKR" (TFKB)
    X = toks(re.sub(r"\b([Gg]ayr[iı]) ([Nn]akd)", r"\1\2", text))  # one word in the form, two in many reports (ANADOLU)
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
    if any(x["bucket"] and not x["weight"] and y["weight"] and not y["bucket"] for x, y in ((a, b), (b, a))):
        return True  # HSBC: five of the nine risk weights were taken for the five remaining maturities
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


def _one_name_each(P: list[dict]) -> list[dict]:
    """"TP", "YP" and "Toplam" printed a little beside their figures: two fall on one column and none on another (`QNBFB`).

    As many names as columns, read from left to right, name one column each.
    """
    said = [re.findall(r"\b(?:tp|yp|toplam)\b", low(p["text"])) for p in P]
    names = [name for some in said for name in some]
    if len(names) != len(P) or all(len(some) == 1 for some in said) or len(P) % 3 or names != ["tp", "yp", "toplam"] * (len(P) // 3):
        return P
    return [dict(attrs(name), period=p["period"]) for name, p in zip(names, P)]


def mapcols(B, h, use, tper=None):
    """template column -> printed column for one header; None when the header contradicts every reading.
    returns (map, how) with how = 'başlık' (header confirms), 'sıra' (no header information), or a reason"""
    use = [k for k in use if (h["cols"].get(k) or {}).get("period") != "2014"]  # own funds: the amount under the rule of before 2014
    A = [dict(B["at"][c], bper=tper or B["period"]) for c in B["cols"]]
    P = _one_name_each([h["cols"].get(k) or attrs("") for k in use])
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
    if _two_of_each(A, P):
        return None, "başlık belirsiz"
    other_order = n == m > 5 and _another_order(A, P, ok, ev)
    if n == m and all(ok[i][i] for i in range(n)) and not other_order:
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
        and not other_order
    ]
    here = [dict(a, period=None, bper=None) for a in A]  # that all are "Cari Dönem" tells no two columns apart
    if n != m and len({a["period"] or a["bper"] for a in A}) == 1:  # "1. Seviye" is not "Kayıtlı Değeri", though both are of this period
        p = [(i, j) for i, j in p if not (A[i]["tokens"] and P[j]["tokens"]) or evid(here[i], dict(P[j], period=None)) >= 0.3]
    if other_order and len(p) < n * 0.5 and all(ok[i][i] for i in range(n)):
        # ISCTR names two columns alike and runs two others together: the page check puts them right from here
        return dict(zip(B["cols"], use)), "sıra+"
    if not p:
        return None, "başlık çelişiyor" if known else f"sütun {m}≠{n}"
    if len(p) < min(n, m) * 0.5:
        return None, "başlık yetersiz"

    def alike(i, j):
        named = A[i]["tokens"] and P[j]["tokens"]
        return ok[i][j] and (evid(here[i], P[j]) if named else ev[i][j]) >= 0.3

    p = _fill_between(p, n, m, alike)
    return {B["cols"][i]: use[j] for i, j in p}, "başlık"


def _another_order(A: list[dict], P: list[dict], ok: list[list[bool]], ev: list[list[float]]) -> bool:
    """As many printed columns as the form has, but some of them are other columns of the form.

    DENIZ 2023Q4 prints 17 risk classes like the form, two of them for its one class of mortgages
    and none for securitisations, and the last two the other way round.
    """
    n = len(A)
    if not all(a["tokens"] and p["tokens"] or a["total"] and p["total"] for a, p in zip(A, P)):
        return False
    elsewhere = 0
    for j in range(n):
        best = max((i for i in range(n) if ok[i][j]), key=lambda i: ev[i][j], default=j)
        elsewhere += best != j and ev[best][j] >= max(1.0, ev[j][j] + 0.5)
    return elsewhere >= 2


def _two_of_each(A: list[dict], P: list[dict]) -> bool:
    """Two printed columns for each of the form's two, current and prior: which of them is meant, no heading says.

    TEB splits its derivatives into trading and hedging, each for two periods; the form has one column a period.
    """
    if len(A) != 2 or {a["period"] for a in A} != {"cari", "onceki"} or A[0]["tokens"] != A[1]["tokens"]:
        return False
    count = collections.Counter(p["period"] for p in P)
    return count["cari"] == count["onceki"] == 2 == len(P) / 2 and not any(p["total"] for p in P)


def _fill_between(pairs: list[tuple[int, int]], n: int, m: int, alike) -> list[tuple[int, int]]:
    """Add the columns that stand between two known ones, if the form and the page have equally many there.

    ZIRAATK prints "Kalemlerin TMS uyarınca değerlenmiş tutarı" over "Kredi riskine tabi" and
    the form does not: too little in common to be sure of it alone, enough between its neighbours.
    """
    known = sorted(pairs)
    if any(b[1] <= a[1] for a, b in zip(known, known[1:])):
        return pairs
    out = list(pairs)
    for (i0, j0), (i1, j1) in zip([(-1, -1), *known], [*known, (n, m)]):
        if i1 - i0 == j1 - j0 > 1:
            between = [(i0 + k, j0 + k) for k in range(1, i1 - i0)]
            out += between if all(alike(i, j) for i, j in between) else []
    return out


def _tl_fc_total(B: dict, columns: dict, use: list[int], rows: list[dict]) -> dict | None:
    """The six columns TP, YP, Toplam of two periods, where the headings named only some of them.

    DUNYAK 2024Q2 heads the prior period "TP TP TP"; HAYATK 2023Q3 calls it "Cari Dönem" too, and its
    total was taken for the current one. The first two columns and the sum in every row name the others.
    """
    order = [(B["at"][c]["period"], B["at"][c]["currency"] or ("toplam" if B["at"][c]["total"] else None)) for c in B["cols"]]
    if order != [(p, k) for p in ("cari", "onceki") for k in ("tp", "yp", "toplam")] or len(use) != 6 or not 3 <= len(columns) < 6:
        return None
    whole = dict(zip(B["cols"], use))
    if any(columns.get(c) != whole[c] for c in B["cols"][:2]):
        return None
    cells = [[r["cells"][j] or 0 for j in use] for r in rows]
    holds = all(abs(v[k] + v[k + 1] - v[k + 2]) <= 2 for v in cells for k in (0, 3))
    return whole if holds and sum(v[2] != 0 for v in cells) >= 5 else None


def _without_opening(B: dict, use: list[int], rows: list[dict]) -> list[int]:
    """TP, YP, Toplam of a third date to the right of the two: the opening balances after a restatement (KUVEYT 2020Q4)."""
    kinds = [B["at"][c]["currency"] or ("toplam" if B["at"][c]["total"] else None) for c in B["cols"]]
    filled = [j for j in use if any(abs(r["cells"][j] or 0) > 99 for r in rows)]  # the outline number "3.1" stands in a column
    if kinds != ["tp", "yp", "toplam"] * 2 or len(filled) != 9:
        return use
    cells = [[r["cells"][j] or 0 for j in filled] for r in rows]
    holds = all(abs(v[k] + v[k + 1] - v[k + 2]) <= 2 for v in cells for k in (0, 3, 6))
    return filled[:6] if holds and sum(v[8] != 0 for v in cells) >= 5 else use


def _by_currency(B: dict, header: dict, columns: dict) -> bool:
    """The page splits these columns by currency and the form does not: another table with rows of the same names.

    ODEA's balance sheet (TP, YP, Toplam) looks like the table of risk amounts, HSBC's
    interest rates (Avro, ABD Doları) like the table of fair values.
    """
    if any(B["at"][c]["currency"] for c in columns):
        return False
    named = {k: attrs(" ".join(c.get("text", "").split()[-2:]))["currency"] for k, c in header["cols"].items()}
    mine = {named.get(k) for k in columns.values()} - {None}
    # one of two halves is no whole either: ATBANK's TP and YP columns of a form that has "Cari Dönem" alone
    return len(mine) > 1 or bool(mine) and bool(set(named.values()) - mine - {None})


_MONTHS = {m[:6] for m in MON}


def _by_period(B: dict, header: dict, columns: dict) -> bool:
    """The page prints two periods where the form names two subjects of one period: rows alike, another table.

    BURGAN's loans by region (31 Aralık 2025, 31 Aralık 2024) look like "Alacak tutarı, Özel karşılık" by region.
    """
    form = [B["at"][c] for c in B["cols"]]
    if len(form) < 2 or any(a["period"] or not a["tokens"] for a in form):
        return False
    printed = header["cols"].values()
    if {h["period"] for h in printed if h["period"] in _BOTH} != set(_BOTH):
        return False
    if all(a["group"] for a in form):  # "Nakdi, G. nakdi" of the group's loans; its deposits print "Cari, Önceki" there
        return not any(h["group"] for h in printed)
    return not any(h["tokens"] - _MONTHS for h in printed)


def usable(rows, pairs, n):
    """Printed columns that carry figures in the matched rows; note references dropped."""
    M = [rows[b]["cells"] for a, b in pairs if rows[b]["cells"]]
    use = [j for j in range(n) if any(j < len(c) and c[j] is not None for c in M)]
    for j in list(use):
        v = [c[j] for c in M if j < len(c) and c[j] is not None]
        if len(M) >= 4 and len(v) <= 0.34 * len(M) and all(0 < abs(x) <= 60 and x == int(x) for x in v):
            use.remove(j)
    return use, M, [rows[b]["label"] for a, b in pairs if rows[b]["cells"]]


def _starts(text: str) -> int | None:
    """The month in which the span printed over a column starts: 7 for "01.07.2026 30.09.2026"."""
    m = re.search(rf"\b0?1[./ ]+(?:(\d\d)[./ ]+20\d\d|({'|'.join(MON)}))", low(text))
    return None if not m else int(m[1]) if m[1] else MON.index(m[2]) + 1


def trim(use, M, k, h, labels=None):
    """drop printed row numbers, outline codes, note references and the last quarter beside the year to date"""
    use = list(use)
    hc = h["cols"]
    if len(use) > k:
        starts = {j: _starts((hc.get(j) or {}).get("text", "")) for j in use}
        if 1 in starts.values():
            use = [j for j in use if starts[j] not in (4, 7, 10)]
    if labels and len(use) > 1:  # the outline code itself was captured as a figure
        q = [
            (c[use[0]], re.match(r"\s*(\d+(?:\.\d+)?)", l))
            for c, l in zip(M, labels)
            if c[use[0]] is not None
        ]
        same = [abs(float(m[1]) - v) < 1e-6 for v, m in q if m]
        # TFKB centres the number beside names of two lines: only the names of one line begin with it
        rising = len(same) >= 4 and all(same) and all(a < b <= 99 for (a, _), (b, _) in zip(q, q[1:]))
        if len(q) >= 2 and sum(same) >= 0.7 * len(q) or rising:
            use = use[1:]
    hc = h["cols"]
    sig = lambda j: tuple(
        (hc.get(j) or {}).get(x) for x in ("period", "currency", "bucket", "group", "weight", "total", "class")
    )
    cnt = collections.Counter(map(sig, use))
    named = lambda j: any(sig(j)) and not (len(use) > k and (cnt[sig(j)] > 1 or j == use[0]))
    if len(use) > 2:  # "1  Özel Sermaye …", "2  Borsada …", "3  Diğer …": the bank's row numbers (GARAN ek-696)
        v = [c[use[0]] for c in M if c[use[0]] is not None]
        steps = sum(q - p in (1, 2) for p, q in zip(v, v[1:]))
        # ICBCT numbers 18 risk classes and prints the 16th and the 17th the other way round
        if len(v) > 2 and v[0] in (1, 2) and (steps == len(v) - 1 or len(v) >= 10 and steps >= 0.8 * len(v) and len(set(v)) == len(v)):
            use = use[1:]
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

    def nm(s):
        s = re.sub(r"^\s*([\divx]+([.)]\d*)+\s*|\d{1,2}\s+(?=[a-z]{3}))", "", low(s))  # "1.2. Nakit", "2 Nakit"
        return re.sub(r"\W+", "", re.sub(r"\(\W*\d{0,2}\W*\)", "", s))

    if not p:
        return p
    lo, hi = p[0][1], p[-1][1]
    a0, a1 = p[0][0], p[-1][0]
    pn = collections.defaultdict(list)
    tn = collections.defaultdict(list)
    blocks = {rows[b].get("grid") for _, b in p}
    for j in range(max(0, lo - 2), min(len(rows), hi + 3)):
        if rows[j]["cells"] and rows[j].get("grid") in blocks:
            for name in {nm(x) for x in (rows[j]["label"], *rows[j].get("variants", ()))}:  # over two lines, too
                pn[name].append(j)
    short = len(TB) <= 20  # a short form is one list, whatever order a bank prints it in
    for a in range(0 if short else max(0, a0 - 2), len(TB) if short else min(len(TB), a1 + 3)):
        tn[nm(TB[a][1])].append(a)
    out = {a: b for a, b in p}
    for n, A in sorted(tn.items(), key=lambda t: len(t[0])):  # the longer of two names a row has decides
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
        if rows[b]["cells"] and n in tn and a not in tn[n] and b not in pn.get(nm(TB[a][1]), ()):
            del out[a]
    return sorted(out.items())


# ---------------------------------------------------------------- finding the tables
def _down_to_total(form: list, rows: list[dict], pairs: list) -> list:
    """Add the closing total where a bank prints many risk classes of its own between the form's last rows and it."""
    a, b = pairs[-1]
    last = len(form) - 1
    if not 0 < last - a <= 3 or not low(form[last][1]).startswith("toplam") or len(pairs) < 0.6 * last:
        return pairs
    for k in range(b + 1, len(rows)):
        if rows[k]["grid"] != rows[b]["grid"] or rows[k]["cells"] and rows[k]["header"] != rows[b]["header"]:
            return pairs
        if rows[k]["cells"] and re.match(r"\W*(\d+\W+)?(genel )?toplam", low(rows[k]["label"])):
            if sim(form[last][1], rows[k]["label"]) < 0.95:
                return pairs
            return rescue(form, rows, [*pairs, (last, k)])
    return pairs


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


def _between_columns(use: list[int], M: list[list], heads: dict) -> tuple[int, int] | None:
    """A printed column that is none, and the one after it: figures centred under several columns at once.

    The funding ratio prints the derivatives once for all four maturities (`GARAN`, `VAKBN`, `ISCTR`), a little beside
    each of them. Such rows hold nothing else but their total. One such row is enough if the column has its
    neighbour's heading (`TSKB`).
    """
    bucket = lambda j: (heads.get(j) or {}).get("bucket")  # noqa: E731
    found = []
    for x, y in zip(use[1:-2], use[2:-1]):
        own = [c for c in M if c[x] is not None]
        alone = all(not any(c[j] for j in use[:-1] if j != x) and c[y] is None for c in own)
        if len(own) >= (1 if bucket(x) and bucket(x) == bucket(y) else 2) and alone and sum(c[y] is not None for c in M) > len(own):
            found.append((x, y))
    return found[0] if len(found) == 1 else None


def _moved(row: dict, x: int, y: int) -> dict:
    if not row["cells"] or row["cells"][x] is None:
        return row
    cells = list(row["cells"])
    cells[x], cells[y] = None, cells[x]
    return dict(row, cells=cells)


def _one_period(B: dict, header: dict, use: list[int], period: str | None) -> tuple[dict[int, int], str] | None:
    """A note of two columns, this period and the one before, of which the bank prints one (ATBANK, BURGAN, ALNTF).

    Its heading may name the period; where none is printed the report's own is meant.
    """
    at = {a["period"]: c for c, a in B["at"].items()}
    if len(use) != 1 or len(B["at"]) != 2 or at.keys() != {*_BOTH}:
        return None
    over = header["cols"].get(use[0]) or attrs("")
    said = over["period"] or header["period"] or period
    if over["currency"] or said not in (None, *_BOTH):
        return None
    return {at[said or "cari"]: use[0]}, "başlık" if said else "sıra"


_PROFIT, _EQUITY = re.compile(r"gelir|tablosu|\bkar\w{0,3}\b"), re.compile(r"ozkaynak")
_CHANGE = re.compile(r"deger (?:(?P<down>kayb)|kaz[ae]n|artis)")


def _foreign_currency_rises(above: str) -> bool:
    """Is the case described last "TL %10 değer kaybederse", or "yabancı paralar TL karşısında %10 değer kazanırsa"?"""
    text = low(above)
    last = max(_CHANGE.finditer(text), key=lambda m: m.start(), default=None)
    if last is None:
        return False
    before = text[max(0, last.start() - 200) : last.start()]
    lira, foreign = re.search(r"\btl\W?n?in\b|lirasi\W?n?in\b", before), re.search(r"\btl\W{0,2}(ye |ya )?kars", before)
    return bool(lira if last["down"] else foreign and not lira)


def _currency_effect(B: dict, header: dict, use: list[int], above: str) -> tuple[dict[int, int], str] | None:
    """"Kur riskine duyarlılık" as most banks print it: the effect on the profit and on the equity, for each period.

    Read as the effect of a dearer foreign currency, which the words above the table, or its columns ("%10 artış"), must say.
    The same table for a dearer lira has the other sign and is left to the tables kept as printed (ATBANK prints both).
    """
    if B["id"] != "ek-kur" or not _foreign_currency_rises(above[-900:]):
        return None
    printed = {j: header["cols"].get(j) or attrs("") for j in use}
    sides: dict = {}
    for j, c in printed.items():
        if "azalis" not in low(c.get("text") or ""):
            sides.setdefault(c["period"] or header["period"], []).append((j, low(c.get("text") or "")))
    if not sides.keys() <= {*_BOTH} or any(len(pair) != 2 for pair in sides.values()):
        return None
    at, named = {}, set()
    for period, pair in sides.items():
        said = [{k for k, words in enumerate((_EQUITY, _PROFIT)) if words.search(text)} for _, text in pair]
        equity = [0 in s for s in said]
        if all(equity) or equity[0]:
            return None
        named |= {k for s in said for k in s}
        at.update({(0, period): pair[0][0], (1, period): pair[1][0]})
    if named != {0, 1}:
        return None
    return {c: at[k] for c, k in zip(B["core"], ((0, "cari"), (0, "onceki"), (1, "cari"), (1, "onceki"))) if k in at}, "başlık"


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
        use = _without_opening(B, use, [rows[b] for _, b in pp])
        every, use = use, trim(use, M, len(B["cols"]), header, labels)
        if len(use) == len(B["cols"]) + 1 and (between := _between_columns(use, M, header["cols"])):
            rows = [_moved(r, *between) if (r["grid"], r["header"]) == (g, h) else r for r in rows]
            every = use = [j for j in use if j != between[0]]
        period = collections.Counter(B["row_periods"][a] for a, _ in pp).most_common(1)[0][0]
        if len({p for p in B["row_periods"] if p}) > 1:  # its rows name both periods: the "Cari Dönem" over them is the first row's (BURGAN)
            period, header = None, dict(header, period=None, cols={j: dict(c, period=None) for j, c in header["cols"].items()})
        columns, why = (
            _currency_effect(B, header, every, f"{G[g]['context']} {' '.join(r['label'] for r in rows[: pp[0][1]] if r['cells'] is None)}")
            or _one_period(B, header, use, period)
            or mapcols(B, header, use, period)
        )
        if columns and len(every) > len(B["cols"]) and not any(a["period"] or a["currency"] for a in B["at"].values()):
            # a column too many: which one the form lacks, the headings say better than an empty column does
            whole, said = mapcols(B, header, every, period)
            if whole and said == "başlık" and len(whole) >= max(3, len(columns)):
                columns, why = whole, said
        if columns and (six := _tl_fc_total(B, columns, use, [rows[b] for _, b in pp])):
            columns = six
        if columns and _by_currency(B, header, columns):
            columns, why = None, "para birimi sütunları"
        if columns and _by_period(B, header, columns):
            columns, why = None, "dönem sütunları"
        if columns:
            maps[g, h] = columns
            mapped += len(pp)
        how.append(why)
    ok = mapped >= 0.5 * sum(len(pp) for pp in groups.values())
    full = max((len(m) for m in maps.values()), default=0) / len(B["cols"])
    confirmed = sum(w == "başlık" for w in how) / len(how)
    score = coverage + 0.5 * heading - (0 if ok else 0.25) + 0.06 * confirmed + 0.04 * full
    if B["size"] <= 12 and "başlık" in how and "başlık çelişiyor" in how:
        score -= 0.3  # ALNTF form-63: its "Toplam" came from the leases printed above; the block below is read alone
    start = rows[pairs[0][1]]["at"]
    wanted = {p for p in B["row_periods"] if p}
    dated = {c["period"] for g, h in groups for c in (G[g]["headers"][h], *G[g]["headers"][h]["cols"].values())} - {None}
    return dict(
        other_period=len(wanted) == 1 and bool(dated) and not dated & wanted,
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


def _in_percent(rows: list[dict], pairs: list) -> bool:
    """Average rates of interest have the row names of the balance sheet: "5.08 - 9.25" is no fair value (ALNTF 2023Q1).
    The codes beside a sheet of nothing but dashes ("1.1.", "2.1.") are no rates (HAYATK 2023Q2)."""
    cells = [v for _, b in pairs for v in rows[b]["cells"] or () if v is not None]
    printed = [abs(v) for v in cells if v]
    rates = sum(v < 100 and v != int(v) and abs(v - round(v, 2)) < 1e-9 for v in printed)
    return len(printed) >= max(2, 0.2 * len(cells)) and rates >= 0.8 * len(printed)


def _in_lira(rows: list[dict], pairs: list[tuple[int, int]]) -> bool:
    """Amounts cannot fill a form of interest rates: the same balance sheet names stand in both (`EMLAK`)."""
    figures = sorted(abs(v) for _, b in pairs for v in rows[b]["cells"] or () if v)
    return bool(figures) and figures[len(figures) // 2] > 1000


def _elsewhere(B: dict, rows: list[dict], pairs: list[tuple[int, int]], like: list) -> int:
    """Rows of a short list ("Cayılamaz taahhütler") that a bank prints in an order of its own: beside the aligned ones."""
    if B["size"] > 20 or len(pairs) < 3:
        return 0
    held, placed = {a for a, _ in pairs}, {b for _, b in pairs}
    block = {rows[b]["grid"] for b in placed}
    free = [b for b, r in enumerate(rows) if r["cells"] and b not in placed and r["grid"] in block]
    exact = [[b for b in free if like[a][b] >= 0.9] for a in range(len(B["rows"])) if a not in held]
    one = collections.Counter(hit[0] for hit in exact if len(hit) == 1)
    return sum(n == 1 for n in one.values())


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


def _on_the_line_below(form: list, rows: list[dict], pairs: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """The figures of "Yurtiçinde Yerleşik" stand on the next line, beside "Kişiler": the form says "Yurtiçinde Yer. K." (ALNTF)."""
    taken, out = {b for _, b in pairs}, []
    for a, b in pairs:
        r, below = rows[b], rows[b + 1] if b + 1 < len(rows) else None
        if not r["cells"] and below and below["cells"] and b + 1 not in taken and below["grid"] == r["grid"]:
            rest, short = low(below["label"]).split(), re.search(r"\b([a-z])\W*$", low(form[a][1]))
            cut_short = short and len(rest) == 1 and len(rest[0]) > 3 and rest[0][0] == short[1]
            if cut_short or 0 < len(rest) <= 2 and _alike(form[a][1], f"{r['label']} {below['label']}") > _alike(form[a][1], r["label"]) + 0.02:
                b += 1
        out.append((a, b))
    return out


_CODE = re.compile(r"\W*(\d{1,2}(?:\.\d{1,2})+|[IVXL]+(?=\.|\s))\.?(?![\d.])")


def _code_of(name: str) -> str | None:
    """The number a statement gives a row ("1.3.1", "XIV"), or None."""
    found = _CODE.match(name)
    return found[1] if found else None


def _by_code(form: list, rows: list[dict], pairs: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """A row of a statement under its own number, between two rows that are also under theirs, is the form's row of that number.

    Its name may be too short beside a reference ("1.3 Akreditifler III-a-2,i", ALNTF) or another one
    ("III. Döneme ilişkin muhasebeleştirilen toplam kâr/zarar", DENIZ).
    """
    codes = [_code_of(name) for _, name in form]
    if len(form) < 14 or sum(c is not None for c in codes) < 0.9 * len(form):
        return pairs
    at, held = dict(pairs), {b: a for a, b in pairs}
    fits = lambda a, b: codes[a] is None or codes[a] == _code_of(rows[b]["label"])  # noqa: E731
    for b in range(min(held) + 1, len(rows)):
        code = _code_of(rows[b]["label"])
        if b in held or not code or not rows[b]["cells"] or rows[b]["grid"] != rows[max(x for x in held if x < b)]["grid"]:
            continue
        before, after = max(x for x in held if x < b), min((x for x in held if x > b), default=None)
        between = range(held[before] + 1, held[after] if after is not None else len(form))
        own = [a for a in between if codes[a] == code and a not in at]
        if len(own) == 1 and fits(held[before], before) and (after is None or fits(held[after], after)) and _alike(form[own[0]][1], rows[b]["label"]) >= 0.3:
            at[own[0]], held[b] = b, own[0]
    return sorted(at.items())


def _parts(B: dict, rows: list[dict], pairs: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """Rows that break down the row above them are the ones right under it: a bank may break down every row alike."""
    at = dict(pairs)
    for whole in set(B.get("parts", {}).values()) & set(at):
        parts = [a for a, w in B["parts"].items() if w == whole]
        for a in parts:
            at.pop(a, None)
        for b in range(at[whole] + 1, len(rows)):
            a = next((a for a in parts if a not in at and _alike(B["rows"][a][1], rows[b]["label"]) >= 0.6), None)
            if a is None or rows[b]["cells"] is None or b in at.values():
                break
            at[a] = b
    return sorted(at.items())


def _by_number(form: list, rows: list[dict], pairs: list[tuple[int, int]], anchors: tuple = (), added: set[int] | tuple = ()) -> list[tuple[int, int]]:
    """Rows whose names stand around their figures, by the number the bank prints beside them (the funding ratio of GARAN).

    Five rows whose names are beyond doubt must carry rising numbers; between two of them that are as many numbers
    apart as form rows, each number is that form row's. Rows only some banks print (`added`) count
    where they are found, or where the numbers only then fit and the name is not another's.
    """
    if added:
        found = {a for a, _ in pairs} | {a for _, a in anchors}
        kept = [a for a, (no, _) in enumerate(form) if a in found or no not in added]
        place = {a: k for k, a in enumerate(kept)}
        short = _by_number([form[a] for a in kept], rows, [(place[a], b) for a, b in pairs], tuple((n, place[a]) for n, a in anchors))
        whole = _by_number(form, rows, pairs, anchors)
        fit = lambda a, b: max(_alike(form[a][1], re.sub(r"^\W*\d+\s+", "", v)) for v in rows[b]["variants"])  # noqa: E731
        own = all(fit(a, b) >= max(fit(k, b) for k in range(len(form))) for a, b in whole if form[a][0] in added and a not in found)
        return max(whole if own else [], [(kept[k], b) for k, b in short], key=len)
    sure = {(rows[b]["number"], a) for a, b in pairs if rows[b].get("number") and rows[b]["cells"] and max(_alike(form[a][1], re.sub(r"^\W*\d+\s+", "", v)) for v in rows[b]["variants"]) >= 0.9}
    sure = sorted(sure | set(anchors))
    if len(sure) < 5 or any(n == m or a >= c for (n, a), (m, c) in zip(sure, sure[1:])):
        return pairs
    at, place = dict(pairs), dict(pairs)
    for b, r in enumerate(rows):
        n = r.get("number")
        if not n or not r["cells"] or [v for v in r["cells"] if v is not None] == [float(n)]:  # its number alone: the figures stand lower (DUNYAK)
            continue
        below = max((x for x in sure if x[0] < n), default=None)
        above = min((x for x in sure if x[0] > n), default=None)
        # the prior table below numbers its rows the same way (BURGAN, TEB): only between the two it is counted from
        if below and above and n not in {m for m, _ in sure} and above[1] - below[1] == above[0] - below[0] and place.get(below[1], -1) < b < place.get(above[1], len(rows)):
            a = below[1] + n - below[0]
            if at.get(a) != b:
                at = {c: d for c, d in at.items() if d != b} | {a: b}
    return sorted(at.items())


_OWNED = re.compile(r"^(diger )?mali (olmayan )?(istirak|bagli ortakl)")


# Tables read only where a title says which of the pair they are: without one, most are neither.
_TOLD = {"ek-577", "ek-kiralama-alacak", "ek-288", "ek-satis-amacli", "ek-yatirim-gayrimenkul"}
# Read where no title says it is the other one: KLNMA prints one risk weight less in the first, so each was taken for the other.
_WEIGHTS = {"form-24": 0, "ek-38": 0, "ek-49": 0, "form-06": 0, "ek-46": 1}  # the others by risk class never stand under the second title
_WEIGHTS |= {f"{x}-onceki": n for x, n in _WEIGHTS.items()}


def _another_subject(whose: dict[str, int], rows: list[dict], first: int, last: int, g: dict, a0: int, told: bool) -> bool:
    """Do the table's own rows, or else the title nearest above it, name the other table of a pair (or, if told, none)?"""
    said = [subject_of(r["label"]).get("owned") for r in rows[max(0, first - 1) : last + 3] if _OWNED.search(low(r["label"]))]
    above = g.get("about") or {}
    for r in [*g["rows"][:a0], *rows[:first]]:
        if sum(v is not None for v in r["cells"] or ()) <= 1:  # the number of a title may stand in a column
            above = above | weights_so_far({}, [r["label"]], 300) | subject_of(r["label"])
    if said.count(0) != said.count(1):
        above = above | {"owned": int(said.count(1) > said.count(0))}
    return any(above.get(pair, None if told else one) != one for pair, one in whose.items())


_INSIDE = 0.5

# Forms whose row names ("Tahviller", "Yurt içi", "Diğer", "Toplam") stand in many tables: their title must be printed
# near the table. Found by comparing the titles over one form in all banks.
_TITLED = {
    "ek-806": re.compile(r"ihrac edil"),
    "form-78": re.compile(r"ihrac edil.*(faiz|kar pay)|(faiz|kar pay).*ihrac edil"),
    "ek-515": re.compile(r"sermaye benzer|sermaye nitelig|donusturme opsiyon"),
    "form-80": re.compile(r"temettu"),
    "ek-341": re.compile(r"repo\b.*kapsaml|kapsaml.*\brepo\b"),
    "ek-751": re.compile(r"teminat|bloke"),
}
_SUBJECTS = {
    "ek-kredi-asama": re.compile(r"kurumsal|ticari|tuketici|kart"),  # TAKAS prints form-33 instead, both periods side by side
    "form-11": re.compile(r"faiz|\bkar (pay|oran)"),  # the same rows by remaining maturity are form-19 (VAKIFK)
    "form-33": re.compile(r"nitelikli|izleme"),  # the same two rows stand among the expenses of the year
    "ek-kur": re.compile(r"degis|etki|artis|azalis|ozkaynak|\bkar\b"),  # ICBCT prints the rates of the last five days
}


# What else the title of a note is, in the last words above it: its usual title shares too little with these.
_ALSO_TITLED = {
    "form-28": re.compile(r"\bbankalar(a| ve diger mali kurulus\w*| ve yurt ?disi bankalar)\W+(hesab\w+\W+)?iliskin (bilgi|acikla)[^.]{0,60}$"),
    "form-27": re.compile(r"^(?!.*riskten korunma.{0,200}$).*\bturev finansal varlik[^.]{0,120}pozitif farklar( tablosu)?\W[^.]{0,60}$"),
    "form-60": re.compile(r"^(?!.*riskten korunma.{0,200}$).*\bturev finansal (borc|yukumluluk)[^.]{0,120}negatif farklar( tablosu)?\W[^.]{0,60}$"),  # its name since 2018 (ICBCT)
    "form-65": re.compile(r"\bprimlere iliskin bilgi[^.]{0,80}$"),
    "form-75": re.compile(r"\bistirak\w*[^.]{0,20} ortaklik\w* alinan kar pay[^.]{0,80}$"),
    "form-82": re.compile(r"\bbeklenen (kredi )?zarar\w*[^.]{0,60}gider[^.]{0,80}$"),
    "ek-taahhut": re.compile(r"(gayri ?kabili rucu|cayilamaz)[^.]{0,40} taahhut[^.]{0,20} turu[^.]{0,80}$"),
}


def _no_figures(row: dict) -> bool:
    """Words only: the "3." of "3. Temettü gelirlerine ilişkin açıklamalar" may stand in a column."""
    return not row["cells"] or len(row["cells"]) > 1 and bool(re.match(r"\W*\d", row["label"])) and sum(v is not None for v in row["cells"]) <= 1


def _is_titled(table_id: str, text: str, rows: list[dict], columns: str = "") -> bool:
    """Does the page name the subject of the table, in its title or, for some, over its columns?"""
    table_id = table_id.removesuffix("-onceki")
    if (subjects := _SUBJECTS.get(table_id)) and not subjects.search(low(columns)):
        return False
    known = _TITLED.get(table_id)
    heads = [r["label"] for r in rows if _no_figures(r)]
    above = f"{text} {' '.join(heads)}"
    return known is None or bool(known.search(low(above[-400:])))


def _is_closed(form: list, rows: list[dict], pairs: list, share: float) -> bool:
    """Does the reading run from the form's first row to its closing total? Then no next block belongs to it."""
    last = low(form[-1][1])
    return (
        share >= 0.5
        and pairs[0][0] <= 1
        and pairs[-1][0] == len(form) - 1
        and last.startswith("toplam")
        and sim(form[-1][1], rows[pairs[-1][1]]["label"]) >= 0.95
        and pairs[-1][1] >= len(rows) - 4
    )


_LOANS, _DEPOSITS = re.compile(r"^\W*alinan (faiz|kar pay)"), re.compile(r"^\W*(mevduat|katil|toplanan|ozel cari|verilen faiz)")
_UNDER_BALANCE = {"form-85": _LOANS, "form-85-onceki": _LOANS, "form-86": _LOANS, "form-87": _DEPOSITS}


def _another_balance(B: dict, rows: list[dict], pairs: list) -> bool:
    """The risk group's loans, deposits, derivatives and borrowings all print "Dönem Başı", "Dönem Sonu".

    The row under them tells which it is: "Alınan faiz ...", "Mevduat faiz gideri", "Toplam Kâr / Zarar", "Ödenen faiz ...".
    """
    known = _UNDER_BALANCE.get(B["id"])
    last = max((b for a, b in pairs if low(B["rows"][a][1]).startswith("donem sonu")), default=None)
    if known is None or last is None or last + 1 >= len(rows) or rows[last + 1]["grid"] != rows[last]["grid"]:
        return False
    return not known.search(low(rows[last + 1]["label"]))


def _candidates(B: dict, G: list[dict], segments: list, weights: dict) -> list[dict]:
    """Every place in the filing where the row names of catalogue table B are printed."""
    size, found, known = B["size"], [], {}
    whose = {"weights": _WEIGHTS[B["id"]]} if B["id"] in _WEIGHTS else subject_of(B["name"]) if size <= 14 else {}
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
                above = " ".join(r["label"] for r in g["rows"][max(0, a0 - 4) : a0] if _no_figures(r))
                header = g["headers"].get(first["header"])
                text = (g["context"] if a0 == 0 else header["text"] if header else "") + " " + above
                over = " ".join(h["text"] for h in g["headers"].values())
                heading = hscore(B, text, weights)
                title = " ".join(r["label"] for r in itertools.takewhile(_no_figures, rows))
                # the title may stand inside the block, over its first row of figures, among other words;
                # between two tables of one block it is a line of its own
                heading = max(heading, (_INSIDE if a0 == 0 else 1.0) * hscore(B, f"{text} {title}", weights))
                if re.search(r"karsi taraf kredi riski(?!ne (?!iliskin))|\bkkr\b", low(text[-260:])) and not counterparty and size > 8:
                    heading -= 0.9
                if B["id"].startswith("form-05") and "gayrinakdi" in low(f"{text[-260:]} {g['context'][-260:]}"):
                    continue  # the same sectors, of the non-cash loans (HAYATK: they stood as the prior risk profile)
                least = 0.3 if size >= 8 else 0.45
                if (also := _ALSO_TITLED.get(B["id"])) and also.search(low(f"{text} {title}").strip()):
                    heading, least = max(heading, 0.6), min(least, 0.4)  # ICBCT prints two of the five kinds of derivatives
                by_title = size < 8 and heading >= 0.8 and least > 0.4  # "Devlet Tahvili", "Toplam": two of four rows are printed (ICBCT)
                least = 0.4 if by_title else least
                like = _likeness(B["rows"], rows, known, B["id"])
                if sum(map(max, like)) / size < least:
                    continue  # no alignment can reach the coverage asked for below
                like = _figures_first(rows, _one_way(B["rows"], rows, like, known, B["id"]))
                if B["id"] == "ek-kur":  # "USD %10", "USD -%10": the first is the dearer currency (ODEA)
                    again = {b for b in range(1, len(rows)) if rows[b]["cells"] and low(rows[b]["label"]) == low(rows[b - 1]["label"])}
                    like = [[0.0 if b in again else v for b, v in enumerate(row)] for row in like]
                start = 0
                closed = False
                for _ in range(4):  # the same row names may be printed again further down
                    s, pairs = align(B["rows"], rows, start, like)
                    if not pairs or s < 0.5:
                        break
                    closed = closed or _is_closed(B["rows"], rows, pairs, s / size)
                    start = pairs[-1][1] + 1
                    aligned = pairs
                    pairs = _down_to_total(B["rows"], rows, rescue(B["rows"], rows, pairs))
                    pairs = _by_number(B["rows"], rows, _parts(B, rows, _under_heading(B, pairs)), (), B.get("added", ()))
                    pairs = _by_code(B["rows"], rows, _on_the_line_below(B["rows"], rows, pairs))
                    apart = _elsewhere(B, rows, pairs, like)
                    s += 0.9 * (apart + (sum(like[a][b] >= 0.9 and a not in dict(aligned) for a, b in pairs) if size <= 20 else 0))
                    if s / size < least or not any(rows[b]["cells"] for _, b in pairs):
                        continue
                    if by_title and s / size < 0.45 and not (pairs[0][0] == 0 and pairs[-1][0] == len(B["rows"]) - 1 and low(B["rows"][-1][1]).startswith("toplam")):
                        continue
                    if whose and _another_subject(whose, rows, pairs[0][1], pairs[-1][1], g, a0, B["id"] in _TOLD):
                        continue
                    if _another_balance(B, rows, pairs) or not _is_titled(B["id"], text, rows[: pairs[0][1]], f"{text} {over}"):
                        continue
                    rates = "(%)" in B["name"]
                    if rates and _in_lira(rows, pairs) or not rates and not any(B.get("ratios", {}).values()) and _in_percent(rows, pairs):
                        continue
                    x = _candidate(B, G, rows, pairs, s / size, heading)
                    # "3. Temerrüde düşmüş alacaklar ... stoğundaki değişimler" stands in one block with the table before it (ALNTF)
                    near = " ".join(r["label"] for r in rows[max(0, pairs[0][1] - 3) : pairs[0][1]] if _no_figures(r))
                    x["heading"] = max(heading, hscore(B, near, weights), 0.6 if also and also.search(low(near).strip()) else 0)
                    x["score"] -= 0.02 * join
                    x["apart"] = apart
                    found.append(x)
                if closed:
                    break
    if B.get("hand"):  # its row names also stand in other tables: only the printed heading can tell
        found = [x for x in found if x["ok"] and set(x["how"]) == {"başlık"} and ("twin" in B or _is_strong(x, size))]
    _whole_first(found)
    return sorted(found, key=lambda x: -x["score"])


def _whole_first(found: list[dict]) -> None:
    """Of two readings of one place, the one that passes no row over: ANADOLU's guarantees were left out of its non-cash loans."""
    places = [{(a, x["rows"][b]["at"]) for a, b in x["pairs"]} for x in found]
    for x, part in sorted(zip(found, places, strict=True), key=lambda z: len(z[1])):
        for y, whole in zip(found, places, strict=True):
            if part < whole and y["ok"] >= x["ok"] and x["score"] - 0.1 <= y["score"] <= x["score"]:
                y["score"] = x["score"] + 0.001


def _free(x: dict, used: set) -> bool:
    return len(x["used"] & used) < 0.3 * len(x["used"])


def _pick(found: list[dict], used: set) -> dict | None:
    """The best reading still free; among near equals the one printed first (current before prior)."""
    found = [x for x in found if _free(x, used)]
    if not found:
        return None
    top = found[0]
    if not top["ok"]:  # its columns cannot be named: a reading as good whose columns can is worth more
        other = top.get("other_period")  # EXIM: the prior table was all but the best for the current one as well
        top = next((x for x in found if x["ok"] and x["score"] >= top["score"] - 0.1 and (other or x["heading"] > 0)), top)
    near = [
        x
        for x in found
        if x["score"] >= top["score"] - 0.06
        and x["ok"] == top["ok"]
        or x["ok"]
        and x["score"] >= top["score"] - 0.22
        and x["coverage"] >= top["coverage"] - 0.12
        and x["full"] >= top["full"]  # "Krediler" by region is not "Takipteki krediler, özel karşılık" by region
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


def _same_period(B: dict, G: list[dict], at: tuple[int, int], columns: dict[int, int], first: dict) -> dict[int, int]:
    """The columns of a part after a page break, where the first part prints one period only.

    The own funds table prints two amounts, now and under the rule of before 2014. Where the next page
    repeats no heading, the second one was taken for the prior period (KLNMA 2021Q4). Such a part
    has its figures where the first part had them.
    """
    header = G[at[0]]["headers"][at[1]]["cols"]
    have = {B["at"][c]["period"] for m in first.values() for c in m}
    if len(have) > 1 or have == {None} or any(a["period"] for a in header.values()):
        return columns
    for (g, h), m in first.items():
        before = sorted(G[g]["headers"][h]["cols"])
        if len(before) == len(header) and set(m.values()) <= set(before):
            return {c: sorted(header)[before.index(j)] for c, j in m.items()}
    return {c: j for c, j in columns.items() if B["at"][c]["period"] in have}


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
        grids = list(dict.fromkeys(r["grid"] for r in rows))
        near = grids if after else grids[::-1]
        reach = [align(form[lo:hi], [r for r in rows if r["grid"] in near[:n]]) for n in range(1, len(near) + 1)]
        # the same rows may be printed once more further on, for the other period: the nearer ones go on with this table
        # (one that comes to the form's last row ends there: KLNMA 2022Q2 took its last five rows from the prior table overleaf)
        best = max(s for s, _ in reach)
        n = next(n for n, (s, p) in enumerate(reach, 1) if s >= 0.9 * best or s >= 0.7 * best and p and p[-1][0] == hi - lo - 1 and hi == len(form))
        rows = [r for r in rows if r["grid"] in near[:n]]
        score, pairs = reach[n - 1]
        numbered = {(number, a) for a, (k, q) in at.items() if (number := G[k]["rows"][q].get("number")) and _alike(form[a][1], re.sub(r"^\W*\d+\s+", "", G[k]["rows"][q]["label"])) >= 0.9}
        pairs = [(a - lo, b) for a, b in _by_number(form, rows, [(a + lo, b) for a, b in pairs], tuple(numbered), B.get("added", ())) if lo <= a < hi]
        filled = [b for _, b in pairs if rows[b]["cells"]]
        if score < 2.4 or len(filled) < 3:
            continue
        inside = [r for r in rows[min(filled) : max(filled) + 1] if r["cells"]]
        if len(filled) < 0.6 * len(inside):
            continue
        part = _candidate(B, G, rows, [(a + lo, b) for a, b in pairs], score / len(form), x["heading"])
        if not part["ok"]:
            continue
        part["maps"] = {k: _same_period(B, G, k, m, x["maps"]) for k, m in part["maps"].items()}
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
            # "Maddi duran varlıklar özeti" is three of the rows of the whole movement table (AKBNK): the longer reading first
            # (and the four rows of "Temettü gelirleri", whose note says only that it is not given, out of the provisions below: ALNTF)
            longer = [z for z in picks if z[2]["ok"] and x["used"] < z[2]["used"] and len(z[2]["used"]) >= 2 * len(x["used"])]
            longer = [z for z in longer if step == 2 or z[0] >= x["score"] - 0.3]
            longer = [z for z in longer if _is_strong(z[2], T[-z[1]]["size"])]
            if longer:
                _, i, x = max(longer, key=lambda z: z[:2])
            chosen[-i] = x
            if _is_strong(x, T[-i]["size"]) and not _is_claimed(x, [found[j] for j in range(len(T)) if j not in chosen]):
                used |= x["used"]  # a lookalike keeps no other table from its rows
            open_.remove(-i)
        for i in (i for i in phase if "twin" in T[i]):  # the prior-period copy stands below the current one
            current = chosen.get(T[i]["twin"])
            same_rows = next((x for x in found[i] if current and _beside(x, current)), None)
            if same_rows:
                chosen[i] = same_rows
                continue
            alone = None if not current or current["ok"] else next((x for x in found[i] if x["ok"] and x["used"] & current["used"] and _free(x, used)), None)
            # VAKIFK: the prior sheet of the risk weights was given to a shorter note, a better copy waiting for its turn
            waiting = [found[j] for j in phase if "twin" in T[j] and j != i and j not in chosen and chosen.get(T[j]["twin"], {}).get("ok")]
            better = alone and any(z["ok"] and z["score"] > alone["score"] + 0.2 and z["used"] & alone["used"] for copies in waiting for z in copies)
            if alone and not better and alone["score"] > current["score"] and _is_strong(alone, T[i]["size"]):
                # AKTIF 2020Q3: this period's ratio was not asked for, the one printed is the prior one
                del chosen[T[i]["twin"]]
                chosen[i] = alone
                used |= alone["used"]
                continue
            below = [
                x
                for x in found[i]
                if _free(x, used)
                and (not current or x["start"] > current["start"] and x["page"] - current["page"] <= 4)
            ]
            alike = [x for x in below if x["ok"] and _repeats(x, current)]  # "Önceki Dönem" may be all its heading
            best = below if below and current and below[0]["score"] >= current["score"] - 0.4 else alike
            x = min((x for x in best if x["score"] >= best[0]["score"] - 0.06), key=lambda x: x["start"]) if best else None
            if current and not (x and x["ok"]):
                # nothing below, or a table whose headings contradict it (ODEA: another note by sector, two pages on)
                whole = current["used"].union(*(z["used"] for z in current.get("more", ())))
                two = _one_up(T[T[i]["twin"]], current, found[T[i]["twin"]], found[i], used - whole)
                if two:
                    chosen[T[i]["twin"]], chosen[i] = two
                    used = (used - whole) | two[0]["used"] | two[1]["used"]
                    if T[i]["twin"] not in phase:
                        _go_on(T[T[i]["twin"]], two[0], G, used)
                    continue
            if current and x:
                chosen[i] = x
                if _stands(T, i, chosen) and not _is_claimed(x, [found[j] for j in range(len(T)) if j not in chosen]):
                    used |= x["used"]
        for i in sorted((i for i in phase if i in chosen), key=lambda i: chosen[i]["start"]):
            _go_on(T[i], chosen[i], G, taking := set(used))
            if _stands(T, i, chosen):
                used |= taking
    return chosen, used


def _beside(x: dict, current: dict) -> bool:
    """Is this reading the prior period of the same rows, in the columns next to the current period's?"""
    return (
        x["ok"]
        and set(x["how"]) == {"başlık"}
        and x["used"] == current["used"]
        and x["maps"].keys() == current["maps"].keys()
        and all(not {*m.values()} & {*current["maps"][k].values()} for k, m in x["maps"].items())
    )


def _is_claimed(x: dict, others: list[list[dict]]) -> bool:
    """A reading whose columns contradict its form, over rows that another table, chosen later, fits better.

    DENIZ's interest-rate gaps of the prior period were lost to the table of fair values that way, and AKBNK's
    guarantees and acceptances to the sheet of non-cash loans by class.
    """
    return not x["ok"] and any(z["ok"] and z["score"] > x["score"] and z["used"] & x["used"] for found in others for z in found)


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
    if len(a) >= 10:  # a long table may break after these rows
        b = {k for k in b if k <= max(a)}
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
        and x["ok"]  # a long table whose headings contradict the form keeps no other table from its rows
        or confirmed
        and (
            size >= 6
            and coverage >= 0.8
            or len(x["pairs"]) >= 6  # AKTIF names two of the eleven rows of its subsidiaries otherwise, and another note's title is nearer
            and coverage >= 0.7
            or size >= 3
            and (coverage >= 0.8 or coverage >= 0.73 and heading >= 0.18)
            or size < 3
            and coverage >= 0.995
        )
    )


_UNDER = {"form-16": "form-15", "form-18": "form-17"}


def _stands(T: list[dict], i: int, chosen: dict[int, dict]) -> bool:
    """The table chosen for layout i is that table: by itself, or as the copy of a current table that is."""
    x, size, current = chosen[i], T[i]["size"], chosen.get(T[i].get("twin"))
    if _is_strong(x, size) or current and _repeats(x, current) and _is_strong(current, size):
        return True
    # the last three rows of the liquidity ratio have a layout and no title of their own (FIBA)
    whole = next((z for j, z in chosen.items() if T[j]["id"] == _UNDER.get(T[i]["id"])), None)
    return bool(whole) and x["ok"] and whole["ok"] and x["coverage"] >= 0.8 and x["page"] in {z["page"] for z in (whole, *whole.get("more", ()))}


_GOES_ON = re.compile(
    r"(\b(ve|veya|ile|icin|iliskin|amacli|farki|farki kar|gelire|zarara|kayip|diger|finansal|menkul|mali)"
    r"|\w{2}(lan|len|nan|nen)|\w{3}[dt][ae]n|[,/-]|\([^)]*)$"
)


def _full_name(rows: list[dict], b: int) -> str:
    """The name of a row no form knows, with the lines above that cannot be the end of a name or a heading."""
    name = rows[b]["label"]
    for k in range(b - 1, max(-1, b - 4), -1):
        above = rows[k]["label"].strip()
        if rows[k]["cells"] is not None or not (_GOES_ON.search(low(above)) or re.match(r"[a-zçğıöşü]", name)):
            break
        name = f"{above} {name}"
    return name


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
        if sum(b in matched for b in mine) + x.get("apart", 0) >= max(4, 0.5 * len(mine)):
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
            out.append(dict(after=after, label=_full_name(rows, b), values=values, page=G[r["grid"]]["page"], line=r["line"], at=r["at"], names=r["variants"]))
    return out


# Other names of form rows, mostly the participation banks' words for deposits: (tables, form row, printed name)
_FUNDS = r"(ozel cari|katilim fon|katilma hesap|toplanan fon)"
_EQUITY_METHOD = re.compile(r"ozkaynak yontemine gore deger")
OTHER_NAMES = [
    ({"form-10", "form-19", "form-23"}, "Bankalar Mevduatı", re.compile(rf"^bankalar.*{_FUNDS}|{_FUNDS}.*\bbankalar")),
    ({"ek-kur"}, "ABD Doları", re.compile(r"^(abd dolari|usd|amerikan dolari|dolar)\b(?!.*(azalis|-\s?%|%\s?-))")),
    ({"ek-kur"}, "Avro", re.compile(r"^(avro|euro?)\b(?!.*(azalis|-\s?%|%\s?-))")),
    ({"ek-kur"}, "Diğer para birimleri", re.compile(r"^diger\b(?!.*(azalis|-\s?%|%\s?-))")),
    ({"ek-taahhut"}, "Vadeli aktif değerler alım satım taahhütleri", re.compile(r"^vadeli (doviz|aktif)\b")),
    ({"ek-taahhut"}, "Çekler için ödeme taahhütleri", re.compile(r"^cek\w* (yaprak\w* )?icin odeme")),
    ({"ek-taahhut"}, "Kullandırma garantili kredi tahsis taahhütleri", re.compile(r"garantili kredi tahsis")),
    ({"ek-taahhut"}, "Kredi kartları harcama limiti taahhütleri", re.compile(r"^kredi kart\w* harcama")),
    ({"ek-577"}, "Brüt 1 yıldan az", re.compile(r"^1 yila kadar")),
    ({"form-06"}, "Perakende Alacaklar", re.compile(r"^sarta bagli olan ve olmayan perakende$")),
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
    ({"form-00"}, "VI. KABUL EDİLEN AVALLER VE KEFALETLER", re.compile(r"^vi\W+kefaletler\b")),
    ({"form-02"}, "1.4.YASAL YEDEK AKÇELER (-)", re.compile(r"birinci tertip yasal yedek")),
    ({"form-32", "form-32-onceki"}, "Diğer", re.compile(r"^diger krediler\b")),
    ({"form-32", "form-32-onceki"}, "İhtisas Dışı Krediler", re.compile(r"^krediler$")),
    ({"form-03"}, "Toplam ilave çekirdek sermaye", re.compile(r"^toplam tampon orani")),
    ({"form-44"}, "Cari Dönem (Net)", re.compile(r"^\d+ \w+ 20\d\d \W*net\W*$")),
    ({"form-44"}, "Önceki Dönem (Net)", re.compile(r"^\d+ \w+ 20\d\d \W*net\W*$")),
    ({"form-52"}, "Alışlar", re.compile(r"^alislar\b")),
    ({"form-21"}, "Operasyonel Mevduat", re.compile(r"^\W*\d* ?operasyonel (toplanan|katilim) fon")),
    ({"ek-508"}, "Banka Aval ve Kabulleri", re.compile(r"^(diger )?banka (kabul|kredi)|^(aval ve )?kabul(ler| kredi)")),
    ({"ek-227", "ek-227-onceki"}, "hesapları aracılığı", re.compile(r"^bankalar katilma h")),
    ({"ek-281"}, "Bankalararası para piyasası", re.compile(r"^(bankalararasi )?para piyasa")),
    ({"ek-281"}, "Bankalardaki vadeli depo", re.compile(r"\bvadeli (bankalar|depo)|^bankalar\W.*\bvadeli")),
    ({"form-35", "form-35-onceki"}, "Toplam", re.compile(r"^toplam tuketici kredi")),
    ({"ek-288"}, "Açılış Bakiyesi", re.compile(r"^donem basi net")),
    ({"ek-satis-amacli", "ek-yatirim-gayrimenkul"}, "Dönem başı net defter değeri", re.compile(r"^acilis (bakiye|net)|^donem basi bakiye")),
    ({"ek-satis-amacli", "ek-yatirim-gayrimenkul"}, "Kapanış net defter değeri", re.compile(r"^(donem sonu (net|bakiye)|kapanis)")),
    ({"ek-satis-amacli", "ek-yatirim-gayrimenkul"}, "Değer düşüşü (-)", re.compile(r"^deger (dusuk|dusus|azal|artis\W+/?\W*(dusus|azal))")),
    ({"ek-kiralama-net"}, "Brüt finansal kiralama yatırımı", re.compile(r"^(brut finansal kiralama|finansal kiralama.*\bbrut\b)")),
    ({"ek-kiralama-net"}, "Finansal kiralamadan kazanılmamış finansal gelirler (-)", re.compile(r"^kazanilmamis finansal")),
    ({"ek-kiralama-net"}, "Net finansal kiralama yatırımı", re.compile(r"^toplam$|^(finansal )?kiralama.*\bnet\b")),
    ({"form-69"}, "Toplam", re.compile(r"^toplam gayrinakdi kredi")),
    ({"form-71", "form-71-onceki"}, "Toplam", re.compile(r"^toplam gayrinakdi kredi")),
    ({"ek-seviye", "ek-seviye-onceki"}, "Toplam varlıklar", re.compile(r"^finansal varliklar$")),
    ({"ek-seviye", "ek-seviye-onceki"}, "Toplam yükümlülükler", re.compile(r"^finansal yukumlulukler$")),
    ({"ek-seviye", "ek-seviye-onceki"}, "Alım satım amaçlı türev finansal varlıklar", re.compile(r"^turev finansal varlik.*zarar\w* yansitilan")),
    ({"ek-seviye", "ek-seviye-onceki"}, "Riskten korunma amaçlı türev finansal varlıklar", re.compile(r"^turev finansal varlik.*gelir\w* yansitilan")),
    ({"ek-seviye", "ek-seviye-onceki"}, "Alım satım amaçlı türev finansal borçlar", re.compile(r"^turev finansal (yuk|borc).*zarar\w* yansitilan")),
    ({"ek-seviye", "ek-seviye-onceki"}, "Riskten korunma amaçlı türev finansal borçlar", re.compile(r"^turev finansal (yuk|borc).*gelir\w* yansitilan")),
    ({"ek-227", "ek-227-onceki"}, "Toplam (Türk parası)", re.compile(r"^toplam$")),
    ({"form-85", "form-85-onceki", "form-86"}, "Alınan Faiz ve Komisyon Gelirleri", re.compile(r"^alinan kar pay")),
    ({"form-87"}, "Mevduat Faiz Gideri", re.compile(r"^(katilma|katilim|toplanan|ozel cari)\W.*gider")),
    ({"ek-10", "ek-10-onceki"}, "Katılım Bankası", re.compile(r"^katilim bankalari")),
    ({"form-25"}, "TCMB", re.compile(r"^t\.? ?c\.? ?merkez bankasi")),
    ({"form-64"}, "BMV", re.compile(r"^bsmv\b|^banka(cilik)? ve sigorta muamele")),
    ({"ek-4", "ek-4-onceki"}, "Toplanan Fonlar", re.compile(r"^mevduat\b")),
    (
        {"form-10", "form-11", "form-12", "form-13", "form-14", "form-19", "form-23"},
        "Nakit",
        re.compile(r"^nakit deger|^(satin alinan )?cekler\W.*merkez b|^(t\.? ?c\.? ?)?merkez (bankasi|bnk)|^tcmb\b"),
    ),
    ({"form-16", "form-18"}, "TOPLAM YÜKSEK KALİTELİ", re.compile(r"toplam yk(lv|vl)")),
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
    printed = re.sub(r"[\s(]*\*[\s(*)]*$", "", re.sub(r"\bk/z\W?a?\b", "kar zarara", low(printed)))
    return any(known.search(printed) for known in _other_names(table_id, row))


_CUT = re.compile(r"[^\W\d_]{4,} (ve|veya|ile)$")  # a name does not end so


BY_LAW = ("form-03", "form-15", "form-17", "form-20", "form-21", "form-22")  # notes with the same rows in every bank's report


def _left_blank(B: dict, r: dict, G: list[dict]) -> dict[int, str]:
    """Form rows whose name the bank prints with no figure beside it ("Teminatlı alacaklar", ISCTR): not read is another thing."""
    have = {no for no, _ in r["cells"]}
    missing = [(no, name) for no, name in B["rows"] if no not in have]
    pages = {page for page, _ in r["source"].values()}
    out: dict[int, str] = {}
    for g in G if missing else ():
        rows = g["rows"] if g["page"] in pages else []
        for q, row in enumerate(rows):
            name = ""
            for k in range(q, min(q + 5, len(rows))):  # a name on up to five lines
                if rows[k]["cells"] and any(v is not None for v in rows[k]["cells"]) and not (rows[k]["label"] and _only_the_number(rows[k])):
                    break
                name = f"{name} {re.sub(r'^[^\w(]*(\d{1,2}(?![.,]?\d)[.)]?\s*)?', '', rows[k]['label'])}".strip()
                below = rows[k + 1] if k + 1 < len(rows) else None
                if below and below["cells"] and (_letters_of(below["label"]) <= 3 or re.match(r"[a-zçğıöşü]", below["label"])):
                    continue  # the figures stand under it
                for no, form in missing:
                    if no not in out and len(name) > 7 and _alike(form, name) >= 0.94:
                        out[no] = name
    return out


def _letters_of(text: str) -> int:
    return sum(ch.isalpha() for ch in text)


def _only_the_number(row: dict) -> bool:
    """Is the one figure of a row the number the bank counts it by?"""
    held = [v for v in row["cells"] if v is not None]
    return len(held) == 1 and held[0] == row.get("number")


def _settle(B: dict, r: dict) -> None:
    """Put a bank's own row under the empty form row it is, whether its name is another one or it is printed out of order."""
    form, twice = B["rows"], collections.Counter(low(name) for _, name in B["rows"])
    flat = sum(n > 1 for n in twice.values()) < 2  # else the form has parts, and a row stands in one of them
    filled = {no for no, _ in r["cells"]} | set(r["labels"])
    left, last, printed = [], -1, collections.Counter(low(x) for x in r["labels"].values())
    printed.update(low(e["label"]) for e in r["extra"])
    for e in r["extra"]:
        names = e.get("names") or (e["label"],)
        after = max(last, -1 if e["after"] is None else e["after"])
        room = list(itertools.takewhile(lambda a: form[a][0] not in filled, range(after + 1, len(form))))
        at = next((a for a in room if any(is_other_name(B["id"], form[a][1], x) for x in names)), None)
        if at is None:
            fit = [0.0 if more_or_less(name, e["label"]) else max(_alike(name, x) for x in names) for _, name in form]
            for a, (_, name) in enumerate(form):
                if any(is_other_name(B["id"], name, x) for x in names):
                    fit[a] = max(fit[a], 0.85)
            best = max(fit)
            alone = [a for a, s in enumerate(fit) if s == best]
            near = [a for a in alone if a in room or best >= 0.9 and 0 < a - after <= 3 and form[a][0] not in filled]
            if best >= 0.5 and near and (len(alone) == 1 or best >= 0.9):
                at = near[0]
            elif best >= 0.75 and len(alone) == 1 and form[alone[0]][0] not in filled and (flat or best >= 0.97):
                name = low(form[alone[0]][1])
                if twice[name] == 1 == printed[low(e["label"])] and name.startswith("diger") == low(e["label"]).startswith("diger"):
                    at = alone[0]
        if at is None and len(room) == 1:  # "Ulaştırma Ve", its last word lost under the figures (EMLAK 2020Q4)
            whole = low(form[room[0]][1])
            cut = [re.sub(r"^[\d. ]+", "", low(name)) for name in names]
            at = room[0] if any(_CUT.search(x) and whole.startswith(x) for x in cut) else None
        if at is None:
            left.append(e)
            continue
        no = form[at][0]
        last = at if at in room else last
        filled.add(no)
        r["labels"][no] = max(names, key=lambda x: _alike(form[at][1], x))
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
            r["named"] = {x["rows"][b]["at"]: (B["rows"][a][1], x["rows"][b]["variants"]) for a, b in x["pairs"]} if strong else {}
            continue
        parts = [x, *x["more"]]
        r["used"] = x["used"].union(*(z["used"] for z in x["more"]))
        if strong and x["full"] < 1:  # the other period is printed as a separate table
            have = {c for m in x["maps"].values() for c in m}
            prior = {B["at"][c]["period"] for c in have} == {"onceki"}  # then the current one may stand above it
            others = [
                z
                for z in found[i]
                if z["ok"]
                and abs(z["page"] - x["page"]) <= (1 if B["size"] < 40 else 6)  # own funds: three pages for each period
                and not z["used"] & r["used"]
                and _free(z, used)
                and z["coverage"] >= (x["coverage"] - 0.2 if B["size"] < 40 else 0.3)
                and (z["start"] > x["start"] or prior)
                and not have & {c for m in z["maps"].values() for c in m}
            ]
            if others:
                z = min(others, key=lambda z: z["start"])
                _go_on(B, z, G, used)
                parts += [z, *z["more"]]
                r["used"] = r["used"].union(*(y["used"] for y in (z, *z["more"])))
                used |= r["used"]
        if not strong:
            continue
        for z in parts:
            for a, b in z["pairs"]:
                row = z["rows"][b]
                columns = z["maps"].get((row["grid"], row["header"]))
                if not row["cells"] or not columns:
                    continue
                no = B["rows"][a][0]
                if more_or_less(B["rows"][a][1], row["label"]):
                    values = {c: row["cells"][j] for c, j in columns.items() if j < len(row["cells"]) and row["cells"][j] is not None}
                    own = dict(label=row["label"], names=row["variants"], values=values, page=G[row["grid"]]["page"], line=row["line"])
                    r["extra"].append(dict(own, after=a - 1 if a else None, at=row["at"]))
                    continue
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
        own: list[dict] = []
        for e in r["extra"]:  # a row whose periods were read apart is still one row
            same = [x for x in own if x["label"] == e["label"] and not x["values"].keys() & e["values"].keys()]
            if same:
                same[0]["values"].update(e["values"])
            else:
                own.append(e)
        r["extra"] = own
        _settle(B, r)
        if B["id"] in BY_LAW:
            r["blank"] = _left_blank(B, r, G)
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
