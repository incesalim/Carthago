"""What happened at the bank, from the sentences of its report: who left, what the auditor qualified, what was sold.

No table prints these. The text of a report is some two thousand sentences, nearly
all of them the same every quarter, so it is of no use to an analyst as it stands.
Here each sentence that reports an event becomes a row: what kind, when, on which
page, and whether the bank had said it before. Rules only, no model.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, timedelta

from src.analyst.base.read import ordinal
from src.analyst.roots.text import Sentence, fold, skeleton

KINDS = {  # in the order they are shown
    "opinion": "Denetçinin şerhi",
    "auditor": "Denetçi değişikliği",
    "deal": "Satın alma, devir, birleşme, halka arz",
    "capital": "Bankanın sermaye artışı",
    "people": "Yönetimde değişiklik",
    "after": "Dönem bittikten sonra olanlar",
    "legal": "Ceza, dava, soruşturma",
    "rule": "Kuralın sermaye oranına etkisi",
    "npl_exit": "Satılan ya da silinen takipteki kredi",
    "subsidiary": "İştiraklere konan para",
    "funding": "Alınan borç, ihraç, itfa",
    "rating": "Kredi notu",
    "dividend": "Kâr dağıtımı",
    "valuation": "Yapılmayan değerleme",
    "restated": "Geçen yılın rakamlarında değişiklik",
}


@dataclass(frozen=True)
class Event:
    kind: str
    page: int
    when: str  # ISO date of the latest day the sentence names within the last year, "" if none
    text: str
    new: bool  # no earlier report at hand says it
    weight: int  # 1 first: a chairman before a deputy, a cut before an affirmation


_MONTHS = ("ocak", "şubat", "mart", "nisan", "mayıs", "haziran", "temmuz", "ağustos", "eylül", "ekim", "kasım", "aralık")
_DATE = re.compile(rf"\b(\d{{1,2}})\s?({'|'.join(_MONTHS)})\s?(20\d\d)|\b(\d{{1,2}})[./](\d{{1,2}})[./](20\d\d)")
_LOWER_SAME = str.maketrans("IİÂÎÛ", "ıiaiu")  # fold() without changing the length
_TL = r"(?:\d{1,3}(?:[.,]\d{3})+|\d+(?:[.,]\d+)?)\s*(?:milyon |milyar |bin )?(?:\(?tam\)? )?tl"
_FOREIGN = r"(?:milyon|milyar|bin|\d{3})\s*(?:abd dolar|usd|avro|euro|eur\b|amerikan dolar|\$|gbp|jpy|sdr)"


def dates(text: str) -> list[date]:
    out = []
    for m in _DATE.finditer(text):
        try:
            out.append(date(int(m[3]), _MONTHS.index(m[2]) + 1, int(m[1])) if m[1] else date(int(m[6]), int(m[5]), int(m[4])))
        except ValueError:
            continue
    return out


def end_of(period: str) -> date:
    y, q = divmod(ordinal(period), 4)
    return date(y + (q == 3), (3 * q + 3) % 12 + 1, 1) - timedelta(days=1)


def _quarter_end(d: date) -> bool:
    return (d + timedelta(days=1)).day == 1 and d.month % 3 == 0 or d.day == 1 and d.month == 1


_TOP = r"yönetim kurulu (?:başkan|üye)|(?<!yardımcı)genel müdür(?! ?yard)(?!lük)"
_LEFT = r"istifa|ayr[ıi]l(?:m[ıi]ş|an|mas|d[ıi]|acak)|vefat|görev(?:i|ler)?\w* .{0,60}sona er|üyeli\w* .{0,60}sona er|emekli ol|görevden al"
_CAME = r"atan(?:m[ıi]ş|mas|d[ıi])|seçil(?:miş|me|di)|görevlendiril(?:miş|me)|görev\w* .{0,25}başla(?:m[ıi]ş|d[ıi])|devral[ıi]|vekalet"
_PEOPLE = re.compile(rf"(?=.*(?:yönetim kurulu|genel müdür|komite|\bgmy\b|istifaen|direktör|görevine baş))(?=.*(?:{_LEFT}|{_CAME}))")
_NOT_PEOPLE = re.compile(r"k[ıi]dem|tazminat|toplu ödeme|emeklilik hak|denetçi olarak|denetim (?:şirket|kuruluş)|denetim ve serbest")
_ECONOMY = re.compile(r"tüik|türkiye istatistik|t[uü]ketici fiyat|merkez bankas[ıi]|tcmb|jeopolitik|küresel (?:ekonomi|büyüme|piyasa)|türkiye(?:'|’)?nin .{0,40}(?:not|görünüm)|ülke notu")
_AUDITED = re.compile(r"(?:denetim|denetime).{0,80}(?:raporu?|tabi)|denetim standart")
_LAW = re.compile(r"resm[iı] gazete|say[ıi]l[ıi] kanun|tebli[gğ]|yönetmeli[gğ]")
_SUBSIDIARY = re.compile(r"ba[gğ]l[ıi] ortakl[ıi]|iştirak|şirket(?:in)? sermaye|menkul de[gğ]erler|kiralama|portföy yönet|girişim|sigorta a|faktoring|teknoloji|\bn\.?v\b|\bag\b")
_NONE = re.compile(r"(?:bulunmamakta|yoktur|olmam[ıi]şt[ıi]r|yap[ıi]lmam[ıi]şt[ıi]r|gerçekleşmemiş)\w*\W*(?:\([^()]*\)\W*)?$")

_RULES: tuple[tuple[str, str], ...] = (
    ("deal", r"(?:halka arz(?! edilmeksizin| yoluyla| edilmeden)|birleşme|bölünme|devral|tasfiye|pay(?:lar)?(?:[ıi]n[ıi]?n?)? (?:devir|devri|devred)|hisse(?:ler)?\w* (?:devir|devri|devred)|sat[ıi]n al[ıi]n?(?:m[ıi]ş|mas)|sat[ıi]n alm[ıi]ş|satmak)"
             r".{0,260}(?:karar|tamamlan|onay|izin|tescil|imzala|gerçekleş|sözleşme|ödenm|başvur|sürmekte|devam et|terkin|devral[ıi]nm|devralm|alm[ıi]ş|anlaşma)|(?:pay|hisse|şirket|banka|a\.ş\.).{0,200}(?:devralm[ıi]şt[ıi]r|sat[ıi]n alm[ıi]şt[ıi]r)"),
    ("legal", r"idari para ceza|rekabet kurul|soruşturma|dava.{0,80}(?:aç[ıi]lm[ıi]ş|sonuçlan|karar)|uzlaşma.{0,80}(?:bedel|tutar|imza)"),
    ("rule", r"(?:kald[ıi]raç|likidite karş[ıi]lama|yeterlili[kğ]i?|çekirdek sermaye).{0,200}(?:yasal|asgari) (?:s[ıi]n[ıi]r|oran).{0,60}%.{0,40}(?:üzerinde|alt[ıi]nda) (?:hesaplanm|gerçekleşm|kalm)|çekirdek sermaye.{0,80}dikkate al[ıi]nmas[ıi].{0,40}uygun görül|(?:sermaye|yeterlili|kald[ıi]raç).{0,260}(?:uygulanmas[ıi] durumunda|uygulansayd[ıi]|olmasayd[ıi]|uygulanmasayd[ıi]|dikkate al[ıi]nmasayd[ıi]|yönde etki|(?:puan|baz puan|%\s?[\d.,]+\W{0,3}l?[iıuü]?k?) .{0,40}(?:etki|katk[ıi]))"),
    ("npl_exit", r"(?:donuk|takip|tahsili (?:gecik|şüpheli)|sorunlu|alacak|kredi).{0,260}(?:sat[ıi]lm[ıi]ş|satm[ıi]şt|sat[ıi]ş[ıi]|temlik (?:et|edil)|devred|sat[ıi]lmas[ıi]|kay[ıi]ttan (?:düş|ç[ıi]k)|aktiften silin|terkin).{0,200}"),
    ("funding", r"(?:ihra[cç]|sendikasyon|sermaye benzeri|tahvil|eurobond|sukuk|kira sertifika|kredi (?:anlaşma|sözleşme)|finansman anlaşma|seküritizasyon|murabaha|kat[ıi]l[ıi]ml[ıi] kredi|borçlanma arac)"
                r".{0,320}(?:gerçekleştir|imzala|sa[gğ]lan|temin|yenilen|itfa|geri öde|tamamlan|kullan[ıi]lm|ihraç ed|ihraç etm|al[ıi]nm[ıi]ş)"),
    ("rating", r"(?:fitch|moody|jcr|s&p|standard (?:&|and) poor|scope|derecelendirme|rating).{0,400}(?:yükselt|düşür|indir|teyit|revize|belirle|onayla|koru|güncelle|atam|verm)|(?:uzun vadeli|görünüm|kredi not).{0,300}(?:teyit|revize|yükselt|düşür)"),
    ("restated", r"(?:önceki dönem|karş[ıi]laşt[ıi]rma|20\d\d tarihli|gelir tablosu|geçmiş dönem).{0,200}(?:s[ıi]n[ıi]fland[ıi]rma|s[ıi]n[ıi]flama|düzeltme|yeniden düzenle).{0,80}(?:yap[ıi]lm[ıi]şt[ıi]r|edilmiştir|düzenlenmiştir)"),
)
_COMPILED = tuple((kind, re.compile(rule)) for kind, rule in _RULES)
_CAPITAL = re.compile(r"sermaye\w*.{0,200}(?:art[ıi]r[ıi]l|artt[ıi]r[ıi]l|art[ıi]r[ıi]m|artt[ıi]r[ıi]m|art[ıi]ş|yükselt|ç[ıi]kar[ıi]l|ödenm)")
_CAPITAL_SET = re.compile(r"tescil|ticaret sicil|karar|izin|izn|onay|gerçekleştir|ödenm|nakden|yap[ıi]lm[ıi]ş|yap[ıi]larak|art[ıi]r[ıi]larak|artt[ıi]r[ıi]larak")
_VALUATION = re.compile(r"de[gğ]erleme\w* .{0,30}(?:yap[ıi]lmam[ıi]şt[ıi]r|yenilenmemiştir)")
_STANDARD = re.compile(r"\bt(?:frs|ms) ?\d|muhasebe standart")
_DIVIDEND = re.compile(r"(?:genel kurul|kar da[gğ][ıi]t[ıi]m).{0,700}(?:temettü|kar pay[ıi]|da[gğ][ıi]t[ıi]l|da[gğ][ıi]t[ıi]m|yedek)")
DATED = ("deal", "capital", "people", "subsidiary", "funding", "rating", "legal")  # without a day in the last year these are history or habit


def _told(text: str) -> str:
    """The remark itself where the names of the board's table ran into it."""
    if len(text) < 400:
        return text
    verb = re.search(rf"{_LEFT}|{_CAME}", low := text.translate(_LOWER_SAME).lower())
    if not verb:
        return text
    days = [m.start() for m in _DATE.finditer(low) if abs(m.start() - verb.start()) < 220]
    at = min([verb.start(), *days])
    start = max((m.start() for m in re.finditer(r"\((?:\*+|\d)\)|•|(?<=\. )(?=[A-ZÇĞİÖŞÜ])|\bSn\.", text[:at])), default=0)
    start = start if at - start < 200 else text.rfind(" ", 0, max(1, at - 60)) + 1
    return text[start:start + 420]


