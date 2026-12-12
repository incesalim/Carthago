#!/usr/bin/env python
"""Small per-filing summaries of three locally minted audit notes, for D1.

The graduated `bank_audit_*_full` lanes (scripts/graduations/) hold every
cell of a note and stay local: the deposit-maturity lane alone is ~470k rows.
The site needs a handful of figures per filing, so this reduces three of them
to `bank_audit_note_summary` — one row per (filing, metric), thousand TL:

  deposit maturity (bank_audit_deposit_maturity_full, balance, current)
    dep_total, dep_demand, dep_m1 (7-day notice + up to 1 month), dep_m1_3,
    dep_m3_12, dep_y1_plus (incl. accumulating accounts) — read off the
    note's grand-total row; a filing whose bands do not add up to its own
    total is refused, never partly kept.
  deposit insurance (bank_audit_deposit_insurance_full, current)
    ins_saving_covered, ins_saving_exceeding — the saving rows (TL, FX,
    other) inside and above the insurance limit.
  risk group (bank_audit_risk_group_full, loans and deposits, current close)
    rg_loans_cash, rg_loans_noncash, rg_loans_cash_<party>, rg_deposits.

A metric the filing did not print gets no row. A cell printed "-" is a
disclosed nil: it counts as 0 where the row itself was printed.

Writes go to the notes lane DB (`data/bank_audit_notes.db`, snapshot
`state/bank_audit_notes.db.gz`), whose table is created from the serving
migration itself so staging and D1 cannot drift. A partition is rewritten,
and its `derived_at` moved, only when its values changed; partitions no
longer produced are reported, not deleted remotely (push_to_d1 replaces whole
partitions it ships, and an empty local result must never erase D1).

  python scripts/build_note_summaries.py --tables-db data/bank_audit_tables.db \\
      --out-db data/bank_audit_notes.db            # preview: report only
  python scripts/build_note_summaries.py ... --write
"""
from __future__ import annotations

import argparse
import sqlite3
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
TABLES_DB = REPO / "data" / "bank_audit_tables.db"
NOTES_DB = REPO / "data" / "bank_audit_notes.db"
MIGRATION = REPO / "web" / "migrations" / "0058_bank_audit_note_summary.sql"
TABLE = "bank_audit_note_summary"

Key = tuple[str, str, str]                      # bank_ticker, period, kind
Rows = dict[Key, dict[str, tuple[float, str]]]  # key -> metric -> (amount, source)

# Maturity bands → the five buckets the site shows. The participation banks'
# template prints "up to N" bands in the regulation's order; each is the slice
# since the previous band, so they map like the deposit banks' ranges.
MATURITY_BUCKETS = {
    "demand": "dep_demand",
    "notice_7d": "dep_m1", "m1": "dep_m1",
    "m1_3": "dep_m1_3", "m3": "dep_m1_3",
    "m3_6": "dep_m3_12", "m6_12": "dep_m3_12", "m6": "dep_m3_12", "m9": "dep_m3_12", "y1": "dep_m3_12",
    "y1_plus": "dep_y1_plus", "accumulating": "dep_y1_plus",
}
TOTAL_TOLERANCE = 0.005                          # bands must meet the total within 0.5%
SAVING_ROLES = ("saving_tl", "saving_fc", "saving_other")
PARTIES = ("associates_subsidiaries", "shareholders", "other_risk_group")


def _has_table(conn: sqlite3.Connection, name: str) -> bool:
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone() is not None


def deposit_maturity(tab: sqlite3.Connection, out: Rows, report: dict) -> None:
    src = "bank_audit_deposit_maturity_full"
    if not _has_table(tab, src):
        report["missing"].append(src)
        return
    cells: dict[tuple, dict[int, dict]] = defaultdict(lambda: defaultdict(lambda: {"role": None, "bands": {}}))
    for b, p, k, inst, row, role, band, amt in tab.execute(
        f"""SELECT bank_ticker, period, kind, instance_no, row_order, row_role, band, amount
              FROM {src}
             WHERE measure = 'balance' AND period_label = 'current'
               AND row_role IN ('grand_total', 'total') AND band IS NOT NULL"""
    ):
        r = cells[(b, p, k, inst)][row]
        r["role"] = role
        r["bands"][band] = amt
    # The grand total is the largest printed total of the instance (the note's
    # own convention, build_deposit_maturity_full._grand_total); per filing the
    # instance with the largest grand total wins, so a sub-table never does.
    best: dict[Key, tuple[float, dict]] = {}
    for (b, p, k, _inst), rows in cells.items():
        totals = [(r["bands"].get("total"), r) for r in rows.values() if r["bands"].get("total") is not None]
        if not totals:
            continue
        total, row = max(totals, key=lambda t: t[0])
        if (b, p, k) not in best or total > best[(b, p, k)][0]:
            best[(b, p, k)] = (total, row["bands"])
    for key, (total, bands) in best.items():
        buckets: dict[str, float] = {}
        for band, metric in MATURITY_BUCKETS.items():
            if band in bands:
                buckets[metric] = buckets.get(metric, 0.0) + (bands[band] or 0.0)
        if not buckets or total <= 0 or abs(sum(buckets.values()) - total) > TOTAL_TOLERANCE * total:
            report["refused"][src] += 1
            report["refused_keys"].append((key, f"bands {sum(buckets.values()):,.0f} vs total {total:,.0f} "
                                                f"{sorted(bands)}"))
            continue
        out[key]["dep_total"] = (total, src)
        for metric, v in buckets.items():
            out[key][metric] = (v, src)
        report["kept"][src] += 1


