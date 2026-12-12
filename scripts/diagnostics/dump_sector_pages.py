"""Read-only: print sector-capture pages and the loans_by_sector parse for named R2 PDFs."""
import sys, os, tempfile
sys.path.insert(0, os.getcwd())
import fitz
from src.audit_reports import r2_storage
from src.audit_reports.extractor import extract
targets = [("GARAN", "2026Q3", "unconsolidated", [28, 29, 81, 82, 110, 111]),
           ("TSKB", "2026Q3", "consolidated", [72, 73, 74, 75]),
           ("TSKB", "2026Q3", "unconsolidated", [67, 68, 69, 70])]
for t, p, k, pages in targets:
    key = r2_storage.make_key(t, p, k)
    dest = os.path.join(tempfile.gettempdir(), f"{t}_{p}_{k}.pdf")
    r2_storage.download_to(key, dest)
    doc = fitz.open(dest)
    print(f"##### {t} {p} {k} pages={len(doc)}")
    for n in pages:
        print(f"=== PAGE {n}")
        words = doc[n - 1].get_text("words")
        lines = {}
        for w in words:
            lines.setdefault((w[5], w[6]), []).append(w)
        for (b, l), ws in sorted(lines.items(), key=lambda kv: (round(kv[1][0][1]), kv[1][0][0])):
            print(f"{ws[0][1]:6.1f} {ws[0][0]:6.1f} | " + " ".join(w[4] for w in ws))
    rep = extract(dest, only={"loans_by_sector"})
    rows = getattr(rep, "loans_by_sector", []) or []
    print(f"--- extractor rows: {len(rows)}")
    for r in rows[:40]:
        print("   ", r)
