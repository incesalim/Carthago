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

MON = "ocak subat mart nisan mayis haziran temmuz agustos eylul ekim kasim aralik".split()

UNIT = {"gun": 1, "ay": 30, "yil": 360}

DASH = {"-", "–", "—", "--"}


def low(t):
    """Lower case without Turkish diacritics."""
    return str(t).lower().replace("i̇", "i").translate(TR)


@functools.lru_cache(None)
def toks(s):
    """Word stems of a row name or heading; outline numbers and filler words dropped."""
    s = str(s).lower().replace("i̇", "i").translate(TR)
    s = re.sub(r"^\s*[\divx]+[\.\)]\s*(\d+[\.\)])*", "", s)
    return frozenset(w[:6] for w in re.findall(r"[a-z]{2,}|\d+", s) if w not in STOP) or frozenset(
        re.findall(r"[a-z]{2,}", s)
    )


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
    """Currency named by a heading."""
    t = low(t)
    for k, p in CUR:
        if re.search(p, t):
            return k


# "Geçmiş Dönem" as a heading; not "Denetimden Geçmiş / Dönem", not "Geçmiş Dönem Kârı"
PAST = re.compile(r"(?<!denetimden )\bgecmis donem\b(?!\W*(net\W+)?(kar|zarar))")


def periodof(t, end):
    """'cari' / 'onceki' from words or printed dates; end=(year,month) of the filing"""
    # "Önceki" above "Dönem", with a neighbour's "Cari Dönem" on the second line
    t = PAST.sub("onceki donem", re.sub(r"onceki cari donem donem", "onceki donem", low(t)))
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
    ("nakdi", r"(?<!gayri)(?<!g\.)(?<!g )(?<!gayri )\bnakdi"),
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


def coltoks(t):
    """The remaining words of a heading, for headings that are plain names."""
    t = _FILLER.sub(" ", low(t))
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


def headerlike(toksx):
    """a printed line that only names columns or a period: header words plus date digits"""
    w = [low(t) for _, _, t in toksx]
    if not w or sum(x in DASH for x in w) >= 2 and not re.search(r"\b20\d\d\b", " ".join(w)):
        return False
    al = [x for x in w if re.search("[a-z]", x)]
    num = [x for x in w if re.fullmatch(r"[\d.,/()\-*%]+", x)]
    if any(re.search(r"\d{1,3}([.,]\d{3})+", x) and not re.search(r"[./]20\d\d", x) for x in num):
        return False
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


def headerlines(ls, Lp, W, f, left=0, most=9):
    """walk up from the first figure; stop at the title or running text that is not part of the header"""
    out = []
    for l in sorted(ls, reverse=True):
        t = Lp[l][0]
        if re.search(
            "ifade edil|bin turk lirasi|konsolide|konsolide olmayan|finansal rapor|anonim (sirket|ortaklig)|a\\.s\\.$|(devami)$",
            low(t).strip(" )"),
        ):
            return out[::-1], []
        ok = l in W and headerlike(W[l])
        if (
            not ok
            and len(t.strip()) <= 28
            and t.rstrip().endswith(":")
            and re.match("turk para|yabanci para|tl|yp|tp|doviz", low(t))
        ):
            continue
        if not ok:
            if (
                l in W
                and max(x[1] for x in W[l]) < left - 2
                and not periodof(t, None)
                and not OUT.match(t)
                and not t.rstrip().endswith((":", "."))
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
                )
                or t.rstrip().endswith((":", "."))
                or (long > 70 and nper < 2)
                or len(out) >= most
            ):
                return out[::-1], [l]
        out.append(l)
    return out[::-1], []
