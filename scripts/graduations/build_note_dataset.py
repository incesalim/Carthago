#!/usr/bin/env python
"""Statements and footnotes of bank reports → one checked dataset (SQLite, and Excel in the forms' layout).

    python scripts/graduations/build_note_dataset.py --capture-db data/bank_audit_capture.db \
        --pdf-dir data/audit_pdfs --out data/_note_dataset --excel

Reads the capture ledger (`scripts/backfill_document_capture.py`; several files
may be given) and the PDFs it was made from, in a directory (`<bank>_<period>_<u|c>.pdf`).
With `--fetch` it needs neither: it takes every report since 2020 from R2, or from
the regulator's registry where R2 holds a translation or nothing, and captures it
for the time it is read. `build-report-dataset.yml` runs it that way.
Every figure gets a verdict: `proven`, `read` or `doubtful`
(`src/audit_reports/note_table_validator.py`). Writes local files only: never
D1, never R2. Give a bank's year-end and its later reports in one run: the
later report's prior-period columns confirm the year-end.

`--learn` first learns the sums and links again from the solo year-end reports
of the run, keeps those that also hold in its other reports, and rewrites
`note_table_rules.json`.

`--show DUNYAK_2025Q3_u:stmt-income` (with `--fetch`) prints the page a table was read
from and its figures as read: the PDFs in R2 can only be opened from a run.
"""

from __future__ import annotations

import argparse
import json
import multiprocessing
import pickle
import sqlite3
import sys
import tempfile
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from itertools import groupby
from pathlib import Path

import fitz  # PyMuPDF

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from src.audit_reports import note_table_dataset as D  # noqa: E402
from src.audit_reports import note_table_rules as L  # noqa: E402
from src.audit_reports.drawn_tables import DRAWN_BANKS, typed_tables, write_words  # noqa: E402
from src.audit_reports.note_table_status import status, summary  # noqa: E402
from src.audit_reports.note_tables import load_catalogue  # noqa: E402
from src.audit_reports.turkish_filing import COPIES, FIRST_PERIOD, fetch_turkish, kept_originals, registry_links  # noqa: E402


def captured(databases: list[Path]) -> list[tuple[Path, str, str, str]]:
    out: dict = {}  # a filing captured in two files is read once, from the later file
    for path in databases:
        con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        found = con.execute("select distinct bank_ticker, period, kind from bank_audit_document_pages").fetchall()
        con.close()
        out.update({f: (path, *f) for f in found})
    return [out[f] for f in sorted(out)]


def capture(pdf: Path, database: Path, bank: str, period: str, kind: str) -> None:
    from src.audit_reports import document_store
    from src.audit_reports.document_capture import capture_document

    con = sqlite3.connect(database)
    document_store.init_ledger(con)
    document_store.upsert_ledger(con, bank, period, kind, capture_document(pdf, small=True))
    con.commit()
    con.close()


FEWEST_TABLES = 10  # the smallest readable report, a new bank's first quarter, gives 15


def read_tables(x: dict) -> int:
    return sum(bool(r["cells"]) for r in x["results"].values())


def page_beside(pdf: Path, x: dict, table: str, lines: int = 70) -> list[str]:
    """The page a table was read from, line by line, and under it the figures as they were read."""
    i = next(n for n, B in enumerate(load_catalogue()) if B["id"] == table)
    r = x["results"].get(i) or {"cells": {}}
    if not r["cells"]:
        return [f"{table}: not read ({r.get('why')})"]
    with fitz.open(pdf) as doc:
        printed = [" ".join(s.split())[:170] for s in doc[r["page"] - 1].get_text(sort=True).splitlines() if s.strip()]
    rows: dict = {}
    for (no, c), v in sorted(r["cells"].items()):
        rows.setdefault(no, []).append(f"{c}: {v:,.10g}")
    read = [f"{no} {r['labels'].get(no, '')[:50]} | {', '.join(cells)}" for no, cells in rows.items()]
    return [f"{table}, page {r['page']}, as printed:", *printed[:lines], f"{table}, as read (column: figure):", *read[:lines]]


def read_fetched(r2_key: str | None, link: str | None, bank: str, period: str, kind: str, show: tuple = ()) -> dict:
    """One filing from R2, and from the regulator's registry when R2's copy holds its tables as pictures."""
    name = f"{bank}_{period}_{D.KIND_LETTER[kind]}"
    if (bank, period, kind) in COPIES or typed_tables(name):
        r2_key = None  # a copy was chosen for this filing, or tables were typed in by the pages of the registry's
    with tempfile.TemporaryDirectory(prefix="note-dataset-") as scratch:
        pdf = Path(scratch) / f"{bank}_{period}_{kind}.pdf"
        for n, key in enumerate((r2_key, None)):
            database = Path(scratch) / f"capture-{n}.db"
            origin = fetch_turkish(key, link, pdf)
            drawn = write_words(pdf, name) if bank in DRAWN_BANKS else {}
            capture(pdf, database, bank, period, kind)
            x = D.read_checked(str(database), str(pdf), bank, period, kind, load_catalogue())
            x |= {"origin": origin, "drawn": drawn, "shown": [line for t in show for line in page_beside(pdf, x, t)]}
            if read_tables(x) >= FEWEST_TABLES or not link or not origin.startswith("r2:"):
                break
    return x


