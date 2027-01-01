"""TEMPORARY read-only probe body (branch only): EVDS catalogue search."""
import os, re, sys, time
from concurrent.futures import ThreadPoolExecutor
import requests
B = "https://evds3.tcmb.gov.tr/igmevdsms-dis"
H = {"key": os.environ["EVDS_API_KEY"], "User-Agent": "carthago/1.0", "Accept": "application/json"}
def get(p):
    err = None
    for _ in range(2):
        try:
            r = requests.get(B + p, headers=H, timeout=45)
            if r.ok:
                return r.json()
            err = r.status_code
        except Exception as e:
            err = type(e).__name__
        time.sleep(1)
    print("FAIL", p, err, flush=True); return []
cats = get("/categories/type=json")
print("CATS", len(cats), flush=True)
for c in cats: print("C", c.get("CATEGORY_ID"), c.get("TOPIC_TITLE_TR"), sep="\t", flush=True)
ids = [c.get("CATEGORY_ID") for c in cats]
rx = re.compile(r"kobi|çek|senet|şirket|eğilim|yönelim|güven|ciro|faiz oran|bilan|ölçek|kapasite|perakende|ücret|işgücü maliyet|kurulan", re.I)
with ThreadPoolExecutor(4) as ex:
    G = [x for r in ex.map(lambda i: get(f"/datagroups/mode=2&code={int(float(i))}&type=json"), ids) for x in r]
print("GROUPS", len(G), flush=True)
for x in G: print("G", x.get("DATAGROUP_CODE"), x.get("DATAGROUP_NAME"), x.get("FREQUENCY_STR"), x.get("START_DATE"), x.get("END_DATE"), sep="\t", flush=True)
hit = [x["DATAGROUP_CODE"] for x in G if rx.search(x.get("DATAGROUP_NAME") or "")]
with ThreadPoolExecutor(4) as ex:
    for c, L in zip(hit, ex.map(lambda c: get(f"/serieList/type=json&code={c}"), hit)):
        for s in L: print("S", c, s.get("SERIE_CODE"), s.get("SERIE_NAME"), s.get("START_DATE"), s.get("END_DATE"), sep="\t", flush=True)
