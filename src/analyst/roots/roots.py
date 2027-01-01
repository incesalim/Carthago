"""Under each large change of a quarter: the notes' own parts of it, and what the bank says about it.

The base ranks what moved (`agenda`) and splits it into the lines of the
statements (`bridges`). This goes one level down. A line is followed into the
note that adds up to it, its parts are ordered by how much of the change they
carry, and the sentences of that note that name an amount stand beside them.
Nothing is inferred: where neither a table nor a sentence tells, it says so.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field

from src.analyst.roots.tables import LOSS, OPEX, Node, Part, Report, Reports, Unit, changes, compare, form_breakdown, found_breakdown
from src.analyst.roots.text import Pair, Sentence, fold, pairs

INCOME = "stmt-income"


def _line(report: Report, row: int) -> tuple[float, float]:
    return tuple(report.cells.get((INCOME, row, c), (0.0, 0))[0] for c in (2, 3))


def _statement(*rows: int | tuple[int, str]) -> Callable:
    """Lines of the income statement itself, as they stand."""
    def f(reports: Reports, report: Report) -> list[Node] | None:
        out = []
        for r in rows:
            x, y = _line(report, r)
            if x or y:
                out.append(Node(reports.labels[INCOME, r], x, y, page=report.cells.get((INCOME, r, 2), (0, 0))[1]))
        return out or None
    return f


def _found(row: int) -> Callable:
    return lambda reports, report: found_breakdown(report, *_line(report, row))


def _under(rows: dict[int, str], top: Callable) -> Callable:
    """`top`, with the note's breakdown hung under each of its rows that has one."""
    def f(reports: Reports, report: Report) -> list[Node] | None:
        tree = top(reports, report)
        for node in tree or []:
            for row, label in rows.items():
                if node.label == reports.labels[INCOME, row] and (below := found_breakdown(report, node.now, node.then)):
                    node.children = below
        return tree
    return f


def _opex(reports: Reports, report: Report) -> list[Node] | None:
    tree = form_breakdown(reports, report, "form-84", OPEX, 158, "diğer faaliyet gider")
    if tree is None:
        return _statement(42, 43)(reports, report)
    for node in tree:
        for part in [node, *node.children]:
            if part.label in (reports.labels["form-84", 155], reports.labels["form-84", 157]) and not part.children:
                part.children = found_breakdown(report, part.now, part.then) or []
    personnel = _statement(42)(reports, report) or []
    # some banks print personnel cost inside the same note
    inside = abs(sum(t.now for t in tree)) - abs(_line(report, 43)[0]) > 0.5 * abs(_line(report, 42)[0])
    return tree if inside else personnel + tree


def _loss(reports: Reports, report: Report) -> list[Node] | None:
    line = _line(report, 39)
    return form_breakdown(reports, report, "form-82", LOSS, 117, "beklenen kredi zarar", line) or found_breakdown(report, *line)


_CET1_UP = (8, 9, 10, 11, 13, 14, 15)


def _own_funds(reports: Reports, report: Report) -> list[Node] | None:
    out = []
    for r in (*_CET1_UP, *range(18, 41)):
        a, b = report.cells.get(("form-03", r, 1)), report.cells.get(("form-03", r, 2))
        if (a or b) and not _RETAINED.search(reports.labels["form-03", r]):
            sign = 1 if r in _CET1_UP else -1
            out.append(Node(reports.labels["form-03", r], sign * abs(a[0]) if a and sign < 0 else a[0] if a else 0.0,
                            sign * abs(b[0]) if b and sign < 0 else b[0] if b else 0.0, page=(a or b)[1]))
    return out or None


# What profit adds to capital anyway, told by the bridge of the ratio.
_RETAINED = re.compile(r"yedek akçe|net dönem k[aâ]r|geçmiş yıllar k[aâ]r", re.I)