# "… teyit etmiştir. 7 Ağustos 2026 tarihli …": a sentence that begins with its date was not cut from the one before
_SPLIT = re.compile(rf"(?<=[a-zçğıöşü]\.)\s+(?=(?:\W\s*)?(?:\d{{1,2}} (?:{'|'.join(_MONTHS)}) 20\d\d|\d\d[./]\d\d[./]20\d\d))|\s+(?=•)", re.I)


def _cut(found: list[Sentence]) -> list[Sentence]:
    return [Sentence(s.page, s.heading, part) for s in found for part in _SPLIT.split(s.text) if len(part) > 30]


def _opinion(found: list[Sentence]) -> Sentence | None:
    """The basis the auditor gives; the conclusion itself where the basis was not read."""
    said = [s for s in found if s.page <= 14 and re.search(r"(?:şartl[ıi]|s[ıi]n[ıi]rl[ıi] olumlu|olumsuz) (?:sonu[cç]|görüş)|(?:sonuç|görüş) (?:bildirmekten )?kaç[ıi]n", fold(s.text))]
    if not said:
        return None
    basis = [s for s in said if re.match(r".{0,40}(?:sonucun|görüşün) dayana[gğ][ıi]\b(?! (?:paragraf|bölüm|k[ıi]sm))", fold(s.text)) and len(s.text) > 120]
    if basis:
        return basis[0]
    near = [s for s in found if s.page <= said[0].page and re.search(r"serbest karş[ıi]l[ıi]|muhtemel risk", fold(s.text)) and re.search(r"\d.{0,12}\btl\b", fold(s.text))]
    return near[0] if near else said[0]


