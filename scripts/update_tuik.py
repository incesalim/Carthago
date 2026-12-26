"""Ingest the TÜİK Excel tables EVDS doesn't carry, into the shared
`evds_series` table (codes `TUIK.*`) so the /economy/economic-growth and
/economy/inflation pages can surface them.

Tables (discovered by name from the veriportali theme tree):
  - Household final consumption by durability (chain-vol index)  → Şekil 5
  - Gross fixed capital formation by type (chain-vol index)      → Şekil 4
  - Domestic PPI — Main Industrial Groupings (index, monthly)    → inflation MIG table
  - CPI COICOP main-group weights (annual)                       → context / future contributions
  - Foreign trade totals, exports and imports (monthly)          → /economy/foreign-trade, reserve import cover

Runs in CI (the EVDS lane), NOT locally for the push — `--verify` only parses
and prints (the light local check). Default writes to data/bddk_data.db; the
existing push_to_d1.py then syncs evds_series to D1.
"""
from __future__ import annotations

import argparse
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
DB = ROOT / "data" / "bddk_data.db"

from src.tuik import parser as P  # noqa: E402
from src.tuik.client import get_client  # noqa: E402

# (download-name regex, exclude, parser, category[, press-release theme])
# With a press theme the table is read off that theme's latest press release:
# TÜİK stopped listing the D-PPI groupings in the theme tree after September
# 2026 and kept attaching the same file (same 2003=100 index) to the bulletin.
TABLES = [
    (r"consumption by durability in chain linked", None,
     lambda df: P.parse_na_index(df, P.CONSUMPTION), "tuik_na"),
    (r"fixed capital formation in chain linked", None,
     lambda df: P.parse_na_index(df, P.GFCF), "tuik_na"),
    (r"^Domestic Producer Price Index- Main Industrial Groupings \(2003", None,
     P.parse_ppi_mig, "tuik_ppi",
     r"Price Statistics / Domestic Producer Price Index \(D-PPI\) / Press Releases"),
    (r"Weights for main groups and basic headings of consumer price", None,
     lambda df: P.parse_cpi_weights(df, datetime.now().year), "tuik_weight"),
    # From the bulletin and not from EVDS, whose copy of these two totals went
    # wrong on 2026-12-24 (see parse_foreign_trade).
    (r"foreign trade.*months and years", None,
     P.parse_foreign_trade, "tuik_trade",
     r"International Trade / International Trade in Goods Statistics / Foreign Trade Statistics / Press Releases"),
]


def collect() -> tuple[list, list[str]]:
    """Each table on its own: one TÜİK table that moves or disappears must not
    block the others. On 2026-12-10 the D-PPI MIG table (2003=100) vanished
    from TÜİK's theme tree, the LookupError aborted the whole ingest, and the
    revised GDP-detail rows parsed in the same run were never written."""
    client = get_client()
    all_rows: list = []
    missing: list[str] = []
    for pattern, exclude, parse, _cat, *press in TABLES:
        try:
            rows = parse(client.download_table(pattern, exclude, *press))
        except (LookupError, ValueError) as e:
            # ValueError: the table is there but fails its own check, so the
            # stored rows stay and the run still turns red.
            print(f"  [{pattern[:42]:42}] MISSING — {e}", flush=True)
            missing.append(pattern)
            continue
        print(f"  [{pattern[:42]:42}] {len(rows):5} rows", flush=True)
        all_rows.append((rows, _cat))
    return all_rows, missing


def write_db(blocks) -> int:
    conn = sqlite3.connect(str(DB))
    try:
        incoming = [
            (r.code, r.period_date, r.value, r.label, cat)
            for rows, cat in blocks for r in rows
        ]
        existing = {
            (r[0], r[1]): (r[2], r[3], r[4])
            for r in conn.execute(
                "SELECT code, period_date, value, label, category "
                "FROM evds_series WHERE code LIKE 'TUIK.%'"
            )
        }
        changed = [
            row for row in incoming
            if existing.get((row[0], row[1])) != (row[2], row[3], row[4])
        ]
        if changed:
            conn.executemany(
                "INSERT OR REPLACE INTO evds_series"
                "(code, period_date, value, label, category) "
                "VALUES (?, ?, ?, ?, ?)",
                changed,
            )
        conn.commit()
    finally:
        conn.close()
    return len(changed)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--verify", action="store_true", help="parse + print latest values, no DB write")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    blocks, missing = collect()
    flat = [r for rows, _ in blocks for r in rows]
    if not flat:
        print("no rows parsed — abort", file=sys.stderr)
        return 1

    if args.verify:
        # latest value per code, for eyeballing against the report
        latest: dict[str, P.Row] = {}
        for r in flat:
            if r.code not in latest or r.period_date > latest[r.code].period_date:
                latest[r.code] = r
        print("\nlatest value per code:")
        for code in sorted(latest):
            r = latest[code]
            print(f"  {code:30} {r.period_date}  {r.value:>12,.2f}")
        return 0

    written = write_db(blocks)
    print(f"\nTÜİK ingest: {written} rows across {len({r.code for r in flat})} codes → {DB.name}")
    if missing:
        # The tables that were found are written; still exit non-zero so the
        # refresh log shows the missing table instead of a quiet success.
        print(f"TÜİK tables not found or not usable: {missing}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
