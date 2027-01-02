"""Read the main statements of a BRSA report into the reporting form's own layout.

`note_tables.py` reads the footnotes; this reads the balance sheet, the income
statement, the cash flow and the equity movements, with every period the page
prints. The `bank_audit_*` lanes keep the current period only and are read by a
different engine, so the two can check each other (`note_table_validator.py`).

A printed row belongs to a form row by its name, its outline code and its place
in the order. Columns are known by the statement itself, so they are accepted
only when what the page prints agrees: TL + FC = total in the balance sheet,
the parts adding up to equity in the equity statement, the headings' periods.
"""

from __future__ import annotations

import collections
import re

from src.audit_reports.note_table_headers import low, sim

_CODE = re.compile(r"^\s*([A-Z]|[IVX]{1,6}|\d{1,2}(?:\.\d{1,2}){0,3})\s*[.)]?\s+|^\s*(\d{1,2}(?:\.\d{1,2}){1,3})\.?|^\s*([IVX]{1,6}|[A-C])\.")
_WINDOW = 45  # the statements stand before the notes
_BALANCE_SHEET = re.compile(r"bilanco \(?finansal durum tablosu")


def _code(label: str) -> str:
    m = _CODE.match(label)
    return next((g for g in m.groups() if g), "") if m else ""


def _name(label: str) -> str:
    """Row name without its code; the participation banks' words read as the form's."""
    s = re.sub(r" *\bilisikteki\b.*", "", low(_CODE.sub("", label, count=1)))  # the line printed under every statement
    s = re.sub(r"\(sadece karsilik ayir\w* bankalar[^)]*\)?|\(\d[\d.,\-]*\)|\(\d\.[ivx]+\.\d+\)|\([ivx+\-. …±]+\)|\*", " ", s)
    s = re.sub(r"\(?\b[ivx]{1,5} ?- ?\(?[a-z0-9]{1,3}\b.*$|\b5\.\d\.\d+.*$", " ", s)  # note references: "IV-i", "II-(2)"
    s = re.sub(r"kar pay(lari|i)\b", "faiz", s)
    s = re.sub(r"^\W*(toplam (aktif|varlik)\w*|aktif(ler)? toplami)\W*$", "varliklar toplami", s)  # TSKB
    s = re.sub(r"^\W*(toplam (pasif|yukumluluk)\w*|pasif(ler)? toplami)\W*$", "yukumlulukler toplami", s)
    s = re.sub(r"^\W*kredi musterilerinin fon\w*", "mustakrizlerin fonlari", s)  # ICBCT 2026Q3
    return re.sub(r"\s+", " ", re.sub(r"(ozel cari|katilim fon\w*|toplanan fon\w*)", "mevduat", s)).strip()


def _score(form: dict, row: dict) -> float:
    s = max(sim(form["name"], n) for n in row["names"]) if row["names"] else 0.0
    if form["code"] and form["code"] == row["code"]:
        # "1.3 Varlıklar 32.703.013 …" under two lines with the beginning of the name (EXIM 2026Q1)
        rest = not row["names"] or len(row["names"][0]) < 3 or any(len(n) > 7 and form["name"].endswith(f" {n}") for n in row["names"])
        s = s + 0.3 if s >= 0.3 else 0.62 if rest else s
    return s


def _align(form: list[dict], rows: list[dict]) -> list[tuple[int, int, float]]:
    """Best order-keeping pairing of form rows with printed rows."""
    n, m = len(form), len(rows)
    best = [[0.0] * (m + 1) for _ in range(n + 1)]
    score = [[_score(f, r) for r in rows] for f in form]
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            s = score[i - 1][j - 1]
            best[i][j] = max(best[i - 1][j], best[i][j - 1], best[i - 1][j - 1] + s - 0.3 if s >= 0.55 else 0.0)
    out, i, j = [], n, m
    while i and j:
        s = score[i - 1][j - 1]
        if s >= 0.55 and abs(best[i][j] - (best[i - 1][j - 1] + s - 0.3)) < 1e-9:
            out.append((i - 1, j - 1, s))
            i, j = i - 1, j - 1
        elif best[i][j] == best[i - 1][j]:
            i -= 1
        else:
            j -= 1
    return out[::-1]


