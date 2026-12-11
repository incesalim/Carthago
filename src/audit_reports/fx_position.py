"""FX net-open-position extractor — BRSA §4 "Currency risk" footnote table.

Almost every BRSA audit report (99% of the corpus) carries a currency-risk
table that lays the bank's foreign-currency balance sheet out by currency
column (EUR / USD / Other FC / Total) with summary rows:

    Total assets                       235,557,420  493,993,295   35,873,202  765,423,917
    Total liabilities                  175,490,165  538,632,437  152,553,427  866,676,029
    Net balance sheet position          60,067,255  (44,639,142) (116,680,225) (101,252,112)
    Net off-balance sheet position     (45,014,786)  45,384,156  117,025,604  117,394,974
    Derivative financial instr. assets  65,091,688  246,708,134  141,731,757  453,531,579
    Derivative financial instr. liab.  110,106,474  201,323,978   24,706,153  336,136,605

A "Prior Period" block repeats the summary rows under the same columns. Reports
come in Turkish ("Toplam Varlıklar … Net Bilanço Pozisyonu … EURO USD Diğer YP
Toplam") and English; participation banks word balance lines as profit-sharing
accounts but keep the same summary-row labels.

We do NOT parse every line item — only the labelled summary rows, whose values
sit on one baseline in column order, so we read the trailing value tokens in
left-to-right order and zip them to the currency columns parsed from the header.
The bank's overall FX net open position ("YP net genel pozisyon") is
net_on_balance + net_off_balance.

Amounts in the report's native unit (thousand TRY). Negatives are parenthesised.
Two period blocks emitted: period_type 'current' | 'prior', one row per currency
(EUR/USD/OTHER/TOTAL). Footing identities are checked in validator.py /
check_audit_quality.py.
"""
from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path

from .extractor import _HAS_FITZ, parse_num
from .units import UnitContext

# fitz-only: the §4 currency-risk table is a single narrow footnote — fitz word
# clustering reads it faithfully and is far cheaper than pdfplumber per page,
# which adds no accuracy here (per the project's per-statement engine strategy).

# A numeric token (TR/EN, parenthesised negatives, leading/trailing %): mirrors
# capital_adequacy._NUM_TOKEN. Nil dashes are kept as 0.0 (parse_num maps them).
_NUM_TOKEN = re.compile(r"^%?\(?-?\d[\d.,]*%?\)?$")
# A bare footnote reference marker "(n)" (1-2 digits) — distinct from a real
# parenthesised negative, which carries thousands separators / ≥3 digits.
_FOOTNOTE_RX = re.compile(r"^\(\d{1,2}\)$")
_NIL = {"-", "—", "–", "--", "---"}

# Currency-column header tokens → canonical code. Matched against the FIRST token
# of each header cell ("Other FC(*)" → Other; "Diğer YP" → Diğer; "ABD Doları" →
# ABD; "Avro" → EUR). Turkish reports name them Avro/ABD Doları/Diğer YP.
_CCY_HEAD = [
    ("EUR", re.compile(r"^(EUR(O)?|Avro)$", re.I)),
    # "US" catches TSKB's English "US Dollar" — fitz tokenises the cell to
    # [US, Dollar] and the parser keys on the first token, which is "US", not "USD".
    ("USD", re.compile(r"^(USD|US|ABD)$", re.I)),
    ("GBP", re.compile(r"^GBP$", re.I)),
    # "FC" catches YKBNK-unconsolidated's WRAPPED "Other FC" header: "Other" clusters
    # onto the line above, leaving only "FC(4)" → "FC" on the header baseline. The
    # header gate still requires TOTAL + a hard currency, and _parse_header_columns'
    # `code not in cols` guard dedupes when both "Other" and "FC" appear.
    ("OTHER", re.compile(r"^(Other|Diğer|Diger|FC)$", re.I)),
    ("TOTAL", re.compile(r"^(Total|Toplam)$", re.I)),
]
_HARD_CCY = {"EUR", "USD", "GBP"}

