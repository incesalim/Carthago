"""Bank profile extractor — branches + personnel from BRSA audit-report
qualitative section.

Every Turkish bank audit report opens with a 'Banka Hakkında Genel Bilgi'
(General Information About the Bank) section that usually discloses, in one
sentence, the bank's operating footprint:
  - branches: domestic count, foreign count, total
  - personnel / employee count

These are useful size/operational indicators for a bank card. The wording
varies bank-to-bank and Turkish-vs-English, so extraction is a set of ordered,
sanity-banded regex patterns over the first pages' text (fitz, no pdfplumber).

Two traps every pattern here must survive, learned from the fleet:

  1. The "current (prior) noun" form. Most banks write the figure as
     ``223 (December 31, 2025: 216) branches`` / ``3.121 (31 Aralık 2025:
     3.103) personeli`` — a prior-period comparison in parentheses sits
     BETWEEN the current number and its noun. A naive ``<number> <noun>`` grabs
     the *prior* number inside the parens. Every number-before-noun pattern
     therefore allows an optional parenthetical (`_PAREN`) before the noun and
     captures the number *before* it.

  2. First-match-then-give-up. ``çalışan`` also appears in the table of
     contents line ``XV. Çalışanların hakları 22`` and in ``TMS 19 Çalışanlara``
     — a bare ``<number> çalışan`` would match ``19 Çalışanlara`` first, get 19,
     fail the sanity band, and the bank ends up with no personnel. So we
     ``finditer`` every pattern and take the first match whose value is IN the
     plausible band, not merely the first match.

Phrasings covered (one representative bank each):
  Branches — TR combined  "yurt içinde 422 şubesi ve yurt dışında 4 şubesi"  (TEB)
             TR domestic   "yurt içinde bulunan 54 adet şubesi"              (ING)
             TR bare-total "224 (…) şubesi ve … personeli ile"              (TFKB)
             TR total word "genel toplamda 1.769 şube" / "toplam 96 şubesi"  (ZIRAAT/ANADOLU)
             EN total      "1.112 branches consisting of 1.104 domestic and 8 foreign" (HALKB)
             EN dom/for    "789 domestic branches, 5 foreign branches"       (GARAN)
             EN local/for  "223 (…) local branches and 3 (…) foreign branches" (ALBRK)
             EN türkiye/os "740 branches operating in Türkiye and 1 branch in overseas" (YKBNK)
             EN dom-only   "239 domestic branches"                           (SKBNK/QNBFB)
  Personnel — TR "personel sayısı 1.333 (…) kişidir"                         (BURGAN)
              TR "çalışan sayısı 403 kişidir"                                (KLNMA/ZIRAATD)
              TR split "yurtiçi çalışan sayısı 3.140 … yurtdışı … 15"        (ZIRAAT/ZIRAATK)
              TR "3.121 (…) personeli" / "1.631 çalışanı"                    (VAKIFK/FIBA)
              EN "3,329 employees" / "10,339 (…) employees"                  (SKBNK/QNBFB)
              EN "with 2.787 (…) staff"                                      (ALBRK)
              EN "the number of our employee is 129"                        (COLENDI)

A handful of banks (İşbank, Aktifbank, Arap Türk, TSKB, Eximbank) state no
headline branch/personnel figure in the interim audit report at all — that is a
source-availability gap, not an extractor gap, and those rows stay NULL.

Extracted fields are stored in `bank_audit_profile`. One row per
(bank_ticker, period, kind), updated on each extraction.
"""
from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path

from .extractor import _HAS_FITZ, _fitz_page_count, _fitz_page_text

# A count: digits grouped by "." or "," (banks even mix conventions within one
# document). Non-capturing so it can be embedded with explicit named groups.
_D = r"\d{1,3}(?:[.,]\d{3})*|\d{1,6}"
# Optional prior-period comparison in parens sitting between a figure and its
# noun: "(31 Aralık 2025: 217)" / "(December 31, 2025 – 416)". Single level.
_PAREN = r"(?:\s*\([^()]*\))?"