def _rows(G: list[dict]) -> list[dict]:
    out = []
    opens = next((g["page"] for g in G if _BALANCE_SHEET.search(low(g["context"]))), 1)
    opens = opens if opens > _WINDOW else 1  # an annual report holds the audited statements in its middle (EXIM 2020Q4)
    for gi, g in enumerate(G):
        if g["page"] < opens:
            continue
        if g["page"] >= opens + _WINDOW:
            break
        for q, r in enumerate(g["rows"]):
            if r["cells"]:
                names = list(dict.fromkeys(_name(v) for v in r["variants"]))
                code = _code(r["label"])
                first = r["cells"][0]
                if not code and first and re.fullmatch(r"\d{1,2}\.\d{1,2}", f"{first:g}"):
                    code = f"{first:g}"  # the outline code was captured as a figure
                out.append(
                    dict(grid=gi, at=(gi, q), page=g["page"], code=code, names=names, row=r, n_cols=g["n_cols"])
                )
    return out


def _figures(rows: list[dict]) -> list[int]:
    """The printed columns that carry figures; outline codes and note references left out."""
    filled = collections.Counter(j for r in rows for j, v in enumerate(r["row"]["cells"]) if v is not None)
    use = [j for j in sorted(filled) if filled[j] >= 0.3 * len(rows)]
    while use:
        v = [r["row"]["cells"][use[0]] for r in rows if r["row"]["cells"][use[0]] is not None]
        outline = sum(f"{r['row']['cells'][use[0]] or 0:g}" == r["code"] for r in rows)
        if outline >= 0.8 * len(v):  # "1.1", "1.2": the codes of the rows, captured as a column of figures
            use = use[1:]
            continue
        if any(abs(x) >= 100 for x in v) or filled[use[0]] == max(filled.values()):
            break
        use = use[1:]
    return use


def _near(a: float, b: float) -> bool:
    return abs(a - b) <= max(2.0, 2e-6 * abs(b))


def _years(text: str) -> int | None:
    years = [int(y) for y in re.findall(r"20\d\d", text)]
    return max(years) if years else None


def _periods(header: dict, use: list[int]) -> list[str | None]:
    """Current or prior for each printed column; the later year is the current period."""
    named = [(header["cols"].get(j) or {}).get("period") for j in use]
    named = [p if p in ("cari", "onceki") else None for p in named]
    if len(use) > 1 and (None in named or len(set(named)) == 1):
        years = [_years((header["cols"].get(j) or {}).get("text", "")) for j in use]
        if None not in years and len(set(years)) == 2:
            return ["cari" if y == max(years) else "onceki" for y in years]
    return named


def _printed_order(header: dict, n: int) -> list[str] | None:
    """Current or prior for n columns, from the names or years printed above them in one line."""
    text = low(f"{header.get('context', '')} {header['text']}")
    names = re.findall(r"(cari|onceki) donem", text)[-n:]
    years = [int(y) for y in re.findall(r"20\d\d", text)][-n:]
    for said in (names, ["cari" if y == max(years) else "onceki" for y in years]):
        if len(said) == n and said.count("cari") == n // 2 and said[0] == "cari":
            return said
    return None


_FROM = re.compile(r"\b0?1[ ./-]{1,2}(ocak|nisan|temmuz|ekim|0[147]|10)\b")


def _only_period(header: dict, use: list[int]) -> str | None:
    """The period of a statement with one column: each period on its own page."""
    period = _periods(header, use)[0] or header.get("period")
    if period in ("cari", "onceki"):
        return period
    said = {p for p in ("cari", "onceki") if f"{p} donem" in low(f"{header.get('context', '')} {header['text']}")}
    if not said and _FROM.search(low(header["text"])):  # "1 Ocak - 31 Aralık" and no more (DUNYAK 2024Q4)
        header["assumed"] = True  # the current period, kept as unconfirmed
        return "cari"
    return said.pop() if len(said) == 1 else None


