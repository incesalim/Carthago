"""Sector-level loan exposure extractor — Stage 2 / Stage 3 / ECL by sector.

Every BRSA audit report includes a table titled along the lines of
"Information by major sectors and type of counterparties" (EN) or
"Önemli Sektörlere veya Karşı Taraf Türüne Göre Muhtelif Bilgiler" (TR).
Three numeric columns per row:
  - Stage 2 — loans with significant increase in credit risk
  - Stage 3 — defaulted / impaired loans (the NPL gross amount per sector)
  - ECL    — expected credit loss provisions for the row

Sector taxonomy is universal across all 31 banks (BRSA-mandated):
  Agriculture
    Farming and Stockbreeding / Forestry / Fishery
  Manufacturing
    Mining and Quarrying / Production / Electricity, Gas and Water
  Construction
  Services
    Wholesale and Retail Trade / Accommodation and Dining /
    Transportation and Telecommunication / Financial Institutions /
    Real Estate and Rental Services / Professional Services /
    Educational Services / Health and Social Services
  Other
  Total

Output rows are tagged with `period_type='current'` for the current
period and `period_type='prior'` for the comparative when the bank
publishes both (most do, on adjacent pages or in stacked tables).
"""
from __future__ import annotations

import re
import sqlite3
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path


from .units import UnitContext
from .extractor import _HAS_FITZ, _fitz_page_count, _fitz_page_text, parse_amount


# ---------------------------------------------------------------------------
# Sector taxonomy
# ---------------------------------------------------------------------------
# Map every observed row label (TR + EN, with minor variants) to a canonical
# English sector key. The canonical form is what gets stored in the DB so
# downstream queries don't have to deal with bilingual / capitalisation
# variants. Keys are matched as substrings, longest-first, on lowercased
# input.
_SECTOR_LABELS: list[tuple[str, str]] = [
    # --- Agriculture group -------------------------------------------------
    ("farming and stockbreeding", "agri_farming"),
    ("farming and raising livestock", "agri_farming"),  # YKBNK wording
    ("çiftçilik ve hayvancılık", "agri_farming"),
    ("forestry", "agri_forestry"),
    ("ormancılık", "agri_forestry"),
    ("fishery", "agri_fishery"),
    ("fishing", "agri_fishery"),                         # YKBNK wording
    ("balıkçılık", "agri_fishery"),
    ("agricultural", "agri_total"),                      # YKBNK wording ("Agricultural")
    ("agriculture", "agri_total"),
    ("tarım", "agri_total"),
    # --- Manufacturing group ----------------------------------------------
    ("mining and quarrying", "mfg_mining"),
    ("mining", "mfg_mining"),                          # ISCTR prints the bare word
    ("madencilik ve taşocakçılığı", "mfg_mining"),
    ("madencilik", "mfg_mining"),
    ("production", "mfg_production"),
    ("manufacturing industry", "mfg_production"),  # QNBFB: the İmalat sub, NOT the group total (which is "Manufacturing")
    ("imalat sanayi", "mfg_production"),
    ("i̇malat sanayi", "mfg_production"),
    ("electricity, gas and water", "mfg_utilities"),
    ("electricity, gas, and water", "mfg_utilities"),  # ISCTR Oxford comma
    ("electricity, gas, water", "mfg_utilities"),
    ("elektrik, gaz, su", "mfg_utilities"),
    ("elektrik. gaz. su", "mfg_utilities"),
    # The Turkish "Sanayi" sometimes appears as a group header (sum-row);
    # we still capture it under a distinct key so it's separable.
    ("manufacturing", "mfg_total"),
    ("industry", "mfg_total"),  # ISCTR's sector-2 parent is "Industry", not "Manufacturing"
    ("sanayi", "mfg_total"),
    # --- Construction (no sub) --------------------------------------------
    ("construction", "construction"),
    ("inşaat", "construction"),
    ("i̇nşaat", "construction"),
    # --- Services group ----------------------------------------------------
    ("wholesale and retail trade", "svc_trade"),
    ("toptan ve perakende ticaret", "svc_trade"),
    ("accommodation and dining", "svc_hospitality"),
    ("hotel, food and beverage services", "svc_hospitality"),  # YKBNK wording
    ("hotel and restaurant services", "svc_hospitality"),
    ("otel ve lokanta hizmetleri", "svc_hospitality"),
    ("transportation and telecommunication", "svc_transport"),
    ("transportation and telecom", "svc_transport"),
    ("ulaştırma ve haberleşme", "svc_transport"),
    ("financial institutions", "svc_financial"),
    ("mali kuruluşlar", "svc_financial"),
    ("real estate and rental services", "svc_realestate"),
    ("real estate and rental", "svc_realestate"),
    ("real estate and renting", "svc_realestate"),  # YKBNK wording ("renting")
    ("gayrimenkul ve kira", "svc_realestate"),
    ("gayrimenkul ve kira. hizm.", "svc_realestate"),
    ("professional services", "svc_professional"),
    ("independent business services", "svc_professional"),  # QNBFB wording
    ("self-employment services", "svc_professional"),  # ISCTR wording
    ("serbest meslek hizmetleri", "svc_professional"),
    ("educational services", "svc_education"),
    ("education services", "svc_education"),  # YKBNK wording ("Education" not "Educational")
    ("eğitim hizmetleri", "svc_education"),
    ("health and social services", "svc_health"),
    ("sağlık ve sosyal hizmetler", "svc_health"),
    ("services", "svc_total"),
    ("hizmetler", "svc_total"),
    # --- Other / Total ----------------------------------------------------
    ("others", "other"),
    ("other", "other"),
    ("diğer", "other"),
    ("total", "total"),
    ("toplam", "total"),
]
# Compile a longest-first regex that captures whichever known label appears
# at the start of a (stripped) row. Using a single alternation keeps the
# scan cheap.
_SECTOR_LABELS_SORTED = sorted(_SECTOR_LABELS, key=lambda kv: -len(kv[0]))
_LABEL_TO_KEY = dict(_SECTOR_LABELS_SORTED)
_LABEL_RX = re.compile(
    r"^(?P<label>(?:"
    + "|".join(re.escape(lbl) for lbl, _ in _SECTOR_LABELS_SORTED)
    + r"))(?P<rest>\s+.+)?$",
    re.IGNORECASE,
)

