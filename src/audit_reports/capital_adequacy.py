"""Capital-adequacy extractor — BRSA §4.1 "Total capital" table.

Every BRSA audit report carries a capital-adequacy disclosure with two numeric
columns (Current Period | Prior Period) and clearly-labelled total rows:

    Total Common Equity Tier I Capital ............ 444,145,526  439,429,164
    Total Tier I Capital .......................... 444,145,526  439,429,164
    Total Tier II Capital ......................... 147,663,444  138,736,242
    Total Capital ( Total of Tier I and Tier II ).. 591,806,874  578,162,530
    Total Risk Weighted Assets .................... 3,154,771,905 2,645,600,330
    CET1 Capital Ratio (%) ........................ 14.08  16.61
    Tier I Capital Ratio (%) ...................... 14.08  16.61
    Capital Adequacy Ratio (%) .................... 18.76  21.85

This is the same deterministic approach as loans_by_sector.py / npl_movement.py:
locate the section by heading anchors, then pull each metric's value off its
labelled row. Amounts are kept in the report's native unit (thousand TRY);
ratios are stored as percentages (18.76 = 18.76%). Two rows are emitted per
report: period_type 'current' and 'prior'.

Arithmetic sanity (CET1<=Tier1<=Total, CAR≈capital/RWA) is checked downstream in
scripts/check_audit_quality.py, consistent with the other audit tables.
"""
from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path


from .extractor import _HAS_FITZ, _fitz_page_count, _fitz_page_text, parse_num
from .units import UnitContext


# ---------------------------------------------------------------------------
# Metric label registry. Ordered so the first matching field wins on a line.
# Each entry: (field, is_ratio, [regex variants]). Regexes are matched
# case-insensitively against the line's leading label. Turkish variants cover
# Turkish-language reports (the English ones are convenience translations).
# ---------------------------------------------------------------------------
# Banks label these rows in English ("Tier I" roman OR "Tier 1" digit) or in
# Turkish, and mix number formats (TR: 1.234.567 / 16,79 ; EN: 1,234,567 / 16.79).
# `_TI` / `_TII` absorb the roman-vs-digit variation everywhere.
_TI = r"Tier\s*(?:I|1)"
_TII = r"Tier\s*(?:II|2)"
_KON = r"(?:Konsolide\s+)?"      # TR consolidated-report label prefix (VAKIFK)
_CONS = r"(?:Consolidated\s+)?"  # EN equivalent
# Label patterns use \s* between words throughout: TSKB's 2023–2024 reports
# squish ALL inter-word spaces out of the text layer ("Core EquityTier1Capital
# BeforeDeductions", "CapitalAdequacyRatio(%) 22,87 26,16") while the numbers
# keep their separating spaces, and EXIM glues word pairs the same way.
_FIELDS: list[tuple[str, bool, list[str]]] = [
    ("cet1_capital", False, [
        rf"^Total\s*Common\s*Equity\s*{_TI}\s*Capital\b",
        rf"^Common\s*Equity\s*{_TI}\s*[Cc]apital\s*\(\s*CET\s*1\s*\)",
        # TSKB says "Core" instead of "Common" and writes the post-deduction
        # total without a "Total" prefix ("Core Equity Tier I Capital
        # 44.540.818"). The Before-Deductions line never matches: squished or
        # not, "Capital" is followed by "Before" (\b/lookahead reject it),
        # and the all-caps section header carries no numbers.
        rf"^(?:Total\s*)?Core\s*Equity\s*{_TI}\s*Capital\b(?!\s*Before)",
        r"^Çekirdek\s+Sermaye\s+Toplamı\b",
    ]),
    ("additional_tier1_capital", False, [
        rf"^Total\s*Additional\s*(?:{_TI}|Core)\s*[Cc]apital\b",
        r"^İlave\s+Ana\s+Sermaye\s+Toplamı\b",
    ]),
    ("tier1_capital", False, [
        rf"^Total\s*{_TI}\s*[Cc]apital\b(?!\s*(?:Ratio|Adequacy))",
        r"^Ana\s+Sermaye\s+Toplamı\b",
    ]),
    ("tier2_capital", False, [
        rf"^Total\s*{_TII}\s*[Cc]apital\b",
        r"^Katkı\s+Sermaye\s+Toplamı\b",
    ]),
    ("total_capital", False, [
        r"^Total\s*Capital\b",
        r"^Total\s*Own\s*Funds\b",
        r"^Toplam\s+Özkaynak\b",
        # EXIM words the current-period total differently from the prior table:
        # "Total Equity (Total Tier I and Tier II Capital)" /
        # "The sum of Tier I Capital and Tier II Capital (Total Capital)".
        rf"^Total\s*Equity\s*\(\s*Total\s*(?:of\s+)?{_TI}\s*and\s*{_TII}",
        rf"^The\s*sum\s*of\s*{_TI}\s*Capital\s*and\s*{_TII}\s*Capital",
    ]),
    ("total_rwa", False, [
        r"^Total\s*Risk[\s-]?Weighted\s*(?:Assets|Amount|Items)",
        # \s* not \s+: the text layer routinely glues the words of this row
        # ("Toplam RiskAğırlıklı" VAKBN, "ToplamRisk Ağırlıklı" ANADOLU,
        # "ToplamRiskAğırlıklı" ATBANK) even though the figures keep their
        # spaces — same squish the §4 start anchor already tolerates. [ğg]
        # absorbs the occasional de-accented "Agirlikli".
        # TOMK 2026Q2 abbreviates the same mandatory denominator to
        # "Risk ağırlıklı Tutarlar" (without "Toplam").
        r"^(?:Toplam\s*)?Risk\s*A[ğg]ırlıklı\s*(?:Tutar|Varlık)",
        # TAKAS 2026Q3 drops "Risk": "Toplam Ağırlıklı Tutarlar 115.920 73.586"
        # (27,514 / 115,920 = its printed 23.74% total capital ratio).
        r"^Toplam\s*A[ğg]ırlıklı\s*Tutar",
    ]),
    # Ratio labels use \s* between words: pdfplumber sometimes drops the space
    # between words in these rows (EXIM: "Capital AdequacyRatio (%)").
    # Consolidated reports may prefix the labels (VAKIFK: "Konsolide Sermaye
    # Yeterliliği Oranı") — _KON/_CONS absorb that.
    ("cet1_ratio", True, [
        rf"^{_CONS}CET\s*1\s*Capital\s*(?:Adequacy\s*)?Ratio",
        rf"^{_CONS}Common\s*Equity\s*{_TI}\s*Capital\s*(?:Adequacy\s*)?Ratio",
        rf"^{_CONS}Core\s*Capital\s*(?:Adequacy\s*)?Ratio",
        rf"^{_KON}Çekirdek\s+Sermaye\s+Yeterlili[ğg]i\s+Oranı",
    ]),
    ("tier1_ratio", True, [
        rf"^{_CONS}{_TI}\s*Capital\s*(?:Adequacy\s*)?Ratio",
        rf"^{_KON}Ana\s+Sermaye\s+Yeterlili[ğg]i\s+Oranı",
    ]),
    ("capital_adequacy_ratio", True, [
        rf"^{_CONS}Capital\s*Adequacy\s*(?:Standard\s*)?Ratio",
        rf"^{_KON}Sermaye\s+Yeterlili[ğg]i\s+(?:Standart\s+)?Oranı",
    ]),
]
_FIELD_RX = [(f, is_ratio, [re.compile(p, re.IGNORECASE) for p in pats])
             for f, is_ratio, pats in _FIELDS]

