"""A short row never takes the statement's labelled total as its prior triplet."""
from src.audit_reports.extractor import _fitz_merge_rows, _parse_rows


def test_minority_row_keeps_grand_total_apart():
    text = ("16.6.2 Dönem Net Kar veya Zararı 6.420.171 - 6.420.171 6.175.535 - 6.175.535\n"
            "16.7. Azınlık Payları - - -\n"
            "YÜKÜMLÜLÜKLER TOPLAMI 67.815.938 123.247.451 191.063.389 "
            "55.057.923 98.536.546 153.594.469\n")
    rows = _parse_rows(_fitz_merge_rows(text, 6), 6)
    minority = next(v for label, v in rows if label.startswith("16.7"))
    assert minority[3:] == [None, None, None]
    assert any("TOPLAMI" in label and v[2] == 191063389 for label, v in rows)
