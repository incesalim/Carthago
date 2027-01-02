"""Words of tables that a PDF draws instead of writing.

FIBA prints the tables of some reports as outlines or as pieces of pictures: the
page looks right and holds no text there. The letters are printed shapes of one
font, each as sharp as the next, so a shape is read by comparing it with labelled
ones (`drawn_letters.json`). Nothing is guessed from context except what the font
itself cannot tell: 0 from o and 1 from l, settled by height and by the
neighbours. A word holding a shape that resembles no letter is marked `unsure`.

Tables that are photographs, too blurred for a comparison of shapes, are read by
`pictured_tables.py`. A few of them were typed in by eye (`typed_tables.json`:
page, frame, right edges of the columns, and each row with the height of its
foot, in points).

`write_words` puts the words into the PDF as invisible text, where they stand, so
the reader and every check after it work on the file as on any other report.
"""

from __future__ import annotations

import base64
import functools
import json
import re
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from src.audit_reports.pictured_tables import tables_of

DRAWN_BANKS = {"FIBA"}  # the only bank whose reports came like this; the others' pictures are decoration
DPI = 500
WIDE, HIGH = 16, 24  # the grid a shape is compared on
LETTERS = Path(__file__).with_name("drawn_letters.json")
TYPED = Path(__file__).with_name("typed_tables.json")
MARK = DPI * 0.024  # a shape no higher than this is a point, a dash or a part of a letter
FAR = 30.0  # squared distance at which a shape resembles no labelled letter
_LOW = {"g", "y", "p", "j", "(", ")", "ç", "ş", "Ç", "Ş", "J", "/", "Q"}  # their feet are below the line
_DIGITS = {"o": "0", "O": "0", "0": "0", "ı": "1", "1": "1"}  # the bar of I and l has no flag, 1 has one


def is_drawn(page) -> bool:
    """True when the page holds letters as outlines, or a table cut into pieces of pictures."""
    pieces = [i for i in page.get_image_info() if i["bbox"][1] > 60 and i["bbox"][3] < page.rect.height - 50]
    if len(pieces) > 3:
        return True
    small = (d for d in page.get_cdrawings() if d["rect"][3] - d["rect"][1] < 20)
    return sum(any(item[0] == "c" for item in d["items"]) for d in small) > 15


@functools.cache
def labelled() -> tuple[np.ndarray, list[str]]:
    kept = json.loads(LETTERS.read_text(encoding="utf-8"))
    shapes = [np.frombuffer(base64.b64decode(shape), np.uint8) / 255.0 for _, shape in kept]
    return np.array(shapes, np.float32), [letter for letter, _ in kept]


def _runs(dark: np.ndarray) -> np.ndarray:
    """Every unbroken dark stretch of every row: row, first column, column after the last."""
    edge = np.diff(np.pad(dark.astype(np.int8), ((0, 0), (1, 1))), axis=1)
    rows, begins = np.nonzero(edge == 1)
    return np.stack([rows, begins, np.nonzero(edge == -1)[1]], 1)


def _joined(runs: np.ndarray, width: int) -> np.ndarray:
    """A number for each run, the same for runs that touch."""
    begin, end = runs[:, 0] * (width + 2) + runs[:, 1], runs[:, 0] * (width + 2) + runs[:, 2]
    first = np.searchsorted(end, begin + width + 2, "left")  # the runs of the next row that reach this one
    after = np.searchsorted(begin, end + width + 2, "right")
    count = np.maximum(after - first, 0)
    one = np.repeat(np.arange(len(runs)), count)
    other = np.repeat(first - np.concatenate([[0], np.cumsum(count)[:-1]]), count) + np.arange(count.sum())
    group = np.arange(len(runs))
    while True:
        low = np.minimum(group[one], group[other])
        new = group.copy()
        np.minimum.at(new, one, low)
        np.minimum.at(new, other, low)
        np.minimum.at(new, group[one], low)
        np.minimum.at(new, group[other], low)
        new = new[new]
        if (new == group).all():
            return group
        group = new


