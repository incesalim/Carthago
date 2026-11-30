"""Regression tests for _parse_rows over real-world phantom/garbage lines.

Skipped under CI's minimal deps (extractor imports fitz at module
level); runs locally and in any env with full requirements.
"""
import pytest

pytest.importorskip("fitz")

from src.audit_reports.extractor import _parse_rows  # noqa: E402

VALUES_6 = "123.456 789 124.245 100.000 500 100.500"


def test_qnbfb_squished_page_header_rejected():
    # The two dates fragment into 6 numeric tokens; before the BALANCE\s*SHEET
    # filter this line was admitted as a roman-I data row with garbage values.
    text = "I. BALANCESHEET-ASSETS CurrentPeriod PriorPeriod 31.12.2023 31.12.2022"
    assert _parse_rows(text, 6) == []
    text2 = "I. CONSOLIDATEDBALANCESHEET–ASSETS CurrentPeriod PriorPeriod 31.12.2023 31.12.2022"
    assert _parse_rows(text2, 6) == []


def test_skbnk_leading_dipnot_with_dashes_not_stored_as_value():
    # 5 dashes + the "(14)" dipnot = 6 tokens; (14) used to become tl=-14.
    # After the dipnot drop the row recovers as a genuine zero row (identity
    # 0+0=0 holds) — never as -14.
    text = "VII. INVESTMENT PROPERTY (Net) (14) - - - - -"
    rows = _parse_rows(text, 6)
    assert len(rows) == 1 and rows[0][1][:3] == [0.0, 0.0, 0.0]
    assert -14.0 not in rows[0][1]


def test_leading_dipnot_with_full_columns_kept():
    text = f"VII. INVESTMENT PROPERTY (Net) (14) {VALUES_6}"
    rows = _parse_rows(text, 6)
    assert len(rows) == 1
    label, vals = rows[0]
    assert vals[0] == 123456.0 and -14 not in vals


def test_ecl_row_with_dipnot_still_parses():
    text = "2.4 Expected Credit Losses (-) (6) 3.901.206 2.639.305 6.540.511 3.514.226 2.543.524 6.057.750"
    rows = _parse_rows(text, 6)
    assert len(rows) == 1
    _, vals = rows[0]
    assert vals[2] == 6540511.0 and vals[5] == 6057750.0


def test_plain_row_unaffected():
    text = f"1.1.2 Banks {VALUES_6}"
    rows = _parse_rows(text, 6)
    assert len(rows) == 1 and rows[0][1][2] == 124245.0


def test_short_row_recovered_when_current_triplet_validates():
    # SKBNK 16.5.4: prior-period dash lost → 5 tokens; the current triplet is
    # intact and TL+FC=Total confirms it.
    text = "16.5.4 Other Profit Reserves 239,160 - 239,160 159,400 159,400"
    rows = _parse_rows(text, 6)
    assert len(rows) == 1
    assert rows[0][1][:3] == [239160.0, 0.0, 239160.0]
    assert rows[0][1][3:] == [None, None, None]


def test_short_row_recovered_by_zero_insertion():
    # ICBCT 16.4-style: the TL dash lost entirely → triplet completes with 0.
    text = "16.4 Birikmis Diger Kapsamli Gelirler 151.096 151.094 140.000"
    rows = _parse_rows(text, 6)
    assert len(rows) == 1
    assert rows[0][1][:3] == [0.0, 151096.0, 151094.0]


def test_short_dash_row_recovered_as_zeros():
    text = "VII. INVESTMENT PROPERTY (Net) (14) - - - - -"
    rows = _parse_rows(text, 6)
    assert len(rows) == 1 and rows[0][1][:3] == [0.0, 0.0, 0.0]


def test_short_row_not_recovered_when_identity_fails():
    # 5 tokens but no interpretation satisfies TL+FC=Total → still skipped.
    text = "2.3 Securities 100.000 50.000 800.000 70.000 90.000"
    assert _parse_rows(text, 6) == []


def test_no_recovery_for_two_nonzero_tokens():
    # A bare pair of coincidentally-equal numbers must not fabricate a row.
    text = "5.1 Some Note 5 5"
    assert _parse_rows(text, 6) == []


def test_pl_rows_never_recovered():
    # P&L (2-col) has no internal identity — short rows stay skipped.
    assert _parse_rows("1.1 Interest on Loans 123.456", 2) == []


