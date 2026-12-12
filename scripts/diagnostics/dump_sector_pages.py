"""Read-only: run the loans_by_sector extract + capture on named R2 PDFs (branch diagnostic)."""
import sys, os, tempfile
sys.path.insert(0, os.getcwd())
from src.audit_reports import r2_storage
from src.audit_reports.extractor import extract
from src.audit_reports.source_capture import capture_pdf
for t, p, k in [("GARAN", "2026Q3", "unconsolidated"), ("TSKB", "2026Q3", "consolidated"),
                ("TSKB", "2026Q3", "unconsolidated"), ("GARAN", "2026Q2", "unconsolidated"),
                ("TSKB", "2026Q2", "consolidated"), ("TSKB", "2025Q4", "consolidated")]:
    dest = os.path.join(tempfile.gettempdir(), f"{t}_{p}_{k}.pdf")
    r2_storage.download_to(r2_storage.make_key(t, p, k), dest)
    rep = extract(dest, only={"loans_by_sector"})
    c = capture_pdf(dest, report=rep, lanes=["loans_by_sector"])["loans_by_sector"]
    rows = getattr(rep, "loans_by_sector", []) or []
    print(f"RESULT {t} {p} {k} parsed={len(rows)} pages={c.source_pages} "
          f"data_rows={sum(1 for l in c.lines if l.is_data_row)}")
