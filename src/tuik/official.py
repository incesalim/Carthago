"""The macro series TÜİK publishes itself, read from its keyed SDMX service.

They used to come from EVDS, which only republishes them: in December 2026 it
withdrew 17 of these codes, and it still holds an older vintage of industrial
production for 12 months of 2021 and 2022. TÜİK is now the source and EVDS the
second witness: it is read beside TÜİK, fills a month TÜİK did not answer for,
and never overrules it.

The codes stay EVDS's (`TP.*`): the pages, chart specs and API name them, and a
rename would rewrite every stored row for the same numbers.
"""
from __future__ import annotations

import math
import re
from statistics import median
from typing import NamedTuple

START = "2018-01"

# Dimensions whose code changes with a rebase or a new publication period. They
# are read, never matched, so a new code does not empty the series.
BASE, EDITION = "BASE_PER", "YAYIM_DONEMI"

Series = dict[str, float]  # "2026-11-01" → value


class Read(NamedTuple):
    """One call: a dataflow, the dimensions its series share, and what tells
    each of our codes apart. `key` narrows a dataflow too large to read whole."""

    flow: str
    shared: dict[str, str]
    codes: dict[str, dict[str, str]]
    key: str = ""


_CPI = {"FREQ": "M", "DEGISIM": "1", "INDICATOR": "F_TFE"}
_PPI = ["B06", "C10", "C12", "C13", "C19", "C20", "C22", "C23", "C24", "C25", "C27", "C32", "D35"]
_UNIT_VALUE = {"FREQ": "M", "ENDEKS_DEGISIM": "1", "SITC_REV4_205": "_Z",
               "DTE_SEKTOR_KODLARI": "T"}

READS = [
    Read("DF_TUFE_SDMX_TT01", _CPI | {"OZEL_KAPSAM_TUFE": "_Z"},
         {"TP.TUKFIY2025.GENEL": {"SINIFLAMA_DUZEYI": "TUFE", "COICOP_2018": "0"}}
         | {f"TP.TUKFIY2025.{g:02d}": {"SINIFLAMA_DUZEYI": "2", "COICOP_2018": f"{g:02d}"}
            for g in range(1, 14)}),
    Read("DF_TUFE_SDMX_TT06", _CPI,
         {f"TP.FE25.OKTG0{i + 1}": {"OZEL_KAPSAM_TUFE": f"OKTG_1_{i}"} for i in range(1, 5)}),
    Read("DF_YIUFE_EDO_V1", {"FREQ": "M", "DEGISIM": "1", "INDICATOR": "F_YIUFE"},
         {"TP.YURTICIUFE.BE36": {"URUN_UFE_NACE_CPA": "B-E36", "FAAL_GRUP": "_T"}}
         | {f"TP.YURTICIUFE.{c}": {"URUN_UFE_NACE_CPA": c, "FAAL_GRUP": "4"} for c in _PPI},
         key="TR.F_YIUFE.1.2003.M._Z._Z._Z." + "+".join(["B-E36", *_PPI]) + "._Z.4+_T"),
    Read("DF_ISGUCU_AYLIK_TEMEL_ISGUCU_C",
         {"FREQ": "M", "TEMEL_YAS": "Y_GE15", "SEASONAL_ADJUST": "S", "SEX": "_T"},
         {f"TP.MEA.TOPLAM.TIG0{i}": {"ISGUCU_GOSTERGE": str(i)} for i in (3, 6, 8)}),
    Read("DF_SANAYI_URETIM_ENDEKS_ANA_C",
         {"FREQ": "M", "SEASONAL_ADJUST": "Y", "DEGISIM_TUR": "1"},
         {"TP.TSANAYMT2021.BCD": {"ACTIVITY_NACE_REV2": "B-C-D", "FAAL_GRUP": "1"}}),
    Read("DF_IHRACAT_BIRIM_DEGER_V1", _UNIT_VALUE,
         {"TP.DT.IH.FIY.D01.2010": {"DISTIC_END_ALTGOSTERGE": "1", "DISTICARET_TUR": "1"}}),
    Read("DF_ITHALAT_BIRIM_DEGER_ENDEKSI_V1", _UNIT_VALUE,
         {"TP.DT.IT.FIY.D01.2010": {"DISTIC_END_ALTGOSTERGE": "3", "DISTICARET_TUR": "2"}}),
]
CODES = frozenset(c for r in READS for c in r.codes)

# How many points each main group added to the CPI's monthly and annual change.
# TÜİK computes them; EVDS has none. DEGISIM: 24 monthly, 25 annual.
CONTRIBUTIONS = Read("DF_TUFE_SDMX_TT03", {"FREQ": "M", "INDICATOR": "F_TFE"}, {
    f"TUIK.CONTRIB.CPI_{span}_{g:02d}": {
        "DEGISIM": change, "SINIFLAMA_DUZEYI": "2" if g else "TUFE", "COICOP_2018": f"{g:02d}" if g else "0"}
    for span, change in (("M", "24"), ("Y", "25")) for g in range(14)
})
# Each group is rounded to 2 decimals in some months (August 2026 was), so 13 of
# them can miss the published total by 13 × 0.005, and that total is rounded too.
CONTRIBUTION_GAP = 0.075

_MONTH = re.compile(r"\d{4}-(0[1-9]|1[0-2])")