def _kind(s: Sentence, t: str, end: date, fresh: list[date], named: list[date]) -> str:
    """Which event the sentence reports, or nothing."""
    if _VALUATION.search(t) and "vergi" not in fold(s.heading) + t:
        return "valuation"
    if _NONE.search(t) or re.search(r"genel politika|politikas[ıi]n[ıi]n ana hat|sorumlu denetçi|finansal sonuçlar[ıi]n[ıi]? .{0,20}aç[ıi]kla|dikkate al[ıi]nma durumu", t):
        return ""
    if s.page <= 14 and re.search(r"başka bir (?:ba[gğ][ıi]ms[ıi]z )?denet", t):
        return "auditor"
    if _AUDITED.search(t) and not _CAPITAL.search(t):
        return ""
    economy = _ECONOMY.search(t) and "banka" not in re.sub(r"merkez bankas\w*|\w* bankas[ıi] \(", "", t)
    if economy:
        return ""
    if fresh and _DIVIDEND.search(t) and re.search(r"net (?:dönem |bilanço )*(?:kar|zarar)|y[ıi]l[ıi] kar|bilanço kar", t):
        return "dividend"
    told = re.search(r"banka", t) and re.search(r"(?:atan|ayr[ıi]l|seçil|istifa)\w*(?:m[ıi]şt?[ıi]?r?|miştir|olup)\b", t)
    if (named or told) and _PEOPLE.search(t) and not _NOT_PEOPLE.search(t):
        return "people"
    own = not _SUBSIDIARY.search(t) and not re.search(r"iştirak|ba[gğ]l[ıi] ortakl", fold(s.heading))
    if fresh and _CAPITAL.search(t) and _CAPITAL_SET.search(t) and (not _LAW.search(t) or re.search(r"genel kurul|yönetim kurulu kar|izahname", t)):
        return "capital" if own else "subsidiary"
    for kind, rule in _COMPILED:
        if not rule.search(t) or kind in DATED and not fresh and not (kind == "deal" and "banka" in t):
            continue
        if kind in ("npl_exit",) and (not re.search(rf"{_TL}|baz puan|oran\w* .{{0,40}}%\s?\d", t) or not re.search(r"takip|donuk|gecik|şüpheli|sorunlu|varl[ıi]k yönet|kay[ıi]ttan|aktiften", t)):
            continue
        if kind == "funding" and not re.search(rf"{_TL}|{_FOREIGN}", t):
            continue
        if kind in ("deal", "legal", "funding") and _LAW.search(t) and "banka" not in t:
            continue
        if kind == "deal" and (_STANDARD.search(t) or not fresh and any(int(y) < end.year - 1 for y in re.findall(r"\b((?:19|20)\d\d)\b", t))):
            continue
        return kind
    if any(d > end for d in fresh) and not _LAW.search(t):
        return "after"
    return ""


