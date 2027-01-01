"""Tables a report prints with the figures of an earlier quarter.

A balance sheet, a liquidity table or an income statement never stands still:
amounts move by more than half a per cent from one quarter to the next, in
Türkiye by far more. Where nearly every figure of a table is that of an earlier
report, the table was not renewed: the bank left the old one in, or the reader
took the wrong page. Either way its figures are not this quarter's, and every
sum inside the table still holds, so no other check can see it.
"""

from __future__ import annotations

import sqlite3
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass

NEAR = 0.006  # the same figure rounded differently: thousands in one report, millions in the next
SHARE = 0.85  # of the figures compared
COMPARED = 10  # fewer figures in common say nothing
SMALL = 20_000  # thousand TL; below it a figure can stand still by itself
GOES_WITH = {"form-15": ("form-16",)}  # a summary of the same table, too short to be judged by itself
BACK = 5  # quarters: a year ago, and the last year end
# Kept as they are: what stands in them may rest for quarters.
AT_REST = {"form-02", "form-13", "form-49", "form-50", "form-51", "form-52", "form-53", "form-54", "form-65", "form-66", "form-67", "stmt-equity"}


@dataclass(frozen=True)
class Repeat:
    bank: str
    period: str
    kind: str
    table: str
    earlier: str
    same: int
    compared: int


def _ordinal(period: str) -> int:
    return int(period[:4]) * 4 + int(period[5]) - 1


def repeated_tables(con: sqlite3.Connection, tables: Iterable[str]) -> list[Repeat]:
    tables = sorted(set(tables) - AT_REST)
    prior = {t for (t,) in con.execute("SELECT table_id FROM report_tables WHERE prior_of IS NOT NULL")}
    out = []
    for table in (t for t in tables if t not in prior):
        seen: dict[tuple[str, str], dict[int, tuple[str, dict]]] = defaultdict(dict)
        for bank, period, kind, row, column, v in con.execute(
            """SELECT bank_ticker, period, kind, row_no, column_no,
                      coalesce(f.amount_tl_thousand, f.printed_value * CASE r.printed_unit WHEN 'milyon' THEN 1000 ELSE 1 END) AS amount
               FROM report_figures f JOIN report_filings r USING (bank_ticker, period, kind)
               WHERE table_id = ? AND abs(amount) >= ? AND coalesce(period_type, '') <> 'prior'""", (table, SMALL)):
            seen[bank, kind].setdefault(_ordinal(period), (period, {}))[1][row, column] = v
        for (bank, kind), at in seen.items():
            for n, (period, now) in at.items():
                best = None
                for back in range(1, BACK + 1):
                    earlier, old = at.get(n - back, ("", {}))
                    both = [k for k in now if k in old]
                    if len(both) < COMPARED:
                        continue
                    same = sum(abs(now[k] - old[k]) <= NEAR * abs(old[k]) for k in both)
                    if same >= SHARE * len(both) and (best is None or same / len(both) > best.same / best.compared):
                        best = Repeat(bank, period, kind, table, earlier, same, len(both))
                if best:
                    out.append(best)
    return sorted(out, key=lambda r: (r.bank, r.period, r.kind, r.table))
