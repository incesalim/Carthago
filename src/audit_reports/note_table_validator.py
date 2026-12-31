"""A verdict for every figure read from a BRSA report, and the evidence behind it.

`note_table_checks.table_status` judges a table. That is too coarse for data
that others will build on: a table can hold 200 proven figures and one bad one.
Here each figure stands on its own evidence:

  print    the page says so: the figure stands on the line that carries the row's
           name, in the column's own place, under a heading that names the same
           period and currency. Read again from the PDF, not from the reader's notes.
  across   an identity between the columns of its row holds (TL + FC = total)
  down     an identity between the rows of its column holds (parts = subtotal)
  other    another table of the same report repeats it (deposits in the note and
           in the balance sheet)
  report   the bank's next or previous report prints it again
  column   the words above the column name it as the form does
  row      the line carries the name the form gives this row
  period   a heading or another report says which period this is

Sums cannot tell two swapped rows or columns apart, so a figure is proven only
when its row, its column and its period are named too (or another table repeats it there).

  proven    printed there, and an identity, another table or another report confirms it
  read      printed there under a confirmed heading; nothing else can test it
  doubtful  the page or an identity contradicts it, or its heading is unconfirmed

The identities are not typed in: `note_table_rules.py` learns them from many
banks' reports and keeps only those that hold for nearly all of them.
`note_table_faults.py` plants errors and counts how many still pass.
"""

from __future__ import annotations

import collections
import math
import re

from src.audit_reports.note_table_headers import MON, PAST, attrs, low, sim
from src.audit_reports.note_tables import is_other_name

DASHES = frozenset("-–—―−") | {"--", "-,-", "-.-"}
_NUMBER = re.compile(r"^[(\-–−+%]*\d[\d.,]*\)?[%*]*$")

VERDICTS = ("proven", "read", "doubtful")


def near(a: float, b: float, parts: int = 2) -> bool:
    """Equal but for rounding: half a unit for every figure printed in a sum."""
    return abs(a - b) <= max(1.01, 0.5 * parts + 0.51, 2e-6 * abs(b))


# ---------------------------------------------------------------- the page
def _readings(token: str) -> set[float]:
    """Both readings of a printed number: Turkish (1.234,5) and English (1,234.5)."""
    t = token.strip("()-–−+*%")
    out = set()
    for grouping, decimal in ((".", ","), (",", ".")):
        s = t.replace(grouping, "")
        if s.count(decimal) <= 1 and (grouping not in t or re.fullmatch(r"\d{1,3}(\D\d{3})*(\D\d+)?", t)):
            try:
                out.add(round(float(s.replace(decimal, ".")), 6))
            except ValueError:
                pass
    return out


class Page:
    """Words of one PDF page as lines, with the figures and dashes on each."""

    def __init__(self, page) -> None:
        words = []
        for x0, y0, x1, y1, text, *_ in page.get_text("words"):
            if page.rotation:
                a, b = _turn(page, x0, y0), _turn(page, x1, y1)
                x0, x1, y0, y1 = min(a[0], b[0]), max(a[0], b[0]), min(a[1], b[1]), max(a[1], b[1])
            words.append(((y0 + y1) / 2, x0, x1, text.strip()))
        words.sort()
        self.lines: list[dict] = []
        for y, x0, x1, text in words:
            if not self.lines or y - self.lines[-1]["y"] > 3.2:
                self.lines.append(dict(y=y, words=[]))
            self.lines[-1]["words"].append((x0, x1, text))
        self.where = collections.defaultdict(list)  # figure -> [(line, right edge)]
        for k, line in enumerate(self.lines):
            line["words"].sort()
            line["figures"] = figures = []  # (left, right, readings, printed as negative)
            named = max((x0 for x0, _, t in line["words"] if re.search(r"[^\W\d_]{2}", t)), default=-1)
            for x0, x1, text in line["words"]:
                if x0 < named:
                    continue  # a number inside the name: "1 bankalarından alacaklar"
                if text in DASHES:
                    figures.append((x0, x1, frozenset({0.0}), False))
                elif _NUMBER.match(text):
                    figures.append((x0, x1, frozenset(_readings(text)), text[0] in "(-–−"))
            for _, x1, values, _ in figures:
                for v in values:
                    self.where[v].append((k, x1))
            line["tokens"] = _words(" ".join(t for *_, t in line["words"]))
            first = line["words"][0]
            outline = re.fullmatch(r"\(?\d{1,2}([.)]\d{0,2}){0,4}\)?", first[2]) is not None
            line["data"] = len(figures) - (outline and bool(figures) and figures[0][0] == first[0]) > 0

    def at(self, k: int, x: float) -> tuple | None:
        """The figure of line k whose right edge is nearest to x."""
        figures = self.lines[k]["figures"]
        return min(figures, key=lambda f: abs(f[1] - x), default=None)


_SAME = (
    (r"\byurt (ici|disi)", r"yurt\1"),
    (r"mevduat\w*\s*/\s*katilim fon\w*", "mevduat"),
    (r"\b(katilim|toplanan) fon\w*", "mevduat"),
    (r"\(sadece karsilik ayir[^)]*\)", ""),  # the form tells the bank which rows to fill in; no bank prints it
)


def _words(text: str) -> frozenset[str]:
    text = low(text)
    for written, meant in _SAME:  # participation banks collect "katılım fonu" where the form says "mevduat"
        text = re.sub(written, meant, text)
    return frozenset(w[:6] for w in re.findall(r"[a-z]{2,}", text))


def _turn(page, x, y):
    import fitz  # PyMuPDF

    p = fitz.Point(x, y) * page.rotation_matrix
    return p.x, p.y


