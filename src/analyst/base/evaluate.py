"""Formulas over the base: one bank, or a group of banks added up first."""

from __future__ import annotations

import math
from dataclasses import dataclass

from src.analyst.base.items import ITEMS
from src.analyst.base.read import PROVEN, READ, Base, Figure, period_of


class Missing(Exception):
    """A quantity the formula needs is not there; the text says which and why."""


@dataclass
class Value:
    """A number with the verdict of everything that went into it."""

    value: float
    verdict: str = PROVEN

    def _with(self, other, f):
        o = value_of(other)
        try:
            out = f(self.value, o.value)
        except ZeroDivisionError:
            raise Missing("the base of the ratio is zero") from None
        return Value(out, PROVEN if self.verdict == o.verdict == PROVEN else READ)

    def __add__(self, o): return self._with(o, lambda a, b: a + b)
    def __radd__(self, o): return value_of(o) + self
    def __sub__(self, o): return self._with(o, lambda a, b: a - b)
    def __rsub__(self, o): return value_of(o) - self
    def __mul__(self, o): return self._with(o, lambda a, b: a * b)
    def __rmul__(self, o): return value_of(o) * self
    def __truediv__(self, o): return self._with(o, lambda a, b: a / b)
    def __rtruediv__(self, o): return value_of(o) / self
    def __lt__(self, o): return self.value < value_of(o).value
    def __gt__(self, o): return self.value > value_of(o).value


def value_of(x) -> Value:
    if isinstance(x, Value):
        return x
    if isinstance(x, Term):
        return x.at(0)
    return Value(float(x))


class Term:
    """An item or a sum of items, not yet tied to a date, so that `avg(a + b)` works."""

    def __init__(self, scope: "Scope", parts: tuple[tuple[str, int], ...]):
        self.scope, self.parts = scope, parts

    def __add__(self, o):
        if isinstance(o, Term):
            return Term(self.scope, self.parts + o.parts)
        return value_of(self) + o

    def __sub__(self, o):
        if isinstance(o, Term):
            return Term(self.scope, self.parts + tuple((k, -s) for k, s in o.parts))
        return value_of(self) - o

    def __radd__(self, o): return value_of(o) + value_of(self)
    def __rsub__(self, o): return value_of(o) - value_of(self)
    def __mul__(self, o): return value_of(self) * o
    def __rmul__(self, o): return value_of(o) * value_of(self)
    def __truediv__(self, o): return value_of(self) / o
    def __rtruediv__(self, o): return value_of(o) / value_of(self)
    def __lt__(self, o): return value_of(self) < o
    def __gt__(self, o): return value_of(self) > o

    def _sum(self, get) -> Value:
        out = Value(0.0)
        for key, sign in self.parts:
            out = out + sign * get(key)
        return out

    def at(self, back: int) -> Value:
        return self._sum(lambda k: self.scope.take("stock", k, back))

    def quarter(self, back: int = 0) -> Value:
        return self._sum(lambda k: self.scope.take("quarter", k, back))

    def year(self) -> Value:
        return self._sum(lambda k: self.scope.take("year", k, 0))


