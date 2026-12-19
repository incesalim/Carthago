"""Guards the Turkey context registry (data/context/turkiye_baglam.json).

The registry is the dated reference an analyst (human or agent) uses to tell a
regulation effect from bank performance. It is hand-curated, so these checks
keep its shape honest: every entry is dated, sourced and marked for how it was
verified, links resolve, and no source points at an English-language page
(Salim, 2026-12-19: the sources are the Turkish originals). Guide:
docs/TURKIYE_BAGLAM.md. Stdlib only, like the other CI gates.
"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

REGISTRY = Path(__file__).resolve().parent.parent / "data" / "context" / "turkiye_baglam.json"

REQUIRED = ("id", "date", "kind", "issuer", "title", "summary", "affects", "sources", "verification")
OPTIONAL = ("date_precision", "effective", "end", "analyst_note", "verification_note", "related")
PRECISIONS = {"gun", "ay", "yil"}


def _load() -> dict:
    return json.loads(REGISTRY.read_text(encoding="utf-8"))


def _iso(value: str) -> dt.date:
    return dt.date.fromisoformat(value)


def test_registry_parses_and_has_sections():
    doc = _load()
    for key in ("schema_version", "as_of", "vocabulary", "profile", "regimes", "policy_rate", "data_coverage", "events"):
        assert key in doc, f"missing top-level key {key!r}"
    _iso(doc["as_of"])
    assert len(doc["events"]) >= 50


def test_event_fields_and_enums():
    doc = _load()
    vocab = doc["vocabulary"]
    for ev in doc["events"]:
        eid = ev.get("id", "?")
        for key in REQUIRED:
            assert ev.get(key), f"{eid}: empty or missing {key}"
        unknown = set(ev) - set(REQUIRED) - set(OPTIONAL)
        assert not unknown, f"{eid}: unknown fields {sorted(unknown)}"
        assert ev["kind"] in vocab["kind"], f"{eid}: kind {ev['kind']!r}"
        assert ev["verification"] in vocab["verification"], f"{eid}: verification {ev['verification']!r}"
        assert ev.get("date_precision", "gun") in PRECISIONS, f"{eid}: date_precision"
        for tag in ev["affects"]:
            assert tag in vocab["affects"], f"{eid}: affects tag {tag!r} not in vocabulary"
        assert len(ev["affects"]) == len(set(ev["affects"])), f"{eid}: duplicate affects tag"


def test_dates_are_iso_and_ordered():
    events = _load()["events"]
    for ev in events:
        start = _iso(ev["date"])
        assert ev["id"].startswith(ev["date"][:7]), f"{ev['id']}: id must start with its date (YYYY-MM)"
        if "effective" in ev:
            _iso(ev["effective"])
        if "end" in ev:
            assert _iso(ev["end"]) >= start, f"{ev['id']}: end before date"
    keys = [(ev["date"], ev["id"]) for ev in events]
    assert keys == sorted(keys), "events must be sorted by (date, id)"


def test_ids_unique_and_related_resolve():
    doc = _load()
    ids = [ev["id"] for ev in doc["events"]]
    assert len(ids) == len(set(ids)), "duplicate event id"
    known = set(ids) | {r["id"] for r in doc["regimes"]}
    for ev in doc["events"]:
        for ref in ev.get("related", []):
            assert ref in known, f"{ev['id']}: related -> unknown id {ref!r}"
            assert ref != ev["id"], f"{ev['id']}: relates to itself"


def test_every_entry_is_sourced():
    doc = _load()
    types = doc["vocabulary"]["source_type"]
    for ev in doc["events"]:
        assert ev["sources"], f"{ev['id']}: no source"
        for src in ev["sources"]:
            assert src.get("type") in types, f"{ev['id']}: source type {src.get('type')!r}"
            assert src.get("ref"), f"{ev['id']}: source without ref"
            url = src.get("url")
            if url:
                assert url.startswith("https://"), f"{ev['id']}: non-https url {url}"


def test_verified_entries_cite_a_primary_source():
    # "dogrulandi" means an issuer's own text was read; a news item alone is not that.
    for ev in _load()["events"]:
        if ev["verification"] == "dogrulandi":
            primary = [s for s in ev["sources"] if s["type"] != "ikincil"]
            assert primary, f"{ev['id']}: marked dogrulandi with only secondary sources"


def test_sources_point_at_turkish_originals():
    # Turkish issuers are cited in Turkish. Only a foreign institution's own
    # release (Fed, ECB: `yabanci_kurum`) is cited in its original language.
    doc = _load()
    srcs = [s for ev in doc["events"] for s in ev["sources"]]
    srcs += [c["source"] for c in doc["data_coverage"] if "source" in c]
    for src in srcs:
        url = src.get("url", "")
        if src["type"] == "yabanci_kurum":
            continue
        assert "/EN/" not in url and "/en/" not in url, f"English-language source url: {url}"
        if src["type"] == "tcmb_duyuru":
            assert "/TR/" in url, f"TCMB source must point at the Turkish site: {url}"


def test_regimes_are_contiguous():
    regimes = _load()["regimes"]
    assert regimes, "no regimes"
    for prev, cur in zip(regimes, regimes[1:]):
        assert prev["end"] is not None, f"{prev['id']}: only the last regime may be open"
        assert _iso(cur["start"]) == _iso(prev["end"]) + dt.timedelta(days=1), (
            f"gap or overlap between {prev['id']} and {cur['id']}"
        )
    assert regimes[-1]["end"] is None, "the current regime stays open (end: null)"
    for r in regimes:
        for key in ("id", "start", "title", "summary", "watch"):
            assert r.get(key), f"{r.get('id')}: missing {key}"


def test_policy_rate_changes_are_ordered():
    changes = _load()["policy_rate"]["changes"]
    dates = [_iso(c["date"]) for c in changes]
    assert dates == sorted(dates) and len(dates) == len(set(dates))
    for prev, cur in zip(changes, changes[1:]):
        assert prev["rate"] != cur["rate"], f"{cur['date']}: listed as a change but rate unchanged"
    assert all(c["rate"] > 0 for c in changes)



def test_profile_items_are_sourced_and_linked():
    doc = _load()
    vocab = doc["vocabulary"]
    known = {ev["id"] for ev in doc["events"]}
    ids = [p["id"] for p in doc["profile"]]
    assert ids and len(ids) == len(set(ids)), "profile ids must be unique"
    for item in doc["profile"]:
        for key in ("id", "topic", "text", "sources", "verification"):
            assert item.get(key), f"{item.get('id')}: missing {key}"
        assert item["verification"] in vocab["verification"]
        for src in item["sources"]:
            assert src.get("type") in vocab["source_type"] and src.get("ref"), f"{item['id']}: bad source"
        for ref in item.get("related", []):
            assert ref in known, f"{item['id']}: related -> unknown event {ref!r}"


def test_data_coverage_entries():
    items = _load()["data_coverage"]
    ids = [c["id"] for c in items]
    assert len(ids) == len(set(ids)), "data_coverage ids must be unique"
    for c in items:
        _iso(c["from"])
        assert c.get("what"), f"{c['id']}: missing what"
