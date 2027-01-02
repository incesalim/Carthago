"""Rebuild the printed tables of one filing from its document capture.

Input is the capture database (`scripts/backfill_document_capture.py`) and the
PDF it was made from. Output is one dict per printed block: its rows, and for
every group of rows the heading the bank printed above it, column by column.

A grid row is `{label, cells, header, line, variants}`. `cells` is None for a
label-only line. A printed dash is 0.0; a cell the bank left empty is None.
"""

from __future__ import annotations

import bisect
import collections
import itertools
import re
import sqlite3
import statistics

from src.audit_reports.note_table_headers import (
    BROKEN,
    DASH,
    DATE,
    MON,
    OUT,
    amounts_follow,
    attrs,
    bucket,
    dated_alone,
    figure,
    headerlike,
    headerlines,
    low,
    odd_marks,
    parted,
    periodof,
    phrases,
    sim,
    unglued,
    years_before,
)

_GROUPED = re.compile(r"\(?-?\d{1,3}(?:(,)\d{3}(?:,\d{3})*|(\.)\d{3}(?:\.\d{3})*)\)?")
_KNOWN = ("cari", "onceki")
_PRIOR = re.compile(r"^\s*(?:Cari|CARİ|CARI)\b")


def _is_number(v) -> bool:
    return isinstance(v, (int, float))


def _letters(s: str) -> int:
    return sum(ch.isalpha() for ch in s)


_SLIP = re.compile(r"\(?[1-9]\d{0,2}[.,]\d{3}\)?")
# rows that hold no amounts: "Hisse başına kâr 5.331", "sermaye oranı (%) 2,632", "ABD doları kuru 41,503"
# and "3.1 Hisse senedi sahiplerine 1,909": the earnings per share of the table of profit distribution (ZIRAAT)
_NO_AMOUNT = re.compile(r"hisse bas|%|\boran|\bkur|ortalama|katsay|\badet|\bbp\b|endeks|^\W*[34]\.[1-4]\.? .*hisse senedi sahip")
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


_MINUS = re.compile(r"(?<![^\s(])[\u2010-\u2012\u2212](?=\d)")


def _holds_amounts(at: tuple, found_on: dict, lines: dict, amounts: set, mark: str) -> bool:
    """Is a line with "18.771" among figures like 7,865 a line of amounts? Ratios and earnings per share stand in such columns too."""
    page, line = at
    row = found_on[at]
    text, block = lines.get(at, ("", None))
    if _NO_AMOUNT.search(low(text)):
        return False
    if any((m := _GROUPED.fullmatch(t)) and (m[1] or m[2]) == mark for _, t in row):
        return True
    if any((page, block, col) in amounts and re.fullmatch(r"\(?-?\d+[.,]\d{1,2}\)?", t) for col, t in row):
        return False  # "12,731 9,78" (ISCTR): the other period's figure is a ratio
    named = re.search(r"[^\W\d_]{3}", text)
    # "2,500 2,500" under "Sermaye koruma tamponu oranı (%)" (TSKB); "… maddesinin birinci 8.615" above "… tutarına oranı (%)" (GARAN)
    beside = " ".join(lines.get((page, line + k), ("",))[0] for k in (-1, 1) if not named or (page, line + k) not in found_on)
    return not _NO_AMOUNT.search(low(beside))


def _cells_by_line(con: sqlite3.Connection) -> dict:
    """Captured cells per printed line, with the decimal mark of the filing or of the page applied."""
    printed = collections.defaultdict(list)
    for page, t in con.execute("select page,text from bank_audit_document_cells where is_numeric=1"):
        printed[page].append((t or "").strip())
    marks = _group_marks(printed)
    lines = {(p, ln): (text or "", b) for p, ln, text, b in con.execute("select page,line_order,text,block_id from bank_audit_document_lines")}
    found = con.execute(
        "select page,line_order,col_index,x0,x1,text,is_numeric,value"
        " from bank_audit_document_cells order by page,line_order,cell_index"
    ).fetchall()
    amounts = {  # the columns that hold amounts
        (page, lines.get((page, line), ("", None))[1], col)
        for page, line, col, _, _, t, numeric, _ in found
        if numeric and (m := _GROUPED.fullmatch((t or "").strip())) and (m[1] or m[2]) == marks[page]
    }
    kinds = collections.defaultdict(collections.Counter)
    for page, line, col, _, _, t, *_ in found:
        t = (t or "").strip()
        if odd_marks(t) is not None or _GROUPED.fullmatch(t):
            kinds[page, lines.get((page, line), ("", None))[1], col][bool(_GROUPED.fullmatch(t))] += 1
    fine = {column for column, c in kinds.items() if c[False] > max(1, c[True])}  # "1,212,414,500.002" TL all the way down (TEB)
    found_on = collections.defaultdict(list)
    for page, line, col, _, _, t, *_ in found:
        found_on[page, line].append((col, (t or "").strip()))
    out = collections.defaultdict(list)
    said = collections.defaultdict(list)
    for page, line, col, x0, x1, t, numeric, value in found:
        odd = not numeric and bool(_MINUS.search(t or ""))  # a hyphen of its own for the minus sign: "\u2010171.340.162" (ISCTR 2023Q4)
        t = _MINUS.sub("-", t or "") if odd else t
        v, t = t, (t or "").strip()
        text, block = lines.get((page, line), ("", None))
        if numeric and value is not None:
            m = _LONE[marks[page]].fullmatch(t)
            v = (-1 if "(" in t else 1) * float(m[1].replace(",", ".")) if m else value
            if m and _SLIP.fullmatch(t) and (page, block, col) in amounts and _holds_amounts((page, line), found_on, lines, amounts, marks[page]):
                v = value  # "(18.771)" among figures like 7,865 (ANADOLU)
        if (whole := odd_marks(t)) is not None and (page, block, col) not in fine:
            v = whole
        if odd and t[0] == "-" and ((m := _LONE[marks[page]].fullmatch(t[1:])) or _GROUPED.fullmatch(t[1:])):
            v = -(float(m[1].replace(",", ".")) if m else float(re.sub(r"\D", "", t)))
        if _is_number(v) and v > 0 and t.startswith("(") and ")" not in t and re.search(r"[.,]\d{3}$", t):
            rest = text[text.rfind(t) + len(t) :]
            if not re.search(r"[^\W\d_]", rest):  # "(23,476": the bank forgot to close the bracket; in a sentence words follow
                v = -v
        out[page, line].append((col, x0, x1, v))
        said[page, line].append(t)
    for at, texts in said.items():
        for k in [k for k, t in enumerate(texts) if t.endswith("000") and odd_marks(t) is not None]:
            out[at][k] = _without_zeros(out[at], k)
        if any(t.endswith(".") or " ." in t for t in texts):
            _mend(out[at], texts)
    return out


def _without_zeros(cells: list[tuple], k: int) -> tuple:
    """The cell "804.120,000" as 804,120 where the row adds up to its last figure only so (EXIM 2026Q1)."""
    col, x0, x1, v = cells[k]
    others = [c[3] for c in cells if c[0] is not None and _is_number(c[3]) and c is not cells[k]]
    adds_up = len(others) > 2 and abs(sum(others[:-1]) + v / 1000 - others[-1]) < 2
    return (col, x0, x1, v / 1000) if adds_up else cells[k]


def _mend(cells: list[tuple], texts: list[str]) -> None:
    """One figure for "88. 459" (KLNMA 2021Q3) and "7 .322.171" (AKBNK 2023Q4), which the capture split or kept as text."""
    k = 0
    while k < len(cells):
        col, x0, x1, v = cells[k]
        nxt = cells[k + 1] if k + 1 < len(cells) else None
        whole = " ".join(texts[k : k + 2]) if nxt and x1 is not None and nxt[1] is not None and -0.5 <= nxt[1] - x1 < 3.5 else ""
        if col is not None and (m := BROKEN.fullmatch(texts[k])):
            cells[k] = (col, x0, x1, figure(m))
            for j in [j for j, c in enumerate(cells) if c[0] is None and c[1] is not None and x0 - 1 <= c[1] < x1][::-1]:
                del cells[j], texts[j]  # its first half, taken once more on its own
                k -= j < k
        elif whole and (m := BROKEN.fullmatch(whole)):
            cells[k : k + 2] = [(nxt[0], x0, nxt[2], figure(m))]
            texts[k : k + 2] = [whole]
        k += 1


_NUMBER = r"\(?[-\u2010-\u2015\u2212]?\d{1,3}(?:(?:\.\d{3})+|(?:,\d{3})+)\)?"
_RUN_ON = re.compile(rf"(?:\(?[IVX5][\w.\-()/ *]{{0,9}}\)?\s+)?((?:(?:{_NUMBER}|[-–—])\s+)*{_NUMBER}(?:\s+[-–—])*)")


