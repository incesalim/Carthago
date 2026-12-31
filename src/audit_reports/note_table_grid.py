"""Rebuild the printed tables of one filing from its document capture.

Input is the capture database (`scripts/backfill_document_capture.py`) and the
PDF it was made from. Output is one dict per printed block: its rows, and for
every group of rows the heading the bank printed above it, column by column.

A grid row is `{label, cells, header, line, variants}`. `cells` is None for a
label-only line. A printed dash is 0.0; a cell the bank left empty is None.
"""

from __future__ import annotations

import collections
import re
import sqlite3

from src.audit_reports.note_table_headers import (
    DASH,
    OUT,
    attrs,
    headerlike,
    headerlines,
    low,
    periodof,
    phrases,
)

_GROUPED = re.compile(r"\(?-?\d{1,3}(?:(,)\d{3}(?:,\d{3})*|(\.)\d{3}(?:\.\d{3})*)\)?")
_KNOWN = ("cari", "onceki")


def _is_number(v) -> bool:
    return isinstance(v, (int, float))


def _letters(s: str) -> int:
    return sum(ch.isalpha() for ch in s)


def _cells_by_line(con: sqlite3.Connection) -> dict:
    """Captured cells per printed line, with the filing's own decimal mark applied."""
    marks: collections.Counter = collections.Counter()
    for (t,) in con.execute("select text from bank_audit_document_cells where is_numeric=1"):
        m = _GROUPED.fullmatch((t or "").strip())
        if m:
            marks[m[1] or m[2]] += 1
    # Where commas group the thousands a lone dot is a decimal point, and the reverse.
    lone = re.compile(r"\(?(-?\d+\.\d+)\)?%?" if marks[","] > marks["."] else r"\(?(-?\d+,\d+)\)?%?")
    out = collections.defaultdict(list)
    for page, line, col, x0, x1, t, numeric, value in con.execute(
        "select page,line_order,col_index,x0,x1,text,is_numeric,value"
        " from bank_audit_document_cells order by page,line_order,cell_index"
    ):
        v = t
        if numeric and value is not None:
            m = lone.fullmatch((t or "").strip())
            v = (-1 if "(" in t else 1) * float(m[1].replace(",", ".")) if m else value
        out[page, line].append((col, x0, x1, v))
    return out


def _logical_rows(lines: dict, words: dict, block: int, first: int, last: int) -> dict:
    """Group the lines of a block into printed rows; key is (kind, id), kind 'i' = line of no block."""
    rows: collections.OrderedDict = collections.OrderedDict()
    for ln in sorted(x for x in lines if first <= x <= last):
        _, _, line_block, logical = lines[ln]
        if line_block != block:
            rows["i", ln] = [ln]
        elif ln in words and headerlike(words[ln]):
            rows["l", ln] = [ln]
        else:
            rows.setdefault(("r", logical) if logical is not None else ("l", ln), []).append(ln)
    # A "row" whose lines are interleaved with another row, or that swallows a
    # numbered row, is a capture mistake: read its lines one by one.
    broken = [
        k
        for k, v in rows.items()
        if len(v) > 1
        and (
            v[-1] - v[0] >= len(v)
            or any(x[-1] > v[0] and x[0] < v[-1] for q, x in rows.items() if q != k)
            or any(OUT.match(lines[ln][0]) and lines[ln][1] == lines[ln][0] for ln in v[1:])
        )
    ]
    for k in broken:
        for ln in rows.pop(k):
            rows["l", ln] = [ln]
    return rows


def _numbered_heading_lines(rows: dict, lines: dict, words: dict) -> set[int]:
    """Heading lines whose only digits are bucket, grade or percentage names ("1-3 Ay", "%50")."""
    lead: set[int] = set()
    for (kind, _), v in rows.items():
        joined = (
            re.sub(r"(\d) ?[-–] ?(?=\d)", r"\1-", " ".join(w[2] for w in words.get(ln, []))) for ln in v
        )
        tokens = [t for s in joined for t in s.split() if re.search(r"\d", t) or t in DASH]
        if not tokens or kind == "i":
            continue
        text = " ".join(lines[ln][0] for ln in v)
        if (
            all(re.fullmatch(r"[(%]*\d{1,3}(-\d{1,3})?[)%*]*", t) for t in tokens)
            and any(re.search(r"\d", lines[ln][0]) for ln in v)
            and not OUT.match(text)
            and (re.search(r"%|\bay|yil|gun|tfrs|asama|grup", low(text)) or len(tokens) >= 4)
        ):
            lead.update(v)
        elif re.search(r"\d[.,]\d", " ".join(tokens)) or sum(t in DASH for t in tokens) >= 2:
            break
    return lead


