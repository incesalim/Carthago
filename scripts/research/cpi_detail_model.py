"""CPI forecast rebuilt from TÜİK's detailed COICOP-2018 indices (about 30 blocks).

Research only: reads flat files, writes to --out. No D1, no R2, no site.

Specification, written down before the first score was seen (2027-01-01):

* Blocks. The 94 four-digit classes are grouped into blocks that share a price
  driver (fresh produce, meat, dairy, fuel, electricity, gas, tobacco, cars,
  rent, school fees ...). Block weights come from TÜİK's weights; below the 13
  main groups TÜİK publishes them only for 2026, so earlier years are recovered
  from the chained indices themselves (parent = weighted sum of children).
* Headline. Blocks are added up the way TÜİK does it: within a year, weights on
  price relatives to the previous December. A January origin uses last year's
  weights because the new ones are published in February.
* Three models, then their plain average ("detail"):
  equations - one shrinkage regression per block: month effects, own recent and
      12-month pace, headline pace, annual inflation x January/July/September
      (indexation), relative price level, exchange rate, minimum wage and the
      block's own cost driver (oil in lira, producer prices, farm prices, food
      prices for restaurants, half-year PPI x January/July for excise).
  seasonal  - no estimation: each block's recent pace plus its own month effect,
      the latter scaled by the inflation level.
  trees     - one gradient-boosted model over all classes together, by horizon.
* "detail_survey" is the plain average of "detail" and the market survey.
* Information: as in cpi_forecast_trial.py (middle of month t). Also scored with
  everything up to the end of month t, which a survey respondent did not have.
* Changed after the first scoring run, because of an impulse-response check and
  not a score: cost drivers (exchange rate, oil, producer and farm prices) got
  their own prior size. With one size for every cross term the 2016 model let a
  10% weaker lira lower producer prices. Both versions' scores are in the README.
* Assumptions after the origin: lira to the survey's 12-month USD/TRY
  expectation, flat Brent, January wage step = last annual inflation.
"""
from __future__ import annotations

import argparse
import warnings
from concurrent.futures import ProcessPoolExecutor
from itertools import product
from pathlib import Path

import numpy as np
import pandas as pd
from cpi_forecast_trial import MIN_WAGE, SURVEY, dm, fx_nowcast

# block -> four-digit classes ("fresh" and "dry_veg" split 0116 + 0117, see blocks())
BLOCKS = {
    "fresh": [], "dry_veg": [],
    "cereals": ["0111"], "meat": ["0112", "0113"], "dairy": ["0114"],
    "other_food": ["0115", "0118", "0119", "0121", "0122", "0123", "0125", "0126"],
    "alcohol": ["0211", "0212", "0213"], "tobacco": ["0230"],
    "clothing": ["0312", "0313", "0314", "0321"], "rent": ["0411"],
    "home_upkeep": ["0431", "0432", "0441"], "electricity": ["0451"], "gas": ["0452"], "solid_fuel": ["0454"],
    "home_goods": ["0511", "0521", "0531", "0532", "0533", "0540", "0552", "0561", "0562"],
    "medicine": ["0611", "0613"], "health_services": ["0622", "0623", "0631", "0641"],
    "cars": ["0711", "0712", "0713"], "fuel": ["0722"], "car_upkeep": ["0721", "0723", "0724"],
    "transport": ["0731", "0732", "0733", "0734", "0741", "0749"],
    "devices": ["0812", "0813", "0814", "0819"], "communication": ["0832", "0833", "0835", "0839"],
    "leisure": ["0921", "0922", "093", "0945", "0946", "0947", "096", "0971", "0974", "0980"],
    "school": ["1010", "1020", "1040"], "restaurants": ["1111", "1112"], "hotels": ["1120"],
    "personal": ["1212", "1213", "1214", "1222", "1229", "1311", "1312", "1313", "1321", "1329", "1330", "1390"],
}
FOOD = ["fresh", "dry_veg", "cereals", "meat", "dairy", "other_food"]
PPI = {"ppi": "TP.YURTICIUFE.BE36", "ppi_c": "TP.YURTICIUFE.C", "ppi_food": "TP.YURTICIUFE.C10",
       "ppi_energy": "TP.YURTICIUFE.D"}