# ---------------------------------------------------------------------------
# Heading detector
# ---------------------------------------------------------------------------
# Match the heading that introduces the cash-loan sector table. We avoid
# matching the non-cash variants (which we'd want to extract separately
# later) and the deposit-side breakdowns.
_HEADING_PATTERNS = [
    re.compile(
        # YKBNK titles the cash-loan table "Information according to sectors and
        # counterparties" — "according to" is folded in below so the broad
        # "Information …" alt covers it WITHOUT also matching the risk-profile
        # table "2.8. Risk profile according to sectors and counterparties" (no
        # "Information" prefix) or the equity-investment one (excluded separately).
        r"(?:Information\s+(?:by|on|according\s+to)\s+(?:major\s+)?sectors?|"
        r"major\s+sectors?\s+(?:or|and)\s+type\s+of\s+counterparties?|"
        # ISCTR/SKBNK: "Information According to (Type of) Counterparty of/and
        # (Major) Sectors" — counterparty between "according to" and "sectors".
        r"Information\s+according\s+to\s+(?:type\s+of\s+)?counterpart\w*\s+(?:of|and)\s+(?:major\s+)?sectors?|"
        # ISCTR/EMLAK/ALBRK header variant "(Significant/Major) Sectors / Counterparty"
        # — ALBRK prints it bare ("Sectors / Counterparties"), prefix optional.
        r"(?:significant\s+|major\s+)?sectors?\s*/\s*counter|"
        r"sectoral\s+concentration\s+of\s+(?:cash\s+)?loans?|"
        # "Önemli Sektörler" (EMLAK "…Sektörler/Karşı Taraflar") + "…Sektörlere".
        r"Önemli\s+Sektörler|"
        r"sektörlere?\s+göre\s+kırılım)",
        re.IGNORECASE,
    ),
]
# Pages we *don't* want — non-cash loan sector tables. The non-cash version
# uses TL/FC columns and percentages; we recognise it by '(%)' headers.
_NONCASH_HINTS = re.compile(
    r"(non[\s-]?cash|gayri\s*nakdi|sectoral\s+risk\s+concentration\s+of\s+non[\s-]?cash)",
    re.IGNORECASE,
)
# WRONG table: "Information on sectors and the carrying amounts of (consolidated)
# investments" is the equity-participations-by-sector footnote, NOT loans — it
# matches the broad "Information on sectors" alt above and (e.g. for YKBNK, where
# the real loans table reads "according to sectors and counterparties") gets
# grabbed instead. Exclude any page whose sector heading is about carrying
# amounts of investments.
#
# WRONG table #2: the BRSA-standard "Risk Profile by Sectors or Counterparties"
# (TR "Sektörlere veya Karşı Taraflara Göre Risk Profili") is the credit-RISK-CLASS
# exposure breakdown — a 14-column matrix of receivable categories (Central
# Governments, Banks, Corporate, Retail …) ending in TL / FC / Total columns, NOT
# the loans-by-stage table. For English ISCTR reports its bare label line
# "Sectors/Counterparty (*)" matches the slash-form heading alt above and gets
# grabbed *instead* of the genuine "Miscellaneous Information According to Type of
# Counterparty of Major Sectors" table (which has the Stage 2 / Stage 3 / ECL
# columns) — the text parser then stores the trailing TL/FC/Total numbers as
# stages → Σ sectors ≈ 2× total → footing fails. This exposure table never carries
# Stage 2/3 columns, so excluding any page that titles itself "Risk Profile … by
# sectors" is safe and never drops a real loans-by-stage page.
_WRONG_TABLE_HINTS = re.compile(
    r"carrying\s+amounts?\s+of\s+(?:(?:un)?consolidated\s+)?investments|"
    r"risk\s+profile\s+(?:by|according\s+to|of)\b[^\n]{0,40}?\bsector|"
    r"sektörlere?\s+veya\s+karşı\s+tara[^\n]{0,30}?\brisk\s+profili",
    re.IGNORECASE)

# LEGACY (pre-IFRS-9) sector table: a handful of banks (e.g. ALNTF) still print the
# old BRSA "Önemli Sektörlere … Muhtelif Bilgiler" schema whose loan columns are
#   Değer Kaybına Uğramış | Tahsili Gecikmiş | Değer Ayarlamaları | Karşılıklar
# (Impaired / Past-due / Value-adjustments / Provisions) — there is NO
# "İkinci Aşama" (Stage 2) / "Üçüncü Aşama" (Stage 3) column at all, so the bank
# does NOT disclose Stage-2/Stage-3 by sector. The trailing-3-numbers text parser
# happily maps those legacy columns onto stage2/stage3 and leaks the leading row
# index (1, 1.1, 2 …) into stage3 → fabricated data that can never foot. We detect
# this header and SKIP the page so no fabricated stage values are stored (the cell
# is then genuinely "not disclosed" in the form this lane tracks). Guarded to fire
# only when the past-due header is present AND no IFRS-9 stage header/column exists,
# so it never drops a real Stage-2/Stage-3 table.
# "Tahsili Gecikmiş" (past-due) column header — the y-bucketed reconstruction can
# split it across wrapped header rows ("… Tahsili Değer" / "… Gecikmiş Ayarlamaları"),
# so match the two words independently within the sector header band rather than
# requiring adjacency.
_PASTDUE_TAHSILI = re.compile(r"\btahsili\b", re.IGNORECASE)
_PASTDUE_GECIKMIS = re.compile(r"gecikmiş", re.IGNORECASE)
_IFRS9_STAGE_HDR = re.compile(
    r"i̇?kinci\s+aşama|üçüncü\s+aşama|second\s+stage|third\s+stage|stage\s*[23]\b",
    re.IGNORECASE)


_SECTOR_HDR_RX = re.compile(
    r"önemli\s+sektörler\s*/\s*karşı|sektörler\s*/\s*karşı\s+taraflar", re.IGNORECASE)


def _sector_table_slice(text: str) -> str:
    """Just the sector-table region — the column-header band around
    "Önemli Sektörler / Karşı Taraflar" through its closing TOPLAM/Toplam. Keeps the
    IFRS-9-vs-legacy header test off the UNRELATED provision-movement table that
    follows on the same page (it carries "Üçüncü/İkinci Aşama Karşılıkları" rows that
    would otherwise mask the legacy sector schema). The y-bucketed reconstruction can
    wrap the multi-word column headers ("Değer Kaybına / Tahsili / Değer") onto the
    line ABOVE the "Önemli Sektörler" label, so include a small lead-in window."""
    m = _SECTOR_HDR_RX.search(text)
    if not m:
        return text
    start = m.start()
    lead = text.rfind("\n", 0, m.start())
    for _ in range(3):  # back up to ~3 wrapped header lines above the label
        if lead < 0:
            break
        prev = text.rfind("\n", 0, lead)
        # stop if we hit a line with digits (a data row, not a header word)
        if re.search(r"\d", text[prev + 1: lead]):
            break
        start = prev + 1  # include this header-word line
        lead = prev
    seg = text[start:]
    tm = re.search(r"\btoplam\b", seg, re.IGNORECASE)
    return seg[: tm.end()] if tm else seg


def _is_legacy_pastdue_table(text: str, lines=None) -> bool:
    """True when the page's sector table is the legacy past-due schema (no IFRS-9
    stage columns). Decided on the sector-table region only: it carries the
    "Tahsili Gecikmiş" past-due column header AND no Stage-2/Stage-3 header — so the
    bank does not disclose stages by sector. (The page-wide x-anchor test is NOT
    used here: a provision-movement table later on the page legitimately carries
    "Üçüncü Aşama" rows, which the region slice excludes but x-anchors would not.)"""
    seg = _sector_table_slice(text)
    if not (_PASTDUE_TAHSILI.search(seg) and _PASTDUE_GECIKMIS.search(seg)):
        return False
    return not _IFRS9_STAGE_HDR.search(seg)


