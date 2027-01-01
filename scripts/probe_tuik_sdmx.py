"""TEMPORARY read-only probe body (branch only): TCMB/TÜİK company accounts by size, printed to the log."""
import io, time
from concurrent.futures import ThreadPoolExecutor
import openpyxl, requests
B = "https://www3.tcmb.gov.tr/sektor/dosyalar/tr/"
O = "MIKRO KUCUK ORTA BUYUK GENEL".split()
N = [f"{s}_{k}_{o}" for s in "C G F H I".split() for k in "BIL GEL KARTIL RISK".split() for o in O]
N += [f"{s}_{k}_{o}" for s in "14 25 46 47 49 56 41 43 10".split() for k in "KARTIL BIL GEL".split() for o in "KUCUK MIKRO ORTA".split()]
N += [f"{s}_RISK_{o}" for s in "A B D E J K M N O Q R S T".split() for o in O[:4]]
T0 = time.time()
def one(n):
    err = None
    for i in range(6):
        if time.time() - T0 > 840: return n, None, err or "TIME"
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
