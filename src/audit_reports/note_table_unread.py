"""Which tables of the layout does a report print that were not read from it?

A table that is missing from the dataset is one of two things: the bank does not give the
note, or it does and the reader did not recognise it. The report's own text tells them
apart. The names of the table's rows are looked for in the lines that print a figure or a
dash and belong to no table already read, on two pages in a row; most of them there means
that the table stands on that page. What the words cannot tell (a page that is a picture, a
bank's own wording) is left to `note_table_status`, which asks the bank's other reports.
"""

from __future__ import annotations

import collections
import difflib
import functools
import math
import re
import sqlite3

from src.audit_reports.note_table_grid import NUMBERED_TITLE
from src.audit_reports.note_table_headers import low

PRINTED = 0.6  # share of a table's row names, weighted by how rare they are; looked up in 290 reports on 2027-01-02
_HAS_ITS_OWN = {"form-85-onceki"}  # the prior period of form-85 is form-86
_OVER_ITS_COLUMNS = {"form-33": "Standart nitelikli ve yakın izlemedeki krediler"}  # printed without a title, under the loans by class
_FIGURE_LAST = re.compile(r"(?:\(?\d[\d.,]*\)?%?|[-–—]+)\s*$")

_PROFIT_SHARE = re.compile(r"k[aâ]r\s+pay(lar)?[ıiIİ]", re.I)


def _in_words_of(side: str, text: str | None) -> str:
    """A participation bank pays a share of profit where the layout says interest."""
    return _PROFIT_SHARE.sub(lambda m: "faizler" if m.group(1) else "faiz", text or "") if side == "K" else text or ""


def _name(text: str | None) -> str:
    return re.sub(r"[^a-z]", "", low(text or ""))


@functools.lru_cache(maxsize=2)
def _layout(names: tuple[tuple[str, ...], ...]) -> tuple[list[frozenset[str]], dict[str, float]]:
    """The rows' names as letters only, cut to what fits one printed line, and the weight of each."""
    rows = [frozenset(x[:34] for x in map(_name, table) if len(x) >= 4) for table in names]
    spread = collections.Counter(x for table in rows for x in table)
    return rows, {x: math.log(1 + len(names) / n) for x, n in spread.items()}


def _titled(title: str, lines: list[str]) -> bool:
    """Do two lines in a row hold most of the words of a note's title?"""
    words = [w[:8] for w in map(_name, title.split()) if len(w) >= 5]
    return any(sum(w in a + b for w in words) >= 0.6 * len(words) for a, b in zip(lines, [*lines[1:], ""]))


_NONE = re.compile(r"bulunmamakta|bulunmamis|yoktur|mevcut degil|hazirlanmami|verilmemis")
_AMOUNT = re.compile(r"\d{1,3}(?:[.,]\d{3})+(?!\d)|\d\s+[\d-]|[-–—]\s+[-–—\d]")
_ANY_TITLE = re.compile(r"iliskin|bilgi|aciklama|tablo|dipnot|hesab|banka(?!l)|grup")  # words that tell no note from another
_BY_RULE = re.compile(r"bankalarca kamuya.*?uyarinca")  # "… Tebliğ'in 25'inci maddesi uyarınca ara dönemde hazırlanmamıştır": notes due once a year
_ANY_SENTENCE = re.compile(r"bilanco|tarih|itibar|katilim|ortakl|donem|herhangi|aralik|eylul|haziran|ocak")

_PRINTED_AS = {  # where the banks' title is not the layout's: the words it must have, and others it may have
    "form-63": [
        ("riskten korunma türev finansal negatif", "amaçlı araçlara borçlara yükümlülüklere ilişkin farklar tablosu"),
        ("riskten korunma türev finansal borçlar", "amaçlı araçlara ilişkin negatif farklar tablosu"),
    ],
    "form-66": [("sermaye benzeri", "kredilere borçlanma araçlarına ilişkin")],
    "form-88": [("grubu vadeli işlemler opsiyon", "ana ortaklık katılım dahil olduğu risk yaptığı sözleşmeleri benzeri diğer sözleşmelere")],
    "ek-121": [("merkezi karşı", "taraf tarafa olan riskler mkt kkr")],
    "ek-satis-amacli": [("satış amaçlı tutulan duran varlıklar", "elde ve durdurulan faaliyetlere ilişkin borçlar hakkında")],
}


