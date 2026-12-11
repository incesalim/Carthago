"""VAKBN 2022Q1/Q3 cons print a child under the wrong parent code (2026-12-11)."""
from __future__ import annotations

from src.audit_reports.extractor import StatementRow, _repair_child_before_parent


def _row(h, cur, pri):
    return StatementRow(order=0, hierarchy=h, name=h, footnote=None, cur_total=cur, pri_total=pri)


def test_child_printed_before_its_claimed_parent_is_renumbered():
    rows = [_row("3.2.1.", 15251300, 14493825), _row("3.2.1.1.", 7806092, 7258231),
            _row("3.2.2.2.", 7445208, 7235594), _row("3.2.2.", 222114492, 256348102),
            _row("3.2.2.1.", 43755900, 70401805), _row("3.2.2.2.", 178358592, 185946297)]
    _repair_child_before_parent(rows)
    assert [r.hierarchy for r in rows] == [
        "3.2.1.", "3.2.1.1.", "3.2.1.2.", "3.2.2.", "3.2.2.1.", "3.2.2.2."]


def test_no_renumber_when_parent_does_not_foot():
    rows = [_row("3.2.1.", 15251300, 14493825), _row("3.2.1.1.", 7806092, 7258231),
            _row("3.2.2.2.", 7445000, 7235594), _row("3.2.2.", 1, 1)]
    _repair_child_before_parent(rows)
    assert rows[2].hierarchy == "3.2.2.2."