def _name_share(page: Page, k: int, label: str) -> float:
    """Share of the row's name printed on line k, or on the lines it runs over to."""
    want = _words(label)
    if not any(len(w) > 2 for w in want):
        return 0.5  # the reader got an outline code only
    seen, best = set(), 0.0
    for step, near_by in enumerate(((k,), (k - 1, k + 1), (k - 2, k + 2))):
        for j in near_by:
            if 0 <= j < len(page.lines) and (j == k or not page.lines[j]["data"]):
                seen |= page.lines[j]["tokens"]
        best = max(best, len(want & seen) / len(want) - 0.05 * step)
    return best


def _is_row(words: list[tuple]) -> bool:
    """A line of figures: it ends in two of them, other than dates, years and column numbers."""
    last = [w[2] for w in words[-2:]]
    if len(last) < 2 or not all(t in DASHES or _NUMBER.match(t) for t in last):
        return False
    tail = [low(w[2]) for w in words[-4:]]
    if any(t in MON for t in tail) and all(t in MON or t in DASHES or re.fullmatch(r"\d{1,2}|20\d\d", t) for t in tail):
        return False  # "1 Ocak - 30 1 Ocak - 30"
    if all(t in DASHES for t in last):
        return len(_words(" ".join(w[2] for w in words))) > 0
    if any(re.search(r"\d[./]\d\d?[./]20\d\d|^\(?20\d\d\)?$", t) for t in last):
        return False
    return not (all(re.fullmatch(r"\(?\d{1,2}\)?", t) for t in last) and int(last[1].strip("()")) - int(last[0].strip("()")) == 1)


# a heading of its own, not a date in a sentence: "a.2) 31 Aralık 2024:", "Risk Sınıfları (Cari Dönem) %0 %10"
_LONE = re.compile(
    r"^\W*(\w{1,3}[.)]*\W+){0,2}(cari|onceki|\d{1,2}\s?[./a-z])|\((cari|onceki) donem|(cari|onceki) donem\W*(%|\d|$)"
)
_KNOWN = ("cari", "onceki")
_OUTLINE_ROW = re.compile(r"^(\d{1,2}|[IVX]+)[.)]")  # "I. Önceki Dönem Sonu Bakiyesi" is a row, not a heading


def _rows_agree(page: Page, lines: dict[int, int], names: dict[int, str]) -> dict[int, bool]:
    """Row -> is it printed under its own name? False when the line names another row of the form.

    `lines` holds the printed line of every row. Rows with the same name ("Diğer")
    are told apart by the rows around them. Long names stand over their figures,
    under them or around them, the same way in the whole table: the reading that
    makes the most sense of the names is used, or else a line between two rows
    would speak for both.
    """
    words = {no: _words(name) for no, name in names.items()}
    out: dict[int, bool] = {}
    ties = []
    ways: list[dict[int, dict[int, float]]] = [{}, {}, {}]
    for no, k in lines.items():
        above, below = [page.lines[k]["tokens"]], [page.lines[k]["tokens"]]
        for j in range(k - 1, max(-1, k - 5), -1):  # a long name starts on the lines before its figures
            if page.lines[j]["data"]:
                break
            above.append(above[-1] | page.lines[j]["tokens"])
        for j in range(k + 1, min(len(page.lines), k + 4)):  # or goes on after them
            if page.lines[j]["data"]:
                break
            below.append(below[-1] | page.lines[j]["tokens"])
        for way, printed in zip(ways, (above, below, [above[0], *(a | b for a in above[1:2] for b in below[1:2])])):
            way[no] = {
                m: max((2 * len(w & t) / (len(w) + len(t)) for t in printed if t), default=0.0) for m, w in words.items() if w
            }
    sense = [sum(max(fit.values(), default=0.0) for fit in way.values()) for way in ways]
    fits = [way for way, s in zip(ways, sense) if s >= max(sense) - 0.02 * len(lines)]
    for no in lines:
        fit = {m: max(way[no][m] for way in fits) for m in fits[0][no]}
        own = fit.pop(no, 0.0)
        best = max(fit.values(), default=0.0)
        if best >= max(0.6, own + 0.15):
            out[no] = False
        elif own >= 0.5 and own > best + 0.01:
            out[no] = True
        elif own >= 0.5:
            ties.append(no)
    order = [no for no in names if no in lines]
    for no in ties:
        at = order.index(no)
        before = next((m for m in reversed(order[:at]) if out.get(m)), None)
        after = next((m for m in order[at + 1 :] if out.get(m)), None)
        if (before is None or lines[before] < lines[no]) and (after is None or lines[no] < lines[after]):
            if before is not None or after is not None:
                out[no] = True
    return out


def _above(page: Page, top: int, right: list[float], most_rows: int = 999):
    """Lines that may head a block of figures, from its first line upwards.

    Rows of the same columns are passed over (a table may print its prior period
    under the current one without repeating the names), at most `most_rows` of them;
    rows of another table end the search. `right` holds the right edges of the columns.
    """
    seen = 0
    for k in range(top - 1, -1, -1):
        line = page.lines[k]
        words = line["words"]
        if _is_row(words):
            hits = sum(any(abs(f[1] - x) < 9 for f in line["figures"]) for x in right)
            most_rows -= 1
            if most_rows < 0 or hits < 0.6 * len(right) or len(line["figures"]) > len(right) + 2:
                return
            continue
        seen += 1
        if seen > 16:
            return
        yield words


_MISSED = 3  # rows above the first one found: the reader may have no name for them


