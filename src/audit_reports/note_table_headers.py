"""What a printed footnote-table heading means.

Part of the footnote reader (`note_tables.py`). The reader never assumes a
column order: a figure is accepted only under the heading the bank printed
above it. This module turns heading text into comparable facts (period,
currency, maturity bucket, loan group, risk weight, total) and decides which
lines above a table are its heading.

Everything here works on Turkish filings and on the filing alone.
"""

from __future__ import annotations

import functools
import re

TR = str.maketrans("şğüöçâîûı", "sguocaiui")

STOP = {"ve", "veya", "ile", "icin", "iliskin", "olan", "diger", "bu", "de", "da", "the", "bilgiler"}

_MONTHS = "ocak şubat mart nisan mayıs haziran temmuz ağustos eylül ekim kasım aralık".split()

MON = "ocak subat mart nisan mayis haziran temmuz agustos eylul ekim kasim aralik".split()

UNIT = {"gun": 1, "ay": 30, "yil": 360}

DASH = {"-", "–", "—", "--"}

# one name written two ways: "Yurt içi" and "Yurtiçi", "T.C. Merkez Bankası" and "TCMB"
_WRITTEN = (
    (re.compile(r"\byurt (ici|disi)"), r"yurt\1"),
    (re.compile(r"\btcmb\b|\bmerkez bnk\b"), "merkez bankasi"),
    (re.compile(r"\buls\W+ve hab\b"), "ulastirma haberlesme"),
    (re.compile(r"\begt\b"), "egitim"),
    (re.compile(r"\blidite\b"), "likidite"),  # FIBA
    (re.compile(r"\bk/z(\W?a)?\b"), "kar zarara"),
    (re.compile(r"\bf\. ?v\b\.?|\bfv\b"), "finansal varliklar"),
    (re.compile(r"\bm\. ?d\b\.?"), "menkul degerler"),
)


def low(t):
    """Lower case without Turkish diacritics."""
    return str(t).lower().replace("i̇", "i").translate(TR)


def unglued(text: str) -> str:
    """ "TeminatMektupları" -> "Teminat Mektupları": a file that keeps no blanks between the words (SKBNK 2023Q2)."""
    return re.sub(r"(?<=[a-zçğıöşü]{2})(?=[A-ZÇĞİÖŞÜ][a-zçğıöşü])", " ", text)


_THOUSANDS = r"[(-]?\d{1,3}(?:\.\d{3})*"
BROKEN = re.compile(rf"({_THOUSANDS})(\. | \.)(\d{{3}}(?:\.\d{{3}})*\)?)")


def figure(m: re.Match) -> float:
    """The number whose halves BROKEN found."""
    return (-1 if m[1][0] in "(-" else 1) * float(re.sub(r"\D", "", m[1] + m[3]))


_MIXED = re.compile(r"\(?-?\d{1,3}(?:[.,]{1,2}\d{3})+\)?")


def odd_marks(text: str) -> float | None:
    """"3.872,238", "(33.,639)", "158..727": amounts whose marks the bank mixed or printed twice. None for any other number."""
    if not _MIXED.fullmatch(text) or not ({".", ","} <= set(text) and len(re.findall(r"\d{3}(?!\d)", text)) > 1 or re.search(r"[.,]{2}", text)):
        return None
    return (-1 if text[0] in "(-" else 1) * float(re.sub(r"\D", "", text))


_GLUED_PAIR = re.compile(r"(\(?\d{1,3}(?:([.,])\d{3})+\)?)(\(?\d{1,3}(?:\2\d{3})+\)?)")


def parted(word: tuple) -> tuple[tuple, tuple] | None:
    """The two figures of a word like "304.009.803120.914.499", each with its share of the width."""
    left, right, text = word[:3]
    m = _GLUED_PAIR.fullmatch(text)
    if not m:
        return None
    cut = left + (right - left) * len(m[1]) / len(text)
    return (left, cut, m[1]), (cut, right, m[3])


def mended(words: list[tuple]) -> list[tuple]:
    """"88. 459", "7 .322.171": a blank printed inside a number; its two halves (left, right, text) become one word.

    The first word of a line stays as it is: "1. 100" may be a row's own number.
    """
    out: list[tuple] = []
    for w in sorted(words):
        a = out[-1] if len(out) > 1 else None
        m = a and -0.5 <= w[0] - a[1] < 3.5 and BROKEN.fullmatch(f"{a[2]} {w[2]}")
        if m:
            out[-1] = (a[0], w[1], f"{m[1]}.{m[3]}")
        else:
            out.append(w)
    return out


