"""Reports into stocks and flows, each with a verdict and the page it stands on.

The gate. A figure the dataset calls `doubtful` is never used. Otherwise an item
of a report is `proven` if all its cells are, if two tables print the same
figure for it, or if the income statement it stands in adds up; else `read`.
If two tables print different figures for one item, the first route is kept as
`read` and the difference is noted.

A later report prints the comparative of an earlier date. It confirms the
figure, shows a restatement, or fills a report that could not be read.
"""

from __future__ import annotations

import sqlite3
from collections import defaultdict
from dataclasses import dataclass, replace

from src.analyst.base.items import ITEMS, Cell, Item, used_cells
from src.analyst.base.repeated import GOES_WITH, Repeat, repeated_tables

PROVEN, READ = "proven", "read"
Filing = tuple[str, str, str]  # bank, period, kind


@dataclass(frozen=True)
class Figure:
    value: float
    verdict: str
    source: str  # table and page, or the report the figure was taken from
    note: str = ""
    tolerance: float = 1.0  # what rounding alone can move it by, in the item's unit
    tied: bool = False  # proven by arithmetic against other items or by a second table, not by its own table alone


def ordinal(period: str) -> int:
    return int(period[:4]) * 4 + int(period[5]) - 1


def period_of(n: int) -> str:
    return f"{n // 4}Q{n % 4 + 1}"


def comparative_period(period: str, flow: bool) -> str:
    """What the prior column of a report shows: the same quarter a year ago for flows, else the last year end."""
    return period_of(ordinal(period) - 4) if flow else f"{int(period[:4]) - 1}Q4"


class Report:
    """The cells of one filing that the items need."""

    def __init__(self, filing: Filing, unit: str | None):
        self.filing = filing
        self.step = 1000.0 if unit == "milyon" else 1.0
        self.cells: dict[Cell, tuple[float, str, int]] = {}
        self.repeats: list[Repeat] = []  # tables that stand in this report with an earlier quarter's figures

    def add_up(self, cells: tuple[Cell, ...], unit: str) -> Figure | str:
        """The sum of the cells, or why there is none."""
        found = [self.cells.get(c) for c in cells]
        if not cells or None in found:
            return "not printed"
        if any(f[1] == "doubtful" for f in found):
            return "doubtful"
        verdict = PROVEN if all(f[1] == PROVEN for f in found) else READ
        tables = sorted({c[0] for c in cells})
        pages = sorted({f[2] for f in found})
        # Banks that print millions adjust single figures so that their totals hold: a few units off is rounding.
        slack = (3 if self.step > 1 else 1) + len(cells) / 2
        tolerance = self.step * slack if unit == "tl_thousand" else 0.011
        return Figure(sum(f[0] for f in found), verdict, f"{'+'.join(tables)} p.{','.join(map(str, pages))}", "", tolerance)


def load(con: sqlite3.Connection) -> dict[Filing, Report]:
    reports = {
        (b, p, k): Report((b, p, k), unit)
        for b, p, k, unit in con.execute("SELECT bank_ticker, period, kind, printed_unit FROM report_filings")
    }
    wanted = used_cells()
    rows = defaultdict(set)
    for t, r, _ in wanted:
        rows[t].add(r)
    con.execute("CREATE TEMP TABLE IF NOT EXISTS wanted (table_id TEXT, row_no INTEGER, PRIMARY KEY (table_id, row_no))")
    con.executemany("INSERT OR IGNORE INTO wanted VALUES (?,?)", [(t, r) for t, rs in rows.items() for r in rs])
    query = """SELECT f.bank_ticker, f.period, f.kind, f.table_id, f.row_no, f.column_no,
                      coalesce(f.amount_tl_thousand, f.printed_value), f.verdict, f.source_page
               FROM report_figures f JOIN wanted w USING (table_id, row_no)"""
    for b, p, k, t, r, c, value, verdict, page in con.execute(query):
        if (t, r, c) in wanted:
            reports[b, p, k].cells[t, r, c] = (value, verdict, page)
    for found in repeated_tables(con, set(rows) | set(GOES_WITH)):
        report = reports[found.bank, found.period, found.kind]
        report.repeats.append(found)
        for cell, (value, _, page) in report.cells.items():
            if cell[0] in (found.table, *GOES_WITH.get(found.table, ())):
                report.cells[cell] = (value, "doubtful", page)
    return reports


