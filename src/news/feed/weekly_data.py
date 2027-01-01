"""TCMB's Thursday 14:30 figures as headline lines.

Each line is a fixed template filled from an EVDS series the site already
charts. No model writes any of it. The definition is part of the sentence,
because two outlets print two numbers for "foreigners sold bonds": on
24 Dec 2026 one said $30M and another $16M for the same week. Ours is EVDS's
government-securities net transactions (TP.MKNETHAR.M8, −16.13).

Only series whose meaning is documented in evds_scraper.py appear here. Net
reserves excluding swaps and parity-adjusted FX deposits are left out: TCMB
publishes no such series, and a derived figure is not a release.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

from src.news.feed.model import FeedLine

SOURCE = "tcmb_data"
MONTHS_TR = ("Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz",
             "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık")
MONTHS_EN = ("January", "February", "March", "April", "May", "June", "July",
             "August", "September", "October", "November", "December")

RESERVES, GOLD = "TP.AB.TOPLAM", "TP.AB.C1"
EQUITY, BONDS = "TP.MKNETHAR.M7", "TP.MKNETHAR.M8"
CODES = (RESERVES, GOLD, EQUITY, BONDS)

RESERVES_URL = "https://carthago.app/liquidity"
FLOWS_URL = "https://carthago.app/economy/balance-of-payments"

# Outside these the reading is a unit change or a broken series, not news.
_PLAUSIBLE = {RESERVES: (20_000, 500_000), GOLD: (1_000, 300_000),
              EQUITY: (-10_000, 10_000), BONDS: (-10_000, 10_000)}


class ImplausibleValue(ValueError):
    """A series returned a figure outside its known range."""


@dataclass(frozen=True)
class Obs:
    day: date
    value: float


def _num_tr(v: float, digits: int) -> str:
    return f"{abs(v):,.{digits}f}".replace(",", "·").replace(".", ",").replace("·", ".")


def _num_en(v: float, digits: int) -> str:
    return f"{abs(v):,.{digits}f}"


def _day_tr(d: date) -> str:
    return f"{d.day} {MONTHS_TR[d.month - 1]}"


def _day_en(d: date) -> str:
    return f"{d.day} {MONTHS_EN[d.month - 1]}"


def _check(code: str, o: Obs) -> None:
    lo, hi = _PLAUSIBLE[code]
    if not lo <= o.value <= hi:
        raise ImplausibleValue(f"{code} {o.day}: {o.value} is outside {lo}…{hi}")


def _pair(series: list[Obs], code: str) -> tuple[Obs, Obs] | None:
    """Latest observation and the one exactly a week earlier, or None."""
    if len(series) < 2:
        return None
    last, prev = series[-1], series[-2]
    _check(code, last)
    _check(code, prev)
    # A skipped week would turn "in the week" into a two-week change.
    return (last, prev) if (last.day - prev.day).days == 7 else None


def reserve_line(gross: list[Obs], gold: list[Obs], published_at: str) -> FeedLine | None:
    pair = _pair(gross, RESERVES)
    if not pair:
        return None
    last, prev = pair
    change = (last.value - prev.value) / 1000
    if round(abs(change), 1) == 0:
        tr_move, en_move = "değişmedi", "were unchanged"
    else:
        tr_move = f"{_num_tr(change, 1)} milyar dolar {'arttı' if change > 0 else 'azaldı'}"
        en_move = f"{'rose' if change > 0 else 'fell'} ${_num_en(change, 1)}bn"
    level = last.value / 1000
    title = (f"TCMB brüt rezervleri {_day_tr(last.day)} haftasında {tr_move}: "
             f"{_num_tr(level, 1)} milyar dolar")
    title_en = (f"CBRT gross reserves {en_move} in the week to {_day_en(last.day)}: "
                f"${_num_en(level, 1)}bn")
    g = _pair(gold, GOLD)
    if g and g[0].day == last.day:
        title += f" (altın {_num_tr(g[0].value / 1000, 1)})"
        title_en += f" (gold {_num_en(g[0].value / 1000, 1)})"
    return FeedLine(SOURCE, f"{RESERVES}:{last.day}", published_at, True, "TCMB",
                    title, RESERVES_URL, title_en=title_en)


def _flow_line(series: list[Obs], code: str, noun_tr: str, noun_en: str,
               published_at: str) -> FeedLine | None:
    if not series:
        return None
    last = series[-1]
    _check(code, last)
    v = last.value
    amount_tr, amount_en = _num_tr(v, 0), _num_en(v, 0)
    if amount_tr == "0":
        tr, en = f"{noun_tr} net işlemi sıfıra yakın", f"net {noun_en} trades were close to zero"
    else:
        tr = f"net {amount_tr} milyon dolarlık {noun_tr} {'aldı' if v > 0 else 'sattı'}"
        en = f"{'bought' if v > 0 else 'sold'} a net ${amount_en}m of {noun_en}"
    return FeedLine(SOURCE, f"{code}:{last.day}", published_at, True, "TCMB",
                    f"Yurt dışı yerleşikler {_day_tr(last.day)} haftasında {tr}",
                    FLOWS_URL,
                    title_en=f"Non-residents {en} in the week to {_day_en(last.day)}")


def lines_from_series(series: dict[str, list[Obs]], published_at: str) -> list[FeedLine]:
    """Every line the latest observations support. Observations oldest first."""
    out = [
        reserve_line(series.get(RESERVES, []), series.get(GOLD, []), published_at),
        _flow_line(series.get(EQUITY, []), EQUITY, "hisse senedi", "equities", published_at),
        _flow_line(series.get(BONDS, []), BONDS, "devlet iç borçlanma senedi",
                   "government bonds", published_at),
    ]
    return [line for line in out if line]


def expected_week(now: datetime) -> date:
    """The Friday whose figures TCMB should have released by `now`.

    Thursday 14:30 Istanbul releases the week that ended the Friday before.
    """
    local = now.astimezone(timezone(timedelta(hours=3)))
    since_thursday = (local.weekday() - 3) % 7
    thursday = local.date() - timedelta(days=since_thursday)
    if since_thursday == 0 and (local.hour, local.minute) < (14, 30):
        thursday -= timedelta(days=7)
    return thursday - timedelta(days=6)


def release_time(now: datetime) -> str:
    """The Thursday 14:30 release at or before `now`, in UTC ISO form."""
    friday = expected_week(now)
    thursday = friday + timedelta(days=6)
    return datetime(thursday.year, thursday.month, thursday.day, 11, 30,
                    tzinfo=timezone.utc).isoformat()
