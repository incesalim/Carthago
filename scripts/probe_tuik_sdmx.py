"""TEMPORARY read-only probe body (branch only): EVDS pull for the SME report."""
import os, sys, time
from concurrent.futures import ThreadPoolExecutor
import requests
B = "https://evds3.tcmb.gov.tr/igmevdsms-dis"
H = {"key": os.environ["EVDS_API_KEY"], "User-Agent": "carthago/1.0", "Accept": "application/json"}
def get(p):
    err = None
    for _ in range(3):
        try:
            r = requests.get(B + p, headers=H, timeout=45)
            if r.ok: return r.json()
            err = r.status_code
        except Exception as e: err = type(e).__name__
        time.sleep(1)
    print("FAIL", p[:200], err, sep="\t", flush=True); return []
A = "3001 3051 3086 1122 1001 1057 5001 5009 5016 5015 5010 5020 5039 5051 5050 b16a b15a c03a c02a y01a d02e d02f d02a d02b d02c d01d a01a a03a a02a b02a b14a b01a b13a tpn ypgn ypn tga tpgn".split()
L = [f"bie_sekbil{x}" for x in A] + [f"bie_sekbila{x}" for x in A]
S = {}
with ThreadPoolExecutor(5) as ex:
    for g, l in zip(L, ex.map(lambda c: get(f"/serieList/type=json&code={c}"), L)):
        S[g] = [s["SERIE_CODE"] for s in l]
        pass
def pull(codes, start, tag):
    parts = [codes[i:i+8] for i in range(0, len(codes), 8)]
    yrs = [(f"01-01-{y}", f"31-12-{y+3}") for y in range(start, 2027, 4)]
    def one(a):
        c, (s, e) = a
        return c, get("/series=" + "-".join(c) + f"&startDate={s}&endDate={e}&type=json")
    out = {}
    with ThreadPoolExecutor(5) as ex:
        for c, j in ex.map(one, [(p, y) for p in parts for y in yrs]):
            for it in (j or {}).get("items", []) if isinstance(j, dict) else []:
                for k in c:
                    v = it.get(k.replace(".", "_"))
                    if v not in (None, "", "null"): out.setdefault(k, []).append(f"{it['Tarih']}={v}")
    for k in codes: print("V", tag, k, " ".join(out.get(k, ["NONE"])), sep="\t", flush=True)

SEC = "GENEL C F G H I 10 13 14 25 41 43 46 47 49 55 56".split()
old = [c for g in S for c in S[g] if g.startswith("bie_sekbil") and not g.startswith("bie_sekbila") and c.rsplit(".",1)[-1] in SEC]
o2 = ["bie_sekbila01a","bie_sekbila02a","bie_sekbila03a"]
new = [c for g in S for c in S[g] if g.startswith("bie_sekbila") and g not in o2 and c.rsplit(".",1)[-1] in SEC]
old += [c for g in o2 if g in S for c in S[g] if c.rsplit(".",1)[-1] in SEC]
print("N", len(old), len(new), flush=True)
pull(sorted(set(old)), 2018, "SO"); pull(sorted(set(new)), 2022, "SN")
