"""Read-only: show the NPL capture of TSKB 2026Q3 unco (branch diagnostic)."""
import sys, os, tempfile
sys.path.insert(0, os.getcwd())
import fitz
from src.audit_reports import r2_storage
from src.audit_reports.extractor import extract
from src.audit_reports.source_capture import capture_pdf
t, p, k = "TSKB", "2026Q3", "unconsolidated"
dest = os.path.join(tempfile.gettempdir(), f"{t}_{p}_{k}.pdf")
r2_storage.download_to(r2_storage.make_key(t, p, k), dest)
rep = extract(dest, only={"npl_movement"})
c = capture_pdf(dest, report=rep, lanes=["npl_movement"])["npl_movement"]
print("PAGES", c.source_pages)
for l in c.lines:
    print(f"LINE p{l.source_page} {l.line_order:3d} d={int(l.is_data_row)} k={l.mapped_key} | {l.line_text[:150]}")
for r in getattr(rep, "npl_movement", []) or []:
    print("ROW", r)
