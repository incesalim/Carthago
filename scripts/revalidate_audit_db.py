"""Recompute bank_audit_validation for every partition in a local audit DB.

Normally validation rows are written at extraction time (loader.upsert_report).
This recomputes them from the STORED rows — for partitions extracted before a
validator existed, or whenever validator checks change. Pure over stored rows:
no PDF re-extraction. Push with
`scripts/push_to_d1.py --db <db> --only-tables bank_audit_validation`.

  python scripts/revalidate_audit_db.py --db data/bank_audit.db

Validators run per (bank, period, kind):
  - balance-sheet assets / liabilities / cross (TL+FC=Total, hierarchy sums, totals)
  - P&L roman chain + net == BS equity
  - off-balance (same BS checks)
  - OCI hierarchy sums + III=I+II + OCI.I == P&L net
  - capital adequacy (Tier1=CET1+AT1, Total=Tier1+Tier2; ratios=component/RWA)
  - liquidity ratios (plausibility bands)
  - credit quality per-section totals + cross-section (gross-prov=net removed: collective provisioning)
  - stages (total sums, coverage, NPL=100% fingerprint)
  - NPL movement (opening + flows = closing; skips rows with NULL write_offs/sold/transfers_out)
  - loans by sector (Σ top-level sectors = total)
  - FX position + repricing schedules (footings and prior-year anchors)
  - bank profile (cross-kind branches/personnel) + audit opinion completeness
  - conditional free provision (opinion recall + prior-year stock chain)
  - narrative prose section topology
"""
from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
sys.stdout.reconfigure(encoding="utf-8")

from src.audit_reports import registry  # noqa: E402
from src.audit_reports import validator as v  # noqa: E402
from src.audit_reports.schema import init_schema  # noqa: E402
from src.audit_reports.source_capture import load_manifest  # noqa: E402

# Known false-positive capital banks (BRSA temporary-measure CARs):
# These banks' reported CAR systematically differs from Total_Capital/RWA*100
# because BRSA applied a regulatory floor override for an extended period.
# Skip capital validation for them entirely to avoid spurious red cells.
_CAP_SKIP_BANKS = frozenset({"ATBANK"})

# Known false-positive partitions (same reason, narrower scope):
_CAP_SKIP = frozenset({
    ("TEB", "2022Q1", "consolidated"),
    ("TEB", "2022Q2", "consolidated"),
    ("TEB", "2022Q3", "consolidated"),
    ("TEB", "2022Q4", "consolidated"),
    # ENPARA 2025Q4 unco: a genuine forbearance case, verified against the PDF.
    # Total own funds (19,546,672) exceeds Tier1 + Tier2 (19,298,927) by 247,745 —
    # the printed BDDK transitional line "Kurulca belirlenecek diğer hesaplar
    # 247.745", a POSITIVE add-back applied to every tier in the ratio calc
    # ((17,887,462 + 247,745)/116,130,361 = 15.62% CET1/Tier1; 19,546,672/RWA =
    # 16.83% CAR — both reconcile to the printed ratios). The stored Tier2 and Total
    # are both correct; there is no schema column for the add-back, so the
    # composition identity Total = Tier1 + Tier2 cannot tie and cannot be made to
    # without masking a genuinely dropped Tier2 (structurally identical to a
    # positive add-back). Skip, per this list's forbearance rule.
    ("ENPARA", "2025Q4", "unconsolidated"),
})

# Known immaterial source defects in the PUBLISHED income statement — the bank's
# own printed P&L doesn't foot, so this is NOT a recoverable extraction error and
# no single cell is wrong (the data is stored faithfully to the PDF). Skip the
# pl_chain identity check for these to avoid a spurious red coverage cell.
_PL_SKIP = frozenset({
    # ICBCT 2023Q2 cons: printed VIII (2.823.764) is 358 (0.013%) above the sum of
    # its individually-correct components III–VII; the bank's chain foots from VIII
    # onward, so the inconsistency is a source rounding that can't be attributed to
    # any one line. Net profit (XXV 1.478.869) is self-consistent.
    ("ICBCT", "2023Q2", "consolidated"),
})

# Same class, narrower blast radius: the P&L chain foots but the printed BS
# equity line disagrees with the printed P&L net — skip ONLY the net=equity
# cross-check (check_pl_bottomline), keeping the chain identities guarded.
_PL_BOTTOMLINE_SKIP = frozenset({
    # TSKB 2022Q1 unc: PDF p8 P&L prints XIX = XXV = 605.861 (XVII 821.861 −
    # XVIII 216.000 foots exactly); PDF p6 BS prints 16.6 = 16.6.2 = 605.673.
    # Both statements extracted faithfully; the SOURCE disagrees with itself by
    # 188 and no single-cell fix reconciles both sides. (Same report carries the
    # confirmed cash-flow source typo in _CF_SKIP.)
    ("TSKB", "2022Q1", "unconsolidated"),
})

# A skip is ONLY justified when the data is verified faithful to the PDF and the
# SOURCE itself doesn't foot — never to hide a wrong/garbled/unverified extraction
# (that would bless a wrong number, the same failure as loosening a tolerance).
# TFKB's credit_quality was previously skipped here, but its loans_ecl is genuinely
# WRONG (cross-contaminated from adjacent ECL tables), so it must stay FLAGGED, not
# hidden — removed. Empty until a real source-defect case is verified.
_CQ_SKIP: frozenset = frozenset()

# Cash-flow partitions whose roman chain (V=I+II+III+IV / VII=V+VI) doesn't foot
# because the PUBLISHED statement is internally inconsistent — data verified faithful
# to the PDF (a skip is NEVER for a wrong/unverified extraction).
_CF_SKIP = frozenset({
    # ALBRK 2023Q4 cons: RE-VERIFIED against the PDF — I 5.798.339 / II (6.523.592) /
    # III 16.952.152 / IV 2.150.135 sum to 18.377.034, but the bank prints V 18.477.034
    # (100.000 higher) and V+VI=VII holds with that printed V. Every cell matches the
    # PDF; the source itself doesn't foot. No single-cell fix reconciles both identities.
    ("ALBRK", "2023Q4", "consolidated"),
    # ATBANK 2026Q2 unconsolidated: verified 2026-12-11 against the BDDK PDF
    # (p16). Every cell matches the print, but the current column's romans are
    # misplaced in the source: it prints I 1,587 / II 2,561 / III (100) / IV 591 /
    # V 3,325. 1.1 + 1.2 = 551 + 2,010 = 2,561 (that is I), and Σ2.x = 273 (that
    # is II); with those, I+II+III+IV = 3,325 = the printed V. The prior column
    # foots as printed. A source typo; storing derived values would invent cells.
    ("ATBANK", "2026Q2", "unconsolidated"),
})

# OCI partitions whose roman chain III=I+II doesn't foot because the PUBLISHED
# statement is internally inconsistent — data verified faithful to the PDF.
_OCI_SKIP = frozenset({
    # ATBANK 2023Q4 unconsolidated: the real OCI statement is extracted faithfully
    # (I 156.657 / II 151.030, every 2.x line matches the PDF), but the bank PRINTS
    # "III. TOPLAM KAPSAMLI GELİR (I+II) (307.687)" — parenthesised NEGATIVE — while
    # I+II = +307.687. A source sign typo on the total line; no cell fix reconciles it.
    ("ATBANK", "2023Q4", "unconsolidated"),
    # TOMK 2024Q1 unconsolidated: the exact mirror of ATBANK above. The filing
    # prints "I. DÖNEM KARI/ZARARI (97.230)" and "II. DİĞER KAPSAMLI GELİRLER
    # (189)" — both parenthesised, both negative — then "III. TOPLAM KAPSAMLI
    # GELİR (I+II) 97.419" with NO parentheses and no minus, where I+II =
    # −97.419. Confirmed in the text layer (token '97.419' at x=432.1, no sign
    # glyph) and in an 8× render. It is the SOURCE's typo, not our misread:
    # the magnitude is exact, every other identity foots (2.1=Σ2.1.x, 2.2=Σ2.2.x,
    # II=2.1+2.2), I matches the P&L period-net exactly via the role map, and the
    # PRIOR column foots correctly (31.470 + 0 = 31.470) — so it is not a house
    # sign convention, it is one cell. Overriding III to −97.419 would fabricate a
    # figure the filing does not print.
    #
    # This partition ALSO carries an oci_replace override, and the two are
    # independent: the override drops a page-header fragment ('31'/'MART'/202.0)
    # that was stored as row 1 and is faithful to nothing. Neither action
    # substitutes for the other.
    ("TOMK", "2024Q1", "unconsolidated"),
})

