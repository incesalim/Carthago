"""Year-ahead CPI from macro conditions instead of item equations rolled forward.

Specification fixed before the first score (2027-01-01). Target: 12-month log
inflation in t+12 minus the last known one. Regressors known in mid-month t,
each in log points:
  pace    annualised seasonally adjusted 3-month CPI minus 12-month inflation
  real    3-month average deposit rate (1-3 month lira) minus 12-month inflation
  fx3     exchange-rate change of the last 3 months, annualised, minus inflation
  reer    real effective exchange rate against its own trailing 60-month mean
  oil     12-month change of Brent in dollars
Conjugate regression (prior centred on "no change"), weights 0.99 per month,
Student-t; expanding sample, only outcomes already published at t. The result to
judge is `macro_survey`, the plain average with the market survey.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from cpi_detail_model import load
from cpi_forecast_trial import fx_nowcast

COLS = ["pace", "real", "fx3", "reer", "oil"]


class Ridge:
    def __init__(self, X, y, age, scale):
        w0 = 0.99 ** age
        w = w0
        for _ in range(3):
            best = None
            XtX, Xty, yty = (X * w[:, None]).T @ X, X.T @ (w * y), w @ y ** 2
            n = w.sum() / 12                      # overlapping 12-month outcomes: a twelfth of the information
            s0 = max(w @ (y - w @ y / w.sum()) ** 2 / w.sum(), 1.0)
            for lam in (0.1, 0.25, 0.5, 1.0):
                sd = np.r_[1.0, np.full(X.shape[1] - 1, lam)] / np.r_[1.0, scale]
                P = np.diag(1 / sd ** 2)
                A = XtX / 12 + P
                b = np.linalg.solve(A, Xty / 12)
                sn = 5 * s0 + yty / 12 - b @ (Xty / 12)
                ml = 0.5 * np.log(np.diag(P)).sum() - 0.5 * np.linalg.slogdet(A)[1] - 0.5 * (5 + n) * np.log(sn)
                if best is None or ml > best[0]:
                    best = (ml, b, sn / (5 + n))
            self.b = best[1]
            w = w0 * 6 / (5 + (y - X @ self.b) ** 2 / best[2])


def frame(m, fx_d, brent_d, s, day=10):
    cpi = m["cpi"]
    pi12 = cpi.rolling(12).sum()
    dep = 100 * np.log(1 + s["TP.TRY.MT06"].resample("MS").mean() / 100)
    reer = 100 * np.log(s["TP.RK.T1.Y"])
    out = {}
    for t in m.index[m.index >= "2007-01-01"]:
        i = m.index.get_loc(t)
        h = cpi.to_numpy()[:i]
        eff = [np.mean([h[i - 12 * y - q] - h[i - 12 * y - 11 - 1:i - 12 * y].mean() for y in range(1, 6) if i - 12 * y - 12 >= 1] or [0.0]) for q in (1, 2, 3)]
        p = pi12.iloc[i - 1]
        fx = fx_nowcast(fx_d, t, day)
        rr = reer.loc[:t - pd.DateOffset(months=1)]
        rr = rr[rr.index <= t - pd.DateOffset(months=1)].iloc[-60:]
        out[t] = dict(pi=p, pace=12 * (h[-3:].mean() - np.mean(eff)) - p, real=dep.loc[:t - pd.DateOffset(months=1)].iloc[-3:].mean() - p,
                      fx3=4 * (fx + m["fx"].iloc[i - 2:i].sum()) - p, reer=rr.iloc[-1] - rr.mean(), oil=m["brent"].iloc[i - 12:i].sum())
    return pd.DataFrame(out).T, pi12


def main() -> None:
    tuik, evds, work, prev, out = map(Path, sys.argv[1:6])
    m, _, fx_d, brent_d, _, _ = load(tuik, evds, work)
    d = pd.read_csv(evds, parse_dates=["date"])
    s = {c: g.set_index("date")["value"].sort_index() for c, g in d.groupby("code")}
    F, pi12 = frame(m, fx_d, brent_d, s)
    y = pi12.shift(-12).reindex(F.index) - F["pi"]
    res, coef = {}, {}
    for t in F.index[F.index >= "2013-01-01"]:
        tr = F.index[F.index <= t - pd.DateOffset(months=13)]
        X, sc = F.loc[tr, COLS].to_numpy(), F.loc[tr, COLS].std().to_numpy()
        age = np.array([(t.year - q.year) * 12 + t.month - q.month for q in tr], float)
        r = Ridge(np.column_stack([np.ones(len(tr)), X]), y.loc[tr].to_numpy(), age, sc)
        res[t] = 100 * (np.exp((F.at[t, "pi"] + np.r_[1.0, F.loc[t, COLS]] @ r.b) / 100) - 1)
        coef[t] = r.b
    f = pd.read_csv(prev, parse_dates=["t"])
    f = f[(f.h == 12) & f.model.isin(["survey", "equations"])]
    p = f.pivot(index="t", columns="model", values="f")
    p["macro"] = pd.Series(res)
    p["macro_survey"] = (p.macro + p.survey) / 2
    p["macro_survey_equations"] = (p.macro + p.survey + p.equations) / 3
    p["no_change"] = 100 * (np.exp(F["pi"] / 100) - 1)
    a = f[f.model == "survey"].set_index("t")["a"]
    r = p.stack().rename("f").rename_axis(["t", "model"]).reset_index()
    r["h"], r["a"] = 12, r.t.map(a)
    r.to_csv(out, index=False)
    for lo, hi in (("2013-01", "2026-11"), ("2013-01", "2019-12"), ("2020-01", "2022-12"), ("2023-06", "2026-11")):
        g = r[(r.t >= lo) & (r.t <= hi)].dropna()
        print(lo, hi, g.t.nunique())
        q = g.assign(e=(g.f - g.a)).groupby("model").e.agg(mae=lambda x: x.abs().mean(), bias="mean")
        print(q.round(2).T.to_string())
    print(pd.DataFrame(coef, index=["const", *COLS]).T.iloc[[0, 60, 120, -1]].round(3))
    print("now", p.iloc[-1].round(1).to_dict(), F.iloc[-1].round(1).to_dict())


if __name__ == "__main__":
    main()