def deposit_insurance(tab: sqlite3.Connection, out: Rows, report: dict) -> None:
    src = "bank_audit_deposit_insurance_full"
    if not _has_table(tab, src):
        report["missing"].append(src)
        return
    first: dict[Key, int] = {}
    sums: dict[tuple, list] = {}
    for b, p, k, inst, cov, exc in tab.execute(
        f"""SELECT bank_ticker, period, kind, instance_no, covered_current, exceeding_current
              FROM {src} WHERE row_role IN ({",".join("?" * len(SAVING_ROLES))})
             ORDER BY instance_no""",
        SAVING_ROLES,
    ):
        key = (b, p, k)
        first.setdefault(key, inst)
        if inst != first[key]:
            continue                                # one instance per filing: the first printed
        acc = sums.setdefault(key, [0.0, 0.0])
        acc[0] += cov or 0.0
        acc[1] += exc or 0.0
    for key, (cov, exc) in sums.items():
        out[key]["ins_saving_covered"] = (cov, src)
        out[key]["ins_saving_exceeding"] = (exc, src)
        report["kept"][src] += 1


def risk_group(tab: sqlite3.Connection, out: Rows, report: dict) -> None:
    src = "bank_audit_risk_group_full"
    if not _has_table(tab, src):
        report["missing"].append(src)
        return
    first: dict[tuple, int] = {}
    acc: dict[Key, dict[str, float]] = defaultdict(dict)
    for b, p, k, measure, inst, party, cashness, amt in tab.execute(
        f"""SELECT bank_ticker, period, kind, measure, instance_no, party, cashness, amount
              FROM {src}
             WHERE period_label = 'current' AND row_role = 'closing'
               AND measure IN ('loans', 'deposits')
             ORDER BY instance_no, row_order"""
    ):
        key = (b, p, k)
        first.setdefault((key, measure), inst)
        if inst != first[(key, measure)]:
            continue                                # one block per filing and measure
        v = amt or 0.0
        if measure == "deposits":
            names = ["rg_deposits"]
        elif cashness == "non_cash":
            names = ["rg_loans_noncash"]
        else:                                       # cash, or one column per party
            names = ["rg_loans_cash"] + ([f"rg_loans_cash_{party}"] if party in PARTIES else [])
        for name in names:
            acc[key][name] = acc[key].get(name, 0.0) + v
    for key, metrics in acc.items():
        for name, v in metrics.items():
            out[key][name] = (v, src)
        report["kept"][src] += 1


def summarise(tab: sqlite3.Connection) -> tuple[Rows, dict]:
    out: Rows = defaultdict(dict)
    report = {"kept": defaultdict(int), "refused": defaultdict(int), "missing": [], "refused_keys": []}
    deposit_maturity(tab, out, report)
    deposit_insurance(tab, out, report)
    risk_group(tab, out, report)
    return out, report


def ensure_table(conn: sqlite3.Connection) -> None:
    conn.executescript(MIGRATION.read_text(encoding="utf-8"))


def _round(v: float) -> float:
    return round(v, 3)


def write(conn: sqlite3.Connection, rows: Rows, now: str | None = None) -> dict:
    """Rewrite only partitions whose values changed; return counts."""
    ensure_table(conn)
    now = now or datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    have: dict[Key, dict[str, tuple[float, str]]] = defaultdict(dict)
    for b, p, k, m, a, s in conn.execute(
        f"SELECT bank_ticker, period, kind, metric, amount, source_table FROM {TABLE}"
    ):
        have[(b, p, k)][m] = (_round(a), s)
    changed = unchanged = 0
    for key, metrics in rows.items():
        want = {m: (_round(a), s) for m, (a, s) in metrics.items()}
        if have.get(key) == want:
            unchanged += 1
            continue
        conn.execute(f"DELETE FROM {TABLE} WHERE bank_ticker=? AND period=? AND kind=?", key)
        conn.executemany(
            f"INSERT INTO {TABLE} (bank_ticker, period, kind, metric, amount, source_table, derived_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            [(*key, m, a, s, now) for m, (a, s) in sorted(want.items())],
        )
        changed += 1
    conn.commit()
    gone = sorted(set(have) - set(rows))
    return {"changed": changed, "unchanged": unchanged, "gone": gone}