# loans-by-sector partitions whose Σ-sectors=total footing is GENUINELY uncheckable
# because of how the bank discloses the table — verified against the PDF (a skip is
# NEVER for a dropped/wrong extraction). ATBANK prints the IFRS-9 sector table
# (Stage-2 "İkinci Aşama" / Stage-3 "Üçüncü Aşama" columns, faithfully extracted per
# sector) but omits the closing "Toplam" row entirely — the table ends at "Diğer" and
# the next page goes straight to the provision-movement note — so there is no total to
# foot against.
#
# ⚠️ The note that used to sit here claimed ALNTF needs no entry because it "uses the
# legacy past-due schema with NO Stage-2/Stage-3 by sector". REFUTED 2026-07-17: ALNTF
# discloses stages by sector in all 8 annual cells. Its captions are legacy
# ("Değer Kaybına Uğramış" / "Tahsili gecikmiş") but the NUMBERS are the stages — the
# sector TOPLAM equals the report's own "Kredi türlerine ve beklenen zarar
# karşılıklarına ilişkin bilgiler" note to the lira (2025Q4 unco: 6,189,164 /
# 672,853 = Yakın İzlemedeki / Takipteki), on 7 of 8 cells exactly. ALNTF also states
# it APPLIES TFRS 9 ("Banka 1 Ocak 2018 tarihinden itibaren değer düşüklüğü
# karşılıklarını TFRS 9 hükümlerine uygun olarak ayırmaya başlamıştır"), so there is no
# art. 9/6 exemption to lean on. _is_legacy_pastdue_table() fires correctly — the
# captions really do lack "İkinci/Üçüncü Aşama" — but its PREMISE is false: legacy
# captions do not imply legacy data. Skipping the page is still the right call today
# (the trailing-3-numbers parser would map TG/DeğerAyar/Karşılık onto S2/S3/ECL and
# store garbage), but the N/A it produced was a false claim about the bank. The
# not_disclosed entries are removed; the cells now read `missing`, which is what
# "disclosed but we can't parse it" means. ALNTF needs no _LBS_SKIP entry — with 0
# rows the validator skips naturally.
_LBS_SKIP = frozenset({
    ("ATBANK", "2022Q4", "consolidated"), ("ATBANK", "2022Q4", "unconsolidated"),
    ("ATBANK", "2023Q4", "consolidated"), ("ATBANK", "2023Q4", "unconsolidated"),
    ("ATBANK", "2024Q4", "consolidated"), ("ATBANK", "2024Q4", "unconsolidated"),
    ("ATBANK", "2025Q4", "consolidated"), ("ATBANK", "2025Q4", "unconsolidated"),
    # TOMK 2024Q4: a SOURCE defect, and the data is faithful. p43 literally prints
    # "Hizmetler  -" while its only child "Mali Kuruluşlar" carries 85.003 — and the
    # bank's own "Toplam 308.533" DOES include it (= Diğer 223.530 + 85.003). So the
    # filer left its own services sub-total blank. Our svc_total=0 is a faithful
    # transcription of a printed dash (x-coords confirm: 85.003 right-edges at 325.3,
    # exactly the İkinci Aşama column). _resolved_top_level prefers a PRESENT group
    # total over its children, so the printed dash displaces the real 85.003 from the
    # sum and the footing can never tie. Not fixable by data: writing 85.003 into
    # svc_total would store a number the report does not print. Skip, per this list's
    # rule — verified faithful, source doesn't foot.
    ("TOMK", "2024Q4", "unconsolidated"),
})


def curated_skips() -> set[tuple[str, str, str, str]]:
    """(bank, period, kind, statement_type_key) for every partition a human has
    deliberately excused from a check.

    These produce a `_skip_result()` — zero checks passed — which is
    INDISTINGUISHABLE from "the validator had nothing to check" if you only look
    at the counts. The two mean opposite things: an accidental zero-pass is an
    unverified cell, while a curated skip is a cell someone read the PDF for and
    established that the SOURCE doesn't foot (see the per-list comments above; the
    rule at the top of this module is that a skip is never for a wrong
    extraction). The coverage spine needs to tell them apart before it can treat
    zero-pass as an error — otherwise this curation reads as 53 red cells.

    _PL_BOTTOMLINE_SKIP is deliberately absent: it suppresses only the bottom-line
    cross-check and leaves the roman chain running, so those partitions still pass
    real checks and never look unverified.
    """
    out: set[tuple[str, str, str, str]] = set()
    for bank, period, kind in _CAP_SKIP:
        out.add((bank, period, kind, "capital"))
    for bank, period, kind in _PL_SKIP:
        out.add((bank, period, kind, "profit_loss"))
    for bank, period, kind in _CF_SKIP:
        out.add((bank, period, kind, "cash_flow"))
    for bank, period, kind in _OCI_SKIP:
        out.add((bank, period, kind, "other_comprehensive_income"))
    for bank, period, kind in _LBS_SKIP:
        out.add((bank, period, kind, "loans_by_sector"))
    for bank, period, kind in _CQ_SKIP:
        out.add((bank, period, kind, "credit_quality"))
    for bank, period, kind in _LIQ_SKIP:
        out.add((bank, period, kind, "liquidity"))
    for bank, period, kind in _FX_SKIP:
        out.add((bank, period, kind, "fx_position"))
    for bank, period, kind in _RP_SKIP:
        out.add((bank, period, kind, "repricing"))
    return out


# Liquidity partitions whose sub-50% ratio is GENUINE, not a mis-grab — verified
# against the PDF. TAKAS (Takasbank) is a development/investment bank and is
# EXEMPT from the 100% NSFR floor: "Bankamızın da dahil olduğu kalkınma ve yatırım
# bankaları NİFO yasal sınırı olan asgari %100 oranını sağlamaktan muaftır." So its
# printed NSFR of 44-49% is legitimate, but the `liq_ratio_low` heuristic (< 50% =
# mis-grab fingerprint) flags it. Skip these three (2024Q4's corrected 54.72%
# passes on its own). TAKAS also discloses NO LCR (BRSA set total+FC LCR to zero
# percent for such banks until further notice), so lcr_total/lcr_fc NULL is correct.
# 2024Q2 joined the list on 2026-07-27, when check_liquidity started validating
# the PRIOR column as well as the current one. Its prior column re-prints the
# same 2023 year-end NSFR (38.39%) that 2024Q1's prior does — the identical
# exempt figure, reached through a cell that had simply never been looked at.
_LIQ_SKIP = frozenset({
    ("TAKAS", "2024Q1", "unconsolidated"),
    ("TAKAS", "2024Q2", "unconsolidated"),
    ("TAKAS", "2024Q3", "unconsolidated"),
    ("TAKAS", "2025Q2", "unconsolidated"),
})

# fx_position partitions whose PRINTED currency-risk table does not foot — a typo
# in the filing, not our extraction (each pixel-verified). Storing the faithful
# printed value is correct; the footing identity simply can't tie, so skip it.
#   EMLAK 2022Q1 unco: OTHER Net Bilanço prints (32.418) [negative] but
#     assets−liab = 1,655,889−1,623,471 = +32,418 and the column total needs
#     +32,418 — the parenthesis is a filing sign typo.
#   QNBFB 2023Q1 cons: EUR Net Off-Balance prints the malformed "(41,24,355)"
#     (a digit dropped); the column total requires (41,924,355).
#   QNBFB 2023Q3 cons: TOTAL Total Assets prints 32,199,614 — a dropped leading
#     "3"; Σccy = 332,199,614, which is what the netBS total implies.
#   ISCTR 2024Q2 unco: USD Total Liab prints 634,664,652 (off +31,000 vs the
#     footing-consistent 634,633,652) AND TOTAL netBS prints (105,056,270) vs the
#     required (104,056,270) — two independent printed-figure typos.
_FX_SKIP = frozenset({
    ("EMLAK", "2022Q1", "unconsolidated"),
    ("QNBFB", "2023Q1", "consolidated"),
    ("QNBFB", "2023Q3", "consolidated"),
    ("ISCTR", "2024Q2", "unconsolidated"),
})

# repricing partitions whose PRINTED ladder doesn't foot to the rupee — a source
# rounding, faithfully stored, not our extraction. ICBCT 2024Q1 unco: the gap row's
# Faizsiz cell prints (1,176,034) while the Bilançodaki-Kısa row it nets from prints
# (1,176,041) — the gap buckets sum to ₺7k against a printed total of 0 (assets and
# liab both total 100,041,027; the printed liab buckets are themselves ₺2,890 off
# their own total — the same filing's rounding). Verified against a render.
_RP_SKIP = frozenset({
    ("ICBCT", "2024Q1", "unconsolidated"),
})

