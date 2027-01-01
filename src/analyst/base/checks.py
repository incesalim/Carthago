"""How we know the base is right: second readers, arithmetic, totals of the regulator, and planted errors.

`second_reader` runs before the measures, because its answer changes verdicts;
the rest only reports. A check never repairs a figure.
"""

from __future__ import annotations

import random
import sqlite3
from collections import defaultdict
from dataclasses import dataclass, field, replace

from src.analyst.base.bridges import BRIDGES, explain
from src.analyst.base.items import ITEMS
from src.analyst.base.peers import LARGE
from src.analyst.base.read import PROVEN, READ, Base, Figure, Report, _same, item_of, ordinal, period_of


@dataclass
class Check:
    name: str
    what: str
    good: int = 0
    total: int = 0
    misses: list[str] = field(default_factory=list)

    def add(self, ok: bool, text: str = "") -> None:
        self.total += 1
        self.good += ok
        if not ok:
            self.misses.append(text)

    def line(self) -> str:
        share = f"{100 * self.good / self.total:.2f}%" if self.total else "nothing to compare"
        return f"{self.name}: {self.good:,} of {self.total:,} ({share}) — {self.what}"


# Production lanes read by another extractor from the same PDFs: table, its column, our item.
LANES = {
    "bank_audit_capital": {"cet1_capital": "cet1", "total_rwa": "rwa", "cet1_ratio": "cet1_ratio",
                           "tier1_ratio": "tier1_ratio", "capital_adequacy_ratio": "car", "total_buffer_requirement_ratio": "buffer_requirement"},
    "bank_audit_liquidity": {"lcr_total": "lcr", "lcr_fc": "lcr_fc", "nsfr": "nsfr", "leverage_ratio": "leverage_ratio"},
    "bank_audit_stages": {"stage1_amount": "loans_standard", "stage2_amount": "loans_watch", "stage3_amount": "npl", "stage3_ecl": "npl_provisions"},
}
RATIOS = {"cet1_ratio": "cet1", "car": "own_funds"}
INCOME_LINES = {"III.": "nii", "IV.": "fees", "VIII.": "gross_operating", "XIII.": "operating_profit", "XXV.": "net_profit"}


def _lanes(con: sqlite3.Connection):
    """(unit, quarter, item, value) as production holds them."""
    for table, columns in LANES.items():
        names = ", ".join(columns)
        for bank, period, kind, *values in con.execute(
                f"SELECT bank_ticker, period, kind, {names} FROM {table} WHERE period_type = 'current'"):  # noqa: S608
            for item, value in zip(columns.values(), values, strict=True):
                if value is not None:
                    yield (bank, kind), ordinal(period), item, value
    for bank, period, kind, line, value in con.execute(
            "SELECT bank_ticker, period, kind, hierarchy, amount FROM bank_audit_profit_loss WHERE amount IS NOT NULL"):
        if line in INCOME_LINES:
            yield (bank, kind), ordinal(period), INCOME_LINES[line], value
    for bank, period, kind, statement, value in con.execute(
            """SELECT bank_ticker, period, kind, statement, max(amount_total) FROM bank_audit_balance_sheet
               WHERE statement IN ('assets', 'liabilities') AND amount_total IS NOT NULL GROUP BY 1, 2, 3, 4"""):
        yield (bank, kind), ordinal(period), "assets" if statement == "assets" else "liabilities", value


