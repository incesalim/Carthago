"""Words of tables that a PDF holds as photographs.

FIBA prints some notes as one picture of the whole table: capital and liquidity
ratios, credit risk by weight, loans by stage. `drawn_tables.py` compares shapes
and needs sharp ones; these are small and blurred, so Tesseract reads them.

One reading of such print is not to be trusted, and Tesseract does not say when
it is wrong. So the picture is cut into words first, and every figure is read
seven times, each time stretched or sharpened another way: a figure counts when
at least `ENOUGH` readings say the same, otherwise the cell stays empty, and a
picture with many such cells is left out whole. The sums of the table are checked
later, like those of every other table.

`pictured_tables.json` keeps the readings of the filings so far, with the figures
the readings did not agree on looked up by eye. A filing that is not in it is
read on the spot where Tesseract is installed (the dataset's workflow has it).
`scripts/graduations/read_pictured_tables.py` adds filings to the file.
"""

from __future__ import annotations

import collections
import csv
import difflib
import functools
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np

KEPT = Path(__file__).with_name("pictured_tables.json")
HIGH = 26  # dots a capital is brought to before it is read
ENOUGH = 6  # of the seven readings
PARTED = 0.1  # a picture with more figures in doubt than this is not trusted at all: the readings can also agree on a wrong one
FIRST_PAGE = 8  # before it stand the auditor's letter and the page of signatures, often scanned
# widening, heightening, contrast, Tesseract's page mode, its language, its settings
WAYS = (
    (1.3, 1.0, 0.0, 6, "eng", ()),
    (1.5, 1.0, 0.0, 6, "eng", ()),
    (1.15, 1.0, 0.0, 4, "eng", ()),
    (1.3, 1.0, 1.5, 6, "eng", ()),
    (1.4, 1.2, 0.0, 6, "eng", ()),
    (1.0, 1.0, 0.0, 6, "eng", ()),
    (1.4, 1.0, 0.0, 6, "eng", ("-c", "tessedit_char_whitelist=0123456789.,%()-")),
)
NAMES = ((1.0, 1.0, 0.0, 6, "tur", ()), (1.2, 1.0, 0.0, 6, "tur+eng", ()))
_FIGURE = re.compile(r"\(?-?%?(?:\d{1,3}(?:\.\d{3})+|\d+)(?:,\d+)?%?\)?")
# the risk weights that head the columns of a table; "%" is read as 4, 8, 9, # or $ in print this small
_WEIGHTS = {"0", "2", "4", "10", "15", "20", "25", "30", "35", "40", "45", "50", "60", "75", "80", "85", "100", "130", "150", "200", "250", "400", "500", "1250"}


def can_read() -> bool:
    return shutil.which("tesseract") is not None


def pictures(page) -> list[dict]:
    """The pictures of a page that can be tables: wide, in the body of the page, and not a scan of the whole of it."""
    if page.number + 1 < FIRST_PAGE:
        return []
    high, wide = page.rect.height, page.rect.width
    out = []
    for i in page.get_image_info():
        x0, y0, x1, y1 = i["bbox"]
        if y1 - y0 > 12 and x1 - x0 > 0.2 * wide and i["width"] > 200 and y1 - y0 < 0.9 * high and y0 > 50 and y1 < high - 30:
            out.append({"box": [round(v, 1) for v in (x0, y0, x1, y1)], "size": [i["width"], i["height"]]})
    return out


def figure(text: str) -> str | None:
    """A reading as a figure in Turkish print, or None when it is not one."""
    text = re.sub(r"(?<=[\d.,])[_-]+(?=[\d.,])", "", text.replace(" ", "").replace("O", "0")).strip("'`’‘|_~\"“”°*")
    text = re.sub(r"[.,]{2,}(?=\d)", ".", re.sub(r"^(\(?-?)[x&#*$¥£€°]+%?(?=\d)", r"\1%", text)).rstrip(".,")
    if re.fullmatch(r"\(?-?\d{1,3}(?:[.,]\d{3})+\)?", text):
        text = text.replace(",", ".")
    text = re.sub(r"(?<=%)(\d{1,3})\.(\d{1,2})(?=\)?$)", r"\1,\2", text)
    return text if _FIGURE.fullmatch(text) else None