# Summary rows we keep (field, [label regexes], bilingual). Matched on the
# line's leading label (case-insensitive).
# A straight or curly quote (GARAN glues U+2018/U+2019 to "'On Balance Sheet'"),
# optional, so the net-position labels match with or without them.
_Q = r"[‘’‛'\"]?"
_ROWS: list[tuple[str, list[str]]] = [
    # `assets\d` catches HAYATK's footnote-glued "Total Assets2" ("Assets2" is one
    # word, so \b never fires between the word and the digit).
    ("on_bs_assets", [r"^Total\s+assets\b", r"^Total\s+assets\d\b",
                      r"^Toplam\s+Varlıklar(?=\b|\d)", r"^Toplam\s+Aktifler\b"]),
    ("on_bs_liab", [r"^Total\s+liabilities\b", r"^Total\s+liabilities\d\b",
                    r"^Toplam\s+Yükümlülükler(?=\b|\d)"]),
    ("net_on_balance", [r"^Net\s+(?:on[\s-]?)?balance\s+sheet\s+position\b",
                        rf"^Net\s*{_Q}\s*On\s+Balance\s+Sheet{_Q}\s+Position\b",
                        r"^Net\s+Bilanço\s+(?:İçi\s+)?Pozisyonu?\b"]),
    # `[\s‐-―\-]*` between "off" and "balance" tolerates ANY dash the
    # source glues in: TSKB's prior block prints "Net Off –Balance" (space + en-dash
    # U+2013) where the current block prints "Off-Balance" (ASCII hyphen), so the old
    # single-optional `[\s-]?` matched current but silently dropped the prior net-off
    # row. "Net bilanço dışı pozisyon" is KUVEYT's prior-block wording for the same
    # line (its current block says "Net nazım hesap pozisyonu") — a different Turkish
    # phrase for the off-balance position, distinct from the on-balance
    # "Net bilanço pozisyonu" (which carries no "dışı").
    ("net_off_balance", [r"^Net\s+off[\s‐-―\-]*balance\s+sheet\s+position\b",
                         rf"^Net\s*{_Q}\s*Off[\s‐-―\-]*Balance\s+Sheet{_Q}\s+Position\b",
                         r"^Net\s+Nazım\s+Hesap\s+Pozisyonu?\b", r"^Net\s+Nazim\b",
                         r"^Net\s+Bilanço\s+Dışı\s+Pozisyon"]),
    # GARAN prints "Derivative Assets", HAYATK "Financial derivative assets" — both
    # distinct from the existing "Derivative financial instruments assets".
    ("off_bs_receivable", [r"^Derivative\s+financial\s+instruments?\s+assets\b",
                           r"^Derivative\s+assets\b", r"^Financial\s+derivative\s+assets\b",
                           r"^Türev\s+Finansal\s+Araçlardan\s+Alacaklar\b"]),
    ("off_bs_payable", [r"^Derivative\s+financial\s+instruments?\s+liabilities\b",
                        r"^Derivative\s+liabilities\b", r"^Financial\s+derivative\s+liabilities\b",
                        r"^Türev\s+Finansal\s+Araçlardan\s+Borçlar\b"]),
]
_ROW_RX = [(f, [re.compile(p, re.I) for p in pats]) for f, pats in _ROWS]
_FIELDS = [f for f, _ in _ROWS]

