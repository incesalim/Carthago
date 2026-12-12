"""bank_audit_note_summary: the three note reductions and the change-only write."""
import sqlite3

from scripts import build_note_summaries as ns


def _tables() -> sqlite3.Connection:
    c = sqlite3.connect(":memory:")
    c.executescript("""
    CREATE TABLE bank_audit_deposit_maturity_full (bank_ticker, period, kind, instance_no, measure,
        period_label, row_order, row_role, band, amount);
    CREATE TABLE bank_audit_deposit_insurance_full (bank_ticker, period, kind, instance_no, row_order,
        row_role, covered_current, exceeding_current);
    CREATE TABLE bank_audit_risk_group_full (bank_ticker, period, kind, measure, instance_no,
        period_label, row_order, row_role, party, cashness, amount);
    """)
    return c


def _maturity(c, bank, inst, row, role, bands, measure="balance", label="current"):
    for band, amt in bands.items():
        c.execute("INSERT INTO bank_audit_deposit_maturity_full VALUES (?,?,?,?,?,?,?,?,?,?)",
                  (bank, "2026Q3", "unconsolidated", inst, measure, label, row, role, band, amt))


def test_maturity_reads_the_grand_total_row_into_buckets():
    c = _tables()
    _maturity(c, "AAA", 1, 5, "total", {"demand": 10, "m1": 20, "total": 30})          # a sub-total
    _maturity(c, "AAA", 1, 9, "grand_total",
              {"demand": 30, "notice_7d": 5, "m1": 15, "m1_3": 20, "m3_6": 10, "m6_12": 10,
               "y1_plus": 6, "accumulating": 4, "total": 100})
    _maturity(c, "AAA", 2, 9, "grand_total", {"demand": 900, "total": 900}, measure="interest_expense")
    rows, report = ns.summarise(c)
    m = {k: v[0] for k, v in rows[("AAA", "2026Q3", "unconsolidated")].items()}
    assert m == {"dep_total": 100, "dep_demand": 30, "dep_m1": 20, "dep_m1_3": 20,
                 "dep_m3_12": 20, "dep_y1_plus": 10}
    assert report["kept"]["bank_audit_deposit_maturity_full"] == 1


def test_maturity_participation_bands_map_to_the_same_buckets():
    c = _tables()
    _maturity(c, "KKK", 1, 3, "total",
              {"demand": 40, "m1": 10, "m3": 10, "m6": 10, "m9": 5, "y1": 5, "y1_plus": 10, "accumulating": 10,
               "total": 100})
    m = {k: v[0] for k, v in ns.summarise(c)[0][("KKK", "2026Q3", "unconsolidated")].items()}
    assert m["dep_m1_3"] == 10 and m["dep_m3_12"] == 20 and m["dep_y1_plus"] == 20


def test_maturity_refuses_a_filing_whose_bands_miss_its_total():
    c = _tables()
    _maturity(c, "BBB", 1, 9, "grand_total", {"demand": 30, "m1": 20, "total": 100})
    rows, report = ns.summarise(c)
    assert ("BBB", "2026Q3", "unconsolidated") not in rows
    assert report["refused"]["bank_audit_deposit_maturity_full"] == 1


def test_insurance_sums_saving_rows_of_the_first_instance_only():
    c = _tables()
    ins = "INSERT INTO bank_audit_deposit_insurance_full VALUES (?,?,?,?,?,?,?,?)"
    c.execute(ins, ("AAA", "2026Q3", "unconsolidated", 1, 1, "saving_tl", 60, 40))
    c.execute(ins, ("AAA", "2026Q3", "unconsolidated", 1, 2, "saving_fc", 20, None))     # "-" printed
    c.execute(ins, ("AAA", "2026Q3", "unconsolidated", 1, 3, "commercial_tl", 999, 999))
    c.execute(ins, ("AAA", "2026Q3", "unconsolidated", 2, 1, "saving_tl", 7, 7))
    m = {k: v[0] for k, v in ns.summarise(c)[0][("AAA", "2026Q3", "unconsolidated")].items()}
    assert m == {"ins_saving_covered": 80, "ins_saving_exceeding": 40}


