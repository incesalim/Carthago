"""Figures the reports print in a sentence and in no table: branches, staff, the free provision.

"… yurt içinde 237 (31 Aralık 2024: 236), yurt dışında 2 (31 Aralık 2024: 2) şubesi ve 3.046 (31 Aralık 2024: 2.960)
personeli ile faaliyet göstermektedir." Each figure is kept with the sentence and the page it was read from, and with the
figure of the year-end before that the same sentence prints. What the reader found is the lanes' of the site
(`bank_profile`, `free_provision`), from the lines of the page capture, so that a page that was read from its picture counts.

The second check is another report of the bank: the year-end figure that later reports repeat, and the sum of the
domestic and the foreign branches. A year-end report also lists its branches by country in a note (`year_end_note`). A figure that a later report contradicts, or that leaps between two neighbours
that agree, is doubtful.
"""

from __future__ import annotations

import collections
import re
import sqlite3

from src.audit_reports.bank_profile import _ACT_ANCHOR, _D, BankProfile, _extract_branches, _extract_personnel, _parse_int, _realign_kpi_table
from src.audit_reports.free_provision import FreeProvision, _override_for, classify_free_provision

ITEMS = {
    "branches_domestic": "Yurt içi şube sayısı",
    "branches_foreign": "Yurt dışı şube sayısı",
    "branches_total": "Toplam şube sayısı",
    "personnel": "Personel sayısı",
    "free_provision": "Serbest karşılık",
}
FRONT = 25  # pages: the bank's own introduction
SUBJECT = {"personnel": re.compile(r"personel|çalışan", re.I), "free_provision": re.compile(r"serbest\s+kar", re.I)}
_BRANCH = re.compile(r"şube", re.I)
# "İşbank AG’nin Almanya’da 8 … toplam 9 şubesi", the branch of Millî Reasürans, "bağlı ortaklıkların toplam şube sayısı 8" (TSKB)
_OF_A_SUBSIDIARY = re.compile(
    r"\b[\w.]+ (?:AG|N\.V\.)['’]\w+ [^.]{0,160}şubesi bulunmaktadır\.|\bSingapur['’]da \d+ şubesi bulunmaktadır\.|bağlı ortaklıkların toplam şube sayısı \d+"
)
# The note of the year-end report: "Yurt içi şube 997 20.246 … Yurt dışı şube 2 63 İngiltere … 15 254 KKTC … Kıyı Bnk. Blg. Şubeler 1 13 Malta".
_AT_HOME = re.compile(r"Yurt\s*i[çc]i\s+[şs]ube\w*\s*(?:\([*\d]+\))?\s*(\d{1,2}[.,]\d{3}|\d{1,4})\s+(?:\d\s+)?(?:\d{1,3}(?:[.,]\d{3})+|\d{1,5})(?![\d.,])", re.I)
_PART = re.compile(r"(Yurt\s*d[ıi][şs][ıi]\s+[şs]ube\w*|K[ıi]y[ıi]\s+b(?:nk|ank)[\w.,]*(?:\s+(?:blg\.?|bölge\w*)(?:\s*[şs]ube\w*)?)?)|Yurt\s*d[ıi][şs][ıi]\s+banka\b", re.I)
_IN_A_COUNTRY = re.compile(r"(?<![\d.,])(\d{1,2})\s+(?:\d{1,3}(?:[.,]\d{3})?|-)\s+(?:\d{1,2}\s?-\s*)?(?=[A-ZÇĞİÖŞÜ][\w.]+)")
_NOTE_ENDS = re.compile(r"\((?:\*+|\d)\)\s+(?=[^\W\d])|\s(?:2|b|[\dIVX]+\.2)[.)]\s+(?=[AGBO])|Önceki|Yurt\s*i[çc]i\s+[şs]ube|\bIX\.|\bSayı\b", re.I)
_ENDS = re.compile(r"(?<=[^\W\d_]{3}\.)\s+(?=[A-ZÇĞİÖŞÜ“\"(])|(?<=\)\.)\s+(?=[A-ZÇĞİÖŞÜ])")
_BEFORE = re.compile(rf"^\W{{0,3}}(?:\w+\W{{1,2}}){{0,3}}?\(\s*(?:31\s+Aral[ıi]k\s+\d{{4}}|31[./]12[./]\d{{4}}|[Öö]nceki [Dd]önem)[^()\d]{{0,25}}?({_D})[^\d()]{{0,25}}\)")


