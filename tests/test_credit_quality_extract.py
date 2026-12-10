"""Credit-quality extractor unit tests — the two page-level readers that decide
whether a (bank, period) lands in the coverage matrix at all.

Both cases here were real coverage defects found on 2026-07-16 (see
docs/knowledge/audit-credit-quality-coverage-fix-2026-07-16.md):
  * the ₺1bn Stage-1 floor silently excluded every bank whose loan book is
    smaller than the floor (the new digital banks);
  * a '-' in the Toplam column was stored as a fabricated 0.0.
"""
from __future__ import annotations

import pytest

pytest.importorskip("fitz")  # credit_quality is fitz-only

from src.audit_reports.credit_quality import (  # noqa: E402
    _extract_from_page,
    _extract_loans_by_stage_from_page,
    _extract_npl_brsa_from_page,
    extract,
)

# A ZIRAATD/TOMK-shaped §7.2 block: real section title, ₺308m book — two orders
# of magnitude below the default ₺1bn Stage-1 floor.
_SMALL_BANK_S12 = "\n".join([
    "7.2. Standart Nitelikli ve Yakın İzlemedeki (Birinci ve İkinci Grup Krediler) İle Yeniden",
    "Yapılandırılan Yakın İzlemedeki Kredilere İlişkin Bilgiler",
    "Cari Dönem Yakın İzlemedeki Krediler",
    "Nakdi Krediler Krediler Almayanlar Değişiklik Finansman",
    "İhtisas Dışı Krediler 308.232 248 - -",
    "Tüketici Kredileri 271.542 248 - -",
    "Kredi Kartları 36.690 - - -",
    "Toplam 308.232 248 - -",
])

# SKBNK 2024Q4 p89 — a §4 credit-risk table. Its column header says "Loans Under
# Follow-Up", so it matches the loose Stage-2 phrase, but it names no standard-
# loan portfolio. It sits 22 pages BEFORE the real §7.2 table, so admitting it
# would win the first-wins dedup and replace a ₺56bn Stage 1 with ₺893m.
_S4_RISK_TABLE = "\n".join([
    "c.4.3. Exposures provisioned against by major regions and sectors (cont'd)",
    "Current Period Loans Under Follow-Up Stage 3 Provisions Write-Offs",
    "Agricultural 100,894 79,829 -",
    "Manufacturing 167,171 88,551 -",
    "Construction 226,673 218,514 -",
    "Total 893,026 622,569 -",
])


def test_small_bank_below_floor_is_skipped_by_default():
    """Default pass keeps the ₺1bn floor — a ₺308m book yields nothing."""
    assert _extract_loans_by_stage_from_page(1, _SMALL_BANK_S12) == []


def test_small_bank_extracted_by_section_title_fallback():
    """The fallback drops the floor and anchors on the §7.2 title instead."""
    rows = _extract_loans_by_stage_from_page(
        1, _SMALL_BANK_S12, require_section_title=True, min_stage1=1)
    assert len(rows) == 1
    r = rows[0]
    assert r.section == "loans_by_stage"
    assert r.stage1 == 308_232
    assert r.stage2 == 248
    assert r.total == 308_480  # foots to the balance-sheet loan line


def test_s4_follow_up_table_rejected_even_without_the_floor():
    """The §4 risk table names no standard-loan portfolio, so the section-title
    anchor rejects it on structure — the floor is not what keeps it out."""
    assert _extract_loans_by_stage_from_page(
        1, _S4_RISK_TABLE, require_section_title=True, min_stage1=1) == []


def test_nil_total_row_is_not_rescued():
    """A genuinely empty §7.2 table (TOMK's nil prior period) stays out rather
    than landing as a row of zeros."""
    nil = _SMALL_BANK_S12.replace("Toplam 308.232 248 - -", "Toplam - - - -")
    assert _extract_loans_by_stage_from_page(
        1, nil, require_section_title=True, min_stage1=1) == []


# --- the dash-in-Toplam case (DUNYAK 2026Q1 note 8.4) ----------------------
def _lease_ecl_page(total_cell: str) -> str:
    return "\n".join([
        "8.4. Finansal kiralama alacaklarının TFRS9'a göre karşılık değişimleri:",
        "1. Aşama 2. Aşama 3. Aşama Toplam",
        "Önceki dönem sonu bakiye 2.234 9.331 - 11.565",
        "Dönem İçi İlave 15.289 760 - 16.049",
        f"Dönem Sonu Bakiyesi 10.091 17.523 - {total_cell}",
    ])