# Plausible bands (a value outside is discarded, and matching continues).
_BR_LO, _BR_HI = 1, 9999          # branches for one bank
_PS_LO, _PS_HI = 50, 500_000      # personnel — loose (number-before) patterns
# The anchored "... sayısı N" / "number of ... is N" patterns are specific enough
# to trust a small count, so a brand-new bank (ENPARA filed "personel sayısı 24")
# isn't dropped by the 50 floor the looser patterns need against stray hits.
_PS_LABEL_LO = 5


def _parse_int(s: str) -> int | None:
    if not s:
        return None
    cleaned = s.replace(".", "").replace(",", "")
    try:
        return int(cleaned)
    except ValueError:
        return None


def _find(pattern: re.Pattern, text: str, lo: int, hi: int,
          group: str | int = "n") -> int | None:
    """First value of `group` across all matches of `pattern` that falls in
    [lo, hi]. Iterating (not just `.search`) is what lets a later, valid match
    win over an earlier out-of-band one (e.g. TOC/boilerplate noise)."""
    for m in pattern.finditer(text):
        v = _parse_int(m.group(group))
        if v is not None and lo <= v <= hi:
            return v
    return None


def _c(pattern: str) -> re.Pattern:
    return re.compile(pattern, re.IGNORECASE | re.DOTALL)


def _without_comparatives(text: str) -> str:
    """Keep current prose from losing to a more easily matched prior clause."""
    return re.sub(r"\([^()]*\b(?:19|20)\d{2}\b[^()]*\)", " ", text)


# --- Branch patterns -------------------------------------------------------
# Combined domestic + foreign (fill both). The foreign number must sit directly
# before "şube" (only "adet"/parens allowed between) so a stray date like
# "yurtdışında ise 27 Ağustos …" (ZIRAATK) can't be read as 27 foreign branches.
_BR_TR_COMBINED = _c(
    rf"yurt[\s-]*içi(?:nde|ndeki)?\s+(?:bulunan\s+)?(?:toplam\s+)?(?P<dom>{_D})"
    rf"(?:\s*adet)?\s*(?:şube\w*)?{_PAREN}\s*(?:ve|,|\s)\s*"
    rf"yurt[\s-]*dışı(?:nda|ndaki)?\s+(?:bulunan\s+)?(?:toplam\s+)?(?P<for>{_D})"
    rf"(?:\s*adet)?\s*{_PAREN}\s*şube")
# AKBNK: "yurt çapında 646 şubesi ve yurtdışında 1 şubesi".
_BR_TR_AKBNK = _c(
    rf"yurt\s+çapında\s+(?P<dom>{_D})\s+şube.{{0,80}}"
    rf"yurt[\s-]?dışında\s+(?P<for>{_D})\s+şube")
# Domestic-only: "yurt içinde (bulunan) X (adet) şube" with no foreign clause.
_BR_TR_DOMESTIC = _c(
    rf"yurt[\s-]*içi(?:nde|ndeki)?\s+(?:bulunan\s+)?(?:toplam\s+)?(?P<n>{_D})"
    rf"(?:\s*adet)?\s*{_PAREN}\s*şube")
# Bare total, verb-anchored: "224 (…) şubesi ve …", "219 şubesi (…) ve …",
# "25 şubesi ve …", "15 şubesi bulunmakta", "1 şubesi bulunmaktadır". Only run
# when no domestic/foreign split was found, so it can't grab a "yurt dışında N
# şubesi bulunmaktadır" foreign clause as the total.
_BR_TR_BARE = _c(
    rf"(?P<n>{_D})\s*{_PAREN}\s*şube\w*\s*{_PAREN}\s+(?:ve\b|ile\b|bulunmakta)")
# Explicit total words. "genel toplamda" must beat a bare "toplam 24 şube"
# (ZIRAAT writes its foreign-only count that way), so it is tried first.
_BR_TR_GENEL = _c(rf"genel\s+toplamda\s+(?P<n>{_D})\s*{_PAREN}\s*şube")
_BR_TR_TOPLAM = _c(
    rf"(?:olmak\s+üzere\s+|birlikte\s+)?toplam\s+(?P<n>{_D})\s*{_PAREN}\s*şube")