def _part_glued(lns: list[int], page: int, words: dict, cells: dict) -> None:
    """"304.009.803120.914.499": the figures of two columns with no blank between them (ALBRK 2023Q2, YKBNK 2021Q1)."""
    for ln in lns:
        for k, w in enumerate(words.get(ln, [])):
            if (pair := parted(w)) is None:
                continue
            hit = next((c for c in cells[page, ln] if c[1] is not None and abs(c[1] - w[0]) < 1 and c[2] - 1 <= w[1] + 1), None)
            ends = collections.defaultdict(list)
            for other in lns:
                for col, _, x1, v in cells[page, other]:
                    if other != ln and col is not None and x1 is not None and _is_number(v):
                        ends[col].append(x1)
            at = {c: sorted(x)[len(x) // 2] for c, x in ends.items() if len(x) >= 2}
            if hit is None or not at:
                continue
            new = []
            for left, right, t in pair:
                col = min(at, key=lambda c: abs(at[c] - right))
                new.append((col, left, right, (-1 if t[0] in "(-" else 1) * float(re.sub(r"\D", "", t))))
            have = {c for c, *_ in cells[page, ln]} - {hit[0]}
            if new[0][0] != new[1][0] and not {c for c, *_ in new} & have:
                at_cell = cells[page, ln].index(hit)
                cells[page, ln][at_cell : at_cell + 1] = new
                words[ln] = [*words[ln][:k], *pair, *words[ln][k + 1 :]]
                break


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


def _one_row_of_figures(lines: dict, words: dict, cells: dict, page: int, y: dict[int, float]) -> None:
    """The dashes of a row a few points above its figures: "- - - - - - -" over "34  34" (ALNTF 2025Q4). Together they fill
    every column of their table."""
    def columns(ln: int) -> list:
        return [c[0] for c in cells.get((page, ln), ()) if c[0] is not None and (_is_number(c[3]) or c[3] in DASH)]

    order = [ln for ln in sorted(lines) if ln in words and ln in y]
    most = collections.Counter(len({*columns(ln)}) for ln in order)
    full = max((n for n, times in most.items() if n >= 7 and times >= 5), default=0)
    for a, b in zip(order, order[1:]) if full else ():
        above, below = columns(a), columns(b)
        if (
            len(above) >= 2 and below and not {*above} & {*below} and len(above) + len(below) == full
            and y[b] - y[a] <= 6.5 and lines[a][2] == lines[b][2] and not re.search(r"[^\W\d_]", lines[a][0])
        ):  # fmt: skip
            words[b] = sorted(words[a] + words[b])
            cells[page, b] = sorted([*cells[page, a], *cells[page, b]], key=lambda c: (c[1] is None, c[1] or 0))
            lines[b] = (" ".join(t for *_, t in words[b]) if not re.search(r"[^\W\d_]", lines[b][0]) else f"{lines[b][0]} {lines[a][0]}", *lines[b][1:])
            del lines[a], words[a], cells[page, a]


def _lifted_dashes(lines: dict, words: dict, cells: dict, page: int, y: dict[int, float]) -> list[int]:
    """A column of dashes printed a few points above its rows: "-" over "İhtisas Dışı Krediler 151.322.073 11.004.983 -" (TSKB
    2024Q4, 2026Q1), and the capture knows nothing of the column. Each goes into the row under it; returns the rows so mended."""
    order = [ln for ln in sorted(lines) if ln in words and ln in y]
    figures = lambda ln: [c for c in cells.get((page, ln), ()) if c[1] is not None and (_is_number(c[3]) or c[3] in DASH)]  # noqa: E731
    found = []
    for a, b in zip(order, order[1:]):
        one, below = figures(a), figures(b)
        if len(one) == 1 and one[0][3] in DASH and len(below) >= 3 and not any(c[1] - 3 <= one[0][2] and c[2] + 3 >= one[0][1] for c in below):
            found.append((a, b, one[0][1]))
    at = next((x for *_, x in found if sum(abs(z - x) <= 2 and y[b] - y[a] <= 6.5 for a, b, z in found) >= 5), None)
    if at is not None:  # many other rows have a figure there: the capture knows the column (the equity table of VAKBN 2021Q2)
        alone = {a for a, _, x in found if abs(x - at) <= 2}
        there = [ln for ln in order if ln not in alone and lines[ln][2] is not None and any(c[0] is not None and c[1] - 3 <= at <= c[2] + 3 for c in figures(ln))]
        if 2 * len(there) >= len(alone):
            at = None
    mended = []
    for a, b, x in found if at is not None else ():
        if abs(x - at) > 2 or y[b] - y[a] > 11:
            continue
        words[b] = sorted(words[a] + words[b])
        name = [t for *_, t in words[a] if t not in DASH] if not y[b] - y[a] <= 6.5 else []
        last = [w for w in words[b] if w[2] not in name]
        words[b] = [*[w for w in words[a] if w[2] in name], *last]  # the first line of the name, then the row
        cells[page, b] = sorted([*cells[page, a], *cells[page, b]], key=lambda c: (c[1] is None, c[1] or 0))
        label = " ".join(t for *_, t in words[b] if re.search(r"[^\W\d_]", t))
        lines[b] = (" ".join(t for *_, t in words[b]), label, *lines[b][2:])
        del words[a], cells[page, a], y[a]
        lines[a] = ("", "", None, None)  # no gap between two rows: `_unseen` goes by the numbers of the lines
        mended.append(b)
    return mended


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
        if bare and named and under <= 6.5 and y[b] - y[a] >= under + 3 and words[c][-1][1] < words[b][0][0]:
            found.append((b, c))
            if d and y[d] - y[c] >= under + 3 and len(cells[page, a]) == len(cells[page, b]) == len(cells[page, d]) > 3:
                clear.append((b, c))
    for b, c in found if len(found) >= 2 else clear:
        lines[b] = (f"{lines[c][0]} {lines[b][0]}", lines[c][1] or lines[c][0], lines[b][2], None)
        words[b] = sorted(words[c] + words[b])
        del lines[c], words[c]


def _figures_under_names(lines: dict, words: dict, cells: dict, page: int, y: dict[int, float]) -> None:
    """The same the other way round: "1 alacaklar" and 4 points lower its figures, the next name 9 points below them (KLNMA 2020).

    Read by their order the figures went to the row after. Asked for five times on a page, or once where the name has its own
    number, no figures, and stands off from the line before ("2.9 Diğer" / "-18 -35" / "C. FİNANSMAN …", TSKB 2026Q3).
    """
    order = [ln for ln in sorted(lines) if ln in words and ln in y]
    found, clear = [], []
    for before, a, b, c in zip([None, *order], order, order[1:], [*order[2:], None]):
        bare = sum(_is_number(v) or v in DASH for *_, v in cells[page, b]) >= 2 and not any(re.search(r"[^\W\d_]", t) for *_, t in words[b])
        code = _CODED.match(lines[a][0])
        told = lines[a][0][code.end() :] if code else re.sub(r"^\W*\d{1,2}\W*\s", "", lines[a][0])  # less the number of the row
        named = _letters(told) > 3 and not any(re.fullmatch(r"[-–—(]*\d[\d.,]*\)?|[-–—]", t) for t in told.split())
        under = y[b] - y[a]
        if bare and named and 1 <= under <= 5.5 and (c is None or y[c] - y[b] >= under + 3) and words[a][-1][1] < words[b][0][0]:
            found.append((a, b))
            alone = before is not None and y[a] - y[before] >= under + 3 and c is not None and lines[a][2] == lines[b][2] is not None
            if alone and code and not any(c[1] is not None and c[0] not in (0, None) for c in cells[page, a]):
                clear.append((a, b))
    for a, b in found if len(found) >= 5 else clear:
        lines[b] = (f"{lines[a][0]} {lines[b][0]}", lines[a][1] or lines[a][0], lines[b][2], None)
        words[b] = sorted(words[a] + words[b])
        del lines[a], words[a]


def _rules_of(page) -> list[float]:
    """Heights of the horizontal rules of a page, at least 60 points long."""
    if page.rotation:
        return []
    drawn = (d["rect"] for d in page.get_cdrawings())
    out: list[float] = []
    for at in sorted(r[1] for r in drawn if r[3] - r[1] < 1.5 and r[2] - r[0] > 60):
        if not out or at - out[-1] > 2:
            out.append(at)
    return out


_LAST_FIGURE = re.compile(r"(?!\d\d?[./]\d\d?[./]\d{4})%?\(?-?\d[\d.,]*\)?%?|[-–—]{1,2}|%")


def _between_rules(lines: dict, words: dict, cells: dict, page: int, y: dict[int, float], blocks: list[tuple], rules) -> list[tuple]:
    """One row for each space between two rules, wherever the name and the figures stand in it.

    The figures at the foot of their cell and the name at its head: "Ana Sermaye Toplamı" stands as near to the figures
    of the row above as to its own, and the own funds of Fibabanka's year-ends slid by a row. In the middle of a name of
    two lines (GARAN) the second line went to the next row. `rules` is asked for the heights only where five lines of
    figures without a name follow a name that has none in their columns. The rows the capture left outside the table go into it.
    """
    order = [ln for ln in sorted(lines) if ln in words and ln in y]
    ended = {ln: list(itertools.takewhile(lambda w: _LAST_FIGURE.fullmatch(w[2]), reversed(words[ln]))) for ln in order}
    ended = {ln: found if any(w[2] != "%" for w in found) else [] for ln, found in ended.items()}  # "% 0", and no "… Oranı %"
    bare = {ln for ln in order if ended[ln] and len(ended[ln]) == len(words[ln])}

    def under(a: int, b: int) -> bool:
        """Figures alone below a name without any, or with a dash in another column ("Çekirdek Sermaye Toplamı --", FIBA 2023Q3)."""
        held = [w for w in ended[a] if any(w[0] < x[1] and x[0] < w[1] for x in words[b])]
        return b in bare and a not in bare and _letters(lines[a][0]) > 3 and not held

    if sum(under(a, b) for a, b in zip(order, order[1:])) < 5:
        return blocks
    heights = rules()
    row = collections.defaultdict(list)
    for ln in order:
        row[bisect.bisect(heights, y[ln] + 5)].append(ln)  # by the middle of the line
    parted, filled = [], 0
    for k, inside in row.items():
        held = [ln for ln in inside if ended[ln]] if 0 < k < len(heights) else []
        filled += bool(held)
        figures = sorted((w[0], w[1]) for ln in held for w in ended[ln])
        if held and all(before[1] < after[0] for before, after in zip(figures, figures[1:])):  # one figure in each column
            parted.append((k, _one_cell(inside, held, y, heights[k - 1], heights[k]), held))
    if filled < 6 or len(parted) < 0.8 * filled:
        return blocks  # the rules do not part the rows
    joined: dict[int, tuple] = {}  # number of the row: its line and its figures
    for k, inside, held in parted:
        last, first = held[-1], inside[0]
        name = [w for ln in inside for w in words[ln][: len(words[ln]) - len(ended[ln])]]
        figures = sorted(w for ln in held for w in ended[ln])
        if name:  # "28" in front of the name, on a line of its own between the two lines of it (DUNYAK)
            head = min(w[0] for w in name)
            name = [w for w in figures if w[1] <= head] + name
            figures = [w for w in figures if w[1] > head]
        if not name or not figures or max(w[1] for w in name) > figures[0][0]:  # words over the figures: a head of the table
            continue
        name = _number_in_front(name)
        joined[k] = last, figures
        if len(inside) == 1:
            continue
        told = " ".join(w[2] for w in name)
        block = next((lines[ln][2] for ln in [*reversed(held), *inside] if lines[ln][2] is not None), None)
        # no longer in one row with a line of another space: the capture took the heading above for its name (TSKB)
        lines[last] = (" ".join([told, *(w[2] for w in figures)]), told, block, None)
        words[last], y[last] = name + figures, y[first]
        # by their right edge: "% 99" stands in the list twice, first as the figure (TFKB)
        cells[page, last] = sorted((c for ln in inside for c in cells.get((page, ln), ())), key=lambda c: (c[2] is None, c[2] or 0))
        for ln in set(inside) - {last}:
            del lines[ln], words[ln]
            cells.pop((page, ln), None)
    return [_with_its_rows(lines, cells, page, joined, b) for b in blocks]


def _number_in_front(name: list[tuple]) -> list[tuple]:
    """"IX." beside the middle of a name of two lines goes before it, and the number of its note ("5-II-5") after it (DUNYAK)."""
    first, last = min(name, key=lambda w: w[0]), max(name, key=lambda w: w[1])
    if all(first[1] <= w[0] for w in name if w is not first):
        name = [first, *(w for w in name if w is not first)]
    if re.fullmatch(r"[\dIVX][\dIVX.()-]*", last[2]) and all(w[1] + 10 < last[0] for w in name if w is not last):
        name = [*(w for w in name if w is not last), last]
    return name


def _one_cell(inside: list[int], held: list[int], y: dict[int, float], top: float, foot: float) -> list[int]:
    """The lines of one row between two rules: with no rule close under it, a last row does not take the notes below the table."""
    first, last = inside.index(held[0]), inside.index(held[-1])
    while first > 0 and y[inside[first]] - y[inside[first - 1]] <= _ONE_NAME_GAP:
        first -= 1
    while foot - y[inside[-1]] <= 25 and last < len(inside) - 1 and y[inside[last + 1]] - y[inside[last]] <= _ONE_NAME_GAP:
        last += 1
    return inside[first : last + 1]


def _with_its_rows(lines: dict, cells: dict, page: int, joined: dict[int, tuple], block: tuple) -> tuple:
    """A block with the ruled rows right above, below and between its own, when each of their figures stands in one of its columns."""
    number, first, last, n_cols = block
    spans: dict[int, list] = {}
    for ln in range(first, last + 1):
        if ln in lines and lines[ln][2] == number:
            for col, x0, x1, v in cells.get((page, ln), ()):
                if None not in (col, x0, x1) and (_is_number(v) or v in DASH):
                    at = spans.setdefault(col, [x0, x1])
                    at[:] = min(at[0], x0), max(at[1], x1)

    def into(k: int) -> bool:
        """Give the figures of the row their columns, and the row the block."""
        ln, figures = joined[k]
        mine, taken = cells.get((page, ln), []), {}
        for c in mine:
            if (_is_number(c[3]) or c[3] in DASH) and None not in c[1:3] and any(abs(c[2] - w[1]) < 1 for w in figures):
                under = [col for col, (x0, x1) in spans.items() if c[1] <= x1 + 2 and c[2] >= x0 - 2]
                if len(under) != 1 or under[0] in taken:
                    return False
                taken[under[0]] = c
        if not taken:
            return False
        cells[page, ln] = [(next((col for col, m in taken.items() if m is c or m[2] == c[2]), None), *c[1:]) for c in mine]
        lines[ln] = (*lines[ln][:2], number, None)
        return True

    own = sorted(k for k, (ln, _) in joined.items() if lines[ln][2] == number)
    if len(own) < 3 or len(spans) < 2:
        return block
    for k in own:
        if any(c[0] is None for c in cells.get((page, joined[k][0]), ()) if c[3] in DASH or _is_number(c[3])):
            into(k)  # a line with one figure was in no block, and its figure in no column (ALBRK "359.119")
    front = {k: [c for c in cells.get((page, joined[k][0]), ()) if None not in (c[0], c[2]) and c[2] < joined[k][1][0][0]] for k in own}
    if 0 < sum(map(bool, front.values())) < len(own):
        # the number of the row is a column in some rows only: half the table had a column more than the other half (TFKB)
        for k in own:
            cells[page, joined[k][0]] = [(None, *c[1:]) if c in front[k] else c for c in cells[page, joined[k][0]]]
    first, last = min(first, joined[own[0]][0]), max(last, joined[own[-1]][0])
    for step, k in ((-1, own[0]), (1, own[0]), (1, own[-1])):
        while (k := k + step) in joined and (lines[joined[k][0]][2] == number or lines[joined[k][0]][2] is None and into(k)):
            first, last = min(first, joined[k][0]), max(last, joined[k][0])
    return number, first, last, n_cols


_ONE_NOTE = re.compile(r"\((\d{1,2}|[IVX]+-[a-z0-9]{1,2})\)")  # "(2)", "(II-f)": halfway between the two lines of a name (TSKB)
_SUB_ROW = re.compile(r"\d{1,2}(?:\.\d{1,2}){1,2}\.? [^\W\d_]{3,}$")
_PART = re.compile(r"[A-C]\. ?[A-ZÇĞİÖŞÜ]{4,} [A-ZÇĞİÖŞÜ]{4,}")
_CODED_ROW = re.compile(r"\d{1,2}\.\d{1,2}\.? ?[^\W\d_]{3,} .*\w{4,}\W*$")
_MAIN_ROW = re.compile(r"[IVXL]+\. [^\W\d_]{2}")


_ONE_NAME_GAP = 14  # points between two lines of one name; 20 and more between a sentence, a heading and a row


def _set_lower(lines: dict, block: int, first: int, last: int, page: int, cells: dict, y: dict[int, float]) -> None:
    """ "3.1 Krediler ve … Sağlanan Nakit  131.970" and "188.235" alone three points lower: the current period of the
    same row, which the capture left out of the table (AKBNK 2026 cash flow)."""
    mine = [ln for ln in range(first, last + 1) if ln in lines and lines[ln][2] == block]
    ends = collections.defaultdict(list)
    for ln in mine:
        for col, x0, x1, _ in cells.get((page, ln), ()):
            if col is not None and x1 is not None:
                ends[col].append(x1)
    right = {col: statistics.median(v) for col, v in ends.items() if len(v) >= 3}
    steps = [y[b] - y[a] for a, b in zip(mine, mine[1:]) if a in y and b in y and y[b] - y[a] > 2]
    if len(right) < 2 or len(steps) < 3:
        return
    half = 0.5 * statistics.median(steps)
    for ln in [ln for ln in range(first + 1, last + 1) if ln in lines and lines[ln][2] is None and ln - 1 in mine]:
        alone, row = cells.get((page, ln), []), cells.get((page, ln - 1), [])
        if not alone or not row or re.search(r"[^\W\d_]", lines[ln][0]) or re.fullmatch(r"\d{1,2}(\.\d{1,2})?", lines[ln][0].strip()):
            continue  # no figures, or the number of the row
        if not 0 < y.get(ln, 0) - y.get(ln - 1, 0) <= half:
            continue
        if lines[ln - 1][3] is not None and any(k > ln and lines[k][3] == lines[ln - 1][3] for k in mine):
            continue  # the name goes on below it: a row of three lines, put together further on (AKTIF)
        have, moved = {c[0] for c in row}, []
        for _, x0, x1, v in alone:
            col = next((c for c, x in right.items() if x1 is not None and abs(x - x1) <= 6 and c not in have), None)
            if col is None:
                break
            have.add(col)
            moved.append((col, x0, x1, v))
        else:
            cells[page, ln - 1] = sorted([*row, *moved], key=lambda c: (c[1] is None, c[1] or 0))
            del lines[ln], cells[page, ln]


_OWN_FUNDS = re.compile(
    r"cekirdek sermaye|ilave ana sermaye|katki sermaye|net uzun pozisyon|ertelenmis vergi varlik|sermayeden indiril|ozkaynaklarina iliskin yonetmelig|sermaye koruma tamponu"
)
_PAID_IN = "tasfiyesi halinde alacak hakki"  # the first row: 92 letters and a word on the next line
_UNFOUND = 900  # the block ids of tables the capture took for text


def _own_funds_pages(pages: dict[int, dict]) -> set[int]:
    """Pages with six rows of the own funds table among their text, and those beside them with two (the first page of
    five, KLNMA)."""
    rows = {p: sum(block is None and bool(_OWN_FUNDS.search(low(text))) for text, _, block, _ in lines.values()) for p, lines in pages.items()}
    sure = {p for p, n in rows.items() if n >= 6}
    return sure | {p for p, n in rows.items() if n >= 2 and sure & {p - 1, p + 1}}


def _own_funds(lines: dict, page: int, cells: dict, blocks: list[tuple], y: dict[int, float]) -> list[tuple]:
    """The own funds table where each period stands on pages of its own: names of two lines and one figure at their end,
    or none, which the capture takes for text (AKBNK 2022Q4, ATBANK, ANADOLU, ISCTR). Its lines as one block, its
    figures in the columns where they end; the blocks of the page as they are when it is no such page."""
    short = " ".join(low(text) for text, *_ in lines.values() if len(text) < 80)
    if all(w in short for w in ("bilanco", "duzeltme", "formundaki")):  # "Bilanço değeri | Düzeltme etkisi | Özkaynak formundaki değeri"
        return blocks
    last: dict[int, list] = {}  # the figures a line ends with
    for ln, (text, label, *_) in lines.items():
        found = [c for c in cells.get((page, ln), ()) if c[2] is not None and (_is_number(c[3]) or c[3] in DASH)]
        if found and _letters(label or "") <= 3:  # the capture kept "a)" of "a) Sermaye koruma tamponu oranı (%) 2,50 2,50" (DUNYAK)
            label = _TRAILING_FIGURES.sub("", text)
        rest = text[text.find(label) + len(label) :] if label and label in text else text
        dated = re.search(r"\b20\d\d\b", re.sub(r"1 Ocak 20(18|22)\b", "", text))  # "(1 Ocak 2018 ve 1 Ocak 2022 arasında uygulanmak üzere) - -"
        said = re.search(r"[^\W\d_]{3}[\s.,;:)”\"]*$", text)  # "… standart oranı ise %16,04 seviyesindedir." over the heading (ISCTR 2025Q4)
        if found and _letters(rest) == 0 and not dated and not said:  # no date, no head of the page
            last[ln] = found
    ends = collections.Counter(round(c[2]) for found in last.values() for c in found)
    edges: list[float] = []
    for x, _ in ends.most_common():
        if all(abs(x - e) > 12 for e in edges) and sum(n for e, n in ends.items() if abs(e - x) <= 3) >= (5 if not edges else 3):
            edges.append(x)
    edges.sort()
    if len(edges) not in (1, 2, 3):
        return blocks

    def at(c: tuple) -> int | None:
        """The nearest column: they stand twelve points apart or more, and a figure may end a little beside (EMLAK 2020Q4)."""
        away, k = min((abs(c[2] - e), k) for k, e in enumerate(edges))
        return k if away <= 6 else None

    mine = sorted(ln for ln, found in last.items() if any(at(c) is not None for c in found))
    first, end = mine[0], mine[-1]
    if _letters(lines[first][0]) == 0 and first - 1 in lines and 0 < y.get(first, 0) - y.get(first - 1, 0) <= 7 and _letters(lines[first - 1][0]) > 3:
        first -= 1  # "sermaye" over "1.358 1.358": without its name the figures went to the row below, and all rows slid (FIBA 2026Q3)
    inside = [b for b in blocks if b[1] <= end and b[2] >= first]
    if any(b[3] > 4 for b in inside):  # another table on the page
        return blocks
    for ln in [ln for ln in lines if first <= ln <= end]:
        lines[ln] = (*lines[ln][:2], _UNFOUND, None)
        if ln in last:
            cells[page, ln] = [(at(c), *c[1:]) for c in last[ln]]
        elif cells.get((page, ln)):
            cells[page, ln] = [(None, *c[1:]) for c in cells[page, ln]]
    for ln in [ln for ln in mine if _letters(lines[ln][0]) == 0 and ln in y]:  # figures a little above or below their name (FIBA)
        held = {c[0] for c in cells[page, ln]}
        near = [
            (abs(y[k] - y[ln]), k) for k in range(max(first, ln - 2), min(end, ln + 2) + 1)
            if k in lines and k in y and abs(y[k] - y[ln]) <= 11 and _letters(lines[k][0]) >= 3 and not held & {c[0] for c in cells.get((page, k), ())}
        ]
        if near:
            k = min(near)[1]
            cells[page, k] = sorted([*cells.get((page, k), ()), *cells.pop((page, ln))], key=lambda c: (c[1] is None, c[1] or 0))
            del lines[ln]
            above, below = (next((z for z in near if (z[1] > ln) == side), None) for side in (False, True))
            if above and below and abs(above[0] - below[0]) <= 2 and not (cells.get((page, below[1])) if k == above[1] else cells.get((page, above[1]))):
                # halfway between two lines: a name of two lines, its figures in the middle (KUVEYT 2026Q1)
                (text, label, *rest), (more, name, *_) = lines[above[1]], lines.pop(below[1])
                lines[above[1]] = (f"{text} {more}", f"{label} {name}", *rest)
                cells[page, above[1]] = cells.pop((page, k))
    return sorted([*(b for b in blocks if b not in inside), (_UNFOUND, first, end, len(edges))], key=lambda b: b[1])


_BUFFER_END = re.compile(r"(uyarınca hesaplanacak ilave çekirdek sermaye .*\(%\)) (Uygulanacak [İI]ndirim Esas.*)")


def _own_funds_run_on(rows: list[dict]) -> None:
    """"Sermaye Koruma ve Döngüsel …  -" / "uyarınca hesaplanacak … oranı (%) 7.04" / "Uygulanacak İndirim Esaslarında …  -":
    the capture ran the end of one name and the next part's title together, and its figure was the title's (SKBNK 2022Q1 to 2023Q2)."""
    for a, b in zip(rows, rows[1:]):
        m = _BUFFER_END.fullmatch(b["label"].strip())
        if not m or not a["cells"] or not b["cells"] or not low(a["label"]).startswith("sermaye koruma"):
            continue
        both = list(zip(a["cells"], b["cells"]))
        if {v for v, _ in both} <= {None, 0.0} and sum(bool(w) for _, w in both) == 1:
            a["cells"], a["label"] = [w if w else v for v, w in both], f"{a['label']} {m[1]}"
            b["cells"], b["label"] = [None if w else w for _, w in both], m[2]


def _own_funds_names(rows: list[dict]) -> None:
    """One dash on the first line of a long name, both figures or the other dash on its last: one row (COLENDI, ODEA)."""
    for i, r in enumerate(rows):
        held = [v for v in r["cells"] or () if v is not None]
        if len(held) != 1 or held != [0.0] or len(r["label"]) < 60:
            continue
        below = list(itertools.takewhile(lambda x: x["cells"] is None, rows[i + 1 : i + 3]))
        last = rows[i + 1 + len(below)] if i + 1 + len(below) < len(rows) else None
        if not last or not last["cells"]:
            continue
        name = [r["label"], *(x["label"] for x in (*below, last))]  # a line in capitals goes on only from "… Bankaların"
        if not all(re.match(r"[a-zçğıöşü]", b) or re.search(r"[ıiuü]n$", a) for a, b in zip(name, name[1:])):
            continue
        if all(a is None or b is None for a, b in zip(r["cells"], last["cells"])):
            last["cells"] = [b if a is None else a for a, b in zip(r["cells"], last["cells"])]
        elif sum(v is not None for v in last["cells"]) < 2:
            continue
        r["cells"] = None


NUMBERED_TITLE = re.compile(r"\s*(?!t\.\s?c\.|[ty]\.\s?p\.)(?:\(?[a-zçğıöşü0-9]{1,3}(?:[.\-][a-z0-9]{1,3})*\s?[.)]|\d+(?:\.\d+)+\.?)\s*\D*\w{3}", re.I)
_FIGURE_OR_DASH = re.compile(r"\(?-?\d[\d.,]*\)?%?|[-–—]{1,2}")
_BOTH_PERIODS = re.compile(  # "Cari Dönem Önceki Dönem", "31 Mart 2021 31 Mart 2020", "Cari Dönem – 31 Mart 2025 Önceki Dönem - 31 Mart 2024"
    r"\W*(?:cari donem(?: sonu)?\W*(?:{0})?|{0})\W+(?:onceki donem(?: sonu)?\W*(?:{0})?|{0})\W*".format(r"\d\d?(?: [a-z]+ |[./]\d\d?[./])20\d\d")
)
_BY_CURRENCY = re.compile(r"\W*(?:(?:tp|tl)\W+yp\W*){2}")
_OF_A_NOTE = re.compile(r"iliskin (bilgi|aciklama)\w*\W*$")
_A_BARE_TITLE = re.compile(r"iliskin (bilgi|aciklama)\w*\W*$|\bgosterimi\W*$")  # no number before it (ANADOLU, ATBANK)
_ONLY_A_PERIOD = re.compile(r"\W*(?:(?:cari|onceki) donem(?: sonu)?|\d\d? [a-z]+ 20\d\d)\W*")


_FIRST_STAGE, _SECOND_STAGE = re.compile(r"^\W*12 aylik beklenen zarar"), re.compile(r"^\W*kredi riskinde onemli artis")
_STAGE_GOES_ON = re.compile(r"^\W*(karsilik|karsilig|\(?\s*(birinci|1)\W*asama)")
_PERIODS_ALONE = re.compile(r"\W*(?:\d\W+)?(?:(?:cari|onceki) donem\W*)+")
_OVER_STAGES = re.compile(r"standart|yakin|nitelikli|izlemedeki|^\W*krediler|beklenen zarar|cari donem|onceki donem|^\W*\d\d? \w+ 20\d\d")


def _by_stage(lines: dict, words: dict, page: int, cells: dict, blocks: list[tuple], filed: tuple[int, int]) -> tuple[list[tuple], dict]:
    """The provisions of the first two stages, which most banks print under the loans by class without a title, as a block of their own.

    What tells them: a name for each stage, one or two periods side by side, and every figure of a stage in the column of its
    own class of loans; the other column holds a dash, or nothing at all (ISCTR, BURGAN). The same two names among the
    expenses of the year have figures under one another. A name or its figures may run over two lines (AKBNK, ODEA).
    """
    order, staged = sorted(ln for ln in lines if lines[ln][0]), {}

    def figures(ln: int) -> list:
        found = [c for c in cells.get((page, ln), ()) if c[2] is not None and (_is_number(c[3]) or c[3] in DASH)]
        return found[1:] if found and found[0][3] == 12 and _FIRST_STAGE.search(low(lines[ln][0])) and lines[ln][0].count("12") > sum(c[3] == 12 for c in found[1:]) else found

    def over_them(above: list[int]) -> list[int]:
        """The lines of their heading: up to the row or the title before it, from the first that names a class or a period."""
        over = []
        for ln in above[-6:][::-1]:
            text = lines[ln][0]
            dated = re.match(r"\W*\d\d?[./]\d\d?[./]20\d\d", text)
            if NUMBERED_TITLE.match(text) and not dated or _FIGURE_OR_DASH.fullmatch(text.split()[-1]) and not re.search(r"20\d\d\W*$", text):
                break
            over.insert(0, ln)
        return list(itertools.dropwhile(lambda ln: not _OVER_STAGES.search(low(lines[ln][0])), over))

    gone: list[int] = []
    for n, a in enumerate(order):
        if not _FIRST_STAGE.search(low(lines[a][0])):
            continue
        m = next((k for k in range(n + 1, min(n + 5, len(order))) if _SECOND_STAGE.match(low(lines[order[k]][0]))), None)
        above = [ln for ln in order[max(0, n - 9) : n]]
        said = low(" ".join(lines[ln][0] for ln in above))
        if m is None or not ("nitelikli" in said and "izleme" in said):
            continue
        other = next((k for k in range(n + 1, m) if _letters(lines[order[k]][0]) >= 3 and not _STAGE_GOES_ON.match(low(lines[order[k]][0]))), m)
        rows, names = [order[n:other], order[m : m + 1]], ["12 Aylık Beklenen Zarar Karşılığı", "Kredi Riskinde Önemli Artış"]
        end = m + 1
        while end < len(order) and sum(len(figures(ln)) for ln in rows[1]) < sum(len(figures(ln)) for ln in rows[0]) and _letters(lines[order[end]][0]) < 3 and figures(order[end]):
            rows[1].append(order[end])
            end += 1
        if other < m:  # a row of the bank's own between the two: what is set aside for other assets (KUVEYT, DUNYAK)
            rows.append(order[other:m])
            names.append(" ".join(w for ln in rows[2] for w in lines[ln][0].split() if not _FIGURE_OR_DASH.fullmatch(w)))
        if end < len(order) and re.match(r"\W*toplam\b", low(lines[order[end]][0])) and len(figures(order[end])) in (2, 4):
            rows.append([order[end]])
            names.append("Toplam")
        if above and re.match(r"\W*genel karsilik", low(lines[above[-1]][0])) and len(figures(above[-1])) == len(figures(a)):
            rows.append([above.pop()])  # what the two stages add up to, over them (BURGAN, KLNMA)
            names.append("Genel Karşılıklar")
        found = [[c for ln in row for c in figures(ln)] for row in rows]
        columns: list[list[float]] = []
        for c in sorted((c for row in found for c in row), key=lambda c: c[1]):
            if columns and c[1] <= columns[-1][1] + 2:
                columns[-1][1] = max(columns[-1][1], c[2])
            else:
                columns.append([c[1], c[2]])
        at = [{next(k for k, (left, right) in enumerate(columns) if left <= c[1] <= right): c for c in row} for row in found]
        n_cols = len(columns)
        if n_cols not in (2, 4) and len(found[0]) in (2, 4) and len({len(row) for row in found}) == 1:  # a dash in every empty cell, set out of line (KLNMA)
            n_cols, at = len(found[0]), [dict(enumerate(row)) for row in found]
        if n_cols not in (2, 4) or any(len(x) != len(row) for x, row in zip(at, found)):
            continue
        if any(c[3] not in DASH and c[3] and k % 2 != stage for stage in (0, 1) for k, c in at[stage].items()):
            continue
        number = _UNFOUND + 1 + sum(b[0] > _UNFOUND for b in blocks)
        first, last = min(row[0] for row in rows), max(ln for row in rows for ln in row)
        over = over_them(above)
        head = min([first, *over])
        rest = []
        for b in blocks:
            if b[2] < head or b[1] > last:
                rest.append(b)
                continue
            if any(figures(ln) for ln in order if b[1] <= ln < head):
                rest.append((b[0], b[1], max(ln for ln in order if ln < head), b[3]))
            if any(figures(ln) for ln in order if last < ln <= b[2]):
                rest.append((b[0] if b[1] >= head else number + 1, min(ln for ln in order if ln > last), b[2], b[3]))
        blocks = rest
        inside = {ln: b[0] for b in blocks for ln in order if b[1] <= ln <= b[2]}
        for ln in order:
            lines[ln] = (*lines[ln][:2], inside.get(ln), lines[ln][3] if ln in inside else None)
        for row, x, name in zip(rows, at, names):
            ln = row[0]
            cells[page, ln] = [(k, *c[1:]) for k, c in sorted(x.items())]
            lines[ln] = (" ".join([name, *(w[2] for r in row for w in words.get(r, ()) if _FIGURE_OR_DASH.fullmatch(w[2]) and w[0] >= columns[0][0] - 1)]), name, number, None)
            words[ln] = [w for r in row for w in words.get(r, ())]
            for other in row[1:]:
                lines[other] = ("", "", None, None)
                cells.pop((page, other), None)
                gone.append(other)
        blocks.append((number, first, last, n_cols))
        staged[number] = periodof(" ".join(lines[ln][0] for ln in over), filed)
        if n_cols == 2 and staged[number] not in ("cari", "onceki"):  # the last rows of the loans under "Önceki Dönem:" (ENPARA)
            before = (low(lines[ln][0]) for ln in reversed(order) if ln < first)
            said = next((text for text in before if _PERIODS_ALONE.fullmatch(text) or _OF_A_NOTE.search(text)), "")
            staged[number] = "onceki" if "onceki" in said and "cari" not in said else None
    for ln in gone:
        del lines[ln]
        words.pop(ln, None)
    return sorted(blocks, key=lambda b: b[1]), staged


def _stage_columns(headers: dict, n_cols: int, period: str | None) -> None:
    """Their columns by name: the class of loans, and with four of them the period. Two columns whose heading names no period
    are of this one (BURGAN, YKBNK)."""
    classes, periods = ("Standart Nitelikli Krediler", "Yakın İzlemedeki Krediler"), ("Cari Dönem", "Önceki Dönem")
    for head in headers.values():
        names = [f"{p} {c}" for p in periods for c in classes] if n_cols == 4 else classes
        head["cols"] = {k: attrs(name) | {"class": name} for k, name in enumerate(names)}  # a column of dashes stays a column (TAKAS)
        head["period"] = None if n_cols == 4 else period if period in ("cari", "onceki") else "cari"
        if "nitelikli" not in low(head["text"]):  # named once over both periods (QNBFB)
            head["text"] = f"{' '.join(classes)} {head['text']}"


def _row_before_title(lines: dict, page: int, cells: dict, blocks: list[tuple]) -> list[tuple]:
    """A table of one row which the capture took for the first row of the next one: "İhraç edilen menkul kıymetlere verilen
    faizler - - 22,830 -" over "2.4. Mevduata ödenen faizin vade yapısına göre gösterimi" (ING). Out of that block, `_unseen`
    finds it under its own title; what follows stays a block if it is a table and no sentence (QNBFB)."""
    figures = lambda ln: len(list(itertools.takewhile(_FIGURE_OR_DASH.fullmatch, reversed(lines[ln][0].split()))))  # noqa: E731
    heading = lambda ln: any(h.fullmatch(low(lines[ln][0])) for h in (_BOTH_PERIODS, _BY_CURRENCY))  # noqa: E731
    after = lambda ln: next((k for k in sorted(lines) if k > ln), None)  # noqa: E731
    titles = {ln for ln in lines if _OF_A_NOTE.search(low(lines[ln][0])) and not figures(ln) and after(ln) and heading(after(ln))}
    title_of = lambda ln: (NUMBERED_TITLE.match(lines[ln][0]) or _A_BARE_TITLE.search(low(lines[ln][0]))) and not figures(ln)  # noqa: E731
    whole, blocks, out = blocks, [], []
    for number, first, last, n_cols in whole:  # two notes of one row each, or one under a longer table (AKTIF)
        parts: list[list[int]] = [[]]
        for ln in (ln for ln in sorted(lines) if first <= ln <= last):
            if parts[-1] and (ln in titles or parts[-1][0] in titles and title_of(ln) and [k for k in parts[-1] if figures(k) >= 2] == parts[-1][-1:]):
                parts.append([])
            parts[-1].append(ln)
        kept: list[list[int]] = []
        for part in parts:
            rows = [figures(ln) for ln in part if figures(ln) >= 2 and not heading(ln)]
            if part[0] in titles and rows in ([2], [4], [2, 2], [4, 4]) and (len(parts) > 1 or rows[0] > n_cols):
                lines |= {ln: (*lines[ln][:2], None, None) for ln in part}
            elif kept and part[0] == after(kept[-1][-1]):
                kept[-1] += part
            else:
                kept.append(part)
        for n, part in enumerate(kept):
            if n:
                number = _UNFOUND + 1 + sum(k[0] > _UNFOUND for k in blocks)
                lines |= {ln: (*lines[ln][:2], number, None) for ln in part}
            blocks.append((number, part[0], part[-1], n_cols))
    for block in blocks:
        number, first, last, n_cols = block
        inside = [ln for ln in sorted(lines) if first <= ln <= last]
        if inside[:-1] and figures(inside[-1]) in (2, 4) and all(heading(ln) for ln in inside[:-1]):  # its heading and its one row are the whole block (AKBNK)
            above = next((ln for ln in sorted(lines, reverse=True) if ln < first and not heading(ln)), None)
            if above is not None and lines[above][2] is None and (NUMBERED_TITLE.match(lines[above][0]) or _OF_A_NOTE.search(low(lines[above][0]))):
                lines |= {ln: (*lines[ln][:2], None, None) for ln in inside}
                continue
        title = next((ln for ln in inside[1:] if title_of(ln)), None)
        over = [low(lines[ln][0]) for ln in sorted(lines) if ln < first][-2:]
        money = len(over) == 2 and bool(_BY_CURRENCY.fullmatch(over[-1]))
        if (
            title is None or figures(inside[0]) != (4 if money else 2)
            or [ln for ln in inside if ln < title and figures(ln)] != inside[: 1 + low(lines[inside[1]][0]).startswith("toplam")]
            or not _BOTH_PERIODS.fullmatch(over[0] if money else over[-1] if over else "")
        ):  # fmt: skip
            out.append(block)
            continue
        goes_on = sum(figures(ln) >= 2 for ln in inside if ln > title) >= 2
        for ln in inside:
            if ln < title or not goes_on:
                lines[ln] = (*lines[ln][:2], None, None)
        if goes_on:
            out.append((number, title, last, n_cols))
    return out


def _unseen(lines: dict, page: int, cells: dict, blocks: list[tuple], y: dict[int, float]) -> list[tuple]:
    """Tables the capture takes for text: two rows only ("Hisse senedi karşılığı", GARAN, EMLAK), or nothing but dashes (the
    credits of the risk group, EMLAK, KLNMA), or one column under its period (DUNYAK, which has no prior year in 2024). Lines of
    no block that end with as many figures or dashes, one under the other."""
    tails: dict[int, list] = {}
    for ln, (text, _, block, _) in lines.items():
        words = text.split()
        k = next((n for n, w in enumerate(reversed(words)) if not _FIGURE_OR_DASH.fullmatch(w)), len(words))
        found = [c for c in cells.get((page, ln), ()) if c[1] is not None and c[2] is not None and (_is_number(c[3]) or c[3] in DASH)]
        ends = words[len(words) - k :]
        if k >= 2 and re.fullmatch(r"\(\d{1,2}\)", words[len(words) - k]) and not re.fullmatch(r"\(.*", ends[1]):
            k, ends = k - 1, ends[1:]  # "Kote Edilenler (1) 1.710.255 2.240.689": the mark of a note (HALKB)
        if block is None and ln in y and k and len(found) >= k and _letters(" ".join(words[:-k])) >= 3 and not any(re.fullmatch(r"20\d\d|\d\d?[./]\d\d?[./]\d+", w) for w in ends):
            tails[ln] = found[-k:]
    out, group = list(blocks), []

    def one_column() -> bool:
        """Four rows under their period (two are enough where nothing else stands on its line), or the end of a block of one
        column (its rows of dashes)."""
        before = [ln for ln in sorted(lines) if ln < group[0]][-2:]
        over = next((n for n, b in enumerate(out) if before and b[2] in before), None)
        if over is not None and not any(NUMBERED_TITLE.match(lines[ln][0]) for ln in before if ln > out[over][2]):
            number, first, last, n_cols = out[over]
            held = [cells[page, ln] for ln in range(last, first - 1, -1) if cells.get((page, ln))][:3]
            one = {c[0] for row in held for c in row}
            if all(len(row) == 1 and row[0][2] and abs(row[0][2] - tails[group[0]][0][2]) <= 4 for row in held) and len(one) == 1:
                out[over] = (number, first, group[-1], n_cols)
                for ln in [ln for ln in lines if last < ln <= group[-1]]:
                    lines[ln] = (*lines[ln][:2], number, None)
                    cells[page, ln] = [(min(one) if c in tails.get(ln, ()) else None, *c[1:]) for c in cells.get((page, ln), ())]
                return False
        if before and any(_ONLY_A_PERIOD.fullmatch(low(" ".join(lines[ln][0] for ln in before[-n:]))) for n in (1, 2)):  # "Cari" over "Dönem" (HAYATK)
            return True
        return len(group) >= 4 and any(re.search(r"\b20\d\d\b|cari donem|onceki donem|^\W*rat\W*$|risk agirlikli tutar", low(lines[ln][0])) for ln in before)

    def one_row() -> bool:
        """A title, both periods and a single row with figures: "Yurt İçi Borsalara Kote Edilenler 6.333.184 6.065.370" (ISCTR)."""
        over = [ln for ln in sorted(lines) if ln < group[0]][-4:]
        money = over.pop() if over and _BY_CURRENCY.fullmatch(low(lines[over[-1]][0])) else None
        periods = [ln for ln in over[-2:] if _BOTH_PERIODS.fullmatch(low(lines[ln][0]))]  # its dates may stand under it (AKBNK)
        title = next((ln for ln in reversed(over) if ln not in periods), None)
        if title is None or over[-1] not in periods or title > periods[0]:
            return False
        said, above = lines[title][0], lines[title][2]
        ended = NUMBERED_TITLE.match(said) and not any(k > (money or periods[-1]) and lines[k][2] == above for k in lines)
        if len(tails[group[0]]) != (4 if money else 2) or above is not None and not ended or not (ended or NUMBERED_TITLE.match(said) or _OF_A_NOTE.search(low(said))):
            return False
        for ln in filter(None, (title, *periods, money)):  # the block above took this title for its own last lines (ALNTF)
            lines[ln] = (*lines[ln][:2], None, None)
        for n, (number, first, last, n_cols) in enumerate(out):
            if number == above and first < title <= last:
                out[n] = (number, first, max(k for k in lines if k < title), n_cols)
        return True

    def close():
        if len(group) >= 2 and (len(tails[group[0]]) >= 2 or one_column()) or len(group) == 1 and one_row():
            wide = max(len(tails[ln]) for ln in group)
            spans = [(min(c[1] for c in col), max(c[2] for c in col)) for col in zip(*(tails[ln] for ln in group if len(tails[ln]) == wide))]
            if all(b[0] > a[1] for a, b in zip(spans, spans[1:])):
                number = _UNFOUND + 1 + sum(b[0] > _UNFOUND for b in out)
                out.append((number, group[0], group[-1], wide))
                for ln in range(group[0], group[-1] + 1):
                    if ln in lines:
                        lines[ln] = (*lines[ln][:2], number, None)
                        at = lambda c: next((k for k, (a, b) in enumerate(spans) if c[2] >= a - 2 and c[1] <= b + 2), None)  # noqa: E731
                        cells[page, ln] = [(at(c) if ln in tails else None, *c[1:]) for c in (tails.get(ln) or cells.get((page, ln), ()))]
        group.clear()

    def under(ln: int, above: int) -> bool:
        a, b = tails[above], tails[ln]
        # a line that stands in `y` alone went into its row (`_between_rules`)
        apart = (lines[k][2] is not None or NUMBERED_TITLE.match(lines[k][0]) if k in lines else k not in y for k in range(above + 1, ln))
        if len(a) != len(b) or y[ln] - y[above] > 45 or any(apart):
            return False
        return all(
            abs(p[2] - q[2]) <= 4 or abs(p[1] + p[2] - q[1] - q[2]) <= 8 or (p[3] in DASH or q[3] in DASH) and p[2] >= q[1] - 3 and p[1] <= q[2] + 3
            for p, q in zip(a, b)
        )

    for ln in sorted(tails):
        if group and not under(ln, group[-1]):
            close()
        group.append(ln)
    close()
    return sorted(out, key=lambda b: b[1])


def _odd_signs(lines: dict, page: int, cells: dict, blocks: list[tuple], odd: list[int]) -> list[tuple]:
    """Rows the capture took for text because of the hyphen their figures begin with: back into the block they stand in, or
    right above or below it, where each of their figures ends under a column of it (ISCTR 2023Q4, 2025Q3)."""
    out = list(blocks)
    for ln in sorted(odd):
        found = [c for c in cells.get((page, ln), ()) if c[2] is not None and (_is_number(c[3]) or c[3] in DASH)]
        if lines[ln][2] is not None or not found:
            continue
        near = sorted((max(b[1] - ln, ln - b[2], 0), n) for n, b in enumerate(out))
        for away, n in near[:2]:
            number, first, last, n_cols = out[n]
            between = range(min(last, ln) + 1, max(first, ln)) if away else ()
            if away > 5 or any(k in lines and NUMBERED_TITLE.match(lines[k][0]) for k in between):
                continue
            edges = collections.defaultdict(list)
            for k in range(first, last + 1):
                for c in cells.get((page, k), ()) if k in lines and lines[k][2] == number else ():
                    if c[0] is not None and c[2] is not None and _is_number(c[3]):
                        edges[c[0]].append(c[2])
            at = [min(((abs(c[2] - statistics.median(e)), col) for col, e in edges.items()), default=(99, None)) for c in found]
            if all(far <= (16 if c[3] in DASH else 5) for (far, _), c in zip(at, found)) and len({col for _, col in at}) == len(at):
                col_of = {id(c): col for (_, col), c in zip(at, found)}
                cells[page, ln] = [(col_of.get(id(c)), *c[1:]) for c in cells[page, ln]]
                lines[ln] = (*lines[ln][:2], number, None)
                out[n] = (number, min(first, ln), max(last, ln), n_cols)
                break
    return out


def _rows_beside(lines: dict, page: int, cells: dict, blocks: list[tuple], y: dict[int, float]) -> list[tuple]:
    """Rows of a block that the capture left outside it: lines of no block right above or below, three figures or more on
    them, each under a column of the block ("17 Canlı alacaklar" between two blanks of ISCTR, the rows 18 and 19 over the
    page's first block of GARAN), or as many figures and dashes as the rows of the block have, each in its column ("2 alacaklar
    - - - -" over the risk weights of KLNMA 2021)."""
    out = []

    def figures(ln: int) -> list[tuple]:
        found = [c for c in cells.get((page, ln), ()) if c[2] is not None and (_is_number(c[3]) or c[3] in DASH)]
        return [c for c in found if c[3] in DASH or not (re.match(rf"{c[3]:g}\b", lines[ln][0]) and c is found[0])]  # its number

    for n, (number, first, last, n_cols) in enumerate(blocks):
        held = [c for ln in range(first, last + 1) if ln in lines for c in cells.get((page, ln), ()) if c[0] is not None and c[2] is not None and c[3] is not None]
        edges = {k: sorted(c[2] for c in held if c[0] == k and c[3] not in DASH) for k in range(n_cols)}
        edges = {k: e[len(e) // 2] for k, e in edges.items() if len(e) >= 2}
        sets = collections.Counter(tuple(c[0] for c in figures(ln)) for ln in range(first, last + 1) if ln in lines)
        whole, often = max(((k, n) for k, n in sets.items() if len(k) >= 7), key=lambda s: (s[1], len(s[0])), default=((), 0))
        if often < 2 or None in whole or [*whole] != sorted({*whole}):
            whole = ()
        spans = {k: (min(c[1] for c in held if c[0] == k), max(c[2] for c in held if c[0] == k)) for k in whole}

        def columns(ln: int, least: int = 3) -> dict[int, tuple] | None:
            """The column of each figure the line ends with, or None when one of them stands under no column of the block."""
            found = figures(ln)
            if whole and len(found) == len(whole) and _letters(lines[ln][0]) >= 3:
                if all(c[1] <= spans[k][1] + 3 and c[2] >= spans[k][0] - 3 for k, c in zip(whole, found)):
                    return dict(zip(whole, found))
            at: dict[int, tuple] = {}
            for c in found:
                away, k = min(((abs(c[2] - e), k) for k, e in edges.items()), default=(99, None))
                if away > (16 if c[3] in DASH else 5) or k in at:
                    return None
                at[k] = c
            return at if sum(_is_number(c[3]) for c in at.values()) >= least and len(at) > 1 and [*at] == sorted(at) else None

        for step in (-1, 1) if len(edges) >= 4 or whole else ():
            stop = blocks[n + step][1 if step > 0 else 2] if 0 <= n + step < len(blocks) else None
            empty = 0
            for ln in sorted((k for k in lines if (k < first if step < 0 else k > last)), reverse=step < 0):
                if lines[ln][2] is not None or ln == stop or empty > 4 or ln not in y:
                    break
                text = lines[ln][0]
                if re.search(r"\b20\d\d\b|cari donem|onceki donem|^\W*\(\*", low(text)) or re.match(r"\s*\d+\.\d+[\d.]*\s+\D", text):
                    break
                at = columns(ln)
                if at:
                    reach = range(ln, first) if step < 0 else range(last + 1, ln + 1)
                    for k in reach:
                        if mine := columns(k, 1):  # between two rows of the table one figure is enough; the lines of a name stay lines of no block: they go with the row above or below
                            cells[page, k] = [(next((col for col, m in mine.items() if m is c), None), *c[1:]) for c in cells[page, k]]
                            lines[k] = (*lines[k][:2], number, None)
                    first, last, empty = min(first, ln), max(last, ln), 0
                else:
                    empty += 1
        out.append((number, first, last, n_cols))
    return out


def _two_in_one(lines: dict, page: int, cells: dict, blocks: list[tuple]) -> list[tuple]:
    """A block that holds two tables with the same row names and columns of their own: bad loans by sector over
    write-offs by sector (BURGAN). The names alone would match the figures of either."""
    out = []
    for number, first, last, n_cols in blocks:
        rows = [(ln, {c[0] for c in cells.get((page, ln), ()) if c[0] is not None and (_is_number(c[3]) or c[3] in DASH)}) for ln in range(first, last + 1) if ln in lines]
        rows = [(ln, held) for ln, held in rows if held and _letters(lines[ln][1]) >= 3 and not re.search(r"\b20\d\d\b", lines[ln][0])]
        names = [low(re.sub(r"[\d.]+", " ", lines[ln][1])).strip() for ln, _ in rows]
        k = next((k for k in range(4, len(rows) - 3) if not set().union(*(c for _, c in rows[:k])) & set().union(*(c for _, c in rows[k:]))), None)
        if k is None or len({*names[:k]} & {*names[k:]}) < 3:
            out.append((number, first, last, n_cols))
            continue
        for ln in lines:
            if rows[k - 1][0] < ln < rows[k][0]:
                lines[ln] = (*lines[ln][:2], None, None)
            elif rows[k][0] <= ln <= last:
                lines[ln] = (*lines[ln][:2], _UNFOUND + 50 + number, lines[ln][3])
        out += [(number, first, rows[k - 1][0], n_cols), (_UNFOUND + 50 + number, rows[k][0], last, n_cols)]
    return out


def _in_the_name(lines: dict, words: dict, first: int, ln: int) -> bool:
    """Is line `ln` the middle of a name that begins on line `first`: a note mark, or words under it, and no heading of columns?"""
    text = lines[ln][0].strip()
    if _ONE_NOTE.fullmatch(text):
        return True
    if _letters(text) <= 3 or re.search(r"\d|donem|tablosu$", low(text)) or OUT.match(text) or not (words.get(first) and words.get(ln)):
        return False
    return not headerlike(words[ln]) and -5 <= words[ln][0][0] - words[first][0][0] <= 60


def _logical_rows(lines: dict, words: dict, block: int, first: int, last: int, y: dict | None = None) -> dict:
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
    # "Muhasebe Politikasında Yapılan Değişikliklerin - - -" / "2.2 Etkisi" / "III. Yeni Bakiye 3.288.842 …" (ODEA
    # 2021Q2): the middle line, code and last word of the row above, hides the name of the row below it.
    keys = list(rows)
    for before, k in zip(keys, keys[1:]):
        v = rows[k]
        if (
            len(v) == 2 and before[0] == k[0] == "r"
            and _SUB_ROW.match(lines[v[0]][0])
            and lines[v[0]][1] == lines[v[0]][0]
            and _MAIN_ROW.match(lines[v[1]][0])
            and not OUT.match(lines[rows[before][0]][0])
            and lines[rows[before][-1]][1] != lines[rows[before][-1]][0]
        ):
            rows[before].append(v.pop(0))
    # "23.3 Ertelenmiş Vergi Gelir Etkisi (-)" / "XXIV. DURDURULAN FAALİYETLER DÖNEM NET K/Z - -": the first is left empty, and no
    # part of the second's name (ZIRAATK)
    for k, v in list(rows.items()):
        if k[0] == "r" and len(v) == 2 and _CODED_ROW.match(lines[v[0]][0]) and lines[v[0]][1] == lines[v[0]][0] and _MAIN_ROW.match(lines[v[1]][0]):
            rows["l", v[0]] = [v.pop(0)]
    # "14.3 Kâr veya Zararda Yeniden Sınıflandırılmayacak" / "Birikmiş" / "Diğer Kapsamlı Gelirler veya Giderler 2.987 …": the
    # capture left the middle line of the name out of the row (EMLAK, TFKB).
    for k in [k for k, v in rows.items() if k[0] == "r" and len(v) == 2 and 2 <= v[1] - v[0] <= 3]:
        between = [("i", ln) for ln in range(rows[k][0] + 1, rows[k][1]) if ln in lines]
        if re.match(r"(cari|onceki) donem\b", low(lines[rows[k][1]][0])):  # "Cari Dönem – Önceki Dönem –" (VAKBN)
            continue
        if y and any(y.get(ln + 1, 0) - y.get(ln, 0) > _ONE_NAME_GAP for ln in range(rows[k][0], rows[k][1])):
            continue  # a sentence, the heading of the columns, the first row: set apart (KUVEYT, TSKB)
        if between and all(b in rows and _in_the_name(lines, words, rows[k][0], b[1]) for b in between):
            rows[k] = [*range(rows[k][0], rows[k][1] + 1)]
            for b in between:
                del rows[b]
    # "2.9 Diğer" / "(26.902) (2.450)" / "C. FİNANSMAN FAALİYETLERİNE …": the heading below is not in the row (AKBNK 2026Q3)
    for k in [k for k, v in rows.items() if k[0] == "r" and len(v) > 2]:
        if _PART.match(lines[rows[k][-1]][0]) and lines[rows[k][-1]][1] == lines[rows[k][-1]][0]:
            rows["l", rows[k][-1]] = [rows[k].pop()]
    # "Geçmiş Yıllar Kârı" / "305.445 --" / "İştirakler, bağlı ortaklıklar …": where the figures stand under their names,
    # what follows them begins the next name (FIBA)
    bare_lines = {ln for v in rows.values() for ln in v if _letters(lines[ln][0]) == 0 and re.search(r"\d|[-–—]", lines[ln][0])}
    if sum(k[0] == "r" and len(v) > 1 and v[-1] in bare_lines for k, v in rows.items()) >= 5:
        for k in [k for k, v in rows.items() if k[0] == "r" and len(v) > 2 and v[0] not in bare_lines and v[-1] not in bare_lines]:
            under = next((n for n, ln in enumerate(rows[k]) if ln in bare_lines), None)
            for ln in rows[k][under + 1 :] if under else ():
                rows["l", ln] = [ln]
            if under:
                del rows[k][under + 1 :]
    elif y:  # one such name alone: its figures stand nearer to it than to the name below ("Canlı Alacaklar", ZIRAATD 2026Q3)
        for k in [k for k, v in rows.items() if k[0] == "r" and len(v) == 3 and v[1] in bare_lines and v[0] not in bare_lines and v[2] not in bare_lines]:
            a, b, c = (y.get(ln, 0) for ln in rows[k])
            if 0 < b - a < 0.7 * (c - b) and _letters(lines[rows[k][2]][0]) >= 20 and any(v[0] == rows[k][2] + 1 for v in rows.values()):
                below = rows[k].pop()
                rows["l", below] = [below]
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


_TRAILING_FIGURES = re.compile(r"(\s+(\(?-?\d[\d.,]*\)?%?|[-–—]))+\s*$")
_OUTLINE_ONLY = re.compile(r"\W*[IVXL]+\W*")  # "XVIII.": five letters, and no name


def _label(kind: str, lns: list[int], page: int, lines: dict, words: dict, cells: dict) -> str:
    label = " ".join(lines[ln][1] or (lines[ln][0] if kind in "iu" else "") for ln in lns).strip()
    if len(lns) > 1 and _OUTLINE_ONLY.fullmatch(lines[lns[0]][1] or "x"):
        # "VII. KİRALAMA İŞLEMLERİNDEN" over "YÜKÜMLÜLÜKLER (4) 158.221 …": the capture kept "VII." of the first line (DUNYAK,
        # VAKIFK), also where half of the figures stand on it: "XII. SERMAYE BENZERİ BORÇLANMA (5.2.11.) - 11,300,231" (KUVEYT)
        begins = _TRAILING_FIGURES.sub("", lines[lns[0]][0])
        label = " ".join([begins, *(lines[ln][1] for ln in lns[1:])]).strip()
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


_ROW_NUMBER = re.compile(r"\s*(\d{1,2})\s+(?![Aa]y|[Yy]ıl|[Gg]ün|\d{1,2}[./]\d)")  # "19 80,157,464 …": the row of the form, by its printed number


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
        if re.fullmatch(r"\d{1,2}(\.\d{1,2})+\.?", text):
            continue  # the code of the row, halfway between the two lines of its name (EMLAK 2022Q1)
        named = (_PAID_IN in low(text) or _OWN_FUNDS.search(low(text))) and not re.search(r"[:.]$", text)  # "… sermaye ile bunlara ilişkin" over "ihraç primleri - -"
        if _letters(text) <= 3 or not named and (re.search(r"\d|[:.]$", text) or len(text) >= 90):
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
            numbered = (_ROW_NUMBER.match(lines[ln][0]) for ln in lns)
            if number := next((int(m[1]) for m in numbered if m), None):
                rows[-1]["number"] = number
            if len(rows) == 1 and begun:
                rows[0]["begun"] = begun
            continue
        for ln in lns:
            text = lines[ln][0]
            waiting.append((ln, is_heading or kind == "u" or bool(periodof(text, end)) and len(text) < 130))
        if kind != "u":
            if _letters(label) <= 3:  # a title whose "(3 aylık)" was taken for its figure: "a.3)" was all that was left (TAKAS)
                label = " ".join(lines[ln][0] for ln in lns).strip() or label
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


def _undistributed_apart(printed: list[tuple], words: list[tuple]) -> list[tuple]:
    """"5 Yıl ve" over "Üzeri" and "Dağıtılamayan" beside it, two points apart: the last is always a column of its own (ZIRAATK 2021Q4)."""
    out = []
    for x in printed:
        at = next((w for w in words if x[0] < w[0] and w[1] <= x[1] and low(w[2]).startswith("dagitilamayan")), None)
        if at and re.search(r"\byil\b", low(x[2]).split("dagitilamayan")[0]):
            k = low(x[2]).index("dagitilamayan")
            out += [(x[0], max(w[1] for w in words if x[0] <= w[0] < at[0]), x[2][:k].strip()), (at[0], x[1], x[2][k:])]
        else:
            out.append(x)
    return out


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
        printed = _undistributed_apart(phrases(words[ln]), words[ln])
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
            # "YP" of "Diğer YP" over a column of dashes: past the dashes, and ending far before the next column's figures (ALNTF)
            own = next((k for k in order if band[k][0] <= (whole[0] + whole[1]) / 2 <= band[k][1]), None)
            if low(t) == "yp" and hit is not None and own is not None and own != hit and a > ext[own][1] and a - ext[own][1] <= 3 and ext[hit][0] - b > 12:
                hit = own
            if hit is not None:
                text[hit].append(t)
    return text


_PERIOD_NAME = re.compile(r"\b(?:cari|[öo]nceki)\s+d[öo]nem\w*", re.I)


def _two_weights_of_fifty(cols: dict) -> None:
    """"50%" beside "%50(*)": the marked one is the weight of claims secured by property, as the note under the table says (FIBA)."""
    fifty = [c for c in cols.values() if c["weight"] == "50"]
    marked = [c for c in fifty if re.search(r"\(\s*[*\d]\s*\)", c["text"])]
    if len(fifty) == 2 and len(marked) == 1:
        marked[0]["weight"] = "50i"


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
        last = order[n % 2 :]  # without the row numbers
        half = len(last) // 2
        said = [frozenset(re.findall(r"[^\W\d_]{4,}", low(_PERIOD_NAME.sub(" ", cols[k]["text"])))) for k in last]
        seen = [cols[k]["period"] for k in last]
        turns = sum(a != b for a, b in zip(seen, seen[1:]))
        if half > 1 and turns == 1 and all(said) and said[:half] == said[half:] and len(set(said)) == half:
            # "Risk tutarı, Risk ağırlıklı tutarlar" twice, "Önceki Dönem" nearer to the second than its own period (FIBA)
            for i, k in enumerate(last):
                now = seen[0] if i < half else seen[-1]
                if cols[k]["period"] != now:
                    cols[k].update(period=now, text=_PERIOD_NAME.sub("Cari Dönem" if now == "cari" else "Önceki Dönem", cols[k]["text"]))
    named = [c["period"] for c in cols.values() if c["period"] in _KNOWN]
    one_date = n == 2 and {c["currency"] for c in cols.values()} == {"tp", "yp"}  # "31 Aralık 2024" over "TP  YP"
    if named == ["onceki"] and len(cols) > 1 and cols[order[-1]]["period"] == "onceki" and not one_date:
        for c in cols.values():  # only the last column is the prior period
            c["period"] = c["period"] or "cari"
    elif len(set(named)) == 1 and len(named) < len(cols):
        for c in cols.values():
            c["period"] = c["period"] if c["period"] == "iki" else named[0]


_A_SENTENCE = re.compile(r"\d\W?[dt][iu]r\b|m[ae]kt[ae]dir\b|m[iu]stir\b")  # "… ortalaması %143,39’dir (31 Aralık 2024": under a table (ODEA)


def _headers(heading_lines, spans, lines, words, first, end) -> dict[int, dict]:
    """The heading of each group of rows: `{cols: {column: attrs}, period, text}`."""
    out: dict[int, dict] = {}
    for h, waiting in heading_lines.items():
        ext = _extent(spans[h])
        order = sorted(ext, key=lambda k: ext[k][1])
        left = min((e[0] for e in ext.values()), default=0)
        lns, title = headerlines(waiting, lines, words, first, left, _heading_depth(len(order)))
        cols = {k: attrs(" ".join(v), end) for k, v in _heading_text(lns, words, ext, order).items()}
        _two_weights_of_fifty(cols)
        _complete_periods(cols, order)
        for a, b in zip(order, order[1:]):  # "5 Yıl ve Üzeri  Dağıtılamayan" printed as one phrase over two columns (BURGAN)
            if cols[a]["bucket"] == cols[b]["bucket"] == "dagitilamayan" and cols[a]["text"] == cols[b]["text"]:
                cols[a]["bucket"] = bucket(re.split(r"[Dd]a[gğ][ıi]t", cols[a]["text"])[0]) or "dagitilamayan"
        period = None
        if not any(c["period"] in _KNOWN for c in cols.values()):
            # a heading of many short lines (EMLAK's funding ratio) has its period further up, on a line of its own
            top = [ln for ln in reversed(lns[:-9]) if re.match(r"\W*(cari|onceki) donem\W*(\d|$)", low(lines[ln][0]))]
            for ln in list(reversed(lns[-9:])) + title + top:
                if _A_SENTENCE.search(low(lines[ln][0])) and not _PERIOD_NAME.search(lines[ln][0]):
                    continue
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
        one, other = low(out[x]["text"]), low(out[y]["text"])
        if (
            out[x]["period"] == out[y]["period"] == "onceki" and "cari donem" in one and "onceki donem" not in one
            and "onceki donem" in other and "cari donem" not in other and DATE.findall(one) == DATE.findall(other)
        ):  # fmt: skip
            out[x]["period"] = "cari"  # "31 Aralık 2019" printed over both: the words tell them apart (HSBC 2020Q4)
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


_NUMBERS_BESIDE = re.compile(r"(?:\d{1,2}\s+){4,}(?=[^\W\d_]{2})")


def _without_numbers(label: str) -> str:
    """The name alone; "1 2 3 … 16 TP YP Toplam" stays whole, the heads of numbered columns (DUNYAK 2021Q4, risks by region)."""
    name = _NUMBERS_BESIDE.sub("", label)
    return label if name != label and re.fullmatch(r"(?:\W|\b(?:tp|yp|toplam)\b)+", low(name)) else name


def _join_first_lines(rows: list[dict]) -> None:
    """One column stands a few points higher than the others, and its dash on the first line of a name of two lines (FIBA
    2025Q2, risk weights): "9 İkamet amaçlı gayrimenkul ipoteği ile --" over "teminatlandırılan alacaklar -- … 39.058 … 48.427".

    The second line began no row of the form, and its figures were lost; the first was stored with its dash alone. Joined
    where the second line fills all the columns most rows have, but for those on the first, and its name begins small.
    """
    held = [{c for c, v in enumerate(r["cells"] or ()) if v is not None} for r in rows]
    full = {c for c in range(max(map(len, (r["cells"] or () for r in rows)), default=0)) if sum(c in h for h in held) > 0.5 * sum(map(bool, held))}
    if len(full) < 6:
        return
    for i in reversed(range(len(rows) - 1)):
        a, b = rows[i], rows[i + 1]
        A, B = ({c for c, v in enumerate(r["cells"] or ()) if v is not None and c in full} for r in (a, b))
        rest = re.sub(r"^\W*\d{1,2}\W+", "", b["label"])
        if not b["cells"] or a["header"] != b["header"] or len(full - B) > 2 or (rest and not rest[:1].islower()) or _letters(a["label"]) < 8:
            continue
        nil = a["cells"] and not any(a["cells"])
        if nil and 0 < len(A) <= 2 and A | B == full:
            pass
        elif nil and A == full and full - B and i and rows[i - 1]["cells"] and not any(rows[i - 1]["cells"]) and sum(v is not None for v in rows[i - 1]["cells"]) <= 2:
            # the dashes of the row above (one line, "5 Uluslararası teşkilatlardan alacaklar") stand on this line too
            rows[i - 1]["cells"] = [v if v is not None else w for v, w in zip(rows[i - 1]["cells"], a["cells"])]
        else:
            continue
        b["cells"] = [w if w is not None else v for v, w in zip(a["cells"], b["cells"])]
        b["label"] = f"{a['label']} {b['label']}".strip()
        del rows[i]


def _join_halves(rows: list[dict], n_cols: int) -> None:
    """A name on two lines with some of its figures on each: "Serbest Meslek  1  1" over "Hizmetleri  421.822  177.126  0".

    Only where the two lines fill each other's gaps in turn and the table leaves no other cell empty. Where the same
    columns stand apart again and again (ZIRAATK 2022Q4, half the cells of a box set in its middle) the names may say anything.
    """
    held = [{c for c, v in enumerate(r["cells"]) if v is not None} for r in rows if r["cells"]]
    if n_cols < 6:
        return
    _join_repeated_halves(rows, n_cols)
    _join_dashes(rows, n_cols)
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


def _join_dashes(rows: list[dict], n_cols: int) -> None:
    """The dashes of a row on the line of its name, its figures a little lower beside its number (ALNTF 2025Q4, risk weights):
    "Merkezi yönetimlerden veya merkez  - - - -" over "1  43,198,475  43,198,475". Together they fill every column."""
    for i in reversed(range(len(rows) - 1)):
        a, b = rows[i], rows[i + 1]
        if not a["cells"] or not b["cells"] or a["header"] != b["header"] or a.get("number"):
            continue
        A, B = ({c for c, v in enumerate(r["cells"]) if v is not None and (r is a or c or v != float(r.get("number") or -1))} for r in (a, b))
        if b.get("number") and not A & B and A | B >= set(range(1, n_cols)) and len(A) >= 3 and not any(a["cells"][c] for c in A) and any(b["cells"][c] for c in B):
            b["cells"] = [w if w is not None else v for v, w in zip(a["cells"], b["cells"])]
            b["label"] = f"{a['label']} {b['label']}"
            b["variants"] = (b["label"], *b.get("variants", ()), *a.get("variants", ()))
            del rows[i]
        # its number read as a figure, and its figures under the second line of its name (YKBNK 2025Q2, net stable funding)
        elif (
            A == {0} and not a.get("number") and a["cells"][0] in range(1, 100) and B == set(range(1, n_cols))
            and b["label"][:1].islower() and not b.get("number")
        ):  # fmt: skip
            b["cells"][0] = a["cells"][0]
            b["label"] = f"{a['label']} {b['label']}"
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


_CODED = re.compile(r"\W*(?:[IVXL]+|\d{1,2}(?:\.\d{1,2})+)\.?(?=\s|$)")
_NOTE_ONLY = re.compile(r"\W*(?:\(?[\dIVX]+(?:[.\-–][\dIVXa-z()]+)*\)?)?\W*")


def _join_coded(rows: list[dict], n_cols: int) -> None:
    """Where every row has its number, a line without one belongs to the numbered line beside it.

    "V. Nakden Gerçekleştirilen  -" over "1,405,622 5,579,361 … Sermaye Artırımı" (VAKBN 2021Q2: one dash of sixteen cells stands
    higher); "(IV-8) 6,567,571 …" with "XXV. DÖNEM NET KARI/ZARARI" four points lower (TEB 2025Q2: the net profit was nobody's).
    """
    held = [{c for c, v in enumerate(r["cells"] or ()) if v is not None} for r in rows]
    most = max((len(h) for h in held), default=0)
    coded = [bool(h) and _CODED.match(r["label"]) is not None for r, h in zip(rows, held)]
    others = sum(1 for i, h in enumerate(held) if h and not coded[i] and not (i and coded[i - 1] and len(held[i - 1]) <= 2))
    if sum(coded) < 10 or others > 0.4 * sum(coded):
        return
    for i in reversed(range(len(rows) - 2)):  # "1.2 Gerçeğe Uygun … Finansal", "V-I-2", "Varlıklar 3,731,966 …" (VAKBN 2023Q1)
        a, note, b = rows[i : i + 3]
        if note["cells"] is None and note["label"].strip() and _NOTE_ONLY.fullmatch(note["label"]) and _CODED.match(a["label"]):
            if sum(v is not None for v in a["cells"] or ()) <= 2 and b["cells"] and not _CODED.match(b["label"]):
                del rows[i + 1]
        # "14.4 Kâr veya Zararda … Birikmiş", "Diğer", "Kapsamlı Gelirler veya Giderler (395.094) …": a name on three lines (EMLAK 2024Q3)
        elif note["cells"] is None and 0 < len(note["label"].split()) <= 2 and not _CODED.match(note["label"]) and _CODED.match(a["label"]):
            A, B = ({c for c, v in enumerate(r["cells"] or ()) if v is not None} for r in (a, b))
            last = i + 3 == len(rows) or _CODED.match(rows[i + 3]["label"])
            if A == {0} and B and not A & B and len(A | B) >= most - 1 and not _CODED.match(b["label"]) and last and _letters(a["label"]) > 12:
                a["header"], a["label"] = b["header"], f"{a['label']} {note['label']}"
                del rows[i + 1]
    for i in reversed(range(len(rows) - 1)):
        a, b = rows[i], rows[i + 1]
        A, B = ({c for c, v in enumerate(r["cells"] or ()) if v is not None} for r in (a, b))
        if b["cells"] is None and len(A) >= max(most - 1, 2) and _NOTE_ONLY.fullmatch(a["label"]) and _CODED.match(b["label"]) and _letters(b["label"]) > 5:
            if i + 2 < len(rows) and rows[i + 2]["cells"] and _CODED.match(rows[i + 2]["label"]):
                a["label"] = b["label"]
                del rows[i + 1]
        # one dash of many may give way; a row of two dashes in a table of two columns is a row ("1.5 … YASAL FONLAR (-) - -", ALNTF)
        elif A and B and (not A & B or len(A) < most - 1 and not any(a["cells"][c] for c in A & B)) and len(A | B) >= most - 1 and len(A) <= 2 and a["header"] == b["header"]:
            if _CODED.match(a["label"]) and _letters(a["label"]) > 5 and not _CODED.match(b["label"]):
                a["cells"] = [v if w is None else w for v, w in zip(a["cells"], b["cells"])]  # a stray dash on the first line (TSKB 2023Q3)
                a["label"] = f"{a['label']} {b['label']}".strip()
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


def _figures_above_their_name(rows: list[dict]) -> None:
    """"31 Yukarıda yer almayan diğer varlıklar …", a line of figures alone, "32 Bilanço dışı borçlar": they are of row 32 (KUVEYT)."""
    for before, alone, name in zip(rows, rows[1:], rows[2:]):
        a, b = (re.match(r"\s*(\d{1,2})\s+\D", x["label"]) for x in (before, name))
        if a and b and int(b[1]) == int(a[1]) + 1 and before["cells"] and alone["cells"] and not alone["label"].strip() and not name["cells"]:
            name["cells"], name["header"], alone["cells"], alone["inline"] = alone["cells"], alone["header"], None, True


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
    for row, above in zip(rows[1:], rows):  # "Gerçek kişi mevduat ve perakende mevduat 1,006,467,096 …" / "5 dışında kalan teminatsız borçlar" (GARAN)
        number = re.match(r"(\d{1,2})\s+(?=[a-zçğıöşü])", row["label"])
        if number and above["cells"] and [v for v in row["cells"] or () if v is not None] == [float(number[1])]:
            row["cells"], row["inline"], row["label"] = None, True, row["label"][number.end() :]


_HALF = re.compile(r"(\b(ve|veya|ile|farki|farki kar|gelire|zarara)|,|\([^)]*)\s*$")


def _only_its_number(rows: list[dict]) -> None:
    """"4. İtfa edilmiş maliyeti üzerinden değerlenen …" with the figure 4: a title inside the block (ALNTF)."""
    for r in rows:
        figures = [v for v in r["cells"] or () if v is not None]
        if len(figures) == 1 and (m := re.match(r"(\d{1,2})(?:\.\d{1,2})*[.)] *\w{3}", r["label"])) and figures[0] == int(m[1]):
            r["cells"] = None


_BARE_DATE = re.compile(r"\W*(\d{1,2}) ([a-zçğıöşü]+) (20\d\d)(?: tarihi)?(?: itibar\w+)?(?: bakiye\w*)?\W*")


def _dated_balances(rows: list[dict], headers: dict[int, dict], end: tuple[int, int]) -> None:
    """A movement whose first and last balances are named by their dates alone: "31 Aralık 2019", …, "31 Mart 2020" (ALNTF)."""
    dated = []
    for r in rows:
        m = _BARE_DATE.fullmatch(r["label"].lower()) if r["cells"] else None
        if m and low(m[2]) in MON:
            dated.append((r, (int(m[3]), MON.index(low(m[2])) + 1, int(m[1]))))
    if len(dated) != 2 or dated[0][1] >= dated[1][1] or rows.index(dated[1][0]) - rows.index(dated[0][0]) < 3:
        return
    for (r, _), names in zip(dated, (("Önceki Dönem Sonu Bakiyesi", "Dönem Başı Değeri"), ("Dönem Sonu Bakiyesi", "Dönem Sonu Değeri"))):
        r["variants"] = (r["label"], *names)
        r["lines"] = tuple((0, 0) for _ in r["variants"])
    about = "cari" if dated[1][1][:2] == end else "onceki"
    for h in headers.values():  # the opening date above the columns is the first row's, not theirs
        h["period"] = about
        for c in h["cols"].values():
            c["period"] = about


def _only_a_note(rows: list[dict]) -> None:
    """"Değer Farkı Kar Zarara Yansıtılan Kısmı (2)" under its figures (VAKIFK 2021Q4): the number is a note's, the line no row."""

    def note(v) -> bool:
        return v is not None and -99 <= v < 0 and v == int(v)

    for i, r in enumerate(rows):
        held = [j for j, v in enumerate(r["cells"] or ()) if v is not None]
        if len(held) != 1 or not note(r["cells"][held[0]]) or not i or _letters(r["label"]) < 4 or _CODED.match(r["label"]):
            continue
        others = [x["cells"][held[0]] for x in rows if x is not r and x["cells"] and x["cells"][held[0]] is not None]
        before = next((x["cells"] for x in reversed(rows[:i]) if x["cells"]), ())
        if len(others) >= 2 and all(note(v) for v in others) and len([v for v in before if v is not None]) >= 2:
            r["cells"], r["inline"] = None, True


def _name_variants(rows: list[dict]) -> None:
    """A row name may start up to three lines before its figures, or go on after them.

    Between two rows of figures the same words may then end one name or start the
    next: `ways` keeps the readings apart, for a table names its rows in one way.
    """
    for r in rows:  # "veya merkez 1 bankalarından alacaklar": the number of the row, printed beside the last line of its name (KLNMA)
        inside = re.fullmatch(r"([^\W\d_]\D*[^\W\d_]) (\d{1,2}) ([a-zçğıöşü]\D*)", r["label"])
        if r["cells"] and inside and r.get("number") == int(inside[2]):
            r["label"] = f"{inside[1]} {inside[3]}"
        r["label"] = re.sub(r"^(AKTİF|PASİF|VARLIKLAR|YÜKÜMLÜLÜKLER)TOPLAMI\b", r"\1 TOPLAMI", r["label"])  # TSKB 2021Q2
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
        elif nxt and len(r["label"]) >= 60:  # a long name with its figures on the first of its lines (KUVEYT's own funds)
            below = [x["label"] for x in itertools.takewhile(lambda x: x["cells"] is None and re.match(r"[a-zçğıöşü]", x["label"]), rows[i + 1 : i + 5])]
            if below:
                r["variants"] += (" ".join([r["label"], *below]),)
                r["lines"] += ((0, len(below)),)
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


_LEVELS = re.compile(r"(?:(\d{1,2}[ ./]\w+[ ./]20\d\d)\W*)?(?:[123]\W{0,3}seviye\W*){3}(toplam)?")


def _levels_over_a_subheading(grids: list[dict], end: tuple[int, int]) -> None:
    """"31 Aralık 2021 / 1. Seviye 2. Seviye 3. Seviye Toplam", and under it a line of text before the first row (ANADOLU).

    The headings were lost there, and the table took those of the one on the page before: the levels of 2021 stood as the
    prior period's.
    """
    for g in grids:
        h = min(g["headers"], default=None)
        if h is None or any(c["text"] for c in g["headers"][h]["cols"].values()):
            continue
        said = list(_LEVELS.finditer(low(g["context"][-260:])))
        names = ["1. Seviye", "2. Seviye", "3. Seviye", *(["Toplam"] if said and said[-1][2] else [])]
        if said and len(names) == g["n_cols"]:
            when = g["headers"][h]["period"] or attrs(said[-1][1] or "", end)["period"]
            g["headers"][h] = {**g["headers"][h], "cols": {j: attrs(name, end) for j, name in enumerate(names)}, "period": when, "text": " ".join(names)}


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
            if same_page:
                silent = silent and not g["titled"] or _goes_on_below(g, prev, mine) or _only_a_row_over_it(g, prev, mine, above)
            if silent:
                moved = [abs(a - b) > 20 for a, b in zip(g["edges"], prev["edges"]) if a is not None and b is not None]  # other columns (GARAN 2026Q3)
                # another statement has far fewer columns: the cash flow took the headings of the changes in equity (EMLAK, VAKIFK)
                goes_on = same_page or any(moved) and g["n_cols"] >= 0.6 * prev["n_cols"]
                placed = _by_edges(g, prev, above) if goes_on else {}
                if placed:
                    g["headers"][h] = {**above, "cols": mine["cols"] | placed, "inherited": True}
                elif prev["n_cols"] == g["n_cols"]:
                    g["headers"][h] = {**above, "inherited": True}
        prev = g


def _only_a_row_over_it(g: dict, prev: dict, mine: dict, above: dict) -> bool:
    """ "Menkul kıymet veya emtia teminatlı finansman işlemleri", a heading among the rows, ends over the first column: no
    heading of a column. The leverage table of FIBA 2020Q2 went on below it with its two periods exchanged."""
    cols = mine["cols"].values()
    if g["titled"] or mine["period"] or any(c[a] for c in cols for a in ("period", "weight", "currency", "bucket", "total")):
        return False
    same = all(any(b is not None and abs(a - b) <= 3 for b in prev["edges"]) for a in g["edges"] if a is not None)
    return same and sum(bool(c["text"]) for c in cols) == 1 and {"cari", "onceki"} <= {c["period"] for c in above["cols"].values()}


def _own_funds_columns(grids: list[dict]) -> None:
    """The pages of the own funds table that `_own_funds` put together, on one set of columns: the figures of each
    period first. A page without a heading goes on with the period of the page before; where the first rows are
    printed once more the other period begins."""
    runs: list[list[dict]] = []
    for g in grids:
        if g["block"] == _UNFOUND or g["n_cols"] <= 4 and sum(bool(_OWN_FUNDS.search(low(r["label"]))) for r in g["rows"]) >= 5:
            if runs and g["page"] - runs[-1][-1]["page"] in (0, 1):
                runs[-1].append(g)
            else:
                runs.append([g])
    for run in runs:
        if not any(g["block"] == _UNFOUND for g in run):
            continue
        said = []  # the periods each page names, in the order of its columns
        for g in run:
            # the heading most rows stand under: numbers in the sentences above the table have one of their own (ZIRAAT 2022Q1)
            under = collections.Counter(r["header"] for r in g["rows"] if r["cells"] and r.get("header") in g["headers"])
            h = g["headers"][max(under, key=lambda k: (under[k], -k)) if under else min(g["headers"])]
            named = [c for _, c in sorted(h["cols"].items()) if c["period"] in ("cari", "onceki")]
            # the column of the rule of 2014 has no period; one without a word over it was given the usual one (TEB, 2020 and 2021)
            named = [c["period"] for c in ([c for c in named if c["text"]] or named)]
            about = h["period"] if h["period"] in ("cari", "onceki") else next(
                (p for p, other in (("cari", "onceki"), ("onceki", "cari")) if f"{p} donem" in low(g["context"]) and f"{other} donem" not in low(g["context"])), None)
            said.append(list(dict.fromkeys(named)) or [about] * (about is not None))
        both = next((x for x in said if len(x) == 2), None)
        width, now = len(both or [0]), None
        placed = []
        for g, mine in zip(run, said):
            count = collections.Counter(j for r in g["rows"] if r["cells"] for j, v in enumerate(r["cells"]) if v is not None)
            filled = collections.Counter(j for r in g["rows"] if r["cells"] for j, v in enumerate(r["cells"]) if v)  # the other one is all dashes
            again = any("bankanin tasfiyesi halinde" in low(r["label"]) for r in g["rows"][:6])
            # no period said yet: the page goes on with the columns of the one before, in their order (KUVEYT 2021Q1)
            first = sorted(sorted(count, key=lambda j: (-filled[j], -count[j], j))[:width]) if both or mine or now or again else sorted(count)
            placed.append([*first, *(j for j in sorted(count) if j not in first)])
            if both:
                now = both
            elif mine:
                now = mine
            elif now and again:
                now = ["onceki" if now == ["cari"] else "cari"]
            elif again:
                now = ["cari"]  # the current period is printed first
            for h in g["headers"].values():
                h["cols"] = {k: {**attrs({"cari": "Cari Dönem", "onceki": "Önceki Dönem"}[p]), "period": p} for k, p in enumerate(now or ())}
                if len(now or ()) == 1:  # beside it stands the amount under the rule of before 2014, no other period
                    h["cols"] |= {k: {**attrs("1/1/2014 Öncesi Uygulamaya İlişkin Tutar"), "period": "2014"} for k in range(1, len(placed[-1]))}
                h["period"] = None
        n_cols = max(map(len, placed))
        for g, order in zip(run, placed):
            pad = [None] * (n_cols - len(order))
            for r in g["rows"]:
                if r["cells"]:
                    r["cells"] = [r["cells"][j] for j in order] + pad
            edges = g.get("edges") or ()
            g["edges"] = [edges[j] if j < len(edges) else None for j in order] + pad
            g["n_cols"] = n_cols
            for h in g["headers"].values():
                if len(h["cols"]) == 1:  # a page without that amount: its empty column was taken for the other period (TEB 2020Q1)
                    h["cols"] |= {k: {**attrs("1/1/2014 Öncesi Uygulamaya İlişkin Tutar"), "period": "2014"} for k in range(1, n_cols)}


_ONE_PERIOD = re.compile(r"(cari|onceki) donem( sonu)?\W*(\d{1,2}[ ./]+\w+[ ./]+20\d\d)?\W*")


def _period_of_its_own(rows: list[dict], headers: dict[int, dict]) -> None:
    """ "Cari Dönem (31.12.2023)" heads the first row: dates in the lines above it belong to another table.

    KLNMA prints the days of its highest and lowest liquidity ratio right over the table of that ratio.
    """
    h = min(headers, default=None)
    first = next((k for k, r in enumerate(rows) if r["cells"]), 0)
    named = [m[1] for r in rows[:first] if (m := _ONE_PERIOD.fullmatch(low(r["label"]).strip()))]
    if h is None or len(named) != 1 or headers[h]["period"]:
        return
    said = {c["period"] for c in headers[h]["cols"].values()}
    if len(said) == 1 and said <= {"cari", "onceki"} - {named[0]}:
        cols = {j: dict(c, period=None) for j, c in headers[h]["cols"].items()}
        headers[h] = {**headers[h], "cols": cols, "period": named[0]}


def _heading_of_the_twin(grids: list[dict]) -> None:
    """A table whose heading was lost takes that of its prior-period copy, printed right after it with the same columns
    and rows.

    EMLAK prints five lines of the first row's name between the risk weights and the first figure.
    """
    for g, below in ((g, x) for k, g in enumerate(grids) for x in grids[k + 1 : k + 3]):
        h, h2 = min(g["headers"], default=None), min(below["headers"], default=None)
        if h is None or h2 is None or below["page"] - g["page"] not in (0, 1) or g["n_cols"] != below["n_cols"]:
            continue
        mine, theirs = g["headers"][h], below["headers"][h2]
        if mine["period"] or any(c["text"] for c in mine["cols"].values()):
            continue
        kinds = ("weight", "bucket", "currency", *(("tokens",) if g["n_cols"] >= 10 else ()))  # ODEA's risk classes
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
_NONE_PLEDGED = re.compile(r"(repo|teminat|bloke|yapisal pozisyon).*bulunmamaktadir")  # the note then goes on to the securities themselves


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
    return out | ({"pledged": 0} if _NONE_PLEDGED.search(t) else {})


# Alacaklar by risk class and weight (0), and the same table of counterparty risk (1).
_BY_WEIGHT = re.compile(r"risk (sinif|agirli)\w*.{0,60}\bgore\W+(?:(?P<one>alacak)|(?P<other>(?:karsi taraf|kkr)\b))")
_COUNTERPARTY = re.compile(r"karsi taraf(a|in)? (olan |kredi )?risk|\bkkr\b")


def weights_so_far(about: dict[str, int], texts: list[str], longest: int = 130) -> dict[str, int]:
    """Which of the two risk weight tables was named last. Any other title of counterparty risk leaves it open."""
    texts = [low(t) if len(t) <= longest else "" for t in texts]
    before = ""
    for text in texts:
        if m := _BY_WEIGHT.search(f"{before} {text}"):  # a title may go on on the next line
            about, text = about | {"weights": int(bool(m["other"]))}, ""
        elif _COUNTERPARTY.search(text) and re.search(r"risk (sinif|agirli)\w*.{0,60}\bgore\W*$", text):  # "3. Karşı taraf kredi riski - … ağırlıklarına göre" (FIBA)
            about = about | {"weights": 1}
        elif "weights" in about and _COUNTERPARTY.search(text) and "haric" not in text and not re.match(r"\W*\(?\s*\*", text):  # "(*) Diğer alacaklar: ..." (ISCTR)
            about = {k: v for k, v in about.items() if k != "weights"}
        before = text
    return about


def _subject_so_far(about: dict[str, int], texts: list[str]) -> dict[str, int]:
    about = weights_so_far(about, texts)
    for text in texts:
        if len(text) <= 130 and (_TITLE.search(t := low(text)) or _NONE_PLEDGED.search(t)):
            about = about | subject_of(text)
    return about


_CUT_FIGURE = re.compile(r"(\(?)(\d{1,3}(?:([.,])\d{3})+)(?:\3(\d{1,2}))?")


def _broken_figures(lines: dict, words: dict, cells: dict, page: int, y: dict[int, float]) -> None:
    """A figure too wide for its column goes on below: "1.101.608.37" over "Toplam Varlıklar …  2", "(341.925.685" over "… )" (EXIM)."""
    order = [ln for ln in sorted(lines) if ln in words and ln in y]
    for a, b in zip(order, order[1:]):
        m = _CUT_FIGURE.fullmatch(words[a][0][2]) if len(words[a]) == 1 and words[b] else None
        if not m or not (m[1] or m[4]) or not 1 <= y[b] - y[a] <= 13:
            continue
        (x0, x1, top), (_, right, rest) = words[a][0][:3], words[b][-1][:3]
        ending = rf"\d{{{3 - len(m[4])}}}{'[)]' if m[1] else ''}" if m[4] else "[)]"
        if abs(right - x1) > 2 or not re.fullmatch(ending, rest):
            continue
        block = lines[b][2]
        near = [c for c in cells[page, b] if c[2] is not None and abs(c[2] - right) <= 2] or [
            c for ln in order if ln in lines and lines[ln][2] == block is not None
            for c in cells.get((page, ln), ()) if c[0] is not None and c[2] is not None and abs(c[2] - right) <= 2
        ]  # fmt: skip
        if not near or near[0][0] is None:
            continue
        value = float(re.sub(r"\D", "", top + rest)) * (-1 if m[1] else 1)
        kept = [c for c in cells[page, b] if c[2] is None or abs(c[2] - right) > 2]
        cells[page, b] = sorted([*kept, (near[0][0], x0, x1, value)], key=lambda c: (c[1] is None, c[1] or 0))
        words[b] = [*words[b][:-1], (x0, x1, top + rest, *words[b][-1][3:])]
        lines[b] = (lines[b][0][: len(lines[b][0]) - len(rest)] + top + rest, *lines[b][1:])
        del lines[a], words[a]


def _figure_between_halves(lines: dict, words: dict, cells: dict, page: int, y: dict[int, float]) -> None:
    """A name on two lines, one figure halfway between them: "2.6 Elden Çıkarılan … Finansal" / "400,519" / "Varlıklar  508,641".

    The figure on the second line is the other year's: the capture gave the row that one alone (ALNTF, AKTIF, ICBCT).
    """
    order = [ln for ln in sorted(lines) if ln in words and ln in y]
    figure = lambda c: c[1] is not None and (_is_number(c[3]) or c[3] in DASH)  # noqa: E731
    for a, b, c in zip(order, order[1:], order[2:]):
        if a not in lines or b not in lines or not (1 <= y[b] - y[a] <= 5.5 and 1 <= y[c] - y[b] <= 5.5):
            continue
        coded = [_CODED.match(lines[ln][0]) is not None for ln in (a, c)]
        if sum(coded) != 1 or _letters(lines[a][0]) < 6 or _letters(lines[c][0]) < 4 or any(_letters(t) for *_, t in words[b]):
            continue
        own, block = [x for x in cells[page, b] if figure(x)], next((lines[ln][2] for ln in (a, c) if lines[ln][2] is not None), None)
        held = [x for ln in (a, c) for x in cells.get((page, ln), ()) if figure(x) and x[0] not in (0, None)]
        there = [x for ln in order if ln in lines and lines[ln][2] == block is not None for x in cells.get((page, ln), ()) if figure(x) and x[0] is not None]
        put = []
        for x in own:
            near = collections.Counter(z[0] for z in there if abs(z[2] - x[2]) <= 3)
            if near:
                put.append((near.most_common(1)[0][0], *x[1:]))
        if not own or len(put) != len(own) or {x[0] for x in put} & {x[0] for x in held}:
            continue
        first, second = (a, c) if coded[0] else (c, a)  # the number of the row may stand on the second line of its name
        # the capture may keep the number alone for the label, the name for a cell ("XIV." of AKTIF 2020Q3)
        name = [n if _letters(_CODED.sub("", n := lines[ln][1] or "", count=1)) >= 4 else _TRAILING_FIGURES.sub("", lines[ln][0]) for ln in (a, c)]
        label = " ".join(name) if first == a else f"{words[c][0][2]} {name[0]} {name[1].removeprefix(words[c][0][2]).strip()}"
        row = sorted([*cells[page, a], *put, *cells[page, c]], key=lambda x: (x[1] is None, x[1] or 0))
        lines[a] = (f"{lines[a][0]} {lines[b][0]} {lines[c][0]}", label, block, None)
        words[a], cells[page, a] = [*words[first], *words[second], *words[b]], row
        for ln in (b, c):
            del lines[ln], words[ln]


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
    own_funds = _own_funds_pages(pages)
    grids: list[dict] = []
    tail, said = "", {}  # the text after the last table of the previous page, and all its lines
    about: dict[str, int] = {}  # what the last titles were about, where two tables look the same
    for page in sorted(pages):
        lines = pages[page]
        printed = _page_word_lines(doc[page - 1], small=True)[0]
        words, y = {}, {}
        for ln, (text, *_) in lines.items():
            for q in (ln, ln - 1, ln + 1):
                if 0 <= q < len(printed) and " ".join(w[2] for w in printed[q][1]).split() == text.split():
                    words[ln], y[ln] = printed[q][1], printed[q][0]
                    break
        said, page_above = {ln: text for ln, (text, *_) in lines.items()}, said
        for ln in years_before(said, page_above):
            text, label, *rest = lines[ln]
            lines[ln] = (_PRIOR.sub("Önceki", text), _PRIOR.sub("Önceki", label), *rest)
            words[ln] = [(*w[:2], _PRIOR.sub("Önceki", w[2]), *w[3:]) for w in words.get(ln, [])]
        days = dated_alone(said, page_above, end)
        odd = [ln for ln, (text, *_) in lines.items() if _MINUS.search(text)]
        for ln in odd:
            lines[ln] = (_MINUS.sub("-", lines[ln][0]), _MINUS.sub("-", lines[ln][1]), *lines[ln][2:])
            words[ln] = [(*w[:2], _MINUS.sub("-", w[2]), *w[3:]) for w in words.get(ln, [])]
        _broken_figures(lines, words, cells, page, y)
        _one_row_of_figures(lines, words, cells, page, y)
        mended = _lifted_dashes(lines, words, cells, page, y)
        for number, first, last, n_cols in [b for b in blocks[page] if any(b[1] <= ln <= b[2] for ln in mended)]:
            blocks[page].remove((number, first, last, n_cols))  # `_unseen` counts its columns again
            lines |= {ln: (*lines[ln][:2], None, None) for ln in lines if first <= ln <= last}
        blocks[page] = _between_rules(lines, words, cells, page, y, blocks[page], lambda: _rules_of(doc[page - 1]))  # noqa: B023
        _names_under_figures(lines, words, cells, page, y)
        _figures_under_names(lines, words, cells, page, y)
        _figure_between_halves(lines, words, cells, page, y)
        keys = _column_key(printed)
        if page in own_funds:
            blocks[page] = _own_funds(lines, page, cells, blocks[page], y)
        blocks[page] = _odd_signs(lines, page, cells, blocks[page], odd)
        blocks[page] = _rows_beside(lines, page, cells, blocks[page], y)
        blocks[page] = _row_before_title(lines, page, cells, blocks[page])
        blocks[page], staged = _by_stage(lines, words, page, cells, blocks[page], end)
        blocks[page] = _two_in_one(lines, page, cells, _unseen(lines, page, cells, blocks[page], y))
        done = min(lines) - 1
        for block, first, last, n_cols in blocks[page]:
            _set_lower(lines, block, first, last, page, cells, y)
            above = [ln for ln in sorted(lines) if done < ln < first][-24 if n_cols >= 10 else -14 :]
            inside = [ln for ln in lines if first <= ln <= last]
            about = _subject_so_far(about, [lines[ln][0] for ln in sorted(lines) if done < ln < first])
            # a title that stands in the block itself, over the first line of figures (ICBCT)
            over = itertools.takewhile(lambda ln: sum(c[0] is not None for c in cells.get((page, ln), ())) < 2, sorted(inside))
            here = weights_so_far(about, [lines[ln][0] for ln in over])
            _part_glued(inside, page, words, cells)
            _split_run_ons(inside, page, words, cells)
            _apart_signs(inside, page, words, cells)
            _numbers_in_names(inside, words, cells, page)
            logical = _logical_rows(lines, words, block, first, last, y)
            lead = _numbered_heading_lines(logical, lines, words)
            rows, spans, heading_lines = _block_rows(
                page, n_cols, above, logical, lead, lines, words, cells, end
            )
            _join_split_columns(rows, spans)
            if block == _UNFOUND and page in own_funds:
                _own_funds_names(rows)
            _own_funds_run_on(rows)
            headers = _headers(heading_lines, spans, lines, words, first, end)
            if keys:
                _apply_key(headers, keys, end)
            if block in staged:
                _stage_columns(headers, n_cols, staged[block])
            for r in rows:  # "10 11 12 … 19 Tahsili gecikmiş alacaklar": the numbers of ten rows on the line of one (FIBA 2024Q2)
                r["label"] = _without_numbers(r["label"])
            _join_number_lines(rows)
            _join_first_lines(rows)
            _join_coded(rows, n_cols)
            _join_halves(rows, n_cols)
            _join_line_above(rows, n_cols)
            _figures_above_their_name(rows)
            _names_without_figures(rows)
            _numbers_alone(rows)
            _only_its_number(rows)
            _only_a_note(rows)
            _name_variants(rows)
            _dated_balances(rows, headers, end)
            if headers and {days[ln] for ln in above if ln in days} == {"onceki"} and not any(
                x["period"] for h in headers.values() for x in (h, *h["cols"].values())
            ):
                headers[min(headers)]["period"] = "onceki"
            _period_of_its_own(rows, headers)
            context = " ".join(lines[ln][0] for ln in above)
            if len(above) < 3 and done < min(lines):
                context = f"{tail} {context}"
            if block in staged and "nitelikli" not in low(context):
                context = f"{headers[min(headers)]['text']} {context}"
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
                        about=here,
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
    _own_funds_columns(grids)
    _heading_of_the_twin(grids)
    _levels_over_a_subheading(grids, end)
    _carry_headers(grids)
    return grids