# Section anchors (where the §4.1 capital table starts / ends). The start is the
# "before deductions" CET1 line, which sits at the top of the components table.
_START_RX = [re.compile(p, re.IGNORECASE) for p in [
    rf"(?:Common|Core)\s*Equity\s*{_TI}\s*[Cc]apital\s*[Bb]efore",
    # \s* not \s+: ANADOLU's text layer squishes this header
    # ("İndirimler ÖncesiÇekirdekSermaye") even though the rows below keep spaces.
    r"İndirimler\s*Öncesi\s*Çekirdek\s*Sermaye",
    r"Components\s+of\s+(?:the\s+)?total\s+capital",
]]
_END_RX = [re.compile(p, re.IGNORECASE) for p in [
    r"Capital\s*Adequacy\s*(?:Standard\s*)?Ratio\s*\(\s*%",
    r"^Sermaye\s+Yeterlili[ğg]i\s+(?:Standart\s+)?Oranı",
]]
_SKIP_PAGES = 12          # clear cover / auditor / TOC / statements front matter
_MAX_SECTION_PAGES = 8    # how far past the start we keep scanning


# A numeric token: 1,234.56 / 1.234,56 / (1,208) / 14.08 / 16,79 / 11,71% / %5.50 / - (nil)
# Allows a leading OR trailing '%' (Turkish reports often write "%5.50").
_NUM_TOKEN = re.compile(r"^%?\(?-?\d[\d.,]*%?\)?$")
_NIL = {"-", "—", "–"}
# Superscript footnote markers rendered inline, e.g. ATBANK's
# "Sermaye Yeterliliği Oranı (%) (2) 17.77" — "(2)" is a note reference, not a
# value. A real negative amount always carries separators/decimals.
_FOOTNOTE = re.compile(r"^\(\d\)$")
# Most capital ratios are below 100. Larger printed ratios need component
# corroboration (new banks can hold more capital than risk-weighted assets).
_RATIO_BAND = (0.0, 100.0)

# TFKB-class text damage: the PDF text layer detaches the leading digit of
# every number ("Toplam Özkaynak 1 1,372,338 1 0,094,760" = 11,372,338 and
# 10,094,760; "Oranı (%) 2 0.20 1 7.85" = 20.20 and 17.85). Rejoin a lone digit
# to the numeric/decimal fragment that follows. Values on the rows we read are
# never genuine bare single digits, so the join is unambiguous in practice.
_SPLIT_SEP = re.compile(r"(\d)\s+([.,]\d)")               # "7 ,348,196" / "2 .500"
# A word boundary alone also matches the fractional digit in "25.6 23.1"
# (HAYATK's one-decimal ratios), joining two valid columns into "25.623.1".
# Only a detached digit may join; a digit following a numeric separator is
# already part of the preceding value.
_SPLIT_DIGIT = re.compile(r"(?<![\d.,])\b(\d)\s+(?=\d[\d.,]*(?:\s|$))")


def _repair_split_digits(line: str) -> str:
    line = _SPLIT_SEP.sub(r"\1\2", line)
    return _SPLIT_DIGIT.sub(r"\1", line)