def _quarter_beside(header: dict, use: list[int]) -> bool:
    """Two columns, "1 Ocak - 30 Eylül" and "1 Temmuz - 30 Eylül": one period and its last three months (DUNYAK 2024)."""
    since = [_FROM.search(low((header["cols"].get(j) or {}).get("text", ""))) for j in use]
    return all(since) and since[0][1] in ("ocak", "01") and since[1][1] not in ("ocak", "01")


def _triples_hold(rows: list[dict], use: list[int]) -> bool:
    ok = n = 0
    for r in rows:
        c = r["row"]["cells"]
        for k in range(0, len(use), 3):
            tl, fc, total = (c[j] for j in use[k : k + 3])
            if total:
                n += 1
                ok += _near((tl or 0) + (fc or 0), total)
    return n >= 5 and ok >= 0.9 * n


def _balance_columns(rows: list[dict], use: list[int], header: dict, _) -> dict[int, int] | None:
    """TL, FC and total for each period printed; a restated older period to the right is not read."""
    if len(use) not in (3, 6, 9) or not _triples_hold(rows, use):
        return None
    use = use[:6]
    period = _periods(header, use)[2::3]
    if len(use) == 3:
        period = period[0] or header["period"]
        return dict(zip((2, 3, 4) if period == "cari" else (5, 6, 7), use)) if period else None
    if period == [None, None]:  # one heading over all six
        text = low(header.get("context", "") + " " + header["text"])
        both = _printed_order(header, 2) if "onceki" not in text else None  # TSKB 2021Q4: "Cari Dönem" twice, over two dates
        if not both and (0 <= text.find("onceki") < text.find("cari") or text.find("onceki") < 0 <= text.find("cari")):
            return None
        header["assumed"] = "cari" not in text  # nothing printed: the form's order, kept as unconfirmed
    return dict(zip(range(2, 8), use)) if period[0] != "onceki" and period[1] != "cari" else None


def _income_columns(rows: list[dict], use: list[int], header: dict, profit: set[float]) -> dict | None:
    """2 year to date, 3 the same a year ago, 4 and 5 the last three months of each.

    Banks order the four columns in two ways and head them loosely. The
    statement of comprehensive income repeats the profit of the year to date,
    current and prior, and so does the equity statement, so they say which
    columns those are.
    """
    period = _periods(header, use)
    if len(use) == 1:
        period = _only_period(header, use)
        return {2 if period == "cari" else 3: use[0]} if period else None
    if len(use) not in (2, 4):
        return None
    interest = [r for r in rows if r["code"] in ("I", "II")] or [r for r in rows if r["code"] in ("1.1", "2.1")]
    size = [sum(abs(r["row"]["cells"][j] or 0) for r in interest) for j in use]
    if len(use) == 2 and period == [None, None] and _quarter_beside(header, use):
        if not (one := _only_period(header, use)):
            return None
        period = [one, one]
    if len(use) == 2 and period[0] and period[0] == period[1]:  # the same, with its last three months beside it (EMLAK)
        whole, quarter = (2, 4) if period[0] == "cari" else (3, 5)
        if size[0] == size[1]:
            return None
        return dict(zip((whole, quarter) if size[0] > size[1] else (quarter, whole), use))
    net = next((r["row"]["cells"] for r in reversed(rows) if r["code"] == "XXV"), None)
    if len(use) == 2:
        if period[0] == "onceki" or period[1] == "cari":
            return None
        return dict(zip((2, 3), use))
    if None in period:
        period = _printed_order(header, len(use)) or period

    def longer(whole: int, quarter: int) -> bool:
        """Nine months earn more interest than three, unless the bank was founded in the last three (HAYATK 2023Q3)."""
        same = all(r["row"]["cells"][use[whole]] == r["row"]["cells"][use[quarter]] for r in rows)
        return size[whole] > size[quarter] or same and size[whole] > 0

    fits = []
    for forms in ((2, 4, 3, 5), (2, 3, 4, 5)):
        at = dict(zip(forms, range(4)))
        if not (longer(at[2], at[4]) and longer(at[3], at[5])):
            continue
        said = sum(p == ("cari" if f in (2, 4) else "onceki") for f, p in zip(forms, period) if p)
        against = sum(p is not None for p in period) - said
        pair = net and [net[use[at[2]]], net[use[at[3]]]]
        proven = bool(pair) and all(abs(v) >= 100 and v in profit for v in pair)
        fits.append((proven, -against, forms))
    fits.sort(reverse=True)
    if not fits or len(fits) == 2 and fits[0][:2] == fits[1][:2] or fits[0][1] and not fits[0][0]:
        return None
    return dict(zip(fits[0][2], use))


