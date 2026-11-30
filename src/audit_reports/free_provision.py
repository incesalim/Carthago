"""Free-provision (serbest karşılık) extractor — the discretionary "rainy-day"
reserve at the centre of the ALBRK Q1-2025 case.

A free provision is a cushion a bank sets aside from profit at management's own
discretion — *outside* the BRSA provisioning rules. Auditors qualify over it (see
[audit_opinion]); when a bank releases it, the release lands in profit. It is the
single most load-bearing "quality of earnings" number in Turkish bank accounts,
and we held it nowhere. This lane captures the STOCK per (bank, period, kind).

It is NOT in any statement we already extract. The figure lives only in the
"Other provisions" liability note (BRSA Note II.5.b, or a dedicated
"Muhtemel riskler için ayrılan serbest karşılık" sub-note), disclosed in one of
several prose/table forms — deposit vs participation banks, English convenience
translations vs Turkish originals.

The extraction hazard (the /franchise trap): free-provision *flows* are quoted
all over the report — "TL 7,000,000 … is reversed", "iptal edilen 11,000,000 TL".
Grabbing one of those instead of the stock is the obvious failure. Two defences:
  1. Anchor on the STOCK disclosure, which uniquely carries a parenthetical
     prior-period comparison — "(December 31, 2024: TL 7.300.000)" / "(31 Aralık
     2024: 15,000,000 TL)". A flow mention almost never does.
  2. Reject any candidate whose amount sits next to a reversal/allocation verb
     (reversed / cancelled / iptal / ilave … ayrılmıştır).
The parenthetical also hands us the prior figure for free — a built-in
longitudinal check (this report's prior == last report's current).

Deterministic, fitz-only. Stored in `bank_audit_free_provision`.
"""
from __future__ import annotations

import json
import re
import sqlite3
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from .units import UnitContext

# A monetary amount in thousand-TL: must carry a thousands group (so we never
# match a footnote marker, a year, or a one/two-digit stray). Accepts "." or ","
# as the separator (reports mix both, sometimes within one document).
_NUM = r"\d{1,3}(?:[.,]\d{3})+"
# From 2026Q2 the sector prints Milyon TL, so a stock under a thousand million
# carries no thousands group ("610 Milyon TL", AKTIF). A bare amount is accepted
# ONLY with an explicit million word right after it, never on its own.
_BARE_M = r"(?<![\d.,])\d{1,3}(?=\s*(?:milyon|million)\b)"
# The other-provisions NOTE row's label is unique, so its two cells may be bare
# (AKTIF prints "Muhtemel riskler ... serbest karşılıklar 610 610").
_CELL = r"(?<![\d.,])\d{1,3}(?:[.,]\d{3})*(?![\d.,]*\d)"

# Currency token — reports write the lira as "TL", "TRY" or (rarely) "TRL", and
# put "thousand" either before ("thousand TL 6.600.000") or after ("TRY 6,000,000
# thousand") the amount. `_CCY_AMT` captures the amount either way.
_CCY = r"(?:TL|TRY|TRL)"
_CCY_AMT = (r"(?:thousand\s+)?" + _CCY + r"\s*(" + _NUM + r"|" + _BARE_M + r")"
            r"(?:\s+(?:thousand|million))?")
# TR amount + unit word: "4,000,000 TL" / "300.000 bin TL" / "1,159 Milyon TL".
_AMT_TR = r"(" + _NUM + r"|" + _BARE_M + r")\s*(?:bin\s+|milyon\s+)?" + _CCY

# "free provision" / "serbest karşılık" — the subject. `serbest kar[sş]ıl` also
# folds the diacritic-dropped text layer some PDFs produce.
_SUBJ_EN = r"free\s+provision"
_SUBJ_TR = r"serbest\s+kar[şs][ıi]l[ıi]k"

# Prior-period parenthetical: "(December 31, 2024: TL 7.300.000)" /
# "(31 Aralık 2024: 15,000,000 TL)" / "(31 December 2024: TL 701,889)". The value
# may be an amount or a "none" word.
# The amount must sit CLOSE to the date inside the parenthetical (≤40 chars) —
# a clean "(December 31, 2024: TL 7.300.000)" pairs them tightly, whereas a
# number buried deep in prose parentheses is not reliably the prior stock. Better
# to return None than a wrong prior, so keep this tight.
_PRIOR = re.compile(
    r"\(\s*(?:31\s+(?:Aral[ıi]k|December)|December\s+31)[^)]{0,40}?"
    r"(?:" + _CCY + r"\s*)?(" + _NUM + r"|[Bb]ulunmamaktad[ıi]r|[Nn]one|[Yy]oktur)",
    re.I,
)

