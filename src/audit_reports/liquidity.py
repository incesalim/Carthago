"""Liquidity & leverage extractor — BRSA §4.6 (LCR, NSFR) and §4.7 (leverage).

Three headline ratios, each on its own labelled data row (label + percentage
values), e.g. (GARAN 2026Q1):

    Liquidity Coverage Ratio (%) ...... 144.86  313.04   # total(TL+FC), FC-only
    Net Stable Funding Ratio (%) ...... 127.25            # current; prior on next table
    Leverage ratio .................... 5.71    5.96      # current, prior

Same deterministic approach as capital_adequacy.py: scan the risk-management
pages for each metric's data row (the `(%)` + trailing numbers distinguish a
real table row from the policy prose that also names these ratios), and parse
the trailing values. LCR rows retain their printed current/prior heading and
literal/page evidence; NSFR's first/second occurrences are current/prior; the leverage row carries
current+prior in two columns. These four fields are percentages. A separate
geometry reader retains eight selected LCR totals in source units; the writer
normalizes them to thousand TRY and retains literal/column/unit evidence.
"""
from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path


from .capital_adequacy import _parse_ratio, _repair_split_digits, _trailing_two_tokens
from .liquidity_coverage import resolve_lcr, scan_lcr
from .liquidity_components import FIELDS, extract_lcr_components, with_component_units
from .extractor import _HAS_FITZ, _fitz_page_count, _fitz_page_text
from .units import UnitContext

_SKIP_PAGES = 12
_MAX_SCAN_FROM_START = 26   # pages to scan once the LCR section begins; the
#                            leverage table (§4.7) can sit well below the LCR one.

# Data-row anchors. Each requires the "(%)" header (or, for leverage, the bare
# label) so policy prose that merely mentions the ratio name is not matched.
# `_RN` absorbs an optional leading row number in any form: "34 ", "15.", "15." glued.
_RN = r"(?:\d+\.?\s*)?"
# Turkish dotted/dotless-I casing: İ→i, I→ı (then .lower() handles Ş/Ç/… and ASCII)
# so UPPER-CASE labels (TFKB) fold to the same form the patterns use.
_TR_LOWER = str.maketrans("İI", "iı")
# Prose leverage (older FIBA): "…kaldıraç oranı <date> itibarıyla %6,06…".
_PROSE_LEV_RX = re.compile(
    r"kaldıraç\s+oran[ıi][^.]{0,110}?itibar[ıi]yla\s*%\s*([\d.,]+)", re.IGNORECASE)
# EN labels use \s* between words: TSKB's 2023–2024 squished text layer drops
# inter-word spaces ("LiquidityCoverageRatio(%)") — same class capital_adequacy
# handles. Turkish squish has not been observed; TR patterns keep \s+.
_LCR_RX = [re.compile(p, re.IGNORECASE) for p in [
    rf"^{_RN}Liquidity\s*Coverage\s*Ratio\s*\(\s*%\s*\)",
    rf"^{_RN}Likidite\s+Kar[şs]ılama\s+Oranı\s*\(\s*%\s*\)",
]]
# NSFR: banks vary wording (Ratio/Rate), drop the "(%)" (DENIZ), or file in
# Turkish ("Net İstikrarlı Fonlama Oranı", with i/İ/ı variants). The leading ^
# anchor + a trailing number keeps prose mentions out even without the "(%)".
_NSFR_RX = [re.compile(p, re.IGNORECASE) for p in [
    rf"^{_RN}Net\s*Stable\s*Funding\s*(?:Ratio|Rate)\b",
    rf"^{_RN}Net\s+[Iİiı]stikrarl[ıi]\s+Fonlama\s+Oran",
]]
# Leverage: optional "Financial " (QNBFB) / "Finansal " prefix; EN or TR label.
_LEV_RX = [re.compile(p, re.IGNORECASE) for p in [
    rf"^{_RN}(?:Financial\s*)?Leverage\s*[Rr]atio\b",
    rf"^{_RN}(?:Finansal\s+)?Kaldıraç\s+[Oo]ran[ıi]\b",
]]
# Where the §4.6/4.7 section begins — table-specific phrasing (not policy prose).
_START_RX = [re.compile(p, re.IGNORECASE) for p in [
    r"High[\s-]?Quality\s*Liquid\s*Assets",
    r"Yüksek\s+Kaliteli\s+Likit",
    r"leverage\s*ratio\s*table\s*prepared",
]]