def second_reader(base: Base, con: sqlite3.Connection) -> list[Check]:
    """The production lanes as a second reading.

    Agreement proves a figure. Disagreement takes the proof away, unless arithmetic
    against other items already holds the figure: then the other reading is the wrong
    one. A capital figure this reader withheld is taken from production as read once.
    A capital ratio that only the production value squares with its own capital
    and risk-weighted assets is taken from production.
    """
    checks: dict[str, Check] = {}
    repaired = Check("misread ratios", "a capital ratio on which the two readings differ was settled by capital over risk-weighted assets")
    filled = Check("capital from production", "capital figures of a held report that only the production tables have; taken as read once")
    for unit, n, item, value in _lanes(con):
        if item in LANES["bank_audit_capital"].values() and n in base.own.get(unit, ()) and not isinstance(base.at(unit, n, item), Figure):
            base.series[unit][n, item] = Figure(value, READ, "production table bank_audit_capital", "not read from the report's own table in the dataset", 0.01 if ITEMS[item].unit == "pct" else 1.0)
            filled.add(True)
            continue
        f = base.series.get(unit, {}).get((n, item))
        if not isinstance(f, Figure) or "report" in f.source:
            continue
        c = checks.setdefault(item, Check(f"second reader, {item}", "same figure in the production tables"))
        same = abs(f.value - value) <= max(f.tolerance, 0.011 if ITEMS[item].unit == "pct" else 2.0)
        c.add(same, f"{unit[0]} {period_of(n)} {unit[1]}: {f.value:,.2f} here, {value:,.2f} there ({f.verdict}, {f.source})")
        if same and value:
            base.series[unit][n, item] = replace(f, verdict=PROVEN)
        elif not same and not f.tied:
            top, bottom = (base.at(unit, n, k) for k in (RATIOS.get(item, ""), "rwa"))
            taken = isinstance(top, Figure) and isinstance(bottom, Figure) and bottom.value > 0 and abs(100 * top.value / bottom.value - value) <= 0.02
            if item in RATIOS:
                repaired.add(taken, f"{unit[0]} {period_of(n)} {unit[1]} {item}: {f.value:,.2f} or {value:,.2f}")
            if taken:
                base.series[unit][n, item] = replace(f, value=value, verdict=PROVEN, tied=True, note="", source=f"production table, capital over risk-weighted assets; {f.source} was misread")
            else:
                base.series[unit][n, item] = replace(f, verdict=READ, note=f.note or f"a second reading gives {value:,.2f}")
    return [*checks.values(), repaired, filled]


