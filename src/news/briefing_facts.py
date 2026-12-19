"""The regulation briefing's hand-verified fact checklist, importable.

Extracted from scripts/check_briefing_facts.py (which keeps its CLI and imports
this) so the GENERATOR can gate on the same instrument the checker scores with.
Until 2026-08-16 the checklist ran only after the store, alert-only — so the
2026-08-16 briefing shipped at 69% while the alert said so on Telegram. The
history of that afternoon's diagnosis is in docs/regulation_followups.md (E).

Two verdict-shaping details learned from real briefings:

- A fact is matched on its NUMBER plus context keywords, never phrasing — the
  LLM words bullets freely and this must not become a style test.
- CONTRADICTED is judged PER BULLET: "reduced from 2% to 1%" is correct
  reporting and necessarily carries both numbers; a SEPARATE bullet asserting a
  bare superseded value is the defect. (That separate bullet is exactly what
  `stale_bare_indexes` finds, so the generator can strip it deterministically.)
"""

from __future__ import annotations

import re

# Repo-auction status, worded the ways TCMB and the model actually put it.
# "repo auction rate" is the policy rate, not the auctions' status.
_REPO_AUCTION_RX = r"repo auctions\b|repo auction\b(?!\s+(?:interest\s+)?rate)"
_REPO_SUSPENDED_RX = (r"suspend|halted|paused|not (?:be )?(?:conduct|held)|"
                      r"no longer (?:be )?(?:conduct|held)|ceased")
_REPO_ACTIVE_RX = (r"resum|\bactive\b|reinstat|restart|"
                   r"(?:are|is) (?:being |again )?(?:conducted|held)")

