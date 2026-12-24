"""Monthly CPI forecast trial: BVAR and component model against random walks and
the TCMB Survey of Market Participants, pseudo-real-time.

Research only: reads one flat file from fetch_evds_inflation.py, writes to --out.

Forecast origin. For survey month t the information set is what a respondent had
in the 2nd-3rd week of t (TCMB metadata: answers are collected over three days
then): CPI, PPI, Brent and rates through t-1, the exchange rate through day
--fx-day of t, and minimum-wage changes in force by t. Nothing later is read.

Targets. Monthly inflation of t, t+1, t+2 (survey S01.A/B/C) and annual
inflation of t+12 (S01.E).

The primary specification was fixed before the first evaluation run; the variants
are robustness checks and are all reported.
"""
from __future__ import annotations

import argparse
import json
from dataclasses import asdict, dataclass
from itertools import product
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
from scipy.optimize import nnls

SURVEY = {0: "TP.PKAUO.S01.A.U", 1: "TP.PKAUO.S01.B.U", 2: "TP.PKAUO.S01.C.U", 12: "TP.PKAUO.S01.E.U"}
# Special-coverage CPI groups that do not overlap (gold, ~1%, has no unadjusted series).
COMPONENTS = {"unprocessed_food": "11", "processed_food": "14", "energy": "09",
              "core_goods": "18", "alcohol_tobacco": "22", "services": "23"}
# Gross monthly minimum wage by effective month (alomaliye.com table, 1974-2026).
MIN_WAGE = {
    "2004-01": 423.0, "2004-07": 444.15, "2005-01": 488.7, "2006-01": 531.0, "2007-01": 562.5,
    "2007-07": 585.0, "2008-01": 608.4, "2008-07": 638.7, "2009-01": 666.0, "2009-07": 693.0,
    "2010-01": 729.0, "2010-07": 760.5, "2011-01": 796.5, "2011-07": 837.0, "2012-01": 886.5,
    "2012-07": 940.5, "2013-01": 978.6, "2013-07": 1021.5, "2014-01": 1071.0, "2014-07": 1134.0,
    "2015-01": 1201.5, "2015-07": 1273.5, "2016-01": 1647.0, "2017-01": 1777.5, "2018-01": 2029.5,
    "2019-01": 2558.4, "2020-01": 2943.0, "2021-01": 3577.5, "2022-01": 5004.0, "2022-07": 6471.0,
    "2023-01": 10008.0, "2023-07": 13414.5, "2024-01": 20002.5, "2025-01": 26005.5, "2026-01": 33030.0,
}


@dataclass(frozen=True)
class Spec:
    name: str = "primary"
    lags: int = 6
    discount: float = 0.99     # monthly forgetting factor (half-life ~ 5.7 years)
    student: bool = True       # Student-t(5) downweighting of outlier months
    trend_prior: bool = True   # own lags centred on their mean (unit sum), else zero
    fx_day: int = 10


VARIANTS = [
    Spec(),
    Spec(name="no_discount", discount=1.0),
    Spec(name="fast_discount", discount=0.98),
    Spec(name="gaussian", student=False),
    Spec(name="zero_prior", trend_prior=False),
    Spec(name="fx_day_5", fx_day=5),
]


def load(path: Path) -> tuple[pd.DataFrame, pd.Series]:
    d = pd.read_csv(path, parse_dates=["date"])
    s = {c: g.set_index("date")["value"].sort_index() for c, g in d.groupby("code")}
    idx = pd.date_range("2005-01-01", d["date"].max().replace(day=1), freq="MS")
    m = pd.DataFrame(index=idx)

    def dl(x: pd.Series) -> pd.Series:
        return 100 * np.log(x).diff()

    m["cpi"] = dl(s["TP.GENENDEKS.T1"])
    # The PPI code used in production answered 400 on 2026-12-24, so the PPI is left out.
    m["brent"] = dl(s["TP.BRENTPETROL.EUBP"])
    m["rate"] = s["TP.TRY.MT06"].resample("MS").mean().diff()
    for k, n in COMPONENTS.items():
        # 2025=100 carries the 2003=100 history unrevised (max monthly gap 0.00),
        # but the two bases number their groups differently: never mix the codes.
        m[k] = dl(s[f"TP.FE25.OKTG{n}"])
    for h, c in SURVEY.items():
        m[f"survey{h}"] = s[c]
    wage = pd.Series(MIN_WAGE)
    wage.index = pd.to_datetime(wage.index)
    m["wage"] = dl(wage).reindex(idx).fillna(0.0)
    # EVDS quotes the lira before its 2005 redenomination in old units.
    usd, eur = (s[c].where(s[c] < 1000, s[c] / 1e6) for c in ("TP.DK.USD.A", "TP.DK.EUR.A"))
    basket = (0.5 * usd + 0.5 * eur).dropna()
    m["fx"] = dl(basket.resample("MS").mean())
    return m, basket


