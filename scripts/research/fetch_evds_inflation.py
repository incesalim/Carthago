"""Fetch the EVDS inputs of the CPI forecast trial into flat files.

Read-only against EVDS; writes only to --out. Runs in GitHub Actions because the
EVDS key lives there. No D1, no R2, no snapshot.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from datetime import datetime
from pathlib import Path

import pandas as pd
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from src.scrapers import evds_client as evds  # noqa: E402

GROUP_NAME = re.compile(
    r"t[üu]ket[iı]c[iı] f[iı]yat|beklenti anket|kat[ıi]l[ıi]mc[ıi]lar[ıi] anket|"
    r"yurt i[çc]i [üu]retici|emtia|asgari [üu]cret|tar[ıi]m.*[üu]retici",
    re.I,
)
DAILY = {
    "TP.DK.USD.A": evds.FREQ_WORKDAY,
    "TP.DK.EUR.A": evds.FREQ_WORKDAY,
    "TP.APIFON4": evds.FREQ_WORKDAY,
    "TP.PY.P02.1H": evds.FREQ_WORKDAY,
    "TP.PY.P01.ON": evds.FREQ_WORKDAY,
    "TP.PY.P02.ON": evds.FREQ_WORKDAY,
}
WEEKLY = ["TP.TRY.MT06", "TP.KTFTUK", "TP.KTF17"]
MONTHLY = [
    "TP.TUKFIY2025.GENEL", "TP.FG.J0", "TP.BRENTPETROL.EUBP", "TP.RK.T1.Y",
    "TP.TUFE1YI.T1", "TP.DT.IT.FIY.D01.2010", "TP.TSANAYMT2021.BCD",
    "TP.HANEBEK.HAN14A", "TP.TIG08",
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
    ap.add_argument("--start", default="2003-01-01")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    end = datetime.now().strftime("%Y-%m-%d")

    meta: list[dict] = []
    try:
        groups = get("datagroups/mode=0&type=json")
        (out / "datagroups.json").write_text(json.dumps(groups, ensure_ascii=False))
    except Exception as ex:
        print(f"datagroups failed: {ex}")
        groups = []
    picked = [g for g in groups
              if GROUP_NAME.search(lower_tr(str(g.get("DATAGROUP_NAME", ""))))]
    codes = {g["DATAGROUP_CODE"]: g.get("DATAGROUP_NAME") for g in picked}
    for guess in ("bie_pkauo", "bie_tukfiy2025", "bie_fe25", "bie_feoktg25", "bie_tufe1yi"):
        codes.setdefault(guess, "(guess)")
    for g, name in codes.items():
        try:
            rows = get(f"serieList/type=json&code={g}")
        except Exception as ex:
            print(f"  serieList {g} ({name}) failed: {ex}")
            continue
        print(f"  {g}: {name} — {len(rows)} series")
        for r in rows:
            meta.append({"group": g, "group_name": name, **r})
        time.sleep(0.2)
    (out / "series_meta.json").write_text(json.dumps(meta, ensure_ascii=False))

    jobs: dict[str, int | None] = {c: evds.FREQ_MONTHLY for c in MONTHLY}
    big: dict[str, int] = {}
    for m in meta:
        big[m["group"]] = big.get(m["group"], 0) + 1
    for m in meta:
        # A group with hundreds of item-level series is catalogue only.
        if big[m["group"]] <= 90 and m.get("SERIE_CODE"):
            jobs.setdefault(m["SERIE_CODE"], evds.FREQ_MONTHLY)
    print(f"{len(jobs)} monthly series to fetch", flush=True)

    frames = []
    fail = []
    for code, freq in jobs.items():
        try:
            df = evds._fetch_one(code, evds._to_evds_date(a.start), evds._to_evds_date(end), freq, "avg")
            df = df.dropna(subset=["value"])
            if df.empty:
                fail.append((code, "empty"))
            else:
                frames.append(df.assign(code=code))
        except Exception as ex:
            fail.append((code, str(ex)[:120].replace(evds.API_KEY or "\0", "***")))
        time.sleep(0.1)
    for code, freq in {**DAILY, **{c: evds.FREQ_WEEKLY for c in WEEKLY}}.items():
        try:
            df = evds.fetch_series(code, a.start, end, freq, cache=False).dropna(subset=["value"])
            frames.append(df.assign(code=code))
        except Exception as ex:
            fail.append((code, str(ex)[:120]))
    d = pd.concat(frames, ignore_index=True)
    d["date"] = d["date"].dt.strftime("%Y-%m-%d")
    d.to_csv(out / "evds_long.csv.gz", index=False)
    s = d.groupby("code").agg(n=("value", "size"), first=("date", "min"), last=("date", "max"))
    s.to_csv(out / "coverage.csv")
    print(s.to_string())
    print("FAILED:", *fail, sep="\n  ")
    return 0


if __name__ == "__main__":
    sys.exit(main())