def page_bits(page) -> np.ndarray:
    """The page in black and white without its written words and its horizontal rules."""
    import fitz  # PyMuPDF

    pix = page.get_pixmap(dpi=DPI, colorspace=fitz.csGRAY, alpha=False)
    grey = np.frombuffer(pix.samples, np.uint8).reshape(pix.h, pix.stride)[:, : pix.w]
    dark = grey < 140
    for top, foot in _ruled(pale := grey < 200):  # a blurred rule is dark in places only, which were read as dashes
        for row, x0, x1 in _runs(pale[top:foot]):
            if x1 - x0 >= DPI * 0.3:
                dark[top + row, x0:x1] = False
    scale = DPI / 72
    for x0, y0, x1, y1, word, *_ in page.get_text("words"):
        if word.strip():
            dark[max(0, int(y0 * scale) - 1) : int(y1 * scale) + 2, max(0, int(x0 * scale) - 1) : int(x1 * scale) + 2] = False
    return dark


def _on_grid(drawn: np.ndarray) -> np.ndarray:
    """A shape (ink 255) stretched to the grid."""
    import fitz  # PyMuPDF

    h, w = drawn.shape
    plain = fitz.Pixmap(fitz.csGRAY, w, h, (255 - drawn).tobytes(), 0)
    return 255 - np.frombuffer(fitz.Pixmap(plain, WIDE, HIGH).samples, np.uint8)


def shapes(dark: np.ndarray) -> list[tuple[int, int, np.ndarray]]:
    """The connected shapes that can be letters: left and top in pixels, and the ink."""
    runs = _runs(dark)
    runs = runs[runs[:, 2] - runs[:, 1] < DPI * 0.3]  # longer: a rule of the table
    if not len(runs):
        return []
    group = _joined(runs, dark.shape[1])
    order = np.argsort(group, kind="stable")
    runs, group = runs[order], group[order]
    out = []
    for part in np.split(runs, np.nonzero(np.diff(group))[0] + 1):
        top, left = part[:, 0].min(), part[:, 1].min()
        h, w = part[:, 0].max() + 1 - top, part[:, 2].max() - left
        if h < 2 or w < 2 or h * w < 9 or h > DPI * 0.3:
            continue
        ink = np.zeros((h, w + 1), np.int16)
        np.add.at(ink, (part[:, 0] - top, part[:, 1] - left), 1)
        np.add.at(ink, (part[:, 0] - top, part[:, 2] - left), -1)
        out.append((int(left), int(top), (255 * ink.cumsum(1)[:, :w]).astype(np.uint8)))
    return out


def _ruled(dark: np.ndarray) -> list[tuple[int, int]]:
    """First and last pixel row of the page's rules, which stop short of every word and go on after it."""
    runs = _runs(dark)
    rows = np.unique(runs[runs[:, 2] - runs[:, 1] >= DPI * 0.3, 0])
    bands = [(int(part[0]), int(part[-1]) + 1) for part in np.split(rows, np.nonzero(np.diff(rows) > 1)[0] + 1) if len(part)]
    return [(top, foot) for top, foot in bands if foot - top <= MARK]  # higher: a shaded row