# ------------------------------------------------------------------ the picture, cut into words


def _ink(gray: np.ndarray) -> np.ndarray:
    return gray < (int(gray.max()) + float(np.percentile(gray, 0.5))) * 0.55


def _spread(dark: np.ndarray, high: int, wide: int) -> np.ndarray:
    """Every dark dot grown to a block of `high` by `wide` dots."""
    for size, axis in ((high, 0), (wide, 1)):
        if size > 1:
            before = size // 2
            pad = [(0, 0), (0, 0)]
            pad[axis] = (before + 1, size - 1 - before)
            total = np.pad(dark, pad).cumsum(axis, dtype=np.int32)
            end, begin = (slice(size, None), slice(None, -size))
            dark = (total[end] - total[begin] if axis == 0 else total[:, end] - total[:, begin]) > 0
    return dark


def _pieces(dark: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The connected pieces: a number for each dot (-1: no ink), and top, left, foot, right of each piece."""
    from src.audit_reports.drawn_tables import _joined, _runs

    runs, number = _runs(dark), np.full(dark.shape, -1, np.int32)
    if not len(runs):
        return number, np.zeros((0, 4), int)
    _, group = np.unique(_joined(runs, dark.shape[1]), return_inverse=True)
    count = group.max() + 1
    box = np.zeros((count, 4), int)
    box[:, :2] = max(dark.shape)
    np.minimum.at(box[:, 0], group, runs[:, 0])
    np.minimum.at(box[:, 1], group, runs[:, 1])
    np.maximum.at(box[:, 2], group, runs[:, 0] + 1)
    np.maximum.at(box[:, 3], group, runs[:, 2])
    for (row, begin, end), g in zip(runs, group, strict=True):
        number[row, begin:end] = g
    return number, box


@functools.lru_cache(512)
def _weights(now: int, then: int) -> np.ndarray:
    """How much each of `now` dots gives to each of `then` dots (Lanczos: small print stays sharper than by MuPDF's own scaling)."""
    step = now / then
    reach = 3 * max(step, 1)
    away = ((np.arange(then) + 0.5) * step)[:, None] - (np.arange(now) + 0.5)[None]
    part = np.where(np.abs(away) < reach, np.sinc(away / max(step, 1)) * np.sinc(away / reach), 0)
    return (part / part.sum(1, keepdims=True)).astype(np.float32)


def _scaled(gray: np.ndarray, wide: int, high: int) -> np.ndarray:
    high, wide = max(1, high), max(1, wide)
    if gray.shape == (high, wide):
        return gray
    new = _weights(gray.shape[0], high) @ gray.astype(np.float32) @ _weights(gray.shape[1], wide).T
    return np.clip(np.rint(new), 0, 255).astype(np.uint8)


class Word:
    __slots__ = ("x0", "y0", "x1", "y1", "dots", "kind", "cut", "text", "others")

    def __init__(self, box, dots, kind, cut):
        self.x0, self.y0, self.x1, self.y1 = box  # points of the page
        self.dots, self.kind, self.cut = dots, kind, cut  # kind: "w" a word, "-" a dash, "." a speck
        self.text, self.others = None, []  # what was read, and for a figure without enough readings all of them


def words_of(page, box) -> tuple[list[Word], np.ndarray, float]:
    """The words of the picture at `box` not read yet, the picture without its rules, and the height of a capital in points."""
    import fitz  # PyMuPDF

    own = next((i for i in page.get_image_info() if max(abs(a - b) for a, b in zip(i["bbox"], box)) < 1), None)
    dpi = min(300, round(own["width"] / (box[2] - box[0]) * 72)) if own else 220
    px = page.get_pixmap(dpi=dpi, clip=fitz.Rect(box), colorspace=fitz.csGRAY)
    gray = np.frombuffer(px.samples, np.uint8).reshape(px.h, px.stride)[:, : px.w]
    _, found = _pieces(_ink(gray))
    tall = sorted(y1 - y0 for y0, x0, y1, x1 in found if x1 - x0 < 0.15 * dpi and 0.045 * dpi < y1 - y0 < 0.16 * dpi)
    capital = float(np.median(tall[len(tall) // 3 :])) if tall else 0.07 * dpi
    up = HIGH / capital
    gray = _scaled(gray, round(gray.shape[1] * up), round(gray.shape[0] * up)).copy()
    dark, dot = _ink(gray), 72 / (dpi * up)
    number, found = _pieces(dark)
    for n, (y0, x0, y1, x1) in enumerate(found):
        h, w = y1 - y0, x1 - x0
        if w > 4.5 * HIGH or h > 2 * HIGH or (h > 1.45 * HIGH and w < 0.25 * HIGH):  # a rule, a frame or a black cell
            at = slice(max(0, y0 - 2), y1 + 2), slice(max(0, x0 - 2), x1 + 2)
            mine = _spread(number[at] == n, 5, 5)
            gray[at][mine], dark[at][mine] = 255, False
    number, found = _pieces(dark)
    size = np.bincount(number[number >= 0], minlength=len(found))
    dark &= (size > 6)[number]
    number, found = _pieces(_spread(_spread(dark, 1, int(0.9 * HIGH)), int(0.22 * HIGH), 1))
    out = []
    for n, (y0, x0, y1, x1) in enumerate(found):
        mine = (number[y0:y1, x0:x1] == n) & dark[y0:y1, x0:x1]
        rows, cols = np.nonzero(mine.any(1))[0], np.nonzero(mine.any(0))[0]
        if not len(rows):
            continue
        top, left, foot, right = y0 + rows[0], x0 + cols[0], y0 + rows[-1] + 1, x0 + cols[-1] + 1
        h, w = foot - top, right - left
        if h < 4 and w < 4:
            continue
        cut = np.full((h + 8, w + 12), 255, np.uint8)
        cut[4 : 4 + h, 6 : 6 + w] = np.where(_spread(number[top:foot, left:right] == n, 3, 3), gray[top:foot, left:right], 255)
        kind = "w" if h >= 0.34 * HIGH else "-" if w > 0.25 * HIGH else "."
        at = (left * dot + px.x * 72 / dpi, top * dot + px.y * 72 / dpi, right * dot + px.x * 72 / dpi, foot * dot + px.y * 72 / dpi)
        out.append(Word(at, (left, top, right, foot), kind, cut))
    return out, gray, capital / dpi * 72


# ------------------------------------------------------------------ reading the words


def _tesseract(gray: np.ndarray, mode: int, language: str, settings: tuple) -> list[tuple[int, float, str]]:
    import fitz  # PyMuPDF

    with tempfile.TemporaryDirectory(prefix="picture-") as scratch:
        file = Path(scratch) / "strip.png"
        fitz.Pixmap(fitz.csGRAY, gray.shape[1], gray.shape[0], np.ascontiguousarray(gray).tobytes(), 0).save(file)
        done = subprocess.run(
            ["tesseract", str(file), "-", "--dpi", "300", "--psm", str(mode), "-l", language, *settings, "tsv"],
            capture_output=True, text=True, check=True, env=dict(os.environ, OMP_THREAD_LIMIT="1"),
        ).stdout  # fmt: skip
    rows = csv.reader(io.StringIO(done), delimiter="\t", quoting=csv.QUOTE_NONE)
    return [(int(r[6]), int(r[7]) + int(r[9]) / 2, r[11]) for r in rows if len(r) > 11 and r[0] == "5" and r[11].strip()]


def read(cuts: list[np.ndarray], way: tuple) -> list[str]:
    """Each cut read once: they stand one under the other, sixty at a time."""
    wider, higher, contrast, mode, language, settings = way
    out = []
    for first in range(0, len(cuts), 60):
        part = [_scaled(c, round(c.shape[1] * wider), round(c.shape[0] * higher)) for c in cuts[first : first + 60]]
        room = [max(int(2.2 * HIGH * higher), p.shape[0] + int(0.9 * HIGH * higher)) for p in part]
        feet = 30 + np.cumsum(room)
        strip = np.full((feet[-1] + 30, max(p.shape[1] for p in part) + 80), 255, np.uint8)
        for p, foot, h in zip(part, feet, room, strict=True):
            top = foot - h + (h - p.shape[0]) // 2
            strip[top : top + p.shape[0], 40 : 40 + p.shape[1]] = p
        if contrast:
            strip = np.clip((strip.astype(int) - 128) * contrast + 118, 0, 255).astype(np.uint8)
        got = collections.defaultdict(list)
        for x, middle, text in _tesseract(strip, mode, language, settings):
            got[int(np.searchsorted(feet, middle, "right"))].append((x, text))
        out += [" ".join(t for _, t in sorted(got[n])) for n in range(len(part))]
    return out


def lines_of(words: list[Word]) -> list[list[Word]]:
    """The words of each printed line from left to right."""
    out: list[list[Word]] = []
    for w in sorted(words, key=lambda w: w.y0 + w.y1):
        for line in reversed(out[-6:]):
            plain = [x for x in line if x.kind == "w"]
            top = min(x.y0 for x in plain) if plain else line[0].y0 - 1.5
            foot = max(x.y1 for x in plain) if plain else line[0].y1 + 1.5
            if min(w.y1, foot) - max(w.y0, top) > 0.5 * min(w.y1 - w.y0, foot - top):
                line.append(w)
                break
        else:
            out.append([w])
    return [sorted(line, key=lambda w: w.x0) for line in out]


@functools.cache
def _vocabulary() -> tuple[frozenset, dict]:
    """Words of the forms, and the same by length."""
    from src.audit_reports.note_tables import CATALOGUE

    words = {"Cari", "Önceki", "Dönem", "Toplam"}
    for t in json.loads(CATALOGUE.read_text(encoding="utf-8"))["tables"]:
        for text in (t["name"], *(c["label"] for c in t["columns"]), *(r["label"] for r in t["rows"])):
            words.update(re.findall(r"[^\W\d_]{3,}", text))
    sizes = collections.defaultdict(list)
    for w in sorted(words):
        sizes[len(w)].append(w)
    return frozenset(words), dict(sizes)


@functools.cache
def _nearest(word: str) -> str:
    """The form's word a misread one stands for; the word itself when none is near."""
    known, sizes = _vocabulary()
    if word in known or len(word) < 4:
        return word
    near = [w for n in range(len(word) - 2, len(word) + 3) for w in sizes.get(n, ()) if w[0].isupper() == word[0].isupper()]
    best = difflib.get_close_matches(word, near, 1, 0.82)
    return best[0] if best else word


def _name(readings: tuple[str, str]) -> str:
    """A name from its two readings; a word they spell alike stays, another is taken for the form's word near it."""
    known = _vocabulary()[0]
    words = [re.findall(r"[^\W\d_]{3,}", text) for text in readings]
    best = max((0, 1), key=lambda n: sum(1 if w in known else -1 for w in words[n]))
    text = re.sub(r"[^\W\d_]{4,}", lambda m: m[0] if m[0] in words[1 - best] else _nearest(m[0]), readings[best])
    text = re.sub(r"^(1{1,3})\.(?= ?(?:Grup|Aşama|Derece))", lambda m: "I" * len(m[1]) + ".", text)
    return text.strip(" |‘’“”\"'")


def _weight(word: Word, above: int) -> str | None:
    """The risk weight a heading stands for: most readings, the sign before it read as a digit or not."""
    votes = collections.Counter()
    for reading in word.others:
        digits = re.sub(r"\D", "", reading)
        votes.update(x for x in (digits, digits[1:]) if x in _WEIGHTS and int(x) > above)
    return votes.most_common(1)[0][0] if votes else None


def _settle_headings(line: list[Word]) -> None:
    """Headings that hold a percent sign: a row of risk weights, and the (%) beside TP and YP."""
    figures = [w for w in line if w.kind == "w" and w.others and any(figure(t) for t in w.others)]
    if any(re.search(r"\b(?:TP|YP)\b", w.text or "") for w in line):
        for w in figures:
            if sum(re.fullmatch(r"\(\d+\)|\(%\)", t.strip()) is not None for t in w.others) > 3:
                w.text = "(%)"
        return
    weights = [_weight(w, -1) for w in figures]
    if len(figures) < 5 or sum(w is not None for w in weights) < 0.8 * len(figures) or len({"20", "50", "75", "100", "150"} & set(weights)) < 3:
        return
    last = -1
    for w in figures:
        if weight := _weight(w, last):
            w.text, last = "%" + weight, int(weight)


# a date, a band of risk weights, the number of a row ("1.9.4"), "3-12 Ay", "Toplam*12,5": digits, but no figure
_NO_FIGURE = re.compile(r"\d\d[./]\d\d[./]\d\d|%\s*\d+\s*(?:ile|RA)\b|^[1-9](?:\.[1-9]\d?){1,2}\.?$|^\d{1,2}-\d{1,2} [^\W\d_]{2}|[^\W\d_]{3}\W*\d")


def _lettered(text: str) -> bool:
    return len(re.sub(r"[\W\d_]", "", text)) > 3


def read_picture(page, box) -> tuple[list[list[Word]], float]:
    """The printed lines of the picture at `box`, each word with what it says, and the height of a capital."""
    words, gray, capital = words_of(page, box)
    plain = [w for w in words if w.kind == "w"]
    if not plain:
        return [], capital
    said: dict[int, list[str]] = {n: [] for n in range(len(plain))}
    for turn, way in enumerate(WAYS):
        if turn == 2:  # a name needs no seven readings
            said = {n: r for n, r in said.items() if not all(_lettered(t) and not figure(t) for t in r)}
        for n, text in zip(said, read([plain[n].cut for n in said], way), strict=True):
            said[n].append(text)
    for n, readings in said.items():
        votes = collections.Counter(f for f in map(figure, readings) if f)
        digits = float(np.median([sum(c.isdigit() for c in t) for t in readings]))
        if votes.total() < 4 and sum(_NO_FIGURE.search(t) is not None for t in readings) >= 4:
            continue
        if votes.total() >= 4 or (not any(map(_lettered, readings)) and (votes.total() >= 2 or digits >= 3)):
            plain[n].others = readings
            plain[n].text = next((f for f, count in votes.items() if count >= ENOUGH), None)
    lines = lines_of(words)
    names = []
    for line in lines:
        run: list[Word] = []
        for w in [*line, None]:
            named = w is not None and w.kind == "w" and not w.others
            if run and (not named or w.x0 - run[-1].x1 > 1.2 * capital):
                names.append(run)
                run = []
            if named:
                run.append(w)
    cuts = []
    for run in names:
        x0, y0 = (max(0, min(w.dots[n] for w in run) - 3) for n in (0, 1))
        x1, y1 = (max(w.dots[n] for w in run) + 3 for n in (2, 3))
        cuts.append(np.pad(gray[y0:y1, x0:x1], 6, constant_values=255))
    for run, *readings in zip(names, *(read(cuts, way) for way in NAMES), strict=True) if cuts else ():
        run[0].text, run[0].x1 = _name(tuple(readings)), run[-1].x1
        run[0].y0, run[0].y1 = min(w.y0 for w in run), max(w.y1 for w in run)
    for line in lines:
        for w in line:
            w.text = "-" if w.kind == "-" else w.text
        _settle_headings(line)
    return lines, capital


def _foot(line: list[Word], capital: float) -> float:
    """Where the letters of a line stand."""
    figures = [w.y1 for w in line if w.kind == "w" and w.others and not re.search(r"[(),]", w.text or "(")]
    if figures:
        return float(np.median(figures))
    names = [w.y1 - (0.25 * capital if re.search(r"[gjpyçş(),]", w.text or "") else 0) for w in line if w.kind == "w"]
    return float(np.median(names)) if names else max(w.y1 for w in line) + 0.4 * capital


def as_kept(picture: dict, lines: list[list[Word]], capital: float) -> dict:
    """A picture as the file keeps it: for each line its foot, and left, right and text of each word.

    A figure the readings do not agree on has no text, and its readings after it.
    """
    rows = []
    for line in lines:
        said = [[round(w.x0, 1), round(w.x1, 1), w.text, *([w.others] if w.text is None else [])] for w in line if w.text or w.others]
        if said:
            rows.append([round(_foot(line, capital), 1), *said])
    return {**picture, "high": round(capital, 2), "lines": rows}


def unsettled(table: dict) -> list[tuple[int, int]]:
    """Line and place of the figures the readings do not agree on."""
    return [(n, k) for n, (_, *words) in enumerate(table["lines"]) for k, w in enumerate(words) if w[2] is None]


def is_blurred(table: dict) -> bool:
    """True when the readings part so often that those which agree prove nothing either."""
    figures = sum(w[2] is None or figure(w[2]) is not None for _, *words in table["lines"] for w in words)
    return len(unsettled(table)) > max(1, PARTED * figures)


def is_table(table: dict) -> bool:
    """False for a stamp, a chart or the contents of the report, whose figures are page numbers."""
    lines = [[w[2] or "0,0" for w in words] for _, *words in table["lines"]]
    if sum(any("BÖLÜM" in t for t in line) for line in lines) > 1:
        return False
    return any(t == "-" or (figure(t) and re.search(r"[.,%]", t)) for line in lines for t in line) or sum(any(map(figure, line)) for line in lines) >= 3


_USUAL = (  # two names of Fibabanka's movement tables whose y and footnote marks are misread in most quarters
    (re.compile(r"Dönem Sonu Serma.*Katılma Pa.*"), "Dönem Sonu Sermaye Katılma Payı (%)"),
    (re.compile(r"Alışlar ve Sermaye Artırımları\W.*"), "Alışlar ve Sermaye Artırımları"),
)


def _well_named(table: dict) -> dict:
    lines = []
    for foot, first, *rest in table["lines"]:
        for known, name in _USUAL:
            if first[2] and known.fullmatch(first[2]):
                if len(rest) > 1 and len(rest[0][2] or "") == 1 and rest[0][2] != "-" and rest[0][0] - first[1] < 15:
                    rest = rest[1:]  # its "(%)", read as a sign of its own
                first = [*first[:2], name]
        lines.append([foot, first, *rest])
    return {**table, "lines": lines}


@functools.cache
def _file() -> dict:
    return json.loads(KEPT.read_text(encoding="utf-8")) if KEPT.exists() else {}


def tables_of(page, name: str) -> list[dict]:
    """The pictured tables of a page: as kept, or read now. A kept one counts only where this copy of the filing has that picture."""
    there = pictures(page)
    if not there:
        return []
    kept = [t for t in _file().get(name, ()) if t["page"] == page.number + 1]
    out = []
    for p in there:
        same = (t for t in kept if t["size"] == p["size"] and max(abs(a - b) for a, b in zip(t["box"], p["box"])) < 2)
        table = next(same, None)
        if table is None and not kept and can_read():
            table = as_kept(p, *read_picture(page, p["box"]))
            table = None if is_blurred(table) else table
        if table and is_table(table):
            out.append(_well_named(table))
    return out