# Each fact: (id, section it belongs to, the number that must appear, keywords
# that must co-occur, the source that published it, and — where the rule was
# revised — the superseded value, so a STALE answer is distinguishable from a
# missing one. `hint` is the rule's identity in words, used when asking the
# model to repair an omission: it names the rule and WHERE it is published but
# NEVER the value, so the checklist keeps measuring extraction, not echo.
#
# ⚠️ Keyword regexes are matched against model prose — write them for the ways
# the rule is actually worded. `\bSME\b` missed "SMEs" (plural) and scored a
# correct 4.5% bullet MISSING; a bare `FX` keyword matched an RR bullet's
# "up to 1 month" and scored a correct briefing CONTRADICTED. Tie the keyword
# to the rule's full identity, and test against real bullets.
FACTS: list[dict] = [
    # --- 2026-05-23 loan growth limits (the table that was missing entirely) ---
    dict(id="loan_general", section="Loan Growth Caps", value="3",
         keywords=[r"general[- ]purpose|general purpose"], stale="4",
         source="tcmb:DUY2026-21 (2026-05-23)",
         hint="the 8-week growth cap for general-purpose consumer loans "
              "(tcmb:DUY2026-21, 2026-05-23, limits table)"),
    dict(id="loan_vehicle", section="Loan Growth Caps", value="3",
         keywords=[r"vehicle|auto"], stale="4",
         source="tcmb:DUY2026-21 (2026-05-23)",
         hint="the 8-week growth cap for vehicle loans "
              "(tcmb:DUY2026-21, 2026-05-23, limits table)"),
    dict(id="loan_overdraft", section="Loan Growth Caps", value="1",
         keywords=[r"overdraft"], stale="2",
         source="tcmb:DUY2026-21 (2026-05-23)",
         hint="the 8-week growth cap for consumer overdraft account limits "
              "(tcmb:DUY2026-21, 2026-05-23 — the latest revision)"),
    dict(id="loan_sme", section="Loan Growth Caps", value="4.5",
         keywords=[r"\bSMEs?\b"], stale="5",
         source="tcmb:DUY2026-21 (2026-05-23)",
         hint="the 8-week growth cap for TL loans to SMEs "
              "(tcmb:DUY2026-21, 2026-05-23, limits table)"),
    dict(id="loan_nonsme", section="Loan Growth Caps", value="2",
         keywords=[r"non-?SME"], stale="3",
         source="tcmb:DUY2026-21 (2026-05-23)",
         hint="the 8-week growth cap for TL loans to non-SME enterprises "
              "(tcmb:DUY2026-21, 2026-05-23, limits table)"),
    # --- 2026-01-31 FX loan cap. The keyword must bind FX to LOANS: a bare
    # `FX` matched "foreign currency deposits … up to 1 month" in an RR bullet
    # and read its "1" as a superseded FX-loan cap (false CONTRADICTED,
    # 2026-08-16). Same shape as briefing_validate's loan:fx subject. ---
    dict(id="loan_fx", section="Loan Growth Caps", value="0.5",
         keywords=[r"(?:foreign[- ]currency|\bFX\b|\bFC\b)[^.;]{0,40}?loans?"],
         stale="1",
         source="tcmb:DUY2026-06 (2026-01-31)",
         hint="the 8-week growth cap for foreign-currency loans "
              "(tcmb:DUY2026-06, 2026-01-31)"),
    # --- 2026-07-01 FX reserve requirements (post-fix release, table present) ---
    # ⚠️ These MUST exclude precious metal. The 2026-07-01 release revised only
    # "foreign currency deposits/participation funds"; precious metal accounts
    # stay at 30%/26% from 2025-12-02 and are CORRECT at those values. Without
    # not_keywords, a correct precious-metal bullet ("30% for demand … 26% for
    # longer") matched on the bare maturity words and was scored a stale FX
    # ratio — the same liability-blindness that made three versions of the gate
    # unusable, reproduced here in the hand-written list.
    # `all_keywords` = every pattern must match the SAME line, because an RR rule
    # is identified by liability AND maturity together. Matching maturity alone
    # read a correct "precious metal … 30% demand, 26% longer" bullet as a stale
    # FX ratio. Excluding any line mentioning precious metal then failed the
    # other way: the real bullets combine the two liabilities ("for foreign
    # currency deposits/participation funds and precious metal deposit accounts
    # … 32% … 28%"), so the exclusion discarded the FX evidence and the facts
    # read MISSING. Requiring both dimensions handles the combined bullet and
    # the precious-metal-only bullet correctly.
    dict(id="rr_fx_short", section="Regulations on RRs", value="32",
         all_keywords=[r"(?:foreign[- ]currency|FX)[^.;]{0,60}"
                       r"(?:deposits|participation funds)",
                       r"demand|up to 1 month|up to one month"],
         stale="30", source="tcmb (2026-07-01)",
         hint="the reserve requirement ratio for FX deposits/participation "
              "funds at demand and up-to-1-month maturities (TCMB press "
              "release of 2026-07-01)"),
    dict(id="rr_fx_long", section="Regulations on RRs", value="28",
         all_keywords=[r"(?:foreign[- ]currency|FX)[^.;]{0,60}"
                       r"(?:deposits|participation funds)",
                       r"longer maturit"],
         stale="26", source="tcmb (2026-07-01)",
         hint="the reserve requirement ratio for FX deposits/participation "
              "funds at longer maturities (TCMB press release of 2026-07-01)"),
    dict(id="rr_addl_tl", section="Regulations on RRs", value="2.5",
         keywords=[r"additional|terminated|abolish"], stale=None,
         source="tcmb (2026-07-01) — the 2.5% additional TL RR was TERMINATED",
         hint="the fate of the additional Turkish lira reserve requirement on "
              "FX deposits/participation funds (TCMB press release of "
              "2026-07-01)"),
    # --- policy rates (prose releases; unaffected by the table bug — the control) ---
    dict(id="policy_rate", section="Monetary Policy Stance", value="37",
         keywords=[r"policy rate|one-week repo|week repo"], stale="38",
         source="tcmb:DUY2026-23 (2026-06-11)",
         hint="the current policy rate, i.e. the one-week repo auction rate "
              "(latest Press Release on Interest Rates)"),
    dict(id="on_lending", section="Monetary Policy Stance", value="40",
         keywords=[r"lending"], stale="41",
         source="tcmb:DUY2026-23 (2026-06-11)",
         hint="the overnight lending rate of the corridor "
              "(latest Press Release on Interest Rates)"),
    dict(id="on_borrowing", section="Monetary Policy Stance", value="35.5",
         keywords=[r"borrowing"], stale="36.5",
         source="tcmb:DUY2026-23 (2026-06-11)",
         hint="the overnight borrowing rate of the corridor "
              "(latest Press Release on Interest Rates)"),
    # --- 2026-03-01 repo auction suspension (a fact with no number). The
    # keyword accepts the ways a suspension is actually worded — "suspend"
    # alone would score a correct "auctions remain halted" bullet MISSING. ---
    # all_keywords: the status word must sit on a line that names the repo
    # AUCTIONS. Keyword-only, "the easing cycle was paused" scored this PASS on
    # 2026-12-19 while another bullet said the auctions had resumed.
    # stale_all_keywords: a line asserting the OPPOSITE status (and not the
    # current one) is a superseded claim, stripped like a stale number.
    dict(id="repo_suspended", section="Monetary Policy Stance", value=None,
         all_keywords=[_REPO_AUCTION_RX, _REPO_SUSPENDED_RX],
         stale_all_keywords=[_REPO_AUCTION_RX, _REPO_ACTIVE_RX],
         stale=None,
         source="tcmb:DUY2026-11 (2026-03-01) — one-week repo auctions suspended",
         hint="the CURRENT status of one-week repo auctions (tcmb:DUY2026-11, "
              "2026-03-01, and any later release that changes it)"),
]


