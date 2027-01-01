"""A change split into its causes, so that the parts add up to it.

Every bridge runs from a value to a value. The steps are computed from separate
items, and `rest` is what they leave open. Where the steps are an identity of the
statement, `rest` must be rounding; where they are not (own funds move for more
reasons than profit), it is a named step of its own.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from src.analyst.base.evaluate import Missing, Scope, Value, run
from src.analyst.base.read import PROVEN, READ, Base, Figure, period_of


@dataclass
class Bridge:
    key: str
    name: str
    unit: str  # tl_thousand or pp
    start: float
    end: float
    steps: list[tuple[str, float]]
    verdict: str
    rest: float
    rest_name: str
    reading: str = ""
    seen: dict[tuple[str, str, int], Figure] = field(default_factory=dict)


class _Ends:
    """Two quarters of a bank; formulas are evaluated at either."""

    def __init__(self, base: Base, unit, n: int, back: int):
        self.now, self.then = Scope(base, unit, n), Scope(base, unit, n - back)

    def both(self, formula: str) -> tuple[Value, Value]:
        return run(formula, self.then), run(formula, self.now)

    def change(self, formula: str) -> Value:
        a, b = self.both(formula)
        return b - a

    def maybe(self, formula: str) -> Value:
        """A line that a bank may leave out: not printed on both sides means no step."""
        try:
            return self.change(formula)
        except Missing as e:
            if str(e).endswith("not printed"):
                return Value(0.0)
            raise


def _product(a: tuple[Value, Value], b: tuple[Value, Value]) -> tuple[Value, Value]:
    """d(a*b) as the part of a and the part of b, each at the mean of the other. They add up exactly."""
    return (a[1] - a[0]) * (b[0] + b[1]) / 2, (b[1] - b[0]) * (a[0] + a[1]) / 2


Steps = list[tuple[str, Value]]
BRIDGES: dict[str, tuple[str, str, str, bool, tuple[int, ...], Callable[[_Ends], tuple[Value, Value, Steps]]]] = {}


def bridge(key: str, name: str, unit: str, rest: str, closes: bool, spans: tuple[int, ...] = (1, 4)):
    def add(f):
        BRIDGES[key] = (name, unit, rest, closes, spans, f)
        return f
    return add


@bridge("net_profit", "Net profit of the quarter", "tl_thousand", "associates, monetary position, rounding", True)
def _net_profit(x):
    a, b = x.both("q(net_profit)")
    steps = [(name, x.maybe(f)) for name, f in (
        ("net interest income", "q(nii)"), ("net fees", "q(fees)"), ("dividends", "q(dividends)"), ("trading result", "q(trading)"),
        ("other operating income", "q(other_income)"), ("expected loss charge", "0 - q(ecl)"), ("other provisions", "0 - q(other_provision_cost)"),
        ("personnel cost", "0 - q(personnel)"), ("other operating cost", "0 - q(other_opex)"),
        ("associates, mergers, monetary position", "q(pre_tax) - q(operating_profit)"), ("tax", "0 - q(tax)"),
        ("discontinued operations", "q(net_profit) - q(net_continuing)"))]
    return a, b, steps


@bridge("net_interest_income", "Net interest income of the quarter", "tl_thousand", "other interest lines", False)
def _nii(x):
    a, b = x.both("q(nii)")
    steps: Steps = []
    for name, interest, stock, sign in (
        ("TL loans", "int_loans_tl", "loans_tl", 1), ("foreign currency loans", "int_loans_fc", "loans_fc", 1),
        ("securities", "int_securities", "(sec_fvtpl + sec_fvoci + sec_amortised)", 1),
        ("TL deposits", "int_deposits_tl", "deposits_tl", -1), ("foreign currency deposits", "int_deposits_fc", "deposits_fc", -1),
        ("loans received", "int_borrowings", "borrowings", -1), ("money market debt", "int_money_market_debt", "money_market_debt", -1),
    ):
        stocks = x.both(f"avg({stock})")
        if min(s.value for s in stocks) <= 0:
            steps.append((name, sign * x.change(f"q({interest})")))
            continue
        volume, rate = _product(stocks, x.both(f"q({interest}) / avg({stock})"))
        steps += [(f"{name}: volume", sign * volume), (f"{name}: rate", sign * rate)]
    return a, b, steps


@bridge("cet1_ratio", "CET1 ratio", "pp", "rest of capital: dividends, deductions, relief measures", False)
def _cet1(x):
    a, b = x.both("100 * cet1 / rwa")
    inverse = x.both("100 / rwa")
    mean_inverse, mean_capital = (inverse[0] + inverse[1]) / 2, (lambda c: (c[0] + c[1]) / 2)(x.both("cet1"))
    back = x.now.n - x.then.n
    flow = (lambda item: run(f"q({item})", x.now)) if back == 1 else (lambda item: run(f"ttm({item})", x.now))
    steps = [("net profit", flow("net_profit") * mean_inverse), ("other comprehensive income", flow("oci") * mean_inverse)]
    rwa = x.change("rwa")
    per_unit = (inverse[1] - inverse[0]) * mean_capital / rwa if abs(rwa.value) > 1e-6 else Value(0.0)
    for name, item in (("credit risk weighted assets", "rwa_credit"), ("market risk weighted assets", "rwa_market"), ("operational risk weighted assets", "rwa_operational")):
        steps.append((name, x.change(item) * per_unit))
    steps.append(("other risk weighted assets", (rwa - x.change("rwa_credit") - x.change("rwa_market") - x.change("rwa_operational")) * per_unit))
    return a, b, steps


@bridge("npl_stock", "The stock of non-performing loans", "tl_thousand", "exchange rate, returns to performing, other", False)
def _npl(x):
    back = x.now.n - x.then.n
    f = "q" if back == 1 else "ttm"
    a, b = x.both("npl")
    return a, b, [(name, run(f"{sign} * {f}({item})", x.now)) for name, item, sign in (
        ("new non-performing loans", "npl_added", 1), ("collections", "npl_collected", -1), ("write-offs", "npl_written_off", -1), ("sales", "npl_sold", -1))]


@bridge("npl_ratio", "Non-performing loan ratio", "pp", "exchange rate, returns to performing, other", False)
def _npl_ratio(x):
    total = "(loans_standard + loans_watch + npl)"
    a, b = x.both(f"100 * npl / {total}")
    inverse = x.both(f"100 / {total}")
    mean_inverse = (inverse[0] + inverse[1]) / 2
    _, _, stock = _npl(x)
    _, growth = _product(x.both("npl"), inverse)
    return a, b, [(name, v * mean_inverse) for name, v in stock] + [("growth of the loan book", growth)]


@bridge("roe", "Return on equity of the quarter, annualised", "pp", "associates, monetary position, rounding", True)
def _roe(x):
    leverage = x.both("avg(assets) / avg(equity)")
    a, b = x.both("400 * q(net_profit) / avg(equity)")
    mean_leverage = (leverage[0] + leverage[1]) / 2
    steps = []
    for name, f in (
        ("net interest margin over assets", "q(nii)"), ("fees", "q(fees)"), ("trading, dividends", "q(trading) + q(dividends)"), ("other operating income", "q(other_income)"),
        ("credit loss charges", "0 - q(ecl) - q(other_provision_cost)"), ("operating cost", "0 - q(personnel) - q(other_opex)"),
        ("associates, mergers, monetary position", "q(pre_tax) - q(operating_profit)"), ("tax and discontinued operations", "q(net_profit) - q(pre_tax)")):
        steps.append((name, x.maybe(f"400 * ({f}) / avg(assets)") * mean_leverage))
    _, lever = _product(x.both("400 * q(net_profit) / avg(assets)"), leverage)
    return a, b, [*steps, ("leverage (assets over equity)", lever)]


def _sheet(total: str, parts: tuple[tuple[str, str], ...]):
    def f(x):
        a, b = x.both(total)
        return a, b, [(name, x.maybe(item)) for name, item in parts]
    return f


bridge("assets", "Total assets", "tl_thousand", "other assets", False)(_sheet("assets", (
    ("TL loans", "loans_tl"), ("foreign currency loans", "loans_fc"), ("securities", "sec_fvtpl + sec_fvoci + sec_amortised"), ("cash and central bank", "cash_cb"),
    ("banks and money market", "banks + money_market"), ("lease and factoring receivables", "leasing + factoring"), ("derivative assets", "derivative_assets"), ("loss allowances", "0 - ecl_stock"))))
bridge("funding", "Liabilities and equity", "tl_thousand", "other liabilities", False)(_sheet("liabilities", (
    ("TL deposits", "deposits_tl"), ("foreign currency deposits", "deposits_fc"), ("loans received", "borrowings"), ("money market debt", "money_market_debt"),
    ("securities issued", "issued"), ("subordinated debt", "subordinated"), ("provisions", "provisions"), ("equity", "equity"))))


def explain(base: Base, unit, n: int, back: int, key: str) -> Bridge | str:
    """The bridge over `back` quarters, or why there is none."""
    name, kind, rest_name, closes, spans, f = BRIDGES[key]
    if back not in spans:
        return "not made over this span"
    x = _Ends(base, unit, n, back)
    try:
        a, b, steps = f(x)
    except Missing as e:
        return str(e)
    total = b.value - a.value
    rest = total - sum(v.value for _, v in steps)
    seen = {**{(w, k, d + back): s for (w, k, d), s in x.then.seen.items()}, **x.now.seen}
    verdict = PROVEN if all(f.verdict == PROVEN for f in seen.values()) else READ
    if closes:
        scale = 1.0 if kind == "tl_thousand" else 400 / abs(run("avg(equity)", x.now).value)
        room = scale * sum(f.tolerance for (w, _, _), f in seen.items() if w == "quarter")
        if abs(rest) > max(room, 0.02 if kind == "pp" else 0):
            return f"the steps leave {rest:,.2f} open: the statement does not add up"
    out = Bridge(key, name, kind, a.value, b.value, [(s, v.value) for s, v in steps], verdict, rest, rest_name, seen=seen)
    out.reading = reading(out, n, back)
    return out


def reading(b: Bridge, n: int, back: int) -> str:
    def amount(v: float, sign: bool = False) -> str:
        return f"{v:{'+' if sign else ''},.2f} {'pp' if sign else '%'}" if b.unit == "pp" else f"{v / 1e6:{'+' if sign else ''},.2f} bn TL"

    total = b.end - b.start
    steps = sorted([*b.steps, (b.rest_name, b.rest)], key=lambda s: -abs(s[1]))
    verb = "rose" if total > 0 else "fell" if total < 0 else "did not change"
    largest = [s for s in steps if abs(s[1]) >= 0.05 * max(abs(steps[0][1]), 1e-9)][:5]
    return (f"{b.name} {verb} from {amount(b.start)} at {period_of(n - back)} to {amount(b.end)} at {period_of(n)} ({amount(total, True)}). "
            f"Largest parts: {'; '.join(f'{s} {amount(v, True)}' for s, v in largest)}.")
