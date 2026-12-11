"""Tests for the loans_currency extractor and DB upsert."""
from __future__ import annotations

import sqlite3

from src.audit_reports.loans_currency import (
    CurrencyRow,
    LoansCurrencyReport,
    _extract_currency_text,
    _extract_currency_xy,
    _page_has_currency_columns,
    upsert,
)
from src.audit_reports.units import UnitContext


# ---------------------------------------------------------------------------
# Dataclass basics
# ---------------------------------------------------------------------------

def test_currency_row_defaults():
    r = CurrencyRow(sector="agri_total")
    assert r.tl_amount is None
    assert r.fc_amount is None
    assert r.tl_pct is None
    assert r.fc_pct is None
    assert r.period_type == "current"
    assert r.page == 0
    assert r.raw_label == ""


def test_report_defaults():
    rep = LoansCurrencyReport(pdf_path="/tmp/test.pdf")
    assert rep.rows == []


# ---------------------------------------------------------------------------
# DB upsert roundtrip
# ---------------------------------------------------------------------------

_SCHEMA = """
CREATE TABLE bank_audit_loans_currency (
    bank_ticker TEXT NOT NULL, period TEXT NOT NULL, kind TEXT NOT NULL,
    sector TEXT NOT NULL, period_type TEXT NOT NULL, source_page INTEGER,
    tl_amount REAL, fc_amount REAL, tl_pct REAL, fc_pct REAL,
    raw_label TEXT, extracted_at TEXT,
    PRIMARY KEY (bank_ticker, period, kind, sector, period_type)
);
"""


def _conn() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.executescript(_SCHEMA)
    return conn


def _unit() -> UnitContext:
    return UnitContext("bin", 1)


def test_upsert_roundtrip():
    conn = _conn()
    rep = LoansCurrencyReport(rows=[
        CurrencyRow(sector="agri_total", tl_amount=10000, fc_amount=5000,
                    period_type="current", page=42, raw_label="Tarım"),
        CurrencyRow(sector="total", tl_amount=10000, fc_amount=5000,
                    period_type="current", page=42, raw_label="Toplam"),
    ])
    n = upsert(conn, "GARAN", "2024Q4", "consolidated", rep, unit=_unit())
    assert n == 2
    rows = conn.execute(
        "SELECT sector, tl_amount, fc_amount FROM bank_audit_loans_currency "
        "ORDER BY sector").fetchall()
    assert rows == [("agri_total", 10000.0, 5000.0), ("total", 10000.0, 5000.0)]


def test_upsert_idempotent():
    conn = _conn()
    rep = LoansCurrencyReport(rows=[
        CurrencyRow(sector="agri_total", tl_amount=10000, fc_amount=5000,
                    period_type="current", page=42),
        CurrencyRow(sector="total", tl_amount=10000, fc_amount=5000,
                    period_type="current", page=42),
    ])
    upsert(conn, "GARAN", "2024Q4", "consolidated", rep, unit=_unit())
    upsert(conn, "GARAN", "2024Q4", "consolidated", rep, unit=_unit())
    rows = conn.execute("SELECT COUNT(*) FROM bank_audit_loans_currency").fetchone()
    assert rows[0] == 2


def test_upsert_replaces_changed():
    conn = _conn()
    rep1 = LoansCurrencyReport(rows=[
        CurrencyRow(sector="agri_total", tl_amount=10000, fc_amount=5000,
                    period_type="current", page=42),
    ])
    upsert(conn, "GARAN", "2024Q4", "consolidated", rep1, unit=_unit())
    rep2 = LoansCurrencyReport(rows=[
        CurrencyRow(sector="agri_total", tl_amount=9999, fc_amount=4444,
                    period_type="current", page=42),
    ])
    upsert(conn, "GARAN", "2024Q4", "consolidated", rep2, unit=_unit())
    row = conn.execute(
        "SELECT tl_amount, fc_amount FROM bank_audit_loans_currency").fetchone()
    assert row == (9999.0, 4444.0)


def test_upsert_prior_period():
    conn = _conn()
    rep = LoansCurrencyReport(rows=[
        CurrencyRow(sector="agri_total", tl_amount=10000, fc_amount=5000,
                    period_type="current", page=42),
        CurrencyRow(sector="agri_total", tl_amount=8000, fc_amount=4000,
                    period_type="prior", page=42),
    ])
    upsert(conn, "GARAN", "2024Q4", "consolidated", rep, unit=_unit())
    rows = conn.execute(
        "SELECT period_type, tl_amount FROM bank_audit_loans_currency "
        "ORDER BY period_type").fetchall()
    assert rows == [("current", 10000.0), ("prior", 8000.0)]