def test_tskb_split_digit_join_recovers_row():
    # TSKB 2025Q2 line I.: "16. 462.594" is one number split in two; the join
    # is accepted because BOTH triplets then satisfy TL+FC=Total.
    text = ("I. FINANCIAL ASSETS (Net) 27.225.645 20.209.649 47.435.294 "
            "16. 462.594 18.808.018 35.270.612")
    rows = _parse_rows(text, 6)
    assert len(rows) == 1
    assert rows[0][1] == [27225645.0, 20209649.0, 47435294.0,
                          16462594.0, 18808018.0, 35270612.0]


def test_split_digit_chain_join_three_fragments():
    # TSKB also splits one number into THREE fragments: "5. 219 . 274".
    text = "4.2 Subsidiaries (Net) (8) 6.310.323 - 6.310.323 5. 219 . 274 - 5.219.274"
    rows = _parse_rows(text, 6)
    assert len(rows) == 1
    assert rows[0][1] == [6310323.0, 0.0, 6310323.0, 5219274.0, 0.0, 5219274.0]


def test_split_digit_join_rejected_when_identity_fails():
    # Same shape but numbers that don't add up — no join, falls back to
    # last-6 (and the validator flags the row downstream).
    text = ("I. FINANCIAL ASSETS (Net) 27.225.645 20.209.649 99.999.999 "
            "16. 462.594 18.808.018 35.270.612")
    rows = _parse_rows(text, 6)
    assert len(rows) == 1
    assert rows[0][1][2] != 99999999.0 or rows[0][1][0] != 27225645.0


def test_bare_roman_without_dot_recovered():
    # ALNTF prints its first section header with no trailing dot:
    # "I FİNANSAL VARLIKLAR (Net) <6 numbers>". Must parse as a roman row.
    text = f"I FİNANSAL VARLIKLAR (Net) {VALUES_6}"
    rows = _parse_rows(text, 6)
    assert len(rows) == 1
    assert rows[0][0].startswith("I FİNANSAL")
    assert rows[0][1][2] == 124245.0


def test_bare_letter_without_dot_not_a_marker():
    # A lone non-roman uppercase word must NOT be treated as a hierarchy marker
    # (only I/V/X romans get the dotless treatment).
    text = f"A FOO BAR {VALUES_6}"
    rows = _parse_rows(text, 6)
    # admitted only if it looks like a total; "A FOO BAR" is neither roman nor total
    assert rows == [] or not rows[0][0].startswith("A ")


def test_section_ref_masked_not_read_as_value():
    # ICBCT held-for-sale: long label wraps, all-dash columns interleave around
    # the "(5.I.16)" footnote ref → its 5/16 used to land in the value slots.
    text = ("III. SATIŞ AMAÇLI ELDE TUTULAN VE DURDURULAN FAALİYETLERE İLİŞKİN "
            "- - - DURAN VARLIKLAR (Net) (5.I.16) - - -")
    rows = _parse_rows(text, 6)
    assert len(rows) == 1
    assert rows[0][1] == [0.0, 0.0, 0.0, 0.0, 0.0, 0.0]


def test_section_ref_digit_only_masked():
    text = f"III. Held for Sale (5.1.14) {VALUES_6}"
    rows = _parse_rows(text, 6)
    assert len(rows) == 1 and rows[0][1][0] == 123456.0  # 5,1,14 not leaked


def test_wrapped_marker_only_row_kept():
    # KUVEYT: the "1.2." parent's label wrapped to adjacent lines, leaving just
    # the marker + 6 numbers. Must be kept with hierarchy="1.2.", name empty.
    text = "1.2. 3.272.959 14.626.860 17.899.819 1.233.834 10.951.814 12.185.648"
    rows = _parse_rows(text, 6)
    assert len(rows) == 1
    assert rows[0][1][:3] == [3272959.0, 14626860.0, 17899819.0]


def test_dup_digit_artifact_repaired():
    # ANADOLU: prior-period "21,817,92727" (=21,817,927 with last 2 digits
    # duplicated) shifts the window; repaired so the current triplet balances.
    text = ("VARLIKLAR TOPLAMI 24,847,702 21,817,927 46,665,629 "
            "19,894,088 14,790,92727 34,685,073")
    rows = _parse_rows(text, 6)
    assert len(rows) == 1
    assert rows[0][1][:3] == [24847702.0, 21817927.0, 46665629.0]