# repricing partitions whose PRINTED PRIOR block doesn't foot — a filer typo,
# stored faithfully. Suppresses `rp_prior_footing` ONLY; every current-period
# check still runs (a whole-partition skip would throw away valid validation).
# Each was read at 9x and the defective cell located from the table's own
# component rows, never from the footing identity:
#   TSKB 2022Q1 unco (p51): prior Total-Assets non-interest prints 3.602.833, but
#     that column's four detail rows sum to 3,062,833 — a 0↔6 transposition. TSKB's
#     OWN 2022Q2/Q3/Q4 filings reprint this same 31.12.2021 ladder with 3.062.833,
#     so the filer silently corrected it from Q2 on. Every other bucket foots.
#   ANADOLU 2026Q1 cons (p41): prior Toplam Pozisyon 1-5 Yıl prints (6.959.075); the
#     four printed component rows (Bilançodaki/Nazım uzun+kısa) give (6,956,075) and
#     each foots across all 7 columns. The row TOTAL (136,804) is right, the bucket
#     is wrong — confirmed against ANADOLU 2025Q4's own print of the same total.
_RP_PRIOR_SKIP = frozenset({
    ("TSKB", "2022Q1", "unconsolidated"),
    ("ANADOLU", "2026Q1", "consolidated"),
})

# fx_position partitions where the prior column faithfully re-prints the prior
# year-end but that year-end LEGITIMATELY differs from our independently-extracted
# copy — so `fx_cross_period` (only) must not run. The footing + completeness
# checks stay live (prior_ye_totals=None just withholds the cross-period anchor).
# Each was pixel-verified against BOTH filings: our storage is faithful on both
# sides, the divergence is real. Distinct from a mis-extraction (→ fixed/overridden).
#   HALKB 2025Q3/Q4 unco: genuine on-balance restatement of 31-Dec-2024 (EUR+OTHER
#     legs revised between the annual and interim filings; off-balance + USD leg
#     byte-identical, so it's a real restatement, not a column swap).
#   ALBRK 2023Q1 cons: minor genuine restatement of 31-Dec-2022 (EUR on-balance
#     leg +58,743; everything else identical).
#   TOMK 2024Q1–Q4 unco: a new bank whose filings print DEFECTIVE prior columns —
#     blank/dashes (Q1) or a malformed 39,829 (Q2–Q4) — where the true 31-Dec-2023
#     is 4,084. Storing the (defective) printed comparative is faithful; the value
#     the source doesn't print can't be an override.
#   ALNTF 2023Q1 unco: the "31 Aralık 2022" prior column prints 2021 data (byte-
#     identical to the 2022Q4 filing's 2021 column) — a filer year-swap. Faithful
#     storage of a stale column; the true 31-Dec-2022 (90,926) is elsewhere.
_FX_XPERIOD_SKIP = frozenset({
    ("HALKB", "2025Q3", "unconsolidated"),
    ("HALKB", "2025Q4", "unconsolidated"),
    ("ALBRK", "2023Q1", "consolidated"),
    ("TOMK", "2024Q1", "unconsolidated"),
    ("TOMK", "2024Q2", "unconsolidated"),
    ("TOMK", "2024Q3", "unconsolidated"),
    ("TOMK", "2024Q4", "unconsolidated"),
    ("ALNTF", "2023Q1", "unconsolidated"),
    # TOMK 2026Q3 unco: a sign correction by the filer. TOMK holds derivative
    #   PAYABLES only; its 2025Q4 (p.47), 2026Q1 and 2026Q2 (p.36) filings print
    #   the net off-balance position positive (2.763.548 / 2.763), and the 2026Q3
    #   filing (p.36) re-prints 31-Dec-2025 as (2.763). Both sides stored as printed.
    ("TOMK", "2026Q3", "unconsolidated"),
})

# (Resolved 2026-07-18) Two WRONG-PDF partitions the cross-period anchor EXPOSED —
# the R2 object under the key was the wrong report entirely (GARAN 2023Q4
# `unconsolidated` held the CONSOLIDATED report; KUVEYT 2026Q1 `consolidated` held
# the UNCONSOLIDATED one), so the whole partition (BS/PL/every lane) was another
# basis's numbers. Fixed at the SOURCE — audit_report_urls.json corrected to the
# real reports (GARAN's Turkish "Konsolide Olmayan" original; KUVEYT's
# `konsolide-denetim-raporu-…-3925.pdf`), re-fetched to R2, and the partitions
# re-extracted across all lanes. Both now reconcile against their neighbours
# (GARAN 2024Q1–Q4 prior = 25,130,005 = the re-extracted 2023Q4 current; KUVEYT
# 2026Q1 prior = −1,632,877 = 2025Q4 consolidated current) — no skip needed.


def curated_skip_banks() -> set[tuple[str, str]]:
    """(bank, statement_type_key) skipped for EVERY period — currently just
    ATBANK's capital lane (a BRSA regulatory-floor CAR that never reconciles)."""
    return {(bank, "capital") for bank in _CAP_SKIP_BANKS}


def _has_table(conn: sqlite3.Connection, name: str) -> bool:
    return conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
    ).fetchone() is not None


def _bs_rows(conn, bank, period, kind, stmt):
    return [dict(zip(("hierarchy", "item_name", "amount_tl", "amount_fc", "amount_total"), r))
            for r in conn.execute(
                "SELECT hierarchy, item_name, amount_tl, amount_fc, amount_total "
                "FROM bank_audit_balance_sheet WHERE bank_ticker=? AND period=? "
                "AND kind=? AND statement=? ORDER BY item_order",
                (bank, period, kind, stmt))]


def _pl_rows(conn, bank, period, kind):
    return [dict(zip(("hierarchy", "item_name", "amount"), r))
            for r in conn.execute(
                "SELECT hierarchy, item_name, amount FROM bank_audit_profit_loss "
                "WHERE bank_ticker=? AND period=? AND kind=? ORDER BY item_order",
                (bank, period, kind))]


def _oci_rows(conn, bank, period, kind):
    if not _has_table(conn, "bank_audit_oci"):
        return []
    return [dict(zip(("hierarchy", "item_name", "amount"), r))
            for r in conn.execute(
                "SELECT hierarchy, item_name, amount FROM bank_audit_oci "
                "WHERE bank_ticker=? AND period=? AND kind=? ORDER BY item_order",
                (bank, period, kind))]


def _cf_rows(conn, bank, period, kind):
    if not _has_table(conn, "bank_audit_cash_flow"):
        return []
    return [dict(zip(("hierarchy", "item_name", "amount"), r))
            for r in conn.execute(
                "SELECT hierarchy, item_name, amount FROM bank_audit_cash_flow "
                "WHERE bank_ticker=? AND period=? AND kind=? ORDER BY item_order",
                (bank, period, kind))]


def _equity_rows(conn, bank, period, kind):
    if not _has_table(conn, "bank_audit_equity_change"):
        return []
    cols = (
        "hierarchy", "item_name", "period_type",
        "paid_in_capital", "share_premium", "share_cancellation_profits",
        "other_capital_reserves",
        "oci_not_reclassified_1", "oci_not_reclassified_2", "oci_not_reclassified_3",
        "oci_reclassified_1", "oci_reclassified_2", "oci_reclassified_3",
        "profit_reserves", "prior_period_profit_loss", "period_net_profit_loss",
        "total_equity", "minority_interest", "total_equity_incl_minority",
    )
    return [dict(zip(cols, r))
            for r in conn.execute(
                f"SELECT {','.join(cols)} FROM bank_audit_equity_change "
                "WHERE bank_ticker=? AND period=? AND kind=? ORDER BY period_type, item_order",
                (bank, period, kind))]


def _capital_rows(conn, bank, period, kind):
    if not _has_table(conn, "bank_audit_capital"):
        return []
    has_deductions = any(r[1] == "capital_deductions"
                         for r in conn.execute("PRAGMA table_info(bank_audit_capital)"))
    deductions_sql = "capital_deductions" if has_deductions else "NULL"
    return [dict(zip(
        ("period_type", "cet1_capital", "additional_tier1_capital", "tier1_capital",
         "tier2_capital", "total_capital", "total_rwa",
         "cet1_ratio", "tier1_ratio", "capital_adequacy_ratio", "capital_deductions"), r))
            for r in conn.execute(
                "SELECT period_type, cet1_capital, additional_tier1_capital, tier1_capital, "
                "       tier2_capital, total_capital, total_rwa, "
                f"       cet1_ratio, tier1_ratio, capital_adequacy_ratio, {deductions_sql} "
                "FROM bank_audit_capital WHERE bank_ticker=? AND period=? AND kind=?",
                (bank, period, kind))]


def _liquidity_rows(conn, bank, period, kind):
    if not _has_table(conn, "bank_audit_liquidity"):
        return []
    return [dict(zip(("period_type", "leverage_ratio", "lcr_total", "nsfr"), r))
            for r in conn.execute(
                "SELECT period_type, leverage_ratio, lcr_total, nsfr "
                "FROM bank_audit_liquidity WHERE bank_ticker=? AND period=? AND kind=?",
                (bank, period, kind))]