EXTRA = {  # block-specific drivers
    "fresh": ["farm"], "dry_veg": ["farm", "ppi_food"], "cereals": ["farm", "ppi_food"], "meat": ["farm", "ppi_food"],
    "dairy": ["farm", "ppi_food"], "other_food": ["ppi_food"], "fuel": ["oil", "excise"], "gas": ["ppi_energy"],
    "electricity": ["ppi_energy"], "solid_fuel": ["oil"], "tobacco": ["excise"], "alcohol": ["excise"],
    "cars": ["excise", "ppi_c"], "car_upkeep": ["oil", "ppi_c"], "transport": ["oil", "fuel"],
    "restaurants": ["food"], "hotels": ["food"], "home_goods": ["ppi_c"], "devices": ["ppi_c"], "personal": ["ppi_c"],
    "clothing": ["ppi_c"], "medicine": ["ppi_c"],
}
H = 12
# Agriculture, all products, 2010 on. Until 2 Jan 2027 this read "01", which TÜİK's
# service starts in 2020, so 2010-2019 went into the equations as zero change.
FARM = "A"


def blocks(tuik: Path, work: Path):
    """Monthly log changes x100 and yearly weights of the blocks, and the headline."""
    idx = pd.read_csv(work / "index.csv", index_col=0)
    idx.index = pd.PeriodIndex(idx.index, freq="M")
    aw = pd.read_csv(work / "weights.csv", index_col=0).fillna(0.0)
    d = pd.read_csv(tuik, dtype={"code": str, "t": str, "level": str, "chg": str})
    off = d[(d.flow == "TT04") & (d.t == "2026")].set_index("code")["v"] / 100
    aw.loc[2026] = off.reindex(aw.columns).fillna(0.0)
    sp = d[(d.flow == "TT06") & (d.chg == "1")].pivot(index="t", columns="special", values="v")
    sp.index = pd.PeriodIndex(sp.index, freq="M")
    years = range(2005, 2027)
    rel, W = {}, pd.DataFrame(0.0, index=years, columns=list(BLOCKS))

    def base(y):
        return pd.Period(f"{y - 1}-12", "M") if y > 2005 else pd.Period("2005-01", "M")

    out = {b: pd.Series(1.0, index=idx.index) for b in BLOCKS}
    for y in years:
        R = idx[idx.index.year == y] / idx.loc[base(y)]
        S = sp[sp.index.year == y] / sp.loc[base(y)]
        rel = {}
        for b, cs in BLOCKS.items():
            if cs:
                w = aw.loc[y, cs].where(R[cs].notna().all(), 0.0)
                W.loc[y, b] = w.sum()
                rel[b] = (R[cs].fillna(1.0) * w).sum(axis=1) / w.sum()
        # 0116 + 0117 = fresh (TÜİK's own aggregate) + dried, canned, nuts, pulses.
        w2 = aw.loc[y, ["0116", "0117"]]
        both = (R[["0116", "0117"]] * w2).sum(axis=1) / w2.sum()
        dry = ["01167", "01168", "01176", "01179"]
        sh = off[dry] / off[dry].sum()
        rd, rf = (R[dry] * sh).sum(axis=1), S["OKTG_2_2_1_1"]
        q = float(np.clip(((both - rd) @ (rf - rd)) / ((rf - rd) @ (rf - rd)), 0.3, 0.95))
        W.loc[y, "fresh"], W.loc[y, "dry_veg"] = q * w2.sum(), (1 - q) * w2.sum()
        rel["fresh"] = rf
        rel["dry_veg"] = (both - q * rf) / (1 - q)
        for b in BLOCKS:
            lvl = out[b].loc[base(y)] if y > 2005 else 1.0
            out[b].loc[R.index] = lvl * rel[b].to_numpy()
    lev = pd.DataFrame(out)
    W = W.div(W.sum(axis=1), axis=0)
    farm = d[(d.flow == "DF_TARIM_URUNLERI_UFE_DEGISIM_V1") & (d.chg == "1")].pivot_table(index="t", columns="code", values="v")
    farm.index = pd.PeriodIndex(farm.index, freq="M")
    return lev, W, idx["0"], farm, idx