# Flow verbs — if one hugs the matched amount, that amount is a reversal or
# allocation (a P&L flow), not the stock. Checked in a tight window around the
# amount so a "cancelled" clause about a DIFFERENT number can't veto the stock.
_FLOW = re.compile(r"revers|cancel|iptal|ilave|is\s+reversed|expense|gider", re.I)

# The deferred-tax ASSET booked on the reserve is quoted beside it in the same
# sentence ("... with a deferred tax asset for this free provision amounting to
# TL 305,299", SKBNK) and in the deferred-tax note's own table row (EMLAK).
# Checked only BEFORE the amount: the true stock is routinely FOLLOWED by its DTA.
_DTA = re.compile(r"deferred\s+tax|ertelenmi[şs]\s+vergi", re.I)
# Which note a table row sits in: the nearer preceding heading decides.
_DTA_NOTE = re.compile(r"ertelenmi[şs]\s+vergi\s+varl|deferred\s+tax\s+asset", re.I)
_PROV_NOTE = re.compile(r"di[ğg]er\s+kar[şs][ıi]l[ıi]klar|other\s+provisions", re.I)


def _in_dta_note(text: str, start: int) -> bool:
    back = text[max(0, start - 600): start]
    dta = [m.end() for m in _DTA_NOTE.finditer(back)]
    prov = [m.end() for m in _PROV_NOTE.finditer(back)]
    return bool(dta) and (not prov or dta[-1] > prov[-1])

# Signals that the matched amount is the TOTAL free provision (a bank may report
# a total plus sub-components — "Free Provision for Possible Risks" etc.; the
# total is authoritative). "of total of TL X", "TL X … which consists of …",
# "… of which … provided" all mark X as the decomposed total. A match carrying
# one of these outranks a bare note sub-line, so BURGAN's 1,314,025 total beats
# its 38,000 "for Possible Risks" sub-line.
_TOTAL_SIGNAL = re.compile(
    r"of\s+total\s+of|total\s+free\s+provision|toplam.{0,25}serbest\s+kar"
    r"|which\s+consists\s+of|,?\s*of\s+which\b",
    re.I,
)

# Explicit "the bank holds none". `.` (no DOTALL) allows the "." thousands
# separator but stays on the logical line.
_NONE = re.compile(
    _SUBJ_TR + r".{0,60}?[Bb]ulunmamaktad[ıi]r"
    r"|" + _SUBJ_EN + r".{0,40}?(?::\s*)?[Nn]one\b",
    re.I,
)

# STOCK-amount patterns. Applied to full page text — the connectors use `.`
# (newline-bounded, NOT `[^.\n]`) so a "300.000" is never cut at its separator.
# Each captures the amount in group 1.
_STOCK_PATTERNS = [
    # The "Other provisions" NOTE table row (participation banks) — the most
    # authoritative form. Unique label, so very low false-positive risk. Two
    # columns: current, prior. "Free provisions allocated for possible losses(*)
    # 1.620.000 1.850.000" / TR "Serbest karşılıklar … 300.000 7.300.000".
    re.compile(r"(?:Free\s+provisions?\s+allocated\s+for\s+possible\s+losses"
               r"|Muhtemel\s+riskler\s+için\s+ayr[ıi]lan\s+" + _SUBJ_TR + r"lar?)"
               r"\S*(?:\s*\(\*+\))?\s+(" + _CELL + r")\s+(" + _CELL + r")", re.I),
    # EN — "free provision … amount(s/ing) to/of (thousand) TL 300.000"
    re.compile(_SUBJ_EN + r".{0,80}?amount(?:ing|s)?\s+(?:to|of)\s+" + _CCY_AMT, re.I),
    # EN — "free provision at an amount of thousand TL 6.600.000"
    re.compile(_SUBJ_EN + r"\s+at\s+an\s+amount\s+of\s+" + _CCY_AMT, re.I),
    # EN — "(includes) a free provision of (total of) TL 1.650.000"
    re.compile(_SUBJ_EN + r"\s+of\s+(?:a\s+)?(?:total\s+of\s+)?" + _CCY_AMT, re.I),
    # EN — amount BEFORE subject: "amounting to TL 546,889 (…) for free provision"
    re.compile(r"amount(?:ing|s)?\s+(?:to|of)\s+" + _CCY_AMT + r".{0,80}?for\s+" + _SUBJ_EN, re.I),
    # TR — "serbest karşılık tutarı 4,000,000 TL"
    re.compile(_SUBJ_TR + r"\s+tutar[ıi]\s+" + _AMT_TR, re.I),
    # TR — "9.000.000 TL tutarında(ki) … serbest karşılık"
    re.compile(_AMT_TR + r"\s+tutar[ıi]nda(?:ki)?.{0,60}?" + _SUBJ_TR, re.I),
    # TR — "serbest karşılık … 9.000.000 TL … yer almaktadır"
    re.compile(_SUBJ_TR + r".{0,60}?" + _AMT_TR + r".{0,40}?yer\s+almaktad[ıi]r", re.I),
]