@dataclass
class SectorRow:
    sector: str                       # canonical key (e.g. 'mfg_production') or 'unknown'
    stage1_amount: float | None = None
    stage2_amount: float | None = None
    stage3_amount: float | None = None
    ecl_amount: float | None = None
    period_type: str = "current"      # 'current' | 'prior'
    page: int = 0
    raw_label: str = ""               # original label as it appeared, for debug


@dataclass
class LoansBySectorReport:
    pdf_path: str = ""
    rows: list[SectorRow] = field(default_factory=list)


# Three numbers in a row, separated by whitespace, optionally with commas
# inside numbers and an optional leading footnote ref like "(1)". A nil cell is
# one OR MORE dashes ("--" as well as "-", en/em variants) — accept a run, else a
# trailing "--" drops the row (e.g. FIBA's "Balıkçılık -- -- --" got merged with
# the next line and grabbed the wrong sector's numbers → Σ sectors ≠ total → fail).
# Leading group is \d{1,4} not \d{1,3}: a few reports print a missing-separator
# typo like "1466,551" (= 1.466.551) — with \d{1,3} the regex matches only the
# "466,551" suffix and silently drops the leading digit (ICBCT 2025Q4 Hizmetler).
# For well-formed numbers the leading group is still bounded by the next
# separator, so this only ever helps (and reads bare 4-digit numbers correctly).
_NUM_TOKEN = r"(?:\(?\d{1,4}(?:[.,]\d{3})*(?:[.,]\d+)?\)?|[-–—]+)"
_THREE_NUMS_TAIL = re.compile(
    rf"(?P<n1>{_NUM_TOKEN})\s+(?P<n2>{_NUM_TOKEN})\s+(?P<n3>{_NUM_TOKEN})\s*$"
)
_FOUR_NUMS_TAIL = re.compile(
    rf"(?P<s1>{_NUM_TOKEN})\s+(?P<s2>{_NUM_TOKEN})\s+(?P<s3>{_NUM_TOKEN})\s+(?P<ecl>{_NUM_TOKEN})\s*$"
)


def _merge_wrapped_labels(lines: list[str]) -> list[str]:
    """Merge a label split across two lines: "Transportation and\nTelecommunication 1 2 3"
    becomes "Transportation and Telecommunication 1 2 3". Only merges when
    the *next* line has 3 trailing numbers (the table-row pattern) and the
    *current* line has no numbers anywhere — keeps free-text paragraphs out."""
    out: list[str] = []
    i = 0
    while i < len(lines):
        cur = lines[i]
        # Skip empty lines
        if not cur.strip():
            out.append(cur)
            i += 1
            continue
        cur_has_num = bool(re.search(r"\d", cur))
        # Only consider lines that look like label-continuations:
        # short (<=80 chars), no digits at all, no terminating period
        # (avoid swallowing the end of a sentence).
        looks_like_label_head = (
            not cur_has_num
            # An all-nil row ("Balıkçılık -- -- --") has no digits but IS a
            # complete row — don't treat it as a label-head and merge it with the
            # next line (that grabbed the next sector's total → Σ ≠ total → fail).
            and not _THREE_NUMS_TAIL.search(cur.strip())
            and len(cur.strip()) <= 80
            and not cur.strip().endswith((".", ":", ";", "."))
            # A line that is ITSELF a whole taxonomy label is a bare nil row
            # (KLNMA prints "Madencilik ve Taşocakçılığı" and "Diğer" with no
            # numbers), not the head of a wrapped label — merging it with the
            # next row steals that row's amounts under this sector.
            and cur.strip().lower() not in _LABEL_TO_KEY
        )
        if looks_like_label_head and i + 1 < len(lines):
            nxt = lines[i + 1]
            # Next line must end with 3 numbers to qualify as a wrapped row.
            if _THREE_NUMS_TAIL.search(nxt.strip()):
                # ISCTR wraps a label around its numbers: "Transportation and"
                # / "10,197,925 2,262,226 2,426,871" / "Telecommunication".
                # When the numbers line is bare and the line AFTER it is a
                # short digit-free tail-half, assemble head + tail + numbers
                # — but only when that forms a known label, so stray prose
                # never gets welded into a sector.
                if (re.fullmatch(r"[\d\s.,()+\-–—]+", nxt.strip())
                        and i + 2 < len(lines)):
                    tail = lines[i + 2].strip()
                    if (tail and not re.search(r"\d", tail) and len(tail) <= 40
                            and _LABEL_RX.match(cur.strip() + " " + tail)):
                        out.append(f"{cur.strip()} {tail} {nxt.strip()}")
                        i += 3
                        continue
                merged = cur.strip() + " " + nxt.strip()
                out.append(merged)
                i += 2
                continue
        out.append(cur)
        i += 1
    return out


def _xy_lines(pdf_path: str, page_idx_0: int, ytol: float = 3.0
              ) -> list[list[tuple[float, float, str]]]:
    """Page words clustered into rows by y. Each row is a list of (x0, x1, text)
    sorted left-to-right. Adjacent single-digit fragments are merged (fitz
    occasionally splits a leading digit off a number)."""
    if not _HAS_FITZ:
        return []
    import fitz
    try:
        doc = fitz.open(pdf_path)
        words = doc[page_idx_0].get_text("words")
        doc.close()
    except Exception:
        return []
    if not words:
        return []
    buckets: dict[int, list[tuple[float, float, str]]] = defaultdict(list)
    for w in words:
        buckets[int(round(w[1]))].append((w[0], w[2], w[4]))
    keys = sorted(buckets)
    merged: dict[int, list[tuple[float, float, str]]] = {}
    last = None
    for k in keys:
        if last is not None and k - last <= ytol:
            merged[last].extend(buckets[k])
        else:
            merged[k] = list(buckets[k])
            last = k
    out: list[list[tuple[float, float, str]]] = []
    for y in sorted(merged):
        ws = sorted(merged[y], key=lambda t: t[0])
        toks: list[tuple[float, float, str]] = []
        i = 0
        while i < len(ws):
            x0, x1, t = ws[i]
            j = i + 1
            while j < len(ws):
                nx0, nx1, nt = ws[j]
                if re.match(r"^\d{1,2}$", t) and re.match(r"^[\d.,]", nt) and nx0 - x1 < 4:
                    t, x1 = t + nt, nx1
                    j += 1
                else:
                    break
            toks.append((x0, x1, t))
            i = j
        out.append(toks)
    return out


