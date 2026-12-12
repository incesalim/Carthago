"""replace_audit_source: only reviewed URL changes, and only candidates that fix what fails."""
import pytest

from scripts.replace_audit_source import gate, reviewed_url

CONFIG = {"banks": {
    "TSKB": {
        "urls": {"consolidated": {"2022Q1": "https://bddk/new.zip", "2022Q2": "https://bank/x.pdf"}},
        "_source_url_history": {"consolidated": {"2022Q1": {"previous_url": "https://bank/en.pdf"}}},
    },
    "ALBRK": {
        "urls": {"unconsolidated": {"2025Q1": "https://bddk/same.zip"}},
        "_source_url_history": {"unconsolidated": {"2025Q1": {"previous_url": "https://bddk/same.zip"}}},
    },
}}


def test_reviewed_url_requires_history_entry():
    assert reviewed_url(CONFIG, "TSKB", "2022Q1", "consolidated") == "https://bddk/new.zip"
    with pytest.raises(ValueError, match="_source_url_history"):
        reviewed_url(CONFIG, "TSKB", "2022Q2", "consolidated")
    with pytest.raises(ValueError, match="no configured URL"):
        reviewed_url(CONFIG, "TSKB", "2023Q1", "consolidated")


def test_reviewed_url_rejects_history_that_changes_nothing():
    with pytest.raises(ValueError, match="_source_url_history"):
        reviewed_url(CONFIG, "ALBRK", "2025Q1", "unconsolidated")


def test_gate_requires_fixing_every_stored_failure():
    candidate = {"equity_change": (52, 0), "npl_movement": (103, 4), "capital": (25, 0)}
    assert gate(candidate, {"equity_change"}) == ([], ["npl_movement"])
    assert gate(candidate, {"npl_movement"}) == (["npl_movement"], [])
    # A statement the candidate never validates does not count as fixed.
    assert gate({"capital": (25, 0)}, {"equity_change"}) == (["equity_change"], [])
    assert gate({"equity_change": (0, 0)}, {"equity_change"}) == (["equity_change"], [])