def fx_nowcast(basket: pd.Series, t: pd.Timestamp, day: int) -> float:
    """Expected monthly average of t: days seen so far, last quote held after."""
    seen = basket.loc[t:t + pd.Timedelta(days=day - 1)]
    prev = basket.loc[t - pd.DateOffset(months=1):t - pd.Timedelta(days=1)].mean()
    last = basket.loc[:t + pd.Timedelta(days=day - 1)].iloc[-1]
    share = min(len(seen) / 21, 1.0)
    avg = share * (seen.mean() if len(seen) else last) + (1 - share) * last
    return 100 * float(np.log(avg / prev))


GRID = list(product((0.05, 0.1, 0.2, 0.4), (0.25, 0.5, 1.0), (0.5, 1.5)))


class BayesReg:
    """Conjugate normal-inverse-gamma regression, Minnesota-style prior scales,
    tightness picked by marginal likelihood on the data available at the origin."""

    def __init__(self, X, y, prior_mean, kind, lag, scale, spec: Spec):
        n = len(y)
        w = spec.discount ** np.arange(n - 1, -1, -1)
        for _ in range(3 if spec.student else 1):
            sw = np.sqrt(w)
            Xw, yw = X * sw[:, None], (y - X @ prior_mean) * sw
            XtX, Xty, yty = Xw.T @ Xw, Xw.T @ yw, yw @ yw
            s0 = max(np.average((y - np.average(y, weights=w)) ** 2, weights=w), 1e-6)
            best = None
            for l1, l2, l3 in GRID:
                sd = np.where(kind == "const", 10.0, np.where(kind == "month", l3, 0.0))
                own, cross = kind == "own", kind == "cross"
                # sd is in units of the residual sd: own lags are unit-free, cross
                # coefficients carry (target unit / regressor unit).
                sd[own] = l1 / lag[own] / np.sqrt(s0)
                sd[cross] = l1 * l2 / np.maximum(lag[cross], 1) / scale[cross]
                P0 = 1 / (sd ** 2)
                L = np.linalg.cholesky(XtX + np.diag(P0))
                a = np.linalg.solve(L, Xty)
                rss = yty - a @ a
                nu0 = 5.0
                sn = nu0 * s0 * 0.5 + rss
                ml = 0.5 * np.log(P0).sum() - np.log(np.diag(L)).sum() - 0.5 * (nu0 + w.sum()) * np.log(sn)
                if best is None or ml > best[0]:
                    best = (ml, np.linalg.solve(L.T, a), sn / (nu0 + w.sum()), (l1, l2, l3))
            self.b = prior_mean + best[1]
            self.s2, self.tight = best[2], best[3]
            if spec.student:
                e2 = (y - X @ self.b) ** 2 / self.s2
                w = spec.discount ** np.arange(n - 1, -1, -1) * 6 / (5 + e2)


def design(cols: dict[str, np.ndarray], month: np.ndarray, target: str, contemp: list[str],
           lagged: dict[str, int], rows: np.ndarray, own_is_trend: bool):
    """Rows of regressors for the months in `rows`; every lag is read from `cols`."""
    parts, kind, lag, scale, mean = [np.ones(len(rows))], ["const"], [1], [1.0], [0.0]
    for mm in range(1, 13):
        parts.append((month[rows] == mm).astype(float))
        kind.append("month"), lag.append(1), scale.append(1.0), mean.append(0.0)
    for c in contemp:
        x = cols[c][rows]
        parts.append(x)
        kind.append("cross"), lag.append(1), scale.append(sd_(cols[c][:rows[0] + len(rows)])), mean.append(0.0)
    for c, p in lagged.items():
        for j in range(1, p + 1):
            parts.append(cols[c][rows - j])
            own = c == target
            kind.append("own" if own else "cross"), lag.append(j)
            scale.append(sd_(cols[c][:rows[0] + len(rows)]))
            mean.append(1 / p if own and own_is_trend else 0.0)
    return np.column_stack(parts), np.array(mean), np.array(kind), np.array(lag, float), np.array(scale)