def test_roman_footnote_with_glued_note_number_masked():
    # ANADOLU: "V-II-9" / "V-I-15" footnote refs leak their note number.
    z = _parse_rows("XIV. SERMAYE BENZERİ BORÇLANMA ARAÇLARI V-II-9 - - - - - -", 6)
    assert len(z) == 1 and z[0][1][:3] == [0.0, 0.0, 0.0]
    v = _parse_rows("IX. ERTELENMİŞ VERGİ VARLIĞI V-I-15 276.268 - 276.268 532.041 - 532.041", 6)
    assert len(v) == 1 and v[0][1][:3] == [276268.0, 0.0, 276268.0]


def test_parenthesized_roman_footnote_masked():
    # TEB/EXIM dipnot column "(I-10)" leaked "-10" as a value and truncated the
    # label; must be masked so the row's real values parse.
    text = "4.3 Birlikte Kontrol Edilen Ortaklıklar (Net) (I-10) 5 - 5 5 - 5"
    rows = _parse_rows(text, 6)
    assert len(rows) == 1 and rows[0][1][:3] == [5.0, 0.0, 5.0]


def test_dotless_roman_does_not_eat_split_VARLIKLAR_header():
    # ATBANK's column-header word "VARLIKLAR" (ASSETS) splits as "V ARLIKLAR";
    # the dotless-roman rule must NOT treat it as roman V.
    assert _parse_rows("V ARLIKLAR (Beşinci Bölüm-I) 1 2 3 4 5 6", 6) == []
    # ...while a genuine dotless roman section header still parses.
    rows = _parse_rows("I FİNANSAL VARLIKLAR (Net) 100 50 150 90 40 130", 6)
    assert len(rows) == 1 and rows[0][0].startswith("I FİNANSAL")


def test_tr_number_not_treated_as_bare_marker():
    # EXIM's grand-total line wraps its label away, leaving "37.239.656 …" —
    # a TR-format number must NOT be admitted as a hierarchy marker / bogus row.
    line = "37.239.656 305.395.566 342.635.222 24.983.265 297.394.215 322.377.480 The accompanying notes"
    assert _parse_rows(line, 6) == []
    # ...while a genuine wrapped marker "1.2." still parses.
    assert len(_parse_rows("1.2. 3.272.959 14.626.860 17.899.819 1.233.834 10.951.814 12.185.648", 6)) == 1


def test_comma_for_dot_markers_normalized():
    # BURGAN 2025Q3: hierarchy separators render as commas (same glyph as
    # thousands). Leading marker normalized; thousands untouched.
    r = _parse_rows("I, FINANCIAL ASSETS (Net) 17,740,253 20,077,174 37,817,427 14,741,143 13,757,005 28,498,148", 6)
    assert len(r) == 1 and r[0][0].startswith("I. FINANCIAL") and r[0][1][:3] == [17740253.0, 20077174.0, 37817427.0]
    r2 = _parse_rows("1,1,1 Cash I-a 6,150,151 11,150,408 17,300,559 5,631,150 5,260,389 10,891,539", 6)
    assert len(r2) == 1 and r2[0][0].startswith("1.1.1")
    # a thousands-only line (no real marker) is NOT turned into a marker row
    assert _parse_rows("17,740,253 20,077,174 37,817,427 14,741,143 13,757,005 28,498,148 notes", 6) == []


def test_mixed_dot_comma_marker_normalized():
    # TSKB 2024Q4 off-balance: once a section passes nine sub-items the LAST
    # separator renders as a comma while the earlier ones stay dots — "2.1.9"
    # then "2.1,10" … "2.1,13". The mixed marker must normalize to "2.1.13" so
    # the row (868.824) rejoins its parent 2.1 sum; otherwise the whole child is
    # dropped and 2.1 fails parent=Σchildren. (Dot = thousands here, EN report.)
    r = _parse_rows(
        "2.1,13 Other Irrevocable Commitments 828.927 39.897 868.824 1.351.528 35.502 1.387.030", 6)
    assert len(r) == 1 and r[0][0].startswith("2.1.13 Other") and r[0][1][2] == 868824.0
    # a pure-dot marker of the same depth is unaffected
    r2 = _parse_rows(
        "2.1.13 Other Irrevocable Commitments 828.927 39.897 868.824 1.351.528 35.502 1.387.030", 6)
    assert len(r2) == 1 and r2[0][0].startswith("2.1.13 Other")
    # a dot-thousands value line (3-digit groups, no marker) is NOT mangled into
    # a marker row — the 1-2-digit component rule still guards it.
    assert _parse_rows(
        "828.927 39.897 868.824 1.351.528 35.502 1.387.030 notes", 6) == []