def _label(kind: str, lns: list[int], page: int, lines: dict, words: dict, cells: dict) -> str:
    label = " ".join(lines[ln][1] or (lines[ln][0] if kind in "iu" else "") for ln in lns).strip()
    if kind in "iu" or _letters(label) > 3 or lns[0] not in words:
        return label
    # The capture kept only the outline code: take the words left of the first figure.
    edge = min(
        (
            x0
            for ln in lns
            for col, x0, _, v in cells[page, ln]
            if col is not None and x0 is not None and _is_number(v)
        ),
        default=0,
    )
    text = " ".join(t for ln in lns for _, right, t in words.get(ln, []) if right < edge)
    return text if _letters(text) > 3 else label


def _block_rows(page, n_cols, above, logical, lead, lines, words, cells, end):
    """Rows of a block, the lines waiting above each group of rows, and where each column is printed."""
    rows: list[dict] = []
    spans = collections.defaultdict(lambda: collections.defaultdict(list))
    waiting: list[tuple[int, bool]] = []
    heading_lines: dict[int, list[int]] = {}
    header = 0
    inside = sorted(((k[0], v) for k, v in logical.items()), key=lambda z: z[1][0])
    for kind, lns in [("u", [ln]) for ln in above] + inside:
        label = _label(kind, lns, page, lines, words, cells)
        printed = [None] * n_cols
        if kind not in "iu":
            for ln in lns:
                for col, _, _, v in cells[page, ln]:
                    if col is not None and 0 <= col < n_cols and printed[col] is None:
                        printed[col] = v
        values = [v if _is_number(v) else 0.0 if v in DASH else None for v in printed]
        is_heading = all(ln in lead or headerlike(words[ln]) for ln in lns if ln in words) and any(
            ln in words for ln in lns
        )
        if kind not in "iu" and any(v is not None for v in values) and not is_heading:
            if any(h for _, h in waiting) or header == 0:
                header += 1
                heading_lines[header] = [ln for ln, _ in waiting]
            waiting = []
            for ln in lns:
                for col, x0, x1, v in cells[page, ln]:
                    if (
                        col is not None
                        and 0 <= col < n_cols
                        and x0 is not None
                        and (_is_number(v) or v in DASH)
                    ):
                        spans[header][col].append((x0, x1))
            rows.append(dict(label=label, cells=values, header=header, line=lns[0]))
            continue
        for ln in lns:
            text = lines[ln][0]
            waiting.append((ln, is_heading or kind == "u" or bool(periodof(text, end)) and len(text) < 130))
        if kind != "u":
            rows.append(dict(label=label, cells=None, header=header, line=lns[0], inline=kind == "i"))
    return rows, spans, heading_lines


def _extent(spans: dict) -> dict:
    return {k: (min(a for a, _ in v), max(b for _, b in v)) for k, v in spans.items()}


