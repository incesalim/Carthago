"""Figures that moved in a way neither the bank's own past nor the other banks explain.

The agenda looks at the lines everybody looks at. This looks at all the others:
every row of every note, against the same row of the bank's earlier reports and
of the other banks. A row is worth a look if its change is large for the bank
(against its equity), unusual for the bank (against its own earlier changes) and
unusual that quarter (against the other banks' changes). It says where to look,
not why it moved.
"""

from __future__ import annotations

import re
import sqlite3
from collections import defaultdict
from dataclasses import dataclass
from statistics import median

from src.analyst.base.read import ordinal, period_of

# Flows since January; every other table holds stocks.
FLOWS = {"form-01", "form-72", "form-73", "form-74", "form-75", "form-76", "form-77", "form-78", "form-79", "form-80", "form-82", "form-84", "ek-227", "stmt-income", "stmt-cash"}
# The tables whose rows name something: a product, a customer, a counterparty, an instrument. Left out are the tables that cut
# the same balance sheet by maturity, currency or risk weight (their cells jump whenever a contract comes nearer), movement
# tables (an opening, a closing and flows in one), ratios, and tables whose rows each bank writes itself.
LOOK = {"form-00", "form-01", "form-08", "form-25", "form-26", "form-28", "form-29", "form-30", "form-31", "form-32", "form-35", "form-36", "form-37", "form-38", "form-39", "form-40", "form-41", "form-43",
        "form-44", "form-45", "form-46", "form-47", "form-56", "form-58", "form-59", "form-61", "form-62", "form-64", "form-66", "form-68", "form-69", "form-70", "form-72", "form-73", "form-74", "form-75",
        "form-76", "form-77", "form-78", "form-79", "form-80", "form-82", "form-84", "ek-10", "ek-14", "ek-227", "ek-278", "ek-281", "ek-296", "ek-341", "ek-454", "ek-508", "ek-515", "ek-518", "ek-591", "ek-721", "ek-751",
        "ek-803", "ek-806", "ek-seviye", "ek-taahhut", "ek-sektor-takip", "ek-kredi-asama"}
# Derivative legs: one swap shows up in six rows, and the sums agreed on say nothing about risk taken.
LEGS = re.compile(r"^3\.|swap|forward|futures|opsiyon|vadeli alım|vadeli döviz|vadeli aktif|aval|türev", re.I)
# A table whose story one of the main topics already tells.
TOLD = {"margin": ("form-72", "form-73", "form-74", "form-76", "form-79", "ek-227"), "credit_cost": ("form-82",), "operating_cost": ("form-84",), "bad_loans": ("form-40", "form-43", "form-44", "form-45"),
        "watch_loans": ("form-32",), "capital": ("form-03", "ek-14", "form-22"), "trading": (), "fees": ()}
PAST = 6  # earlier changes of the bank's own that a judgement needs
BANKS = 8  # other banks that print the row
SIZE = {True: 0.5, False: 3.0}  # per cent of equity: a quarter's flow, a stock
OWN, CROSS = 4.0, 4.0


@dataclass
class Odd:
    bank: str
    table: str
    table_name: str
    row: str
    column: str
    now: float
    then: float
    span: str
    size: float  # per cent of equity
    own: float  # times the bank's usual change
    cross: float  # times the other banks' usual distance from the middle
    new: bool
    verdict: str
    page: int
    banks: int
    since: int = 0  # the quarter it is compared with
    against: tuple[str, float | None, float] | None = None  # the row of the same table that moved the other way by as much
    restated: bool = False

    @property
    def score(self) -> float:
        return min(self.size / SIZE[self.span != "stock"], 10) * min(self.own / OWN, 5) * min(self.cross / CROSS, 5)


Series = dict[tuple[str, int], tuple[float, str, int]]  # (bank, quarter) -> value, verdict, page


def _quarters(at: Series) -> Series:
    """Flows since January into flows of the quarter."""
    out: Series = {}
    for (bank, n), (v, verdict, page) in at.items():
        if n % 4 == 0:
            out[bank, n] = (v, verdict, page)
        elif (before := at.get((bank, n - 1))):
            out[bank, n] = (v - before[0], verdict if before[1] == verdict else "read", page)
    return out


