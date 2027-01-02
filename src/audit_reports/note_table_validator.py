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
import itertools
import math
import re

from src.audit_reports.document_capture import _with_commas
from src.audit_reports.note_table_headers import DATE, MON, ONE_NAME, PAST, attrs, low, mended, odd_marks, parted, sim, unglued, years_before
from src.audit_reports.note_tables import is_other_name

DASHES = frozenset("-‐‑–—―−") | {"--", "-,-", "-.-"}
_NUMBER = re.compile(r"^(?!\(\d{1,2}(\.\d{1,2})*\.\)$|\(\d{1,2}(\.\d{1,2}){2,}\)$)[(\-‐‑–−+%]*\d[\d.,]*\)?[%*]*$")  # not "(5.1.2.)"
_DAY = re.compile(r"\d{1,2}[./]\d{1,2}[./](19|20)\d\d")

VERDICTS = ("proven", "read", "doubtful")


def near(a: float, b: float, parts: int = 2) -> bool:
    """Equal but for rounding: half a unit for every figure printed in a sum."""
    return abs(a - b) <= max(1.01, 0.5 * parts + 0.51, 2e-6 * abs(b))


# ---------------------------------------------------------------- the page
def _readings(token: str) -> set[float]:
    """Both readings of a printed number: Turkish (1.234,5) and English (1,234.5)."""
    t = token.strip("()-‐‑–−+*%")
    out = set() if (whole := odd_marks(t)) is None else {whole}
    for grouping, decimal in ((".", ","), (",", ".")):
        s = t.replace(grouping, "")
        if s.count(decimal) <= 1 and (grouping not in t or re.fullmatch(r"\d{1,3}(\D\d{3})*(\D\d+)?", t)):
            try:
                out.add(round(float(s.replace(decimal, ".")), 6))
            except ValueError:
                pass
    return out


_GLUED = re.compile(r"[a-zçğıöşü)](?=[A-ZÇĞİÖŞÜ])")


def _page_words(page) -> list[tuple]:
    """The words of a page. Where headings of neighbouring columns come glued together, they are cut by place.

    AKBNK's equity statement gives "KârlarıDiğer" and "Bölüm)Ödenmiş": the letters
    stand far apart, or on two lines, with no blank between them in the file.
    """
    words = page.get_text("words")
    if sum(1 for w in words if len(w[4]) > 8 and _GLUED.search(w[4])) < 3:
        return words
    out: list[list] = []
    for block in page.get_text("rawdict")["blocks"]:
        for line in block.get("lines", ()):
            last = None  # the letter before, when the word may go on
            for size, ch in ((span["size"], c) for span in line["spans"] for c in span["chars"]):
                x0, y0, x1, y1 = ch["bbox"]
                if not ch["c"].strip():
                    last = None
                    continue
                if last is None or abs(y0 - last[1]) > 2 or not -0.5 * size < x0 - last[2] < 0.35 * size:
                    out.append([x0, y0, x1, y1, ""])
                w = out[-1]
                w[:] = [min(w[0], x0), min(w[1], y0), max(w[2], x1), max(w[3], y1), w[4] + ch["c"]]
                last = ch["bbox"]
    return [tuple(w) for w in out]