@functools.lru_cache(None)
def toks(s):
    """Word stems of a row name or heading; outline numbers and filler words dropped."""
    s = str(s).lower().replace("i̇", "i").translate(TR)
    s = re.sub(r"^\s*[\divx]+[\.\)]\s*(\d+[\.\)])*", "", s)
    for written, meant in _WRITTEN:
        s = written.sub(meant, s)
    return frozenset(w[:6] for w in re.findall(r"[a-z]{2,}|\d+", s) if w not in STOP) or frozenset(
        re.findall(r"[a-z]{2,}", s)
    )


# what a row name says besides naming the row: "(3, 6, 9 ve 12 nci satırların toplamı)", "(Tahsil edilen tutarlar ve kur
# farkı)", "TAAHHÜTLER (5.3.1)", "14 Toplam risk tutarı"; one word in brackets ("Net", "Brüt") does name it
_REMARK = re.compile(
    r"\((?=[^)]*(?:\bsat[ıi]r|[IVX]\s*\+|\d\s*\+|[^\W\d_]{3,}[\W\d]+[^\W\d_]{3,}))[^)]*(?:\)|$)"
    r"|(?<=\s)\(?(?:[IVX]+|\d+)(?:[.,/-](?:[IVX]+|\d+))+\.?\)?[\s-]*$"
    r"|^\s*\d{1,2}\s+(?=[^\W\d_])(?!(?:ay|gün|yıl|hafta|" + "|".join(_MONTHS) + r")\w*\b)",
    re.I,
)


@functools.lru_cache(None)
def bare(name: str) -> str:
    """A row name without its remarks."""
    return re.sub(r"\s+", " ", _REMARK.sub(" ", name)).strip() or name


@functools.lru_cache(None)
def _starts(s):
    return frozenset(w[:2] for w in toks(s))


@functools.lru_cache(None)
def sim(a, b):
    """Similarity of two row names, 0 to 1; "Tic. Kur." counts as "Ticari Kuruluşlar"."""
    starts = _starts(b)
    if starts.isdisjoint(_starts(a)):  # neither a shared word nor an abbreviation is possible
        return 0.0
    A, B = toks(a), toks(b)
    i = len(A & B)
    ra, rb = A - B, B - A
    if ra and rb:
        for x in ra:
            if (
                x[:2] in starts
                and len(x) >= 2
                and x.isalpha()
                and any(len(y) >= 3 and (y.startswith(x) or x.startswith(y)) for y in rb)
            ):
                i += 0.9
    if not i:
        return 0.0
    # abbreviations: "Tic. Kur." vs "Ticari Kuruluşlar"
    return min(1.0, 2 * i / (len(A) + len(B)))


def bucket(t):
    """Maturity bucket of a heading: "<90", ">360", "vadesiz" ...; None when it names none."""
    t = low(t)
    t = re.sub(r"[*()]+|\bmaddesi\b", " ", t)
    if "vadesiz" in t:
        return "vadesiz"
    if "birikimli" in t:
        return "birikimli"
    if "ihbarli" in t:
        return "ihbarli"
    if "faizsiz" in t or "kar paysiz" in t or "karpaysiz" in t:
        return "faizsiz"
    if "dagitilam" in t:
        return "dagitilamayan"
    m = re.findall(r"(\d+)\s*(gun|ay|yil)?", t)
    m = [(int(a), b) for a, b in m if int(a) <= 12]
    if not m or not re.search(r"gun|ay[^r]|ay$|yil", t):
        return None
    u = [b for _, b in m if b]
    a, b = m[-1]
    b = b or (u[-1] if u else None)
    if not b:
        return None
    up = bool(re.search(r"ustu|uzeri|uzun|fazla", t))
    hasand = re.search(r"dan kisa|dan az", t)
    d = a * UNIT[b]
    d = 360 if d in (360, 365) else d
    if up and not hasand:
        return f">{d}"
    return f"<{d}"


CUR = [
    ("tp+yp", r"tp ?\+ ?yp"),
    ("tp", r"\btp\b|\btl\b|turk parasi|turk lirasi"),
    ("dyp", r"diger yp|diger yabanci|diger doviz"),
    ("eur", r"\beuro\b|\beur\b|\bavro\b"),
    ("usd", r"\busd\b|abd dolari|\bdolar"),
    ("yen", r"\byen\b"),
    ("yp", r"\byp\b|yabanci para"),
]