_PRIOR_RX = re.compile(r"\b(Prior\s+Period|Önceki\s+Dönem|Geçmiş\s+Dönem)\b", re.I)
# The genuine prior-period BLOCK is introduced by a standalone prior caption. But
# HAYATK and ISCTR (English) print a "Sensitivity to currency risk" sub-table
# ABOVE the position table whose column header carries BOTH periods —
# "Current Period Prior Period Current Period Prior Period" — and _PRIOR_RX.search
# would fire on that, flipping to 'prior' before the real current rows are read
# (so every current row is stored as prior and then overwritten → 0 current rows).
# A line that names the CURRENT period too is a dual-period header, not a block
# marker, so it must NOT trigger the flip.
_CURRENT_RX = re.compile(r"\b(Current\s+Period|Cari\s+Dönem)\b", re.I)
_SECTION_RX = re.compile(r"(currency\s+risk|kur\s+riski(ne)?)", re.I)
# A line is the column header when it carries Total/Toplam plus ≥1 other currency.
_SKIP_PAGES = 20          # clear front matter / statements / capital section
_MAX_SECTION_PAGES = 4


@dataclass
class FxRow:
    period_type: str               # 'current' | 'prior'
    currency: str                  # 'EUR' | 'USD' | 'OTHER' | 'GBP' | 'TOTAL'
    on_bs_assets: float | None = None
    on_bs_liab: float | None = None
    net_on_balance: float | None = None
    net_off_balance: float | None = None
    off_bs_receivable: float | None = None
    off_bs_payable: float | None = None
    net_position: float | None = None   # net_on_balance + net_off_balance


@dataclass
class FxReport:
    pdf_path: str = ""
    source_page: int | None = None
    rows: list[FxRow] = field(default_factory=list)


def _fitz_word_lines(pdf_path: str):
    """Yield (page_index, [(x0, text), ...]) lines rebuilt from fitz words by
    tight y-clustering (≤3px), so a summary row's label and its column figures
    land on one line in x-order. Returns (lines, doc) — caller closes doc."""
    import fitz
    doc = fitz.open(pdf_path)
    pages: list[tuple[int, list[list[tuple[float, str]]]]] = []
    for i in range(len(doc)):
        words = doc[i].get_text("words")
        rows: list[tuple[float, list[tuple[float, str]]]] = []
        for w in sorted(words, key=lambda w: (w[1], w[0])):
            if rows and w[1] - rows[-1][0] <= 3.0:
                rows[-1][1].append((w[0], w[4]))
            else:
                rows.append((w[1], [(w[0], w[4])]))
        pages.append((i, [sorted(toks) for _, toks in rows]))
    return pages, doc


def _parse_header_columns(tokens: list[tuple[float, str]]) -> list[str] | None:
    """From a header line's (x, text) tokens, return the currency codes in
    left-to-right order if it looks like the currency-column header (has Total
    /Toplam and ≥1 other currency). Else None."""
    cols: list[str] = []
    for _, raw in tokens:
        # Strip a trailing footnote marker glued to the header cell
        # ("Diğer(4)" → "Diğer", "FC(*)" → "FC").
        t = re.sub(r"\(.*\)$", "", raw)
        for code, rx in _CCY_HEAD:
            if rx.match(t):
                if code not in cols:
                    cols.append(code)
                break
    # A genuine currency header carries Total/Toplam AND ≥1 hard currency, so we
    # don't false-match the credit-risk RWA or maturity tables (which also have a
    # Total column but no EUR/USD).
    if "TOTAL" in cols and any(c in _HARD_CCY for c in cols):
        return cols
    return None


def _is_currency_word(raw: str) -> bool:
    t = re.sub(r"\(.*\)$", "", raw)
    return any(rx.match(t) for _, rx in _CCY_HEAD)


def _stacked_header(lines: list[list[tuple[float, str]]], index: int,
                    cols: list[str]) -> list[str]:
    """Join a currency header set on staggered baselines.

    KLNMA 2022Q1–Q3 consolidated print "ABD / Diğer" a few points above
    "AVRO / Toplam" (with "Doları / YP(*)" below), so the header line alone
    read EUR + Total and every four-value row was skipped as a column
    mismatch. Fold in a neighbouring line only when every word on it is a
    currency heading, then order all headings by x.
    """
    tokens = list(lines[index])
    for neighbour in (index - 1, index + 1):
        if 0 <= neighbour < len(lines) and lines[neighbour] and all(
                _is_currency_word(raw) for _, raw in lines[neighbour]):
            tokens += lines[neighbour]
    joined = _parse_header_columns(sorted(tokens))
    return joined if joined and len(joined) > len(cols) else cols