def load(tuik: Path, evds: Path, work: Path):
    lev, W, head, farm, idx = blocks(tuik, work)
    d = pd.read_csv(evds, parse_dates=["date"])
    s = {c: g.set_index("date")["value"].sort_index() for c, g in d.groupby("code")}
    ix = pd.date_range("2005-01-01", "2026-12-01", freq="MS")

    def dl(x):
        return 100 * np.log(x).diff()

    def ts(x):
        x = x.copy()
        x.index = x.index.to_timestamp()
        return x

    m = pd.DataFrame(index=ix)
    m["cpi"] = dl(ts(head))
    for b in BLOCKS:
        m[b] = dl(ts(lev[b]))
    for k, c in PPI.items():
        m[k] = dl(s[c])
    m["farm"] = dl(ts(farm[FARM])).reindex(ix)
    for h, c in SURVEY.items():
        m[f"survey{h}"] = s[c]
    m["usd12"] = s["TP.PKAUO.S05.C.U"]
    wage = pd.Series({**MIN_WAGE})
    wage.index = pd.to_datetime(wage.index)
    m["wage"] = dl(wage).reindex(ix).fillna(0.0)
    usd, eur = (s[c].where(s[c] < 1000, s[c] / 1e6) for c in ("TP.DK.USD.A", "TP.DK.EUR.A"))
    fx = (0.5 * usd + 0.5 * eur).dropna()
    brent = s["TP.BRENTPETROL.EUBP@D"].dropna()
    m["fx"] = dl(fx.resample("MS").mean()).reindex(ix)
    m["brent"] = dl(brent.resample("MS").mean()).reindex(ix)
    cls = idx[[c for c in idx.columns if len(c) == 4 and idx[c].notna().all()]]
    cls = dl(ts(cls)).reindex(ix)
    return m, W, fx, brent, usd.dropna(), cls


GRID = list(product((0.05, 0.1, 0.2, 0.4), (0.25, 0.5, 1.0), (0.5, 1.5, 3.0), (0.1, 0.3, 1.0)))


class Reg:
    """Conjugate regression; prior sizes chosen by marginal likelihood; Student-t weights."""

    def __init__(self, X, y, mean, kind, scale, discount=0.99):
        n = len(y)
        w0 = discount ** np.arange(n - 1, -1, -1)
        w = w0
        for _ in range(3):
            sw = np.sqrt(w)
            Xw, yw = X * sw[:, None], (y - X @ mean) * sw
            XtX, Xty, yty = Xw.T @ Xw, Xw.T @ yw, yw @ yw
            s0 = max(np.average((y - np.average(y, weights=w)) ** 2, weights=w), 1e-4)
            best = None
            for l1, l2, l3, l4 in GRID:
                sd = np.where(kind == "const", 10.0, np.where(kind == "month", l3, 0.0))
                sd = np.where(kind == "own", l1 / np.sqrt(s0) * scale, sd)
                sd = np.where(kind == "cross", l1 * l2 / scale, sd)
                sd = np.where(kind == "driver", l4 / scale, sd)
                P0 = 1 / sd ** 2
                L = np.linalg.cholesky(XtX + np.diag(P0))
                a = np.linalg.solve(L, Xty)
                sn = 2.5 * s0 + yty - a @ a
                ml = 0.5 * np.log(P0).sum() - np.log(np.diag(L)).sum() - 0.5 * (5 + w.sum()) * np.log(sn)
                if best is None or ml > best[0]:
                    best = (ml, np.linalg.solve(L.T, a), sn / (5 + w.sum()))
            self.b = mean + best[1]
            w = w0 * 6 / (5 + (y - X @ self.b) ** 2 / best[2])


def lagmean(x, r, a, b):
    return x[r[:, None] - np.arange(a, b + 1)].mean(axis=1)