# Subject-anchored bare total (KUVEYT "itibarıyla Grup 458 şubesi").
_BR_TR_SUBJECT = _c(
    rf"itibar[ıi]yla\s+(?:Banka|Grup|Bankas[ıi]|Katılım\s+Bankas[ıi])['’]?\s*\w*\s+"
    rf"(?:faaliyet\s+gösteren\s+)?(?P<n>{_D})\s*şube")

# English combined / split.
_BR_EN_TOTAL = _c(
    rf"(?P<tot>{_D})\s*{_PAREN}\s*branches\s+consisting\s+of\s+(?P<dom>{_D})"
    rf"\s*{_PAREN}\s*domestic\s+(?:and\s+)?(?P<for>{_D})\s*{_PAREN}\s*foreign")
_BR_EN_DOM_FOR = _c(
    rf"(?P<dom>{_D})\s*{_PAREN}\s*(?:domestic|local)\s+branches?"
    rf"(?:\s*,\s*and\s*|\s*,\s*|\s+and\s+)(?P<for>{_D})\s*{_PAREN}\s*foreign\s+branches?")
_BR_EN_TR_OS = _c(
    rf"(?P<dom>{_D})\s*{_PAREN}\s*branches?\s+operating\s+in\s+T[üu]rkiye\s+and\s+"
    rf"(?P<for>{_D})\s*{_PAREN}\s*branch(?:es)?\s+(?:in\s+)?overseas")
_BR_EN_COUNTRY_ABROAD = _c(
    rf"(?P<dom>{_D})\s+branches\s+dispersed\s+throughout\s+the\s+country\s+and\s+"
    rf"(?P<for>{_D})\s+branch(?:es)?\s+operating\s+abroad")
_BR_EN_OPERATING_TR = _c(
    rf"(?P<n>{_D})\s+branches\s+operating\s+in\s+(?:Turkey|T[üu]rkiye)\b")
# Domestic-only in English. "domestic"/"local" needn't be immediately followed by
# "branch" — QNBFB writes "415 domestic (December 31, 2025 – 416) and 1 … branches"
# — so a lookahead just requires "branch" later in the same sentence.
_BR_EN_DOM = _c(rf"(?P<n>{_D})\s*{_PAREN}\s*(?:domestic|local)\b(?=[^.]*\bbranch)")

# --- Activity-report (Ara Dönem Faaliyet Raporu) phrasings ------------------
# The interim activity report bundled at the BACK of the audit PDF carries a
# "Branches and Personnel" block that the Section-I general info sometimes omits.
# TR label: "Şube Sayısı 16" (AKTIF KPI table) / "toplam şube sayısı 1" (DUNYAK).
# İşbank TR: "toplam şube sayısı 1.201 … 1.201 şubenin 1.179’u yurt içi, 22’si ise yurt
# dışı şubedir". Its next sentences count the branches of its subsidiaries ("Hollanda’da
# 1 şube ile"), so the bank's own total comes before any bare count.
_BR_TR_OF_WHICH = _c(
    rf"(?P<tot>{_D})\s+şubenin\s+(?P<dom>{_D})['’]\w+\s+yurt\s*içi\w*\s*,?\s*(?:ve\s+)?"
    rf"(?P<for>{_D})['’]\w+\s+(?:ise\s+)?yurt\s*dışı")
_BR_TR_TOPLAM_SAYISI = _c(rf"toplam\s+şube\s+say[ıi]s[ıi]\s+(?P<n>{_D})")
_BR_TR_SUBE_SAYISI = _c(rf"(?:toplam\s+)?şube\s+say[ıi]s[ıi]\s+(?P<n>{_D})")
# EN İşbank: "a total of 1,019 branches" (+ "997 are domestic and 22 are overseas").
_BR_EN_TOTAL_OF = _c(rf"total\s+of\s+(?P<n>{_D})\s+branches")
_BR_EN_DOM_OVERSEAS = _c(
    rf"(?P<dom>{_D})\s+are\s+domestic\s+and\s+(?P<for>{_D})\s+are\s+overseas")
