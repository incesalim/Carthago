"""Where a bank stands: against the other banks, against its peers and against its own past.

The direction words of a reading are written here, by code, from the signs.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from statistics import mean

from src.analyst.base.evaluate import Missing, Scope, Value, added_up, evaluate
from src.analyst.base.measures import MEASURES, Measure
from src.analyst.base.peers import GROUPS, NOT_A_PEER, group_of
from src.analyst.base.read import PROVEN, READ, Base, Figure, period_of

TOGETHER = 0.7  # as in web/app/lib/analyst/v2/sector.ts: this share moving one way is a sector move
ENOUGH = 8  # fewer banks than this make no fleet
FLAT = 0.05  # a smaller change is none
HISTORY = 12  # quarters of own changes that say what is usual for the bank


@dataclass
class Point:
    """One measure of one bank at one quarter."""

    value: float
    verdict: str
    seen: dict[tuple[str, str, int], Figure]
    note: str = ""


@dataclass
class Move:
    """The change over one or four quarters, next to what the other banks did."""

    change: float
    base: float
    reporters: int = 0
    up: int = 0
    down: int = 0
    median: float | None = None
    p25: float | None = None
    p75: float | None = None
    peer_median: float | None = None
    peer_reporters: int = 0
    own_part: float | None = None  # change less the fleet median
    usual: float | None = None  # how many of its own usual changes this one is
    unusual: float = 0.0  # the score the scan is sorted by
    kind: str = "too few banks"  # sector_wide, mixed, too few banks


@dataclass
class Standing:
    point: Point
    reporters: int = 0
    rank: int | None = None  # 1 is the highest value
    median: float | None = None
    p25: float | None = None
    p75: float | None = None
    peers: str = ""
    peer_reporters: int = 0
    peer_rank: int | None = None
    peer_median: float | None = None
    distance: float = 0.0  # from the peer median, in usual distances between peers
    moves: dict[int, Move] = field(default_factory=dict)  # 1 and 4 quarters
    reading: str = ""


def quantile(values: list[float], q: float) -> float:
    s = sorted(values)
    at = (len(s) - 1) * q
    low = int(at)
    high = min(low + 1, len(s) - 1)
    return s[low] + (s[high] - s[low]) * (at - low)


def _spread(values: list[float], floor: float) -> float:
    return max((quantile(values, 0.75) - quantile(values, 0.25)) / 1.35, floor)


class Positions:
    def __init__(self, base: Base):
        self.base = base
        self.points: dict[tuple[str, str, int], dict[str, Point]] = {}  # kind, measure, quarter -> bank
        self.missing: dict[tuple[str, str, int, str], str] = {}
        self.groups: dict[tuple[str, str, int, str], tuple[float, int]] = {}
        self.standings: dict[tuple[str, str, int, str], Standing] = {}
        self._values()
        self._jumps()
        self._groups()
        self._stand()

    def _values(self) -> None:
        for (bank, kind), at in self.base.own.items():
            for n in at:
                for m in MEASURES.values():
                    scope = Scope(self.base, (bank, kind), n)
                    try:
                        v: Value = evaluate(m, scope)
                    except Missing as e:
                        self.missing[kind, m.key, n, bank] = str(e)
                        continue
                    self.points.setdefault((kind, m.key, n), {})[bank] = Point(v.value, v.verdict, scope.seen)

    def _jumps(self) -> None:
        """A level that leaves for one quarter and comes straight back is more often a misread figure than an event."""
        for (kind, key, n), at in self.points.items():
            m = MEASURES[key]
            before, after = self.points.get((kind, key, n - 1), {}), self.points.get((kind, key, n + 1), {})
            if m.flow or not before or not after:
                continue
            usual = [abs(at[b].value - before[b].value) for b in at if b in before]
            if len(usual) < ENOUGH:
                continue
            limit = max(8 * quantile(usual, 0.5), 3 * quantile(usual, 0.9), 1.0)
            for bank, p in at.items():
                if bank in before and bank in after:
                    there, back = p.value - before[bank].value, after[bank].value - p.value
                    if abs(there) > limit and abs(back) > limit and there * back < 0 and abs(there + back) < 0.25 * abs(there):
                        at[bank] = replace(p, verdict=READ, note="left its level for this one quarter and came back: check the page before using it")

    def _groups(self) -> None:
        for (kind, key, n), at in self.points.items():
            banks = [b for b in at if b not in NOT_A_PEER]
            for group in ("all banks", *GROUPS):
                scopes = [Scope(self.base, (b, kind), n) for b in banks if group == "all banks" or group_of(b) == group]
                if scopes and (total := added_up(MEASURES[key], scopes)):
                    self.groups[kind, key, n, group] = (total[0].value, total[1])

    def _stand(self) -> None:
        for (kind, key, n), at in self.points.items():
            m = MEASURES[key]
            fleet = {b: p.value for b, p in at.items() if b not in NOT_A_PEER}
            changes = {k: self._changes(kind, key, n, k) for k in (1, 4)}
            for bank, p in at.items():
                group = group_of(bank)
                s = Standing(p, peers=group)
                if bank in fleet and len(fleet) >= 3:
                    values = list(fleet.values())
                    s.reporters, s.rank = len(fleet), 1 + sum(v > p.value for v in values)
                    s.median, s.p25, s.p75 = (quantile(values, q) for q in (0.5, 0.25, 0.75))
                    peers = [v for b, v in fleet.items() if group_of(b) == group]
                    s.peer_reporters, s.peer_rank, s.peer_median = len(peers), 1 + sum(v > p.value for v in peers), quantile(peers, 0.5)
                    compare = peers if len(peers) >= 6 else values
                    s.distance = (p.value - quantile(compare, 0.5)) / _spread(compare, 0.1)
                for k, fleet_changes in changes.items():
                    if bank in fleet_changes:
                        s.moves[k] = self._move(kind, m, n, k, bank, p.value, fleet_changes)
                s.reading = reading(m, bank, n, s, self.groups, kind)
                self.standings[kind, key, n, bank] = s

    def _changes(self, kind: str, key: str, n: int, k: int) -> dict[str, float]:
        now, then = self.points.get((kind, key, n), {}), self.points.get((kind, key, n - k), {})
        return {b: p.value - then[b].value for b, p in now.items() if b in then}

    def _move(self, kind: str, m: Measure, n: int, k: int, bank: str, value: float, changes: dict[str, float]) -> Move:
        mine = changes[bank]
        x = Move(mine, value - mine)
        past = []
        for back in range(1, HISTORY + 1):
            a, b = (self.points.get((kind, m.key, n - back - d), {}).get(bank) for d in (0, k))
            if a and b:
                past.append(a.value - b.value)
        if len(past) >= 5:
            x.usual = mine / max((mean(c * c for c in past)) ** 0.5, FLAT)
        others = {b: c for b, c in changes.items() if b not in NOT_A_PEER}
        if len(others) < ENOUGH or bank not in others:
            return x
        every = list(others.values())
        x.reporters, x.up, x.down = len(every), sum(c >= FLAT for c in every), sum(c <= -FLAT for c in every)
        x.median, x.p25, x.p75 = (quantile(every, q) for q in (0.5, 0.25, 0.75))
        peers = [c for b, c in others.items() if group_of(b) == group_of(bank)]
        x.peer_median, x.peer_reporters = quantile(peers, 0.5), len(peers)
        x.own_part = mine - x.median
        same = x.up if mine >= FLAT else x.down if mine <= -FLAT else 0
        x.kind = "sector_wide" if same / len(every) >= TOGETHER else "mixed"
        against_fleet = min(abs(x.own_part) / _spread(every, 0.1), 8)
        against_past = min(abs(x.usual), 8) if x.usual is not None else against_fleet
        x.unusual = m.weight * (against_fleet * against_past) ** 0.5
        return x


def _n(v: float, unit: str) -> str:
    return f"{v:,.2f}{'' if unit == 'times' else ' pp' if unit == 'pp' else '%'}"


def _d(v: float, unit: str) -> str:
    return f"{v:+,.2f}{'' if unit == 'times' else ' pp'}"


def reading(m: Measure, bank: str, n: int, s: Standing, groups: dict, kind: str) -> str:
    out = [f"{m.name} of {bank} at {period_of(n)}: {_n(s.point.value, m.unit)}"]
    if s.rank:
        where = "above" if s.point.value > s.median else "below" if s.point.value < s.median else "at"
        out[0] += f", {where} the median of {s.reporters} banks ({_n(s.median, m.unit)}), rank {s.rank} from the top"
        out.append(f"Among {s.peers} rank {s.peer_rank} of {s.peer_reporters}, median {_n(s.peer_median, m.unit)}")
    total = groups.get((kind, m.key, n, "all banks"))
    if total:
        out.append(f"All {total[1]} banks added up: {_n(total[0], m.unit)}")
    for k, x in sorted(s.moves.items()):
        verb = "rose" if x.change >= FLAT else "fell" if x.change <= -FLAT else "did not change"
        text = f"Since {period_of(n - k)} it {verb}" + (f" ({_d(x.change, m.unit)})" if verb != "did not change" else "")
        if x.median is not None:
            text += f"; it rose at {x.up} and fell at {x.down} of {x.reporters} banks, median {_d(x.median, m.unit)}"
            if x.kind == "sector_wide":
                text += f": a sector-wide move, the bank's own part is {_d(x.own_part, m.unit)}"
        out.append(text)
    if s.point.note:
        out.append(f"Warning: {s.point.note}")
    if s.point.verdict != PROVEN:
        out.append("Warning: at least one input was read but not proven by a second check")
    return ". ".join(out) + "."


