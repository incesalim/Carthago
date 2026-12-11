"""The FinTürk lane (2026-12-11): BDDK's banking statistics by province and
bank group, quarterly.

The fixtures mirror the shape FinTürk's JSON endpoint returned when the lane
was written: ``colNames`` with five key columns then the table's value
columns, and rows of ``[group_code, year, month, province, group_name, …]``.
No test touches the network.
"""
import re
import sqlite3
from pathlib import Path

import pytest

from scripts import update_finturk
from src.finturk import scraper as sc
from src.finturk.schema import COLUMNS, STORED_COLUMNS, init_schema

ROOT = Path(__file__).resolve().parents[1]
KEYS = ["Eftodu", "Yıl", "Ay", "Şehir", "Grup"]
NAMES = {"10001": "SEKTÖR", "10002": "MEVDUAT", "10003": "KALKINMA VE YATIRIM",
         "10004": "KATILIM", "10005": "YABANCI", "10006": "KAMU", "10007": "YERLİ ÖZEL"}
# Shares that keep both splits exact: by type 70/20/10, by owner 50/30/20.
SHARE = {"10002": 7, "10003": 2, "10004": 1, "10006": 5, "10007": 3, "10005": 2}


def _base(col: str) -> int:
    """A sector value per column that obeys the row identities."""
    seed = {
        "loans_performing": 900, "loans_npl": 100, "loans_noncash": 400,
        "deposits_savings_tl": 300, "deposits_savings_fc": 200,
        "deposits_other_tl": 250, "deposits_other_fc": 250,
        "gold_deposits_real": 60, "gold_deposits_legal": 40,
        "branches": 10, "population_per_branch": 5000,
    }
    derived = {
        "loans_total": seed["loans_performing"] + seed["loans_npl"],
        "deposits_savings": seed["deposits_savings_tl"] + seed["deposits_savings_fc"],
        "deposits_other": seed["deposits_other_tl"] + seed["deposits_other_fc"],
        "gold_deposits_total": seed["gold_deposits_real"] + seed["gold_deposits_legal"],
    }
    derived["deposits_total"] = derived["deposits_savings"] + derived["deposits_other"]
    return {**seed, **derived}.get(col, 50)


def _value(col: str, code: str) -> float:
    v = _base(col) * 10
    if code == "10001" or col in sc.NON_ADDITIVE:
        return v
    return v * SHARE[code] / 10


def payload(table: int, provinces=("ADANA", "İSTANBUL"), period=(2026, 9), mutate=None):
    if table == sc.RATIO_TABLE:
        names = list(sc.RATIOS)
        cols = None
    else:
        names = [tr for tr, _ in COLUMNS[table]]
        cols = [en for _, en in COLUMNS[table]]
    rows = []
    for prov in provinces:
        for code, gname in NAMES.items():
            if cols is None:
                vals = [100.0 * 1000 / 1000, 100.0 * 1000 / 500, 10.0]   # 1000/1000, 1000/500, 100/1000
            else:
                vals = [_value(c, code) for c in cols]
            cell = [int(code), period[0], period[1], prov, gname] + vals
            if mutate:
                cell = mutate(table, cell)
            rows.append(cell)
    return {"columns": KEYS + names, "rows": rows}


def parsed_quarter(mutate=None, tables=None):
    tables = tables or sorted(set(COLUMNS) | {sc.RATIO_TABLE})
    return {t: sc.parse_table(t, payload(t, mutate=mutate), "2026-09") for t in tables}


# --- periods -----------------------------------------------------------------


def test_periods_are_read_from_the_page_and_zero_padded():
    html = ('<select id="ddlDonem"><option value="2026-9">2026-9</option>'
            '<option value="2007-12">2007-12</option><option value="2026-6">2026-6</option></select>')
    assert sc.parse_periods(html) == ["2007-12", "2026-06", "2026-09"]
    assert sc.to_donem("2026-09") == "2026-9"


def test_the_plan_reads_what_is_missing_plus_the_newest_held():
    offered = ["2025-12", "2026-03", "2026-06", "2026-09"]
    assert update_finturk.plan(offered, [], 2) == offered                      # empty table: everything
    assert update_finturk.plan(offered, offered, 2) == ["2026-06", "2026-09"]  # settled: recheck two
    assert update_finturk.plan(offered, offered[:2], 1) == ["2026-03", "2026-06", "2026-09"]


# --- parsing -----------------------------------------------------------------


def test_columns_are_mapped_by_name_and_provinces_by_plate():
    cells = sc.parse_table(1, payload(1), "2026-09")
    row = cells[("34", "sector")]
    assert row["province_name"] == "İSTANBUL"
    assert row["loans_total"] == 10000 and row["loans_npl"] == 1000


def test_an_unknown_column_refuses_the_table():
    p = payload(1)
    p["columns"][-1] = "Yeni Bir Sütun"
    with pytest.raises(sc.FinturkError, match="unknown columns"):
        sc.parse_table(1, p, "2026-09")


def test_a_different_period_in_the_answer_is_refused():
    with pytest.raises(sc.FinturkError, match="asked for"):
        sc.parse_table(1, payload(1, period=(2026, 6)), "2026-09")


def test_an_unknown_province_is_refused():
    with pytest.raises(sc.FinturkError, match="unknown province"):
        sc.parse_table(1, payload(1, provinces=("ATLANTİS",)), "2026-09")


def test_abroad_has_its_own_code():
    assert sc.parse_table(1, payload(1, provinces=("YURT DIŞI",)), "2026-09")[("abroad", "sector")]