def _in_brackets(text: str) -> tuple[str, list[str]]:
    """The text without what stands in brackets, and that: "(31 Aralık 2019: … (“TL”) … bulunmaktadır)" is one of them."""
    out, held, depth = [], [], 0
    for ch in text:
        if ch == "(":
            depth += 1
            held.append("") if depth == 1 else None
        elif ch == ")":
            depth = max(0, depth - 1)
        elif depth:
            held[-1] += ch
        else:
            out.append(ch)
    return "".join(out), held


def _sections(lines: list[tuple[int, str]]) -> list[tuple[int, list[str]]]:
    """(page, lines) from each title to the next. A line with "Bulunmamaktadır." alone under it, or at its own end, is a title without a number too, and nothing follows that word."""
    bare = [len(_NONE.sub("", x := low(re.sub(r"\([^()]*\)?", " ", text or "")))) < 12 and bool(_NONE.search(x)) for _, text in lines]
    out: list[tuple[int, list[str]]] = []
    for k, (page, text) in enumerate(lines):
        text = text or ""
        new = not out or out[-1][0] != page
        if not new and not bare[k]:
            goes_on = len(out[-1][1]) == 1 and NUMBERED_TITLE.match(out[-1][1][0])  # the second line of a long title
            closed = k > 0 and bare[k - 1] and not re.match(r"\s*\(|[^()]*\)", text)
            whole = re.search(r"[^\W\d_]{4,}[^:]*:\s*(?:bulunmamaktadir|yoktur)\W*$", low(text)) is not None  # "İştirak … bilgiler: Bulunmamaktadır." (AKBNK)
            new = bool(NUMBERED_TITLE.match(text)) or closed or whole or (k + 1 < len(lines) and bare[k + 1] and not goes_on)
        if new:
            out.append((page, []))
        out[-1][1].append(text)
    return out


def said_none(T: list[dict], results: dict[int, dict], capture_db: str, filing: tuple[str, str, str], side: str) -> dict[int, tuple[str, int, float]]:
    """Notes of which the report says that there is nothing to give: "Repo işlemlerine konu olan …: Bulunmamaktadır."

    The title and the note's name must be the same in both directions, and no figure may stand before the next title: a bank
    that has no deposits with seven days' notice says so above its table of deposits. What stands in brackets is the prior period's.
    """
    con = sqlite3.connect(f"file:{capture_db}?mode=ro", uri=True)
    lines = con.execute("select page, text from bank_audit_document_lines where bank_ticker=? and period=? and kind=? order by page, line_order", filing).fetchall()
    con.close()
    lines = [(page, _in_words_of(side, text)) for page, text in lines]
    words = lambda text: {w[:8] for w in map(_name, text.split()) if len(w) >= 5 and not _ANY_TITLE.search(w)}  # noqa: E731
    names = [
        (i, words(must), _name(must + may)) for i, B in enumerate(T)
        if not B["id"].startswith("stmt-") and not results.get(i, {}).get("cells") and B.get("only", side) == side
        for must, may in _PRINTED_AS.get(B.get("prior_of") or B["id"], [(B["name"], "")])
    ]  # fmt: skip
    out = {}
    for page, text in _sections(lines):
        whole = " ".join(text[:8])
        said, held = _in_brackets(whole)
        if not (none := _NONE.search(low(said))) or _AMOUNT.search(re.sub(r"\d\d?[./ ]\d\d?[./ ]\d{4}", " ", said)):
            continue
        before = [b for b in held if re.search(r"20\d\d", b)]
        also_before = all(_NONE.search(low(b)) for b in before)
        first, second = (re.sub(r"\([^()]*\)?", " ", " ".join(x)) for x in (text[:1], text[1:2]))
        for title in (said[: none.start()].split(":")[0], first, f"{first} {second}", second):
            there, letters = words(title), _name(title)
            sentence = {w for w in words(_BY_RULE.sub(" ", low(said[said.find(title) + len(title) : none.start()]))) if not _ANY_SENTENCE.search(w)}
            for i, mine, name in names:
                if i in out or not mine or not there or (T[i].get("prior_of") and not also_before):
                    continue
                if any(w not in letters for w in mine) or sum(w[:6] in name for w in there) < 0.75 * len(there):
                    continue
                if sum(w[:6] not in name for w in sentence) <= 3:  # the sentence speaks of the note, not of one thing in it
                    out[i] = ("none", page, 1.0)
    return out


