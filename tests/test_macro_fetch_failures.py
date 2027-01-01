"""A macro series that stops arriving must turn the run red, after publishing.

2026-12: EVDS withdrew the labour codes (TP.TIG*) and then the domestic PPI
family (TP.TUFE1YI.*), answering 400 for each, while TÜİK moved its Excel links
to a new URL form. Every weekly run logged it and finished green; the labour
series sat at September for a month.
"""
import sqlite3
import sys
import types
from pathlib import Path

import pytest
import requests

from src.scrapers import evds_client as client
from src.scrapers import evds_scraper as scraper
from src.tuik.client import TuikClient, is_download

REPO = Path(__file__).resolve().parents[1]


class _Resp:
    def __init__(self, status, payload=None):
        self.status_code, self._payload = status, payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code}", response=self)

    def json(self):
        return self._payload


@pytest.fixture()
def answers(monkeypatch):
    """Feed `requests.get` a script of responses/exceptions; count the calls."""
    calls = []
    monkeypatch.setattr(client.time, "sleep", lambda _s: None)

    def feed(*script):
        it = iter(script)

        def get(url, **_k):
            calls.append(url)
            r = next(it)
            if isinstance(r, Exception):
                raise r
            return r
        monkeypatch.setattr(client.requests, "get", get)
        return calls
    return feed


def test_a_withdrawn_code_is_not_retried(answers):
    calls = answers(_Resp(400))
    with pytest.raises(requests.HTTPError):
        client._get("u")
    assert len(calls) == 1


def test_a_timeout_or_server_error_is_retried(answers):
    calls = answers(requests.ReadTimeout(), _Resp(503), _Resp(200, {"items": []}))
    assert client._get("u").status_code == 200
    assert len(calls) == 3


def test_a_lasting_timeout_still_fails(answers):
    answers(*[requests.ReadTimeout()] * 3)
    with pytest.raises(requests.ReadTimeout):
        client._get("u")


def test_update_all_names_every_failed_series(monkeypatch, tmp_path):
    pd = pytest.importorskip("pandas")
    good, gone, blank = (scraper.Series(c, c, "macro", client.FREQ_MONTHLY)
                         for c in ("GOOD", "GONE", "BLANK"))
    monkeypatch.setattr(scraper, "DB", tmp_path / "t.db")
    monkeypatch.setattr(scraper, "SERIES", [gone, blank, good])

    def fetch(code, **_k):
        if code == "GONE":
            _Resp(400).raise_for_status()
        rows = {"date": ["2026-01-01"], "value": [1.0]} if code == "GOOD" else {"date": [], "value": []}
        return pd.DataFrame(rows)
    monkeypatch.setattr(scraper.evds, "fetch_series", fetch)

    failures: list[str] = []
    counts = scraper.update_all(failures=failures)
    assert counts == {"GONE": -1, "BLANK": -1, "GOOD": 1}
    assert [f.split()[1] for f in failures] == ["GONE", "BLANK"]
    assert "HTTP 400" in failures[0]
    conn = sqlite3.connect(tmp_path / "t.db")
    assert conn.execute("SELECT code FROM evds_series").fetchall() == [("GOOD",)]
    conn.close()


@pytest.mark.parametrize("name", ["refresh-data.yml", "refresh-evds-daily.yml"])
def test_the_workflow_fails_after_publishing_what_arrived(name):
    wf = (REPO / ".github/workflows" / name).read_text(encoding="utf-8")
    assert "--failures-file refresh_failures.txt" in wf
    guard = wf.index("- name: Fail the run if a macro series could not be fetched")
    assert wf.rindex("publish_snapshot(") < guard < wf.index("- name: Alert on failure")


def test_refresh_records_a_failed_soft_step(tmp_path, monkeypatch):
    sys.path.insert(0, str(REPO / "scripts"))
    import refresh
    monkeypatch.setattr(refresh.subprocess, "run",
                        lambda cmd, **_k: types.SimpleNamespace(returncode=int(cmd[0])))
    out = tmp_path / "f.txt"
    refresh._run_step("TÜİK detail update", ["1"], critical=False, failures_file=str(out))
    refresh._run_step("fine", ["0"], critical=False, failures_file=str(out))
    assert out.read_text(encoding="utf-8") == "TÜİK detail update: exit code 1\n"


# --- TÜİK's two moves -------------------------------------------------------

OLD = "/api/en/data/downloads?t=i&p=abc"
NEW = "/api/en/data/statistical-table/45d3a397-fa76/download"
PRESS = r"Price Statistics / Domestic Producer Price Index \(D-PPI\) / Press Releases"


def test_both_excel_url_forms_are_downloads():
    assert is_download(OLD) and is_download(NEW)
    assert not is_download("/api/en/data/report/623f870c/download")
    assert not is_download("https://databrowser2.tuik.gov.tr/#/en/tuik/TR,DF_UFE_V6,1.0")


class _Session:
    """Answers the theme tree and one press release."""

    def __init__(self, tree, press=None):
        self.headers, self.tree, self.press = {}, tree, press

    def get(self, url, **_k):
        if url.endswith("/api/en/data/statistical-themes"):
            return _Resp(200, {"data": self.tree})
        if "/api/en/press/" in url:
            return _Resp(200, {"data": self.press[url.rsplit("/", 1)[1]]})
        return _Resp(200)


def _theme(name, press_id):
    return {"name": name, "children": [
        {"name": "Press Releases", "children": [{"name": name, "url": f"/en/press/{press_id}"}]}]}


def test_a_table_is_found_on_the_right_press_release():
    c = TuikClient()
    c.s = _Session(
        [{"name": "Price Statistics", "children": [
            _theme("Non-Domestic Producer Price Index (ND-PPI)", 1),
            _theme("Domestic Producer Price Index (D-PPI)", 2),
            {"name": "T", "url": NEW}]}],
        {"1": {"tables": [{"title": "Domestic Producer Price Index- Main Industrial Groupings", "url": "wrong"}]},
         "2": {"tables": [{"title": "Domestic Producer Price Index- Main Industrial Groupings (2003=100)", "url": "right"}]}})
    assert c.find_press_url(PRESS, r"^Domestic Producer Price Index- Main Industrial") == "right"
    with pytest.raises(LookupError):
        c.find_press_url(PRESS, "no such table")


def test_an_unknown_url_form_is_named_as_such():
    c = TuikClient()
    c.s = _Session([{"name": "T", "url": "/api/en/v9/excel/abc"}])
    with pytest.raises(RuntimeError, match="URL form changed"):
        c.find_url("T")