def pick(rows: list[dict[str, str]], match: dict[str, str]) -> Series:
    """The one monthly series that matches. Raises when none or several do."""
    hits = [r for r in rows if all(r.get(d) == v for d, v in match.items())]
    if not hits:
        raise LookupError("not in TÜİK's answer")
    editions = {r[EDITION] for r in hits if r.get(EDITION)}
    if len(editions) > 1:
        newest = max(editions)
        hits = [r for r in hits if r[EDITION] == newest]
    if len({r.get(BASE) for r in hits}) > 1:
        raise LookupError("two base years in TÜİK's answer")
    out: Series = {}
    for r in hits:
        period = r["TIME_PERIOD"]
        if not _MONTH.fullmatch(period):
            raise LookupError(f"not monthly: {period}")
        day = f"{period}-01"
        if day in out:
            raise LookupError("several series match")
        if r["OBS_VALUE"].strip():  # an empty cell is a month not published, not a zero
            out[day] = float(r["OBS_VALUE"])
    if not out:
        raise LookupError("no value in TÜİK's answer")
    return out


def read(rows: list[dict[str, str]], spec: Read) -> tuple[dict[str, Series], dict[str, str]]:
    """({code: series}, {code: why it could not be read})"""
    got: dict[str, Series] = {}
    bad: dict[str, str] = {}
    for code, own in spec.codes.items():
        try:
            got[code] = pick(rows, spec.shared | own)
        except LookupError as e:
            bad[code] = str(e)
    return got, bad


def same(a: float | None, b: float | None) -> bool:
    """Equal as published. EVDS and TÜİK print some values to a different
    number of digits; writing that difference would bill for nothing."""
    if a is None or b is None:
        return a is b
    return math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-12)


def tidy(v: float) -> float:
    """8.8 for TÜİK's 8.799999999999999. A value that really has the digits
    (the PPI levels do) is returned as it came."""
    short = round(v, 10)
    return short if math.isclose(v, short, rel_tol=1e-14, abs_tol=0) else v


def same_scale(a: Series, b: Series) -> bool | None:
    """Whether two series are one index, over their last 24 shared months. None
    when too few are shared. Revisions stay well inside 5%; a rebase does not."""
    shared = [m for m in sorted(set(a) & set(b)) if b[m]][-24:]
    if len(shared) < 3:
        return None
    return abs(median(a[m] / b[m] for m in shared) - 1) <= 0.05


class Choice(NamedTuple):
    values: Series           # what may be written
    problems: list[str]      # turns the run red
    notes: list[str]         # goes to the log


def choose(tuik: Series | None, why: str, evds: Series | None, stored: Series) -> Choice:
    """TÜİK's values, unless what we hold and EVDS both say they are not this series."""
    evds = evds or {}
    held = max(stored, default="")
    if not tuik:
        problem = [f"TÜİK: {why}"]
        if same_scale(evds, stored) is False:
            return Choice({}, [*problem, "EVDS is on another scale; stored rows kept"], [])
        # Only months we do not hold: EVDS's older vintages must not undo TÜİK's.
        fill = {m: v for m, v in evds.items() if m > held}
        return Choice(fill, problem, [f"{len(fill)} new months from EVDS"])

    agrees = same_scale(tuik, evds)
    if same_scale(tuik, stored) is False:
        if agrees is not True:
            return Choice({}, ["TÜİK's values are on another scale than the stored ones "
                               "and EVDS does not confirm them; stored rows kept"], [])
        if min(tuik) > min(stored):
            return Choice({}, [f"rebased, but only from {min(tuik)[:7]}; writing it would mix "
                               "two bases, stored rows kept"], [])

    values, problems, notes = dict(tuik), [], []
    if agrees is False:
        notes.append("EVDS answers with another series under this code")
    elif evds:
        off = [abs(tuik[m] / evds[m] - 1) for m in set(tuik) & set(evds)
               if evds[m] and not same(tuik[m], evds[m])]
        if off:
            notes.append(f"{len(off)} months differ from EVDS, by up to {max(off):.2%}")
        late = [m for m in evds if m > max(tuik)]
        values |= {m: evds[m] for m in late}
        if len(late) > 1:
            problems.append(f"TÜİK's answer stops at {max(tuik)[:7]}, EVDS has {len(late)} more months")
    return Choice(values, problems, notes)


def contributions(rows: list[dict[str, str]]) -> tuple[dict[str, Series], list[str]]:
    """Group contributions for the months whose 13 groups add up to TÜİK's own
    total. The total itself is only the check: it equals the CPI's change."""
    got, bad = read(rows, CONTRIBUTIONS)
    problems = [f"{code}: {why}" for code, why in bad.items()]
    if problems:
        return {}, problems
    out: dict[str, Series] = {}
    for span in ("M", "Y"):
        total = got[f"TUIK.CONTRIB.CPI_{span}_00"]
        groups = {c: s for c, s in got.items()
                  if c.startswith(f"TUIK.CONTRIB.CPI_{span}_") and not c.endswith("_00")}
        for month, whole in sorted(total.items()):
            parts = [s.get(month) for s in groups.values()]
            if None in parts:
                problems.append(f"CPI contributions {span} {month[:7]}: {parts.count(None)} groups missing")
            elif abs(sum(parts) - whole) > CONTRIBUTION_GAP:
                problems.append(f"CPI contributions {span} {month[:7]}: groups add up to "
                                f"{sum(parts):.2f}, TÜİK's total is {whole:.2f}")
            else:
                for code, s in groups.items():
                    out.setdefault(code, {})[month] = s[month]
    return out, problems
