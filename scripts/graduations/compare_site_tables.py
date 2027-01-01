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
import re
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
    sizes = collections.defaultdict(lambda: [0, 0, "9999", ""])
    pages = r2_storage.get_client().get_paginator("list_objects_v2").paginate(Bucket=r2_storage._bucket())
    for o in (o for page in pages for o in page.get("Contents", ())):  # about thirty list requests
        parts = o["Key"].split("/")
        day = o["LastModified"].strftime("%Y-%m-%d")
        if parts[0] == "document-corpus":
            groups = [f"corpus kind {parts[2] if len(parts) > 2 else '-'}/{re.sub('[0-9a-f]{8,}|[0-9]+', '#', '/'.join(parts[3:]))[-60:]}", f"corpus month {day[:7]}"]
        elif parts[:2] == ["state", "checkpoints"]:
            groups = [f"checkpoint {re.sub('[0-9a-f]{8,}|[0-9]+', '#', '/'.join(parts[2:]))[-70:]}", f"checkpoint month {day[:7]}"]
        elif parts[0] == "state":
            groups = [f"state {'/'.join(parts[1:])[-70:]}"]
        else:
            groups = [parts[0] if parts[0] in ("superseded", "backups") else "report PDFs"]
        for g in groups:
            x = sizes[g]
            x[0], x[1], x[2], x[3] = x[0] + 1, x[1] + o["Size"], min(x[2], day), max(x[3], day)
    print("\n".join(f"bucket: {b / 1e9:.3f} GB, {n} files, {a} to {z}: {g}" for g, (n, b, a, z) in sorted(sizes.items(), key=lambda i: -i[1][1])[:120]))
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
