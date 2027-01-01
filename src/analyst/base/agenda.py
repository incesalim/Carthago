"""What a note on this bank has to speak about this quarter, in order of effect.

A topic is a part of the return on equity or of the CET1 ratio, in percentage
points, so a fee line and a margin stand on the same scale. Loans gone bad or
under watch that no profit has paid for yet are a third kind: a loss that may
still come, in points of the loan book. The scales are joined by one number
each: the swing that three in four quarters of the bank's peer group stay under.
A score of 1 is a topic as large as that by itself.

The effect counts in full for the bank's own part (beyond the median bank) and
at half weight as a whole, so a move every bank shared can still lead, but only
when it is large. The cost of swap funding moves between the margin and the
trading result: where one gives back what the other did, the larger of the two
tells the story for both, with the net of them as its effect and the part that
only changed place at half weight.
Nothing here is a cause or a judgement: the order comes from the size of the
effect, and the researcher may set a topic aside with a reason.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from src.analyst.base.bridges import Bridge
from src.analyst.base.evaluate import Missing, Scope, Value, run
from src.analyst.base.measures import LOANS
from src.analyst.base.peers import GROUPS, NOT_A_PEER, group_of
from src.analyst.base.position import ENOUGH, FLAT, TOGETHER, quantile
from src.analyst.base.read import PROVEN, READ, Base, period_of

LEGAL_TAX = 0.30  # corporate tax of banks since 2023
MUST = 3  # topics a run has to answer for
WHOLE = 0.5  # what a move counts for where the other banks made it too
MANY = 60  # a peer group with fewer moves than this takes the scale of all banks
NAMES = {"roe": "annualised return on equity", "cet1": "the CET1 ratio", "bad_loans": "loans", "watch_loans": "loans"}


@dataclass(frozen=True)
class Topic:
    key: str
    name: str
    scale: str  # roe, cet1, or its own
    steps: tuple[str, ...] = ()  # of the return on equity bridge
    measures: tuple[str, ...] = ()  # where the topic is read
    bridges: tuple[str, ...] = ()


TOPICS = {t.key: t for t in (
    Topic("margin", "Net interest margin", "roe", ("net interest margin over assets",),
          ("nim", "nim_with_swaps", "spread_tl", "loan_yield", "loan_yield_tl", "deposit_cost", "deposit_cost_tl", "securities_yield"), ("net_interest_income", "roe", "net_profit")),
    Topic("fees", "Fee income", "roe", ("fees",), ("fees_to_assets", "fee_share", "fees_cover_costs"), ("roe", "net_profit")),
    Topic("trading", "Trading result and dividends", "roe", ("trading, dividends",), ("trading_to_assets", "nim_with_swaps"), ("roe", "net_profit")),
    Topic("other_income", "Other operating income, provisions released included", "roe", ("other operating income",), ("other_income_share", "other_provisions_to_equity"), ("roe", "net_profit")),
    Topic("credit_cost", "Expected loss charge", "roe", ("expected loss charge",), ("cost_of_risk", "cost_of_risk_ttm", "ecl_to_before_provisions", "allowance_to_loans"), ("roe", "net_profit")),
    Topic("other_provisions", "Other provisions, free provisions included", "roe", ("other provisions",), ("other_provisions_to_equity",), ("roe", "net_profit")),
    Topic("operating_cost", "Operating cost", "roe", ("operating cost",), ("cost_income", "opex_to_assets", "opex_growth", "fees_cover_costs"), ("roe", "net_profit")),
    Topic("below_the_line", "Associates, mergers and the monetary position", "roe", ("associates, mergers, monetary position",), ("roe",), ("roe", "net_profit")),
    Topic("tax", "Tax beyond the legal rate", "roe", ("tax",), ("tax_rate", "deferred_tax_to_equity"), ("roe", "net_profit")),
    Topic("discontinued", "Discontinued operations", "roe", ("discontinued operations",), ("roe",), ("roe", "net_profit")),
    Topic("capital", "Capital ratio", "cet1", measures=("cet1_ratio", "car", "tier1_ratio", "cet1_headroom", "rwa_density", "rwa_growth_year", "capital_generation"), bridges=("cet1_ratio",)),
    Topic("bad_loans", "Non-performing loans not covered by provisions", "bad_loans",
          measures=("npl_ratio", "npl_ratio_before_exits", "npl_coverage", "npl_inflow", "npl_net_inflow", "npl_exits", "npl_to_equity"), bridges=("npl_stock", "npl_ratio")),
    Topic("watch_loans", "Loans under close monitoring (stage 2)", "watch_loans", measures=("stage2_ratio", "restructured_ratio", "problem_loans", "restructured_in_stage2")),
    Topic("equity_outside_profit", "Equity that moved outside profit and other comprehensive income", "cet1", measures=("leverage_times", "capital_generation", "other_provisions_to_equity"), bridges=("funding",)),
)}


@dataclass
class Entry:
    topic: str
    effect: float  # pp; positive helps the bank
    span: int  # quarters
    median: float | None
    own: float
    shared: bool
    gross: float | None  # margin or trading result before what the other gave back
    verdict: str
    score: float = 0.0
    place: int = 0
    must: bool = False
    reading: str = ""


def _rise(formula: str):
    """A share of the loan book that went up is an effect against the bank."""
    def f(base: Base, unit, n: int, back: int) -> tuple[float, str]:
        now, then = (run(f"100 * {formula} / {LOANS}", Scope(base, unit, m)) for m in (n, n - back))
        v = then - now
        return v.value, v.verdict
    return f


def _capital(base: Base, unit, n: int, back: int) -> tuple[float, str]:
    """The ratio as printed, or capital over risk-weighted assets where it was not read."""
    def at(m: int) -> Value:
        try:
            return run("cet1_ratio", Scope(base, unit, m))
        except Missing:
            return run("100 * cet1 / rwa", Scope(base, unit, m))
    v = at(n) - at(n - back)
    return v.value, v.verdict


def _equity(base: Base, unit, n: int, back: int) -> tuple[float, str]:
    x = Scope(base, unit, n)
    flow = "q({0})" if back == 1 else "ttm({0})"
    v = run(f"100 * (equity - ago(equity, {back}) - {flow.format('net_profit')} - {flow.format('oci')}) / rwa", x)
    return v.value, v.verdict


OTHERS = (("capital", _capital), ("bad_loans", _rise("(npl - npl_provisions)")), ("watch_loans", _rise("loans_watch")), ("equity_outside_profit", _equity))


def _effects(base: Base, bridges: dict[tuple, Bridge]) -> tuple[dict[tuple, dict[str, tuple[float, str]]], dict[tuple, float]]:
    """(kind, quarter, span, topic) -> bank -> effect and verdict; and the gross effect of margin or trading where the two were netted."""
    gross: dict[tuple, float] = {}
    out: dict[tuple, dict[str, tuple[float, str]]] = defaultdict(dict)
    for (unit, n, key, back), b in bridges.items():
        bank, kind = unit
        if key == "roe":
            out[kind, n, back, "total_roe"][bank] = (b.end - b.start, b.verdict)
            steps = dict(b.steps)
            # Tax follows profit by itself; the topic is what it did beyond that.
            steps["tax"] += LEGAL_TAX * sum(v for s, v in steps.items() if s not in ("tax", "discontinued operations", "leverage (assets over equity)"))
            a, c = steps["net interest margin over assets"], steps["trading, dividends"]
            if a * c < 0:
                larger = abs(a) >= abs(c)
                steps["net interest margin over assets"], steps["trading, dividends"] = (a + c, 0.0) if larger else (0.0, a + c)
                gross[kind, n, back, bank, "margin" if larger else "trading"] = a if larger else c
            for t in TOPICS.values():
                if t.steps:
                    out[kind, n, back, t.key][bank] = (sum(steps[s] for s in t.steps), b.verdict)
    for unit, by in base.own.items():
        for n in by:
            for back in (1, 4):
                for key, f in OTHERS:
                    try:
                        out[unit[1], n, back, key][unit[0]] = f(base, unit, n, back)
                    except Missing:
                        continue
    return out, gross


def _median(at: dict[str, tuple[float, str]]) -> float | None:
    values = [v for b, (v, _) in at.items() if b not in NOT_A_PEER]
    return quantile(values, 0.5) if len(values) >= ENOUGH else None


def scales(effects: dict[tuple, dict[str, tuple[float, str]]]) -> dict[tuple[str, int, str], float]:
    """The swing of one bank in one quarter that three in four stay under: per scale, span and peer group."""
    own: dict[tuple[str, int, str], list[float]] = defaultdict(list)
    for scale, key in (("roe", "total_roe"), ("cet1", "capital"), ("bad_loans", "bad_loans"), ("watch_loans", "watch_loans")):
        for (_, _, back, topic), at in effects.items():
            if topic == key:
                mid = _median(at) or 0.0
                for bank, (v, _) in at.items():
                    if bank not in NOT_A_PEER:
                        own[scale, back, group_of(bank)].append(abs(v - mid))
                        own[scale, back, "all"].append(abs(v - mid))
    every = {at: max(quantile(v, 0.75), 0.1) for at, v in own.items() if at[2] == "all"}
    return {(scale, back, g): max(quantile(v, 0.75), 0.1) if len(v := own.get((scale, back, g), [])) >= MANY else whole
            for (scale, back, _), whole in every.items() for g in (*GROUPS, "other")}


def build(base: Base, bridges: dict[tuple, Bridge]) -> tuple[dict[tuple[str, str, int], list[Entry]], dict[tuple[str, int, str], float]]:
    effects, gross = _effects(base, bridges)
    scale = scales(effects)
    best: dict[tuple[str, str, int], dict[str, Entry]] = defaultdict(dict)
    for (kind, n, back, key), at in effects.items():
        if key == "total_roe":
            continue
        t, mid = TOPICS[key], _median(at)
        for bank, (v, verdict) in at.items():
            others = [x for b, (x, _) in at.items() if b not in NOT_A_PEER]
            same = sum(x * v > 0 and abs(x) >= FLAT for x in others)
            own = v - (mid or 0.0)
            shared = mid is not None and abs(v) >= FLAT and same / len(others) >= TOGETHER and abs(mid) >= 0.25 * abs(v)
            e = Entry(key, v, back, mid, own, shared, gross.get((kind, n, back, bank, key)), PROVEN if verdict == PROVEN else READ)
            e.score = max(abs(own), WHOLE * abs(v if e.gross is None else e.gross)) / scale.get((t.scale, back, group_of(bank)), 1.0)
            e.reading = _reading(t, e, n)
            had = best[bank, kind, n].get(key)
            if had is None or e.score > had.score:
                best[bank, kind, n][key] = e
    out = {}
    for at, by in best.items():
        out[at] = sorted(by.values(), key=lambda e: (-e.score, e.topic))
        for i, e in enumerate(out[at], 1):
            e.place, e.must = i, i <= MUST and e.score >= 1
    return out, scale


def _reading(t: Topic, e: Entry, n: int) -> str:
    did = "added" if e.effect > 0 else "took"
    text = f"{t.name}: {did} {abs(e.effect):,.2f} pp {'to' if e.effect > 0 else 'off'} {NAMES[t.scale]} against {period_of(n - e.span)}"
    if t.key in ("margin", "trading") and e.effect == 0:
        text = f"{t.name}: told under {'the trading result' if t.key == 'margin' else 'the margin'}, which moved the other way by more against {period_of(n - e.span)}"
    elif t.key == "capital":
        text = f"{t.name}: CET1 {'rose' if e.effect > 0 else 'fell'} by {abs(e.effect):,.2f} pp against {period_of(n - e.span)}"
    elif t.key in ("bad_loans", "watch_loans"):
        text = f"{t.name}: {'fell' if e.effect > 0 else 'rose'} by {abs(e.effect):,.2f} pp of loans against {period_of(n - e.span)}"
    elif e.gross is not None:
        text = (f"{t.name}: {'added' if e.gross > 0 else 'took'} {abs(e.gross):,.2f} pp {'to' if e.gross > 0 else 'off'} {NAMES[t.scale]} against {period_of(n - e.span)}, "
                f"and the {'trading result' if t.key == 'margin' else 'margin'} moved the other way by {abs(e.effect - e.gross):,.2f} pp: together {e.effect:+,.2f} pp. Swap cost moves between the two lines")
    elif t.key == "equity_outside_profit":
        text = f"{t.name}: {'rose' if e.effect > 0 else 'fell'} by {abs(e.effect):,.2f} pp of risk-weighted assets since {period_of(n - e.span)}"
    if e.median is not None:
        text += f"; the median bank {-e.median if t.key in ('bad_loans', 'watch_loans') else e.median:+,.2f} pp" + (", a move most banks shared" if e.shared else "")
    return text + ("" if e.verdict == PROVEN else ". At least one input was read but not proven by a second check") + "."
