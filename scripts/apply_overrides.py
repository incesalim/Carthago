"""Apply curated per-cell overrides to the production DB and push the affected
partitions to D1 — NO re-extraction. For balance-sheet/income-statement rows
the deterministic extractor can't recover (one-off OCR artifacts) but whose
correct values are legible in the PDF. Each override is transcribed by hand
into data/audit_overrides.json.

  python scripts/apply_overrides.py [--dry-run] [--no-push] [--pull]

--pull fetches the authoritative R2 snapshot even with --dry-run/--no-push.
Without it those modes run against whatever data/bank_audit.db is on disk; on a
fresh CI runner that is an EMPTY database, so every override reads as an insert
and every named partition as "changed" — a dry run that says nothing.

Override entry (data/audit_overrides.json "overrides" list):
  BS:  {bank_ticker, period, kind, statement: assets|liabilities|off_balance,
        hierarchy, item_name, amount_tl, amount_fc, amount_total, note}
  single-column statements — {bank_ticker, period, kind,
        statement: profit_loss|cash_flow|oci,
        hierarchy, item_name, amount, item_order?, note}
Matched by (bank, period, kind, statement, hierarchy); the row is UPDATED in
place, or INSERTED if the parser dropped it — at `item_order` when given (later
rows shift down), else appended at max item_order+1. Give `item_order` when
restoring a ROMAN row: all three are read by validator._pl_spine, whose spine is
an increasing-ordinal subsequence, so an appended roman falls out of it and its
identity skips instead of running.
Author multiple inserts into one partition tail-first (highest item_order
first) so each position stays valid as earlier rows shift.

  P&L hierarchy renames: {bank_ticker, period, kind, statement: "pl_rehier",
        renames: [{from, to, item_name}, ...], note}
For partitions where the extractor mis-assigned roman ordinals (AKBNK 2022
printed the "(XVII±XVIII)" subtotal under a second "XVIII." and shifted every
later roman by one). Amounts and labels are correct — only `hierarchy` moves.
Each rename matches (hierarchy=from AND item_name) exactly; author them
tail-first so no step leaves two rows on one ordinal.

  BS hierarchy renames: {bank_ticker, period, kind, statement: "bs_rehier",
        bs_statement: assets|liabilities|off_balance,
        renames: [{from, to, item_name, to_name?}, ...], note}
Same idea for a balance-sheet row the FILING mislabels — EXIM/VAKBN off-balance
stamp the Forward-FX Sell leg "3.2.2.2" (colliding with the Swap-Sell) instead of
"3.2.1.2"; a spliced column-header posts section A under a phantom "V" (HAYATK).
Match is (bs_statement, hierarchy=from trailing-dot-insensitive, item_name);
optional `to_name` strips a garbled label.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
sys.stdout.reconfigure(encoding="utf-8")

from src.audit_reports import r2_storage  # noqa: E402
from src.audit_reports.schema import init_schema  # noqa: E402
from src.audit_reports import units as units_mod  # noqa: E402
from src.audit_reports.units import UnitContext  # noqa: E402
from scripts.audit_d1 import (  # noqa: E402
    AUDIT_TABLES, _guard_against_ci_writers, replace_partitions,
)

DB = REPO / "data" / "bank_audit.db"
GZ = REPO / "data" / "bank_audit.db.gz"
OVR = REPO / "data" / "audit_overrides.json"
SNAP = "state/bank_audit.db.gz"

# Audit tables that carry their OWN extracted_at (not keyed off
# bank_audit_extractions) — push_to_d1 filters them on it directly, so the
# override push must bump it to keep them inside the --hours window.
_SELF_TS_TABLES = (
    "bank_audit_credit_quality", "bank_audit_profile", "bank_audit_loans_by_sector",
    "bank_audit_npl_movement", "bank_audit_stages", "bank_audit_capital",
    "bank_audit_liquidity", "bank_audit_fx_position", "bank_audit_repricing",
)


def _has_col(conn: sqlite3.Connection, table: str, col: str) -> bool:
    return any(r[1] == col for r in conn.execute(f"PRAGMA table_info({table})"))


# Columns that record WHEN a row was written, not WHAT it says. Excluded from the
# partition digest below — they are exactly what this script bumps on purpose, so
# including them would make every partition look changed and defeat the check.
_STAMP_COLUMNS = {"extracted_at", "validated_at", "derived_at", "downloaded_at"}


def _partition_digest(conn: sqlite3.Connection, b: str, p: str, k: str) -> str:
    """Content fingerprint of one (bank, period, kind) across every audit table.

    Taken before and after the overrides are applied. Equal digests mean this
    partition's rows are byte-identical to what the snapshot already held, so
    there is nothing for D1 to receive.

    This matters because the script re-applies EVERY override on every run (that
    is what makes it idempotent), and almost all of them were already applied by
    an earlier run. Without this check all 214 named partitions got their
    timestamps bumped, cleared from D1 and re-pushed regardless — two runs on
    2026-07-27 wrote ~632,000 rows to D1 to correct FIVE cells. D1 bills rows
    written at $1/M and counts DELETEs and index maintenance, so that is the
    single most expensive thing this repo does. See OPERATIONS §D1 write budget.
    """
    h = hashlib.sha256()
    for table in sorted(AUDIT_TABLES):
        if not conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)
        ).fetchone():
            continue
        cols = [c[1] for c in conn.execute(f"PRAGMA table_info({table})")
                if c[1] not in _STAMP_COLUMNS]
        if not cols:
            continue
        h.update((table + ":" + ",".join(cols) + "\n").encode())
        rows = conn.execute(
            f"SELECT {','.join(cols)} FROM {table} "
            "WHERE bank_ticker=? AND period=? AND kind=?", (b, p, k))
        # Sorted: row order is not meaningful and a replace-type override can
        # reinsert the same rows in a different order.
        for row in sorted(rows, key=repr):
            h.update(repr(row).encode())
            h.update(b"\n")
    return h.hexdigest()


# Statement key -> the table whose MONEY_COLUMNS govern an override's `fields`.
_OVR_TABLE = {
    "capital": "bank_audit_capital",
    "liquidity": "bank_audit_liquidity",
    "fx_position": "bank_audit_fx_position",
    "repricing": "bank_audit_repricing",
    "loans_by_sector": "bank_audit_loans_by_sector",
    "npl_movement": "bank_audit_npl_movement",
    "credit_quality": "bank_audit_credit_quality",
    "free_provision": "bank_audit_free_provision",
    "oci_replace": "bank_audit_oci",
    "loans_by_sector_replace": "bank_audit_loans_by_sector",
    "fx_position_replace": "bank_audit_fx_position",
    "repricing_replace": "bank_audit_repricing",
    "profit_loss": "bank_audit_profit_loss",
    "cash_flow": "bank_audit_cash_flow",
    "oci": "bank_audit_oci",
    "assets": "bank_audit_balance_sheet",
    "liabilities": "bank_audit_balance_sheet",
    "off_balance": "bank_audit_balance_sheet",
}

#: Money-bearing keys an override may set directly on the entry or on a row.
_OVR_MONEY_KEYS = frozenset({"amount", "amount_tl", "amount_fc", "amount_total"})


def _normalise_override(o: dict, unit: UnitContext) -> dict:
    """Convert one hand-transcribed entry from its declared unit to canonical bin.

    apply_overrides is standalone — it writes rows directly rather than going
    through the extractor writers — so the entry itself is normalised here, once,
    before dispatch. Ratios and ordinals are never touched: `fields` is filtered
    through the target table's MONEY_COLUMNS, so a capital override may set
    cet1_capital (scaled) and cet1_ratio (not) in the same entry.
    """
    if unit.factor == 1:
        return o
    out = dict(o)
    for k in _OVR_MONEY_KEYS & set(out):
        out[k] = units_mod.scale_amount(out[k], unit.factor)
    table = _OVR_TABLE.get(o.get("statement") or "")
    if isinstance(out.get("fields"), dict) and table:
        money = units_mod.MONEY_COLUMNS.get(table, frozenset())
        out["fields"] = {
            k: (units_mod.scale_amount(v, unit.factor) if k in money else v)
            for k, v in out["fields"].items()}
    if isinstance(out.get("rows"), list):
        # Nested replacement rows carry the TARGET TABLE's columns, not the
        # generic `amount*` keys: a loans_by_sector_replace row has
        # stage2_amount/stage3_amount/ecl_amount, an fx_position_replace row has
        # net_position and friends, a repricing_replace row has gap and
        # cumulative_gap. Matching only `amount*` left every one of those
        # unscaled — 1000x small, with the row's own identities still footing.
        money = (units_mod.MONEY_COLUMNS.get(table, frozenset()) | _OVR_MONEY_KEYS
                 if table else _OVR_MONEY_KEYS)
        out["rows"] = [
            {k: (units_mod.scale_amount(v, unit.factor) if k in money else v)
             for k, v in r.items()} if isinstance(r, dict) else r
            for r in out["rows"]]
    return out


def _apply_one(conn: sqlite3.Connection, o: dict, *, unit: UnitContext) -> str:
    o = _normalise_override(o, unit)
    b, p, k = o["bank_ticker"], o["period"], o["kind"]
    st = o["statement"]
    if st == "oci_replace":
        # Whole-table replacement for partitions where the OCI extractor captured
        # the WRONG statement (EXIM/etc. grabbed the equity statement + balance
        # sheet). Delete the garbage rows and insert the fitz-read OCI rows. `rows`
        # = [{hierarchy, item_name, amount}, ...] in statement order.
        conn.execute("DELETE FROM bank_audit_oci WHERE bank_ticker=? AND period=? AND kind=?",
                     (b, p, k))
        for i, r in enumerate(o["rows"], 1):
            conn.execute(
                "INSERT INTO bank_audit_oci (bank_ticker,period,kind,item_order,hierarchy,item_name,amount) "
                "VALUES (?,?,?,?,?,?,?)",
                (b, p, k, i, r["hierarchy"], r.get("item_name", r["hierarchy"]), r["amount"]))
        return f"OCI replace {b} {p} {k} ({len(o['rows'])} rows)"
    if st == "capital":
        # Per-column patch of one §4 capital row. `fields` = {column: value} for
        # the dropped/column-slipped components (AT1, Tier2, total, RWA, ratios).
        # Columns whitelisted to the capital schema.
        #
        # `period_type` defaults to 'current' — that is where the extractor's
        # column slips land and what every entry before 2026-07-27 targeted. The
        # PRIOR column needs it too: a §4 prior column re-prints the prior
        # YEAR-END, so the same figures appear in Q1/Q2/Q3/Q4 of the year after
        # and one bad quarter is provable against the other three (ISCTR 2024Q2
        # CET1). Without this parameter such an override silently patched the
        # CURRENT row instead — corrupting a correct figure while leaving the
        # wrong one in place.
        allowed = {"cet1_capital", "additional_tier1_capital", "tier1_capital",
                   "tier2_capital", "total_capital", "total_rwa", "cet1_ratio",
                   "tier1_ratio", "capital_adequacy_ratio"}
        cols = [c for c in o["fields"] if c in allowed]
        if not cols:
            return f"capital SKIP {b} {p} {k} (no valid columns)"
        pt = o.get("period_type", "current")
        sets = ", ".join(f"{c}=?" for c in cols)
        vals = [o["fields"][c] for c in cols]
        cur = conn.execute(
            f"UPDATE bank_audit_capital SET {sets} WHERE bank_ticker=? AND period=? "
            "AND kind=? AND period_type=?", (*vals, b, p, k, pt))
        if cur.rowcount == 0:
            # Loud, not silent: an override that matches no row leaves the wrong
            # value in place and the run still reports success.
            return (f"capital NO MATCH {b} {p} {k} {pt} — nothing updated "
                    f"(check period_type / that the partition is extracted)")
        return (f"capital update {b} {p} {k} {pt} "
                f"{dict((c, o['fields'][c]) for c in cols)}")
    if st == "fx_position_replace":
        # Whole-partition insert of the CURRENT-period §4 currency-risk table for a
        # partition the extractor stored 0 rows for. Two causes, both hand-read:
        # the Turkish header cells "ABD Doları"/"Diğer YP" split or fuse across
        # physical lines so _parse_header_columns under-counts columns (ANADOLU,
        # ATBANK, KLNMA, KUVEYT, ZIRAATK, DUNYAK), and FIBA's table is a
        # bitmap/vector graphic. `rows` = [{currency, on_bs_assets, on_bs_liab,
        # net_on_balance, net_off_balance, off_bs_receivable, off_bs_payable,
        # net_position}, ...], current period only.
        conn.execute("DELETE FROM bank_audit_fx_position WHERE bank_ticker=? AND period=? "
                     "AND kind=? AND period_type='current'", (b, p, k))
        for r in o["rows"]:
            conn.execute(
                "INSERT INTO bank_audit_fx_position (bank_ticker, period, kind, period_type, "
                "currency, on_bs_assets, on_bs_liab, net_on_balance, net_off_balance, "
                "off_bs_receivable, off_bs_payable, net_position, source_page) "
                "VALUES (?,?,?,'current',?,?,?,?,?,?,?,?,?)",
                (b, p, k, r["currency"], r.get("on_bs_assets"), r.get("on_bs_liab"),
                 r.get("net_on_balance"), r.get("net_off_balance"), r.get("off_bs_receivable"),
                 r.get("off_bs_payable"), r.get("net_position"), o.get("source_page")))
        return f"fx_position replace {b} {p} {k} ({len(o['rows'])} rows)"
    if st == "fx_position":
        # Per-currency-row patch of the CURRENT-period §4 currency-risk table,
        # keyed by (currency, period_type). `fields` = {column: value} for a cell
        # the extractor mis-read (a parse_num hyphen-thousands miss, a dropped
        # closing paren). Patch net_position alongside the operand it derives from
        # so the row identity (net_BS + net_off = net_pos) stays consistent.
        allowed = {"on_bs_assets", "on_bs_liab", "net_on_balance", "net_off_balance",
                   "off_bs_receivable", "off_bs_payable", "net_position", "source_page"}
        cols = [c for c in o["fields"] if c in allowed]
        if not cols:
            return f"fx_position SKIP {b} {p} {k} (no valid columns)"
        ccy, pt = o["currency"], o.get("period_type", "current")
        vals = [o["fields"][c] for c in cols]
        sets = ", ".join(f"{c}=?" for c in cols)
        conn.execute(
            f"UPDATE bank_audit_fx_position SET {sets} WHERE bank_ticker=? AND period=? "
            "AND kind=? AND currency=? AND period_type=?", (*vals, b, p, k, ccy, pt))
        return f"fx_position update {b} {p} {k} {ccy}/{pt} {dict((c, o['fields'][c]) for c in cols)}"
    if st == "repricing_replace":
        # Whole-partition insert of the §4 interest-rate repricing ladder for a
        # partition the extractor can't reach — FIBA prints the table as a vector
        # graphic (fitz get_text is empty), hand-transcribed from a render. `rows`
        # = [{period_type, bucket, rate_sensitive_assets, rate_sensitive_liab, gap},
        # ...] for current (+ prior); cumulative_gap is derived over dated buckets,
        # matching the extractor's running sum.
        conn.execute("DELETE FROM bank_audit_repricing WHERE bank_ticker=? AND period=? "
                     "AND kind=?", (b, p, k))
        _order = {bk: i for i, bk in enumerate(
            ["lt_1m", "1_3m", "3_12m", "1_5y", "gt_5y", "non_sensitive", "total"])}
        for pt in ("current", "prior"):
            run = 0.0
            for r in sorted((x for x in o["rows"] if x.get("period_type", "current") == pt),
                            key=lambda x: _order.get(x["bucket"], 99)):
                cg = None
                if r["bucket"] != "total" and r.get("gap") is not None:
                    run += r["gap"]
                    cg = run
                conn.execute(
                    "INSERT INTO bank_audit_repricing (bank_ticker,period,kind,period_type,"
                    "bucket,rate_sensitive_assets,rate_sensitive_liab,gap,cumulative_gap,source_page) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (b, p, k, pt, r["bucket"], r.get("rate_sensitive_assets"),
                     r.get("rate_sensitive_liab"), r.get("gap"), cg, o.get("source_page")))
        return f"repricing replace {b} {p} {k} ({len(o['rows'])} rows)"
    if st == "repricing":
        # Per-bucket patch keyed by (bucket, period_type) for a single mis-read cell
        # (ISCTR 2025Q4 con: the source PDF itself clips "1.056.377.15" → 10x low).
        allowed = {"rate_sensitive_assets", "rate_sensitive_liab", "gap",
                   "cumulative_gap", "source_page"}
        cols = [c for c in o["fields"] if c in allowed]
        if not cols:
            return f"repricing SKIP {b} {p} {k} (no valid columns)"
        bk, pt = o["bucket"], o.get("period_type", "current")
        vals = [o["fields"][c] for c in cols]
        sets = ", ".join(f"{c}=?" for c in cols)
        conn.execute(
            f"UPDATE bank_audit_repricing SET {sets} WHERE bank_ticker=? AND period=? "
            "AND kind=? AND bucket=? AND period_type=?", (*vals, b, p, k, bk, pt))
        return f"repricing update {b} {p} {k} {bk}/{pt} {dict((c, o['fields'][c]) for c in cols)}"
    if st == "liquidity":
        # Per-column patch of the CURRENT-period §4 liquidity row. `fields` =
        # {column: value} for a dropped/mis-scaled ratio (TOMK's comma-as-decimal
        # LCR, TAKAS's stale prior-period NSFR). INSERTs when the partition has no
        # row at all (HAYATK 2023Q2 disclosed only leverage — LCR/NSFR N/A because
        # "the Bank has not yet commenced banking activities").
        allowed = {"leverage_ratio", "lcr_total", "lcr_fc", "nsfr", "source_page"}
        cols = [c for c in o["fields"] if c in allowed]
        if not cols:
            return f"liquidity SKIP {b} {p} {k} (no valid columns)"
        vals = [o["fields"][c] for c in cols]
        row = conn.execute(
            "SELECT 1 FROM bank_audit_liquidity WHERE bank_ticker=? AND period=? "
            "AND kind=? AND period_type='current'", (b, p, k)).fetchone()
        if row:
            sets = ", ".join(f"{c}=?" for c in cols)
            conn.execute(
                f"UPDATE bank_audit_liquidity SET {sets} WHERE bank_ticker=? AND period=? "
                "AND kind=? AND period_type='current'", (*vals, b, p, k))
            verb = "update"
        else:
            names = ", ".join(cols)
            qs = ", ".join("?" for _ in cols)
            conn.execute(
                f"INSERT INTO bank_audit_liquidity (bank_ticker,period,kind,period_type,{names}) "
                f"VALUES (?,?,?,'current',{qs})", (b, p, k, *vals))
            verb = "insert"
        return f"liquidity {verb} {b} {p} {k} {dict((c, o['fields'][c]) for c in cols)}"
    if st == "npl_movement":
        # Per-column patch of ONE BRSA group row of bank_audit_npl_movement,
        # keyed by (group_code, period_type). Added for the mirror of the
        # credit_quality case: where cq and the movement table disagree, the
        # movement side is usually the defective one — but not always. AKTIF
        # 2023Q3's note 6.10.2 spans two pages, "Cari Dönem" then "(devamı)
        # Önceki Dönem", and the extractor stored the PRIOR page as current
        # (its source_page is literally the Önceki Dönem page), so every column
        # of the row — opening, flows, closing, provision, net — is the prior
        # period's. cq was right and the movement was wrong; patching cq would
        # have overwritten a correct value with a wrong one.
        allowed = {"opening_balance", "additions", "transfers_in", "transfers_out",
                   "collections", "write_offs", "sold", "fx_diff", "accrual_movement", "closing_balance",
                   "provision", "net_balance", "source_page"}
        cols = [c for c in o["fields"] if c in allowed]
        if not cols:
            return f"npl_movement SKIP {b} {p} {k} (no valid columns)"
        grp, pt = o["group_code"], o.get("period_type", "current")
        vals = [o["fields"][c] for c in cols]
        row = conn.execute(
            "SELECT 1 FROM bank_audit_npl_movement WHERE bank_ticker=? AND period=? "
            "AND kind=? AND group_code=? AND period_type=?", (b, p, k, grp, pt)).fetchone()
        if row:
            sets = ", ".join(f"{c}=?" for c in cols)
            conn.execute(
                f"UPDATE bank_audit_npl_movement SET {sets} WHERE bank_ticker=? AND period=? "
                "AND kind=? AND group_code=? AND period_type=?", (*vals, b, p, k, grp, pt))
            verb = "update"
        else:
            # INSERT, not just UPDATE: a partition whose table the extractor could
            # not READ AT ALL has no row to patch. FIBA's note-5.9.2 tables are
            # printed but invisible to get_text() — 2023Q3 cons is a pasted bitmap,
            # the rest are vector-outlined curves — so those six partitions carry
            # zero movement rows and were (wrongly) curated as "not disclosed".
            names = ", ".join(cols)
            qs = ", ".join("?" for _ in cols)
            conn.execute(
                f"INSERT INTO bank_audit_npl_movement (bank_ticker,period,kind,group_code,"
                f"period_type,{names}) VALUES (?,?,?,?,?,{qs})", (b, p, k, grp, pt, *vals))
            verb = "insert"
        return f"npl_movement {verb} {b} {p} {k} group {grp}/{pt} ({len(cols)} cols)"
    if st == "loans_by_sector_replace":
        # Whole-partition replacement for the §5 sector table. Per-column patching
        # can't express this lane's failure: ICBCT stacks two DATED tables on one
        # page ("31 Aralık 2023" / "31 Aralık 2022", never "Cari Dönem"/"Önceki
        # Dönem"), so the period never flips, both tables are tagged `current`,
        # and _dedupe's first-wins BACKFILLS any dropped current row from LAST
        # YEAR's table. The result isn't a wrong cell — it's a row set spliced
        # from two different years, with the wrong year's Toplam picked by
        # _pick_total's footing heuristic. Only a full replace is honest.
        # `rows` = [{sector, period_type, stage1_amount, stage2_amount,
        #            stage3_amount, ecl_amount, raw_label}, ...] transcribed
        # from the page.
        conn.execute("DELETE FROM bank_audit_loans_by_sector "
                     "WHERE bank_ticker=? AND period=? AND kind=?", (b, p, k))
        for r in o["rows"]:
            conn.execute(
                "INSERT INTO bank_audit_loans_by_sector (bank_ticker, period, kind, "
                "sector, period_type, source_page, stage1_amount, stage2_amount, "
                "stage3_amount, ecl_amount, raw_label) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (b, p, k, r["sector"], r.get("period_type", "current"),
                 o.get("source_page"), r.get("stage1_amount"), r.get("stage2_amount"),
                 r.get("stage3_amount"), r.get("ecl_amount"), r.get("raw_label")))
        return f"loans_by_sector replace {b} {p} {k} ({len(o['rows'])} rows)"
    if st == "credit_quality":
        # Upsert ONE section row of bank_audit_credit_quality (keyed by section +
        # period_type). Used for the Stage-3 (NPL) figure that a bank discloses as
        # PROSE instead of a table — "Donuk alacak tutarı 2 TL'dir" /
        # "Bulunmamaktadır" / "None" — which no table-anchored extractor can read.
        #
        # This is a SOURCED figure, never an inferred one: every entry quotes the
        # sentence (or the table row) it came from in `note`, and the new digital
        # banks' zeros are additionally corroborated by the balance-sheet
        # "Donuk Alacaklar" line. It matches check_stages' own stated contract —
        # "a genuine zero-NPL bank stores S3 = 0, not NULL" — which is exactly what
        # these banks mean and cannot express in a table they never print.
        #
        # `fields` = {column: value}; groups III/IV/V stay NULL when the bank gives
        # only a prose total (there is no split to record), so cq_section_total
        # correctly SKIPS rather than checking a fabricated decomposition.
        allowed = {"stage1_amount", "stage2_amount", "stage3_amount", "total_amount",
                   "heading_snippet", "source_page"}
        cols = [c for c in o["fields"] if c in allowed]
        if not cols:
            return f"credit_quality SKIP {b} {p} {k} (no valid columns)"
        sect, pt = o["section"], o.get("period_type", "current")
        row = conn.execute(
            "SELECT 1 FROM bank_audit_credit_quality WHERE bank_ticker=? AND period=? "
            "AND kind=? AND section=? AND period_type=?", (b, p, k, sect, pt)).fetchone()
        vals = [o["fields"][c] for c in cols]
        if row:
            sets = ", ".join(f"{c}=?" for c in cols)
            conn.execute(
                f"UPDATE bank_audit_credit_quality SET {sets} WHERE bank_ticker=? AND period=? "
                "AND kind=? AND section=? AND period_type=?", (*vals, b, p, k, sect, pt))
            verb = "update"
        else:
            names = ", ".join(cols)
            qs = ", ".join("?" for _ in cols)
            conn.execute(
                f"INSERT INTO bank_audit_credit_quality (bank_ticker,period,kind,section,"
                f"period_type,{names}) VALUES (?,?,?,?,?,{qs})", (b, p, k, sect, pt, *vals))
            verb = "insert"
        return (f"credit_quality {verb} {b} {p} {k} {sect}/{pt} "
                f"{dict((c, o['fields'][c]) for c in cols)}")
    if st == "pl_rehier":
        # Roman-ordinal renames for a tail the extractor shifted (amounts and
        # labels faithful — only the hierarchy column moves). Matched by exact
        # (hierarchy, item_name) so a duplicated ordinal ("XVIII." twice) is
        # unambiguous; a rename that matches nothing is reported, not silent.
        done, missed = [], []
        for r in o["renames"]:
            cur = conn.execute(
                "UPDATE bank_audit_profit_loss SET hierarchy=? WHERE bank_ticker=? "
                "AND period=? AND kind=? AND hierarchy=? AND item_name=?",
                (r["to"], b, p, k, r["from"], r["item_name"]))
            (done if cur.rowcount else missed).append(f"{r['from']}→{r['to']}")
        out = f"PL rehier {b} {p} {k}: {', '.join(done)}"
        return out + (f" (NO MATCH: {', '.join(missed)})" if missed else "")
    if st == "bs_rehier":
        # Balance-sheet hierarchy renames (mirror of pl_rehier) for a row the
        # FILING mislabels — e.g. EXIM/VAKBN off-balance stamp the Forward-FX
        # Sell leg "3.2.2.2" (colliding with the Swap-Sell) instead of "3.2.1.2"
        # (the sibling of the "3.2.1.1" Buy leg); or a spliced column-header posts
        # section A's aggregate under a phantom "V" (HAYATK). Values are faithful
        # — only `hierarchy` moves (with an optional `to_name` to strip a garbled
        # label). Matched by (bs_statement, hierarchy=from trailing-dot-insensitive,
        # item_name) exactly, so a duplicated key is unambiguous; a rename that
        # matches nothing is reported, not silent. `bs_statement` names the lane.
        done, missed = [], []
        bst = o["bs_statement"]
        for r in o["renames"]:
            sets, vals = "hierarchy=?", [r["to"]]
            if "to_name" in r:
                sets += ", item_name=?"
                vals.append(r["to_name"])
            cur = conn.execute(
                f"UPDATE bank_audit_balance_sheet SET {sets} WHERE bank_ticker=? "
                "AND period=? AND kind=? AND statement=? AND rtrim(hierarchy,'.')=rtrim(?,'.') "
                "AND item_name=?", (*vals, b, p, k, bst, r["from"], r["item_name"]))
            (done if cur.rowcount else missed).append(f"{r['from']}→{r['to']}")
        out = f"BS rehier {b} {p} {k} {bst}: {', '.join(done)}"
        return out + (f" (NO MATCH: {', '.join(missed)})" if missed else "")
    h = o["hierarchy"]
    # profit_loss / cash_flow / oci are the same shape — one single-column
    # (bank, period, kind, item_order, hierarchy, item_name, amount) table each —
    # and all three are read by validator._pl_spine, so the item_order rule below
    # applies identically to every one of them. One handler, three tables.
    _SINGLE_COL = {"profit_loss": ("bank_audit_profit_loss", "PL"),
                   "cash_flow":   ("bank_audit_cash_flow", "CF"),
                   "oci":         ("bank_audit_oci", "OCI")}
    if st in _SINGLE_COL:
        tbl, tag = _SINGLE_COL[st]
        row = conn.execute(
            f"SELECT item_order FROM {tbl} WHERE bank_ticker=? AND period=? "
            "AND kind=? AND hierarchy=?", (b, p, k, h)).fetchone()
        if row:
            conn.execute(
                f"UPDATE {tbl} SET amount=?, item_name=? "
                "WHERE bank_ticker=? AND period=? AND kind=? AND item_order=?",
                (o["amount"], o.get("item_name", h), b, p, k, row[0]))
            return f"{tag} update {b} {p} {k} {h}={o['amount']:,.0f}"
        # A restored roman MUST be slotted at its statement position, not appended:
        # _pl_spine takes the longest increasing-ordinal SUBSEQUENCE in item_order,
        # so a roman parked after the last row can never extend it and drops out of
        # the spine — the identity it was meant to satisfy then silently SKIPS
        # (ANADOLU 2022Q1's appended IV. leaves VIII=III+IV+V+VI+VII unchecked).
        if "item_order" in o:  # positional insert: shift later rows down
            # two-step via negatives — a plain +1 collides with the PK mid-update
            conn.execute(f"UPDATE {tbl} SET item_order=-(item_order+1) "
                         "WHERE bank_ticker=? AND period=? AND kind=? AND item_order>=?",
                         (b, p, k, o["item_order"]))
            conn.execute(f"UPDATE {tbl} SET item_order=-item_order "
                         "WHERE bank_ticker=? AND period=? AND kind=? AND item_order<0", (b, p, k))
            nxt = o["item_order"]
        else:
            nxt = (conn.execute(f"SELECT COALESCE(MAX(item_order),0)+1 FROM {tbl} "
                                "WHERE bank_ticker=? AND period=? AND kind=?", (b, p, k)).fetchone()[0])
        conn.execute(
            f"INSERT INTO {tbl} (bank_ticker,period,kind,item_order,hierarchy,item_name,amount) "
            "VALUES (?,?,?,?,?,?,?)", (b, p, k, nxt, h, o.get("item_name", h), o["amount"]))
        return f"{tag} insert {b} {p} {k} {h}={o['amount']:,.0f} @order{nxt}"
    # balance sheet. Match trailing-dot-insensitively: the loader normalises
    # "1.3.2." → "1.3.2" (see archive/normalize_hierarchy_keys.py), so an override
    # authored against the pre-normalisation key ("1.3.2.") would otherwise miss
    # the stored "1.3.2" row and INSERT a phantom duplicate — double-counting it
    # under its parent (the EXIM 2024Q4 1.3 hierarchy_sum break on re-apply).
    row = conn.execute(
        "SELECT item_order FROM bank_audit_balance_sheet WHERE bank_ticker=? AND period=? "
        "AND kind=? AND statement=? AND rtrim(hierarchy,'.')=rtrim(?,'.')", (b, p, k, st, h)).fetchone()
    if row:
        conn.execute(
            "UPDATE bank_audit_balance_sheet SET amount_tl=?, amount_fc=?, amount_total=?, item_name=? "
            "WHERE bank_ticker=? AND period=? AND kind=? AND statement=? AND item_order=?",
            (o["amount_tl"], o["amount_fc"], o["amount_total"], o.get("item_name", h), b, p, k, st, row[0]))
        return f"BS update {b} {p} {k} {st} {h}"
    if "item_order" in o:  # positional insert: shift later rows down, slot in at the right spot
        # two-step via negatives — a plain +1 collides with the UNIQUE(item_order) index mid-update
        conn.execute("UPDATE bank_audit_balance_sheet SET item_order=-(item_order+1) "
                     "WHERE bank_ticker=? AND period=? AND kind=? AND statement=? AND item_order>=?",
                     (b, p, k, st, o["item_order"]))
        conn.execute("UPDATE bank_audit_balance_sheet SET item_order=-item_order "
                     "WHERE bank_ticker=? AND period=? AND kind=? AND statement=? AND item_order<0",
                     (b, p, k, st))
        nxt = o["item_order"]
    else:
        nxt = (conn.execute("SELECT COALESCE(MAX(item_order),0)+1 FROM bank_audit_balance_sheet "
                            "WHERE bank_ticker=? AND period=? AND kind=? AND statement=?",
                            (b, p, k, st)).fetchone()[0])
    conn.execute(
        "INSERT INTO bank_audit_balance_sheet "
        "(bank_ticker,period,kind,statement,item_order,hierarchy,item_name,amount_tl,amount_fc,amount_total) "
        "VALUES (?,?,?,?,?,?,?,?,?,?)",
        (b, p, k, st, nxt, h, o.get("item_name", h), o["amount_tl"], o["amount_fc"], o["amount_total"]))
    return f"BS insert {b} {p} {k} {st} {h} @order{nxt}"


def _revalidate_partition(conn, b, p, k):
    # Recompute ALL statement validations from stored rows, not just assets/
    # liabilities/cross. upsert_validation deletes the whole partition's
    # validation rows before re-inserting, so a partial dict would silently drop
    # off_balance / P&L / OCI / … rows — and an off_balance override (the first
    # of its kind) would never clear its own failure. Delegate to the shared
    # full revalidator so this stays byte-identical to the cron pass.
    from src.audit_reports import validator as v
    from scripts.revalidate_audit_db import revalidate_partition, _pl_rows
    res = revalidate_partition(conn, b, p, k)
    v.upsert_validation(conn, b, p, k, res)
    # Rebuild the derived P&L role map too. An override can MOVE which row is the
    # period-net (restoring a dropped roman re-anchors the template), and the D1
    # partition-clear below wipes every AUDIT_TABLES row for this partition —
    # including bank_audit_pl_roles. Without a fresh derived_at the windowed push
    # won't restore them and the partition silently loses its roles in D1 (the
    # same failure mode _SELF_TS_TABLES exists to prevent).
    v.upsert_pl_roles(conn, b, p, k, _pl_rows(conn, b, p, k))
    return sum(r.failed for r in res.values())


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--no-push", action="store_true")
    ap.add_argument("--pull", action="store_true",
                    help="pull the R2 snapshot even with --dry-run/--no-push")
    args = ap.parse_args()

    overrides = json.loads(OVR.read_text(encoding="utf-8"))["overrides"]

    # Overrides are SOURCE-NATIVE: a person read the PDF and typed what the page
    # said, so each entry carries the filing's own unit. Every entry written so
    # far predates the 2026Q2 Bin->Milyon switch, which is why an absent `unit`
    # may default to `bin` — but only through 2026Q1. Past that the default is
    # withdrawn: an author reading a Milyon page and typing 5,000 would otherwise
    # have it stored a thousandfold small with every identity still footing.
    #
    # Resolved for EVERY entry up front, before the snapshot is pulled and before
    # a single row is touched, so one undeclared Q2 entry aborts the whole run
    # with the database untouched rather than half-applied.
    try:
        units_by_entry = [
            UnitContext.manual(o["period"], o.get("unit")) for o in overrides
        ]
    except ValueError as e:
        print(f"[ovr] ABORT before any change: {e}", file=sys.stderr)
        return 2

    writing = not args.dry_run and not args.no_push
    if writing:
        _guard_against_ci_writers()
    if writing or args.pull:
        r2_storage.download_to(SNAP, GZ)
        with gzip.open(GZ, "rb") as s, open(DB, "wb") as d:
            shutil.copyfileobj(s, d)
        print(f"[ovr] pulled snapshot → {DB.stat().st_size/1e6:.1f} MB")

    parts = set()
    with sqlite3.connect(str(DB)) as conn:
        # The pulled snapshot predates any table added since it was written
        # (bank_audit_pl_roles, which _revalidate_partition writes below). All
        # CREATE ... IF NOT EXISTS, so this is idempotent.
        init_schema(conn)
        for o in overrides:
            parts.add((o["bank_ticker"], o["period"], o["kind"]))
        # Fingerprint BEFORE anything is written. Every override is re-applied on
        # every run — that is what makes the script idempotent — so most of these
        # partitions are about to be rewritten with the values they already hold.
        before = {part: _partition_digest(conn, *part) for part in sorted(parts)}

        for o, unit in zip(overrides, units_by_entry):
            print("  ", _apply_one(conn, o, unit=unit))

        # Re-validate every touched partition. Cheap and local, and it must run
        # for ALL of them, not just the changed ones: a VALIDATOR change (not a
        # data change) also has to reach D1, and the digest below is what
        # notices — bank_audit_validation and _pl_roles are inside it.
        for b, p, k in sorted(parts):
            f = _revalidate_partition(conn, b, p, k)
            print(f"  revalidate {b} {p} {k}: {f} failures")

        changed = sorted(part for part in sorted(parts)
                         if _partition_digest(conn, *part) != before[part])
        print(f"\n[ovr] {len(changed)} of {len(parts)} partitions actually changed"
              + (f": {', '.join('/'.join(c) for c in changed)}" if changed else ""))

        # Bump the timestamps ONLY for those. The narrow `--hours 1` push keys
        # off them, so this is what selects rows for D1 — and it has to re-ship
        # EVERYTHING the partition-clear below removes, or the clear wipes the
        # self-timestamped tables (capital/liquidity/stages/…) whose extracted_at
        # predates the window. The BS-family rides bank_audit_extractions;
        # validation rides validated_at (refreshed inside _revalidate_partition).
        for b, p, k in changed:
            conn.execute("UPDATE bank_audit_extractions SET extracted_at=CURRENT_TIMESTAMP "
                         "WHERE bank_ticker=? AND period=? AND kind=?", (b, p, k))
            for tbl in _SELF_TS_TABLES:
                if _has_col(conn, tbl, "extracted_at"):
                    conn.execute(f"UPDATE {tbl} SET extracted_at=CURRENT_TIMESTAMP "
                                 "WHERE bank_ticker=? AND period=? AND kind=?", (b, p, k))
        conn.commit()

    if args.dry_run or args.no_push:
        print("[ovr] local only — not pushing")
        return 0

    if not changed:
        # Nothing to send, and nothing to persist either: the only local writes
        # were re-applications of values already present, and the timestamp bumps
        # above were skipped. Uploading an identical snapshot would just cost an
        # R2 PUT. The coverage spine is rebuilt from these same rows, so it is
        # unchanged too (and push_to_d1 would hash-skip it regardless).
        print("[ovr] no partition changed — nothing to push, snapshot left as is")
        return 0

    # Replace ONLY the partitions whose contents moved, in ONE atomic push.
    # The DELETE is still required — a replace-type override that REMOVES rows
    # takes effect only if the old rows go — but it now travels in the same
    # guarded wrangler file as the INSERTs. This used to be a remote clear
    # followed by a separate push_to_d1 subprocess, so a refusal, a SQL error or
    # a cancelled runner between the two left the corrected partitions deleted
    # and unrestored: the worst possible outcome for a correction tool.
    print(f"[ovr] replacing {len(changed)} changed partition(s) in D1 "
          f"(of {len(parts)} named)")
    replace_partitions(sorted(changed), DB, AUDIT_TABLES)
    # Rebuild + push the coverage spine (bank_audit_coverage/expected/statement_types).
    # The /admin matrix reads its per-cell status from bank_audit_coverage — a rollup of
    # bank_audit_validation that's regenerated ONLY here and by the refresh-audit cron, not
    # by the table push above. Without this an override clears the validation failure but the
    # matrix keeps showing the stale error until the next cron. Runs before the snapshot so
    # the uploaded DB carries the fresh spine too.
    subprocess.run([sys.executable, str(REPO / "scripts" / "sync_audit_expected.py"),
                    "--db", str(DB), "--push"], check=True)
    from scripts.audit_d1 import push_snapshot
    push_snapshot(DB)
    print("[ovr] done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
