"""This month's fresh fruit and vegetable CPI from daily wholesale prices.

Source: İzmir Metropolitan Municipality open data, daily market-hall prices,
2006 to today. Specification fixed before the first score (2027-01-01):

  index     per product, month-to-date mean (last quote held for the rest of the
            month) against last month's mean, in logs, clipped at +-100; averaged
            within a product family (tomatoes, peppers ...), then within TÜİK's
            five-digit class, then across classes with TÜİK's weights
  equation  fresh CPI of month t on the index at day d of t, last month's full
            index, its own lags and 12-month pace, headline pace, month effects;
            same estimator as the block equations
  use       replaces the block equation in month t only; later months still
            come from the block equation, fed with the new starting point
Training uses the index as it stood on day d of every past month.
"""
from __future__ import annotations

import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
from cpi_detail_model import Detail, Reg, assumptions, lagmean, load
from cpi_forecast_trial import dm

CLASS = {
    "01161": "MUZ AVAKADO ANANAS MANGO INCIR PITAHAYA", "01162": "PORTAKAL MANDALINA LIMON GREYFURT",
    "01163": "ELMA ARMUT AYVA KAYISI SEFTALI NEKTARIN ERIK KIRAZ VISNE MALTA",
    "01164": "CILEK UZUM", "01165": "KARPUZ KAVUN NAR KIVI CENNET",
    "01171": "MARUL LAHANA ISPANAK BROKOLI KARNABAHAR PAZI SEMIZ Y.ROKA Y.DEREOTU Y.MAYDONOZ Y.NANE Y.TERE",
    "01172": "DOMATES BIBER SALATALIK PATLICAN KABAK BAMYA", "01173": "FASULYE BEZELYE BARBUNYA BAKLA BORULCE",
    "01174": "SOGAN SARIMSAK HAVUC MANTAR PIRASA KEREVIZ TURP PANCAR ENGINAR", "01175": "PATATES",
}
FAMILY = {f: c for c, fs in CLASS.items() for f in fs.split()}


def index(hal: pd.DataFrame, w: pd.Series, day: int) -> pd.Series:
    h = hal.copy()
    h["family"] = h["name"].str.split(r"[ (]").str[0]
    h = h[h.family.isin(FAMILY)]
    h = h.groupby(["date", "name", "family"])["p"].mean().reset_index()
    h["m"] = h.date.dt.to_period("M")
    full = h.groupby(["name", "m"])["p"].mean()
    q = h[h.date.dt.day <= day].sort_values("date").groupby(["name", "family", "m"])["p"].agg(["mean", "last", "size"]).reset_index()
    share = (q["size"] / 25).clip(upper=1.0) if day < 28 else 1.0
    q["now"] = share * q["mean"] + (1 - share) * q["last"]
    q["prev"] = full.reindex(pd.MultiIndex.from_arrays([q.name, q.m - 1])).to_numpy()
    q = q.dropna(subset=["prev"])
    q = q[(q.now > 0) & (q.prev > 0)]
    q["d"] = (100 * np.log(q.now / q.prev)).clip(-100, 100)
    fam = q.groupby(["m", "family"])["d"].mean().reset_index()
    fam["c"] = fam.family.map(FAMILY)
    cl = fam.groupby(["m", "c"])["d"].mean().unstack()
    ww = cl.notna() * w.reindex(cl.columns)
    out = (cl.fillna(0) * ww).sum(axis=1) / ww.sum(axis=1)
    out.index = out.index.to_timestamp()
    return out


