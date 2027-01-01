"""TEMPORARY read-only probe body (branch only): TCMB/TÜİK company accounts by size, printed to the log."""
import io, time
from concurrent.futures import ThreadPoolExecutor
import openpyxl, requests
B = "https://www3.tcmb.gov.tr/sektor/dosyalar/tr/"
N = "14_BIL_KUCUK 14_BIL_ORTA 14_GEL_ORTA 56_BIL_KUCUK 56_GEL_KUCUK 43_BIL_KUCUK 43_GEL_KUCUK 43_BIL_MIKRO 43_GEL_MIKRO 49_BIL_ORTA 49_GEL_ORTA G_GEL_MIKRO I_BIL_KUCUK I_BIL_MIKRO I_GEL_BUYUK G_BIL_GENEL 43_KARTIL_KUCUK 14_KARTIL_KUCUK 46_KARTIL_KUCUK 10_BIL_KUCUK 10_GEL_KUCUK 10_KARTIL_KUCUK".split()
T0 = time.time()
def one(n):
    err = None
    for i in range(6):
        if time.time() - T0 > 420: return n, None, err or "TIME"
        try:
            r = requests.get(B + n + ".xlsx", timeout=(8, 20), headers={"User-Agent": "Mozilla/5.0"})
            if r.status_code == 404: return n, None, "404"
            r.raise_for_status()
            wb = openpyxl.load_workbook(io.BytesIO(r.content), data_only=True)
            return n, [(ws.title, [["" if c is None else (f"{c:.10g}" if isinstance(c, (int, float)) else " ".join(str(c).split())) for c in row] for row in ws.iter_rows(values_only=True)]) for ws in wb], None
        except Exception as e:
            err = type(e).__name__; time.sleep(1 + i)
    return n, None, err
with ThreadPoolExecutor(5) as ex:
    for n, sh, err in ex.map(one, N):
        if err and sh is None: print("X", n, err, sep="\t", flush=True); continue
        for t, rows in sh:
            for r in rows:
                while r and r[-1] == "": r.pop()
                if r: print("R", n, t, *r, sep="\t", flush=True)