def _stage_col_x(lines: list[list[tuple[float, float, str]]]
                 ) -> tuple[float | None, float | None, float | None, float | None]:
    """Right-edge x of the Stage 1 / Stage 2 / Stage 3 / ECL column headers.

    Stage 2 and Stage 3 are the leftmost loan columns (the ones the narrow
    lane always extracts).  Stage 1 appears left of Stage 2 when a bank
    discloses it (4-column layout).  ECL is the rightmost column, left of any
    provision columns labelled the same.  All four are optional — a 3-column
    table returns (None, s2, s3, None).
    """
    def clean(t: str) -> str:
        return t.lower().strip("().:%–-—* ")
    s1 = s2 = s3 = ecl = None
    # Fallback anchor for a LONE Stage-3 word whose "Aşama"/"Stage" partner wrapped
    # onto a different y-clustered header row (ATBANK prints "Temerrüt (Üçüncü" on one
    # line and "Aşama)" on the next, so "üçüncü" has no adjacent "aşama"). Kept
    # deliberately narrow — only Stage-3, only used when Stage-2 IS already located by
    # the adjacent-pair scan and the lone token sits to the RIGHT of it (Stage-3 is
    # always the right-hand loan column) — so it recovers ATBANK's wrapped header
    # without ever switching a bank whose s2x is genuinely absent (DENIZ/VAKBN/TFKB)
    # from the text parser onto the x-aligner.
    s3_lone = None
    for row in lines:
        for i, (x0, x1, t) in enumerate(row):
            c = clean(t)
            x = x1
            if c in ("stage1", "1.aşama", "1aşama", "birinci asama", "birinci asama"):
                pass
            elif c in ("stage", "aşama") and i + 1 < len(row):
                n = clean(row[i + 1][2])
                if n == "1":
                    x, c = row[i + 1][1], "stage1"
                elif n == "2":
                    x, c = row[i + 1][1], "stage2"
                elif n == "3":
                    x, c = row[i + 1][1], "stage3"
                else:
                    continue
            elif c in ("first", "birinci") and i + 1 < len(row) \
                    and clean(row[i + 1][2]) in ("stage", "aşama"):
                x, c = row[i + 1][1], "stage1"
            elif c in ("second", "ikinci", "i̇kinci") and i + 1 < len(row) \
                    and clean(row[i + 1][2]) in ("stage", "aşama"):
                # EXIM-style "(Second Stage)" / "İkinci Aşama"
                x, c = row[i + 1][1], "stage2"
            elif c in ("third", "üçüncü", "uçuncu") and i + 1 < len(row) \
                    and clean(row[i + 1][2]) in ("stage", "aşama"):
                x, c = row[i + 1][1], "stage3"
            elif c in ("stage3", "3.aşama", "3aşama"):
                c = "stage3"
            elif re.search(r"^(beklenen|expected)", c):
                # ECL / "Beklenen Kredi Zararları" / "Expected Credit Losses"
                # The ECL column is always right of Stage 3; take the leftmost
                # token in the ECL header band to anchor the column.
                if ecl is None or x < ecl:
                    ecl = x
                continue
            else:
                if c in ("third", "üçüncü", "uçuncu", "temerrüt"):
                    # "Temerrüt" (= Default) / "Üçüncü" anchor Stage-3; record the
                    # LEFTMOST as a fallback used only below.
                    if s3_lone is None or x1 < s3_lone:
                        s3_lone = x1
                continue
            if c == "stage1" and (s1 is None or x < s1):
                s1 = x
            elif c == "stage2" and (s2 is None or x < s2):
                s2 = x
            elif c == "stage3" and (s3 is None or x < s3):
                s3 = x
    # Recover a wrapped Stage-3 header only when Stage-2 was located AND the lone
    # Stage-3 token is to its right (the genuine ATBANK wrap), never otherwise.
    if s3 is None and s2 is not None and s3_lone is not None and s3_lone > s2:
        s3 = s3_lone
    return s1, s2, s3, ecl


# Column-header words that can share a baseline with the first sector row:
# SKBNK 2022Q4 reads "Sektörler/Karşı Taraflar (İkinci Aşama) (Üçüncü Aşama)
# Karşılıkları Tarım 57,248 …" because the header cells end on Tarım's line.
_HEADER_PREFIX_RX = re.compile(
    r"^(?:(?:Sektörler\s*/\s*Karşı\s+Taraflar|Sectors?\s*/\s*Counterpart\w*"
    r"|\(\s*(?:Birinci|İkinci|Üçüncü)\s+Aşama\s*\)|\(\s*Stage\s+(?:1|2|3|I{1,3})\s*\)"
    r"|Karşılıkları|Provisions)\s*)+", re.IGNORECASE)


def _strip_header_prefix(label: str) -> str:
    """Drop header words in front of a sector label, only when what follows
    starts with a known sector label."""
    m = _HEADER_PREFIX_RX.match(label)
    if not m or m.end() >= len(label):
        return label
    rest = label[m.end():].lstrip()
    low = rest.lower()
    return rest if any(low.startswith(lbl) for lbl, _ in _SECTOR_LABELS_SORTED) else label


def _extract_section_xy(page_idx: int, lines: list[list[tuple[float, float, str]]]
                        ) -> list[SectorRow] | None:
    """Column-aware extraction: align each row's numbers to the Stage 2 / Stage 3
    header columns by x-position. Robust to banks that add a gross-Loans column
    before the stages or provision/ECL columns after (QNBFB's 5-column layout),
    which the trailing-3-numbers heuristic mis-reads. Returns None (→ caller falls
    back to the text parser) when the stage headers can't be located."""
    s1x, s2x, s3x, ecl_x = _stage_col_x(lines)
    if s2x is None or s3x is None or abs(s2x - s3x) < 8:
        return None
    # A number only fills a column when it sits inside the column band —
    # within half the Stage-2→Stage-3 span of its header's right edge, the
    # same discipline _extract_three_column_disclosure applies. Without the
    # bound, any digit in prose sharing the page with the table ("31 Aralık
    # 2025 Tarihi İtibarıyla", a bare page footer "53") is vacuumed into the
    # nearest column and becomes a fabricated stage amount.
    tol = abs(s3x - s2x) / 2
    rows: list[SectorRow] = []
    period_type = "current"
    seen_current = False
    for row in lines:
        text = " ".join(t for _, _, t in row).strip()
        low = text.lower()
        if re.search(r"\bcurrent\s+period\b|\bcari\s+dönem\b", low):
            period_type, seen_current = "current", True
            continue
        if re.search(r"\bprior\s+period\b|\bönceki\s+dönem\b", low):
            if seen_current:
                period_type = "prior"
            continue
        clean = re.sub(r"^(?:\(\w\)|[\w.]{1,5})[.\)]\s+", "", text)
        clean = re.sub(r"^\(\d+\)\s+", "", clean)
        # VAKIFK/ANADOLU/TFKB number their sector rows "1 Tarım" / "2.2 İmalat"
        # — a bare index with NO trailing dot, which the rules above leave intact.
        clean = re.sub(r"^\d+(?:\.\d+)*\s+", "", clean)
        clean = _strip_header_prefix(clean)
        sector_key = None
        for lbl, key in _SECTOR_LABELS_SORTED:
            if clean.lower().startswith(lbl):
                sector_key = key
                break
        # numbers with their right-edge x (skip the label tokens)
        nums = [(parse_amount(t), x1) for _x0, x1, t in row if re.fullmatch(_NUM_TOKEN, t)]
        nums = [(v, x) for v, x in nums if v is not None]
        if not nums:
            continue
        if sector_key is None:
            sector_key = "unknown"

        def nearest(anchor: float, other: float):
            best, bestd = None, 1e9
            for v, x in nums:
                d = abs(x - anchor)
                if d < bestd and d <= abs(x - other):  # closer to this column than the other
                    best, bestd = v, d
            return best if bestd <= tol else None  # in-band only

        s1v = nearest(s1x, s2x) if s1x is not None else None
        s2v = nearest(s2x, s3x)
        s3v = nearest(s3x, s2x)
        eclv = nearest(ecl_x, s3x) if ecl_x is not None else None
        if s1v is None and s2v is None and s3v is None and eclv is None:
            # No number fell in any column band: prose or a neighbouring
            # table on the same page (KLNMA's "Karşılıklar" provision
            # roll-forward), not a row of this table.
            continue
        if sector_key == "unknown" and (s2v is None or s3v is None):
            # An unmatched label is only a source row when it sits in the
            # table geometry — BOTH lane columns filled in-band. A sentence
            # mentioning "(TFRS 9)" lands a lone 9 in one column; stored as
            # an 'unknown' row it collides on the lane PK and fails
            # loans_sector_unknown_rows. Genuine unmatched sector rows (a
            # label the taxonomy missed) still carry all three columns.
            continue
        rows.append(SectorRow(
            sector=sector_key, stage1_amount=s1v,
            stage2_amount=s2v, stage3_amount=s3v, ecl_amount=eclv,
            period_type=period_type, page=page_idx,
            raw_label=clean[:60],
        ))
    if not any(r.sector not in ("unknown", "total") for r in rows):
        # No known sector row survived: the stage anchors were mis-located
        # (e.g. derived from prose that mentions the stages, so every real
        # number falls outside the band) — a parse of this page would be
        # fabricated. Defer to the text parser.
        return None
    return rows or None