def features(c, month, target, r):
    """Regressors of `target` in rows r, all read from the columns c. Returns X and its description."""
    f = [(np.ones(len(r)), "const", 0.0)]
    f += [((month[r] == k).astype(float), "month", 0.0) for k in range(1, 13)]
    x, cpi = c[target], c["cpi"]
    f += [(x[r - 1], "own", 0.1), (x[r - 2], "own", 0.1), (x[r - 3], "own", 0.1), (lagmean(x, r, 1, 12), "own", 0.7)]
    pace = lagmean(cpi, r, 1, 12)
    cross = [lagmean(cpi, r, 1, 3), pace, *(pace * (month[r] == k) for k in (1, 7, 9))]
    fx, drive = c["fx"], []
    drive += [fx[r], fx[r - 1], fx[r - 2], lagmean(fx, r, 3, 6), lagmean(fx, r, 7, 12)]
    cross += [c["wage"][r], c["wage"][r - 1], c["wage"][r - 2]]
    if target in BLOCKS:
        # How far the block's price has drifted from the basket over three years.
        rp = np.cumsum(np.nan_to_num(x - cpi))
        lag = np.minimum(r[:, None] - np.arange(1, 37), 10 ** 9)
        lag = np.where(lag < 1, 1, lag)
        cross.append(rp[r - 1] - rp[lag].mean(axis=1))
    for e in EXTRA.get(target, []):
        if e == "excise":
            six = lagmean(c["ppi"], r, 1, 6) * 6
            cross += [six * (month[r] == 1), six * (month[r] == 7)]
        elif e in ("oil", "fuel", "food"):
            drive += [c[e][r], c[e][r - 1], c[e][r - 2]]
        else:
            drive += [c[e][r - 1], c[e][r - 2], lagmean(c[e], r, 3, 6)]
    f += [(v, "cross", 0.0) for v in cross] + [(v, "driver", 0.0) for v in drive]
    return np.column_stack([v for v, *_ in f]), np.array([k for _, k, _ in f]), np.array([p for *_, p in f])


ORDER = ["ppi", "ppi_c", "ppi_food", "ppi_energy", "farm",
         *FOOD, *[b for b in BLOCKS if b not in FOOD and b not in ("transport", "restaurants", "hotels")],
         "transport", "restaurants", "hotels"]
START = 14