@dataclass
class LiquidityRow:
    period_type: str  # 'current' | 'prior'
    leverage_ratio: float | None = None
    lcr_total: float | None = None
    lcr_fc: float | None = None
    nsfr: float | None = None
    lcr_source_json: str | None = None
    lcr_hqla_total: float | None = None
    lcr_hqla_fc: float | None = None
    lcr_cash_outflows_total: float | None = None
    lcr_cash_outflows_fc: float | None = None
    lcr_cash_inflows_total: float | None = None
    lcr_cash_inflows_fc: float | None = None
    lcr_net_cash_outflows_total: float | None = None
    lcr_net_cash_outflows_fc: float | None = None
    lcr_components_source_json: str | None = None


@dataclass
class LiquidityReport:
    pdf_path: str = ""
    source_page: int | None = None
    rows: list[LiquidityRow] = field(default_factory=list)


def _fitz_lines(pdf_path: str, page_idx: int, ytol: float = 4.0) -> list[str]:
    """Page text reconstructed from fitz words, clustered into lines so a
    right-aligned value offset a few px from its label (TFKB's LCR/NSFR rows)
    still lands on the same line that pdfplumber split apart."""
    if not _HAS_FITZ:
        return []
    import fitz
    try:
        doc = fitz.open(pdf_path)
        words = sorted(doc[page_idx].get_text("words"), key=lambda w: (w[1], w[0]))
        doc.close()
    except Exception:
        return []
    lines: list[list[tuple[float, str]]] = []
    cur: list[tuple[float, str]] = []
    base: float | None = None
    for w in words:
        if base is None or w[1] - base <= ytol:
            cur.append((w[0], w[4]))
            base = w[1] if base is None else base
        else:
            lines.append(cur)
            cur = [(w[0], w[4])]
            base = w[1]
    if cur:
        lines.append(cur)
    return [" ".join(t for _, t in sorted(c)) for c in lines]


_ROW_NUMBER_VALUE_RX = re.compile(r"^\d{1,2}\s+(%?\s?\d+[.,]\d+)\s*$")


def _word_x(pdf_path: str, page_idx: int, token: str) -> float | None:
    """Left x of the first word on the page whose text is `token`."""
    import fitz
    try:
        doc = fitz.open(pdf_path)
        words = doc[page_idx].get_text("words")
        doc.close()
    except Exception:
        return None
    hits = [w[0] for w in words if w[4] == token]
    return hits[0] if len(hits) == 1 else None


def _scan(get_lines, scan_start: int, scan_end: int, *, lcr_records=None,
          pdf_path: str | None = None) -> tuple[list, list, list]:
    """Read the bounded liquidity section, including comparative tables."""
    pages = [(i + 1, get_lines(i)) for i in range(scan_start, scan_end)]
    observations = scan_lcr(pages)
    if lcr_records is not None:
        lcr_records.extend(observations)
    # Retain the historical helper's token interface for callers and regressions.
    lcr = [[str(v) if v is not None and _parse_ratio(t) != v else t
            for t, v in zip(o["raw_values"], o["values"])]
           for o in observations if any(v is not None for v in o["values"])]
    nsfr, lev = [], []
    for page, lines in pages:
        prev_raw = ""
        for raw in lines:
            ln = _repair_split_digits(raw.strip().translate(_TR_LOWER).lower())
            target = nsfr if _match(_NSFR_RX, ln) else lev if _match(_LEV_RX, ln) else None
            if target is not None:
                tokens = _trailing_two_tokens(ln)
                # ATBANK 2024Q4 sets the leverage row over two lines: "15 %7.16"
                # (row number, current) above "Kaldıraç oranı %7.08" (prior),
                # and the prior figure was stored as current. Pair the two only
                # when the page geometry says which column each sits in.
                m = _ROW_NUMBER_VALUE_RX.match(prev_raw.strip())
                if (pdf_path and target is lev and tokens and len(tokens) == 1 and m):
                    other = m.group(1).replace(" ", "")
                    raw_tok = raw.strip().split()[-1]
                    xa = _word_x(pdf_path, page - 1, other)
                    xb = _word_x(pdf_path, page - 1, raw_tok)
                    if xa is not None and xb is not None and abs(xa - xb) > 20:
                        tokens = [other, tokens[0]] if xa < xb else [tokens[0], other]
                if tokens and not all(c in "-—– " for c in tokens[0]):
                    target.append(tokens)
            prev_raw = raw
        # Preserve the established NSFR/leverage stop. LCR observations were
        # read separately across the bounded section, including later priors.
        if nsfr and lev and any(o["source_page"] <= page and any(v is not None for v in o["values"])
                                for o in observations):
            break
    return lcr, nsfr, lev