def _parse_amt(s: str) -> int | None:
    if not s:
        return None
    cleaned = s.replace(".", "").replace(",", "")
    return int(cleaned) if cleaned.isdigit() else None


def _parse_prior(tok: str) -> int | None:
    """Prior-parenthetical token → amount (0 for a 'none' word)."""
    if re.fullmatch(r"[Bb]ulunmamaktad[ıi]r|[Nn]one|[Yy]oktur", tok):
        return 0
    return _parse_amt(tok)


@dataclass
class FreeProvision:
    free_provision: int | None = None        # current-period stock; 0 = explicit none
    free_provision_prior: int | None = None  # prior period (Dec 31), from the parenthetical
    disclosed: bool = False                   # did the bank disclose a free provision at all?
    source_page: int | None = None
    snippet: str = ""                         # matched context, for audit/debug
    # True when the amounts are ALREADY canonical `bin` and must not be scaled
    # again by the filing's unit. Only a hand-transcribed override sets it: an
    # override carries its OWN declared unit, which is not necessarily the
    # filing's. Without this the loader multiplied a manual value by the
    # filing's factor — harmless while every filing was Bin TL, and a silent
    # 1000x from 2026Q2 on.
    unit_normalised: bool = False

    def is_empty(self) -> bool:
        return not self.disclosed


def classify_free_provision(pages: list[str]) -> FreeProvision:
    """Given the report's pages (as text), find the free-provision STOCK.

    Pure over already-extracted text so it is unit-testable without fitz. Pages
    are 0-indexed; the auditor's report (pages 0-~4) tends to state flows, so a
    balance-sheet note page ranks above an auditor-page match for the same signal.

    Ranking (higher wins): note page (+2) · amount found (+2) · prior
    parenthetical present (+2). An explicit "none" outranks nothing found."""
    res = FreeProvision()
    best_rank = -1

    for i, text in enumerate(pages):
        low = text.lower()
        # Pre-filter only — the patterns do the real work. Check "free" (not
        # "free provision"): the reader can split the phrase as "free\nprovision"
        # across a line box, and \s+ in the patterns spans that newline.
        if "serbest" not in low and "free" not in low:
            continue
        page_rank = 2 if i >= 5 else 0

        # Every stock-amount candidate on the page.
        for pat in _STOCK_PATTERNS:
            for m in pat.finditer(text):
                amt = _parse_amt(m.group(1))
                if amt is None:
                    continue
                # Flow veto: a reversal/allocation verb near the amount marks it a
                # P&L flow, not the stock. Two reaches: BEFORE the amount (catches
                # "free provision EXPENSE … amounting to TL X") and just after the
                # WHOLE match (catches TR "X TL … serbest karşılık … iptal
                # edilmiştir", where the amount leads and the verb trails the
                # subject). The +35 stays short of a "… of which Y was cancelled"
                # sub-clause about a DIFFERENT number, so a real stock survives.
                if _FLOW.search(text[max(0, m.start(1) - 55): m.end() + 35]):
                    continue
                if _DTA.search(text[max(0, m.start(1) - 60): m.start(1)]):
                    continue
                if m.re.groups >= 2 and _in_dta_note(text, m.start()):
                    continue
                # The note table row carries the prior in its second column —
                # authoritative, unlike the parenthetical grab (which on a
                # table-row page can latch a different provision's prior).
                tbl_prior = (_parse_amt(m.group(2))
                             if m.re.groups >= 2 and m.group(2) else None)
                prior = _PRIOR.search(text[m.start(): m.start() + 400])
                # A stated TOTAL is authoritative — it outranks a bare note
                # sub-line even one carrying a prior parenthetical. But only when
                # no reversal verb sits in a wider window: "out of the total free
                # provision of TL 7,300,000 … reversed" is the PRE-reversal total,
                # not the current stock (the ALBRK trap), so it must not be boosted.
                is_total = (bool(_TOTAL_SIGNAL.search(text[max(0, m.start() - 20): m.end() + 45]))
                            and not _FLOW.search(text[max(0, m.start(1) - 90): m.start(1)]))
                rank = page_rank + 2 + (2 if prior else 0) + (5 if is_total else 0)
                if rank > best_rank:
                    best_rank = rank
                    res.disclosed = True
                    res.free_provision = amt
                    res.free_provision_prior = (
                        tbl_prior if tbl_prior is not None
                        else _parse_prior(prior.group(1)) if prior else None)
                    res.source_page = i
                    res.snippet = re.sub(r"\s+", " ", text[m.start(): m.start() + 140]).strip()

        # Explicit "none" — beats "nothing found", loses to any real amount.
        if best_rank < page_rank and _NONE.search(text):
            best_rank = page_rank
            res.disclosed = True
            res.free_provision = 0
            res.source_page = i
            nm = _NONE.search(text)
            res.snippet = re.sub(r"\s+", " ", text[nm.start(): nm.start() + 120]).strip()

    return res