class Detail:
    """Everything known at origin t; `run` rolls the equations under given paths."""

    def __init__(self, m, W, t):
        self.t, self.i = t, m.index.get_loc(t)
        i = self.i
        self.idx = m.index[:i].append(pd.date_range(t, periods=H + 1, freq="MS"))
        self.month, self.year = self.idx.month.to_numpy(), self.idx.year.to_numpy()
        self.W = W
        # The new year's weights come out with January's CPI, in February.
        self.wy = t.year - 1 if t.month == 1 else t.year
        self.c = {}
        for k in ["cpi", "fx", "brent", "wage", *ORDER]:
            v = np.zeros(len(self.idx))
            v[:i] = np.nan_to_num(m[k].to_numpy()[:i])      # farm prices start in 2010: zero before
            self.c[k] = v
        self.c["oil"] = self.c["fx"] + self.c["brent"]
        self.c["food"] = np.zeros(len(self.idx))
        wf = W.loc[self.wy, FOOD] / W.loc[self.wy, FOOD].sum()
        self.wf = wf.to_numpy()
        self.c["food"][:i] = np.column_stack([self.c[b][:i] for b in FOOD]) @ self.wf
        rows = np.arange(START, i)
        self.eq = {}
        for k in ORDER:
            r = rows if k != "farm" else rows[rows >= 75]
            if k == "farm" and len(r) < 36:
                self.eq[k] = None
                continue
            X, kind, mean = features(self.c, self.month, k, r)
            sc = np.ones(X.shape[1])
            cr = (kind == "cross") | (kind == "driver")
            sc[cr] = np.maximum(X[:, cr].std(axis=0), 1e-3)
            self.eq[k] = Reg(X, self.c[k][r], mean, kind, sc).b

    def headline(self, paths):
        """TÜİK's aggregation: weights on price relatives to the previous December."""
        i, n = self.i, len(self.idx)
        out = np.zeros(n - i)
        full = np.column_stack([paths[b] for b in BLOCKS])
        for j in range(i, n):
            y = self.year[j]
            w = self.W.loc[min(y, self.wy)].to_numpy()
            first = j - (self.month[j] - 1)
            now = (w * np.exp(full[first:j + 1].sum(axis=0) / 100)).sum()
            before = (w * np.exp(full[first:j].sum(axis=0) / 100)).sum()
            out[j - i] = 100 * np.log(now / before)
        return out

    def run(self, fx, brent, wage, add=None, fix=None):
        """`add`: points added per block and month; `fix`: block paths taken as given."""
        c = {k: v.copy() for k, v in self.c.items()}
        i = self.i
        c["fx"][i:], c["brent"][i:], c["wage"][i:] = fx, brent, wage
        c["oil"][i:] = c["fx"][i:] + c["brent"][i:]
        for j in range(i, len(self.idx)):
            r = np.array([j])
            for k in ORDER:
                if self.eq[k] is None:
                    continue
                if k == "transport":
                    c["food"][j] = np.array([c[b][j] for b in FOOD]) @ self.wf
                if fix and k in fix and np.isfinite(fix[k][j - i]):
                    c[k][j] = fix[k][j - i]
                    continue
                X, *_ = features(c, self.month, k, r)
                c[k][j] = float((X @ self.eq[k])[0]) + (add[k][j - i] if add and k in add else 0.0)
            c["cpi"][j] = self._head(c, j)
        return c

    def _head(self, c, j):
        y = self.year[j]
        w = self.W.loc[min(y, self.wy)].to_numpy()
        first = j - (self.month[j] - 1)
        full = np.column_stack([c[b][first:j + 1] for b in BLOCKS])
        now = (w * np.exp(full.sum(axis=0) / 100)).sum()
        before = (w * np.exp(full[:-1].sum(axis=0) / 100)).sum()
        return 100 * np.log(now / before)

    def seasonal(self):
        """Recent pace of each block plus its month effect, scaled by the inflation level."""
        i = self.i
        c = {b: self.c[b].copy() for b in BLOCKS}
        for b in BLOCKS:
            x = self.c[b][:i]
            pace = x[i - 12:].mean()
            eff = np.zeros(12)
            for k in range(12):                       # k months after t-12
                dev = []
                for y in range(1, 6):
                    a = i - 12 * y
                    if a < 1:
                        continue
                    yr = x[a:a + 12].mean()
                    lvl = self.c["cpi"][a:a + 12].mean()
                    now = self.c["cpi"][i - 12:i].mean()
                    dev.append((x[a + k] - yr) * np.clip(now / max(lvl, 0.1), 0.5, 2.0))
                eff[k] = np.median(dev)
            eff -= eff.mean()
            last3 = x[i - 3:].mean() - eff[9:].mean()
            trend = 0.5 * pace + 0.5 * last3 if b != "fresh" else pace
            c[b][i:] = trend + eff[np.arange(H + 1) % 12]
        return self.headline(c)


def assumptions(m, fx_d, brent_d, usd, t, day):
    cut = t + pd.Timedelta(days=day - 1)
    cut = min(cut, t + pd.offsets.MonthEnd(0))

    def path(x):
        now = fx_nowcast(x, t, day)
        avg = x.loc[t - pd.DateOffset(months=1):t - pd.Timedelta(days=1)].mean() * np.exp(now / 100)
        return now, 100 * np.log(x.loc[:cut].iloc[-1] / avg)

    g = 100 * np.log(m.at[t, "usd12"] / usd.loc[:cut].iloc[-1]) / 12
    fx, br, wage = np.full(H + 1, g), np.zeros(H + 1), np.zeros(H + 1)
    fx[0], carry = path(fx_d)
    fx[1] = g + carry
    br[0], br[1] = path(brent_d)
    wage[0] = m.at[t, "wage"]
    months = pd.date_range(t, periods=H + 1, freq="MS")
    pi = m["cpi"].loc[:t - pd.Timedelta(days=1)].iloc[-12:].sum()
    wage[1:] = np.where(months[1:].month == 1, pi, 0.0)
    return fx, br, wage


ADMIN = ["electricity", "gas", "tobacco", "alcohol"]   # prices set by decision, usually announced