def _weights(reports: Reports, report: Report) -> list[Node] | None:
    """Risk-weighted assets by kind, credit risk by approach."""
    def node(r: int, kids=()) -> Node | None:
        a, b = report.cells.get(("ek-14", r, 1)), report.cells.get(("ek-14", r, 2))
        if not (a or b):
            return None
        return Node(re.sub(r"^\d+ ", "", reports.labels["ek-14", r]), a[0] if a else 0.0, b[0] if b else 0.0, [k for x in kids if (k := node(x))], (a or b)[1])
    def whole(t: Node | None) -> Node | None:  # an approach that was not read must not look like one that fell to nothing
        if t and t.children and abs(sum(k.now for k in t.children) - t.now) > 0.02 * abs(t.now):
            t.children = []
        return t
    if ("ek-14", 0, 1) not in report.cells:  # without credit risk the rest of the table says nothing
        return None
    return [t for r, kids in ((0, (1, 2)), (3, ()), (7, ()), (15, ()), (18, ()), (22, ())) if (t := whole(node(r, kids)))] or None


def _watch(reports: Reports, report: Report) -> list[Node] | None:
    out = []
    for r in (89, 90, 91, 92, 93, 94, 95, 96, 97):
        def total(table, r=r):
            found = [report.cells.get((table, r, c)) for c in (2, 3, 4)]
            return sum(f[0] for f in found if f), next((f[1] for f in found if f), 0)
        (x, page), (y, other) = total("form-32"), total("form-32-onceki")
        if x or y:
            out.append(Node(reports.labels["form-32", r], x, y, page=page or other))
    return out or None


def _bad(reports: Reports, report: Report) -> list[Node] | None:
    """What moved the non-performing loans since January: a movement table, so the parts are flows."""
    def total(table: str, r: int) -> tuple[float, int]:
        found = [report.cells.get((table, r, c)) for c in (1, 2, 3)]
        return sum(abs(f[0]) for f in found if f), next((f[1] for f in found if f), 0)
    out = []
    for r, sign in ((236, 1), (239, -1), (240, -1), (241, -1)):
        x, page = total("form-42", r)
        y, _ = total("form-42-onceki", r)
        if x or y:
            kids = [Node(reports.labels["form-42", k], sign * v, 0.0, page=p) for k in (242, 243, 244, 245) if (v := total("form-42", k)[0]) and (p := page)] if r == 241 else []
            out.append(Node(reports.labels["form-42", r], sign * x, sign * y, kids, page))
    return out or None


def _sectors(reports: Reports, report: Report) -> list[Node] | None:
    """Loans in default by sector: printed once a year."""
    out = []
    for r in (213, 218, 219, 220, 221, 223, 224, 225, 226, 227, 228, 229, 230, 231):
        if at := report.cells.get(("form-08", r, 2)):
            out.append(Node(reports.labels["form-08", r], at[0], 0.0, page=at[1]))
    return out or None


def _equity(reports: Reports, report: Report) -> list[Node] | None:
    out = []
    for r in (35, 40, 41, 42, 43, 44, 45, 47, 49):
        a, b = report.cells.get(("stmt-equity", r, 15)), report.cells.get(("stmt-equity-onceki", r, 15))
        if (a and a[0]) or (b and b[0]):
            out.append(Node(reports.labels["stmt-equity", r], a[0] if a else 0.0, b[0] if b else 0.0, page=(a or b)[1]))
    return out or None


@dataclass(frozen=True)
class Spec:
    title: str  # as Salim reads it
    parts: tuple[tuple[str, Callable, bool], ...] = ()  # (what is taken apart, how, whether it is a flow)
    note: str = ""  # headings of the notes that speak about it
    word: str = ""  # words that make a sentence elsewhere in the report about it
    stem: str = ""  # what a sentence under those headings has to mention too: a heading may reach further than its note