def test_off_balance_page_title_rejected_not_a_data_row():
    # ISCTR 2025Q4 (also HAYATK 2023Q3): the off-balance page title "…
    # UNCONSOLIDATED STATEMENT OF OFF-BALANCE SHEET ITEMS" is spared by the
    # OFF-BALANCE guard, then a date fragment tokenises as its value and it
    # posts as a phantom hierarchy-"5" row. "STATEMENT OF" marks the title.
    title = "5 BANK A.S. UNCONSOLIDATED STATEMENT OF OFF-BALANCE SHEET ITEMS 31 12 2025 31 12 2024"
    assert _parse_rows(title, 6) == []
    # real off-balance data / total rows (no "STATEMENT OF") stay alive
    assert _parse_rows("A. OFF-BALANCE SHEET COMMITMENTS (A+B) 100 200 300 90 180 270", 6)[0][1][2] == 300.0
    assert len(_parse_rows("TOTAL OFF-BALANCE SHEET ITEMS (A+B) 180 120 300 170 100 270", 6)) == 1


def test_digit_led_footnote_ref_does_not_drop_roman_row():
    # DUNYAK 2023Q4: a roman section whose text label wrapped away leaves the
    # digit-led dipnot ref "5-II-5" ("5" = note section) directly after the
    # marker: "IX. 5-II-5 5.745 - 5.745 …". The ref must be masked (roman in the
    # middle -> unambiguous) so the row survives as bare-marker IX with its
    # values, instead of being rejected for starting with a digit (which dropped
    # roman IX from the total -> statement_total false-fail).
    r = _parse_rows("IX. 5-II-5 5.745 - 5.745 - - -", 6)
    assert len(r) == 1 and r[0][0].strip() == "IX." and r[0][1][2] == 5745.0
    # the pre-existing roman-roman form still works, and a plain value is untouched
    assert _parse_rows("V. 5-II-3 1.000 - 1.000 - - -", 6)[0][1][2] == 1000.0
    assert _parse_rows("1.1.2 Banks 123.456 789 124.245 100.000 500 100.500", 6)[0][1][2] == 124245.0


def test_long_two_col_oci_line_kept():
    # ALBRK/ANADOLU/VAKBN OCI line 2.2.2 ("…Valuation/Reclassification of
    # Financial Assets Measured at Fair Value through Other Comprehensive
    # Income") merges back to a ~167-char label and was silently dropped by the
    # flat 150-char anti-header cap. The 2-column statements never accrete a
    # phantom header that long, so the cap is relaxed for them — the row stays.
    text = ("2.2.2 Income/Expenses from Valuation and/or Reclassification of "
            "Financial Assets Measured at Financial Assets Measured at Fair Value "
            "through Other Comprehensive Income (206.113) (49.051)")
    assert len(text.split("(206.113)")[0]) > 150  # guard: it really is long
    rows = _parse_rows(text, 2)
    assert len(rows) == 1
    assert rows[0][0].startswith("2.2.2")
    assert rows[0][1] == [-206113.0, -49051.0]


def test_long_label_cap_is_strict_for_six_col_only():
    # A keyword-free label in the 150–200 band: the n_cols-gated cap rejects it
    # on the wide statements (frozen BS path keeps its strict 150 limit) but
    # keeps it on the 2-column path (where the verbose OCI line lives).
    label = "I. " + ("Spurious Wide Header Fragment " * 6)  # ~180 chars, no keywords
    assert 150 < len(label.rstrip()) <= 200
    assert _parse_rows(label + " " + VALUES_6, 6) == []
    kept = _parse_rows(label + " 123 456", 2)
    assert len(kept) == 1 and kept[0][1] == [123.0, 456.0]


def test_excessively_long_two_col_label_still_rejected():
    # The 2-col cap is relaxed, not removed: a genuinely runaway (>200-char)
    # label is still treated as noise.
    runaway = "1.1 " + ("Very Long Spurious Header " * 12) + "123 456"
    assert len(runaway.split("123")[0]) > 200
    assert _parse_rows(runaway, 2) == []