# The sections a healthy briefing MUST produce: the ones whose rules the
# checklist asserts, which are re-announced often enough that the feed always
# carries a source for them. UNSOURCED_CATEGORIES (CARs, Credit Cards) are
# skipped upstream.
#
# "Regulations for TL Deposit Share" and "Other Regulatory Actions" are
# OPTIONAL since 2026-12-13. Both used to be mandatory, and that is what kept a
# wrong TL-share section on the page for eleven weeks: the model returned it
# empty every week from 2026-09-27 (its last TL-share release is from 2025),
# the empty-draft fallback re-published four figure-less bullets that cited an
# FX reserve-requirement release, and when that release aged out of the feed
# window the citation gate failed the whole briefing every week from
# 2026-11-01. An empty optional section is now simply left out.
EXPECTED_SECTIONS = [
    "Monetary Policy Stance",
    "Loan Growth Caps",
    "Regulations on RRs",
]
OPTIONAL_SECTIONS = [
    "Regulations for TL Deposit Share",
    "Other Regulatory Actions",
]


# --- refreshing the checklist from the feed ------------------------------------
#
# FACTS above is the hand-verified state of 2026-08-16, and until 2026-12-13
# nothing ever updated it. TCMB kept moving: SME cap 4.5% → 5% (2026-10-01),
# policy rate 37% → 36% (2026-10-22), four loan caps raised (2026-11-11), repo
# auctions resumed (2026-08-23) and suspended again (2026-11-26). Against the
# frozen list a CORRECT briefing scored 46%, the gate rejected it, and worse,
# the generator's repair machinery worked against the truth: the 2026-11-01 run
# STRIPPED the correct "5% for SME loans" bullet as "superseded" (5 was the
# frozen stale value) and its pointed retry pulled 4.5% back in.
#
# So the facts that TCMB revises by press release are re-derived on every run
# from the same feed the model reads. The parsing is deliberately narrow — two
# fixed TCMB phrasings for the corridor, the "Former Ratio | New Ratio" table
# and three prose shapes for the loan caps, suspend/resume for repo auctions —
# and anything it cannot read keeps the hand value. It stays an independent
# measurement: the value comes from the instrument's own text, never from the
# model, and the retry hint still never names it.

_N = r"(\d+(?:\.\d+)?)"
_POLICY_RE = re.compile(
    r"policy rate \(the one-week repo auction rate\)\s+(?:from\s+" + _N
    + r"\s*(?:percent|%)\s+to|at)\s+" + _N + r"\s*(?:percent|%)", re.I)
_ON_MOVE_RE = re.compile(
    r"overnight (lending|borrowing) rate\s+from\s+" + _N
    + r"\s*(?:percent|%)\s+to\s+" + _N + r"\s*(?:percent|%)", re.I)
_ON_HOLD_RE = re.compile(
    r"overnight lending rate and the overnight borrowing rate at\s+" + _N
    + r"\s*(?:percent|%)\s+and\s+" + _N + r"\s*(?:percent|%)", re.I)