# EN Eximbank: "32 different points, 25 of which are branches" ⇒ 25 (group n).
_BR_EN_POINTS = _c(
    rf"(?:{_D})\s+(?:different\s+)?points,?\s+(?P<n>{_D})\s+of\s+which\s+are\s+branches")
# Note-VIII "Domestic, foreign and offshore branches" TABLE — a "Number / Employees"
# grid: "… Number Employees Domestic Branches (*) 997 20,246" (İşbank) / "… Sayı
# Çalışan sayısı Yurtiçi şube 16 747" (AKTIF) / "… Number Employees Domestic Branch
# 24 883" (Eximbank). Present in the year-end audit PDF even when the prose Section-I
# / activity report omits it. MUST be anchored on the column header — a bare
# "Domestic Branch N" appears in loan/geography tables too and grabs junk — so the
# header immediately precedes the row. First number = branches, second = staff.
_NOTE8 = _c(
    rf"(?:Number\s+Employees|Say[ıi]\s+Çalışan\s+say[ıi]s[ıi])\s+"
    rf"(?:Domestic\s+Branch(?:es)?|Yurt\s*içi\s+şube)\s*(?:\((?:\*|\d+)\))?\s+"
    rf"(?P<dom>{_D})\s+(?P<staff>{_D})")

# --- Personnel patterns ----------------------------------------------------
# Split first: "yurtiçi çalışan sayısı 3.140 (…), yurtdışı çalışan sayısı 15"
# (note ZIRAATK writes "yurtiçi" with no space).
_PS_TR_SPLIT = _c(
    rf"yurt\s*içi\s+çalışan\s+say[ıi]s[ıi]\s+(?P<dom>{_D}).{{0,40}}?"
    rf"yurt\s*dışı\s+çalışan\s+say[ıi]s[ıi]\s+(?P<for>{_D})")
# Label-before: "personel sayısı 1.333 (…)", "çalışan sayısı 403 (…)";
# COLENDI: "çalışan sayımız 182'dir".
_PS_TR_LABEL = _c(rf"(?:personel|çalışan)\s+say[ıi](?:s[ıi]|m[ıi]z)(?:\s+ise)?\s+(?P<n>{_D})")
# Number-before: "3.121 (…) personeli", "toplam 1.631 çalışanı".
# Not a statement line that starts with the word: "Beklenen Zarar Karşılıkları
# Giderleri … 333,960 / Personel Giderleri …" (SKBNK 2022Q4 TR) read as staff.
_PS_TR_PERSONELI = _c(rf"(?P<n>{_D})\s*{_PAREN}\s+personel(?:i|e)?\b"
                      r"(?!\s*(?:gider|temett|pay\b|kredi|ve\s+hizmet))")
_PS_TR_CALISAN = _c(rf"(?:toplam\s+)?(?P<n>{_D})\s*{_PAREN}\s+çalışan(?:ı|ları)?\b")
# English.
_PS_EN_COUNT = _c(rf"\b(?P<n>{_D})\s*{_PAREN}\s+(?:employees|personnel|staff\s+members)\b")
_PS_EN_WITH_STAFF = _c(rf"with\s+(?P<n>{_D})\s*{_PAREN}\s+staff\b")
_PS_EN_NUMBER_OF = _c(rf"number\s+of\s+(?:our\s+)?employees?\s+is\s+(?P<n>{_D})")


@dataclass
class BankProfile:
    bank_ticker: str = ""
    period: str = ""
    kind: str = ""
    branches_domestic: int | None = None
    branches_foreign: int | None = None
    branches_total: int | None = None
    personnel: int | None = None

    def is_empty(self) -> bool:
        return all(v is None for v in (
            self.branches_domestic, self.branches_foreign,
            self.branches_total, self.personnel,
        ))