def one(args):
    m, W, fx_d, brent_d, usd, t, day = args
    mod = Detail(m, W, t)
    p = assumptions(m, fx_d, brent_d, usd, t, day)
    c = mod.run(*p)
    # Not forecasts: what the same equations say when handed what later happened.
    act = m.reindex(mod.idx[mod.i:])
    real = [np.where(act[k].notna(), act[k], v) for k, v in zip(("fx", "brent", "wage"), p)]
    fix = {b: act[b].to_numpy() for b in ADMIN}
    this = {b: np.where(np.arange(H + 1) == 0, v, np.nan) for b, v in fix.items()}
    what_if = {"tariffs_this_month": mod.run(*p, fix=this)["cpi"][mod.i:], "real_paths": mod.run(*real)["cpi"][mod.i:],
               "real_paths_tariffs": mod.run(*real, fix=fix)["cpi"][mod.i:]}
    return t, day, c["cpi"][mod.i:], mod.seasonal(), {b: c[b][mod.i] for b in BLOCKS}, what_if


def trees(m, cls, W_cls, t_list, fx_d, brent_d, day):
    """One boosted model per horizon over all four-digit classes, refitted every January and July."""
    import lightgbm as lgb
    warnings.filterwarnings("ignore")
    X0 = cls.to_numpy()
    T, K = X0.shape
    cpi = m["cpi"].to_numpy()
    fxn = {t: fx_nowcast(fx_d, t, day) for t in m.index if t >= pd.Timestamp("2006-02-01")}
    brn = {t: fx_nowcast(brent_d, t, day) for t in fxn}
    month = m.index.month.to_numpy()
    fx, br, wage = (np.nan_to_num(m[k].to_numpy()) for k in ("fx", "brent", "wage"))
    rows, keys = [], []
    for j in range(14, T):
        t = m.index[j]
        own12, lvl = X0[j - 12:j].mean(axis=0), max(cpi[j - 12:j].mean(), 0.3)
        com = [cpi[j - 3:j].mean() / lvl, lvl, fxn[t], fx[j - 1], fx[j - 3:j].sum(), fx[j - 6:j].sum(),
               fx[j - 12:j].sum(), brn[t], br[j - 3:j].sum(), wage[j], wage[j - 3:j].sum()]
        for k in range(K):
            x = X0[:, k]
            same = [(x[j - 12 + h] - own12[k]) / lvl if h < 12 else (x[j - 12] - own12[k]) / lvl for h in range(H + 1)]
            rows.append([k, int(cls.columns[k][:2]), x[j - 1] / lvl, x[j - 2] / lvl, x[j - 3:j].mean() / lvl,
                         own12[k] / lvl, x[j - 12:j].std() / lvl, *com, *same])
            keys.append((j, k, lvl, own12[k]))
    F = np.array(rows)
    J, KK, LV, O12 = (np.array(v) for v in zip(*keys))
    res, models = {}, {}
    for t in t_list:
        j = m.index.get_loc(t)
        stamp = (t.year, t.month >= 7)
        if stamp not in models:
            models[stamp] = {}
            for h in range(H + 1):
                tr = J + h < j
                y = (X0[np.minimum(J + h, T - 1), KK] - O12) / LV
                cols = [*range(18), 18 + h]
                A = np.column_stack([F[:, cols], (month[J] + h - 1) % 12 + 1])
                ok = tr & np.isfinite(y)
                ds = lgb.Dataset(A[ok], np.clip(y[ok], -8, 8), weight=0.99 ** (j - J[ok]), categorical_feature=[0])
                models[stamp][h] = lgb.train(dict(objective="huber", alpha=2.0, learning_rate=0.05, num_leaves=15, min_data_in_leaf=60,
                                                  feature_fraction=0.6, bagging_fraction=0.7, bagging_freq=1, lambda_l2=5, max_cat_to_onehot=1,
                                                  cat_smooth=50, verbosity=-1, seed=7, num_threads=4), ds, 150)
        at = J == j
        yr = t.year - 1 if t.month == 1 else t.year
        w = W_cls.loc[yr].to_numpy()
        path = np.zeros(H + 1)
        for h in range(H + 1):
            A = np.column_stack([F[at][:, [*range(18), 18 + h]], (month[J[at]] + h - 1) % 12 + 1])
            pr = models[stamp][h].predict(A) * LV[at] + O12[at]
            path[h] = 100 * np.log((w * np.exp(pr / 100)).sum())
        res[t] = path
    return res