_AMOUNT = r"(\d{1,3}(?:[.,]\d{3})+|\d{1,3}(?=\s*milyon))\s*(?:(bin|milyon)\s+)?TL"
_FREE = r"serbest\s+kar[şs][ıi]l[ıi][kğ]\w*"
_LAST_YEAR = rf"\(\s*31\s+Aral[ıi]k\s+\d{{4}}\s*[:–-]\s*(?:{_AMOUNT}|bulunmamaktad[ıi]r|yoktur)\s*\)"
# The stock where the sentence also names what was added to it this year: the total is the last amount (VAKBN).
_STOCK = [
    re.compile(rf"{_AMOUNT}\s+tutar[ıi]nda\s+(?:\w+\s+){{0,5}}?{_FREE}\s+içermektedir\s*{_LAST_YEAR}", re.I),  # SKBNK
    re.compile(rf"serbest\s+kar[şs][ıi]l[ıi][kğ]\w*.{{0,220}}?toplam\s+tutar[ıi]?\s+{_AMOUNT}(?:\W{{0,2}}\w{{1,4}})?\s*\(\s*31\s+Aral[ıi]k\s+\d{{4}}\s*:\s*{_AMOUNT}", re.I),
    re.compile(rf"toplam(?:da)?\s+{_AMOUNT}\s+(?:tutar[ıi]nda|tutar[ıi]ndaki)\b(?:(?!iptal).){{0,170}}?serbest\s+kar[şs][ıi]l", re.I),
]

# Where the site's reader finds nothing: the bank's other ways to say it.
_ALSO = [
    re.compile(rf"{_FREE}\s+ilişkin\s+bilgiler\s*:?\s*{_AMOUNT}\s*{_LAST_YEAR}", re.I),  # AKBNK
    re.compile(rf"{_AMOUNT}(?:\s+ile)?\s*{_LAST_YEAR}(?:\s+\w+){{0,5}}?\s+{_FREE}", re.I),  # GARAN, ANADOLU, EXIM
    re.compile(rf"{_AMOUNT}\s+tutar[ıi]nda\s+{_FREE}\s*{_LAST_YEAR}", re.I),  # BURGAN
    re.compile(rf"muhtemel\s+riskler\s+için\s+ayr[ıi]lan\s+{_FREE}\s+({_D}|-)()\s+({_D}|-)()(?!\s*(?:bin|milyon)?\s*TL)", re.I),  # a row: ALNTF
    re.compile(rf"{_AMOUNT}\s+tutar[ıi]ndaki\s+{_FREE}\s+içermektedir", re.I),  # what a cancellation left: BURGAN 2021Q4
    re.compile(rf"{_AMOUNT}\s+(?:tutar[ıi]nda(?:ki)?\s+)?(?:\w+\s+){{0,8}}?{_FREE}(?:(?!iptal|ters\s+çevr).){{0,240}}?içermektedir", re.I),  # FIBA, SKBNK
]
_LEFT = _ALSO[4]
_CANCELLED = [  # nothing is left: ISCTR, ANADOLU, GARAN
    re.compile(rf"tamam[ıi]\s+(?:\w+\s+){{1,3}}ayr[ıi]lan\s+{_AMOUNT}\s+tutar[ıi]ndaki\s+{_FREE}\s+cari\s+(?:y[ıi]l|dönem)\w*\s+iptal\s+edilmiştir", re.I),
    re.compile(rf"tamam[ıi]\s+cari\s+(?:y[ıi]l|dönem)\w*\s+iptal\s+edilen\s+{_AMOUNT}\s+tutar[ıi]ndaki\s+{_FREE}", re.I),
    re.compile(rf"{_AMOUNT}\s+tutar[ıi]nda\s+{_FREE}\s+tamam[ıi]\s+\d{{4}}\s+y[ıi]l[ıi]nda\s+ters\s+çevr", re.I),
]


