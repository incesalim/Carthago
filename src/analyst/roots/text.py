"""The words of a report: sentences under their headings, and the amounts they name.

A bank often says in a sentence what no table shows: that 8 billion of the other
income is a cancelled provision, that the cost of card campaigns more than
doubled. A sentence that prints an amount with last year's beside it is a figure
like any other, and is read as one.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

_LOWER = str.maketrans("IİÂÎÛ", "ıiaiu", "\u0307\u00ad")


def fold(s: str) -> str:
    """Lower case the Turkish way, without circumflexes, one space between words."""
    return " ".join(s.translate(_LOWER).lower().replace("â", "a").replace("î", "i").replace("û", "u").split())


@dataclass(frozen=True)
class Sentence:
    page: int
    heading: str
    text: str


@dataclass(frozen=True)
class Pair:
    """An amount the sentence names, with the comparative it prints beside it. TL thousand."""

    what: str
    now: float
    then: float
    sentence: Sentence


_ENDS = re.compile(r"(?:[mn][aae]kt[ae]d[ıi]r|[dt][ıiuü]r|m[ıiuü]şt[ıiuü]r|m[ae]d[ıi]|[dt][ıiuü](?:lar|ler)?|(?:ıl|il|ul|ül|ın|in|un|ün|an|en|ar|er|ur|ür|ır|ir|maz|mez))[’'”\"]?\)?\s*[.:]?\)?$", re.I)
_HEAD = re.compile(r"(?:ilişkin|hakkında|ilgili|dair)\b.{0,60}?\b(?:bilgi|açıklama|husus|dipnot|olay)\w*|\b(?:husus|olay)lar$", re.I)
_NUMBERED = re.compile(r"\b(?:karşılıklar|giderleri?|gelirleri?)$", re.I)  # a note named without "on", told by its number
_ONLY_MARK = re.compile(r"(?:(?:\d{1,2}|[ivx]{1,5}|[a-zçğ])[.)]\s?){1,4}", re.I)
_TAIL = re.compile(r"[\s:.]*(?:\((?:net|devamı|\*+)\)[\s:.]*)*$", re.I)
_MARK = re.compile(r"^\W*(?:(?:\d{1,2}|[ivx]{1,5}|[a-zçğ])[.)]\s*)+", re.I)
_BREAK = re.compile(r"(?<=[.;])\s+(?=[(“\"]?[A-ZÇĞİÖŞÜ(])")
_OPEN = re.compile(r"(?:\b(?:\d{1,2}|[A-ZÇĞİÖŞÜ]|md|vb|vs|no|nolu|bkz|Ltd|Şti|sn|St|Dr|Inc|Co)|T\.C|A\.Ş|N\.V|S\.A|T\.A\.Ş|A\.O)\.$", re.I)


def _sentences(paragraph: str) -> list[str]:
    out: list[str] = []
    for piece in _BREAK.split(paragraph):
        if out and _OPEN.search(out[-1]):
            out[-1] += " " + piece
        else:
            out.append(piece)
    return [s.strip() for s in out if s.strip()]


def _is_sentence(s: str) -> bool:
    """Whether it ends in a verb; a bracket with last year's figure may follow."""
    return bool(_ENDS.search(re.sub(r"[\s.]*\([^()]*\)[\s.]*$", "", fold(s))))


def _heading(line: str, numbered: bool) -> str:
    """The name of a note if the line is one, else nothing."""
    bare = _TAIL.sub("", _MARK.sub("", line))
    if not 8 < len(bare) < 130 or not bare[0].isupper():
        return ""
    named = (m := _HEAD.search(bare)) and m.end() >= len(bare) - 3
    return bare if named or (numbered or re.match(r"(?:\d{1,2}|[a-zçğ])[.)] ", line)) and _NUMBERED.search(bare) else ""