def _extract_branches(text: str, profile: BankProfile) -> None:
    """Fill branches_{domestic,foreign,total} from the qualitative text."""
    text = _without_comparatives(text)
    # 1) domestic + foreign together — try each combined pattern in order.
    for pat, dg, fg in (
        (_BR_EN_TOTAL, "dom", "for"),
        (_BR_EN_DOM_FOR, "dom", "for"),
        (_BR_EN_DOM_OVERSEAS, "dom", "for"),     # İşbank activity report
        (_BR_EN_TR_OS, "dom", "for"),
        (_BR_EN_COUNTRY_ABROAD, "dom", "for"),
        (_BR_TR_AKBNK, "dom", "for"),
        (_BR_TR_OF_WHICH, "dom", "for"),
        (_BR_TR_COMBINED, "dom", "for"),
    ):
        for m in pat.finditer(text):
            dom = _parse_int(m.group(dg))
            fgn = _parse_int(m.group(fg))
            if dom is not None and _BR_LO <= dom <= _BR_HI:
                profile.branches_domestic = dom
                if fgn is not None and 0 <= fgn <= _BR_HI:
                    profile.branches_foreign = fgn
                break
        if profile.branches_domestic is not None:
            break
    # explicit total sometimes carried by the EN "consisting of" form.
    if profile.branches_total is None:
        m = _BR_EN_TOTAL.search(text)
        if m:
            profile.branches_total = _parse_int(m.group("tot"))

    # 2) domestic-only.
    if profile.branches_domestic is None:
        profile.branches_domestic = _find(_BR_TR_DOMESTIC, text, _BR_LO, _BR_HI)
    if profile.branches_domestic is None:
        profile.branches_domestic = _find(_BR_EN_DOM, text, _BR_LO, _BR_HI)
    if profile.branches_domestic is None:
        profile.branches_domestic = _find(_BR_EN_OPERATING_TR, text, _BR_LO, _BR_HI)

    # 3) total (explicit words win; bare/subject only if no split found).
    if profile.branches_total is None:
        profile.branches_total = _find(_BR_TR_GENEL, text, _BR_LO, _BR_HI)
    if profile.branches_total is None:
        profile.branches_total = _find(_BR_TR_TOPLAM, text, _BR_LO, _BR_HI)
    if profile.branches_total is None and profile.branches_domestic is None:
        profile.branches_total = _find(_BR_TR_TOPLAM_SAYISI, text, _BR_LO, _BR_HI)
    if profile.branches_total is None and profile.branches_domestic is None:
        profile.branches_total = _find(_BR_TR_BARE, text, _BR_LO, _BR_HI)
    if profile.branches_total is None and profile.branches_domestic is None:
        profile.branches_total = _find(_BR_TR_SUBJECT, text, _BR_LO, _BR_HI)
    # Activity-report totals (İşbank "total of N branches", Eximbank "N of which
    # are branches", AKTIF/DUNYAK "şube sayısı N").
    if profile.branches_total is None:
        profile.branches_total = _find(_BR_EN_TOTAL_OF, text, _BR_LO, _BR_HI)
    if profile.branches_total is None:
        profile.branches_total = _find(_BR_EN_POINTS, text, _BR_LO, _BR_HI)
    if profile.branches_total is None and profile.branches_domestic is None:
        profile.branches_total = _find(_BR_TR_SUBE_SAYISI, text, _BR_LO, _BR_HI)
    # Note-VIII "… Number Employees Domestic Branches (*) N staff" table.
    if profile.branches_total is None and profile.branches_domestic is None:
        profile.branches_domestic = _find(_NOTE8, text, _BR_LO, _BR_HI, "dom")

    # 4) reconcile total ⇄ components. Derive foreign FIRST — only from an
    #    EXPLICIT total (e.g. ZIRAATK "231 yurt içi … toplam 233 şube" ⇒ 2
    #    foreign); a domestic-only disclosure has no explicit total here, so
    #    foreign stays NULL rather than a fabricated 0.
    if (profile.branches_foreign is None
            and profile.branches_total is not None
            and profile.branches_domestic is not None
            and profile.branches_total >= profile.branches_domestic):
        profile.branches_foreign = profile.branches_total - profile.branches_domestic
    # Then fill total. A domestic-only disclosure ("yurt içinde 35 şube", no
    #    foreign clause) means total == domestic — and the UI keys the branch
    #    chip and "assets per branch" off branches_total ONLY, so a captured
    #    domestic count is invisible unless total is set.
    if profile.branches_total is None and profile.branches_domestic is not None:
        profile.branches_total = profile.branches_domestic + (profile.branches_foreign or 0)

    # sanity clamp.
    for attr in ("branches_domestic", "branches_foreign", "branches_total"):
        v = getattr(profile, attr)
        if v is not None and not (0 <= v <= _BR_HI):
            setattr(profile, attr, None)