def summarise(m, paths: dict[str, dict]) -> pd.DataFrame:
    yoy = 100 * (np.exp(m["cpi"].rolling(12).sum() / 100) - 1)
    lvl = 100 * (np.exp(m["cpi"] / 100) - 1)
    rows = []
    for name, by_t in paths.items():
        for t, x in by_t.items():
            for h in (0, 1, 2, 12):
                when = t + pd.DateOffset(months=h)
                a = (lvl if h < 12 else yoy).get(when, np.nan)
                f = 100 * (np.exp((x[h] if h < 12 else x[1:13].sum()) / 100) - 1)
                rows.append((name, t, h, f, a))
    return pd.DataFrame(rows, columns=["model", "t", "h", "f", "a"])


def table(r: pd.DataFrame, lo="2013-01", hi="2026-11", base="survey"):
    g = r[(r.t >= lo) & (r.t <= hi)].dropna()
    for h in (0, 1, 2, 12):
        p = g[g.h == h].pivot(index="t", columns="model", values="f")
        a = g[(g.h == h) & (g.model == base)].set_index("t")["a"]
        p = p.dropna()
        e = p.sub(a.reindex(p.index), axis=0)
        print(f"h={h} n={len(e)} " + " | ".join(
            f"{k} {e[k].abs().mean():.2f}" + (f" (b{e[k].mean():+.1f} p{dm(e[k].to_numpy(), e[base].to_numpy(), h, 1):.2f})" if k != base else "")
            for k in e.columns))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tuik", required=True)
    ap.add_argument("--evds", required=True)
    ap.add_argument("--work", required=True, help="folder with index.csv and weights.csv")
    ap.add_argument("--out", required=True)
    ap.add_argument("--day", type=int, default=10)
    ap.add_argument("--step", type=int, default=1)
    a = ap.parse_args()
    m, W, fx_d, brent_d, usd, cls = load(Path(a.tuik), Path(a.evds), Path(a.work))
    wc = pd.read_csv(Path(a.work) / "weights.csv", index_col=0).fillna(0.0)[list(cls.columns)]
    wc = wc.div(wc.sum(axis=1), axis=0)
    ts = list(m.index[(m.index >= "2013-01-01") & (m.index < "2026-12-01")])[::a.step]
    with ProcessPoolExecutor(4) as pool:
        got = list(pool.map(one, [(m, W, fx_d, brent_d, usd, t, a.day) for t in ts], chunksize=4))
    P = {"equations": {t: c for t, _, c, *_ in got}, "seasonal": {t: s for t, _, _, s, *_ in got}}
    for k in got[0][5]:
        P[k] = {g[0]: g[5][k] for g in got}
    P["trees"] = trees(m, cls, wc, ts, fx_d, brent_d, a.day)
    P["detail"] = {t: (P["equations"][t] + P["seasonal"][t] + P["trees"][t]) / 3 for t in ts}
    r = summarise(m, P)
    s = pd.concat([pd.DataFrame({"model": "survey", "t": ts, "h": h, "f": m[f"survey{h}"].reindex(ts).to_numpy()}) for h in (0, 1, 2, 12)])
    s = s.merge(r[r.model == "detail"][["t", "h", "a"]], on=["t", "h"])
    r = pd.concat([r, s])
    for k in ("detail", "equations"):
        c = r[r.model.isin([k, "survey"])].groupby(["t", "h"]).agg(f=("f", "mean"), a=("a", "first")).reset_index()
        r = pd.concat([r, c.assign(model=f"{k}_survey")])
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    r.to_csv(out / f"detail_forecasts_day{a.day}.csv", index=False)
    pd.DataFrame({g[0]: g[4] for g in got}).T.to_csv(out / f"block_nowcasts_day{a.day}.csv")
    pd.DataFrame({(k, t): v for k, q in P.items() for t, v in q.items()}).T.to_csv(out / f"paths_day{a.day}.csv")
    for lo, hi in (("2013-01", "2026-11"), ("2023-06", "2026-11")):
        print(lo, hi)
        table(r, lo, hi)


if __name__ == "__main__":
    main()