def sd_(x: np.ndarray) -> float:
    return max(float(np.nanstd(x)), 1e-3)


def forecast(m: pd.DataFrame, basket: pd.Series, t: pd.Timestamp, spec: Spec, H: int = 12) -> dict:
    """All model paths for months t..t+H from the mid-month-t information set."""
    i = m.index.get_loc(t)
    idx = m.index[:i].append(pd.date_range(t, periods=H + 1, freq="MS"))
    month = idx.month.to_numpy()
    n = len(idx)
    keep = ["cpi", "brent", "rate", "fx", *COMPONENTS]
    cols = {c: np.full(n, np.nan) for c in [*keep, "wage"]}
    for c in keep:
        cols[c][:i] = m[c].to_numpy()[:i]        # strictly before t
    cols["fx"][i] = fx_nowcast(basket, t, spec.fx_day)
    # Wage steps in force by t are known; later ones are not, and stay zero.
    cols["wage"][:] = 0.0
    cols["wage"][:i + 1] = m["wage"].to_numpy()[:i + 1]

    p = spec.lags
    train = np.arange(p + 1, i)
    eqs = {}

    def fit(target, contemp, lagged):
        r = train if target != "fx" else np.arange(p + 1, i + 1)
        X, mean, kind, lag, scale = design(cols, month, target, contemp, lagged, r,
                                           spec.trend_prior and target in ("cpi", *COMPONENTS))
        eqs[target] = (BayesReg(X, cols[target][r], mean, kind, lag, scale, spec), contemp, lagged)

    var = ["fx", "brent", "rate", "cpi"]
    L = {c: p for c in var}
    for k, c in enumerate(var):
        fit(c, var[:k], L)
    for c in COMPONENTS:
        # Own history, headline (indexation), exchange rate, oil and the minimum wage.
        lagged = {c: p, "cpi": 3, "fx": p, "wage": 2}
        if c == "energy":
            lagged["brent"] = 3
        fit(c, ["fx", "wage"], lagged)

    # Aggregation weights: what reproduces the headline from its groups lately.
    k = np.arange(i - 36, i)
    A = np.column_stack([cols[c][k] for c in COMPONENTS])
    big = 100.0
    wts, _ = nnls(np.vstack([A, big * np.ones(A.shape[1])]), np.append(cols["cpi"][k], big))

    comp = {c: v.copy() for c, v in cols.items()}

    def step(store, target, j):
        reg, contemp, lagged = eqs[target]
        X, *_ = design(store, month, target, contemp, lagged, np.array([j]), False)
        return float((X @ reg.b)[0])

    for j in range(i, n):
        for c in var:
            if not (c == "fx" and j == i):
                cols[c][j] = step(cols, c, j)
        comp["fx"][j], comp["brent"][j] = cols["fx"][j], cols["brent"][j]
        for c in COMPONENTS:
            comp[c][j] = step(comp, c, j)
        comp["cpi"][j] = sum(w * comp[c][j] for w, c in zip(wts, COMPONENTS))

    hist = m["cpi"].to_numpy()[:i]
    seasonal = np.array([hist[i - 12 + (h % 12)] for h in range(H + 1)])
    # Month effects relative to each year's own average, five years back.
    dev = [np.mean([hist[i - 12 * y + (h % 12)] - hist[i - 12 * y:i - 12 * y + 12].mean()
                    for y in range(1, 6)]) for h in range(H + 1)]
    paths = {
        "rw_annual": seasonal,                                    # annual inflation unchanged
        "rw_last": np.full(H + 1, hist[-1]),                      # last monthly rate
        "rw_trend": hist[-3:].mean() - np.mean([dev[(9 + q) % 12] for q in range(3)]) + np.array(dev),
        "bvar": cols["cpi"][i:],
        "component": comp["cpi"][i:],
    }
    paths["bvar_component"] = 0.5 * (paths["bvar"] + paths["component"])
    out = {"t": t, "weights": dict(zip(COMPONENTS, wts.round(3)))}
    for name, x in paths.items():
        for h in (0, 1, 2):
            out[f"{name}|{h}"] = 100 * (np.exp(x[h] / 100) - 1)
        out[f"{name}|12"] = 100 * (np.exp(x[1:13].sum() / 100) - 1)
    out["rw_annual|12"] = 100 * (np.exp(hist[-12:].sum() / 100) - 1)
    return out


