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
    parts = [("B", p, "unconsolidated") for p in ("2025Q1", "2025Q3", "2025Q4", "2026Q1", "2026Q2", "2026Q3")]
    t.executemany("INSERT INTO bank_audit_document_tables VALUES (?,?,?)", parts)

    # a fixed row order per label: hash(label) % 100 depended on PYTHONHASHSEED
    # and merged two rows whenever two labels collided (seeds 7, 36)
    order = {"Saving": 1, "Commercial": 2, "Public": 3, "Other": 4, "Bank deposits": 5}

    def dep(period, label, demand, m1, total, inst=0, pl="current", block=1, unit="bin"):
        for i, (band, v) in enumerate((("demand", demand), ("m1", m1), ("total", total))):
            t.execute("INSERT INTO bank_audit_deposit_maturity_full VALUES "
                      "('B',?,'unconsolidated',?,'balance',?,NULL,?,?,NULL,?,?,?,1,?,?)",
                      (period, inst, pl, order[label], label, i, band, v, block, unit))
    year_end = (("Saving", 100.0, 200.0, 300.0), ("Commercial", 50.0, 70.0, 120.0),
                ("Public", 11.0, 12.0, 23.0), ("Other", 3.0, 4.0, 7.0))
    # 2025Q1: clean (so 2026Q1 has both year references)
    dep("2025Q1", "Saving", 80.0, 170.0, 250.0)
    # 2025Q3: clean (the lane prints in Q3, so a Q3 without it is missing)
    dep("2025Q3", "Saving", 90.0, 190.0, 280.0)
    # 2025Q4: clean
    for row in year_end:
        dep("2025Q4", *row)
    # 2026Q1: clean, and its prior table repeats 2025Q4's figures (continuity holds)
    dep("2026Q1", "Saving", 110.0, 210.0, 320.0)
    dep("2026Q1", "Commercial", 55.0, 75.0, 130.0)
    for row in year_end:
        dep("2026Q1", *row, inst=1, pl="prior", block=2)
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


def test_continuity_matches_each_block_to_its_own_filing_and_unit(mod, monkeypatch):
    """A flow block (prior = same quarter last year) next to a balance block
    (prior = last year-end), and a filing in millions printing a filing in
    thousands: both still vouch."""
    monkeypatch.setattr(mod, "anchors", lambda tab, aud: {})
    t = _tables()
    # 2025Q2 current figures that the 2026Q2 flow block repeats as its prior
    t.execute("INSERT INTO bank_audit_document_tables VALUES ('B','2025Q2','unconsolidated')")
    for lab, d, m, tot in (("I1", 1.0, 2.0, 3.0), ("I2", 4.0, 5.0, 9.0)):
        t.execute("INSERT INTO bank_audit_deposit_maturity_full VALUES "
                  "('B','2025Q2','unconsolidated',0,'interest_expense','current',NULL,1,?,NULL,0,'total',?,1,1,'bin')",
                  (lab, tot))
        for band, v in (("demand", d), ("m1", m)):
            t.execute("INSERT INTO bank_audit_deposit_maturity_full VALUES "
                      "('B','2025Q2','unconsolidated',0,'interest_expense','current',NULL,1,?,NULL,0,?,?,1,1,'bin')",
                      (lab, band, v))
    t.execute("DELETE FROM bank_audit_deposit_maturity_full WHERE period='2026Q2'")
    # 2026Q2 printed in millions: year-end balances rounded to the million
    # (stored in thousands), and a flow block repeating 2025Q2
    big = (("Saving", 1_234_400.0, 2_000_600.0, 3_235_000.0), ("Commercial", 50_000.0, 70_000.0, 120_000.0))
    for row in big:
        dep_rows = [(row[0], "demand", row[1]), (row[0], "m1", row[2]), (row[0], "total", row[3])]
        for lab, band, v in dep_rows:
            t.execute("INSERT INTO bank_audit_deposit_maturity_full VALUES "
                      "('B','2025Q4','unconsolidated',0,'balance','current',NULL,9,?,NULL,0,?,?,1,1,'bin')",
                      (lab, band, v))
            t.execute("INSERT INTO bank_audit_deposit_maturity_full VALUES "
                      "('B','2026Q2','unconsolidated',1,'balance','prior',NULL,9,?,NULL,0,?,?,1,2,'milyon')",
                      (lab, band, round(v / 1000) * 1000))
    for lab, band, v in (("I1", "demand", 1.0), ("I1", "m1", 2.0), ("I1", "total", 3.0),
                         ("I2", "demand", 4.0), ("I2", "m1", 5.0), ("I2", "total", 9.0)):
        t.execute("INSERT INTO bank_audit_deposit_maturity_full VALUES "
                  "('B','2026Q2','unconsolidated',3,'interest_expense','prior',NULL,1,?,NULL,0,?,?,1,3,'milyon')",
                  (lab, band, v))
    cont = mod.continuity(t)
    n, missing, used = cont[("deposit_maturity", "B", "2026Q2", "unconsolidated")]
    assert missing == 0 and used == "2025Q2/2025Q4"


def test_partial_continuity_is_weak_not_a_failure(mod, monkeypatch):
    monkeypatch.setattr(mod, "anchors", lambda tab, aud: {})
    t = _tables()
    # a restated half: row sums still hold, half the prior figures are new
    t.execute("UPDATE bank_audit_deposit_maturity_full SET amount = amount * 2 "
              "WHERE period='2026Q1' AND period_label='prior' AND label IN ('Public', 'Other')")
    checks, status = mod.validate(t, None)
    st = {(lane, p): s for lane, _b, p, _k, s, _r in status}
    assert st[("deposit_maturity", "2026Q1")] == "arithmetic_only"
    assert any(c[4] == "continuity" and c[5] == "weak" for c in checks)


def test_continuity_fails_when_prior_figures_are_not_there(mod, monkeypatch):
    monkeypatch.setattr(mod, "anchors", lambda tab, aud: {})
    t = _tables()
    t.execute("UPDATE bank_audit_deposit_maturity_full SET amount = amount * 1.37 "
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


def test_one_year_reference_can_vouch_but_not_condemn(mod, monkeypatch):
    """2025Q1 not read: the 2026Q1 prior block (a year-end balance) is
    compared with 2025Q4 only if 2025Q4 holds the table; if just one of the
    two references prints it and nothing matches, no verdict."""
    monkeypatch.setattr(mod, "anchors", lambda tab, aud: {})
    t = _tables()
    t.execute("DELETE FROM bank_audit_deposit_maturity_full WHERE period='2025Q4'")
    t.execute("UPDATE bank_audit_deposit_maturity_full SET amount = amount * 1.37 "
              "WHERE period='2026Q1' AND period_label='prior'")
    assert ("deposit_maturity", "B", "2026Q1", "unconsolidated") not in mod.continuity(t)