def pages_of(capture_db: str, filing: tuple[str, str, str]) -> dict[int, str]:
    con = sqlite3.connect(f"file:{capture_db}?mode=ro", uri=True)
    pages = collections.defaultdict(list)
    for page, text in con.execute(
        "select page, text from bank_audit_document_lines where bank_ticker=? and period=? and kind=? order by page, line_order", filing
    ):
        pages[page].append((text or "").strip())
    con.close()
    return {page: re.sub(r"\s+", " ", "\n".join(lines)) for page, lines in pages.items()}


def _said(pages: dict[int, str], among: list[int], subject: re.Pattern, value: int) -> tuple[int, str, int] | None:
    """The page and the sentence that print this count beside its subject, and where the count ends in it."""
    printed = re.compile(rf"(?<![\d.,]){'[.,]?'.join(re.findall(r'.{1,3}(?=(?:.{3})*$)', str(value)))}(?![.,]?\d)")
    for page in among:
        for sentence in _ENDS.split(pages[page]):
            for hit in printed.finditer(sentence):
                if subject.search(sentence[max(0, hit.start() - 90) : hit.end() + 110]):
                    return page, sentence.strip(), hit.end() - (len(sentence) - len(sentence.lstrip()))
    return None


def _cut(sentence: str, at: int, most: int = 420) -> str:
    """The words around the figure, where the page's headings run into its first sentence."""
    if len(sentence) <= most:
        return sentence
    first = max(0, min(at - most // 2, len(sentence) - most))
    return ("… " if first else "") + sentence[first : first + most].strip() + (" …" if first + most < len(sentence) else "")


def read_counts(pages: dict[int, str]) -> list[dict]:
    """Branches and staff, each with its sentence; nothing for a bank that does not say."""
    pages = {p: _OF_A_SUBSIDIARY.sub(" ", text) for p, text in pages.items()}
    front = [p for p in sorted(pages) if p <= FRONT]
    found = BankProfile()
    text = "\n".join(pages[p] for p in front)
    _extract_branches(text, found)
    _extract_personnel(text, found)
    back = [p for p in sorted(pages) if p > FRONT and _ACT_ANCHOR.search(pages[p])] if found.branches_total is None or found.personnel is None else []
    if back:  # the interim activity report at the end, and the year-end note on branches
        text = "\n".join(_realign_kpi_table(pages[p]) for p in back)
        late = BankProfile()
        _extract_branches(text, late)
        _extract_personnel(text, late)
        if found.branches_total is None:
            found.branches_domestic, found.branches_foreign, found.branches_total = late.branches_domestic, late.branches_foreign, late.branches_total
        found.personnel = found.personnel if found.personnel is not None else late.personnel
    note = year_end_note(pages)
    from_note = set()
    if note:
        listed = {"branches_domestic": note["domestic"], "branches_foreign": note["foreign"], "branches_total": note["domestic"] + note["foreign"]}
        said = {item: getattr(found, item) for item in listed}
        if note["foreign"] and said["branches_foreign"] is None and said["branches_total"] in (None, note["domestic"]):
            # no count in the introduction; the branches abroad stand in the same note (ISCTR, QNBFB)
            from_note = set(listed)
        elif note["foreign"] and said["branches_total"] == listed["branches_total"]:  # the split of a total: VAKBN, ZIRAAT, HALKB
            from_note = {item for item in listed if said[item] is None}
        for item in from_note:
            setattr(found, item, listed[item])
    out = []
    for item in ("branches_domestic", "branches_foreign", "branches_total", "personnel"):
        value = getattr(found, item)
        if value is None:
            continue
        if item in from_note:
            out.append(dict(item=item, value=float(value), before=None, page=note["page"], sentence=_cut(note["sentence"], 0), note=None))
            continue
        said = _said(pages, [*front, *back], SUBJECT.get(item, _BRANCH), value)
        if not said and item == "branches_total":  # a sum the bank does not print
            continue
        if not said and item == "branches_foreign":  # the total less the domestic ones
            said = _said(pages, [*front, *back], _BRANCH, found.branches_total or -1)
        page, sentence, at = said or (None, "", 0)
        before = _BEFORE.match(sentence[at:]) if said else None
        out.append(dict(item=item, value=float(value), before=_number(before), page=page, sentence=_cut(sentence, at), note=listed.get(item) if note and page != note["page"] else None))
    return out


def year_end_note(pages: dict[int, str]) -> dict | None:
    """Branches at home and abroad as the note on them lists them, by country; only a year-end report has it."""
    for p in sorted(pages):
        home = _AT_HOME.search(pages[p]) if p > FRONT else None
        if not home or not _PART.search(pages[p], home.end()):
            continue
        rest = pages[p][home.end() : home.end() + 900]
        ends = _NOTE_ENDS.search(rest)
        rest = rest[: ends.start()] if ends else rest
        parts = _PART.split(rest)  # text, the part's name or None for a bank abroad, text, …
        abroad = sum(int(n) for name, text in zip(parts[1::2], parts[2::2]) if name for n in _IN_A_COUNTRY.findall(text))
        return dict(page=p, sentence=f"{home.group(0)}{rest}".strip(), domestic=_parse_int(home.group(1)), foreign=abroad)
    return None


def _number(hit: re.Match | None) -> float | None:
    value = _parse_int(hit.group(1)) if hit else None
    return None if value is None else float(value)


def _in_thousands(printed: str, word: str | None, factor: int) -> float:
    if printed == "-":
        return 0.0
    scale = {"bin": 1, "milyon": 1000}.get((word or "").lower(), factor)
    return float(_parse_int(printed) * scale)


def _stated(patterns: list[re.Pattern], pages: dict[int, str], factor: int) -> dict | None:
    for pattern, p in ((x, p) for x in patterns for p in sorted(pages)):
        for hit in pattern.finditer(pages[p]):
            around = pages[p][max(0, hit.start() - 70) : hit.end()]
            if pattern is not _LEFT and re.search(r"iptal|ters\s+çevr|ertelenmiş vergi varl[ıi]ğ[ıi]\s+tutar", around, re.I):
                continue
            amount = lambda n: _in_thousands(hit.group(n), hit.group(n + 1), factor) if hit.re.groups >= n and hit.group(n) else None  # noqa: B023, E731
            before = amount(3)
            if before is None and re.search(r"bulunmamaktad[ıi]r|yoktur", hit.group(0), re.I):
                before = 0.0
            return dict(item="free_provision", value=amount(1), before=before, page=p, sentence=_cut(hit.group(0), 0), by_eye=False)
    return None


def _all_cancelled(pages: dict[int, str], factor: int) -> dict | None:
    for pattern, p in ((x, p) for x in _CANCELLED for p in sorted(pages)):
        if hit := pattern.search(pages[p]):
            return dict(item="free_provision", value=0.0, before=None, page=p, sentence=_cut(hit.group(0), 0), by_eye=False)
    return None


def read_free_provision(pages: dict[int, str], filing: tuple[str, str, str], factor: int) -> dict | None:
    """The stock at the end of the period, TL thousand. 0: the bank says that it has none."""
    numbers = sorted(pages)
    got: FreeProvision | None = _override_for(*filing)
    by_eye = got is not None
    if got is None:
        if stated := _stated(_STOCK, pages, factor):
            return stated
        got = classify_free_provision([pages[p] for p in numbers])
        if not got.disclosed:
            return _stated(_ALSO, pages, factor) or _all_cancelled(pages, factor)
    scale = 1 if got.unit_normalised else factor
    page = numbers[got.source_page] if got.source_page is not None and 0 <= got.source_page < len(numbers) else None
    return dict(
        item="free_provision", value=None if got.free_provision is None else float(got.free_provision * scale),
        before=None if got.free_provision_prior is None else float(got.free_provision_prior * scale),
        page=page, sentence=got.snippet.removeprefix("MANUAL: "), by_eye=by_eye,
    )


def read_sentences(capture_db: str, filing: tuple[str, str, str], factor: int | None) -> list[dict]:
    """Every figure of one report that stands in its text, with the page and the sentence. No amount without its unit."""
    pages = pages_of(capture_db, filing)
    provision = read_free_provision(pages, filing, factor) if factor else None
    return read_counts(pages) + ([provision] if provision else [])


LEAP = 0.25  # a count that differs by more from both neighbours, which agree with each other
_MET = 0.02  # two reports of the same free provision, one of them rounded to a million


def judge_sentences(filings: list[dict]) -> None:
    """Give every figure of `said` its verdict and evidence, from the bank's other reports and its own sum."""
    at = {(x["bank"], x["kind"], x["period"], f["item"]): f for x in filings for f in x.get("said", ())}
    other_kind = {"unconsolidated": "consolidated", "consolidated": "unconsolidated"}
    for (bank, kind, period, item), f in at.items():
        for_, against = set(), set()
        if f["value"] is None:
            f["verdict"], f["evidence"] = "read", ""
            continue
        same = lambda a, b: a == b or item == "free_provision" and abs(a - b) <= _MET * max(abs(a), abs(b))  # noqa: B023, E731
        if period.endswith("Q4"):  # what the four reports of the next year print for this year-end
            later = [at.get((bank, k, f"{int(period[:4]) + 1}Q{q}", item)) for q in (1, 2, 3, 4) for k in (kind, other_kind[kind])[: 1 + item.startswith("branches")]]
            said = [z["before"] for z in later if z and z["before"] is not None]
            (for_ if any(same(v, f["value"]) for v in said) else against if said else set()).add("report")
        twin = at.get((bank, other_kind[kind], period, item))
        if twin and twin["value"] is not None and same(twin["value"], f["value"]):
            for_.add("other kind")
        parts = [at.get((bank, kind, period, f"branches_{x}")) for x in ("domestic", "foreign", "total")]
        if item.startswith("branches") and all(z and z["value"] is not None for z in parts) and parts[1]["value"]:
            (for_ if parts[0]["value"] + parts[1]["value"] == parts[2]["value"] else against).add("sum")
        if f.get("note") is not None:  # the year-end note on branches, by country; a group counts more than the bank's own
            if f["note"] == f["value"]:
                for_.add("note")
            elif item == "branches_domestic":
                against.add("note")
        if item != "free_provision":
            near = [at.get((bank, kind, _quarter(period, n), item)) for n in (-1, 1)]
            if all(z and z["value"] for z in near):
                a, b = (z["value"] for z in near)
                if abs(a - b) <= 0.15 * max(a, b) and abs(f["value"] - a) > LEAP * max(a, f["value"]) and abs(f["value"] - b) > LEAP * max(b, f["value"]):
                    against.add("neighbours")
        if f.get("by_eye"):
            for_.add("eye")
        f["verdict"] = "doubtful" if against and not for_ & {"report", "eye", "note"} else "proven" if for_ & {"report", "sum", "note"} else "read"
        f["evidence"] = " ".join([*sorted(for_), *(f"!{x}" for x in sorted(against))])


def _quarter(period: str, n: int) -> str:
    k = int(period[:4]) * 4 + int(period[-1]) - 1 + n
    return f"{k // 4}Q{k % 4 + 1}"