def evaluate_frame(m: pd.DataFrame, basket: pd.Series, spec: Spec, start="2013-01-01") -> pd.DataFrame:
    rows = [forecast(m, basket, t, spec) for t in m.index[m.index >= start]]
    f = pd.DataFrame(rows).set_index("t")
    lvl = np.exp(m["cpi"] / 100) * 100 - 100
    yoy = 100 * (np.exp(m["cpi"].rolling(12).sum() / 100) - 1)
    for h in (0, 1, 2):
        f[f"actual|{h}"] = lvl.shift(-h).reindex(f.index)
        f[f"survey|{h}"] = m[f"survey{h}"].reindex(f.index)
    f["actual|12"] = yoy.shift(-12).reindex(f.index)
    f["survey|12"] = m["survey12"].reindex(f.index)
    for h in (0, 1, 2, 12):
        f[f"survey_model|{h}"] = 0.5 * (f[f"survey|{h}"] + f[f"bvar_component|{h}"])
    return f


MODELS = ["rw_annual", "rw_last", "rw_trend", "survey", "bvar", "component", "bvar_component", "survey_model"]
PERIODS = {"all": ("2013-01", "2026-11"), "2013-2017": ("2013-01", "2017-12"),
           "2018-2021:8": ("2018-01", "2021-08"), "2021:9-2023:5": ("2021-09", "2023-05"),
           "2023:6-": ("2023-06", "2026-11")}


def dm(e1: np.ndarray, e2: np.ndarray, h: int, power: int = 2) -> float:
    """Diebold-Mariano p-value (Bartlett HAC, Harvey-Leybourne-Newbold); two-sided."""
    d = np.abs(e1) ** power - np.abs(e2) ** power
    n, q = len(d), max(h, 1)
    d0 = d - d.mean()
    v = d0 @ d0 / n + 2 * sum((1 - k / (q + 1)) * (d0[k:] @ d0[:-k]) / n for k in range(1, q + 1))
    if v <= 0:
        return float("nan")
    s = d.mean() / np.sqrt(v / n) * np.sqrt(max((n + 1 - 2 * (h + 1) + h * (h + 1) / n) / n, 0.1))
    return float(2 * stats.t.sf(abs(s), n - 1))


def score(f: pd.DataFrame) -> pd.DataFrame:
    out = []
    for h in (0, 1, 2, 12):
        for per, (a, b) in PERIODS.items():
            g = f.loc[a:b, [f"{x}|{h}" for x in MODELS] + [f"actual|{h}"]].dropna()
            if len(g) < 12:
                continue
            err = {x: (g[f"{x}|{h}"] - g[f"actual|{h}"]).to_numpy() for x in MODELS}
            for x in MODELS:
                out.append(dict(h=h, period=per, n=len(g), model=x,
                                rmse=np.sqrt(np.mean(err[x] ** 2)), mae=np.mean(np.abs(err[x])),
                                bias=err[x].mean(), p_vs_survey=dm(err[x], err["survey"], h) if x != "survey" else np.nan,
                                p_vs_rw=dm(err[x], err["rw_annual"], h) if x != "rw_annual" else np.nan,
                                p_mae_vs_survey=dm(err[x], err["survey"], h, 1) if x != "survey" else np.nan))
    return pd.DataFrame(out)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--variant", default="primary", choices=[v.name for v in VARIANTS])
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    m, basket = load(Path(a.data))
    spec = next(v for v in VARIANTS if v.name == a.variant)
    f = evaluate_frame(m, basket, spec)
    f.to_csv(out / f"forecasts_{spec.name}.csv")
    sc = score(f)
    sc.to_csv(out / f"scores_{spec.name}.csv", index=False)
    (out / f"spec_{spec.name}.json").write_text(json.dumps(asdict(spec), indent=1))
    print(spec)
    print(sc[sc.period == "all"].round(3).to_string(index=False))


if __name__ == "__main__":
    main()