def test_dash_total_with_nonnil_stages_is_not_disclosed():
    """A nil total beside non-nil stages is arithmetically impossible, so the
    bank omitted it — record None, never a fabricated 0."""
    rows = _extract_from_page(1, _lease_ecl_page("-"))
    assert len(rows) == 1
    r = rows[0]
    assert (r.stage1, r.stage2, r.stage3) == (10_091, 17_523, 0)
    assert r.total is None


def test_stated_total_is_kept_verbatim():
    """The same row with the total the bank should have printed stays a value."""
    rows = _extract_from_page(1, _lease_ecl_page("27.614"))
    assert rows[0].total == 27_614


def test_all_nil_row_keeps_zero_total():
    """A dash total whose stages are ALSO nil is a genuine zero, not an
    omission — it must stay 0.0 rather than degrade to None."""
    page = "\n".join([
        "1. Aşama 2. Aşama 3. Aşama Toplam",
        "Dönem Sonu Bakiyesi - - - -",
    ])
    rows = _extract_from_page(1, page)
    assert len(rows) == 1
    assert rows[0].total == 0.0


@pytest.mark.parametrize(
    ("gross", "provision", "net", "expected"),
    [
        ("4 13 74", "4 12 72", "- 1 2", (91, 88, 3)),  # HSBC 2026Q2
        ("90 28 -", "18 14 -", "72 14 -", (118, 32, 86)),  # COLENDI 2026Q2
        ("- - -", "- - -", "- - -", (0, 0, 0)),
    ],
)
def test_small_npl_closing_balances_do_not_require_thousands_separator(
    gross, provision, net, expected,
):
    """The Milyon TL switch made genuine gross/net rows short integers.

    A printed all-dash balance is nil; an absent balance remains missing.
    """
    page = "\n".join([
        "III. Grup IV. Grup V. Grup",
        "Cari Dönem",
        "Dönem İçinde İntikal (+) 900 28 -",
        f"Dönem Sonu Bakiyesi: 30 Haziran 2026 {gross}",
        f"Karşılık (-) {provision}",
        f"Bilançodaki Net Bakiyesi {net}",
    ])
    rows = _extract_npl_brsa_from_page(1, page)
    by_section = {r.section: r for r in rows}
    assert tuple(by_section[f"npl_brsa_{section}"].total
                 for section in ("gross", "provision", "net")) == expected


def test_small_npl_movement_is_not_promoted_to_missing_gross_balance():
    page = "\n".join([
        "III. Grup IV. Grup V. Grup",
        "Cari Dönem",
        "Dönem İçinde İntikal (+) 14 - 1",
        "Karşılık (-) 4 12 72",
    ])
    rows = _extract_npl_brsa_from_page(1, page)
    assert [r.section for r in rows] == ["npl_brsa_provision"]


def test_small_closing_balance_beats_large_negative_npl_movement():
    """TFKB prior-period closing used to lose to a signed transfer row."""
    page = "\n".join([
        "III. Grup IV. Grup V. Grup",
        "Önceki Dönem",
        "Diğer Donuk Alacak Hesaplarına Çıkış (-) (1,377) (922) -",
        "Dönem Sonu Bakiyesi (***) 753 662 983",
        "Özel Karşılık (-) (485) (402) (790)",
        "Bilançodaki Net Bakiyesi 268 260 193",
    ])
    rows = _extract_npl_brsa_from_page(1, page)
    gross = next(r for r in rows if r.section == "npl_brsa_gross")
    assert (gross.period_type, gross.stage1, gross.stage2, gross.stage3) == (
        "prior", 753, 662, 983)


def test_million_npl_columns_are_not_merged_as_split_digits():
    """TSKB's adjacent 48 and 3.834 are different BRSA groups."""
    page = "\n".join([
        "III. Grup IV. Grup V. Grup",
        "Cari Dönem",
        "Dönem Sonu Bakiyesi 48 3.834 1.805",
        "Karşılık (-) 29 2.377 1.805",
        "Bilançodaki Net Bakiyesi 19 1.457 -",
    ])
    rows = _extract_npl_brsa_from_page(1, page, unit_scale=1000)
    gross = next(r for r in rows if r.section == "npl_brsa_gross")
    assert (gross.stage1, gross.stage2, gross.stage3, gross.total) == (48, 3834, 1805, 5687)
    assert next(r for r in rows if r.section == "npl_brsa_net").total == 1476


