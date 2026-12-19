"""Push recent rows from local SQLite to Cloudflare D1.

Runs after `refresh.py` (in GitHub Actions or locally). For each table we sync,
pulls rows whose `downloaded_at` is within the last N hours (default 48) and
INSERT OR REPLACEs them into D1 via `wrangler d1 execute --remote --file=...`.

INSERT OR REPLACE is idempotent — re-running is safe; existing rows get
overwritten with identical data. Upsert alone cannot DELETE, so the audit lane's
targeted repairs use --replace-partitions: an explicit (bank|period|kind) list
whose scoped DELETEs and current rows travel in ONE guarded file, replacing the
old "clear D1, then push" two-step that stranded partitions when the second call
did not happen.

Usage:
    python scripts/push_to_d1.py --table-set bulletin  # default window 48h
    python scripts/push_to_d1.py --table-set bulletin --hours 168 # one week back

Env:
    CLOUDFLARE_API_TOKEN   (required) — wrangler picks this up automatically
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "bddk_data.db"
WEB = ROOT / "web"

sys.path.insert(0, str(ROOT))
# NB: this file no longer reads the billing cycle. `src/d1_usage.py` still
# exists and is still read by scripts/healthcheck.py, which is now the ONLY
# place cycle usage is observed — see the note above `billed_estimate`.
from src.audit_reports.schema import init_schema as _init_audit_schema  # noqa: E402
from src.earnings.schema import init_schema as _init_earnings_schema    # noqa: E402
from src.faaliyet.schema import init_schema as _init_faaliyet_schema    # noqa: E402
from src.kap.schema import init_schema as _init_kap_schema              # noqa: E402
from src.news._htmltext import fix_mojibake                            # noqa: E402
from src.news.schema import init_schema as _init_news_schema            # noqa: E402
from src.nonbank.schema import init_schema as _init_nonbank_schema      # noqa: E402
from src.products.schema import init_schema as _init_products_schema    # noqa: E402
from src.rates.schema import init_schema as _init_rates_schema          # noqa: E402
from src.tefas.schema import init_schema as _init_tefas_schema          # noqa: E402
from src.tkbb.schema import init_acquisition_schema as _init_tkbb_acq_schema  # noqa: E402
from src.tkbb.schema import init_schema as _init_tkbb_schema            # noqa: E402

# Tables whose text values get a final mojibake repair before D1 (Turkish text
# from scrapers / LLM; "Ã/Å/Ä" only ever appear there as mis-encoding).
_MOJIBAKE_TABLES = {"news_items", "regulation_briefings"}

# Tables to sync. Each entry: (table_name, has_downloaded_at)
# We only sync tables that have a `downloaded_at` column for incremental
# filtering. Reference tables (bank_types, table_definitions) rarely change
# and were loaded by the initial migration.
from src.pipeline.registry import SYNC_TABLES, TABLE_SETS as _TABLE_SETS, owner  # noqa: E402
from src.pipeline.schema import assert_remote_schema, assert_staging_schema  # noqa: E402


# Precomputed rollups with no per-row timestamp: scripts/sync_audit_expected.py
# (and scripts/build_api_catalog.py for api_series) rebuild them wholesale, so
# the push clears the D1 table and re-inserts every row (a `--hours` window
# doesn't apply). A general push includes them; a content hash makes unchanged
# rebuilds free, while --only-tables can still select one explicitly for repair.
_FULL_REBUILD = {
    "bank_audit_expected",
    "bank_audit_statement_types",
    # bank_audit_coverage is listed here but discarded at import by the
    # _COVERAGE_INCREMENTAL switch below (enabled 2026-08-06, after migration
    # 0040 was confirmed applied). Keeping the entry means flipping the switch
    # off restores the old full-rebuild behaviour without re-deriving this set.
    "bank_audit_coverage",
    "api_series",
    # Derived wholesale by scripts/analyst/detect.py from the audit corpus on
    # every run — there is no "recent row" to window on, and a signal that
    # stopped firing must disappear from D1 rather than linger. Small (455 + 1,050
    # rows today), so the content hash makes a re-run free.
    "analyst_signals",
    "analyst_basis_metadata",
    "analyst_notes",
}

# ACTIVATION SWITCH for the incremental bank_audit_coverage push.
#
# As a full-rebuild rollup, coverage re-ships all ~20,000 rows whenever anything
# changes — 161,272 estimated billed rows in the 2026Q2 refresh to restate what
# eleven partitions did. Everything needed to fix that is in place and tested:
# migration 0040 adds `derived_at`, sync_audit_expected.write_coverage() stamps
# only rows whose values moved and deletes keys the rebuild no longer produces,
# and the windowed branch below already knows the column.
#
# ENABLED 2026-08-06. Migration 0040 is applied in live D1 (verified: the
# column exists, nullable, and the ALTER rewrote no rows), which was the one
# ordering constraint. The full rebuild was also actively harmful by then: the
# PASHA run booked 122,438 rows for the audit tables and the coverage spine then
# asked for 166,041 more, breaching the 250,000 run cap of the day and stranding
# the snapshot upload. 161,728 of that was this table restating rows that had
# not changed.
#
# That cap is gone (2026-08-12) and this switch matters MORE, not less, for it:
# a restated row no longer trips anything, so not generating it is the only
# thing keeping the cost down.
_COVERAGE_INCREMENTAL = True
if _COVERAGE_INCREMENTAL:                      # the activation switch — see above
    _FULL_REBUILD.discard("bank_audit_coverage")

# Named table groups for --table-set, so a caller can say "the audit lane's
# tables" instead of hand-listing them. The audit lane pushes all of its tables
# or none: a hand-written subset in a workflow is exactly how bank_audit_fx_position
# and bank_audit_repricing stopped reaching D1 while still being extracted,
# validated and snapshotted every quarter.

# Full-rebuild tables emit `DELETE FROM t; INSERT …` for EVERY row, and D1 bills
# rows written — DELETEs included, index maintenance included (~3.6x per logical
# row measured on this database). `api_series` alone is 19,787 rows: before the
# cadence/no-op gate, rebuilding it on every daily bulletin check meant ~40k
# logical writes for a catalogue that only changes when source coverage moves.
#
# So a full-rebuild table now carries a content hash. If the local rows hash to
# what was last pushed, the rebuild is skipped entirely. State lives in the
# STAGING db (which rides the R2 snapshot, pulled at the start of every workflow
# and uploaded at the end), so it persists across runs — and a fresh or reseeded
# staging db simply has no state and pushes once, which is the safe default.
_PUSH_STATE_DDL = """
CREATE TABLE IF NOT EXISTS d1_push_state (
    table_name   TEXT PRIMARY KEY,
    content_hash TEXT NOT NULL,
    pushed_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
"""

# The same idea one level finer, for the windowed audit tables.
#
# The content hash above is all-or-nothing per table, which suits a small rollup
# and is useless for bank_audit_balance_sheet. Those tables are windowed on the
# extraction stamp, so a re-extraction re-pushes every row of every partition it
# touched — whether or not the extractor produced anything different. That is
# what makes a campaign expensive: re-running the fleet after an extractor fix
# re-ships partitions the fix did not change, and July's overage was campaigns.
#
# So each (table, bank_ticker|period|kind) carries a digest of its own rows, and
# a partition whose digest is unchanged is not emitted at all. State lives in the
# STAGING db, which rides the R2 snapshot, exactly like d1_push_state.
# `row_count` is what the partition held when we last pushed it. It exists so a
# SHRINKING or EMPTIED partition can price its own remote DELETE: the local rows
# are gone, so nothing else remembers how many rows D1 still holds. Legacy state
# written before this column falls back to a conservative estimate.
_PARTITION_STATE_DDL = """
CREATE TABLE IF NOT EXISTS d1_pushed_partitions (
    table_name TEXT NOT NULL,
    part_key   TEXT NOT NULL,
    digest     TEXT NOT NULL,
    row_count  INTEGER,
    PRIMARY KEY (table_name, part_key)
);
"""

# Columns recording WHEN a row was written rather than WHAT it says. Excluded
# from the partition digest for the same reason apply_overrides excludes them
# (_STAMP_COLUMNS there): a re-extraction bumps them on purpose, so including
# them would make every partition look changed and defeat the whole check.
_ROW_STAMP_COLUMNS = {"extracted_at", "validated_at", "derived_at", "downloaded_at"}

_PART_KEY = ("bank_ticker", "period", "kind")

# Tables the partition skip must NOT apply to.
#
# `bank_audit_extractions` is the extraction LOG: its job is to record that an
# extraction ran, and `extracted_at` is the fact it exists to carry. That column
# is excluded from every digest (it is what a re-extraction bumps on purpose), so
# skipping this table would leave D1's log frozen at the previous run while the
# rows it describes had genuinely been re-extracted — the audit trail quietly
# disagreeing with the audit. It is 1,050 rows; pushing it always is cheap and
# correct. `/admin` reads MAX(extracted_at) from it for the audit panel's age.
# bank_audit_coverage is here for a different reason than the extraction log,
# and it is structural rather than a preference: sync_audit_expected stamps
# `derived_at` on the CELLS whose values moved, not on every cell of a touched
# partition. Partition mode would DELETE the whole (bank, period, kind) and
# re-INSERT only the stamped cells — erasing every unchanged sibling in that
# partition. Its removals travel through the d1_pending_deletes outbox as
# full-primary-key statements instead. Nothing passes --skip-unchanged-partitions
# for this table today; this makes it impossible to start.
_NO_PARTITION_SKIP = {"bank_audit_extractions", "bank_audit_coverage"}


# Columns that record WHEN a rebuild ran, not WHAT it produced. They must be
# excluded from the content hash or the skip can never fire: build_api_catalog
# does `DELETE FROM api_series` then re-INSERTs without naming `built_at`, so it
# takes DEFAULT CURRENT_TIMESTAMP and all 19,787 rows differ on every run even
# when the catalogue is identical. Excluding it is also the correct semantics —
# a moved build stamp is not a reason to rewrite a table in D1.
#
# `fired_at` is here for exactly the same reason and it is the easiest to miss:
# detect.py's INSERT OR REPLACE omits the column, so every re-run takes DEFAULT
# CURRENT_TIMESTAMP on every signal even when the detector found precisely what
# it found yesterday. Left in the hash, the analyst tables would rebuild daily
# forever — the EVDS bug in miniature. Excluding it also gives D1's `fired_at`
# the better meaning: when this signal FIRST fired, not when the detector last ran.
_BUILD_STAMP_COLUMNS = {"built_at", "downloaded_at", "generated_at", "synced_at",
                        "fired_at"}


def content_hash(conn: sqlite3.Connection, table: str) -> str:
    """Order-independent digest of a table's meaningful contents.

    Sorted so two databases holding the same rows agree regardless of insert
    order — these rows are generated wholesale by a rebuild script and their
    physical order carries no meaning.
    """
    cols = [c[1] for c in conn.execute(f"PRAGMA table_info({table})")
            if c[1] not in _BUILD_STAMP_COLUMNS]
    if not cols:                      # a table of nothing but stamps: never skip
        return ""
    h = hashlib.sha256()
    h.update((",".join(cols) + "\n").encode())
    for row in sorted(conn.execute(f"SELECT {','.join(cols)} FROM {table}")):
        h.update(repr(row).encode())
        h.update(b"\n")
    return h.hexdigest()


def stored_hash(conn: sqlite3.Connection, table: str) -> str | None:
    conn.executescript(_PUSH_STATE_DDL)
    row = conn.execute(
        "SELECT content_hash FROM d1_push_state WHERE table_name = ?", (table,)
    ).fetchone()
    return row[0] if row else None


def record_hash(conn: sqlite3.Connection, table: str, digest: str) -> None:
    """Called only AFTER wrangler reports success — a failed push must not be
    remembered as done, or the table silently never syncs again."""
    conn.executescript(_PUSH_STATE_DDL)
    conn.execute(
        "INSERT OR REPLACE INTO d1_push_state(table_name, content_hash, pushed_at) "
        "VALUES (?, ?, CURRENT_TIMESTAMP)", (table, digest))
    conn.commit()

# Exit codes with MEANINGS, so a caller can tell "retrying cannot help" from
# "the network hiccuped". audit_d1's helpers retry every nonzero child exit, and
# a deterministic refusal retried is a refusal defeated: the first attempt used
# to create the missing table and refuse, the second saw it as pre-existing and
# proceeded to a DELETE-only replacement against live D1.
EXIT_OK = 0
EXIT_VALIDATION = 2     # bad scope, unknown table, unprovable outbox — terminal
# 3 was EXIT_BUDGET, retired 2026-08-12 with the cost guard. Left UNUSED rather
# than recycled: a workflow or wrapper still branching on "exit 3 means refused"
# would otherwise read some new meaning into an old number.
EXIT_PUSH_FAILED = 4    # wrangler/transport — the only genuinely retryable one

# --- no cost guard lives here any more -------------------------------------
#
# Removed 2026-08-12 at the owner's direction. What used to be here: a per-push
# ceiling on estimated billed rows (--max-billed-rows, default 2.5M), a second
# cap that tightened when the billing cycle's 50M allowance was spent
# (EXHAUSTED_CYCLE_CAP), and a run ledger that made both cumulative across the
# several pushes in one workflow run. A push over the line exited 3 and wrote
# nothing.
#
# NOTHING REFUSES A PUSH ON COST NOW. The pricing below still runs and still
# prints, because a cost nobody sees is a cost nobody manages — that half was
# never the problem. But the number is advisory: this script will write whatever
# it is pointed at, including the shapes that put July 2026 18.1M rows over the
# allowance (three campaign days at 12.4M, 15.1M and 9.4M).
#
# What still stands between a mistake and the invoice, all of it upstream of
# here and none of it a stop:
#   * the content-hash skip below — a table whose rows are byte-identical to the
#     last push is not re-sent at all. This is now the main defence, which is why
#     its tests are the ones that survived the guard's removal.
#   * per-partition digests (--skip-unchanged-partitions) on the audit lane.
#   * upsert_validation / upsert_pl_roles / build_stages comparing before
#     stamping, so an unchanged row never enters the push window to begin with.
#   * scripts/healthcheck.py, which still reads rows-written for the cycle and
#     is now the ONLY thing watching the allowance. It reports; it cannot stop
#     anything. If cost is to be caught, it is caught there, after the fact.

# D1 rejects any SQL statement over 100,000 bytes with SQLITE_TOOBIG. We build
# multi-row INSERTs, so the batcher flushes on BYTES as well as on row count and
# keeps a margin: a statement is measured before D1 sees it, but the margin
# covers the difference between our accounting and the server's.
D1_MAX_SQL_BYTES = 100_000
_SAFE_STMT_BYTES = 90_000

BATCH_SIZE = 100  # rows per INSERT statement (default for skinny tables)
# news_items can carry multi-KB body_text per row — batch much smaller so a
# single INSERT statement stays under D1's SQLITE_TOOBIG limit (~1 MB).
BATCH_SIZE_PER_TABLE = {
    "news_items": 10,
    "regulation_briefings": 1,  # categories_json + raw_response are large per row
    "bank_audit_opinion": 20,  # basis_text is a multi-KB paragraph per modified row
    # A prose row IS a paragraph — ~350 rows/filing averaging 400 chars, and the
    # long ones run past 2 KB. Same SQLITE_TOOBIG reasoning as news_items.
    "bank_audit_prose": 20,
    # One row is a WHOLE earnings call: median 30k chars, max 67,710 measured
    # over the 144-call corpus. D1's maximum SQL statement is 100,000 bytes, so
    # anything above a batch of one risks SQLITE_TOOBIG — and at the default 100
    # it is certain, which is how the first push of this lane failed. One row per
    # statement still leaves ~30% headroom on the largest call for quote-doubling
    # and the newline sentinel.
    "bank_call_transcripts": 1,
}

# Stand-in for newline chars in generated SQL literals (see fetch_recent).
# Must be a string that never occurs in real source text.
_NL_SENTINEL = "__D1_NL__"


def has_partition_key(conn: sqlite3.Connection, table: str) -> bool:
    cols = {c[1] for c in conn.execute(f"PRAGMA table_info({table})")}
    return set(_PART_KEY) <= cols


def natural_key_columns(conn: sqlite3.Connection, table: str) -> list[tuple[str, ...]]:
    """Unique/primary constraints on `table` that are NOT the `id` surrogate.

    `push_to_d1` emits `INSERT OR REPLACE`, whose conflict target is EVERY unique
    constraint SQLite finds. A local SQLite `id` is an AUTOINCREMENT surrogate
    assigned independently of D1's, so leaving it in the column list makes the
    rowid alias the conflict target: a scoped/historical backfill that inserts
    rows locally (ids 27301…, while D1 already holds id 27300 for a DIFFERENT
    natural key) silently replaces an unrelated remote row. See issue #105.
    """
    info = list(conn.execute(f"PRAGMA table_info({table})"))
    pk = tuple(c[1] for c in info if c[5])
    keys: list[tuple[str, ...]] = []
    if pk and pk != ("id",):
        keys.append(pk)
    for idx in conn.execute(f"PRAGMA index_list({table})"):
        if not idx[2]:                      # not a unique constraint
            continue
        cols = tuple(r[2] for r in conn.execute(f"PRAGMA index_info({idx[1]})"))
        if cols and cols != ("id",):
            keys.append(cols)
    return keys


def emit_columns(conn: sqlite3.Connection, table: str) -> list[str]:
    """Columns to send, dropping the surrogate `id` when a natural key exists.

    Dropping it hands conflict resolution to the natural UNIQUE, which is stable
    across staging databases while the local AUTOINCREMENT sequence is not.

    A table whose ONLY key is `id` (no natural key to conflict on) keeps it:
    there is nothing else for `INSERT OR REPLACE` to key on, and dropping it
    would append a duplicate of the same logical row on every overlapping
    window. That residual is real — `other_data` is such a table today — and the
    remedy is a natural key on the table, not a guess here.
    """
    cols = [c[1] for c in conn.execute(f"PRAGMA table_info({table})")]
    if "id" in cols and natural_key_columns(conn, table):
        cols = [c for c in cols if c != "id"]
    return cols


def partition_digests(conn: sqlite3.Connection, table: str,
                      where: str) -> dict[str, str]:
    """{`bank|period|kind`: digest} over the rows this push would send.

    One streaming pass that builds only hashes — no row text — so memory is a few
    dozen bytes per partition regardless of how many rows are in the window.
    """
    cols = [c[1] for c in conn.execute(f"PRAGMA table_info({table})")
            if c[1] not in _ROW_STAMP_COLUMNS]
    key = ", ".join(_PART_KEY)
    out: dict[str, hashlib._Hash] = {}
    # ORDER BY the key so a partition's rows arrive together; the digest is order
    # sensitive within a partition, which is fine — these rows are written by one
    # extractor pass and re-read in the same order.
    for row in conn.execute(
        f"SELECT {key}, {', '.join(cols)} FROM {table} {where} ORDER BY {key}"
    ):
        part = "|".join("" if v is None else str(v) for v in row[:3])
        h = out.get(part)
        if h is None:
            h = out[part] = hashlib.sha256()
            h.update((",".join(cols) + "\n").encode())
        h.update(repr(row[3:]).encode())
        h.update(b"\n")
    return {k: v.hexdigest() for k, v in out.items()}


def partition_deletes(table: str, parts: list[str]) -> list[str]:
    """Scoped DELETEs for `parts`, chunked to stay under D1's statement limit.

    One statement per push would be simpler and is fine today — 1,050 partitions
    is 38 KB against a 100,000-byte ceiling. But the fleet gains 76 partitions
    every quarter (38 banks x 2 bases), so a single statement crosses the limit
    in a few years and would fail exactly the way the transcripts push did:
    remotely, with a bare SQLITE_TOOBIG. Chunking now costs nothing.
    """
    key = ", ".join(_PART_KEY)
    head = f"DELETE FROM {table} WHERE ({key}) IN (VALUES "
    out: list[str] = []
    batch: list[str] = []
    size = len(head.encode("utf-8"))
    for p in parts:
        tup = "(" + ",".join("'" + f.replace("'", "''") + "'"
                             for f in p.split("|")) + ")"
        b = len(tup.encode("utf-8")) + 2
        if batch and size + b > _SAFE_STMT_BYTES:
            out.append(head + ", ".join(batch) + ");")
            batch, size = [], len(head.encode("utf-8"))
        batch.append(tup)
        size += b
    if batch:
        out.append(head + ", ".join(batch) + ");")
    return out


def _ensure_partition_state(conn: sqlite3.Connection) -> None:
    conn.executescript(_PARTITION_STATE_DDL)
    # State written before row_count existed: add it rather than rebuild, so a
    # staging DB carrying digests keeps them (rebuilding would re-push everything).
    cols = {c[1] for c in conn.execute("PRAGMA table_info(d1_pushed_partitions)")}
    if "row_count" not in cols:
        conn.execute("ALTER TABLE d1_pushed_partitions ADD COLUMN row_count INTEGER")
        conn.commit()


def stored_partition_digests(conn: sqlite3.Connection, table: str) -> dict[str, str]:
    _ensure_partition_state(conn)
    return {
        r[0]: r[1] for r in conn.execute(
            "SELECT part_key, digest FROM d1_pushed_partitions WHERE table_name = ?",
            (table,))
    }


def stored_partition_rows(conn: sqlite3.Connection, table: str) -> dict[str, int]:
    """{partition: rows D1 holds for it}. Missing/legacy entries are absent, and
    callers must fall back conservatively rather than treat them as zero."""
    _ensure_partition_state(conn)
    return {
        r[0]: r[1] for r in conn.execute(
            "SELECT part_key, row_count FROM d1_pushed_partitions "
            "WHERE table_name = ? AND row_count IS NOT NULL", (table,))
    }


def record_partition_digests(conn: sqlite3.Connection, table: str,
                             digests: dict[str, str],
                             rows: dict[str, int] | None = None,
                             dropped: list[str] | None = None) -> None:
    """Called only AFTER wrangler reports success — a remembered-but-failed push
    would skip those partitions forever, which is the silent-wrong failure this
    whole mechanism has to avoid being.

    `dropped` are partitions the push DELETED and did not re-insert (they now hold
    no rows locally). Their state is removed, not rewritten: keeping a digest for
    a partition that no longer exists would resurrect it as "unchanged" forever.
    """
    _ensure_partition_state(conn)
    rows = rows or {}
    conn.executemany(
        "INSERT OR REPLACE INTO d1_pushed_partitions"
        "(table_name, part_key, digest, row_count) VALUES (?, ?, ?, ?)",
        [(table, k, d, rows.get(k)) for k, d in digests.items()])
    if dropped:
        conn.executemany(
            "DELETE FROM d1_pushed_partitions WHERE table_name = ? AND part_key = ?",
            [(table, k) for k in dropped])
    conn.commit()


# A queued outbox statement is only safe to price as one row if it can be PROVEN
# to touch at most one. `WHERE` alone proves nothing: `DELETE FROM t WHERE 1=1`
# has a WHERE and empties the table, and it was accepted and priced at 3.
_OUTBOX_DELETE_RX = re.compile(
    r"^\s*DELETE\s+FROM\s+([A-Za-z_][A-Za-z0-9_]*)\s+WHERE\s+(.+?)\s*;?\s*$",
    re.I | re.S)
_EQ_TERM_RX = re.compile(
    r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*('(?:[^']|'')*'|-?\d+(?:\.\d+)?)\s*$")


def outbox_delete_rows(conn: sqlite3.Connection, stmt: str) -> tuple[str, int] | None:
    """(table, 1) if `stmt` provably deletes at most one row, else None.

    The consumer must fail closed rather than trust producers. Today's three
    (`news.bank_tagger`, `tefas.loader`, `update_kap_ownership`) each emit one
    full-primary-key DELETE per statement, but nothing enforced that, and an
    unbounded statement would blow the budget while the guard priced it as one
    row. Proof requires: exactly one DELETE, a table that exists, and every
    primary-key column pinned by `col = <literal>` with nothing but AND between
    them — no OR, no ranges, no unparsed syntax.
    """
    body = stmt.strip()
    if body.count(";") > (1 if body.endswith(";") else 0):
        return None                                   # more than one statement
    m = _OUTBOX_DELETE_RX.match(body)
    if not m:
        return None
    table, where = m.group(1), m.group(2)
    if re.search(r"\bOR\b|\bIN\b|\bLIKE\b|\bNOT\b|--|/\*|\(|\)|<|>|!", where, re.I):
        return None
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
                        (table,)).fetchone():
        return None
    pinned = set()
    for term in re.split(r"\bAND\b", where, flags=re.I):
        t = _EQ_TERM_RX.match(term)
        if not t:
            return None
        pinned.add(t.group(1))
    pk = {c[1] for c in conn.execute(f"PRAGMA table_info({table})") if c[5]}
    if not pk or not pk <= pinned:
        return None                                   # partial key: many rows
    return table, 1


def remote_partition_rows(table: str, parts: list[str]) -> dict[str, int] | None:
    """Ask D1 how many rows it holds for each partition, or None if it cannot say.

    Needed only when a partition must be DELETED remotely and nothing local can
    say how big it is — an emptied partition whose stored state predates
    `row_count`. Guessing there is not acceptable: the guard would price a
    100-row delete as one row. Rows READ are a thousandth the price of rows
    written, so asking is always cheaper than being wrong about writing.

    Returns None on any failure; the caller must refuse rather than assume.
    """
    if not parts:
        return {}
    keys = ", ".join(
        "(" + ",".join("'" + f.replace("'", "''") + "'" for f in p.split("|")) + ")"
        for p in parts)
    sql = (f"SELECT bank_ticker || '|' || period || '|' || kind AS p, "
           f"COUNT(*) AS n FROM {table} "
           f"WHERE ({', '.join(_PART_KEY)}) IN (VALUES {keys}) GROUP BY p")
    cmd = ["npx", "--yes", "wrangler", "d1", "execute", "bddk-data", "--remote",
           "--json", "--command", sql]
    try:
        res = subprocess.run(cmd, cwd=str(WEB), shell=os.name == "nt",
                             capture_output=True, text=True, timeout=120)
        if res.returncode != 0:
            return None
        m = re.search(r"\[\s*\{.*\}\s*\]", res.stdout, re.S)
        payload = json.loads(m.group(0))[0]
        # wrangler exits 0 while reporting a failed query, and an empty `results`
        # then reads as "every partition holds nothing" — which underprices the
        # DELETE to zero. Demand a structurally valid SUCCESS, or say None.
        if payload.get("success") is not True:
            return None
        rows = payload["results"]
        if not isinstance(rows, list):
            return None
        counts: dict[str, int] = {}
        for r in rows:
            key, n = r["p"], r["n"]
            if not isinstance(key, str) or not isinstance(n, int) or n < 0:
                return None
            counts[key] = n
    except Exception:
        return None
    # A partition absent from a SUCCESSFUL response holds nothing — that is an
    # answer, unlike an absent response.
    return {p: counts.get(p, 0) for p in parts}


def invalidate_partition_state(conn: sqlite3.Connection, table: str,
                               parts: list[str]) -> None:
    """Forget what we recorded for these partitions.

    Called only AFTER a successful push that touched them WITHOUT owning them —
    a plain upsert-only window. The recorded digest and row_count described the
    partition as it was at the last owning push; once other rows land the count
    no longer describes D1, and a later replacement would price its remote DELETE
    against a stale number. Forgetting is the safe direction: the next
    replacement then has no stored count, so it probes D1 or refuses.
    """
    if not parts:
        return
    _ensure_partition_state(conn)
    conn.executemany(
        "DELETE FROM d1_pushed_partitions WHERE table_name = ? AND part_key = ?",
        [(table, k) for k in parts])
    conn.commit()


def touched_partitions(conn: sqlite3.Connection, hours: int) -> set[str] | None:
    """Partitions re-extracted inside the window, from the lane's own log.

    This is the ONLY reliable way to see a partition that now holds ZERO rows:
    it has nothing left in its own table to be found by, so a comparison against
    rows currently present can never notice it. Scoping to the log's window is
    what keeps that safe — comparing every stored key against a windowed view of
    the table would delete historical partitions that are simply out of window.

    None when the log is absent (a non-audit staging DB): the caller then skips
    emptied-partition detection entirely rather than guessing.
    """
    if not conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='bank_audit_extractions'"
    ).fetchone():
        return None
    return {
        "|".join("" if v is None else str(v) for v in r)
        for r in conn.execute(
            "SELECT bank_ticker, period, kind FROM bank_audit_extractions "
            f"WHERE extracted_at >= datetime('now', '-{hours} hours')")
    }


def index_count(conn: sqlite3.Connection, table: str) -> int:
    """Number of indexes SQLite maintains for `table` (0 if it is unknown here)."""
    try:
        return len(list(conn.execute(f"PRAGMA index_list({table})")))
    except sqlite3.Error:
        return 0


def billed_estimate(conn: sqlite3.Connection, table: str, rows: int,
                    full_rebuild: bool) -> int:
    """Estimate the rows D1 will BILL for writing `rows` logical rows.

    Billed rows are not logical rows. D1 counts index maintenance, and a
    full-rebuild table pays twice: once for the DELETE of what is there, once
    for the INSERT. Estimated structurally from the staging DB's own indexes,
    which is why it is an estimate and not an invoice — the D1 schema comes from
    `web/migrations/`, not from this file, so the two can differ. The measured
    whole-push multiplier on this database is ~3.6x (OPERATIONS.md, D1 write
    budget) and this lands in that range for the usual table mix.

    Used ONLY to decide whether a human authorised this much writing. Never
    reported as actual spend — read that from the Cloudflare analytics query.
    """
    per_row = 1 + index_count(conn, table)
    return rows * per_row * (2 if full_rebuild else 1)


def fetch_recent(conn: sqlite3.Connection, table: str, hours: int,
                 skip_unchanged: bool = True,
                 counts: dict[str, int] | None = None,
                 digests: dict[str, dict[str, str]] | None = None,
                 skip_partitions: bool = False,
                 resend: bool = False,
                 rowcounts: dict[str, dict[str, int]] | None = None,
                 dropped: dict[str, list[str]] | None = None,
                     replace: set[str] | None = None,
                 remote_rows: Callable[[str, list[str]], dict[str, int] | None]
                 | None = None,
                 stale: dict[str, list[str]] | None = None) -> list[str]:
    """Return SQL statements (INSERT OR REPLACE) for rows updated in last `hours`.

    Conflict resolution is the table's natural UNIQUE key, never the local
    AUTOINCREMENT `id` — `emit_columns` drops that surrogate when a natural key
    exists, so a colliding local id cannot replace an unrelated remote row
    (issue #105).

    Tables with a `downloaded_at` column are filtered by it.
    bank_audit_* tables don't have one — they're filtered by extracted_at
    in bank_audit_extractions (the parent log table).

    `counts`, when given, is populated with {table: estimated billed rows} so the
    caller can price the push before running it. `digests`, when given, collects
    {table: {partition: digest}} for the partitions actually emitted, so main()
    can record them AFTER wrangler succeeds. Both are optional because this
    signature is load-bearing for tests that call it with three arguments.
    """
    # A table absent from THIS staging DB is not an error. The two DBs hold
    # disjoint sets (see docs/OPERATIONS.md §Two staging DBs), and `api_series`
    # is built by build_api_catalog.py in the refresh lane only. Before this
    # guard, its absence raised OperationalError and took the whole push down:
    # that is what failed the regulation briefing on 2026-07-19. Noisy, not
    # silent — an unexpectedly missing table should still be visible in the log.
    if not conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name = ?", (table,)
    ).fetchone():
        print(f"  [skip] {table}: not present in this staging DB", flush=True)
        return [f"-- {table}: not present locally — skip"]

    # NOT `SELECT *`/PRAGMA directly: a local AUTOINCREMENT `id` must not travel
    # when a natural key can carry the upsert instead (issue #105).
    cols = emit_columns(conn, table)
    col_list = ",".join(cols)

    # Full-rebuild rollups: push every row, prefixed by a DELETE so D1 can't keep
    # rows for partitions that are no longer expected (idempotent re-sync).
    full_rebuild = table in _FULL_REBUILD
    if full_rebuild:
        where = ""
        # Cheapest possible push: none at all. Hash the local rows against what
        # was last pushed and bail if nothing moved. Costs one local table scan
        # and saves a DELETE + INSERT of every row (api_series: 19,787 rows a
        # DAY on the bulletin cron; bank_audit_coverage: 18,936 on every audit
        # run) — D1 bills all of it, DELETEs and index writes included.
        if skip_unchanged:
            digest = content_hash(conn, table)
            # `digest` is falsy only for a table with nothing but build stamps —
            # there is no content to compare, so never skip on it.
            if digest and digest == stored_hash(conn, table):
                print(f"  [skip] {table}: unchanged since last push "
                      f"({digest[:12]}…)", flush=True)
                return [f"-- {table}: full rebuild skipped — content unchanged"]
    elif "downloaded_at" in cols:
        where = f"WHERE downloaded_at >= datetime('now', '-{hours} hours')"
    elif table in ("news_items", "news_item_banks", "news_item_translations", "regulation_rule_reads",
                   "bank_earnings",
                   "bank_call_transcripts", "regulation_briefings"):
        where = f"WHERE fetched_at >= datetime('now', '-{hours} hours')"
    elif table in ("bank_audit_extractions", "bank_audit_capture_manifest"):
        where = f"WHERE extracted_at >= datetime('now', '-{hours} hours')"
    elif table == "bank_audit_document_manifest":
        # Stamped only when a count or hash actually moved (document_store
        # compares before writing), so the window ships genuinely re-captured
        # filings and nothing else.
        where = f"WHERE captured_at >= datetime('now', '-{hours} hours')"
    elif table == "bank_audit_validation":
        where = f"WHERE validated_at >= datetime('now', '-{hours} hours')"
    elif table in ("bank_audit_pl_roles", "bank_audit_coverage", "bank_audit_note_summary"):
        # Derived alongside validation (revalidate_audit_db / apply_overrides
        # rebuild both for a partition together), so it windows on its own stamp.
        #
        # bank_audit_coverage joined them in migration 0040. It used to be a
        # full-rebuild rollup, which meant any change at all re-shipped all
        # ~20,000 rows — 161,272 estimated billed in the 2026Q2 refresh for
        # eleven changed partitions. sync_audit_expected now stamps only the
        # rows whose values moved and deletes the keys it no longer produces,
        # so the ordinary partition machinery is enough. A NULL stamp (written
        # before 0040) is out of window on purpose: those rows are already in D1.
        where = f"WHERE derived_at >= datetime('now', '-{hours} hours')"
    elif table in (
        "bank_audit_credit_quality",
        "bank_audit_profile",
        "bank_audit_opinion",
        "bank_audit_free_provision",
        "bank_audit_prose",
        "bank_audit_loans_by_sector",
        "bank_audit_loans_currency",
        "bank_audit_risk_profile",
        "bank_audit_npl_movement",
        "bank_audit_stages",
        "bank_audit_capital",
        "bank_audit_liquidity",
        "bank_audit_fx_position",
        "bank_audit_repricing",
        "faaliyet_franchise",
        "faaliyet_extractions",
    ):
        # These tables have their own extracted_at column (the
        # corresponding extractor writes here without touching
        # bank_audit_extractions). Filter on the local timestamp directly.
        where = f"WHERE extracted_at >= datetime('now', '-{hours} hours')"
    elif table in ("bank_audit_balance_sheet", "bank_audit_profit_loss",
                   "bank_audit_oci", "bank_audit_cash_flow", "bank_audit_equity_change"):
        # Pull rows whose (bank_ticker, period, kind) was extracted recently
        where = (
            "WHERE (bank_ticker, period, kind) IN ("
            f"  SELECT bank_ticker, period, kind FROM bank_audit_extractions "
            f"  WHERE extracted_at >= datetime('now', '-{hours} hours'))"
        )
    else:
        return [f"-- {table}: no time column, skipped"]

    n = conn.execute(f"SELECT COUNT(*) FROM {table} {where}").fetchone()[0]
    # `_NO_PARTITION_SKIP` suppresses the digest SKIP, never explicit selection:
    # a caller naming AKBNK must not have GARAN's extraction-log row swept in by
    # the time window, nor that table left without a scoped DELETE.
    exempt_from_skip = table in _NO_PARTITION_SKIP and replace is None
    partition_mode = ((skip_partitions or replace is not None)
                      and not full_rebuild and digests is not None
                      and not exempt_from_skip
                      and has_partition_key(conn, table))
    if replace is not None and partition_mode:
        # Explicit selection replaces the time window outright: the caller says
        # which partitions it owns, so a row whose stamp falls outside the window
        # is still part of the partition being replaced.
        keys = ", ".join(
            "(" + ",".join("'" + f.replace("'", "''") + "'" for f in p.split("|")) + ")"
            for p in sorted(replace))
        where = f"WHERE ({', '.join(_PART_KEY)}) IN (VALUES {keys})"
        n = conn.execute(f"SELECT COUNT(*) FROM {table} {where}").fetchone()[0]
    # A partition emptied by re-extraction has NO rows left, so `n` can be 0 while
    # D1 still holds everything it used to. Returning here would strand it, which
    # is exactly what happened before: the log even printed "none changed".
    if n == 0 and not partition_mode:
        # Never emit a bare DELETE for a full-rebuild table when the LOCAL copy is
        # empty — that WIPES D1. The daily crons push from data/bddk_data.db, where
        # the bank_audit_* spine tables (coverage/expected/statement_types) exist
        # but are empty (only the audit pipeline's bank_audit.db populates them via
        # sync_audit_expected). Without this guard a daily news/EVDS push DELETEs
        # the whole coverage matrix and inserts nothing.
        return [f"-- {table}: 0 local rows — skip"
                + (" (full-rebuild: refusing to wipe D1)" if full_rebuild
                   else f" in last {hours}h")]

    # Drop partitions whose rows are byte-identical to what we last pushed. This
    # is what makes a re-extraction campaign cost what it actually changed rather
    # than what it touched: the window says "this partition was re-extracted",
    # the digest says whether the re-extraction produced anything different.
    part_delete: list[str] | None = None
    del_rows = 0
    if (not partition_mode and not full_rebuild and stale is not None
            and has_partition_key(conn, table)):
        # A plain windowed push is upsert-only: it does NOT own these partitions,
        # so any recorded digest/row_count for them stops being trustworthy the
        # moment it lands. Left alone, a later replacement believes the old count
        # and underprices its remote DELETE (reproduced: 15 billed against a
        # correct 18, and the gap scales with real partitions). Report them;
        # main() clears the state only after wrangler succeeds.
        touched_now = {
            "|".join("" if v is None else str(v) for v in r)
            for r in conn.execute(
                f"SELECT DISTINCT {', '.join(_PART_KEY)} FROM {table} {where}")
        }
        if touched_now:
            stale[table] = sorted(touched_now)
    if partition_mode:
        if replace is None:
            # A timestamp selects PARTITIONS to inspect, not the rows that may
            # survive a partition replacement. Idempotent derived-table writers
            # can update one current row while preserving an older prior row.
            # Hashing/inserting only that window would DELETE both and restore
            # just the current row. Always compare and ship the complete local
            # partition once any of its rows enters the window.
            key_columns = ", ".join(_PART_KEY)
            where = (f"WHERE ({key_columns}) IN "
                     f"(SELECT {key_columns} FROM {table} {where})")
        current = partition_digests(conn, table, where)
        stored = stored_partition_digests(conn, table)
        stored_rows = stored_partition_rows(conn, table)
        # A partition we have never pushed has no stored digest and is therefore
        # always sent — the safe default when the state is missing or reseeded.
        changed = {k: v for k, v in current.items()
                   if resend or replace is not None or stored.get(k) != v}
        # Digest equality is the ONLY licence to treat the local row count as the
        # remote one. A 100-row partition shrunk to 1 has a DIFFERENT digest, so
        # its single local row says nothing about what D1 still holds.
        digest_matched = {k for k, v in current.items() if stored.get(k) == v}

        if replace is not None:
            # EXPLICIT REPLACEMENT. The caller named the partitions, so selection
            # does not go through the window or the extraction log at all — a
            # partition is replaced because it was asked for, including one that
            # now holds zero rows locally and one the log has never heard of.
            emptied = sorted(p for p in replace if p not in current)
        else:
            # Only actual absence from the WHOLE local table proves emptiness.
            # Another lane can bump the filing's extraction log while this
            # table keeps valid, older-stamped rows. Absence from ``current``
            # merely means no row entered this table's timestamp window; treating
            # it as deletion erased intact capital/stages/P&L roles in D1.
            touched = touched_partitions(conn, hours)
            present = {
                "|".join("" if v is None else str(v) for v in row)
                for row in conn.execute(
                    f"SELECT DISTINCT {', '.join(_PART_KEY)} FROM {table}")
            }
            emptied = sorted(
                k for k in stored
                if k not in present and k in touched
            ) if touched is not None else []

        if not changed and not emptied:
            print(f"  [skip] {table}: {len(current)} partition(s) in window, "
                  f"none changed", flush=True)
            return [f"-- {table}: {len(current)} partitions in window, "
                    f"none changed — nothing to push"]

        # Every partition the push is about to replace or remove. Deleting only
        # the changed ones would leave an emptied partition's rows in D1 forever.
        to_delete = sorted(set(changed) | set(emptied))
        if len(changed) < len(current) or emptied:
            print(f"  [part] {table}: {len(changed)}/{len(current)} changed"
                  + (f", {len(emptied)} emptied" if emptied else ""), flush=True)
        if changed:
            keys = ", ".join(
                "(" + ",".join("'" + p.replace("'", "''") + "'"
                               for p in k.split("|")) + ")"
                for k in sorted(changed))
            where += f" AND ({', '.join(_PART_KEY)}) IN (VALUES {keys})"
        else:
            where += " AND 1 = 0"          # delete-only push: insert nothing
        n = conn.execute(f"SELECT COUNT(*) FROM {table} {where}").fetchone()[0]

        # DELETE the affected partitions in the SAME statement file as their
        # INSERTs. Without this the push only ever upserts, so a row the
        # re-extraction REMOVED survives in D1 — and then its partition's digest
        # is recorded as synced, so every later push skips a partition that has
        # silently diverged. Emitting the delete here also means the push is
        # self-contained: wrangler runs the file as one unit and rolls the whole
        # thing back on failure, so a partition is never left cleared-but-empty.
        part_delete = partition_deletes(table, to_delete)
        # What D1 will actually delete — the rows it HOLDS, not the rows we hold.
        # A shrinking or emptied partition has fewer (or none) locally, so pricing
        # off the local count understates the bill.
        #
        # Three sources, in order of trust:
        #   1. the recorded row_count from the last push;
        #   2. the LOCAL count, when the partition still has rows AND its digest
        #      matched — digest equality means local and remote agree, so the
        #      local count is the remote count. This backfills legacy state
        #      without a network call;
        #   3. D1 itself, for a partition being deleted whose size nothing local
        #      knows — an emptied partition recorded before row_count existed.
        # There is deliberately no fourth. Assuming a number here is how a 100-row
        # delete gets priced as one row, and the guard then waves through the very
        # push it exists to stop.
        # Probing is part of PRICING and nothing else. When no estimate was
        # requested there is nothing to price, so no remote call is made — that
        # is what keeps the unit suite offline. `remote_rows` is injected rather
        # than reached for directly, so a test cannot launch npx by omission.
        if counts is not None:
            local_rows = {
                k: conn.execute(
                    f"SELECT COUNT(*) FROM {table} WHERE "
                    + " AND ".join(f"{c} = ?" for c in _PART_KEY), k.split("|")
                ).fetchone()[0] for k in to_delete
            }
            unknown = [k for k in to_delete
                       if k not in stored_rows and k not in digest_matched]
            if unknown:
                probed = remote_rows(table, unknown) if remote_rows else None
                if probed is None:
                    raise RuntimeError(
                        f"{table}: cannot price the DELETE of {len(unknown)} "
                        f"partition(s) — no recorded row_count, no digest proving "
                        f"the local count matches D1, and no usable remote reader. "
                        f"Refusing rather than guessing; a wrong guess defeats the "
                        f"cost guard. No flag bypasses this: the number is unknown, "
                        f"not merely large. Retry when D1 is reachable, or record "
                        f"the sizes by pushing once with --resend-partitions."
                    )
                stored_rows = {**stored_rows, **probed}
            del_rows = sum(
                stored_rows[k] if k in stored_rows else local_rows.get(k, 0)
                for k in to_delete)
        digests[table] = changed
        if rowcounts is not None:
            rowcounts[table] = {
                k: conn.execute(
                    f"SELECT COUNT(*) FROM {table} WHERE "
                    + " AND ".join(f"{c} = ?" for c in _PART_KEY), k.split("|")
                ).fetchone()[0] for k in changed
            }
        if dropped is not None and emptied:
            dropped[table] = emptied

    if counts is not None:
        # Skip mode emits DELETE *and* INSERT, and D1 bills both (plus index
        # maintenance on each). Pricing only the insert side understated a
        # partition replacement by half, and an emptied partition — all delete,
        # no insert — priced at zero.
        counts[table] = billed_estimate(conn, table, n + del_rows, full_rebuild)

    if full_rebuild:
        out: list[str] = [f"-- {table}: full rebuild, {n} rows", f"DELETE FROM {table};"]
    elif part_delete:
        out = [f"-- {table}: {n} rows in {len(digests[table])} changed partition(s)",
               *part_delete]
        if not n:
            return out          # delete-only: an emptied partition, nothing to insert
    else:
        out = [f"-- {table}: {n} rows from last {hours}h"]
    batch: list[str] = []
    batch_size = BATCH_SIZE_PER_TABLE.get(table, BATCH_SIZE)
    header = f"INSERT OR REPLACE INTO {table}({col_list}) VALUES\n"
    header_bytes = len(header.encode("utf-8"))
    batch_bytes = header_bytes

    def flush() -> None:
        nonlocal batch, batch_bytes
        if batch:
            out.append(header + ",\n".join(batch) + ";")
            batch = []
            batch_bytes = header_bytes

    repair = table in _MOJIBAKE_TABLES
    rows_iter = conn.execute(f"SELECT {col_list} FROM {table} {where}")
    for r in rows_iter:
        vals = []
        for v in r:
            if v is None:
                vals.append("NULL")
                continue
            if isinstance(v, (int, float)):
                vals.append(str(v))
                continue
            s = fix_mojibake(str(v)) if repair else str(v)
            if "\n" in s or "\r" in s:
                # Don't embed raw newlines in the generated SQL: wrangler's
                # --file parser collapses consecutive blank lines, so '\n\n'
                # in a body (the blank line between a paragraph and a Markdown
                # table) would reach D1 as a single '\n' and the UI could no
                # longer tell blocks apart. Replace newlines with a sentinel
                # (keeps the literal single-line, so nothing collapses) and
                # rebuild them with ONE replace() call — char(10) concatenation
                # would instead blow past SQLite's 100-deep expression limit.
                s = s.replace("\r\n", "\n").replace("\r", "\n")
                s = s.replace("'", "''").replace("\n", _NL_SENTINEL)
                vals.append(f"replace('{s}', '{_NL_SENTINEL}', char(10))")
            else:
                vals.append("'" + s.replace("'", "''") + "'")
        row_sql = "(" + ",".join(vals) + ")"
        row_bytes = len(row_sql.encode("utf-8")) + 2   # + the ",\n" separator

        # Flush BEFORE adding a row that would carry the statement past D1's hard
        # limit. The per-table row counts above are a hint tuned by hand, and a
        # hand-tuned hint drifts: bank_call_transcripts had none, so it batched
        # at the default 100 with a MEDIAN row of 30k chars and the lane's first
        # push died on SQLITE_TOOBIG. Sizing the batch by bytes handles every
        # table, including ones not listed above — EXCEPT a single row that is
        # itself over the ceiling, which no batch size can fix and which the
        # check below rejects explicitly rather than shipping a doomed file.
        if batch and batch_bytes + row_bytes > _SAFE_STMT_BYTES:
            flush()
        # A single row can exceed the ceiling on its own, and flushing cannot
        # help — the batch is already empty. D1 caps a STATEMENT at 100,000 bytes
        # while allowing a 2 MB row, so a value in between simply cannot travel
        # in a VALUES statement. Emitting it anyway produced a doomed file that
        # failed remotely with a bare SQLITE_TOOBIG naming neither table nor row.
        # Fail here instead, pointing at the offending row.
        if not batch and header_bytes + row_bytes > D1_MAX_SQL_BYTES:
            key = ", ".join(
                f"{c}={v!r}" for c, v in zip(cols, r)
                if c in _PART_KEY or c.endswith("_id") or c == "period_date")
            raise ValueError(
                f"{table}: one row is {row_bytes:,} bytes of SQL, over D1's "
                f"{D1_MAX_SQL_BYTES:,}-byte statement limit, so it cannot be sent "
                f"in an INSERT ... VALUES at any batch size. Row: {key or r[:3]!r}. "
                f"Store the oversized value in R2 and keep a reference in D1, or "
                f"split the column."
            )
        batch.append(row_sql)
        batch_bytes += row_bytes
        if len(batch) >= batch_size:
            flush()
    flush()
    return out


def run_wrangler(sql_path: Path) -> int:
    """Execute the SQL file against the remote D1 database."""
    cmd = [
        "npx",
        "--yes",
        "wrangler",
        "d1",
        "execute",
        "bddk-data",
        "--remote",
        f"--file={sql_path}",
    ]
    print(f"$ {' '.join(cmd)}", flush=True)
    res = subprocess.run(cmd, cwd=str(WEB), shell=os.name == "nt")
    return res.returncode


def resolve_tables(only_tables: str | None, table_set: str | None) -> set[str] | None:
    """Resolve --only-tables / --table-set into an allow-list (None = every table).

    Raises ValueError on a name this script cannot sync. That check is the whole
    point: the filter used to be a silent intersection over SYNC_TABLES, so a
    misspelled — or simply forgotten — table pushed nothing and still exited 0.
    That is why nobody noticed refresh-audit.yml had dropped bank_audit_fx_position
    and bank_audit_repricing from its list: the rows were extracted and stored,
    the push reported success, and D1 never saw them.
    """
    if table_set and only_tables:
        raise ValueError("pass --table-set or --only-tables, not both")
    if table_set:
        return set(_TABLE_SETS[table_set])
    if not only_tables:
        return None
    names = {t.strip() for t in only_tables.split(",") if t.strip()}
    unknown = sorted(names - set(SYNC_TABLES))
    if unknown:
        # ASCII only: this goes to stderr, which (unlike stdout, line 28) is not
        # reconfigured to UTF-8, so a dash here mojibakes on a Windows console.
        raise ValueError(
            "--only-tables names table(s) this script cannot sync: "
            + ", ".join(unknown)
            + ". Fix the name, or add the table to SYNC_TABLES. A table that is "
              "not in SYNC_TABLES is NEVER pushed to D1."
        )
    return names


def preflight_publication(db: Path, tables: set[str], lane: str) -> None:
    from src.pipeline.snapshots import prepare_candidate
    assert_remote_schema(tables)
    assert_staging_schema(db, tables)
    prepare_candidate(db, lane)


def stamp_spine_sync(tables: set[str] | None) -> None:
    """Record a spine-sync completion in D1 (source_freshness, 'audit_spine').

    The admin panel reads this row to say WHEN the coverage spine last reached
    D1 and whether D1's lane list matches the registry — the two facts that
    keep a registered-but-never-synced lane visible instead of silently absent
    (risk_profile sat in exactly that blind spot on 2026-09-16). Stamped here
    because this script is the single choke point every spine push goes
    through: refresh-audit's --table-set push and sync_audit_expected --push
    both land here. Same direct-wrangler pattern as healthcheck's freshness
    rows; deliberately outside SYNC_TABLES (migration 0028 precedent). A
    monitoring stamp must never fail a push, so every failure is non-fatal.
    """
    if tables is not None and "bank_audit_statement_types" not in tables:
        return
    try:
        from src.audit_reports import registry as _registry
        from scripts.healthcheck import write_freshness
        n_lanes = len(_registry.REGISTRY)
        write_freshness("audit_spine", {
            "status": "ok",
            "latest_period": str(n_lanes),
            "note": f"{n_lanes} registry lanes · spine tables shipped",
        })
    except Exception as exc:  # noqa: BLE001
        print(f"spine-sync stamp skipped: {exc}", file=sys.stderr)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--lane", choices=["bulletin", "audit", "analyst", "notes"])
    parser.add_argument("--hours", type=int, default=48,
                        help="Sync rows updated in the last N hours (default 48)")
    parser.add_argument("--dry-run", action="store_true",
                        help="Generate SQL file but don't execute it")
    parser.add_argument("--force-rebuild", action="store_true",
                        help="Push full-rebuild tables (bank_audit_coverage, "
                             "api_series, …) even when their content hash says "
                             "nothing changed. Use after editing D1 directly, or "
                             "to repair drift between the staging DB and D1 — "
                             "the skip trusts that the last successful push "
                             "landed.")
    parser.add_argument("--only-tables", type=str, default=None,
                        help="Comma-separated table allow-list. "
                             "E.g. --only-tables=bank_audit_balance_sheet,bank_audit_extractions "
                             "to push just BS data when other tables (e.g. credit_quality) need a migration first.")
    parser.add_argument("--table-set", choices=sorted(_TABLE_SETS), default=None,
                        help="Push a named group instead of hand-listing tables. "
                             "'audit' = every bank_audit_* table the audit lane writes, "
                             "derived from src/audit_reports/registry.py; "
                             "'audit-refresh' adds the three coverage-spine tables. "
                             "The latter is for whole refreshes, not partition replacement.")
    # --max-billed-rows was retired with the cost guard on 2026-08-12. It is
    # accepted and IGNORED rather than rejected, so an old workflow file or a
    # pasted command line does not die on an unrecognised flag; the value is
    # never read. Drop the argument when the last caller stops passing it.
    parser.add_argument("--max-billed-rows", type=int, default=None,
                        help="IGNORED (accepted for compatibility). The cost "
                             "guard this bounded was removed on 2026-08-12; no "
                             "push is refused on cost. Estimated billed rows are "
                             "still printed per table before every push.")
    parser.add_argument("--skip-unchanged-partitions", action="store_true",
                        help="Skip partitions whose rows are byte-identical to what "
                             "was last pushed (a fleet re-extraction then costs what "
                             "it CHANGED, not what it touched). OFF BY DEFAULT and "
                             "deliberately so: several callers clear the partitions "
                             "in D1 BEFORE invoking this script, and a skip after "
                             "such a clear would leave them empty. Only pass it "
                             "where nothing else mutates D1 first — the push then "
                             "emits its own scoped DELETE and owns the partition "
                             "end to end.")
    parser.add_argument("--resend-partitions", action="store_true",
                        help="Resend every partition in the window and leave the "
                             "digest state current — the deliberate-repair mode, "
                             "for when D1 was edited by hand. Implies the "
                             "self-contained DELETE+INSERT path, so unlike simply "
                             "omitting --skip-unchanged-partitions it does not "
                             "leave the next opt-in run re-pushing everything.")
    parser.add_argument("--replace-partitions", type=str, default=None,
                        help="Path to a file of `bank|period|kind` lines. Those "
                             "partitions are REPLACED: one scoped DELETE plus the "
                             "current local rows, in a single guarded wrangler "
                             "file. Selection is explicit — the time window and "
                             "the extraction log are not consulted — so a "
                             "partition that now holds zero rows is still cleared "
                             "remotely. This is the interface every targeted "
                             "correction tool uses INSTEAD of clearing D1 itself "
                             "and then pushing, which left the rows gone whenever "
                             "the second call did not happen.")
    parser.add_argument("--check-only", action="store_true",
                        help="Generate the SQL and print the estimated cost, then "
                             "exit WITHOUT executing. Always 0 now that nothing "
                             "refuses on cost — it reports what a push WOULD write "
                             "rather than whether it would be allowed.")
    # --no-cycle-check went with the guard: nothing reads the billing cycle here
    # any more. Accepted and ignored for the same reason as --max-billed-rows.
    parser.add_argument("--no-cycle-check", action="store_true",
                        help="IGNORED (accepted for compatibility). This script no "
                             "longer reads cycle usage at all; scripts/healthcheck.py "
                             "is the only remaining reader.")
    parser.add_argument("--db", type=str, default=str(DB),
                        help="SQLite staging DB to push from (default data/bddk_data.db). "
                             "The audit pipeline passes data/bank_audit.db so it can sync "
                             "the bank_audit_* tables from its own standalone snapshot.")
    args = parser.parse_args()

    db = Path(args.db)
    if not db.exists():
        print(f"ERROR: {db} not found", file=sys.stderr)
        return 1
    if not (WEB / "wrangler.jsonc").exists():
        print(f"ERROR: {WEB}/wrangler.jsonc not found", file=sys.stderr)
        return 1

    try:
        allowed_tables = resolve_tables(args.only_tables, args.table_set)
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return EXIT_VALIDATION

    if allowed_tables is None and not (args.check_only or args.dry_run):
        print("ERROR: production publication requires --table-set or --only-tables", file=sys.stderr)
        return EXIT_VALIDATION
    lane = None
    if allowed_tables:
        try:
            lane = owner(allowed_tables, args.lane)
            known_sources = {"bddk_data.db": "bulletin", "bank_audit.db": "audit", "analyst.db": "analyst",
                             "bank_audit_notes.db": "notes"}
            if db.name in known_sources and known_sources[db.name] != lane:
                raise ValueError(f"{db.name} belongs to {known_sources[db.name]}, not {lane}")
        except ValueError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return EXIT_VALIDATION

    replace: set[str] | None = None
    if args.replace_partitions:
        replace = {
            ln.strip() for ln in
            Path(args.replace_partitions).read_text(encoding="utf-8").splitlines()
            if ln.strip()
        }
        if not replace:
            print("no partitions listed to replace — nothing to push")
            return 0
        bad = sorted(p for p in replace if len(p.split("|")) != 3)
        if bad:
            print(f"ERROR: malformed partition key(s), expected bank|period|kind: "
                  f"{bad[:5]}", file=sys.stderr)
            return EXIT_VALIDATION
        print(f"replacing {len(replace)} partition(s)")
        # Replacement MUST name its tables. Without a filter the main loop walks
        # every sync table, and the ones without (bank_ticker, period, kind)
        # quietly keep their ordinary window or full-rebuild behaviour — an
        # AKBNK replacement emitted an unrelated recent `loans` row that way.
        # "Replace these partitions" has to mean only that.
        if allowed_tables is None:
            print("ERROR: --replace-partitions requires an explicit table scope "
                  "(--only-tables or --table-set). Without one this would also "
                  "push every other table's ordinary window.", file=sys.stderr)
            return EXIT_VALIDATION
        # READ-ONLY, and before anything has touched the staging DB. Judging
        # after init_schema let a refusal CREATE the table it refused, so the
        # retry saw it as pre-existing and proceeded — and replace_partitions
        # retries every nonzero child exit, so no human was needed for that.
        ro = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        try:
            present = {r[0] for r in ro.execute(
                "SELECT name FROM sqlite_master WHERE type='table'")}
            missing, unsupported = [], []
            for t in sorted(allowed_tables):
                if t in _FULL_REBUILD:
                    unsupported.append(t)
                elif t not in present:
                    missing.append(t)
                elif not has_partition_key(ro, t):
                    unsupported.append(t)
        finally:
            ro.close()
        # A table absent from the staging DB is fine for a WINDOWED push — the
        # two staging DBs hold disjoint sets — but in replacement mode it means
        # the repair silently did nothing. Reproduced: replacing into an empty
        # DB logged "not present in this staging DB" and exited 0, a successful
        # repair that repaired nothing. A PRESENT but empty partition-capable
        # table is different and stays valid: that is a DELETE-only replacement.
        if missing:
            print(f"ERROR: these tables were not in {db} before this run and "
                  f"cannot be replaced: {missing}. Replacement names what it owns, "
                  f"so a table this staging DB never held is an error, not a skip: "
                  f"otherwise a wrong or empty snapshot emits a scoped DELETE with "
                  f"nothing to re-insert and erases the partition remotely. This is "
                  f"checked read-only, before anything touches the staging DB, so "
                  f"the refusal cannot create what it refused and a retry stays "
                  f"refused. Check --db and the table scope.",
                  file=sys.stderr)
            return EXIT_VALIDATION
        if unsupported:
            print(f"ERROR: these tables cannot honour partition replacement: "
                  f"{unsupported}. A full-rebuild rollup has no partition key and "
                  f"a table without (bank_ticker, period, kind) cannot be scoped, "
                  f"so both would silently fall back to window or full-rebuild "
                  f"behaviour. Drop them from the table scope.", file=sys.stderr)
            return EXIT_VALIDATION

    conn = sqlite3.connect(str(db))
    conn.execute("PRAGMA foreign_keys = OFF")
    _init_audit_schema(conn)
    _init_news_schema(conn)
    _init_kap_schema(conn)
    _init_tefas_schema(conn)
    _init_nonbank_schema(conn)
    _init_faaliyet_schema(conn)
    _init_earnings_schema(conn)
    _init_tkbb_schema(conn)
    _init_tkbb_acq_schema(conn)
    _init_rates_schema(conn)
    _init_products_schema(conn)

    lines: list[str] = ["-- incremental D1 push", f"-- window: last {args.hours} hours", ""]
    if allowed_tables:
        # Echo the resolved set: the Actions log is where you confirm a lane is
        # pushing every table it extracts.
        print(f"table filter ({len(allowed_tables)}): {','.join(sorted(allowed_tables))}")
        lines.append(f"-- table filter: {sorted(allowed_tables)}")
        lines.append("")

    # Replay queued partition-shrink deletes (d1_pending_deletes outbox —
    # written by lanes whose runs replace whole partitions, e.g. KAP
    # ownership) BEFORE the inserts, so D1 can't keep orphan rows that the
    # INSERT OR REPLACE sync would never touch.
    billed_pending: dict[str, int] = {}
    # Explicit replacement replays NOTHING from the outbox: those entries belong
    # to other lanes and other partitions, and smuggling them into a targeted
    # repair is the opposite of explicit scope. They stay queued for their lane.
    pending = [] if replace is not None else conn.execute(
        "SELECT rowid, sql FROM d1_pending_deletes ORDER BY rowid"
    ).fetchall()
    if allowed_tables is not None:
        scoped_pending = []
        for rid, stmt in pending:
            proven = outbox_delete_rows(conn, stmt)
            if proven is None:
                print("ERROR: invalid outbox statement; cannot establish its scope", file=sys.stderr)
                return EXIT_VALIDATION
            if proven[0] in allowed_tables:
                scoped_pending.append((rid, stmt))
        pending = scoped_pending
    if pending:
        # These execute, so they must be priced. The outbox contract is one
        # PK-scoped row per statement (tefas_top_funds queues a fund code that
        # dropped out of the top 15); an unbounded DELETE would blow the budget
        # while the guard printed zero, so refuse rather than replay one.
        for _, stmt in pending:
            proven = outbox_delete_rows(conn, stmt)
            if proven is None:
                print(f"ERROR: cannot prove this queued outbox statement deletes "
                      f"at most one row, so it cannot be priced or replayed: "
                      f"{stmt[:160]!r}.\n"
                      f"  The outbox contract is ONE DELETE per statement with "
                      f"every primary-key column pinned by equality, ANDed. "
                      f"`WHERE 1=1` satisfies 'has a WHERE' and empties the "
                      f"table, which is why that is no longer the test.",
                      file=sys.stderr)
                return EXIT_VALIDATION
            tbl, rows = proven
            billed_pending[tbl] = billed_pending.get(tbl, 0) + \
                billed_estimate(conn, tbl, rows, False)
        lines.append(f"-- d1_pending_deletes outbox: {len(pending)} statements")
        lines.extend(stmt for _, stmt in pending)
        lines.append("")

    total_inserts = 0
    total_deletes = 0
    rebuilt: list[str] = []   # full-rebuild tables actually emitted this run
    billed: dict[str, int] = {}
    digests: dict[str, dict[str, str]] = {}
    rowcounts: dict[str, dict[str, int]] = {}
    dropped: dict[str, list[str]] = {}
    stale: dict[str, list[str]] = {}
    for tbl in SYNC_TABLES:
        if allowed_tables is not None and tbl not in allowed_tables:
            continue
        block = fetch_recent(conn, tbl, args.hours,
                             skip_unchanged=not args.force_rebuild,
                             counts=billed, digests=digests,
                             skip_partitions=(args.skip_unchanged_partitions
                                              or args.resend_partitions),
                             resend=args.resend_partitions,
                             rowcounts=rowcounts, dropped=dropped,
                             replace=replace,
                             remote_rows=remote_partition_rows,
                             stale=stale)
        lines.extend(block)
        lines.append("")
        n_ins = sum(1 for ln in block if ln.startswith("INSERT"))
        total_inserts += n_ins
        total_deletes += sum(1 for ln in block if ln.startswith("DELETE"))
        if tbl in _FULL_REBUILD and n_ins:
            rebuilt.append(tbl)

    # A push can legitimately be DELETE-only: a partition emptied by re-extraction
    # has nothing left to insert, and discarding the run here would strand its
    # rows in D1 exactly as the missing detection did.
    if total_inserts == 0 and total_deletes == 0 and not pending:
        print(f"no new rows in last {args.hours}h — nothing to push")
        # A spine push that finds nothing to ship has still COMPLETED a sync:
        # the content-hash skips proved D1 already matches the local spine.
        # Exiting before the stamp meant every quiet sync_audit_expected
        # --push (0 coverage rows changed, by design) left audit_spine aging —
        # healthcheck alerted daily from 2026-09-29 while the spine was
        # verifiably current (2026-10-03: 0 of 24,066 rows changed, stamp
        # still Sep 18). Dry-run/check-only must not stamp: they wrote nothing.
        if not (args.dry_run or args.check_only):
            stamp_spine_sync(allowed_tables)
        return 0

    # Price the push BEFORE running it, and print the number every time — a cost
    # nobody sees is a cost nobody manages. July 2026 went 18.1M rows over the
    # 50M monthly allowance and the whole overage was three campaign days
    # (12.4M + 15.1M + 9.4M); none of those runs announced what they were about
    # to write, and nothing stopped them.
    #
    # This announces. Since 2026-08-12 nothing stops them either: the estimate is
    # REPORT-ONLY and the push proceeds at any size. Read it in the run log, or
    # after the fact in scripts/healthcheck.py's cycle reading.
    est_total = sum(billed.values()) + sum(billed_pending.values())
    for t, v in billed_pending.items():
        billed[t] = billed.get(t, 0) + v

    print(f"\nestimated billed rows: {est_total:,}   (advisory — nothing is capped)")
    # Every table, not the top 8. The truncated list is what made the 2026Q2
    # per-table figures fail to sum to the total when they were read back.
    for tbl, n in sorted(billed.items(), key=lambda kv: -kv[1]):
        if n:
            print(f"   {n:>10,}  {tbl}")

    if args.check_only:
        print("check-only: not executing")
        return 0

    # A UNIQUE path per run. The old fixed `d1_incremental.sql` name is shared
    # process-wide: a second push (or a stale file from an aborted run) writing
    # the same name between generate and `wrangler execute` would send the wrong
    # SQL to D1. The name is unique, the file is kept for inspection.
    with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", prefix="d1_incremental_", suffix=".sql",
            delete=False, dir=tempfile.gettempdir()) as fh:
        fh.write("\n".join(lines))
        sql_path = Path(fh.name)
    size_mb = sql_path.stat().st_size / 1024 / 1024
    print(f"generated {sql_path} ({total_inserts} INSERT batches, {size_mb:.2f} MB)")

    if args.dry_run:
        print("dry-run — skipping wrangler execute")
        return 0

    # No remote write happens before serving-schema and durable recovery checks.
    try:
        preflight_publication(db, allowed_tables, lane)
    except (ValueError, RuntimeError, OSError) as exc:
        print(f"publication preflight failed: {exc}", file=sys.stderr)
        return EXIT_VALIDATION
    rc = run_wrangler(sql_path)
    if rc != 0:
        # Remapped: wrangler's own code could collide with EXIT_VALIDATION (or
        # the retired 3) and make a retryable transport failure look terminal —
        # or the reverse. Callers branch on meaning, not on wrangler's number.
        print(f"wrangler failed with exit code {rc}", file=sys.stderr)
        return EXIT_PUSH_FAILED
    if pending:
        conn.executemany(
            "DELETE FROM d1_pending_deletes WHERE rowid = ?",
            [(rid,) for rid, _ in pending],
        )
        conn.commit()
        print(f"cleared {len(pending)} replayed outbox deletes")
    # Only now — a failed push must not be remembered as done, or the table (or
    # partition) would be skipped forever after.
    for tbl in rebuilt:
        record_hash(conn, tbl, content_hash(conn, tbl))
    for tbl in set(digests) | set(dropped):
        record_partition_digests(conn, tbl, digests.get(tbl, {}),
                                 rows=rowcounts.get(tbl),
                                 dropped=dropped.get(tbl))
    # Partitions an upsert-only push just touched without owning: their recorded
    # state no longer describes D1, so drop it rather than let a later
    # replacement price against a count that has moved. After the push, never
    # during generation, --check-only, dry-run, or a failed execute.
    for tbl, parts in stale.items():
        invalidate_partition_state(conn, tbl, parts)
    stamp_spine_sync(allowed_tables)
    print("D1 push complete")
    return 0


if __name__ == "__main__":
    sys.exit(main())
