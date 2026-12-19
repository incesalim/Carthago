"""ISCTR prints a nil NPL-movement cell as nothing at all (no dash).

Source capture must place each printed amount in its own group column and mark
the others BLANK, instead of taking the last three tokens (which shifts every
amount into the wrong group and drops one- and two-value rows).
"""
from src.audit_reports.npl_disclosure import recover_nil_fragments

COL = (360.0, 420.0, 480.0)  # right edges of Group III / IV / V


def row(label, *cells):
    """cells: (column index, text) pairs, right-aligned on the column edge."""
    out = [(60.0, 60.0 + 6 * len(label), label)]
    for c, text in cells:
        out.append((COL[c] - 6 * len(text), COL[c], text))
    return out


LINES = [
    [(300.0, 320.0, "III."), (322.0, 345.0, "Grup"), (380.0, 395.0, "IV."), (397.0, 420.0, "Grup"),
     (450.0, 460.0, "V."), (462.0, 480.0, "Grup")],
    row("Önceki Dönem Sonu Bakiyesi", (0, "25.402"), (1, "23.232"), (2, "27.409")),
    row("Diğer", (2, "151")),
    row("Diğer Donuk Alacak Hesaplarına Çıkış (-)", (0, "43.918"), (1, "21.451")),
    row("Dönem Sonu Bakiyesi", (0, "22.610"), (1, "41.472"), (2, "37.741")),
    row("Karşılık (-)", (0, "11.737"), (1, "24.624"), (2, "25.178")),
    row("Bilançodaki Net Bakiyesi", (0, "10.873"), (1, "16.848"), (2, "12.563")),
]


def test_capture_places_sparse_amounts_by_column_and_marks_blanks():
    corrected, fragments = recover_nil_fragments(LINES, fill_blanks=True)
    assert [t[2] for t in corrected[2][-3:]] == ["-", "-", "151"]
    assert [t[2] for t in corrected[3][-3:]] == ["43.918", "21.451", "-"]
    assert fragments[2][0] == [] and fragments[2][1] == []
    assert fragments[2][2][0]["text"] == "151"
    assert fragments[3][2] == []
    # Complete rows are untouched.
    assert corrected[1] == LINES[1]


def test_extraction_path_is_unchanged_without_the_flag():
    corrected, fragments = recover_nil_fragments(LINES)
    assert corrected == [list(r) for r in LINES] and fragments == {}


def test_misaligned_amount_is_never_placed():
    lines = list(LINES)
    lines[2] = row("Diğer", (2, "151"))
    lines[2][-1] = (lines[2][-1][0] - 30, lines[2][-1][1] - 30, "151")  # between IV and V
    corrected, fragments = recover_nil_fragments(lines, fill_blanks=True)
    assert 2 not in fragments and corrected[2] == list(lines[2])


def test_a_balance_row_missing_a_cell_is_not_filled():
    lines = list(LINES)
    lines[4] = row("Dönem Sonu Bakiyesi", (0, "22.610"), (2, "37.741"))
    _, fragments = recover_nil_fragments(lines, fill_blanks=True)
    assert 4 not in fragments
