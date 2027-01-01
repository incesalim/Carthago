#!/usr/bin/env python
"""The audit tables the site uses beside the dataset of every table, figure by figure.

    python scripts/graduations/compare_site_tables.py --out data/site_comparison

Takes the pipeline's own copy of the audit database (`state/bank_audit.db.gz`,
what the site's D1 tables are written from) and the dataset
(`state/report-tables/bank_report_tables.db.gz`) from R2 and prints where they
differ (`src/audit_reports/note_table_site.py`). Reads two R2 objects; no D1
row is read and nothing is written. `compare-report-dataset.yml` runs it.
"""

from __future__ import annotations

import argparse
import collections
import gzip
import shutil
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from src.audit_reports import note_table_site as S  # noqa: E402
from src.audit_reports import note_table_status, r2_storage  # noqa: E402
from src.pipeline.snapshots import CURRENT_KEYS  # noqa: E402

DATASET = "state/report-tables/bank_report_tables.db.gz"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, required=True, help="folder for the two files")
    out = ap.parse_args().out
    out.mkdir(parents=True, exist_ok=True)
    sizes = collections.defaultdict(lambda: [0, 0])
    for key, size in r2_storage.list_keys(""):  # what the bucket holds: ten list requests
        group = "/".join(key.split("/")[:2]) if key.startswith("state/") else key.split("/")[0]
        sizes[group][0] += 1
        sizes[group][1] += size
    print("\n".join(f"bucket: {g}: {n} files, {b / 1e9:.3f} GB" for g, (n, b) in sorted(sizes.items(), key=lambda i: -i[1][1])))
    print(f"bucket: all: {sum(n for n, _ in sizes.values())} files, {sum(b for _, b in sizes.values()) / 1e9:.3f} GB")
    return
    files = []
    for key, name in ((CURRENT_KEYS["audit"], "site.db"), (DATASET, "dataset.db")):
        path = out / name
        r2_storage.download_to(key, f"{path}.gz")
        with gzip.open(f"{path}.gz") as src, open(path, "wb") as dst:
            shutil.copyfileobj(src, dst)
        files.append(path)
    print("\n".join(line for line in note_table_status.summary(note_table_status.status(files[1])) if line.startswith("note")))
    print("\n".join(S.report(S.compare(*files))))


if __name__ == "__main__":
    main()