# Narrowest first: "non-SME" contains "SME".
_CAP_LABELS: list[tuple[str, re.Pattern]] = [
    ("loan_nonsme", re.compile(r"non-?SME", re.I)),
    ("loan_sme", re.compile(r"\bSMEs?\b", re.I)),
    ("loan_general", re.compile(r"general[- ]purpose", re.I)),
    ("loan_vehicle", re.compile(r"\bvehicle\b", re.I)),
    ("loan_overdraft", re.compile(r"overdraft", re.I)),
    ("loan_fx", re.compile(r"(?:foreign[- ]currency|\bFX\b|\bFC\b)\s+loans?", re.I)),
]
_TABLE_ROW_RE = re.compile(
    r"^\|\s*([^|]+?)\s*\|\s*%?" + _N + r"\s*%\s*\|\s*%?" + _N + r"\s*%\s*\|", re.M)
_FROM_TO_RE = re.compile(r"from\s+" + _N + r"\s*%\s+to\s+" + _N + r"\s*%", re.I)
_TO_FROM_RE = re.compile(r"to\s+" + _N + r"\s*%\s+from\s+" + _N + r"\s*%", re.I)
_INTRODUCED_RE = re.compile(r"limit of\s+" + _N + r"\s*%\s+has been introduced", re.I)

# Turkish, since 2026-12-19 (the feed is TCMB's Turkish site — the regulator's
# original text; the English page is a translation of it). Same instruments,
# TCMB's Turkish phrasings: comma decimals, apostrophe case suffixes, "yüzde N".
#   "…politika faizi olan bir hafta vadeli repo ihale faiz oranının yüzde 37’den yüzde 36’ya indirilmesine…"
#   "…oranının yüzde 36’da sabit tutulmasına…" (the 2025-03-20 interim meeting: "oranını")
#   "…borç verme faiz oranını yüzde 40’tan yüzde 39’a, … borçlanma faiz oranını ise yüzde 35,5’ten yüzde 34,5’e…"
_NT = r"(\d+(?:,\d+)?)"
_SFX = r"(?:['’]\w*)?"
_POLICY_TR_RE = re.compile(
    r"politika faizi olan bir hafta vadeli repo ihale faiz oranın(?:ın|ı)\s+yüzde\s+" + _NT + _SFX
    + r"(?:\s+yüzde\s+" + _NT + r")?", re.I)
_ON_TR_RE = re.compile(
    r"(borç verme|borçlanma) faiz oranın(?:ı|ın)(?:\s+ise)?\s+yüzde\s+" + _NT + _SFX
    + r"(?:\s+yüzde\s+" + _NT + r")?", re.I)
# Narrowest first: "KOBİ dışı" contains "KOBİ". Matched on casefolded text.
_CAP_LABELS_TR: list[tuple[str, re.Pattern]] = [
    ("loan_nonsme", re.compile(r"kobi dışı")),
    ("loan_sme", re.compile(r"kobi")),
    ("loan_general", re.compile(r"ihtiyaç")),
    ("loan_vehicle", re.compile(r"taşıt")),
    ("loan_overdraft", re.compile(r"kredili mevduat")),
    ("loan_fx", re.compile(r"(?:yabancı para|\byp\b|döviz)\s+(?:ticari\s+)?kredi")),
]
_TABLE_ROW_TR_RE = re.compile(
    r"^\|\s*([^|]+?)\s*\|\s*%\s*" + _NT + r"\s*\|\s*%\s*" + _NT + r"\s*\|", re.M)
#   "KOBİ kredileri için yüzde 4,5 olan büyüme sınırı yüzde 5’e yükseltilmiştir."
_OLAN_TR_RE = re.compile(r"yüzde\s+" + _NT + r"\s+olan\s+(?:\w+\s+){0,2}?büyüme sınırı\s+yüzde\s+" + _NT)
#   "…büyüme sınırı yüzde 4,5’ten yüzde 5’e yükseltilmiştir."
_FROM_TO_TR_RE = re.compile(r"yüzde\s+" + _NT + r"['’]\w+\s+yüzde\s+" + _NT + r"['’]\w*\s+"
                            r"(?:yükseltil|düşürül|indiril|artırıl)")
#   "…limitlerine büyüme sınırı getirilerek … büyüme sınırı yüzde 2 olarak belirlenmiştir."
_INTRODUCED_TR_RE = re.compile(r"büyüme sınırı getiril[^.;\n]{0,80}?yüzde\s+" + _NT)