def test_date_labelled_small_npl_close_is_scoped_to_provision():
    """ALNTF prints dates instead of opening/closing balance labels."""
    page = "\n".join([
        "III. Grup IV. Grup V. Grup",
        "31 Aralık 2025 249 27 397",
        "Dönem İçinde İntikal (+) 28 51 20",
        "30 Haziran 2026 40 290 337",
        "Karşılık (-) 32 196 166",
        "Bilançodaki Net Bakiyesi 8 94 171",
    ])
    rows = _extract_npl_brsa_from_page(1, page, unit_scale=1000)
    assert next(r for r in rows if r.section == "npl_brsa_gross").total == 667
    # An opening date elsewhere in the band is insufficient evidence of gross.
    incomplete = page.replace("30 Haziran 2026 40 290 337\n", "")
    assert all(r.section != "npl_brsa_gross"
               for r in _extract_npl_brsa_from_page(1, incomplete, unit_scale=1000))


def test_turkish_accounting_provision_without_minus_label():
    """EXIM encodes the deduction in each cell, without a (-) in the label."""
    page = "\n".join([
        "III. Grup IV. Grup V. Grup",
        "Dönem Sonu Bakiyesi 18 42 1.425",
        "Karşılık (18) (42) (1.425)",
        "Bilançodaki Net Bakiyesi - - -",
    ])
    rows = _extract_npl_brsa_from_page(1, page, unit_scale=1000)
    assert {r.section: r.total for r in rows} == {
        "npl_brsa_gross": 1485, "npl_brsa_provision": 1485, "npl_brsa_net": 0,
    }


def test_third_stage_provision_label_keeps_current_and_prior_separate():
    """TOMK's Stage-3 label belongs to the III/IV/V table, with two periods."""
    page = "\n".join([
        "III. Grup: IV. Grup: V. Grup:",
        "Cari Dönem",
        "Dönem İçinde İntikal (+) 1.274 46 6",
        "Dönem Sonu Bakiyesi 542 668 196",
        "Özel Kredi Karşılığı (3. Aşama) (-) 108 334 196",
        "Bilançodaki Net Bakiyesi 434 334 -",
        "III. Grup: IV. Grup: V. Grup:",
        "Önceki Dönem",
        "Dönem İçinde İntikal (+) 1.061 2 1",
        "Dönem Sonu Bakiyesi 338 264 26",
        "Özel Kredi Karşılığı (3. Aşama) (-) 67 132 26",
        "Bilançodaki Net Bakiyesi 271 132 -",
    ])
    rows = _extract_npl_brsa_from_page(1, page, unit_scale=1000)
    gross = {r.period_type: r.total for r in rows if r.section == "npl_brsa_gross"}
    provision = {r.period_type: r.total for r in rows if r.section == "npl_brsa_provision"}
    assert gross == {"current": 1406, "prior": 628}
    assert provision == {"current": 638, "prior": 225}


def test_million_stage2_subcolumns_are_not_merged_as_split_digits():
    page = "\n".join([
        "Standard Loans",
        "Loans Under Close Monitoring",
        "Current Period",
        "Total 117,607 4 1,425 -",
    ])
    rows = _extract_loans_by_stage_from_page(
        1, page, min_stage1=1000, unit_scale=1000)
    assert (rows[0].stage1, rows[0].stage2) == (117_607, 1429)


@pytest.mark.parametrize("unit, expected", [("millions", 120_923), ("thousands", None)])
def test_document_stage_admission_uses_printed_reporting_unit(tmp_path, unit, expected):
    """A wrapped section heading must not make the same loan book disappear
    merely because a filing switched from thousands to millions.
    """
    import fitz

    path = tmp_path / "stage-amounts.pdf"
    with fitz.open() as doc:
        page = doc.new_page()
        page.insert_text((40, 40), "\n".join([
            f"Amounts expressed in {unit} of Turkish Lira",
            "Standard Loans",
            "Loans Under Close Monitoring",
            "Current Period",
            "Total 117,607 2,091 1,225 -",
        ]))
        doc.save(path)
    stages = [r for r in extract(path).rows if r.section == "loans_by_stage"]
    assert (stages[0].total if stages else None) == expected