def _pieces(block: str) -> list[tuple[str, list[str]]]:
    """A block cut where a new note begins: (heading, lines under it)."""
    lines = [line for raw in block.split("\n") if (line := " ".join(raw.split()))]
    out: list[tuple[str, list[str]]] = [("", [])]
    for i, line in enumerate(lines):
        starts = i == 0 or re.search(r"[.:;)]$", lines[i - 1]) or len(lines[i - 1]) < 8
        if starts and (name := _heading(line, i > 0 and bool(_ONLY_MARK.fullmatch(lines[i - 1])))):
            out.append((name, []))
        elif re.match(r"\(\*+\)", line):  # the remark under a table
            out.append(("", [line]))
        else:
            out[-1][1].append(line)
    return out


def sentences(pages: list[list[str]]) -> list[Sentence]:
    """`pages`: the text blocks of each page. Table cells, page headers and bare names are left out."""
    seen = Counter(fold(re.sub(r"\d", "", b)) for blocks in pages for b in set(blocks))
    often = {b for b, n in seen.items() if n > max(5, len(pages) / 8)}
    out: list[Sentence] = []
    heading, open_, opened = "", "", 0
    for no, blocks in enumerate(pages, 1):
        for block in blocks:
            if fold(re.sub(r"\d", "", block)) in often:
                continue
            for name, lines in _pieces(block):
                if name:
                    heading, open_ = name, ""
                if sum(not re.search(r"[^\W\d_]", line) for line in lines) >= 4:
                    continue  # a column of figures: a table
                # the cells of a table and the names of its rows stand in short lines
                while lines and len(lines[0]) < 45 and not (open_ or lines[0].startswith("(*")) and len(lines) > 1 and len(lines[1]) < 45:
                    lines.pop(0)
                text = " ".join(lines)
                if len(text) < 50 and not open_ or sum(ch.isalpha() for ch in text) < 0.5 * len(text):
                    continue
                if sum(len(line) for line in lines if len(line) > 40) < 0.5 * len(text):
                    continue
                text, start = (f"{open_} {text}", opened) if open_ else (text, no)
                open_ = ""
                found = _sentences(text)
                if found and re.search(r"[a-zçğıöşü,]$", found[-1]) and not _is_sentence(found[-1]):
                    open_, opened = found.pop(), start  # goes on in the next block or page
                out += [Sentence(start, heading, s) for s in found if len(s) >= 40 and _is_sentence(s) and not re.search(r"\bdevam[ıi]?\)?$", fold(s))]
    return out


def read_pdf(path: Path) -> list[list[str]]:
    import fitz  # PyMuPDF

    with fitz.open(path) as doc:
        return [[b[4] for b in page.get_text("blocks") if b[6] == 0] for page in doc]


def body(found: list[Sentence], pages: list[list[str]]) -> list[Sentence]:
    """Without the interim activity report at the end: the chairman's view of the world is not a note."""
    last = int(0.6 * len(pages))
    first = next((no for no, blocks in enumerate(pages, 1) if no > last and any(len(b) < 200 and "faaliyet rapor" in fold(b) for b in blocks)), len(pages) + 1)
    return [s for s in found if s.page < first]


# --------------------------------------------------------------- amounts
_NUMBER = r"\(?-?\d{1,3}(?:[.,]\d{3})+\)?|\(?-?\d+(?:[.,]\d{1,2})?\)?"
_AMOUNT = re.compile(rf"(?<![\d.,%])({_NUMBER})\s*(milyar|milyon|bin)?\s*(?:TL|Türk Lirası|TRY)\b", re.I)
_BESIDE = re.compile(r"[(\[–-]?\s*(?:1 ocak\s*[–-]\s*)?(?:\d{1,2}[ .](?:\w+|\d{1,2})[ .]\d{4}|önceki dönem)[^()]{0,30}$", re.I)
_TIMES = {"milyar": 1e6, "milyon": 1e3, "bin": 1.0}


def number(printed: str) -> float:
    s = printed.strip("()")
    s = re.sub(r"[.,](?=\d{3}(?!\d))", "", s).replace(",", ".")
    return -float(s) if printed.startswith("(") and printed.endswith(")") else float(s)


def amounts(text: str, unit: float) -> list[tuple[int, int, float]]:
    """(start, end, TL thousand) of every amount of lira; `unit` is what one printed lira stands for in the report."""
    out = []
    for m in _AMOUNT.finditer(text):
        try:
            out.append((m.start(), m.end(), number(m[1]) * (_TIMES[m[2].lower()] if m[2] else unit)))
        except ValueError:
            continue
    return out


