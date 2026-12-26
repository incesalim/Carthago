"""Parsers for the specific TÜİK Excel tables we ingest.

Each parser turns a raw header-less DataFrame (from `client.download_table`)
into a list of `Row(code, period_date, value, label)` destined for the shared
`evds_series` table (codes prefixed `TUIK.*`, so the whole dashboard access
path — evdsMulti, push_to_d1, the chart-spec verifier — works unchanged).

All series are stored as the raw index LEVEL (quarterly → quarter-start date,
monthly → month-start); the dashboard derives m/m, y/y, q/q. Verified against
the Albaraka GDP + inflation reports (see reference_tuik_data_access memory).
"""
from __future__ import annotations

import csv
import re
from pathlib import Path
from typing import NamedTuple

import pandas as pd


class Row(NamedTuple):
    code: str
    period_date: str
    value: float
    label: str


_MONTHS_TR = {
    "ocak": 1, "şubat": 2, "mart": 3, "nisan": 4, "mayıs": 5, "haziran": 6,
    "temmuz": 7, "ağustos": 8, "eylül": 9, "ekim": 10, "kasım": 11, "aralık": 12,
}


# TÜİK marks revised years in the year cell itself: "2026(r)", with a footnote
# "(r) Figures were revised for the quarters." A plain int() rejected that cell,
# so the newest year silently dropped out of the parse every time it carried
# the marker, and the stored rows froze at an older vintage.
_YEAR_RE = re.compile(r"^\s*(\d{4})\s*(?:\([a-z]\))?\s*$", re.I)


def _year(x) -> int | None:
    """The year in a TÜİK year cell (2026, 2026.0, "2026", "2026(r)"), else None."""
    if isinstance(x, bool):
        return None
    if isinstance(x, (int, float)) and pd.notna(x) and float(x).is_integer():
        y = int(x)
    elif isinstance(x, str) and (m := _YEAR_RE.match(x)):
        y = int(m.group(1))
    else:
        return None
    return y if 1990 <= y <= 2035 else None


def _is_year(x) -> bool:
    return _year(x) is not None


def _num(x) -> float | None:
    if isinstance(x, (int, float)) and pd.notna(x):
        return float(x)
    return None


def _quarter_dates(year: int) -> list[str]:
    return [f"{year}-01-01", f"{year}-04-01", f"{year}-07-01", f"{year}-10-01"]


# ---------------------------------------------------------------------------
# National accounts — quarterly chain-volume index, stacked component blocks.
# Layout (consumption T6 / GFCF T8): a block header row has the component name
# in col0 and the first year in col1; continuation rows carry the year in col0.
# After the year cell: 4 index columns (Q1-4) then 4 y/y columns. We keep the
# index. `components` maps an English name substring → (code, label).
# ---------------------------------------------------------------------------
def parse_na_index(df: pd.DataFrame, components: dict[str, tuple[str, str]]) -> list[Row]:
    """`components` is checked in order, first substring match wins — so list
    more specific names first (Semi-durable / Non-durable before Durable).
    The component name sits in col0 of a header row (may be NaN on continuation
    rows → `cur` persists); the year is in col1 (fallback col0); the 4 index
    columns follow the year cell, then 4 y/y columns we ignore."""
    rows: list[Row] = []
    cur: tuple[str, str] | None = None
    for i in range(len(df)):
        r = df.iloc[i]
        c0 = r[0]
        if isinstance(c0, str) and c0.strip() and not _is_year(c0):
            low = c0.lower()
            cur = next((tgt for sub, tgt in components.items() if sub.lower() in low), None)
        ypos = 1 if _is_year(r[1]) else (0 if _is_year(r[0]) else None)
        if cur is None or ypos is None:
            continue
        year = _year(r[ypos])
        for d, col in zip(_quarter_dates(year), range(ypos + 1, ypos + 5)):
            v = _num(r[col]) if col < len(r) else None
            if v is not None:
                rows.append(Row(cur[0], d, v, cur[1]))
    return rows


# Order matters: specific names first (substring match, first wins).
CONSUMPTION = {
    "Semi-durable": ("TUIK.NA.CONS_SEMIDUR", "Consumption: semi-durable goods (chain vol.)"),
    "Non-durable": ("TUIK.NA.CONS_NONDUR", "Consumption: non-durable goods (chain vol.)"),
    "Durable goods": ("TUIK.NA.CONS_DURABLE", "Consumption: durable goods (chain vol.)"),
    "Services": ("TUIK.NA.CONS_SERVICES", "Consumption: services (chain vol.)"),
}
GFCF = {
    "Construction": ("TUIK.NA.GFCF_CONSTRUCTION", "Investment: construction (chain vol.)"),
    "Machinery and equipment": ("TUIK.NA.GFCF_MACHINERY", "Investment: machinery & equipment (chain vol.)"),
    "Other assets": ("TUIK.NA.GFCF_OTHER", "Investment: other assets (chain vol.)"),
}


# ---------------------------------------------------------------------------
# PPI Main Industrial Groupings — monthly index (sheet 18_t14).
# Layout: col0=year, col1=TR month, col2=EN month, col3-7 = 5 MIG columns.
# ---------------------------------------------------------------------------
_PPI_MIG = [
    (3, "TUIK.PPI.MIG_INTERMEDIATE", "PPI MIG: intermediate goods"),
    (4, "TUIK.PPI.MIG_DURABLE", "PPI MIG: durable consumer goods"),
    (5, "TUIK.PPI.MIG_NONDUR", "PPI MIG: non-durable consumer goods"),
    (6, "TUIK.PPI.MIG_ENERGY", "PPI MIG: energy"),
    (7, "TUIK.PPI.MIG_CAPITAL", "PPI MIG: capital goods"),
]