def test_risk_group_closing_loans_by_party_and_cashness():
    c = _tables()
    rg = "INSERT INTO bank_audit_risk_group_full VALUES (?,?,?,?,?,?,?,?,?,?,?)"
    k = ("AAA", "2026Q3", "unconsolidated")
    c.execute(rg, (*k, "loans", 1, "current", 1, "opening", "shareholders", "cash", 5))
    c.execute(rg, (*k, "loans", 1, "current", 2, "closing", "shareholders", "cash", 10))
    c.execute(rg, (*k, "loans", 1, "current", 2, "closing", "shareholders", "non_cash", 3))
    c.execute(rg, (*k, "loans", 1, "current", 2, "closing", "other_risk_group", "cash", 7))
    c.execute(rg, (*k, "loans", 1, "current", 2, "closing", "associates_subsidiaries", "cash", None))
    c.execute(rg, (*k, "loans", 2, "current", 2, "closing", "shareholders", "cash", 500))     # a repeat block
    c.execute(rg, (*k, "loans", 1, "prior", 2, "closing", "shareholders", "cash", 99))
    c.execute(rg, (*k, "deposits", 3, "current", 2, "closing", "shareholders", None, 40))
    m = {k2: v[0] for k2, v in ns.summarise(c)[0][k].items()}
    assert m == {"rg_loans_cash": 17, "rg_loans_cash_shareholders": 10, "rg_loans_cash_other_risk_group": 7,
                 "rg_loans_cash_associates_subsidiaries": 0, "rg_loans_noncash": 3, "rg_deposits": 40}


def test_missing_lane_is_reported_not_guessed():
    c = sqlite3.connect(":memory:")
    rows, report = ns.summarise(c)
    assert not rows and len(report["missing"]) == 3


def test_write_moves_derived_at_only_for_changed_partitions():
    out = sqlite3.connect(":memory:")
    a, b = ("AAA", "2026Q3", "unconsolidated"), ("BBB", "2026Q3", "unconsolidated")
    rows = {a: {"dep_total": (100.0, "s")}, b: {"dep_total": (50.0, "s")}}
    assert ns.write(out, rows, now="t1") == {"changed": 2, "unchanged": 0, "gone": []}
    rows[b] = {"dep_total": (55.0, "s")}
    res = ns.write(out, rows, now="t2")
    assert (res["changed"], res["unchanged"]) == (1, 1)
    stamps = dict(out.execute("SELECT bank_ticker, derived_at FROM bank_audit_note_summary"))
    assert stamps == {"AAA": "t1", "BBB": "t2"}
    # A partition no longer produced is reported and left in place.
    res = ns.write(out, {a: rows[a]}, now="t3")
    assert res["gone"] == [b] and res["changed"] == 0
    assert out.execute("SELECT COUNT(*) FROM bank_audit_note_summary").fetchone()[0] == 2


def test_missing_captures_lists_extracted_filings_the_ledger_lacks():
    audit = sqlite3.connect(":memory:")
    audit.execute("CREATE TABLE bank_audit_extractions (bank_ticker, period, kind, success)")
    audit.executemany("INSERT INTO bank_audit_extractions VALUES (?,?,?,?)", [
        ("AAA", "2026Q2", "unconsolidated", 1), ("AAA", "2026Q3", "unconsolidated", 1),
        ("BBB", "2026Q3", "consolidated", 1), ("CCC", "2026Q3", "unconsolidated", 0)])
    cap = sqlite3.connect(":memory:")
    cap.execute("CREATE TABLE bank_audit_document_pages (bank_ticker, period, kind, page)")
    cap.execute("INSERT INTO bank_audit_document_pages VALUES ('AAA', '2026Q2', 'unconsolidated', 1)")
    assert ns.missing_captures(audit, cap) == {"2026Q3": ["AAA", "BBB"]}
