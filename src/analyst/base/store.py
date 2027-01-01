"""The base as one SQLite file, which the analyst's tools read."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from src.analyst.base import agenda
from src.analyst.base.bridges import BRIDGES, Bridge, explain
from src.analyst.base.checks import Check
from src.analyst.base.evaluate import year
from src.analyst.base.items import ITEMS
from src.analyst.base.measures import AFFECTS, MEASURES
from src.analyst.base.position import Move, Positions
from src.analyst.base.read import Base, Figure, period_of

SCHEMA = """
CREATE TABLE base_items (item TEXT PRIMARY KEY, name TEXT, flow INTEGER, unit TEXT);
CREATE TABLE base_measures (measure TEXT PRIMARY KEY, theme TEXT, name TEXT, unit TEXT, formula TEXT, needs TEXT, explanation TEXT, flow INTEGER, affects TEXT);
CREATE TABLE base_repeated (bank_ticker TEXT, period TEXT, kind TEXT, table_id TEXT, earlier TEXT, same INTEGER, compared INTEGER,  -- tables printed with an earlier quarter's figures
    PRIMARY KEY (bank_ticker, kind, period, table_id)) WITHOUT ROWID;
CREATE TABLE base_figures (
    bank_ticker TEXT, period TEXT, kind TEXT, item TEXT,
    amount REAL, verdict TEXT, source TEXT, note TEXT,             -- a stock, or a flow since 1 January
    quarter_amount REAL, quarter_verdict TEXT, quarter_source TEXT, quarter_note TEXT,
    year_amount REAL, year_verdict TEXT,                             -- four quarters
    missing TEXT,                                                    -- why there is no amount
    PRIMARY KEY (bank_ticker, kind, item, period)) WITHOUT ROWID;
CREATE TABLE base_standings (
    bank_ticker TEXT, period TEXT, kind TEXT, measure TEXT,
    value REAL, verdict TEXT, note TEXT, missing TEXT,
    banks INTEGER, rank INTEGER, median REAL, p25 REAL, p75 REAL,
    peers TEXT, peer_banks INTEGER, peer_rank INTEGER, peer_median REAL, distance REAL,
    qoq_change REAL, qoq_up INTEGER, qoq_down INTEGER, qoq_banks INTEGER, qoq_median REAL, qoq_p25 REAL, qoq_p75 REAL, qoq_peer_median REAL, qoq_own_part REAL, qoq_usual REAL, qoq_unusual REAL, qoq_class TEXT,
    yoy_change REAL, yoy_up INTEGER, yoy_down INTEGER, yoy_banks INTEGER, yoy_median REAL, yoy_p25 REAL, yoy_p75 REAL, yoy_peer_median REAL, yoy_own_part REAL, yoy_usual REAL, yoy_unusual REAL, yoy_class TEXT,
    inputs TEXT,                                                     -- what:item:quarters back, comma separated
    reading TEXT,
    PRIMARY KEY (kind, measure, period, bank_ticker)) WITHOUT ROWID;
CREATE INDEX base_standings_bank ON base_standings (bank_ticker, kind, period);
CREATE TABLE base_groups (period TEXT, kind TEXT, measure TEXT, bank_group TEXT, value REAL, banks INTEGER,
    PRIMARY KEY (kind, measure, bank_group, period)) WITHOUT ROWID;
CREATE TABLE base_bridges (
    bank_ticker TEXT, period TEXT, kind TEXT, bridge TEXT, span TEXT, name TEXT, unit TEXT,
    start_value REAL, end_value REAL, steps TEXT, rest REAL, rest_name TEXT, verdict TEXT, reading TEXT, missing TEXT,
    PRIMARY KEY (bank_ticker, kind, period, bridge, span)) WITHOUT ROWID;
CREATE TABLE base_agenda (                                           -- what the quarter is about, largest effect first
    bank_ticker TEXT, period TEXT, kind TEXT, topic TEXT, name TEXT, place INTEGER, must INTEGER, score REAL,
    unit TEXT, effect REAL, span TEXT, median REAL, own_part REAL, shared INTEGER, verdict TEXT, measures TEXT, bridges TEXT, reading TEXT,
    PRIMARY KEY (bank_ticker, kind, period, topic)) WITHOUT ROWID;