def test_every_plate_is_unique_and_there_are_81_provinces():
    domestic = {k: v for k, v in sc.PLATES.items() if v != "abroad"}
    assert len(domestic) == 81
    assert sorted(domestic.values()) == [f"{i:02d}" for i in range(1, 82)]


# --- null stays null, zero stays zero -------------------------------------------


def test_a_missing_cell_is_null_and_a_printed_zero_is_zero():
    def mutate(table, cell):
        if table == 2 and cell[0] == 10003:              # development banks take no deposits
            return cell[:5] + [None] * (len(cell) - 5)
        if table == 1 and cell[0] == 10004:
            cell = list(cell)
            cell[8] = 0                                    # a printed zero non-cash
        return cell
    rows = sc.build_rows("2026-09", parsed_quarter(mutate))
    dev = next(r for r in rows if r["province_code"] == "01" and r["bank_group"] == "dev_inv")
    part = next(r for r in rows if r["province_code"] == "01" and r["bank_group"] == "participation")
    assert dev["deposits_total"] is None
    assert part["loans_noncash"] == 0


def test_a_table_the_source_lacks_leaves_its_columns_null():
    rows = sc.build_rows("2026-09", parsed_quarter(tables=[1, 2, 3, 4, 5, 6]))   # no gold table
    assert all(r["gold_deposits_total"] is None for r in rows)
    assert all(r["loans_total"] is not None for r in rows)


# --- identities --------------------------------------------------------------


def test_a_consistent_quarter_passes():
    tables = parsed_quarter()
    rows = sc.build_rows("2026-09", tables)
    assert sc.validate(rows, tables[sc.RATIO_TABLE]) == []


def test_a_broken_row_identity_is_caught():
    def mutate(table, cell):
        if table == 1 and cell[0] == 10001 and cell[3] == "ADANA":
            cell = list(cell)
            cell[6] += 500                                 # performing no longer sums
        return cell
    tables = parsed_quarter(mutate)
    problems = sc.validate(sc.build_rows("2026-09", tables), None)
    assert any("loans_total" in p and "loans_performing" in p for p in problems)


def test_a_broken_group_split_is_caught():
    def mutate(table, cell):
        if table == 7 and cell[0] == 10006:               # state gold off by a lot
            cell = list(cell)
            cell[5] += 1000
        return cell
    problems = sc.validate(sc.build_rows("2026-09", parsed_quarter(mutate)), None)
    assert any("gold_loans" in p and "state" in p for p in problems)


def test_the_printed_ratio_must_match_the_columns():
    def mutate(table, cell):
        if table == sc.RATIO_TABLE and cell[0] == 10001 and cell[3] == "İSTANBUL":
            cell = list(cell)
            cell[5] = 55.0                                  # loans / deposits printed wrong
        return cell
    tables = parsed_quarter(mutate)
    problems = sc.validate(sc.build_rows("2026-09", tables), tables[sc.RATIO_TABLE])
    assert any("Mevduat Oranı" in p for p in problems)


# --- storing -----------------------------------------------------------------


def _db():
    conn = sqlite3.connect(":memory:")
    init_schema(conn)
    return conn


def test_a_rerun_writes_nothing_and_a_revision_updates_one_row():
    conn = _db()
    rows = sc.build_rows("2026-09", parsed_quarter())
    first = sc.store_rows(conn, rows)
    assert first == {"new": len(rows), "changed": 0, "same": 0}
    stamp = conn.execute("SELECT downloaded_at FROM bddk_province_stats LIMIT 1").fetchone()
    assert sc.store_rows(conn, rows) == {"new": 0, "changed": 0, "same": len(rows)}
    assert conn.execute("SELECT downloaded_at FROM bddk_province_stats LIMIT 1").fetchone() == stamp
    rows[0] = {**rows[0], "loans_noncash": rows[0]["loans_noncash"] + 1}
    assert sc.store_rows(conn, rows) == {"new": 0, "changed": 1, "same": len(rows) - 1}


def test_the_natural_key_is_period_province_group():
    conn = _db()
    rows = sc.build_rows("2026-09", parsed_quarter())
    sc.store_rows(conn, rows)
    n = conn.execute("SELECT COUNT(*) FROM bddk_province_stats").fetchone()[0]
    assert n == len({(r["period"], r["province_code"], r["bank_group"]) for r in rows}) == 2 * 7


# --- schema and wiring -----------------------------------------------------------


def test_schema_and_migration_carry_the_same_statements():
    statement = re.compile(r"CREATE (?:TABLE|INDEX) IF NOT EXISTS .*?;", re.S)
    schema = (ROOT / "src" / "finturk" / "schema.py").read_text(encoding="utf-8")
    migration = (ROOT / "web" / "migrations" / "0057_bddk_province_stats.sql").read_text(encoding="utf-8")
    assert len(statement.findall(schema)) == 2
    assert statement.findall(schema) == statement.findall(migration)


def test_every_stored_column_is_in_the_ddl():
    schema = (ROOT / "src" / "finturk" / "schema.py").read_text(encoding="utf-8")
    for col in STORED_COLUMNS:
        assert re.search(rf"^\s+{col} (REAL|INTEGER),$", schema, re.M), col


def test_the_table_rides_the_bulletin_lane():
    from src.pipeline.registry import BULLETIN_TABLES
    assert "bddk_province_stats" in BULLETIN_TABLES


def test_the_two_daily_workflows_skip_the_lane():
    for name in ("refresh-bddk-bulletins.yml", "refresh-evds-daily.yml"):
        text = (ROOT / ".github" / "workflows" / name).read_text(encoding="utf-8")
        assert "--skip-finturk" in text, name
