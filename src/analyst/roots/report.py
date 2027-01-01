"""One bank's quarter: its largest topics with what the notes say is behind them, the odd rows, the new sentences.

Salim's test of the analyst is a missed detail or the cause of a large change.
So every topic carries how far down the notes led: `told` the bank itself says
what it was, in a sentence with a figure; `named` a part with a name of its own
carries most of the change; `open` neither. What is left open is what a model
may be paid to look for.
"""

from __future__ import annotations

import json
import re
import sqlite3
from dataclasses import dataclass, field

from src.analyst.base.read import ordinal, period_of
from src.analyst.roots.events import KINDS, Event, events
from src.analyst.roots.roots import SPECS, Dig, dig
from src.analyst.roots.scan import Odd
from src.analyst.roots.tables import Part, Reports
from src.analyst.roots.text import Sentence, body, fold, new_sentences, sentences, worth

SPAN = {"qoq": 1, "yoy": 4}
ALSO = 0.75  # a topic past those the bank must answer for is shown from this score on
LEAST = 2  # and a quiet quarter still shows this many
MOST = 5
TELLS = 0.2  # of the change shown, what an amount in a sentence has to carry to count as its explanation
STEPS = {"TL loans": "TL krediler", "foreign currency loans": "YP krediler", "securities": "menkul kıymetler", "TL deposits": "TL mevduat", "foreign currency deposits": "YP mevduat",
         "loans received": "alınan krediler", "money market debt": "para piyasası borçları", "volume": "hacim", "rate": "faiz oranı",
         "net profit": "dönem kârı", "other comprehensive income": "diğer kapsamlı gelir", "credit risk weighted assets": "krediye ait risk ağırlıklı varlıklar",
         "market risk weighted assets": "piyasa riskine ait varlıklar", "operational risk weighted assets": "operasyonel riske ait varlıklar", "other risk weighted assets": "diğer risk ağırlıklı varlıklar"}
REST = {"margin": "diğer faiz kalemleri", "capital": "sermayenin geri kalanı (temettü, indirimler, geçici düzenlemeler)"}
BRIDGE = {"margin": "net_interest_income", "capital": "cet1_ratio"}  # topics whose parts are not in a note but in a bridge of the base
STATUS = {"told": "raporda bununla ilgili açıklama var", "named": "dipnotta hangi kalem olduğu belli", "open": "dipnot yetmiyor, neden açık"}


@dataclass
class Topic:
    key: str
    title: str
    place: int
    must: bool
    effect: float
    span: str
    median: float | None
    dig: Dig
    growth: tuple[float, float] | None
    steps: list[tuple[str, float]]
    status: str


@dataclass
class BankFile:
    bank: str
    period: str
    kind: str
    topics: list[Topic] = field(default_factory=list)
    odd: list[Odd] = field(default_factory=list)
    new: list[Sentence] = field(default_factory=list)
    events: list[Event] = field(default_factory=list)  # of the last year; `new` marks those no earlier report tells
    compared: list[str] = field(default_factory=list)  # the earlier reports whose text was read
    text: bool = True
    million: bool = False  # the report prints millions: "751 TL" is 751 million


_VAGUE = re.compile(r"^(?:\W|\d|[ivx]+\.)*(?:diğer|other|toplam)\b(?:\s+(?:faaliyet|gelir|gider|işletme|kalem|ücret|komisyon|karşılık)\w*)*\W*$")


_INFLOW = re.compile(r"dönem içinde (?:intikal|tahsilat)|standart yaklaşım|^personel gider")  # more loans went bad, more loans were made: the size, not the reason


# The regulator's relief on risk weights and securities losses (decisions 10747, 11038) ended on 1 January 2026 (decision 11286).
_RELIEF = re.compile(r"\b(?:11286|11038|10747)\b|28 haziran 2024|28\.0?6\.2024")
_RELIEF_ENDED = ordinal("2026Q1")
_PARTS = ("tax", "operating_cost")  # the amounts their sentences name are the lines of the item, not a reason