def _headings_agree(page: Page, top: int, band: dict[int, float], columns: dict[int, dict], end) -> dict[int, dict]:
    """Column -> {"period": agrees, "currency": agrees} for what the printed headings say about it."""
    order = sorted(band, key=band.get)
    want = {
        "period": [(c, columns[c].get("period")) for c in order if columns[c].get("period") in ("cari", "onceki")],
        "currency": [(c, columns[c].get("currency")) for c in order if columns[c].get("currency") in ("tp", "yp")],
    }
    said: dict[int, dict] = {c: {} for c in order}
    for kind, mine in want.items():
        if not mine:
            continue
        right = list(band.values())
        if len({p for _, p in mine}) > 1:
            found = _marks_agree(_above(page, top, right), kind, mine, end)
        else:  # a block of one period stands right under its own heading
            found = _marks_agree(_above(page, top, right, 0), kind, mine, end)
            if not found:  # or under rows the reader has no name for; what is above them may be another table's
                found = _marks_agree(_above(page, top, right, _MISSED), kind, mine, end)
                found = found if all(found.values()) else {}
        for c, yes in found.items():
            said[c][kind] = yes
    return said


def _marks_agree(lines, kind: str, mine: list[tuple[int, str]], end) -> dict[int, bool]:
    """Column -> is it what the nearest line with marks calls it?

    Marks are compared in reading order, not by distance: a heading merged over
    three columns stands far from two of them, but its order never lies.
    """
    for words in lines:
        marks = _period_marks(words, end) if kind == "period" else _currency_marks(words)
        if not marks or _OUTLINE_ROW.match(words[0][2]):
            continue
        if len(set(marks)) > 1 and len({p for _, p in mine}) == 1:
            return {}  # only one side of the table is here: the order cannot tell which
        if len(marks) == len(mine):
            return {c: p == mark for (c, p), mark in zip(mine, marks)}
        if kind != "period":
            return {}
        runs = [m for n, m in enumerate(marks) if not n or marks[n - 1] != m]
        number, last, at = -1, None, {}
        for c, p in mine:
            number, last = number + (p != last), p
            at[c] = number
        if number + 1 != len(runs) or len(runs) == 1 and not _LONE.search(low(" ".join(w[2] for w in words))):
            return {}
        return {c: p == runs[at[c]] for c, p in mine}
    return {}


def _is_prose(words: list[tuple]) -> bool:
    gaps = [b[0] - a[1] for a, b in zip(words, words[1:])]
    return len(words) >= 8 and max(gaps) < 9


def _phrases(words: list[tuple]) -> list[list[tuple]]:
    out: list[list[tuple]] = []
    for w in words:
        if out and w[0] - out[-1][-1][1] < 4.5:
            out[-1].append(w)
        else:
            out.append([w])
    return out


def _over_columns(words: list[tuple], middle: list[float]) -> list[list[int]]:
    """For every word of one heading line, the columns (by position) it stands over.

    As many phrases as columns: one each. Half or a third as many: each is merged
    over as many columns. Otherwise every phrase, or word of a wide phrase, belongs to the
    nearest column.
    """
    n = len(middle)
    space = min((b - a for a, b in zip(middle, middle[1:])), default=60)
    phrases = _phrases(words)
    aside = 0  # "31 Aralık 2025" before the first column
    while len(phrases) > n and phrases[0][-1][1] < middle[0] - 20:
        aside += len(phrases.pop(0))
    if aside and len(phrases) == n:
        return [[]] * aside + _over_columns(words[aside:], middle)
    phrases = _phrases(words)
    if 1 < len(phrases) <= n and n % len(phrases) == 0:
        size = n // len(phrases)
        groups = [list(range(g * size, (g + 1) * size)) for g in range(len(phrases))]
        reach = [abs((p[0][0] + p[-1][1]) / 2 - sum(middle[i] for i in g) / size) for p, g in zip(phrases, groups)]
        if max(reach) < max(0.75 * space * size, 22):
            return [g for p, g in zip(phrases, groups) for _ in p]
    out = []

    def near(x0: float, x1: float) -> tuple[int, float, float]:
        """The nearest column, how far it is, and how far apart the columns stand there."""
        i = min(range(n), key=lambda i: abs(middle[i] - (x0 + x1) / 2))
        apart = min((b - a for a, b in zip(middle[max(0, i - 1) : i + 1], middle[max(0, i - 1) + 1 : i + 2])), default=60)
        return i, abs(middle[i] - (x0 + x1) / 2), apart

    for p in phrases:
        whole = p[-1][1] - p[0][0] <= near(p[0][0], p[-1][1])[2]
        for w in p:
            i, off, apart = near(p[0][0], p[-1][1]) if whole else near(w[0], w[1])
            out.append([i] if off < max(0.75 * apart, 22) else [])
    return out


_CURRENCIES = {"tp": "tp", "tl": "tp", "yp": "yp", "tp+yp": "tp+yp", "tl+yp": "tp+yp", "%": "%"}


def _facts(text: str, end: tuple[int, int], base: dict | None = None) -> dict:
    """What a column name says, printed or in the form: period, currency, term, weight, and its words."""
    text = PAST.sub("onceki donem", low(text)) if PAST.search(low(text)) else text
    a = base or attrs(text)
    plain = [low(t).strip("().,:*-–") for t in text.split()]
    money = [_CURRENCIES[t] for t in plain if t in _CURRENCIES] or [a["currency"]]
    period = [t for t in plain if t in ("cari", "onceki")]
    words = {w[:9] for w in re.findall(r"[a-z]{2,}", low(text))} - {"cari", "onceki", "donem", "tp", "yp", "tl"}
    span = "quarter" if re.search(r"\b(uc|3) ay", low(text)) else None
    for m in re.findall(r"\b0?1[./ ]+(\d\d|[a-z]+)", low(text)) if end[1] > 3 else ():
        month = MON.index(m) + 1 if m in MON else int(m) if m.isdigit() else 0
        span = {1: "year", end[1] - 2: "quarter"}.get(month, span)
    return dict(
        period=period[-1] if period else a["period"] if base else None,  # the lowest line is the column's own
        currency=money[-1],
        total=True if "toplam" in words or "total" in words else None,
        span=span,
        bucket=a["bucket"], weight=a["weight"], group=a["group"] if a["group"] != "%" else None,
        words=words | {t for t in plain if re.fullmatch(r"[1-6]", t)},
    )


