"""TEMPORARY read-only probe body (branch only): TCMB/TÜİK company accounts by size, printed to the log."""
import io, time
from concurrent.futures import ThreadPoolExecutor
import openpyxl, requests
B = "https://www3.tcmb.gov.tr/sektor/dosyalar/tr/"
SEC = "TUM A C F G H I J K N 10 13 14 22 25 28 31 41 42 43 46 47 49 55 56".split()
KIND = "BIL GEL KARTIL RISK YAPISAL".split()
OLC = "GENEL MIKRO KUCUK ORTA BUYUK".split()
def one(n):
    err = None
    for _ in range(3):
        try:
            r = requests.get(B + n + ".xlsx", timeout=40, headers={"User-Agent": "Mozilla/5.0"})
            if r.status_code == 404: return n, None, "404"
            r.raise_for_status()
            wb = openpyxl.load_workbook(io.BytesIO(r.content), data_only=True)
            return n, [(ws.title, [["" if c is None else (f"{c:.10g}" if isinstance(c, (int, float)) else " ".join(str(c).split())) for c in row] for row in ws.iter_rows(values_only=True)]) for ws in wb], None
        except Exception as e:
            err = f"{type(e).__name__} {str(e)[:80]}"; time.sleep(1)
    return n, None, err
with ThreadPoolExecutor(8) as ex:
    for n, sh, err in ex.map(one, [f"{s}_{k}_{o}" for s in SEC for k in KIND for o in OLC]):
        if err: print("X", n, err, sep="\t", flush=True); continue
        for t, rows in sh:
            for r in rows:
                while r and r[-1] == "": r.pop()
                if r: print("R", n, t, *r, sep="\t", flush=True)