_CUT = re.compile(r"[;]|\bve (?=(?:toplam )?\(?\d)|, (?=(?:toplam )?\(?\d)|\.\s")
_TIDY = (
    (re.compile(r"\([^()]*\d{4}[^()]*\)"), " "),
    (re.compile(rf"(?:{_NUMBER})\s*(?:milyar|milyon|bin)?\s*(?:TL|Türk Lirası)(?:['’´`]\s?\w{{1,7}}\b)?", re.I), " "),
    (re.compile(r"\b(?:tutarında(?:ki)?|lik|lık|olarak|içermektedir|oluşmaktadır)\b", re.I), " "),
    (re.compile(r"\(\*+\)|\*+"), " "),
    (re.compile(r"\s+([,.;:])"), r"\1"),
    (re.compile(r"\s+"), " "),
)


def _name(text: str) -> str:
    for what, by in _TIDY:
        text = what.sub(by, text)
    text = re.sub(r"^(?:s?[iıuü]n?[iıuü]?|[dt][iıuü]r|l[iı]k)\b\s*(?:ise\b)?|\(\s*\d.*$|\s(?:ve|ile)$", "", text.strip(" ,.;:–-’'")).strip(" ,.;:–-’'")
    return text[1:] if text.startswith("(") and ")" not in text else text


def pairs(s: Sentence, unit: float) -> list[Pair]:
    """Amounts with the comparative printed beside them, each with the words that say what it is."""
    found = amounts(s.text, unit)
    groups, here = [], []  # amounts of this period, then the bracket with as many of the earlier one
    for at in found:
        opening = s.text.rfind("(", 0, at[0])
        closed = s.text.find(")", opening) < at[0] if opening >= 0 else True
        beside = not closed and _BESIDE.search(s.text[opening: at[0]]) or _BESIDE.search(s.text[max(0, at[0] - 45):at[0]]) and here
        if beside and here:
            groups[-1][1].append(at) if groups and groups[-1][0] is here else groups.append((here, [at]))
        elif not closed and groups and groups[-1][0] is here:
            groups[-1][1].append(at)
        else:
            if groups and groups[-1][0] is here:
                here = []
            here.append(at)
    out: list[Pair] = []
    for now, then in groups:
        if len(then) > 1 and len(now) != len(then):
            continue
        for (a0, a1, x), (_, b1, y) in zip(now[-len(then):], then):
            last = len(then) == 1
            close = s.text.find(")", b1)
            end = (close + 1 if 0 <= close - b1 < 20 else b1) if last else a1
            later = [at[0] for at in found if at[0] >= end]
            after = _name(_CUT.split(s.text[end: later[0] if later else len(s.text)])[0])
            before = _name(_CUT.split(s.text[:a0])[-1])
            opening = s.text.find("(", a1)
            middle = _name(s.text[a1: opening]) if last and opening > 0 else ""
            # a list names each amount after it ("124 TL'si (369 TL) iptallerden"); a single amount is told by its sentence
            listed = len(now) > 1 or len([1 for g, _ in groups if g]) > 1
            words = [middle, after] if listed and len(middle + after) > 2 else [before, middle, after]
            name = " ".join(w for w in words if w)
            out.append(Pair(name if len(name) < 260 else "…" + name[-260:].split(" ", 1)[1], x, y, s))
    return out


# ------------------------------------------------------------- what is new
_DROP = re.compile(r"\d+|\b(?:ocak|şubat|mart|nisan|mayıs|haziran|temmuz|ağustos|eylül|ekim|kasım|aralık)\b|[^\w\s]")


def skeleton(s: str) -> str:
    """The sentence without figures, dates and punctuation."""
    return " ".join(_DROP.sub(" ", fold(s)).split())


def _words(s: str) -> frozenset[str]:
    return frozenset(w[:6] for w in skeleton(s).split() if len(w) > 2)