def _extract_section(page_idx: int, text: str,
                     state: dict | None = None) -> list[SectorRow]:
    """Pull every (sector, n1, n2, n3 [, n4]) tuple from this page's text.

    Each sector heading line has the pattern
        <known_sector_label> <stage2> <stage3> <ecl>
    or, when Stage 1 is disclosed:
        <known_sector_label> <stage1> <stage2> <stage3> <ecl>
    occasionally with a leading hierarchy code ("a. Tarım") or a footnote
    ref. We strip those before matching.

    A bank that reports current + prior comparatives often does so by
    repeating the entire table twice on the same page (or on adjacent
    pages) with a "Current Period" / "Prior Period" caption between
    them. We tag rows by whichever caption most-recently preceded them;
    `state` carries that caption position across pages, because a
    comparative on the NEXT page ("Önceki Dönem (31.12.2024)") must not
    restart at 'current' just because the page did.
    """
    if state is None:
        state = {"period_type": "current", "seen_current": False}
    rows: list[SectorRow] = []
    period_type = state["period_type"]
    seen_current_caption = state["seen_current"]
    raw_lines = text.splitlines()
    merged_lines = _merge_wrapped_labels(raw_lines)
    # Detect Stage 1 presence: a header line mentioning Stage 1 / Birinci
    # Aşama means the table has 4 columns (Stage1 + Stage2 + Stage3 + ECL).
    has_stage1 = bool(re.search(
        r"stage\s*1|birinci\s+aşama|1\.\s*aşama|first\s+stage",
        text, re.IGNORECASE))
    num_pat = _FOUR_NUMS_TAIL if has_stage1 else _THREE_NUMS_TAIL
    for raw in merged_lines:
        ln = raw.strip()
        if not ln:
            continue
        lower = ln.lower()
        # Period captions reset the period_type
        if re.search(r"\bcurrent\s+period\b|\bcari\s+dönem\b", lower):
            period_type = "current"
            seen_current_caption = True
            continue
        if re.search(r"\bprior\s+period\b|\bönceki\s+dönem\b", lower):
            # Only flip to prior once we've seen a current caption — some
            # banks print "Prior Period - 31.12.2024" as a column header
            # on the first table, which doesn't mean the rows are prior.
            if seen_current_caption:
                period_type = "prior"
            continue
        # Strip a leading hierarchy code: "a. ", "1. ", "i. ", "1.1.1 ", "(a) "
        ln_clean = re.sub(r"^(?:\(\w\)|\w{1,3})[\.\)]\s+", "", ln)
        # Strip leading footnote refs
        ln_clean = re.sub(r"^\(\d+\)\s+", "", ln_clean)
        # TFKB numbers its rows "1 Tarım" / "2.2 İmalat" — a bare index, no dot.
        ln_clean = re.sub(r"^\d+(?:\.\d+)*\s+", "", ln_clean)
        # Attempt to locate trailing numbers (3 or 4 depending on Stage 1)
        m_nums = num_pat.search(ln_clean)
        four = has_stage1
        if not m_nums and has_stage1:
            # A page-wide Stage-1 mention (e.g. the provisions roll-forward
            # under the sector table: "Stage 1 and Stage 2 Provisions …")
            # must not drop the 3-column sector rows above it. Genuine
            # 4-column rows still match the 4-number tail — nil cells print
            # as dashes — so the fallback only rescues rows that would
            # otherwise be lost.
            m_nums = _THREE_NUMS_TAIL.search(ln_clean)
            four = False
        if not m_nums:
            continue
        label_part = ln_clean[: m_nums.start()].strip()
        if not label_part:
            continue
        # Match the label against our taxonomy. Try the whole label first,
        # then progressively trim trailing footnote markers like "(*)".
        candidate = label_part
        candidate = re.sub(r"\(\*+\)\s*$", "", candidate).strip()
        candidate = re.sub(r"\(\d+\)\s*$", "", candidate).strip()
        candidate = _strip_header_prefix(candidate)
        # Match against the known-label table (case-insensitive).
        sector_key = None
        for lbl, key in _SECTOR_LABELS_SORTED:
            # Match as a prefix or exact match on the lowercased label
            if candidate.lower().startswith(lbl):
                # Reject if the label is "manufacturing" but the row is the
                # full Turkish phrase "imalat sanayi" appearing after it.
                # Longest-first ordering handles this naturally.
                sector_key = key
                break
        if sector_key is None:
            # A label with digits inside it is not a sector row: the
            # trailing-numbers heuristic grabbed a neighbouring table's
            # wider row (KLNMA's provision roll-forward "Karşılıklar
            # 576.351 61.146 (119.340) - 518.157" leaves two amounts in
            # the label part). Genuine sector labels carry no digits.
            if re.search(_NUM_TOKEN, candidate):
                continue
            sector_key = "unknown"
        if four:
            s1 = parse_amount(m_nums.group("s1"))
            n2 = parse_amount(m_nums.group("s2"))
            n3 = parse_amount(m_nums.group("s3"))
            ecl = parse_amount(m_nums.group("ecl"))
            rows.append(SectorRow(
                sector=sector_key,
                stage1_amount=s1,
                stage2_amount=n2,
                stage3_amount=n3,
                ecl_amount=ecl,
                period_type=period_type,
                page=page_idx,
                raw_label=candidate,
            ))
        else:
            n2 = parse_amount(m_nums.group("n1"))
            n3 = parse_amount(m_nums.group("n2"))
            ecl = parse_amount(m_nums.group("n3"))
            rows.append(SectorRow(
                sector=sector_key,
                stage2_amount=n2,
                stage3_amount=n3,
                ecl_amount=ecl,
                period_type=period_type,
                page=page_idx,
                raw_label=candidate,
            ))
    state["period_type"] = period_type
    state["seen_current"] = seen_current_caption
    return rows