def _parse_ratio(tok: str) -> float | None:
    """Parse a percentage token, tolerant of TR (16,79) and EN (16.79) decimals.
    Ratios are small (<~100), so a lone comma is always the decimal separator."""
    t = tok.strip().strip("%").strip("()").strip()
    if t in _NIL or not t:
        return None
    if "," in t and "." not in t:
        t = t.replace(",", ".")            # 16,79 -> 16.79
    elif "," in t and "." in t:
        # Both separators present: the RIGHTMOST one is the decimal separator.
        # A ratio can exceed 1000 (an FC LCR of "1.158,00" = 1158.00%), so the
        # format must be inferred, not assumed EN — blindly stripping commas read
        # TR "1.158,00" as 1.158 (the FIBA lcr_fc bug). TR "1.158,00" (comma last)
        # -> drop "." then ",→."; EN "1,016.79" (dot last) -> drop ",".
        if t.rfind(",") > t.rfind("."):
            t = t.replace(".", "").replace(",", ".")  # 1.158,00 -> 1158.00
        else:
            t = t.replace(",", "")                     # 1,016.79 -> 1016.79
    try:
        return float(t)
    except ValueError:
        return None


@dataclass
class CapitalRow:
    period_type: str  # 'current' | 'prior'
    cet1_capital: float | None = None
    additional_tier1_capital: float | None = None
    tier1_capital: float | None = None
    tier2_capital: float | None = None
    capital_deductions: float | None = None
    total_capital: float | None = None
    total_rwa: float | None = None
    cet1_ratio: float | None = None
    tier1_ratio: float | None = None
    capital_adequacy_ratio: float | None = None
    total_buffer_requirement_ratio: float | None = None
    capital_conservation_buffer_ratio: float | None = None
    countercyclical_buffer_ratio: float | None = None
    systemic_buffer_ratio: float | None = None
    cet1_available_buffer_ratio: float | None = None
    buffer_source_json: str | None = None


@dataclass
class CapitalReport:
    pdf_path: str = ""
    source_page: int | None = None
    rows: list[CapitalRow] = field(default_factory=list)


def _trailing_two_tokens(line: str) -> list[str]:
    """Return the last two numeric tokens on a line, left-to-right [current,
    prior]. Walks right-to-left and stops at the first non-numeric token, so
    digits embedded in labels (the '1' in 'CET1') are ignored."""
    collected: list[str] = []
    for tok in reversed(line.split()):
        if _FOOTNOTE.match(tok):
            continue
        if tok in _NIL or _NUM_TOKEN.match(tok):
            collected.append(tok)
            if len(collected) == 2:
                break
        else:
            break
    collected.reverse()
    return collected


def _fitz_lines(pdf_path: str):
    """Return a (get_lines, n) pair that rebuilds each page's text LINES from
    fitz words by tight y-clustering (≤3px), so a row's label and its trailing
    numbers land on one line again.

    pdfplumber sometimes letter-spaces a whole §4 page ("T o p lam R isk
    A ğ ırlık lı T u tarlar") AND drops the figures onto separate baselines, so
    its line text carries no value — the RWA/ratio rows then never parse.
    fitz reads the same page with the label and its two figures on the same
    baseline, so the STANDARD `_parse_section` (label → trailing-two-numbers)
    pairs them correctly. This is preferred over the wide-table window parser
    for TFKB-class damage: the window parser mis-pairs columns (it grabbed the
    PRIOR-period RWA as current); a clean clustered line does not."""
    import fitz
    doc = fitz.open(pdf_path)

    def get_lines(i: int) -> list[str]:
        if i >= len(doc):
            return []
        words = doc[i].get_text("words")
        rows: list[tuple[float, list[tuple[float, str]]]] = []
        for w in sorted(words, key=lambda w: (w[1], w[0])):
            if rows and w[1] - rows[-1][0] <= 3.0:
                rows[-1][1].append((w[0], w[4]))
            else:
                rows.append((w[1], [(w[0], w[4])]))
        return [" ".join(t for _, t in sorted(toks)) for _, toks in rows]

    return get_lines, len(doc), doc


def _parse_section_fitz(pdf_path: str, start: int, n: int) -> tuple[dict, dict, list]:
    """Wide-table fallback: FIBA renders the §4 table with the value on a
    different baseline from its (often wrapped) label — pdfplumber drops the
    label onto a value-less line. Here each label line is matched on a tight
    y-cluster, then its value is taken from the number tokens in a y-window
    [y-3, y+12] (values sit on or just below the label's first line; the row
    above is excluded), so wrapped labels still pair with the right row."""
    if not _HAS_FITZ:
        return {}, {}, []
    import fitz
    try:
        doc = fitz.open(pdf_path)
    except Exception:
        return {}, {}, []
    current: dict[str, float | None] = {}
    prior: dict[str, float | None] = {}
    tc_candidates: list[tuple[float, float | None]] = []
    end_seen = False
    for i in range(start, min(n, start + _MAX_SECTION_PAGES)):
        words = doc[i].get_text("words")
        # tight y-clusters for the LABEL text (so we read each printed line)
        rows: list[tuple[float, list[tuple[float, str]]]] = []
        for w in sorted(words, key=lambda w: (w[1], w[0])):
            if rows and w[1] - rows[-1][0] <= 3.0:
                rows[-1][1].append((w[0], w[4]))
            else:
                rows.append((w[1], [(w[0], w[4])]))
        for y, toks in rows:
            label = _repair_split_digits(" ".join(t for _, t in sorted(toks)).strip())
            if not label:
                continue
            for fld, is_ratio, rxs in _FIELD_RX:
                if fld != "total_capital" and fld in current:
                    continue
                if not any(rx.match(label) for rx in rxs):
                    continue
                window = sorted(w for w in words if y - 3 <= w[1] <= y + 12
                                and (_NUM_TOKEN.match(w[4]) or w[4] in _NIL))
                # _repair_split_digits: TFKB's interim splits the leading digit of
                # every figure ("1 4,988,678" = 14,988,678) — rejoin in x-order.
                num_toks = _trailing_two_tokens(
                    _repair_split_digits(" ".join(w[4] for w in window)))
                if not num_toks:
                    break
                parse = _parse_ratio if is_ratio else parse_num
                cur = parse(num_toks[0])
                if cur is None or (is_ratio and not (_RATIO_BAND[0] < cur < _RATIO_BAND[1])):
                    break
                pri = parse(num_toks[1]) if len(num_toks) > 1 else None
                if is_ratio and pri is not None and not (_RATIO_BAND[0] < pri < _RATIO_BAND[1]):
                    pri = None
                if fld == "total_capital":
                    tc_candidates.append((cur, pri))
                else:
                    current[fld] = cur
                    prior[fld] = pri
                break
            if current and any(rx.search(label) for rx in _END_RX):
                end_seen = True
        if end_seen:
            break
    doc.close()
    return current, prior, tc_candidates


