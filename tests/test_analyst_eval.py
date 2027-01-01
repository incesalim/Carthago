"""The evaluation corpus and its scorer: what counts as a pass, and what counts as the same main story."""

import json

import pytest

from scripts.analyst import eval_research as ev
from src.analyst.base.agenda import TOPICS


def test_the_corpus_names_real_topics_and_makes_valid_jobs():
    cases = ev.corpus()
    assert len({c["case_id"] for c in cases}) == len(cases) >= 20
    assert {t for c in cases for group in c.get("expected_topics", []) for t in group} <= set(TOPICS)
    assert len(ev.units({"CASES": "all"})) == len(cases)
    with pytest.raises(SystemExit):
        ev.units({"CASES": "no_such_case"})
    with pytest.raises(SystemExit):
        ev.units({"BANKS": "GARAN;rm", "PERIOD": "2026Q3", "KIND": "unconsolidated"})


def test_no_model_money_is_spent_unless_an_amount_is_named():
    env = {"BANKS": "GARAN,AKBNK", "PERIOD": "2026Q3", "KIND": "unconsolidated", "REPEAT": "2"}
    assert [u["usd"] for u in ev.units(env)] == [0, 0]
    assert [u["usd"] for u in ev.units({**env, "MAX_USD": "1"})] == [0.25, 0.25]
    for bad in ("200", "-1", "1e3", "$2"):
        with pytest.raises(SystemExit):
            ev.units({**env, "MAX_USD": bad})


def write_run(folder, findings, verdicts, outcome=()):
    folder.mkdir()
    (folder / "findings_GARAN_2026Q3_unconsolidated.json").write_text(json.dumps(findings), encoding="utf-8")
    (folder / "verification_GARAN_2026Q3_unconsolidated.json").write_text(json.dumps({"findings": verdicts, "summary": {}}), encoding="utf-8")
    (folder / "agenda_GARAN_2026Q3_unconsolidated.json").write_text(json.dumps({"topics": [], "outcome": outcome}), encoding="utf-8")


def test_runs_are_scored_on_their_topics_and_on_leading_with_the_same_one(tmp_path):
    case = {"case_id": "x", "bank": "GARAN", "period": "2026Q3", "kind": "unconsolidated", "expected_topics": [["margin"]], "expected_markers": [], "forbidden_markers": ["sell"]}
    margin, loans = ({"finding_id": i, "topic_id": t, "thesis": "Loans sold."} for i, t in (("F1", "margin"), ("F2", "bad_loans")))
    passed = [{"finding_id": "F1", "verdict": "pass"}, {"finding_id": "F2", "verdict": "pass"}]
    write_run(tmp_path / "run1", [margin, loans], passed)
    write_run(tmp_path / "run2", [loans, margin], passed)
    write_run(tmp_path / "run3", [margin, loans], [{**passed[0], "verdict": "fail"}, passed[1]])
    s = ev.score_runs(case, tmp_path)
    assert (s["ran"], s["passed"], s["same_lead"]) == (3, 2, False)
    assert (s["topics_in_every_run"], s["topics_in_any_run"]) == (1, 2)
    (tmp_path / "open").mkdir()
    write_run(tmp_path / "open" / "run1", [margin], passed[:1], [{"topic": "capital", "outcome": "unanswered"}])
    assert "capital" in ev.score_runs(case, tmp_path / "open")["runs"][0]["problems"][0]