def _nearest(grids: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    known, _ = labelled()
    far = (grids**2).sum(1)[:, None] + (known**2).sum(1)[None] - 2 * grids @ known.T
    best = far.argmin(1)
    return best, far[np.arange(len(best)), best]


def _cut(ink: np.ndarray) -> tuple[int, str, str, float] | None:
    """Two letters printed into each other: the column that parts them best."""
    h, w = ink.shape
    at = range(max(4, w // 5), w - max(4, w // 5), 2)
    pieces = []
    for x in at:
        for half in (ink[:, :x], ink[:, x:]):
            rows = np.nonzero(half.any(1))[0]
            if not len(rows) or rows[-1] - rows[0] < h * 0.5:
                return None
            cols = np.nonzero(half.any(0))[0]
            pieces.append(_on_grid(np.ascontiguousarray(half[rows[0] : rows[-1] + 1, cols[0] : cols[-1] + 1])))
    if not pieces:
        return None
    best, far = _nearest(np.array(pieces, np.float32) / 255.0)
    worst = np.maximum(far[::2], far[1::2])
    n = int(worst.argmin())
    letters = labelled()[1]
    return at[n], letters[best[2 * n]], letters[best[2 * n + 1]], float(worst[n])


class Letter:
    __slots__ = ("x0", "y0", "x1", "y1", "text", "far", "high", "low")

    def __init__(self, x0, y0, x1, y1, text, far):
        self.x0, self.y0, self.x1, self.y1, self.text, self.far = x0, y0, x1, y1, text, far
        self.high, self.low = y1 - y0, text in _LOW


def letters_of(dark: np.ndarray) -> tuple[list[Letter], list[Letter]]:
    """The letters of a page, and its marks: points, commas, dashes, and the dots and tails of Turkish letters."""
    found = shapes(dark)
    tall = [s for s in found if s[2].shape[0] > MARK]
    marks = [Letter(x, y, x + i.shape[1], y + i.shape[0], "", 0.0) for x, y, i in found if i.shape[0] <= MARK]
    ruled = _ruled(dark) if marks else []
    marks = [m for m in marks if not any(top <= m.y0 and m.y1 <= foot for top, foot in ruled)]  # a piece of a rule, no dash
    if not tall:
        return [], marks
    best, far = _nearest(np.array([_on_grid(i) for _, _, i in tall], np.float32) / 255.0)
    names, out = labelled()[1], []
    sides = np.array([(x, y, x + i.shape[1], y + i.shape[0]) for x, y, i in found])
    for (x, y, ink), b, f in zip(tall, best, far, strict=True):
        h, w = ink.shape
        if names[b] in ",˘" and f < 14:
            marks.append(Letter(x, y, x + w, y + h, "", 0.0))
            continue
        if h > 6 * w:  # the letter I, or a piece of a vertical rule: nothing beside it, or figures half as high
            level = (sides[:, 1] < y + h) & (sides[:, 3] > y)
            left = level & (sides[:, 2] <= x) & (sides[:, 2] > x - 0.5 * h)
            right = level & (sides[:, 0] >= x + w) & (sides[:, 0] < x + w + 0.5 * h)
            beside = sides[left | right]
            if not len(beside) or (beside[:, 3] - beside[:, 1]).max() < 0.6 * h:
                continue
        if f > 14 and w > 0.55 * h and (two := _cut(ink)) and two[3] < min(f, FAR):
            at, one, other, worst = two
            out += [Letter(x, y, x + at, y + h, one, worst), Letter(x + at, y, x + w, y + h, other, worst)]
        else:
            out.append(Letter(x, y, x + w, y + h, names[b], float(f)))
    return out, marks


_ABOVE = {"ı": "i", "l": "i", "I": "İ"}
_TWO = {"o": "ö", "O": "Ö", "0": "Ö", "u": "ü", "U": "Ü"}
_BREVE = {"g": "ğ", "G": "Ğ", "9": "ğ"}
_ROOF = {"a": "â", "A": "Â", "u": "û", "ı": "î"}
_TAIL = {"s": "ş", "S": "Ş", "c": "ç", "C": "Ç", "5": "Ş"}
_BESIDE = re.compile(r"[01oOı.,/-]*[2-9][0-9oOı.,/-]*")
_SMALL, _CAPITAL = set("abdefghiklmnrtyğ"), set("ABDEFGHKLMNPRTYĞİ")
_TO_SMALL = str.maketrans("OCSVXZUWPÇŞÖÜK", "ocsvxzuwpçşöük")
_TO_CAPITAL = str.maketrans("ocsvxzuwpçşöüıl", "OCSVXZUWPÇŞÖÜII")
_NUMBER = re.compile(r"[(]?-?[%]?(?:\d{1,3}(?:\.\d{3})+|\d+)(?:[.,]\d+)*[%]?[)]?|-|[(]?\d{1,2}[./]\d{1,2}[./]\d{2,4}[)]?|\(?\d+(?:[.-]\w+)*\.?\)?")


class Word:
    __slots__ = ("x0", "y0", "x1", "y1", "foot", "high", "text", "far")

    def __init__(self, letters: list[Letter], text: str, foot: float = 0.0, high: float = 0.0):
        self.x0, self.x1 = min(x.x0 for x in letters), max(x.x1 for x in letters)
        self.y0, self.y1 = min(x.y0 for x in letters), max(x.y1 for x in letters)
        self.text, self.far = text, max(x.far for x in letters)
        self.foot, self.high = foot or self.y1, high or 4.0 * self.high_of_dash(letters)

    @staticmethod
    def high_of_dash(letters: list[Letter]) -> float:
        return max(x.high for x in letters)


def _lines(letters: list[Letter]) -> list[list[Letter]]:
    """Letters that stand on the same line: each leads to the nearest one on its right, if that one's nearest on the left is it."""
    if not letters:
        return []
    letters = sorted(letters, key=lambda x: x.x0)
    x0, y0, x1, y1 = (np.array([getattr(x, side) for x in letters], float) for side in ("x0", "y0", "x1", "y1"))
    after = np.full(len(letters), -1)
    before = np.full(len(letters), -1)
    for n in range(len(letters)):
        shared = np.minimum(y1, y1[n]) - np.maximum(y0, y0[n])
        level = shared > 0.55 * np.minimum(y1 - y0, y1[n] - y0[n])
        level &= shared > 0.4 * np.maximum(y1 - y0, y1[n] - y0[n])
        right = np.where(level & (np.arange(len(letters)) > n), x0 - x1[n], np.inf)
        left = np.where(level & (np.arange(len(letters)) < n), x0[n] - x1, np.inf)
        after[n] = right.argmin() if np.isfinite(right).any() else -1
        before[n] = left.argmin() if np.isfinite(left).any() else -1
    out, seen = [], set()
    for n in range(len(letters)):
        if n in seen:
            continue
        line, at = [], n
        while at >= 0 and at not in seen:
            seen.add(at)
            line.append(letters[at])
            following = after[at]
            at = following if following >= 0 and before[following] == at else -1
        out.append(line)
    return out


def _sure(w: Word) -> bool:
    """False for a figure with a shape that resembles no letter: it is left out, not guessed."""
    return w.far < FAR or not any(c.isdigit() for c in w.text)


def _dressed(letters: list[Letter], marks: list[Letter]) -> list[Letter]:
    """Dots and tails given to their letters; the marks left over are signs of their own."""
    own: dict[int, list[tuple[str, Letter]]] = {}
    free = []
    for m in marks:
        middle, best = (m.x0 + m.x1) / 2, None
        for n, x in enumerate(letters):
            if x.x0 - 2 <= middle <= x.x1 + 2:
                if 0 <= x.y0 - m.y1 + 3 < 0.45 * x.high + 3:
                    best = ("above", n, x.y0 - m.y1) if best is None or best[2] > x.y0 - m.y1 else best
                elif -3 <= m.y0 - x.y1 < 0.12 * x.high and x.text in _TAIL:
                    best = ("below", n, m.y0 - x.y1) if best is None else best
        if best:
            own.setdefault(best[1], []).append((best[0], m))
        else:
            free.append(m)
    for n, given in own.items():
        x = letters[n]
        above = [m for where, m in given if where == "above"]
        if any(where == "below" for where, _ in given):
            x.text = _TAIL[x.text]
        elif len(above) == 2 and x.text in _TWO:
            x.text = _TWO[x.text]
        elif above and x.text in _BREVE:
            x.text = _BREVE[x.text]
        elif above and x.text in _ROOF and above[0].x1 - above[0].x0 > 1.6 * above[0].high:
            x.text = _ROOF[x.text]
        elif above and x.text in _ABOVE and above[0].x1 - above[0].x0 < 1.6 * above[0].high:
            x.text = _ABOVE[x.text]
        else:
            free += above
            continue
        x.y0 = min([x.y0] + [m.y0 for m in above])
    return free


def _signs(line: list[Letter], free: list[Letter]) -> list[Letter]:
    """The points, commas, colons and dashes that stand on a line."""
    plain = [x for x in line if not x.low] or line
    usual, high = float(np.median([x.y1 for x in plain])), max(x.high for x in plain)
    out: list[Letter] = []
    for m in sorted(free, key=lambda m: -m.y1):
        if not usual - 1.2 * high < m.y1 <= usual + 0.5 * high:
            continue
        w = m.x1 - m.x0
        beside = min(plain, key=lambda x: max(x.x0 - m.x1, m.x0 - x.x1))  # two figures of a line may stand a little apart in height
        foot = beside.y1 if max(beside.x0 - m.x1, m.x0 - beside.x1) < 1.5 * high else usual
        if foot - 0.15 * high <= m.y1 <= foot + 0.35 * high and m.y0 > foot - 0.4 * high and w < 0.4 * high:
            m.text = "," if m.y1 > foot + 0.09 * high else "."
            out.append(m)
        elif under := next((o for o in out if o.text in ".:" and abs(o.x0 - m.x0) < 0.15 * high), None):
            under.text = ":"
        elif w > 0.7 * m.high and foot - 0.75 * high < m.y0 and m.y1 < foot - 0.15 * high and w < 1.2 * high:
            m.text = "-"
            out.append(m)
    return out


def _plain(word: list[Letter], full: list[bool]) -> bool:
    """A word of ones and noughts only, such as 100.000: every sign as high as the line, and no letter among them."""
    signs = [(x.text, ok) for x, ok in zip(word, full, strict=True) if x.text in _DIGITS]
    return bool(signs) and all(ok for _, ok in signs) and any(c in "01" for c, _ in signs)


def _spelled(word: list[Letter], high: float) -> str:
    """The word, with the look-alikes settled: a figure has digits, a name has letters."""
    own = max((x.high for x in word if x.text not in {"(", ")"}), default=high)
    for n, x in enumerate(word):
        if x.text in {"(", ")"} and x.high < 0.6 * own:
            x.text, x.far = ",", 0.0
        rings = [y for y in word[max(0, n - 1) : n + 2] if y.text in {"o", "O", "0"} and y.high < 0.7 * x.high]
        if x.text == "/" and rings:
            x.text = "%"
            for y in rings:
                y.text = ""
    if len(word) > 1 and word[-1].text == ":":
        return _spelled(word[:-1], high) + ":"
    raw = "".join(x.text for x in word)
    full = [x.high > 0.86 * high for x in word]
    sure = sum(c in "23456789" for x in word for c in x.text)
    bare = raw.strip("I") if sure else raw  # a bar beside a figure is a piece of the table's rule
    if all(c in _DIGITS or c in "23456789.,-()%/" for c in bare) and (sure or _plain(word, full)):
        figure = "".join(_DIGITS.get(c, c) for c in bare)
        if _NUMBER.fullmatch(figure):
            return figure
    if sure and len(raw) > 2:  # figures beside letters: "(5.I.10)", "Eylül2023"
        raw = _BESIDE.sub(lambda m: "".join(_DIGITS.get(c, c) for c in m[0]), raw)
        if re.fullmatch(r"[\dI.,()/+-]+", raw):
            return raw
    named = "".join("I" if c in "1|" else "O" if c == "0" else c for c in raw)
    small = sum(c in _SMALL for c in named[1:])
    if small and small >= sum(c in _CAPITAL for c in named[1:]):
        first = named[0].translate(_TO_CAPITAL if full[0] and named[0] not in "ıl" else _TO_SMALL)
        return first + named[1:].replace("I", "l").translate(_TO_SMALL)
    return named.translate(_TO_CAPITAL) if all(full) and not any(c in _SMALL for c in named) else named


_ALIKE = str.maketrans("ıIİi|1", "llllll")


@functools.cache
def _names() -> dict[str, str]:
    """Words of the forms under a spelling that takes ı, i and l for one letter; "" where two words share it."""
    from src.audit_reports.note_tables import CATALOGUE

    out: dict = {}
    tables = json.loads(CATALOGUE.read_text(encoding="utf-8"))["tables"]
    for t in tables:
        for text in (t["name"], *(c["label"] for c in t["columns"]), *(row["label"] for row in t["rows"])):
            for word in re.findall(r"[^\W\d_]{3,}", text):
                word = word.replace("I", "ı").replace("İ", "i").lower()
                key = word.translate(_ALIKE)
                out[key] = word if out.get(key, word) == word else ""
    return out


def _named(text: str) -> str | None:
    """The form's word behind a drawn one, its signs and capitals kept; None when the forms do not know it."""
    found = re.fullmatch(r"(\W*)([^\W\d_]{3,})(\W*)", text)
    word = found and _names().get(found[2].replace("I", "l").replace("İ", "l").lower().translate(_ALIKE))
    if not word:
        return None
    large = str.maketrans("ıi", "Iİ")
    if len(found[2]) > 1 and all(c.isupper() or c in "ıl" for c in found[2]):
        word = word.translate(large).upper()
    elif found[2][0].isupper():
        word = word[0].translate(large).upper() + word[1:]
    return found[1] + word + found[3]


def _mended(line: list[Word]) -> list[Word]:
    """Names as the forms spell them: ı for l put right, a word with a wide gap joined. Figures are not touched."""
    out: list = []
    for w in line:
        if out and out[-1].text.isalpha() and w.text.strip("():,*").isalpha() and w.x0 - out[-1].x1 < 0.4 * w.high:
            whole = _named(out[-1].text + w.text)
            if whole and not (_named(out[-1].text) and _named(w.text)):
                w.x0, w.y0, w.y1 = out[-1].x0, min(w.y0, out[-1].y0), max(w.y1, out[-1].y1)
                w.text, w.far = whole, max(w.far, out.pop().far)
        w.text = _named(w.text) or w.text
        out.append(w)
    return out


def words_of(page) -> list[Word]:
    """The drawn words of a page, in pixels of `DPI`."""
    letters, marks = letters_of(page_bits(page))
    free = _dressed(letters, marks)
    out = []
    lines = _lines(letters)
    alone = list(free)

    def figure(x: Letter) -> bool:
        return bool(x.text) and all(c in _DIGITS or c in "23456789.," for c in x.text)  # "44": two that touch

    for line in lines:
        signs = _signs(line, alone)
        alone = [m for m in alone if m not in signs]
        plain = [x for x in line if not x.low] or line
        high, foot = max(x.high for x in plain), float(np.median([x.y1 for x in plain]))
        row = sorted(line + signs, key=lambda x: x.x0)
        word, here = [row[0]], []
        for x in row[1:] + [None]:
            last = word[-1]
            wide = 0.19  # of the height of a capital: a gap this wide parts two words
            if x is not None and (figure(last) or last.text == "(") and (figure(x) or x.text == ")"):
                wide = 1.0  # measured on 38,000 gaps: 0.85 at most within a figure, 1.15 at least between two
            elif x is not None and x.text == last.text == "-":
                wide = 0.5
            if x is not None and x.x0 - max(y.x1 for y in word[-2:]) < wide * high:
                word.append(x)
                continue
            here.append(Word(word, _spelled(word, high), foot, high))
            word = [x]
        out += _mended(here)
    usual = float(np.median([w.high for w in out])) if out else 0.0
    for w in out:  # a comma that stood apart from its line has the shape of a bracket, at a third of its height
        if w.text in {"(", ")"} and w.high < 0.6 * usual:
            w.text, w.far = ",", 0.0
    for m in alone:  # a dash alone on its line: a column of empty cells
        if m.x1 - m.x0 > 1.5 * m.high:
            m.text = "-"
            out.append(Word([m], "-"))
    return out


_BEYOND = "ğĞıİşŞçÇöÖüÜâÂîÎûÛ"  # written at 128 and after; the font below names them


def _quiet_font(doc, xref: int) -> None:
    """Make the font at `xref` one that is never seen: every sign half as wide as the type is high."""
    lines = [f"<{n:02X}> <{n:04X}>" for n in range(32, 127)]
    lines += [f"<{128 + n:02X}> <{ord(c):04X}>" for n, c in enumerate(_BEYOND)]
    parts = [lines[i : i + 100] for i in range(0, len(lines), 100)]
    names = [
        "/CIDInit /ProcSet findresource begin 12 dict begin begincmap /CMapName /Drawn def /CMapType 2 def",
        "1 begincodespacerange <00> <FF> endcodespacerange",
        *(f"{len(part)} beginbfchar\n" + "\n".join(part) + "\nendbfchar" for part in parts),
        "endcmap CMapName currentdict /CMap defineresource pop end end",
    ]
    listed = doc.get_new_xref()
    doc.update_object(listed, "<<>>")
    doc.update_stream(listed, "\n".join(names).encode())
    doc.update_object(
        xref,
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding /FirstChar 32 /LastChar 255 "
        f"/Widths [{'500 ' * 224}] /ToUnicode {listed} 0 R >>",
    )


def _written(words: list[Word], scale: float, back) -> bytes:
    """The words as a piece of page content, without ink."""
    import fitz  # PyMuPDF

    out = ["q BT 3 Tr"]
    for w in words:
        signs = bytes(128 + _BEYOND.index(c) if c in _BEYOND else ord(c) for c in w.text if c in _BEYOND or 32 < ord(c) < 127)
        if not signs:
            continue
        size, left, right = w.high * scale / 0.72, w.x0 * scale, w.x1 * scale
        left = min(left, right - 0.7 * size)  # a column of narrow dashes would pass for a word written upwards
        wide = 100 * (right - left) / (len(signs) * 0.5 * size)
        at = fitz.Point(left, w.foot * scale) * back
        out.append(f"/helv {size:.2f} Tf {wide:.2f} Tz 1 0 0 1 {at.x:.2f} {at.y:.2f} Tm <{signs.hex()}> Tj")
    return "\n".join([*out, "ET Q"]).encode()


def typed_tables(name: str) -> dict[int, list[dict]]:
    """Page -> the tables typed in by eye for the filing `<bank>_<period>_<u|c>`."""
    out: dict = {}
    for table in json.loads(TYPED.read_text(encoding="utf-8")).get(name, ()):
        out.setdefault(table["page"], []).append(table)
    return out


def _typed_words(table: dict) -> list[SimpleNamespace]:
    """The words of one typed table, where they stand on the page (in the dots of `page_bits`)."""
    dot, high = DPI / 72, table["high"]
    wide, out = high * 0.68, []  # the width of one letter

    def put(text: str, x0: float, foot: float) -> None:
        for m in re.finditer(r"\S+", text):
            at = x0 + m.start() * wide, x0 + m.end() * wide
            out.append(SimpleNamespace(text=m.group(), x0=at[0] * dot, x1=at[1] * dot, foot=foot * dot, high=high * dot, far=0.0))

    for foot, label, *values in table["rows"]:
        put(label, table["left"], foot)
        for right, text in zip(table["columns"], values):
            put(text, right - len(text) * wide, foot)
    return out


def _pictured_words(table: dict) -> list[SimpleNamespace]:
    """The words read from a photographed table, each part of a name on its share of the line."""
    dot, high, out = DPI / 72, table["high"] * DPI / 72, []
    for foot, *words in table["lines"]:
        for x0, x1, text, *_ in words:
            letter = (x1 - x0) / max(1, len(text or ""))
            for m in re.finditer(r"\S+", text or ""):
                at = x0 + m.start() * letter, x0 + m.end() * letter
                out.append(SimpleNamespace(text=m.group(), x0=at[0] * dot, x1=at[1] * dot, foot=foot * dot, high=high, far=0.0))
    return out


def _in_order(words: list) -> list:
    """Line by line from left to right: what follows each other in the file is read as one block."""
    out, line = [], []
    for w in sorted(words, key=lambda w: w.foot):
        if line and w.foot - line[0].foot > 0.4 * max(w.high, line[0].high):
            out += sorted(line, key=lambda w: w.x0)
            line = []
        line.append(w)
    return out + sorted(line, key=lambda w: w.x0)


def _framed(w, tables: list[dict]) -> bool:
    x, y = (w.x0 + w.x1) / 2 * 72 / DPI, (w.foot - w.high / 2) * 72 / DPI
    return any(t["box"][0] <= x <= t["box"][2] and t["box"][1] <= y <= t["box"][3] for t in tables)


def write_words(pdf: Path, name: str = "") -> dict[int, list[str]]:
    """Write the drawn words into the file, unseen, where they stand.

    Returns the pages that got words, each with the texts that were typed in by eye.
    """
    import fitz  # PyMuPDF

    done, whole, typed = {}, None, typed_tables(name)
    with fitz.open(pdf) as doc:
        font = 0
        for page in doc:
            by_eye = typed.get(page.number + 1, [])
            drawn = is_drawn(page)
            pictured = [] if drawn or by_eye else tables_of(page, name)
            if not drawn and not by_eye and not pictured:
                continue
            if page.rotation:
                page.remove_rotation()
            words = [w for w in words_of(page) if _sure(w)] if drawn else []
            if len(words) < 10 or np.median([w.far for w in words]) > 12:
                words = []  # letters of another font: nothing is read rather than guessed
            words = [w for w in words if not _framed(w, by_eye)] + [w for t in by_eye for w in _typed_words(t)]
            words += [w for t in pictured for w in _pictured_words(t)]
            if not words:
                continue
            page.wrap_contents()
            used = page.insert_font(fontname="helv")
            if used != font:
                font = used
                _quiet_font(doc, font)
            stream = doc.get_new_xref()
            doc.update_object(stream, "<<>>")
            doc.update_stream(stream, _written(_in_order(words), 72 / DPI, ~page.transformation_matrix))
            doc.xref_set_key(page.xref, "Contents", "[" + " ".join(f"{x} 0 R" for x in [*page.get_contents(), stream]) + "]")
            done[page.number + 1] = [v for t in by_eye for row in t["rows"] for v in row[2:]]
        if done:
            whole = doc.tobytes(garbage=1)
    if whole:
        pdf.write_bytes(whole)
    return done