def _columns_agree(
    page: Page,
    top: int,
    middle: dict[int, float],
    right: list[float],
    columns: dict[int, dict],
    legend: dict,
    marks: dict[int, dict],
    end,
) -> tuple[dict[int, bool], dict[int, int | None]]:
    """Column -> does the page name it? True when no exchange with another column fits the headings as well.

    `middle` is where each column's figures stand (keys below zero: printed columns
    the reader has no name for) and `right` where they end. `columns` holds what the
    form calls each column, `legend` the names of columns headed by a number only,
    `marks` what the order of the headings already settled (`_headings_agree`).
    The second answer says which printed column fits a form column clearly better
    than the one the reader took: {form column: key in `middle`}, None when the page
    prints no such column.
    """
    order = sorted(middle, key=middle.get)
    if len(order) < 2:
        return {}, {}
    texts: dict[int, list[str]] = {c: [] for c in order}
    for words in _above(page, top, right):
        if words[-1][1] < middle[order[0]] - 8:
            inside = [w for w in words if (w[0] + w[1]) / 2 > middle[order[0]] - 30]
        else:
            inside = [w for w in words if w[1] > min(right) - 60 or (w[0] + w[1]) / 2 > middle[order[0]] - 30]
        if not inside:
            continue  # a row's name printed over several lines, or the name of a section
        if _is_prose(words):
            break
        for (_, _, text), over in reversed(list(zip(inside, _over_columns(inside, [middle[c] for c in order])))):
            for i in over:
                texts[order[i]].insert(0, text)
    numbers = {c: t[-1] for c, t in texts.items() if t and re.fullmatch(r"\d{1,2}", t[-1])}
    if len(numbers) >= 0.6 * len(order) and legend:
        texts |= {c: [legend.get(int(n), "")] for c, n in numbers.items()}
    printed = {c: _facts(" ".join(t), end) for c, t in texts.items()}
    form = {c: _facts(f"{x['label']} {x.get('alias', '')}", end, x["at"]) for c, x in columns.items() if c in middle}
    if any(f["span"] for f in form.values()):
        for f in form.values():
            f["span"] = f["span"] or "year"
    for c in form:
        for kind in ("period", "currency"):
            if marks.get(c, {}).get(kind):
                printed[c][kind] = form[c][kind] or printed[c][kind]
    count = collections.Counter(w for f in form.values() for w in f["words"])
    weight = {w: math.log((len(form) + 1) / n) for w, n in count.items()}

    def fit(c: int, d: int) -> float:
        """How well what is printed over column d suits column c of the form."""
        a, b = form[c], printed[d]
        score = 0.0
        for kind in ("period", "currency", "bucket", "weight", "group", "total", "span"):
            if a[kind] and b[kind]:
                score += 1 if a[kind] == b[kind] else -1
        said = sum(weight[w] for w in a["words"])
        return score + (sum(weight[w] for w in a["words"] & b["words"]) / said if said else 0)

    out: dict[int, bool] = {}
    for c in form:
        gains = [fit(c, c) + fit(d, d) - fit(c, d) - fit(d, c) for d in form if d != c]
        if gains and min(gains) >= 0.3 and fit(c, c) > 0.2:
            out[c] = True
        elif gains and min(gains) <= -0.6:
            out[c] = False
    # one column of the form, two on the page: "Cari Dönem" printed as "TP" and "YP"
    if not any(f["currency"] for f in form.values()):
        unread = {printed[d]["currency"] for d in printed if d < 0} & {"tp", "yp"}
        out |= {c: False for c in form if printed[c]["currency"] in ("tp", "yp") and unread}
    # "TP (%) YP (%)": a heading printed twice belongs to the named column before it
    by_form = [c for c in columns if c in form]
    for before, c in zip(by_form, by_form[1:]):
        if c not in out and out.get(before) and order.index(c) == order.index(before) + 1 and fit(c, c) > 0.2:
            if all(form[d] == form[c] for d in form if fit(c, c) + fit(d, d) - fit(c, d) - fit(d, c) < 0.3):
                out[c] = True
    # the best order of the printed columns, by exchanging two at a time
    place = {c: c for c in order}
    for _ in range(len(order) ** 2):
        gain, c, d = max(
            (
                (fit(c, place[d]) if c in form else 0) + (fit(d, place[c]) if d in form else 0)
                - (fit(c, place[c]) if c in form else 0) - (fit(d, place[d]) if d in form else 0), c, d,
            )
            for i, c in enumerate(order) for d in order[i + 1 :]
        )
        if gain < 0.3:
            break
        place[c], place[d] = place[d], place[c]
    moved: dict[int, int | None] = {c: d for c, d in place.items() if c != d and c in form}
    for c, d in moved.items():
        if any(printed[d].values()) and fit(c, d) <= 0.2:
            moved[c] = None  # the only column left over is one the form does not have
    return out, moved


_LEGEND = re.compile(r"(?<![\d.,/])(\d{1,2})\s*[-.:)=–]?\s*([^\W\d][^\d]{8,140})")


def _legend(*pages: Page) -> dict[int, str]:
    """Names of numbered columns printed under the table: "1- Merkezi yönetimlerden alacaklar"."""
    out: dict[int, str] = {}
    for page in pages:
        text = " ".join(w[2] for line in page.lines if not _is_row(line["words"]) for w in line["words"])
        for n, name in _LEGEND.findall(text):
            if "alacak" in low(name) or "yatirim" in low(name) or "kiymet" in low(name):
                out.setdefault(int(n), name)
    return out if len(out) >= 5 else {}


