"""NPL movement layouts found while clearing the 2026-12-11 validation failures."""
from __future__ import annotations

from src.audit_reports.npl_disclosure import row_text
from src.audit_reports.npl_movement import _match_row_label, _merge_wrapped_labels, outflow_cells
from src.audit_reports.source_capture import _npl_table_rows


def test_outflow_row_with_one_unparenthesised_cell_is_a_reversal():
    # ING 2026Q3: "Kayıttan düşülen (-) - (9) 25" — V closes at 1,168 only with +25.
    assert outflow_cells((0.0, -9.0, 25.0)) == (0.0, 9.0, -25.0)
    # Single-convention rows stay magnitudes either way.
    assert outflow_cells((-1.0, None, -3.0)) == (1.0, None, 3.0)
    assert outflow_cells((4.0, 0.0, 6.0)) == (4.0, 0.0, 6.0)


def test_halkb_typo_continuation_merges_into_transfers_in():
    merged = _merge_wrapped_labels([
        "Transfers from other categories of loans under non-",
        "perfmorming (+) - 3.394.398 1.011.089"])
    assert len(merged) == 1 and _match_row_label(merged[0]) == "transfers_in"


def test_cells_printed_above_their_balance_label():
    # COLENDI 2026Q1: "- - -" then "Önceki Dönem Sonu Bakiyesi".
    merged = _merge_wrapped_labels(["- - -", "Önceki Dönem Sonu Bakiyesi",
                                    "Dönem İçinde İntikal (+) 26.725 - -"])
    assert [_match_row_label(m) for m in merged] == ["opening_balance", "additions"]
    assert _match_row_label(row_text("- - -", "Önceki Dönem Sonu Bakiyesi")) == "opening_balance"
    # A labelled row is never re-read.
    assert row_text("Diğer - - -", "Dönem Sonu Bakiyesi") == "Diğer - - -"


def test_klnma_write_off_label():
    assert _match_row_label("Kayıttan Silinen (-) - - -") == "write_offs"


def test_other_alone_does_not_make_a_stock_table_a_movement_table():
    # GARAN 2023Q4: NPL collateral by III/IV/V with a "Diğer" row.
    lines = ["III. Grup IV. Grup V. Grup",
             "Nakit 44,879 184 - 45,063",
             "İpotek 5,241,064 139,096 - 5,380,160",
             "Diğer 4,763,459 4,511,920 - 9,275,379",
             "Toplam 11,637,824 5,865,505 4,150,324 21,653,653"]
    rows, _context = _npl_table_rows(lines)
    assert rows == set()


def test_untraceable_nil_rows_are_not_source_rows():
    lines = ["III. Grup IV. Grup V. Grup",
             "Önceki Dönem Sonu Bakiyesi 479 271 1.270",
             "Dönem İçinde İntikal (+) 2.929 146 115",
             "Dönem İçinde Tahsilat (-) 125 217 171",
             "Diğer - - -",
             "- - -",
             "Dönem Sonu Bakiyesi 3.283 200 1.214",
             "Karşılık (-) 1.082 877 1.288",
             "Bilançodaki net bakiyesi 2.201 -677 -74"]
    rows, _context = _npl_table_rows(lines)
    assert 6 not in rows  # the label-less dash line (ALBRK 2026Q3)
    assert {2, 3, 4, 5, 7} <= rows