def _tr_fold(text: str) -> str:
    """Turkish lower-casing: str.lower() turns "İ" into "i̇" (i + dot), which no
    pattern written as "kobi" would match."""
    return text.replace("I", "ı").replace("İ", "i").lower()


def _tr_num(v: str | None) -> str | None:
    return None if v is None else v.replace(",", ".")


def _cap_label_tr(text: str) -> str | None:
    t = _tr_fold(text)
    hits = [fid for fid, rx in _CAP_LABELS_TR if rx.search(t)]
    if "loan_nonsme" in hits:
        hits = [h for h in hits if h != "loan_sme"]
    return hits[0] if len(hits) == 1 else None


def _observations_tr(it: dict) -> list[tuple[str, str | None, str, dict]]:
    """The Turkish half of `_observations`, for one release."""
    out: list[tuple[str, str | None, str, dict]] = []
    title = _tr_fold(it.get("title") or "")
    body = _tr_fold(it.get("body") or "")
    if re.search(r"faiz oranlarına ilişkin basın duyurusu", title):
        if m := _POLICY_TR_RE.search(body):
            prev, cur = (m.group(1), m.group(2)) if m.group(2) else (None, m.group(1))
            out.append(("policy_rate", _tr_num(prev), _tr_num(cur), it))
        for m in _ON_TR_RE.finditer(body):
            fid = "on_lending" if m.group(1) == "borç verme" else "on_borrowing"
            prev, cur = (m.group(2), m.group(3)) if m.group(3) else (None, m.group(2))
            out.append((fid, _tr_num(prev), _tr_num(cur), it))
    elif re.search(r"makro ?ihtiyati çerçeve", title) and "büyüme sınır" in body:
        for m in _TABLE_ROW_TR_RE.finditer(body):
            if fid := _cap_label_tr(m.group(1)):
                out.append((fid, _tr_num(m.group(2)), _tr_num(m.group(3)), it))
        for sent in re.split(r"(?<=[.;])\s+|\n+", body):
            if "|" in sent or "büyüme sınır" not in sent:
                continue
            # The label precedes the figures; a clause after them must not lend
            # its loan type ("…yüzde 1’e indirilirken Türk lirası ticari…").
            fid = _cap_label_tr(sent.split("yüzde", 1)[0])
            if not fid:
                continue
            if m := _OLAN_TR_RE.search(sent):
                out.append((fid, _tr_num(m.group(1)), _tr_num(m.group(2)), it))
            elif m := _FROM_TO_TR_RE.search(sent):
                out.append((fid, _tr_num(m.group(1)), _tr_num(m.group(2)), it))
            elif m := _INTRODUCED_TR_RE.search(sent):
                out.append((fid, None, _tr_num(m.group(1)), it))
    elif re.search(r"likidite yönetim", title) and re.search(r"(?:bir|1) hafta vadeli repo ihale", body):
        # Resumption first: "1 Mart 2026 tarihinde ara verilen … ihalelerine
        # tekrar başlanmasına" names both, and it is a resumption.
        if re.search(r"tekrar başla|yeniden başla", body):
            out.append(("repo_suspended", None, "active", it))
        elif re.search(r"ara veril", body):
            out.append(("repo_suspended", None, "suspended", it))
    return out




def _fmt(v: str) -> str:
    return f"{float(v):g}"


def _cap_label(text: str) -> str | None:
    hits = [fid for fid, rx in _CAP_LABELS if rx.search(text)]
    # "non-SME" also matches the SME pattern; the list order resolves that.
    if "loan_nonsme" in hits:
        hits = [h for h in hits if h != "loan_sme"]
    return hits[0] if len(hits) == 1 else None