_FREE = r"(?:serbest karşılı|muhtemel risk).{0,300}\d tl|\d tl.{0,200}(?:serbest karşılı|muhtemel risk)"
SPECS: dict[str, Spec] = {
    "margin": Spec("Net faiz / kâr payı marjı", (), r"menkul değerlerden alınan|faiz gelir|kâr payı gelir|kar payı gelir", r"(?:tüfe|enflasyon)\w* (?:tahmin|beklenti).{0,200}(?:%|yüzde)|%.{0,40}enflasyon (?:tahmin|beklenti)", "menkul|tüfe|enflasyon"),
    "fees": Spec("Ücret ve komisyonlar", (("Ücret ve komisyonlar", _under({28: "", 31: ""}, _statement(27, 28, 30, 31)), True),), r"gelir tablosunda yer alan diğer|diğer kalemlerin|ücret ve komisyon gelirleri?$"),
    "trading": Spec("Ticari kâr/zarar", (("Ticari kâr/zarar", _statement(34, 35, 36), True),), r"ticari k[aâ]r"),
    "other_income": Spec("Diğer faaliyet gelirleri", (("Diğer faaliyet gelirleri", _found(37), True),), r"diğer faaliyet gelir", _FREE),
    "credit_cost": Spec("Beklenen zarar karşılığı gideri", (("Beklenen zarar karşılığı gideri", _loss, True),), r"beklenen (?:kredi )?zarar.{0,40}gider|değer düşüş karşılık|diğer karşılık gider",
                        r"senaryo.{0,200}%|%.{0,120}senaryo|(?:uzman görüş|ihtiyat|ilave karşılı|ek karşılı|yönetim değerlendirme).{0,200}\d tl", "karşılı|zarar|senaryo|aşama"),
    "other_provisions": Spec("Diğer karşılıklar", (("Diğer karşılık gideri", _found(40), True), ("Bilançodaki diğer karşılıklar", lambda s, r: found_breakdown(
        r, *(r.cells.get(("stmt-liabilities", 28, c), (0.0, 0))[0] for c in (4, 7))), False)), r"diğer karşılık", _FREE, "karşılı"),
    "operating_cost": Spec("Faaliyet giderleri", (("Faaliyet giderleri", _opex, True),), r"diğer faaliyet gider|personel gider"),
    "below_the_line": Spec("İştirakler ve parasal pozisyon", (("İştirakler ve parasal pozisyon", _statement(45, 46, 47), True),), r"özkaynak yöntemi|parasal pozisyon"),
    "tax": Spec("Vergi", (("Vergi", _statement(50, 51, 52), True),), r"faaliyetler vergi karşılı|vergi öncesi"),
    "discontinued": Spec("Durdurulan faaliyetler", (("Durdurulan faaliyetler", _statement(55, 56, 57, 59, 60, 61), True),), r"^(?!.*(?:sürdürülen|satış amaçlı)).*durdurulan"),
    "capital": Spec("Çekirdek sermaye oranı", (("Çekirdek sermaye", _own_funds, False), ("Risk ağırlıklı varlıklar", _weights, False)), r"özkaynak kalemleri|sermaye yeterlili",
                    r"^(?!.*enflasyon).*(?:(?:içsel derecelendirme|yaklaşım).{0,80}(?:geçiş yap|geçil)|(?:kurul|bddk).{0,60}karar.{0,600}(?:son veril|yürürlükten kald))"),
    "bad_loans": Spec("Takipteki krediler", (("Takipteki kredilerin hareketi", _bad, True), ("Sektöre göre temerrütteki krediler (bir yılda)", _sectors, False)), r"donuk alacak|kayıttan düşme", r"(?:donuk|takip|tahsili gecik).{0,220}(?:sat[ıi]l|satış|devred|devir).{0,200}tl", r"^(?!.*duran varlık).*(?:donuk|takip|kayıttan|silin|varlık yönetim|zarar niteli)"),
    "watch_loans": Spec("Yakın izlemedeki krediler", (("Yakın izlemedeki krediler", _watch, False),), r"yakın izleme", r"yakın izleme.{0,200}(?:aktar|sınıflan).{0,120}tl", "yakın izleme|yapılandır|ikinci"),
    "equity_outside_profit": Spec("Kâr dışında değişen özkaynak", (("Kâr dışında değişen özkaynak", _equity, True),), r"özkaynak(?:lar)? (?:değişim|kalem)|kâr dağıtım|kar dağıtım|hisse senedi ihra",
                                  r"(?:nakit temettü|sermaye(?:sinin|si|yi)? .{0,60}art[ıi]r).{0,200}\d tl|ilave ana sermaye.{0,120}ihra[cç].{0,60}(?:gerçekleş|edilmiş|yapılmış)"),
}


@dataclass
class Root:
    topic: str
    title: str
    what: str
    parts: list[Part]  # largest first
    share: float | None  # of the gross movement, what the parts shown carry


@dataclass
class Dig:
    roots: list[Root] = field(default_factory=list)
    words: list[Pair] = field(default_factory=list)
    said: list[Sentence] = field(default_factory=list)
    release: tuple[float, float, str] | None = None  # provisions released through other income, beside the charge

    @property
    def found(self) -> bool:
        return bool(self.roots or self.words or self.said)