# ------------------------------------------------------------ one report
def _same(a: Figure, b: Figure) -> bool:
    return abs(a.value - b.value) <= max(a.tolerance, b.tolerance)


def item_of(report: Report, item: Item, part: str) -> Figure | str:
    """The item from the first table that prints it, confirmed by the others."""
    answers = [report.add_up(getattr(route, part), item.unit) for route in item.routes]
    figures = [
        replace(a, value=abs(a.value)) if item.magnitude else a for a in answers if isinstance(a, Figure)
    ]
    if not figures:
        return "doubtful" if "doubtful" in answers else "not printed"
    first, others = figures[0], figures[1:]
    if any(_same(first, o) and first.value for o in others):
        return replace(first, verdict=PROVEN, tied=True)
    if others:
        # Two tables disagree: a difference of scope or a misreading. Neither is proof of the other.
        return replace(first, verdict=READ, note=f"{others[0].source} prints {others[0].value:,.0f}")
    return first


COSTS = ("ecl", "other_provision_cost", "personnel", "other_opex")


def income_signs(x: dict[str, Figure | str]) -> None:
    """Costs as positive figures, and the income statement tested by its own arithmetic.

    Banks print costs with or without a minus sign. The sums of the statement say
    which, so the sign is settled by arithmetic and a release stays negative. Where a
    statement adds up, its `read` figures count as proven: page and sum agree.
    """
    def value(key: str, optional: bool = False) -> float | None:
        f = x[key]
        return f.value if isinstance(f, Figure) else (0.0 if optional and f == "not printed" else None)

    def near(a: float, b: float, *keys: str) -> bool:
        return abs(a - b) <= sum(x[k].tolerance for k in keys if isinstance(x[k], Figure))

    def sums(*keys: str) -> None:
        for k in keys:
            if isinstance(x[k], Figure):
                x[k] = replace(x[k], verdict=PROVEN, tied=True)

    gross, net = value("gross_operating"), value("operating_profit")
    costs = [value(k, optional=True) for k in COSTS]
    if gross is not None and net is not None and None not in costs:
        total = sum(costs)
        if near(gross - total, net, "gross_operating", "operating_profit", *COSTS):
            sums("gross_operating", "operating_profit", *COSTS)
        elif near(gross + total, net, "gross_operating", "operating_profit", *COSTS):
            for k in COSTS:
                if isinstance(x[k], Figure):
                    x[k] = replace(x[k], value=-x[k].value)
            sums("gross_operating", "operating_profit", *COSTS)
        else:
            for k in COSTS:
                x[k] = "the income statement does not add up"
    else:
        for k in COSTS:
            if isinstance(x[k], Figure):
                x[k] = "sign not settled: the income statement is incomplete"
    before, tax, after = value("pre_tax"), value("tax"), value("net_continuing")
    if None not in (before, tax, after):
        if near(before - tax, after, "pre_tax", "tax", "net_continuing"):
            sums("pre_tax", "tax", "net_continuing")
        elif near(before + tax, after, "pre_tax", "tax", "net_continuing"):
            x["tax"] = replace(x["tax"], value=-tax)
            sums("pre_tax", "tax", "net_continuing")
        else:
            x["tax"] = "the income statement does not add up"
    elif isinstance(x["tax"], Figure):
        x["tax"] = "sign not settled: the income statement is incomplete"
    for total, plus, minus in (
        ("nii", ("int_income",), ("int_expense",)),
        ("gross_operating", ("nii", "fees", "dividends", "trading", "other_income"), ()),
        ("trading", ("trading_securities", "trading_derivatives", "trading_fx"), ()),
        ("fees", ("fees_received",), ("fees_paid",)),
        ("int_income", ("int_loans", "int_reserves", "int_banks", "int_money_market", "int_securities", "int_leasing", "int_other"), ()),
        ("net_profit", ("net_continuing", "net_discontinued"), ()),
    ):
        parts = [value(k) for k in (*plus, *minus)]
        open_ = [k for k in (*plus, *minus) if x[k] == "doubtful"]
        if len(open_) == 1 and value(total) is not None and sum(p is None for p in parts) == 1:
            # One line of the sum is not trusted as read; the total and the other lines give it.
            gap = open_[0]
            known = [x[k] for k in (*plus, *minus) if k != gap]
            rest = value(total) - sum(p for p in parts[: len(plus)] if p is not None) + sum(p for p in parts[len(plus):] if p is not None)
            x[gap] = Figure(
                rest if gap in plus else -rest, PROVEN if all(f.verdict == PROVEN for f in (x[total], *known)) else READ,
                f"{x[total].source}, worked out from the total and the other lines", "", x[total].tolerance + sum(f.tolerance for f in known), True)
            continue
        if value(total) is None or None in parts:
            continue
        added = sum(parts[: len(plus)]) - sum(parts[len(plus):])
        if near(added, value(total), total, *plus, *minus):
            sums(total, *plus, *minus)