def _currency_marks(words: list[tuple]) -> list[str]:
    found = [low(text).strip("().,:*") for *_, text in words]
    return ["yp" if t == "yp" else "tp" for t in found if t in ("tp", "tl", "yp")]


_DATE = re.compile(rf"(?<!\d)(\d{{1,2}})(?:[./\s]+(\d{{1,2}})[./\s]+|\W*({'|'.join(MON)})[./\s]*)(20\d\d)(?!\d)")
_WHOLE_REPORT = re.compile(r"sona eren|tarihi(nde|yle| itib)|itibariyla|itibariyle")  # the title over every page


def _period_marks(words: list[tuple], end: tuple[int, int]) -> list[str]:
    """'cari' and 'onceki' as one line names them from left to right, by word or by date."""
    line = [low(text).strip("().,:*") for *_, text in words]
    text = " ".join(line)
    marks = [t for t, after in zip(line, [*line[1:], ""]) if t in _KNOWN and not after.startswith("hesap")]
    if marks:  # "Özel cari hesap" is a kind of deposit
        return marks
    for n, t in enumerate(line):  # "Geçmiş Dönem", not "Denetimden Geçmiş" or "Geçmiş Dönem Kârı"
        if t == "gecmis" and PAST.search(" ".join(line[max(0, n - 1) : n + 4])):
            marks.append("onceki")
    if marks or _WHOLE_REPORT.search(text):
        return marks
    dated = [
        (int(year), MON.index(name) + 1 if name else int(month))
        for day, month, name, year in _DATE.findall(text)
        if int(day) > 1  # "1 Ocak - 31 Aralık 2025": the period is named by its end
    ]
    newest = end
    if not dated and len(line) > 1 and all(re.fullmatch(r"20\d\d", t) or t in MON for t in line):
        dated = [(int(t), 12) for t in line if t not in MON]  # "31 Aralık 31 Aralık" stands on the line above
        newest = (end[0], 12)
    if len(set(dated)) > 1:
        newest = min(newest, max(dated))  # opening balances carry older dates
    return ["cari" if when >= newest else "onceki" for when in dated]


def _in_order(options: list[list[tuple[float, int]]]) -> list[int | None]:
    """One line for each row so that lines go down the page; the best total score wins."""
    chains: list[tuple[float, int, tuple]] = [(0.0, -1, ())]  # (score, last line, ((row, line), ...))
    for n, row in enumerate(options):
        new = {}
        for score, k in row:
            before = max((c for c in chains if c[1] < k), key=lambda c: c[0])
            new[k] = (before[0] + score, k, (before[2], (n, k)))
        best: dict = {}
        for c in [*chains, *new.values()]:
            if c[1] not in best or c[0] > best[c[1]][0]:
                best[c[1]] = c
        chains = list(best.values())
    out: list[int | None] = [None] * len(options)
    link = max(chains, key=lambda c: c[0])[2]
    while link:
        link, (n, k) = link
        out[n] = k
    return out