def test_upsert_rejects_duplicate_sector_period():
    conn = _conn()
    rep = LoansCurrencyReport(rows=[
        CurrencyRow(sector="agri_total", tl_amount=10000, fc_amount=5000,
                    period_type="current", page=42),
        CurrencyRow(sector="agri_total", tl_amount=9999, fc_amount=4444,
                    period_type="current", page=42),
    ])
    try:
        upsert(conn, "GARAN", "2024Q4", "consolidated", rep, unit=_unit())
        assert False, "should have raised ValueError"
    except ValueError:
        pass


# ---------------------------------------------------------------------------
# Period captions carrying across pages (KLNMA prints the current-period
# currency table on one page and the prior-period table on the next, each
# under its own caption — a page that opens with "Önceki Dönem" and no
# "Cari Dönem" of its own used to restart at 'current' and duplicate keys).
# ---------------------------------------------------------------------------

def _header_lines():
    # A minimal TP/YP header band: two tokens ≥30pt apart → tl / fc columns.
    return [[(60.0, 100.0, "TP"), (260.0, 300.0, "YP")]]


def test_xy_prior_period_caption_on_new_page():
    state = {"period_type": "current", "seen_current": False}
    page1 = _header_lines() + [
        [(60.0, 90.0, "Cari Dönem (31.12.2025)")],
        [(60.0, 90.0, "Tarım"), (95.0, 100.0, "797.877"), (295.0, 300.0, "1.228")],
    ]
    rows1 = _extract_currency_xy(91, page1, state)
    page2 = _header_lines() + [
        [(60.0, 90.0, "Önceki Dönem (31.12.2024)")],
        [(60.0, 90.0, "Tarım"), (95.0, 100.0, "732.750"), (295.0, 300.0, "576.351")],
    ]
    rows2 = _extract_currency_xy(92, page2, state)

    assert rows1 and rows2
    assert all(r.period_type == "current" for r in rows1)
    assert all(r.period_type == "prior" for r in rows2), (
        "a prior-period table opening its own page must inherit the caption state")


def test_xy_out_of_band_numbers_not_vacuumed():
    state = {"period_type": "current", "seen_current": False}
    # "Toplam" row of a NEIGHBOURING table: numbers sit far outside both the
    # tl band (x≈100) and the fc band (x≈300), so nothing fills in-band and
    # the row must be dropped, not stored with misassigned figures.
    lines = _header_lines() + [
        [(60.0, 90.0, "Cari Dönem (31.12.2025)")],
        [(60.0, 90.0, "Toplam"), (500.0, 540.0, "573.425"), (600.0, 640.0, "518.157")],
        [(60.0, 90.0, "Tarım"), (95.0, 100.0, "797.877"), (295.0, 300.0, "1.228")],
    ]
    rows = _extract_currency_xy(91, lines, state)
    assert [r.sector for r in rows] == ["agri_total"]


def test_text_prior_period_caption_on_new_page():
    state = {"period_type": "current", "seen_current": False}
    rows1 = _extract_currency_text(
        91, "Cari Dönem (31.12.2025)\nTarım 797.877 1.228\n", state)
    rows2 = _extract_currency_text(
        92, "Önceki Dönem (31.12.2024)\nTarım 732.750 576.351\n", state)

    assert rows1 and rows2
    assert all(r.period_type == "current" for r in rows1)
    assert all(r.period_type == "prior" for r in rows2)


# ---------------------------------------------------------------------------
# Text-fallback gate: a page must name both sides of the currency split for
# its sector rows to be currency rows at all. KLNMA's credit-risk note
# (loans / nonaccrual / provisions by sector, no currency dimension) and
# QNBFB's English prose lines ("FOR THE YEAR ENDED DECEMBER 31 2025") were
# both captured as TL/FC pairs by label-matching alone.
# ---------------------------------------------------------------------------

def test_page_has_currency_columns():
    assert _page_has_currency_columns(
        "Sektörlere göre kredilerin dağılımı\nTP YP TP YP\nTarım 100 200")
    assert _page_has_currency_columns(
        "Loans by sector\nTL FC\nAgriculture 100 200")
    assert _page_has_currency_columns(
        "Türk Lirası Yabancı Para\nTarım 100 200")
    # "(Bin Türk Lirası (TL))" rides in the preamble of every page — the TL
    # side alone must NOT pass the gate.
    assert not _page_has_currency_columns(
        "(Tutarlar aksi belirtilmedikçe Bin Türk Lirası (TL) olarak ifade "
        "edilmiştir.)\nÖnemli sektörlere göre muhtelif bilgiler\nTarım 797.877 1.228")
    assert not _page_has_currency_columns(
        "FOR THE YEAR ENDED DECEMBER 31 2025\nAgriculture 100 200")