def _observations(items: list[dict]) -> list[tuple[str, str | None, str, dict]]:
    """(fact_id, previous value or None, current value, item) in the order the
    instruments were published, oldest first."""
    out: list[tuple[str, str | None, str, dict]] = []
    for it in sorted(items, key=lambda x: x.get("date") or ""):
        title = it.get("title") or ""
        body = it.get("body") or ""
        # Turkish letters mark a Turkish title, except in the country's name,
        # which TCMB's English titles carry too ("…Republic of Türkiye…").
        if re.search(r"[çğıöşüİ]", re.sub(r"(?i)türkiye", "", title)):
            out.extend(_observations_tr(it))
        elif re.search(r"Press Release on Interest Rates", title, re.I):
            m = _POLICY_RE.search(body)
            if m:
                out.append(("policy_rate", m.group(1), m.group(2), it))
            for m in _ON_MOVE_RE.finditer(body):
                fid = "on_lending" if m.group(1).lower() == "lending" else "on_borrowing"
                out.append((fid, m.group(2), m.group(3), it))
            m = _ON_HOLD_RE.search(body)
            if m:
                out.append(("on_lending", None, m.group(1), it))
                out.append(("on_borrowing", None, m.group(2), it))
        elif re.search(r"Macroprudential Framework", title, re.I) \
                and re.search(r"growth limit", body, re.I):
            for m in _TABLE_ROW_RE.finditer(body):
                fid = _cap_label(m.group(1))
                if fid:
                    out.append((fid, m.group(2), m.group(3), it))
            for sent in re.split(r"(?<=[.;,])\s+|\n+", body):
                if "|" in sent or not re.search(r"growth limit", sent, re.I):
                    continue
                fid = _cap_label(sent)
                if not fid:
                    continue
                if m := _FROM_TO_RE.search(sent):
                    out.append((fid, m.group(1), m.group(2), it))
                elif m := _TO_FROM_RE.search(sent):
                    out.append((fid, m.group(2), m.group(1), it))
                elif m := _INTRODUCED_RE.search(sent):
                    out.append((fid, None, m.group(1), it))
        elif re.search(r"Liquidity Management", title, re.I) \
                and re.search(r"one-week repo auctions", body, re.I):
            # Resumption first: "resume the auctions that were suspended on
            # March 1" names both, and it is a resumption.
            if re.search(r"\bresum", body, re.I):
                out.append(("repo_suspended", None, "active", it))
            elif re.search(r"\bsuspend", body, re.I):
                out.append(("repo_suspended", None, "suspended", it))
    return out


def refresh_facts(items: list[dict], facts: list[dict] | None = None) -> list[str]:
    """Bring the checklist up to the newest instrument in `items` (the briefing
    feed: dicts with id/date/title/body). Mutates `facts` (default: FACTS) in
    place, so the generator's gates and the checker score against today's
    rules, and returns one line per fact that moved, for the run log."""
    facts = FACTS if facts is None else facts
    by_id = {f["id"]: f for f in facts}
    state: dict[str, dict] = {}
    for fid, prev, cur, it in _observations(items):
        if fid not in by_id:
            continue
        s = state.get(fid) or {"value": None, "stale": None}
        if fid == "repo_suspended":
            s = {"value": cur, "stale": None}
        else:
            cur_n = _fmt(cur)
            if prev is not None and _fmt(prev) != cur_n:
                s = {"value": cur_n, "stale": _fmt(prev)}
            elif s["value"] is not None and s["value"] != cur_n:
                s = {"value": cur_n, "stale": s["value"]}
            else:
                s = {"value": cur_n, "stale": s["stale"]}
        s["item"] = it
        state[fid] = s

    changed: list[str] = []
    for fid, s in state.items():
        f = by_id[fid]
        it = s["item"]
        src = f"{it['id']} ({it.get('date', '')})"
        if fid == "repo_suspended":
            active = s["value"] == "active"
            before = (f["source"], tuple(f.get("all_keywords") or ()))
            f["source"] = f"{src} — one-week repo auctions {'resumed' if active else 'suspended'}"
            cur_rx, old_rx = ((_REPO_ACTIVE_RX, _REPO_SUSPENDED_RX) if active
                              else (_REPO_SUSPENDED_RX, _REPO_ACTIVE_RX))
            f["all_keywords"] = [_REPO_AUCTION_RX, cur_rx]
            f["stale_all_keywords"] = [_REPO_AUCTION_RX, old_rx]
            f["hint"] = ("the CURRENT status of one-week repo auctions "
                         f"({it['id']}, {it.get('title', '')}, and any later "
                         "release that changes it)")
            if (f["source"], tuple(f.get("all_keywords") or ())) != before:
                changed.append(f"{fid}: {s['value']} per {src}")
            continue
        old = (f["value"], f["stale"])
        f["value"] = s["value"]
        if s["stale"] is not None:
            f["stale"] = s["stale"]
        if f["stale"] == f["value"]:
            f["stale"] = None
        f["source"] = src
        # Re-point the hint at the instrument that set the value — naming the
        # rule and where it lives, never the value. An id or date that happens
        # to contain the value would leak it, so fall back to the title alone.
        rule = f["hint"].split(" (", 1)[0]
        hint = f"{rule} ({it['id']}, {it.get('title', '')})"
        if _num_present(hint, f["value"]):
            hint = f"{rule} (the latest {it.get('title', 'release')})"
        f["hint"] = hint
        if (f["value"], f["stale"]) != old:
            changed.append(f"{fid}: {old[0]} → {f['value']} (superseded {f['stale']}) per {src}")
    return changed


