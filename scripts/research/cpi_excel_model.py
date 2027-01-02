"""The CPI detail model as a working Excel file.

Research only: reads the same flat files as cpi_detail_model.py, writes one .xlsx.

What is a formula in the workbook: block indices from TÜİK's class indices and
weights, the wholesale-market index, every regressor of every equation for the
13 forecast months, the forecasts themselves, TÜİK's within-year aggregation,
contributions, groups, error scores, bands, and the estimation of any one
equation the reader picks (weighted ridge by MMULT/MINVERSE).

What stays a number: the coefficients the forecast uses, the prior sizes and
observation weights behind them (an iterative search over 108 combinations per
equation), and the past forecasts of the pseudo-real-time test.

Usage: cpi_excel_model.py --tuik F --evds F --work DIR --hal PICKLE --scores DIR --out FILE
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import cpi_detail_model as C
import cpi_fresh_nowcast as F
import numpy as np
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill, Side
from openpyxl.utils import get_column_letter as L
from openpyxl.worksheet.datavalidation import DataValidation

ORIGIN = pd.Timestamp("2026-12-01")
WAGE_OLD, WAGE_NEW = 28075.5, 36521.0
B = list(C.BLOCKS)
PROD = ["ppi", "ppi_c", "ppi_food", "ppi_energy", "farm"]
ITEMS = PROD + B
NB, NI = len(B), len(ITEMS)
TR = {
    "ppi": "Yİ-ÜFE genel", "ppi_c": "Yİ-ÜFE imalat", "ppi_food": "Yİ-ÜFE gıda imalatı", "ppi_energy": "Yİ-ÜFE elektrik, gaz",
    "farm": "Tarım üretici fiyatları", "fresh": "Taze meyve ve sebze", "dry_veg": "Kuru meyve, bakliyat, konserve",
    "cereals": "Ekmek ve tahıllar", "meat": "Et ve balık", "dairy": "Süt, peynir, yumurta",
    "other_food": "Yağ, şeker, içecek, diğer gıda", "alcohol": "Alkollü içkiler", "tobacco": "Sigara",
    "clothing": "Giyim ve ayakkabı", "rent": "Kira", "home_upkeep": "Ev bakımı, su, aidat", "electricity": "Elektrik",
    "gas": "Doğal gaz", "solid_fuel": "Kömür, odun", "home_goods": "Mobilya, beyaz eşya, ev ürünleri",
    "medicine": "İlaç ve tıbbi ürünler", "health_services": "Sağlık hizmetleri", "cars": "Otomobil ve diğer araçlar",
    "fuel": "Akaryakıt", "car_upkeep": "Araç bakımı, parça, otopark", "transport": "Yolcu taşıma, kargo",
    "devices": "Telefon, bilgisayar, TV", "communication": "Telefon ve internet hizmeti", "leisure": "Eğlence, kültür, tatil turları",
    "school": "Eğitim", "restaurants": "Lokanta ve kafeler", "hotels": "Oteller", "personal": "Kişisel bakım, sigorta, altın, diğer",
}
GROUPS = {
    "Gıda ve alkolsüz içecek": C.FOOD, "Enerji": ["electricity", "gas", "solid_fuel", "fuel"],
    "Alkol ve sigara": ["alcohol", "tobacco"],
    "Hizmetler": ["rent", "health_services", "transport", "communication", "leisure", "school", "restaurants", "hotels"],
    "Dayanıklı ve diğer mallar": ["clothing", "home_upkeep", "home_goods", "medicine", "cars", "car_upkeep", "devices", "personal"],
}
AY = ["Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"]

# The union of regressors: key, label, kind, contribution group.
REG = [("const", "Sabit", "const", "mevsim")]
REG += [(f"m{k}", f"{AY[k - 1]} etkisi", "month", "mevsim") for k in range(1, 13)]
REG += [("own1", "Kendi artışı, 1 ay önce", "own", "kendi"), ("own2", "Kendi artışı, 2 ay önce", "own", "kendi"),
        ("own3", "Kendi artışı, 3 ay önce", "own", "kendi"), ("own12", "Kendi son 12 ay ort.", "own", "kendi"),
        ("cpi3", "TÜFE son 3 ay ort.", "cross", "genel"), ("cpi12", "TÜFE son 12 ay ort.", "cross", "genel"),
        ("pace1", "TÜFE 12 ay ort. x ocak", "cross", "genel"), ("pace7", "TÜFE 12 ay ort. x temmuz", "cross", "genel"),
        ("pace9", "TÜFE 12 ay ort. x eylül", "cross", "genel"),
        ("wage0", "Asgari ücret, aynı ay", "cross", "ucret"), ("wage1", "Asgari ücret, 1 ay önce", "cross", "ucret"),
        ("wage2", "Asgari ücret, 2 ay önce", "cross", "ucret"), ("rp", "Göreli fiyat sapması (3 yıl)", "cross", "goreli"),
        ("ex1", "Yİ-ÜFE 6 ay x ocak (ÖTV)", "cross", "vergi"), ("ex7", "Yİ-ÜFE 6 ay x temmuz (ÖTV)", "cross", "vergi"),
        ("fx0", "Kur, aynı ay", "driver", "kur"), ("fx1", "Kur, 1 ay önce", "driver", "kur"), ("fx2", "Kur, 2 ay önce", "driver", "kur"),
        ("fx36", "Kur, 3-6 ay önce ort.", "driver", "kur"), ("fx712", "Kur, 7-12 ay önce ort.", "driver", "kur")]
for e, n in (("oil", "TL petrol"), ("fuel", "Akaryakıt"), ("food", "Gıda sepeti")):
    REG += [(f"{e}0", f"{n}, aynı ay", "driver", "maliyet"), (f"{e}1", f"{n}, 1 ay önce", "driver", "maliyet"),
            (f"{e}2", f"{n}, 2 ay önce", "driver", "maliyet")]
for e in ("ppi_c", "ppi_food", "ppi_energy", "farm"):
    REG += [(f"{e}1", f"{TR[e]}, 1 ay önce", "driver", "maliyet"), (f"{e}2", f"{TR[e]}, 2 ay önce", "driver", "maliyet"),
            (f"{e}36", f"{TR[e]}, 3-6 ay önce ort.", "driver", "maliyet")]
KEYS = [r[0] for r in REG]
NR = len(REG)
KG = [("mevsim", "Mevsim ve sabit"), ("kendi", "Kendi geçmişi"), ("genel", "Genel enflasyon"), ("ucret", "Asgari ücret"),
      ("goreli", "Göreli fiyat"), ("vergi", "Otomatik ÖTV"), ("kur", "Kur"), ("maliyet", "Petrol ve üretici fiyatları")]


def used(k):
    """Regressor keys of equation k, in the order of cpi_detail_model.features()."""
    o = ["const", *[f"m{q}" for q in range(1, 13)], "own1", "own2", "own3", "own12", "cpi3", "cpi12", "pace1", "pace7", "pace9",
         "wage0", "wage1", "wage2"]
    dr = ["fx0", "fx1", "fx2", "fx36", "fx712"]
    if k in C.BLOCKS:
        o.append("rp")
    for e in C.EXTRA.get(k, []):
        if e == "excise":
            o += ["ex1", "ex7"]
        else:
            dr += [f"{e}0", f"{e}1", f"{e}2"] if e in ("oil", "fuel", "food") else [f"{e}1", f"{e}2", f"{e}36"]
    return o + dr


class RegKeep(C.Reg):
    """Same estimator; also keeps the chosen prior, weights and design."""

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
            for l1, l2, l3, l4 in C.GRID:
                sd = np.where(kind == "const", 10.0, np.where(kind == "month", l3, 0.0))
                sd = np.where(kind == "own", l1 / np.sqrt(s0) * scale, sd)
                sd = np.where(kind == "cross", l1 * l2 / scale, sd)
                sd = np.where(kind == "driver", l4 / scale, sd)
                P0 = 1 / sd ** 2
                ch = np.linalg.cholesky(XtX + np.diag(P0))
                a = np.linalg.solve(ch, Xty)
                sn = 2.5 * s0 + yty - a @ a
                ml = 0.5 * np.log(P0).sum() - np.log(np.diag(ch)).sum() - 0.5 * (5 + w.sum()) * np.log(sn)
                if best is None or ml > best[0]:
                    best = (ml, np.linalg.solve(ch.T, a), sn / (5 + w.sum()), P0, (l1, l2, l3, l4))
            self.b, self.w, self.P0, self.lam, self.mean = mean + best[1], w, best[3], best[4], mean
            w = w0 * 6 / (5 + (y - X @ self.b) ** 2 / best[2])


# ---------- look ----------
INK, MUTE, LINE = "1F2933", "6B7280", "D5DAE0"
NAVY, TEAL, AMBER, PALE = "1F3A5F", "2A7F8E", "C7772E", "EEF2F6"
font = lambda **k: Font(name="Arial", size=k.pop("size", 10), **{"color": INK, **k})  # noqa: E731
F_IN, F_LINK = font(color="0000FF"), font(color="008000")
FILL_IN, FILL_H, FILL_P = (PatternFill("solid", fgColor=c) for c in ("FFF9C4", NAVY, PALE))
thin = Side(style="thin", color=LINE)
MON, MON2 = "[$-41F]mmm yyyy", "[$-41F]mmm yy"


def put(ws, ref, v, f=None, fmt=None, fill=None, al=None):
    c = ws[ref]
    c.value = v
    c.font = f or font()
    if fmt:
        c.number_format = fmt
    if fill:
        c.fill = fill
    if al:
        c.alignment = al
    return c


def head(ws, row, labels, col=1, h=32):
    for q, t in enumerate(labels):
        put(ws, f"{L(col + q)}{row}", t, font(bold=True, color="FFFFFF"), fill=FILL_H,
            al=Alignment(wrap_text=True, vertical="center", horizontal="left" if q == 0 else "center"))
    ws.row_dimensions[row].height = h


def title(ws, t, note=None):
    put(ws, "A1", t, font(bold=True, size=15, color=NAVY))
    ws.row_dimensions[1].height = 24
    if note:
        put(ws, "A2", note, font(color=MUTE))


def build(a):
    d = pd.read_csv(a.tuik, dtype={"code": str, "t": str, "level": str, "chg": str})
    m, W, fx_d, br_d, usd_d, _ = C.load(Path(a.tuik), Path(a.evds), Path(a.work))
    t0 = ORIGIN
    C.Reg = F.Reg = RegKeep
    eqs = {}
    orig = C.Reg

    mod = C.Detail.__new__(C.Detail)
    keep = {}

    class Spy(orig):
        def __init__(self, X, y, mean, kind, scale, discount=0.99):
            super().__init__(X, y, mean, kind, scale, discount)
            keep[len(keep)] = self
    C.Reg = Spy
    mod.__init__(m, W, t0)
    for q, k in enumerate(C.ORDER):
        eqs[k] = keep[q]
    keep.clear()
    hal = pd.read_pickle(a.hal)
    aw = pd.read_csv(Path(a.work) / "weights.csv", index_col=0).fillna(0.0)
    hw = aw.loc[2026, list(F.CLASS)]
    F.Reg = Spy
    hidx = F.index(hal, hw, 31)
    hal_fc, hal_b = F.equation(m, hidx, hidx, t0)
    hal_reg = keep[0]

    idx = pd.read_csv(Path(a.work) / "index.csv", index_col=0)
    idx.index = pd.PeriodIndex(idx.index, freq="M").to_timestamp()
    months = pd.date_range("2005-01-01", t0 + pd.DateOffset(months=12), freq="MS")
    N, I0 = len(months), m.index.get_loc(t0)
    R0 = 6                                   # 2005-01 sits on row 6 of every monthly sheet
    row = lambda j: R0 + j                   # noqa: E731
    RF, RL = row(I0), row(N - 1)             # first forecast row, last row
    OFF5 = d[(d.flow == "TT04") & (d.t == "2026")].set_index("code")["v"] / 100
    aw.loc[2026] = OFF5.reindex(aw.columns).fillna(0.0)
    sp = d[(d.flow == "TT06") & (d.chg == "1") & (d.special == "OKTG_2_2_1_1")].set_index("t")["v"]
    sp.index = pd.to_datetime(sp.index)
    farm = d[(d.flow == "DF_TARIM_URUNLERI_UFE_DEGISIM_V1") & (d.chg == "1") & (d.code == C.FARM)].set_index("t")["v"]
    farm.index = pd.to_datetime(farm.index)
    e = pd.read_csv(a.evds, parse_dates=["date"])
    S = {c: g.set_index("date")["value"].sort_index() for c, g in e.groupby("code")}

    wb = Workbook()
    wb.remove(wb.active)
    names = ["Başla", "Özet", "Varsayımlar", "Kalemler", "Katkılar", "Gruplar", "Nedenler", "Duyarlılık", "İsabet", "Denklem kur",
             "Seri", "Endeks", "Hesap", "Katsayılar", "Hal", "TÜİK endeks", "TÜİK ağırlık", "Kalem ağırlık", "Taze ayrım",
             "EVDS aylık", "EVDS günlük", "Göreli", "Bant", "Önsel", "Gözlem ağırlığı", "Kaynaklar", "Kontrol"]
    ws = {n: wb.create_sheet(n) for n in names}
    for n, tab in (("Başla", NAVY), ("Özet", NAVY), ("Varsayımlar", "F2C100")):
        ws[n].sheet_properties.tabColor = tab
    for n in names[3:10]:
        ws[n].sheet_properties.tabColor = TEAL
    for n in names[10:15]:
        ws[n].sheet_properties.tabColor = AMBER
    for n in names[15:]:
        ws[n].sheet_properties.tabColor = "9AA5B1"

    def monthcol(s, lo=0, hi=N):
        for j in range(lo, hi):
            put(s, f"A{row(j)}", months[j].to_pydatetime(), fmt=MON, al=Alignment(horizontal="left"))

    def freeze(s, ref, w0=12, cols=None, w=11):
        s.freeze_panes = ref
        s.column_dimensions["A"].width = w0
        for q in range(2, (cols or 1) + 1):
            s.column_dimensions[L(q)].width = w

    # ---------- raw TÜİK ----------
    cls = [c for b in B for c in C.BLOCKS[b]]
    tcols = ["0", "OKTG_2_2_1_1", "0116", "0117", "01167", "01168", "01176", "01179", *cls, "TARIM"]
    TC = {c: L(2 + q) for q, c in enumerate(tcols)}
    owner = {c: b for b in B for c in C.BLOCKS[b]}
    s = ws["TÜİK endeks"]
    title(s, "TÜİK endeksleri (2025=100)", "TÜİK SDMX servisinden. Sarı satırlara yeni ayın endekslerini girin: bütün TÜFE sütunları dolunca model o ayı gerçekleşme sayar.")
    head(s, 3, ["TÜİK kodu", *["TÜFE" if c == "0" else c for c in tcols]])
    head(s, 4, ["Kalem", *["TÜFE manşet" if c == "0" else "Taze meyve-sebze (özel gösterge)" if c.startswith("OKTG") else
                           "Tarım ÜFE genel (2020=100)" if c == "TARIM" else "Meyve" if c == "0116" else "Sebze" if c == "0117" else
                           "Kuru/işlenmiş" if len(c) == 5 else TR[owner[c]] for c in tcols]], h=44)
    monthcol(s)
    src = {c: idx[c] for c in tcols if c in idx}
    src["OKTG_2_2_1_1"], src["TARIM"] = sp, farm
    for c in tcols:
        v = src[c].reindex(months)
        for j in range(N):
            ref = f"{TC[c]}{row(j)}"
            if np.isfinite(v.iloc[j]):
                put(s, ref, float(v.iloc[j]), F_IN, "0.00")
            elif j >= I0:
                put(s, ref, None, F_IN, "0.00", FILL_IN)
    freeze(s, "B6", 13, len(tcols) + 1)
    TE = "'TÜİK endeks'!"
    need = [c for c in tcols if c != "TARIM"]
    n_need = len(need)
    rng_need = lambda r: f"{TE}{TC[need[0]]}{r}:{TC[need[-1]]}{r}"  # noqa: E731

    # ---------- weights by class ----------
    s = ws["TÜİK ağırlık"]
    title(s, "TÜFE sepet ağırlıkları, yüzde", "2026: TÜİK'in resmî alt kalem ağırlıkları. 2005-2025: TÜİK alt düzeyi yayımlamıyor, zincir endekslerden çözüldü (ana gruplarda resmî değerle en büyük fark 0,02 puan, 2016-2025).")
    wcols = tcols[2:-1]
    head(s, 3, ["Yıl", *["", ""], *wcols])
    head(s, 4, ["Kalem", *["", ""], *["Meyve" if c == "0116" else "Sebze" if c == "0117" else "Kuru/işlenmiş" if len(c) == 5 else TR[owner[c]] for c in wcols]], h=44)
    yrow = lambda y: 6 + y - 2005  # noqa: E731
    for y in range(2005, 2027):
        put(s, f"A{yrow(y)}", str(y))
        miss = idx[idx.index.year == y].isna().any()
        for c in wcols:
            if c in cls and miss[c]:
                continue                    # the class did not exist yet
            if len(c) == 5 and y != 2026:
                continue                    # only the 2026 split is used
            put(s, f"{TC[c]}{yrow(y)}", float(100 * aw.loc[y, c]), F_IN, "0.000")
    put(s, f"A{yrow(2027)}", "2027 (yeni)")
    put(s, f"A{yrow(2028)}", "2027 kullanılan")
    for c in wcols:
        put(s, f"{TC[c]}{yrow(2027)}", None, F_IN, "0.000", FILL_IN)
        put(s, f"{TC[c]}{yrow(2028)}", f"=IF(COUNT(${TC[wcols[0]]}${yrow(2027)}:${TC[wcols[-1]]}${yrow(2027)})={len(wcols)},{TC[c]}{yrow(2027)},{TC[c]}{yrow(2026)})", fmt="0.000")
    put(s, f"A{yrow(2030)}", "2027 ağırlıkları şubatta açıklanır. Sarı satır tamamen dolana kadar model 2026 ağırlıklarını kullanır.", font(color=MUTE))
    freeze(s, "B6", 17, len(tcols) + 1)
    TW = "'TÜİK ağırlık'!"
    wr = lambda y: yrow(2028) if y == 2027 else yrow(y)  # noqa: E731

    # ---------- fresh / dry split ----------
    s = ws["Taze ayrım"]
    title(s, "Meyve ve sebzeyi taze ve kuru/işlenmiş diye ayırma", "Aralık=1 göreli fiyatlar. Taze payı (q), toplamı en iyi açıklayan pay olarak her yıl en küçük kareyle bulunur, 0,30-0,95 arasında tutulur.")
    head(s, 4, ["Ay", "Meyve+sebze", "Kuru/işlenmiş", "Taze", "(M-K)x(T-K)", "(T-K)²", "Ay dolu mu"])
    monthcol(s)
    KW = "'Kalem ağırlık'!"
    base = lambda j: 0 if months[j].year == 2005 else j - months[j].month  # noqa: E731
    for j in range(N):
        r, b, y = row(j), row(base(j)), months[j].year
        full = f"COUNT({rng_need(r)})={n_need}"
        if j >= I0:
            prev = "" if j == I0 else f",G{r - 1}=1"
            put(s, f"G{r}", f"=IF(AND({full}{prev}),1,0)", fmt="0")
        else:
            put(s, f"G{r}", 1, fmt="0")
        g = lambda f: f"={f}" if j < I0 else f'=IF(G{r}=1,{f},"")'  # noqa: E731, B023
        w = wr(y)
        put(s, f"B{r}", g(f"({TW}{TC['0116']}{w}*{TE}{TC['0116']}{r}/{TE}{TC['0116']}{b}+{TW}{TC['0117']}{w}*{TE}{TC['0117']}{r}/{TE}{TC['0117']}{b})/({TW}{TC['0116']}{w}+{TW}{TC['0117']}{w})"), fmt="0.0000")
        a1, a2 = TC["01167"], TC["01179"]
        put(s, f"C{r}", g(f"SUMPRODUCT({TW}{a1}{yrow(2026)}:{a2}{yrow(2026)},{TE}{a1}{r}:{a2}{r}/{TE}{a1}{b}:{a2}{b})/SUM({TW}{a1}{yrow(2026)}:{a2}{yrow(2026)})"), fmt="0.0000")
        put(s, f"D{r}", g(f"{TE}{TC['OKTG_2_2_1_1']}{r}/{TE}{TC['OKTG_2_2_1_1']}{b}"), fmt="0.0000")
        put(s, f"E{r}", g(f"(B{r}-C{r})*(D{r}-C{r})"), fmt="0.000000")
        put(s, f"F{r}", g(f"(D{r}-C{r})^2"), fmt="0.000000")
    freeze(s, "B6", 12, 7, 15)
    TA = "'Taze ayrım'!"

    # ---------- block weights ----------
    s = ws["Kalem ağırlık"]
    title(s, "28 kalemin sepetteki payı", "Sınıf ağırlıklarının toplamı; her yıl toplamı 1 olacak şekilde.")
    BC = {b: L(2 + q) for q, b in enumerate(B)}
    head(s, 4, ["Yıl", *[TR[b] for b in B], "Toplam", "Taze payı (q)", "Ham toplam"], h=58)
    lastb, colT, colQ, colH = BC[B[-1]], L(2 + NB), L(3 + NB), L(4 + NB)
    for y in range(2005, 2028):
        r, w = yrow(y), wr(y)
        put(s, f"A{r}", str(y))
        js = [j for j in range(N) if months[j].year == y and j < I0]
        if y == 2027:
            put(s, f"{colQ}{r}", f"={colQ}{r - 1}", fmt="0.000")
        else:
            put(s, f"{colQ}{r}", f"=MAX(0.3,MIN(0.95,SUM({TA}E{row(js[0])}:E{row(js[-1])})/SUM({TA}F{row(js[0])}:F{row(js[-1])})))", fmt="0.000")
        w2 = f"({TW}{TC['0116']}{w}+{TW}{TC['0117']}{w})"
        put(s, f"{colH}{r}", f"={w2}+SUM({TW}{TC[cls[0]]}{w}:{TC[cls[-1]]}{w})", fmt="0.000")
        for b in B:
            f = f"{colQ}{r}*{w2}" if b == "fresh" else f"(1-{colQ}{r})*{w2}" if b == "dry_veg" else \
                f"SUM({TW}{TC[C.BLOCKS[b][0]]}{w}:{TC[C.BLOCKS[b][-1]]}{w})"
            put(s, f"{BC[b]}{r}", f"={f}/${colH}{r}", fmt="0.00%")
        put(s, f"{colT}{r}", f"=SUM(B{r}:{lastb}{r})", fmt="0.00%")
    freeze(s, "B6", 10, NB + 4, 13)

    # ---------- daily and monthly EVDS ----------
    s = ws["EVDS günlük"]
    title(s, "Günlük kur ve petrol (TCMB EVDS)", "Dolar ve euro: döviz alış, TL (2005 öncesi yeni liraya çevrildi). Brent: dolar/varil. Yeni günleri tablonun altına ekleyebilirsiniz.")
    head(s, 3, ["EVDS kodu", "TP.DK.USD.A", "TP.DK.EUR.A", "TP.BRENTPETROL.EUBP", ""])
    head(s, 4, ["Gün", "USD/TRY", "EUR/TRY", "Brent", "Sepet (yarı dolar, yarı euro)"])
    dd = pd.DataFrame({"u": S["TP.DK.USD.A"].where(S["TP.DK.USD.A"] < 1000, S["TP.DK.USD.A"] / 1e6),
                       "e": S["TP.DK.EUR.A"].where(S["TP.DK.EUR.A"] < 1000, S["TP.DK.EUR.A"] / 1e6),
                       "b": S["TP.BRENTPETROL.EUBP@D"]})
    dd = dd[dd.index >= "2004-12-01"].dropna(how="all")
    for q, (day, x) in enumerate(dd.iterrows()):
        r = 6 + q
        put(s, f"A{r}", day.to_pydatetime(), fmt="dd.mm.yyyy", al=Alignment(horizontal="left"))
        for c, v in zip("BCD", x):
            if np.isfinite(v):
                put(s, f"{c}{r}", float(v), F_IN, "0.0000" if c != "D" else "0.00")
        put(s, f"E{r}", f'=IF(COUNT(B{r}:C{r})=2,0.5*B{r}+0.5*C{r},"")', fmt="0.0000")
    DL_ = 5 + len(dd) + 400                       # room for new days
    freeze(s, "B6", 13, 5, 18)
    GD = "'EVDS günlük'!"

    s = ws["EVDS aylık"]
    title(s, "Aylık EVDS serileri", "Kur ve Brent, günlük sayfadan ortalamayla hesaplanır. Sarı hücrelere yeni ayın Yİ-ÜFE değerlerini girebilirsiniz.")
    ecol = [("fx", "Sepet kur, ay ort.", "günlükten"), ("brent", "Brent, ay ort.", "günlükten"),
            ("ppi", "Yİ-ÜFE genel", C.PPI["ppi"]), ("ppi_c", "Yİ-ÜFE imalat", C.PPI["ppi_c"]),
            ("ppi_food", "Yİ-ÜFE gıda imalatı", C.PPI["ppi_food"]), ("ppi_energy", "Yİ-ÜFE elektrik, gaz", C.PPI["ppi_energy"]),
            ("wage", "Net asgari ücret, TL", "Çalışma Bakanlığı"), ("s0", "Anket: bu ay, %", "TP.PKAUO.S01.A.U"),
            ("s1", "Anket: gelecek ay, %", "TP.PKAUO.S01.B.U"), ("s2", "Anket: 2 ay sonra, %", "TP.PKAUO.S01.C.U"),
            ("s12", "Anket: 12 ay sonra yıllık, %", "TP.PKAUO.S01.E.U"), ("sye", "Anket: yıl sonu yıllık, %", "TP.PKAUO.S01.D.U"),
            ("usd12", "Anket: 12 ay sonra USD/TRY", "TP.PKAUO.S05.C.U")]
    EC = {k: L(2 + q) for q, (k, *_) in enumerate(ecol)}
    head(s, 3, ["EVDS kodu", *[c for *_, c in ecol]])
    head(s, 4, ["Ay", *[n for _, n, _ in ecol]], h=44)
    monthcol(s)
    put(s, "A5", pd.Timestamp("2004-12-01").to_pydatetime(), fmt=MON, al=Alignment(horizontal="left"))
    mw = pd.Series({pd.Timestamp(k): v for k, v in C.MIN_WAGE.items()})
    wg = mw.reindex(pd.date_range("2004-01-01", months[-1], freq="MS")).ffill()
    wg[pd.Timestamp("2026-01-01"):] = WAGE_OLD
    wg_old_scale = float(mw[pd.Timestamp("2026-01-01")])
    vals = {k: S[c] for k, c in C.PPI.items()}
    vals |= {f"s{h}": S[c] for h, c in C.SURVEY.items()} | {"sye": S["TP.PKAUO.S01.D.U"], "usd12": S["TP.PKAUO.S05.C.U"]}
    for j in range(-1, N):
        r = row(j)
        when = months[j] if j >= 0 else pd.Timestamp("2004-12-01")
        for k, c in (("fx", "E"), ("brent", "D")):
            if j <= I0:
                x = f"AVERAGEIFS({GD}${c}$6:${c}${DL_},{GD}$A$6:$A${DL_},\">=\"&A{r},{GD}$A$6:$A${DL_},\"<\"&EDATE(A{r},1))"
                put(s, f"{EC[k]}{r}", f"={x}", fmt="0.0000")
        for k in ("ppi", "ppi_c", "ppi_food", "ppi_energy", "s0", "s1", "s2", "s12", "sye", "usd12"):
            v = vals[k].get(when, np.nan)
            if np.isfinite(v):
                put(s, f"{EC[k]}{r}", float(v), F_IN, "0.00")
            elif j >= I0 and k.startswith("ppi"):
                put(s, f"{EC[k]}{r}", None, F_IN, "0.00", FILL_IN)
        if j < I0:
            # gross series in the script until 2025, net for 2026: only the growth rate enters the model
            put(s, f"{EC['wage']}{r}", float(wg[when]) if when.year < 2026 else wg_old_scale, F_IN, "#,##0.00")
    put(s, f"{EC['wage']}4", "Brüt asgari ücret, TL (yalnız artışı kullanılır)", font(bold=True, color="FFFFFF"), fill=FILL_H, al=Alignment(wrap_text=True, horizontal="center", vertical="center"))
    freeze(s, "B6", 13, len(ecol) + 1, 15)
    EM = "'EVDS aylık'!"

    # ---------- assumptions ----------
    s = ws["Varsayımlar"]
    title(s, "Varsayımlar ve yargılar", "Yalnız sarı hücreleri değiştirin. Bütün kitap seçtiğiniz senaryoya göre yeniden hesaplanır.")
    s.column_dimensions["A"].width = 44
    for q in range(2, 17):
        s.column_dimensions[L(q)].width = 13
    put(s, "A4", "Çalışan senaryo", font(bold=True, size=12))
    put(s, "B4", "Nötr", font(bold=True, size=12, color="0000FF"), fill=FILL_IN)
    s.merge_cells("B4:C4")
    dv = DataValidation(type="list", formula1="$C$7:$F$7", allow_blank=False)
    s.add_data_validation(dv)
    dv.add("B4")
    put(s, "D4", "Listeden seçin: Nötr, Zayıf lira, Petrol şoku, Benim senaryom", font(color=MUTE))
    head(s, 7, ["Senaryo girdileri", "Kullanılan", "Nötr", "Zayıf lira", "Petrol şoku", "Benim senaryom", "Açıklama"])
    lastd = f"LOOKUP(9.99E+307,{GD}$B$6:$B${DL_})"
    lastb_ = f"LOOKUP(9.99E+307,{GD}$D$6:$D${DL_})"
    surv = f"={EM}{EC['usd12']}{RF}"
    inp = [
        ("USD/TRY, 12 ay sonra (Aralık 2027)", surv, "=C8*1.1", "=C8", "=C8", "0.00", "Nötr: TCMB Piyasa Katılımcıları Anketi, Aralık 2026. Aradaki aylara eşit oranlı yayılır."),
        ("Brent, ocaktan sonra, dolar", f"={lastb_}", "=C9", "=C9*1.3", "=C9", "0.00", "Nötr: 29 Aralık 2026'daki son fiyat, yıl boyunca sabit."),
        ("Net asgari ücret, Ocak 2027, TL", WAGE_NEW, "=C10", "=C10", "=C10", "#,##0.0", "22 Aralık 2026'da açıklandı."),
        ("Asgari ücrete temmuz ara zammı, %", 0, "=C11", "=C11", "=C11", "0.0", "Nötr: ara zam yok."),
        ("Akaryakıtta otomatik ÖTV artışı, ocak (1 var, 0 yok)", 0, "=C12", "=C12", "=C12", "0", "31 Aralık 2026 kararı ocak-haziran artışını durdurdu."),
        ("Akaryakıtta otomatik ÖTV artışı, temmuz (1 var, 0 yok)", 1, "=C13", "=C13", "=C13", "0", "Temmuz için karar yok; nötrde artış yapılır sayılıyor."),
    ]
    for q, (lab, *v, fm, why) in enumerate(inp):
        r = 8 + q
        put(s, f"A{r}", lab)
        put(s, f"B{r}", f"=INDEX(C{r}:F{r},MATCH($B$4,$C$7:$F$7,0))", font(bold=True), fm)
        for c, x in zip("CDEF", v):
            put(s, f"{c}{r}", x, F_IN if not str(x).startswith("='") else F_LINK, fm, FILL_IN if c == "F" else None)
        put(s, f"G{r}", why, font(color=MUTE), al=Alignment(indent=1))
    put(s, "A15", "Bugünkü düzeyler", font(bold=True))
    now = [("USD/TRY, son gün", f"={lastd}", "0.00"), ("Brent, son gün", f"={lastb_}", "0.00"), ("Net asgari ücret, 2026, TL", WAGE_OLD, "#,##0.0")]
    for q, (lab, f, fm) in enumerate(now):
        put(s, f"A{16 + q}", lab)
        put(s, f"B{16 + q}", f, F_IN if not str(f).startswith("=") else font(), fm)
    # monthly paths
    head(s, 21, ["Aylık yollar", *[None] * 13])
    for h in range(13):
        put(s, f"{L(2 + h)}21", months[I0 + h].to_pydatetime(), font(bold=True, color="FFFFFF"), MON, FILL_H, Alignment(horizontal="center"))
    AS = "Varsayımlar!"

    def nowcast(col):
        n = f"COUNTIFS({GD}$A$6:$A${DL_},\">=\"&{EM}$A{RF},{GD}$A$6:$A${DL_},\"<\"&{EM}$A{RF + 1},{GD}${col}$6:${col}${DL_},\">0\")"
        k = EC["fx" if col == "E" else "brent"]
        last = f"LOOKUP(9.99E+307,{GD}${col}$6:${col}${DL_})"
        return f"(MIN({n}/21,1)*{EM}{k}{RF}+(1-MIN({n}/21,1))*{last})", last, f"{EM}{k}{RF - 1}"

    avf, laf, pvf = nowcast("E")
    avb, lab_, pvb = nowcast("D")
    put(s, "A22", "Kur sepeti, aylık değişim, % (model)")
    put(s, "A23", "Kur sepeti, sizin değeriniz, % (boş olabilir)")
    put(s, "A24", "Kur sepeti, kullanılan, log x100")
    put(s, "A25", "USD/TRY, ay ortalaması (yaklaşık)")
    put(s, "A26", "Brent, kullanılan, log x100")
    put(s, "A27", "Asgari ücret, kullanılan, log x100")
    for h in range(13):
        c = L(2 + h)
        g = "100*LN($B$8/$B$16)/12"
        f = f"100*LN({avf}/{pvf})" if h == 0 else f"{g}+100*LN({laf}/{avf})" if h == 1 else g
        put(s, f"{c}22", f"=100*(EXP(({f})/100)-1)", fmt="0.00")
        put(s, f"{c}23", None, F_IN, "0.00", FILL_IN)
        put(s, f"{c}24", f'=100*LN(1+IF({c}23="",{c}22,{c}23)/100)', fmt="0.000")
        put(s, f"{c}25", f"=AVERAGEIFS({GD}$B$6:$B${DL_},{GD}$A$6:$A${DL_},\">=\"&{EM}$A{RF},{GD}$A$6:$A${DL_},\"<\"&{EM}$A{RF + 1})" if h == 0 else f"={L(1 + h)}25*EXP({c}24/100)", fmt="0.00")
        put(s, f"{c}26", f"=100*LN({avb}/{pvb})" if h == 0 else f"=100*LN({lab_}/{avb})+100*LN($B$9/$B$17)" if h == 1 else 0, fmt="0.000")
        put(s, f"{c}27", "=100*LN($B$10/$B$18)" if h == 1 else "=100*LN(1+$B$11/100)" if h == 7 else 0, fmt="0.000")
    head(s, 30, ["Kaleme eklenen puan (yargı)", *[None] * 13])
    for h in range(13):
        put(s, f"{L(2 + h)}30", months[I0 + h].to_pydatetime(), font(bold=True, color="FFFFFF"), MON, FILL_H, Alignment(horizontal="center"))
    put(s, "A31", "Örnek: elektriğe ocakta yüzde 20 zam bekliyorsanız Elektrik satırında ocak sütununa 20 yazın. Modelin o ayki tahmininin üstüne eklenir; bütün senaryolarda geçerlidir.", font(color=MUTE))
    JR = {}
    byw = sorted(B, key=lambda b: -W.loc[2026, b])
    for q, b in enumerate(byw):
        JR[b] = 32 + q
        put(s, f"A{32 + q}", TR[b])
        for h in range(13):
            put(s, f"{L(2 + h)}{32 + q}", None, F_IN, "0.0", FILL_IN)
    s.freeze_panes = "B5"

    # ---------- wholesale market ----------
    s = ws["Hal"]
    title(s, "Günlük hal fiyatlarından taze meyve-sebze", "İzmir Büyükşehir Belediyesi açık verisi, 513 bin fiyat. Sınıf değerleri: aynı ürünün bu ayki ortalaması / geçen ayki ortalaması, log x100. Yeni ay için sarı satırı doldurursanız o ayın taze kalemi hal denklemiyle tahmin edilir.")
    hn = {"01161": "Muz, tropik", "01162": "Turunçgil", "01163": "Elma, taş çekirdekli", "01164": "Çilek, üzüm", "01165": "Karpuz, kavun, nar", "01171": "Yapraklı", "01172": "Domates, biber, patlıcan", "01173": "Taze fasulye, bezelye", "01174": "Kök, soğan, mantar", "01175": "Patates"}
    hc = list(F.CLASS)
    head(s, 3, ["TÜİK sınıfı", *hc, "", "", ""])
    head(s, 4, ["Ay", *[hn[c] for c in hc], "Hal endeksi", "Resmî taze TÜFE", "Hal denklemi"], h=44)
    put(s, "A5", "Ağırlık, %", font(bold=True))
    for q, c in enumerate(hc):
        put(s, f"{L(2 + q)}5", float(100 * hw[c]), F_IN, "0.000")
    cl = hal_classes(hal)
    monthcol(s)
    hl = L(1 + len(hc))
    HX, HA, HF = L(2 + len(hc)), L(3 + len(hc)), L(4 + len(hc))
    for j in range(N):
        r = row(j)
        if months[j] in cl.index:
            for q, c in enumerate(hc):
                v = cl.at[months[j], c] if c in cl else np.nan
                if np.isfinite(v):
                    put(s, f"{L(2 + q)}{r}", float(v), F_IN, "0.0")
        elif j > I0:
            for q in range(len(hc)):
                put(s, f"{L(2 + q)}{r}", None, F_IN, "0.0", FILL_IN)
        if months[j] >= pd.Timestamp("2006-01-01"):
            put(s, f"{HX}{r}", f'=IF(COUNT(B{r}:{hl}{r})=0,"",SUMPRODUCT($B$5:${hl}$5,B{r}:{hl}{r})/SUMPRODUCT($B$5:${hl}$5,--ISNUMBER(B{r}:{hl}{r})))', fmt="0.0")
    hcoef = L(7 + len(hc))
    hcl, hcv = hcoef, L(8 + len(hc))
    head(s, 4, ["Hal denklemi katsayıları", "Değer"], col=7 + len(hc), h=44)
    hlab = ["Sabit", *[f"{x} etkisi" for x in AY], "Taze artış, 1 ay önce", "2 ay önce", "3 ay önce", "Son 12 ay ort.", "TÜFE son 12 ay ort.", "Hal endeksi, bu ay", "Hal endeksi, 1 ay önce", "Hal endeksi, 2 ay önce"]
    for q, (x, v) in enumerate(zip(hlab, hal_b)):
        put(s, f"{hcl}{6 + q}", x)
        put(s, f"{hcv}{6 + q}", float(v), F_IN, "0.0000")
    hb = lambda q: f"${hcv}${6 + q}"  # noqa: E731
    freeze(s, "B6", 13, 4 + len(hc), 12)
    s.column_dimensions[hcl].width = 26

    # ---------- coefficients ----------
    s = ws["Katsayılar"]
    title(s, "Tahminde kullanılan katsayılar", "33 denklem x 54 açıklayıcı. Boş hücre: o açıklayıcı bu denklemde yok. Kaynak: asıl modelin 30 Kasım 2026'ya kadarki veriyle kestirimi; 'Denklem kur' sayfasında Excel ile yeniden hesaplayabilirsiniz.")
    RC = {k: L(4 + q) for q, k in enumerate(KEYS)}          # same letters in Hesap
    head(s, 3, ["", "", "Tür", *[{"const": "sabit", "month": "ay", "own": "kendi", "cross": "genel", "driver": "maliyet"}[k] for _, _, k, _ in REG]], h=18)
    head(s, 4, ["Kalem", "Kod", "Tür", *[x for _, x, *_ in REG]], h=72)
    KR = {k: 6 + q for q, k in enumerate(ITEMS)}
    for k in ITEMS:
        r = KR[k]
        put(s, f"A{r}", TR[k])
        put(s, f"B{r}", k, font(color=MUTE))
        put(s, f"C{r}", "üretici" if k in PROD else "TÜFE", font(color=MUTE))
        for key, v in zip(used(k), mod.eq[k]):
            put(s, f"{RC[key]}{r}", float(v), F_IN, "0.0000")
    freeze(s, "D6", 34, NR + 3, 10)
    KS = "Katsayılar!"

    # ---------- series ----------
    s = ws["Seri"]
    scol = ["cpi", *ITEMS, "fx", "brent", "wage", "oil", "food"]
    SC = {k: L(2 + q) for q, k in enumerate(scol)}
    title(s, "Aylık değişimler, log x100", f"{months[I0 - 1]:%m.%Y} ve öncesi gerçekleşme, sonrası tahmin (sarımsı satırlar). Yeni ayın endeksi girilince tahmin yerini gerçekleşmeye bırakır.")
    sn = {"cpi": "TÜFE", "fx": "Kur sepeti", "brent": "Brent", "wage": "Asgari ücret", "oil": "TL petrol", "food": "Gıda sepeti"}
    head(s, 3, ["Kod", *scol])
    head(s, 4, ["Ay", *[sn.get(k) or TR[k] for k in scol], "Durum"], h=58)
    monthcol(s)
    ST = L(2 + len(scol))
    SE = "Seri!"
    HR = {}                                                  # (h, item) -> row of Hesap
    for h in range(13):
        for q, k in enumerate(ITEMS):
            HR[h, k] = 6 + h * NI + q
    YC = {b: L(2 + q) for q, b in enumerate(B)}              # columns of Endeks
    tint = PatternFill("solid", fgColor="FFFDF0")
    res_col, j_col = L(6 + NR + len(KG)), L(5 + NR + len(KG))
    wl, wf_ = yrow(2026), (BC[C.FOOD[0]], BC[C.FOOD[-1]])
    for j in range(1, N):
        r, fc, h = row(j), j >= I0, j - I0
        fl = tint if fc else None
        act = f"{TA}$G{r}=1"
        hd = f"100*LN({TE}{TC['0']}{r}/{TE}{TC['0']}{r - 1})"
        dec = row(j - months[j].month) if months[j].year > 2005 else row(0)
        wrow = f"{KW}$B${yrow(months[j].year)}:${lastb}${yrow(months[j].year)}"
        lv = lambda q: f"Endeks!$B${q}:${YC[B[-1]]}${q}"  # noqa: E731
        agg = f"100*LN(SUMPRODUCT({wrow},{lv(r)}/{lv(dec)})/SUMPRODUCT({wrow},{lv(r - 1)}/{lv(dec)}))"
        put(s, f"{SC['cpi']}{r}", f"=IF({act},{hd},{agg})" if fc else f"={hd}", font(bold=True), "0.000", fl)
        for k in ITEMS:
            ref = f"{SC[k]}{r}"
            if k in B:
                hist = f"100*LN(Endeks!{YC[k]}{r}/Endeks!{YC[k]}{r - 1})"
                if not fc:
                    f = f"={hist}"
                elif k == "fresh":
                    f = f"=IF({act},'Yeni ay'!{YC[k]}{6 + h},IF(Hal!{HF}{r}<>\"\",Hal!{HF}{r}+Hesap!{j_col}{HR[h, k]},Hesap!{res_col}{HR[h, k]}))"
                else:
                    f = f"=IF({act},'Yeni ay'!{YC[k]}{6 + h},Hesap!{res_col}{HR[h, k]})"
            else:
                raw = f"{TE}{TC['TARIM']}" if k == "farm" else f"{EM}{EC[k]}"
                ch = f"100*LN({raw}{r}/{raw}{r - 1})"
                if k == "farm" and months[j] <= farm.index.min():
                    continue                                  # TÜİK's series starts in 2010
                f = f'=IF(COUNT({raw}{r - 1}:{raw.split("!")[1]}{r})=2,{ch},Hesap!{res_col}{HR[h, k]})' if fc else f"={ch}"
            put(s, ref, f, fmt="0.000", fill=fl)
        for k, ar in (("fx", 24), ("brent", 26), ("wage", 27)):
            put(s, f"{SC[k]}{r}", f"={AS}{L(2 + h)}{ar}" if fc else f"=100*LN({EM}{EC[k]}{r}/{EM}{EC[k]}{r - 1})", F_LINK if fc else None, "0.000", fl)
        put(s, f"{SC['oil']}{r}", f"={SC['fx']}{r}+{SC['brent']}{r}", fmt="0.000", fill=fl)
        put(s, f"{SC['food']}{r}", f"=SUMPRODUCT({SC[C.FOOD[0]]}{r}:{SC[C.FOOD[-1]]}{r},{KW}${wf_[0]}${wl}:${wf_[1]}${wl})/SUM({KW}${wf_[0]}${wl}:${wf_[1]}${wl})", fmt="0.000", fill=fl)
        put(s, f"{ST}{r}", f'=IF({act},"gerçekleşti","tahmin")' if fc else "gerçekleşti", font(color=MUTE), fill=fl)
    freeze(s, "B6", 12, len(scol) + 2, 11)

    # Hal columns that need Seri
    s = ws["Hal"]
    for j in range(16, N):
        r, x, p = row(j), f"{SE}{SC['fresh']}", f"{SE}{SC['cpi']}"
        if j < I0:
            put(s, f"{HA}{r}", f"={x}{r}", F_LINK, "0.0")
        if j >= I0 - 24:
            a12 = lambda z: f"SUM({z}{r - 12}:{z.split('!')[1]}{r - 1})/12"  # noqa: E731, B023
            f = f"{hb(0)}+{hb(months[j].month)}+{hb(13)}*{x}{r - 1}+{hb(14)}*{x}{r - 2}+{hb(15)}*{x}{r - 3}+{hb(16)}*{a12(x)}+{hb(17)}*{a12(p)}+{hb(18)}*{HX}{r}+{hb(19)}*{HX}{r - 1}+{hb(20)}*{HX}{r - 2}"
            put(s, f"{HF}{r}", f'=IF(COUNT({HX}{r - 2}:{HX}{r})=3,{f},"")', fmt="0.0")

    # ---------- levels ----------
    s = ws["Endeks"]
    title(s, "28 kalemin endeksi (Ocak 2005=1)", "Gerçekleşen aylar: yıl içinde sınıf endekslerinin önceki aralığa göre ağırlıklı ortalaması, TÜİK'in yöntemiyle. Tahmin ayları: önceki ay x aylık değişim.")
    head(s, 4, ["Ay", *[TR[b] for b in B], "TÜFE manşet (2025=100)", "TÜFE yıllık, %", "TÜFE aylık, %"], h=58)
    monthcol(s)
    IH, IY, IM = L(2 + NB), L(3 + NB), L(4 + NB)
    idn = idx.reindex(months)

    def rel(b, r, bs, y, hist):
        w = wr(y)
        if b == "fresh":
            return f"{TA}D{r}"
        if b == "dry_veg":
            q = f"{KW}{colQ}{yrow(y)}"
            return f"({TA}B{r}-{q}*{TA}D{r})/(1-{q})"
        cs = C.BLOCKS[b]
        gap = [c for c in cs if hist and idn[c][[z.year == y for z in months]].iloc[:11].isna().any()]
        if not gap:
            z = f"{TC[cs[0]]}%d:{TC[cs[-1]]}%d"
            return f"SUMPRODUCT({TW}{z % (w, w)},{TE}{z % (r, r)}/{TE}{z % (bs, bs)})/SUM({TW}{z % (w, w)})"
        ok = [c for c in cs if c not in gap]
        return "(" + "+".join(f"{TW}{TC[c]}{w}*{TE}{TC[c]}{r}/{TE}{TC[c]}{bs}" for c in ok) + ")/(" + "+".join(f"{TW}{TC[c]}{w}" for c in ok) + ")"

    for j in range(N):
        r, bs, y, fc = row(j), row(base(j)), months[j].year, j >= I0
        for b in B:
            c = YC[b]
            if j == 0:
                f = 1
            elif fc:
                f = f"={c}{r - 1}*EXP({SE}{SC[b]}{r}/100)"
            else:
                f = f"={c}{bs}*{rel(b, r, bs, y, True)}"
            put(s, f"{c}{r}", f, fmt="0.0000", fill=tint if fc else None)
        put(s, f"{IH}{r}", f"={TE}{TC['0']}{r}" if not fc else f"={IH}{r - 1}*EXP({SE}{SC['cpi']}{r}/100)", font(bold=True), "0.00", tint if fc else None)
        if j >= 12:
            put(s, f"{IY}{r}", f"=100*({IH}{r}/{IH}{r - 12}-1)", font(bold=True), "0.00", tint if fc else None)
        if j >= 1:
            put(s, f"{IM}{r}", f"=100*({IH}{r}/{IH}{r - 1}-1)", font(bold=True), "0.00", tint if fc else None)
    freeze(s, "B6", 12, NB + 4, 12)

    # typed-in new months, kept apart from the forecast to avoid a circle
    s = wb.create_sheet("Yeni ay", index=names.index("Taze ayrım") + 1)
    s.sheet_properties.tabColor = "9AA5B1"
    title(s, "Girilen yeni ayların kalem değişimleri, log x100", "TÜİK endeks sayfasındaki sarı satırlar dolunca hesaplanır.")
    head(s, 4, ["Ay", *[TR[b] for b in B]], h=58)
    for h in range(13):
        j = I0 + h
        r, bs, y = row(j), row(base(j)), months[j].year
        put(s, f"A{6 + h}", months[j].to_pydatetime(), fmt=MON, al=Alignment(horizontal="left"))
        for b in B:
            put(s, f"{YC[b]}{6 + h}", f'=IF({TA}G{r}=1,100*LN(Endeks!{YC[b]}{bs}*{rel(b, r, bs, y, False)}/Endeks!{YC[b]}{r - 1}),"")', fmt="0.000")
    freeze(s, "B6", 12, NB + 1, 12)

    # ---------- relative price ----------
    s = ws["Göreli"]
    title(s, "Kalemin manşete göre fiyatı, log x100", "Kalemin fiyatı son üç yıldaki ortalama konumundan uzaklaştıysa denklem bunu geri çeker.")
    head(s, 4, ["Ay", *[TR[b] for b in B]], h=58)
    monthcol(s)
    for j in range(N):
        r = row(j)
        for b in B:
            put(s, f"{YC[b]}{r}", f"=100*LN(Endeks!{YC[b]}{r}/Endeks!${IH}{r})" if j < I0 else f"={YC[b]}{r - 1}+{SE}{SC[b]}{r}-{SE}${SC['cpi']}{r}", fmt="0.00")
    freeze(s, "B6", 12, NB + 1, 12)

    # ---------- the calculation ----------
    s = ws["Hesap"]
    title(s, "Her kalem ve her ay için denklemin açık hesabı", "Sütunlar açıklayıcıların o aydaki değeri. Grup katkıları = değer x katsayı. Sonuç = denklem + yargı.")
    gc = {g: L(4 + NR + q) for q, (g, _) in enumerate(KG)}
    cEq, cJ, cRes, cW, cKey = (L(4 + NR + len(KG) + q) for q in range(5))
    assert (cJ, cRes) == (j_col, res_col)
    head(s, 3, ["", "", "", *KEYS], h=18)
    head(s, 4, ["Ay", "Kalem", "Kod", *[x for _, x, *_ in REG], *[n for _, n in KG], "Denklem toplamı", "Yargı", "Sonuç, log x100", "Sepet payı (önceki ay fiyatıyla)", "Anahtar"], h=72)
    sumr = lambda k, r, x, y: f"SUM({SE}{SC[k]}{r - y}:{SC[k]}{r - x})"  # noqa: E731
    for h in range(13):
        j = I0 + h
        r0, mo, y = row(j), months[j].month, months[j].year
        dec = row(j - mo)
        for k in ITEMS:
            r = HR[h, k]
            put(s, f"A{r}", months[j].to_pydatetime(), fmt=MON, al=Alignment(horizontal="left"))
            put(s, f"B{r}", TR[k])
            put(s, f"C{r}", k, font(color=MUTE))
            ref = lambda q, l: f"={SE}{SC[q]}{r0 - l}"  # noqa: E731, B023, E741
            v = {"const": 1, **{f"m{q}": int(q == mo) for q in range(1, 13)},
                 "own1": ref(k, 1), "own2": ref(k, 2), "own3": ref(k, 3), "own12": f"={sumr(k, r0, 1, 12)}/12",
                 "cpi3": f"={sumr('cpi', r0, 1, 3)}/3", "cpi12": f"={sumr('cpi', r0, 1, 12)}/12",
                 **{f"pace{q}": (f"={RC['cpi12']}{r}" if q == mo else 0) for q in (1, 7, 9)},
                 **{f"wage{q}": ref("wage", q) for q in range(3)}, **{f"fx{q}": ref("fx", q) for q in range(3)},
                 "fx36": f"={sumr('fx', r0, 3, 6)}/4", "fx712": f"={sumr('fx', r0, 7, 12)}/6"}
            if k in B:
                v["rp"] = f"=Göreli!{YC[k]}{r0 - 1}-SUM(Göreli!{YC[k]}{r0 - 36}:{YC[k]}{r0 - 1})/36"
            for q, sw in ((1, "$B$12"), (7, "$B$13")):
                six = f"{sumr('ppi', r0, 1, 6)}"
                v[f"ex{q}"] = 0 if q != mo else f"={six}*{AS}{sw}" if k == "fuel" else f"={six}"
            for q in ("oil", "fuel", "food"):
                v |= {f"{q}{z}": ref(q, z) for z in range(3)}
            for q in ("ppi_c", "ppi_food", "ppi_energy", "farm"):
                v |= {f"{q}1": ref(q, 1), f"{q}2": ref(q, 2), f"{q}36": f"={sumr(q, r0, 3, 6)}/4"}
            for key in used(k):
                put(s, f"{RC[key]}{r}", v[key], fmt="0.000")
            for g, _ in KG:
                ks = [x for x, _, _, z in REG if z == g]
                z1, z2 = RC[ks[0]], RC[ks[-1]]
                put(s, f"{gc[g]}{r}", f"=SUMPRODUCT({z1}{r}:{z2}{r},{KS}{z1}${KR[k]}:{z2}${KR[k]})", fmt="0.000")
            put(s, f"{cEq}{r}", f"=SUM({gc['mevsim']}{r}:{gc['maliyet']}{r})", fmt="0.000")
            put(s, f"{cJ}{r}", f"=100*LN(1+N({AS}{L(2 + h)}{JR[k]})/100)" if k in B else 0, fmt="0.000")
            put(s, f"{cRes}{r}", f"={cEq}{r}+{cJ}{r}", font(bold=True), "0.000")
            if k in B:
                wrow = f"{KW}$B${yrow(y)}:${lastb}${yrow(y)}"
                lv = lambda q: f"Endeks!$B${q}:${YC[B[-1]]}${q}"  # noqa: E731
                put(s, f"{cW}{r}", f"={KW}{BC[k]}{yrow(y)}*Endeks!{YC[k]}{r0 - 1}/Endeks!{YC[k]}{dec}/SUMPRODUCT({wrow},{lv(r0 - 1)}/{lv(dec)})", fmt="0.00%")
            put(s, f"{cKey}{r}", f"{TR[k]}|{h}", font(color=MUTE))
    s.freeze_panes = "D6"
    for c, w in (("A", 11), ("B", 34), ("C", 14)):
        s.column_dimensions[c].width = w
    s.column_dimensions[cKey].width = 34
    LASTH = HR[12, ITEMS[-1]]

    ctx = dict(locals())
    return wb, ctx


def hal_classes(hal):
    """The class columns behind cpi_fresh_nowcast.index(hal, w, 31)."""
    got = {}
    for c in F.CLASS:
        one = pd.Series({x: float(x == c) for x in F.CLASS})
        got[c] = F.index(hal, one, 31)
    return pd.DataFrame(got).replace([np.inf, -np.inf], np.nan)


def main():
    ap = argparse.ArgumentParser()
    for x in ("tuik", "evds", "work", "hal", "scores", "out"):
        ap.add_argument(f"--{x}", required=True)
    a = ap.parse_args()
    wb, ctx = build(a)
    from cpi_excel_pages import pages
    pages(wb, ctx, a)
    wb.save(a.out)
    print(json.dumps({s.title: [s.max_row, s.max_column] for s in wb}, ensure_ascii=False))


if __name__ == "__main__":
    main()