# --- Dec 2026 integrity fixes ------------------------------------------------
# Four Stage-3 / ECL misreads traced to their filings (unconsolidated): QNBFB
# 2025Q3, ISCTR 2025Q2 + 2025Q3, ATBANK every quarter, ODEA every quarter. Each
# fixture below is the extractor's own y-clustered text of the real page, cut
# to the rows that matter.

from src.audit_reports.credit_quality import (  # noqa: E402
    _classify_section,
    _extract_stage12_ecl_from_page,
)


def _current(rows, section):
    return next(r for r in rows if r.section == section and r.period_type == "current")


# QNBFB 2025Q3 p74: an FC note saying "None" sits right above the real table,
# whose categories use dashes; then the interest-accrual note.
_QNBFB_NPL_PAGE = "\n".join([
    "6.10.3 Information on foreign currency non-performing loans and other receivables",
    "None (December 31, 2024 – None).",
    "6.10.4 Breakdown of non-performing loans according to their gross and net values",
    "III. Group IV. Group V. Group",
    "Current Period (Net) 2,153,639 3,813,572 3,671,610",
    "Loans to Natural Persons and Legal Entities (Gross) 7,875,160 14,259,226 14,156,115",
    "Provision (-) 5,721,521 10,445,654 10,484,505",
    "Loans to Natural Persons and Legal Entities (Net) 2,153,639 3,813,572 3,671,610",
    "Banks (Gross) - - -",
    "Provision (-) - - -",
    "Banks (Net) - - -",
    "Other Loans and Receivables (Gross) - - 1,083,588",
    "Provision (-) - - 1,083,588",
    "Other Loans and Receivables (Net) - - -",
    "Prior Period (Net) 1,700,099 1,906,779 1,963,463",
    "Loans to Natural Persons and Legal Entities (Gross) 6,268,100 8,746,428 8,920,626",
    "Specific provision (-) 4,568,001 6,839,649 6,957,163",
    "Loans to Natural Persons and Legal Entities (Net) 1,700,099 1,906,779 1,963,463",
    "Banks (Gross) - - -",
    "Specific provision (-) - - -",
    "Banks (Net) - - -",
    "Other Loans and Receivables (Gross) - - 688,818",
    "Specific provision (-) - - 688,818",
    "Other Loans and Receivables (Net) - - -",
    "6.10.5 Information on interest accruals, discounts, and valuation differences calculated for non-",
    "performing receivables, along with their provisions",
    "III. Group IV. Group V. Group",
    "Current Period (Net)",
    "Interest Accruals and Valuation Differences 1,184,525 2,373,281 2,498,569",
    "Provision (-) 356,999 835,173 1,120,714",
])


def test_numbered_heading_ends_fc_note_and_categories_are_summed():
    rows = _extract_npl_brsa_from_page(74, _QNBFB_NPL_PAGE)
    prov = _current(rows, "npl_brsa_provision")
    gross = _current(rows, "npl_brsa_gross")
    assert prov.total == 27_735_268          # incl. 1,083,588 "Other" in Group V
    assert gross.total == 37_374_089
    assert _current(rows, "npl_brsa_net").total == 9_638_821
    prior = next(r for r in rows if r.section == "npl_brsa_provision"
                 and r.period_type == "prior")
    assert prior.total == 4_568_001 + 6_839_649 + 6_957_163 + 688_818


def test_interest_accrual_note_is_never_the_npl_book():
    accrual_only = "\n".join(_QNBFB_NPL_PAGE.split("\n")[-6:])
    assert _extract_npl_brsa_from_page(74, accrual_only) == []