CREATE TABLE base_build (built_from TEXT, reports INTEGER, newest_period TEXT);
CREATE TABLE base_checks (name TEXT, what TEXT, good INTEGER, total INTEGER, misses TEXT);
"""
SPANS = {1: "qoq", 4: "yoy"}


def _move(x: Move | None) -> tuple:
    if x is None:
        return (None,) * 12
    return (x.change, x.up, x.down, x.reporters, x.median, x.p25, x.p75, x.peer_median, x.own_part, x.usual, x.unusual, x.kind)


def _put(con: sqlite3.Connection, table: str, rows) -> int:
    rows = iter(rows)
    first = next(rows, None)
    if first is None:
        return 0
    sql = f"INSERT INTO {table} VALUES ({','.join('?' * len(first))})"  # noqa: S608
    con.execute(sql, first)
    return 1 + con.executemany(sql, rows).rowcount


def _figures(base: Base):
    for (bank, kind), at in base.series.items():
        for (n, key), f in at.items():
            own = (f.value, f.verdict, f.source, f.note, None) if isinstance(f, Figure) else (None, None, None, None, f)
            quarter, whole = None, None
            if ITEMS[key].flow:
                quarter, whole = base.quarter((bank, kind), n, key), year(base, (bank, kind), n, key)
            q = (quarter.value, quarter.verdict, quarter.source, quarter.note) if isinstance(quarter, Figure) else (None,) * 4
            y = (whole.value, whole.verdict) if isinstance(whole, Figure) else (None, None)
            yield (bank, period_of(n), kind, key, *own[:4], *q, *y, own[4])


def _standings(p: Positions):
    for (kind, key, n, bank), s in p.standings.items():
        x = s.point
        inputs = ",".join(f"{what}:{item}:{back}" for what, item, back in x.seen)
        yield (bank, period_of(n), kind, key, x.value, x.verdict, x.note, None, s.reporters, s.rank, s.median, s.p25, s.p75,
               s.peers, s.peer_reporters, s.peer_rank, s.peer_median, s.distance, *_move(s.moves.get(1)), *_move(s.moves.get(4)), inputs, s.reading)
    for (kind, key, n, bank), why in p.missing.items():
        yield (bank, period_of(n), kind, key, None, None, None, why, *(None,) * 36)


def all_bridges(base: Base) -> dict[tuple, Bridge | str]:
    return {(unit, n, key, back): explain(base, unit, n, back, key) for unit, by in base.own.items() for n in by for key, (_, _, _, _, spans, _) in BRIDGES.items() for back in spans}


def _bridges(made: dict[tuple, Bridge | str]):
    for (unit, n, key, back), b in made.items():
        name, kind = BRIDGES[key][:2]
        head = (unit[0], period_of(n), unit[1], key, SPANS[back], name, kind)
        if isinstance(b, str):
            yield (*head, *(None,) * 7, b)
        else:
            yield (*head, b.start, b.end, json.dumps(b.steps), b.rest, b.rest_name, b.verdict, b.reading, None)


def _agenda(made: dict[tuple[str, str, int], list[agenda.Entry]]):
    for (bank, kind, n), entries in made.items():
        for e in entries:
            t = agenda.TOPICS[e.topic]
            yield (bank, period_of(n), kind, e.topic, t.name, e.place, int(e.must), e.score, f"pp of {agenda.NAMES[t.scale]}", e.effect, SPANS[e.span], e.median, e.own,
                   int(e.shared), e.verdict, ",".join(t.measures), ",".join(t.bridges), e.reading)


def write(path: Path, base: Base, positions: Positions, checks: list[Check], built_from: str) -> dict[str, int]:
    path.unlink(missing_ok=True)
    con = sqlite3.connect(path)
    con.executescript(SCHEMA)
    newest = max(n for by in base.own.values() for n in by)
    con.execute("INSERT INTO base_build VALUES (?, ?, ?)", (built_from, len(base.filings), period_of(newest)))
    made = all_bridges(base)
    topics, _ = agenda.build(base, {k: b for k, b in made.items() if not isinstance(b, str)})
    counts = {
        "base_items": _put(con, "base_items", ((i.key, i.name, i.flow, i.unit) for i in ITEMS.values())),
        "base_measures": _put(con, "base_measures", ((m.key, m.theme, m.name, m.unit, m.formula, m.needs, m.reading, m.flow, ",".join(AFFECTS.get(m.key, ()))) for m in MEASURES.values())),
        "base_repeated": _put(con, "base_repeated", ((r.bank, r.period, r.kind, r.table, r.earlier, r.same, r.compared) for r in base.repeats)),
        "base_figures": _put(con, "base_figures", _figures(base)),
        "base_standings": _put(con, "base_standings", _standings(positions)),
        "base_groups": _put(con, "base_groups", ((period_of(n), kind, key, group, v, c) for (kind, key, n, group), (v, c) in positions.groups.items())),
        "base_bridges": _put(con, "base_bridges", _bridges(made)),
        "base_agenda": _put(con, "base_agenda", _agenda(topics)),
        "base_checks": _put(con, "base_checks", ((c.name, c.what, c.good, c.total, json.dumps(c.misses[:200])) for c in checks)),
    }
    con.commit()
    con.close()
    return counts
