"""Read-only: full load + revalidate named R2 PDFs in a scratch db (branch diagnostic)."""
import sys, os, sqlite3, tempfile
sys.path.insert(0, os.getcwd())
from src.audit_reports import r2_storage, schema, loader
from scripts.revalidate_audit_db import revalidate_partition
for t, p, k in [("GARAN", "2026Q3", "unconsolidated"), ("TSKB", "2026Q3", "consolidated"),
                ("TSKB", "2026Q3", "unconsolidated")]:
    dest = os.path.join(tempfile.gettempdir(), f"{t}_{p}_{k}.pdf")
    r2_storage.download_to(r2_storage.make_key(t, p, k), dest)
    db = tempfile.mktemp(suffix=".db")
    with sqlite3.connect(db) as c:
        schema.init_schema(c)
    loader.load_pdf(db, t, p, k, dest)
    with sqlite3.connect(db) as c:
        res = revalidate_partition(c, t, p, k)
    print(f"RESULT {t} {p} {k} " + " ".join(f"{n}:{r.passed}/{r.failed}" for n, r in res.items()))
    for n, r in res.items():
        for f in r.failures[:5]:
            print(f"FAIL {t} {p} {k} {n} {f}")