def _parse_section(get_lines, start: int, n: int) -> tuple[dict, dict, list]:
    """Walk the §4 section from `start`, matching each field's label and reading
    the trailing two numbers. `get_lines(i)` supplies page i's text lines (from
    pdfplumber or the fitz fallback). total_capital is collected as candidates
    (an intermediate 'Tier I+II' line plus the final own-funds line)."""
    current: dict[str, float | None] = {}
    prior: dict[str, float | None] = {}
    tc_candidates: list[tuple[float, float | None]] = []
    end_seen = False
    for i in range(start, min(n, start + _MAX_SECTION_PAGES)):
        for raw in get_lines(i):
            ln = _repair_split_digits(raw.strip())
            if not ln:
                continue
            for fld, is_ratio, rxs in _FIELD_RX:
                if fld != "total_capital" and fld in current:
                    continue  # first occurrence wins (except total_capital)
                if any(rx.match(ln) for rx in rxs):
                    toks = _trailing_two_tokens(ln)
                    if not toks:
                        continue
                    parse = _parse_ratio if is_ratio else parse_num
                    cur = parse(toks[0])
                    if cur is None:
                        continue
                    if is_ratio and not (_RATIO_BAND[0] < cur < _RATIO_BAND[1]):
                        continue  # year/footnote artefact; let a real row match later
                    pri = parse(toks[1]) if len(toks) > 1 else None
                    if (is_ratio and pri is not None
                            and not (_RATIO_BAND[0] < pri < _RATIO_BAND[1])):
                        pri = None
                    if fld == "total_capital":
                        tc_candidates.append((cur, pri))
                    else:
                        current[fld] = cur
                        prior[fld] = pri
                    break
            # Only treat the CAR-ratio line as the section end AFTER some component
            # has been read — ALNTF's §4 opens with an intro "…Sermaye Yeterliliği
            # Standart Oranına İlişkin Açıklamalar" on the start page, which matches
            # _END_RX and otherwise stops the scan before the component rows (on the
            # next page) are ever reached, yielding 0 rows.
            if current and any(rx.search(ln) for rx in _END_RX):
                end_seen = True
        if end_seen:
            break
    return current, prior, tc_candidates


