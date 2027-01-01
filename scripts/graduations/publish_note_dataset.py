#!/usr/bin/env python
"""The dataset of `build_note_dataset.py` → R2, in parts and then as one.

    python scripts/graduations/publish_note_dataset.py part  --prefix state/report-tables --shard 2/8 --out <dir>
    python scripts/graduations/publish_note_dataset.py merge --prefix state/report-tables --shard 0/8 --out <dir>

`build-report-dataset.yml` reads the banks in parts on several machines. Each
puts its part under `<prefix>/parts/`; `merge` makes `bank_report_tables.db.gz`,
one `excel-<year>.zip` a year and `status.json` of them and removes the parts.
`/admin/coverage` shows `status.json`: every report, read right, in doubt or not
read. What is read otherwise than in the dataset it replaces goes to the log
(`note_table_changes.py`). Every upload is read back and compared. The parts pass
through R2 because this repository is public and so are its Actions artifacts.
Never D1.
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


def put_part(out: Path, prefix: str, part: int) -> None:
    with tempfile.TemporaryDirectory() as scratch:
        gz, books = Path(scratch) / f"part-{part}.db.gz", Path(scratch) / f"part-{part}.zip"
        package(out / DATABASE, gz)
        with zipfile.ZipFile(books, "w", zipfile.ZIP_STORED) as bundle:  # workbooks are compressed already
            for f in sorted((out / "excel").glob("*/*.xlsx")):
                bundle.write(f, f"{f.parent.name}/{f.name}")
        upload(books, f"{prefix}/parts/{books.name}")
        upload(gz, f"{prefix}/parts/{gz.name}")


def merge(out: Path, prefix: str, parts: int) -> None:
    out.mkdir(parents=True, exist_ok=True)
    keys = [f"{prefix}/parts/part-{n}{end}" for n in range(parts) for end in (".db.gz", ".zip")]
    databases, years = [], defaultdict(list)
    for key in keys:
        f = out / key.rsplit("/", 1)[1]
        r2_storage.download_to(key, f)
        if f.suffix == ".zip":
            for name in zipfile.ZipFile(f).namelist():
                years[name[:4]].append((name, f))
        else:
            with gzip.open(f) as src, open(f.with_suffix(""), "wb") as dst:
                shutil.copyfileobj(src, dst)
            databases.append(f.with_suffix(""))
    whole = out / DATABASE
    whole.unlink(missing_ok=True)
    D.merge(whole, databases)
    print("\n".join(D.summary(whole)))
    con = sqlite3.connect(whole)
    stored, unread = (con.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in ("report_filings", "report_filings_unread"))
    con.close()
    print(f"{stored} filings stored, {unread} not read")
    if unread > MOST_UNREAD * (stored + unread):
        raise SystemExit("too many filings were not read; nothing uploaded, the parts are kept")
    before = out / f"before-{DATABASE}"
    try:
        r2_storage.download_to(f"{prefix}/{DATABASE}.gz", f"{before}.gz")
        with gzip.open(f"{before}.gz") as src, open(before, "wb") as dst:
            shutil.copyfileobj(src, dst)
        print("\n".join(C.report(C.compare(before, whole))), flush=True)
    except Exception as e:  # noqa: BLE001 (the first run has none before it; a comparison must not stop a good dataset)
        print(f"::warning::no comparison with the dataset before: {e}", flush=True)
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
    args = ap.parse_args()
    part, parts = map(int, args.shard.split("/"))
    put_part(args.out, args.prefix, part) if args.step == "part" else merge(args.out, args.prefix, parts)


if __name__ == "__main__":
    main()