_OUTLINE = re.compile(r"^\W*(?:[IVXL]+\b[. ]*|\d{1,2}(?:\.\d{1,2})*(?!\d)[. ]*)?")


def empty_rows(T: list[dict], G: list[dict], results: dict[int, dict], capture_db: str, filing: tuple[str, str, str]) -> set[tuple[int, int]]:
    """What a row of a main statement without a figure is: its name with nothing beside it, or not in the report at all.

    The first ("V. Nakden Gerçekleştirilen Sermaye Artırımı", ISCTR 2020) goes to `blank` of its table: its name stands alone on
    a line between the rows before and after it. The second is returned as (table, row): nothing like the name is on the pages of
    the statement (a bank without expected losses prints no "BEKLENEN ZARAR KARŞILIKLARI GİDERLERİ", DUNYAK), and between the rows
    before and after it no row of figures is left without a place, which could be the one sought.
    """
    con = sqlite3.connect(f"file:{capture_db}?mode=ro", uri=True)
    lines = collections.defaultdict(list)
    for page, n, text in con.execute("select page, line_order, text from bank_audit_document_lines where bank_ticker=? and period=? and kind=? order by page, line_order", filing):
        lines[page].append((page, n, text or ""))
    con.close()
    bare = lambda text: _name(re.sub(r"\([^()]*\)?", " ", _OUTLINE.sub("", text)))  # noqa: E731
    alike = lambda a, b: difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()  # noqa: E731
    taken = {at for r in results.values() for at in (*(r.get("used") or ()), *(e["at"] for e in r.get("extra", ()) if "at" in e))}
    absent = set()
    for i, r in results.items():
        if not T[i]["id"].startswith("stmt-") or not r["cells"]:
            continue
        place: dict[int, tuple[int, int]] = {}
        for (no, _), at in r["source"].items():
            place[no] = min(place.get(no, at), at)
        pages = sorted({page for page, _ in place.values()})
        text = [line for page in pages for line in lines[page]]
        names = [bare(line[2]) for line in text]
        left = [
            (G[g]["page"], row["line"]) for g in {at[0] for at in r["used"]} for k, row in enumerate(G[g]["rows"])
            if (g, k) not in taken and sum(v is not None for v in row["cells"] or ()) >= 2
        ]  # fmt: skip
        rows = [no for no, _ in T[i]["rows"]]
        have = {no for no, _ in r["cells"]} | set(r["labels"]) | set(r.get("blank") or ())
        for k, (no, form) in enumerate(T[i]["rows"]):
            name = bare(form)
            if no in have or len(name) < 5:
                continue
            first = max((place[x] for x in rows[:k] if x in place), default=(0, 0))
            last = min((place[x] for x in rows[k + 1 :] if x in place), default=(10**6, 0))
            for n, (page, line, printed) in enumerate(text):
                alone = not _FIGURE_LAST.search(printed) and all(names[x] for x in (n - 1, n + 1) if 0 <= x < len(text))
                if first < (page, line) <= last and alone and alike(name, names[n]) >= 0.94:
                    r.setdefault("blank", {})[no] = printed.strip()
                    break
            else:
                on_page = any(name in a + b or alike(name, a) >= 0.88 or alike(name, a + b) >= 0.88 for a, b in zip(names, [*names[1:], ""]))
                if not any(first < at < last for at in left) and not on_page and "toplam" not in name:
                    absent.add((i, no))
    return absent


