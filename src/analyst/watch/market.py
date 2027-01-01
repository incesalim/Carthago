"""The base as series, with market shares and prices next to the peers added.

A share is of the banks that have the figure at every quarter compared, so a
report that is missing moves nobody's share.
"""

from __future__ import annotations

import sqlite3
from collections import defaultdict

from src.analyst.base.peers import NOT_A_PEER, group_of
from src.analyst.base.position import ENOUGH, quantile
from src.analyst.base.read import ordinal

SHARES = ("loans_tl", "loans_fc", "guarantees", "deposits_tl", "deposits_demand", "deposits_savings", "card_loans", "general_purpose_loans", "housing_loans", "overdrafts", "instalment_commercial", "export_loans", "fees")
PRICES = {"price_loans_tl": "loan_yield_tl", "price_deposits_tl": "deposit_cost_tl"}
CONSERVATION = 2.5  # the buffer every bank must hold; stands in where a bank does not print its whole requirement
SMALL = 0.25  # a share below a quarter of a point says nothing about the market
GROUP = {"group_headroom": "capital_headroom", "group_leverage": "leverage_ratio"}  # the same ratio in the report with the subsidiaries added
SINCE_JANUARY = ("other_income", "pre_tax", "net_profit", "capital_paid_in", "npl_added", "npl_collected")
OF_THE_QUARTER = ("nii", "trading", "fees", "other_income", "dividends", "ecl", "other_provision_cost", "personnel", "other_opex", "operating_profit")
AT_THE_END = ("cet1", "rwa", "other_provisions", "equity")
Series = dict[str, dict[str, dict[int, float]]]  # measure -> bank -> quarter -> value


def load(con: sqlite3.Connection, kind: str = "unconsolidated") -> Series:
    """Every ratio that may be relied on. One that left its level for a single quarter is not among them."""
    out: Series = defaultdict(lambda: defaultdict(dict))
    for key, bank, period, value in con.execute("SELECT measure, bank_ticker, period, value FROM base_standings WHERE kind = ? AND value IS NOT NULL AND coalesce(note, '') = ''", (kind,)):
        out[key][bank][ordinal(period)] = value
    # Where the note of bad loans was not read whole, the balance sheet's gross loans are the base: the same book.
    book = {(b, p): v for b, p, v in con.execute("SELECT bank_ticker, period, amount FROM base_figures WHERE item = 'loans' AND kind = ? AND amount > 0 AND verdict <> 'doubtful'", (kind,))}
    for key, item in (("stage2_ratio", "loans_watch"), ("restructured_ratio", "loans_restructured")):
        for bank, period, v in con.execute("SELECT bank_ticker, period, amount FROM base_figures WHERE item = ? AND kind = ? AND amount IS NOT NULL AND verdict <> 'doubtful'", (item, kind)):
            if (bank, period) in book:
                out[key][bank].setdefault(ordinal(period), 100 * v / book[bank, period])
    for bank, s in out["cet1_ratio"].items():
        for n, v in s.items():
            tier1, car = out["tier1_ratio"].get(bank, {}).get(n), out["car"].get(bank, {}).get(n)
            if n not in out["capital_headroom"][bank] and tier1 is not None and car is not None:
                out["capital_headroom"][bank][n] = min(v - 4.5, tier1 - 6, car - 8) - CONSERVATION
    amounts(con, kind, out)
    if kind == "unconsolidated":
        group = con.execute("SELECT measure, bank_ticker, period, value FROM base_standings WHERE kind = 'consolidated' AND measure IN ('capital_headroom', 'leverage_ratio') AND value IS NOT NULL AND coalesce(note, '') = ''").fetchall()
        for name, key in GROUP.items():
            for measure, bank, period, value in group:
                if measure == key:
                    out[name][bank][ordinal(period)] = value
    for bank, period, name, earlier in con.execute("SELECT bank_ticker, period, table_id, earlier FROM base_repeated WHERE kind = ?", (kind,)):
        out[f"repeated:{name}"][bank][ordinal(period)] = ordinal(earlier)
    shares(con, kind, out)
    for name, key in PRICES.items():
        prices(out, name, key)
    return out


def amounts(con: sqlite3.Connection, kind: str, out: Series) -> None:
    """Amounts in billion TL, for the rules that say what ate what: `ytd:` since 1 January, `q:` of the quarter, `end:` at its end."""
    for head, column, verdict, items in (("ytd", "amount", "verdict", SINCE_JANUARY), ("q", "quarter_amount", "quarter_verdict", OF_THE_QUARTER), ("end", "amount", "verdict", AT_THE_END)):
        for item in items:
            for bank, period, v in con.execute(f"SELECT bank_ticker, period, {column} FROM base_figures WHERE item = ? AND kind = ? AND {column} IS NOT NULL AND {verdict} <> 'doubtful'", (item, kind)):
                out[f"{head}:{item}"][bank][ordinal(period)] = v / 1e6


def shares(con: sqlite3.Connection, kind: str, out: Series) -> None:
    for item in SHARES:
        column, verdict = ("quarter_amount", "quarter_verdict") if item == "fees" else ("amount", "verdict")
        at: dict[int, dict[str, float]] = defaultdict(dict)
        for bank, period, v in con.execute(f"SELECT bank_ticker, period, {column} FROM base_figures WHERE item = ? AND kind = ? AND {column} IS NOT NULL AND {verdict} <> 'doubtful'", (item, kind)):
            if bank not in NOT_A_PEER:
                at[ordinal(period)][bank] = max(v, 0.0)
        if not at:
            continue
        # A bank that is absent in some of the last quarters would move the others' shares by itself.
        for n, now in at.items():
            whole = [set(at[m]) for m in range(n - 4, n + 1) if m in at]
            steady = set.intersection(*whole) if whole else set()
            if len(steady) < ENOUGH:
                continue
            for m in range(n - 4, n + 1):
                if m in at and (total := sum(at[m][b] for b in steady)) > 0:
                    for b in steady:
                        out[f"share_{item}@{n}"][b][m] = 100 * at[m][b] / total


def prices(out: Series, name: str, key: str) -> None:
    """The bank's price less the median of its peers in the same quarter."""
    quarters: dict[int, dict[str, float]] = defaultdict(dict)
    for bank, s in out[key].items():
        for n, v in s.items():
            quarters[n][bank] = v
    for n, now in quarters.items():
        for bank, v in now.items():
            peers = [x for b, x in now.items() if group_of(b) == group_of(bank) and b not in NOT_A_PEER]
            if len(peers) >= 5:
                out[name][bank][n] = v - quantile(peers, 0.5)


def of(series: Series, key: str, n: int) -> dict[str, dict[int, float]]:
    """The series of a ratio as seen at quarter n; a share is counted over the banks present up to then."""
    return series.get(f"{key}@{n}" if key.startswith("share_") else key, {})


def table(series: Series, n: int, back: int = 4) -> dict[str, list[tuple[str, float, float]]]:
    """Per product, the banks by change of share: (bank, share now in %, change in points)."""
    out = {}
    for item in SHARES:
        rows = [(b, s[n], s[n] - s[n - back]) for b, s in of(series, f"share_{item}", n).items() if n in s and n - back in s]
        if rows:
            out[item] = sorted(rows, key=lambda r: -r[2])
    return out