def _extract_personnel(text: str, profile: BankProfile) -> None:
    """Fill personnel from the qualitative text."""
    text = _without_comparatives(text)
    # The first domestic-branch table belongs to the parent bank. Its later
    # footnotes and following tables can describe subsidiary staff instead.
    staff = _find(_NOTE8, text, _PS_LO, _PS_HI, "staff")
    if staff is not None:
        profile.personnel = staff
        return
    # Split (domestic + foreign staff) → sum. Anchored → low floor.
    m = _PS_TR_SPLIT.search(text)
    if m:
        dom = _parse_int(m.group("dom"))
        fgn = _parse_int(m.group("for"))
        if dom is not None:
            total = dom + (fgn or 0)
            if _PS_LABEL_LO <= total <= _PS_HI:
                profile.personnel = total
    # (pattern, floor): the "... sayısı N" / "number of ... is N" anchors trust a
    # small startup count; number-before / bare-noun patterns keep the 50 floor.
    for pat, lo in ((_PS_TR_LABEL, _PS_LABEL_LO),
                    (_PS_EN_NUMBER_OF, _PS_LABEL_LO),
                    (_PS_TR_PERSONELI, _PS_LO),
                    (_PS_TR_CALISAN, _PS_LO),
                    (_PS_EN_COUNT, _PS_LO),
                    (_PS_EN_WITH_STAFF, _PS_LO)):
        if profile.personnel is not None:
            break
        profile.personnel = _find(pat, text, lo, _PS_HI)
    # staff column of the note-VIII branch table (group "staff").
    if profile.personnel is None:
        profile.personnel = _find(_NOTE8, text, _PS_LO, _PS_HI, "staff")


# Distinctive anchors for the interim activity report's branch/personnel block.
_ACT_ANCHOR = _c(
    r"Şube\s+ve\s+Personel"          # "Şube ve Personel Bilgileri" (DUNYAK, TAKAS)
    r"|Branches\s+and\s+Personnel"    # İşbank
    r"|Şube\s+Say[ıi]s[ıi]"           # AKTIF KPI table
    r"|toplam\s+şube\s+say[ıi]s[ıi]"
    r"|total\s+of\s+[\d.,]+\s+branches"
    r"|number\s+of\s+(?:the\s+)?employees"  # TSKB
    r"|of\s+which\s+are\s+branches"         # Eximbank
    r"|Domestic\s+Branch(?:es)?\s*(?:\((?:\*|\d+)\))?\s+\d"
    r"|Yurt\s*içi\s+şube\s*(?:\((?:\*|\d+)\))?\s+\d")


# DENIZ 2024Q1/Q2's KPI table prints its date header on the first label's
# line: "Şube Sayısı 31/03/2024 31/12/2023 Personel Sayısı 643 641 ATM Sayısı
# 12.696 12.720 POS Sayısı 3.067 3.080". Every value sits one label late, so
# "Personel Sayısı 643" read the branch count as staff. Move each value pair
# back to the label above it, only for this exact date-header shape.
_DATE = r"\d{2}[./]\d{2}[./]\d{4}"
_KPI_SHIFTED = _c(
    rf"(?P<l1>şube\s+say[ıi]s[ıi])\s+{_DATE}\s+{_DATE}\s+"
    rf"(?P<l2>personel\s+say[ıi]s[ıi])\s+(?P<a1>{_D})\s+(?P<a2>{_D})\s+"
    rf"(?P<l3>atm\s+say[ıi]s[ıi])\s+(?P<b1>{_D})\s+(?P<b2>{_D})\s+"
    rf"(?P<l4>pos\s+say[ıi]s[ıi])\s+(?P<c1>{_D})\s+(?P<c2>{_D})")