# A sector note that ANSWERS ITSELF with a nil declaration: the heading is
# immediately followed by "Bulunmamaktadır" / "None" / "Yoktur" instead of a table.
# Anchored to the ~120 chars right after the heading so a nil elsewhere on the page
# (a different note's answer) can't suppress a real table.
_NIL_DECLARED_RX = re.compile(
    r"(?:bulunmamakta(?:dır)?|yoktur|hazırlanmamıştır|\bnone\b|\bnil\b)",
    re.IGNORECASE)


def _is_nil_declared_note(text: str) -> bool:
    """True when the sector note declares itself EMPTY rather than printing a table.

    TAKAS prints, verbatim: "Önemli Sektörlere veya Karşı Taraf Türüne Göre Muhtelif
    Bilgiler: Bulunmamaktadır." — a heading and its own nil answer, no table. The
    heading regex matched it anyway, and with no rows on the page the GARAN-split
    retry appended the NEXT page — section III, MARKET RISK — where
    startswith("toplam") matched "Toplam Riske Maruz Değer". So four annual cells
    stored an average VALUE AT RISK as a loan sector total, for years.

    A note that says it has no table cannot yield one: skip the page. That is also
    the positive citation the coverage curation needs — the bank is declaring nil,
    not hiding it.
    """
    # Anchor on the note TITLE (_HEADING_PATTERNS — what _page_has_sector_heading
    # keys off), NOT the column-header band (_SECTOR_HDR_RX): TAKAS's page has the
    # title "Önemli Sektörlere veya Karşı Taraf Türüne Göre Muhtelif Bilgiler"
    # answered nil, and no column band at all.
    m = None
    for rx in _HEADING_PATTERNS:
        m = rx.search(text)
        if m:
            break
    if not m:
        return False
    tail = text[m.end(): m.end() + 120]
    if not _NIL_DECLARED_RX.search(tail):
        return False
    # ...but only when no sector data follows it: a bank may print the nil answer
    # for one sub-note and a real table for the next.
    return not _THREE_NUMS_TAIL.search(tail)


def _page_has_sector_heading(text: str) -> bool:
    if _WRONG_TABLE_HINTS.search(text):
        # Page is the investments-by-sector footnote, not what we want.
        return False
    if _is_nil_declared_note(text):
        return False
    return any(rx.search(text) for rx in _HEADING_PATTERNS)


# Tier-1 sectors (the parents that sum their sub-sectors). Useful for
# downstream consumers that want either the parent or the leaf level.
PARENT_SECTORS = {"agri_total", "mfg_total", "construction", "svc_total", "other", "total"}


def _sector_disclosure_lines(
    page_lines: dict[int, list[str]],
) -> set[tuple[int, int]] | None:
    """Use explicit numbered disclosure boundaries when both ends are retained.

    Broad page discovery also finds accounting policies and neighboring risk
    tables. Keep their text, but do not call their amounts sector-loan cells.
    Missing headings, closing boundaries or intervening pages retain the old
    conservative classification; they cannot silently hide an unknown table.
    """
    heading = re.compile(r"^\s*(\d+(?:\.\d+)+)\.?\s+(.+)")
    active: tuple[int, ...] | None = None
    found = False
    selected: set[tuple[int, int]] = set()
    previous_page = None
    for page, lines in sorted(page_lines.items()):
        if active and previous_page is not None and page != previous_page + 1:
            return None
        for order, line in enumerate(lines, 1):
            match = heading.match(line)
            if match:
                path = tuple(int(part) for part in match[1].split("."))
                if (active and len(path) <= len(active)
                        and path[:-1] == active[:len(path) - 1]
                        and path[-1] > active[len(path) - 1]):
                    active = None
                if any(pattern.search(match[2]) for pattern in _HEADING_PATTERNS):
                    active = path
                    found = True
            if active:
                selected.add((page, order))
        previous_page = page
    return selected if found and active is None else None

def _extract_three_column_disclosure(page_lines: dict[int, list[list[tuple[float, float, str]]]]
                                     ) -> list[SectorRow] | None:
    """Read an explicitly bounded Stage 2 / Stage 3 / ECL disclosure.

    Period captions and headers belong to the table, not to a PDF page. Require
    all three printed columns and three aligned cells on every recognized row;
    wider layouts stay with the existing column-aware parser.
    """
    texts = {page: [" ".join(t for _, _, t in line) for line in lines]
             for page, lines in page_lines.items()}
    selected = _sector_disclosure_lines(texts)
    if selected is None:
        return None
    rows: list[SectorRow] = []
    headers = []
    period_type = None
    anchors = None
    for page, lines in sorted(page_lines.items()):
        for order, line in enumerate(lines, 1):
            if (page, order) not in selected:
                continue
            text = texts[page][order - 1].strip()
            if text.lower() in {"loans", "krediler"}:
                # The table's first header may precede its period caption.
                # Start here so Stage references in the preceding prose cannot
                # become column anchors (GARAN's Turkish disclosure spans pages).
                headers, anchors, period_type = [line], None, None
                continue
            caption = re.match(r"^(current|prior|cari|önceki)\s+(?:period|dönem)\b", text, re.I)
            if caption:
                period_type = "prior" if caption[1].lower() in {"prior", "önceki"} else "current"
                if anchors is not None:
                    headers = []
                anchors = None
                headers.append(line)  # Caption and ECL header may share a baseline.
                continue
            if period_type is None:
                if headers:
                    headers.append(line)
                continue
            tail = _THREE_NUMS_TAIL.search(text)
            label = re.sub(r"^\d+(?:\.\d+)*\.?\s+", "", text[:tail.start()] if tail else text)
            label = re.sub(r"\(\*+\)\s*$", "", label).strip()
            key = _LABEL_TO_KEY.get(label.lower())
            if key is None:
                if tail and any(label.lower().startswith(known + " ") for known in _LABEL_TO_KEY):
                    return None  # extra cells or an unrecognized sector suffix
                headers.append(line)
                continue
            if tail is None:
                return None
            if anchors is None:
                _s1, s2, s3, _ecl = _stage_col_x(headers)
                ecl = []
                # Read the ECL column vertically as well as across one line.
                # Turkish prints "Beklenen Kredi / Zararı Karşılıkları" with
                # the period and Stage 2 text interleaved on the second line.
                ecl_headers = [[token for header in headers for token in header
                                if s3 is not None and token[0] > s3]]
                for header in [*headers, *ecl_headers]:
                    for i in range(len(header) - 2):
                        phrase = " ".join(t.lower().strip("():") for _, _, t in header[i:i + 3])
                        if phrase in {"expected credit losses", "beklenen kredi zararları", "beklenen zarar karşılıkları"}:
                            ecl.append(header[i + 2][1])
                        if i + 3 < len(header):
                            phrase = " ".join(t.lower().strip("():") for _, _, t in header[i:i + 4])
                            if phrase == "beklenen kredi zararı karşılıkları":
                                ecl.append(header[i + 3][1])
                if s2 is None or s3 is None or len(set(ecl)) != 1 or not s2 < s3 < ecl[0]:
                    return None
                anchors = (s2, s3, ecl[0])
            # Ignore a left-side row index. Exactly three numeric cells must lie
            # in the column band, each nearest its own printed header.
            gap = min(anchors[1] - anchors[0], anchors[2] - anchors[1])
            nums = [(parse_amount(t), x1) for x0, x1, t in line
                    if re.fullmatch(_NUM_TOKEN, t) and x1 >= anchors[0] - gap / 2]
            if len(nums) != 3 or any(v is None for v, _ in nums):
                return None
            for index, (_, x) in enumerate(nums):
                distances = [abs(x - anchor) for anchor in anchors]
                if distances[index] != min(distances) or distances[index] > gap / 2:
                    return None
            rows.append(SectorRow(
                sector=key,
                stage2_amount=nums[0][0],
                stage3_amount=nums[1][0],
                ecl_amount=nums[2][0],
                period_type=period_type,
                page=page,
                raw_label=label,
            ))
            if key == "total":
                headers, anchors, period_type = [], None, None
    identities = {(row.period_type, row.sector) for row in rows}
    if (not rows or ("current", "total") not in identities or len(identities) != len(rows)
            or any((period, "total") not in identities for period, _ in identities)):
        return None
    return rows


