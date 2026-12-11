"""A stored zero RWA is a dash column read as a figure, and fails capital."""
from src.audit_reports.validator import check_capital


def test_zero_prior_rwa_fails():
    rows = [{"period_type": "current", "cet1_capital": 100.0, "tier1_capital": 100.0,
             "total_capital": 120.0, "total_rwa": 1000.0, "cet1_ratio": 10.0,
             "tier1_ratio": 10.0, "capital_adequacy_ratio": 12.0},
            {"period_type": "prior", "total_rwa": 0.0}]
    res = check_capital(rows)
    assert any("cap_rwa_nonpositive" in str(f) for f in res.failures)
    assert not any("cap_rwa_nonpositive" in str(f) for f in check_capital(rows[:1]).failures)