def _realign_kpi_table(text: str) -> str:
    return _KPI_SHIFTED.sub(
        lambda m: (f"{m['l1']} {m['a1']} {m['a2']} {m['l2']} {m['b1']} {m['b2']} "
                   f"{m['l3']} {m['c1']} {m['c2']} {m['l4']}"), text)


def _activity_report_block(pdf_path: str, start: int, end: int) -> str:
    """Text of the pages (start..end) that carry the interim activity report's
    'Branches and Personnel' disclosure. The activity report ('Ara Dönem Faaliyet
    Raporu') is appended at the BACK of the audit PDF and states the count that
    the Section-I general info sometimes omits (İşbank, Aktifbank, Eximbank,
    Takasbank, TSKB, and new banks' early filings)."""
    blocks = []
    for i in range(start, end):
        t = _realign_kpi_table(re.sub(r"[ \t]+", " ", _fitz_page_text(pdf_path, i) or ""))
        if _ACT_ANCHOR.search(t):
            blocks.append(t)
    return "\n".join(blocks)


def extract_profile_from_pdf(
    pdf_path: str = "",
    max_pages: int = 25,
) -> BankProfile:
    """Scan an audit report for branch + personnel disclosures. Reads the first
    `max_pages` (Section-I general info) first; if branches or personnel are still
    missing, scans the interim activity report at the back. Returns a BankProfile
    (possibly partially-filled)."""
    profile = BankProfile()
    if not (pdf_path and _HAS_FITZ):
        return profile
    # Concatenate first N pages (Section-I general info) — fitz text, same engine
    # as every other lane (no pdfplumber). Collapse runs of spaces so a wrapped
    # "current (prior)" phrase stays matchable.
    n_total = _fitz_page_count(pdf_path) or 0
    n = min(max_pages, n_total)
    text = "".join(_fitz_page_text(pdf_path, i) + "\n" for i in range(n))
    if not text.strip():
        return profile
    text = re.sub(r"[ \t]+", " ", text)

    _extract_branches(text, profile)
    _extract_personnel(text, profile)

    # Fallback: the interim activity report at the back (İşbank et al. disclose
    # only there). Scan pages beyond the front matter only when something's still
    # missing — so the ~90% who disclose up front pay no extra page reads.
    if (profile.branches_total is None or profile.personnel is None) and n_total > n:
        act = _activity_report_block(pdf_path, n, n_total)
        if act:
            if profile.branches_total is None:
                _extract_branches(act, profile)
            if profile.personnel is None:
                _extract_personnel(act, profile)
    return profile


def upsert_profile(
    conn: sqlite3.Connection,
    bank_ticker: str,
    period: str,
    kind: str,
    profile: BankProfile,
    *,
    commit: bool = True,
) -> None:
    """Idempotently store one bank's profile row."""
    conn.execute(
        "INSERT OR REPLACE INTO bank_audit_profile "
        "(bank_ticker, period, kind, branches_domestic, branches_foreign, "
        " branches_total, personnel) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            bank_ticker, period, kind,
            profile.branches_domestic, profile.branches_foreign,
            profile.branches_total, profile.personnel,
        ),
    )
    if commit:
        conn.commit()


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    path = sys.argv[1] if len(sys.argv) > 1 else "data/_tmp_akbnk_2025q4.pdf"
    p = extract_profile_from_pdf(path)
    print(f"{Path(path).name}: domestic={p.branches_domestic} foreign={p.branches_foreign} "
          f"total={p.branches_total} personnel={p.personnel}")