def _join_split_columns(rows: list[dict], spans: dict) -> None:
    """One printed column that the capture split in two becomes one again."""

    def right_edge(col_spans):
        return sorted(b for _, b in col_spans)[len(col_spans) // 2]

    for h, cols in spans.items():
        mine = [r["cells"] for r in rows if r["cells"] and r["header"] == h]
        while True:
            ext = _extent(cols)
            order = sorted(ext, key=lambda k: ext[k][1])
            pair = next(
                (
                    (x, y)
                    for x, y in zip(order, order[1:])
                    if abs(right_edge(cols[x]) - right_edge(cols[y])) <= 14
                    and ext[y][0] < right_edge(cols[x])
                    and not any(c[x] is not None and c[y] is not None for c in mine)
                ),
                None,
            )
            if not pair:
                break
            x, y = pair
            cols[x] += cols.pop(y)
            for c in mine:
                if c[x] is None and c[y] is not None:
                    c[x], c[y] = c[y], None


def _heading_text(lns: list[int], words: dict, ext: dict, order: list[int]) -> dict[int, list[str]]:
    """Which printed heading words stand above which column."""
    text: dict[int, list[str]] = {k: [] for k in order}
    left = min((ext[k][0] for k in order), default=0)
    middle = {k: (ext[k][0] + ext[k][1]) / 2 for k in order}
    band = {}
    for i, k in enumerate(order):
        start = ext[order[i - 1]][1] + 1 if i else min(ext[k][0] - 25, ext[k][1] - 45)
        band[k] = (start, ext[k][1] + 6)
    for ln in lns[-9:]:
        if ln not in words or not order:
            continue
        printed = phrases(words[ln])
        if len(" ".join(x[2] for x in printed)) > 150:
            continue
        periods = [x for x in printed if re.search(r"cari|onceki|20\d\d", low(x[2])) and x[1] > left - 30]
        bare = {low(x[2]).strip(" *()") for x in printed} & {"cari", "onceki", "donem"}
        stacked = bare and bare != {"cari", "onceki"}  # "Önceki" on one line, "Dönem" on the next
        if 2 <= len(periods) <= len(order) and not stacked:  # "Cari Dönem    Önceki Dönem" over the columns
            for k in order:
                nearest = min(periods, key=lambda x: abs((x[0] + x[1]) / 2 - middle[k]))
                text[k].append(nearest[2])
            continue
        last = band[order[-1]]
        spanning = [
            x
            for x in printed
            if x[1] > left - 20
            and (
                sum(
                    band[k][0] - 2 <= middle[k] <= band[k][1] and x[0] - 8 <= middle[k] <= x[1] + 8
                    for k in order
                )
                >= 2
                or x[1] - x[0] > 1.7 * (last[1] - last[0])
            )
        ]
        for x in spanning:
            for k in order:
                if x[0] - 8 <= middle[k] <= x[1] + 8:
                    text[k].append(x[2])
        for a, b, t in words[ln]:
            if any(x[0] <= a and b <= x[1] for x in spanning):
                continue
            hit = next((k for k in order if band[k][0] <= (a + b) / 2 <= band[k][1]), None)
            if hit is not None:
                text[hit].append(t)
    return text


def _complete_periods(cols: dict, order: list[int]) -> None:
    """Fill the period of columns whose heading leaves it to the reader's eye."""
    n = len(order)
    periods = [cols[k]["period"] for k in order]
    names = [tuple(cols[k][a] for a in ("currency", "total", "bucket", "group", "weight")) for k in order]
    if set(periods) == set(_KNOWN):  # the same names repeat under each period
        for half in range(n // 2, 0, -1):
            if names[n - 2 * half : n - half] == names[n - half :] and any(any(x) for x in names[n - half :]):
                first = periods[n - 2 * half]
                second = "onceki" if first == "cari" else "cari"
                for i, k in enumerate(order[n - 2 * half :]):
                    cols[k]["period"] = first if i < half else second
                break
    named = [c["period"] for c in cols.values() if c["period"] in _KNOWN]
    if named == ["onceki"] and len(cols) > 1 and cols[order[-1]]["period"] == "onceki":
        for c in cols.values():  # only the last column is the prior period
            c["period"] = c["period"] or "cari"
    elif len(set(named)) == 1 and len(named) < len(cols):
        for c in cols.values():
            c["period"] = c["period"] if c["period"] == "iki" else named[0]


def _headers(heading_lines, spans, lines, words, first, end) -> dict[int, dict]:
    """The heading of each group of rows: `{cols: {column: attrs}, period, text}`."""
    out: dict[int, dict] = {}
    for h, waiting in heading_lines.items():
        ext = _extent(spans[h])
        order = sorted(ext, key=lambda k: ext[k][1])
        lns, title = headerlines(waiting, lines, words, first, min((e[0] for e in ext.values()), default=0))
        cols = {k: attrs(" ".join(v), end) for k, v in _heading_text(lns, words, ext, order).items()}
        _complete_periods(cols, order)
        period = None
        if not any(c["period"] in _KNOWN for c in cols.values()):
            for ln in list(reversed(lns[-9:])) + title:
                period = periodof(lines[ln][0], end)
                period = None if period == "iki" else period
                if period:
                    break
        text = " ".join(lines[ln][0] for ln in lns)
        head = dict(cols=cols, period=period, text=text, titled=bool(title))
        before = out.get(h - 1)
        named = ("currency", "bucket", "group", "tokens", "period", "total")
        if before and not any(c[a] for c in cols.values() for a in named):
            # only a new period, or nothing: the column names above still hold
            head = dict(cols=before["cols"], period=period or before["period"], text=text)
        out[h] = head

    def any_period(h):
        return any(c["period"] for c in out[h]["cols"].values())

    def stated(h):
        periods = (c["period"] for c in out[h]["cols"].values() if c["period"] in _KNOWN)
        return out[h]["period"] or next(periods, None)

    ids = sorted(out)
    for x, y in zip(ids, ids[1:]):
        if (
            out[x]["period"] in _KNOWN
            and not out[y].get("titled")
            and not out[y]["period"]
            and not any_period(y)
        ):
            out[y]["period"] = out[x]["period"]
        if not stated(x) and stated(y) == "onceki" and not any_period(x):
            out[x]["period"] = "cari"
    return out


def _name_variants(rows: list[dict]) -> None:
    """A row name may continue on the label-only line before or after it."""
    for i, r in enumerate(rows):
        r["variants"] = (r["label"],)
        if r["cells"] is None:
            continue
        before = rows[i - 1]["label"] if i and rows[i - 1]["cells"] is None else ""
        nxt = rows[i + 1] if i + 1 < len(rows) else None
        after = nxt["label"] if nxt and nxt["cells"] is None and nxt.get("inline") else ""
        if before:
            r["variants"] += (f"{before} {r['label']}",)
        if after:
            r["variants"] += (f"{r['label']} {after}",)
        if before and after:
            r["variants"] += (f"{before} {r['label']} {after}",)


def _carry_headers(grids: list[dict]) -> None:
    """A table continued without a heading (next page or next block) keeps the heading above it."""
    prev = None
    for g in grids:
        h = min(g["headers"], default=None)
        if (
            h is not None
            and prev
            and prev["n_cols"] == g["n_cols"]
            and (g["page"] - prev["page"] == 1 or g["page"] == prev["page"] and not g["titled"])
        ):
            mine, above = g["headers"][h], prev["headers"][max(prev["headers"])]
            named = ("period", "weight", "currency", "bucket", "tokens")
            if not mine["period"] and not any(c[a] for c in mine["cols"].values() for a in named):
                g["headers"][h] = {**above, "inherited": True}
        prev = g


def load_grids(capture_db: str, pdf: str, bank: str, period: str, kind: str) -> list[dict]:
    """Every printed table of one filing, in reading order."""
    import fitz  # PyMuPDF

    from src.audit_reports.document_capture import _page_word_lines

    con = sqlite3.connect(f"file:{capture_db}?mode=ro", uri=True)
    scope = (bank, period, kind)
    for table in ("lines", "cells", "blocks"):
        con.execute(
            f"create temp table bank_audit_document_{table} as select * from main.bank_audit_document_{table}"
            " where bank_ticker=? and period=? and kind=?",
            scope,
        )
    doc = fitz.open(pdf)
    end = (int(period[:4]), int(period[-1]) * 3)
    pages: dict[int, dict] = collections.defaultdict(dict)
    for page, ln, text, label, block, logical in con.execute(
        "select page,line_order,text,label,block_id,logical_row from bank_audit_document_lines"
    ):
        pages[page][ln] = (text or "", label or "", block, logical)
    cells = _cells_by_line(con)
    blocks = collections.defaultdict(list)
    for page, block, first, last, n_cols in con.execute(
        "select page,block_id,first_line,last_line,n_cols from bank_audit_document_blocks order by page,block_id"
    ):
        blocks[page].append((block, first, last, n_cols))
    grids: list[dict] = []
    tail = ""  # the text after the last table of the previous page
    for page in sorted(pages):
        lines = pages[page]
        printed = _page_word_lines(doc[page - 1])[0]
        words = {}
        for ln, (text, *_) in lines.items():
            for q in (ln, ln - 1, ln + 1):
                if 0 <= q < len(printed) and " ".join(w[2] for w in printed[q][1]).split() == text.split():
                    words[ln] = printed[q][1]
                    break
        done = min(lines) - 1
        for block, first, last, n_cols in blocks[page]:
            above = [ln for ln in sorted(lines) if done < ln < first][-14:]
            logical = _logical_rows(lines, words, block, first, last)
            lead = _numbered_heading_lines(logical, lines, words)
            rows, spans, heading_lines = _block_rows(
                page, n_cols, above, logical, lead, lines, words, cells, end
            )
            _join_split_columns(rows, spans)
            headers = _headers(heading_lines, spans, lines, words, first, end)
            _name_variants(rows)
            context = " ".join(lines[ln][0] for ln in above)
            if len(above) < 3 and done < min(lines):
                context = f"{tail} {context}"
            if any(r["cells"] for r in rows):
                titled = any(OUT.match(lines[ln][0]) or headerlike(words.get(ln, [])) for ln in above)
                grids.append(
                    dict(
                        page=page,
                        block=block,
                        n_cols=n_cols,
                        rows=rows,
                        headers=headers,
                        context=context,
                        titled=titled,
                    )
                )
            done = last
        tail = " ".join(lines[ln][0] for ln in sorted(x for x in lines if x > done)[-8:])
    con.close()
    _carry_headers(grids)
    return grids