def missing_captures(audit: sqlite3.Connection, capture: sqlite3.Connection) -> dict[str, list[str]]:
    """{period: [banks]} extracted in the audit DB but absent from the capture
    ledger. The R2 ledger is a fleet build; refresh-audit captures new filings
    into a run-local ledger only, so a new quarter has to be captured here."""
    have = set(capture.execute("SELECT DISTINCT bank_ticker, period, kind FROM bank_audit_document_pages"))
    want = audit.execute("SELECT DISTINCT bank_ticker, period, kind FROM bank_audit_extractions WHERE success = 1")
    out: dict[str, set[str]] = defaultdict(set)
    for b, p, k in want:
        if (b, p, k) not in have:
            out[p].add(b)
    return {p: sorted(bs) for p, bs in sorted(out.items())}


def _share(m: dict[str, tuple[float, str]], num: str, den: str) -> str:
    if num not in m or den not in m or not m[den][0]:
        return "—"
    return f"{m[num][0] / m[den][0] * 100:.1f}%"


def print_latest(rows: Rows, kind: str = "unconsolidated") -> None:
    """Per-bank figures at each bank's latest summarised quarter, for review."""
    latest: dict[str, str] = {}
    for b, p, k in rows:
        if k == kind and p > latest.get(b, ""):
            latest[b] = p
    print("bank      period  dep_total(bn)  demand  <=1m(incl.demand)  insured  rg_cash_loans(bn)  rg_noncash(bn)")
    for b in sorted(latest):
        m = rows[(b, latest[b], kind)]
        tot = m.get("dep_total", (None,))[0]
        short = None
        if tot:
            short = (m.get("dep_demand", (0,))[0] + m.get("dep_m1", (0,))[0]) / tot * 100
        cov, exc = m.get("ins_saving_covered", (None,))[0], m.get("ins_saving_exceeding", (None,))[0]
        ins = f"{cov / (cov + exc) * 100:.1f}%" if cov is not None and exc is not None and cov + exc else "—"
        cash = m.get("rg_loans_cash", (None,))[0]
        non = m.get("rg_loans_noncash", (None,))[0]
        print(f"{b:<9} {latest[b]}  {'' if tot is None else f'{tot / 1e6:,.1f}':>13}  "
              f"{_share(m, 'dep_demand', 'dep_total'):>6}  {'—' if short is None else f'{short:.1f}%':>17}  {ins:>7}  "
              f"{'—' if cash is None else f'{cash / 1e6:,.2f}':>17}  {'—' if non is None else f'{non / 1e6:,.2f}':>14}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tables-db", default=str(TABLES_DB))
    ap.add_argument("--out-db", default=str(NOTES_DB))
    ap.add_argument("--write", action="store_true", help="store into --out-db (default: report only)")
    ap.add_argument("--list-missing", action="store_true",
                    help="print PERIOD<TAB>BANK,BANK for filings the capture ledger lacks, then exit")
    ap.add_argument("--audit-db", default=str(REPO / "data" / "bank_audit.db"))
    ap.add_argument("--capture-db", default=str(REPO / "data" / "bank_audit_capture.db"))
    args = ap.parse_args()

    if args.list_missing:
        audit = sqlite3.connect(f"file:{args.audit_db}?mode=ro", uri=True)
        capture = sqlite3.connect(f"file:{args.capture_db}?mode=ro", uri=True)
        for period, banks in missing_captures(audit, capture).items():
            print(f"{period}\t{','.join(banks)}")
        return 0

    tab = sqlite3.connect(f"file:{args.tables_db}?mode=ro", uri=True)
    rows, report = summarise(tab)
    for src in sorted(set(report["kept"]) | set(report["refused"])):
        print(f"{src}: {report['kept'][src]} filings kept, {report['refused'][src]} refused")
    for src in report["missing"]:
        print(f"{src}: not in {args.tables_db}", file=sys.stderr)
    metrics = defaultdict(int)
    for m in rows.values():
        for name in m:
            metrics[name] += 1
    print(f"{len(rows)} filings, {sum(metrics.values())} rows: "
          + ", ".join(f"{k} {v}" for k, v in sorted(metrics.items())))
    periods = sorted({p for _b, p, _k in rows})
    if periods:
        latest = periods[-1]
        banks = sorted({b for b, p, k in rows if p == latest and k == "unconsolidated"})
        print(f"latest period {latest}: {len(banks)} banks (unconsolidated)")
    print_latest(rows)
    for key, why in report["refused_keys"][:40]:
        print("  refused:", "|".join(key), why)
    if report["missing"]:
        return 1
    if not args.write:
        print("preview only: nothing written")
        return 0
    out = sqlite3.connect(args.out_db)
    res = write(out, rows)
    print(f"partitions changed {res['changed']}, unchanged {res['unchanged']}, "
          f"no longer produced {len(res['gone'])} (left in place)")
    for key in res["gone"][:20]:
        print("  gone:", "|".join(key))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