class Page:
    """Words of one PDF page as lines, with the figures and dashes on each."""

    def __init__(self, page) -> None:
        words = []
        for x0, y0, x1, y1, text, *_ in _with_commas([w[:5] for w in _page_words(page)], by_column=False):
            if page.rotation:
                a, b = _turn(page, x0, y0), _turn(page, x1, y1)
                x0, x1, y0, y1 = min(a[0], b[0]), max(a[0], b[0]), min(a[1], b[1]), max(a[1], b[1])
            text = text.strip()
            if m := re.match(r"(\(?\d{1,3}(?:[.,]\d{3})+\)?)[A-ZÇĞİÖŞÜ]\w*\.?$", text):  # "280.664B. EMANET ..." (AKBNK)
                x1, text = x0 + (x1 - x0) * len(m[1]) / len(text), m[1]
            for left, right, part in parted((x0, x1, text)) or ((x0, x1, text),):
                words.append(((y0 + y1) / 2, left, right, part))
        words.sort()
        self.lines: list[dict] = []
        for y, x0, x1, text in words:
            if not self.lines or y - self.lines[-1]["y"] > 3.2:
                self.lines.append(dict(y=y, words=[]))
            self.lines[-1]["words"].append((x0, x1, text))
        for line in self.lines:
            line["words"] = mended(line["words"])
        self._join_line_above()
        self.where = collections.defaultdict(list)  # figure -> [(line, right edge)]
        start = min((w[0] for line in self.lines for w in line["words"]), default=0)
        for k, line in enumerate(self.lines):
            line["words"].sort()
            line["figures"] = figures = []  # (left, right, readings, printed as negative)
            named, amounts, empty, own = -1.0, 0, 0, []
            for x0, _, text in line["words"]:
                amounts += re.search(r"\d[.,]\d{3}", text) is not None
                empty += text in DASHES
                letters = re.search(r"[^\W\d_]{2}", text)
                if letters and named >= 0 and (amounts >= 2 or empty >= 4):  # AKBNK has stray words at the right edge
                    continue
                own.append(text)
                if letters and amounts < 2:
                    named = x0
            for x0, x1, text in line["words"]:
                if x0 < named:
                    continue  # a number inside the name: "1 bankalarından alacaklar"
                if text in DASHES:
                    figures.append((x0, x1, frozenset({0.0}), False))
                elif _NUMBER.match(text):
                    figures.append((x0, x1, frozenset(_readings(text)), text[0] in "(-‐‑–−"))
            line["tokens"] = _words(unglued(" ".join(own)))
            first = line["words"][0]
            outline = re.fullmatch(r"\(?\d{1,2}([.)]\d{0,2}){0,4}\)?", first[2]) is not None
            if outline and len(line["words"]) == 1 and first[0] > start + 200 and re.fullmatch(r"\d{1,2}\.\d\d", first[2]):
                outline = False  # "7.82" on a line of its own under the figures of the other rows (AKTIF)
            line["data"] = len(figures) - (outline and bool(figures) and figures[0][0] == first[0]) > 0
            if len(figures) == 1 and len(line["words"]) > 1 and re.fullmatch(r"\(\d{1,2}\)", line["words"][-1][2]):
                line["data"] = line["words"][-1][0] - line["words"][-2][1] > 8  # "... ve T.C. Merkez Bnk. (1)": a note mark
            if len(figures) == 1 and len(line["words"]) > 2 and re.fullmatch(r"\d{1,2}", line["words"][-1][2]) and low(line["words"][-2][2]) in ("ve", "ila"):
                line["data"] = False  # "... toplam risk tutarı (4 ve 5", and on the next line "6 ncı satırların toplamı)" (SKBNK)
            if len(figures) == 1 and len(line["words"]) > 2 and figures[0][1] == line["words"][-1][1] and re.search(r"\([^()]*\d+$", " ".join(t for *_, t in line["words"])):
                line["data"] = False  # "... altındaki tutarlar (%250", "(Geçici Madde 4": the bracket closes on the next line
            if len(figures) == 1 and len(line["words"]) > 1 and _DAY.fullmatch(line["words"][-1][2]):
                line["data"] = False  # "Dönem Sonu Bakiyesi 31.12.2025" over the line with the figures
        self._marks_of_notes()
        self._note_numbers()
        self._apart_signs()
        self._from_middles()
        self._one_current_period()
        for k, line in enumerate(self.lines):
            for _, x1, values, _ in line["figures"]:
                for v in values:
                    self.where[v].append((k, x1))

    def _note_numbers(self) -> None:
        """"III. SATIŞ AMAÇLI ELDE TUTULAN VE ... İLİŞKİN 1.15" over the line with the figures: "1.15" is the note (YKBNK).

        The numbers of the notes stand in a column of their own, left of the figures of the other lines.
        """
        ends = []
        for line in self.lines:
            noted = [w[1] for w in line["words"] if re.fullmatch(r"\d{1,2}\.\d{1,2}", w[2]) and w[0] > line["words"][0][0]]
            if len(noted) == 1 and sum(f[0] > noted[0] for f in line["figures"]) >= 2:
                ends.append(noted[0])
        for line in self.lines:
            if len(line["figures"]) == 1 and len(line["words"]) > 2 and re.fullmatch(r"\d{1,2}\.\d{1,2}", line["words"][-1][2]):
                if sum(abs(line["words"][-1][1] - x) < 6 for x in ends) >= 3:
                    line["data"], line["figures"] = False, []

    def _apart_signs(self) -> None:
        """"- 12.770" with a gap after the sign is one negative figure (TSKB 2026Q2), as the reader takes it.

        A dash where other lines end their figures is an empty cell of its own, however close the next number comes.
        """
        close, ends = [], set()
        for line in self.lines:
            for k, f in enumerate(figures := line["figures"]):
                after = figures[k + 1] if k + 1 < len(figures) else None
                before = f[0] - max((w[1] for w in line["words"] if w[1] <= f[0]), default=-99)
                if f[2] == {0.0} and after and after[2] != {0.0} and 0 <= after[0] - f[1] < 2.5 and before >= 8:
                    close.append((line, f, after))
                else:
                    ends.add(f[1])
        for line, sign, f in close:
            if not any(abs(sign[1] - x) < 3 for x in ends):
                line["figures"][line["figures"].index(f)] = (sign[0], *f[1:3], True)
                line["figures"].remove(sign)

    def _one_current_period(self) -> None:
        """Under "Cari Dönem Sonu: 31 Aralık 2025" the same words with 2024 head the prior period's table (AKBNK).

        The second line then reads "Önceki", so that nobody takes its figures for the current ones.
        """
        for k in years_before({k: " ".join(w[2] for w in line["words"]) for k, line in enumerate(self.lines)}):
            line = self.lines[k]
            line["words"] = [(a, b, "Önceki" if low(t) == "cari" else t) for a, b, t in line["words"]]

    def _marks_of_notes(self) -> None:
        """"VII. Kiralama İşlemlerinden Yükümlülükler (5)", and the figures beside "(Net)" on the next line: the mark of a note in
        the column where the other rows have theirs is no figure (TFKB)."""
        mark = re.compile(r"\(\d{1,2}\)").fullmatch
        said = [(line, {round(x1): t for _, x1, t in line["words"]}.get(round(line["figures"][0][1]), "")) for line in self.lines if line["figures"]]
        column = [line["figures"][0][1] for line, text in said if mark(text) and len(line["figures"]) >= 3]
        for line, text in said:
            if len(line["figures"]) == 1 and mark(text) and sum(abs(line["figures"][0][1] - x) < 6 for x in column) >= 3:
                line["data"] = False

    def _from_middles(self) -> None:
        """EMLAK prints figures in the middle of their columns: such a column gets one right edge for all its lines.

        Lines with the same number of figures tell: the middles stand one under the other and the edges do not.
        """
        alike = collections.defaultdict(list)
        for line in self.lines:
            if line["data"] and len(line["figures"]) >= 3:
                alike[len(line["figures"])].append(line)
        for n, lines in alike.items():
            for c in range(n if len(lines) >= 4 else 0):
                edges = sorted(line["figures"][c][1] for line in lines)
                middles = sorted((line["figures"][c][0] + line["figures"][c][1]) / 2 for line in lines)
                edge, middle = edges[len(lines) // 2], middles[len(lines) // 2]
                aside, off = (sum(min(abs(x - y), 20) for x in xs) for xs, y in ((edges, edge), (middles, middle)))
                if aside <= 1.2 * len(lines) or off >= 0.2 * aside:
                    continue
                for line in self.lines:
                    if lines[0]["y"] <= line["y"] <= lines[-1]["y"]:
                        line["figures"] = [
                            (a - b + edge, edge, *rest) if abs((a + b) / 2 - middle) < 4 else (a, b, *rest)
                            for a, b, *rest in line["figures"]
                        ]

    def _join_line_above(self) -> None:
        """A line of figures, and right under it the name of the row with the figures the line lacks.

        EXIM 2025Q4 prints "2 Sanayi" with one of its twenty figures, and TSKB a name of two lines with two
        of the six on the first. Together they are as many as the other rows print. The number of the row may stand on
        the upper line ("IV." over "Toplam Kapsamlı Gelir", FIBA 2025Q4), and in million TL a figure may be a small one.
        """

        def edges(words: list[tuple]) -> list[float]:
            if len(words) == 1 and re.fullmatch(r"\d{1,3},\d{1,2}", words[0][2]):
                return [words[0][1]]  # a ratio on a line of its own
            name = max((x1 for _, x1, text in words if re.search(r"[^\W\d_]{3}", text)), default=0)
            return [x1 for _, x1, text in words if text in DASHES or re.search(r"\d[.,]\d{3}", text) or x1 > name and re.fullmatch(r"\(?\d{1,3}\)?", text)]

        def goes_on(words: list[tuple]) -> bool:
            """Is this the rest of the name above: "(İş Ortaklıkları) -" (PASHA), or "Etkisi - - -" under "2.2 ... Değişikliklerin -" (ZIRAATK)?"""
            name = [text for *_, text in sorted(words) if re.search(r"[^\W\d_]", text)]
            numbered = re.match(r"\W*(\d{1,2}[.)]|[IVX]+\.)", sorted(words)[0][2])
            return bool(name) and not numbered and (re.match(r"[(a-zçğıöşü]", name[0]) is not None or len(edges(words)) >= 4 and len(name) <= 5)

        count = collections.Counter(len(edges(line["words"])) for line in self.lines)
        full = {n for n, lines in count.items() if n >= 6 and lines >= 4}
        usual = {n for n, lines in count.items() if n >= 2 and lines >= 4}
        most = {n for n in usual if n >= max(usual) - 1}
        code = re.compile(r"[IVXL]+\.?|\d{1,2}(\.\d{1,2}){1,2}\.?")
        rows = [code.fullmatch(min(line["words"])[2]) is not None for line in self.lines if len(edges(line["words"])) in most]
        coded = len(rows) >= 15 and sum(rows) >= 0.9 * len(rows)

        def numbered(words: list[tuple]) -> bool:
            return code.fullmatch(min(words)[2]) is not None

        def fits(k: int) -> bool:
            """Do lines k and k + 1 lie close together with their figures in columns of their own?"""
            there, mine = (edges(self.lines[i]["words"]) for i in (k, k + 1))
            near = self.lines[k + 1]["y"] - self.lines[k]["y"] <= (10 if coded else 9)
            return bool(there and mine) and near and min(abs(a - b) for a in there for b in mine) > 12

        for k in reversed(range(len(self.lines) - 1)):
            above, here = self.lines[k]["words"], self.lines[k + 1]["words"]
            there, mine = edges(above), edges(here)
            if not fits(k):
                continue
            numbers = sum(1 for *_, text in above if re.fullmatch(r"[IVX]+\.?|\d{1,2}(\.\d{1,2})+\.?", text))
            if len(there) + min(numbers, 1) >= len(above):
                joined = len(there) + len(mine) in full and any(re.search(r"[^\W\d_]{3}", text) for *_, text in here)
            elif len(mine) == len(here):  # "V. Nakden Gerçekleştirilen  -" over the other fifteen figures of the row (VAKBN 2021Q2)
                joined = len(there) + len(mine) in full and numbered(above)
                gaps = [b["y"] - a["y"] for a, b in zip(self.lines[k : k + 2], self.lines[k + 1 : k + 3])]
                if len(there) + len(mine) in usual and gaps[0] < 6.5 and all(g > gaps[0] + 3 for g in gaps[1:]):
                    joined = True  # "Toplam Özkaynak  --" and half a line lower "3.812.162", far from the next row (FIBA)
            else:
                joined = len(there) + len(mine) in usual and goes_on(here)
            if coded and numbered(here) and not numbered(above) and k and numbered(self.lines[k - 1]["words"]) and fits(k - 1):
                if len(edges(self.lines[k - 1]["words"])) + len(there) in usual:
                    continue  # the end of the row above, not the beginning of this one (ATBANK 2026Q3, "16.3")
            if coded and numbered(above) != numbered(here) and not any(low(w[2]) in ("tp", "yp", "toplam") for w in (*above, *here)):
                # where every row has its number, a line without one is the rest of the row beside it: the dashes of
                # the prior period a little lower, alone or beside the end of the name (TSKB, KLNMA, ALNTF)
                note = re.fullmatch(r"\(\d{1,2}\)", next((w[2] for w in sorted(above) if w[1] == min(there)), "")) is not None
                joined = joined or bool({len(there) + len(mine), len(there) + len(mine) - note} & usual)  # "(75)" may be either
            if joined:
                here += above
                del self.lines[k]

    def at(self, k: int, x: float) -> tuple | None:
        """The figure of line k whose right edge is nearest to x."""
        figures = self.lines[k]["figures"]
        return min(figures, key=lambda f: abs(f[1] - x), default=None)


_SAME = (
    (r"\byurt (ici|disi)", r"yurt\1"),
    (r"\btcmb\b|\bmerkez bnk\b", "merkez bankasi"),
    (r"mevduat\w*\s*/\s*katilim fon\w*", "mevduat"),
    (r"\b(katilim|toplanan) fon\w*", "mevduat"),
    (r"\([ivx+\s.…]+\)", " "),  # "(III+IV+…...+X+XI)"
    (r"\bk/z\W?a?\b|\bkar veya zarara\b", "kar zarara"),  # "K/Z'a Yansıtılan FV'larda Net (Artış) Azalış"
    (r"\bfv\b(\W?lar\w*)?", "finansal varlik"),
    (r"\bfy\b(\W?ler\w*)?", "finansal yukumluluk"),
    (r"\bsarta bagli olan\b", " "),  # "Şarta Bağlı Olan ve Olmayan Alacaklar"
    (r"\(sadece karsilik ayir[^)]*\)", ""),  # the form tells the bank which rows to fill in; no bank prints it
)


def _words(text: str) -> frozenset[str]:
    text = low(text)
    for written, meant in _SAME:  # participation banks collect "katılım fonu" where the form says "mevduat"
        text = re.sub(written, meant, text)
    return frozenset(w[:6] for w in re.findall(r"[a-z]{2,}", text))


def _shared(name: frozenset, printed: frozenset, short: frozenset) -> int:
    """Words of a row's name that a line prints; "Tic. Kur." is printed as "Ticari Kuruluşlar"."""
    left = printed - name
    return len(name & printed) + sum(any(y.startswith(x) for y in left) for x in name & short if x not in printed)


def _turn(page, x, y):
    import fitz  # PyMuPDF

    p = fitz.Point(x, y) * page.rotation_matrix
    return p.x, p.y


_BALANCE = re.compile(r"\bdonem (sonu|basi)\w*( bakiye\w*)?\s*$")
_DATED_ROW = re.compile(rf"\d{{1,2}}([./]\d{{1,2}}[./]| ({'|'.join(MON)}) )20\d\d\b(?! tarih)")


def _name_share(page: Page, k: int, label: str) -> float:
    """Share of the row's name printed on line k, or on the lines it runs over to."""
    want = _words(label)
    if not any(len(w) > 2 for w in want):
        return 0.5  # the reader got an outline code only

    if _BALANCE.search(low(label)) and _DATED_ROW.match(low(" ".join(w[2] for w in page.lines[k]["words"]))):
        return 0.8  # "31 Aralık 2025  249  27  397" is the opening balance (ALNTF, ODEA); the order of the rows tells which it is

    def beside(way: int) -> list[int]:
        """The next two lines up or down. A row number alone on its line, between two lines of the name, is none (VAKIFK)."""
        j, found = k + way, []
        while 0 <= j < len(page.lines) and len(found) < 2:
            if page.lines[j]["tokens"] or page.lines[j]["data"]:
                found.append(j)
            j += way
        return found

    up, down = beside(-1), beside(1)
    seen, best = set(), 0.0
    for step, near_by in enumerate(([k], up[:1] + down[:1], up[1:] + down[1:])):
        for j in near_by:
            if j == k or not page.lines[j]["data"]:
                seen |= page.lines[j]["tokens"]
        best = max(best, len(want & seen) / len(want) - 0.05 * step)
    # a narrow column of names breaks one into five or six lines, the figures beside the last of them (ZIRAATK)
    above = list(itertools.takewhile(lambda j: not page.lines[j]["data"], range(k - 1, max(-1, k - 8), -1)))
    if len(above) > 2:
        seen = set(page.lines[k]["tokens"])
        for step, j in enumerate(above, 1):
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
    weights = [int(t.strip("%")) for *_, t in words if re.fullmatch(r"%\d{1,4}|\d{1,4}%", t)]
    if len(weights) >= 4 and weights == sorted(set(weights)):
        return False  # the risk weights over the columns: "%0 %2 %10 %20 %50"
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
_OUTLINE_ROW = re.compile(r"^(\d{1,2}|[IVX]+)[.)](?!\d\d?[.]20)")  # "I. Önceki Dönem Sonu Bakiyesi" is a row, not a heading


def _stands_clear(page: Page, k: int) -> bool:
    """Does white space part the row on line k, with its name, from the rows above and below by far more than its own lines?"""
    for step in (-1, 1):
        ys, j = [page.lines[k]["y"]], k + step
        while 0 <= j < len(page.lines) and len(ys) < 7:
            ys.append(page.lines[j]["y"])
            if page.lines[j]["data"]:
                break
            j += step
        gaps = sorted((abs(b - a) for a, b in zip(ys, ys[1:])), reverse=True)
        if len(gaps) > 1 and gaps[0] < 1.5 * gaps[1]:
            return False
    return True


def _set_apart(page: Page, k: int) -> list[frozenset[str]]:
    """The words of a row as the white space sets it apart: lines of names go with the figures they stand nearer to.

    GARAN 2025Q4 centres the figures beside names of two or three lines; the widest gap
    between two lines of figures is where one row ends and the next one begins. Beside the first
    and the last row a heading or a text may stand as near as a name: there both readings are given.
    """
    words, closed = set(page.lines[k]["tokens"]), set(page.lines[k]["tokens"])
    for step in (-1, 1):
        ys, j = [page.lines[k]["y"]], k + step
        while 0 <= j < len(page.lines) and len(ys) < 7:
            ys.append(page.lines[j]["y"])
            if page.lines[j]["data"]:
                break
            j += step
        gaps = [abs(b - a) for a, b in zip(ys, ys[1:])]
        between = 0 <= j < len(page.lines) and page.lines[j]["data"]
        if between:
            mine = gaps.index(max(gaps))
        else:  # no figures on this side: the heading of the table, or the text under it, stands farther off
            mine = next((n for n, gap in enumerate(gaps) if gap > 1.8 * gaps[0]), len(gaps))
        for n in range(1, mine + 1):
            words |= page.lines[k + step * n]["tokens"]
            closed |= page.lines[k + step * n]["tokens"] if between else set()
    return [frozenset(words), *([frozenset(closed)] if closed and closed != words else [])]


def _rows_agree(page: Page, lines: dict[int, int], names: dict[int, str]) -> dict[int, bool]:
    """Row -> is it printed under its own name? False when the line names another row of the form.

    `lines` holds the printed line of every row. Rows with the same name ("Diğer")
    are told apart by the rows around them. Long names stand over their figures,
    under them or around them, the same way in the whole table: the reading that
    makes the most sense of the names is used, or else a line between two rows
    would speak for both.
    """
    words = {no: _words(name) for no, name in names.items()}
    short = {no: frozenset(re.findall(r"\b([a-z]{2,5})\.", low(name))) for no, name in names.items()}
    out: dict[int, bool] = {}
    ties = []
    ways: list[dict[int, dict[int, float]]] = [{}, {}, {}, {}]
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
        around = [above[0], *(a | b for a in above[1:2] for b in below[1:2])]
        for way, printed in zip(ways, (above, below, around, _set_apart(page, k))):
            way[no] = {
                m: max((2 * _shared(w, t, short[m]) / (len(w) + len(t)) for t in printed if t), default=0.0)
                for m, w in words.items()
                if w
            }
    sense = [sum(max(fit.values(), default=0.0) for fit in way.values()) for way in ways]
    fits = [way for way, s in zip(ways, sense) if s >= max(sense) - 0.02 * len(lines)]
    likely = ways[sense.index(max(sense))]
    for no, k in lines.items():
        fit = {m: max(way[no][m] for way in fits) for m in fits[0][no]}
        own = fit.pop(no, 0.0)
        # "Önceki Dönem" alone on the line above is a row of the form without figures, not the name of this one (KUVEYT)
        heads = {page.lines[j]["tokens"] for j in range(max(0, k - 4), k) if not page.lines[j]["data"]}
        fit = {m: v for m, v in fit.items() if m in lines or words[m] not in heads}
        best = max(fit.values(), default=0.0)
        apart = ways[3][no]  # what white space sets apart is the surest reading where it gives a name in full (GARAN's level table)
        whole = max(apart, key=apart.get, default=None)
        next_best = max((v for m, v in apart.items() if m != whole), default=0.0)
        sure = whole is not None and apart[whole] >= 0.95 and apart[whole] > next_best + 0.15 and _stands_clear(page, k)
        if sure and (whole == no or whole in lines and best >= 0.6 and not words[whole] < words[no]):
            out[no] = whole == no
        elif best >= max(0.6, own + 0.15):
            other = max(fit, key=fit.get)
            # "Gerçek kişi mevduat ve perakende mevduat" and "... dışında kalan teminatsız borçlar", cut short on the page
            begun = words[other] < words[no] and other in lines and likely[other][other] >= best
            named = likely[no][no] >= 0.5 and likely[no][no] > max(v for m, v in likely[no].items() if m != no) + 0.15
            if own >= 0.5 and (begun or named):
                ties.append(no)
            else:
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
    a bank that leaves empty cells blank prints fewer figures than columns, each at the
    edge of one. Rows of another table end the search. `right` holds the right edges of the columns.
    """
    seen = 0
    edges = sorted(right)
    close = max(3.0, min(9.0, min((b - a for a, b in zip(edges, edges[1:])), default=0) / 5))  # figures may stand centred
    for k in range(top - 1, -1, -1):
        line = page.lines[k]
        words = line["words"]
        if _is_row(words):
            hits = sum(any(abs(f[1] - x) < 9 for f in line["figures"]) for x in right)
            blank = len(right) >= 4 and all(any(abs(f[1] - x) < close for x in right) for f in line["figures"])
            most_rows -= 1
            spare = sum(f[1] > min(right) - 30 for f in line["figures"]) > len(right) + 2 and hits < len(right)
            if most_rows < 0 or hits < 0.6 * len(right) and not blank or spare:
                return
            continue
        seen += words[-1][1] > min(right) - 60  # row names printed over several lines do not count
        if seen > 24:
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
            if not found and kind == "period":
                found = _beside_the_columns(_above(page, top, right), mine, min(right), end)
        else:  # a block of one period stands right under its own heading
            found = _marks_agree(_above(page, top, right, 0), kind, mine, end)
            if not found:  # or under rows the reader has no name for; what is above them may be another table's
                found = _marks_agree(_above(page, top, right, _MISSED), kind, mine, end)
                found = found if all(found.values()) or kind == "period" and _without_a_break(page, top, end) else {}
            elif kind == "period" and False in found.values():
                near = [w for w in itertools.islice(_above(page, top, right, 0), 6) if _period_marks(w, end)]
                over = near and near[0][-1][1] > min(right) - 60  # "Önceki Dönem" over the names of the rows heads the block
                if over and any(mine[0][1] in _period_marks(words, end) for words in near):
                    found = {}  # both periods stand over the block, each name on a line of its own (ING ek-38)
        for c, yes in found.items():
            said[c][kind] = yes
    return said


def _without_a_break(page: Page, top: int, end) -> bool:
    """Do the rows over line `top` lead up to a period without a gap or a line of another kind between them?"""
    if _period_marks(page.lines[top]["words"], end):
        return False  # "Önceki Dönem (Net)" with its own figures begins a block of its own (ISCTR)
    k = top - 1
    while k >= 0 and page.lines[k]["data"] and not _period_marks(page.lines[k]["words"], end):
        k -= 1
    if not 0 <= k < top - 1 or not _period_marks(page.lines[k]["words"], end):
        return False
    steps = [b["y"] - a["y"] for a, b in itertools.pairwise(page.lines[k : top + 1])]
    return max(steps) < 1.3 * min(steps)


def _beside_the_columns(lines, mine: list[tuple[int, str]], left: float, end) -> dict[int, bool]:
    """Column -> does it agree with the one period printed over the names of the rows, where the columns name none?

    "Önceki Dönem (31.12.2020)      Tutar   1/1/2014 Öncesi ...": the whole block is of the
    prior period, and the column read as the current one is not (KLNMA and VAKBN 2021Q4).
    """
    lines = list(itertools.islice(lines, 6))
    for n, words in enumerate(lines):
        if not _period_marks(words, end):
            continue
        beside = [w for w in words if w[1] < left - 70]
        alone = all(re.fullmatch(r"\W*|[\d./]+|cari|onceki|donem(i|e ait)?|" + "|".join(MON), low(w[2]).strip("().,:*-–")) for w in beside)
        mark = set(_period_marks(beside, end)) if beside and alone else set()
        if len(mark) != 1 or set(_period_marks(words, end)) != mark or _period_marks(words[len(beside) :], end):
            return {}
        heads = [part for w in lines[n + 1 :] for part in (w, [x for x in w if x[1] >= left - 70]) if part]
        both = next((w for w in heads if len(set(_period_marks(w, end))) > 1), None)
        if both:  # "Cari Dönem" as the first row, under a heading that names both (FIBA 2021Q4, BURGAN)
            return _marks_agree(iter([both]), "period", mine, end)
        return {c: p in mark for c, p in mine}
    return {}


def _names_a_period(words: list[tuple]) -> bool:
    """Does the line say "Cari" or "Önceki", or does it only print a date?"""
    return any(low(w[2]).strip("().,:*") in _KNOWN for w in words)


def _marks_agree(lines, kind: str, mine: list[tuple[int, str]], end) -> dict[int, bool]:
    """Column -> is it what the nearest line with marks calls it?

    Marks are compared in reading order, not by distance: a heading merged over
    three columns stands far from two of them, but its order never lies.
    """
    lines = list(itertools.islice(lines, 60))
    for n, words in enumerate(lines):
        marks = _period_marks(words, end) if kind == "period" else _currency_marks(words)
        if not marks or _OUTLINE_ROW.match(words[0][2]) and len(set(marks)) < 2:
            continue
        if kind == "period" and len(set(marks)) == 1 and not _names_a_period(words) and n + 1 < len(lines):
            over = lines[n + 1]
            note = over[0][2].startswith("(*")  # "(*) Cari dönem içerisinde ... sınıflama bulunmamaktadır" under the table above
            if not note and _names_a_period(over) and len(said := set(_period_marks(over, end))) == 1 and said != set(marks):
                return {}  # "Cari Dönem", and under it the date of the other period: one of the two is a typo (ICBCT 2020Q4)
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


_ONLY_PERIODS = re.compile(r"\W*|[\d./]+|cari|onceki|donem|" + "|".join(MON))


def _is_prose(words: list[tuple]) -> bool:
    gaps = [b[0] - a[1] for a, b in zip(words, words[1:])]
    if len(words) < 8 or max(gaps) >= 9:
        return False
    # "Cari Dönem Önceki Dönem Cari Dönem Önceki Dönem" set close together heads the columns (HSBC, ISCTR)
    return not all(_ONLY_PERIODS.fullmatch(low(w[2]).strip("().,:*-–")) for w in words)


_SPAN = re.compile(r"\d+(-\d+)?$")


def _phrases(words: list[tuple]) -> list[list[tuple]]:
    out: list[list[tuple]] = []
    for n, w in enumerate(words):
        # "1-5 Yıl 5 Yıl ve Üzeri": two columns with hardly a gap between them
        opens = n and _SPAN.match(w[2]) and low(words[n - 1][2]) in ("yil", "ay", "aya", "yila", "uzeri", "kadar")
        if out and w[0] - out[-1][-1][1] < 4.5 and not (opens and len(words) > n + 1 and low(words[n + 1][2])[:2] in ("yi", "ay")):
            out[-1].append(w)
        else:
            out.append([w])
    return out


def _beside_figures(headed: list[list[tuple]], middle: list[float]) -> list[float]:
    """`middle`, moved to where the names stand: figures end at the right edge of a column that has its name centred."""
    off: list[float] = []
    space = min((b - a for a, b in zip(middle, middle[1:])), default=0)
    for words in headed:
        centre = [(p[0][0] + p[-1][1]) / 2 for p in _phrases(words)]
        nearest = [min(middle, key=lambda m: abs(m - x)) for x in centre]
        aside = [x - m for x, m in zip(centre, nearest)]
        if len(centre) >= max(3, 0.6 * len(middle)) and len({*nearest}) == len(centre) and max(aside) - min(aside) < 0.3 * space:
            off += aside
    return [m + sorted(off)[len(off) // 2] for m in middle] if off else middle


def _over_columns(words: list[tuple], middle: list[float], centred: bool = False) -> list[list[int]]:
    """For every word of one heading line, the columns (by position) it stands over.

    As many phrases as columns: one each. Half or a third as many: each is merged
    over as many columns. Otherwise every phrase, or word of a wide phrase, belongs to the
    nearest column.
    """
    n = len(middle)
    space = min((b - a for a, b in zip(middle, middle[1:])), default=60)
    if len(words) == n > 1:  # "(01/01-30/06/2026)(01/04-30/06/2026)": one word a column, all as far beside its middle
        off = [(w[0] + w[1]) / 2 - m for w, m in zip(words, middle)]
        if max(off) - min(off) < 0.2 * space and max(map(abs, off)) < 0.9 * space:  # BURGAN: all half a column to the left
            return [[i] for i in range(n)]
    phrases = _phrases(words)
    aside = 0  # "31 Aralık 2025" before the first column
    while len(phrases) > n and phrases[0][-1][1] < middle[0] - 20:
        aside += len(phrases.pop(0))
    if aside and len(phrases) == n:
        return [[]] * aside + _over_columns(words[aside:], middle, centred)
    phrases = _phrases(words)
    if 1 < len(phrases) <= n and n % len(phrases) == 0:
        size = n // len(phrases)
        groups = [list(range(g * size, (g + 1) * size)) for g in range(len(phrases))]
        centre = [(p[0][0] + p[-1][1]) / 2 for p in phrases]
        aside_of = [x - sum(middle[i] for i in g) / size for x, g in zip(centre, groups)]
        reach = [abs(x) for x in aside_of]
        single = [min(abs(x - m) for m in middle) for x in centre]  # "1 Aya" and "5 yıl ve" over one column each
        # merged headings all start at, or all stand in the middle of, their group; "1 Aya" and "5 yıl ve Dağıtılamayan" do not
        alike = max(aside_of) - min(aside_of) < 0.4 * space
        wide = all(p[-1][1] - p[0][0] >= middle[g[-1]] - middle[g[0]] for p, g in zip(phrases, groups))
        if max(reach) < max(0.75 * space * size, 22) and (size == 1 or alike and (wide or sum(reach) <= 2 * sum(single))):
            return [g for p, g in zip(phrases, groups) for _ in p]
    out = []

    def near(x0: float, x1: float) -> tuple[int, float, float]:
        """The nearest column, how far it is, and how far apart the columns stand there."""
        i = min(range(n), key=lambda i: abs(middle[i] - (x0 + x1) / 2))
        apart = min((b - a for a, b in zip(middle[max(0, i - 1) : i + 1], middle[max(0, i - 1) + 1 : i + 2])), default=60)
        return i, abs(middle[i] - (x0 + x1) / 2), apart

    for p in phrases:
        x0, x1 = p[0][0], p[-1][1]
        others = {near(q[0][0], q[-1][1])[0] for q in phrases if q is not p}
        pair = next(
            (
                [i, i + 1]
                for i, (a, b) in enumerate(zip(middle, middle[1:]))
                if abs((x0 + x1) / 2 - (a + b) / 2) < (0.1 if others & {i, i + 1} else 0.3) * (b - a)
                and 0.8 <= (x1 - x0) / (b - a) <= (2 if centred and 2 * len(phrases) <= n else 1.4)
            ),
            None,
        )
        if pair:  # "önce alacak tutarı" stands over the two columns of its group
            out += [pair] * len(p)
            continue
        i, _, apart = near(x0, x1)
        whole = x1 - x0 <= (1.25 if others & {i - 1, i + 1} else 1) * apart  # the next heading keeps to its column
        for w in p:
            i, off, apart = near(p[0][0], p[-1][1]) if whole else near(w[0], w[1])
            out.append([i] if off < max(0.75 * apart, 22) else [])
    return out


_SAME_HEADING = (  # SKBNK's names for collateral that is, and is not, kept apart
    (r"\bserbest olmayan\b", "ayrilmis"),
    (r"\bserbest\b", "ayrilmamis"),
    *ONE_NAME,
)
_CURRENCIES = {"tp": "tp", "tl": "tp", "yp": "yp", "tp+yp": "tp+yp", "tl+yp": "tp+yp", "%": "%"}


def _facts(text: str, end: tuple[int, int], base: dict | None = None) -> dict:
    """What a column name says, printed or in the form: period, currency, term, weight, and its words."""
    text = re.sub(r"(?<=[^\W\d_])- (?=[^\W\d_])", "", text)  # "Dağıtıla- mayan"
    text = PAST.sub("onceki donem", low(text)) if PAST.search(low(text)) else text
    a = base or attrs(text)
    plain = [low(t).strip("().,:*-–") for t in text.split()]
    money = [_CURRENCIES[t] for t in plain if t in _CURRENCIES] or [a["currency"]]
    coin = re.search(r"\b(euro|avro|eur\b|usd\b|dolar|yen\b)", low(text))  # "ABD Doları %": the rate paid in dollars
    if coin:
        money = [{"euro": "eur", "avro": "eur", "eur": "eur", "yen": "yen"}.get(coin[1], "usd")]
    period = [t for t in plain if t in ("cari", "onceki")]
    plain_text = low(text)
    for written, meant in _SAME_HEADING:
        plain_text = re.sub(written, meant, plain_text)
    said = collections.Counter(w[:9] for w in re.findall(r"[a-z]{2,}", plain_text))
    for w in ("cari", "onceki", "donem", "tp", "yp", "tl"):
        del said[w]
    # "Risk ağırlıklı tutar ve yoğunluğu" over both "Risk ağırlıklı tutar" and "... yoğunluğu": twice said counts
    words = {*said, *(f"{w} 2" for w, n in said.items() if n > 1)}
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
    alike: set[tuple[int, int]] = frozenset(),
    centred: bool = False,
    strange: dict[int, bool] | None = None,
) -> tuple[dict[int, bool], dict[int, int | None]]:
    """Column -> does the page name it? True when no exchange with another column fits the headings as well.

    `middle` is where each column's figures stand (keys below zero: printed columns
    the reader has no name for) and `right` where they end. `columns` holds what the
    form calls each column, `legend` the names of columns headed by a number only,
    `marks` what the order of the headings already settled (`_headings_agree`),
    `alike` the pairs of columns that print the same figures in every row: to
    exchange those changes nothing ("Toplam Özkaynak" with and without minorities),
    `centred` lays the headings where names centred over their columns stand.
    The second answer says which printed column fits a form column clearly better
    than the one the reader took: {form column: key in `middle`}, None when the page
    prints no such column. `strange` is filled with the columns the page names: does
    the name share no word with any column of the form?
    """
    order = sorted(middle, key=middle.get)
    if len(order) < 2:  # the page prints no other column to confuse it with
        return {c: True for c in order if c in columns and False not in marks.get(c, {}).values()}, {}
    texts: dict[int, list[str]] = {c: [] for c in order}
    lines: list[list[str]] = []
    headed: list[list[tuple]] = []
    for words in _above(page, top, right):
        if words[-1][1] < middle[order[0]] - 8:
            inside = [w for w in words if (w[0] + w[1]) / 2 > middle[order[0]] - 30]
        else:
            inside = [w for w in words if w[1] > min(right) - 60 or (w[0] + w[1]) / 2 > middle[order[0]] - 30]
        inside = [w for w in inside if w[2] not in DASHES]
        if not inside:
            continue  # a row's name printed over several lines, the name of a section, or a row of dashes
        if _is_prose(words):
            if words[-1][1] < middle[order[0]] - 8:
                continue  # the long name of the first row, begun on the line above its figures
            break
        lines.append([w[2] for w in inside])
        headed.append(inside)
    again = _repeated(lines)  # the prior period's table prints the same headings under the current one's
    lines, headed = lines[:again], headed[:again]
    stand = [middle[c] for c in order]
    stand = _beside_figures(headed, stand) if centred else stand
    for inside in headed:
        for (_, _, text), over in reversed(list(zip(inside, _over_columns(inside, stand, centred)))):
            for i in over:
                texts[order[i]].insert(0, text)
    numbers = {c: t[-1] for c, t in texts.items() if t and re.fullmatch(r"\d{1,2}", t[-1])}
    if len(numbers) >= 0.6 * len(order) and legend:
        texts |= {c: [legend.get(int(n), "")] for c, n in numbers.items()}
    printed = {c: _facts(" ".join(t), end) for c, t in texts.items()}
    called = {c: " ".join(x.get(k) or "" for k in ("title", "label", "alias")) for c, x in columns.items()}
    form = {c: _facts(called[c], end, x["at"]) for c, x in columns.items() if c in middle}
    for c, f in form.items():  # the prior copy of a table keeps the names of the current one, "Cari Dönem Risk Tutarı"
        f["period"] = (f["period"] and columns[c].get("only")) or f["period"]
    if any(f["span"] for f in form.values()):
        for f in form.values():
            f["span"] = f["span"] or "year"
    for c in form:
        for kind in ("period", "currency"):
            if marks.get(c, {}).get(kind):
                printed[c][kind] = form[c][kind] or printed[c][kind]
    count = collections.Counter(w for f in form.values() for w in f["words"])
    weight, rare = {w: math.log((len(form) + 1) / n) for w, n in count.items()}, math.log(len(form) + 1)

    def fit(c: int, d: int) -> float:
        """How well what is printed over column d suits column c of the form."""
        a, b = form[c], printed[d]
        score = 0.0
        for kind in ("period", "currency", "bucket", "weight", "group", "total", "span"):
            if a[kind] and b[kind]:
                score += 1 if a[kind] == b[kind] else -1
        said = sum(weight.get(w, rare) for w in a["words"])
        return score + (sum(weight.get(w, rare) for w in a["words"] & b["words"]) / said if said else 0)

    if strange is not None:
        for c in form:
            said = {w for w in printed[c]["words"] if w.isalpha() and len(w) > 2}
            own = {w for w in form[c]["words"] if w.isalpha()} - {"cari", "onceki", "donem"}
            if said and own:
                strange[c] = not said & own

    def only(c: int, d: int) -> bool:
        """Is what stands over column c a piece of its own name, and not of the name of d? "Diğer (2)" (ISCTR equity statement)"""
        said = {w for w in printed[c]["words"] if not w.isdigit()}
        return bool(said) and said <= form[c]["words"] and not said <= form[d]["words"]

    def told(c: int, d: int) -> bool:
        """Would the headings notice an exchange of these two? Names printed in full need a smaller difference."""
        gain, own = fit(c, c) + fit(d, d) - fit(c, d) - fit(d, c), min(fit(c, c), fit(d, d))
        return gain >= 0.3 or gain >= 0.15 and own >= 0.95

    out: dict[int, bool] = {}
    for c in form:
        others = [d for d in form if d != c and (c, d) not in alike]
        gains = [fit(c, c) + fit(d, d) - fit(c, d) - fit(d, c) for d in others]
        if len(form) > 1 and all(told(c, d) for d in others) and fit(c, c) > 0.2:
            out[c] = True
        elif gains and min(gains) <= -0.6:
            out[c] = False
    # one column of the form, two on the page: this period and the other one
    if len(form) == 1:
        (c, mine), rest = next(iter(form.items())), [printed[d]["period"] for d in printed if d < 0]
        said = mine["period"] or "cari"
        if printed[c]["period"] and None not in rest and said not in ({*rest} if printed[c]["period"] == said else ()):
            out[c] = printed[c]["period"] == said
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
    # columns between two named ones (or at the end of a table named by half), as many as the form has there
    named = sum(1 for c in form if out.get(c)) >= 0.5 * len(form)
    if named or all(d in form for d in order):
        run: list[int] = []
        for n, c in enumerate([*order, None]):
            if c in form and c not in out:
                run.append(c)
                continue
            before = order[n - len(run) - 1] if n > len(run) else None
            if any(d is not None and d not in form for d in (before, c)):  # a column the form does not have
                run = []
                continue
            lo = by_form.index(before) if before is not None else -1
            hi = by_form.index(c) if c is not None else len(form)
            between = named or before is not None and c is not None
            settled = between and run and out.get(before, True) and out.get(c, True) and by_form[lo + 1 : hi] == run
            if settled and all(
                fit(a, a) + fit(b, b) - fit(a, b) - fit(b, a) > 0.1 or only(a, b) or only(b, a) for a, b in itertools.combinations(run, 2)
            ):
                out |= {a: True for a in run if fit(a, a) >= 0}
                named = named or sum(1 for d in form if out.get(d)) >= 0.5 * len(form)
            run = []
    if order == by_form and len(out) < len(form) and False not in out.values():
        names = [[columns[c].get(k) for c in order] for k in ("label", "alias")]
        if any(_in_one_line(line, called) for line in lines for called in names if all(called)):
            out = {c: True for c in form}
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
    # a column of the form that was not read, printed where nothing was read or where another column was taken from
    absent = {c: _facts(called[c], end, x["at"]) for c, x in columns.items() if c not in middle}
    free = [d for d in printed if (d < 0 or d in moved) and d not in moved.values()]
    taken, form = form, {**form, **absent}
    free += [d for d in taken if d not in moved and d not in moved.values() and printed[d]["words"] and fit(d, d) <= 0.2]
    for d in free:
        best = sorted(((fit(c, d), c) for c in absent), reverse=True)[:2]
        if not best or best[0][0] < 0.6 or len(best) > 1 and best[0][0] - best[1][0] < 0.3:
            continue
        score, c = best[0]
        if form[c]["currency"] != "%" and all(score - fit(c, e) >= 0.3 for e in printed if e != d):
            moved[c] = d
            if d in taken and d not in moved:  # "Piyasa riski", read under a name the page does not print (ANADOLU)
                moved[d] = None
                out[d] = False
    if any(sum(a[1] - b[0] > 3 for a, b in zip(line, line[1:])) > 2 for line in headed):
        return {c: True for c, yes in out.items() if yes}, {}  # words printed over one another name no other column (AKBNK)
    return out, {c: d for c, d in moved.items() if c in taken or d is not None}


def _repeated(lines: list[list[str]]) -> int:
    """How many of the heading lines stand before the same heading comes again further up."""
    for j, line in enumerate(lines):
        i = lines.index(line)
        if i < j and len(line) >= 3 and len({*line}) > 1:
            while i and lines[i - 1] == lines[j - 1]:
                i, j = i - 1, j - 1
            return j
    return len(lines)


def _in_one_line(line: list[str], names: list[str]) -> bool:
    """Does one heading line print the names of all columns, one after the other, in the order of the form?

    "Takipteki Alacak Tutarı 3. Aşama Karşılık Aktiften Silinen Tutar" run together: no word stands over
    its own column, but the order is plain.
    """
    said = [[w[:9] for w in re.findall(r"[a-z]{2,}", low(n))] for n in names]
    if any(not n for n in said) or len({tuple(n) for n in said}) < len(said):
        return False
    here = [w[:9] for t in line for w in re.findall(r"[a-z]{2,}", low(t))]
    at = 0
    for name in said:
        places = [here.index(w, at) for w in name if w in here[at:]]
        if len(places) < max(1, 0.6 * len(name)):
            return False
        at = max(places) + 1
    return True


_LEGEND = re.compile(r"(?<![\d.,/])(\d{1,2})\s*[-.:)=–]?\s*([^\W\d][^\d]{8,140})")


def _legend(*pages: Page) -> dict[int, str]:
    """Names of numbered columns printed under the table: "1- Merkezi yönetimlerden alacaklar"."""
    out: dict[int, str] = {}
    for page in pages:
        text = " ".join(w[2] for line in page.lines if not _is_row(line["words"]) for w in line["words"])
        for n, name in _LEGEND.findall(text):
            if "alacak" in low(name) or "yatirim" in low(name) or "kiymet" in low(name):
                out.setdefault(int(n), name)
    if out and min(out) > len(out):  # the prior period's list counts on, "18- Merkezi yönetimlerden" for column 1 (ING)
        out = {n - min(out) + 1: name for n, name in out.items()}
    return out if len(out) >= 5 else {}


def _currency_marks(words: list[tuple]) -> list[str]:
    found = [low(text).strip("().,:*") for *_, text in words]
    return ["yp" if t == "yp" else "tp" for t in found if t in ("tp", "tl", "yp")]


# the title over every page; "30 Haziran 2024 hesap dönemine ait konsolide finansal rapor" (SKBNK), "31 Aralık 2020 tarihli konsolide
# olmayan finansal rapor" (ISCTR: the prior period's table over three pages has its heading on the first)
_WHOLE_REPORT = re.compile(
    r"sona eren|tarihi(nde|yle| itib)|itibariyla|itibariyle|hesap donemine ait (konsolide|finansal)|tarihli (konsolide )?(olmayan )?finansal rapor"
)


def _period_marks(words: list[tuple], end: tuple[int, int]) -> list[str]:
    """'cari' and 'onceki' as one line names them from left to right, by word or by date."""
    line = [low(text).strip("().,:*") for *_, text in words]
    text = " ".join(line)
    marks = [t for t, after in zip(line, [*line[1:], ""]) if t in _KNOWN and not after.startswith(("hesap", "hesab"))]
    years = {int(when[3]) for when in DATE.findall(text) if int(when[0]) > 1}
    if marks == ["cari"] and years == {end[0] - 1} and (len(line) < 9 or re.search(r"cari donem\W*\d{1,2}\W\w+\W20\d\d", text)):
        return []  # ODEA 2025Q4 over the prior period's table: "Cari Dönem - 31 Aralık 2024". The name or the year is a slip
    if marks and not (marks == ["cari"] and len({when[1:] for when in DATE.findall(text) if int(when[0]) > 1}) > 1):
        return marks  # ICBCT: "Cari Dönem" over the row names, "31 Mart 2024" and "31 Aralık 2023" over the columns
    marks = []
    for n, t in enumerate(line):  # "Geçmiş Dönem", not "Denetimden Geçmiş" or "Geçmiş Dönem Kârı"
        if t == "gecmis" and PAST.search(" ".join(line[max(0, n - 1) : n + 4])):
            marks.append("onceki")
    if marks or _WHOLE_REPORT.search(text):
        return marks
    dated = [
        (int(year), MON.index(name) + 1 if name else int(month))
        for day, month, name, year in DATE.findall(text)
        if int(day) > 1  # "1 Ocak - 31 Aralık 2025": the period is named by its end
    ]
    newest = end
    if not dated and len(line) > 1 and all(re.fullmatch(r"20\d\d", t) or t in MON for t in line):
        dated = [(int(t), 12) for t in line if t not in MON]  # "31 Aralık 31 Aralık" stands on the line above
        newest = (end[0], 12)
    opened = [(int(year), 1) for day, month, name, year in DATE.findall(text) if day in ("1", "01") and month in ("1", "01")]
    if not dated and len(set(opened)) == 2:
        dated = opened  # "Dönem başındaki nakit": 01.01.2025, 01.01.2024
    if len(set(dated)) > 1:
        newest = min(newest, max(dated))  # opening balances carry older dates
    elif dated and dated[0] < newest and dated[0][0] == end[0]:
        return []  # a date within the year is neither this period nor the prior one: "30/06/2020" in the third quarter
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
    the columns that stand under another heading: {(page, period, columns read): (columns, edges, lines)},
    and the figures in columns the form does not have: {("beside", page, row, column): figure}.
    """
    out: dict[tuple, tuple] = {}
    read = {c for _, c in result["cells"]}
    for columns in _stacked(result["source"]):
        part = {k: {key: v for key, v in result[k].items() if key[1] in columns} for k in ("cells", "source")}
        out |= _check_block(pages, table, {**result, **part}, end, better, read - columns)
    return out


