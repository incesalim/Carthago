"""Which values may be written for a series TÜİK publishes and EVDS repeats."""

import sqlite3

import pytest

from scripts import update_tuik_series as U
from src.scrapers import evds_scraper
from src.tuik import official as T


def months(n, value=100.0, year=2025):
    return {f"{year + i // 12}-{i % 12 + 1:02d}-01": value + i for i in range(n)}


CPI = T.READS[0]


def row(code="TP.TUKFIY2025.GENEL", period="2026-01", value="100", **more):
    return CPI.shared | CPI.codes[code] | {
        "BASE_PER": "2025", "YAYIM_DONEMI": "2026_01", "TIME_PERIOD": period, "OBS_VALUE": value} | more


def pick(*rows):
    return T.pick(list(rows), CPI.shared | CPI.codes["TP.TUKFIY2025.GENEL"])


def test_every_code_keeps_its_entry_in_the_registry():
    assert len(T.CODES) == 38
    assert set(U.META) == T.CODES


def test_the_evds_scraper_leaves_them_alone(monkeypatch, tmp_path):
    asked = []
    monkeypatch.setattr(evds_scraper, "DB", tmp_path / "t.db")
    monkeypatch.setattr(evds_scraper, "fetch_one", lambda s, **_k: asked.append(s.code) or 0)
    evds_scraper.update_all()
    assert asked and not set(asked) & T.CODES


def test_an_empty_cell_is_not_a_zero():
    assert pick(row(value="0"), row(period="2026-02", value="")) == {"2026-01-01": 0.0}


def test_the_newest_edition_is_read_and_a_second_base_is_refused():
    old, new = row(value="1"), row(value="2", YAYIM_DONEMI="2027_01")
    assert pick(old, new) == {"2026-01-01": 2.0}
    with pytest.raises(LookupError, match="base years"):
        pick(row(), row(BASE_PER="2030"))


@pytest.mark.parametrize("rows, why", [
    ([], "not in"), ([row(), row(NEW_DIMENSION="x")], "several"),
    ([row(period="2026-Q1")], "not monthly"), ([row(value="")], "no value")])
def test_what_is_not_one_monthly_series_is_refused(rows, why):
    with pytest.raises(LookupError, match=why):
        pick(*rows)


def test_tuik_wins_over_an_older_vintage_in_evds():
    evds = months(24)
    tuik = evds | {"2025-03-01": 101.7}
    c = T.choose(tuik, "", evds, evds)
    assert c.values == tuik and not c.problems and "1 months differ" in c.notes[0]


def test_without_tuik_evds_only_adds_months_we_do_not_hold():
    stored = months(24) | {"2025-03-01": 101.7}
    c = T.choose(None, "timeout", months(25), stored)
    assert list(c.values) == ["2027-01-01"] and c.problems == ["TÜİK: timeout"]


def test_no_source_writes_nothing():
    c = T.choose(None, "timeout", None, months(24))
    assert not c.values and c.problems


def test_another_series_under_the_evds_code_does_not_stop_tuik():
    good = months(24)
    c = T.choose(good, "", {m: v * 40 for m, v in good.items()}, good)
    assert c.values == good and not c.problems and "another series" in c.notes[0]
    # and it is not used as the fallback either
    c = T.choose(None, "timeout", {m: v * 40 for m, v in months(25).items()}, good)
    assert not c.values and len(c.problems) == 2


def test_a_rebase_needs_the_second_witness_and_the_whole_history():
    old = months(24)
    new = {m: v / 40 for m, v in old.items()}
    assert not T.choose(new, "", old, old).values
    assert not T.choose(new, "", None, old).values
    assert T.choose(new, "", new, old).values == new
    short = dict(list(new.items())[12:])
    assert "two bases" in T.choose(short, "", short, old).problems[0]


def test_evds_fills_a_month_tuik_is_late_with():
    c = T.choose(months(24), "", months(25), months(24))
    assert max(c.values) == "2027-01-01" and not c.problems
    assert "2 more months" in T.choose(months(24), "", months(26), months(24)).problems[0]