def _cash_columns(rows: list[dict], use: list[int], header: dict, _) -> dict[int, int] | None:
    period = _periods(header, use)
    if len(use) == 1:
        period = _only_period(header, use)
        return {2 if period == "cari" else 3: use[0]} if period else None
    if len(use) != 2:
        return None
    if None in period:
        period = _printed_order(header, 2) or period
    if period == [None, None]:
        header["assumed"] = True  # nothing printed: the form's order, kept as unconfirmed
    return dict(zip((2, 3), use)) if period in (["cari", "onceki"], [None, None]) else None


_CLOSES = re.compile(r"^(varliklar|yukumlulukler) toplami|^hisse basina")


def _words(name: str) -> list[str]:
    return re.findall(r"[a-z]{3,}", name)


def _pair_rows(form: list[dict], rows: list[dict]) -> list[tuple[int, int, float]]:
    """Aligned rows, and nameless printed rows that exactly fill the gap between two aligned ones."""
    pairs = _align(form, rows)
    out = list(pairs)
    for (a, b, _), (c, d, _) in zip(pairs, pairs[1:]):
        if c - a == d - b > 1 and all(not any(len(n) > 2 for n in rows[k]["names"]) for k in range(b + 1, d)):
            out += [(a + k, b + k, 0.5) for k in range(1, c - a)]
    for a, f in enumerate(form):  # "25.1 Grubun Karı", "25.2 Azınlık Payları Karı" and only then "XXV. DÖNEM NET KARI" (TAKAS 2025)
        if f["code"] and a not in {x for x, *_ in out}:
            near = [c for x, c, _ in out if abs(x - a) <= 3]
            free = [k for k in range(min(near) - 3, max(near) + 4) if 0 <= k < len(rows) and rows[k]["code"] == f["code"]] if near else []
            if len(free) == 1 and free[0] not in {c for _, c, _ in out} and (s := _score(f, rows[free[0]])) >= 1.1:
                out.append((a, free[0], s))
    closes = _CLOSES.search(form[-1]["name"])
    left = sum(not f.get("added") for f in form[pairs[-1][0] + 1 :]) if pairs else 0  # the minorities' rows stand in consolidated reports
    if closes and 1 <= left <= (3 if "hisse" in closes[0] else 1):
        # the figures of the last row lost their name: it runs off the page (AKBNK 2026) or is not there ("Azınlık Payları" before it, ANADOLU)
        last = next((k for k in range(pairs[-1][1] + 1, min(pairs[-1][1] + 4, len(rows))) if not any(_words(n) for n in rows[k]["names"])), None)
        if last:
            count = [sum(v is not None for v in r["row"]["cells"]) for r in rows[: last + 1] if r.get("grid") == rows[last].get("grid")]
            whole = [v for v in rows[last]["row"]["cells"] if v and v == int(v)]
            # earnings per share are no whole numbers: "(IV-g) (17) (15)" are the minorities' of the row above (AKBNK 2026Q3)
            if count[-1] >= max(2, sorted(count)[len(count) // 2] - 1) and not (whole and "hisse" in closes[0]):
                out.append((len(form) - 1, last, 0.5))
    return sorted(out)


_COLUMNS = {"balance": _balance_columns, "income": _income_columns, "cash": _cash_columns}


def _result(B: dict, parts: list[tuple], G: list[dict], coverage: float, how: list[str]) -> dict:
    """parts: (row no, printed row, form column -> printed column)."""
    cells, labels, source, headings, taken = {}, {}, {}, {}, set()
    for no, r, columns in parts:
        header = G[r["grid"]]["headers"][r["row"]["header"]]
        labels.setdefault(no, max(r["row"]["variants"], key=len) if len(r["row"]["label"]) < 6 else r["row"]["label"])
        taken.add(r["at"])
        for c, j in columns.items():
            v = r["row"]["cells"][j]
            if v is not None and (no, c) not in cells:
                cells[no, c] = v
                source[no, c] = (r["page"], r["row"]["line"])
            headings.setdefault(c, ((header["cols"].get(j) or {}).get("text", ""), header["text"]))
    return dict(
        page=min((p for p, _ in source.values()), default=0),
        coverage=round(coverage, 2),
        heading=1.0,
        how=["başlık"] if cells else how,
        why="okundu" if cells else "/".join(sorted(set(how))) or "bulunamadı",
        cells=cells,
        labels=labels,
        source=source,
        headings=headings,
        extra=[],
        used=taken,
    )


def _read_one(B: dict, printed: list[dict], G: list[dict], used: set, profit: set) -> dict:
    """The statement on one page, or spread over pages by rows or by period."""
    form = [dict(code=_code(label), name=_name(label), no=no, added=no in B["added"]) for no, label in B["rows"]]
    size = B["size"]
    by_grid = collections.defaultdict(list)
    for r in printed:
        if r["at"] not in used:
            by_grid[r["grid"]].append(r)
    found = []
    alone = {gi for gi, rows in by_grid.items() if len(_pair_rows(form, rows)) >= 0.6 * size}
    for gi, rows in by_grid.items():
        for join in ((gi,), (gi, gi + 1), (gi, gi + 1, gi + 2)):
            if join[-1] not in by_grid or len(alone & set(join)) > 1:  # the whole statement twice: one page for each period
                break
            pairs = _pair_rows(form, [r for g in join for r in by_grid[g]])
            all_rows = [r for g in join for r in by_grid[g]]
            if len(pairs) >= 0.5 * size:
                found.append((sum(s for *_, s in pairs) / size - 0.02 * len(join), join, pairs, all_rows))
    if not found:
        return _result(B, [], G, 0, [])
    top = max(x[0] for x in found)
    parts, how, have, seen, coverage, assumed = [], [], set(), set(), 0.0, False
    for score, join, pairs, rows in sorted(found, key=lambda x: (-round(len(x[2]) / size, 1), x[1])):
        beside = len(join) == 1 and (join[0] - 1 in seen or join[0] + 1 in seen)  # the other period's page
        if score < top - (0.3 if beside and join[0] in alone else 0.12) or seen & set(join):
            continue
        for gi in join:
            mine = [(form[i]["no"], rows[j]) for i, j, _ in pairs if rows[j]["grid"] == gi]
            if len(mine) < 3:
                continue
            data = [r for _, r in mine]
            header = G[gi]["headers"][collections.Counter(r["row"]["header"] for r in data).most_common(1)[0][0]]
            above = " ".join(h["text"] for h in G[gi]["headers"].values())
            header = {**header, "context": f"{G[gi]['context']} {above}"}
            columns = _COLUMNS[B["statement"]](data, _figures(data), header, profit)
            before = parts[-1] if parts and parts[-1][1]["grid"] == gi - 1 and gi - 1 in join else None
            if before and list(before[2].values()) == _figures(data)[: len(before[2])]:
                columns = before[2]  # the statement goes on under the heading above
            assumed |= bool(columns and header.get("assumed"))
            if not columns:
                how.append("sütunlar doğrulanmadı")
                continue
            if B["statement"] == "income" and set(columns) == {2, 3} and 2 in have and gi not in seen:
                columns = {c + 2: j for c, j in columns.items()}  # the last three months on their own page
            if len(join) == 1 and have & set(columns):
                continue
            parts += [(no, r, columns) for no, r in mine]
            coverage = max(coverage, len(pairs) / size)
            seen |= {gi}
        have |= {c for *_, columns in parts for c in columns}
    out = _result(B, parts, G, coverage or top, how)
    return {**out, "how": ["sıra"]} if assumed else out


# ------------------------------------------------------------------ equity
_AFTER_OPENING = re.compile(r"tms 8")  # the opening balance is the row above this one, whatever it is called

_OPENING = re.compile(r"\b(onceki donem sonu|donem basi) bakiyesi$")
_CLOSING = re.compile(r"^donem sonu bakiye")
_ONLY_FIGURES = re.compile(r"(\(?\d[\d.,]*\)?\s+|-\s+){6}")  # "5.200 3.506 - 1.895 22.017 … Kâr veya Zar": what follows is from under the table


def _joined_pages(G: list[dict]) -> tuple[list[dict], list[dict]]:
    """Equity pages the capture cut into pieces of different widths, put back on one set of columns.

    Returns the grids with one more for each such page, and the rows of those pages.
    """
    grids, rows = list(G), []
    for g in G:
        lines = [x for x in g.get("equity_lines", ()) if len(x["figures"]) >= 2]
        ends = sorted(x for r in lines for x, _ in r["figures"])
        edges: list[list[float]] = []
        for x in ends:
            if edges and x - edges[-1][-1] <= 6:
                edges[-1].append(x)
            else:
                edges.append([x])
        at = [e[len(e) // 2] for e in edges if len(e) >= 2]
        if not 13 <= len(at) <= 16:
            continue

        def column(x, at=at):
            return min(range(len(at)), key=lambda e: abs(at[e] - x))

        cols: dict[int, dict] = {}
        where: dict[int, tuple] = {}
        for gi, piece in enumerate(G):
            if piece["page"] == g["page"]:
                for head in piece["headers"].values():
                    for j, c in head["cols"].items():
                        x = piece["edges"][j] if j < len(piece["edges"]) else None
                        if x is not None and len(c["text"]) > len(cols.get(column(x), {}).get("text", "")):
                            cols[column(x)] = c
                where |= {r["line"]: (gi, q) for q, r in enumerate(piece["rows"]) if r["cells"]}
        for r in lines:
            cells = [None] * len(at)
            for x, v in r["figures"]:
                cells[column(x)] = v
            row = dict(label=r["label"], variants=(r["label"],), cells=cells, header=0, line=r["line"])
            here = max((ln for ln in where if ln <= r["line"]), default=min(where))
            rows.append(
                dict(
                    grid=len(grids),
                    at=where[here],
                    page=g["page"],
                    code=_code(r["label"]),
                    names=[_name(r["label"])],
                    row=row,
                    n_cols=len(at),
                )
            )
        grids.append(dict(headers={0: dict(cols=cols, period=None, text="")}, page=g["page"], rows=[], whole=True))
    return grids, rows


def _without_empty_part(rows: list[dict], use: list[int], header: dict) -> dict[int, int] | None:
    """12 parts and the total, in some with minorities: a part printed without a figure, so no column seen there.

    The heading of the next column then holds the names of both.
    """
    if len(use) not in (13, 15):
        return None
    heads = [low((header["cols"].get(j) or {}).get("text", "")) for j in use[:5]]
    if "iptal" in heads[2] and "sermaye" in heads[2]:
        empty = 4  # "Hisse Senedi İptal Kârları"
    elif re.search(r"\b1 2$", heads[4]):
        empty = 6  # the first of the six numbered parts (EXIM 2024Q2)
    else:
        return None
    totals = [([r["row"]["cells"][j] or 0.0 for j in use]) for r in rows]
    totals = [c for c in totals if c[12]]
    if len(totals) < 3 or sum(_near(sum(c[:12]), c[12]) for c in totals) < 0.75 * len(totals):
        return None
    return dict(zip([c for c in range(2, 18) if c != empty], use))


def _equity_columns(rows: list[dict], use: list[int]) -> dict[int, int] | None:
    """13 parts, their total, and in some reports minority interest and a second total."""
    forms = {14: range(2, 16), 15: [*range(2, 16), 17], 16: range(2, 18)}.get(len(use))
    if not forms:
        return None
    ok = n = 0
    for r in rows:
        c = [r["row"]["cells"][j] or 0.0 for j in use]
        if c[13] or c[-1]:  # TAKAS leaves the total before minority interest empty
            n += 1
            ok += _near(sum(c[:13]), c[13]) if c[13] else _near(sum(c[:13]) + sum(c[14:-1]), c[-1])
    return dict(zip(forms, use)) if n >= 3 and ok >= max(2, 0.5 * n) else None  # a figure the page lost leaves one row open


def _read_equity(T: list[dict], printed: list[dict], G: list[dict], closing: dict) -> dict[int, dict]:
    """Both movements of equity. `closing` holds equity in the balance sheet, current and prior."""
    where = {B["period"]: i for i, B in enumerate(T) if B.get("statement") == "equity"}
    wide = [r for r in printed if r["n_cols"] >= 13]
    starts = []
    for k, r in enumerate(wide):
        new_balance = "yeni bakiye" in " ".join(r["names"])  # its "III." lost a stroke in a picture of a page (FIBA 2021Q2)
        if k and not new_balance and (r["code"] == "II" or _AFTER_OPENING.search(" ".join(r["names"]))):
            above = [
                j for j in (k - 1, k - 2) if j >= 0
                # a bank in its first year opens with a row of dashes (COLENDI)
                and (sum(bool(v) for v in wide[j]["row"]["cells"]) >= 3 or sum(v is not None for v in wide[j]["row"]["cells"]) >= 13)
            ]
            starts += above[:1]
    if not starts:  # rows without a figure, the second one among them, are not in the grid
        starts = [k for k, r in enumerate(wide) if _OPENING.search(" ".join(r["names"]))]
    moves = []
    for a, b in zip(starts, starts[1:] + [len(wide)]):
        rows = [r for r in wide[a:b] if r["grid"] - wide[a]["grid"] <= 1]
        B = T[where["cari"]]
        form = [dict(code=_code(label), name=_name(label), no=k) for k, (_, label) in enumerate(B["rows"])]
        pairs = [(0, 0, 1.0)] + [x for x in _pair_rows(form, rows) if x[0] and x[1]]
        whole = "whole" in G[rows[0]["grid"]]  # only the rows that carry a figure
        if len(pairs) < (0.35 if whole else 0.5) * len(form):
            continue
        if pairs[-1][0] == len(form) - 2:  # the closing balance lost its name, or its figures ran into it
            for j in range(pairs[-1][1] + 1, len(rows)):
                label = rows[j]["row"]["label"]
                known = {round(v) for v in closing.values() if v} & {round(v) for v in rows[j]["row"]["cells"] if v}
                nameless = not re.search(r"[^\W\d_]{3}", label) or _ONLY_FIGURES.match(label)
                # the last line of the table, whatever is printed in it: "Kâr veya  5.200 3.506 …" (AKBNK 2026)
                ends = not any(r["grid"] == rows[j]["grid"] for r in rows[j + 1 :]) and sum(v is not None for v in rows[j]["row"]["cells"]) >= 13
                if known or _CLOSING.search(low(label)) or nameless or ends:
                    pairs.append((len(form) - 1, j, 0.5))
                    break
        parts = []
        for gi in sorted({rows[j]["grid"] for _, j, _ in pairs}):
            mine = [(i, rows[j]) for i, j, _ in pairs if rows[j]["grid"] == gi]
            use = list(range(mine[0][1]["n_cols"])) if whole else _figures([r for _, r in mine])
            heads = G[gi]["headers"].values()
            columns = _equity_columns([r for _, r in mine], use) or next(
                (c for h in heads if (c := _without_empty_part([r for _, r in mine], use, h))), None
            )
            parts += [(i, r, columns) for i, r in mine if columns]
        if not parts:
            continue
        last = [(r["row"]["cells"], c) for i, r, c in parts if i == len(form) - 1]
        ends = [v[c[k]] for v, c in last for k in (15, 17) if k in c and v[c[k]]]  # with minorities when consolidated
        header = G[rows[0]["grid"]]["headers"][rows[0]["row"]["header"]]
        said = header["period"] or collections.Counter(_periods(header, list(header["cols"]))).most_common(1)[0][0]
        moves.append(dict(parts=parts, ends=ends, said=said, coverage=len(pairs) / len(form)))
    for m in moves:
        same = [p for p, v in closing.items() if v and any(_near(e, v) for e in m["ends"])]
        m["period"] = same[0] if len(same) == 1 else None
    for m in moves:  # an interim report's older movement ends at a date the balance sheet does not print
        others = [x["period"] for x in moves if x is not m]
        twice = [x["said"] for x in moves] == ["cari", "cari"]  # a typo, over the second (HAYATK 2026Q3) or the first (TSKB 2023Q2)
        if not m["period"] and len(moves) == 2 and "cari" in others and (m["said"] != "cari" or twice):
            m["period"] = "onceki"
    out = {}
    for p, i in where.items():
        mine = [m for m in moves if m["period"] == p]
        if len(mine) == 1:
            numbers = [no for no, _ in T[i]["rows"]]
            out[i] = _result(T[i], [(numbers[k], r, c) for k, r, c in mine[0]["parts"]], G, mine[0]["coverage"], [])
        else:
            out[i] = _result(T[i], [], G, 0, ["sütunlar doğrulanmadı"] if moves or starts else [])
    return out


def _blank_rows(B: dict, r: dict, G: list[dict]) -> dict[int, str]:
    """Form rows the page names and leaves empty ("21.3 Diğer Durdurulan Faaliyet Giderleri", ANADOLU 2020): not read is another thing."""
    have = {no for no, _ in r["cells"]}
    pages = {page for page, _ in r["source"].values()}

    def empty(x: dict) -> bool:
        held = [v for v in x["cells"] or () if v is not None]  # the outline code may have been captured as a figure
        return not held or len(held) == 1 and _code(x["label"]) == f"{held[0]:g}"

    printed = [x for g in G if g["page"] in pages for x in g["rows"] if empty(x)]
    named = [(dict(code=_code(x["label"]), names=[_name(x["label"])]), x["label"]) for x in printed]
    out = {}
    for no, label in B["rows"]:
        form = dict(code=_code(label), name=_name(label))
        if no not in have and (hit := next((said for row, said in named if _score(form, row) >= 1.0), None)):
            out[no] = hit
    return out


def read_statements(T: list[dict], G: list[dict]) -> dict[int, dict]:
    """Main statements of one filing; keys are indexes into the catalogue `T`."""
    printed = _rows(G)
    out: dict[int, dict] = {}
    used: set = set()
    profit = {
        v
        for r in printed
        if r["n_cols"] >= 13 or r["code"] == "I" and any(re.match(r"donem (net )?kar", n) for n in r["names"])
        for v in r["row"]["cells"]
        if v
    }
    for i, B in enumerate(T):
        if B.get("statement") in _COLUMNS:
            out[i] = _read_one(B, printed, G, used, profit)
            used |= out[i]["used"]
    liabilities = next((i for i, B in enumerate(T) if B["id"] == "stmt-liabilities"), None)
    if liabilities is not None:
        equity = next(no for no, label in T[liabilities]["rows"] if _name(label) == "ozkaynaklar")
        cells = out[liabilities]["cells"]
        closing = {"cari": cells.get((equity, 4)), "onceki": cells.get((equity, 7))}
        out |= _read_equity(T, printed, G, closing)
        if not any(r["cells"] for i, r in out.items() if T[i]["statement"] == "equity"):
            joined, rows = _joined_pages(G)
            again = _read_equity(T, rows, joined, closing) if rows else {}
            if any(r["cells"] for r in again.values()):
                out |= again
    for i, r in out.items():
        r["blank"] = _blank_rows(T[i], r, G) if r["cells"] else {}
    return out