def test_squished_off_balance_rows_survive_header_filter():
    # ISCTR off-balance: real data rows that contain "BALANCESHEET" squished —
    # the header filter must not eat them (it did, briefly, between the QNBFB
    # fix and the Phase-3 batch-3 gate catching a 12-row loss).
    a = f"A. OFF-BALANCESHEETCONTINGENCIESandCOMMITMENTS(I+II+III) V-III {VALUES_6}"
    total = f"TOTALOFF-BALANCESHEETCOMMITMENTS(A+B) {VALUES_6}"
    tr = f"A. BİLANÇO DIŞI YÜKÜMLÜLÜKLER (I+II+III) {VALUES_6}"
    assert len(_parse_rows(a, 6)) == 1
    assert len(_parse_rows(total, 6)) == 1
    assert len(_parse_rows(tr, 6)) == 1
    # …while the page header stays rejected
    hdr = "I. BALANCESHEET-ASSETS CurrentPeriod PriorPeriod 31.12.2023 31.12.2022"
    assert _parse_rows(hdr, 6) == []


# --- loans_by_sector: a nil-declared sector note must not be scanned as a table ---
from src.audit_reports.loans_by_sector import _is_nil_declared_note  # noqa: E402


def test_nil_declared_sector_note_skipped():
    # TAKAS: the heading answers itself "Bulunmamaktadır" — no table. Skipping it is
    # what stops the GARAN-split retry from storing the next page's Value-at-Risk.
    text = ("Önemli Sektörlere veya Karşı Taraf Türüne Göre Muhtelif Bilgiler: "
            "Bulunmamaktadır (31 Aralık 2024: Bulunmamaktadır).")
    assert _is_nil_declared_note(text) is True


def test_nil_declared_sector_note_english_none():
    text = ("Information according to sectors and counterparties: None "
            "(31 December 2024: None).")
    assert _is_nil_declared_note(text) is True


def test_real_sector_table_not_nil_declared():
    # A heading followed by actual sector rows (three trailing numbers) is a real
    # table — must NOT be treated as nil.
    text = ("Önemli Sektörlere veya Karşı Taraf Türüne Göre Muhtelif Bilgiler\n"
            "Tarım 1.234 567 890\nSanayi 2.345 678 901\nToplam 3.579 1.245 1.791")
    assert _is_nil_declared_note(text) is False


def test_nil_elsewhere_does_not_suppress_table():
    # "Bulunmamaktadır" for some OTHER note far from the heading must not suppress a
    # real sector table (the nil check is anchored to the ~120 chars after the heading).
    text = ("Bir başka dipnot bulunmamaktadır.\n" * 5 +
            "Önemli Sektörlere veya Karşı Taraf Türüne Göre Muhtelif Bilgiler\n"
            "Tarım 1.234 567 890\nToplam 1.234 567 890")
    assert _is_nil_declared_note(text) is False


def test_unknown_sector_row_captured_not_dropped():
    """A row with 3 trailing numbers whose label doesn't match any known sector
    is captured as sector='unknown' with the raw_label preserved, instead of
    being silently dropped."""
    from src.audit_reports.loans_by_sector import _extract_section
    text = (
        "Tarım 1.234 567 890\n"
        "Previously undisclosed sector 101 202 303\n"
        "Toplam 1.335 769 1.193"
    )
    rows = _extract_section(1, text)
    keys = [r.sector for r in rows]
    assert "agri_total" in keys
    assert "total" in keys
    unknowns = [r for r in rows if r.sector == "unknown"]
    assert len(unknowns) == 1
    assert unknowns[0].raw_label == "Previously undisclosed sector"
    assert unknowns[0].stage2_amount == 101.0
    assert unknowns[0].stage3_amount == 202.0
    assert unknowns[0].ecl_amount == 303.0
def test_section_reference_with_trailing_dot_and_simple_roman_note():
    from src.audit_reports.extractor import _parse_rows
    rows = _parse_rows(
        "VII. DİĞER FAALİYET GELİRLERİ (4.6.) 33 33 (3) 16\n"
        "X. DİĞER KARŞILIK GİDERLERİ (-) IV-6 40 3 (15) 3", 4)
    assert rows[0][1] == [33, 33, -3, 16]
    assert rows[1][1] == [40, 3, -15, 3]