# Tokenise numbers and compare NUMERICALLY. The first version matched the value
# as text with a lookahead, so "37.0%" did not satisfy "37" — the model writing a
# trailing zero scored the fact MISSING while the briefing was correct. Textual
# matching also cannot see that 4.50 and 4.5 are one value.
_NUM_TOKEN_RE = re.compile(r"(?<![\d.])(\d+(?:\.\d+)?)")


def _num_present(text: str, value: str) -> bool:
    """True if `value` appears as a standalone number, compared by magnitude.
    Still anchored on token boundaries so 3 does not match inside 37 or 0.35."""
    want = float(value)
    return any(abs(float(tok) - want) < 1e-9 for tok in _NUM_TOKEN_RE.findall(text))


def _relevance(fact: dict):
    """A line-relevance predicate for one fact (keywords OR / all_keywords AND)."""
    alls = [re.compile(p, re.I) for p in fact.get("all_keywords", [])]
    kw_re = re.compile("|".join(fact["keywords"]), re.I) if fact.get("keywords") else None

    def _relevant(line: str) -> bool:
        if alls:
            return all(rx.search(line) for rx in alls)
        return bool(kw_re and kw_re.search(line))

    return _relevant


def _is_stale_bare(fact: dict, bullet_text: str) -> bool:
    """A bullet asserting the superseded value WITHOUT the current one — the
    defect shape. A transition bullet ("reduced from 2% to 1%") carries both
    numbers and is fine."""
    if fact.get("stale_all_keywords"):
        # A status fact (no number): a line asserting the old status without
        # the current one. "Resumed in August, paused again in November"
        # carries both and is a transition, like "from 2% to 1%".
        olds = [re.compile(p, re.I) for p in fact["stale_all_keywords"]]
        relevant = _relevance(fact)
        return any(all(rx.search(ln) for rx in olds) and not relevant(ln)
                   for ln in bullet_text.splitlines() or [bullet_text])
    if not fact.get("stale"):
        return False
    relevant = _relevance(fact)
    for line in bullet_text.splitlines() or [bullet_text]:
        if not relevant(line):
            continue
        if _num_present(line, fact["stale"]) and not _num_present(line, fact["value"] or "\0"):
            return True
    return False