def regulator(base: Base, con: sqlite3.Connection) -> Check:
    """Our banks added up against BDDK's monthly sector total. They hold most of the sector, so the share must be high, below 100% and steady."""
    c = Check("sector total", "our banks' solo assets are 90 to 100.5% of the BDDK total of the month and the share moves by less than 1.5 points a quarter (quarters in which a large bank is missing are left out)")
    last = None
    for n in sorted({n for (_, kind), s in base.series.items() if kind == "unconsolidated" for n, _ in s}):
        ours = {bank: f.value for (bank, kind), s in base.series.items() if kind == "unconsolidated" and isinstance(f := s.get((n, "assets")), Figure)}
        row = con.execute(
            """SELECT max(amount_total) FROM balance_sheet WHERE item_name = 'TOPLAM AKTİFLER' AND bank_type_code = '10001'
               AND year = ? AND month = ? AND currency = 'TL'""", (n // 4, n % 4 * 3 + 3)).fetchone()
        if not row or not row[0] or not set(ours) >= LARGE:
            continue
        share = 100 * sum(ours.values()) / 1000 / row[0]
        ok = 90 <= share <= 100.5 and (last is None or abs(share - last) < 1.5)
        c.add(ok, f"{period_of(n)}: {len(ours)} banks hold {share:.1f}%")
        last = share
    c.what += f"; the last share is {last:.1f}%" if last else ""
    return c


def quarters(base: Base) -> Check:
    """The three-month column a bank prints against the difference of its cumulative figures."""
    c = Check("quarter", "the printed three-month figure is the difference of two cumulative ones")
    for unit, by in base.printed_quarter.items():
        for n, items in by.items():
            for key, f in items.items():
                if n % 4 == 0 or not isinstance(f, Figure):
                    continue
                a, b = base.at(unit, n, key), base.at(unit, n - 1, key)
                if isinstance(a, Figure) and isinstance(b, Figure):
                    d = Figure(a.value - b.value, READ, "", "", a.tolerance + b.tolerance)
                    c.add(_same(f, d), f"{unit[0]} {period_of(n)} {unit[1]} {key}: printed {f.value:,.0f}, difference {d.value:,.0f}")
    return c


def repeated(base: Base) -> Check:
    c = Check("comparative", "a later report prints the same figure for the earlier date (a miss is a restatement or a misreading)")
    for unit, n, key, same, own, later in base.checks["repeated"]:
        c.add(same, f"{unit[0]} {period_of(n)} {unit[1]} {key}: {own:,.2f}, later {later:,.2f}")
    return c


def column(base: Base) -> Check:
    c = Check("column", "the table does not repeat what the earlier report said for its comparative date (a miss is withheld)")
    for unit, n, table, amounts, slipped in base.checks["column"]:
        c.add(not slipped, f"{unit[0]} {period_of(n)} {unit[1]} {table}: its {'amounts' if amounts else 'ratios'} are those of the comparative date")
    return c


def routes(reports: dict[tuple[str, str, str], Report]) -> Check:
    c = Check("two tables", "two tables of one report print the same figure for an item")
    for filing, report in reports.items():
        for item in ITEMS.values():
            found = [f for r in item.routes if isinstance(f := report.add_up(r.cells, item.unit), Figure)]
            for other in found[1:]:
                a, b = (replace(f, value=abs(f.value)) if item.magnitude else f for f in (found[0], other))
                c.add(_same(a, b), f"{' '.join(filing)} {item.key}: {a.value:,.0f} {a.source}, {b.value:,.0f} {b.source}")
    return c


def closes(base: Base) -> Check:
    c = Check("bridges", "the parts of a change in profit or return add up to it within rounding")
    for unit, by in base.own.items():
        for n in by:
            for key, (_, _, _, must, spans, _) in BRIDGES.items():
                for back in spans if must else ():
                    b = explain(base, unit, n, back, key)
                    if not isinstance(b, str):
                        c.add(True)
                    elif "does not add up" in b:
                        c.add(False, f"{unit[0]} {period_of(n)} {unit[1]} {key} over {back}: {b}")
    return c


def planted(reports: dict[tuple[str, str, str], Report], sample: int = 400, seed: int = 7) -> Check:
    """Errors put into single cells that the dataset called proven: does the base still call the item proven, without a note?

    The dataset's own checks are left out on purpose, so this is the worst case: what the base alone would catch.
    """
    c = Check("planted errors", "a wrong digit in one proven cell is caught by this layer alone: the item loses its proof or carries a note")
    draw = random.Random(seed)
    by_unit = defaultdict(dict)
    for (b, p, k), r in reports.items():
        by_unit[b, k][b, p, k] = r
    for _ in range(sample):
        unit = draw.choice(sorted(by_unit))
        filing = draw.choice(sorted(by_unit[unit]))
        report = by_unit[unit][filing]
        candidates = [
            (i, cell) for i in ITEMS.values() for cell in i.routes[0].cells
            if cell in report.cells and report.cells[cell][1] == PROVEN and report.cells[cell][0]
            and isinstance(f := item_of(report, i, "cells"), Figure) and f.verdict == PROVEN
        ]
        if not candidates:
            continue
        item, cell = draw.choice(candidates)
        value, verdict, page = report.cells[cell]
        report.cells[cell] = (value * draw.choice((0.9, 1.1, 1.3, 10, 0.1)), verdict, page)
        try:
            n = ordinal(filing[1])
            f = Base(by_unit[unit]).at(unit, n, item.key)
            caught = not isinstance(f, Figure) or f.verdict != PROVEN or bool(f.note)
        finally:
            report.cells[cell] = (value, verdict, page)
        c.add(caught, f"{' '.join(filing)} {item.key}")
    return c