def extract_from_pdf(
    pdf_path: str = "",
    skip_pages: int = 30,
) -> LoansBySectorReport:
    """Scan the PDF for the sector-by-loan-stage table.

    `skip_pages` skips the BS/PL statements — the cash-sector table is
    always in the credit-risk footnote section (typically pages 50–80
    in Turkish audit reports, ~60-100 in English ones), never in the
    early statement pages.
    """
    # Scan + parse with fitz (the engine the statement locators use) — faster and
    # poison-hang-safe, consistent with the OCI/CF/NPL lanes; fitz's row text
    # parses identically here.
    rep = LoansBySectorReport(pdf_path=pdf_path)
    if not (pdf_path and _HAS_FITZ):
        return rep
    n_pages = _fitz_page_count(pdf_path) or 0
    # Build BOTH parses — x-coordinate column alignment (handles gross-Loans-first
    # and provision/ECL columns, e.g. QNBFB's 5-column table) and the legacy
    # trailing-3-numbers text parser — then keep whichever FOOTS better (Σ
    # top-level sectors ≈ total). This guarantees the new aligner never regresses
    # a bank the text parser already read correctly.
    xy_rows: list[SectorRow] = []
    txt_rows: list[SectorRow] = []
    captured_pages: set[int] = set()
    # Caption position for the text parser, threaded across pages so a
    # comparative table on the page after the current one ("Önceki Dönem
    # (31.12.2024)") is tagged 'prior' instead of restarting as 'current'.
    caption_state: dict = {"period_type": "current", "seen_current": False}
    for i in range(skip_pages + 1, n_pages + 1):
        if i in captured_pages:
            continue
        text = _fitz_page_text(pdf_path, i - 1)
        if not _page_has_sector_heading(text):
            continue
        lines = _xy_lines(pdf_path, i - 1)
        # Legacy past-due schema (no IFRS-9 Stage 2/3 columns, e.g. ALNTF): the
        # bank doesn't disclose stages by sector — skip rather than fabricate.
        if _is_legacy_pastdue_table(text, lines):
            continue
        # Non-cash sector table: skip — UNLESS the page also carries the cash
        # table's Stage 2/3 LOAN columns. ANADOLU mentions "gayri nakdi krediler"
        # in a sector ROW of the cash table, which must not exclude the page.
        if _NONCASH_HINTS.search(text):
            _s1, s2, s3, _ecl = _stage_col_x(lines) if lines else (None, None, None, None)
            if s2 is None or s3 is None:
                continue
        # A numbered disclosure can span a heading page, current table and
        # comparative table. Read through its closing heading before parsing;
        # an unbounded or wider disclosure retains the established fallback.
        window = {i: lines}
        bounded = None
        for following in range(i + 1, min(i + 4, n_pages + 1)):
            window[following] = _xy_lines(pdf_path, following - 1)
            bounded = _extract_three_column_disclosure(window)
            if bounded:
                break
        if bounded:
            xy_rows.extend(bounded)
            txt_rows.extend(bounded)
            captured_pages.update(row.page for row in bounded)
            continue
        if lines is not None:
            xy = _extract_section_xy(i, lines)
            # GARAN unconsolidated splits the table: the stage-column HEADER sits on
            # this page but the sector ROWS are on the next (which has no heading, so
            # it's skipped). If this heading page has stage columns but yielded no
            # rows, retry with the next page's lines appended so they align to this
            # page's columns. Harvest the continuation page's TEXT only when the
            # columns really continued there (the xy retry found rows) — otherwise
            # the next page is an unrelated table (ISCTR's countercyclical country
            # breakdown) whose 3-number rows would masquerade as sector rows.
            if not xy and i < n_pages:
                _s1, s2, s3, _ecl = _stage_col_x(lines)
                if s2 is not None and s3 is not None:
                    # No sector row was found on the heading page. The retry's
                    # rows come from the continuation page and must cite it.
                    xy = _extract_section_xy(i + 1, lines + _xy_lines(pdf_path, i))
                    if xy:
                        txt_rows.extend(_extract_section(
                            i + 1, _fitz_page_text(pdf_path, i), caption_state))
            if xy:
                xy_rows.extend(xy)
        txt_rows.extend(_extract_section(i, text, caption_state))

    def _dedupe(rows: list[SectorRow]) -> list[SectorRow]:
        # Keep the first occurrence of each (sector, period_type) — EXCEPT
        # 'total': a page can carry two sector tables (e.g. ICBCT's loans
        # then a second breakdown), each ending in its own "Toplam", so keep
        # every total and let _pick_total choose the one that foots with the
        # captured sectors. 'unknown' also collapses to the FIRST per
        # period_type: the store PK admits exactly one, and the validator
        # flags its presence (loans_sector_unknown_rows) — keeping the rest
        # could only abort the whole partition at the store guard, losing
        # every parsed sector with it.
        seen: set[tuple[str, str]] = set()
        out: list[SectorRow] = []
        for idx, r in enumerate(rows):
            key = (r.sector, r.period_type, idx) if r.sector == "total" else (r.sector, r.period_type)
            if key in seen:
                continue
            seen.add(key)
            out.append(r)
        return _pick_total(out)

    xy_d, txt_d = _dedupe(xy_rows), _dedupe(txt_rows)
    if not xy_d or _foot_error(xy_d) > _foot_error(txt_d):
        # No xy parse, or the columns mis-read the table (footing says so) —
        # the text parse stands alone, as before.
        rep.rows = txt_d
        return rep
    # xy is the column-exact base, but it only sees pages whose stage headers
    # it could anchor: a comparative table on the next page (KLNMA prints
    # "Önceki Dönem (31.12.2024)" under a header band the y-clustering
    # scrambles) is txt-only, and fields xy failed to anchor come back None.
    # Merge instead of picking one whole parse: xy wins each (sector, period)
    # collision, txt fills the rows xy never produced and backfills None
    # amount fields on shared rows (the two parsers read the same printed
    # numbers, so backfill only ever completes, never contradicts).
    by_key: dict[tuple[str, str], SectorRow] = {(r.sector, r.period_type): r for r in xy_d}
    for r in txt_d:
        key = (r.sector, r.period_type)
        base = by_key.get(key)
        if base is None:
            by_key[key] = r
            continue
        for fld in ("stage1_amount", "stage2_amount", "stage3_amount", "ecl_amount"):
            if getattr(base, fld) is None and getattr(r, fld) is not None:
                setattr(base, fld, getattr(r, fld))
    rep.rows = list(by_key.values())
    return rep