def _fits(d: Dig, topic: str, effect: float, n: int, back: int) -> Dig:
    """Without the quotes about the relief, unless the ratio fell over a span in which the relief ended."""
    if topic == "capital" and not (effect < 0 and n - back < _RELIEF_ENDED <= n):
        d.said = [s for s in d.said if not _RELIEF.search(fold(s.text))]
    return d


def _status(d: Dig, steps: list[tuple[str, float]], topic: str = "") -> str:
    parts = [p for r in d.roots for p in r.parts]
    moved = sum(abs(p.change) for p in parts) or sum(abs(v) for _, v in steps)
    # a sentence with a small amount beside a large change does not explain it
    tells = any(abs(w.now - w.then) >= TELLS * moved for w in d.words)
    if d.said or (tells and topic not in _PARTS):
        return "told"
    if tells:
        return "named"
    if not parts:
        return "named" if steps else "open"
    named = sum(abs(p.change) for p in parts if not _VAGUE.match(fold(p.label)) and not _INFLOW.search(fold(p.label)))
    return "named" if named >= 0.5 * sum(abs(p.change) for p in parts) else "open"


def _steps(base: sqlite3.Connection, bank: str, period: str, kind: str, topic: str, span: str) -> list[tuple[str, float]]:
    """The margin and the capital ratio have no note of their own: the parts come from the bridge that adds up to them."""
    row = base.execute("SELECT steps, rest, start_value, end_value FROM base_bridges WHERE bank_ticker = ? AND period = ? AND kind = ? AND bridge = ? AND span = ?", (bank, period, kind, BRIDGE[topic], span)).fetchone()
    if not row or not row[0]:
        return []
    found: dict[str, float] = dict(json.loads(row[0]))
    line = max(abs(row[2]), abs(row[3]))
    for name in {n.split(": ")[0] for n in found if ": " in n}:
        volume, rate = found.get(f"{name}: volume", 0.0), found.get(f"{name}: rate", 0.0)
        if volume * rate < 0 and min(abs(volume), abs(rate)) > line:  # a stock that was next to nothing: the split says nothing
            del found[f"{name}: volume"], found[f"{name}: rate"]
            found[name] = volume + rate
    named = [(" ".join(STEPS.get(w, w) for w in name.split(": ")), v) for name, v in found.items()] + [(REST[topic], row[1] or 0.0)]
    named.sort(key=lambda s: -abs(s[1]))
    return [(name, v) for name, v in named[:4] if abs(v) >= 0.1 * abs(named[0][1])]


def _growth(base: sqlite3.Connection, bank: str, kind: str, n: int, back: int) -> tuple[float, float] | None:
    """Growth of credit risk-weighted assets and of total assets: whether the book grew or its weight did."""
    at = {(i, p): v for i, p, v in base.execute("SELECT item, period, amount FROM base_figures WHERE bank_ticker = ? AND kind = ? AND item IN ('rwa_credit', 'assets') AND period IN (?, ?)",
                                                (bank, kind, period_of(n), period_of(n - back))) if v}
    if len(at) < 4:
        return None
    return tuple(100 * (at[i, period_of(n)] / at[i, period_of(n - back)] - 1) for i in ("rwa_credit", "assets"))


def bank_file(reports: Reports, base: sqlite3.Connection, bank: str, kind: str, period: str, odd: list[Odd], now: list[list[str]] | None, before: dict[str, list[list[str]]]) -> BankFile:
    out = BankFile(bank, period, kind, text=bool(now), million=(r := reports.get((bank, kind), ordinal(period))) is not None and r.scale == 1000.0)
    every = sentences(now) if now else []
    said = body(every, now) if now else []
    for key, place, must, score, effect, span, median in base.execute(
            "SELECT topic, place, must, score, effect, span, median FROM base_agenda WHERE bank_ticker = ? AND period = ? AND kind = ? ORDER BY place", (bank, period, kind)):
        if len(out.topics) < MOST and effect and (must or score >= ALSO or len(out.topics) < LEAST):
            d = _fits(dig(reports, (bank, kind), ordinal(period), key, SPAN[span], said), key, effect, ordinal(period), SPAN[span])
            growth = _growth(base, bank, kind, ordinal(period), SPAN[span]) if key == "capital" else None
            steps = _steps(base, bank, period, kind, key, span) if key in BRIDGE else []
            out.topics.append(Topic(key, SPECS[key].title, place, bool(must), effect, span, median, d, growth, steps, _status(d, steps, key)))
    out.odd = [o for o in odd if o.bank == bank]
    earlier = {p: sentences(pages) for p, pages in before.items()}
    out.events = events(every, period, [(text, p) for p, text in earlier.items()])
    if now and before:
        shown = {s.text for t in out.topics for s in (*t.dig.said, *(w.sentence for w in t.dig.words))}
        told = [e.text for e in out.events]
        fresh = [s for s in new_sentences(said, [body(text, before[p]) for p, text in earlier.items()]) if not any(e in s.text or s.text in e for e in told)]
        out.new = sorted((s for s in fresh if worth(s) and s.text not in shown), key=lambda s: (-worth(s), s.page))[:6]
        out.compared = sorted(before)
    return out