def read_one(job: tuple) -> dict:
    """One filing, or its copy from an earlier run of the same code.

    `source` is (ledger, PDF), or (R2 key, registry link) with no ledger yet.
    """
    source, bank, period, kind, kept, *show = job
    if kept and kept.exists():
        return pickle.loads(kept.read_bytes())
    try:
        if isinstance(source[0], Path):
            x = D.read_checked(*map(str, source), bank, period, kind, load_catalogue())
            x["origin"] = source[1].name
        else:
            x = read_fetched(*source, bank, period, kind, *show)
        if read_tables(x) < FEWEST_TABLES:
            raise ValueError(f"{read_tables(x)} tables read: the PDF holds its tables as pictures or in a coded font")
    except Exception as e:  # one unreadable PDF must not sink the run; the caller counts and reports it
        return dict(bank=bank, period=period, kind=kind, failed=f"{type(e).__name__}: {e}")
    if kept:
        kept.write_bytes(pickle.dumps(x))
    return x


def keep_one(job: tuple) -> str:
    """Where one filing's Turkish original is; `fetch_turkish` puts it into R2 when it is not there."""
    (key, link), bank, period, kind, *_ = job
    with tempfile.TemporaryDirectory(prefix="original-") as scratch:
        try:
            return fetch_turkish(None if (bank, period, kind) in COPIES else key, link, Path(scratch) / f"{bank}_{period}_{kind}.pdf")
        except Exception as e:  # counted and reported, like an unread filing
            return f"FAILED:{bank} {period} {kind}: {type(e).__name__}: {e}"


def read_all(jobs: list[tuple], workers: int, each: int = 8, read=None):
    """Every filing in the order of the jobs, by new processes after some `each` reports a process.

    PyMuPDF keeps what it has read: a process grows by some 70 MB a report, and one that
    reads hundreds takes the machine down with it. The whole pool is replaced: with
    `max_tasks_per_child` Python 3.12 starts no new process and waits for ever.
    """
    fresh = multiprocessing.get_context("spawn")
    for n in range(0, len(jobs), each * workers):
        with ProcessPoolExecutor(workers, mp_context=fresh) as pool:
            yield from pool.map(read or read_one, jobs[n : n + each * workers])


def shard(filings: Counter, part: int, parts: int) -> set[str]:
    """The banks of one part of the run. A bank is never split, its reports confirm each other; parts get equal work."""
    loads: list[list] = [[0, n, set()] for n in range(parts)]
    for bank, n in sorted(filings.items(), key=lambda x: (-x[1], x[0])):
        lightest = min(loads, key=lambda x: x[:2])
        lightest[0] += n
        lightest[2].add(bank)
    return loads[part][2]