def _pick_total(rows: list[SectorRow]) -> list[SectorRow]:
    """When several current-period 'total' rows survive (multi-table page), keep
    the one whose stage2+stage3 best match the sum of the top-level sectors and
    drop the rest. No-op for the usual single-total table."""
    totals = [r for r in rows if r.sector == "total" and r.period_type == "current"]
    if len(totals) <= 1:
        return rows
    from .validator import _resolved_top_level
    cur = [{"sector": r.sector, "stage1_amount": r.stage1_amount,
            "stage2_amount": r.stage2_amount,
            "stage3_amount": r.stage3_amount}
           for r in rows if r.period_type == "current" and r.sector != "total"]
    top = _resolved_top_level(cur)
    sums = {c: sum(r[c] for r in top if r.get(c) is not None)
            for c in ("stage1_amount", "stage2_amount", "stage3_amount")}

    def err(t: SectorRow) -> float:
        e = 0.0
        for c in ("stage2_amount", "stage3_amount"):
            tv = getattr(t, c)
            if tv is not None:
                e += abs((tv or 0) - sums[c]) / max(1.0, abs(tv) or 1.0)
        return e

    best = min(totals, key=err)
    drop = {id(t) for t in totals if t is not best}
    return [r for r in rows if id(r) not in drop]


def _foot_error(rows: list[SectorRow]) -> float:
    """Relative error of Σ top-level sectors vs the total row (avg over the
    stage2/stage3 columns) — used to pick the better of two parses. Big sentinel
    when there's no total row to check against."""
    from .validator import _resolved_top_level
    cur = [{"sector": r.sector, "stage1_amount": r.stage1_amount,
            "stage2_amount": r.stage2_amount,
            "stage3_amount": r.stage3_amount}
           for r in rows if r.period_type == "current"]
    total = next((r for r in cur if r["sector"] == "total"), None)
    if total is None:
        return 1e18
    top = _resolved_top_level(cur)
    if not top:
        return 1e18
    errs = []
    for col in ("stage1_amount", "stage2_amount", "stage3_amount"):
        tv = total.get(col)
        if tv is None:
            continue
        sv = sum(r[col] for r in top if r.get(col) is not None)
        errs.append(abs(sv - tv) / max(1.0, abs(tv)))
    return sum(errs) / len(errs) if errs else 1e18


def extract(pdf_path: str | Path) -> LoansBySectorReport:
    """Convenience wrapper for callers that don't already have a PDF handle."""
    return extract_from_pdf(str(pdf_path))


# ---------------------------------------------------------------------------
# DB loader
# ---------------------------------------------------------------------------
def upsert(
    conn: sqlite3.Connection,
    bank_ticker: str,
    period: str,
    kind: str,
    rep: LoansBySectorReport,
    *,
    unit: UnitContext,
    commit: bool = True,
) -> int:
    """Idempotently store one bank's sector rows. Returns row count."""
    cur = conn.cursor()
    keys = {(r.sector, r.period_type) for r in rep.rows}
    if len(keys) != len(rep.rows):
        raise ValueError("duplicate sector/period rows in extracted table")
    existing = set(cur.execute(
        "SELECT sector,period_type FROM bank_audit_loans_by_sector "
        "WHERE bank_ticker=? AND period=? AND kind=?", (bank_ticker, period, kind)))
    cur.executemany(
        "DELETE FROM bank_audit_loans_by_sector WHERE bank_ticker=? AND period=? "
        "AND kind=? AND sector=? AND period_type=?",
        [(bank_ticker, period, kind, *key) for key in existing - keys])
    rows = [(
        bank_ticker, period, kind, r.sector, r.period_type,
        r.page, r.stage1_amount, r.stage2_amount, r.stage3_amount, r.ecl_amount,
        r.raw_label,
    ) for r in rep.rows]
    # Normalise to canonical `bin` BEFORE the insert. The factor comes
    # from the caller because this function has no PDF to read.
    rows = unit.scale_rows("bank_audit_loans_by_sector", ["bank_ticker","period","kind","sector","period_type","source_page","stage1_amount","stage2_amount","stage3_amount","ecl_amount","raw_label"], rows)
    if rows:
        facts = ("source_page", "stage1_amount", "stage2_amount", "stage3_amount", "ecl_amount", "raw_label")
        cur.executemany(
            "INSERT INTO bank_audit_loans_by_sector "
            "(bank_ticker, period, kind, sector, period_type, source_page, "
            " stage1_amount, stage2_amount, stage3_amount, ecl_amount, raw_label) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(bank_ticker,period,kind,sector,period_type) DO UPDATE SET "
            + ",".join(f"{col}=excluded.{col}" for col in facts)
            + ",extracted_at=CURRENT_TIMESTAMP WHERE "
            + " OR ".join(f"{col} IS NOT excluded.{col}" for col in facts),
            rows,
        )
    if commit:
        conn.commit()
    return len(rows)


def summarize(rep: LoansBySectorReport) -> str:
    if not rep.rows:
        return f"{Path(rep.pdf_path).name}\n  (no sector table found)"
    lines = [Path(rep.pdf_path).name]
    for r in rep.rows:
        s1 = f"{r.stage1_amount:,.0f}" if r.stage1_amount is not None else "-"
        s2 = f"{r.stage2_amount:,.0f}" if r.stage2_amount is not None else "-"
        s3 = f"{r.stage3_amount:,.0f}" if r.stage3_amount is not None else "-"
        ecl = f"{r.ecl_amount:,.0f}" if r.ecl_amount is not None else "-"
        lines.append(
            f"  p.{r.page:>3}  {r.period_type:<7}  {r.sector:<18}  "
            f"S1={s1:>18}  S2={s2:>18}  S3={s3:>18}  ECL={ecl:>18}"
        )
    return "\n".join(lines)


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    path = sys.argv[1] if len(sys.argv) > 1 else "data/_tmp_akbnk_2025q4.pdf"
    rep = extract(path)
    print(summarize(rep))