def _value_tokens(tokens: list[tuple[float, str]]) -> list[str]:
    """Numeric/nil tokens on a line, in x-order."""
    return [t for _, t in tokens if t in _NIL or _NUM_TOKEN.match(t)]


def _row_values(tokens: list[tuple[float, str]], ncols: int) -> list[str] | None:
    """The line's value tokens normalized to exactly `ncols`, else None.

    A bare footnote marker "(2)" between the label and the figures is picked up by
    _NUM_TOKEN (parenthesised digits look like a negative), inflating the count by
    one — ZIRAAT/DENIZ/TEB space it off as its own token. Strip such markers ONLY
    when doing so lands the count exactly on ncols; real values (thousands
    separators, ≥3 digits) never match, and the repricing 7-column rows stay at
    7≠4 and remain correctly rejected."""
    vals = _value_tokens(tokens)
    if len(vals) > ncols:
        # TSKB 2026Q2 prints a negative as two very close text words:
        # '- 50.651' (4.56pt apart). A true nil cell followed by the next
        # currency is ~48pt apart. Join only an overfull row's adjacent sign,
        # never a nil in an already correctly sized row or a different column.
        joined: list[tuple[float, str]] = []
        i = 0
        while i < len(tokens):
            x, token = tokens[i]
            if i + 1 < len(tokens):
                nx, nt = tokens[i + 1]
                if (token == "-" and re.fullmatch(r"\d[\d.,]*", nt)
                        and 0 < nx - x <= 8):
                    joined.append((x, "-" + nt))
                    i += 2
                    continue
            joined.append((x, token))
            i += 1
        vals = _value_tokens(joined)
    if len(vals) > ncols:
        stripped = [x for x in vals if not _FOOTNOTE_RX.match(x)]
        if len(stripped) == ncols:
            vals = stripped
    return vals if len(vals) == ncols else None


def _label(tokens: list[tuple[float, str]]) -> str:
    return " ".join(t for _, t in tokens).strip()


_CCY_NONTOTAL = ("EUR", "USD", "GBP", "OTHER")


def _foots(entries: dict[str, dict[str, float | None]]) -> bool:
    """True iff a period's assembled rows satisfy the table's own identities:
    net_on == assets − liab (per column AND for TOTAL) and Σ(currencies) == TOTAL
    for assets / liab / net_on. Used to accept-or-reject a candidate row→field
    assignment: the shift-repair below only REPLACES the standard assignment when
    the standard one fails this and the positional one passes it, so a correctly
    parsed block is never touched and a coincidental wrong mapping can't slip
    through (the identity web is far too tight to satisfy by accident)."""
    t = entries.get("TOTAL")
    if not t:
        return False
    a, l, non = t.get("on_bs_assets"), t.get("on_bs_liab"), t.get("net_on_balance")
    if a is None or l is None or non is None or abs(non - (a - l)) >= 1.0:
        return False
    for f in entries.values():
        aa, ll, nn = f.get("on_bs_assets"), f.get("on_bs_liab"), f.get("net_on_balance")
        if None not in (aa, ll, nn) and abs(nn - (aa - ll)) >= 1.0:
            return False
    for fld in ("on_bs_assets", "on_bs_liab", "net_on_balance"):
        parts = [entries[c][fld] for c in _CCY_NONTOTAL
                 if c in entries and entries[c].get(fld) is not None]
        if parts and t.get(fld) is not None and abs(sum(parts) - t[fld]) >= 1.0:
            return False
    return True


