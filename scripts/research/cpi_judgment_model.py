"""CPI component model driven by explicit assumptions, for judgment on top.

Same estimator and groups as cpi_forecast_trial.py, with producer prices added
and the exchange rate, oil and minimum wage taken as ASSUMED paths rather than
forecast. Because every equation is linear, the response of each month's
inflation to each assumption is exact, so a page can recompute it live.

Neutral assumptions (what the pseudo-real-time test uses): USD/TRY and EUR/TRY
move from the last quote to the survey's 12-month USD/TRY expectation at a
constant monthly rate; Brent stays put; each January minimum-wage step equals
the last known annual inflation, and there is no July step.

Research only: no D1, no site.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from cpi_forecast_trial import COMPONENTS, BayesReg, Spec, design, dm, fx_nowcast, load
from scipy.optimize import nnls

PPI = {"ppi_c": "TP.YURTICIUFE.C", "ppi_food": "TP.YURTICIUFE.C10", "ppi_energy": "TP.YURTICIUFE.D"}
LINKED = {"processed_food": "ppi_food", "core_goods": "ppi_c", "energy": "ppi_energy"}
SPEC = Spec(name="judgment")
# Announced 2026-12-22: net 28,075.50 -> 36,521 TL.
WAGE_2027 = 100 * np.log(36521 / 28075.50)


def load_all(path: Path):
    m, basket = load(path)
    d = pd.read_csv(path, parse_dates=["date"])
    s = {c: g.set_index("date")["value"].sort_index() for c, g in d.groupby("code")}
    for k, c in PPI.items():
        m[k] = 100 * np.log(s[c]).diff()
    m["usd12"] = s["TP.PKAUO.S05.C.U"]
    return m, basket, s["TP.DK.USD.A"].dropna()


class Model:
    """Fitted on what is known in the middle of month t; `run` takes the paths."""

    def __init__(self, m: pd.DataFrame, t: pd.Timestamp, fx_t: float, H: int = 12, spec: Spec = SPEC):
        self.H, self.t = H, t
        self.i = i = m.index.get_loc(t)
        self.idx = m.index[:i].append(pd.date_range(t, periods=H + 1, freq="MS"))
        self.month = self.idx.month.to_numpy()
        self.n = n = len(self.idx)
        self.cols = {}
        for c in ["cpi", "brent", "fx", "wage", *COMPONENTS, *PPI]:
            v = np.full(n, np.nan)
            v[:i] = m[c].to_numpy()[:i]
            self.cols[c] = v
        self.eqs = {}
        p = spec.lags
        rows = np.arange(p + 1, i)
        for c in PPI:
            self._fit(c, ["fx", "brent"], {c: 3, "fx": 3, "brent": 3}, rows, False, spec)
        for c in COMPONENTS:
            lagged = {c: p, "cpi": 3, "fx": p, "wage": 2}
            contemp = ["fx", "wage"]
            if c == "energy":
                contemp, lagged["brent"] = ["fx", "wage", "brent"], 3
            if c in LINKED:
                lagged[LINKED[c]] = 3
            self._fit(c, contemp, lagged, rows, spec.trend_prior, spec)
        k = np.arange(i - 36, i)
        A = np.column_stack([self.cols[c][k] for c in COMPONENTS])
        self.w, _ = nnls(np.vstack([A, 100.0 * np.ones(len(COMPONENTS))]), np.append(self.cols["cpi"][k], 100.0))

    def _fit(self, target, contemp, lagged, rows, trend, spec):
        X, mean, kind, lag, scale = design(self.cols, self.month, target, contemp, lagged, rows, trend)
        self.eqs[target] = (BayesReg(X, self.cols[target][rows], mean, kind, lag, scale, spec).b, contemp, lagged)

    def run(self, fx, brent, wage, add=None) -> dict[str, np.ndarray]:
        """Monthly log changes x100 for t..t+H. `add`: {component: points by month}."""
        c = {k: v.copy() for k, v in self.cols.items()}
        i = self.i
        c["fx"][i:], c["brent"][i:], c["wage"][i:] = fx, brent, wage
        for j in range(i, self.n):
            for k in [*PPI, *COMPONENTS]:
                b, contemp, lagged = self.eqs[k]
                x = [1.0, *(np.arange(1, 13) == self.month[j]).astype(float), *(c[q][j] for q in contemp)]
                for q, L in lagged.items():
                    x.extend(c[q][j - np.arange(1, L + 1)])
                c[k][j] = float(np.dot(x, b)) + (add[k][j - i] if add and k in add else 0.0)
            c["cpi"][j] = sum(w * c[k][j] for w, k in zip(self.w, COMPONENTS))
        return {k: v[i:] for k, v in c.items()}


def neutral(m, basket, usd, t, day, H=12):
    fx0 = fx_nowcast(basket, t, day)
    cut = t + pd.Timedelta(days=day - 1)
    g = 100 * np.log(m.at[t, "usd12"] / usd.loc[:cut].iloc[-1]) / 12
    # Next month's average also carries the part of this month's move not yet in the average.
    last, avg = basket.loc[:cut].iloc[-1], basket.loc[t - pd.DateOffset(months=1):t - pd.Timedelta(days=1)].mean() * np.exp(fx0 / 100)
    fx = np.full(H + 1, g)
    fx[0], fx[1] = fx0, g + 100 * np.log(last / avg)
    wage = np.zeros(H + 1)
    wage[0] = m.at[t, "wage"]
    months = pd.date_range(t, periods=H + 1, freq="MS")
    pi = m["cpi"].loc[:t - pd.Timedelta(days=1)].iloc[-12:].sum()
    for h in range(1, H + 1):
        if months[h].month == 1:
            wage[h] = pi
    return fx, np.zeros(H + 1), wage


def backtest(m, basket, usd, start="2013-01-01") -> pd.DataFrame:
    H, out = 12, []
    yoy = 100 * (np.exp(m["cpi"].rolling(12).sum() / 100) - 1)
    for t in m.index[(m.index >= start) & (m.index < "2026-12-01")]:
        mod = Model(m, t, 0.0)
        fx, br, wg = neutral(m, basket, usd, t, SPEC.fx_day)
        runs = {"model": mod.run(fx, br, wg)["cpi"]}
        months = pd.date_range(t, periods=H + 1, freq="MS")
        act = m.reindex(months)
        known = act["fx"].notna() & act["brent"].notna() & (months < "2026-12-01")
        # Same model, handed the exchange rate, oil and wage that then happened.
        q = known.to_numpy()
        runs["right_assumptions"] = mod.run(np.where(q, act["fx"], fx), np.where(q, act["brent"], br),
                                            np.where(q, act["wage"].fillna(0), wg))["cpi"]
        hist = m["cpi"].loc[:t - pd.Timedelta(days=1)].to_numpy()
        for name, x in runs.items():
            full = np.append(hist, x)
            n0 = len(hist)
            for h in range(H + 1):
                a, ay = m["cpi"].get(months[h]), yoy.get(months[h])
                if a is None or np.isnan(a):
                    continue
                out.append(dict(t=t, h=h, run=name, monthly=100 * (np.exp(x[h] / 100) - 1), actual=100 * (np.exp(a / 100) - 1),
                                yoy=100 * (np.exp(full[n0 + h - 11:n0 + h + 1].sum() / 100) - 1), actual_yoy=ay,
                                all_known=bool(q[: h + 1].all())))
    return pd.DataFrame(out)


def export(path: Path, m, mod: Model, bt: pd.DataFrame, usd: pd.Series, paths, base) -> None:
    """Everything a page needs to rerun the model: coefficients, last lags, bands."""
    i, L = mod.i, 6
    g = bt[(bt.run == "model") & (bt.t >= "2023-06")]
    q = [0.15, 0.85]
    yoy = 100 * (np.exp(m["cpi"].rolling(12).sum() / 100) - 1)
    t = mod.t
    json.dump({
        "t": f"{t:%Y-%m}", "groups": list(COMPONENTS), "order": [*PPI, *COMPONENTS],
        "weights": mod.w.round(5).tolist(),
        "eqs": {k: {"b": np.round(b, 6).tolist(), "now": c, "lag": lg} for k, (b, c, lg) in mod.eqs.items()},
        "tail": {k: np.round(v[i - L:i], 5).tolist() for k, v in mod.cols.items()},
        "cpi12": np.round(mod.cols["cpi"][i - 12:i], 5).tolist(),
        "neutral": {k: np.round(v, 5).tolist() for k, v in zip(("fx", "brent", "wage"), paths)},
        "check": {k: np.round(base[k], 5).tolist() for k in ("cpi", *COMPONENTS)},
        "usd": float(usd.iloc[-1]), "usd_date": f"{usd.index[-1]:%Y-%m-%d}", "usd12": float(m.at[t, "usd12"]),
        "history": [[f"{d:%Y-%m}", round(float(v), 2), round(float(100 * (np.exp(c / 100) - 1)), 2)]
                    for d, v, c in zip(m.index[i - 30:i], yoy.iloc[i - 30:i], m["cpi"].iloc[i - 30:i])],
        "band_yoy": [np.round((x.actual_yoy - x.yoy).quantile(q), 2).tolist() for _, x in g.groupby("h")],
        "band_mom": [np.round((x.actual - x.monthly).quantile(q), 2).tolist() for _, x in g.groupby("h")],
        "survey": {str(h): float(m.at[t, f"survey{h}"]) for h in (0, 1, 2, 12)},
    }, path.open("w"))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    m, basket, usd = load_all(Path(a.data))
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    bt = backtest(m, basket, usd)
    bt.to_csv(out / "judgment_backtest.csv", index=False)
    sv = {h: m[f"survey{h}"] for h in (0, 1, 2, 12)}
    for h in (0, 1, 2, 12):
        for lab, lo in (("2013-", "2013-01"), ("2023:6-", "2023-06")):
            g = bt[(bt.h == h) & (bt.t >= lo)].pivot(index="t", columns="run", values="monthly" if h < 12 else "yoy")
            act = bt[(bt.h == h) & (bt.run == "model")].set_index("t")["actual" if h < 12 else "actual_yoy"].reindex(g.index)
            e = {"survey": sv[h].reindex(g.index) - act, **{c: g[c] - act for c in g}}
            print(h, lab, len(g), {k: f"MAE {v.abs().mean():.2f} RMSE {np.sqrt((v**2).mean()):.2f} bias {v.mean():.2f}" for k, v in e.items()},
                  "p vs survey", {k: round(dm(e[k].to_numpy(), e["survey"].to_numpy(), h, 1), 3) for k in g})
    # Forecast as of 24 December 2026.
    t = pd.Timestamp("2026-12-01")
    mod = Model(m, t, 0.0)
    fx, br, wg = neutral(m, basket, usd, t, 24)
    br[0] = m.at[t, "brent"]
    wg[1] = WAGE_2027
    r = mod.run(fx, br, wg)
    export(out / "judgment_page.json", m, mod, bt, usd, (fx, br, wg), r)
    print(json.dumps({"fx": fx.round(2).tolist(), "wage": wg.round(2).tolist(), "w": mod.w.round(3).tolist(),
                      **{k: v.round(2).tolist() for k, v in r.items() if k not in ("fx", "brent", "wage")}}, indent=0))


if __name__ == "__main__":
    main()