def ties(x: dict[str, Figure | str]) -> None:
    """Printed ratios and totals that a second table must agree with: where they do, both sides are proven."""
    def figures(*keys: str) -> list[Figure] | None:
        found = [x.get(k) for k in keys]
        return found if all(isinstance(f, Figure) for f in found) else None

    def proven(*keys: str) -> None:
        for k in keys:
            x[k] = replace(x[k], verdict=PROVEN, tied=True)

    for ratio, top, bottom, slack in (
        ("cet1_ratio", "cet1", "rwa", 0.02), ("car", "own_funds", "rwa", 0.02),
        ("nsfr", "stable_funding", "stable_funding_needed", 0.05),
    ):
        found = figures(ratio, top, bottom)
        if found and found[2].value and abs(found[1].value / found[2].value * 100 - found[0].value) <= slack:
            proven(ratio, top, bottom)
    both = figures("assets", "liabilities")
    if both and _same(*both):
        proven("assets", "liabilities")
    for total, plus, minus in (
        ("amortised_assets", ("loans", "leasing", "factoring", "sec_amortised"), ("ecl_stock",)),
        ("npl", ("npl_opening", "npl_added"), ("npl_collected", "npl_written_off", "npl_sold")),
    ):
        # Banks leave out lines they have nothing for. Where the printed lines already make up
        # the total, a line that is not printed is zero, and the sum proves the others.
        lines = {k: x.get(k) for k in (total, *plus, *minus)}
        there = {k: f for k, f in lines.items() if isinstance(f, Figure)}
        if total not in there or len(there) < 3 or any(k not in there and lines[k] != "not printed" for k in lines):
            continue
        added = sum(f.value for k, f in there.items() if k in plus) - sum(f.value for k, f in there.items() if k in minus)
        if abs(added - there[total].value) <= sum(f.tolerance for f in there.values()):
            for k in lines:
                x[k] = replace(there[k], verdict=PROVEN, tied=True) if k in there else Figure(
                    0.0, PROVEN, there[total].source, "not printed; the total leaves nothing for it", there[total].tolerance, True)
    # The LCR is the mean of daily ratios, its two sides are means of their own: close, not equal.
    found = figures("lcr", "hqla", "net_outflows")
    if found and found[2].value and abs(found[1].value / found[2].value * 100 / found[0].value - 1) <= 0.02:
        proven("lcr")
    # Loans by stage and the non-performing loans make up the loans of the balance sheet,
    # with or without lease and factoring receivables.
    parts = figures("loans_standard", "loans_watch", "npl")
    whole = figures("loans")
    if parts and whole:
        rest = sum(f.value for f in (x.get("leasing"), x.get("factoring")) if isinstance(f, Figure))
        added, slack = sum(f.value for f in parts), sum(f.tolerance for f in (*parts, *whole))
        if min(abs(added - whole[0].value), abs(added - whole[0].value - rest)) <= slack:
            proven("loans_standard", "loans_watch", "npl", "loans")
    moves = figures("npl", "npl_group3", "npl_group4", "npl_group5")
    if moves and moves[0].verdict == PROVEN and abs(sum(f.value for f in moves[1:]) - moves[0].value) <= moves[0].tolerance:
        proven("npl_group3", "npl_group4", "npl_group5")