def test_letter_suffix_section_note_never_becomes_a_balance_amount():
    from src.audit_reports.extractor import _parse_rows
    rows = _parse_rows("7.1 Ertelenmiş Vergi Borcu (5.II.b) 83 23.755 23.838 50 100 150\n"
                       "16.3 Yedekler (178.162) - (178.162) - - -", 6)
    assert rows[0][1] == [83, 23755, 23838, 50, 100, 150]
    assert rows[1][1][0] == -178162


def test_small_cash_flow_negative_requires_complete_chain():
    from src.audit_reports.extractor import _parse_with_chain
    text = (
        "I. Bankacılık Faaliyetlerinden Kaynaklanan Net Nakit 3.933 5.281\n"
        "II. Yatırım Faaliyetlerinden Kaynaklanan Net Nakit (1.681) 2.457\n"
        "III. Finansman Faaliyetlerinden Sağlanan Net Nakit (58) 4.482\n"
        "IV. Yabancı Para Çevrim Farkları 1.076 1.155\n"
        "V. Net Artış 3.270 13.375\n"
        "VI. Dönem Başındaki Nakit 32.642 21.713\n"
        "VII. Dönem Sonundaki Nakit 35.912 35.088")
    parsed = _parse_with_chain(text, 2, "cash_flow")
    assert next(values for label, values in parsed if label.startswith("III."))[0] == -58
    # A guessed negative that does not close the statement is never admitted.
    broken = _parse_with_chain(text.replace("3.270 13.375", "3.000 13.375"), 2, "cash_flow")
    assert not any(label.startswith("III.") for label, _ in broken)


def test_cash_flow_values_above_roman_are_recovered_by_chain():
    from src.audit_reports.extractor import _parse_with_chain
    text = ("I. Bankacılık Faaliyetlerinden Net Nakit 386 2,336\n"
            "B. YATIRIM FAALİYETLERİ\n(3,985) (425)\n"
            "II. Yatırım Faaliyetlerinden Net Nakit\n"
            "III. Finansman Faaliyetlerinden Net Nakit (21) (2,352)\n"
            "IV. Yabancı Para Çevrim Farkları 1,310 1,963\n"
            "V. Net Artış (2,310) 1,522\n"
            "VI. Dönem Başındaki Nakit 20,330 11,843\n"
            "VII. Dönem Sonundaki Nakit 18,020 13,365")
    rows = _parse_with_chain(text, 2, "cash_flow")
    assert next(values for label, values in rows if label.startswith("II.")) == [-3985, -425]


def test_duplicated_tax_roman_requires_source_role_and_full_chain():
    from test_audit_validator import _clean_pl
    from src.audit_reports.extractor import _parse_with_chain
    source = []
    for row in _clean_pl():
        hierarchy = "XVII." if row["hierarchy"] == "XVIII." else row["hierarchy"]
        value = f"{row['amount'] / 1000:g}"
        source.append(f"{hierarchy} {row['item_name']} {value} {value}")
    text = "\n".join(source)
    rows = _parse_with_chain(text, 2, "profit_loss")
    assert next(v for label, v in rows if label.startswith("XVIII.")) == [30, 30]
    broken = _parse_with_chain(text.replace("215 215", "500 500"), 2, "profit_loss")
    assert not any(label.startswith("XVIII.") for label, _ in broken)


def test_dotted_note_ref_on_an_all_dash_row_is_not_a_value():
    # YKBNK prints "2.2 Kiralama İşlemlerinden Alacaklar 1.12 - - - - - -":
    # 1.12 is its note. Read as TL it became 1,120 once the filing printed millions.
    from src.audit_reports.extractor import _parse_rows
    [(label, values)] = _parse_rows("2.2 Kiralama İşlemlerinden Alacaklar 1.12 - - - - - -", 6)
    assert values == [0, 0, 0, 0, 0, 0]


def test_two_dot_note_ref_is_not_split_into_a_value_in_the_pl_candidate():
    # GARAN 2026Q3 unconsolidated p.14: "X. OTHER PROVISIONS (-) 5.4.6 1,854 231 310 (2)".
    from src.audit_reports.extractor import _parse_rows
    [(_, values)] = _parse_rows("X. OTHER PROVISIONS (-) 5.4.6 1,854 231 310 (2)", 4,
                                keep_small_negatives=True)
    assert values == [1854, 231, 310, -2]