def parse_ppi_mig(df: pd.DataFrame) -> list[Row]:
    rows: list[Row] = []
    last_year: int | None = None
    for i in range(len(df)):
        r = df.iloc[i]
        if _is_year(r[0]):
            last_year = _year(r[0])
        m = _MONTHS_TR.get(str(r[1]).strip().lower()) if len(r) > 1 else None
        if not m or last_year is None:
            continue
        d = f"{last_year}-{m:02d}-01"
        for col, code, label in _PPI_MIG:
            v = _num(r[col]) if col < len(r) else None
            if v is not None:
                rows.append(Row(code, d, v, label))
    return rows


# ---------------------------------------------------------------------------
# CPI COICOP main-group weights (sheet 17_t12) — flat: code | name(TR) |
# name(EN) | weight(%). Main groups have 2-digit codes 01..13. Stored at the
# year-start date so the dashboard can pick the weight in force.
# ---------------------------------------------------------------------------
def parse_cpi_weights(df: pd.DataFrame, year: int) -> list[Row]:
    import re

    rows: list[Row] = []
    for i in range(len(df)):
        code = str(df.iloc[i, 0]).strip()
        if re.fullmatch(r"0[1-9]|1[0-3]", code):
            w = _num(df.iloc[i, 3]) if df.shape[1] > 3 else None
            label_en = str(df.iloc[i, 2])[:40] if df.shape[1] > 2 else ""
            if w is not None:
                rows.append(Row(f"TUIK.WEIGHT.CPI_{code}", f"{year}-01-01", w, f"CPI weight {code} {label_en}"))
    return rows


# ---------------------------------------------------------------------------
# Foreign trade totals — monthly, general trade system, USD thousand (the
# bulletin's "Foreign trade by months and years", sheet t01).
# Layout: col0 = "Ocak - January" on a month's first row, col1 = year, col2 =
# exports, col5 = imports. Above the months sit annual totals with col0 blank,
# then a "Ocak-Ekim/January-October" year-to-date block. Two years of months
# per bulletin, so older years come from FOREIGN_TRADE_HISTORY.
# ---------------------------------------------------------------------------
TRADE_EXPORTS = ("TUIK.TRADE.EXPORTS", "Exports, total (general trade, USD k)")
TRADE_IMPORTS = ("TUIK.TRADE.IMPORTS", "Imports, total (general trade, USD k)")
FOREIGN_TRADE_HISTORY = Path(__file__).with_name("foreign_trade_history.csv")
# Bulletins agree with their own annual totals to the last thousand dollars;
# 2018 is a slightly older vintage than today's annual figure (0.17% off).
_TRADE_TOLERANCE = 0.005

_MONTHS_EN = ("January", "February", "March", "April", "May", "June", "July",
              "August", "September", "October", "November", "December")


def _trade_table(df: pd.DataFrame):
    """({(year, month): (exports, imports)}, {year: (exports, imports)})"""
    head = " ".join(str(v) for v in df.iloc[:4].to_numpy().ravel() if pd.notna(v))
    if "genel ticaret" not in head.lower() or "bin abd" not in head.lower():
        raise ValueError(f"foreign trade table is not general trade in USD thousand: {head[:120]!r}")
    months: dict[tuple[int, int], tuple[float, float]] = {}
    annual: dict[int, tuple[float, float]] = {}
    block: int | None = None  # None: annual rows; 0: a block we skip; 1-12: a month
    for i in range(len(df)):
        r = df.iloc[i]
        year = _year(r[1])
        if year is None:
            continue
        if pd.notna(r[0]) and str(r[0]).strip():
            # "Ocak - January" is a month; "Ocak-Ekim/January-October" is not.
            tr, _, en = (part.strip() for part in str(r[0]).partition("-"))
            m = _MONTHS_TR.get(tr.lower(), 0)
            block = m if m and en == _MONTHS_EN[m - 1] else 0
        exports, imports = _num(r[2]), _num(r[5])
        if exports is None or imports is None:
            continue  # a month not published yet
        if block is None:
            annual[year] = (exports, imports)
        elif block:
            months[(year, block)] = (exports, imports)
    if not months or not annual:
        raise ValueError("foreign trade table parsed no months or no annual totals")
    return months, annual


def parse_foreign_trade(df: pd.DataFrame, history: Path = FOREIGN_TRADE_HISTORY) -> list[Row]:
    """Monthly totals since 2018, checked against the bulletin's annual totals.

    The check is the point: EVDS carried these two totals until 2026-12-24,
    when it began answering another series under the imports code and a single
    October 2024 "other goods" figure as that month's exports. Neither looked
    wrong on its own; both miss TÜİK's annual total.
    """
    latest, annual = _trade_table(df)
    with history.open(encoding="utf-8", newline="") as f:
        months = {(int(r["year"]), int(r["month"])): (float(r["exports"]), float(r["imports"]))
                  for r in csv.DictReader(f)}
    months.update(latest)
    for year in sorted({y for y, _ in months}):
        got = [months[(year, m)] for m in range(1, 13) if (year, m) in months]
        if year not in annual:
            continue  # the current year has no annual total yet
        for k, what in enumerate(("exports", "imports")):
            total = sum(v[k] for v in got)
            if len(got) != 12 or abs(total / annual[year][k] - 1) > _TRADE_TOLERANCE:
                raise ValueError(
                    f"foreign trade {what} {year}: {len(got)} months sum to {total:,.0f}, "
                    f"TÜİK's annual total is {annual[year][k]:,.0f}")
    return [
        Row(code, f"{y}-{m:02d}-01", months[(y, m)][k], label)
        for k, (code, label) in enumerate((TRADE_EXPORTS, TRADE_IMPORTS))
        for y, m in sorted(months)
    ]