def print_check(pages, table: dict, result: dict, end: tuple[int, int], better: dict | None = None) -> dict[tuple, tuple]:
    """Three answers for every (row, column), read from the page alone; `pages(n)` gives a `Page`.

    Does the page print this figure there? Do the words above the column name it, and
    does the line carry the row's name? The last two are None when the page is silent
    and False when it names another column or row. `better`, when given, collects
    the columns that stand under another heading: {(page, period): (columns, edges, lines)}.
    """
    cells, source, labels = result["cells"], result["source"], result["labels"]
    form = [no for no, _ in table["rows"]]
    rows = collections.defaultdict(dict)
    for (no, c), v in cells.items():
        rows[source[no, c][0], no][c] = v
    # 1. the line of each row: one that prints its figures or carries its name, in the form's order
    lines: dict = {}
    voted: set = set()  # rows found by their figures, not by name alone
    for page in {p for p, _ in rows}:
        P = pages(page)
        order = [no for no in form if (page, no) in rows]
        options = []
        for no in order:
            votes: collections.Counter = collections.Counter()
            for v in rows[page, no].values():
                if v:
                    votes.update({k for k, _ in P.where.get(round(abs(v), 6), ())})
            scored = []
            for k, line in enumerate(P.lines):
                if line["data"] and (not any(rows[page, no].values()) or votes[k]):
                    name = _name_share(P, k, labels.get(no, ""))
                    if name >= 0.5:
                        scored.append((2 * votes[k] + name, k))
            options.append(sorted(scored, reverse=True)[:12])
        chosen = _in_order(options)
        firm = [n for n, no in enumerate(order) if chosen[n] is not None and any(rows[page, no].values())]
        voted |= {(page, order[n]) for n in firm}
        for n in range(firm[0] - 1, -1, -1) if firm else ():  # rows of dashes stand next to their table
            below = next(k for k in chosen[n + 1 :] if k is not None)
            chosen[n] = max((k for _, k in options[n] if k < below), default=None)
        for n in range(firm[-1] + 1, len(order)) if firm else ():
            above = next(k for k in reversed(chosen[:n]) if k is not None)
            chosen[n] = min((k for _, k in options[n] if k > above), default=None)
        lines |= {(page, no): k for no, k in zip(order, chosen) if k is not None}
    # 2. where each column stands: the right edge of its figures
    edges, middles = collections.defaultdict(list), collections.defaultdict(list)
    for (page, no), k in lines.items():
        P = pages(page)
        for c, v in rows[page, no].items():
            right = [x for j, x in P.where.get(round(abs(v), 6), ()) if j == k] if v else []
            if len(right) == 1:
                edges[page, c].append(right[0])
                middles[page, c].append(sum(P.at(k, right[0])[:2]) / 2)
    band = {key: sorted(v)[len(v) // 2] for key, v in edges.items()}
    # a column of nothing but dashes stands between the ones found on both sides of it
    dashes = collections.defaultdict(list)
    for (page, no), k in lines.items():
        cols = [c for c in table["cols"] if c in rows[page, no]]
        found = iter(sorted((c for c in cols if (page, c) in band), key=lambda c: band[page, c]))
        cols = [next(found) if (page, c) in band else c for c in cols]  # the page may print two columns the other way round
        right = [f[1] for f in pages(page).lines[k]["figures"]]
        left, waiting = -1.0, []
        for c in [*cols, None]:  # as many figures between two known columns as the form has there: one each
            if c is not None and (page, c) not in band:
                waiting.append(c)
                continue
            x = band[page, c] if c is not None else 1e9
            between = [y for y in right if left + 8 <= y <= x - 8]
            if left < 0:
                between = between[-len(waiting) :]  # an outline number may stand before the first column
            if len(between) == len(waiting):
                for w, y in zip(waiting, between):
                    dashes[page, w].append(y)
            left, waiting = x, []
    band |= {key: sorted(v)[len(v) // 2] for key, v in dashes.items()}
    # 3. every cell against the figure printed on its line in its column
    ok: dict = {}
    called: dict = {}
    dated: dict = {}
    for (page, no), values in rows.items():
        P = pages(page)
        here = {c: band[page, c] for c in values if (page, c) in band}
        line = lines.get((page, no))
        for c, v in values.items():
            ok[no, c] = line is not None and c in here and _cell_agrees(P, line, here, c, v)
    # 4. a heading that names another period or currency
    block = dict(zip(form, table["row_periods"]))  # one table may print both periods one under the other
    for page, period in {(page, block[no]) for page, no in voted}:
        P, first = pages(page), min(lines[p, no] for p, no in voted if p == page and block[no] == period)
        here = {c: x for (p, c), x in band.items() if p == page}
        columns = {
            c["no"]: {**c, "period": c.get("period") or period or table.get("period"), "at": table["at"][c["no"]]}
            for c in table["columns"]
        }
        marks = _headings_agree(P, first, here, columns, end)
        middle = {c: sorted(v)[len(v) // 2] for (p, c), v in middles.items() if p == page}
        half = {c: here[c] - m for c, m in middle.items() if c in here}
        usual = sorted(half.values())[len(half) // 2] if half else 0
        middle |= {c: x - usual for c, x in here.items() if c not in middle}
        middle |= _unread(P, [lines[p, no] for p, no in voted if p == page and block[no] == period], here, usual)
        legend = (_legend(P) or _legend(pages(page + 1))) if len(columns) > 12 else {}
        names, moved = _columns_agree(P, first, middle, list(here.values()), columns, legend, marks, end)
        if moved and better is not None:
            edge = {c: here.get(c, m + usual) for c, m in middle.items()}
            better[page, period] = (moved, edge, {no: k for (p, no), k in lines.items() if p == page and block[no] == period})
        for no, c in ok:
            if block[no] != period or source[no, c][0] != page or c not in marks:
                continue
            if False in marks[c].values():
                ok[no, c] = False
            if c in names:
                called[no, c] = names[c]
            if marks[c].get("period"):
                dated[no, c] = True
    rows_named: dict = {}
    # a row known by another name ("Katılım fonu" for deposits) is looked up under the name this bank prints
    known = {no: labels[no] if is_other_name(table["id"], t, labels.get(no, "")) else t for no, t in table["rows"]}
    for page, period in {(p, block[no]) for p, no in lines}:
        mine = {no: k for (p, no), k in lines.items() if p == page and block[no] == period}
        rows_named |= _rows_agree(pages(page), mine, {no: t for no, t in known.items() if block[no] == period})
    return {(no, c): (yes, called.get((no, c)), rows_named.get(no), dated.get((no, c))) for (no, c), yes in ok.items()}


def turn_periods(pages, table: dict, result: dict, end: tuple[int, int]) -> dict | None:
    """The table with its current and prior columns exchanged, if the printed headings say so in every column."""
    pairs = collections.defaultdict(list)
    for c in table["columns"]:
        pairs[c.get("currency"), c.get("group"), c.get("bucket"), bool(c.get("total"))].append(c)
    other = {}
    for two in pairs.values():
        if {c.get("period") for c in two} != {"cari", "onceki"} or len(two) != 2:
            return None
        other |= {two[0]["no"]: two[1]["no"], two[1]["no"]: two[0]["no"]}
    turned = {k: {(no, other[c]): v for (no, c), v in result[k].items()} for k in ("cells", "source")}
    turned = {**result, **turned}
    before, after = (sum(yes for yes, *_ in print_check(pages, table, r, end).values()) for r in (result, turned))
    return turned if not before and after else None


def right_columns(pages, table: dict, result: dict, end: tuple[int, int]) -> dict | None:
    """The table with its columns put under the headings the page prints, if that settles every doubt about them."""
    moves: dict = {}
    before = print_check(pages, table, result, end, moves)
    if not moves or not any(named is False for _, named, *_ in before.values()):
        return None
    block = dict(zip([no for no, _ in table["rows"]], table["row_periods"]))
    cells, source = dict(result["cells"]), dict(result["source"])
    for (page, period), (moved, edge, lines) in moves.items():
        mine = [k for k in result["cells"] if block[k[0]] == period and result["source"][k][0] == page]
        for no, c in mine:
            if c in moved:
                del cells[no, c], source[no, c]
        for no in {no for no, _ in mine}:
            for c, d in moved.items():
                if d is None:
                    continue
                if d in table["cols"]:
                    if (no, d) in result["cells"]:
                        cells[no, c], source[no, c] = result["cells"][no, d], result["source"][no, d]
                elif no in lines:
                    found = pages(page).at(lines[no], edge[d])
                    if found and abs(found[1] - edge[d]) < 6:
                        cells[no, c] = max(found[2]) * (-1 if found[3] else 1)
                        source[no, c] = (page, *result["source"][next(k for k in mine if k[0] == no)][1:])
    new = {**result, "cells": cells, "source": source}
    after = print_check(pages, table, new, end)
    wrong = sum(1 for yes, named, *_ in after.values() if named is False or not yes)
    settled = not any(named is False for _, named, *_ in after.values())
    # silence settles nothing: every column that was moved must be named by the page in its new place
    put = {c for moved, *_ in moves.values() for c, d in moved.items() if d is not None}
    settled = settled and all(named for (_, c), (_, named, *_) in after.items() if c in put)
    return new if settled and wrong <= sum(1 for yes, *_ in before.values() if not yes) else None


def _unread(P: Page, lines: list[int], band: dict[int, float], half: float) -> dict[int, float]:
    """Printed columns the reader has no name for (keys below zero): their headings must not go to a neighbour."""
    seen: list[list[float]] = []
    for k in lines if band else ():
        for _, x, *_ in P.lines[k]["figures"]:
            if all(abs(x - y) >= 9 for y in band.values()) and min(band.values()) - 110 < x:
                near_by = next((g for g in seen if abs(g[0] - x) < 9), None)
                near_by.append(x) if near_by else seen.append([x])
    return {-n: g[0] - half for n, g in enumerate(seen, 1) if len(g) >= 0.5 * len(lines)}


def _cell_agrees(P: Page, line: int, here: dict, c: int, v: float) -> bool:
    x = here[c]
    left = max((y for y in here.values() if y < x - 4), default=x - 60)
    right = min((y for y in here.values() if y > x + 4), default=x + 40)
    for k in (line, line - 1, line + 1):  # a name over two lines may carry its figures on either
        if not 0 <= k < len(P.lines) or k != line and P.lines[line]["data"] and P.lines[k]["data"]:
            continue
        found = P.at(k, x)
        if found and abs(found[1] - x) <= max(6.0, 0.45 * min(x - left, right - x)):
            return round(abs(v), 6) in found[2] and (not v or (v < 0) == found[3])
        if not v:  # a dash may stand in the middle of its column
            inside = [f for f in P.lines[k]["figures"] if left < f[0] and f[1] <= x + 6]
            return len(inside) == 1 and 0.0 in inside[0][2]
    return False


# ---------------------------------------------------------------- identities
def _sum(cells: dict, keys: list[tuple], signs: list[int]) -> float:
    return sum(s * (cells.get(k) or 0.0) for k, s in zip(keys, signs))


def identities(rules: dict, table: dict, cells: dict):
    """Yield (kind, holds, cells that took part) for every rule of one table that has figures to test.

    A rule that fails somewhere in a sound report (`soft`) can confirm a figure, not accuse it.
    """
    mine = rules.get(table["id"], {})
    cols, rows = table["cols"], sorted({no for no, _ in cells})
    for rule in mine.get("down", ()):
        for c in cols:
            keys = [(no, c) for no in rule["parts"]]
            total = (rule["total"], c)
            present = [k for k in keys if k in cells]
            if total not in cells or sum(bool(cells[k]) for k in present) < 1:
                continue
            if not cells[total] and sum(bool(cells[k]) for k in present) < 2:
                continue
            signs = rule.get("signs") or [1] * len(keys)
            holds = near(_sum(cells, keys, signs), cells[total], len(present))
            if rule.get("soft") and not holds:
                continue
            yield "down", holds, [total, *present]
    for rule in mine.get("across", ()):
        for no in rows:
            keys = [(no, c) for c in rule["parts"]]
            total = (no, rule["total"])
            present = [k for k in keys if k in cells]
            if total not in cells or len(present) < len(keys) and not rule.get("open"):
                continue
            if not cells[total] and not any(cells[k] for k in present):
                continue
            signs = rule.get("signs") or [1] * len(keys)
            holds = near(_sum(cells, keys, signs) * rule.get("times", 1), cells[total], len(present))
            if holds or not rule.get("soft"):
                yield "across", holds, [total, *present]


def linked(rules: dict, index: dict[str, int], results: dict[int, dict]):
    """Yield (holds, field, field) for figures that two tables of one report both print."""
    for a, b, *soft in rules.get("links", ()):
        i, j = index.get(a[0]), index.get(b[0])
        if i is None or j is None:
            continue
        x = results[i]["cells"].get((a[1], a[2]))
        y = results[j]["cells"].get((b[1], b[2]))
        if x and y and (not soft or near(abs(x), abs(y))):
            yield near(abs(x), abs(y)), (i, a[1], a[2]), (j, b[1], b[2])


def own_totals(result: dict):
    """Yield the cells of every printed total that equals the run of rows right above it, the bank's own rows included.

    The learned rules know the rows of the form only. A run of three figures or
    more that ends in a total of four digits does not add up by chance.
    """
    columns = collections.defaultdict(list)
    for key, v in result["cells"].items():
        columns[key[1]].append((result["source"][key], v, key, result["labels"].get(key[0], "")))
    for e in result.get("extra", ()):
        for c, v in e["values"].items():
            columns[c].append(((e["page"], e["line"]), v, None, e["label"]))
    for rows in columns.values():
        rows.sort(key=lambda r: r[0])
        for n, (_, total, key, label) in enumerate(rows):
            if "toplam" not in low(label) or abs(total) < 1000:
                continue
            acc, used, keys = 0.0, 0, [key]
            for _, v, k, _ in reversed(rows[:n]):
                acc, used = acc + v, used + bool(v)
                keys.append(k)
                if used >= 3 and v and near(acc, total, used):
                    yield [k for k in keys if k]
                    break


def printed_twice(T: list[dict], results: dict[int, dict]):
    """Yield (table, row, column) for figures that another table of the report prints for the same thing and period."""
    where = collections.defaultdict(list)
    for i, r in results.items():
        block = dict(zip((no for no, _ in T[i]["rows"]), T[i]["row_periods"]))
        names = dict(T[i]["rows"])
        for (no, c), v in r["cells"].items():
            if abs(v) >= 1000 and v % 100:
                period = T[i]["at"][c]["period"] or block.get(no) or T[i]["period"]
                name = names.get(no, "")
                if low(name).strip(" .:*()").startswith(("toplam", "genel toplam")):
                    name = T[i]["name"]
                where[round(abs(v), 2), period].append((i, no, c, name, r["source"][no, c]))
    for same in where.values():
        for i, no, c, name, at in same if len({s[0] for s in same}) > 1 else ():
            if any(
                j != i and T[j].get("twin") != i and T[i].get("twin") != j and at != there and sim(name, other) >= 0.5
                for j, _, _, other, there in same
            ):
                yield i, no, c


# ---------------------------------------------------------------- verdicts
def judge(T: list[dict], results: dict[int, dict], rules: dict, printed: dict, status: dict, reports: dict) -> dict:
    """(table index, row, column) -> (verdict, evidence for, evidence against).

    printed  (i, no, c) -> three answers         from `print_check`
    status   i -> 'A' | 'B' | 'C'                from `table_status`
    reports  (i, no, c) -> bool                  the same figure in another report of the bank

    'C' says that the reader could not confirm the table's headings. The words the
    page prints above the column can, and so can the same figure in another table;
    an earlier report cannot, since the reader would misread both the same way. A
    later report that prints another figure is a restatement more often than an
    error: it is noted, and the figure counts as `read`.
    """
    index = {B["id"]: i for i, B in enumerate(T)}
    good = collections.defaultdict(set)
    bad = collections.defaultdict(set)
    for i, r in results.items():
        if not r["cells"]:
            continue
        for kind, holds, keys in identities(rules, T[i], r["cells"]):
            for k in keys:
                (good if holds else bad)[(i, *k)].add(kind)
        for keys in own_totals(r):
            for k in keys:
                good[(i, *k)].add("down")
    for k in printed_twice(T, results):
        good[k].add("twice")
    for holds, a, b in linked(rules, index, results):
        for k in (a, b):
            (good if holds else bad)[k].add("other")
    for k, same in reports.items():
        (good if same else bad)[k].add("report")
    # a table without a period of its own over it is the current one when its twin is headed "Önceki Dönem"
    twin = {i: B["twin"] for i, B in enumerate(T) if "twin" in B}
    twin |= {j: i for i, j in twin.items()}
    heads: collections.Counter = collections.Counter(k[0] for k, v in printed.items() if v[0] and v[3])
    block = [dict(zip((no for no, _ in B["rows"]), B["row_periods"])) for B in T]
    # the figures of a column that another report repeats date the whole column
    repeated: collections.Counter = collections.Counter()

    def column_of(i: int, no: int, c: int) -> tuple:
        return i, results[i]["source"][no, c][0], T[i]["at"][c]["period"] or block[i].get(no)

    for (i, no, c), same in reports.items():
        if results[i]["cells"].get((no, c)):
            repeated[column_of(i, no, c)] += 1 if same else -99
    out = {}
    for i, r in results.items():
        for no, c in r["cells"]:
            k = (i, no, c)
            for_, against = set(good[k]), set(bad[k]) - set(good[k])
            there, column, row, dated = printed.get(k, (False, None, None, None))
            sure = "other" in for_  # another table prints the same figure under the same name
            if not there:
                against.add("print")
            if not sure and (column is False or status.get(i) == "C" and not column):
                against.add("column")
            if not sure and row is False:
                against.add("row")
            for_ |= {name for name, yes in (("column", column), ("row", row)) if yes}
            timeless = not (T[i]["at"][c]["period"] or block[i].get(no) or T[i]["period"])
            if timeless or dated or "report" in for_ or repeated[column_of(*k)] >= 2 or i in twin and heads[twin[i]]:
                for_.add("period")
            ratios = T[i].get("ratios")
            if ratios and r["cells"][no, c] % 1 and c not in ratios["columns"] and no not in ratios["rows"]:
                against.add("scale")  # an amount printed with decimals: a percentage, or a misread point
            sums, denied = for_ - {"column", "row", "period"}, against - {"report"}
            if denied & {"print", "column", "row", "scale"} or denied and len(sums) <= len(denied):
                verdict = "doubtful"
            elif sums and (sure or column and row and "period" in for_) and "report" not in against:
                verdict = "proven"
            else:
                verdict = "read"
            out[k] = (verdict, for_, against)
    return out


def page_reader(pdf: str):
    """A cached `pages(n)` for `print_check`; n counts from 1."""
    import fitz  # PyMuPDF

    doc = fitz.open(pdf)
    cache: dict[int, Page] = {}

    def pages(n: int) -> Page:
        n = min(n, len(doc))
        if n not in cache:
            cache[n] = Page(doc[n - 1])
        return cache[n]

    return pages


__all__ = ["identities", "judge", "linked", "near", "page_reader", "print_check", "right_columns", "turn_periods"]