def _weight(kind: str, t: str) -> int:
    if kind == "people":
        return 1 if re.search(_TOP, t) and not re.search(r"komite\w* (?:üye|başkan)\w* olarak", t) else 2
    if kind == "rating":
        return 1 if re.search(r"yükselt|düşür|indir|revize|negatif|pozitif", t) and "yönetim ilke" not in t else 2
    return 1


def _words(t: str) -> frozenset[str]:
    return frozenset(w[:6] for w in skeleton(t).split() if len(w) > 2)


def _same(a: str, b: str) -> bool:
    """Whether two sentences tell the same event: the same days, or the same figures where there is no day, in like words."""
    ta, tb = fold(a), fold(b)
    da, db = ({d for d in dates(t) if not _quarter_end(d)} for t in (ta, tb))
    wa, wb = _words(a), _words(b)
    alike = len(wa & wb) / max(1, min(len(wa), len(wb)))
    if da or db:
        return bool(da & db) and alike >= 0.6
    return alike >= 0.75 and set(re.findall(r"\d[\d.,]*\d", ta)) == set(re.findall(r"\d[\d.,]*\d", tb))


def raw(found: list[Sentence], period: str) -> list[tuple[str, Sentence, str]]:
    """(kind, sentence, day) for every sentence that reports an event of the last year."""
    end = end_of(period)
    out = []
    if (s := _opinion(found)) is not None:
        out.append(("opinion", s, ""))
    for s in _cut(found):
        t = fold(s.text)
        if len(t) > 2500:
            continue
        named = [d for d in dates(t) if end - timedelta(days=365) < d <= end + timedelta(days=100 if end.month == 12 else 60)]
        fresh = [d for d in named if not _quarter_end(d)]  # "30 Haziran 2026" is mostly the date of a figure
        if kind := _kind(s, t, end, fresh, named):
            days = fresh or named if kind == "people" else fresh
            out.append((kind, Sentence(s.page, s.heading, _told(s.text)) if kind == "people" else s, max(days).isoformat() if days else ""))
    return out


