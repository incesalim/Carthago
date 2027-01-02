"""A release counts only when it is new and complete, and is started once."""
from datetime import date, datetime, timezone

import notify_new_bddk
import watch_bddk

from src.scrapers import bddk_release as release

TODAY = date(2026, 12, 31)


def weekly(newest: dict, default: str = "25.12.2026"):
    """A stand-in for BDDK: every chart ends at `default` unless named in `newest`."""
    def post(_url, data):
        last = newest.get((data["id"], data["tarafKodu"]), default)
        return {"XEkseni": ["18.12.2026", last], "YEkseni": [1.0, 2.0]}
    return post


def test_week_is_new_only_when_every_table_has_it():
    assert release.new_week("2026-12-18", TODAY, weekly({})) == "2026-12-25"
    assert release.new_week("2026-12-25", TODAY, weekly({})) is None
    assert release.new_week("2026-12-18", TODAY, weekly({("4.0.1", "10004"): "18.12.2026"})) is None


def test_a_week_without_a_figure_is_not_out():
    empty = {"XEkseni": ["18.12.2026", "25.12.2026"], "YEkseni": [1.0, None]}
    assert release.new_week("2026-12-18", TODAY, lambda *_: empty) is None
    assert release.new_week("2026-12-18", TODAY, lambda *_: {"XEkseni": [], "YEkseni": []}) is None


def monthly(missing=(), seen=None):
    def post(_url, data):
        if seen is not None:
            seen.append((data["yil"], data["ay"]))
        if int(data["tabloNo"]) in missing:
            return {"success": False, "error": "2026 yılının en son 11 ayına ait veri bulunmaktadır!"}
        return {"Json": {"data": {"rows": [1]}}}
    return post


def test_month_is_new_only_when_every_table_has_it():
    assert release.new_month("2026-10", TODAY, monthly()) == "2026-11"
    assert release.new_month("2026-10", TODAY, monthly(missing=[1])) is None
    assert release.new_month("2026-10", TODAY, monthly(missing=[12])) is None


def test_month_rolls_over_the_year_and_never_asks_for_the_future():
    seen = []
    assert release.new_month("2026-12", date(2027, 1, 29), monthly(seen=seen)) == "2027-01"
    assert set(seen) == {("2027", "1")}
    assert release.new_month("2026-12", TODAY, monthly()) is None


def test_a_release_is_started_once_and_tried_again_after_three_hours():
    now = datetime(2026, 12, 31, 15, 0, tzinfo=timezone.utc)
    run = {"display_title": "Refresh BDDK bulletins · weekly 2026-12-25", "created_at": "2026-12-31T13:00:00Z"}
    assert watch_bddk.already_started([run], "weekly 2026-12-25", now)
    assert not watch_bddk.already_started([run], "monthly 2026-11", now)
    assert not watch_bddk.already_started([{**run, "created_at": "2026-12-31T11:59:00Z"}], "weekly 2026-12-25", now)


def _run(monkeypatch, answers):
    """Run main() against a list of BDDK answers; returns (dispatched, sent)."""
    dispatched, sent = [], []
    answers = iter(answers)
    monkeypatch.setattr("sys.argv", ["watch_bddk.py"])
    monkeypatch.setattr(watch_bddk, "held", lambda: ("2026-12-18", "2026-11"))
    monkeypatch.setattr(watch_bddk, "releases", lambda *_: next(answers))
    monkeypatch.setattr(watch_bddk.time, "sleep", lambda _s: None)
    monkeypatch.setattr(watch_bddk, "notify", sent.append)

    def github(_path, body=None):
        if body:
            dispatched.append(body["inputs"])
        return {"workflow_runs": []}
    monkeypatch.setattr(watch_bddk, "github", github)
    assert watch_bddk.main() == 0
    return dispatched, sent


def test_both_answers_must_agree_before_a_load_starts(monkeypatch):
    found = {"weekly": "2026-12-25"}
    dispatched, sent = _run(monkeypatch, [found, found])
    assert dispatched == [{"release": "weekly 2026-12-25", "skip_monthly": "true", "skip_weekly": "false"}]
    assert sent == ["📊 BDDK yayımladı: haftalık bülten, 25 Aralık 2026 haftası. Yükleme başladı."]
    assert _run(monkeypatch, [found, {}]) == ([], [])


def test_the_monthly_bulletin_has_its_own_load_and_message(monkeypatch):
    found = {"monthly": "2026-12"}
    dispatched, sent = _run(monkeypatch, [found, found])
    assert dispatched == [{"release": "monthly 2026-12", "skip_monthly": "false", "skip_weekly": "true"}]
    assert sent == ["📊 BDDK yayımladı: aylık bülten, Aralık 2026. Yükleme başladı."]


def test_a_release_found_by_the_schedule_says_so(monkeypatch):
    sent = []
    monkeypatch.setattr(notify_new_bddk, "latest_periods", lambda: ("2026-12-25", 202611))
    monkeypatch.setattr(notify_new_bddk, "notify", sent.append)
    base = ["x", "--before-weekly", "2026-12-18", "--before-monthly", "202611"]
    monkeypatch.setattr("sys.argv", base)
    notify_new_bddk.main()
    monkeypatch.setattr("sys.argv", [*base, "--fallback"])
    notify_new_bddk.main()
    assert notify_new_bddk.FALLBACK_NOTE not in sent[0]
    assert sent[1].endswith(notify_new_bddk.FALLBACK_NOTE)