# ISCTR 2025Q2 p70: blank cells print nothing — "Other Loans (Gross) 99,202" is
# a Group V amount; the f.8.3 FC note above uses lettered-numbered headings.
_ISCTR_NPL_PAGE = "\n".join([
    "f.8.3. Information on foreign currency non-performing loans:",
    "Group III Group IV Group V",
    "Current Period",
    "Balance at the End of the Period 862,236 2,848,429 8,270,411",
    "Provisions (-) 498,133 1,701,274 7,454,197",
    "Net Balance on Balance Sheet (*) 364,103 1,147,155 816,214",
    "f.8.4. Information on gross and net non-performing loans as per customer categories:",
    "Group III Group IV Group V",
    "Current Period (Net) 6,100,502 7,278,395 4,119,688",
    "Loans to Individuals and Corporate (Gross) 12,579,750 17,284,805 21,110,218",
    "Provisions (-) 6,479,248 10,006,410 16,990,643",
    "Loans to Individuals and Corporate (Net) 6,100,502 7,278,395 4,119,575",
    "Banks (Gross)",
    "Provisions (-)",
    "Banks (Net)",
    "Other Loans (Gross) 99,202",
    "Provisions (-) 99,089",
    "Other Loans (Net) 113",
])


def test_blank_category_cells_right_align_and_foot():
    rows = _extract_npl_brsa_from_page(70, _ISCTR_NPL_PAGE)
    prov = _current(rows, "npl_brsa_provision")
    assert prov.total == 33_575_390              # f.7 prints the same total
    assert prov.stage3 == 16_990_643 + 99_089
    assert _current(rows, "npl_brsa_gross").total == 51_073_975


def test_category_block_that_does_not_foot_is_not_summed():
    broken = _ISCTR_NPL_PAGE.replace("Other Loans (Net) 113", "Other Loans (Net) 5,113")
    rows = _extract_npl_brsa_from_page(70, broken)
    # Falls back to the first-category read, never a sum that fails its identity.
    assert _current(rows, "npl_brsa_provision").total == 6_479_248 + 10_006_410 + 16_990_643


# ISCTR 2025Q3: the §7.2 stock table wraps its values onto the next line, and
# the P&L expense note uses Roman "(Stage I)" that the "(Stage 1)" guard missed.
_ISCTR_ECL_STOCK = "\n".join([
    "Current Period Prior Period",
    "Standard Loans Standard Loans Close",
    "12 Month Expected Credit Losses",
    "10,996,489 6,562,546",
    "(Stage I)",
    "Significant Increase in Credit Risk",
    "26,727,323 19,505,068",
    "(Stage II)",
])
_ISCTR_ECL_EXPENSE = "\n".join([
    "e. Information on expected credit loss and other provision expense:",
    "Current Period Prior Period",
    "Expected Credit Loss 39,360,821 16,436,073",
    "12 Month Expected Credit Loss (Stage I) 6,638,115 1,964,988",
    "Significant Increase in Credit Risk (Stage II) 8,380,634 4,458,844",
    "Non-performing Loans (Stage III) 24,342,072 10,012,241",
])


def test_stage12_ecl_reads_values_wrapped_below_the_label():
    (row,) = _extract_stage12_ecl_from_page(52, _ISCTR_ECL_STOCK)
    assert (row.stage1, row.stage2) == (10_996_489, 26_727_323)


def test_stage12_ecl_rejects_the_expense_note():
    assert _extract_stage12_ecl_from_page(75, _ISCTR_ECL_EXPENSE) == []
    odea_expense = "\n".join([
        "a) Beklenen zarar karşılıkları:",
        "Beklenen Kredi Zararı Karşılıkları 669.663 1.249.998",
        "12 Aylık Beklenen Zarar Karşılığı (Birinci Aşama) 140.600 295.820",
        "Kredi Riskinde Önemli Artış (İkinci Aşama) 311.263 516.735",
        "Temerrüt (Üçüncü Aşama) 217.800 437.443",
    ])
    assert _extract_stage12_ecl_from_page(123, odea_expense) == []


def test_stage12_ecl_plural_label_wrapped_onto_value_line():
    """ODEA §7.2: "12 Aylık Beklenen Zarar" / "Karşılıkları 210.041 - …"."""
    page = "\n".join([
        "12 Aylık Beklenen Zarar",
        "Karşılıkları 210.041 - 397.697 -",
        "Kredi Riskinde Önemli Artış - 1.726.153 - 1.249.080",
    ])
    (row,) = _extract_stage12_ecl_from_page(100, page)
    assert (row.stage1, row.stage2) == (210_041, 1_726_153)


def test_stage12_ecl_never_borrows_a_page_number():
    page = "\n".join([
        "12 Aylık Beklenen Zarar Karşılığı 451 -",
        "Kredi Riskinde Önemli Artış - 4",
        "64",
    ])
    rows = _extract_stage12_ecl_from_page(69, page)
    assert all(r.stage2 != 64 for r in rows)