def equation(m, now, full, t):
    """Fresh CPI of t from what is known on day d of t."""
    i = m.index.get_loc(t)
    x, cpi = m["fresh"].to_numpy(), m["cpi"].to_numpy()
    a, b = now.reindex(m.index).to_numpy(), full.reindex(m.index).to_numpy()
    month = m.index.month.to_numpy()

    def feats(r):
        f = [np.ones(len(r)), *((month[r] == k).astype(float) for k in range(1, 13)),
             x[r - 1], x[r - 2], x[r - 3], lagmean(x, r, 1, 12), lagmean(cpi, r, 1, 12), a[r], b[r - 1], b[r - 2]]
        return np.column_stack(f)

    kind = np.array(["const"] + ["month"] * 12 + ["own"] * 4 + ["cross"] + ["driver"] * 3)
    mean = np.array([0.0] * 13 + [0.0, 0.0, 0.0, 1.0] + [0.0] * 4)
    r = np.arange(m.index.get_loc(pd.Timestamp("2006-04-01")), i)
    X = feats(r)
    sc = np.ones(X.shape[1])
    cr = (kind == "cross") | (kind == "driver")
    sc[cr] = X[:, cr].std(axis=0)
    reg = Reg(X, x[r], mean, kind, sc)
    return float((feats(np.array([i])) @ reg.b)[0]), reg.b


def one(a):
    m, W, fx, br, usd, t, day, v = a
    mod = Detail(m, W, t)
    p = assumptions(m, fx, br, usd, t, day)
    old, new = mod.run(*p), mod.run(*p, fix={"fresh": np.r_[v, np.full(12, np.nan)]})
    return t, old["fresh"][mod.i], old["cpi"][mod.i:], new["cpi"][mod.i:]


def main() -> None:
    tuik, evds, work, hal, out = map(Path, sys.argv[1:6])
    m, W, fx, br, usd, _ = load(tuik, evds, work)
    h = pd.read_pickle(hal)
    w = pd.read_csv(work / "weights.csv", index_col=0).loc[2026, list(CLASS)]
    full = index(h, w, 31)
    ts = m.index[(m.index >= "2013-01-01") & (m.index < "2026-12-01")]
    lvl = 100 * (np.exp(m["cpi"] / 100) - 1)
    for day in (10, 31):
        now = index(h, w, day)
        print("day", day, "corr with fresh CPI", round(now.reindex(ts).corr(m["fresh"].reindex(ts)), 2), "missing", now.reindex(ts).isna().sum())
        v = {t: equation(m, now, full, t)[0] for t in ts}
        with ProcessPoolExecutor(4) as pool:
            g = list(pool.map(one, [(m, W, fx, br, usd, t, day, v[t]) for t in ts], chunksize=8))
        r = pd.DataFrame({t: {"fresh_old": a, "fresh_new": v[t], "fresh_act": m.at[t, "fresh"], **{f"old{k}": 100 * (np.exp(o[k] / 100) - 1) for k in range(3)},
                              **{f"new{k}": 100 * (np.exp(n[k] / 100) - 1) for k in range(3)}} for t, a, o, n in g}).T
        for k in range(3):
            r[f"act{k}"] = lvl.shift(-k).reindex(r.index)
            r[f"survey{k}"] = m[f"survey{k}"].reindex(r.index)
            r[f"avg{k}"] = (r[f"new{k}"] + r[f"survey{k}"]) / 2
        r.to_csv(out / f"fresh_nowcast_day{day}.csv")
        for lo in ("2013-01", "2023-06"):
            q = r[lo:]
            print(lo, len(q), "fresh MAE", (q.fresh_old - q.fresh_act).abs().mean().round(2), "->", (q.fresh_new - q.fresh_act).abs().mean().round(2))
            for k in range(3):
                z = q.dropna(subset=[f"act{k}"])
                e = {c: (z[f"{c}{k}"] - z[f"act{k}"]).to_numpy() for c in ("survey", "old", "new", "avg")}
                print("  h", k, {c: round(float(np.abs(x).mean()), 3) for c, x in e.items()}, "p new/survey", round(dm(e["new"], e["survey"], k, 1), 2),
                      "avg/survey", round(dm(e["avg"], e["survey"], k, 1), 2), "new/old", round(dm(e["new"], e["old"], k, 1), 2))
    t = pd.Timestamp("2026-12-01")
    for day in (10, 31):
        now = index(h, w, day)
        x, b = equation(m, now, full, t)
        print("Dec 2026, day", day, "index", round(now[t], 1), "fresh", round(x, 2), "driver coefs", b[-3:].round(2))


if __name__ == "__main__":
    main()