def leading(parts: list[Part], most: int = 5) -> tuple[list[Part], float | None]:
    """The parts that carry the change: a part with parts of its own gives way to them."""
    parents = {p.within for p in parts if p.within}
    leaves = [p for p in parts if p.label not in parents or p.within]
    moved = sum(abs(p.change) for p in leaves)
    if not moved:
        return [], None
    ranked = sorted(leaves, key=lambda p: -abs(p.change))
    shown = [p for p in ranked[:most] if abs(p.change) >= 0.05 * abs(ranked[0].change)]
    return shown, sum(abs(p.change) for p in shown) / moved


_RELEASE = re.compile(r"karşılı.{0,40}(?:iptal|gelir|geri çevr|serbest)|(?:iptal|serbest kalan|ters çevr|geri çevr).{0,40}karşılı|geçmiş yıl|önceki (?:yıl|dönem)|gider iptal")


def about(spec: Spec, sentences: list[Sentence]) -> list[Sentence]:
    """Sentences of the note itself, and those elsewhere that speak of the same thing with a figure."""
    return [s for s in sentences if spec.note and re.search(spec.note, fold(s.heading)) and re.search(spec.stem, fold(s.text))
            or spec.word and re.search(r"\d\s*(?:milyon |milyar |bin )?tl|%|yaklaşım|sayılı", fold(s.text)) and re.search(spec.word, fold(s.text))]


def dig(reports: Reports, unit: Unit, n: int, topic: str, back: int, sentences: list[Sentence]) -> Dig:
    spec, out = SPECS[topic], Dig()

    def trees(how: Callable) -> dict[int, list[Node] | None]:
        return {m: how(reports, r) for m in (n, n - 1, n - 2, n - 4, n - 5) if (r := reports.get(unit, m))}

    for what, how, flow in spec.parts:
        parts = changes(trees(how), n, back, True, beside=how is not _bad) if flow else _stock(reports, unit, n, 4 if how is _sectors else back, how)
        shown, share = leading(parts)
        if shown:
            out.roots.append(Root(topic, spec.title, what, shown, share))
    if topic == "credit_cost":
        income = [p for p in changes(trees(_found(37)), n, back, True) if p.depth == 0 and _RELEASE.search(fold(p.label))]
        if income:
            out.release = sum(p.now for p in income), sum(p.then for p in income), income[0].span
    report = reports.get(unit, n)
    told = about(spec, sentences)
    tabled = {(round(abs(p.now)), round(abs(p.then))) for r in out.roots for p in r.parts}
    named = [p for s in told for p in pairs(s, report.scale if report else 1.0) if p.now != p.then and not _WHOLE.search(fold(p.what)) and (round(abs(p.now)), round(abs(p.then))) not in tabled]
    out.words = sorted(named, key=lambda p: -abs(p.now - p.then))[:5]
    paired = {p.sentence for p in named}
    out.said = [s for s in told if s not in paired and spec.word and re.search(spec.word, fold(s.text)) and not _POLICY.search(fold(s.heading)) and not _LAST_YEAR.search(fold(s.text))][:3]
    return out


# The total itself said over again: no part and no reason.
_WHOLE = re.compile(r"hesaplanan .{0,40}özkaynak tutar|standart oran|beklenen kredi zararı gideri?$|donuk alacak tutarı$")
_LAST_YEAR = re.compile(r"^\W*31 aralık \d{4} tarihi? itibar")  # a footnote to the comparative column
_POLICY = re.compile(r"^(?:karşılıklar(?:a)? |vergi uygulama|finansal varlıklar|.{0,40}politika)")


def _stock(reports: Reports, unit: Unit, n: int, back: int, how: Callable) -> list[Part]:
    """A stock now against `back` quarters earlier: from the earlier report, or the year end printed beside it."""
    here = reports.get(unit, n)
    tree = how(reports, here) if here else None
    if not tree:
        return []
    earlier = reports.get(unit, n - back)
    if before := how(reports, earlier) if earlier else None:
        return compare(tree, before)
    # the year end printed beside it, if the table was read at all
    return changes({n: tree}, n, back, False) if any(t.then for t in tree) else []