def _positional(vrows: list[list[float | None]], cols: list[str],
                offset: int) -> dict[str, dict[str, float | None]]:
    """Map the figure rows (from `offset`) onto the canonical field order,
    column by column. `offset` skips a stray leading figure row that a shifted
    layout can strand on the "Prior Period" caption (the current block's last
    line printed one row low)."""
    pos: dict[str, dict[str, float | None]] = {}
    for k, fld in enumerate(_FIELDS):
        if offset + k < len(vrows):
            for code, val in zip(cols, vrows[offset + k]):
                pos.setdefault(code, {})[fld] = val
    return pos


def _net_off_corroborated(entries: dict[str, dict[str, float | None]]) -> bool:
    """TOTAL net_off equals the derivative legs netted (either sign convention:
    payables are parenthesised-negative for some banks, positive for others).
    Guards the net_off back-fill so a derivative-less table's non-cash-loans row
    can never be mistaken for the (absent) net-off row."""
    t = entries.get("TOTAL", {})
    no, dr, dp = (t.get("net_off_balance"), t.get("off_bs_receivable"),
                  t.get("off_bs_payable"))
    if no is None or dr is None or dp is None:
        return False
    return abs(no - (dr - dp)) < 1.0 or abs(no - (dr + dp)) < 1.0


def _coordinate_current_block(words: list, cols: list[str]) -> dict[str, dict[str, float]]:
    """Recover a complete current block whose individual cells have split baselines.

    ICBC 2022 consolidated prints EUR figures 4pt below the other currencies,
    including a minus sign on its own baseline. Learn the right-aligned currency
    cells from the intact assets row, and assign each word to its nearest label.
    Never borrow from a neighbouring labelled row or derive a missing amount.
    All six rows, currency totals and both balance/derivative identities must
    corroborate the candidate before it can replace a broken ordinary parse.
    """
    lines: list[tuple[float, list]] = []
    for word in sorted(words, key=lambda w: (w[1], w[0])):
        if lines and word[1] - lines[-1][0] <= 3:
            lines[-1][1].append(word)
        else:
            lines.append((word[1], [word]))
    asset = next(((y, ws) for y, ws in lines
                  if any(rx.match(" ".join(w[4] for w in sorted(ws)))
                         for rx in _ROW_RX[0][1])), None)
    if asset is None:
        return {}
    _, asset_words = asset
    anchors = sorted((w for w in asset_words if _NUM_TOKEN.fullmatch(w[4])
                      and not _FOOTNOTE_RX.fullmatch(w[4])), key=lambda w: w[0])
    if len(anchors) != len(cols):
        return {}
    right_edges = [w[2] for w in anchors]
    label_edge = min(w[0] for w in anchors) - 10
    # Rebuild labels independently of the shifted number baselines. Include all
    # labels, not just summary rows: their cells cannot be stolen by a summary.
    label_lines: list[tuple[float, list]] = []
    for word in sorted((w for w in words if w[2] < label_edge
                        and not _NUM_TOKEN.fullmatch(w[4]) and w[4] not in _NIL),
                       key=lambda w: (w[1], w[0])):
        if label_lines and word[1] - label_lines[-1][0] <= 3:
            label_lines[-1][1].append(word)
        else:
            label_lines.append((word[1], [word]))
    labels: dict[str, float] = {}
    for y, ws in label_lines:
        text = " ".join(w[4] for w in sorted(ws))
        fld = next((f for f, rxs in _ROW_RX if any(rx.match(text) for rx in rxs)), None)
        if fld == "on_bs_assets" and fld in labels:
            break  # current block only; the next assets row starts the prior
        if fld and (labels or fld == "on_bs_assets"):
            if fld in labels:
                return {}
            labels[fld] = y
    if list(labels) != _FIELDS:
        return {}
    candidate = {c: {} for c in cols}
    for fld, y in labels.items():
        owned = []
        for w in words:
            if w[0] < label_edge or abs(w[1] - y) > 7:
                continue
            distances = sorted((abs(w[1] - ly), ly) for ly, _ in label_lines)
            tied = len(distances) > 1 and distances[1][0] - distances[0][0] < .1
            if distances[0][1] != y or tied:
                continue
            if w[4] in _NIL or _NUM_TOKEN.fullmatch(w[4]):
                owned.append(w)
        used = []
        for i, (ccy, edge) in enumerate(zip(cols, right_edges)):
            numbers = [w for w in owned if _NUM_TOKEN.fullmatch(w[4])
                       and abs(w[2] - edge) <= 2]
            if len(numbers) > 1:
                return {}
            left = right_edges[i - 1] + 2 if i else label_edge
            signs = [w for w in owned if w[4] in _NIL and left < w[0]
                     and w[2] <= edge + 2]
            if len(signs) > 1 or (not numbers and len(signs) != 1):
                return {}
            if numbers:
                number = numbers[0]
                value = parse_num(number[4])
                if signs:
                    sign = signs[0]
                    if value is None or value < 0 or sign[4] != "-":
                        return {}
                    # Same-cell prefix or a right-aligned sign above the number.
                    if not (0 <= number[0] - sign[2] <= 25
                            or (abs(sign[2] - edge) <= 2 and 0 < number[1] - sign[1] <= 9)):
                        return {}
                    value = -value
                used.extend(numbers)
            else:
                value = 0.0  # an explicit source nil, not an undisclosed cell
            used.extend(signs)
            if value is None:
                return {}
            candidate[ccy][fld] = value
        if len(used) != len(owned):
            return {}  # an unassigned sign/amount makes the ownership ambiguous
    if not _foots(candidate):
        return {}
    if not all(_net_off_corroborated({"TOTAL": f}) for f in candidate.values()):
        return {}
    if any(abs(sum(candidate[c][f] for c in cols if c != "TOTAL")
               - candidate["TOTAL"][f]) >= 1 for f in _FIELDS):
        return {}
    return candidate