def test_generic_ecl_heading_under_banks_note_is_not_loans_ecl():
    """ATBANK: due-from-banks ECL table read as the loan ECL (S3 = 0)."""
    banks = "\n".join([
        "4. Bankalara ilişkin bilgiler",
        "Cari Dönem Önceki Dönem",
        "Yurtiçi 2,607 4,376,125 31,979 2,380,763",
        "Toplam 880,687 346,294 - -",
        "Beklenen zarar karşılıklarına ilişkin açıklamalar",
    ])
    assert _classify_section(banks)[0] == "other_ecl"
    loans = banks.replace("4. Bankalara ilişkin bilgiler", "5. Kredilere ilişkin bilgiler")
    assert _classify_section(loans)[0] == "loans_ecl"


def test_stage12_ecl_closing_word_wrapped_below_the_values():
    """ODEA 2023Q4: "12 Aylık Beklenen Zarar 414.312 - 159.316 -" / "Karşılıkları"."""
    page = "\n".join([
        "12 Aylık Beklenen Zarar 414.312 - 159.316 -",
        "Karşılıkları",
        "Kredi Riskinde Önemli Artış - 1.540.632 - 1.162.265",
    ])
    (row,) = _extract_stage12_ecl_from_page(93, page)
    assert (row.stage1, row.stage2) == (414_312, 1_540_632)


def test_banks_ecl_table_at_top_of_page_uses_carried_heading():
    """ATBANK 2022Q4: the banks-ECL table opens the page after its note heading."""
    top = "I. AKTİF KALEMLERE İLİŞKİN AÇIKLAMA VE DİPNOTLAR (Devamı)\n" \
          "Beklenen zarar karşılıklarına ilişkin açıklamalar"
    assert _classify_section(top, "4. Bankalara ilişkin bilgiler")[0] == "other_ecl"
    assert _classify_section(top, "5. Kredilere ilişkin açıklamalar")[0] == "loans_ecl"
    assert _classify_section(top)[0] == "loans_ecl"


def test_cash_ecl_heading_naming_its_asset_is_not_loans_ecl():
    """GARAN 2023Q4 p123: the cash-equivalents ECL table (Stage 2/3 nil) was
    read as the loan ECL and replaced the real Stage-1/2/3 provisions."""
    page = "\n".join([
        "(Para birimi: Bin Türk Lirası olarak ifade edilmiştir.)",
        "5.1.1.4 Nakit ve nakit benzerleri beklenen zarar karşılıklarına ilişkin bilgiler",
        "Cari Dönem",
    ])
    assert _classify_section(page)[0] == "other_ecl"
    loans = page.replace("Nakit ve nakit benzerleri", "Krediler için ayrılan")
    assert _classify_section(loans)[0] == "loans_ecl"


# FIBA 2025Q4 cons p90 (y-clustered): the FC-only NPL note's banner drops the
# "y" of "yabancı"; the real book (3.7bn) is the movement table on p89.
_FIBA_FC_PAGE = "\n".join([
    "5. Kredilere ilişkin açıklamalar (devamı)",
    "5.9.3 Krediler için ayrılan beklenen zarar karşılıklarına ilişkin bilgiler",
    "5.9.4 Kullandırılan kredilerden kaynaklanan abancı para olarak kullandırılan kredilerden kaynaklanan donuk",
    "alacaklara ilişkin bilgiler",
    "III. Grup IV. Grup V. Grup",
    "Tahsil İmkanı Tahsili Şüpheli Zarar Niteliğindeki",
    "Sınırlı Krediler ve Krediler ve Diğer Krediler ve Diğer",
    "Diğer Alacaklar Alacaklar Alacaklar",
    "Cari Dönem",
    "Dönem Sonu Bakiyesi 16.191 1.773 7.884",
    "Karşılık Tutarı (-) 9.901 1.084 6.924",
    "Bilançodaki Net Bakiyesi 6.290 689 960",
])


def test_fc_only_banner_without_its_y_is_still_fc_only():
    rows = _extract_npl_brsa_from_page(90, _FIBA_FC_PAGE)
    assert not any(r.section == "npl_brsa_gross" and r.total == 25_848 for r in rows)
