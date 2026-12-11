"""Equity-change printing slips, the TAKAS blank-total layout, the reviewed
source-defect ledger, and HALKB's English NPL transfer wrap (2026-12-11)."""
from __future__ import annotations

from scripts.revalidate_audit_db import _EQ_SOURCE_DEFECTS, _waive_reviewed_failures
from src.audit_reports import equity_change as e
from src.audit_reports.bank_profile import _realign_kpi_table
from src.audit_reports.npl_movement import _merge_wrapped_labels
from src.audit_reports.validator import ValidationResult

_DASHES10 = "- - - - - - - - - -"


def test_ungrouped_parenthesised_total_is_one_amount():
    # KLNMA 2022Q2 cons: "(1000)" was read as 100 and 0, dropping row XI.
    line = f"XI. Kar Dağıtımı {_DASHES10} 814.047 (815.047) - (1000) - (1000)"
    fit = e._try_fit(e._parse_row_tokens(line, 16), 16)
    assert fit is not None
    assert fit[10:16] == [814047.0, -815047.0, 0.0, -1000.0, 0.0, -1000.0]


def test_doubled_separator_is_one_amount():
    # KLNMA 2023Q1 cons closing row prints "158..727".
    line = ("Dönem Sonu Bakiyesi (III+IV+…...+X+XI) 2.500.000 4.038 - 206.074 - (506) - - "
            "158..727 1.467 2.278.404 1.701.094 660.053 7.509.351 - 7.509.351")
    fit = e._try_fit(e._parse_row_tokens(line, 16), 16)
    assert fit is not None and fit[8] == 158727.0 and fit[13] == 7509351.0


def test_mixed_separator_in_dot_grouped_row():
    # TAKAS 2024Q4 prints "1,819.565" in a dot-grouped table.
    line = f"XI. Kar dağıtımı {_DASHES10} 1,819.565 (3.639.129) - (1.819.564) - (1.819.564)"
    assert e._parse_row_tokens(line, 16)[10] == 1819565.0


def test_slip_repair_never_changes_a_row_that_already_reconciles():
    line = f"XI. Kar Dağıtımı {_DASHES10} 1.000 (1.000) - - - -"
    assert e._parse_row_tokens(line, 16)[10:12] == [1000.0, -1000.0]


def test_small_milyon_negative_wins_over_masked_read_inside_tolerance():
    # EMLAK 2026Q3 (Milyon TL): "(10)" was masked as a note; the shifted read
    # still passed the 39-unit gate and put -3.963 under an OCI column.
    line = ("VI. İç Kaynaklardan Gerçekleştirilen Sermaye Artırımı 3.973 - - (10) - - - - - - "
            "(3.963) - - - -")
    fit = e._try_fit(e._parse_row_tokens(line, 14), 14)
    assert fit[0] == 3973.0 and fit[3] == -10.0 and fit[10] == -3963.0 and fit[13] == 0.0


def test_blank_total_inferred_only_when_grand_total_confirms():
    row = [600000.0, 33019.0] + [0.0] * 11 + [None, 0.0, 633019.0]
    assert e._infer_blank_total(row, 16)[13] == 633019.0
    wrong = [600000.0, 33019.0] + [0.0] * 11 + [None, 0.0, 633000.0]
    assert e._infer_blank_total(wrong, 16)[13] is None
    assert e._infer_blank_total(row[:14], 14) == row[:14]


def test_reviewed_source_defect_is_waived_only_on_exact_values():
    reviewed = _EQ_SOURCE_DEFECTS[("ICBCT", "2023Q2", "consolidated")]
    check, node, expected, actual = sorted(reviewed)[0]
    exact = ValidationResult()
    exact.add_pass()
    exact.add_fail(check, node, expected, actual)
    exact = _waive_reviewed_failures(exact, reviewed)
    assert (exact.failed, exact.passed, exact.skipped, exact.failures) == (0, 1, 1, [])

    changed = ValidationResult()
    changed.add_fail(check, node, expected, actual + 1)
    changed = _waive_reviewed_failures(changed, reviewed)
    assert changed.failed == 1 and len(changed.failures) == 1


def test_halkb_english_transfer_wrap_without_space():
    lines = ["Transfers from other categories of loans under non-",
             "performing(+) - 1.063.512 2.390.326"]
    assert _merge_wrapped_labels(lines) == [
        "Transfers from other categories of loans under non- performing(+) - 1.063.512 2.390.326"]


def test_kpi_table_with_date_header_on_first_label_is_realigned():
    # DENIZ 2024Q1: the branch count was read as personnel.
    text = ("Şube Sayısı \n31/03/2024 \n31/12/2023 \nPersonel Sayısı \n643 \n641 \n"
            "ATM Sayısı \n12.696 \n12.720 \nPOS Sayısı \n3.067 \n3.080 \n")
    fixed = _realign_kpi_table(text)
    assert "Şube Sayısı 643 641" in fixed and "Personel Sayısı 12.696 12.720" in fixed
    assert _realign_kpi_table("Şube Sayısı 643 641 Personel Sayısı 12.696") == (
        "Şube Sayısı 643 641 Personel Sayısı 12.696")