def _cq_rows(conn, bank, period, kind):
    if not _has_table(conn, "bank_audit_credit_quality"):
        return []
    return [dict(zip(
        ("section", "period_type", "stage1_amount", "stage2_amount",
         "stage3_amount", "total_amount"), r))
            for r in conn.execute(
                "SELECT section, period_type, stage1_amount, stage2_amount, "
                "       stage3_amount, total_amount "
                "FROM bank_audit_credit_quality WHERE bank_ticker=? AND period=? AND kind=?",
                (bank, period, kind))]


def _stages_rows(conn, bank, period, kind):
    if not _has_table(conn, "bank_audit_stages"):
        return []
    return [dict(zip(
        ("period_type", "stage1_amount", "stage2_amount", "stage3_amount", "total_amount",
         "stage1_ecl", "stage2_ecl", "stage3_ecl", "total_ecl",
         "stage1_coverage", "stage2_coverage", "stage3_coverage"), r))
            for r in conn.execute(
                "SELECT period_type, stage1_amount, stage2_amount, stage3_amount, total_amount, "
                "       stage1_ecl, stage2_ecl, stage3_ecl, total_ecl, "
                "       stage1_coverage, stage2_coverage, stage3_coverage "
                "FROM bank_audit_stages WHERE bank_ticker=? AND period=? AND kind=?",
                (bank, period, kind))]


def _npl_movement_rows(conn, bank, period, kind):
    if not _has_table(conn, "bank_audit_npl_movement"):
        return []
    # Read-only audits can open snapshots from before additive migration 0046.
    has_accrual = any(r[1] == "accrual_movement"
                      for r in conn.execute("PRAGMA table_info(bank_audit_npl_movement)"))
    accrual_column = "accrual_movement" if has_accrual else "NULL AS accrual_movement"
    has_other = any(r[1] == "other_movement"
                    for r in conn.execute("PRAGMA table_info(bank_audit_npl_movement)"))
    other_column = "other_movement" if has_other else "NULL AS other_movement"
    # provision + net_balance were stored but never SELECTed, so the table's own
    # second identity (closing − |provision| = net) was unavailable to the
    # validator — free coverage on 2,097/2,097 rows, left on the floor.
    return [dict(zip(
        ("group_code", "period_type", "opening_balance", "additions",
         "transfers_in", "transfers_out", "collections", "write_offs",
         "sold", "fx_diff", "accrual_movement", "other_movement", "closing_balance", "provision", "net_balance"), r))
            for r in conn.execute(
                "SELECT group_code, period_type, opening_balance, additions, "
                "       transfers_in, transfers_out, collections, write_offs, "
                f"       sold, fx_diff, {accrual_column}, {other_column}, closing_balance, provision, net_balance "
                "FROM bank_audit_npl_movement WHERE bank_ticker=? AND period=? AND kind=?",
                (bank, period, kind))]


def _profile_rows(conn, bank, period, kind):
    if not _has_table(conn, "bank_audit_profile"):
        return []
    return [dict(zip(("branches_domestic", "branches_foreign", "branches_total",
                      "personnel"), r))
            for r in conn.execute(
                "SELECT branches_domestic, branches_foreign, branches_total, personnel "
                "FROM bank_audit_profile WHERE bank_ticker=? AND period=? AND kind=?",
                (bank, period, kind))]


def _opinion_rows(conn, bank, period, kind):
    if not _has_table(conn, "bank_audit_opinion"):
        return []
    return [dict(zip(("opinion_type", "is_modified", "report_kind", "basis_text",
                      "auditor"), r))
            for r in conn.execute(
                "SELECT opinion_type, is_modified, report_kind, basis_text, auditor "
                "FROM bank_audit_opinion WHERE bank_ticker=? AND period=? AND kind=?",
                (bank, period, kind))]


def _free_provision_rows(conn, bank, period, kind):
    if not _has_table(conn, "bank_audit_free_provision"):
        return []
    return [dict(zip(("free_provision", "free_provision_prior", "source_page"), r))
            for r in conn.execute(
                "SELECT free_provision, free_provision_prior, source_page "
                "FROM bank_audit_free_provision "
                "WHERE bank_ticker=? AND period=? AND kind=?",
                (bank, period, kind))]


def _prior_year_free_provision(conn, bank, period, kind) -> float | None:
    """Prior-year Q4 current stock independently reprinted by this filing."""
    if not _has_table(conn, "bank_audit_free_provision"):
        return None
    try:
        prior_period = f"{int(period[:4]) - 1}Q4"
    except (TypeError, ValueError):
        return None
    row = conn.execute(
        "SELECT free_provision FROM bank_audit_free_provision "
        "WHERE bank_ticker=? AND period=? AND kind=?",
        (bank, prior_period, kind)).fetchone()
    return None if row is None else row[0]


def _prose_rows(conn, bank, period, kind):
    if not _has_table(conn, "bank_audit_prose"):
        return []
    return [dict(zip(("section", "section_role", "page_start"), r))
            for r in conn.execute(
                "SELECT section, section_role, page_start FROM bank_audit_prose "
                "WHERE bank_ticker=? AND period=? AND kind=? ORDER BY item_order",
                (bank, period, kind))]


def _prior_year_sector_total(conn, bank, period, kind) -> dict | None:
    """This bank's `total` sector row from the PREVIOUS annual report.

    The sector note is annual-only, so the comparator is period-4 (2023Q4 →
    2022Q4), not the previous quarter. Feeds check_loans_by_sector's
    `loans_sector_year_swap` — the only check that can see a wholesale
    comparative-column swap, which foots perfectly and so is invisible to every
    within-partition identity. See the docstring there for the ICBCT case.
    """
    if not _has_table(conn, "bank_audit_loans_by_sector") or not period.endswith("Q4"):
        return None
    try:
        prior = f"{int(period[:4]) - 1}Q4"
    except ValueError:
        return None
    row = conn.execute(
        "SELECT stage2_amount, stage3_amount FROM bank_audit_loans_by_sector "
        "WHERE bank_ticker=? AND period=? AND kind=? AND sector='total' "
        "AND period_type='current'", (bank, prior, kind)).fetchone()
    if not row:
        return None
    return {"stage2_amount": row[0], "stage3_amount": row[1]}


def _loans_sector_rows(conn, bank, period, kind):
    if not _has_table(conn, "bank_audit_loans_by_sector"):
        return []
    return [dict(zip(("sector", "period_type", "stage2_amount", "stage3_amount", "ecl_amount"), r))
            for r in conn.execute(
                "SELECT sector, period_type, stage2_amount, stage3_amount, ecl_amount "
                "FROM bank_audit_loans_by_sector WHERE bank_ticker=? AND period=? AND kind=?",
                (bank, period, kind))]


def _loans_currency_rows(conn, bank, period, kind):
    if not _has_table(conn, "bank_audit_loans_currency"):
        return []
    return [dict(zip(("sector", "period_type", "tl_amount", "fc_amount", "tl_pct", "fc_pct"), r))
            for r in conn.execute(
                "SELECT sector, period_type, tl_amount, fc_amount, tl_pct, fc_pct "
                "FROM bank_audit_loans_currency WHERE bank_ticker=? AND period=? AND kind=?",
                (bank, period, kind))]


_RP_COLS = ("sector", "period_type") + tuple(f"class_{i}" for i in range(1, 18)) + (
    "tl_amount", "fc_amount", "total")


def _risk_profile_rows(conn, bank, period, kind):
    if not _has_table(conn, "bank_audit_risk_profile"):
        return []
    return [dict(zip(_RP_COLS, r))
            for r in conn.execute(
                f"SELECT {', '.join(_RP_COLS)} "
                "FROM bank_audit_risk_profile WHERE bank_ticker=? AND period=? AND kind=?",
                (bank, period, kind))]


def _fx_position_rows(conn, bank, period, kind):
    if not _has_table(conn, "bank_audit_fx_position"):
        return []
    return [dict(zip(
        ("period_type", "currency", "on_bs_assets", "on_bs_liab",
         "net_on_balance", "net_off_balance", "off_bs_receivable",
         "off_bs_payable", "net_position"), r))
            for r in conn.execute(
                "SELECT period_type, currency, on_bs_assets, on_bs_liab, "
                "       net_on_balance, net_off_balance, off_bs_receivable, "
                "       off_bs_payable, net_position "
                "FROM bank_audit_fx_position WHERE bank_ticker=? AND period=? AND kind=?",
                (bank, period, kind))]