def printed_unread(
    T: list[dict], G: list[dict], results: dict[int, dict], used: set, capture_db: str, filing: tuple[str, str, str], side: str
) -> dict[int, tuple[str, int, float]]:
    """Catalogue index → (state, page, share of its names found) for the tables that were not read and whose rows are printed.

    `used` are the rows of G given to a table. "printed": the dataset does not have these lines. "similar": it has them, as a
    table of the bank's own under the bank's own headings: this note under another name, or another note with the same row names.
    """
    kept = {(grid["page"], row["line"]) for grid in G for row in grid["rows"] if row["cells"]}
    taken = {(G[g]["page"], G[g]["rows"][row]["line"]) for g, row in used}
    con = sqlite3.connect(f"file:{capture_db}?mode=ro", uri=True)
    pages, numbers = collections.defaultdict(list), collections.defaultdict(list)
    for page, ln, text in con.execute(
        "select page, line_order, text from bank_audit_document_lines where bank_ticker=? and period=? and kind=? order by 1, 2", filing
    ):
        pages[page].append((_name(_in_words_of(side, text)), bool(_FIGURE_LAST.search((text or "").strip())), (page, ln) in taken))
        numbers[page].append(ln)
    con.close()
    around = {page: [lns[max(0, k - 1) : k + 2] for k in range(len(lns))] for page, lns in numbers.items()}
    beside = {}
    for page, lines in pages.items():
        # a name of two lines has its figures on either; the line of another table gives it none
        figures = [any(f and not t for _, f, t in lines[max(0, k - 1) : k + 2]) for k in range(len(lines))]
        held = [any((page, ln) in kept for ln in near) for near in around[page]]
        beside[page] = [(name, h) for (name, _, t), f, h in zip(lines, figures, held) if f and not t]
    rows, weight = _layout(tuple(tuple(row[1] for row in B["rows"]) for B in T))
    whole_page = {page: "|".join(name for name, _ in names) for page, names in beside.items()}
    out = {}
    for i, B in enumerate(T):
        if results.get(i, {}).get("cells") or B.get("only", side) != side or not rows[i] or B.get("id") in _HAS_ITS_OWN:
            continue
        whole = sum(weight[x] for x in rows[i])
        found = {page: sum(weight[x] for x in rows[i] if x in text) for page, text in whole_page.items()}
        best = max(found, key=lambda p: (found[p], -p), default=None)
        if best is None or found[best] + max(found.get(best - 1, 0), found.get(best + 1, 0)) < PRINTED * whole:
            continue
        near = [(page, *line) for page in (best - 1, best, best + 1) for line in beside.get(page, ())]
        hits = [(k, x) for k, (_, name, _) in enumerate(near) for x in rows[i] if -1 < name.find(x) <= 3]  # after "a)", "iii."
        reach = 2 * len(B["rows"]) + 8  # lines: names of two, and the headings of a second part
        runs = [({x for k, x in hits if first <= k < first + reach}, first) for first, _ in hits]
        names, first = max(runs, key=lambda r: (sum(weight[x] for x in r[0]), -r[1]), default=(set(), 0))
        share = sum(weight[x] for x in names) / whole
        title = _OVER_ITS_COLUMNS.get(B.get("prior_of") or B.get("id"), B["name"])
        if share >= PRINTED and len(rows[i]) < 5 and not _titled(title, [name for p in (near[first][0] - 1, near[first][0]) for name, *_ in pages.get(p, ())]):
            continue  # "Kamu", "Özel", "ABD Doları", "Avro": words of any page, until its title stands there too (KUVEYT, AKTIF)
        if share >= PRINTED:
            there = [near[k][2] for k, _ in hits if first <= k < first + reach]
            out[i] = ("similar" if 2 * sum(there) >= len(there) else "printed", near[first][0], round(share, 2))
    return out