def _match(rxs, line: str) -> bool:
    return any(rx.match(line) for rx in rxs)


def extract_from_pdf(pdf_path: str = "") -> LiquidityReport:
    rep = LiquidityReport(pdf_path=pdf_path)
    if not (pdf_path and _HAS_FITZ):
        return rep
    n = _fitz_page_count(pdf_path) or 0
    # Find where the liquidity section starts so we don't scan the whole report.
    start = None
    for i in range(min(_SKIP_PAGES, n), n):
        if any(rx.search(_fitz_page_text(pdf_path, i)) for rx in _START_RX):
            start = i
            break
    # Fallback: AKTIF (and other small banks) disclose the LCR as PROSE — there's
    # no "Yüksek Kaliteli Likit Varlıklar" table header for _START_RX to find —
    # but they still print the leverage / LCR / NSFR data rows. Rather than give
    # up, scan the whole footnote range for the (specific, "(%)"-/number-gated)
    # data-row anchors.
    fallback = start is None
    scan_start = min(_SKIP_PAGES, n) if fallback else start
    scan_end = n if fallback else min(n, start + _MAX_SCAN_FROM_START)
    rep.source_page = None if fallback else start + 1

    # Primary: fitz flat y-bucketed text (the direct analog of pdfplumber's
    # extract_text that the lane was tuned on — no pdfplumber). Then fill any row
    # the flat text dropped from tight y-CLUSTERED fitz lines: TFKB letter-spaces
    # the §4 page so its figures sit on separate baselines, which the flat layer
    # drops but the clusterer rebuilds onto one line.
    observations: list[dict] = []
    lcr, nsfr, lev = _scan(lambda i: _fitz_page_text(pdf_path, i).splitlines(),
                          scan_start, scan_end, lcr_records=observations,
                          pdf_path=pdf_path)
    periods_read = {o["period_type"] for o in observations}
    if not (lcr and nsfr and lev) or not {"current", "prior"} <= periods_read:
        fallback_observations: list[dict] = []
        flcr, fnsfr, flev = _scan(lambda i: _fitz_lines(pdf_path, i), scan_start, scan_end,
                                 lcr_records=fallback_observations)
        lcr, nsfr, lev = (lcr or flcr), (nsfr or fnsfr), (lev or flev)
        observations.extend(o for o in fallback_observations
                            if o["period_type"] not in periods_read)

    # Prose fallback (older FIBA): the §4.7 table lists only the leverage exposure
    # components, and the ratio itself is stated in a sentence — "…hesaplamış
    # olduğu konsolide kaldıraç oranı 31 Mart 2022 itibarıyla %6,06…". Anchor on
    # "itibarıyla %…" so the regulatory "%3" minimum ("oranını %3 olarak") is not
    # matched.
    if not lev:
        prose = " ".join(_fitz_page_text(pdf_path, i) for i in range(scan_start, scan_end))
        m = _PROSE_LEV_RX.search(prose)
        if m:
            lev = [[m.group(1)]]

    cur = LiquidityRow(period_type="current")
    pri = LiquidityRow(period_type="prior")
    for period_type, values in resolve_lcr(observations).items():
        row = cur if period_type == "current" else pri
        for field_name, value in values.items():
            setattr(row, field_name, value)
    if nsfr:
        cur.nsfr = _parse_ratio(nsfr[0][0])
        if len(nsfr) > 1:
            pri.nsfr = _parse_ratio(nsfr[1][0])
    if lev:
        cur.leverage_ratio = _parse_ratio(lev[0][0])
        if len(lev[0]) > 1:
            pri.leverage_ratio = _parse_ratio(lev[0][1])

    for period_type, values in extract_lcr_components(pdf_path, scan_start, scan_end).items():
        target = cur if period_type == "current" else pri
        for field_name, value in values.items():
            setattr(target, field_name, value)

    if cur.lcr_source_json or cur.lcr_components_source_json or any(v is not None for v in (cur.lcr_total, cur.nsfr, cur.leverage_ratio)):
        rep.rows.append(cur)
    if pri.lcr_source_json or pri.lcr_components_source_json or any(v is not None for v in (pri.lcr_total, pri.nsfr, pri.leverage_ratio)):
        rep.rows.append(pri)
    return rep