def _partition_unit_scale(conn, bank, period, kind) -> int | None:
    """Thousands per printed unit of this filing, as the extraction recorded it."""
    from src.audit_reports.units import UNIT_SCALE, within_sweep

    row = conn.execute(
        "SELECT source_unit FROM bank_audit_extractions "
        "WHERE bank_ticker=? AND period=? AND kind=?", (bank, period, kind)).fetchone()
    scale = UNIT_SCALE.get(row[0] if row else None)
    return 1 if scale is None and within_sweep(period) else scale


def _fx_prior_ye_totals(conn, bank, period, kind) -> dict | None:
    """This bank's current-column TOTAL FX net position from the PREVIOUS
    year-end filing — the independent read the prior column re-prints.

    The currency-risk table's comparative is the prior YEAR-END (31 Dec),
    re-printed unchanged in every interim filing of the following year (the prior
    column is constant across a bank's four quarters, which is how we know it's
    the fixed year-end, not a rolling prior quarter). So for any 2024Qx the prior
    column must equal 2023Q4's current column. Feeds check_fx_position's
    `fx_cross_period` — the external anchor that catches a dropped/mis-mapped
    prior column (TSKB drops the prior net-off row, storing a sign-flipped net
    position that every within-partition identity accepts).
    """
    if not _has_table(conn, "bank_audit_fx_position"):
        return None
    try:
        prior = f"{int(period[:4]) - 1}Q4"
    except ValueError:
        return None
    row = conn.execute(
        "SELECT net_position, net_on_balance, net_off_balance "
        "FROM bank_audit_fx_position WHERE bank_ticker=? AND period=? AND kind=? "
        "AND currency='TOTAL' AND period_type='current'", (bank, prior, kind)).fetchone()
    if not row:
        return None
    return {"net_position": row[0], "net_on_balance": row[1], "net_off_balance": row[2]}


def _repricing_rows(conn, bank, period, kind):
    if not _has_table(conn, "bank_audit_repricing"):
        return []
    return [dict(zip(
        ("period_type", "bucket", "rate_sensitive_assets", "rate_sensitive_liab",
         "gap", "cumulative_gap"), r))
            for r in conn.execute(
                "SELECT period_type, bucket, rate_sensitive_assets, rate_sensitive_liab, "
                "       gap, cumulative_gap "
                "FROM bank_audit_repricing WHERE bank_ticker=? AND period=? AND kind=?",
                (bank, period, kind))]


def _skip_result() -> v.ValidationResult:
    res = v.ValidationResult()
    res.add_skip()
    return res


def _merge_source_capture(
    conn: sqlite3.Connection,
    bank: str,
    period: str,
    kind: str,
    lane: str,
    result: v.ValidationResult,
    actual_row_count: int,
) -> None:
    """Activate source completeness once this partition has been captured."""
    manifest = load_manifest(conn, bank, period, kind, lane)
    if manifest is None:
        return  # historical partition awaiting the capture backfill
    ledger_line_count = ledger_data_row_count = None
    if _has_table(conn, "bank_audit_source_lines"):
        ledger_line_count, ledger_data_row_count = conn.execute(
            "SELECT COUNT(*), COALESCE(SUM(is_data_row), 0) "
            "FROM bank_audit_source_lines WHERE bank_ticker=? AND period=? "
            "AND kind=? AND statement_type=?",
            (bank, period, kind, lane),
        ).fetchone()
    result.merge(v.check_source_capture(
        manifest,
        actual_row_count=actual_row_count,
        ledger_line_count=ledger_line_count,
        ledger_data_row_count=ledger_data_row_count,
    ))
    if lane in {"loans_by_sector", "npl_movement"} and ledger_line_count:
        has_cells = any(r[1] == 'cell_sources_json' for r in conn.execute(
            'PRAGMA table_info(bank_audit_source_lines)'))
        cell_column = 'cell_sources_json' if has_cells else 'NULL AS cell_sources_json'
        source_lines = [dict(zip(("source_page", "line_order", "line_text", "is_data_row", "cell_sources_json"), row)) for row in conn.execute(
            f"SELECT source_page,line_order,line_text,is_data_row,{cell_column} FROM bank_audit_source_lines "
            "WHERE bank_ticker=? AND period=? AND kind=? AND statement_type=? "
            "ORDER BY source_page,line_order", (bank, period, kind, lane))]
        scale = _partition_unit_scale(conn, bank, period, kind)
        if lane == 'loans_by_sector':
            result.merge(v.check_sector_source_cells(
                _loans_sector_rows(conn, bank, period, kind), source_lines, scale))
        else:
            from src.audit_reports.npl_source_validation import check_source_cells

            result.merge(check_source_cells(
                _npl_movement_rows(conn, bank, period, kind), source_lines, scale))



# ---------------------------------------------------------------------------
# Cross-filing facts: the same figure as printed by other filings of the bank.
# ---------------------------------------------------------------------------

_XF_CAPITAL_AMOUNTS = ("cet1_capital", "tier1_capital", "total_capital", "total_rwa")
_XF_CAPITAL_RATIOS = ("cet1_ratio", "tier1_ratio", "capital_adequacy_ratio")
_XF_LIQUIDITY_RATIOS = ("leverage_ratio", "lcr_total", "lcr_fc", "nsfr")

#: (lane, bank, year-end period, kind, metric) where the bank genuinely
#: restated a year-end figure in later filings. Curated from the source PDF
#: only; a width that absorbs restatements would absorb misreads too.
_XF_RESTATED: frozenset[tuple[str, str, str, str, str]] = frozenset({
    # DUNYAK 2024Q1 p.31 prints its 2023 year-end RWA as 572.014 (the total
    # capital figure, repeated); its own p.42 and every other filing print 216.881.
    ("capital", "DUNYAK", "2023Q4", "unconsolidated", "total_rwa"),
    # ICBCT 2023Q4 p.80 opens group IV at 15 ("Önceki Dönem Sonu Bakiyesi 2 15
    # 41,615", repeated in its gross-loans line); 2022Q4 closes it at 181 and
    # the 2023Q1-Q3 filings open at 181. The year-end filing restated it.
    ("npl_movement", "ICBCT", "2022Q4", "unconsolidated", "IV"),
})


def _xf_year_end(period: str) -> str:
    return f"{int(period[:4]) - 1}Q4"


def _xf_next_year(period: str) -> list[str]:
    y = int(period[:4]) + 1
    return [f"{y}Q{q}" for q in range(1, 5)]


def _xf_same_year(period: str) -> list[str]:
    y = int(period[:4])
    return [f"{y}Q{q}" for q in range(1, 5)]


def _xf_unit(conn, bank, period, kind, cache):
    key = (bank, period, kind)
    if key not in cache:
        cache[key] = _partition_unit_scale(conn, bank, period, kind) or 1
    return cache[key]


def _xf_ratio_lane(conn, table, lane, metrics, amounts, bank, period, kind):
    """Lanes whose prior column is the prior year-end (capital, liquidity)."""
    if not _has_table(conn, table):
        return []
    cols = [c for c in (*amounts, *metrics)
            if any(r[1] == c for r in conn.execute(f"PRAGMA table_info({table})"))]
    ye = _xf_year_end(period)
    years = sorted({ye, *_xf_same_year(period), *_xf_next_year(period)})
    rows = {(r[0], r[1]): dict(zip(cols, r[2:])) for r in conn.execute(
        f"SELECT period, period_type, {', '.join(cols)} FROM {table} "
        f"WHERE bank_ticker=? AND kind=? AND period IN ({','.join('?' * len(years))})",
        (bank, kind, *years))}
    units: dict = {}
    me = (period, "prior"), (period, "current")
    facts = []
    for col in cols:
        ratio = col not in amounts
        # Fact 1: the prior year-end, which this filing prints as its prior column.
        own = rows.get(me[0], {}).get(col)
        if (lane, bank, ye, kind, col) not in _XF_RESTATED:
            others = [(f"{ye} current", rows.get((ye, "current"), {}).get(col),
                       _xf_unit(conn, bank, ye, kind, units))]
            others += [(f"{p} prior", rows.get((p, "prior"), {}).get(col),
                        _xf_unit(conn, bank, p, kind, units))
                       for p in _xf_same_year(period) if p != period]
            facts.append({"node": f"{lane}.{col} [prior = {ye}]", "own": own,
                          "others": others, "ratio": ratio,
                          "unit": _xf_unit(conn, bank, period, kind, units)})
        # Fact 2: a year-end filing's current column, reprinted next year.
        if period.endswith("Q4") and (lane, bank, period, kind, col) not in _XF_RESTATED:
            own = rows.get(me[1], {}).get(col)
            others = [(f"{p} prior", rows.get((p, "prior"), {}).get(col),
                       _xf_unit(conn, bank, p, kind, units)) for p in _xf_next_year(period)]
            facts.append({"node": f"{lane}.{col} [current, reprinted next year]",
                          "own": own, "others": others, "ratio": ratio,
                          "unit": _xf_unit(conn, bank, period, kind, units)})
    return facts


