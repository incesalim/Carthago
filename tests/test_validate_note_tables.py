"""validate_note_tables: the per-filing verdicts the analyst reads.

Anchors come from audit_narrow_vs_wide over the full schema and are
monkeypatched here; the row identities, continuity and the verdict logic run
on a minimal tables DB.
"""
from __future__ import annotations

import importlib.util
import sqlite3
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]


@pytest.fixture
def mod():
    spec = importlib.util.spec_from_file_location(
        "validate_note_tables", REPO / "scripts" / "analyst" / "validate_note_tables.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _tables() -> sqlite3.Connection:
    t = sqlite3.connect(":memory:")
    t.executescript("""
    CREATE TABLE bank_audit_document_tables (bank_ticker TEXT, period TEXT, kind TEXT);
    CREATE TABLE bank_audit_deposit_maturity_full (
        bank_ticker TEXT, period TEXT, kind TEXT, instance_no INTEGER, measure TEXT,
        period_label TEXT, heading TEXT, row_order INTEGER, label TEXT, row_role TEXT,
        band_order INTEGER, band TEXT, amount REAL, page INTEGER, block_id INTEGER, source_unit TEXT);
    CREATE TABLE bank_audit_leverage_full (
        bank_ticker TEXT, period TEXT, kind TEXT, period_label TEXT, row_order INTEGER,
        template_row INTEGER, label TEXT, row_role TEXT, amount REAL, amount_prior REAL,
        page INTEGER, block_id INTEGER, source_unit TEXT);
    """)
    parts = [("B", p, "unconsolidated") for p in ("2025Q4", "2026Q1", "2026Q2", "2026Q3")]
    t.executemany("INSERT INTO bank_audit_document_tables VALUES (?,?,?)", parts)

    def dep(period, label, demand, m1, total, inst=0, pl="current"):
        for i, (band, v) in enumerate((("demand", demand), ("m1", m1), ("total", total))):
            t.execute("INSERT INTO bank_audit_deposit_maturity_full VALUES "
                      "('B',?,'unconsolidated',?,'balance',?,NULL,?,?,NULL,?,?,?,1,1,'bin')",
                      (period, inst, pl, hash(label) % 100, label, i, band, v))
    # 2025Q4: clean
    dep("2025Q4", "Saving", 100.0, 200.0, 300.0)
    dep("2025Q4", "Commercial", 50.0, 70.0, 120.0)
    # 2026Q1: clean, and its prior table repeats 2025Q4's figures (continuity holds)
    dep("2026Q1", "Saving", 110.0, 210.0, 320.0)
    dep("2026Q1", "Commercial", 55.0, 75.0, 130.0)
    dep("2026Q1", "Saving", 100.0, 200.0, 300.0, inst=1, pl="prior")
    dep("2026Q1", "Commercial", 50.0, 70.0, 120.0, inst=1, pl="prior")
    # 2026Q2: one row glued in from another table breaks total = Σ bands
    dep("2026Q2", "Saving", 120.0, 220.0, 340.0)
    dep("2026Q2", "Bank deposits", 4276.0, 51364.0, 99999.0)
    # 2026Q3: nothing — in scope, missing
    for p, v in (("2025Q4", 5.0), ("2026Q1", 5.1)):
        t.execute("INSERT INTO bank_audit_leverage_full VALUES "
                  "('B',?,'unconsolidated','current',1,15,'Leverage',NULL,?,NULL,1,1,'bin')", (p, v))
    return t


def test_verdicts(mod, monkeypatch):
    # leverage 2025Q4 agrees with the main table, 2026Q1 does not
    monkeypatch.setattr(mod, "anchors", lambda tab, aud: {
        ("leverage", "B", "2025Q4", "unconsolidated"): [1, 0],
        ("leverage", "B", "2026Q1", "unconsolidated"): [1, 1],
    })
    checks, status = mod.validate(_tables(), None)
    st = {(lane, p): s for lane, _b, p, _k, s, _r in status}
    assert st[("deposit_maturity", "2025Q4")] == "arithmetic_only"   # nothing outside to check
    assert st[("deposit_maturity", "2026Q1")] == "verified"          # continuity vs 2025Q4
    assert st[("deposit_maturity", "2026Q2")] == "contradicts"       # glued row
    assert st[("deposit_maturity", "2026Q3")] == "missing"
    assert st[("leverage", "2025Q4")] == "verified"
    assert st[("leverage", "2026Q1")] == "contradicts"
    why = {(lane, p): r for lane, _b, p, _k, _s, r in status}
    assert "Bank deposits" in why[("deposit_maturity", "2026Q2")]
    assert "continuity 100% vs 2025Q4" in why[("deposit_maturity", "2026Q1")]
    assert any(c[4] == "continuity" and c[5] == "pass" for c in checks)


def test_continuity_fails_when_prior_figures_are_not_there(mod, monkeypatch):
    monkeypatch.setattr(mod, "anchors", lambda tab, aud: {})
    t = _tables()
    t.execute("UPDATE bank_audit_deposit_maturity_full SET amount = amount + 7 "
              "WHERE period='2026Q1' AND period_label='prior'")
    _checks, status = mod.validate(t, None)
    st = {(lane, p): s for lane, _b, p, _k, s, _r in status}
    assert st[("deposit_maturity", "2026Q1")] == "contradicts"


def test_report_counts(mod, monkeypatch):
    monkeypatch.setattr(mod, "anchors", lambda tab, aud: {})
    _checks, status = mod.validate(_tables(), None)
    text = mod.report(status)
    assert "deposit_maturity" in text and "TOTAL" in text


def test_pdf_lookup_finds_printed_figures_and_flags_a_stranger(tmp_path):
    fitz = pytest.importorskip("fitz")
    spec = importlib.util.spec_from_file_location(
        "check_note_tables_pdf", REPO / "scripts" / "analyst" / "check_note_tables_pdf.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((50, 72), "Tasarruf Mevduati 1.234.567 (89.012) 9,561 %12,40")
    path = tmp_path / "B_2026Q1_unconsolidated.pdf"
    doc.save(path)
    nums = m.page_numbers(fitz.open(path), 1)
    assert m._found(1234567.0, 1, nums)
    assert m._found(-89012.0, 1, nums)          # outflow printed in parentheses
    assert m._found(9.561, 1, nums)              # either reading
    assert m._found(12.4, 1, nums)
    assert m._found(1234567000.0, 1000, nums)    # a filing in millions
    assert not m._found(1234568.0, 1, nums)
