#!/usr/bin/env python
"""A verdict per (lane, bank, period, kind) on the graduated note tables, so
the analyst reads only figures something outside the table vouches for.

Every bank_audit_*_full lane is minted only when the note's own arithmetic
holds (its "mint gate"). That is necessary and not enough: a row glued in
from another table can satisfy a column sum (GARAN 2022Q4, deposit maturity),
and several gates accept 90% of rows. This adds the checks that look OUTSIDE
the table, per filing, and stores the result next to the tables:

  anchor       the note's figures against the validated main tables in
               data/bank_audit.db (capital, liquidity, NPL movement, stages,
               loans by sector, repricing / FX position, balance-sheet and
               P&L lines) — the comparisons of
               scripts/graduations/audit_narrow_vs_wide.py, counted per filing
               with agreements included, plus OV1 row 25 vs total RWA and
               leverage row 15 vs the leverage ratio.
  rows         the per-row identity recomputed on EVERY row of the lanes
               whose mint gate only needs 90% of them (total = Σ bands / the
               maturity split), at the filing's own rounding step.
  continuity   the "prior" figures this filing prints against the "current"
               figures of the filing they belong to (prior year-end for a
               balance, same quarter last year for a flow — whichever
               matches better), as a share of figures found. Two separate
               filings printing the same number is a check no single capture
               can fake.
  pdf          every figure looked up on its PDF page (check_note_tables_pdf.py,
               run before this; table note_table_pdf) — more than 1% of a
               filing's figures not found on their page fails it.
  coverage     in-scope (bank, period, kind) partitions where the lane has
               nothing: not read, or not printed.

Verdicts (table note_table_status):
  verified          ≥1 outside check (anchor or continuity) ran, none failed,
                    and no row failed its identity
  arithmetic_only   nothing outside the table could be checked, nothing
                    failed: the note's own arithmetic is the only warrant
  contradicts       an anchor disagreed, continuity fell below the bar, or a
                    row broke its identity — QUARANTINED, the analyst never
                    sees it
  missing           in scope, no rows

Read-only on the audit DB; writes two tables into the tables DB (replaced on
every run — the tables DB is a derived build, not a ledger).

    python scripts/analyst/validate_note_tables.py \\
        --tables-db data/bank_audit_tables.db --audit-db data/bank_audit.db
"""
from __future__ import annotations

import argparse
import sqlite3
import sys
from collections import Counter, defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts" / "graduations"))

from audit_narrow_vs_wide import audit, close  # noqa: E402

from src.audit_reports.units import UNIT_SCALE  # noqa: E402

TABLES_DB = REPO / "data" / "bank_audit_tables.db"
AUDIT_DB = REPO / "data" / "bank_audit.db"

# Integer columns that place a row, never a figure.
STRUCTURAL = {"page", "block_id", "row_order", "instance_no", "template_row",
              "band_order", "col_order", "logical_row"}
CONTINUITY_PASS = 0.90       # share of the prior figures found in the other filing
CONTINUITY_FAIL = 0.50       # below this (with enough figures) the filing contradicts
CONTINUITY_FAIL_MIN = 10     # a failure needs at least this many prior figures
# Lanes whose prior columns are AVERAGES over a window the filings choose
# differently (GARAN's LCR: the year-end filing prints the last quarter's
# average, the next interim prints another averaging of the same quarter —
# 23 of 70 prior figures match, both read right off the page). Continuity
# says nothing there; their anchors to the main liquidity table still run.
CONTINUITY_SKIP = {"lcr", "nsfr"}
CONTINUITY_MIN_FIGURES = 5   # fewer than this and the comparison says nothing
PDF_MAX_MISSING = 0.01       # share of a filing's figures allowed off their page

DDL = """
DROP TABLE IF EXISTS note_table_checks;
CREATE TABLE note_table_checks (
    lane         TEXT NOT NULL,
    bank_ticker  TEXT NOT NULL,
    period       TEXT NOT NULL,
    kind         TEXT NOT NULL,
    check_name   TEXT NOT NULL,   -- anchor | rows | continuity | pdf
    status       TEXT NOT NULL,   -- pass | fail
    compared     INTEGER,         -- comparisons / rows / prior figures examined
    failed       INTEGER,         -- of which disagreed / broke / not found
    detail       TEXT,
    PRIMARY KEY (lane, bank_ticker, period, kind, check_name)
);
DROP TABLE IF EXISTS note_table_status;
CREATE TABLE note_table_status (
    lane         TEXT NOT NULL,
    bank_ticker  TEXT NOT NULL,
    period       TEXT NOT NULL,
    kind         TEXT NOT NULL,
    status       TEXT NOT NULL,   -- verified | arithmetic_only | contradicts | missing
    reasons      TEXT,
    PRIMARY KEY (lane, bank_ticker, period, kind)
);
"""