def _xf_npl(conn, bank, period, kind):
    """NPL movement is YTD: opening = last year-end's closing, per group."""
    if not _has_table(conn, "bank_audit_npl_movement"):
        return []
    ye = _xf_year_end(period)
    years = sorted({ye, *_xf_same_year(period), *_xf_next_year(period)})
    rows = {(r[0], r[1]): (r[2], r[3]) for r in conn.execute(
        "SELECT period, group_code, opening_balance, closing_balance "
        "FROM bank_audit_npl_movement WHERE bank_ticker=? AND kind=? "
        f"AND period_type='current' AND period IN ({','.join('?' * len(years))})",
        (bank, kind, *years))}
    units: dict = {}
    facts = []
    groups = sorted({g for (p, g) in rows if p == period})
    for g in groups:
        own_open, own_close = rows[(period, g)]
        if ("npl_movement", bank, ye, kind, g) not in _XF_RESTATED:
            others = [(f"{ye} closing", rows.get((ye, g), (None, None))[1],
                       _xf_unit(conn, bank, ye, kind, units))]
            others += [(f"{p} opening", rows.get((p, g), (None, None))[0],
                        _xf_unit(conn, bank, p, kind, units))
                       for p in _xf_same_year(period) if p != period]
            facts.append({"node": f"npl group {g} opening [= {ye} closing]", "own": own_open,
                          "others": others, "unit": _xf_unit(conn, bank, period, kind, units)})
        if period.endswith("Q4") and ("npl_movement", bank, period, kind, g) not in _XF_RESTATED:
            others = [(f"{p} opening", rows.get((p, g), (None, None))[0],
                       _xf_unit(conn, bank, p, kind, units)) for p in _xf_next_year(period)]
            facts.append({"node": f"npl group {g} closing [next year's opening]",
                          "own": own_close, "others": others,
                          "unit": _xf_unit(conn, bank, period, kind, units)})
    return facts


def _xf_cash_flow(conn, bank, period, kind):
    """A YTD cash-flow statement opens (VI) on last year-end's closing cash (VII)."""
    if not _has_table(conn, "bank_audit_cash_flow"):
        return []
    ye = _xf_year_end(period)
    spine = {}
    for p in sorted({ye, *_xf_same_year(period), *_xf_next_year(period)}):
        if (bank, p, kind) in _CF_SKIP:
            continue
        rows = _cf_rows(conn, bank, p, kind)
        if rows:
            spine[p] = v._pl_spine(rows)
    if period not in spine:
        return []
    units: dict = {}
    facts = []
    if ("cash_flow", bank, ye, kind, "VI") not in _XF_RESTATED:
        others = [(f"{ye} VII", spine.get(ye, {}).get(7), _xf_unit(conn, bank, ye, kind, units))]
        others += [(f"{p} VI", spine.get(p, {}).get(6), _xf_unit(conn, bank, p, kind, units))
                   for p in _xf_same_year(period) if p != period]
        facts.append({"node": f"CF VI opening cash [= {ye} closing]",
                      "own": spine[period].get(6), "others": others,
                      "unit": _xf_unit(conn, bank, period, kind, units)})
    if period.endswith("Q4") and ("cash_flow", bank, period, kind, "VII") not in _XF_RESTATED:
        others = [(f"{p} VI", spine.get(p, {}).get(6), _xf_unit(conn, bank, p, kind, units))
                  for p in _xf_next_year(period)]
        facts.append({"node": "CF VII closing cash [next year's opening]",
                      "own": spine[period].get(7), "others": others,
                      "unit": _xf_unit(conn, bank, period, kind, units)})
    return facts


# Equity-change failures that are the FILING's own arithmetic, each verified
# 2026-12-11 against the printed page. Value-bound, not a lane skip: a failure is
# waived only when its check, node, expected AND actual all equal the reviewed
# entry, so a re-extraction that changes any operand fails again, and every
# other check in the partition still runs. Waived checks count as skipped.
# (NEVER for a dropped or misread cell: each entry says why the print is wrong.)
_EQ_CURRENT_CLOSE = "current: closing = III+IV+…+XI (total_equity col)"
_EQ_PRIOR_CLOSE = "prior: closing = III+IV+…+XI (total_equity col)"
_EQ_OCI = "equity row IV total == OCI III (total comprehensive income)"
_EQ_SOURCE_DEFECTS: dict[tuple[str, str, str], frozenset[tuple[str, str, float, float]]] = {
    # ANADOLU 2025Q1 unco p.13 (and reprinted as 2026Q1's prior block, p.13):
    # row III prints "-" under prior-period profit where row I prints 5,305,393,
    # yet keeps the total 17,127,741 = I + II. Σ printed components 11,822,348 ≠
    # 17,127,741, so the row does not foot and is not stored; closing 19,098,134
    # = 17,127,741 + IV 1,970,393 holds on the printed totals.
    ("ANADOLU", "2025Q1", "unconsolidated"): frozenset({
        ("eq_col_chain", _EQ_CURRENT_CLOSE, 19098134.0, 1970393.0)}),
    ("ANADOLU", "2026Q1", "unconsolidated"): frozenset({
        ("eq_col_chain", _EQ_PRIOR_CLOSE, 19098134.0, 1970393.0)}),
    # ATBANK 2023Q4 unco: equity IV foots (239,360 - 3,682 - 84,648 + 156,657 =
    # 307,687) and closing = III + IV; the OCI statement prints its total
    # "(307,687)" against I + II = +307,687 (see _OCI_SKIP).
    ("ATBANK", "2023Q4", "unconsolidated"): frozenset({
        ("eq_oci_cross", _EQ_OCI, -307687.0, 307687.0)}),
    # EMLAK 2023Q3 cons p.16, prior block: closing components 1,026,915 + 33,186
    # - 1,411 + 1,441,932 + 630,721 + 1,461,798 = 4,593,141 against the printed
    # total 4,597,857, while the total column foots (1,728,750 + 2,862,835 +
    # 6,302 - 30 = 4,597,857).
    ("EMLAK", "2023Q3", "consolidated"): frozenset({
        ("eq_row_sum", "prior row 'Dönem Sonu Bakiyesi (III+IV+…...+X+XI)': total ≠ Σ components",
         4597857.0, 4593141.0)}),
    # EMLAK 2024Q4 cons p.19 current block (reprinted as 2025Q4 cons prior,
    # p.21): row 2.2 repeats row I's last five cells, row III prints 8,727,481
    # (the period's profit) and total 7,797,831 ≠ I 10,432,245, and row IV
    # prints its components but "-" for profit and both totals. The closing row
    # 18,230,076 is the only consistent line; OCI III is 7,803,703.
    ("EMLAK", "2024Q4", "consolidated"): frozenset({
        ("eq_row_sum", "current row 'Muhasebe Politikasında Yapılan Değişikliklerin Etk': total ≠ Σ components",
         10432245.0, 8582572.0),
        ("eq_row_sum", "current row 'Yeni Bakiye (I+II)': total ≠ Σ components", 7797831.0, 10577154.0),
        ("eq_row_sum", "current row 'Toplam Kapsamlı Gelir*': total ≠ Σ components", 0.0, -929650.0),
        ("eq_col_chain", "current: III = I + II (total_equity col)", 7797831.0, 10432245.0),
        ("eq_col_chain", _EQ_CURRENT_CLOSE, 18230076.0, 7797831.0),
        ("eq_oci_cross", _EQ_OCI, 7803703.0, 0.0)}),
    ("EMLAK", "2025Q4", "consolidated"): frozenset({
        ("eq_row_sum", "prior row 'Muhasebe Politikasında Yapılan Değişikliklerin Etk': total ≠ Σ components",
         10432245.0, 8582572.0),
        ("eq_row_sum", "prior row 'Yeni Bakiye (I+II)': total ≠ Σ components", 7797831.0, 10577154.0),
        ("eq_row_sum", "prior row 'Toplam Kapsamlı Gelir': total ≠ Σ components", 0.0, -929650.0),
        ("eq_col_chain", "prior: III = I + II (total_equity col)", 7797831.0, 10432245.0),
        ("eq_col_chain", _EQ_PRIOR_CLOSE, 18230076.0, 7797831.0)}),
    # EMLAK 2024Q4 unco p.19: equity IV foots (-15,709 - 988,442 + 74,501 +
    # 8,700,731 = 7,771,081), OCI foots (8,700,731 - 923,778 = 7,776,953); the
    # two statements disagree on the not-reclassified OCI (-15,709 vs OCI 2.1
    # -9,837), a 5,872 difference between the bank's own statements.
    ("EMLAK", "2024Q4", "unconsolidated"): frozenset({
        ("eq_oci_cross", _EQ_OCI, 7776953.0, 7771081.0)}),
    # HAYATK 2023Q3 unco, prior block: row III prints 24,810 profit and
    # total 1,524,810 although I is 1,500,000 and II is nil; 24,810 is row IV
    # repeated. Closing 1,524,810 = I + IV.
    ("HAYATK", "2023Q3", "unconsolidated"): frozenset({
        ("eq_col_chain", "prior: III = I + II (total_equity col)", 1524810.0, 1500000.0),
        ("eq_col_chain", _EQ_PRIOR_CLOSE, 1524810.0, 1549620.0)}),
    # ICBCT 2023Q2 cons p.15: row IV components -1,323 + 32,411 + 1,478,869 =
    # 1,509,957 (= OCI III) but the printed total is 1,517,054; the closing
    # 4,646,722 = 3,137,238 + 1,509,957 - 473 uses the components' figure.
    ("ICBCT", "2023Q2", "consolidated"): frozenset({
        ("eq_row_sum", "current row 'Toplam Kapsamlı Gelir': total ≠ Σ components", 1517054.0, 1509957.0),
        ("eq_col_chain", _EQ_CURRENT_CLOSE, 4646722.0, 4653819.0),
        ("eq_oci_cross", _EQ_OCI, 1509957.0, 1517054.0)}),
    # TOMK 2024Q1 unco p.14: the closing OCI cell prints 1,288 for (1,099) +
    # (189) = (1,288), so components sum to 1,573,680 against 1,571,104 (a
    # 2,576 = 2 × 1,288 sign slip). The OCI total prints 97,419 for I + II =
    # -97,419 (see _OCI_SKIP).
    ("TOMK", "2024Q1", "unconsolidated"): frozenset({
        ("eq_row_sum", "current row 'Dönem Sonu Bakiyesi (III+IV……+X+XI)': total ≠ Σ components",
         1571104.0, 1573680.0),
        ("eq_oci_cross", _EQ_OCI, 97419.0, -97419.0)}),
    # TOMK 2024Q2 unco p.14: row III prints "-" where row I prints (1,099) and
    # a total of 1,669,622 = I + 1,099, so III ≠ I + II by 1,099 and the closing
    # (printed 1,771,740) is 1,099 below III + IV + V.
    ("TOMK", "2024Q2", "unconsolidated"): frozenset({
        ("eq_col_chain", "current: III = I + II (total_equity col)", 1669622.0, 1668523.0),
        ("eq_col_chain", _EQ_CURRENT_CLOSE, 1771740.0, 1772839.0)}),
    # ALBRK 2025Q1 unco p.16 (BDDK Turkish copy): row 11.2 components 3,865,701
    # + (3,879,403) = (13,702) and row 11.3 prints 13,702, but both totals print
    # 13,072 (digits transposed). Row XI foots on the components (3,865,701 +
    # 13,702 - 4,310,448 = -431,045) and the closing row foots.
    ("ALBRK", "2025Q1", "unconsolidated"): frozenset({
        ("eq_row_sum", "current row 'Yedeklere Aktarılan Tutarlar': total ≠ Σ components",
         -13072.0, -13702.0),
        ("eq_row_sum", "current row 'Diğer': total ≠ Σ components", 13072.0, 13702.0)}),
}


