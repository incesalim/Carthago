"""The alarms replayed on past quarters: do they last, and do the two warnings come true?

An alarm about a change is right when the change is still there half a year
later. A warning is right when the trouble it names follows within a year, read
from what the bank itself reported and beyond what the median bank went through.

Half of the banks set the scale and the other half are judged by it, so a bank
under test had no part in what counts as large. The history is short (the first
warning possible is in 2023, 38 banks): counts are given with every share.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass

from src.analyst.base.peers import GROUPS, NOT_A_PEER, group_of
from src.analyst.base.position import ENOUGH, quantile
from src.analyst.base.read import period_of
from src.analyst.watch.alarms import Scale, View, alarms, loss_ahead, more_bad_loans_ahead
from src.analyst.watch.market import Series, of

AHEAD = 4  # quarters in which the trouble has to show
LASTS = 2  # quarters after which a change still has to be there
POINT = 1.0  # of the loan book: what counts as trouble with bad loans


@dataclass
class Tally:
    what: str
    cases: int = 0
    troubles: int = 0
    warned: int = 0
    right: int = 0

    def line(self) -> str:
        rate = f"{self.right / self.warned:.0%}" if self.warned else "-"
        return f"{self.what}: warned {self.warned} times, right {self.right} ({rate}); trouble came {self.troubles} times in {self.cases} ({self.troubles / max(self.cases, 1):.0%}), {self.right} of them with a warning"


def halves(banks: Iterable[str]) -> tuple[frozenset[str], frozenset[str]]:
    """Every other bank of each peer group, by name: fixed, so a better-looking split cannot be searched for."""
    sides: tuple[set[str], set[str]] = (set(), set())
    for group in GROUPS:
        for i, bank in enumerate(sorted(b for b in banks if group_of(b) == group and b not in NOT_A_PEER)):
            sides[i % 2].add(bank)
    return frozenset(sides[0]), frozenset(sides[1])


def more_bad_loans(series: Series, bank: str, n: int) -> bool | None:
    """Did the bad loan ratio, exits put back, rise a point more than the median bank's within a year?"""
    at = of(series, "npl_ratio_before_exits", n)
    mine = at.get(bank, {})
    if any(m not in mine for m in range(n, n + AHEAD + 1)):
        return None
    for m in range(n + 1, n + AHEAD + 1):
        others = [s[m] - s[n] for b, s in at.items() if n in s and m in s and b not in NOT_A_PEER]
        if len(others) >= ENOUGH and mine[m] - mine[n] - quantile(others, 0.5) >= POINT:
            return True
    return False


def turned_to_loss(series: Series, bank: str, n: int) -> bool | None:
    mine = of(series, "operating_result", n).get(bank, {})
    if any(m not in mine for m in range(n, n + AHEAD + 1)) or mine[n] < 0:
        return None
    return min(mine[m] for m in range(n + 1, n + AHEAD + 1)) < 0


WARNINGS: dict[str, tuple[Callable, Callable]] = {"more bad loans ahead": (more_bad_loans_ahead, more_bad_loans), "a loss ahead": (loss_ahead, turned_to_loss)}


def warnings(series: Series, banks: Iterable[str], quarters: Iterable[int]) -> list[Tally]:
    """One tally a warning, and under it one for each year: a rule that holds in one kind of year only is no rule."""
    out = []
    quarters, banks = list(quarters), sorted(banks)
    for name, (rule, came) in WARNINGS.items():
        t, years = Tally(name), {}
        for n in quarters:
            y = years.setdefault(period_of(n)[:4], Tally(f"  {period_of(n)[:4]}"))
            for bank in banks:
                if (trouble := came(series, bank, n)) is None:
                    continue
                warned = rule(View(series, bank, n)) is not None
                for x in (t, y):
                    x.cases, x.troubles, x.warned, x.right = x.cases + 1, x.troubles + trouble, x.warned + warned, x.right + (trouble and warned)
        out += [t, *(y for y in years.values() if y.cases)]
    return out


def lasting(series: Series, banks: Iterable[str], quarters: Iterable[int], scale: Scale) -> dict[str, tuple[int, int]]:
    """Per rule, the alarms about a change that could be followed, and those not undone by half after LASTS quarters."""
    out = {"build_up": (0, 0), "jump": (0, 0)}
    for n in quarters:
        for bank in sorted(banks):
            for a in alarms(series, bank, n, scale):
                if a.rule not in out:
                    continue
                s = of(series, a.measures[0], n).get(bank, {})
                later = s if n + LASTS in s else of(series, a.measures[0], n + LASTS).get(bank, {})
                if n + LASTS not in later or n not in later:
                    continue
                change = s[n] - s[n - (4 if a.rule == "build_up" else 1)]
                seen, kept = out[a.rule]
                out[a.rule] = seen + 1, kept + ((later[n + LASTS] - later[n]) / change > -0.5)
    return out
