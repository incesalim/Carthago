"""Rebuild the printed tables of one filing from its document capture.

Input is the capture database (`scripts/backfill_document_capture.py`) and the
PDF it was made from. Output is one dict per printed block: its rows, and for
every group of rows the heading the bank printed above it, column by column.

A grid row is `{label, cells, header, line, variants}`. `cells` is None for a
label-only line. A printed dash is 0.0; a cell the bank left empty is None.
"""

from __future__ import annotations

import collections
import re
import sqlite3

from src.audit_reports.note_table_headers import (
    DASH,
    MON,
    OUT,
    amounts_follow,
    attrs,
    bucket,
    headerlike,
    headerlines,
    low,
    periodof,
    phrases,
    sim,
    unglued,
)

_GROUPED = re.compile(r"\(?-?\d{1,3}(?:(,)\d{3}(?:,\d{3})*|(\.)\d{3}(?:\.\d{3})*)\)?")
_KNOWN = ("cari", "onceki")


def _is_number(v) -> bool:
    return isinstance(v, (int, float))


def _letters(s: str) -> int:
    return sum(ch.isalpha() for ch in s)


# Where commas group the thousands a lone dot is a decimal point, and the reverse.
_LONE = {",": re.compile(r"\(?(-?\d+\.\d+)\)?%?"), ".": re.compile(r"\(?(-?\d+,\d+)\)?%?")}


def _group_marks(printed: dict[int, list[str]]) -> dict[int, str]:
    """Page → the mark that groups the thousands there: the filing's own, or the page's where it plainly differs.

    TFKB prints its statements as 35.425 and its footnotes as 35,425 in one report. A page
    of exchange rates (41.503, 48.711) must not count: its figures are all of one size.
    A page with few figures follows its neighbours when they agree and it has none of the usual ones.
    """
    seen, first = {}, {}
    for page, texts in printed.items():
        found = [(m[1] or m[2], t.strip("()-")) for t in texts if (m := _GROUPED.fullmatch(t))]
        seen[page] = collections.Counter(mark for mark, _ in found)
        first[page] = {mark: [t for k, t in found if k == mark] for mark in ",."}
    whole = sum(seen.values(), collections.Counter())
    usual = "," if whole[","] > whole["."] else "."
    other = "." if usual == "," else ","
    out = {}
    for page, c in seen.items():
        texts = first[page][other]
        sizes = [int(re.sub(r"\D", "", t)) for t in texts]
        plain = c[other] >= 5 and c[usual] <= 0.1 * c[other] and not any(t.startswith("0") for t in texts)
        out[page] = other if plain and max(sizes) >= 10 * min(sizes) else usual
    between = [p for p, c in seen.items() if c[other] and not c[usual] and out.get(p - 1) == out.get(p + 1) == other]
    return out | dict.fromkeys(between, other)


def _cells_by_line(con: sqlite3.Connection) -> dict:
    """Captured cells per printed line, with the decimal mark of the filing or of the page applied."""
    printed = collections.defaultdict(list)
    for page, t in con.execute("select page,text from bank_audit_document_cells where is_numeric=1"):
        printed[page].append((t or "").strip())
    marks = _group_marks(printed)
    out = collections.defaultdict(list)
    for page, line, col, x0, x1, t, numeric, value in con.execute(
        "select page,line_order,col_index,x0,x1,text,is_numeric,value"
        " from bank_audit_document_cells order by page,line_order,cell_index"
    ):
        v = t
        if numeric and value is not None:
            m = _LONE[marks[page]].fullmatch((t or "").strip())
            v = (-1 if "(" in t else 1) * float(m[1].replace(",", ".")) if m else value
        out[page, line].append((col, x0, x1, v))
    return out


_NUMBER = r"\(?[-\u2010-\u2015\u2212]?\d{1,3}(?:(?:\.\d{3})+|(?:,\d{3})+)\)?"
_RUN_ON = re.compile(rf"(?:\(?[IVX5][\w.\-()/ *]{{0,9}}\)?\s+)?((?:(?:{_NUMBER}|[-–—])\s+)*{_NUMBER}(?:\s+[-–—])*)")