# Capital tables whose printed total own funds contradicts the filing's own
# bridge and ratio, keyed like _EQ_SOURCE_DEFECTS; exact matches only.
_CAP_SOURCE_DEFECTS: dict[tuple[str, str, str], frozenset[tuple[str, str, float, float]]] = {
    # ZIRAATK 2026Q2 cons p41 (Milyon TL): "Ana Sermaye ve Katkı Sermaye Toplamı
    # 76.844" less "Kurulca belirlenecek diğer hesaplar 48" is 76,796, and the
    # printed CAR 16,43% × RWA 467.569 is 76,798-76,845; yet the closing "Toplam
    # Özkaynak" prints 77.085 (16.49%). The prior column bridges (74.121 − 14 =
    # 74.107). Stored as printed; Tier1 + Tier2 = 76,844.
    ("ZIRAATK", "2026Q2", "consolidated"): frozenset({
        ("cap_composition", "Total Capital = Tier1 + Tier2", 77085000.0, 76844000.0)}),
}


# Off-balance misprints, same exact-failure waiver as the two dicts above.
_OB_SOURCE_DEFECTS: dict[tuple[str, str, str], frozenset[tuple[str, str, float, float]]] = {
    # ZIRAATD 2025Q2 unco p.11 (BDDK copy BDREki-160-SOLO-2025-06, checked
    # 2026-12-20): "B. EMANET VE REHİNLİ KIYMETLER (IV+V+VI)" prints 157 and its
    # child "4.6 İhracına Aracı Olunan Kıymetler" prints 157, but the roman between
    # them, "IV. EMANET KIYMETLER", prints "-". The filer left IV blank; stored as
    # printed (never fill a figure the source does not print).
    ("ZIRAATD", "2025Q2", "unconsolidated"): frozenset({
        ("hierarchy_sum", "IV. EMANET KIYMETLER", 0.0, 157.0),
        ("off_balance_b_block", "B. block vs Σ romans IV+V+VI", 157.0, 0.0)}),
}


def _waive_reviewed_failures(result: "v.ValidationResult",
                             reviewed: frozenset[tuple[str, str, float, float]] | None
                             ) -> "v.ValidationResult":
    """Turn exactly-matching reviewed source-defect failures into skips."""
    if not reviewed or not result.failed:
        return result
    kept = []
    for failure in result.failures:
        key = (failure["check"], failure["node"], failure["expected"], failure["actual"])
        if key in reviewed:
            result.failed -= 1
            result.checked -= 1
            result.skipped += 1
        else:
            kept.append(failure)
    result.failures = kept
    return result


def revalidate_partition(conn, bank: str, period: str, kind: str) -> dict[str, "v.ValidationResult"]:
    """Recompute ALL validation checks for one partition from its STORED rows
    (no PDF re-read). Returns the per-statement results dict — the caller persists
    it via `validator.upsert_validation`. Shared by the full revalidate pass and
    by reextract_statement.py's inline validation, so the two stay byte-identical.

    Every rounding floor is widened to the filing's printed unit (see
    validator._PRINTED_UNIT): a filing in millions rounds each cell to 1,000."""
    with v.printed_unit(_partition_unit_scale(conn, bank, period, kind)):
        return _revalidate_partition(conn, bank, period, kind)