def currency(t):
    """Currency named by a heading; "Milyon Türk Lirası" over all columns is their unit (COLENDI)."""
    t = re.sub(r"\b(bin|milyon)\s+(turk lirasi|tl)\b", " ", low(t))
    for k, p in CUR:
        if re.search(p, t):
            return k


# "Geçmiş Dönem" as a heading; not "Denetimden Geçmiş / Dönem", not "Geçmiş Dönem Kârı",
# nor the names of two columns of the equity statement side by side, "Geçmiş Dönem | Dönem Net"
PAST = re.compile(r"(?<!denetimden )\bgecmis donem\b(?!\W*((donem\W+)?net\b|kar|zarar))")


DATE = re.compile(rf"(?<!\d)(\d{{1,2}})(?:[./\s]+(\d{{1,2}})[./\s]+|\W*({'|'.join(MON)})[./\s]*)(20\d\d)(?!\d)")


def current_years(lines: dict[int, str]) -> dict[int, int]:
    """Line → year of each short line "Cari Dönem Sonu: 31 Aralık 2024" of a page."""
    ends: dict[int, int] = {}
    for k, text in lines.items():
        text = low(text)
        years = {int(when[3]) for when in DATE.findall(text) if int(when[0]) > 1}
        dated = re.match(r"cari donem( sonu)?\W*\d{1,2}[ ./]+\w+[ ./]+20\d\d", text)  # the numbers of the columns may follow (DENIZ)
        if (dated or len(text.split()) < 9 and re.match(r"cari donem\b", text)) and len(years) == 1:
            ends[k] = min(years)
    return ends


def years_before(lines: dict[int, str], page_above: dict[int, str] | None = None) -> set[int]:
    """Such lines where the same is said of 2025 above, or on the page above: the prior period's table (AKBNK, ODEA, DENIZ)."""
    ends = current_years(lines)
    above = {*current_years(page_above or {}).values()}
    return {k for k, year in ends.items() if any(j < k and other == year + 1 for j, other in ends.items()) or year + 1 in above}


def dated_alone(lines: dict[int, str], page_above: dict[int, str], end: tuple[int, int] | None) -> dict[int, str]:
    """Lines that are nothing but a day → the period that ends on it, for a table whose own heading names none.

    ODEA prints the same table on two pages, "31 Aralık 2021" over one and "31 Aralık 2020" over the other. A page
    header with the wrong year is the bank's slip: the other page must say the day of the report in the same way.
    """
    def alone(page: dict[int, str]) -> dict[int, tuple[int, int]]:
        out = {}
        for ln, text in page.items():
            when = DATE.fullmatch(low(text).strip(" .:"))
            if when:
                out[ln] = (int(when[4]), int(when[2] or MON.index(when[3]) + 1))
        return out

    here, before = alone(lines), set(alone(page_above).values())
    return {
        ln: "cari" if when >= end else "onceki"
        for ln, when in here.items()
        if end and (when >= end or end in before or any(x == end and j < ln for j, x in here.items()))
    }


_SHORT_DATE = re.compile(rf"\b(\d\d?)[./-]({'|'.join(m[:3] for m in MON)})[./-](?:20)?(\d\d)\b")  # "31.Ara.21" (BURGAN)


def periodof(t, end):
    """'cari' / 'onceki' from words or printed dates; end=(year,month) of the filing"""
    # the own funds table's second column holds amounts under the rule of before 1/1/2014: no period of the report
    # and its last rows name the years of a passing rule, "1 Ocak 2018 ve 1 Ocak 2022 arasında"
    t = re.sub(r"\b0?1[./]0?1[./]2014\b|\b0?1([./]0?1[./]| [Oo]cak )20\d\d ve 0?1([./]0?1[./]| [Oo]cak )20\d\d aras", " ", t)
    # "Önceki" above "Dönem", with a neighbour's "Cari Dönem" on the second line
    t = PAST.sub("onceki donem", re.sub(r"onceki cari donem donem", "onceki donem", low(t)))
    t = _SHORT_DATE.sub(lambda m: f"{m[1]}.{[x[:3] for x in MON].index(m[2]) + 1}.20{m[3]}", t)
    w = re.findall(
        r"cari donem|onceki donem", re.sub(r"cari (ve|ile) onceki donem", "cari donem onceki donem", t)
    )
    s = {x.split()[0] for x in w}
    if len(s) == 1:
        return s.pop()
    if len(s) > 1:
        return "iki"
    if end:
        ds = [(int(y), MON.index(m) + 1) for m, y in re.findall(r"(%s)\s*(20\d\d)" % "|".join(MON), t)] + [
            (int(y), int(m)) for m, y in re.findall(r"\d{1,2}[./](\d{1,2})[./](20\d\d)", t)
        ]
        if ds:
            last = max(ds)
            return (
                "iki"
                if last >= end and min(ds)[0] < last[0] and end[1] == 12
                else "cari"
                if last >= end
                else "onceki"
            )
    return None


