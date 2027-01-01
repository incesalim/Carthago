"""Fetch the EVDS inputs of the CPI forecast trial into flat files.

Read-only against EVDS; writes only to --out. Runs in GitHub Actions because the
EVDS key lives there. No D1, no R2, no snapshot.
"""
from __future__ import annotations

import argparse
import base64
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import pandas as pd
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from src.scrapers import evds_client as evds  # noqa: E402

GROUP_NAME = re.compile(r"altın|petrol|[öo]zel kapsaml|t[üu]ket[iı]c[iı] f[iı]yat endeks|katılımcıları anket|yurt içi üretici", re.I)
SERIES_GROUPS = ("bie_mkaltytl", "bie_pkauo", "bie_tukfiyagrlk", "bie_yuiufe", "bie_tukfiyarnd")
CPI_OLD = [f"TP.FG.J{i:02d}" for i in range(1, 13)]
CPI_NEW = [f"TP.TUKFIY2025.{i:02d}" for i in range(1, 14)]
SPECIAL = [f"TP.FE25.OKTG{i:02d}" for i in range(1, 30)]
SURVEY = [f"TP.PKAUO.S01.{x}.U" for x in "ABCDEFGI"] + [f"TP.PKAUO.S05.{x}.U" for x in "ABC"]
WEIGHTS = [f"TP.TUKFIYAGRLK.{i:02d}" for i in range(1, 14)]
DAILY = {
    "TP.DK.USD.A": evds.FREQ_WORKDAY,
    "TP.DK.EUR.A": evds.FREQ_WORKDAY,
    "TP.APIFON4": evds.FREQ_WORKDAY,
    "TP.PY.P02.1H": evds.FREQ_WORKDAY,
    "TP.PY.P01.ON": evds.FREQ_WORKDAY,
    "TP.PY.P02.ON": evds.FREQ_WORKDAY,
    "TP.BRENTPETROL.EUBP": evds.FREQ_WORKDAY,
}
WEEKLY = ["TP.TRY.MT06", "TP.KTFTUK", "TP.KTF17"]
MONTHLY = [
    "TP.TUKFIY2025.GENEL", "TP.FG.J0", "TP.BRENTPETROL.EUBP", "TP.RK.T1.Y",
    "TP.DT.IT.FIY.D01.2010", "TP.TSANAYMT2021.BCD",
    "TP.GENENDEKS.T1",
    # Domestic PPI: the TP.TUFE1YI.* family answers 400 since Dec 2026.
    "TP.MK.KUL.YTL",  # gold bullion, TL/gr
    "TP.YURTICIUFE.BE36", "TP.YURTICIUFE.C", "TP.YURTICIUFE.C10", "TP.YURTICIUFE.D",
]


def lower_tr(s: str) -> str:
    return s.replace("İ", "i").replace("I", "ı").lower()


def get(path: str):
    r = requests.get(f"{evds.BASE_URL}/{path}", headers=evds.HEADERS, timeout=60)
    print(f"GET {path[:90]} -> {r.status_code} {len(r.content)}b", flush=True)
    r.raise_for_status()
    return r.json()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--emit", action="store_true", help="also print the data to the log")
    ap.add_argument("--start", default="2003-01-01")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    end = datetime.now().strftime("%Y-%m-%d")

    try:
        groups = get("datagroups/mode=0&type=json")
        (out / "datagroups.json").write_text(json.dumps(groups, ensure_ascii=False))
    except Exception as ex:
        print(f"datagroups failed: {ex}")
        groups = []
    picked = [g for g in groups
              if GROUP_NAME.search(lower_tr(str(g.get("DATAGROUP_NAME", ""))))]
    for g in picked:
        print("GROUP", g["DATAGROUP_CODE"], "|", g.get("DATAGROUP_NAME"))
    for g in SERIES_GROUPS:
        try:
            rows = get(f"serieList/type=json&code={g}")
        except Exception as ex:
            print(f"  serieList {g} failed: {ex}")
            continue
        for r in rows[:40]:
            print("META", g, r.get("SERIE_CODE"), "|", r.get("SERIE_NAME"), "|", r.get("START_DATE"))

    # Annual series carry a bare year, which the shared date parser drops.
    weights = get(f"series={'-'.join(WEIGHTS)}&startDate=01-01-2005&endDate={evds._to_evds_date(end)}&type=json")
    print("WEIGHTS " + json.dumps(weights.get("items", [])[:40]))

    jobs = [(c, evds.FREQ_MONTHLY) for c in MONTHLY + CPI_OLD + CPI_NEW + SPECIAL + SURVEY]
    jobs += list(DAILY.items()) + [(c, evds.FREQ_WEEKLY) for c in WEEKLY]
    fail = []

    def one(job):
        code, freq = job
        name = f"{code}@D" if code in MONTHLY and freq == evds.FREQ_WORKDAY else code
        err = "empty"
        for start in (a.start, "2005-01-01", "2010-01-01"):
            try:
                if freq == evds.FREQ_MONTHLY:
                    df = evds._fetch_one(code, evds._to_evds_date(start), evds._to_evds_date(end), freq, "avg")
                else:
                    df = evds.fetch_series(code, start, end, freq, cache=False)
                df = df.dropna(subset=["value"])
                if not df.empty:
                    return df.assign(code=name)
            except Exception as ex:
                err = str(ex)[:60]
            time.sleep(0.3)
        fail.append((code, err))
        return None

    with ThreadPoolExecutor(4) as pool:
        frames = [f for f in pool.map(one, jobs) if f is not None]
    d = pd.concat(frames, ignore_index=True)
    d["date"] = d["date"].dt.strftime("%Y-%m-%d")
    d.to_csv(out / "evds_long.csv.gz", index=False)
    s = d.groupby("code").agg(n=("value", "size"), first=("date", "min"), last=("date", "max"))
    print(s.to_string())
    print("FAILED:", *fail, sep="\n  ")
    if a.emit:
        # The job log is readable where the artifact store is not.
        blob = base64.b64encode((out / "evds_long.csv.gz").read_bytes()).decode()
        for i in range(0, len(blob), 4000):
            print("B64 " + blob[i:i + 4000])
    return 0


if __name__ == "__main__":
    sys.exit(main())