def _split_run_ons(lns: list[int], page: int, words: dict, cells: dict) -> None:
    """Figures the capture kept as one piece of text, "(I-6) 304.858 146.403 451.261", in their own columns."""
    ends = collections.defaultdict(list)
    for ln in lns:
        for col, _, x1, v in cells[page, ln]:
            if col is not None and x1 is not None and _is_number(v):
                ends[col].append(x1)
    at = {c: sorted(x)[len(x) // 2] for c, x in ends.items() if len(x) >= 2}
    if not at:
        return
    for ln in lns:
        for cell in list(cells[page, ln]):
            _, x0, x1, v = cell
            m = isinstance(v, str) and x0 is not None and _RUN_ON.fullmatch(v.strip())
            if not m:
                continue
            tokens = m[1].split()
            here = [w for w in sorted(words.get(ln, [])) if w[0] >= x0 - 1 and w[1] <= x1 + 1][-len(tokens) :]
            if [w[2] for w in here] != tokens:
                continue
            new = []
            for left, right, t in here:
                col = min(at, key=lambda c: abs(at[c] - right))
                sign = -1 if re.match(r"\(|[-\u2010-\u2015\u2212]", t) else 1
                value = "-" if t in DASH else sign * float(re.sub(r"\D", "", t))
                if abs(at[col] - right) < 8:
                    new.append((col, left, right, value))
            if len(new) == len(tokens) == len({c for c, *_ in new}):
                cells[page, ln].remove(cell)
                have = {c for c, _, _, w in cells[page, ln] if _is_number(w) or w in DASH}
                cells[page, ln] += [c for c in new if c[0] not in have]


_TERM = re.compile(rf"(ay|aya|aylik|yillik|gunluk|ay[dl]a[nr]?|yil|yila|yil[dl]a[nr]?|gun|gune|gunden|hafta|{'|'.join(MON)})\W*$")


def _numbers_in_names(lns: list[int], words: dict, cells: dict, page: int) -> None:
    """Take out numbers that belong to a name: "Geçici Madde 4 hükümlerine tabi", "31 Aralık 2025", "14 Mevcut istikrarlı fon".

    A row's own number goes only where the rows are numbered one after the other, and
    stays when the row prints nothing else: it says that the row is there.
    """
    numbered: list[tuple[int, tuple]] = []
    for ln in sorted(lns):
        line = sorted(words.get(ln, []))
        named = [w for w in line if re.search(r"[^\W\d_]{3}", w[2])]
        for cell in list(cells[page, ln]):
            _, x0, x1, v = cell
            if x0 is None or not _is_number(v) or v % 1 or not (0 < v < 100 or 1990 < v < 2100):
                continue
            last = max((w for w in line if w[1] <= x0 + 1), default=None, key=lambda w: w[1])
            following = min((w for w in line if w[0] >= x1 - 1), default=None, key=lambda w: w[0])
            dated = v > 1990 and last is not None and low(last[2]) in MON and x0 - last[1] < 8
            term = following is not None and following[0] - x1 < 8 and _TERM.match(low(following[2]))  # "6 Aydan Kısa"
            if any(w[0] >= x1 - 1 for w in named) and not dated and not term:
                if last is None and not any("%" in w[2] for w in line if w[0] < x1 and w[1] > x0) and v < 100:
                    numbered.append((ln, cell))
                    continue
                dated = True
            if dated or term:
                cells[page, ln].remove(cell)
    steps = sum(1 for (_, a), (_, b) in zip(numbered, numbered[1:]) if b[3] == a[3] + 1)
    if steps >= 8 and steps >= 0.8 * (len(numbered) - 1):
        for ln, cell in numbered:
            if len(cells[page, ln]) > 1:
                cells[page, ln].remove(cell)


def _apart_signs(lns: list[int], page: int, words: dict, cells: dict) -> None:
    """"- 1.500" printed with a gap after the sign: the number is negative, the dash is no empty cell.

    A dash that stands where the column before prints its figures or its other
    dashes belongs to that column, however close the next number comes.
    """
    ends = {c[2] for ln in lns for c in cells[page, ln] if c[2] is not None and _is_number(c[3])}
    close = []
    for ln in lns:
        order = sorted(words.get(ln, []))
        for k, a in enumerate(order):
            if a[2] not in DASH:
                continue
            gap = order[k + 1][0] - a[1] if k + 1 < len(order) else 99
            before = a[0] - max((w[1] for w in order[:k]), default=-99)
            if 0 <= gap < 2.5 and before >= 8:
                close.append((ln, a, order[k + 1]))
            else:
                ends.add(a[1])
    for ln, a, b in close:
        if any(abs(a[1] - x) < 3 for x in ends):
            continue
        for k, (col, x0, x1, v) in enumerate(cells[page, ln]):
            if _is_number(v) and v > 0 and x0 is not None and abs(x0 - b[0]) < 1:
                cells[page, ln][k] = (col, x0, x1, -v)
                cells[page, ln] = [
                    c for c in cells[page, ln] if not (c[3] in DASH and c[1] is not None and abs(c[1] - a[0]) < 1)
                ]
                break


def _names_under_figures(lines: dict, words: dict, cells: dict, page: int, y: dict[int, float]) -> None:
    """Figures set a few points above the name of their row: "2.467.667 …" and 4 points lower "Bankalar (2)".

    The line above, 8 points away, is the end of the row before (TSKB 2022Q2, ICBCT). Read by their order alone the
    figures of a whole table slid by one row. Joined only where the name below is clearly the nearer one, twice a page,
    or once where the figures are as many as in the row above and the line after stands off too (ICBCT 2025Q4, "Diğer").
    """
    order = [ln for ln in sorted(lines) if ln in words and ln in y]
    found, clear = [], []
    for a, b, c, d in zip(order, order[1:], order[2:], [*order[3:], None]):
        figures = [v for *_, v in cells[page, b] if _is_number(v) or v in DASH]
        bare = len(figures) >= 2 and not any(re.search(r"[^\W\d_]", t) for *_, t in words[b])
        told = re.sub(r"(\(\d{1,2}\)\s*)+$", "", lines[c][0])  # less the note marks: "Bankalar (2)"
        named = _letters(told) > 3 and not any(re.fullmatch(r"[-–—(]*\d[\d.,]*\)?|[-–—]", t) for t in told.split())
        under = y[c] - y[b]
        if bare and named and under <= 5.5 and y[b] - y[a] >= under + 3 and words[c][-1][1] < words[b][0][0]:
            found.append((b, c))
            if d and y[d] - y[c] >= under + 3 and len(cells[page, a]) == len(cells[page, b]) == len(cells[page, d]) > 3:
                clear.append((b, c))
    for b, c in found if len(found) >= 2 else clear:
        lines[b] = (f"{lines[c][0]} {lines[b][0]}", lines[c][1] or lines[c][0], lines[b][2], None)
        words[b] = sorted(words[c] + words[b])
        del lines[c], words[c]


def _logical_rows(lines: dict, words: dict, block: int, first: int, last: int) -> dict:
    """Group the lines of a block into printed rows; key is (kind, id), kind 'i' = line of no block."""
    rows: collections.OrderedDict = collections.OrderedDict()
    for ln in sorted(x for x in lines if first <= x <= last):
        _, _, line_block, logical = lines[ln]
        if line_block != block:
            rows["i", ln] = [ln]
        elif ln in words and headerlike(words[ln]):
            rows["l", ln] = [ln]
        else:
            rows.setdefault(("r", logical) if logical is not None else ("l", ln), []).append(ln)
    # A "row" whose lines are interleaved with another row, or that swallows a
    # numbered row, is a capture mistake: read its lines one by one.
    broken = [
        k
        for k, v in rows.items()
        if len(v) > 1
        and (
            v[-1] - v[0] >= len(v)
            or any(x[-1] > v[0] and x[0] < v[-1] for q, x in rows.items() if q != k)
            or any(OUT.match(lines[ln][0]) and lines[ln][1] == lines[ln][0] for ln in v[1:])
        )
    ]
    for k in broken:
        for ln in rows.pop(k):
            rows["l", ln] = [ln]
    return rows


def _rising(tokens: list[str]) -> bool:
    """ "1 2 3 4", "0 20 35 50 50 75", or the same numbers over both periods name columns; "6 146 25 106" are figures (FIBA)."""
    values = [int(re.sub(r"\D.*", "", t.strip("(%*")) or 0) for t in tokens]
    half = len(values) // 2
    return values == sorted(values) or values[:half] == values[half:]


def _numbered_heading_lines(rows: dict, lines: dict, words: dict) -> set[int]:
    """Heading lines whose only digits are bucket, grade or percentage names ("1-3 Ay", "%50")."""
    lead: set[int] = set()
    for (kind, _), v in rows.items():
        joined = (
            re.sub(r"(\d) ?[-–] ?(?=\d)", r"\1-", " ".join(w[2] for w in words.get(ln, []))) for ln in v
        )
        tokens = [t for s in joined for t in s.split() if re.search(r"\d", t) or t in DASH]
        if not tokens or kind == "i":
            continue
        if any(amounts_follow(words.get(ln, [])) for ln in v):
            continue
        text = " ".join(lines[ln][0] for ln in v)
        if (
            all(re.fullmatch(r"[(%]*\d{1,3}(-\d{1,3})?[)%*]*", t) for t in tokens)
            and any(re.search(r"\d", lines[ln][0]) for ln in v)
            and not OUT.match(text)
            and (re.search(r"%|\b(ay|yil|gun|tfrs|asama|grup)", low(text)) or len(tokens) >= 4 and _rising(tokens))
        ):
            lead.update(v)
        elif re.search(r"\d[.,]\d", " ".join(tokens)) or sum(t in DASH for t in tokens) >= 2:
            break
    return lead


_OUTLINE_ONLY = re.compile(r"\W*[IVXL]+\W*")  # "XVIII.": five letters, and no name


def _label(kind: str, lns: list[int], page: int, lines: dict, words: dict, cells: dict) -> str:
    label = " ".join(lines[ln][1] or (lines[ln][0] if kind in "iu" else "") for ln in lns).strip()
    if kind in "iu":  # a title in two columns: "e.      Riskten korunma amaçlı türev finansal borçlar"
        return label if _letters(label) > 3 else " ".join(lines[ln][0] for ln in lns).strip()
    if _letters(label) > 3 and not _OUTLINE_ONLY.fullmatch(label) or lns[0] not in words:
        return label
    # The capture kept only the outline code: take the words left of the first figure.
    edge = min(
        (
            x0
            for ln in lns
            for col, x0, _, v in cells[page, ln]
            if col is not None and x0 is not None and (_is_number(v) or v in DASH)
        ),
        default=0,
    )
    text = " ".join(t for ln in lns for _, right, t in words.get(ln, []) if right < edge)
    return text if _letters(text) > 3 else label


_NOTE_REFERENCE = re.compile(r"\s+[IVX]{1,5}-\(\d{1,2}\)\s*$")


def _block_rows(page, n_cols, above, logical, lead, lines, words, cells, end):
    """Rows of a block, the lines waiting above each group of rows, and where each column is printed."""
    rows: list[dict] = []
    spans = collections.defaultdict(lambda: collections.defaultdict(list))
    waiting: list[tuple[int, bool]] = []
    heading_lines: dict[int, list[int]] = {}
    header = 0
    begun: list[str] = []
    for ln in reversed(above[-4:]):  # the first row's name may begin on the lines above the block
        text = lines[ln][0].strip()
        if _letters(text) <= 3 or re.search(r"\d|[:.]$", text) or len(text) >= 90:
            break
        if headerlike(words.get(ln, [])) and not _HALF.search(low(text)):  # "Kısa Vadeli Krediler ve" goes on below (ALNTF)
            break
        begun.append(f"{text} {begun[-1]}" if begun else text)
    inside = sorted(((k[0], v) for k, v in logical.items()), key=lambda z: z[1][0])
    for kind, lns in [("u", [ln]) for ln in above] + inside:
        label = _label(kind, lns, page, lines, words, cells)
        if (short := _NOTE_REFERENCE.sub("", label)) != label and len(short.split()) <= 3:
            label = short  # "4.1.2 Diğer IV-(11)" (TAKAS): in a short name the reference weighs as much as the name
        printed = [None] * n_cols
        if kind not in "iu":
            for ln in lns:
                for col, _, _, v in cells[page, ln]:
                    if col is not None and 0 <= col < n_cols and printed[col] is None:
                        printed[col] = v
        values = [v if _is_number(v) else 0.0 if v in DASH else None for v in printed]
        is_heading = all(ln in lead or headerlike(words[ln]) for ln in lns if ln in words) and any(
            ln in words for ln in lns
        )
        if kind not in "iu" and any(v is not None for v in values) and not is_heading:
            if any(h for _, h in waiting) or header == 0:
                header += 1
                heading_lines[header] = [ln for ln, _ in waiting]
            waiting = []
            for ln in lns:
                for col, x0, x1, v in cells[page, ln]:
                    if (
                        col is not None
                        and 0 <= col < n_cols
                        and x0 is not None
                        and (_is_number(v) or v in DASH)
                    ):
                        spans[header][col].append((x0, x1))
            rows.append(dict(label=unglued(label), cells=values, header=header, line=lns[0]))
            if len(rows) == 1 and begun:
                rows[0]["begun"] = begun
            continue
        for ln in lns:
            text = lines[ln][0]
            waiting.append((ln, is_heading or kind == "u" or bool(periodof(text, end)) and len(text) < 130))
        if kind != "u":
            rows.append(dict(label=unglued(label), cells=None, header=header, line=lns[0], inline=kind == "i"))
    return rows, spans, heading_lines


def _extent(spans: dict) -> dict:
    return {k: (min(a for a, _ in v), max(b for _, b in v)) for k, v in spans.items()}


def _edges(spans: dict, n_cols: int) -> list[float | None]:
    """Where the figures of each column end on the page."""
    ends = collections.defaultdict(list)
    for by_col in spans.values():
        for col, at in by_col.items():
            ends[col] += [x1 for _, x1 in at]
    return [sorted(ends[c])[len(ends[c]) // 2] if ends[c] else None for c in range(n_cols)]


_FIGURE = re.compile(r"\(?-?\d{1,3}(?:[.,]\d{3})*\)?|\(?-?\d+\)?")
_EQUITY = re.compile(r"tms 8")


def _equity_lines(printed: list) -> list[dict]:
    """Every line of an equity movement page as printed: its name and `(right edge, figure)` pairs.

    The capture cuts these wide pages into pieces where few cells are filled and
    drops the figures that fit no column of the piece.
    """
    texts = [" ".join(w[2] for w in line) for _, line in printed]
    if not any(_EQUITY.search(low(t)) for t in texts):
        return []
    out = []
    for no, (_, line) in enumerate(printed):
        words = sorted(line)
        last = max((k for k, w in enumerate(words) if re.search(r"[^\W\d_]{2}|[^\W\d_]\.|\+", w[2])), default=-1)
        figures, minus = [], False
        for left, right, t in words[last + 1 :]:
            t = re.sub("^[\u2010-\u2015\u2212]", "-", t)
            if t in DASH:
                minus = True
                figures.append((right, 0.0))
            elif _FIGURE.fullmatch(t):
                v = float(re.sub(r"\D", "", t))
                if minus and left - figures[-1][0] < 2.5:
                    figures.pop()
                    v = -v
                figures.append((right, -v if "(" in t or t.startswith("-") else v))
                minus = False
        out.append(dict(line=no, label=" ".join(w[2] for w in words[: last + 1]), figures=figures))
    return out


def _join_split_columns(rows: list[dict], spans: dict) -> None:
    """One printed column that the capture split in two becomes one again."""

    def right_edge(col_spans):
        return sorted(b for _, b in col_spans)[len(col_spans) // 2]

    def middle(col_spans):
        return sorted((a + b) / 2 for a, b in col_spans)[len(col_spans) // 2]

    for h, cols in spans.items():
        mine = [r["cells"] for r in rows if r["cells"] and r["header"] == h]
        while True:
            ext = _extent(cols)
            order = sorted(ext, key=lambda k: ext[k][1])
            pair = next(
                (
                    (x, y)
                    for x, y in zip(order, order[1:])
                    if (
                        abs(right_edge(cols[x]) - right_edge(cols[y])) <= 14
                        or abs(middle(cols[x]) - middle(cols[y])) <= 4  # EMLAK prints its figures in the middle of a column
                    )
                    and ext[y][0] < right_edge(cols[x])
                    and not any(c[x] is not None and c[y] is not None for c in mine)
                ),
                None,
            )
            if not pair:
                break
            x, y = pair
            cols[x] += cols.pop(y)
            for c in mine:
                if c[x] is None and c[y] is not None:
                    c[x], c[y] = c[y], None


def _heading_depth(n_cols: int) -> int:
    """How many printed lines a heading may take; a wide table names its narrow columns one word a line."""
    return 20 if n_cols >= 10 else 9


def _groups(printed: list, middle: list[float]) -> list[tuple[list, range]]:
    """Headings that stand each in the middle of as many columns, though they reach over none of them in full."""
    n, m = len(middle), len(printed)
    if m < 2 or n <= m or n % m:
        return []
    size = n // m
    over = [range(g * size, (g + 1) * size) for g in range(m)]
    space = min(b - a for a, b in zip(middle, middle[1:]))
    for x, g in zip(printed, over):
        centre = (x[0] + x[1]) / 2
        off = abs(centre - sum(middle[i] for i in g) / size)
        if off > 0.25 * space or off > 0.6 * min(abs(centre - m) for m in middle):
            return []
    return list(zip(printed, over))


def _heading_text(lns: list[int], words: dict, ext: dict, order: list[int]) -> dict[int, list[str]]:
    """Which printed heading words stand above which column."""
    text: dict[int, list[str]] = {k: [] for k in order}
    left = min((ext[k][0] for k in order), default=0)
    middle = {k: (ext[k][0] + ext[k][1]) / 2 for k in order}
    band = {}
    for i, k in enumerate(order):
        start = ext[order[i - 1]][1] + 1 if i else min(ext[k][0] - 25, ext[k][1] - 45)
        band[k] = (start, ext[k][1] + 6)
    for ln in lns[-_heading_depth(len(order)) :]:
        if ln not in words or not order:
            continue
        printed = phrases(words[ln])
        if len(printed) < 6 and len(" ".join(x[2] for x in printed)) > 150:
            continue
        periods = [x for x in printed if re.search(r"cari|onceki|20\d\d", low(x[2])) and x[1] > left - 30]
        bare = {low(x[2]).strip(" *()") for x in printed} & {"cari", "onceki", "donem"}
        stacked = bare and bare != {"cari", "onceki"}  # "Önceki" on one line, "Dönem" on the next
        if 2 <= len(periods) <= len(order) and not stacked:  # "Cari Dönem    Önceki Dönem" over the columns
            for k in order:
                nearest = min(periods, key=lambda x: abs((x[0] + x[1]) / 2 - middle[k]))
                text[k].append(nearest[2])
            continue
        last = band[order[-1]]
        spanning = [
            x
            for x in printed
            if x[1] > left - 20
            and (
                sum(
                    band[k][0] - 2 <= middle[k] <= band[k][1] and x[0] - 8 <= middle[k] <= x[1] + 8
                    for k in order
                )
                >= 2
                or x[1] - x[0] > 1.7 * (last[1] - last[0])
            )
        ]
        groups = _groups(printed, [middle[k] for k in order]) if not spanning else []
        for x, over in groups:  # "I inci Grup    II nci Grup" over "TP  YP    TP  YP"
            for n in over:
                text[order[n]].append(x[2])
        spanning += [x for x, _ in groups]
        for x in spanning[: len(spanning) - len(groups)]:
            for k in order:
                if x[0] - 8 <= middle[k] <= x[1] + 8:
                    text[k].append(x[2])
        for a, b, t in words[ln]:
            if any(x[0] <= a and b <= x[1] for x in spanning):
                continue
            whole = next((x for x in printed if x[0] <= a and b <= x[1]), (a, b))  # "Serbest" of "Serbest Tutar"
            # past the column's own edge the phrase knows better: "3" of "3 aya kadar" stands nearer to "1 aya kadar"
            tries = (((a, b), 6), (whole, 0), ((a, b), 0))
            hit = next(
                (k for x, less in tries for k in order if band[k][0] <= (x[0] + x[1]) / 2 <= band[k][1] - less), None
            )
            if hit is not None:
                text[hit].append(t)
    return text


def _complete_periods(cols: dict, order: list[int]) -> None:
    """Fill the period of columns whose heading leaves it to the reader's eye."""
    n = len(order)
    opened = [re.fullmatch(r"0?1[./]0?1[./](20\d\d)", cols[k]["text"].strip()) for k in order]
    if n == 2 and all(opened) and opened[0][1] != opened[1][1]:  # "Dönem başındaki nakit": 01.01.2025, 01.01.2024
        for k, year in zip(order, opened):
            cols[k]["period"] = "cari" if year[1] == max(y[1] for y in opened) else "onceki"
    periods = [cols[k]["period"] for k in order]
    names = [tuple(cols[k][a] for a in ("currency", "total", "bucket", "group", "weight")) for k in order]
    if set(periods) == set(_KNOWN):  # the same names repeat under each period
        for half in range(n // 2, 0 if n < 4 else 1, -1):
            if names[n - 2 * half : n - half] == names[n - half :] and any(any(x) for x in names[n - half :]):
                first = periods[n - 2 * half]
                second = "onceki" if first == "cari" else "cari"
                for i, k in enumerate(order[n - 2 * half :]):
                    cols[k]["period"] = first if i < half else second
                break
    named = [c["period"] for c in cols.values() if c["period"] in _KNOWN]
    one_date = n == 2 and {c["currency"] for c in cols.values()} == {"tp", "yp"}  # "31 Aralık 2024" over "TP  YP"
    if named == ["onceki"] and len(cols) > 1 and cols[order[-1]]["period"] == "onceki" and not one_date:
        for c in cols.values():  # only the last column is the prior period
            c["period"] = c["period"] or "cari"
    elif len(set(named)) == 1 and len(named) < len(cols):
        for c in cols.values():
            c["period"] = c["period"] if c["period"] == "iki" else named[0]


def _headers(heading_lines, spans, lines, words, first, end) -> dict[int, dict]:
    """The heading of each group of rows: `{cols: {column: attrs}, period, text}`."""
    out: dict[int, dict] = {}
    for h, waiting in heading_lines.items():
        ext = _extent(spans[h])
        order = sorted(ext, key=lambda k: ext[k][1])
        left = min((e[0] for e in ext.values()), default=0)
        lns, title = headerlines(waiting, lines, words, first, left, _heading_depth(len(order)))
        cols = {k: attrs(" ".join(v), end) for k, v in _heading_text(lns, words, ext, order).items()}
        _complete_periods(cols, order)
        for a, b in zip(order, order[1:]):  # "5 Yıl ve Üzeri  Dağıtılamayan" printed as one phrase over two columns (BURGAN)
            if cols[a]["bucket"] == cols[b]["bucket"] == "dagitilamayan" and cols[a]["text"] == cols[b]["text"]:
                cols[a]["bucket"] = bucket(re.split(r"[Dd]a[gğ][ıi]t", cols[a]["text"])[0]) or "dagitilamayan"
        period = None
        if not any(c["period"] in _KNOWN for c in cols.values()):
            # a heading of many short lines (EMLAK's funding ratio) has its period further up, on a line of its own
            top = [ln for ln in reversed(lns[:-9]) if re.match(r"\W*(cari|onceki) donem\W*(\d|$)", low(lines[ln][0]))]
            for ln in list(reversed(lns[-9:])) + title + top:
                period = periodof(lines[ln][0], end)
                period = None if period == "iki" else period
                if period:
                    break
        text = " ".join(lines[ln][0] for ln in lns)
        head = dict(cols=cols, period=period, text=text, titled=bool(title))
        before = out.get(h - 1)
        named = ("currency", "bucket", "group", "tokens", "period", "total")
        if before and not any(c[a] for c in cols.values() for a in named):
            # only a new period, or nothing: the column names above still hold
            above = before["cols"]
            if period and {c["period"] for c in above.values()} <= {None, *_KNOWN} - {period}:
                above = {k: dict(c, period=None) for k, c in above.items()}  # the other period was theirs alone
            head = dict(cols=above, period=period or before["period"], text=text)
        out[h] = head

    def any_period(h):
        return any(c["period"] for c in out[h]["cols"].values())

    def stated(h):
        periods = (c["period"] for c in out[h]["cols"].values() if c["period"] in _KNOWN)
        return out[h]["period"] or next(periods, None)

    ids = sorted(out)
    for x, y in zip(ids, ids[1:]):
        if (
            out[x]["period"] in _KNOWN
            and not out[y].get("titled")
            and not out[y]["period"]
            and not any_period(y)
        ):
            out[y]["period"] = out[x]["period"]
        told = any(c[a] for c in out[x]["cols"].values() for a in ("currency", "bucket", "group", "tokens", "total"))
        goes_on = not told and len(out[x]["cols"]) != len(out[y]["cols"])  # from the page before, over another table
        small = 2 * len(out[y]["cols"]) < len(out[x]["cols"])  # "Önceki Dönem  Oran": a table of its own under this one (ALBRK)
        if not stated(x) and stated(y) == "onceki" and not any_period(x) and not goes_on and not small:
            out[x]["period"] = "cari"
    return out


_KEY_STYLES = (  # "1- Merkezi yönetimlerden …", "1. …", "(1) …"
    re.compile(r"(?:^|\s)(\d{1,2})\s*[-–]\s*(?=[A-ZÇĞİÖŞÜŞ])"),
    re.compile(r"(?:^|\s)(\d{1,2})\s*[.:)]\s*(?=[A-ZÇĞİÖŞÜŞ])"),
    re.compile(r"\((\d{1,2})\)\s*(?=[A-ZÇĞİÖŞÜŞ])"),
    re.compile(r"(?:^|\s)(\d{1,2})\s+(?=[A-ZÇĞİÖŞÜŞ])"),
)


_CLASS = re.compile(r"alacak|yatirim|kredi|menkul|kobi")


def _column_key(printed: list) -> list[dict[int, str]]:
    """The key of risk classes printed near a table whose columns are headed by numbers only."""
    keys = []
    for style in _KEY_STYLES:
        found: dict[int, str] = {}
        last = None
        for _, line in printed:
            text = " ".join(w[2] for w in line)
            marks = list(style.finditer(text))
            if marks and marks[0].start() > 3 and last:  # the name above runs on to this line
                found[last] += " " + text[: marks[0].start()].strip()
            last = None
            for m, after in zip(marks, [*marks[1:], None]):
                no, name = int(m[1]), text[m.end() : after.start() if after else None].strip()
                if no not in found or _CLASS.search(low(name)) and not _CLASS.search(low(found[no])):
                    found[no], last = name, no
        n = 0
        while n + 1 in found:
            n += 1
        names = [found[k] for k in range(1, n + 1)]
        if n >= 6 and sum(bool(_CLASS.search(low(x))) for x in names) >= 0.8 * n and "merkezi yonetim" in low(names[0]):
            keys.append({k + 1: x for k, x in enumerate(names)})
    return keys


def _apply_key(headers: dict, keys: list[dict[int, str]], end) -> None:
    """Put the name from the key in place of the number above each column."""
    for head in headers.values():
        order = sorted(head["cols"])
        number = {}
        for k in order:
            m = re.search(r"(?:^|\s)\(?(\d{1,2})\)?(?:\s*\(\*+\))?\s*$", head["cols"][k]["text"])
            if m:
                number[k] = int(m[1])
        for k in order:  # a footnote mark before the first column is not its number
            if number.get(k) in (1, 2):
                break
            number.pop(k, None)
        seq = [number[k] for k in order if k in number]
        if len(seq) < 5 or seq != sorted(set(seq)):
            continue
        for i, k in enumerate(order):  # a number the page prints aside: its neighbours name it
            if k not in number and i and order[i - 1] in number and i + 1 < len(order):
                if number.get(order[i + 1]) == number[order[i - 1]] + 2:
                    number[k] = number[order[i - 1]] + 1
        first = min(number, key=order.index)
        if number[first] == 2 and order.index(first):
            number[order[order.index(first) - 1]] = 1
        key = next((q for q in keys if len(q) >= max(number.values())), None)
        if not key:
            continue
        for k, no in number.items():
            period = head["cols"][k]["period"]
            head["cols"][k] = {**attrs(key[no], end), "period": period}


def _join_repeated_halves(rows: list[dict], n_cols: int) -> None:
    """Two lines that share the columns between them in one and the same way, three times or more in a table, are one row."""
    held = [frozenset(c for c, v in enumerate(r["cells"] or ()) if v is not None) for r in rows]
    pairs, i = [], 0
    while i + 1 < len(rows):
        A, B = held[i], held[i + 1]
        if len(A) > 1 and len(B) > 1 and not A & B and len(A | B) == n_cols and rows[i]["header"] == rows[i + 1]["header"]:
            pairs.append(i)
            i += 1
        i += 1
    alone = sum(1 for h in held if 0 < len(h) < n_cols) - 2 * len(pairs)
    if len(pairs) < 3 or alone or len({(held[i], held[i + 1]) for i in pairs}) > 2:
        return
    for i in reversed(pairs):
        a, b = rows[i], rows[i + 1]
        a["cells"] = [v if v is not None else w for v, w in zip(a["cells"], b["cells"])]
        a["label"] = f"{a['label']} {b['label']}".strip()
        del rows[i + 1]


def _join_halves(rows: list[dict], n_cols: int) -> None:
    """A name on two lines with some of its figures on each: "Serbest Meslek  1  1" over "Hizmetleri  421.822  177.126  0".

    Only where the two lines fill each other's gaps in turn and the table leaves no other cell empty. Where the same
    columns stand apart again and again (ZIRAATK 2022Q4, half the cells of a box set in its middle) the names may say anything.
    """
    held = [{c for c, v in enumerate(r["cells"]) if v is not None} for r in rows if r["cells"]]
    if n_cols < 6:
        return
    _join_repeated_halves(rows, n_cols)
    if sum(len(h) >= n_cols - 1 for h in held) < 0.7 * len(held):
        return
    i = 0
    while i + 1 < len(rows):
        a, b = rows[i], rows[i + 1]
        i += 1
        if not (a["cells"] and b["cells"] and a["header"] == b["header"]):
            continue
        name, rest = low(a["label"]).split(), low(b["label"]).split()
        if not name or not 0 < len(rest) <= 3 or name[-1][:5] == rest[-1][:5]:  # "Diğer yükümlülükler", "Türev yükümlülükler"
            continue
        A, B = ({c for c, v in enumerate(r["cells"]) if v is not None} for r in (a, b))
        turns = sum((c in A) != (c + 1 in A) for c in range(n_cols - 1))
        if A & B or len(A | B) < n_cols or turns < 2:
            continue
        a["cells"] = [v if v is not None else w for v, w in zip(a["cells"], b["cells"])]
        a["label"] = f"{a['label']} {b['label']}"
        del rows[i]


def _join_number_lines(rows: list[dict]) -> None:
    """ "IV." with half of the figures, and under it "Toplam Kapsamlı Gelir" with the other half: one row, printed uneven (FIBA)."""
    held = [{c for c, v in enumerate(r["cells"] or ()) if v is not None} for r in rows]
    for i in reversed(range(1, len(rows) - 1)):
        a, b, both = rows[i], rows[i + 1], held[i] | held[i + 1]
        if (
            re.fullmatch(r"\W*([IVX]+|\d{1,2}(\.\d{1,2})+)\W*", a["label"]) and re.match(r"[^\W\d_]{3}", b["label"])
            and held[i] and held[i + 1] and not held[i] & held[i + 1] and len(both) >= 4 and both in (held[i - 1], *held[i + 2 : i + 3])
            and a["header"] == b["header"]
        ):  # fmt: skip
            a["cells"] = [v if v is not None else w for v, w in zip(a["cells"], b["cells"])]
            a["label"] = f"{a['label']} {b['label']}"
            del rows[i + 1]


def _join_line_above(rows: list[dict], n_cols: int) -> None:
    """A line of figures, and under it the name of the row with the one figure the line lacks (EXIM 2025Q4, "2 Sanayi")."""
    for i in reversed(range(len(rows) - 1)):
        a, b = rows[i], rows[i + 1]
        if a["label"].strip() or not (a["cells"] and b["cells"] and b["label"].strip() and a["header"] == b["header"]):
            continue
        A, B = ({c for c, v in enumerate(r["cells"]) if v is not None} for r in (a, b))
        if n_cols >= 6 and len(B) <= 2 and not A & B and len(A | B) >= n_cols - 1:
            b["cells"] = [v if v is not None else w for v, w in zip(a["cells"], b["cells"])]
            del rows[i]


def _names_without_figures(rows: list[dict]) -> None:
    """ "Yurtiçinde yerleşik kişiler 27.396.911": the row's first figures belong to its cells, not to its name."""
    for row in rows:
        values = {abs(v) for v in row["cells"] or () if _is_number(v)}
        while values and (m := re.search(r"\s+\(?-?(\d{1,3}(?:[.,]\d{3})+)\)?$", row["label"])):
            if float(re.sub(r"[.,]", "", m[1])) not in values:
                break
            row["label"] = row["label"][: m.start()]


def _numbers_alone(rows: list[dict]) -> None:
    """ "6 ... toplam risk tutarı" / "(4 ve 5 inci satırların toplamı) 2,522,016": the number of the row is no figure of it."""
    for row, below in zip(rows, rows[1:]):
        printed = [v for v in row["cells"] or () if v is not None]
        number = re.match(r"\d{1,2}\b", row["label"])
        if number and printed == [float(number[0])] and below["cells"] and re.match(r"[(a-zçğıöşü]", below["label"]):
            row["cells"] = None


_HALF = re.compile(r"(\b(ve|veya|ile|farki|farki kar|gelire|zarara)|,|\([^)]*)\s*$")


def _name_variants(rows: list[dict]) -> None:
    """A row name may start up to three lines before its figures, or go on after them.

    Between two rows of figures the same words may then end one name or start the
    next: `ways` keeps the readings apart, for a table names its rows in one way.
    """
    for i, r in enumerate(rows):
        r["variants"] = (r["label"],)
        if r["cells"] is None:
            continue
        starts, text = [], ""
        for k in range(i - 1, max(-1, i - 4), -1):
            if rows[k]["cells"] is not None:
                break
            text = f"{rows[k]['label']} {text}".strip()
            starts.append(text)
        starts += [f"{begun} {text}".strip() for begun in r.get("begun", ())]
        if starts and re.match(r"\(%\)\s+[A-ZÇĞİÖŞÜ]", r["label"]):
            r["label"], r["variants"] = "(%)", ("(%)",)  # the heading of the next part stood on the same line (TSKB)
        nxt = rows[i + 1] if i + 1 < len(rows) else None
        if starts and re.fullmatch(r"\([^()]*\)", r["label"].strip()):
            nxt = None  # "(%)", "(4 ve 5 inci satırların toplamı)": the end of a name, never the start of the next one (TSKB, AKTIF)
        after = nxt["label"] if nxt and nxt["cells"] is None and nxt.get("inline") else ""
        r["variants"] += tuple(f"{before} {r['label']}" for before in starts)
        r["lines"] = tuple((k, 0) for k in range(len(starts) + 1))  # lines each reading takes from above and below
        if after:
            r["variants"] += tuple(f"{before} {r['label']} {after}".strip() for before in ["", *starts[:1]])
            r["lines"] += tuple((k, 1) for k in range(1 + bool(starts)))
            if starts:
                own = (r["label"],)
                over = (*own, *(f"{before} {r['label']}" for before in starts))
                r["ways"] = (over, (*own, f"{r['label']} {after}"), (*own, f"{starts[0]} {r['label']} {after}"))
        cut = re.match(r"(\W*\d+(?:\.\d+)+\.?)\s+(\S+(?:\s\S+)?)$", r["label"])
        if starts and cut and not re.match(r"\W*\d", starts[0]):
            # "Kredi Kartları ve Bankacılık Hizmetlerine İlişkin Promosyon Uyg." over "2.1.10. Taah." (SKBNK)
            r["variants"] = (f"{cut[1]} {starts[0]} {cut[2]}", *r["variants"])
            r["lines"] = ((1, 0), *r["lines"])
        numbered = re.match(r"\W*\d", r["label"])
        if starts and not numbered and _HALF.search(low(rows[i - 1]["label"] if i and rows[i - 1]["cells"] is None else starts[0])):
            # "... diğer kapsamlı gelire" / "Yansıtılan finansal varlıklar": the second half alone names no row
            whole = [k for k, (above, _) in enumerate(r["lines"]) if above]
            r["variants"], r["lines"] = (tuple(x[k] for k in whole) for x in (r["variants"], r["lines"]))
            r.pop("ways", None)


def _carry_headers(grids: list[dict]) -> None:
    """A table continued without a heading (next page or next block) keeps the heading above it."""
    prev = None
    named = ("period", "weight", "currency", "bucket", "tokens")
    for g in grids:
        h = min(g["headers"], default=None)
        if h is not None and prev and g["page"] - prev["page"] in (0, 1):
            mine, above = g["headers"][h], prev["headers"][max(prev["headers"])]
            same_page = g["page"] == prev["page"]
            silent = not mine["period"] and not any(c[a] for c in mine["cols"].values() for a in named)
            if same_page and g["titled"]:
                silent = _goes_on_below(g, prev, mine)
            if silent:
                placed = _by_edges(g, prev, above) if same_page else {}
                if placed:
                    g["headers"][h] = {**above, "cols": mine["cols"] | placed, "inherited": True}
                elif prev["n_cols"] == g["n_cols"]:
                    g["headers"][h] = {**above, "inherited": True}
        prev = g


def _heading_of_the_twin(grids: list[dict]) -> None:
    """A table whose heading was lost takes that of its prior-period copy, printed right after it with the same columns
    and rows.

    EMLAK prints five lines of the first row's name between the risk weights and the first figure.
    """
    kinds = ("weight", "bucket", "currency")
    for g, below in ((g, x) for k, g in enumerate(grids) for x in grids[k + 1 : k + 3]):
        h, h2 = min(g["headers"], default=None), min(below["headers"], default=None)
        if h is None or h2 is None or below["page"] - g["page"] not in (0, 1) or g["n_cols"] != below["n_cols"]:
            continue
        mine, theirs = g["headers"][h], below["headers"][h2]
        if mine["period"] or any(c["text"] for c in mine["cols"].values()):
            continue
        named = [c for c in theirs["cols"].values() if any(c[a] for a in kinds)]
        dated = {theirs["period"], *(c["period"] for c in theirs["cols"].values())} - {None}
        rows = {low(r["label"]) for r in g["rows"] if r["cells"]} & {low(r["label"]) for r in below["rows"] if r["cells"]}
        if len(named) >= 0.5 * len(theirs["cols"]) and dated == {"onceki"} and len(rows) >= 5:
            cols = {j: dict(c, period=None) for j, c in theirs["cols"].items()}
            g["headers"][h] = {**theirs, "cols": cols, "period": "cari", "inherited": True}


def _same_columns(g: dict, other: dict, least: int) -> bool:
    here, there = g.get("edges") or (), other.get("edges") or ()
    both = [abs(x - y) <= 4 for x, y in zip(here, there) if x is not None and y is not None]  # a column may be empty
    return len(here) == len(there) >= least and len(both) >= len(here) - 1 and all(both)


def _goes_on_below(g: dict, prev: dict, mine: dict) -> bool:
    """Is the line over this block a piece of a row's name, not a heading, the figures standing in the columns above?

    EMLAK's risk weights: "14 Bankalar ve aracı kurumlardan olan kısa vadeli alacaklar ile kısa" cut the table in two.
    """
    if not _same_columns(g, prev, 6):
        return False
    if sim(g["rows"][0]["label"], prev["rows"][0]["label"]) >= 0.8:
        return False  # the same table once more, for the other period
    said = [c for c in mine["cols"].values() if c["text"]]
    return len(said) <= 2 and not mine["period"] and not any(c[a] for c in said for a in ("period", "weight", "currency", "bucket"))


def _by_edges(g: dict, prev: dict, above: dict) -> dict[int, dict]:
    """The block was cut into other columns (a note reference more or less): match them by where they end."""
    out = {}
    for j, x in enumerate(g.get("edges") or ()):
        near = [k for k, y in enumerate(prev.get("edges") or ()) if x is not None and y is not None and abs(x - y) <= 4]
        if len(near) == 1 and near[0] in above["cols"]:
            out[j] = above["cols"][near[0]]
    mine = sum(x is not None for x in g.get("edges") or ())
    return out if len(out) >= max(2, mine - 1) else {}  # a column of row numbers may have no counterpart


# Pairs of tables with the same rows and columns: only the title says which of the two it is.
_EITHER = {
    "owned": (re.compile(r"istirak"), re.compile(r"bagli ortakl")),
    "derivatives": (
        re.compile(r"turev finansal varlik|pozitif fark|aktif (hesap|kalem)l[ae]r"),
        re.compile(r"turev finansal (borc|yukumluluk)|negatif fark|pasif (hesap|kalem)l[ae]r"),
    ),
    "pledged": (
        re.compile(r"^(?!.*(repo|teminat|bloke)).*(devlet borclanma|itfa edilmis maliyet)"),
        re.compile(r"repo islemlerine konu|teminata verilen"),
    ),
    "fixed": (
        re.compile(r"maddi olmayan duran varlik"),
        re.compile(r"yatirim amacli gayrimenkul|satis amacli (elde|duran)|ertelenmis vergi"),
    ),
    "held": (re.compile(r"satis amacli (elde|duran)"), re.compile(r"yatirim amacli gayrimenkul")),
    "leases": (
        re.compile(r"kiralama\w*( islem\w*)?( (kaynaklanan|dogan))? alacak"),
        re.compile(r"kiralama\w*( islem\w*)?( (kaynaklanan|dogan))? (yukumluluk|borc)"),
    ),
}
_TITLE = re.compile(r"iliskin|hareket|kote|sektor|bilgi|tablo|islemlerine konu|teminata verilen")


def subject_of(text: str) -> dict[str, int]:
    """Which one of each pair the words are about: {"owned": 0} for associates, {"owned": 1} for subsidiaries."""
    t = low(text)
    out = {}
    for pair, (one, other) in _EITHER.items():
        if pair == "owned" and ("birlikte kontrol" in t or "is ortakl" in t):
            continue
        a, b = bool(one.search(t)), bool(other.search(t))
        if a != b:
            out[pair] = int(b)
    return out


def _subject_so_far(about: dict[str, int], texts: list[str]) -> dict[str, int]:
    for text in texts:
        if len(text) <= 130 and _TITLE.search(low(text)):
            about = about | subject_of(text)
    return about


def load_grids(capture_db: str, pdf: str, bank: str, period: str, kind: str) -> list[dict]:
    """Every printed table of one filing, in reading order."""
    import fitz  # PyMuPDF

    from src.audit_reports.document_capture import _page_word_lines

    con = sqlite3.connect(f"file:{capture_db}?mode=ro", uri=True)
    scope = (bank, period, kind)
    for table in ("lines", "cells", "blocks"):
        con.execute(
            f"create temp table bank_audit_document_{table} as select * from main.bank_audit_document_{table}"
            " where bank_ticker=? and period=? and kind=?",
            scope,
        )
    doc = fitz.open(pdf)
    end = (int(period[:4]), int(period[-1]) * 3)
    pages: dict[int, dict] = collections.defaultdict(dict)
    for page, ln, text, label, block, logical in con.execute(
        "select page,line_order,text,label,block_id,logical_row from bank_audit_document_lines"
    ):
        pages[page][ln] = (text or "", label or "", block, logical)
    cells = _cells_by_line(con)
    blocks = collections.defaultdict(list)
    for page, block, first, last, n_cols in con.execute(
        "select page,block_id,first_line,last_line,n_cols from bank_audit_document_blocks order by page,block_id"
    ):
        blocks[page].append((block, first, last, n_cols))
    grids: list[dict] = []
    tail = ""  # the text after the last table of the previous page
    about: dict[str, int] = {}  # what the last titles were about, where two tables look the same
    for page in sorted(pages):
        lines = pages[page]
        printed = _page_word_lines(doc[page - 1])[0]
        words, y = {}, {}
        for ln, (text, *_) in lines.items():
            for q in (ln, ln - 1, ln + 1):
                if 0 <= q < len(printed) and " ".join(w[2] for w in printed[q][1]).split() == text.split():
                    words[ln], y[ln] = printed[q][1], printed[q][0]
                    break
        _names_under_figures(lines, words, cells, page, y)
        keys = _column_key(printed)
        done = min(lines) - 1
        for block, first, last, n_cols in blocks[page]:
            above = [ln for ln in sorted(lines) if done < ln < first][-24 if n_cols >= 10 else -14 :]
            inside = [ln for ln in lines if first <= ln <= last]
            about = _subject_so_far(about, [lines[ln][0] for ln in sorted(lines) if done < ln < first])
            _split_run_ons(inside, page, words, cells)
            _apart_signs(inside, page, words, cells)
            _numbers_in_names(inside, words, cells, page)
            logical = _logical_rows(lines, words, block, first, last)
            lead = _numbered_heading_lines(logical, lines, words)
            rows, spans, heading_lines = _block_rows(
                page, n_cols, above, logical, lead, lines, words, cells, end
            )
            _join_split_columns(rows, spans)
            headers = _headers(heading_lines, spans, lines, words, first, end)
            if keys:
                _apply_key(headers, keys, end)
            _join_number_lines(rows)
            _join_halves(rows, n_cols)
            _join_line_above(rows, n_cols)
            _names_without_figures(rows)
            _numbers_alone(rows)
            _name_variants(rows)
            context = " ".join(lines[ln][0] for ln in above)
            if len(above) < 3 and done < min(lines):
                context = f"{tail} {context}"
            if any(r["cells"] for r in rows):
                titled = any(OUT.match(lines[ln][0]) or headerlike(words.get(ln, [])) for ln in above)
                grids.append(
                    dict(
                        page=page,
                        block=block,
                        n_cols=n_cols,
                        rows=rows,
                        headers=headers,
                        context=context,
                        titled=titled,
                        edges=_edges(spans, n_cols),
                        about=about,
                    )
                )
            about = _subject_so_far(about, [lines[ln][0] for ln in sorted(inside)])
            done = last
        if page <= 45 and grids and grids[-1]["page"] == page and max(n for *_, n in blocks[page]) >= 9:
            whole = _equity_lines(printed)
            if whole:
                grids[-1]["equity_lines"] = whole
        rest = [lines[ln][0] for ln in sorted(x for x in lines if x > done)]
        about = _subject_so_far(about, rest)
        tail = " ".join(rest[-8:])
    con.close()
    _heading_of_the_twin(grids)
    _carry_headers(grids)
    return grids