class Scope(dict):
    """The names a formula may use, for one bank at one quarter. `seen` keeps every quantity it took."""

    def __init__(self, base: Base | None, unit, n: int, given: dict | None = None):
        super().__init__()
        self.base, self.unit, self.n, self.given = base, unit, n, given
        self.seen: dict[tuple[str, str, int], Figure] = {}
        self.update(
            q=lambda t: self._flow(t).quarter(), q_ago=lambda t: self._flow(t).quarter(4), ttm=lambda t: self._flow(t).year(),
            avg=lambda t: (t.at(0) + t.at(1)) / 2, avg5=self._avg5, ago=lambda t, back: t.at(back),
            min=lambda a, b: a if value_of(a) < value_of(b) else b,
        )

    @staticmethod
    def _flow(t: Term) -> Term:
        return t

    def __missing__(self, key: str) -> Term:
        if key not in ITEMS:
            raise KeyError(key)
        return Term(self, ((key, 1),))

    def _avg5(self, t: Term) -> Value:
        """Mean of the quarter ends of a year. Both ends are needed; an inner one may be missing, which costs the verdict."""
        ends = [t.at(4), t.at(0)]
        inner = []
        for back in (3, 2, 1):
            try:
                inner.append(t.at(back))
            except Missing:
                pass
        if len(inner) < 2:
            raise Missing("too few quarter ends for a yearly mean")
        total = Value(0.0, PROVEN if len(inner) == 3 else READ)
        for v in (*ends, *inner):
            total = total + v
        return total / (2 + len(inner))

    def take(self, what: str, key: str, back: int) -> Value:
        at = (what, key, back)
        if self.given is not None:
            if at not in self.given:
                raise Missing(f"{ITEMS[key].name}: not at every bank")
            return Value(self.given[at])
        if at not in self.seen:
            n = self.n - back
            if what == "stock" and ITEMS[key].flow or what != "stock" and not ITEMS[key].flow:
                raise TypeError(f"{key} used as the wrong kind of figure")
            if what == "stock":
                f = self.base.at(self.unit, n, key)
            elif what == "quarter":
                f = self.base.quarter(self.unit, n, key)
            else:
                f = year(self.base, self.unit, n, key)
            if not isinstance(f, Figure):
                raise Missing(f"{ITEMS[key].name} {period_of(n)}: {f}")
            self.seen[at] = f
        f = self.seen[at]
        return Value(f.value, f.verdict)


def year(base: Base, unit, n: int, key: str) -> Figure | str:
    """Four quarters: the year itself, or this year so far plus last year less its same part."""
    now = base.at(unit, n, key)
    if n % 4 == 3 or not isinstance(now, Figure):
        return now
    last, same = base.at(unit, n - n % 4 - 1, key), base.at(unit, n - 4, key)
    for f in (last, same):
        if not isinstance(f, Figure):
            return f
    parts = (now, last, same)
    return Figure(
        now.value + last.value - same.value,
        PROVEN if all(f.verdict == PROVEN for f in parts) else READ,
        f"{now.source} + {period_of(n - n % 4 - 1)} {last.source} - {period_of(n - 4)} {same.source}",
        "; ".join(f.note for f in parts if f.note),
        sum(f.tolerance for f in parts),
    )


_compiled: dict[str, object] = {}


def run(formula: str, scope: Scope) -> Value:
    code = _compiled.setdefault(formula, compile(formula, formula, "eval"))
    out = value_of(eval(code, {"__builtins__": {}}, scope))  # noqa: S307  (formulas are this package's own)
    if not math.isfinite(out.value):
        raise Missing("not a number")
    return out


def evaluate(measure, scope: Scope) -> Value:
    """The measure of one bank, or Missing."""
    if measure.needs:
        code = _compiled.setdefault(measure.needs, compile(measure.needs, measure.needs, "eval"))
        if not eval(code, {"__builtins__": {}}, scope):  # noqa: S307
            raise Missing("the base is too small for this ratio to mean anything")
    return run(measure.formula, scope)


def added_up(measure, scopes: list[Scope]) -> tuple[Value, int] | None:
    """The measure of a group: every quantity summed over the banks that have all of them, then the formula."""
    formula = measure.formula if measure.group is None else measure.group
    if not formula:
        return None
    seen = []
    for scope in scopes:
        try:
            run(formula, mine := Scope(scope.base, scope.unit, scope.n))
        except Missing:
            continue
        seen.append(mine.seen)
    full = max((len(s) for s in seen), default=0)
    seen = [s for s in seen if len(s) == full]
    if len(seen) < 3:
        return None
    total = {at: sum(s[at].value for s in seen) for at in seen[0]}
    try:
        return run(formula, Scope(None, None, scopes[0].n, total)), len(seen)
    except Missing:
        return None