def _repair_displaced_rows(current: dict, prior: dict, lines: list[str]) -> None:
    """Recover explicitly printed neighbours only when independent totals agree.

    Some filed tables themselves put a figure one row above/below its label.
    This is not a magnitude heuristic: each replacement must reconcile to the
    other printed capital components or all three independently printed ratios.
    Never repair a ratio by calculating a replacement percentage.
    """
    rows = [_repair_split_digits(s.strip()) for s in lines]

    def values(line: str, ratio: bool = False) -> list[float | None]:
        parse = _parse_ratio if ratio else parse_num
        return [parse(t) for t in _trailing_two_tokens(line)]

    def first(pattern: str) -> list[float | None]:
        for line in rows:
            if re.match(pattern, line, re.I) and (v := values(line)):
                return v
        return []

    def agrees(vals: dict, total: float | None, rwa: float | None,
               ratios: list[float | None]) -> bool:
        amounts = [vals.get("cet1_capital"), vals.get("tier1_capital"), total]
        return (rwa is not None and rwa > 0 and len(ratios) == 3
                and all(a is not None and r is not None and r > 0
                        and abs(a / rwa * 100 - r) <= 0.025
                        for a, r in zip(amounts, ratios)))

    # EMLAK 2022 / QNB 2022 / ICBCT 2026: the AT1-total row prints nil while
    # the before-deductions row and a separately printed Tier1 total prove the
    # nonzero amount. Require explicit deductions and exact composition.
    before = first(r"^(?:Additional\s*Tier\s*(?:I|1)\s*Capital\s*before\s*Deductions"
                   r"|İndirimler\s*Öncesi\s*İlave\s*Ana\s*Sermaye)\b")
    deductions = first(r"^(?:Total\s*Deductions\s*From\s*Additional\s*Tier\s*(?:I|1)\s*Capital"
                       r"|İlave\s*Ana\s*Sermayeden\s*Yapılan\s*İndirimler\s*Toplamı)\b")
    for col, vals in enumerate((current, prior)):
        if col >= len(before) or col >= len(deductions):
            continue
        b, d = before[col], deductions[col]
        cet1, tier1 = vals.get("cet1_capital"), vals.get("tier1_capital")
        if b is None or d is None or cet1 is None or tier1 is None:
            continue
        candidate = b - abs(d)
        if (vals.get("additional_tier1_capital") in (None, 0) and candidate > 0
                and abs(cet1 + candidate - tier1) <= max(1, abs(tier1) * 1e-6)):
            vals["additional_tier1_capital"] = candidate

    # TSKB 2022Q1 / 2023Q1 consolidated (BDDK Turkish copy): the AT1 amount is
    # printed on the all-caps section heading ("İLAVE ANA SERMAYE 2.916.300")
    # while the before-deductions and total rows print nil for that column.
    # Take a heading figure only when it closes CET1 + AT1 = printed Tier1
    # exactly and the AT1 deductions row shows nothing for that column.
    heading: list[float | None] = []
    for line in rows:
        if (re.match(r"^(?:İLAVE\s+ANA\s+SERMAYE|ADDITIONAL\s+TIER\s*(?:I|1)\s+CAPITAL)"
                     r"\s+[-\d(]", line) and (v := values(line))):
            heading = v
            break
    for col, vals in enumerate((current, prior)):
        cet1, tier1 = vals.get("cet1_capital"), vals.get("tier1_capital")
        d = deductions[col] if col < len(deductions) else None
        if (vals.get("additional_tier1_capital") not in (None, 0) or cet1 is None
                or tier1 is None or d not in (None, 0)):
            continue
        hits = [h for h in heading if h and h > 0
                and abs(cet1 + h - tier1) <= max(1, abs(tier1) * 1e-6)]
        if len(hits) == 1:
            vals["additional_tier1_capital"] = hits[0]

    for i, line in enumerate(rows):
        # EMLAK 2025Q1: final capital is on the ÖZKAYNAK heading, RWA is on
        # Total Capital, and the RWA-labelled row is blank. Ratios are aligned.
        if (re.match(r"^Özkaynak\b", line, re.I) and i + 2 < len(rows)
                and re.match(r"^Toplam\s*Özkaynak\b", rows[i + 1], re.I)
                and re.match(r"^Toplam\s*Risk\s*A[ğg]ırlıklı", rows[i + 2], re.I)
                and not values(rows[i + 2])):
            totals, rwas = values(line), values(rows[i + 1])
            for col, vals in enumerate((current, prior)):
                if col >= len(totals) or col >= len(rwas):
                    continue
                ratios = [vals.get(k) for k in ("cet1_ratio", "tier1_ratio", "capital_adequacy_ratio")]
                if agrees(vals, totals[col], rwas[col], ratios):
                    vals["total_capital"], vals["total_rwa"] = totals[col], rwas[col]

        # ISCTR 2025 consolidated: RWA sits on the ratios heading and the
        # three ratio values each sit one line below their own labels.
        if (re.match(r"^Total\s*Risk[\s-]*Weighted\s*Assets", line, re.I)
                and i + 5 < len(rows)
                and re.match(r"^Capital\s*Adequacy\s*Ratios\b", rows[i + 1], re.I)
                and re.match(r"^(?:Consolidated\s*)?CET\s*1\s*Capital\s*Ratio", rows[i + 2], re.I)
                and not values(rows[i + 2])
                and re.match(r"^(?:Consolidated\s*)?Tier\s*(?:I|1)\s*Capital\s*Ratio", rows[i + 3], re.I)
                and re.match(r"^(?:Consolidated\s*)?Capital\s*Adequacy\s*Ratio", rows[i + 4], re.I)
                and re.match(r"^Buffers\b", rows[i + 5], re.I)):
            totals, rwas = values(line), values(rows[i + 1])
            rr = [values(rows[i + j], ratio=True) for j in (3, 4, 5)]
            for col, vals in enumerate((current, prior)):
                if col >= len(totals) or col >= len(rwas) or any(col >= len(v) for v in rr):
                    continue
                ratios = [v[col] for v in rr]
                if agrees(vals, totals[col], rwas[col], ratios):
                    vals["total_capital"], vals["total_rwa"] = totals[col], rwas[col]
                    for key, ratio in zip(("cet1_ratio", "tier1_ratio", "capital_adequacy_ratio"), ratios):
                        vals[key] = ratio

    # Recover explicitly disclosed post-Tier1/Tier2 deductions. A total
    # deduction row is preferable to summing details (and avoids double count).
    # QNB's shifted template puts PRE-DEDUCTION capital on that heading, so
    # reject it when it equals the independently printed Tier1 + Tier2-before.
    before_t2 = first(r"^Tier\s*(?:II|2)\s*Capital\s*Before\s*(?:Total\s*)?Deductions\b")
    t2_index = next((i for i, row in enumerate(rows)
                     if re.match(r"^(?:Total\s*Tier\s*(?:II|2)\s*Capital"
                                 r"|Katkı\s*Sermaye\s*Toplamı)\b", row, re.I)), None)
    if t2_index is not None:
        block = rows[t2_index + 1:]
        # Only this capital template, never later instrument tables/footnotes.
        end = next((i for i, row in enumerate(block)
                    if re.match(r"^(?:Total\s*Risk|(?:Toplam\s*)?Risk\s*A[ğg]ırlıklı"
                                r"|Capital\s*Adequacy\s*Ratios)\b", row, re.I)), len(block))
        block = block[:end]
        summary = next((values(row) for row in block
                        if re.match(r"^Deductions\s*from\s*Total\s*(?:Equity|Capital)\b", row, re.I)
                        and len(values(row)) == 2), [])
        # Explicit detail rows, including wrapped labels. Transition is itself
        # a subtotal, so stop before its children instead of counting both.
        detail_start = re.compile(
            r"^(?:(?:Deductions\s*from\s*Capital\s*)?Loans\s*(?:granted|Granted)"
            r"|Net\s*Book\s*Values|Other\s*items\s*to\s*be\s*(?:defined|Defined)"
            r"|In\s*transition\s*from\s*Total|Items\s*to\s*be\s*Deducted\s*from\s*the\s*Sum"
            r"|Kanunun\s*(?:50|57)\b|Kurulca\s*belirlenecek\s*diğer\s*hesaplar"
            r"|Geçiş\s*Sürecinde\s*Ana\s*Sermaye\s*ve\s*Katkı)", re.I)
        transition = re.compile(r"^(?:In\s*transition|Items\s*to\s*be\s*Deducted|Geçiş\s*Sürecinde)", re.I)
        detail_values: list[list[float | None]] = []
        for i, row in enumerate(block):
            if not detail_start.match(row):
                continue
            joined = row
            for continuation in block[i + 1:i + 7]:
                if len(values(joined)) == 2 or detail_start.match(continuation):
                    break
                joined += " " + continuation
            v = values(joined)
            if len(v) == 2:
                detail_values.append(v)
            if transition.match(row):
                break
        final_candidates = [values(row) for row in block
                            if re.match(r"^(?:Total\s*Capital\b|Toplam\s*Özkaynak\b|ÖZKAYNAK\b)", row, re.I)
                            and len(values(row)) == 2]
        final_candidates.append([current.get("total_capital"), prior.get("total_capital")])
        for col, vals in enumerate((current, prior)):
            t1, t2 = vals.get("tier1_capital"), vals.get("tier2_capital")
            if t1 is None:
                continue
            t2_before = before_t2[col] if col < len(before_t2) else None
            # The only Tier2 recovery candidates are explicitly printed figures.
            candidates = [v for v in (t2, t2_before) if v is not None]
            deduction = summary[col] if col < len(summary) else None
            if deduction is not None and any(abs(t1 + v - deduction) <= 1 for v in candidates):
                deduction = None  # QNB's displaced pre-deduction capital heading
            if deduction is None and detail_values:
                amounts = [v[col] for v in detail_values]
                if all(v is not None for v in amounts):
                    deduction = sum(abs(v) for v in amounts)
            if deduction is None or deduction < 0:
                continue
            # Confirm complete coverage of wrapped/blank detail rows against a
            # separately printed final own-funds figure; never use the residual
            # itself as a deduction. The 1-unit tolerance is PDF rounding only.
            match = next(((v, totals[col]) for totals in reversed(final_candidates)
                          for v in candidates if totals[col] is not None
                          and abs(t1 + v - deduction - totals[col]) <= 1), None)
            if match is not None:
                vals["tier2_capital"], vals["total_capital"] = match
                vals["capital_deductions"] = deduction

    # Retain source-printed capital ratios above 100 only if their independently
    # printed numerator/RWA confirms the percentage (never a calculated value).
    for ratio_field, is_ratio, regexes in _FIELD_RX:
        if not is_ratio:
            continue
        amount_key = {"cet1_ratio": "cet1_capital", "tier1_ratio": "tier1_capital",
                      "capital_adequacy_ratio": "total_capital"}[ratio_field]
        for row in rows:
            if not any(rx.match(row) for rx in regexes):
                continue
            ratios = values(row, ratio=True)
            for col, vals in enumerate((current, prior)):
                if col >= len(ratios) or ratios[col] is None or ratios[col] < 100:
                    continue
                numerator, rwa = vals.get(amount_key), vals.get("total_rwa")
                if (vals.get(ratio_field) is None and numerator is not None and rwa
                        and abs(numerator / rwa * 100 - ratios[col]) <= 0.025):
                    vals[ratio_field] = ratios[col]


