"""From the ratios to alarms.

limit      a legal floor is broken, or is close
level      a published scale calls the ratio bad
build_up   it got worse in at least three of the last four quarters, and over the year by more than most banks see
jump       it got worse in one quarter by more than most banks see
rank       the bank stands among the worst tenth and is worse than a year ago, however slowly it got there
apart      the ratio is far outside where the other banks stand (Tukey's outer fence), moved or not
combined   ratios that are harmless one by one and not together

"More than most banks see" is measured, not chosen by eye: the change is placed
among the same changes of the bank's peer group in the quarters before. It counts
in full for the bank's own part (beyond the median bank) and at half weight as a
whole, as in the agenda. RARE is the one number that decides how many alarms
there are; trial.py is where it was set and where it is tested.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

from src.analyst.base.peers import NOT_A_PEER, group_of
from src.analyst.base.position import ENOUGH, TOGETHER, quantile
from src.analyst.base.read import period_of
from src.analyst.watch.market import GROUP, SMALL, Series, of
from src.analyst.watch.questions import QUESTIONS, WATCHES, Question, Watch

RARE = 0.9  # a change larger than this share of past changes is an alarm
RARE_NEWS = 0.95  # the same where either way is only news, such as a market share
GREAT = 2.0  # this many times what is rare is serious by itself
WHOLE = 0.5  # what a move counts for where the other banks made it too
OWN_MOVE = 4  # standing still while others improve is not a move: the bank's own part counts up to this many times what it moved itself
WORST = 0.1  # the share of banks that stands last
WORSE = 0.05  # and this much of last year's figure is how much worse it has to be
FENCE = 3.0  # Tukey: this many times the middle half's width beyond it is far out
MANY = 60  # fewer past changes than this in the peer group and all banks are the scale
FASTER = 1.5  # Moody's: this many times the market's growth
URGENT, SERIOUS, WATCHED = 1, 2, 3


@dataclass
class Alarm:
    question: str
    rule: str
    measures: tuple[str, ...]
    weight: int  # 1 act now, 2 serious, 3 keep an eye on
    text: str
    size: float = 0.0  # orders alarms of one weight
    good: bool = False  # a change in the bank's favour, where either way is worth knowing
    readers: tuple[str, ...] = ()


def tr(v: float, digits: int = 1) -> str:
    """1234.5 as a Turkish reader writes it."""
    return f"{v:,.{digits}f}".replace(",", " ").replace(".", ",").replace(" ", ".")


def pct(v: float, digits: int = 1) -> str:
    return ("-" if v < 0 else "") + "%" + tr(abs(v), digits)


def shown(w: Watch, v: float) -> str:
    if w.measure == "leverage_times":
        return f"{tr(v)} kat"
    digits = 2 if w.measure in ("leverage_ratio", "group_leverage", "roa_ttm", "opex_to_assets", "fees_to_assets") or w.measure.startswith("share_") else 1
    points = w.measure in ("capital_headroom", "group_headroom", "growth_over_capital", "spread_tl", "tier2_points") or w.measure.startswith("price_")
    return f"{tr(v, digits)} puan" if points else pct(v, digits)


def quarter(n: int) -> str:
    year, q = period_of(n).split("Q")
    return f"{year} {q}. çeyrek"


@dataclass
class Scale:
    """How large a change has to be to be rare, from the past of all banks or of the banks named."""

    series: Series
    learn_from: frozenset[str] | None = None
    rare: float = RARE
    rare_news: float = RARE_NEWS
    _seen: dict[tuple, dict[str, list[float]]] = field(default_factory=dict)

    def strength(self, w: Watch, bank: str, n: int, back: int) -> float | None:
        """How far the change goes the bad way; either way where both are news. None if it cannot be said."""
        at = of(self.series, w.measure, n)
        mine = at.get(bank, {})
        if n not in mine or n - back not in mine:
            return None
        change = mine[n] - mine[n - back]
        others = [s[n] - s[n - back] for b, s in at.items() if b not in NOT_A_PEER and n in s and n - back in s]
        own = change - quantile(others, 0.5) if len(others) >= ENOUGH else change
        if w.bad == 0:
            return max(abs(own), WHOLE * abs(change))
        # The bank has to have moved the bad way itself, not only to have gained less than others.
        mine_bad = w.bad * change
        return max(min(w.bad * own, OWN_MOVE * mine_bad), WHOLE * mine_bad) if mine_bad > 0 else 0.0

    def limit(self, w: Watch, bank: str, n: int, back: int) -> float | None:
        key = (w.measure, n, back)
        if key not in self._seen:
            past: dict[str, list[float]] = defaultdict(list)
            for m in range(n - 12, n):
                for b in of(self.series, w.measure, m):
                    if b in NOT_A_PEER or (self.learn_from is not None and b not in self.learn_from):
                        continue
                    if (v := self.strength(w, b, m, back)) is not None:
                        past[group_of(b)].append(v)
            self._seen[key] = past
        past = self._seen[key]
        group = past.get(group_of(bank), [])
        pool = group if len(group) >= MANY else [v for vs in past.values() for v in vs]
        return quantile(pool, self.rare if w.bad else self.rare_news) if len(pool) >= MANY else None


def worse_steps(s: dict[int, float], n: int, bad: int) -> int | None:
    """In how many of the last four quarters it got worse."""
    if any(m not in s for m in range(n - 4, n + 1)):
        return None
    return sum(bad * (s[m] - s[m - 1]) > 0 for m in range(n - 3, n + 1))


def _fixed(q: Question, w: Watch, bank: str, s: dict[int, float], n: int) -> Alarm | None:
    v, before = s[n], s.get(n - 4)
    beyond = (lambda x, edge: x > edge) if w.bad > 0 else (lambda x, edge: x < edge)
    since = f"; bir yıl önce {shown(w, before)}" if before is not None else ""
    if w.floor is not None and bank not in w.exempt:
        target = w.measure == "car"  # the supervisor's target: below it a bank may not grow its branches, it breaks no law
        edge = "BDDK'nın hedefi" if target else "sınır" if w.measure in ("capital_headroom", "group_headroom") else "yasal sınır"
        if beyond(v, w.floor):
            if w.measure == "operating_result":
                return Alarm(q.key, "limit", (w.measure,), URGENT, f"Asıl bankacılık işi bu çeyrek zarar etti; yıllık hızıyla özkaynağın {pct(-v)} kadarı.", abs(v) / 10)
            if w.measure in ("capital_headroom", "group_headroom"):
                return Alarm(q.key, "limit", (w.measure,), URGENT, f"{'Sermayesi' if w.measure == 'capital_headroom' else 'İştirakleriyle birlikte sermayesi'}, tamponlar dahil istenen en düşük düzeyin {tr(-v)} puan altında" + (f"; bir yıl önce {tr(abs(before))} puan {'üstündeydi' if before >= 0 else 'altındaydı'}." if before is not None else "."), abs(v))
            return Alarm(q.key, "limit", (w.measure,), SERIOUS if target else URGENT, f"{w.name} {shown(w, v)}: {edge} {shown(w, w.floor)}{since}.", abs(v - w.floor))
        if beyond(v, w.floor - w.bad * w.near):
            falling = before is not None and w.bad * (v - before) > 0
            if w.measure == "group_headroom":
                return Alarm(q.key, "near_limit", (w.measure,), SERIOUS if falling or v < 0.5 else WATCHED, f"İştirakleriyle birlikte sermayesi, tamponlar dahil istenen en düşük düzeyin yalnız {tr(v)} puan üstünde{f'; bir yıl önce {tr(before)} puandı' if before is not None else ''}. Büyük bankalarda grup için istenen tampon bankanınkinden yüksektir.", w.near - v)
            return Alarm(q.key, "near_limit", (w.measure,), SERIOUS if falling else WATCHED, f"{w.name} {shown(w, v)}, {edge} {shown(w, w.floor)}{since}.", w.near - abs(v - w.floor))
    if w.level is not None and bank not in w.exempt and beyond(v, w.level):
        worse = before is not None and w.bad * (v - before) > 0
        return Alarm(q.key, "level", (w.measure,), SERIOUS if worse else WATCHED, f"{w.name} {shown(w, v)}; kötü sayılan düzey {shown(w, w.level)} ({w.level_by}){since}.", abs(v - w.level) / max(abs(w.level), 1))
    return None


def _apart(q: Question, w: Watch, bank: str, series: Series, n: int) -> Alarm | None:
    at = {b: w.bad * s[n] for b, s in of(series, w.measure, n).items() if n in s and b not in NOT_A_PEER}
    if not w.apart or bank not in at or len(at) < 2 * ENOUGH:
        return None
    low, high = (quantile(list(at.values()), x) for x in (0.25, 0.75))
    if high <= low or at[bank] <= (fence := high + FENCE * (high - low)):
        return None
    return Alarm(q.key, "apart", (w.measure,), WATCHED, f"{w.name} {shown(w, w.bad * at[bank])}; bankaların ortasında {shown(w, w.bad * quantile(list(at.values()), 0.5))}. Diğerlerinden çok uzakta.", (at[bank] - fence) / (high - low))


def _rank(q: Question, w: Watch, bank: str, series: Series, n: int) -> Alarm | None:
    at = {b: w.bad * s[n] for b, s in of(series, w.measure, n).items() if n in s and b not in NOT_A_PEER}
    before = of(series, w.measure, n).get(bank, {}).get(n - 4)
    if not w.rank or bank not in at or bank in w.exempt or len(at) < 2 * ENOUGH or before is None or at[bank] - w.bad * before < WORSE * abs(before):
        return None
    if w.calm is not None and at[bank] < w.bad * w.calm or at[bank] < quantile(list(at.values()), 1 - WORST):
        return None
    better = sum(v < at[bank] for v in at.values())
    return Alarm(q.key, "rank", (w.measure,), WATCHED, f"{w.name} {shown(w, w.bad * at[bank])}, {len(at)} bankanın {better} tanesinden kötü; bir yıl önce {shown(w, before)}.", better / len(at))


def _moved(q: Question, w: Watch, bank: str, series: Series, n: int, scale: Scale) -> Alarm | None:
    s = of(series, w.measure, n)[bank]
    share = w.measure.startswith("share_")
    if share and max(s.values()) < SMALL or w.calm is not None and w.bad * (s[n] - w.calm) < 0:
        return None
    for back, rule in ((4, "build_up"), (1, "jump")):
        strength, limit = scale.strength(w, bank, n, back), scale.limit(w, bank, n, back)
        if strength is None or limit is None or strength <= max(limit, 1e-9):
            continue
        change = s[n] - s[n - back]
        bad = w.bad or (1 if change > 0 else -1)
        if rule == "build_up" and (worse_steps(s, n, bad) or 0) < 3:
            continue
        verb = "yükseldi" if change > 0 else "düştü"
        when = f"{quarter(n - back)} sonundan beri" if back == 4 else "bir çeyrekte"
        steady = ", hemen her çeyrek aynı yönde" if back == 4 else ""
        others = [x[n] - x[n - back] for b, x in of(series, w.measure, n).items() if b not in NOT_A_PEER and n in x and n - back in x]
        beside = "" if share or w.measure.startswith("price_") or len(others) < ENOUGH else f" (ortadaki bankada değişim {'+' if (m := quantile(others, 0.5)) > 0 else '-' if m < 0 else ''}{tr(abs(m), 2 if abs(m) < 0.1 else 1)})"
        text = f"{w.name} {when} {shown(w, s[n - back])} düzeyinden {shown(w, s[n])} düzeyine {verb}{steady}{beside}."
        size = strength / max(limit, 1e-9)
        return Alarm(q.key, rule, (w.measure,), SERIOUS if w.bad and size >= GREAT else WATCHED, text, size, good=w.bad == 0 and change > 0)
    return None


class View:
    """One bank at one quarter, for the rules that read several ratios."""

    def __init__(self, series: Series, bank: str, n: int):
        self.series, self.bank, self.n = series, bank, n

    def __call__(self, key: str, back: int = 0) -> float | None:
        return of(self.series, key, self.n).get(self.bank, {}).get(self.n - back)

    def change(self, key: str, back: int = 4) -> float | None:
        a, b = self(key), self(key, back)
        return None if a is None or b is None else a - b

    def among(self, key: str, peers: bool = False) -> list[float]:
        return [s[self.n] for b, s in of(self.series, key, self.n).items() if self.n in s and b not in NOT_A_PEER and (not peers or group_of(b) == group_of(self.bank))]

    def median(self, key: str, peers: bool = False) -> float | None:
        values = self.among(key, peers)
        return quantile(values, 0.5) if len(values) >= (5 if peers else ENOUGH) else None


def _high(x: View, key: str, share: float, sign: int = 1, back: int = 0) -> bool | None:
    """Is the bank among the highest (or lowest) share of banks, by level or by what changed since?"""
    at = {b: sign * (s[x.n] - (s[x.n - back] if back else 0)) for b, s in of(x.series, key, x.n).items() if x.n in s and x.n - back in s and b not in NOT_A_PEER}
    return None if x.bank not in at or len(at) < ENOUGH else at[x.bank] >= quantile(list(at.values()), 1 - share)


def more_bad_loans_ahead(x: View) -> tuple[int, float, tuple[str, ...], str] | None:
    if not (_high(x, "npl_inflow", 1 / 3, back=4) and _high(x, "problem_loans", 1 / 3, back=4)) or x.change("npl_inflow") <= 0 or x.change("problem_loans") <= 0:
        return None
    return SERIOUS, x.change("problem_loans"), ("npl_inflow", "problem_loans"), (
        f"Takip daha da artabilir: yeni takibe düşen kredi bir yılda {pct(x('npl_inflow', 4))} düzeyinden {pct(x('npl_inflow'))} düzeyine, yakın izleme ve takip toplamı {pct(x('problem_loans', 4))} düzeyinden {pct(x('problem_loans'))} düzeyine çıktı; ikisi de bankaların en yüksek üçte birinde.")


def loss_ahead(x: View) -> tuple[int, float, tuple[str, ...], str] | None:
    core = x("operating_result")
    thin, dear = _high(x, "before_provisions", 0.2, -1), _high(x, "cost_income_ttm", 0.2)
    if core is None or core < 0 or not (thin or dear):
        return None
    why = f"karşılık öncesi kazancı varlıkların {pct(x('before_provisions'), 2)} kadarı, bankaların en düşük beşte birinde" if thin else f"her 100 TL gelirin {tr(x('cost_income_ttm'), 0)} TL'si gidere gidiyor, bankaların en yüksek beşte birinde"
    return SERIOUS if thin and dear else WATCHED, 1.0 + bool(thin and dear), ("before_provisions", "cost_income_ttm"), f"Zarara karşı payı ince: {why}. Karşılık gideri biraz artarsa asıl iş zarara döner."


def outgrows_market(x: View) -> tuple[int, float, tuple[str, ...], str] | None:
    mine, market = x("loan_growth_year"), x.median("loan_growth_year")
    if mine is None or market is None or market <= 0 or mine <= FASTER * market or mine - market < 15:
        return None
    return WATCHED, mine / market, ("loan_growth_year",), f"Kredisi bir yılda {pct(mine, 0)} büyüdü, ortadaki bankanınki {pct(market, 0)}; yeni kredinin kalitesi ancak vadesi gelince belli olur."


def growth_on_thin_capital(x: View) -> tuple[int, float, tuple[str, ...], str] | None:
    room, change, growth = x("capital_headroom"), x.change("capital_headroom"), x("growth_over_capital")
    if room is None or change is None or change >= 0 or room <= 0 or room + 2 * change >= 0:
        return None
    years = room / -change
    why = f"Kredi sermayeden {tr(growth, 0)} puan hızlı büyüdü. " if growth is not None and growth > 0 else ""
    return SERIOUS if years < 1 else WATCHED, 1 / years, ("capital_headroom", "growth_over_capital", "cet1_ratio"), (
        f"{why}En yakın sermaye sınırının üstündeki pay bir yılda {tr(room - change)} puandan {tr(room)} puana indi; aynı hızla {'bir yıl dolmadan' if years < 1 else 'iki yıl dolmadan'} biter.")


def limits_up_while_cards_sour(x: View) -> tuple[int, float, tuple[str, ...], str] | None:
    limits, sour = x("card_limit_growth_year"), x.change("card_loans_watch_ratio")
    middle = x.median("card_limit_growth_year")
    if limits is None or sour is None or middle is None or sour < 3 or limits < middle or limits <= 0:
        return None
    return SERIOUS, sour, ("card_loans_watch_ratio", "card_limit_growth_year"), (
        f"Kredi kartında yakın izleme oranı bir yılda {pct(x('card_loans_watch_ratio', 4))} düzeyinden {pct(x('card_loans_watch_ratio'))} düzeyine çıkarken kart limitleri {pct(limits, 0)} büyüdü.")


def profit_from_released_provisions(x: View) -> tuple[int, float, tuple[str, ...], str] | None:
    charge, net = x("ecl_to_before_provisions"), x("roe")
    if charge is None or net is None or charge >= 0 or net <= 0:
        return None
    return WATCHED, -charge / 10, ("ecl_to_before_provisions",), f"Bu çeyrek kredi karşılığı ayırmadı, eskisinden iptal etti; iptal, karşılık öncesi kârın {pct(-charge, 0)} kadarı ve kâra eklendi."


def flattered_npl(x: View) -> tuple[int, float, tuple[str, ...], str] | None:
    shown_, real = x.change("npl_ratio"), x.change("npl_ratio_before_exits")
    now, full = x("npl_ratio"), x("npl_ratio_before_exits")
    if None in (shown_, real, now, full) or full - now < 1 or real < 0.5 or shown_ > 0.5 * real:
        return None
    return WATCHED, full - now, ("npl_ratio", "npl_ratio_before_exits"), f"Takip oranı {pct(now)} görünüyor; son bir yılda silinen ve satılan krediler geri eklenince {pct(full)}."


def bad_loans_outrun_cover(x: View) -> tuple[int, float, tuple[str, ...], str] | None:
    npl, cover, open_ = x.change("npl_ratio"), x.change("npl_coverage"), x.change("npl_to_equity")
    if None in (npl, cover, open_) or npl < 0.5 or cover > -5 or open_ < 2:
        return None
    return SERIOUS, open_, ("npl_ratio", "npl_coverage", "npl_to_equity"), (
        f"Takip oranı bir yılda {pct(x('npl_ratio', 4))} düzeyinden {pct(x('npl_ratio'))} düzeyine çıkarken karşılık oranı {pct(x('npl_coverage', 4), 0)} düzeyinden {pct(x('npl_coverage'), 0)} düzeyine indi; karşılığı ayrılmamış kısım özkaynağın {pct(x('npl_to_equity'))} kadarı.")


def profit_made_elsewhere(x: View) -> tuple[int, float, tuple[str, ...], str] | None:
    core, net = x("operating_result"), x("roe")
    if core is None or net is None or net <= 0 or core >= 0.7 * net:
        return None
    if core < 0:
        return URGENT, net - core, ("operating_result", "roe"), "Çeyreği kârla kapattı ama asıl bankacılık işi zarar etti; kâr iştiraklerden, vergiden ya da başka kalemlerden geldi."
    return WATCHED, net - core, ("operating_result", "roe"), f"Net kârın ancak {pct(100 * core / net, 0)} kadarı vergi öncesi bankacılık sonucundan; kalanı iştiraklerden, vergiden ya da başka kalemlerden."


def costs_outrun_income(x: View) -> tuple[int, float, tuple[str, ...], str] | None:
    now, before = x("cost_income"), x("cost_income", 4)
    if now is None or now < 100 or (x("cost_income_ttm") or 0) > 100:
        return None
    return SERIOUS, now / 100, ("cost_income",), f"Bu çeyrek gideri gelirini aştı: her 100 TL gelire {tr(now, 0)} TL gider" + (f"; geçen yıl aynı çeyrekte {tr(before, 0)} TL." if before and 0 < before < 1000 else ".")


def weak_profit_and_fragile_funding(x: View) -> tuple[int, float, tuple[str, ...], str] | None:
    """Correia, Luck and Verner: losses and funding that runs, together, come before failure; either alone does much less."""
    profit, market = x("roa_ttm"), x("market_funding_share")
    low, high = x.among("roa_ttm"), x.among("market_funding_share", peers=True)
    if profit is None or market is None or len(low) < ENOUGH or len(high) < 5 or profit > quantile(low, 0.2) or market < quantile(high, 0.8):
        return None
    return SERIOUS, market, ("roa_ttm", "market_funding_share"), f"Kârı en zayıf beşte birde (varlıkların {pct(profit, 2)} kadarı) ve fonlamasının {pct(market, 0)} kadarı mevduat dışından: ikisi bir arada tek başlarına olduğundan çok daha riskli."


def _bn(v: float) -> str:
    """Billion TL, in millions where that says more."""
    return f"{tr(abs(v))} milyar TL" if abs(v) >= 1 else f"{tr(abs(v) * 1000, 0)} milyon TL"


def profit_made_by_tax(x: View) -> tuple[int, float, tuple[str, ...], str] | None:
    before, net = x("ytd:pre_tax"), x("ytd:net_profit")
    if before is None or net is None or not before < 0 < net:
        return None
    return SERIOUS, 2.0, ("ytd:pre_tax", "ytd:net_profit"), f"Yıl başından beri vergi öncesi {_bn(before)} zarar var; {_bn(net)} kâr yalnız vergi geliri sayesinde."


EATERS = (("ticari zarar", ("trading",), -1), ("kredi karşılığı", ("ecl", "other_provision_cost"), 1), ("personel ve diğer giderler", ("personnel", "other_opex"), 1), ("diğer gelirlerdeki düşüş", ("other_income", "dividends", "fees"), -1))


def margin_gain_lost(x: View) -> tuple[int, float, tuple[str, ...], str] | None:
    """Net interest income rose by a tenth or more, over the quarter or the year, and less than a quarter of the gain reached the operating result."""
    for back, since in ((1, "bir çeyrekte"), (4, "geçen yılın aynı çeyreğine göre")):
        now, before, gain, result = x("q:nii"), x("q:nii", back), x.change("q:nii", back), x.change("q:operating_profit", back)
        if None in (now, before, gain, result) or x.bank in NOT_A_PEER or before <= 0 or gain < 0.1 * before or result >= 0.25 * gain:
            continue
        took = []
        for name, items, sign in EATERS:
            changes = [x.change(f"q:{i}", back) for i in items]
            if (eaten := sum(sign * c for c in changes if c is not None)) > 0.1 * gain:
                took.append((eaten, name))
        if took:
            where = ", ".join(f"{name} {_bn(v)}" for v, name in sorted(took, reverse=True))
            return WATCHED, gain / before, ("q:nii", "q:operating_profit"), f"Net faiz geliri {since} {_bn(before)} düzeyinden {_bn(now)} düzeyine çıktı ama artış kâra geçmedi. Artışı yiyenler: {where}."
    return None


def profit_rests_on_other_income(x: View) -> tuple[int, float, tuple[str, ...], str] | None:
    """Released provisions, sold property and the like: what does not come back next year (CAMELS, quality of earnings)."""
    other, profit = x("ytd:other_income"), x("ytd:pre_tax")
    if other is None or profit is None or x.bank in NOT_A_PEER or profit <= 0 or other < 0.5 * profit:
        return None
    without = "kalmazdı" if other >= profit else f"{_bn(profit - other)} olurdu"
    return WATCHED, other / profit, ("ytd:other_income", "ytd:pre_tax"), f"Yıl başından beri {_bn(other)} diğer gelir yazdı; geri alınan karşılık ve mal satışı gibi tekrarlanması garanti olmayan bu gelir olmasa vergi öncesi {_bn(profit)} kâr {without}."


def capital_from_owners(x: View) -> tuple[int, float, tuple[str, ...], str] | None:
    paid, cet1, rwa, ratio = x("ytd:capital_paid_in"), x("end:cet1"), x("end:rwa"), x("cet1_ratio")
    if None in (paid, cet1, rwa, ratio) or rwa <= 0 or 100 * paid / rwa < 0.5:
        return None
    without = ratio - 100 * paid / rwa
    return SERIOUS if without < 4.5 + 2.5 else WATCHED, ratio - without, ("ytd:capital_paid_in",), f"Ortaklar bu yıl {_bn(paid)} sermaye koydu. Bu para olmasa çekirdek sermaye oranı {pct(ratio)} yerine {pct(without) if without > 0 else 'sıfırın altında'} olurdu."


def buffer_used_up(x: View) -> tuple[int, float, tuple[str, ...], str] | None:
    now, equity = x("end:other_provisions"), x("end:equity")
    past = [v for back in range(1, 5) if (v := x("end:other_provisions", back)) is not None]
    if now is None or not equity or equity <= 0 or len(past) < 3 or now > max(past) / 3 or max(past) - now < 0.01 * equity:
        return None
    return WATCHED, 100 * (max(past) - now) / equity, ("end:other_provisions",), f"Serbest karşılıkların da durduğu diğer karşılıklar son bir yılda {_bn(max(past))} düzeyinden {_bn(now)} düzeyine indi: kârı destekleyebilecek bu kaynak azaldı."


TABLES = {"form-00": "Bilanço dışı işlemler", "form-03": "Sermaye", "form-10": "Kur riski", "form-11": "Faiz riski", "form-15": "Likidite karşılama oranı", "form-19": "Vade dağılımı", "form-20": "Net istikrarlı fonlama", "form-22": "Kaldıraç", "form-32": "Kredi sınıfları",
          "form-35": "Tüketici kredileri", "form-36": "Taksitli ticari krediler", "form-42": "Takipteki kredi hareketi", "form-56": "Mevduat vadesi", "ek-10": "Toplanan fonların vadesi", "ek-14": "Risk ağırlıklı tutarlar", "stmt-assets": "Bilanço varlıklar", "stmt-liabilities": "Bilanço yükümlülükler", "stmt-income": "Gelir", "stmt-cash": "Nakit akış"}


def table_not_renewed(x: View) -> tuple[int, float, tuple[str, ...], str] | None:
    found = [(k.partition(":")[2], int(at[x.bank][x.n])) for k, at in x.series.items() if k.startswith("repeated:") and x.n in at.get(x.bank, {})]
    if not found:
        return None
    said = "; ".join(f"{TABLES.get(t, t)} tablosu {quarter(n)} rakamlarını taşıyor" for t, n in found)
    return SERIOUS, 3.0, tuple(f"repeated:{t}" for t, _ in found), f"{said}. Tablo yenilenmemiş ya da yanlış basılmış olabilir; bu rakamlar hesaba katılmadı."


def flow_restated(x: View) -> tuple[int, float, tuple[str, ...], str] | None:
    if x.n % 4 == 0:
        return None
    for key, name in (("ytd:npl_added", "takibe yeni düşen kredi"), ("ytd:npl_collected", "takipten tahsilat")):
        now, before = x(key), x(key, 1)
        if now is not None and before is not None and now < 0.95 * before and before - now > 0.05:
            return WATCHED, 1.0, (key,), f"Yıl başından beri {name} {quarter(x.n - 1)} raporunda {_bn(before)}, bu raporda {_bn(now)}: birikimli rakam azalmaz, banka önceki rakamını düzeltmiş."
    return None


def _price_and_share(x: View, price: str, share: str, loans: bool) -> tuple[int, float, tuple[str, ...], str] | None:
    gap, now, change = x(price), x(share), x.change(share)
    before = x(share, 4)
    if None in (gap, now, change, before) or min(now, before) < SMALL / 5 or max(now, before) < SMALL or abs(change) < 0.05 * before or abs(gap) < 1:
        return None
    # The cost of a quarter is set against two quarter ends; a balance that swings at the end gives a price that was never paid.
    if (last := x(price, 1)) is None or last * gap <= 0 or abs(last) < 1:
        return None
    won = change > 0
    moved = f"payını bir yılda {pct(before, 2)} düzeyinden {pct(now, 2)} düzeyine {'çıkardı' if won else 'indirdi'}"
    if loans:
        text = {(True, False): f"TL kredide {moved}; getirisi benzerlerinden {tr(-gap)} puan düşük: payı fiyatla alıyor.",
                (True, True): f"TL kredide {moved} ve getirisi benzerlerinden {tr(gap)} puan yüksek: ya güçlü bir alan buldu ya da daha riskli müşteriye gidiyor.",
                (False, False): f"TL kredide {moved}; getirisi de benzerlerinden {tr(-gap)} puan düşük: seçici davranıyor ya da rekabette geride kalıyor.",
                (False, True): f"TL kredide {moved}; getirisi benzerlerinden {tr(gap)} puan yüksek: fiyatı koruyup hacimden vazgeçiyor."}[won, gap > 0]
    else:
        text = {(True, True): f"TL mevduatta {moved}; mevduata benzerlerinden {tr(gap)} puan fazla ödüyor: payı fiyatla alıyor.",
                (True, False): f"TL mevduatta {moved} ve benzerlerinden {tr(-gap)} puan az ödüyor: müşteriyi fiyat dışında bir nedenle çekiyor.",
                (False, True): f"TL mevduatta {moved}; üstelik benzerlerinden {tr(gap)} puan fazla ödüyor: pahalıya tutuyor ve yine de kaybediyor.",
                (False, False): f"TL mevduatta {moved}; benzerlerinden {tr(-gap)} puan az ödüyor: pahalı mevduatı bırakıyor."}[won, gap > 0]
    worst = not loans and not won and gap > 0
    return SERIOUS if worst else WATCHED, abs(change) / before, (price, share), text


def price_and_share_loans(x: View):
    return _price_and_share(x, "price_loans_tl", "share_loans_tl", True)


def price_and_share_deposits(x: View):
    return _price_and_share(x, "price_deposits_tl", "share_deposits_tl", False)


@dataclass
class Shared:
    """A move most banks made the same way: nobody's own alarm, and the first thing to say about the sector."""

    question: str
    measure: str
    banks: int
    worse: int
    before: float
    now: float
    text: str


