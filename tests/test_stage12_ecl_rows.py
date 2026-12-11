"""Stage 1/2 provision rows (credit_quality loans_ecl_brsa) and the derived total.

YKBNK's English reports word the rows "12-month provisions for expected credit
losses" / "Significant increase in credit risk"; EXIM's drop "Significant"; and
Milyon TL filings print a small Stage-2 provision as one digit. Each went
unread, so bank_audit_stages carried Stage-2 books with no Stage-2 provision and
the site's Stage-2 cover divided the provisions of some banks by the books of
more.
"""
from scripts.build_bank_audit_stages import _derived_stage_row
from src.audit_reports.credit_quality import _extract_stage12_ecl_from_page


def _one(text, **kw):
    rows = _extract_stage12_ecl_from_page(1, text, **kw)
    assert len(rows) == 1
    return rows[0].stage1, rows[0].stage2


def test_ykbnk_english_labels():
    text = ("Standard loans Loans under close monitoring\n"
            "12-month provisions for expected credit losses 8.084 -\n"
            "Significant increase in credit risk - 21.921\n"
            "Total 8.084 21.921")
    assert _one(text, unit_scale=1000) == (8084, 21921)
    older = text.replace("expected credit losses", "possible losses")
    assert _one(older) == (8084, 21921)


def test_exim_increase_without_significant():
    text = ("Current Period Standard Loans Loans Under Close Monitoring\n"
            "12 months expected credit loss 96.397 -\n"
            "Increase in credit risk - 3.611\n")
    assert _one(text) == (96397, 3611)


def test_bare_increase_in_prose_is_not_a_row():
    text = ("12 months expected credit loss 96.397 -\n"
            "increase in credit risk since initial recognition, 12 months later\n")
    # Prose is no Stage-2 row, and a block without one is not the table.
    assert _extract_stage12_ecl_from_page(1, text) == []


def test_one_digit_provision_in_milyon_filing():
    text = ("12 Aylık Beklenen Zarar Karşılığı 451 -\n"
            "Kredi Riskinde Önemli Artış - 7\n")
    assert _one(text, unit_scale=1000) == (451, 7)
    # Thousand-TL filings keep the floor: a lone 7 there is a reference mark.
    assert _one(text) == (451, None)


def test_policy_prose_stage_marker_is_not_a_value():
    text = ("12 Aylık Beklenen Zarar Karşılığı (1. Aşama) Finansal tablolara ilk\n"
            "Kredi Riskinde Önemli Artış (2.Aşama) Finansal tablolara ilk alındığı\n")
    assert _extract_stage12_ecl_from_page(1, text, unit_scale=1000) == []


def _row(s, e):
    return _derived_stage_row(("B", "2026Q2", "unconsolidated", "current", *s, *e))


def test_total_ecl_unknown_when_a_stage_book_has_no_provision():
    assert _row((100, 50, 10), (None, None, 8))[11] is None
    assert _row((100, 50, 10), (1, 2, 8))[11] == 11
    # A stage with no book needs no provision.
    assert _row((100, 0, None), (1, None, None))[11] == 1
