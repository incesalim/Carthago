"""Lossless source evidence for audit tables with intentionally narrow schemas.

The analytical tables remain stable and typed.  This module stores every text
line from the source pages that contain the eight target disclosures, marks the
numeric rows the current extractor knows how to map, and writes one compact
manifest per partition/lane.  Unknown numeric rows therefore remain inspectable
instead of disappearing, and the manifest gives validators/alerts a cheap D1
contract without pushing the high-volume raw ledger.

PDF access is PyMuPDF-only, matching the audit pipeline's single-engine rule.
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import unicodedata
from dataclasses import dataclass, field
from itertools import combinations, product
from pathlib import Path
from typing import Iterable


TARGET_LANES: tuple[str, ...] = (
    "equity_change",
    "loans_by_sector",
    "loans_currency",
    "npl_movement",
    "credit_quality",
    "capital",
    "liquidity",
    "fx_position",
    "repricing",
)

NEAR_FULL_LANES = frozenset({
    "equity_change", "loans_by_sector", "npl_movement",
})

_TABLE_BY_LANE = {
    "equity_change": "bank_audit_equity_change",
    "loans_by_sector": "bank_audit_loans_by_sector",
    "loans_currency": "bank_audit_loans_currency",
    "npl_movement": "bank_audit_npl_movement",
    "credit_quality": "bank_audit_credit_quality",
    "capital": "bank_audit_capital",
    "liquidity": "bank_audit_liquidity",
    "fx_position": "bank_audit_fx_position",
    "repricing": "bank_audit_repricing",
}


@dataclass(frozen=True)
class _LaneConfig:
    anchor_groups: tuple[tuple[str, ...], ...]
    min_value_tokens: int
    pages_after: int = 0
    section_range: bool = False


# Each page must match at least one phrase from EVERY group.  Matching is over a
# compact Turkish-aware ASCII fold, so spacing damage and dotted/dotless-I do not
# change the result.  These anchors are deliberately independent of the parser:
# they can find a disclosure even when the normalized extractor returned no row.
_CONFIG: dict[str, _LaneConfig] = {
    "equity_change": _LaneConfig((
        ("ozkaynak degisim", "ozkaynaklarda muhasebelestirilen",
         "changes in equity", "changes in shareholders equity"),
    ), min_value_tokens=5, pages_after=1),
    "loans_by_sector": _LaneConfig((
        ("sektor", "sector"),
        ("ikinci asama", "stage 2", "yakin izlemedeki"),
        ("ucuncu asama", "stage 3", "takipteki"),
    ), min_value_tokens=3, pages_after=1),
    "loans_currency": _LaneConfig((
        ("sektor", "sector"),
        ("nakdi", "cash", "kredi", "loan"),
        ("tp", "yp", "tl", "fc", "foreign", "yabanci"),
    ), min_value_tokens=3, pages_after=1),
    "npl_movement": _LaneConfig((
        ("donuk alacak", "non performing loan", "nonperforming loan"),
        ("donem sonu", "closing balance", "period end", "collections", "tahsilat"),
    ), min_value_tokens=3, pages_after=1),
    "credit_quality": _LaneConfig((
        ("birinci asama", "stage 1"),
        ("ikinci asama", "stage 2"),
        ("ucuncu asama", "stage 3"),
    ), min_value_tokens=3),
    "capital": _LaneConfig((
        ("sermaye yeterliligi", "capital adequacy", "components of total capital"),
        ("cekirdek sermaye", "common equity tier", "core tier"),
    ), min_value_tokens=1, pages_after=7, section_range=True),
    "liquidity": _LaneConfig((
        ("likidite karsilama", "liquidity coverage", "net stable funding",
         "net istikrarli fonlama", "kaldirac orani", "leverage ratio",
         "yuksek kaliteli likit", "high quality liquid"),
    ), min_value_tokens=1, pages_after=1),
    "fx_position": _LaneConfig((
        ("yabanci para", "foreign currency", "currency risk"),
        ("net pozisyon", "net position", "net bilan", "net balance"),
    ), min_value_tokens=2, pages_after=3, section_range=True),
    "repricing": _LaneConfig((
        ("faizsiz", "faiz getirmeyen", "non interest", "interest free"),
        ("toplam varlik", "total assets"),
        ("pozisyon", "position", "gap"),
    ), min_value_tokens=3, pages_after=5, section_range=True),
}


_STATIC_MAPPINGS: dict[str, tuple[tuple[str, tuple[str, ...]], ...]] = {
    "npl_movement": (
        ("opening_balance", ("donem basi bakiyesi", "opening balance", "beginning balance")),
        ("additions", ("donem icinde intikal", "additions during", "new non performing")),
        ("transfers_in", ("diger donuk alacak hesaplarindan giris", "transfers from other")),
        ("transfers_out", ("diger donuk alacak hesaplarina cikis", "transfers to other")),
        ("collections", ("tahsilat", "collections")),
        ("write_offs", ("aktiften silinen", "write off", "written off")),
        ("sold", ("satilan", "sold")),
        ("fx_diff", ("kur fark", "foreign exchange difference", "fx difference")),
        ("closing_balance", ("donem sonu bakiyesi", "closing balance", "period end balance")),
        ("provision", ("karsilik", "provision")),
        ("net_balance", ("net bakiye", "net balance")),
    ),
    "credit_quality": (
        ("ending_balance", ("donem sonu bakiyesi", "closing balance", "period end balance",
                            "balance at end of period", "balance at the end of period",
                            "current period ending balance",
                            "ending balance of the current period")),
    ),
    "capital": (
        ("cet1_capital", ("cekirdek sermaye", "common equity tier 1", "core tier 1 capital")),
        ("additional_tier1_capital", ("ilave ana sermaye", "additional tier 1 capital")),
        ("tier1_capital", ("ana sermaye", "tier 1 capital")),
        ("tier2_capital", ("katki sermaye", "tier 2 capital")),
        ("total_capital", ("toplam ozkaynak", "total own funds", "total capital")),
        ("total_rwa", ("risk agirlikli tutar", "risk weighted assets")),
        ("cet1_ratio", ("cekirdek sermaye yeterliligi orani", "common equity tier 1 ratio")),
        ("tier1_ratio", ("ana sermaye yeterliligi orani", "tier 1 capital ratio")),
        ("capital_adequacy_ratio", ("sermaye yeterliligi standart orani",
                                    "capital adequacy standard ratio",
                                    "capital adequacy ratio")),
    ),
    "liquidity": (
        ("lcr", ("likidite karsilama orani", "liquidity coverage ratio")),
        ("nsfr", ("net istikrarli fonlama orani", "net stable funding ratio",
                  "net stable funding rate")),
        ("leverage_ratio", ("kaldirac orani", "leverage ratio")),
    ),
    "fx_position": (
        ("on_bs_assets", ("toplam varliklar", "total assets")),
        ("on_bs_liab", ("toplam yukumlulukler", "total liabilities")),
        ("net_on_balance", ("net bilanco pozisyonu", "net balance sheet position")),
        ("net_off_balance", ("net nazim hesap pozisyonu", "net off balance sheet position")),
        ("off_bs_receivable", ("turev finansal araclar alacak", "derivative financial instruments receivable")),
        ("off_bs_payable", ("turev finansal araclar borc", "derivative financial instruments payable")),
        ("net_position", ("yabanci para net genel pozisyon", "foreign currency net position",
                          "net general position")),
    ),
    "repricing": (
        ("rate_sensitive_assets", ("toplam varliklar", "total assets")),
        ("rate_sensitive_liab", ("toplam yukumlulukler", "total liabilities")),
        ("gap", ("bilanco pozisyonu", "balance sheet position", "toplam pozisyon",
                 "total position", "repricing gap")),
    ),
}


_TR_TRANSLATION = str.maketrans({
    "ı": "i", "İ": "I", "ş": "s", "Ş": "S", "ğ": "g", "Ğ": "G",
    "ç": "c", "Ç": "C", "ö": "o", "Ö": "O", "ü": "u", "Ü": "U",
})
_SPACE_RX = re.compile(r"\s+")
_VALUE_RX = re.compile(
    r"(?<![\w])(?:%?\(?-?\d(?:[\d.,]*\d)?%?\)?|[-–—]+)(?![\w])"
)


def _fold(value: str) -> str:
    translated = value.translate(_TR_TRANSLATION)
    ascii_text = unicodedata.normalize("NFKD", translated).encode(
        "ascii", "ignore").decode("ascii")
    return _SPACE_RX.sub(" ", re.sub(r"[^a-zA-Z0-9]+", " ", ascii_text).lower()).strip()


def _compact(value: str) -> str:
    return _fold(value).replace(" ", "")


def _digest(parts: Iterable[str]) -> str:
    h = hashlib.sha256()
    for part in parts:
        h.update(part.encode("utf-8", "replace"))
        h.update(b"\n")
    return h.hexdigest()


def _shape(value: str) -> str:
    return _SPACE_RX.sub(" ", _VALUE_RX.sub("<N>", value)).strip()


@dataclass(frozen=True)
class CapturedLine:
    source_page: int
    line_order: int
    line_text: str
    numeric_tokens: tuple[str, ...]
    is_data_row: bool
    mapped_key: str | None
    line_hash: str
    shape_hash: str
    cell_sources_json: str | None = None


@dataclass(frozen=True)
class LaneCapture:
    statement_type: str
    capture_scope: str
    source_pages: tuple[int, ...]
    lines: tuple[CapturedLine, ...]
    content_hash: str
    shape_hash: str
    mapping_hash: str
    capture_status: str

    @property
    def source_numeric_line_count(self) -> int:
        return sum(
            any(any(char.isdigit() for char in token)
                for token in line.numeric_tokens)
            for line in self.lines
        )

    @property
    def data_rows(self) -> tuple[CapturedLine, ...]:
        return tuple(line for line in self.lines if line.is_data_row)


@dataclass
class CaptureWriteResult:
    source_changed_lanes: set[str] = field(default_factory=set)
    manifest_changed_lanes: set[str] = field(default_factory=set)

    @property
    def changed(self) -> bool:
        return bool(self.source_changed_lanes or self.manifest_changed_lanes)


def _anchor_matches(text: str, cfg: _LaneConfig) -> bool:
    compact = _compact(text)
    return bool(compact) and all(
        any(_compact(phrase) in compact for phrase in group)
        for group in cfg.anchor_groups
    )


def _report_pages(report: object | None, lane: str) -> set[int]:
    if report is None:
        return set()
    if lane == "equity_change":
        rows = getattr(getattr(report, "equity_change", None), "rows", []) or []
        return {int(r.source_page) for r in rows if getattr(r, "source_page", 0)}
    if lane in {"loans_by_sector", "npl_movement", "credit_quality"}:
        rows = getattr(report, lane, []) or []
        return {int(r.page) for r in rows if getattr(r, "page", 0)}
    obj = getattr(report, lane, None)
    page = getattr(obj, "source_page", None)
    return {int(page)} if page else set()


def _selected_pages(
    lane: str,
    texts: list[str],
    hints: set[int],
) -> tuple[int, ...]:
    cfg = _CONFIG[lane]
    n = len(texts)
    anchors = {i + 1 for i, text in enumerate(texts) if _anchor_matches(text, cfg)}
    sector_headings: set[int] = set()
    if lane in ("loans_by_sector", "loans_currency"):
        from .loans_by_sector import _page_has_sector_heading

        sector_headings = {page for page, text in enumerate(texts, 1)
                           if _page_has_sector_heading(text)}
    origins = {p for p in hints | anchors | sector_headings if 1 <= p <= n}
    if not origins:
        return ()

    pages: set[int] = set()
    if cfg.section_range:
        # Report-provided source pages are stronger than text anchors; otherwise
        # start at the first independent anchor and retain the bounded section.
        start = min((p for p in hints if 1 <= p <= n), default=min(origins))
        pages.update(range(start, min(n, start + cfg.pages_after) + 1))
    else:
        for page in origins:
            pages.update(range(page, min(n, page + cfg.pages_after) + 1))
    if lane in ("loans_by_sector", "loans_currency"):
        # A heading-only page may precede all cells and both table periods.
        # Retain the same bounded window as the extractor independently of its
        # row hints, including the next numbered disclosure needed for scoping.
        for page in sector_headings:
            pages.update(range(page, min(n, page + 3) + 1))
    return tuple(sorted(pages))


def _word_token_lines(page: object, y_tolerance: float = 3.0) -> list[list[tuple[float, float, str]]]:
    words = page.get_text("words")
    # fitz returns unrotated coordinates. Equity tables often use /Rotate 90;
    # bucketing those coordinates by y transposes movements into component rows.
    if getattr(page, "rotation", 0):
        import fitz

        rotated = []
        for word in words:
            rect = fitz.Rect(*word[:4]) * page.rotation_matrix
            rect.normalize()
            rotated.append((rect.x0, rect.y0, rect.x1, rect.y1, *word[4:]))
        words = rotated
    words = sorted(words, key=lambda word: (word[1], word[0]))
    if not words:
        return [[(0.0, 0.0, line.strip())] for line in page.get_text("text").splitlines() if line.strip()]
    rows: list[tuple[float, list[tuple[float, float, str]]]] = []
    for word in words:
        if rows and word[1] - rows[-1][0] <= y_tolerance:
            rows[-1][1].append((word[0], word[2], str(word[4])))
        else:
            rows.append((word[1], [(word[0], word[2], str(word[4]))]))
    return [sorted(tokens, key=lambda t: t[0]) for _, tokens in rows if tokens]


def _word_lines(page: object, y_tolerance: float = 3.0) -> list[str]:
    return [" ".join(t for _, _, t in tokens).strip()
            for tokens in _word_token_lines(page, y_tolerance)]


def _dynamic_mappings(report: object | None, lane: str) -> list[tuple[str, str]]:
    if report is None:
        return []
    out: list[tuple[str, str]] = []
    if lane == "equity_change":
        rows = getattr(getattr(report, "equity_change", None), "rows", []) or []
        for row in rows:
            # Match the source-side normalization, which excludes numeric
            # references such as TAS 8 from the label comparison.
            label = _fold(_VALUE_RX.sub(" ", getattr(row, "name", "") or ""))
            if len(label.replace(" ", "")) >= 4:
                key = str(getattr(row, "hierarchy", "") or getattr(row, "order", ""))
                out.append((key, label))
    elif lane == "loans_by_sector":
        for row in getattr(report, "loans_by_sector", []) or []:
            # Coordinate extraction retains the whole row (sometimes truncated)
            # in raw_label. Amounts are not part of a sector's identity.
            label = _fold(_VALUE_RX.sub(" ", getattr(row, "raw_label", "") or ""))
            if len(label.replace(" ", "")) >= 4:
                out.append((str(getattr(row, "sector", "")), label))
    return out


def _mapped_key(
    line_text: str,
    report: object | None,
    lane: str,
    dynamic_mappings: Iterable[tuple[str, str]] = (),
) -> str | None:
    if lane == "equity_change":
        # A printed BRSA row marker is stronger than a short label substring.
        # Without this, ``X. ... other changes`` matched the later ``11.3 Other``
        # mapping first. Restrict the shortcut to keys present in this report.
        marker_match = re.match(r"^\s*([IVX]{1,5}|\d{1,2}\.\d{1,2})\.?\s+", line_text)
        if marker_match:
            marker = (marker_match[1] + "." if marker_match[1].isalpha()
                      else marker_match[1])
            if marker in {key for key, _ in [*_dynamic_mappings(report, lane),
                                              *dynamic_mappings]}:
                return marker
    if lane == "credit_quality" and _fold(line_text).startswith((
            "12 aylik beklenen zarar karsiligi", "12 month expected credit loss")):
        return "loans_ecl_brsa.stage1"
    if lane == "npl_movement":
        from .npl_movement import _match_row_label

        # Prefix semantics matter: "Collections in the current period" is a
        # collection, not the bare "current period" closing-balance fallback.
        return _match_row_label(line_text)
    if lane == "loans_currency":
        # A captured currency row is a sector-labelled row by construction
        # (_currency_sector_rows); its key is the shared BRSA sector taxonomy.
        from .loans_by_sector import _LABEL_RX, _SECTOR_LABELS

        match = _LABEL_RX.match(_ROW_NUMBER_PREFIX_RX.sub("", line_text).strip())
        if match is None:
            return None
        keys = {_fold(label): key for label, key in _SECTOR_LABELS}
        return keys.get(_fold(match["label"]), "unknown")
    label = _fold(_VALUE_RX.sub(" ", line_text))
    compact = label.replace(" ", "")
    static_mappings = _STATIC_MAPPINGS.get(lane, ())
    for key, phrases in static_mappings:
        if any(_compact(phrase) in compact for phrase in phrases):
            return key
    candidates = [*_dynamic_mappings(report, lane), *dynamic_mappings]
    if lane == "loans_by_sector":
        # A short parent label such as Services must never inherit the key of
        # Educational Services.  Unrecognized labels get "unknown" so the
        # near-full completeness gate surfaces them instead of silently dropping.
        matches = {key for key, candidate in candidates
                   if compact == candidate.replace(" ", "")}
        if len(matches) == 1:
            return next(iter(matches))
        # This function is only called when is_data=True, so the line IS a
        # sector data row — label it "unknown" rather than leaving it unmapped.
        return "unknown"
    for key, candidate in candidates:
        candidate_compact = candidate.replace(" ", "")
        if (candidate_compact in compact
                or (len(compact) >= 7 and compact in candidate_compact)):
            return key
    return None


def _numeric_tail(line: str) -> tuple[str, ...]:
    """Value cells are a trailing run; dates/footnote IDs in prose are not cells."""
    cells: list[str] = []
    for token in reversed(line.split()):
        if not _VALUE_RX.fullmatch(token):
            break
        cells.append(token)
    return tuple(reversed(cells))


def _npl_breakdown_ties(parent: str, children: list[str]) -> bool:
    """Trace category detail only when its three columns reconcile to the total.

    Some ISCTR PDFs leave zero cells blank. Try their ordered column placements
    solely to prove the relationship; never create or change financial cells.
    Ambiguous placements and non-reconciling category blocks stay unmapped.
    """
    from .extractor import parse_amount

    totals = [parse_amount(token) for token in _numeric_tail(parent)[-3:]]
    if len(totals) != 3 or any(value is None for value in totals):
        return False
    options = []
    for line in children:
        values = [parse_amount(token) for token in _numeric_tail(line)]
        if len(values) > 3 or any(value is None for value in values):
            return False
        placements = set()
        for columns in combinations(range(3), len(values)):
            cells = [0.0, 0.0, 0.0]
            for column, value in zip(columns, values):
                cells[column] = value
            placements.add(tuple(cells))
        options.append(placements)
    matches = 0
    for matrix in product(*options):
        if all(abs(totals[col] - sum(row[col] for row in matrix)) <= 2
               for col in range(3)):
            matches += 1
            if matches > 1:
                return False
    return matches == 1


def _npl_table_rows(lines: list[str]) -> tuple[set[int], dict[int, str]]:
    """Bound III/IV/V movement blocks independently of normalized output.

    Adjacent NPL stock, FX-subset, maturity and repricing tables remain in the
    lossless ledger but are not rows of the gross movement disclosure. Unknown
    numeric rows between a movement table's balances remain unclassified.
    """
    from .npl_movement import (
        _DATE_BALANCE_RX, _GROUPS_RX, _HEADING_RX, _match_row_label,
        _merge_wrapped_labels,
    )

    headers = [i for i, line in enumerate(lines) if _GROUPS_RX.search(line)]
    rows: set[int] = set()
    context: dict[int, str] = {}
    flow_keys = {"additions", "transfers_in", "transfers_out", "collections",
                 "write_offs", "sold", "fx_diff", "accrual_movement", "other_movement"}
    for n, header in enumerate(headers):
        stop = headers[n + 1] if n + 1 < len(headers) else len(lines)
        # A stage 1/2/3 ECL table can follow the III/IV/V stock table on the same
        # page. Its sale/write-off rows do not turn that stock table into NPL flows.
        for i in range(header + 1, stop):
            folded = _fold(lines[i])
            if (all(f"{stage} asama" in folded for stage in (1, 2, 3))
                    or all(f"stage {stage}" in folded for stage in (1, 2, 3))):
                stop = i
                break
        candidates = [i for i in range(header + 1, stop)
                      if len(_numeric_tail(lines[i])) >= 3]
        keys = {i: _match_row_label(lines[i]) for i in candidates}
        for i in candidates:
            if keys[i] is None and i > header + 1:
                merged = _merge_wrapped_labels(lines[i - 1:i + 1])
                if len(merged) == 1:
                    keys[i] = _match_row_label(merged[0])
                    if keys[i] is not None:
                        context[i + 1] = keys[i]
            if keys[i] is None and i + 1 < stop:
                # Cells printed just above their balance label.
                merged = _merge_wrapped_labels(lines[i:i + 2])
                if len(merged) == 1:
                    keys[i] = _match_row_label(merged[0])
                    if keys[i] is not None:
                        context[i + 1] = keys[i]
        flows = [i for i in candidates if keys[i] in flow_keys]
        if flows and all(keys[i] == "other_movement" for i in flows) and not any(
                keys[i] in {"opening_balance", "closing_balance"}
                or _DATE_BALANCE_RX.match(lines[i]) for i in candidates):
            # "Diğer" / "Other" alone is a row of any III/IV/V table (GARAN's
            # NPL collateral table: Nakit, İpotek, ..., Diğer, Teminatsız). A
            # movement table moves a balance; with no balance and no other
            # flow, the block is a stock table.
            flows = []
        if not flows:
            # New labels must still fail completeness under an explicit movement
            # title; knowing a parser label is not a prerequisite for discovery.
            previous = headers[n - 1] + 1 if n else 0
            if _HEADING_RX.search(" ".join(lines[previous:header])):
                rows.update(i + 1 for i in candidates)
            continue  # a stock/subset table with the same column headings
        starts = [i for i in candidates if i < flows[0]
                  and (keys[i] in {"opening_balance", "closing_balance"}
                       or _DATE_BALANCE_RX.match(lines[i]))]
        start = starts[-1] if starts else candidates[0]
        ends = [i for i in candidates if i > flows[-1]
                and keys[i] == "net_balance"]
        end = ends[0] if ends else candidates[-1]
        categories = {"kurumsal ve ticari krediler", "kurumsal ticari krediler",
                      "bireysel krediler",
                      "kredi kartlari", "diger", "corporate and commercial loans",
                      "retail loans", "consumer loans", "credit cards", "other", "others"}
        for i in candidates:
            if start <= i <= end:
                rows.add(i + 1)
                if _DATE_BALANCE_RX.match(lines[i]):
                    context[i + 1] = ("opening_balance" if i < flows[0]
                                      else "closing_balance")
        # BRSA's category lines are components of their parent amount, not extra
        # flows. Trace only a bounded, known category block, and only
        # after all three column sums tie to its parent; retain the cells verbatim.
        for parent in candidates:
            if keys[parent] is None or not start <= parent <= end:
                continue
            children: list[int] = []
            for child in range(parent + 1, end + 1):
                if not lines[child].strip():
                    continue  # displaced nil fragments retained on their source lines
                tail = _numeric_tail(lines[child])
                label = " ".join(lines[child].split()[:-len(tail)]) if tail else lines[child]
                child_key = _match_row_label(lines[child])
                # Other can be an actual category (ISCTR) or a separate signed
                # movement after an already-complete sale breakdown (GARAN).
                if child_key == "other_movement" and children and _npl_breakdown_ties(
                        lines[parent], [lines[n] for n in children]):
                    break
                if (child_key not in {None, "other_movement"} or len(tail) > 3
                        or _fold(label) not in categories or len(children) >= 4):
                    break
                children.append(child)
            if not children:
                continue
            if _npl_breakdown_ties(lines[parent], [lines[child] for child in children]):
                context.update({child + 1: keys[parent] for child in children})
        for i in candidates:
            tail = _numeric_tail(lines[i])
            label = _fold(" ".join(lines[i].split()[:-len(tail)]) if tail else lines[i])
            label = re.sub(r"(?:\s+[a-z])+$", "", label)  # TSKB "Credit Cards ı"
            if (keys[i] is None and i + 1 not in context
                    and all(re.fullmatch(r"[-–—]+", t) for t in tail)
                    and (not label or label in categories)):
                # A nil row left with nothing to trace: ALBRK 2026Q3 prints
                # three dashes with no label before the closing balance, and
                # HSBC 2026Q1 leaves the sale's own V cell blank ("Satılan (-)
                # - -"), stranding its all-nil category rows without a parent.
                rows.discard(i + 1)
    return rows, context


_CURRENCY_HEADER_RX = re.compile(
    r"(?<![\w])(?:TP|TL|TRL|TRY)(?![\w]).*(?<![\w])(?:YP|FC|FX)(?![\w])", re.IGNORECASE)
_ROW_NUMBER_PREFIX_RX = re.compile(r"^\s*(?:\d+(?:\.\d+)*\.?|[a-zA-Z]\)|[IVX]+\.)\s+")


def _currency_sector_rows(page_text: str, lines: list[str]) -> set[int]:
    """Line orders of a cash-loan sector table split by currency, else empty.

    The lane's anchors match almost every notes page ("TL" rides in every
    preamble, "kredi" and "sektör" in most prose), and with no row stored the
    completeness check called segment tables and the OCI statement missed
    currency rows. A currency split is a TL-side and an FC-side column printed
    on one header line, at least three distinct named BRSA sectors carrying
    two to eight cells (the risk profile's 15+ exposure columns are another
    lane), and no non-cash wording (the non-cash concentration note is excluded
    by the lane's definition).
    """
    from .loans_by_sector import _LABEL_RX, _NONCASH_HINTS, _SECTOR_LABELS

    if _NONCASH_HINTS.search(page_text):
        return set()
    if not any(_CURRENCY_HEADER_RX.search(line) for line in lines):
        return set()
    keys = {_fold(label): key for label, key in _SECTOR_LABELS}
    rows: set[int] = set()
    named: set[str] = set()
    for order, line in enumerate(lines, 1):
        match = _LABEL_RX.match(_ROW_NUMBER_PREFIX_RX.sub("", line).strip())
        if match and 2 <= len(_numeric_tail(line)) <= 8:
            rows.add(order)
            key = keys.get(_fold(match["label"]))
            if key not in (None, "other", "total"):
                named.add(key)
    # "Toplam" / "Diğer" head rows of every table; only named sectors make
    # a sector table.
    return rows if len(named) >= 3 else set()


_PROVISION_NOTE_RX = re.compile(
    r"Değer\s+Ayarlamaları\s+ve\s+Kredi\s+Karşılıkları\s+Değişimine"
    r"|(?:information\s+on\s+)?(?:movements?|changes?)\s+in\s+value\s+adjustments"
    r"\s+and\s+(?:loan\s+)?provisions", re.IGNORECASE)


_SECTOR_CAPTION_RX = re.compile(r"sekt[öo]r|sector", re.IGNORECASE)


def _provision_note_rows(lines: list[str]) -> frozenset[int]:
    """Line numbers inside the provision-movement note, up to the next caption
    that names sectors."""
    start = next((order for order, line in enumerate(lines, 1)
                  if _PROVISION_NOTE_RX.search(line)), None)
    if start is None:
        return frozenset()
    rows: set[int] = set()
    for order in range(start + 1, len(lines) + 1):
        line = lines[order - 1]
        if _SECTOR_CAPTION_RX.search(line) and len(_numeric_tail(line)) < 2:
            break
        rows.add(order)
    return frozenset(rows)


def _cash_sector_heading(text: str) -> bool:
    """A cash-loan sector heading on the page; the non-cash concentration note
    ("Information on sectoral risk concentration of non-cash loans") is a
    different table, and a heading answered nil prints none."""
    from .loans_by_sector import (_HEADING_PATTERNS, _NONCASH_HINTS, _WRONG_TABLE_HINTS,
                                  _is_nil_declared_note)

    if _is_nil_declared_note(text):
        return False
    for line in text.splitlines():
        if (any(rx.search(line) for rx in _HEADING_PATTERNS)
                and not _NONCASH_HINTS.search(line) and not _WRONG_TABLE_HINTS.search(line)):
            return True
    return False


def _names_three_sectors(lines: list[str]) -> bool:
    """Whether a page carries value rows for at least three named BRSA sectors."""
    from .loans_by_sector import _LABEL_RX, _SECTOR_LABELS

    keys = {_fold(label): key for label, key in _SECTOR_LABELS}
    named: set[str] = set()
    for line in lines:
        match = _LABEL_RX.match(_ROW_NUMBER_PREFIX_RX.sub("", line).strip())
        if match and len(_numeric_tail(line)) >= 2:
            key = keys.get(_fold(match["label"]))
            if key not in (None, "other", "total"):
                named.add(key)
    return len(named) >= 3


def _equity_table_page(lines: list[str]) -> bool:
    """Recognize the wide equity matrix, not a TOC or an audit-opinion mention."""
    text = _fold(" ".join(lines))
    columns = (("capital" in text and "reserves" in text)
               or ("sermaye" in text and "yedek" in text))
    wide = sum(len(_numeric_tail(line)) >= 10 for line in lines)
    return columns and wide >= 2


def _credit_quality_context_mappings(lines: list[str]) -> dict[int, str]:
    """Map date-only NPL closing labels through their table context.

    ALNTF prints ``30 Haziran 2026`` instead of ``Dönem Sonu Bakiyesi``.
    Matching a date alone would also mark page headings and opening balances;
    the same III/IV/V header and following provision anchor used by the reader
    distinguish the actual closing row. Keep the exact three source cells.
    """
    from .credit_quality import (
        _NPL_DATE_BALANCE_ROW,
        _NPL_HEADER_LINE,
        _NPL_PROVISION_ROW,
        _is_fc_only_block,
    )

    headers = [i for i, line in enumerate(lines)
               if _NPL_HEADER_LINE.match(line.strip())]
    if not headers:
        return {}
    out: dict[int, str] = {}
    for i, line in enumerate(lines[:-1]):
        date = _NPL_DATE_BALANCE_ROW.match(line)
        provision = _NPL_PROVISION_ROW.match(lines[i + 1])
        if (date is None or provision is None
                or not any(header < i for header in headers)
                or _is_fc_only_block(lines, headers, i)):
            continue
        if (len(_VALUE_RX.findall(line[date.end():])) == 3
                and len(_VALUE_RX.findall(lines[i + 1][provision.end():])) == 3):
            out[i + 1] = "ending_balance"
    return out


def _capture_lane(
    doc: object,
    texts: list[str],
    lane: str,
    pages: tuple[int, ...],
    report: object | None,
    dynamic_mappings: Iterable[tuple[str, str]] = (),
) -> LaneCapture:
    from .loans_by_sector import _sector_disclosure_lines

    cfg = _CONFIG[lane]
    captured: list[CapturedLine] = []
    retained_tokens = {page: _word_token_lines(doc[page - 1]) for page in pages}
    retained_lines = {page: [" ".join(t for _, _, t in row).strip() for row in tokens]
                      for page, tokens in retained_tokens.items()}
    sector_lines = (_sector_disclosure_lines(retained_lines)
                    if lane == "loans_by_sector" else None)
    # GARAN / TSKB 2026Q3 interim reports print no sector table ("not prepared
    # in compliance with Article 25"); the broad sector+stage anchor then lands
    # on loan-type, off-balance and interest tables and flags their rows as
    # missed sector cells. Only after a full extraction found no sector row, no
    # selected page carries a sector-table heading, and no line anywhere in the
    # selection names three BRSA sectors, is there no sector table to capture.
    # A capture-only run (report=None) keeps the conservative classification.
    no_sector_table = False
    if lane == "loans_by_sector" and report is not None and sector_lines is None:
        no_sector_table = (not _report_pages(report, lane)
                           and not any(_cash_sector_heading(texts[page - 1])
                                       for page in pages if 1 <= page <= len(texts))
                           and not any(_names_three_sectors(lines)
                                       for lines in retained_lines.values()))
    currency_rows = ({page: _currency_sector_rows(texts[page - 1], retained_lines[page])
                      for page in pages} if lane == "loans_currency" else None)
    npl_notes = []
    npl_disclosure, npl_periods = None, None
    if lane == 'npl_movement':
        from .npl_disclosure import MovementPeriods, disclosure_lines, row_note_links, star_notes

        npl_notes = star_notes(retained_lines)
        # Periods are read inside the bounded disclosure only, across its pages,
        # exactly as npl_source_validation.check_source_cells reads them.
        npl_disclosure = disclosure_lines(retained_lines)
        npl_periods = MovementPeriods()
    for page_number in pages:
        page_lines = retained_lines[page_number]
        context_mappings = (_credit_quality_context_mappings(page_lines)
                            if lane == "credit_quality" else {})
        npl_rows: set[int] = set()
        npl_corrected, nil_fragments = [], {}
        if lane == "npl_movement":
            from .npl_disclosure import recover_nil_fragments

            npl_corrected, nil_fragments = recover_nil_fragments(
                retained_tokens[page_number], fill_blanks=True)
            npl_rows, context_mappings = _npl_table_rows([
                " ".join(t for _, _, t in row) for row in npl_corrected])
        equity_page = lane != "equity_change" or _equity_table_page(page_lines)
        # SKBNK 2022Q4 prints the provision-movement note ("Değer Ayarlamaları ve
        # Kredi Karşılıkları Değişimine İlişkin Bilgiler": 3.Aşama Karşılık …)
        # straight under the sector table. Its rows are not sector rows.
        # The note ends at the next sector caption (ATBANK prints "Sektörlere
        # göre nakdi kredi dağılımı" right after it on the same page).
        provision_rows = (_provision_note_rows(page_lines)
                          if lane == "loans_by_sector" else frozenset())
        for order, text in enumerate(page_lines, 1):
            clean = _SPACE_RX.sub(" ", text).strip()
            table_text = (" ".join(t for _, _, t in npl_corrected[order - 1])
                          if lane == "npl_movement" else clean)
            value_tokens = tuple(_VALUE_RX.findall(clean))
            has_numeric_token = any(
                any(char.isdigit() for char in token) for token in value_tokens)
            label = _fold(_VALUE_RX.sub(" ", clean))
            has_letters = any(c.isalpha() for c in clean)
            is_data = bool(
                (has_numeric_token or (lane == "loans_by_sector"
                                       and len(_numeric_tail(clean)) >= cfg.min_value_tokens))
                and len(value_tokens) >= cfg.min_value_tokens
                and ((has_letters and len(label.replace(" ", "")) >= 3)
                     or (lane == "npl_movement" and order in context_mappings))
                and len(clean) <= 320
            )
            if lane in NEAR_FULL_LANES:
                is_data = (is_data
                           and len(_numeric_tail(clean)) >= cfg.min_value_tokens
                           and equity_page
                           and (lane != "npl_movement" or order in npl_rows))
            npl_period = None
            if lane == "npl_movement":
                is_data = order in npl_rows and len(_numeric_tail(table_text)) >= cfg.min_value_tokens
                if npl_disclosure is not None and (page_number, order) in npl_disclosure:
                    if is_data:
                        from .npl_disclosure import row_text

                        following = (_SPACE_RX.sub(" ", page_lines[order]).strip()
                                     if order < len(page_lines) else None)
                        npl_period = npl_periods.row(row_text(clean, following))
                    else:
                        npl_periods.caption(clean)
            if currency_rows is not None and order not in currency_rows[page_number]:
                is_data = False
            if lane == "loans_by_sector":
                if sector_lines is not None and (page_number, order) not in sector_lines:
                    is_data = False
                if no_sector_table or order in provision_rows:
                    is_data = False
                tail = _numeric_tail(clean)
                # A policy-page depreciation range (ING: %13 - %33) is two
                # percentages joined by a dash, not three loan amount cells.
                # Preserve the source line and all genuine/unknown money rows.
                if (len(tail) == 3 and "%" in tail[0] and "%" in tail[2]
                        and re.fullmatch(r"[-–—]+", tail[1])):
                    is_data = False
            mapped = _mapped_key(
                table_text, report, lane, dynamic_mappings) if is_data else None
            if is_data and mapped is None and lane == "equity_change":
                # Labels wrap above their cells ("III. Adjusted Balances ..." /
                # "Of Period (I+II) 1 2 ..."). Use only contiguous non-value lines.
                prefix: list[str] = []
                for previous in reversed(page_lines[max(0, order - 4):order - 1]):
                    if len(_numeric_tail(previous)) >= cfg.min_value_tokens:
                        break
                    prefix.insert(0, previous)
                if prefix:
                    mapped = _mapped_key(" ".join([*prefix, clean]), report,
                                         lane, dynamic_mappings)
                # YKBNK prints row X over two numeric baselines: the explicit
                # marker and first cells above, then ``equity`` and the remaining
                # cells. Both lines are one source row; only inherit the explicit
                # immediately preceding marker, never an inferred label match.
                if (mapped is None and _fold(clean).startswith("equity ")
                        and order >= 2
                        and re.match(r"^\s*X\.?\s+", page_lines[order - 2])):
                    mapped = "X."
            if is_data and (mapped is None or (mapped == "other_movement" and order in context_mappings)):
                mapped = context_mappings.get(order)
            cell_sources = None
            if lane == "npl_movement" and is_data and npl_period is not None:
                from .extractor import parse_amount

                row = npl_corrected[order - 1]
                cells = []
                for c, (x0, x1, token) in enumerate(row[-3:]):
                    refs = nil_fragments.get(order - 1)
                    blank = bool(refs) and refs[c] == []
                    cells.append({"group_code": ("III", "IV", "V")[c], "text": token,
                                  "state": ("blank" if blank else
                                            "dash" if re.fullmatch(r"[-–—]+", token) else
                                            "zero" if parse_amount(token) == 0 else "number"),
                                  "fragments": refs[c] if refs else [{
                                      "line_order": order, "token_order": len(row) - 3 + c,
                                      "text": token, "x0": x0, "x1": x1}]})
                key = npl_periods.key  # the label key the source check derives
                if key == "other_movement" and mapped != key:
                    key = None  # reconciled category, not an independent flow
                cell_sources = json.dumps({"period_type": npl_period, "row_key": key,
                                           "parent_key": mapped if key is None else None,
                                           "cells": cells,
                                           "note_links": row_note_links(table_text, npl_period, key, npl_notes)},
                                          ensure_ascii=False, separators=(",", ":"))
            captured.append(CapturedLine(
                source_page=page_number,
                line_order=order,
                line_text=clean,
                numeric_tokens=value_tokens,
                is_data_row=is_data,
                mapped_key=mapped,
                line_hash=_digest((clean,)),
                shape_hash=_digest((_shape(clean),)),
                cell_sources_json=cell_sources,
            ))

    if not pages:
        status = "not_found"
    elif not captured or not any(
            any(any(char.isdigit() for char in token)
                for token in line.numeric_tokens)
            for line in captured):
        status = "unreadable"
    else:
        status = "captured"
    page_parts = [f"page:{page}" for page in pages]
    return LaneCapture(
        statement_type=lane,
        capture_scope="near_full" if lane in NEAR_FULL_LANES else "selected_summary",
        source_pages=pages,
        lines=tuple(captured),
        content_hash=_digest(page_parts + [line.line_hash for line in captured]),
        shape_hash=_digest(page_parts + [line.shape_hash for line in captured]),
        mapping_hash=_digest(
            f"{line.source_page}:{line.line_order}:{int(line.is_data_row)}:{line.mapped_key or ''}"
            + (f":{line.cell_sources_json}" if line.cell_sources_json is not None else "")
            for line in captured
        ),
        capture_status=status,
    )


def capture_pdf(
    pdf_path: str | Path,
    *,
    report: object | None = None,
    lanes: Iterable[str] | None = None,
    page_hints: dict[str, set[int]] | None = None,
    mapping_labels: dict[str, list[tuple[str, str]]] | None = None,
) -> dict[str, LaneCapture]:
    """Capture source lines for ``lanes`` from one local PDF.

    ``page_hints`` normally comes from already-stored ``source_page`` columns;
    independent anchors are always scanned as a second signal so a parser that
    missed the disclosure cannot also hide it from completeness capture.
    """
    import fitz

    selected = tuple(dict.fromkeys(lanes or TARGET_LANES))
    unknown = set(selected) - set(TARGET_LANES)
    if unknown:
        raise ValueError(f"unsupported source-capture lane(s): {sorted(unknown)}")
    doc = fitz.open(str(pdf_path))
    try:
        texts = [doc[i].get_text("text") for i in range(len(doc))]
        out: dict[str, LaneCapture] = {}
        for lane in selected:
            hints = set((page_hints or {}).get(lane, set()))
            hints.update(_report_pages(report, lane))
            pages = _selected_pages(lane, texts, hints)
            out[lane] = _capture_lane(
                doc, texts, lane, pages, report,
                (mapping_labels or {}).get(lane, ()),
            )
        return out
    finally:
        doc.close()


def _has_table(conn: sqlite3.Connection, table: str) -> bool:
    return conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)
    ).fetchone() is not None


def stored_page_hints(
    conn: sqlite3.Connection,
    bank_ticker: str,
    period: str,
    kind: str,
    lanes: Iterable[str] | None = None,
) -> dict[str, set[int]]:
    out: dict[str, set[int]] = {}
    for lane in lanes or TARGET_LANES:
        table = _TABLE_BY_LANE[lane]
        if not _has_table(conn, table):
            out[lane] = set()
            continue
        out[lane] = {
            int(row[0]) for row in conn.execute(
                f"SELECT DISTINCT source_page FROM {table} "
                "WHERE bank_ticker=? AND period=? AND kind=? AND source_page IS NOT NULL",
                (bank_ticker, period, kind),
            )
            if row[0] and int(row[0]) > 0
        }
    return out


def stored_mapping_labels(
    conn: sqlite3.Connection,
    bank_ticker: str,
    period: str,
    kind: str,
    lanes: Iterable[str] | None = None,
) -> dict[str, list[tuple[str, str]]]:
    """Labels needed to classify near-full rows during a PDF-only backfill."""
    selected = set(lanes or TARGET_LANES)
    out: dict[str, list[tuple[str, str]]] = {lane: [] for lane in selected}
    if "equity_change" in selected and _has_table(conn, _TABLE_BY_LANE["equity_change"]):
        for hierarchy, name in conn.execute(
            "SELECT DISTINCT hierarchy,item_name FROM bank_audit_equity_change "
            "WHERE bank_ticker=? AND period=? AND kind=?",
            (bank_ticker, period, kind),
        ):
            label = _fold(_VALUE_RX.sub(" ", name or ""))
            if len(label.replace(" ", "")) >= 4:
                out["equity_change"].append((str(hierarchy or ""), label))
    if "loans_by_sector" in selected and _has_table(
            conn, _TABLE_BY_LANE["loans_by_sector"]):
        for sector, raw_label in conn.execute(
            "SELECT DISTINCT sector,raw_label FROM bank_audit_loans_by_sector "
            "WHERE bank_ticker=? AND period=? AND kind=?",
            (bank_ticker, period, kind),
        ):
            label = _fold(_VALUE_RX.sub(" ", raw_label or ""))
            if len(label.replace(" ", "")) >= 4:
                out["loans_by_sector"].append((str(sector or ""), label))
    return out


def normalized_row_count(
    conn: sqlite3.Connection,
    bank_ticker: str,
    period: str,
    kind: str,
    lane: str,
) -> int:
    table = _TABLE_BY_LANE[lane]
    if not _has_table(conn, table):
        return 0
    return int(conn.execute(
        f"SELECT COUNT(*) FROM {table} WHERE bank_ticker=? AND period=? AND kind=?",
        (bank_ticker, period, kind),
    ).fetchone()[0])


_MANIFEST_COLUMNS = (
    "capture_scope", "source_pages_json", "source_page_count",
    "source_line_count", "source_numeric_line_count", "source_data_row_count",
    "mapped_data_row_count", "unmapped_data_row_count", "normalized_row_count",
    "content_hash", "shape_hash", "mapping_hash", "capture_status",
)


def load_manifest(
    conn: sqlite3.Connection,
    bank_ticker: str,
    period: str,
    kind: str,
    lane: str,
) -> dict | None:
    if not _has_table(conn, "bank_audit_capture_manifest"):
        return None
    row = conn.execute(
        "SELECT " + ",".join(_MANIFEST_COLUMNS) +
        " FROM bank_audit_capture_manifest "
        "WHERE bank_ticker=? AND period=? AND kind=? AND statement_type=?",
        (bank_ticker, period, kind, lane),
    ).fetchone()
    return dict(zip(_MANIFEST_COLUMNS, row)) if row else None


def _source_rows(capture: LaneCapture) -> list[tuple]:
    return [
        (
            line.source_page, line.line_order, line.line_text,
            json.dumps(line.numeric_tokens, ensure_ascii=False, separators=(",", ":")),
            len(line.numeric_tokens), int(line.is_data_row), line.mapped_key,
            line.line_hash, line.shape_hash, line.cell_sources_json,
        )
        for line in capture.lines
    ]


def _upsert_source_lines(
    conn: sqlite3.Connection,
    bank_ticker: str,
    period: str,
    kind: str,
    capture: LaneCapture,
) -> bool:
    desired = _source_rows(capture)
    current = conn.execute(
        "SELECT source_page,line_order,line_text,numeric_tokens_json,"
        "numeric_token_count,is_data_row,mapped_key,line_hash,shape_hash,cell_sources_json "
        "FROM bank_audit_source_lines WHERE bank_ticker=? AND period=? AND kind=? "
        "AND statement_type=? ORDER BY source_page,line_order",
        (bank_ticker, period, kind, capture.statement_type),
    ).fetchall()
    if current == desired:
        return False
    conn.execute(
        "DELETE FROM bank_audit_source_lines WHERE bank_ticker=? AND period=? "
        "AND kind=? AND statement_type=?",
        (bank_ticker, period, kind, capture.statement_type),
    )
    if desired:
        conn.executemany(
            "INSERT INTO bank_audit_source_lines "
            "(bank_ticker,period,kind,statement_type,source_page,line_order,line_text,"
            "numeric_tokens_json,numeric_token_count,is_data_row,mapped_key,line_hash,shape_hash,cell_sources_json) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            [
                (bank_ticker, period, kind, capture.statement_type, *row)
                for row in desired
            ],
        )
    return True


def _manifest_values(capture: LaneCapture, normalized_count: int) -> tuple:
    data_rows = capture.data_rows
    mapped = sum(line.mapped_key is not None for line in data_rows)
    return (
        capture.capture_scope,
        json.dumps(capture.source_pages, separators=(",", ":")),
        len(capture.source_pages),
        len(capture.lines),
        capture.source_numeric_line_count,
        len(data_rows),
        mapped,
        len(data_rows) - mapped,
        normalized_count,
        capture.content_hash,
        capture.shape_hash,
        capture.mapping_hash,
        capture.capture_status,
    )


def _upsert_manifest(
    conn: sqlite3.Connection,
    bank_ticker: str,
    period: str,
    kind: str,
    capture: LaneCapture,
    normalized_count: int,
) -> bool:
    desired = _manifest_values(capture, normalized_count)
    current = conn.execute(
        "SELECT " + ",".join(_MANIFEST_COLUMNS) +
        " FROM bank_audit_capture_manifest WHERE bank_ticker=? AND period=? "
        "AND kind=? AND statement_type=?",
        (bank_ticker, period, kind, capture.statement_type),
    ).fetchone()
    if current == desired:
        return False
    columns = ",".join(_MANIFEST_COLUMNS)
    placeholders = ",".join("?" for _ in _MANIFEST_COLUMNS)
    updates = ",".join(f"{column}=excluded.{column}" for column in _MANIFEST_COLUMNS)
    conn.execute(
        "INSERT INTO bank_audit_capture_manifest "
        f"(bank_ticker,period,kind,statement_type,{columns}) "
        f"VALUES (?,?,?,?,{placeholders}) "
        "ON CONFLICT(bank_ticker,period,kind,statement_type) DO UPDATE SET "
        f"{updates},extracted_at=CURRENT_TIMESTAMP",
        (bank_ticker, period, kind, capture.statement_type, *desired),
    )
    return True


def upsert_lane_capture(
    conn: sqlite3.Connection,
    bank_ticker: str,
    period: str,
    kind: str,
    capture: LaneCapture,
    *,
    normalized_count: int | None = None,
) -> tuple[bool, bool]:
    """Persist one prepared capture, returning ``(source_changed, manifest_changed)``."""
    row_count = (
        normalized_row_count(
            conn, bank_ticker, period, kind, capture.statement_type)
        if normalized_count is None else normalized_count
    )
    source_changed = _upsert_source_lines(
        conn, bank_ticker, period, kind, capture)
    manifest_changed = _upsert_manifest(
        conn, bank_ticker, period, kind, capture, row_count)
    return source_changed, manifest_changed


def capture_and_upsert(
    conn: sqlite3.Connection,
    bank_ticker: str,
    period: str,
    kind: str,
    pdf_path: str | Path,
    *,
    report: object | None = None,
    lanes: Iterable[str] | None = None,
) -> CaptureWriteResult:
    """Capture and persist one PDF without committing the caller's transaction.

    A genuinely absent disclosure (no normalized rows, no independent anchor,
    and no prior manifest) remains absent rather than manufacturing a failing
    manifest.  If rows exist or a source table is independently detected, a
    manifest is mandatory and its validator becomes active for that partition.
    """
    selected = tuple(dict.fromkeys(lanes or TARGET_LANES))
    hints = stored_page_hints(conn, bank_ticker, period, kind, selected)
    mappings = stored_mapping_labels(conn, bank_ticker, period, kind, selected)
    captures = capture_pdf(
        pdf_path, report=report, lanes=selected, page_hints=hints,
        mapping_labels=mappings,
    )
    result = CaptureWriteResult()
    for lane, capture in captures.items():
        row_count = normalized_row_count(conn, bank_ticker, period, kind, lane)
        existing = load_manifest(conn, bank_ticker, period, kind, lane)
        if not capture.source_pages and row_count == 0 and existing is None:
            continue
        source_changed, manifest_changed = upsert_lane_capture(
            conn, bank_ticker, period, kind, capture,
            normalized_count=row_count,
        )
        if source_changed:
            result.source_changed_lanes.add(lane)
        if manifest_changed:
            result.manifest_changed_lanes.add(lane)
    return result