def _stacked(source: dict[tuple, tuple]) -> list[set[int]]:
    """The columns, apart where the page prints one half of them under the other (current period, then prior)."""
    rows: dict = collections.defaultdict(dict)
    for (no, c), (page, line, *_) in source.items():
        rows[no, page][c] = line
    together: collections.Counter = collections.Counter()
    for row in rows.values():
        for c, d in itertools.combinations(sorted(row), 2):
            together[c, d] += 1 if row[c] == row[d] else -1
    every = {c for _, c in source}
    if min(together.values(), default=0) >= 0:
        return [every]
    parts: list[set[int]] = []
    for c in sorted(every):
        mine = [p for p in parts if any(together[min(c, d), max(c, d)] > 0 for d in p)]
        parts = [p for p in parts if p not in mine] + [set().union({c}, *mine)]
    return parts


def _check_block(pages, table: dict, result: dict, end, better: dict | None, elsewhere: set[int]) -> dict[tuple, tuple]:
    """`print_check` for columns printed side by side; `elsewhere` holds the ones read from another block."""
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
                if v:  # the same figures may stand in two tables with opposite signs
                    votes.update({k: 1.0 if P.at(k, x)[3] == (v < 0) else 0.9 for k, x in P.where.get(round(abs(v), 6), ())})
            scored = []
            for k, line in enumerate(P.lines):
                if line["data"] and (not any(rows[page, no].values()) or votes[k]):
                    name = _name_share(P, k, labels.get(no, ""))
                    if name >= 0.5:
                        scored.append((2 * votes[k] + name, k))
            asked = sum(1 for v in rows[page, no].values() if v)  # small figures recur: a line that prints them all goes first
            whole = [(score, k) for score, k in scored if asked and votes[k] >= 0.9 * asked]
            options.append(sorted(whole or scored, reverse=True)[:12])
        chosen = _in_order(options)
        firm = [n for n, no in enumerate(order) if chosen[n] is not None and any(rows[page, no].values())]
        if len(firm) > 2 and (k := chosen[firm[0]]) is not None:  # "-  3  -  3" stands in the current and in the prior table: the
            score = max(x for x, line in options[firm[0]] if line == k)  # one next to the rows that follow is meant (KUVEYT)
            chosen[firm[0]] = max(line for x, line in options[firm[0]] if x >= score - 0.5 and k <= line < chosen[firm[1]])
            before, k = chosen[firm[-2]], chosen[firm[-1]]  # and the closing balance, printed again as the opening one below (TEB)
            score = max(x for x, line in options[firm[-1]] if line == k)
            chosen[firm[-1]] = min(line for x, line in options[firm[-1]] if x >= score and before < line <= k)
        voted |= {(page, order[n]) for n in firm}
        for n in range(firm[0] - 1, -1, -1) if firm else ():  # rows of dashes stand next to their table
            below = next(k for k in chosen[n + 1 :] if k is not None)
            chosen[n] = max((k for _, k in options[n] if k < below), default=None)
        for n in range(firm[-1] + 1, len(order)) if firm else ():
            above = next(k for k in reversed(chosen[:n]) if k is not None)
            chosen[n] = min((k for _, k in options[n] if k > above), default=None)
        for n, no in enumerate(order):  # a bank may print a row in another place than the form does
            whole = 1.8 * sum(1 for v in rows[page, no].values() if v)
            if chosen[n] is None and whole:
                chosen[n] = next((k for score, k in options[n] if score >= whole and k not in chosen), None)
                voted |= {(page, no)} if chosen[n] is not None else set()
        for n, k in enumerate(chosen):  # the same figures with the other signs in the table above, where the bank has its rows in
            others = [j for m, j in enumerate(chosen) if m != n and j is not None]  # another order than the form (ATBANK, a dearer lira)
            score, best = options[n][0] if options[n] else (0, None)
            if k is not None and others and best not in chosen and min(others) - 2 <= best <= max(others) + 2:
                if not min(others) <= k <= max(others) and score > max(x for x, j in options[n] if j == k) + 0.25:
                    chosen[n] = best
        lines |= {(page, no): k for no, k in zip(order, chosen) if k is not None}
    # 2. where each column stands: the right edge of its figures. A page that prints the prior period under
    # the current one may set its columns a little aside (DENIZ 2023Q4): each block `q` has its own places
    block = dict(zip(form, table["row_periods"]))
    edges, middles = collections.defaultdict(list), collections.defaultdict(list)
    equal: list = []  # (block, column, right edge, middle) of figures a row prints more than once: "-   9   9"
    twice: set = set()  # a figure printed once cannot stand in two columns
    for (page, no), k in lines.items():
        P, q = pages(page), (page, block[no])
        for c, v in rows[page, no].items():
            right = [x for j, x in P.where.get(round(abs(v), 6), ()) if j == k] if v else []
            if len(right) > 1:  # "(198.905)  198.905", a rise and a fall side by side: the sign tells which (BURGAN)
                right = [x for x in right if P.at(k, x)[3] == (v < 0)] or right
            if right and list(rows[page, no].values()).count(v) > len(right):
                twice.add((no, c))
            if len(right) == 1:
                edges[q, c].append(right[0])
                middles[q, c].append(sum(P.at(k, right[0])[:2]) / 2)
            elif right:
                same = [d for d in table["cols"] if rows[page, no].get(d) == v]
                if len(same) == len(right):
                    x = sorted(right)[same.index(c)]
                    equal.append((q, c, x, sum(P.at(k, x)[:2]) / 2))
    unseen = {(q, c) for q, c, _, _ in equal} - edges.keys()
    for q, c, x, middle in equal:
        if (q, c) in unseen:
            edges[q, c].append(x)
            middles[q, c].append(middle)
    band = {key: sorted(v)[len(v) // 2] for key, v in edges.items()}
    # a column of nothing but dashes stands between the ones found on both sides of it
    dashes, loose = collections.defaultdict(list), collections.defaultdict(list)
    empty: set = set()  # the bank prints more columns here than the form has, and a dash in every one of them (PASHA, %25 and %250)
    for (page, no), k in lines.items():
        q = page, block[no]
        cols = [c for c in table["cols"] if c in rows[page, no]]
        found = iter(sorted((c for c in cols if (q, c) in band), key=lambda c: band[q, c]))
        cols = [next(found) if (q, c) in band else c for c in cols]  # the page may print two columns the other way round
        right = {f[1]: f[2] for f in pages(page).lines[k]["figures"]}
        left, waiting = -1.0, []
        for c in [*cols, None]:  # as many figures between two known columns as the form has there: one each
            if c is not None and (q, c) not in band:
                waiting.append(c)
                continue
            x = band[q, c] if c is not None else 1e9
            between = [y for y in right if left + 8 <= y <= x - 8]
            if left > 0 and len(between) > len(waiting) and all(right[y] == {0.0} for y in between):
                empty |= {(page, no, w) for w in waiting}
            seats = dashes
            if left < 0 and len(between) > len(waiting):  # an outline number may stand before the first column
                seats = dashes if len(between) == len(waiting) + 1 else loose  # more: a dash may have been left out
                between = between[-len(waiting) :]
            if len(between) == len(waiting):
                for w, y in zip(waiting, between):
                    seats[q, w].append(y)
            left, waiting = x, []
    band |= {key: sorted(v)[len(v) // 2] for key, v in {**loose, **dashes}.items()}
    for (page, period), c in list(band):  # where one block leaves a column out, the other one on the page shows its place
        for other in {block[no] for p, no in rows if p == page} - {period}:
            band.setdefault(((page, other), c), band[(page, period), c])
            if ((page, period), c) in middles and ((page, other), c) not in middles:
                middles[(page, other), c] = middles[(page, period), c]
    if better is not None:
        better.update({("stands", q[0], c, 0): x for (q, c), x in sorted(band.items(), key=lambda b: b[0][0][1] or "", reverse=True)})
    # 3. every cell against the figure printed on its line in its column
    ok: dict = {}
    called: dict = {}
    dated: dict = {}
    heads: dict = {}
    for (page, no), values in rows.items():
        P = pages(page)
        mine = {c: x for (q, c), x in band.items() if q == (page, block[no])}
        here = {c: mine[c] for c in values if c in mine}
        line = lines.get((page, no))
        for c, v in values.items():
            ok[no, c] = line is not None and (c in here and _cell_agrees(P, line, here, c, v) or not v and (page, no, c) in empty)
        if better is not None and line is not None and not all(ok[no, c] for c, v in values.items() if v):
            spare = _unread(P, [k for (p, _), k in lines.items() if p == page], mine, 0)
            place = _printed_in(P, line, values, {**mine, **spare})
            if place:
                better[page, no] = place
    ok |= dict.fromkeys(twice, False)
    if better is not None:
        _own_columns(pages, lines, band, block, better)
        _in_full(pages, form, rows, lines, band, block, ok, better)
    # 4. a heading that names another period or currency
    for page, period in {(page, block[no]) for page, no in voted}:
        P, first = pages(page), min(lines[p, no] for p, no in voted if p == page and block[no] == period)
        begun = _words(next(t for no, t in table["rows"] if lines.get((page, no)) == first and (page, no) in voted))
        plain = _words("Cari Önceki Dönem")
        here = {c: x for (q, c), x in band.items() if q == (page, period)}
        while first and (name := _words(" ".join(w[2] for w in P.lines[first - 1]["words"]))) - plain and (
            name <= begun
            or (begun <= name and begun - plain and not P.lines[first - 1]["data"])
            and P.lines[first - 1]["words"][-1][1] < min(here.values()) - 30  # and not "A. Bilanço dışı   TP   YP   Toplam" (YKBNK)
        ):
            first -= 1  # "Önceki Dönem Sonu", then "I. Bakiyesi" with the figures: the row's own name heads nothing
        one = table["period"] if "twin" in table else None  # the whole table is of one period
        columns = {
            c["no"]: {**c, "period": c.get("period") or period or table.get("period"), "at": table["at"][c["no"]], "only": one}
            for c in table["columns"]
        }
        marks = _headings_agree(P, first, here, columns, end)
        middle = {c: sorted(v)[len(v) // 2] for (q, c), v in middles.items() if q == (page, period)}
        half = {c: here[c] - m for c, m in middle.items() if c in here}
        usual = sorted(half.values())[len(half) // 2] if half else 0
        middle |= {c: x - usual for c, x in here.items() if c not in middle}
        middle |= _unread(P, [lines[p, no] for p, no in voted if p == page and block[no] == period], here, usual)
        legend = (_legend(P) or _legend(pages(page + 1)) or _legend(pages(max(1, page - 1)))) if len(columns) > 12 else {}
        mine = {no: v for (p, no), v in rows.items() if p == page and block[no] == period}
        alike = {
            (c, d) for c in here for d in here if c != d and all(v.get(c) == v.get(d) for v in mine.values() if c in v or d in v)
        }
        known = {c: x for c, x in columns.items() if c not in elsewhere}
        asked = (P, first, middle, list(here.values()), known, legend, marks, end, alike)
        strange: dict = {}
        names, moved = _columns_agree(*asked, strange=strange)
        if better is not None:
            better.update({("strange", page, period, c): v for c, v in strange.items()})
        if not moved and sum(names.values()) < sum(c in known for c in middle):
            again, gone = _columns_agree(*asked, centred=True)  # names centred over right-aligned figures stand aside (GARAN)
            names = again if not gone and False not in again.values() and sum(again.values()) > sum(names.values()) else names
        needed = [c["no"] for c in table["columns"] if c["no"] in here or not c.get("optional")]
        if len(needed) >= 12 and sorted(here, key=here.get) == needed and False not in names.values() and sum(names.values()) >= 3:
            names = dict.fromkeys(needed, True)  # every column of a wide form, in its order: the rest of a broken heading (AKBNK 2026)
        if moved and better is not None:
            edge = {c: here.get(c, m + usual) for c, m in middle.items()}
            at = {no: k for (p, no), k in lines.items() if p == page and block[no] == period}
            better[page, period, frozenset(c for _, c in cells)] = (moved, edge, at)
        heads[page, period] = (names, here, bool(moved) or any(False in m.values() for m in marks.values()))
        for no, c in ok:
            if block[no] != period or source[no, c][0] != page or c not in marks:
                continue
            if False in marks[c].values():
                ok[no, c] = False
            if "period" in marks[c]:
                dated[no, c] = marks[c]["period"]
    for key in sorted(heads, key=lambda h: h[0]):  # page by page: a table may run over three of them (VAKIFK own funds)
        names = _carried(key, heads)
        heads[key] = (names, *heads[key][1:])
        called |= {(no, c): names[c] for no, c in ok if (source[no, c][0], block[no]) == key and c in names}
    rows_named: dict = {}
    # a row known by another name ("Katılım fonu" for deposits) is looked up under the name this bank prints
    known = {no: labels[no] if is_other_name(table["id"], t, labels.get(no, "")) else t for no, t in table["rows"]}
    for page, period in {(p, block[no]) for p, no in lines}:
        mine = {no: k for (p, no), k in lines.items() if p == page and block[no] == period}
        rows_named |= _rows_agree(pages(page), mine, {no: t for no, t in known.items() if block[no] == period})
    if better is not None:
        better.update({("named", page, no, 0): k for (page, no), k in lines.items() if rows_named.get(no) is False})
    return {(no, c): (yes, called.get((no, c)), rows_named.get(no), dated.get((no, c))) for (no, c), yes in ok.items()}


def _carried(key: tuple, heads: dict) -> dict[int, bool]:
    """What the headings call the columns of one block, with the names of the block it goes on from.

    A table that runs over to the next page, or prints the prior period under the
    current one, prints its headings once. Columns that stand as far apart as in
    the headed block are the same columns.
    """
    names, here, doubt = heads[key]
    if doubt or not here or False in names.values() or all(names.get(c) for c in here):
        return names
    alone = len(here) == 1  # each period in a table of its own: one column, at the same place on the page before
    for other, (called, there, doubt) in sorted(heads.items(), key=lambda h: (h[0][0] != key[0], -h[0][0])):
        both = [c for c in here if called.get(c) and c in there]
        if other == key or doubt or other[0] > key[0] or len(both) < (1 if alone else 2) or len(both) < 0.6 * len(here):
            continue
        shift = sorted(here[c] - there[c] for c in both)
        if alone and (other[0] != key[0] - 1 or abs(shift[0]) >= 8):
            continue
        same = shift[-1] - shift[0] < 8 and (other[0] != key[0] or abs(shift[0]) < 8)
        # the next page may set the same columns a little closer, the second block of a page a little aside (AKTIF)
        apart = min((b - a for a, b in itertools.pairwise(sorted(there.values()))), default=0)
        near = other[0] == key[0] - 1 and shift[-1] - shift[0] < 30 or other[0] == key[0] and max(map(abs, shift)) < 0.4 * apart
        whole = near and set(here) == set(there) == set(both)
        if same or whole and sorted(here, key=here.get) == sorted(there, key=there.get):
            return {**{c: True for c in both}, **names}
    return names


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


def right_rows(pages, table: dict, result: dict, end: tuple[int, int]) -> dict | None:
    """The table with figures taken from a row that prints none to its empty neighbour, whose name stands beside them.

    KUVEYT's net stable funding prints no figure after "10 Birbirlerine bağlı varlıklara eşdeğer
    yükümlülükler"; the ones of "11 Diğer yükümlülükler", set a little higher than that name, went there.
    """
    moves: dict = {}
    before = print_check(pages, table, result, end, moves)
    form = [no for no, _ in table["rows"]]
    names, block = dict(table["rows"]), dict(zip(form, table["row_periods"]))
    empty = set(form) - {no for (no, _), v in result["cells"].items() if v is not None}
    goes: dict = {}
    for key, k in moves.items():
        if key[0] != "named":
            continue
        page, no = key[1:3]
        at = form.index(no)
        near_by = [m for m in form[max(0, at - 2) : at + 3] if m in empty and block[m] == block[no]]
        said = [m for m in near_by if len(_words(names[m])) > 1 and _words(names[m]) <= pages(page).lines[k]["tokens"]]
        if len(said) == 1 and not _words(names[no]) <= pages(page).lines[k]["tokens"]:
            goes[no] = said[0]
    if not goes or len(set(goes.values())) < len(goes):
        return None
    new = {
        **result,
        **{part: {(goes.get(no, no), c): v for (no, c), v in result[part].items()} for part in ("cells", "source")},
        "labels": {**{no: t for no, t in result["labels"].items() if no not in goes}, **{m: names[m] for m in goes.values()}},
    }
    after = print_check(pages, table, new, end)
    fine = all(z[0] and z[1] is not False and z[2] for (no, c), z in after.items() if no in goes.values() and new["cells"][no, c])
    kept = all(after.get(k, z)[:3] == z[:3] for k, z in before.items() if k[0] not in goes)
    return new if fine and kept else None


def right_cells(pages, table: dict, result: dict, end: tuple[int, int]) -> dict | None:
    """The table with the rows put right whose figures the page prints in other columns than the rest of the table.

    A row with an empty first cell, or a second block of rows, may have been read
    against other columns. A figure that stands in a column the form does not have is taken out.
    """
    moves: dict = {}
    before = print_check(pages, table, result, end, moves)
    rows = {no: place for (_, no, *rest), place in moves.items() if not rest}
    if not rows:
        return None
    cells = {(no, c): v for (no, c), v in result["cells"].items() if no not in rows}
    source = {(no, c): v for (no, c), v in result["source"].items() if no not in rows}
    for (no, c), v in result["cells"].items():
        d = rows[no].get(c) if no in rows and v else None
        if d is not None and d > 0:
            cells[no, d], source[no, d] = v, result["source"][no, c]
    if not cells:
        return None
    new = {**result, "cells": cells, "source": source}
    after = print_check(pages, table, new, end)
    fine = all(yes and named is not False for (no, _), (yes, named, *_) in after.items() if no in rows)
    kept = all(after.get(k, z)[:2] == z[:2] for k, z in before.items() if k[0] not in rows)
    return new if fine and kept else None


def right_period(pages, T: list[dict], i: int, results: dict[int, dict], end: tuple[int, int]) -> int | None:
    """Move a table to the other period when every heading over it says so and nothing was read there.

    The other period is the twin of the table ("ek-4-onceki"), or the other block of
    rows of one that prints both periods one under the other. Returns the table's new place.
    """
    table, r = T[i], results[i]
    printed = print_check(pages, table, r, end)
    said = [z[3] for k, z in printed.items() if r["cells"][k]]
    if not said or any(yes is not False for yes in said):
        return None
    twin = next((j for j, B in enumerate(T) if B.get("twin") == i), table.get("twin"))
    blocks = {p: [no for (no, _), q in zip(table["rows"], table["row_periods"]) if q == p] for p in ("cari", "onceki")}
    goes = {}
    if twin is not None:
        if any(results.get(twin, {}).get("cells", {}).values()) or len(T[twin]["rows"]) != len(table["rows"]):
            return None
        goes = {a: b for (a, _), (b, _) in zip(table["rows"], T[twin]["rows"])}  # the forms number the prior rows anew
    elif blocks["cari"] and blocks["onceki"]:
        named = {p: {re.sub(r"\b(cari|onceki)\b", "", low(dict(table["rows"])[no])): no for no in nos} for p, nos in blocks.items()}
        both = [(named["cari"][t], named["onceki"][t]) for t in named["cari"].keys() & named["onceki"].keys()]
        goes = dict(both) | {b: a for a, b in both}
        mine = {no for no, _ in r["cells"]}
        if not mine <= set(goes) or mine & {goes[no] for no in mine}:
            return None
    else:
        return None
    new = {
        **r,
        **{k: {(goes.get(no, no), c): v for (no, c), v in r[k].items()} for k in ("cells", "source")},
        "labels": {goes.get(no, no): t for no, t in r["labels"].items()},
    }
    to = i if twin is None else twin
    checked = [yes for k, (yes, *_) in print_check(pages, T[to], new, end).items() if new["cells"][k]]
    if sum(checked) < 0.9 * len(checked):  # a column of dashes has no place of its own to check
        return None
    if to != i:
        results[i] = {**r, "cells": {}, "source": {}, "labels": {}, "extra": []}
    results[to] = new
    return to


def right_block(pages, table: dict, result: dict, end: tuple[int, int]) -> dict | None:
    """The table with one period's rows moved to the columns under which they stand in the other period's rows above.

    The headings are printed once, over the first block. HALKB leaves out the empty
    columns of the form, and its second block, read without headings, was one column off.
    """
    block = dict(zip([no for no, _ in table["rows"]], table["row_periods"]))
    sides = {}
    for period in ("cari", "onceki"):
        part = {k: {key: v for key, v in result[k].items() if block[key[0]] == period} for k in ("cells", "source")}
        if not any(part["cells"].values()):
            return None
        seen: dict = {}
        answers = print_check(pages, table, {**result, **part}, end, seen)
        stands = {key[1:3]: x for key, x in seen.items() if key[0] == "stands"}
        sides[period] = part, stands, [a for k, a in answers.items() if part["cells"][k]]
    named = {p: sum(bool(a[0] and a[1]) for a in answers) / len(answers) for p, (_, _, answers) in sides.items()}
    sure, other = sorted(named, key=named.get, reverse=True)
    if named[sure] < 0.9 or named[other] >= 0.9:
        return None
    (_, there, _), (part, here, _) = sides[sure], sides[other]
    goes = {}
    for (page, c), x in here.items():
        near_by = [d for (p, d), y in there.items() if p == page and abs(x - y) < 4]
        if not near_by and (page, c) not in there:
            near_by = [c]  # a column the first block was read without
        if len(near_by) > 1 or goes.get(c, near_by) != near_by:
            return None
        goes[c] = near_by
    if all(d == [c] for c, d in goes.items() if d) or any(v and not goes.get(c) for (_, c), v in part["cells"].items()):
        return None
    new = {k: {key: v for key, v in result[k].items() if block[key[0]] != other} for k in ("cells", "source")}
    for (no, c), v in part["cells"].items():
        if goes.get(c):
            new["cells"][no, goes[c][0]], new["source"][no, goes[c][0]] = v, part["source"][no, c]
    after = print_check(pages, table, {**result, **new}, end)
    fine = all(yes and called is not False for k, (yes, called, *_) in after.items() if new["cells"][k] and block[k[0]] == other)
    return {**result, **new} if fine else None


def right_twin(pages, T: list[dict], i: int, results: dict[int, dict], end: tuple[int, int]) -> dict | None:
    """Table `i` with its figures under the columns where its twin, the other period's table, has them.

    Both are printed with the same columns, one under the other. Over the second one the
    headings often run together: VAKBN 2020Q4 had "Toplam risk tutarı" read as a risk weight.
    """
    j = next((j for j, B in enumerate(T) if B.get("twin") == i), T[i].get("twin"))
    if j is None or not results.get(j, {}).get("cells") or len(T[i]["columns"]) != len(T[j]["columns"]):
        return None
    sides = []
    for k in (i, j):
        seen: dict = {}
        answers = print_check(pages, T[k], results[k], end, seen)
        figures = [a for key, a in answers.items() if results[k]["cells"][key]]
        stands = {key[1:3]: x for key, x in seen.items() if key[0] == "stands"}
        sides.append((stands, sum(bool(a[0] and a[1]) for a in figures) / max(1, len(figures))))
    (here, mine), (there, sure) = sides
    if sure < 0.9 or mine >= 0.9:
        return None
    same = {d["no"]: c["no"] for c, d in zip(T[i]["columns"], T[j]["columns"])}
    places = {same[d]: x for (_, d), x in sorted(there.items()) if d in same}
    goes, filled = {}, {c for (no, c), v in results[i]["cells"].items() if v}
    for (_, c), x in here.items():
        near_by = [d for d, y in places.items() if abs(x - y) < 4]
        if len(near_by) != 1 and c in filled or goes.get(c, near_by) != near_by:
            return None
        goes[c] = near_by
    if all(d == [c] for c, d in goes.items() if d):
        return None
    new: dict = {"cells": {}, "source": {}}
    for (no, c), v in results[i]["cells"].items():
        if goes.get(c):
            new["cells"][no, goes[c][0]], new["source"][no, goes[c][0]] = v, results[i]["source"][no, c]
    after = print_check(pages, T[i], {**results[i], **new}, end)
    fine = all(yes and called is not False for k, (yes, called, *_) in after.items() if new["cells"][k])
    return {**results[i], **new} if fine else None


def _same_columns(table: dict, cells: dict) -> set[tuple[int, int]]:
    """Pairs of columns that hold the same figures in every row, two different ones at least."""
    column = {c: {no: v for (no, d), v in cells.items() if d == c and v} for c in table["cols"]}
    return {(c, d) for c, d in itertools.combinations(table["cols"], 2) if column[c] == column[d] and len(set(column[c].values())) > 1}


def right_columns(pages, table: dict, result: dict, end: tuple[int, int], unsure: bool = False) -> dict | None:
    """The table with its columns put under the headings the page prints, if that settles every doubt about them.

    `unsure`: the reader could not confirm the headings either, so silence about a column is a doubt
    (ANADOLU prints no column for securitisations; market risk was read there).
    """
    moves: dict = {}
    before = print_check(pages, table, result, end, moves)
    moves = {k: v for k, v in moves.items() if len(k) == 3}
    unsure = unsure and any(not named for k, (_, named, *_) in before.items() if result["cells"][k])
    if not unsure and not any(named is False for _, named, *_ in before.values()):  # without a doubt nothing is taken out, only added
        moves = {k: v for k, v in moves.items() if None not in v[0].values()}
    if not moves:
        return None
    block = dict(zip([no for no, _ in table["rows"]], table["row_periods"]))
    cells, source = dict(result["cells"]), dict(result["source"])
    for (page, period, part), (moved, edge, lines) in moves.items():
        mine = [k for k in result["cells"] if k[1] in part and block[k[0]] == period and result["source"][k][0] == page]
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
                    if found and found[2] and abs(found[1] - edge[d]) < 6:
                        low_, high = min(found[2]), max(found[2])  # "3,41" is no grouping of 341, "1.234" is one of 1234
                        cells[no, c] = (low_ if low_ and high / low_ < 999 else high) * (-1 if found[3] else 1)
                        source[no, c] = (page, *result["source"][next(k for k in mine if k[0] == no)][1:])
    new = {**result, "cells": cells, "source": source}
    left = collections.defaultdict(collections.Counter)  # the figures of each row in their new places
    for (no, _), v in cells.items():
        left[no][v] += 1
    for c in {c for moved, *_ in moves.values() for c, d in moved.items() if d is not None}:
        had = [(no, v) for (no, d), v in result["cells"].items() if d == c and v and before[no, d][1] is not False]
        if had and not any(v for (_, d), v in cells.items() if d == c) and not all(left[no][v] for no, v in had):
            return None  # figures under a heading nobody doubts would give way to dashes
    if _same_columns(table, cells) - _same_columns(table, result["cells"]):
        return None  # one printed column cannot be two of the form (BURGAN: equity of both periods, four columns to a period)
    after = print_check(pages, table, new, end)
    # a column of nothing but dashes has no place of its own to check
    wrong = sum(1 for k, (yes, named, *_) in after.items() if cells[k] and (named is False or not yes))
    settled = not any(named is False for _, named, *_ in after.values())
    # silence settles nothing: every column that was moved must be named by the page in its new place
    put = {c for moved, *_ in moves.values() for c, d in moved.items() if d is not None}
    settled = settled and all(named for (no, c), (_, named, *_) in after.items() if c in put and cells[no, c])
    return new if settled and wrong <= sum(1 for k, (yes, *_) in before.items() if result["cells"][k] and not yes) else None


def _unread(P: Page, lines: list[int], band: dict[int, float], half: float) -> dict[int, float]:
    """Printed columns the reader has no name for (keys below zero): their headings must not go to a neighbour."""
    seen: list[list[float]] = []
    for k in lines if band else ():
        for _, x, *_ in P.lines[k]["figures"]:
            if all(abs(x - y) >= 9 for y in band.values()) and min(band.values()) - 110 < x:
                near_by = next((g for g in seen if abs(g[0] - x) < 9), None)
                near_by.append(x) if near_by else seen.append([x])
    return {-n: g[0] - half for n, g in enumerate(seen, 1) if len(g) >= 0.5 * len(lines)}


def _own_columns(pages, lines: dict, band: dict, block: dict, better: dict) -> None:
    """Collect what each row prints in columns the form does not have: {("beside", page, row, column): figure}."""
    for q in {q for q, _ in band}:
        page = q[0]
        P, here = pages(page), {c: x for (p, c), x in band.items() if p == q}
        mine = {no: k for (p, no), k in lines.items() if (p, block[no]) == q}
        for d, x in _unread(P, list(mine.values()), here, 0).items():
            for no, k in mine.items():
                found = P.at(k, x)
                if found and abs(found[1] - x) < 6 and found[2]:
                    v = max(found[2])  # "444.884" is an amount here
                    better["beside", page, no, d] = -v if found[3] else v


def _in_full(pages, form: list[int], rows: dict, lines: dict, band: dict, block: dict, ok: dict, better: dict) -> None:
    """Note the columns and rows that were read whole: {("full", "down" | "across", row, column): True}.

    Every figure the page prints in the column, from the first row of the block to the last,
    stands in a cell, and every cell agrees with the page. A sum that fails there fails on the
    page itself: ICBCT 2025Q4 prints an interest-rate table that is 1,607,825 out.
    """

    def owned(q: tuple, k: int, mine: dict, c: int, found: tuple) -> bool:
        return any(round(abs(rows[q[0], no].get(c) or 0), 6) in found[2] for no, j in mine.items() if abs(j - k) <= 1)

    full: dict[int, bool] = {}
    for q in {(p, block[no]) for p, no in lines}:
        P, mine = pages(q[0]), {no: k for (p, no), k in lines.items() if (p, block[no]) == q}
        of_form = [no for no in form if block[no] == q[1]]
        first, last = min(mine.values()), max(mine.values())
        reach = range(max(0, first - (0 if of_form[0] in mine else 3)), min(len(P.lines), last + (1 if of_form[-1] in mine else 4)))
        for c in {c for p, c in band if p == q}:
            whole = all(ok[no, c] for no in mine if rows[q[0], no].get(c))
            for k in reach if whole else ():
                found = P.at(k, band[q, c])
                if found and P.lines[k]["data"] and abs(found[1] - band[q, c]) < 6 and found[2] - {0.0}:
                    whole = whole and owned(q, k, mine, c, found)
            full[c] = full.get(c, True) and whole
    for (page, no), values in rows.items():
        lost = (page, no) not in lines
        read = [c for c, v in values.items() if v]
        figures = [] if lost else [f for f in pages(page).lines[lines[page, no]]["figures"] if f[2] - {0.0}]
        whole = not lost and len(figures) == len(read) and all(ok[no, c] for c in values)
        for c in values:
            better["full", "down", no, c] = full.get(c, False) and not lost
            better["full", "across", no, c] = whole


def in_full(seen: dict) -> dict[tuple, set[str]]:
    """(row, column) -> the sums ("down", "across") that the page itself must answer for, from what `print_check` noted."""
    out: dict = collections.defaultdict(set)
    for key, yes in seen.items():
        if key[0] == "full" and yes:
            out[key[2:]].add(key[1])
    return dict(out)


def other_columns(result: dict, printed: dict, seen: dict) -> bool:
    """Does the page call at least half of the columns something the form does not know?

    The rows are those of a known table and the columns are not: ZIRAAT splits its fixed assets
    into other classes, and ODEA prints the movements of a provision under the same row names.
    `seen` is what `print_check` noted about the headings.
    """
    used = {c for (_, c), v in result["cells"].items() if v}
    named = {c for (_, c), answers in printed.items() if answers[1]}
    strange = {key[3] for key, v in seen.items() if key[0] == "strange" and v} & used - named
    return len(strange) >= max(2, 0.5 * len(used))


def beside(seen: dict) -> dict[int, dict[int, float]]:
    """Row -> what it prints in columns the form does not have, from what `print_check` collected."""
    out: dict[int, dict[int, float]] = collections.defaultdict(dict)
    for key, v in seen.items():
        if key[0] == "beside":
            out[key[2]][key[3]] = v
    return dict(out)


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
def _printed_in(P: Page, line: int, values: dict[int, float], band: dict[int, float]) -> dict[int, int] | None:
    """Column read -> column (key of `band`) for a row whose figures all stand on the line, one in each column."""
    place = {}
    for c, v in values.items():
        if not v:
            continue
        right = [x for k, x in P.where.get(round(abs(v), 6), ()) if k == line]
        near_by = [d for d, x in band.items() if len(right) == 1 and abs(x - right[0]) < 4]
        if len(near_by) != 1:
            return None
        place[c] = near_by[0]
    return place if len(set(place.values())) == len(place) else None


def _sum(cells: dict, keys: list[tuple], signs: list[int]) -> float:
    return sum(s * (cells.get(k) or 0.0) for k, s in zip(keys, signs))


def _with_own_column(failed: list[tuple], beside: dict[int, dict[int, float]]) -> set[int]:
    """Rows whose parts miss the total by exactly what the bank prints in one more column of its own.

    ISCTR prints "Faiz ve gelir reeskontları" between the terms and the total. One
    column must close (nearly) every row that failed, so chance does not count.
    """
    for d, sign in itertools.product({d for figures in beside.values() for d in figures}, (1, -1)):  # total = a + b, or a = total - b
        own = {no: sign * figures[d] for no, figures in beside.items() if figures.get(d)}
        closed = {no for no, total, parts, n in failed if no in own and near(parts + own[no], total, n + 1)}
        if len(closed) >= max(3, 0.8 * len(failed)):
            return closed
    return set()


def _with_own_rate(failed: list[tuple], usual: float) -> set[int]:
    """Rows of a bank that must hold more capital than the usual 8 percent: one higher rate fits all of them."""
    big = [(no, total / (parts / usual)) for no, total, parts in failed if abs(parts) >= 1000 and total]
    rates = collections.Counter(round(rate, 3) for _, rate in big)
    if not rates:
        return set()
    rate, n = rates.most_common(1)[0]
    if n < 4 or n < 0.8 * len(big) or not usual < rate <= 0.2:
        return set()
    return {no for no, total, parts in failed if near(parts / usual * rate, total)}


# "(Ana sermayeden indirilen varlıklar)", "Özel Karşılık (-)"
_DEDUCTION = re.compile(r"^\s*\(.{12,}\)\s*$|\(-\)\s*$")


def identities(rules: dict, table: dict, cells: dict, beside: dict[int, dict[int, float]] | None = None):
    """Yield (kind, holds, cells that took part) for every rule of one table that has figures to test.

    A rule that fails somewhere in a sound report (`soft`) can confirm a figure, not accuse it.
    `beside` holds what each row prints in columns the form does not have.
    """
    mine = rules.get(table["id"], {})
    cols, rows = table["cols"], sorted({no for no, _ in cells})
    less = {no for no, name in table["rows"] if _DEDUCTION.search(name)}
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
            if not holds and any(no in less and k in cells for no, k in zip(rule["parts"], keys)):
                # some banks print a deduction with its minus sign, others leave it to the row's name
                parts = sum(-abs(cells[k]) if k[0] in less else s * cells[k] for k, s in zip(keys, signs) if k in cells)
                holds = near(parts, cells[total], len(present))
            if rule.get("soft") and not holds:
                continue
            yield "down", holds, [total, *present]
    for rule in mine.get("across", ()):
        failed = []
        for no in rows:
            keys = [(no, c) for c in rule["parts"]]
            total = (no, rule["total"])
            present = [k for k in keys if k in cells]
            if total not in cells or len(present) < len(keys) and not rule.get("open"):
                continue
            if not cells[total] and not any(cells[k] for k in present):
                continue
            signs = rule.get("signs") or [1] * len(keys)
            parts = _sum(cells, keys, signs) * rule.get("times", 1)
            # gaps that add up to nothing: seven rounded figures of millions miss "-" by seven (ICBCT liquidity gap)
            none = not cells[total] and abs(parts) <= 10 and sum(abs(cells[k]) >= 1e5 for k in present) >= 4
            if none or near(parts, cells[total], len(present)):
                yield "across", True, [total, *present]
            elif not rule.get("soft"):
                failed.append((no, cells[total], parts, len(present), [total, *present]))
        closed = _with_own_column([f[:4] for f in failed], beside or {})
        if rule.get("times"):
            closed |= _with_own_rate([f[:3] for f in failed], rule["times"])
        for no, *_, taken in failed:
            yield "across", no in closed, taken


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
    more that ends in a total of four digits does not add up by chance, nor do two
    with a row of the bank's own among them ("Diğer Finansal Varlıklar", TAKAS).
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
                if (used >= 3 or used == 2 and None in keys) and v and near(acc, total, used):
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
def judge(
    T: list[dict], results: dict[int, dict], rules: dict, printed: dict, status: dict, reports: dict, stale=()
) -> dict:
    """(table index, row, column) -> (verdict, evidence for, evidence against).

    printed  (i, no, c) -> three answers         from `print_check`
    status   i -> 'A' | 'B' | 'C'                from `table_status`
    reports  (i, no, c) -> bool                  the same figure in another report of the bank
    full     in results[i]: (no, c) -> sums      from `in_full`; a failed one is the bank's own slip
    stale    table indexes                       its current figures are those of the earlier report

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
        for kind, holds, keys in identities(rules, T[i], r["cells"], r.get("beside")):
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
            if i in stale and (T[i]["at"][c]["period"] or block[i].get(no) or "cari") == "cari":
                against.add("stale")
            sums, denied = for_ - {"column", "row", "period"}, against - {"report"}
            if denied & {"print", "column", "row", "scale", "stale"} or denied and len(sums) <= len(denied):
                # all that the page prints was read, each figure in its place: the bank's own sum is out
                slip = denied <= r.get("full", {}).get((no, c), set()) and column and row and "period" in for_
                verdict = "read" if slip else "doubtful"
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


__all__ = ["beside", "identities", "judge", "linked", "near", "page_reader", "print_check", "right_cells", "right_columns", "right_period", "turn_periods"]