# ------------------------------------------------------------ in Turkish
def money(v: float) -> str:
    """TL thousand as a reader says it."""
    a = abs(v) / 1e6
    s = f"{a:,.0f}" if a >= 100 else f"{a:,.1f}" if a >= 1 else f"{abs(v) / 1e3:,.0f}"
    s = s.replace(",", "x").replace(".", ",").replace("x", ".")
    if a < 5e-4:
        return "0"
    return ("-" if v < 0 else "") + s + (" milyar" if a >= 1 else " milyon")


def _points(v: float) -> str:
    return f"{abs(v):.2f}".replace(".", ",")


def _effect(key: str, v: float) -> str:
    """The effect in words; positive helps the bank."""
    if key in ("bad_loans", "watch_loans"):  # the base counts a rise of these as a loss
        return f"kredilere oranı {_points(v)} puan {'arttı' if v < 0 else 'azaldı'}" + (" (karşılık düşülmüş)" if key == "bad_loans" else "")
    if key == "capital":
        return f"oran {_points(v)} puan {'yükseldi' if v > 0 else 'geriledi'}"
    if key == "equity_outside_profit":
        return f"çekirdek sermaye oranına {_points(v)} puan {'ekledi' if v > 0 else 'kaybettirdi'}"
    return f"yıllık özkaynak kârlılığını {_points(v)} puan {'artırdı' if v > 0 else 'düşürdü'}"


def _typical(key: str, v: float) -> str:
    sign = -1 if key in ("bad_loans", "watch_loans") else 1
    return f"bankaların ortancası {'+' if sign * v >= 0.005 else '−' if sign * v <= -0.005 else ''}{_points(v)}"


def quote(text: str, million: bool) -> str:
    """The sentence as printed, with the unit the report leaves to its page header."""
    if million:
        # an amount printed in full ("1.713.897.558 TL") cannot be in millions: no balance sheet is that large
        text = re.sub(r"(?<![\d.,])(\(?\d{1,3}(?:[.,]\d{3})*(?:[.,]\d{1,2})?\)?) TL\b(?!.{0,12}\((?:tam|[Bb]ir))",
                      lambda m: m[0] if len(re.sub(r"\D", "", m[1])) > 8 or len(re.findall(r"[.,]\d{3}", m[1])) > 1 and int(re.sub(r"\D", "", m[1])) > 2e7 else f"{m[1]} [milyon] TL", text)
    return text if len(text) <= 650 else text[:650].rsplit(" ", 1)[0] + " …"


