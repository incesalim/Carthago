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
L = [f"bie_sekbil{x}" for x in A] + [f"bie_sekbila{x}" for x in A] + ["bie_iyabgs2s", "bie_iyabgs4s", "bie_pkauo", "bie_enfbek"]
S = {}
with ThreadPoolExecutor(5) as ex:
    for g, l in zip(L, ex.map(lambda c: get(f"/serieList/type=json&code={c}"), L)):
        S[g] = [s["SERIE_CODE"] for s in l]
        for s in l: print("S", g, s.get("SERIE_CODE"), s.get("SERIE_NAME"), sep="\t", flush=True)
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
W = "TP.KTF17 TP.KTF18 TP.KTF17.EUR TP.KTF17.USD TP.TRY.MT06".split()
M = ("TP.BTO1 TP.BTO2 TP.BTO3 TP.BTO4 TP.AC2.TOP.A TP.AC2.LTD.A TP.AC2.ANO.A TP.KAP2.TOP.A TP.KAP2.LTD.A TP.KAP2.ANO.A TP.TUKFIY2025.GENEL TP.YURTICIUFE.BE36 TP.YURTICIUFE.D35 "
     "TP.RK.T1.Y TP.GY1.N2.MA TP.KKO.MA TP.BKR.TRY.1 TP.BKR.TRY.KTF18 TP.BKR.EUR.1 TP.TSANAYMT2021.BCD TP.MEA.TOPLAM.TIG08 TP.PKAUO.S01.D.U TP.PKAUO.S01.I.U TP.PKAUO.S01.E.U").split()
D = "TP.DK.USD.A TP.DK.EUR.A TP.PY.P02.1H TP.APIFON4".split()
Q = [f"TP.BKEA.S{i:03d}" for i in (1,2,3,16,17,18,19,20,22,23,24,25,26,31,32,34,35,41,43,50)] + "TP.GSYIH20.CY.B1GQ TP.GSYIH20.BY.B1GQ TP.GSYIH40.IFC.C TP.GSYIH40.IFC.F TP.GSYIH40.IFC.GTI".split()
pull(W, 2019, "W"); pull(M, 2017, "M"); pull(Q, 2017, "Q")
# günlükler yıl yıl
for y in range(2019, 2027):
    j = get("/series=" + "-".join(D) + f"&startDate=01-01-{y}&endDate=31-12-{y}&type=json")
    for k in D:
        by = {}
        for it in j.get("items", []) if isinstance(j, dict) else []:
            v = it.get(k.replace(".", "_"))
            if v not in (None, "", "null"): by.setdefault(it["Tarih"][3:], []).append(float(v))
        print("V", "D", k, " ".join(f"{m}={sum(v)/len(v):.4f}/{v[-1]}" for m, v in by.items()), sep="\t", flush=True)
pull(S["bie_iyabgs2s"], 2017, "I2"); pull(S["bie_iyabgs4s"], 2017, "I4"); pull(S["bie_pkauo"], 2023, "P"); pull(S["bie_enfbek"], 2021, "E")