def finish(filings: list[dict], T: list[dict], rules: dict, out: Path, excel: bool) -> int:
    """Judge the filings together (a bank's reports confirm each other) and store them; returns how many failed."""
    for x in filings:
        if "failed" in x:
            print(f"{x['bank']} {x['period']} {x['kind']}: FAILED {x['failed']}")
    good = [x for x in filings if "failed" not in x]
    D.judged(T, good, rules)
    D.write_sqlite(out / "bank_report_tables.db", T, good, [x for x in filings if "failed" in x])
    for x in good:
        seen = Counter(v[0] for (i, no, c), v in x["verdicts"].items() if x["results"][i]["cells"][no, c])
        read = read_tables(x)
        origin = x["origin"].split(":")[0]
        print(
            f"{x['bank']} {x['period']} {x['kind']}: {read} tables, {sum(seen.values())} of {x['figures_printed']} printed"
            f" figures in the layout (proven {seen['proven']}, read {seen['read']}, doubtful {seen['doubtful']}), unit {x['unit']}, {origin}",
            flush=True,
        )
        print("".join(f"    {line}\n" for line in x.get("shown", ())), end="")
        if excel and read:
            D.write_excel(out / "excel" / x["period"] / f"{x['bank']}_{x['period']}_{x['kind']}.xlsx", T, x)
    return len(filings) - sum(bool(x["unit"]) for x in good)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--capture-db", type=Path, nargs="+", default=[REPO / "data" / "bank_audit_capture.db"])
    source = ap.add_mutually_exclusive_group(required=True)
    source.add_argument("--pdf-dir", type=Path)
    source.add_argument("--fetch", action="store_true", help="take each report from R2 or the regulator's registry")
    ap.add_argument("--bank", default="", help="comma-separated tickers; default all captured")
    ap.add_argument("--period", default="", help="comma-separated, e.g. 2025Q4,2026Q3; default all captured")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--originals", action="store_true", help="with --fetch: read nothing, only keep in R2 each Turkish original it lacks")
    ap.add_argument("--excel", action="store_true", help="also write one workbook for each filing")
    ap.add_argument("--learn", action="store_true", help="learn the rules again and rewrite note_table_rules.json")
    ap.add_argument("--keep", type=Path, help="directory for the filings as read, to continue a stopped run")
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--shard", default="0/1", help="which part of the banks to read, e.g. 2/8 for the third of eight")
    ap.add_argument("--allow-failed", type=float, default=0.0, help="share of filings that may fail, e.g. 0.02")
    ap.add_argument("--show", default="", help="with --fetch: comma-separated FILING:TABLE, print the page and the figures read from it")
    args = ap.parse_args()
    show: dict[str, tuple] = {}
    for name, _, table in (v.partition(":") for v in args.show.split(",") if v):
        show[name] = (*show.get(name, ()), table)

    banks, periods = ({v for v in text.split(",") if v} for text in (args.bank, args.period))
    jobs, failed = [], 0
    if args.keep:
        args.keep.mkdir(parents=True, exist_ok=True)
    part, parts = map(int, args.shard.split("/"))

    def wanted(filings) -> set[str]:
        return shard(Counter(f[0] for f in filings if not banks or f[0] in banks), part, parts)

    if args.fetch:
        from src.audit_reports import r2_storage

        stored = {(b, p, k): key for b, p, k, key in r2_storage.list_audit_pdfs() if p >= FIRST_PERIOD}
        mine, held = wanted(stored), kept_originals()
        try:
            filed = registry_links(sorted(mine)) if mine else {}
        except RuntimeError as e:
            if args.originals or not any(bank in mine for bank, *_ in held):
                raise
            print(f"::warning::{e}; the {len(held)} originals kept in R2 are read instead, a new filing would be missing")
            filed = {}
        sources = {f: (stored.get(f), filed.get(f)) for f in stored.keys() | filed.keys() | held}
    else:
        sources = {
            (bank, period, kind): (database, args.pdf_dir / f"{bank}_{period}_{D.KIND_LETTER[kind]}.pdf")
            for database, bank, period, kind in captured(args.capture_db)
        }
        mine = wanted(sources)
    for (bank, period, kind), source in sorted(sources.items(), key=lambda x: x[0]):
        if bank not in mine or periods and period not in periods:
            continue
        name = f"{bank}_{period}_{D.KIND_LETTER[kind]}"
        if not args.fetch and not source[1].exists():
            print(f"{name}: no PDF")
            failed += 1
            continue
        jobs.append((source, bank, period, kind, args.keep / f"{name}.pkl" if args.keep else None, show.get(name, ())))
    if not jobs:
        print("no captured filing matches")
        return 1
    total = len(jobs) + failed
    if args.originals:
        places = Counter()
        for where in read_all(jobs, args.jobs, read=keep_one):
            place, _, what = where.partition(":")
            places[place] += 1
            print(what if place == "FAILED" else "", end="\n" if place == "FAILED" else "", flush=True)
        print(f"originals: {total} filings, {places['r2']} acquired ones are Turkish, {places.total() - places['r2'] - places['FAILED']} kept beside them {dict(places)}")
        print(f"originals: {len(kept_originals())} in R2 now, before {len(held)}")
        return 1 if places["FAILED"] > args.allow_failed * total else 0
    T = load_catalogue()
    args.out.mkdir(parents=True, exist_ok=True)
    read = read_all(jobs, args.jobs)
    if args.learn:
        read = list(read)
        good = [x for x in read if "failed" not in x]
        solo = [x for x in good if x["kind"] == "unconsolidated" and x["period"].endswith("Q4")]
        rest = [x["results"] for x in good if not any(x is y for y in solo)]
        new = L.learn(T, [dict(bank=x["bank"], results=x["results"]) for x in solo])
        rules = L.prove(L.joined(new, L.load_rules(), T), T, rest)
        L.RULES.write_text(json.dumps(rules, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    rules = L.load_rules()
    for _, filings in groupby(read, key=lambda x: x["bank"]):
        failed += finish(list(filings), T, rules, args.out, args.excel)
    print("\n".join([*D.summary(args.out / "bank_report_tables.db"), *summary(status(args.out / "bank_report_tables.db"))]))
    print(f"{total - failed} of {total} filings stored with a known unit, {failed} not")
    return 1 if failed > args.allow_failed * total else 0


if __name__ == "__main__":
    raise SystemExit(main())