SHORT = (
    ("ödenmiş sermaye$", "Ödenmiş sermaye"), ("özkaynaklara yansıtılan kazançlar", "Özkaynağa yansıyan kazançlar"), ("özkaynaklara yansıtılan kayıplar", "Özkaynağa yansıyan kayıplar"),
    ("maddi olmayan duran varlık", "Maddi olmayan duran varlıklar (indirim)"), ("gelecek dönemlerde elde edilecek", "Geçmiş zararlardan doğan ertelenmiş vergi varlığı (indirim)"),
    ("ertelenmiş vergi varlıkların", "Sınırı aşan ertelenmiş vergi varlığı (indirim)"), ("toplam beklenen kayıp", "Karşılığı aşan beklenen kayıp (indirim)"), ("kendi çekirdek sermaye", "Bankanın kendi payları (indirim)"),
    ("ortaklık paylarının %10.dan daha fazla", "Banka ve finans iştirakleri (indirim)"), ("bedelsiz olarak edinilen", "İştiraklerden bedelsiz edinilen paylar"), ("nakit akış riskinden korunma", "Nakit akış riskinden korunma farkları"),
    ("^4.1.1", "Alınan, gayrinakdi kredilerden"), ("^4.1.2", "Alınan, diğer"), ("^4.2.1", "Verilen, gayrinakdi kredilere"), ("^4.2.2", "Verilen, diğer"),
    ("^kredi riski .karşı taraf", "Kredi riski"), ("ertelenmiş vergi gider", "Ertelenmiş vergi gideri"), ("ertelenmiş vergi gelir", "Ertelenmiş vergi geliri"),
)


def _name(label: str) -> str:
    for what, short in SHORT:
        if re.search(what, fold(label)):
            return short
    return re.sub(r"^(?:[IVX]+\.|\d+(?:\.\d+)*\.?)\s*|\(\*+\)|\s*\(Sadece.*?\)", "", label).strip(" -–:")


def _table(name: str) -> str:
    """A table's legal name runs over lines; its beginning is enough to find it."""
    name = re.sub(r"\s*(?:ilişkin|hakkında) (?:bilgiler|açıklamalar).*$", "", name)
    return name if len(name) <= 70 else name[:70].rsplit(" ", 1)[0] + "…"


def period_tr(n: int) -> str:
    return f"{period_of(n)[:4]} {n % 4 + 1}. çeyrek"


def _against(span: str, n: int, back: int) -> str:
    if span == "quarter":
        return f"çeyreklik, {period_tr(n - back)} ile"
    return "yılbaşından beri, geçen yılın aynı ayları ile" if span == "ytd" else ""


def _part(p: Part) -> str:
    return f"{_name(p.within) + ' / ' if p.within else ''}{_name(p.label)}: {money(p.then)} → {money(p.now)} TL" + (f" (s. {p.page})" if p.page else "")


def _grew(v: float) -> str:
    return f"%{abs(v):.0f} {'büyüdü' if v >= 0 else 'küçüldü'}"


# the heading that ran into the sentence; in an opinion the legal name of the statements the auditor looked at
_PREAMBLE = {False: re.compile(r"^(?:.{0,40}bilanço sonrası .{0,60}?dipnotlar(?:\s*\(\s*devamı\s*\))?|"
                               r".{0,300}?dahil olduğu gruba ilişkin açıklama(?:lar)?)\s*", re.I),
             True: re.compile(r"^(?:(?!\bTL\b).){0,400}?ilişikteki .{0,60}?finansal (?:tablo|bilgi)\w*,?\s+(?:yer alan ve )?")}


def _event(e: Event, million: bool, most: int = 420) -> str:
    text = _PREAMBLE[e.kind == "opinion"].sub("", " ".join(e.text.split()), count=1).lstrip("•▪*- ")
    text = quote(text[:1].upper() + text[1:], million)
    return (text if len(text) <= most else text[:most].rsplit(" ", 1)[0] + " …") + f" (s. {e.page})"


def _events(f: BankFile) -> list[str]:
    """What is news in this report in full; what an earlier report told already, in one line each."""
    lines: list[str] = []
    standing = ("opinion", "valuation")  # true again every quarter it stands
    for head, which in (("Bu raporda yazan olaylar", [e for e in f.events if e.new or e.kind in standing]),
                        ("Son bir yılda olup önceki raporda da yazanlar", [e for e in f.events if not e.new and e.kind not in standing and e.weight == 1])):
        if which:
            lines += [f"**{head}**", ""]
            lines += [f"- {KINDS[e.kind]}{'' if e.new else ' (önceki raporda da vardı)' if e.kind in standing else ''}: {_event(e, f.million, 420 if e.new else 200)}" for e in which] + [""]
    return lines