def score(payload: dict, facts: list[dict] | None = None) -> dict:
    """Score a full briefing payload ({"categories": [{name, bullets}]}).
    Returns results per fact, counts, score, missing sections. Verbatim the
    checker's semantics — the CLI in scripts/check_briefing_facts.py and the
    generator's gate both call THIS, so they can never disagree."""
    facts = FACTS if facts is None else facts
    cats = {c.get("name", ""): c for c in payload.get("categories", [])}
    all_bullets = [b.get("text", "")
                   for c in payload.get("categories", []) for b in c.get("bullets", [])]
    all_text = "\n".join(all_bullets)
    results = []
    for f in facts:
        # Prefer the fact's own section, but fall back to the whole briefing:
        # a correct figure filed under a neighbouring heading is a categorisation
        # problem, not a missing fact, and the two deserve different verdicts.
        sect = cats.get(f["section"])
        sect_text = "\n".join(b.get("text", "") for b in sect.get("bullets", [])) if sect else ""
        relevant = _relevance(f)

        def hit(text: str, val: str | None, _rel=relevant) -> bool:
            if not text:
                return False
            lines = [ln for ln in text.splitlines() if _rel(ln)]
            if not lines:
                return False
            return True if val is None else any(_num_present(ln, val) for ln in lines)

        current = hit(sect_text, f["value"]) or hit(all_text, f["value"])
        superseded = any(_is_stale_bare(f, b) for b in all_bullets)

        if current and superseded:
            verdict = "CONTRADICTED"
        elif hit(sect_text, f["value"]):
            verdict = "PASS"
        elif current:
            verdict = "MISFILED"
        elif superseded:
            verdict = "STALE"
        else:
            verdict = "MISSING"
        results.append({**{k: f[k] for k in ("id", "section", "value", "stale", "source")},
                        "verdict": verdict})
    # Section coverage is scored separately from facts, because the two failures
    # are independent and the checklist is blind to one of them: a change can
    # raise the fact score while deleting an entire section whose rules the
    # checklist happens not to assert.
    missing_sections = [s for s in EXPECTED_SECTIONS if not cats.get(s, {}).get("bullets")]

    order = ("PASS", "MISFILED", "CONTRADICTED", "STALE", "MISSING")
    counts = {v: sum(1 for r in results if r["verdict"] == v) for v in order}
    # Only PASS/MISFILED are correct: the figure reached the page and nothing
    # contradicts it. CONTRADICTED is scored as wrong — a reader cannot tell
    # which of two printed caps applies, which is worse than a missing bullet.
    good = counts["PASS"] + counts["MISFILED"]
    return {"results": results, "counts": counts,
            "score": good / len(facts) if facts else 0.0,
            "missing_sections": missing_sections,
            "sections": {n: len(c.get("bullets", [])) for n, c in cats.items()}}


# --- the generator's gate ----------------------------------------------------

def stale_bare_indexes(bullets: list[dict], facts: list[dict] | None = None) -> list[int]:
    """Indexes of bullets that assert a superseded value for a curated fact
    without its current value. Deterministically strippable: the checker would
    score each one CONTRADICTED (or STALE) — a reader cannot tell which cap
    applies, so a wrong bullet must not ship, whichever section it sits in."""
    facts = FACTS if facts is None else facts
    out: list[int] = []
    for i, b in enumerate(bullets):
        text = b.get("text", "")
        if any(_is_stale_bare(f, text) for f in facts):
            out.append(i)
    return out


def section_missing_facts(section_name: str, bullets: list[dict],
                          facts: list[dict] | None = None) -> list[dict]:
    """Curated facts belonging to `section_name` whose current value does not
    appear in these bullets — the omissions a pointed retry should repair."""
    facts = FACTS if facts is None else facts
    text = "\n".join(b.get("text", "") for b in bullets)
    out: list[dict] = []
    for f in facts:
        if f["section"] != section_name:
            continue
        relevant = _relevance(f)
        lines = [ln for ln in text.splitlines() if relevant(ln)]
        present = bool(lines) and (f["value"] is None
                                   or any(_num_present(ln, f["value"]) for ln in lines))
        if not present:
            out.append(f)
    return out


def retry_addendum(missing: list[dict], attempt: int = 1) -> str:
    """The repair message for a pointed regeneration: name each omitted rule
    and the release that states it — NEVER the value. The checklist stays an
    independent measurement only if the model still has to read the source.

    `attempt` exists because the calls are deterministic (temperature 0, fixed
    seed): a second try with the identical addendum returns the identical
    draft, so the second attempt escalates the wording instead — a changed
    input is the only thing that can change the output."""
    lines = [
        "REVISION — your draft of this section omitted rules that are in force.",
        "Add a bullet for each of the following, reading the CURRENT value from",
        "the named source (and any later release that revises it). Keep every",
        "other rule of your draft unchanged; do not drop existing bullets.",
        "",
    ]
    for f in missing:
        lines.append(f"  - {f['hint']}")
    if attempt > 1:
        lines += [
            "",
            "THIS REVISION IS REQUIRED. Your previous revision still omitted the",
            "item(s) above. Return the COMPLETE section again, and it MUST contain",
            "one bullet for each listed item, cited to the named source. An item",
            "genuinely absent from the provided sources is the only acceptable",
            "reason to leave one out.",
        ]
    return "\n".join(lines)