def scan(con: sqlite3.Connection, kind: str, newest: int, skip: dict[str, set[str]] | None = None) -> list[Odd]:
    """Odd rows of quarter `newest`; `skip` names the topics a bank's note has to tell anyway."""
    assets, equity = ({(b, ordinal(p)): abs(v) for b, p, v in con.execute(
        "SELECT bank_ticker, period, amount_tl_thousand FROM report_figures WHERE kind = ? AND table_id = ? AND row_no = ? AND column_no = 4 AND verdict <> 'doubtful'", (kind, t, r))}
        for t, r in (("stmt-assets", 56), ("stmt-liabilities", 38)))
    rows = {(t, r): label for t, r, label in con.execute("SELECT table_id, row_no, label FROM report_rows")}
    columns = {(t, c): label for t, c, label in con.execute("SELECT table_id, column_no, label FROM report_columns")}
    currency = con.execute("SELECT table_id, column_no, currency FROM report_columns WHERE coalesce(period_type, 'current') = 'current'").fetchall()
    names = dict(con.execute("SELECT table_id, table_name FROM report_tables WHERE prior_of IS NULL"))
    read = {(b, ordinal(p)) for b, p in con.execute("SELECT bank_ticker, period FROM report_filings WHERE kind = ?", (kind,))}
    found: list[Odd] = []
    for table in names:
        if table not in LOOK:
            continue
        pair = {c: cur for t, c, cur in currency if t == table and cur in ("tp", "yp")}
        whole = {c for (t, c), label in columns.items() if t == table and c not in pair and re.search(r"\btoplam$", label.lower()) or table == "ek-14" and c == 1}
        cells: dict[tuple[int, int], Series] = defaultdict(dict)
        for b, p, r, c, v, verdict, page in con.execute(
                "SELECT bank_ticker, period, row_no, column_no, amount_tl_thousand, verdict, source_page FROM report_figures"
                " WHERE kind = ? AND table_id = ? AND amount_tl_thousand IS NOT NULL AND coalesce(period_type, 'current') = 'current'", (kind, table)):
            key = (b, ordinal(p))
            if whole and c not in whole or not whole and table == "form-70" and c not in pair:
                continue
            if c in pair and not whole:  # lira and foreign currency apart move with every swap: look at the two together
                old = cells[r, 0].get(key)
                worst = max(verdict, old[1] if old else "proven", key=("proven", "read", "doubtful").index)
                cells[r, 0][key] = (v + (old[0] if old else 0), worst, page)
            else:
                cells[r, c][key] = (v, verdict, page)
        flow = table in FLOWS
        for (r, c), at in cells.items():
            if re.search(r"%|oran[ıi]?\b|adet", rows[table, r].lower()) or LEGS.search(rows[table, r]):
                continue
            # a dash is stored as zero; a row that is not stored was not printed, which is not zero
            full: Series = {k: v for k, v in at.items() if k in read and v[1] != "doubtful"}
            series = _quarters(full) if flow else full
            for back in ((4, 1) if flow else (1, 4)):
                moved = {(b, n): (v - before[0]) / assets[b, n] * 100 for (b, n), (v, _, _) in series.items() if (before := series.get((b, n - back))) and assets.get((b, n))}
                peers = {b: d for (b, n), d in moved.items() if n == newest}
                if len(peers) < BANKS:
                    continue
                mid = median(peers.values())
                spread = max(median(abs(d - mid) for d in peers.values()), 0.005)
                for bank, d in peers.items():
                    value, verdict, page = series[bank, newest]
                    then = series[bank, newest - back]
                    past = [abs(x) for (b, n), x in moved.items() if b == bank and n < newest]
                    if len(past) < PAST or not equity.get((bank, newest)) or not page or "doubtful" in (verdict, then[1]):
                        continue
                    size = abs(value - then[0]) / equity[bank, newest] * 100
                    usual = max(sorted(past)[int(0.75 * (len(past) - 1))], 0.005)
                    own, cross = abs(d) / usual, abs(d - mid) / spread
                    earlier = [abs(v[0]) for (b, n), v in series.items() if b == bank and n < newest]
                    if size >= SIZE[flow] and own >= OWN and cross >= CROSS and abs(d) > 1.2 * max(past):
                        o = Odd(bank, table, names[table], rows[table, r], columns.get((table, c), ""), value, then[0], {True: {1: "qoq", 4: "yoy"}[back], False: "stock"}[flow],
                                         size, own, cross, max(earlier, default=0) < 0.02 * abs(value), verdict, page, len(peers), newest - back,
                                         None if flow else _against(cells, rows, table, r, c, bank, newest, newest - back))
                        year = full.get((bank, newest - 4 if flow else newest - newest % 4 - 1))
                        o.restated = _restated(con, kind, newest, o, year[0] if year else None)
                        found.append(o)
    return _tidy(found, skip or {})