INCOME = [k for k, i in ITEMS.items() if i.routes[0].quarter]


def part_of_report(report: Report, part: str) -> dict[str, Figure | str]:
    x = {key: item_of(report, item, part) for key, item in ITEMS.items() if any(getattr(r, part) for r in item.routes)}
    if set(INCOME) <= set(x):
        income_signs(x)
    ties(x)
    return x


# ------------------------------------------------------------- all reports
WRONG_COLUMN = "the table repeats the earlier report's figures: read from the comparative column"


class Base:
    """Stocks, cumulative flows and quarterly flows of every bank, by quarter."""

    def __init__(self, reports: dict[Filing, Report]):
        self.filings = set(reports)
        self.repeats = [found for report in reports.values() for found in report.repeats]
        self.own: dict[tuple[str, str], dict[int, dict[str, Figure | str]]] = defaultdict(dict)
        self.repeated: dict[tuple[str, str], dict[tuple[int, str], list[Figure]]] = defaultdict(lambda: defaultdict(list))
        self.printed_quarter: dict[tuple[str, str], dict[int, dict[str, Figure | str]]] = defaultdict(dict)
        self.checks: dict[str, list] = defaultdict(list)
        order = sorted(reports.items())
        for (bank, period, kind), report in order:
            self.own[bank, kind][ordinal(period)] = part_of_report(report, "cells")
        as_read = {unit: {n: dict(x) for n, x in by.items()} for unit, by in self.own.items()}
        for (bank, period, kind), report in order:
            unit, n = (bank, kind), ordinal(period)
            wrong = self._wrong_column(unit, n, as_read[unit])
            for key, f in part_of_report(report, "prior").items():
                if isinstance(f, Figure) and key not in wrong:
                    at = ordinal(comparative_period(period, ITEMS[key].flow))
                    self.repeated[unit][at, key].append(replace(f, source=f"{period} report, {f.source}"))
            if period[-1] in "23":
                self.printed_quarter[unit][n] = {
                    key: WRONG_COLUMN if key in wrong else f for key, f in part_of_report(report, "quarter").items()}
            if period[-1] in "123":  # the prior three-month column: the same quarter a year ago
                for key, f in part_of_report(report, "quarter_prior").items():
                    if isinstance(f, Figure) and key not in wrong:
                        self.printed_quarter[unit].setdefault(n - 4, {}).setdefault(
                            key, replace(f, source=f"{period} report, {f.source}"))
        self._merge()

    def _wrong_column(self, unit: tuple[str, str], n: int, as_read: dict[int, dict[str, Figure | str]]) -> set[str]:
        """Items read from the comparative column: their table says exactly what the earlier report said.

        Sums hold in either column, so arithmetic cannot see this; the earlier report can. Amounts and
        ratios are judged apart, because a table may slip in its ratio rows only. Two quarters of one year
        that agree on every stock slipped together: both show the last year end. The figures are withheld, and a later report's comparative fills the place if there is one.
        """
        def table_of(key: str, f: Figure) -> tuple[str, bool]:
            return f.source.split(" p.")[0], ITEMS[key].unit == "tl_thousand"

        mine, seen, wrong = as_read[n], set(), set()
        for against in ("comparative", n - 1, n + 1):
            tables: dict[tuple[str, bool], list[bool]] = defaultdict(list)
            for key, f in mine.items():
                flow = ITEMS[key].flow
                other = ordinal(comparative_period(period_of(n), flow)) if against == "comparative" else against
                if against != "comparative" and (flow or other // 4 != n // 4):
                    continue
                before = as_read.get(other, {}).get(key)
                if isinstance(f, Figure) and isinstance(before, Figure) and f.value and abs(f.value) > 20 * f.tolerance:
                    tables[table_of(key, f)].append(_same(f, before))
            # Three ratios cannot all stand still; three amounts can, as the bad loans of a bank that has hardly any.
            tables = {t: same for t, same in tables.items() if len(same) >= (5 if t[1] else 3)}
            seen |= set(tables)
            wrong |= {t for t, same in tables.items() if sum(same) >= 0.8 * len(same)}
        for table in sorted(seen):
            self.checks["column"].append((unit, n, *table, table in wrong))
        wrong = {key for key, f in mine.items() if isinstance(f, Figure) and table_of(key, f) in wrong}
        for key in wrong:
            self.own[unit][n][key] = WRONG_COLUMN
        return wrong

    def _merge(self) -> None:
        """Own figure first; a later report confirms it, restates it or fills the gap."""
        self.series: dict[tuple[str, str], dict[tuple[int, str], Figure | str]] = {}
        for unit, by_period in self.own.items():
            out: dict[tuple[int, str], Figure | str] = {(n, k): f for n, x in by_period.items() for k, f in x.items()}
            for (n, key), later in self.repeated[unit].items():
                own = out.get((n, key))
                if isinstance(own, Figure):
                    same = [f for f in later if _same(own, f)]
                    self.checks["repeated"].append((unit, n, key, bool(same), own.value, later[0].value))
                    if same and own.value:
                        out[n, key] = replace(own, verdict=PROVEN)
                    elif not same and _same(own, replace(later[0], value=-later[0].value)):
                        out[n, key] = replace(own, verdict=READ, note=f"the sign is open: the {later[0].source.split(' report')[0]} report prints the opposite one")
                    elif not same and abs(own.value - later[0].value) > 0.005 * abs(own.value):
                        out[n, key] = replace(own, note=f"restated to {later[0].value:,.2f} in the {later[0].source.split(' report')[0]} report")
                else:
                    out[n, key] = later[0]
            self.series[unit] = out

    def periods(self, unit: tuple[str, str]) -> list[int]:
        return sorted({n for n, _ in self.series[unit]})

    def at(self, unit: tuple[str, str], n: int, key: str) -> Figure | str:
        """A stock at a quarter end, or a flow since 1 January."""
        return self.series[unit].get((n, key), "no report")

    def quarter(self, unit: tuple[str, str], n: int, key: str) -> Figure | str:
        """A flow of one quarter: as the bank prints it, else the difference of two cumulative figures."""
        whole = self.at(unit, n, key)
        printed = self.printed_quarter[unit].get(n, {}).get(key, "not printed")
        if n % 4 == 0:
            return whole
        before = self.at(unit, n - 1, key)
        if isinstance(whole, Figure) and isinstance(before, Figure):
            difference = Figure(
                whole.value - before.value,
                PROVEN if whole.verdict == before.verdict == PROVEN else READ,
                f"{whole.source} less {period_of(n - 1)} {before.source}",
                before.note if before.note.startswith("restated") else "",
                whole.tolerance + before.tolerance,
            )
            if isinstance(printed, Figure):
                if _same(printed, difference):
                    return replace(printed, verdict=PROVEN)
                return replace(printed, note=f"cumulative figures give {difference.value:,.0f}: the bank moved earlier quarters")
            return difference
        if isinstance(printed, Figure):
            return printed
        return whole if isinstance(whole, str) else before
