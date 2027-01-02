#!/usr/bin/env python
"""The dataset of `build_note_dataset.py` → R2, in parts and then as one.

    python scripts/graduations/publish_note_dataset.py part  --prefix state/report-tables --shard 2/8 --out <dir>
    python scripts/graduations/publish_note_dataset.py merge --prefix state/report-tables --shard 0/8 --out <dir>
    … part / merge --shard 0/1 --update               a few banks read again take their place in the dataset

`build-report-dataset.yml` reads the banks in parts on several machines. Each
puts its part under `<prefix>/parts/`; `merge` makes `bank_report_tables.db.gz`,
one `excel-<year>.zip` a year and `status.json` of them and removes the parts.
`/admin/coverage` shows `status.json`: every report, read right, in doubt or not
read. What is read otherwise than in the dataset it replaces goes to the log
(`note_table_changes.py`). Every upload is read back and compared. The parts pass
through R2 because this repository is public and so are its Actions artifacts.
With `--update` the parts hold a few banks only: a bank is always read as a whole,
its reports confirm each other, and takes the place of what the dataset holds of it
(`note_table_dataset.replace_banks`). That is how a fault of one bank is put right
and how new reports come in, in minutes. Never D1.
"""

from __future__ import annotations

import argparse
import gzip
import json
import shutil
import sqlite3
import sys
import tempfile
import zipfile
from collections import defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from src.audit_reports import note_table_changes as C  # noqa: E402
from src.audit_reports import note_table_dataset as D  # noqa: E402
from src.audit_reports import r2_storage  # noqa: E402
from src.audit_reports.note_table_status import status, summary, table_lists  # noqa: E402
from src.pipeline.snapshots import digest, package  # noqa: E402

DATABASE = "bank_report_tables.db"
MOST_UNREAD = 0.02  # of all filings; some 0.6% hold their tables as pictures


def upload(path: Path, key: str) -> None:
    kind = {".gz": "application/gzip", ".json": "application/json"}.get(path.suffix, "application/zip")
    r2_storage.upload_file(path, key, content_type=kind)
    back = path.with_name(path.name + ".check")
    r2_storage.download_to(key, back)
    same = digest(back) == digest(path)
    back.unlink()
    if not same:
        raise SystemExit(f"{key}: R2 upload verification failed")
    print(f"{key}: {path.stat().st_size / 1e6:.1f} MB", flush=True)


def name_of(part: int, update: bool) -> str:
    """Of other names, so that the parts a failed merge of every bank left behind stay as they are."""
    return f"{'update' if update else 'part'}-{part}"


def put_part(out: Path, prefix: str, part: int, update: bool = False) -> None:
    with tempfile.TemporaryDirectory() as scratch:
        name = name_of(part, update)
        gz, books = Path(scratch) / f"{name}.db.gz", Path(scratch) / f"{name}.zip"
        package(out / DATABASE, gz)
        with zipfile.ZipFile(books, "w", zipfile.ZIP_STORED) as bundle:  # workbooks are compressed already
            for f in sorted((out / "excel").glob("*/*.xlsx")):
                bundle.write(f, f"{f.parent.name}/{f.name}")
        upload(books, f"{prefix}/parts/{books.name}")
        upload(gz, f"{prefix}/parts/{gz.name}")


def unpack(gz: Path, to: Path) -> Path:
    with gzip.open(gz) as src, open(to, "wb") as dst:
        shutil.copyfileobj(src, dst)
    return to


def years_of(database: Path) -> list[str]:
    con = sqlite3.connect(f"file:{database}?mode=ro", uri=True)
    found = [y for (y,) in con.execute("SELECT DISTINCT substr(period, 1, 4) FROM report_filings ORDER BY 1")]
    con.close()
    return found