def new_sentences(now: list[Sentence], before: list[list[Sentence]], alike: float = 0.6) -> list[Sentence]:
    """Sentences no earlier report prints, in these or nearly these words."""
    old = [_words(s.text) for report in before for s in report]
    index: dict[str, set[int]] = {}
    for i, words in enumerate(old):
        for w in words:
            index.setdefault(w, set()).add(i)
    out, seen = [], set()
    for s in now:
        if "(*)" in s.text[1:]:  # a remark that ran on from the cells above it
            s = Sentence(s.page, s.heading, s.text[s.text.rindex("(*)"):])
        words = _words(s.text)
        if len(words) < 6 or words in seen:
            continue
        seen.add(words)
        shared = Counter(i for w in words for i in index.get(w, ()))
        if not any(n / len(words | old[i]) >= alike for i, n in shared.most_common(8)):
            out.append(s)
    return out


# What a new sentence has to be about to be worth a look, most telling first.
_MATTERS = (
    (3, r"serbest karşılı|muhtemel risk.{0,40}karşılı|şartlı (?:görüş|sonuç)|sınırlı olumlu|olumsuz görüş"),
    (3, r"(?:içsel derecelendirme|standart yaklaşım|yöntem|politika|tahmin|model|metodoloji)\w* .{0,80}(?:geçiş yap|geçil|değişikli[kğ]|değiştiril|güncellen|revize)"),
    (3, r"(?:birleş|devralın|devral[ıi]n|devred|bölün|hisse devri|pay devri|tasfiye).{0,160}(?:karar|tamamlan|onay|izin|tescil)"),
    (2, r"(?:idari para ceza|rekabet kurul|soruşturma|dava).{0,200}(?:tl|karar|ceza|açıl)"),
    (2, r"(?:donuk|takipteki|tahsili gecik|tahsili şüpheli|zarar niteliğ).{0,200}(?:sat[ıi]ş|sat[ıi]l|devred|kayıttan düş|temlik).{0,200}\d"),
    (2, r"sermaye(?:si|sinin|yi)? .{0,80}(?:art[ıi]r|yükselt)|ilave ana sermaye|katkı sermaye"),
    (2, r"(?:ihraç|itfa|erken itfa|geri çağır).{0,120}(?:gerçekleştir|yap[ıi]l|tamamlan)"),
    (2, r"(?:sınıfland[ıi]r|yeniden sınıf|aktar[ıi]l).{0,140}(?:değişikli|\d tl|milyon)"),
    (2, r"(?:tahmini enflasyon|enflasyon tahmin|tüfe tahmin).{0,160}%|%.{0,40}enflasyon tahmin"),
    (1, r"(?:iptal|geri çevr|ters çevr|sat[ıi]ş kar|sat[ıi]ş kâr|değer düşü).{0,160}\d tl|\d tl.{0,120}(?:iptal|geri çevr|sat[ıi]ş)"),
    (1, r"(?:kurul|bddk|bankacılık düzenleme).{0,40}kararı.{0,200}(?:uygulan|istina|itibar|yürürlü)"),
)
_VERB = re.compile(r"(?:[dt][iıuü]r|m[iıuü]ş|maktad|ecek|acak|[dt][iıuü])(?:lar|ler)?\W*(?:\([^()]*\)\W*)?$")
_DULL = re.compile(r"^[a-zçğış]\) |para politikası|politika faizi|jeopolitik|küresel ekonomi|enflasyon raporu|orta vadeli program|uluslararası para fonu|tasfiye halinde|görev(?:ine|inden|e|den) (?:ata|ayr|başla)|atanm[ıi]ş|genel müdür yardımcı|bulunmamaktad[ıi]r\.?$|açıklamalar$|tabloda (?:yer|sunul|göster)")


def worth(s: Sentence) -> int:
    """How much a sentence no earlier report prints promises; 0 is not worth a look."""
    text = fold(s.text)
    if _DULL.search(text) or not _VERB.search(text):
        return 0
    after = re.search(r"bilanço (?:sonrası|tarihinden sonra)", fold(s.heading))
    return max(3 if after else 0, max((w for w, what in _MATTERS if re.search(what, text)), default=0))
