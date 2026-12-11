"""KLNMA 2022Q1-Q3 consolidated FX header on staggered baselines."""
from src.audit_reports.fx_position import _parse_header_columns, _stacked_header


def test_staggered_currency_headings_join_in_x_order():
    lines = [[(300.0, "ABD"), (420.0, "Diğer")],
             [(240.0, "AVRO"), (480.0, "Toplam")],
             [(300.0, "Doları"), (420.0, "YP(*)")]]
    cols = _parse_header_columns(lines[1])
    assert cols == ["EUR", "TOTAL"]
    assert _stacked_header(lines, 1, cols) == ["EUR", "USD", "OTHER", "TOTAL"]


def test_neighbour_with_other_words_is_not_folded_in():
    lines = [[(100.0, "Varlıklar"), (300.0, "ABD")],
             [(240.0, "AVRO"), (480.0, "Toplam")]]
    assert _stacked_header(lines, 1, ["EUR", "TOTAL"]) == ["EUR", "TOTAL"]