def sector(series: Series, n: int, back: int = 4) -> list[Shared]:
    out = []
    for q in QUESTIONS:
        for w in q.watch:
            at = {b: s for b, s in of(series, w.measure, n).items() if b not in NOT_A_PEER and n in s and n - back in s}
            if not w.bad or w.twin or len(at) < 2 * ENOUGH or w.measure.startswith("price_"):
                continue
            worse = sum(w.bad * (s[n] - s[n - back]) > 0 for s in at.values())
            if worse / len(at) < TOGETHER:
                continue
            then, now = (quantile([s[m] for s in at.values()], 0.5) for m in (n - back, n))
            if w.bad * (now - then) <= 0:
                continue
            out.append(Shared(q.key, w.measure, len(at), worse, then, now, f"{w.name} {len(at)} bankanın {worse} tanesinde kötüleşti; ortadaki bankada {shown(w, then)} düzeyinden {shown(w, now)} düzeyine geldi."))
    return sorted(out, key=lambda x: -x.worse / x.banks)


COMBINED = {f.__name__: f for f in (more_bad_loans_ahead, loss_ahead, outgrows_market, growth_on_thin_capital, limits_up_while_cards_sour, profit_from_released_provisions, flattered_npl, bad_loans_outrun_cover, profit_made_elsewhere, costs_outrun_income, weak_profit_and_fragile_funding, profit_made_by_tax, margin_gain_lost, profit_rests_on_other_income, capital_from_owners, buffer_used_up, table_not_renewed, flow_restated, price_and_share_loans, price_and_share_deposits)}