def lanes(tab: sqlite3.Connection) -> list[str]:
    return [t.removeprefix("bank_audit_").removesuffix("_full") for (t,) in tab.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'bank_audit_%_full' ORDER BY name")]


def _cols(tab: sqlite3.Connection, table: str) -> list[tuple[str, str]]:
    return [(r[1], (r[2] or "").upper()) for r in tab.execute(f"PRAGMA table_info({table})")]


# ---------------------------------------------------------------- anchors
def anchors(tab: sqlite3.Connection, aud: sqlite3.Connection) -> dict[tuple, list[int]]:
    seen: dict[tuple, list[int]] = {}
    audit(tab, aud, seen)

    def saw(lane, b, p, k, ok):
        c = seen.setdefault((lane, b, p, k), [0, 0])
        c[0] += 1
        c[1] += 0 if ok else 1

    ov1 = {(b, p, k): v for b, p, k, v in tab.execute(
        "SELECT bank_ticker, period, kind, rwa FROM bank_audit_rwa_full "
        "WHERE row_role='total_rwa' AND period_label='current' AND rwa IS NOT NULL")}
    for b, p, k, v in aud.execute(
            "SELECT bank_ticker, period, kind, total_rwa FROM bank_audit_capital "
            "WHERE period_type='current' AND total_rwa IS NOT NULL"):
        if (b, p, k) in ov1:
            saw("rwa", b, p, k, close(v, ov1[(b, p, k)], rel=1e-4))
    lev = {(b, p, k): v for b, p, k, v in tab.execute(
        "SELECT bank_ticker, period, kind, amount FROM bank_audit_leverage_full "
        "WHERE template_row=15 AND period_label='current' AND amount IS NOT NULL")}
    for b, p, k, v in aud.execute(
            "SELECT bank_ticker, period, kind, leverage_ratio FROM bank_audit_liquidity "
            "WHERE period_type='current' AND leverage_ratio IS NOT NULL"):
        if (b, p, k) in lev:
            saw("leverage", b, p, k, close(v, lev[(b, p, k)], rel=5e-3, absolute=0.05))
    return seen


# ---------------------------------------------------------------- row identities
def _step(unit: str | None) -> float:
    return float(UNIT_SCALE.get(unit or "", 1) or 1)


def _band_rows(tab, table, group_cols, band_col="band", total="total", skip=("total", "total_prior")):
    """total = Σ other bands, per printed row. Yields (key, ok, label).

    A value whose column header no band pattern matched is stored with band
    NULL and is still one of the printed columns: it counts in the sum, as it
    does in the builders' own gates (AKBNK prints "6 Ay - 1 Yıl" / "1 Yıl ve
    Üstü" in a form the band patterns miss; skipping them broke 300 rows)."""
    q = (f"SELECT bank_ticker, period, kind, {', '.join(group_cols)}, {band_col}, amount, source_unit, label "
         f"FROM {table} WHERE amount IS NOT NULL")
    rows: dict[tuple, dict] = defaultdict(lambda: {"parts": [], "total": None, "unit": None, "label": ""})
    for r in tab.execute(q):
        b, p, k = r[:3]
        grp = r[3:3 + len(group_cols)]
        band, amt, unit, label = r[3 + len(group_cols):]
        x = rows[(b, p, k, *grp)]
        x["unit"], x["label"] = unit, label
        if band == total:
            x["total"] = amt
        elif band not in skip:
            x["parts"].append(amt)
    for key, x in rows.items():
        if x["total"] is None or not x["parts"]:
            continue
        tol = max(_step(x["unit"]) * max(2, len(x["parts"])), 1e-5 * abs(x["total"]))
        ok = abs(sum(x["parts"]) - x["total"]) <= tol
        # the broken row's own arithmetic, so a log line is enough to see
        # whether the reader or the check is wrong
        yield key[:3], ok, (x["label"] if ok else
                            f"{x['label']}: Σ{len(x['parts'])} {sum(x['parts']):,.0f} vs total {x['total']:,.0f}")


def row_identities(tab: sqlite3.Connection) -> dict[tuple, list]:
    """{(lane, b, p, k): [rows checked, rows broken, first broken label]}"""
    out: dict[tuple, list] = {}

    def note(lane, key, ok, label):
        c = out.setdefault((lane, *key), [0, 0, None])
        c[0] += 1
        if not ok:
            c[1] += 1
            c[2] = c[2] or label

    have = set(lanes(tab))
    if "deposit_maturity" in have:
        for key, ok, lab in _band_rows(tab, "bank_audit_deposit_maturity_full",
                                       ["instance_no", "measure", "period_label", "row_order"]):
            note("deposit_maturity", key, ok, lab)
    if "section4_matrix" in have:
        for key, ok, lab in _band_rows(tab, "bank_audit_section4_matrix_full",
                                       ["family", "instance_no", "period_label", "row_order"]):
            note("section4_matrix", key, ok, lab)
    if "stage_movement" in have:
        for key, ok, lab in _band_rows(tab, "bank_audit_stage_movement_full",
                                       ["instance_no", "measure", "subject", "row_order"]):
            note("stage_movement", key, ok, lab)
    if "risk_weight" in have:
        for key, ok, lab in _band_rows(tab, "bank_audit_risk_weight_full",
                                       ["period_label", "template_row", "label"], band_col="col_role"):
            note("risk_weight", key, ok, lab)
    if "consumer_loan" in have:
        for b, p, k, s, lg, acc, tot, unit, lab in tab.execute(
                "SELECT bank_ticker, period, kind, short_term, long_term, accruals, total, source_unit, label "
                "FROM bank_audit_consumer_loan_full WHERE total IS NOT NULL"):
            parts = [v for v in (s, lg, acc) if v is not None]
            if not parts:
                continue
            tol = max(_step(unit) * 2, 1e-5 * abs(tot))
            note("consumer_loan", (b, p, k), abs(sum(parts) - tot) <= tol, lab)
    return out


# ---------------------------------------------------------------- continuity
def _key(v: float, div: float = 1.0) -> float:
    """A figure as both filings can print it. Amounts are canonical thousand
    TL; when either filing prints in millions, both sides are compared in
    millions (a 2026Q2 filing in "Milyon TL" prints the 2025Q4 figures
    rounded to the million). Ratios and small figures compare to 2 decimals."""
    a = abs(v)
    if a >= 1000:
        return round(a / div)
    return round(a, 2)


_GROUP_COLS = ("family", "measure", "context", "portfolio")


def _figures(tab, table) -> tuple[dict, dict, dict]:
    """(current figures per filing per table group, prior figures per filing
    per (group, printed block), source unit per filing). A group is the kind
    of table inside a lane (family / measure / context / portfolio where the
    lane has one): a prior figure is only looked for in the same kind of
    table of the earlier filing. Figures are kept raw; the key is taken at
    comparison time, at the coarser unit of the two filings."""
    cols = _cols(tab, table)
    names = [c for c, _ in cols]
    num = [c for c, d in cols if d in {"REAL", "NUMERIC", "INTEGER"}
           and c not in STRUCTURAL and c not in {"bank_ticker", "period", "kind"}]
    prior_cols = [c for c in num if c.endswith("_prior") or c.startswith("prior") or c == "prior"]
    has_label = "period_label" in names
    has_unit = "source_unit" in names
    group = [c for c in _GROUP_COLS if c in names]
    gsel = ("(" + " || '|' || ".join(f"COALESCE({c}, '')" for c in group) + ")") if group else "''"
    cur: dict[tuple, dict] = defaultdict(lambda: defaultdict(list))
    pri: dict[tuple, dict] = defaultdict(lambda: defaultdict(list))
    unit: dict[tuple, str | None] = {}
    sel = (["bank_ticker", "period", "kind", "page", "block_id", gsel]
           + (["source_unit"] if has_unit else ["NULL"])
           + (["period_label"] if has_label else ["NULL"]) + num)
    for r in tab.execute(f"SELECT {', '.join(sel)} FROM {table}"):
        b, p, k, pg, blk, g, u, lab = r[:8]
        unit.setdefault((b, p, k), u)
        for c, v in zip(num, r[8:]):
            if v is None or v == 0:
                continue
            if lab == "prior" and c in prior_cols:
                continue           # a prior table's own prior column is two periods back
            # a prior COLUMN on a current row (leverage, OV1 print both
            # periods side by side) is a prior figure as much as a prior table
            if c in prior_cols or lab == "prior":
                pri[(b, p, k)][(g, pg, blk)].append(v)
            else:
                cur[(b, p, k)][g].append(v)
    return cur, pri, unit


def _earlier(period: str) -> tuple[list[str], str]:
    """(the filings a printed prior figure usually belongs to — last
    year-end for a balance, the same quarter last year for a flow — and the
    previous quarter, which leverage and LCR averages print)."""
    y, q = int(period[:4]), int(period[-1])
    prev = f"{y - 1}Q4" if q == 1 else f"{y}Q{q - 1}"
    return list(dict.fromkeys([f"{y - 1}Q4", f"{y - 1}Q{q}"])), prev


def continuity(tab: sqlite3.Connection) -> dict[tuple, tuple[int, int, str]]:
    """{(lane, b, p, k): (prior figures compared, not found, filings used)}.

    Each printed block of prior figures is matched against whichever earlier
    filing it agrees with best, within the same kind of table: one note can
    hold a balance (prior = last year-end) next to a flow (prior = same
    quarter last year) — GARAN's deposit note prints the maturity table and
    the interest-expense table side by side — and a single reference filing
    would call half of it missing. A block is judged only when a year-based
    reference (last year-end or the same quarter last year) prints that kind
    of table: a 2022 filing has no 2021 to answer to, and a note the earlier
    filing never printed says nothing about this one. The previous quarter is
    an extra candidate, never the only one."""
    out = {}
    for lane in lanes(tab):
        if lane in CONTINUITY_SKIP:
            continue
        cur, pri, unit = _figures(tab, f"bank_audit_{lane}_full")
        cache: dict[tuple, Counter] = {}

        def there(b, other, k, g, div):
            key = (b, other, k, g, div)
            if key not in cache:
                cache[key] = Counter(_key(v, div) for v in cur.get((b, other, k), {}).get(g, ()))
            return cache[key]

        for (b, p, k), blocks in pri.items():
            years, prev = _earlier(p)
            n = found = 0
            used: Counter = Counter()
            for (g, _pg, _blk), vals in blocks.items():
                refs = [o for o in years if cur.get((b, o, k), {}).get(g)]
                if not refs:
                    continue
                # both year references print this kind of table: a miss is
                # informative. With only one, a balance note compared with
                # the same quarter last year (DENIZ 2025Q1 cash: 2024Q4's
                # cash note was not read, 2024Q1's was) reads 0% while the
                # note is right — such a block can vouch, never condemn.
                complete = len(refs) == len(years)
                if cur.get((b, prev, k), {}).get(g) and prev not in refs:
                    refs.append(prev)
                best = (-1, None)
                for other in refs:
                    div = max(UNIT_SCALE.get(unit.get((b, p, k)) or "bin", 1),
                              UNIT_SCALE.get(unit.get((b, other, k)) or "bin", 1))
                    mine = Counter(_key(v, div) for v in vals)
                    ref = there(b, other, k, g, div)
                    f = sum(min(c, ref[v]) for v, c in mine.items())
                    if f > best[0]:
                        best = (f, other)
                if not complete and best[0] < CONTINUITY_PASS * len(vals):
                    continue
                n += len(vals)
                found += best[0]
                used[best[1]] += len(vals)
            if n >= CONTINUITY_MIN_FIGURES:
                out[(lane, b, p, k)] = (n, n - found, "/".join(sorted(used)))
    return out


# ---------------------------------------------------------------- verdicts
def validate(tab: sqlite3.Connection, aud: sqlite3.Connection) -> tuple[list, list]:
    checks, status = [], []
    anc = anchors(tab, aud)
    rws = row_identities(tab)
    cont = continuity(tab)
    pdf = {}
    if tab.execute("SELECT 1 FROM sqlite_master WHERE name='note_table_pdf'").fetchone():
        pdf = {(lane, b, p, k): (c, nf, ex) for lane, b, p, k, c, nf, ex in tab.execute(
            "SELECT lane, bank_ticker, period, kind, cells, not_found, example FROM note_table_pdf")}
    universe = {tuple(r) for r in tab.execute(
        "SELECT DISTINCT bank_ticker, period, kind FROM bank_audit_document_tables")}
    for lane in lanes(tab):
        covered = {tuple(r) for r in tab.execute(
            f"SELECT DISTINCT bank_ticker, period, kind FROM bank_audit_{lane}_full")}
        # in scope: a (bank, kind) that prints the lane in that quarter of the
        # year in some other year, and the filing exists. Several Pillar 3
        # tables are semi-annual or annual (CR1 / CR2 at Q2 and Q4), so a Q1
        # without them is not "missing"; a Q2 the reader lost is
        quarters = defaultdict(set)
        for b, p, k in covered:
            quarters[(b, k)].add(p[-2:])
        first = {}
        for b, p, k in covered:
            first[(b, k)] = min(first.get((b, k), p), p)
        scope = {x for x in universe
                 if x[1][-2:] in quarters.get((x[0], x[2]), ())
                 and x[1] >= first[(x[0], x[2])]} | covered
        for key in sorted(scope):
            if key not in covered:
                status.append((lane, *key, "missing", "in scope, no rows (not read or not printed)"))
                continue
            failed, passed = [], []
            a = anc.get((lane, *key))
            if a:
                ok = a[1] == 0
                checks.append((lane, *key, "anchor", "pass" if ok else "fail", a[0], a[1], None))
                (passed if ok else failed).append(f"anchor {a[0] - a[1]}/{a[0]}")
            r = rws.get((lane, *key))
            if r:
                ok = r[1] == 0
                checks.append((lane, *key, "rows", "pass" if ok else "fail", r[0], r[1],
                               None if ok else f"first broken row: {r[2]}"))
                if not ok:
                    failed.append(f"rows {r[1]}/{r[0]} broken ({r[2]})")
            c = cont.get((lane, *key))
            if c:
                share = 1 - c[1] / c[0]
                if share >= CONTINUITY_PASS:
                    st_c = "pass"
                    passed.append(f"continuity {share:.0%} vs {c[2]}")
                elif share < CONTINUITY_FAIL and c[0] >= CONTINUITY_FAIL_MIN:
                    st_c = "fail"
                    failed.append(f"continuity {share:.0%} vs {c[2]}")
                else:
                    # between the bars: restatements and reclassified lines
                    # make a partial match normal; it vouches for nothing and
                    # condemns nothing
                    st_c = "weak"
                checks.append((lane, *key, "continuity", st_c, c[0], c[1],
                               f"vs {c[2]}: {share:.0%} of prior figures found"))
            d = pdf.get((lane, *key))
            if d and d[0]:
                ok = d[1] <= PDF_MAX_MISSING * d[0]
                checks.append((lane, *key, "pdf", "pass" if ok else "fail", d[0], d[1],
                               None if not d[1] else f"first not found: {d[2]}"))
                if not ok:
                    failed.append(f"pdf {d[1]}/{d[0]} figures not on their page ({d[2]})")
            if failed:
                st = "contradicts"
            elif passed:
                st = "verified"
            else:
                st = "arithmetic_only"
            status.append((lane, *key, st, "; ".join(failed or passed) or "mint gate only"))
    return checks, status


def report(status: list) -> str:
    by = defaultdict(Counter)
    for lane, _b, _p, _k, st, _r in status:
        by[lane][st] += 1
    lines = [f"{'lane':<20} {'verified':>9} {'arith_only':>10} {'contradicts':>11} {'missing':>8}"]
    tot = Counter()
    for lane in sorted(by):
        c = by[lane]
        tot.update(c)
        lines.append(f"{lane:<20} {c['verified']:>9} {c['arithmetic_only']:>10} "
                     f"{c['contradicts']:>11} {c['missing']:>8}")
    lines.append(f"{'TOTAL':<20} {tot['verified']:>9} {tot['arithmetic_only']:>10} "
                 f"{tot['contradicts']:>11} {tot['missing']:>8}")
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tables-db", default=str(TABLES_DB))
    ap.add_argument("--audit-db", default=str(AUDIT_DB))
    ap.add_argument("--no-write", action="store_true", help="print the report only")
    ap.add_argument("--list", type=int, default=40, help="print up to N contradicting filings")
    args = ap.parse_args()
    tab = sqlite3.connect(args.tables_db)
    aud = sqlite3.connect(f"file:{args.audit_db}?mode=ro", uri=True)
    checks, status = validate(tab, aud)
    print(report(status))
    bad = [s for s in status if s[4] == "contradicts"]
    for lane, b, p, k, _st, why in bad[:args.list]:
        print(f"CONTRADICTS\t{lane}\t{b}\t{p}\t{k}\t{why}")
    if len(bad) > args.list:
        print(f"... and {len(bad) - args.list} more contradicting filings")
    if not args.no_write:
        tab.executescript(DDL)
        tab.executemany("INSERT INTO note_table_checks VALUES (?,?,?,?,?,?,?,?,?)", checks)
        tab.executemany("INSERT INTO note_table_status VALUES (?,?,?,?,?,?)", status)
        tab.commit()
        print(f"stored {len(checks)} checks, {len(status)} verdicts")
    return 0


if __name__ == "__main__":
    sys.exit(main())