# Hand-transcribed values for partitions the deterministic classifier can't read
# (the cancellation-heavy Turkish disclosure tail — VAKBN/ZIRAATK/DENIZ/… — where
# the current stock is stated only in prose intertwined with reversal figures).
# Same principle as data/manual_statements.json for image-only statements. Keyed
# BANK → PERIOD → KIND → {free_provision, free_provision_prior, source}.
_OVERRIDE_PATH = Path(__file__).resolve().parents[2] / "data" / "free_provision_overrides.json"


@lru_cache(maxsize=1)
def _overrides() -> dict:
    try:
        return json.loads(_OVERRIDE_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _override_for(bank: str, period: str, kind: str) -> FreeProvision | None:
    """A hand-transcribed stock, normalised to canonical `bin` here.

    The entry carries its OWN unit — the human read it off a page, and from
    2026Q2 that page prints Milyon TL. An absent "unit" resolves to `bin`
    through `resolve_manual_unit`, which is what every pre-switch entry in the
    file means (its header says thousand TL) and which RAISES for a period past
    2026Q1 rather than assume. Normalising here, and marking the result, is what
    stops `upsert_free_provision` scaling a manual figure a second time by the
    filing's factor.
    """
    o = _overrides().get(bank.upper(), {}).get(period.upper(), {}).get(kind.lower())
    if o is None:
        return None
    ctx = UnitContext.manual(period, o.get("unit"))

    def _canon(v):
        return None if v is None else v * ctx.factor

    return FreeProvision(
        free_provision=_canon(o.get("free_provision")),
        free_provision_prior=_canon(o.get("free_provision_prior")),
        disclosed=True, source_page=-1, unit_normalised=True,
        snippet="MANUAL: " + o.get("source", ""),
    )


def extract_free_provision_from_pdf(pdf_path: str = "") -> FreeProvision:
    """Read every page and classify the free-provision stock. fitz-only.

    A hand-transcribed override (data/free_provision_overrides.json) wins outright
    for the partitions the classifier can't parse — the filename carries the
    (bank, period, kind) key."""
    m = re.search(r"([A-Za-z]+)_(\d{4}Q\d)_(consolidated|unconsolidated)",
                  Path(pdf_path).name, re.I)
    if m:
        ov = _override_for(m.group(1), m.group(2), m.group(3))
        if ov is not None:
            return ov

    from .extractor import _fitz_page_count, _fitz_page_text, _HAS_FITZ

    if not (pdf_path and _HAS_FITZ):
        return FreeProvision()
    n = _fitz_page_count(pdf_path) or 0
    pages = [_fitz_page_text(pdf_path, i) for i in range(n)]
    return classify_free_provision(pages)


def upsert_free_provision(
    conn: sqlite3.Connection,
    bank_ticker: str,
    period: str,
    kind: str,
    fp: FreeProvision,
    *,
    unit: UnitContext,
    commit: bool = True,
) -> int | None:
    """Store one bank's free-provision row. Skip-if-empty (no disclosure found),
    so a failed re-extract can't wipe a captured value — same rule as profile.

    `unit` is the FILING's context. A hand-transcribed override has already been
    converted from its own declared unit to canonical `bin` by `_override_for`,
    so applying the filing's factor to it as well would multiply it twice.
    """
    if fp is None or fp.is_empty():
        return None
    if fp.unit_normalised:
        unit = UnitContext.canonical()
    conn.execute(
        "INSERT OR REPLACE INTO bank_audit_free_provision "
        "(bank_ticker, period, kind, free_provision, free_provision_prior, "
        " source_page, source_text) VALUES (?, ?, ?, ?, ?, ?, ?)",
        unit.scale_rows(
            "bank_audit_free_provision",
            ["bank_ticker", "period", "kind", "free_provision",
             "free_provision_prior", "source_page", "source_text"],
            [(bank_ticker, period, kind, fp.free_provision, fp.free_provision_prior,
              fp.source_page, (fp.snippet or "")[:300])])[0],
    )
    if commit:
        conn.commit()
    return 1


if __name__ == "__main__":
    import sys
    from pathlib import Path

    sys.stdout.reconfigure(encoding="utf-8")
    path = sys.argv[1] if len(sys.argv) > 1 else ""
    r = extract_free_provision_from_pdf(path)
    print(f"{Path(path).name}: stock={r.free_provision} prior={r.free_provision_prior} "
          f"disclosed={r.disclosed} p{r.source_page}")
    print("  snippet:", r.snippet)
