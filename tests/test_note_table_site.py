"""The site's audit tables beside the dataset of every table: what is the same row, what is a difference."""

from __future__ import annotations

import sqlite3

import pytest

from src.audit_reports import note_table_dataset as D
from src.audit_reports import note_table_site as S
from src.audit_reports.schema import init_schema

KEY = ("AKBNK", "2025Q4", "unconsolidated")
ROWS = [(7, "II. Yatırım Faaliyetlerinden Kaynaklanan Net Nakit Akışı (+/-)"), (8, "2.1.İktisap Edilen İştirakler (-)"), (9, "2.9.Diğer (+/-)"), (10, "III. Finansman Faaliyetlerinden Sağlanan Net Nakit (+/-)")]


@pytest.mark.parametrize("site, new, ratio, what", [
    (None, 0.0, False, None), (0.0, 5.0, False, "only in the dataset"), (5.0, None, False, "only on the site"), (5.0, 5.0, False, "same"),
    (-5.0, 5.0, False, "sign"), (100.0, 101.0, False, "rounding"), (100.0, 110.0, False, "different"), (18.41, 18.42, True, "rounding"), (18.41, 18.61, True, "different"),
])
def test_a_dash_is_no_difference_and_a_ratio_is_compared_in_its_decimals(site, new, ratio, what):
    assert S.judge(site, new, ratio) == what


def databases(tmp_path, site_rows, figures, capital=(), said=(), staff=None):
    site = sqlite3.connect(tmp_path / "site.db")
    init_schema(site)
    site.execute("INSERT INTO bank_audit_extractions (bank_ticker, period, kind, pdf_path, success) VALUES (?,?,?,'x',1)", KEY)
    site.executemany("INSERT INTO bank_audit_cash_flow (bank_ticker, period, kind, item_order, hierarchy, item_name, amount) VALUES (?,?,?,?,?,?,?)",
                     [(*KEY, n, *r) for n, r in enumerate(site_rows)])
    site.executemany("INSERT INTO bank_audit_capital (bank_ticker, period, kind, period_type, cet1_capital, cet1_ratio) VALUES (?,?,?,?,?,?)", [(*KEY, *c) for c in capital])
    if staff:
        site.execute("INSERT INTO bank_audit_profile (bank_ticker, period, kind, personnel) VALUES (?,?,?,?)", (*KEY, staff[0]))
    site.commit()
    new = sqlite3.connect(tmp_path / "new.db")
    new.executescript(D.SCHEMA)
    new.execute("INSERT INTO report_filings (bank_ticker, period, kind, bank_group, printed_unit, source_file, reader_version, tables_read, figures_printed,"
                " figures_in_layout, figures_as_printed, numbers_left_out) VALUES (?,?,?,'deposit','bin','x','x',1,1,1,0,0)", KEY)
    new.executemany("INSERT INTO report_rows VALUES ('stmt-cash',?,?,?,NULL)", [(no, n, label) for n, (no, label) in enumerate(ROWS)])
    new.executemany("INSERT INTO report_row_labels VALUES (?,?,?,'stmt-cash',?,?)", [(*KEY, *x) for x in said])
    new.executemany("INSERT INTO report_figures VALUES (?,?,?,?,?,?,NULL,?,?,'proven','row',9)", [(*KEY, t, no, c, v, v) for t, no, c, v in figures])
    if staff:
        new.execute("INSERT INTO report_sentence_figures (bank_ticker, period, kind, item, item_name, value, verdict, evidence, source_page, sentence)"
                    " VALUES (?,?,?,'personnel','x',?,'read','',9,'x')", (*KEY, staff[1]))
    new.commit()
    return S.compare(tmp_path / "site.db", tmp_path / "new.db")


def test_rows_are_paired_by_name_and_between_two_pairs_by_code_or_figures(tmp_path):
    x = databases(
        tmp_path,
        [("II.", "Yatırım Faaliyetlerinden Kaynaklanan Net Nakit Akışı", 50.0), ("", "Ortaklıklar (İş", -7.0), ("2.9", "fonlar", 57.0),
         ("", "1 OCAK - 31 ARALIK", 202.0), ("III.", "Finansman Faaliyetlerinden Sağlanan Net Nakit", 12.0)],
        [("stmt-cash", 7, 2, 50.0), ("stmt-cash", 8, 2, -7.0), ("stmt-cash", 9, 2, 75.0), ("stmt-cash", 10, 2, -12.0)],
    )
    assert x["counts"]["cash flow"] == {"reports": 1, "same": 2, "different": 1, "sign": 1, "only on the site": 1}
    assert [(act, v, w) for _, act, *_, v, w, _, _, _, _ in x["list"]] == [("different", 57.0, 75.0), ("sign", 12.0, -12.0), ("only on the site", 202.0, None)]
    text = "\n".join(S.report(x))
    assert "1 reports in both" in text and "diff|cash flow|different|AKBNK_2025Q4_u|2.9 fonlar amount|57|75|proven|row|p.9|" in text


def test_a_note_is_looked_up_in_the_cell_of_its_form_and_period(tmp_path):
    x = databases(tmp_path, [], [("form-03", 42, 1, 900.0), ("form-03", 42, 2, 800.0), ("form-03", 87, 1, 12.5)],
                  capital=[("current", 900.0, 12.5), ("prior", 810.0, None)])
    assert x["counts"]["bank_audit_capital"] == {"reports": 1, "same": 2, "different": 1}
    assert x["list"][0][5:8] == ("cet1_capital prior", 810.0, 800.0)
    assert "cash flow" in x["counts"] and "same" not in x["counts"]["cash flow"]


def test_a_figure_out_of_a_sentence_is_compared_too(tmp_path):
    """It has no row and no column, so nothing stands beside it to be added up (2027-01-02: the run stopped there)."""
    x = databases(tmp_path, [], [("form-03", 42, 1, 900.0)], staff=(12000, 12100))
    assert x["counts"]["bank_audit_profile"] == {"reports": 1, "different": 1}