def extract_from_pdf(pdf: object = None, pdf_path: str = "") -> FxReport:
    # `pdf` (a pdfplumber handle) is accepted for signature parity with the audit
    # lane but unused — parsing is fitz-only via pdf_path.
    rep = FxReport(pdf_path=pdf_path)
    if not pdf_path or not _HAS_FITZ:
        return rep
    _assets_rx = _ROW_RX[0][1]  # on_bs_assets label patterns
    pages, doc = _fitz_word_lines(pdf_path)
    try:
        n = len(pages)
        # Locate the currency-risk TABLE: the first page (past front matter) that
        # carries a currency-column header AND a Total-assets row — robust to the
        # banks that wrap or reword the net-position label.
        start = None
        for i in range(min(_SKIP_PAGES, n), n):
            lns = pages[i][1]
            has_header = any(_parse_header_columns(t) for t in lns)
            has_assets = any(any(rx.match(_label(t)) for rx in _assets_rx) for t in lns)
            if has_header and has_assets:
                start = i
                break
        if start is None:
            return rep
        rep.source_page = start + 1

        cols: list[str] | None = None
        # (period_type, currency) -> {field: value}
        data: dict[tuple[str, str], dict[str, float | None]] = {}
        # Prior-block figure rows in printed order, collected INDEPENDENTLY of the
        # labels (see the shift-repair note after the loop).
        prior_vrows: list[list[float | None]] = []
        period = "current"
        for i in range(start, min(n, start + _MAX_SECTION_PAGES)):
            page_lines = pages[i][1]
            for li, tokens in enumerate(page_lines):
                lab = _label(tokens)
                if not lab:
                    continue
                hc = _parse_header_columns(tokens)
                if hc:
                    hc = _stacked_header(page_lines, li, hc)
                    cols = hc          # re-read header each block (column set is stable)
                if _PRIOR_RX.search(lab) and not _CURRENT_RX.search(lab):
                    period = "prior"
                if cols is None:
                    continue
                # Collect the prior block's full figure rows by VALUE, not by label,
                # so a source that vertically offsets its value column from its label
                # column (see the shift-repair note below) is still captured in the
                # right printed order. Stop at the footnotes (a "(n)" line-leader) and
                # once we have the six summary rows we care about.
                if period == "prior" and len(prior_vrows) < len(_FIELDS) \
                        and not _FOOTNOTE_RX.match(tokens[0][1]):
                    pv = _row_values(tokens, len(cols))
                    if pv is not None:
                        prior_vrows.append([parse_num(t) for t in pv])
                for fld, rxs in _ROW_RX:
                    if not any(rx.match(lab) for rx in rxs):
                        continue
                    # A second Total-assets block with no explicit "Prior Period"
                    # marker (BURGAN) is the prior-period comparative.
                    if fld == "on_bs_assets" and period == "current" \
                            and ("current", "TOTAL") in data \
                            and data[("current", "TOTAL")].get("on_bs_assets") is not None:
                        period = "prior"
                    vals = _row_values(tokens, len(cols))
                    if vals is None:
                        break  # column mismatch — skip (footing validator will flag)
                    for code, tok in zip(cols, vals):
                        data.setdefault((period, code), {})[fld] = parse_num(tok)
                    break
        current = {ccy: f for (pt, ccy), f in data.items() if pt == "current"}
        if cols and not _foots(current):
            candidate = _coordinate_current_block(doc[start].get_text("words"), cols)
            if candidate:
                for key in [k for k in data if k[0] == "current"]:
                    del data[key]
                data.update({("current", ccy): fields for ccy, fields in candidate.items()})
    finally:
        doc.close()

    # --- Shift-repair (prior column) --------------------------------------------
    # A handful of filings (ISCTR consolidated, QNBFB) print the prior block's VALUE
    # column vertically offset from its LABEL column, so the y-clustering glues each
    # figure row to the wrong label: "Total Assets" reads blank and every value lands
    # one field too high (liab←assets, net_on←liab, …); sometimes the current block's
    # last line is stranded on the "Prior Period" caption, pushing everything down one
    # more. The labels are fine and the figures are fine — only their pairing is. So
    # re-pair by taking the prior figure rows in printed order and mapping them
    # positionally onto the canonical field order, trying a small leading offset to
    # absorb a stranded caption row. Every candidate is accepted ONLY if it satisfies
    # the table's own identities (_foots), and the label-based parse is replaced only
    # when it does NOT foot and a positional one DOES — so correctly-parsed blocks
    # (the overwhelming majority) are never disturbed and a coincidental wrong mapping
    # cannot pass the identity web.
    prior = {ccy: f for (pt, ccy), f in data.items() if pt == "prior"}
    best = None
    for off in range(3):
        cand = _positional(prior_vrows, cols, off)
        if _foots(cand):
            best = cand
            break
    if best is not None:
        std_ok = _foots(prior)
        if not std_ok:
            # Label-based parse is broken (a genuine shift) — take the positional one.
            for key in [k for k in data if k[0] == "prior"]:
                del data[key]
            for ccy, fields in best.items():
                data[("prior", ccy)] = fields
        elif prior.get("TOTAL", {}).get("net_off_balance") is None \
                and best.get("TOTAL", {}).get("net_off_balance") is not None \
                and all(best.get(c, {}).get(f) == prior.get(c, {}).get(f)
                        for c in ("TOTAL",) for f in ("on_bs_assets", "on_bs_liab",
                                                      "net_on_balance")) \
                and _net_off_corroborated(best):
            # Label-based parse is right on the on-balance rows but dropped the net-off
            # row (QNBFB 2025Q3 prints its net-off figures 4px above the label, just
            # past the clustering threshold, orphaning them). The figures survive in
            # the positional map; fill net_off (and the derivative legs) from it, but
            # only once the derivative-leg identity corroborates that row really is the
            # net-off — a derivative-less table can never mis-fill from a non-cash row.
            for ccy, fields in best.items():
                data.setdefault(("prior", ccy), {}).update(fields)

    for (ptype, ccy), fields in data.items():
        # Derive a missing PRIOR net-on-balance from its own identity when the source
        # leaves that cell blank but prints assets and liabilities (QNBFB 2025Q2
        # prints only two of four net-balance columns, so the row is dropped for a
        # column-count mismatch). assets − liab is the figure the table itself would
        # print; we only ever FILL a gap, never overwrite a value that was read.
        # PRIOR only: a blank current net-balance signals a broken CURRENT block.
        # That needs a corroborated source-cell repair above; deriving it here
        # would mask any layout failure that the repair correctly rejected.
        if ptype == "prior" and fields.get("net_on_balance") is None \
                and fields.get("on_bs_assets") is not None \
                and fields.get("on_bs_liab") is not None:
            fields["net_on_balance"] = fields["on_bs_assets"] - fields["on_bs_liab"]
        row = FxRow(period_type=ptype, currency=ccy, **fields)
        non = row.net_on_balance
        noff = row.net_off_balance
        if non is not None or noff is not None:
            row.net_position = (non or 0.0) + (noff or 0.0)
        rep.rows.append(row)
    # Deterministic order: current before prior, TOTAL last.
    _ccy_ord = {"EUR": 0, "USD": 1, "GBP": 2, "OTHER": 3, "TOTAL": 9}
    rep.rows.sort(key=lambda r: (r.period_type != "current", _ccy_ord.get(r.currency, 5)))
    return rep


