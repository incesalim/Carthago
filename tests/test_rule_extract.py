"""Gates on the model's reading of TCMB rules (src/news/rule_extract.py).

No model call here: the gates are pure functions of the extraction and the
release text, and they are what stands between a confident wrong figure and
the page."""
from src.news import rule_extract as rx

BODY = ("Tüketicilere kullandırılan ihtiyaç kredileri için sekiz haftalık büyüme "
        "sınırı yüzde 3’ten yüzde 3,5’e, KOBİ’lere kullandırılan TL krediler için "
        "yüzde 5’ten yüzde 5,5’e, KOBİ dışı işletmelere kullandırılan TL krediler "
        "için yüzde 2’den yüzde 2,5’e yükseltilmiştir.")

GOOD = {"growth_caps": [
    {"key": "gpl", "period": "eight_week", "prev": 3, "new": 3.5},
    {"key": "sme", "period": "eight_week", "prev": 5, "new": 5.5},
    {"key": "nonsme", "period": "eight_week", "prev": 2, "new": 2.5},
]}
PRIOR = {"cap:gpl:eight_week": 3.0, "cap:sme:eight_week": 5.0, "cap:nonsme:eight_week": 2.0}


def test_correct_reading_passes():
    assert rx.problems(GOOD, BODY, PRIOR) == []


def test_swapped_rows_fail_continuity():
    swapped = {"growth_caps": [
        {"key": "sme", "period": "eight_week", "prev": 2, "new": 2.5},
        {"key": "nonsme", "period": "eight_week", "prev": 5, "new": 5.5},
    ]}
    probs = rx.problems(swapped, BODY, PRIOR)
    assert any(p.startswith("continuity: cap:sme") for p in probs)
    assert any(p.startswith("continuity: cap:nonsme") for p in probs)


def test_invented_figure_fails_literal():
    invented = {"policy_rate": {"prev": None, "new": 36.5}}
    assert any(p.startswith("literal: policy_rate 36.5") for p in rx.problems(invented, BODY))


def test_closed_lists_and_dates():
    bad = {"growth_caps": [{"key": "mortgage", "period": "weekly", "prev": None, "new": 3}],
           "repo_auctions": "maybe", "binds_on": "17 Temmuz"}
    probs = rx.problems(bad, BODY)
    assert any("unknown cap" in p for p in probs)
    assert any("repo_auctions" in p for p in probs)
    assert any("binds_on" in p for p in probs)


def test_turkish_decimal_comma_is_read_as_a_number():
    assert {3.0, 3.5, 5.0, 5.5, 2.0, 2.5} <= rx.numbers_in(BODY)


def test_advance_moves_the_state_but_not_terminations():
    ext = {**GOOD, "terminated": [{"label": "ilave TL zorunlu karşılık", "was": 2.5}]}
    state = rx.advance(PRIOR, ext)
    assert state["cap:sme:eight_week"] == 5.5
    assert not any(k.startswith("terminated:") for k in state)


def test_zero_written_as_a_word_is_literal():
    ext = {"reserve_ratios": [{"liability": "TL mevduat", "maturity": "3 aydan uzun", "prev": None, "new": 0}]}
    assert rx.problems(ext, "zorunlu karşılık oranı yüzde sıfır olarak belirlenmiştir") == []


def test_a_rule_ended_without_a_figure_is_not_a_shape_error():
    ext = {"terminated": [{"label": "KKM'den TL'ye geçiş hedefi", "was": None}]}
    assert rx.problems(ext, BODY) == []


def test_compare_with_the_parser():
    mv = rx.model_values(GOOD)
    assert mv == {"loan_general": 3.5, "loan_sme": 5.5, "loan_nonsme": 2.5}
    cmp = rx.compare(mv, {"loan_general": 3.5, "loan_sme": 5.0, "loan_vehicle": 3.5})
    assert cmp == {"agree": ["loan_general"], "disagree": ["loan_sme"],
                   "model_only": ["loan_nonsme"], "parser_only": ["loan_vehicle"]}
