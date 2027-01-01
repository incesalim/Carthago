"""TEMPORARY read-only probe body (branch only): EVDS catalogue search + TÜİK flows."""
import json, os, re, sys, time
from pathlib import Path
import requests
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
B = "https://evds3.tcmb.gov.tr/igmevdsms-dis"
H = {"key": os.environ["EVDS_API_KEY"], "User-Agent": "carthago/1.0", "Accept": "application/json"}
def get(p):
    for _ in range(3):
        try:
            r = requests.get(B + p, headers=H, timeout=60)
            if r.ok:
                return r.json()
            err = r.status_code
        except Exception as e:
            err = type(e).__name__
        time.sleep(1)
    print("FAIL", p, err); return []
g = get("/datagroups/mode=0&type=json")
print("GROUPS", len(g))
rx = re.compile(r"kobi|çek|senet|şirket|eğilim|yönelim|güven|ciro|faiz oran|sektör bilan|ölçek|kapasite|perakende|beklenti|asgari|ücret|işgücü maliyet|konkordato|iflas", re.I)
hit = []
for x in g:
    c, n = x.get("DATAGROUP_CODE"), x.get("DATAGROUP_NAME", "")
    print("G", c, n, x.get("FREQUENCY_STR"), x.get("START_DATE"), x.get("END_DATE"), sep="\t")
    if rx.search(n):
        hit.append(c)
for c in hit:
    for s in get(f"/serieList/type=json&code={c}"):
        print("S", c, s.get("SERIE_CODE"), s.get("SERIE_NAME"), s.get("START_DATE"), s.get("END_DATE"), sep="\t")
    time.sleep(.1)