def render_events(files: list[BankFile]) -> str:
    """The quarter's events across the banks, by kind: what one reader of every report would have marked."""
    lines = ["# Raporlarda yazan olaylar", ""]
    for kind, name in KINDS.items():
        told = [(f, e) for f in files for e in f.events if e.kind == kind and e.weight == 1 and (e.new or kind in ("opinion", "valuation"))]
        if told:
            lines += [f"## {name}", ""] + [f"- **{f.bank}**: {_event(e, f.million, 320)}" for f, e in told] + [""]
    return "\n".join(lines)


def render(f: BankFile) -> str:
    n = ordinal(f.period)
    lines = [f"## {f.bank}", ""]
    for i, t in enumerate(f.topics, 1):
        back = SPAN[t.span]
        median = f" ({_typical(t.key, t.median)})" if t.median is not None else ""
        lines.append(f"**{i}. {t.title}**: {period_tr(n - back)} ile karşılaştırınca {_effect(t.key, t.effect)}{median}. _{STATUS[t.status].capitalize()}._")
        for what, v in t.steps:
            size = f"{_points(v)} puan" if t.key == "capital" else f"{money(abs(v))} TL"
            lines.append(f"- {what}: {size} {'artırdı' if v > 0 else 'azalttı'}")
        if t.growth:
            lines.append(f"- Krediye ait risk ağırlıklı varlıklar {_grew(t.growth[0])}, toplam varlıklar {_grew(t.growth[1])}"
                         + (": artış hacimden" if abs(t.growth[0] - t.growth[1]) <= 5 else ": ortalama risk ağırlığı yükseldi" if t.growth[0] > t.growth[1] else ": ortalama risk ağırlığı düştü"))
        for r in t.dig.roots:
            spans = {p.span for p in r.parts}
            how = _against(next(iter(spans)), n, back) if len(spans) == 1 else ""
            if how or len(t.dig.roots) > 1:
                lines.append(f"- {r.what}{' (' + how + ')' if how else ''}:")
            lines += [("  " if how or len(t.dig.roots) > 1 else "") + f"- {_part(p)}" for p in r.parts[:2 if t.key == "capital" else 4]]
        if t.dig.release:
            now, then, _ = t.dig.release
            lines.append(f"- Diğer gelirlerde görünen karşılık iptalleri: {money(then)} → {money(now)} TL")
        for w in t.dig.words[:3]:
            lines.append(f"- Metinden: {w.what}: {money(w.then)} → {money(w.now)} TL (s. {w.sentence.page})")
        for s in t.dig.said[:2]:
            lines.append(f"- Banka diyor ki (s. {s.page}): “{quote(s.text, f.million)}”")
        lines.append("")
    lines += _events(f)
    if f.odd:
        lines += ["**Gözden kaçabilecek satırlar**", ""]
        for o in f.odd:
            mark = "ilk kez; " if o.new and not o.restated else ""
            turn = f"; aynı tabloda {_name(o.against[0])} {'basılmamış' if o.against[1] is None else money(o.against[1])} → {money(o.against[2])} TL" if o.against else ""
            anew = "; banka önceki dönemi de yeniden yazmış, sınıflama değişikliği" if o.restated else ""
            what = "çeyreklik akım, " if o.span != "stock" else ""
            column = f", {_name(o.column)}" if o.column and not re.fullmatch(r"(?i)(?:cari dönem\W*)?(?:toplam)?", o.column) else ""
            lines.append(f"- {_name(o.row)} ({_table(o.table_name)}{column}): {money(o.then)} → {money(o.now)} TL ({what}{mark}{period_tr(o.since)} ile; değişimin özkaynağa oranı %{o.size:.0f}{turn}{anew}) (s. {o.page})")
        lines.append("")
    if f.new:
        lines += ["**Önceki raporlarda olmayan cümleler**", ""]
        lines += [f"- (s. {s.page}) {quote(s.text, f.million)}" for s in f.new] + [""]
    if not f.text:
        lines += ["_Raporun metni okunamadı; yalnız tablolar kullanıldı._", ""]
    return "\n".join(lines)