GRP = [
    ("nakdi", r"(?<!gayri)(?<!g\.)(?<!g )(?<!g\. )(?<!gayri )\bnakdi"),
    ("gnakdi", r"gayrinakdi|gayri nakdi|g\.? ?nakdi"),
    ("g3", r"\biii\. ?grup|imkani sinirli"),
    ("g4", r"\biv\. ?grup|supheli"),
    ("g5", r"\bv\. ?grup|zarar nitelig"),
    ("s1", r"\b(1|i|birinci)\.? ?asama|\basama ?(1|i)\b"),
    ("s2", r"\b(2|ii|ikinci)\.? ?asama|\basama ?(2|ii)\b"),
    ("s3", r"\b(3|iii|ucuncu)\.? ?asama|\basama ?(3|iii)\b"),
    ("l1", r"\b(1|i|birinci)\.? ?seviye|\bseviye ?(1|i)\b"),
    ("l2", r"\b(2|ii|ikinci)\.? ?seviye|\bseviye ?(2|ii)\b"),
    ("l3", r"\b(3|iii|ucuncu)\.? ?seviye|\bseviye ?(3|iii)\b"),
    ("%", r"\(%\)|^\W*%\W*$|oran[ıi]? ?%|donem %$"),
]


def group(t):
    """Loan group or cash/non-cash split named by a heading."""
    t = low(t)
    if sum(bool(re.search(p, t)) for k, p in GRP if k in ("g3", "g4", "g5")) > 1:
        return None  # a merged heading names several groups
    for k, p in GRP:
        if re.search(p, t):
            return k


_FILLER = re.compile(  # stands in the heading of every risk class and tells none of them apart
    r"risk siniflari\s*(\(\W*\d?\W*\))*|sarta\W+bagli\W+olan(\W+ve)*(\W+olmayan)*(\W+ve)?"
)


ONE_NAME = (  # one thing, two names over a column
    (re.compile(r"\b(donuk|takipteki) alacak\w*"), "takipteki krediler"),
    (re.compile(r"\brat\b"), "risk agirlikli tutar"),
    (re.compile(r"\b(3|iii|ucuncu)\W* ?asama\W+(bkzk\b|((beklenen )?(kredi )?zarar )?karsilik\w*)"), "ozel karsilik"),
)


def coltoks(t):
    """The remaining words of a heading, for headings that are plain names."""
    t = _FILLER.sub(" ", low(t))
    for written, meant in ONE_NAME:
        t = written.sub(meant, t)
    return frozenset(
        {"digerleri": "diger"}.get(w, w)
        for w in toks(t)
        if w not in ("cari", "onceki", "donem", "tutar", "tp", "yp") and not w.isdigit()
    )


def attrs(t, end=None):
    """Everything a printed or catalogue column heading states, as one dict."""
    rw = re.search(r"%\s?(\d+)|\b(\d+)\s?%", t)
    a = dict(
        weight=(rw[1] or rw[2]) + ("i" if "ipote" in low(t) else "") if rw else None,
        period=periodof(t, end),
        currency=currency(t),
        bucket=bucket(t),
        group=group(t),
        tokens=coltoks(t),
        text=t.strip(),
    )
    if a["weight"] and a["weight"] != "50i":
        a["weight"] = a["weight"].rstrip("i")
    a["ambiguous"] = bool(
        re.search(r"\b(tp|tl)\b", low(t)) and re.search(r"\byp\b", low(t)) and a["currency"] == "tp"
    )
    a["total"] = bool(re.search(r"\btoplam$", low(t).strip(" *()"))) and not a["currency"] and not a["bucket"]
    return a


HW = re.compile(
    r"^(tp|yp|tl|cari|onceki|donem|aya|ay|yil|yila|yildan|gun|kadar|ve|uzeri|ustu|uzun|toplam|nakdi|gayrinakdi|euro|usd|abd|dolari|diger|vadesiz|birikimli|%|"
    + "|".join(MON)
    + r")\W*$"
)