def _revalidate_partition(conn, bank: str, period: str, kind: str) -> dict[str, "v.ValidationResult"]:
    assets = _bs_rows(conn, bank, period, kind, "assets")
    liab   = _bs_rows(conn, bank, period, kind, "liabilities")
    off_bs = _bs_rows(conn, bank, period, kind, "off_balance")
    pl     = _pl_rows(conn, bank, period, kind)
    oci    = _oci_rows(conn, bank, period, kind)
    cf     = _cf_rows(conn, bank, period, kind)
    eq     = _equity_rows(conn, bank, period, kind)

    pl_result = (_skip_result() if (bank, period, kind) in _PL_SKIP
                 else v.check_profit_loss(
                     pl, None if (bank, period, kind) in _PL_BOTTOMLINE_SKIP else liab))
    cf_result = (_skip_result() if (bank, period, kind) in _CF_SKIP
                 else v.check_cash_flow(cf))
    unit_scale = _partition_unit_scale(conn, bank, period, kind)
    results: dict[str, v.ValidationResult] = {
        "assets":      v.validate_statement(assets, unit_scale=unit_scale),
        "liabilities": v.validate_statement(liab, unit_scale=unit_scale),
        "cross":       v.check_cross_statement(assets, liab),
        "profit_loss": pl_result,
        "off_balance": v.validate_off_balance(off_bs, unit_scale=unit_scale),
        "oci":         (_skip_result() if (bank, period, kind) in _OCI_SKIP
                        else v.check_oci(oci, pl)),
        "cash_flow":   cf_result,
        "equity_change": v.check_equity_change(eq, oci_rows=oci,
                                                liabilities=liab, period=period,
                                                bank_ticker=bank, kind=kind),
    }

    # Capital — skip known false-positive banks/partitions
    cap_rows = _capital_rows(conn, bank, period, kind)
    if bank in _CAP_SKIP_BANKS or (bank, period, kind) in _CAP_SKIP:
        results["capital"] = _skip_result()
    else:
        results["capital"] = v.check_capital(cap_rows)

    liquidity_rows = _liquidity_rows(conn, bank, period, kind)
    results["liquidity"] = (
        _skip_result() if (bank, period, kind) in _LIQ_SKIP
        else v.check_liquidity(liquidity_rows))
    cq_rows  = _cq_rows(conn, bank, period, kind)
    npl_rows = _npl_movement_rows(conn, bank, period, kind)
    results["credit_quality"] = (_skip_result() if (bank, period, kind) in _CQ_SKIP
                                 else v.check_credit_quality(cq_rows, npl_rows))
    # `assets` carries the balance sheet's own loan book (row 2.1) — the only
    # independent read on the IFRS-9 stage table's denominator. Already in scope,
    # so no extra query; same shape as check_equity_change's `liabilities=liab`.
    results["stages"]         = v.check_stages(
        _stages_rows(conn, bank, period, kind), bs_loans=assets)
    # The authoritative period-end NPL by BRSA group (III/IV/V), from the
    # credit-quality table. check_npl_movement uses it two ways: to skip (not
    # fail) a roll-forward that doesn't tie only because of an unmodeled flow,
    # and — unconditionally — to reconcile the movement closing against it.
    _gross = next((r for r in cq_rows if r.get("section") == "npl_brsa_gross"
                   and r.get("period_type") == "current"), None)
    _gbg = ({"III": _gross.get("stage1_amount"), "IV": _gross.get("stage2_amount"),
             "V": _gross.get("stage3_amount")} if _gross else None)
    results["npl_movement"]   = v.check_npl_movement(npl_rows, gross_by_group=_gbg)
    sector_rows = _loans_sector_rows(conn, bank, period, kind)
    results["loans_by_sector"] = (
        _skip_result() if (bank, period, kind) in _LBS_SKIP
        else v.check_loans_by_sector(sector_rows,
                                     prior_year_total=_prior_year_sector_total(
                                         conn, bank, period, kind)))
    lc_rows = _loans_currency_rows(conn, bank, period, kind)
    results["loans_currency"] = v.check_loans_currency(
        lc_rows, unit_scale=_partition_unit_scale(conn, bank, period, kind))
    results["risk_profile"] = v.check_risk_profile(
        _risk_profile_rows(conn, bank, period, kind))
    # prior_ye_totals drives the cross-period anchor; withhold it (only) for the
    # curated genuine-restatement / defective-comparative partitions so footing
    # and completeness still run.
    _fx_ye = (None if (bank, period, kind) in _FX_XPERIOD_SKIP
              else _fx_prior_ye_totals(conn, bank, period, kind))
    _fx_scales = None
    if _fx_ye is not None:
        _fx_scales = (_partition_unit_scale(conn, bank, period, kind),
                      _partition_unit_scale(conn, bank, f"{int(period[:4]) - 1}Q4", kind))
    fx_rows = _fx_position_rows(conn, bank, period, kind)
    results["fx_position"] = (
        _skip_result() if (bank, period, kind) in _FX_SKIP
        else v.check_fx_position(fx_rows,
                                 prior_ye_totals=_fx_ye, unit_scales=_fx_scales))
    repricing_rows = _repricing_rows(conn, bank, period, kind)
    results["repricing"]      = (
        _skip_result() if (bank, period, kind) in _RP_SKIP
        else v.check_repricing(
            repricing_rows,
            check_prior=(bank, period, kind) not in _RP_PRIOR_SKIP))

    # Once a partition has source evidence, completeness is part of the lane's
    # existing verdict (and therefore its overwrite/coverage gate). Partitions
    # without a manifest are historical and remain unchanged until backfilled.
    for _lane, _rows in (
        ("equity_change", eq),
        ("loans_by_sector", sector_rows),
        ("loans_currency", lc_rows),
        ("npl_movement", npl_rows),
        ("credit_quality", cq_rows),
        ("capital", cap_rows),
        ("liquidity", liquidity_rows),
        ("fx_position", fx_rows),
        ("repricing", repricing_rows),
    ):
        _merge_source_capture(
            conn, bank, period, kind, _lane, results[_lane], len(_rows))
    # The bank's OTHER filing for the same quarter. A consolidated group contains
    # the parent, so cons >= unco on branches and staff is arithmetic, not a
    # heuristic — and it is the only independent read this lane has (there is no
    # footing in a table of counts). Same shape as bs_loans=assets above.
    _other = "unconsolidated" if kind == "consolidated" else "consolidated"
    results["profile"] = v.check_profile(
        _profile_rows(conn, bank, period, kind),
        counterpart=_profile_rows(conn, bank, period, _other), kind=kind)
    opinion_rows = _opinion_rows(conn, bank, period, kind)
    results["audit_opinion"] = v.check_audit_opinion(opinion_rows)
    results["free_provision"] = v.check_free_provision(
        _free_provision_rows(conn, bank, period, kind),
        opinion_rows=opinion_rows,
        prior_year_current=_prior_year_free_provision(conn, bank, period, kind),
    )
    results["prose"] = v.check_prose(_prose_rows(conn, bank, period, kind))
    # The same figure printed by the bank's other filings (see
    # validator.check_cross_filing). Merged into the owning lane so a disagreement
    # is that lane's failure, gates its overwrite and reaches coverage.
    if (bank, period, kind) not in _CAP_SKIP and bank not in _CAP_SKIP_BANKS:
        results["capital"].merge(v.check_cross_filing(_xf_ratio_lane(
            conn, "bank_audit_capital", "capital", _XF_CAPITAL_RATIOS, _XF_CAPITAL_AMOUNTS,
            bank, period, kind), "xfiling_capital"))
    if (bank, period, kind) not in _LIQ_SKIP:
        results["liquidity"].merge(v.check_cross_filing(_xf_ratio_lane(
            conn, "bank_audit_liquidity", "liquidity", _XF_LIQUIDITY_RATIOS, (),
            bank, period, kind), "xfiling_liquidity"))
    results["npl_movement"].merge(v.check_cross_filing(
        _xf_npl(conn, bank, period, kind), "xfiling_npl"))
    if (bank, period, kind) not in _CF_SKIP:
        results["cash_flow"].merge(v.check_cross_filing(
            _xf_cash_flow(conn, bank, period, kind), "xfiling_cash_flow"))
    results["equity_change"] = _waive_reviewed_failures(
        results["equity_change"], _EQ_SOURCE_DEFECTS.get((bank, period, kind)))
    results["capital"] = _waive_reviewed_failures(
        results["capital"], _CAP_SOURCE_DEFECTS.get((bank, period, kind)))
    results["off_balance"] = _waive_reviewed_failures(
        results["off_balance"], _OB_SOURCE_DEFECTS.get((bank, period, kind)))
    return results


def revalidate_all(conn, progress: bool = False) -> tuple[int, int]:
    """Recompute + persist bank_audit_validation for EVERY partition from its stored
    data rows with the current validator code. Returns (n_partitions, n_failing).
    Shared by this script's CLI and by sync_audit_expected (so the coverage spine is
    always built from current-code verdicts, never the snapshot's frozen ones)."""
    # Union all table sources so even partitions without BS data get checked
    # (in practice all extracted partitions have BS rows, but be safe).
    parts_query = "SELECT DISTINCT bank_ticker, period, kind FROM bank_audit_balance_sheet"
    for tbl in dict.fromkeys(st.table for st in registry.REGISTRY):
        if tbl == "bank_audit_balance_sheet":
            continue
        if _has_table(conn, tbl):
            parts_query += f" UNION SELECT bank_ticker, period, kind FROM {tbl}"

    parts = conn.execute(parts_query).fetchall()
    failed_parts = 0
    for n, (bank, period, kind) in enumerate(sorted(parts), 1):
        results = revalidate_partition(conn, bank, period, kind)
        v.upsert_validation(conn, bank, period, kind, results)
        # The derived P&L role map rides along: same stored rows, same pass, so
        # bank_audit_pl_roles can never disagree with the validation about which
        # row is the period-net. Consumers join it instead of hardcoding an
        # ordinal (see schema.py).
        v.upsert_pl_roles(conn, bank, period, kind, _pl_rows(conn, bank, period, kind))
        if any(r.failed for r in results.values()):
            failed_parts += 1
        if progress and n % 200 == 0:
            print(f"[revalidate] {n}/{len(parts)}", flush=True)
    conn.commit()
    return len(parts), failed_parts


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=str(REPO / "data" / "bank_audit.db"))
    args = ap.parse_args()
    conn = sqlite3.connect(args.db)
    # A snapshot pulled from R2 predates any table added since it was written —
    # bank_audit_pl_roles is written below, so make sure it exists first. The DDL
    # is all CREATE ... IF NOT EXISTS, so this is idempotent.
    init_schema(conn)
    total, failed_parts = revalidate_all(conn, progress=True)
    print(f"[revalidate] {total} partitions revalidated; "
          f"{failed_parts} with failing identity checks")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