def contribution_rows(month="2026-01", group="0.1", total="1.3"):
    return [T.CONTRIBUTIONS.shared | own | {"TIME_PERIOD": month,
            "OBS_VALUE": total if code.endswith("_00") else group}
            for code, own in T.CONTRIBUTIONS.codes.items()]


def test_contributions_must_add_up_to_the_published_change():
    good, bad = contribution_rows(), contribution_rows("2026-02", total="1.5")
    out, problems = T.contributions(good + bad)
    assert len(out) == 26 and all(list(s) == ["2026-01-01"] for s in out.values())
    assert len(problems) == 2 and "groups add up to 1.30" in problems[0]
    gap = [r | ({"OBS_VALUE": ""} if r["COICOP_2018"] == "05" and r["TIME_PERIOD"] == "2026-02" else {})
           for r in good + bad]
    assert "1 groups missing" in T.contributions(gap)[1][0]


@pytest.fixture()
def lane(monkeypatch):
    """The whole step on canned answers. Every code holds the same 24 months."""
    conn = sqlite3.connect(":memory:")
    evds_scraper.init_schema(conn)
    held = months(24)
    for code in T.CODES:
        conn.executemany("INSERT INTO evds_series VALUES (?,?,?,?,?,'2020-01-01')",
                         [(code, d, v, *U.META[code]) for d, v in held.items()])
    answers = {c: dict(held) for c in T.CODES}
    parts = T.contributions(contribution_rows())[0]
    monkeypatch.setattr(U, "tuik_answers", lambda _k: (answers, {}, parts, []))
    monkeypatch.setattr(U, "evds_answers", lambda: ({c: dict(held) for c in T.CODES}, {}))
    yield conn, answers
    conn.close()


def stamped(conn):
    return conn.execute("SELECT code, period_date FROM evds_series WHERE downloaded_at > '2020-01-01'"
                        " AND code NOT LIKE 'TUIK.%'").fetchall()


def test_only_a_changed_value_is_written(lane):
    conn, answers = lane
    answers["TP.TSANAYMT2021.BCD"]["2025-03-01"] = 101.7
    answers["TP.DT.IH.FIY.D01.2010"]["2025-03-01"] *= 1 + 5e-11  # printed to another digit
    assert U.run(conn, "k", dry_run=True) == [] and stamped(conn) == []
    assert U.run(conn, "k") == []
    assert stamped(conn) == [("TP.TSANAYMT2021.BCD", "2025-03-01")]
    label, n = conn.execute("SELECT MIN(label), COUNT(*) FROM evds_series WHERE category='tuik_contrib'").fetchone()
    assert n == 26 and label.startswith("CPI contribution, annual (pp): ")
    before = conn.total_changes
    U.run(conn, "k")
    assert conn.total_changes == before


def test_binary_noise_is_not_stored(lane):
    assert [T.tidy(v) for v in (8.799999999999999, 58.899999999999984, 0.0184430984228961, -0.0)] \
        == [8.8, 58.9, 0.0184430984228961, 0.0]
    conn, answers = lane
    code, day = "TP.MEA.TOPLAM.TIG08", "2025-03-01"
    conn.execute("UPDATE evds_series SET value=8.799999999999999 WHERE code=? AND period_date=?", (code, day))
    answers[code][day] = 8.799999999999999
    U.run(conn, "k")
    assert stamped(conn) == [(code, day)]
    assert conn.execute("SELECT value FROM evds_series WHERE code=? AND period_date=?", (code, day)).fetchone() == (8.8,)
    before = conn.total_changes
    U.run(conn, "k")
    assert conn.total_changes == before


def test_an_outage_is_one_line(lane, monkeypatch):
    conn, _ = lane
    assert len(T.CODES) > 1
    monkeypatch.setattr(U, "tuik_answers", lambda _k: ({}, dict.fromkeys(T.CODES, "sign-in: Timeout"), {}, []))
    assert U.run(conn, "k") == ["TP.DT.IH.FIY.D01.2010 and 37 more: TÜİK: sign-in: Timeout"]