def _against(cells: dict[tuple[int, int], Series], rows: dict[tuple[str, int], str], table: str, r: int, c: int, bank: str, n: int, before: int) -> tuple[str, float | None, float] | None:
    """Where the money went: a row of the same column that moved the other way by about as much. Its earlier value is None if it was not printed."""
    change, best, gap = cells[r, c][bank, n][0] - cells[r, c][bank, before][0], None, 0.0
    for row, col in list(cells):
        if col != c or row == r or re.match(r"toplam|[a-z]\)", rows[table, row].lower()) or LEGS.search(rows[table, row]) or not (now := cells[row, c].get((bank, n))):
            continue
        then = cells[row, c].get((bank, before))
        other = now[0] - (then[0] if then else 0.0)
        if other * change < 0 and 0.7 * abs(change) <= abs(other) <= 1.4 * abs(change) and (best is None or abs(other + change) < gap):
            best, gap = (rows[table, row], then[0] if then else None, now[0]), abs(other + change)
    return best


def _restated(con: sqlite3.Connection, kind: str, newest: int, o: Odd, stored: float | None) -> bool:
    """The comparative printed beside the figure is not what the bank printed then: it lays the table out anew, nothing moved."""
    printed = con.execute(
        "SELECT c.label, c.currency, f.amount_tl_thousand FROM report_figures f JOIN report_rows r USING (table_id, row_no) JOIN report_columns c USING (table_id, column_no)"
        " WHERE f.bank_ticker = ? AND f.period = ? AND f.kind = ? AND r.label = ? AND (f.table_id = ? AND c.period_type = 'prior' OR f.table_id IN (SELECT table_id FROM report_tables WHERE prior_of = ?))",
        (o.bank, period_of(newest), kind, o.row, o.table, o.table)).fetchall()

    def same(label: str) -> str:
        return re.sub(r"cari dönem|önceki dönem|\W", "", label.lower())

    values = [v or 0.0 for label, _, v in printed if same(label) == same(o.column)] if o.column else [sum(v or 0.0 for _, cur, v in printed if cur in ("tp", "yp"))] if printed else []
    return stored is not None and bool(values) and all(abs(v - stored) >= 0.5 * abs(o.now - o.then) for v in values)


def _tidy(found: list[Odd], skip: dict[str, set[str]]) -> list[Odd]:
    """One finding for one fact: the same figure in other tables, a total beside its part, another span of the same cell."""
    out: list[Odd] = []
    for o in sorted(found, key=lambda o: (o.restated, -o.score, o.table)):
        if any(o.table in TOLD.get(t, ()) for t in skip.get(o.bank, ())):
            continue
        mine = [x for x in out if x.bank == o.bank]
        change = o.now - o.then
        if any(abs(abs(x.now - x.then) - abs(change)) <= 0.15 * abs(change) or x.table == o.table and x.row == o.row for x in mine):
            continue
        if any(x.table == o.table and x.against and x.against[0] == o.row for x in mine):
            continue
        if sum(x.table == o.table for x in mine) < 2:
            out.append(o)
    return out