_TRANSITIONAL_RX = re.compile(r"\b0?1[/.]0?1[/.]2014\b")
_CURRENT_HEAD_RX = re.compile(r"^\s*(?:Current\s+Period|Cari\s+Dönem)\b", re.I)
_PRIOR_HEAD_RX = re.compile(r"^\s*(?:Prior\s+Period|Önceki\s+Dönem)\b", re.I)


def _transitional_head(lines: list[str], head_rx: re.Pattern) -> bool:
    """A period column header with the 1/1/2014 transitional column beside it,
    in the page's header block (not a 'Prior Period Profit' data row)."""
    top = [ln.strip() for ln in lines[:30]]
    for i, ln in enumerate(top):
        if (head_rx.match(ln) and not re.search(r"\d{1,3}(?:[.,]\d{3})+", ln)
                and any(_TRANSITIONAL_RX.search(x)
                        for x in top[max(0, i - 3):i + 4])):
            return True
    return False


_BOTH_PERIODS_RX = re.compile(
    r"(?:Current\s+Period|Cari\s+Dönem).*(?:Prior\s+Period|Önceki\s+Dönem)", re.I)


def _is_transitional_layout(pdf_path: str, start: int, n: int) -> bool:
    """Two columns, current and its 1/1/2014 column. BURGAN prints all four
    (current, 1/1/2014, prior, 1/1/2014) on one header line: not this layout."""
    found = False
    for i in range(start, min(n, start + _MAX_SECTION_PAGES)):
        lines = _fitz_page_text(pdf_path, i).splitlines()
        top = lines[:30]
        near = {k for j, ln in enumerate(top) if _TRANSITIONAL_RX.search(ln)
                for k in range(max(0, j - 3), j + 4)}
        if any(_BOTH_PERIODS_RX.search(top[k]) for k in near if k < len(top)):
            return False
        found = found or _transitional_head(lines, _CURRENT_HEAD_RX)
    return found