def amounts_follow(toksx) -> bool:
    """Whether a line is a row name followed only by small figures in columns of their own.

    In a report in million TL the first rows of a table may print nothing above 999
    ("Doğrudan Krediler 974 93 795 54"): few digits alone do not make a line a heading.
    Column numbers ("1 2 3 4"), weights in rising order, percentages, years and note marks do.
    """
    order = sorted(toksx)
    first = 1 + max((i for i, t in enumerate(order) if re.search(r"[^\W\d_]", t[2])), default=len(order))
    while first < len(order) - 1 and (
        re.fullmatch(r"20\d\d|\([*+/\-–]+\)|\*+|\(\d{1,2}(\.\d{1,2})+\.?\)", order[first][2])
        or len(order) - first > 2
        and (re.fullmatch(r"%\d{1,3}", order[first][2]) or re.fullmatch(r"\(\d{1,2}\)", order[first][2]) and order[first][0] - order[first - 1][1] < 8)
    ):
        # "Cari Dönem (Net): 30 Eylül 2026   1   1   1", "Karşılık (-)   40   74", "4.2.2 Diğer (5.4.12)   7   7   2   2",
        # "Diğer (2)   -299   -99", "ABD Doları   %10   (58)   (121)"
        first += 1
    tail = [t for _, _, t in order[first:]]
    if not tail or not all(t in DASH or re.fullmatch(r"\(?-?\d{1,3}\)?", t) for t in tail):
        return False
    if order[first][0] - order[first - 1][1] < 8 or order[first - 1][2] == "Rapor":  # "… Finansal Rapor   25"
        return False
    n = [int(re.sub(r"\D", "", t)) for t in tail if t not in DASH]
    rising = len(n) > 3 and all(a < b for a, b in zip(n, n[1:])) and (n[-1] - n[0] < len(n) or all(x % 5 == 0 for x in n))
    top = max(n, default=0)
    if len(n) < 3 and n[:1] == [1] and top < 3 and all(re.fullmatch(r"\(\d\)", t) for t in tail):  # note marks
        return False
    return bool(n) and not rising and not (len(n) > 2 and top > 1 and n == [*range(1, top + 1)] * (len(n) // top))


def headerlike(toksx):
    """a printed line that only names columns or a period: header words plus date digits"""
    w = [low(t) for _, _, t in toksx]
    if not w or sum(x in DASH for x in w) >= 2 and not re.search(r"\b20\d\d\b", " ".join(w)):
        return False
    if amounts_follow(toksx) or len(w) > 2 and w[-1] in DASH and re.fullmatch(r"\d(\.\d{1,2})+\.?", w[0]):  # "2.9 Diğer  -" (DUNYAK)
        return False
    al = [x for x in w if re.search("[a-z]", x)]
    num = [x for x in w if re.fullmatch(r"[\d.,/()\-*%]+", x)]
    if any(re.search(r"\d{1,3}([.,]\d{3})+", x) and not re.search(r"[./]20\d\d", x) for x in num):
        return False
    half = len(w) // 2
    if len(al) >= 4 and w[:half] == w[half:] and all(re.fullmatch(r"\(\d\)", x) for x in num):
        return True  # "Gelir tablosu Özkaynak (1) Gelir tablosu Özkaynak (1)": the marks of a footnote are no figures (EXIM, ATBANK)
    if (
        len(w) <= 12
        and re.search(r"cari donem\b.*\bonceki donem", " ".join(w))
        and not re.search("hakkinda|arasinda|aciklama", " ".join(w))
    ):
        return True
    if re.match(r"^\W*(cari|onceki) donem\W*(\d{1,2} [a-z]+ 20\d\d|\d\d[./]\d\d[./]20\d\d)", " ".join(w)):
        return True
    if (
        periodof(" ".join(w), (2025, 12))
        and len(w) <= 10
        and all(
            re.sub(r"\D", "", x) == ""
            or int(re.sub(r"\D", "", x)) <= 31
            or 2000 < int(re.sub(r"\D", "", x)) < 2100
            or re.search(r"[./]20\d\d", x)
            for x in num
        )
        and w[0] not in ("onceki", "cari")
        and "(net)" not in w
    ):
        return True
    if sum(bool(re.fullmatch(r"%\d{1,3}|\d{1,3}%", x)) for x in num) >= 3:
        return True
    if not al:
        return (
            bool(num)
            and all(re.fullmatch(r"\(?%?\d{1,4}%?\)?|\d{1,2}[./]\d{1,2}[./]20\d\d\W*", x) for x in num)
            and any(re.search(r"20\d\d|%", x) for x in num)
        )
    if any(re.fullmatch(r"\d+", x) and not (int(x) <= 31 or 2000 < int(x) < 2100) for x in num):
        return False
    return sum(bool(HW.match(x)) for x in al) >= 0.6 * len(al)


def phrases(toksx, gap=5.5):
    """Join words into printed phrases by the gaps between them."""
    P = []
    for a, b, t in sorted(toksx):
        g = min(gap, max(2.6, 0.8 * (b - a) / max(1, len(t))))
        if P and low(t).startswith("donem") and low(P[-1][2]).endswith(("cari", "onceki")):
            g = 8  # SKBNK sets the two words of "Önceki  Dönem" wide apart
        if (
            P
            and a - P[-1][1] <= g
            and not (
                re.match(r"\d", t)
                and re.search(r"^\d+ ?[-–] ?\d+ (Ay|Yıl|ay|yıl)$|[Kk]adar$|[Vv]adesiz$", P[-1][2])
            )
        ):
            P[-1][1] = max(P[-1][1], b)
            P[-1][2] += " " + t
        else:
            P.append([a, b, t])
    return P


OUT = re.compile(
    r"^\s*(\(?[a-zçğıöşü]{1,2}[.)]|\(?[ivx]{1,5}[.)]|[IVX]{1,5}\.|\d+(\.\d+)*[.)]?|\(\*+\))\s*[A-ZÇĞİÖŞÜa-zçğıöşü]"
)


def _is_group_name(text: str, words: list, left: float) -> bool:
    """ "Finansal varlıklar:", printed in the column of the names."""
    return text.rstrip().endswith(":") and len(text) <= 60 and not OUT.match(text) and max(w[1] for w in words) < left - 2


def headerlines(ls, Lp, W, f, left=0, most=9):
    """walk up from the first figure; stop at the title or running text that is not part of the header"""
    out = []
    waiting = sorted(ls, reverse=True)
    for k, l in enumerate(waiting):
        t = Lp[l][0]
        ended = t.rstrip().endswith((":", ".")) and not t.rstrip().endswith("T.C.")  # "… Satın Alınan Çekler) ve T.C." goes on below (EXIM)
        if re.search(
            "ifade edil|bin turk lirasi|konsolide|konsolide olmayan|finansal rapor|anonim (sirket|ortaklig)|a\\.s\\.$|(devami)$",
            low(t).strip(" )"),
        ):
            return out[::-1], []
        if out and re.match(r"ilgili (hafta|tarih)", low(t)):
            return out[::-1], []  # the weeks of the lowest and highest liquidity ratio date no column of the table below (TSKB)
        ok = l in W and headerlike(W[l])
        if (
            not ok
            and len(t.strip()) <= 28
            and t.rstrip().endswith(":")
            and re.match("turk para|yabanci para|tl|yp|tp|doviz", low(t))
        ):
            continue
        if not ok and not out and l in W and _is_group_name(t, W[l], left) and any(
            x in W and headerlike(W[x]) and max(w[1] for w in W[x]) > left for x in waiting[k + 1 : k + 5]
        ):
            continue  # "Finansal varlıklar:" between the heading and the first row (ANADOLU)
        if not ok:
            if (
                l in W
                and max(x[1] for x in W[l]) < left - 2
                and not periodof(t, None)
                and not OUT.match(t)
                and not ended
            ):
                continue
            long = max((len(x[2]) for x in phrases(W.get(l, []))), default=len(t))
            nper = len(re.findall("cari|onceki", low(t)))
            if (
                (
                    OUT.match(t)
                    and not re.match(r"^\s*\d{1,2}[./]\d{1,2}[./]20", t)
                    and not re.match(r"^\s*\d{1,2} (%s)" % "|".join(MON), low(t))
                    and not re.match(r"^\s*\d+\s*(ay|g|y)", low(t))
                    and not re.match(r"^\s*(III|IV|V|II|I)\.? ?[Gg]rup", t)
                    and not re.match(r"^\s*1\. ?[Ss]eviye\b.*\b2\. ?[Ss]eviye", t)
                )
                or ended
                or (long > 70 and nper < 2)
                or len(out) >= most
            ):
                return out[::-1], [l]
        out.append(l)
    return out[::-1], []