def extract(pdf_path: str | Path) -> FxReport:
    return extract_from_pdf(None, str(pdf_path))


# ---------------------------------------------------------------------------
# DB loader
# ---------------------------------------------------------------------------
_VALUE_COLS = [
    "on_bs_assets", "on_bs_liab", "net_on_balance", "net_off_balance",
    "off_bs_receivable", "off_bs_payable", "net_position",
]


def upsert(conn: sqlite3.Connection, bank_ticker: str, period: str, kind: str,
           rep: FxReport, *, unit: UnitContext, commit: bool = True) -> int:
    cur = conn.cursor()
    cur.execute(
        "DELETE FROM bank_audit_fx_position WHERE bank_ticker=? AND period=? AND kind=?",
        (bank_ticker, period, kind),
    )
    cols = ["bank_ticker", "period", "kind", "period_type", "currency",
            *_VALUE_COLS, "source_page"]
    ph = ", ".join("?" for _ in cols)
    rows = [(
        bank_ticker, period, kind, r.period_type, r.currency,
        *[getattr(r, c) for c in _VALUE_COLS], rep.source_page,
    ) for r in rep.rows]
    # Normalise to canonical `bin` BEFORE the insert; the factor comes
    # from the caller because this function has no PDF to read.
    rows = unit.scale_rows("bank_audit_fx_position", cols, rows)
    if rows:
        cur.executemany(
            f"INSERT INTO bank_audit_fx_position ({', '.join(cols)}) VALUES ({ph})", rows
        )
    if commit:
        conn.commit()
    return len(rows)


def summarize(rep: FxReport) -> str:
    if not rep.rows:
        return f"{Path(rep.pdf_path).name}\n  (no currency-risk table found)"
    lines = [f"{Path(rep.pdf_path).name}  (page {rep.source_page})"]
    for r in rep.rows:
        def f(v):
            return f"{v:,.0f}" if v is not None else "-"
        lines.append(
            f"  {r.period_type:<7} {r.currency:<6} A={f(r.on_bs_assets):>16} "
            f"L={f(r.on_bs_liab):>16} netBS={f(r.net_on_balance):>15} "
            f"netOff={f(r.net_off_balance):>15} NOP={f(r.net_position):>15}"
        )
    return "\n".join(lines)


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    path = sys.argv[1] if len(sys.argv) > 1 else \
        "data/eye/AKBNK_2024Q4_unconsolidated.pdf"
    print(summarize(extract(path)))