def _transitional_prior_page(pdf_path: str, start: int, n: int) -> int | None:
    for i in range(start + 1, min(n, start + 2 * _MAX_SECTION_PAGES)):
        if _transitional_head(_fitz_page_text(pdf_path, i).splitlines(), _PRIOR_HEAD_RX):
            return i
    return None


def extract_from_pdf(pdf_path: str = "") -> CapitalReport:
    rep = CapitalReport(pdf_path=pdf_path)
    if not (pdf_path and _HAS_FITZ):
        return rep
    n = _fitz_page_count(pdf_path) or 0
    # Locate the §4 section start via fitz text (the engine the whole lane uses;
    # reads even TFKB's letter-spaced interim header cleanly).
    import fitz
    start = None
    try:
        doc = fitz.open(pdf_path)
        for i in range(min(_SKIP_PAGES, n), n):
            if any(rx.search(doc[i].get_text()) for rx in _START_RX):
                start = i
                break
        doc.close()
    except Exception:
        pass
    if start is None:
        return rep
    rep.source_page = start + 1

    # PRIMARY: fitz flat y-bucketed text — the direct analog of pdfplumber's
    # extract_text this lane was tuned on (just the other engine), fed to the
    # STANDARD label→trailing-two-numbers parser. No pdfplumber.
    current, prior, tc_candidates = _parse_section(
        lambda i: _fitz_page_text(pdf_path, i).splitlines(), start, n)
    # Fill rows the flat text dropped from tight y-CLUSTERED fitz lines: TFKB-class
    # letter-spacing ("T o p lam R isk A ğ ırlık lı") puts the figures on separate
    # baselines so the flat layer reads them value-less; the clusterer rebuilds
    # label + its two figures onto one baseline so the standard parser pairs them.
    need_cluster = not current or "total_rwa" not in current or "cet1_capital" not in current
    if need_cluster:
        try:
            get_lines, fn, doc = _fitz_lines(pdf_path)
            try:
                fcur, fpri, ftc = _parse_section(get_lines, start, fn)
            finally:
                doc.close()
            for k, v in fcur.items():
                current.setdefault(k, v)
                prior.setdefault(k, fpri.get(k))
            if not tc_candidates:
                tc_candidates = ftc
        except Exception:
            pass
    # FIBA-class: the §4 values render a few px off the label baseline, so even
    # clustered lines can stay value-less — fall back to the wide-table WINDOW
    # parser (`_parse_section_fitz`), which re-pairs label↔value across baselines.
    # When clustered lines DID read components but missed total_rwa, fill only the
    # safe fields (NOT additional_tier1 / tier2: the window pass can mis-pair them,
    # e.g. grab the prior-period CET1 as AT1, breaking composition).
    if not current or "total_rwa" not in current:
        wcur, wpri, wtc = _parse_section_fitz(pdf_path, start, n)
        if not current:
            current, prior, tc_candidates = wcur, wpri, wtc
        else:
            _MERGE_OK = {"cet1_capital", "tier1_capital", "total_rwa",
                         "cet1_ratio", "tier1_ratio", "capital_adequacy_ratio"}
            for k in _MERGE_OK:
                if k in wcur:
                    current.setdefault(k, wcur[k])
                    prior.setdefault(k, wpri.get(k))
            if not tc_candidates:
                tc_candidates = wtc

    if tc_candidates:
        best_cur, best_pri = max(tc_candidates, key=lambda t: t[0])
        current["total_capital"] = best_cur
        prior["total_capital"] = best_pri

    # SKBNK / ZIRAAT (until 2025): the table's second column is "Amounts related
    # to treatment before 1/1/2014" ("1/1/2014 Öncesi Uygulamaya İlişkin Tutar"),
    # not the prior period. Reading it as prior stored CET1 = Tier 1 = RWA = 0
    # for the prior year-end in 21 partitions, which the cross-filing check
    # caught. The prior period has its own table further on; read that one.
    if _is_transitional_layout(pdf_path, start, n):
        prior_page = _transitional_prior_page(pdf_path, start, n)
        pcur: dict = {}
        ptc: list = []
        if prior_page is not None:
            pcur, _, ptc = _parse_section(
                lambda i: _fitz_page_text(pdf_path, i).splitlines(), prior_page, n)
        prior = {k: pcur.get(k) for k in set(current) | set(pcur)}
        prior["total_capital"] = (max(ptc, key=lambda t: t[0])[0] if ptc else None)

    get_lines, fn, doc = _fitz_lines(pdf_path)
    try:
        evidence_pages = [(i + 1, line) for i in range(start, min(fn, start + _MAX_SECTION_PAGES))
                          for line in get_lines(i)]
        evidence_lines = [line for _, line in evidence_pages]
    finally:
        doc.close()

    # SKBNK-class row shift: the labelled Tier1 row can carry a neighbouring
    # row's value (usually the AT1 amount). Tier1 = CET1 + AT1 by definition,
    # so a Tier1 below CET1 is always a misread — rebuild from the identity,
    # picking the candidate that best matches the reported Tier1 ratio × RWA
    # when both are available (SKBNK 2022Q4: misread 16,233 IS the AT1 →
    # 4,502,933; 2025Q4: misread 8,585,373 IS the AT1 → 21,144,203).
    # When the Tier1 row is missing entirely (TSKB: the wrapped label never
    # yields tokens), fill CET1+AT1 only if the reported Tier1 ratio × RWA
    # confirms it within 2% — quarters where AT1 itself was missed stay NULL
    # rather than storing a confidently wrong number.
    for vals in (current, prior):
        cet1, t1 = vals.get("cet1_capital"), vals.get("tier1_capital")
        if cet1 is None:
            continue
        at1 = vals.get("additional_tier1_capital") or 0
        ratio, rwa = vals.get("tier1_ratio"), vals.get("total_rwa")
        target = ratio * rwa / 100.0 if (ratio and rwa) else None
        if t1 is not None and t1 < cet1:
            cands = [cet1 + at1, cet1 + t1]
            vals["tier1_capital"] = (min(cands, key=lambda c: abs(c - target))
                                     if target else cands[0])
        elif (t1 is not None and target and at1
              and abs(cet1 + at1 - target) <= 0.005 * target
              and abs(t1 - target) > 0.02 * target):
            # KLNMA 2022Q1–Q2 consolidated print the current and prior tables
            # on separate pages; the current Tier-1 label wraps its value onto
            # the next line and the prior page's single-line "Ana Sermaye
            # Toplamı" (6,555,814) was taken. CET1 + AT1 (8,721,043) agrees with
            # the printed Tier-1 ratio × RWA within 0.5% and the read does not.
            vals["tier1_capital"] = cet1 + at1
        elif t1 is None and target:
            cand = cet1 + at1
            if abs(cand - target) <= 0.02 * target:
                vals["tier1_capital"] = cand

    _repair_displaced_rows(current, prior, evidence_lines)

    # A bank's risk-weighted assets are never zero. A zero RWA comes from a
    # column printed as dashes — SKBNK 2022's "1/1/2014 öncesi" column, KLNMA
    # 2022Q1–Q2's prior column — so its zero amounts are blanks, not figures.
    for vals in (current, prior):
        if vals.get("total_rwa") == 0:
            for k in ("cet1_capital", "additional_tier1_capital", "tier1_capital",
                      "tier2_capital", "total_capital", "total_rwa"):
                if vals.get(k) == 0:
                    vals[k] = None

    from .capital_buffers import parse_buffers
    buffer_current, buffer_prior = parse_buffers(evidence_pages)
    current.update(buffer_current)
    prior.update(buffer_prior)

    if current:
        rep.rows.append(CapitalRow(period_type="current", **current))
    if any(v is not None for v in prior.values()):
        rep.rows.append(CapitalRow(period_type="prior", **prior))
    return rep


