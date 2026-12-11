"""Layout repairs found on the 2026Q2/Q3 filings (millions-unit era).

Each case is a real filing whose stored partition failed its validator because
the reader lost or shifted a cell. Skipped under CI's minimal deps (the
extractor modules import fitz at module level).
"""
import pytest

pytest.importorskip("fitz")

from src.audit_reports.equity_change import _parse_row_tokens  # noqa: E402
from src.audit_reports.extractor import (  # noqa: E402
    _STRAY_MARKER_PREFIX_RX,
    _label_then_value_rows,
    _rejoin_split_value_rows,
    _unglue_markers,
)
from src.audit_reports.oci import _paren_value_oci_text  # noqa: E402
from src.audit_reports.repricing import _foots, _value_tokens  # noqa: E402


def _tok(x0, x1, text, y0):
    return (x0, x1, text, y0)


def test_value_bucket_rejoins_the_row_it_was_split_from():
    # AKBNK 2026Q3 consolidated off-balance, row 1.1.1: label and the prior
    # triplet share one bucket, the current triplet lands 1px lower in the next.
    merged = {
        289: [_tok(180, 246, "1.1.1Devlet", 288.5), _tok(252, 284, "İhale", 288.5),
              _tok(1074, 1105, "1.952", 292.4), _tok(1153, 1191, "36.248", 292.4),
              _tok(1239, 1276, "38.200", 292.4)],
        294: [_tok(809, 840, "3.493", 293.5), _tok(888, 925, "33.523", 293.5),
              _tok(973, 1011, "37.016", 293.5)],
        306: [_tok(180, 225, "1.1.2Dış", 305.6)],
    }
    out = _rejoin_split_value_rows(merged)
    assert sorted(out) == [289, 306]
    texts = [t[2] for t in sorted(out[289], key=lambda t: t[0])]
    assert texts[2:] == ["3.493", "33.523", "37.016", "1.952", "36.248", "38.200"]


def test_stacked_value_rows_in_the_same_columns_stay_apart():
    # Two printed rows whose values share columns are never folded together,
    # and a marker glued to its label ("1.1.2Dış") is not a value.
    merged = {
        100: [_tok(180, 225, "1.1.2Dış", 100.0), _tok(800, 840, "5", 100.0)],
        104: [_tok(800, 840, "7", 104.0)],
        120: [_tok(180, 225, "1.1.3Diğer", 120.0)],
        124: [_tok(800, 840, "9", 124.0)],
    }
    assert sorted(_rejoin_split_value_rows(merged)) == [100, 104, 120, 124]


def test_stray_glyph_before_a_marker_is_dropped():
    text = "c3.2. Alım Satım Amaçlı Türev (3) 36.584 58.133 94.717\nc. not a marker"
    assert _STRAY_MARKER_PREFIX_RX.sub("", text).splitlines() == [
        "3.2. Alım Satım Amaçlı Türev (3) 36.584 58.133 94.717", "c. not a marker"]


def test_glued_markers_are_split_and_label_value_pairs_counted():
    assert _unglue_markers("1.1.1Alınan Faizler\nI.BANKACILIK") == (
        "1.1.1 Alınan Faizler\nI. BANKACILIK")
    text = "I. Dönem Karı\n45.933 30.112\nII. Diğer Kapsamlı Gelirler\n(14.301) 2.004"
    assert _label_then_value_rows(text, r"^\s*I{1,3}\.") == 2


def test_small_bracketed_loss_before_the_only_value_reads_as_negative():
    # PASHA 2026Q3 OCI: "(1)" is a -1 million current figure, not a footnote.
    text = ("II. DİĞER KAPSAMLI GELİRLER (1) 14\n"
            "2.2.6 Kâr veya zararda ... vergiler - (6)\n"
            "I. DÖNEM KARI/ZARARI 280 443")
    assert _paren_value_oci_text(text).splitlines() == [
        "II. DİĞER KAPSAMLI GELİRLER -1 14",
        "2.2.6 Kâr veya zararda ... vergiler - (6)",
        "I. DÖNEM KARI/ZARARI 280 443",
    ]


def test_equity_row_with_a_small_loss_and_a_doubled_total():
    # EMLAK 2026Q3 unconsolidated prints 15 cells (the total twice) and "(7)".
    line = ("I. Önceki Dönem Sonu Bakiyesi 1.027 - - 10 - (7) - - (258) 46 "
            "17.287 - 13.853 31.958 31.958")
    vals = _parse_row_tokens(line, 14)
    assert vals[:14] == [1027.0, 0.0, 0.0, 10.0, 0.0, -7.0, 0.0, 0.0, -258.0, 46.0,
                         17287.0, 0.0, 13853.0, 31958.0]


def test_repricing_position_row_keeps_small_losses_that_foot():
    # COLENDI 2026Q3: "(40)" is a bucket cell; the row foots only with it.
    row = [(0, 1, w) for w in
           "Toplam Pozisyon (1.317) (40) 755 1.322 - (720) -".split()]
    assert len(_value_tokens(row)) == 6
    whole = _value_tokens(row, keep_markers=True)
    assert len(whole) == 7 and _foots(whole)
    assert not _foots(["(1.317)", "755", "1.322", "-", "(720)", "(40)", "5"])


def test_capital_transitional_column_is_not_the_prior_period():
    from src.audit_reports.capital_adequacy import (
        _BOTH_PERIODS_RX, _CURRENT_HEAD_RX, _PRIOR_HEAD_RX, _transitional_head)
    # SKBNK / ZIRAAT: "Current Period | Amounts related to treatment before 1/1/2014".
    skbnk = ["I. Explanations Related to Shareholders' Equity (cont'd)",
             "Amounts related to", "treatment before", "Current Period 1/1/2014(*)",
             "COMMON EQUITY TIER 1 CAPITAL"]
    ziraat_prior = ["1/1/2014 Öncesi", "Önceki Dönem Uygulamaya İlişkin",
                    "31 Aralık 2021 Tutar*", "ÇEKİRDEK SERMAYE"]
    assert _transitional_head(skbnk, _CURRENT_HEAD_RX)
    assert not _transitional_head(skbnk, _PRIOR_HEAD_RX)
    assert _transitional_head(ziraat_prior, _PRIOR_HEAD_RX)
    # A data row named "Prior Period Profit" is not a column header.
    assert not _transitional_head(["Prior Period Profit 2,443,517 -", "1/1/2014"],
                                  _PRIOR_HEAD_RX)
    # BURGAN prints both periods (each with its 1/1/2014 column) on one line.
    assert _BOTH_PERIODS_RX.search("Current Period Treatment Prior Period Treatment")


def test_leverage_row_number_line_is_recognised():
    from src.audit_reports.liquidity import _ROW_NUMBER_VALUE_RX
    assert _ROW_NUMBER_VALUE_RX.match("15 %7.16").group(1) == "%7.16"
    assert not _ROW_NUMBER_VALUE_RX.match("15 Kaldıraç oranı %7.16")