def alarms(series: Series, bank: str, n: int, scale: Scale) -> list[Alarm]:
    """Everything the list finds at one bank, the gravest first. Nothing is cut: a quiet bank has few, a troubled one many."""
    out: list[Alarm] = []
    told: set[str] = set()
    view = View(series, bank, n)
    hits = {name: hit for name, rule in COMBINED.items() if (hit := rule(view))}
    for _, _, measures, _ in hits.values():
        told |= set(measures)
    for q in QUESTIONS:
        found: list[Alarm] = []
        for name in q.combined:
            if hit := hits.get(name):
                weight, size, measures, text = hit
                found.append(Alarm(q.key, name, measures, weight, text, size))
        for w in q.watch:
            s = of(series, w.measure, n).get(bank, {})
            if n not in s or w.measure in told:
                continue
            if w.measure.startswith("group_") and (own := view(GROUP[w.measure])) is not None and s[n] > own - 0.3:
                continue  # the bank's own ratio says it already
            fixed = _fixed(q, w, bank, s, n)
            moved = None if w.twin in told else _moved(q, w, bank, series, n, scale)
            if fixed and moved and fixed.weight > SERIOUS:
                fixed.weight = SERIOUS  # bad already, and getting worse faster than most
            if a := fixed or moved or _rank(q, w, bank, series, n) or _apart(q, w, bank, series, n):
                found.append(a)
                told.add(w.measure)
        for a in found:
            a.readers = q.readers
        out += found
    return sorted(out, key=lambda a: (a.weight, a.good, -min(a.size, 9)))


__all__ = ["Alarm", "COMBINED", "RARE", "Scale", "View", "WATCHES", "alarms", "worse_steps"]