def extract(pdf_path: str | Path) -> LiquidityReport:
    return extract_from_pdf(str(pdf_path))


# ---------------------------------------------------------------------------
# DB loader
# ---------------------------------------------------------------------------
_VALUE_COLS = ["leverage_ratio", "lcr_total", "lcr_fc", "nsfr", "lcr_source_json", *FIELDS, "lcr_components_source_json"]


def upsert(
    conn: sqlite3.Connection,
    bank_ticker: str,
    period: str,
    kind: str,
    rep: LiquidityReport,
    *,
    unit: UnitContext,
    commit: bool = True,
) -> int:
    cur = conn.cursor()
    cols = ["bank_ticker", "period", "kind", "period_type", *_VALUE_COLS, "source_page"]
    ph = ", ".join("?" for _ in cols)
    rows = [(
        bank_ticker, period, kind, r.period_type,
        *[with_component_units(getattr(r, c, None), unit.source_unit, unit.factor)
          if c == "lcr_components_source_json" else getattr(r, c, None) for c in _VALUE_COLS],
        rep.source_page,
    ) for r in rep.rows]
    # Normalise to canonical `bin` BEFORE the insert; the factor comes
    # from the caller because this function has no PDF to read.
    rows = unit.scale_rows("bank_audit_liquidity", cols, rows)
    previous = [tuple(r) for r in cur.execute(
        f"SELECT {', '.join(cols)} FROM bank_audit_liquidity "
        "WHERE bank_ticker=? AND period=? AND kind=? ORDER BY period_type",
        (bank_ticker, period, kind))]
    previous_by_period = {r[3]: r for r in previous}
    current_by_period = {r[3]: r for r in rows}
    for period_type in previous_by_period.keys() - current_by_period.keys():
        cur.execute("DELETE FROM bank_audit_liquidity WHERE bank_ticker=? AND period=? AND kind=? AND period_type=?",
                    (bank_ticker, period, kind, period_type))
    changed = [r for r in rows if previous_by_period.get(r[3]) != r]
    if changed:
        cur.executemany(
            f"INSERT OR REPLACE INTO bank_audit_liquidity ({', '.join(cols)}) VALUES ({ph})", changed
        )
    if commit:
        conn.commit()
    return len(rows)


def summarize(rep: LiquidityReport) -> str:
    if not rep.rows:
        return f"{Path(rep.pdf_path).name}\n  (no liquidity table found)"
    lines = [f"{Path(rep.pdf_path).name}  (page {rep.source_page})"]
    for r in rep.rows:
        lines.append(
            f"  {r.period_type:<7} LCR={r.lcr_total} LCR_FC={r.lcr_fc} "
            f"NSFR={r.nsfr} Leverage={r.leverage_ratio}"
        )
    return "\n".join(lines)


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    path = sys.argv[1] if len(sys.argv) > 1 else \
        "data/raw/_diag/GARAN_2026Q1_unconsolidated.pdf"
    print(summarize(extract(path)))