def extract(pdf_path: str | Path) -> CapitalReport:
    return extract_from_pdf(str(pdf_path))


# ---------------------------------------------------------------------------
# DB loader
# ---------------------------------------------------------------------------
_VALUE_COLS = [
    "cet1_capital", "additional_tier1_capital", "tier1_capital", "tier2_capital",
    "capital_deductions", "total_capital", "total_rwa", "cet1_ratio", "tier1_ratio", "capital_adequacy_ratio",
    "total_buffer_requirement_ratio", "capital_conservation_buffer_ratio",
    "countercyclical_buffer_ratio", "systemic_buffer_ratio", "cet1_available_buffer_ratio",
    "buffer_source_json",
]


def upsert(
    conn: sqlite3.Connection,
    bank_ticker: str,
    period: str,
    kind: str,
    rep: CapitalReport,
    *,
    unit: UnitContext,
    commit: bool = True,
) -> int:
    cur = conn.cursor()
    cols = ["bank_ticker", "period", "kind", "period_type", *_VALUE_COLS, "source_page"]
    ph = ", ".join("?" for _ in cols)
    rows = [(
        bank_ticker, period, kind, r.period_type,
        *[getattr(r, c) for c in _VALUE_COLS],
        rep.source_page,
    ) for r in rep.rows]
    # Normalise to canonical `bin` BEFORE the insert; the factor comes
    # from the caller because this function has no PDF to read.
    rows = unit.scale_rows("bank_audit_capital", cols, rows)
    existing = cur.execute(
        f"SELECT {', '.join(cols)} FROM bank_audit_capital "
        "WHERE bank_ticker=? AND period=? AND kind=? ORDER BY period_type",
        (bank_ticker, period, kind),
    ).fetchall()
    if [tuple(row) for row in existing] == sorted((tuple(row) for row in rows), key=lambda row: row[3]):
        return len(rows)  # unchanged content keeps its original extracted_at
    cur.execute(
        "DELETE FROM bank_audit_capital WHERE bank_ticker=? AND period=? AND kind=?",
        (bank_ticker, period, kind),
    )
    if rows:
        cur.executemany(
            f"INSERT INTO bank_audit_capital ({', '.join(cols)}) VALUES ({ph})", rows
        )
    if commit:
        conn.commit()
    return len(rows)


def summarize(rep: CapitalReport) -> str:
    if not rep.rows:
        return f"{Path(rep.pdf_path).name}\n  (no capital table found)"
    lines = [f"{Path(rep.pdf_path).name}  (page {rep.source_page})"]
    for r in rep.rows:
        def f(v):
            return f"{v:,.0f}" if v is not None and abs(v) >= 1000 else (
                f"{v}" if v is not None else "-")
        lines.append(
            f"  {r.period_type:<7} CET1={f(r.cet1_capital):>16} T1={f(r.tier1_capital):>16} "
            f"T2={f(r.tier2_capital):>16} TC={f(r.total_capital):>16} RWA={f(r.total_rwa):>18} "
            f"| CET1%={r.cet1_ratio} T1%={r.tier1_ratio} CAR%={r.capital_adequacy_ratio}"
        )
    return "\n".join(lines)


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    path = sys.argv[1] if len(sys.argv) > 1 else \
        "data/raw/_diag/GARAN_2026Q1_unconsolidated.pdf"
    print(summarize(extract(path)))