def merge(out: Path, prefix: str, parts: int, update: bool = False) -> None:
    out.mkdir(parents=True, exist_ok=True)
    keys = [f"{prefix}/parts/{name_of(n, update)}{end}" for n in range(parts) for end in (".db.gz", ".zip")]
    databases, years = [], defaultdict(list)
    for key in keys:
        f = out / key.rsplit("/", 1)[1]
        r2_storage.download_to(key, f)
        if f.suffix == ".zip":
            for name in zipfile.ZipFile(f).namelist():
                years[name[:4]].append((name, f))
        else:
            databases.append(unpack(f, f.with_suffix("")))
    whole, before, known = out / DATABASE, out / f"before-{DATABASE}", ""
    whole.unlink(missing_ok=True)
    try:
        r2_storage.download_to(f"{prefix}/{DATABASE}.gz", Path(f"{before}.gz"))
        unpack(Path(f"{before}.gz"), before)
    except Exception as e:  # noqa: BLE001 (the first run has none before it)
        if update:
            raise
        known = str(e)
    if update:
        shutil.copyfile(before, whole)
        banks = set().union(*(D.replace_banks(whole, db) for db in databases))
        print(f"read again: {', '.join(sorted(banks))}; every other bank as it was")
        for year in years_of(before):  # the workbooks of the other banks
            f = out / f"held-excel-{year}.zip"
            r2_storage.download_to(f"{prefix}/excel-{year}.zip", f)
            years[year] += [(name, f) for name in zipfile.ZipFile(f).namelist() if Path(name).stem.split("_")[0] not in banks]
    else:
        D.merge(whole, databases)
    print("\n".join(D.summary(whole)))
    con = sqlite3.connect(whole)
    stored, unread = (con.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in ("report_filings", "report_filings_unread"))
    con.close()
    print(f"{stored} filings stored, {unread} not read")
    if unread > MOST_UNREAD * (stored + unread):
        raise SystemExit("too many filings were not read; nothing uploaded, the parts are kept")
    try:
        if known:
            raise FileNotFoundError(known)
        print("\n".join(C.report(C.compare(before, whole))), flush=True)
    except Exception as e:  # noqa: BLE001 (a comparison must not stop a good dataset)
        print(f"::warning::no comparison with the dataset before: {e}", flush=True)
    print("\n".join([*C.gaps(whole), *C.column_gaps(whole), *C.own_columns(whole)]), flush=True)
    package(whole, out / f"{DATABASE}.gz")
    upload(out / f"{DATABASE}.gz", f"{prefix}/{DATABASE}.gz")
    for year, books in sorted(years.items()):
        path = out / f"excel-{year}.zip"
        with zipfile.ZipFile(path, "w", zipfile.ZIP_STORED) as bundle:
            for name, source in sorted(books):
                with zipfile.ZipFile(source) as z:
                    bundle.writestr(name, z.read(name))
        upload(path, f"{prefix}/{path.name}")
    state = status(whole)
    print("\n".join(summary(state)))
    (out / "status.json").write_text(json.dumps(state, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    upload(out / "status.json", f"{prefix}/status.json")
    (out / "tables").mkdir(exist_ok=True)
    for bank, lists in table_lists(whole, state).items():  # every table of every report, asked for when a report is opened
        path = out / "tables" / f"{bank}.json"
        path.write_text(json.dumps(lists, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        upload(path, f"{prefix}/tables/{path.name}")
    for key in keys:  # only now: until here a failed merge can be started again
        r2_storage.delete(key)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("step", choices=("part", "merge"))
    ap.add_argument("--prefix", required=True, help="R2 folder, e.g. state/report-tables")
    ap.add_argument("--shard", required=True, help="part/parts, as for build_note_dataset.py")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--update", action="store_true", help="the parts hold some banks; the others stay as the dataset in R2 has them")
    args = ap.parse_args()
    part, parts = map(int, args.shard.split("/"))
    put_part(args.out, args.prefix, part, args.update) if args.step == "part" else merge(args.out, args.prefix, parts, args.update)


if __name__ == "__main__":
    main()