# ---------------------------------------------------------------------------
# ATBANK layout: "Sektörlere göre nakdi kredi dağılımı" printed under another
# table on the same page, TP (%) YP (%) for both periods side by side, and the
# impaired-loans-by-sector table following with the same sector labels.
# ---------------------------------------------------------------------------

def _side_by_side_page():
    xs = (273.0, 317.0, 360.0, 393.0, 435.0, 471.0, 506.0, 542.0)

    def row(label, *cells):
        return [(131.0, 160.0, label)] + [(x - 20.0, x, c) for x, c in zip(xs, cells)]

    above = [[(85.0, 120.0, f"line{i}")] for i in range(9)] + [
        row("Karşılıkları", "2,913", "-", "1,805", "-", "1,108"),
    ]
    header = [[(x - 10.0, x, t) for x, t in zip(xs, ("TP", "(%)", "YP", "(%)") * 2)]]
    table = [
        row("Tarım", "100", "10.00", "50", "5.00", "80", "8.00", "-", "-"),
        row("Sanayi", "400", "40.00", "450", "45.00", "420", "42.00", "500", "50.00"),
        row("Hizmetler", "500", "50.00", "500", "50.00", "500", "50.00", "500", "50.00"),
        row("Toplam", "1,000", "100.00", "1,000", "100.00", "1,000", "100.00", "1,000", "100.00"),
    ]
    after = [
        [(129.0, 160.0, "Sektörel"), (431.0, 459.0, "Cari Dönem")],
        [(129.0, 160.0, "Sanayi"), (436.0, 459.0, "1,108"), (512.0, 535.0, "1,108")],
    ]
    return above + header + table + after


def test_xy_header_below_another_table_reads_both_periods():
    rows = _extract_currency_xy(49, _side_by_side_page(),
                                {"period_type": "current", "seen_current": False})
    got = {(r.sector, r.period_type): (r.tl_amount, r.tl_pct, r.fc_amount, r.fc_pct)
           for r in rows}
    assert len(got) == len(rows) == 8, "no row from the tables above or below"
    assert got[("agri_total", "current")] == (100.0, 10.0, 50.0, 5.0)
    assert got[("agri_total", "prior")] == (80.0, 8.0, 0.0, 0.0)
    assert got[("mfg_total", "prior")] == (420.0, 42.0, 500.0, 50.0)
    assert got[("total", "prior")] == (1000.0, 100.0, 1000.0, 100.0)


def test_currency_validator_checks_prior_groups_and_shares():
    from dataclasses import asdict

    from src.audit_reports.validator import check_loans_currency

    rows = [asdict(r) for r in _extract_currency_xy(
        49, _side_by_side_page(), {"period_type": "current", "seen_current": False})]
    clean = check_loans_currency(rows)
    assert clean.failed == 0 and clean.passed >= 20

    # A prior-period misread foots nowhere the old check looked.
    bad = [dict(r) for r in rows]
    next(r for r in bad if (r["sector"], r["period_type"]) == ("agri_total", "prior"))["tl_amount"] = 90.0
    assert check_loans_currency(bad).failed >= 1

    # A share that does not match its amount is caught on its own.
    bad = [dict(r) for r in rows]
    next(r for r in bad if (r["sector"], r["period_type"]) == ("mfg_total", "current"))["fc_pct"] = 54.0
    assert check_loans_currency(bad).failed == 1


def test_capture_counts_only_currency_sector_tables():
    from src.audit_reports.source_capture import _currency_sector_rows

    segment = ["Faaliyet Gelirleri 110.942 110.405 (9.333) 212.014",
               "Toplam 1.124.717 1.506.539 1.355.940 3.987.196",
               "Diğer - - 5.977 5.977"]
    assert _currency_sector_rows("Bin TL", segment) == set()

    table = ["Cari Dönem Önceki Dönem", "TP (%) YP (%) TP (%) YP (%)",
             "Tarım 21,235 2.23 21,612 0.44 12,722 1.81 - -",
             "Sanayi 187,597 19.70 2,262,503 46.05 265,846 37.92 429,666 16.59",
             "İnşaat - - 680,822 13.86 38,305 5.46 1,072,633 41.42",
             "Hizmetler 741,713 77.90 1,621,071 32.99 376,615 53.73 948,019 36.61",
             "Toplam 952,182 100.00 4,913,450 100.00 700,988 100.00 2,589,514 100.00"]
    assert _currency_sector_rows("", table) == {3, 4, 5, 6, 7}
    # The non-cash concentration note is outside the lane.
    assert _currency_sector_rows("Gayrinakdi kredilerin sektörel dağılımı", table) == set()
    # The risk profile's 15+ exposure columns belong to another lane.
    wide = ["TL FC Total"] + [
        f"{s} " + " ".join(["1.000"] * 15) for s in ("Tarım", "Sanayi", "İnşaat", "Hizmetler")]
    assert _currency_sector_rows("", wide) == set()