def events(found: list[Sentence], period: str, before: list[tuple[list[Sentence], str]]) -> list[Event]:
    """The events of a report, each told once. `before`: earlier reports' sentences with their periods."""
    old: dict[str, list[str]] = {}
    for text, when in before:
        for kind, s, _ in raw(text, when):
            old.setdefault(kind, []).append(s.text)
    out: list[Event] = []
    for kind, s, when in raw(found, period):
        if any(e.kind == kind and _same(e.text, s.text) for e in out):
            continue  # the activity report repeats the notes
        # the basis of an opinion is written anew every quarter: news is that there is one
        known = bool(old.get(kind)) if kind == "opinion" else any(_same(t, s.text) for t in old.get(kind, ()))
        if kind in ("deal", "people") and not when and (known or not before):
            continue  # without a day, and not news: the bank's history
        out.append(Event(kind, s.page, when, s.text, not known, _weight(kind, fold(s.text))))
    # one capital increase is told by its decision, its registration and its booking: the fullest sentence stands for the day
    full = {e.when: max((o for o in out if o.kind == "capital" and o.when == e.when), key=lambda o: len(o.text)) for e in out if e.kind == "capital"}
    out = [e for e in out if e.kind != "capital" or e is full[e.when]]
    order = list(KINDS)
    return sorted(out, key=lambda e: (order.index(e.kind), e.weight, not e.new, e.page))

