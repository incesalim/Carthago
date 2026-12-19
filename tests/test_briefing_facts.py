"""The regulation-briefing fact checklist (src/news/briefing_facts.py).

The fixtures are the LIVE production briefing of 2026-08-16 — the one the
after-the-fact checker scored 69% while the alert went to Telegram and the
page shipped anyway. Of its four flagged facts, two were checker bugs
(`\\bSME\\b` cannot match "SMEs"; a bare `FX` keyword read an RR bullet's
"up to 1 month" as a superseded FX-loan cap) and two were real briefing
defects (January's overdraft cap printed beside May's; the repo-auction
suspension absent). These tests pin all four classifications and the gate
helpers the generator now repairs with.
"""

from __future__ import annotations

import copy
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from src.news.briefing_facts import (  # noqa: E402
    FACTS,
    OPTIONAL_SECTIONS,
    _num_present,
    refresh_facts,
    retry_addendum,
    score,
    section_missing_facts,
    stale_bare_indexes,
)

# --- the 2026-08-16 production briefing, verbatim --------------------------

LOAN_BULLETS = [
    "The eight-week growth limit for general-purpose loans extended to consumers is 3%, down from 4%.",
    "The eight-week growth limit for vehicle loans extended to consumers is 3%, down from 4%.",
    "The eight-week growth limit for overdraft account limits extended to consumers is 1%, down from 2%.",
    "The eight-week growth limit for Turkish lira loans extended to SMEs is 4.5%, down from 5%.",
    "The eight-week growth limit for Turkish lira loans extended to non-SME enterprises is 2%, down from 3%.",
    "The eight-week growth limit for foreign currency loans is 0.5%.",
    # The real defect: January's introduction printed beside May's revision.
    "An eight-week growth limit of 2% has been introduced for overdraft account limits allocated to consumers.",
]

MPC_BULLETS = [
    "The one-week repo auction rate, the main policy instrument, is 37 percent.",
    "The interest-rate corridor is set with an overnight lending rate at 40 percent and an overnight borrowing rate at 35.5 percent.",
    "At the latest Monetary Policy Committee meeting, the policy rate was kept unchanged, indicating a neutral stance.",
    "The Central Bank of the Republic of Türkiye may conduct location swap transactions with banks depending on market conditions.",
    "The CBRT will continue to provide banks with FX liquidity at one-week and one-month maturities at the CBRT FX Deposit Market, with a limit of approximately USD 50 billion in total.",
]

RR_BULLETS = [
    "The reserve requirement ratio for foreign currency deposits/participation funds has been revised to 32% for demand deposits and deposits with maturities up to 1 month, and 28% for deposits with longer maturities.",
    "The additional Turkish lira reserve requirement ratio for FX deposits/participation funds, which was introduced in 2023 and applied at 2.5%, has been terminated.",
    "The reserve requirement ratios for Turkish lira-denominated funds from repo transactions abroad and loans obtained from abroad have been raised to 20% for maturities up to one month, 16% for maturities up to three months, and 14% for maturities up to one year.",
    "The reserve requirement ratios for deposits/participation funds from banks abroad and liabilities to the head office abroad with maturities up to one year have been raised to 14%.",
]

DEP_BULLETS = [
    "The growth target for the share of Turkish lira deposits of legal persons is reintroduced.",
    "The growth targets for the share of Turkish lira deposits of real persons were increased.",
]

OTHER_BULLETS = [
    "The CBRT has completed the evaluation process for the Call to Join the Digital Turkish Lira Project Ecosystem.",
]


def _payload(loan=None, mpc=None):
    def cat(name, texts):
        return {"name": name, "bullets": [{"text": t, "source_ids": []} for t in texts]}
    return {"categories": [
        cat("Monetary Policy Stance", mpc if mpc is not None else MPC_BULLETS),
        cat("Regulations for TL Deposit Share", DEP_BULLETS),
        cat("Loan Growth Caps", loan if loan is not None else LOAN_BULLETS),
        cat("Regulations on RRs", RR_BULLETS),
        cat("Other Regulatory Actions", OTHER_BULLETS),
    ]}


def _verdict(res: dict, fact_id: str) -> str:
    return next(r["verdict"] for r in res["results"] if r["id"] == fact_id)


def test_live_2026_08_16_briefing_scores_11_of_13():
    """The two real defects flagged, the two checker false verdicts gone."""
    res = score(_payload())
    # Real defects — must stay flagged:
    assert _verdict(res, "loan_overdraft") == "CONTRADICTED"
    assert _verdict(res, "repo_suspended") == "MISSING"
    # Checker bugs of 2026-08-16 — must be fixed:
    assert _verdict(res, "loan_sme") == "PASS", "\\bSMEs?\\b must match the plural"
    assert _verdict(res, "loan_fx") == "PASS", \
        "an RR bullet's 'up to 1 month' must not read as a superseded FX-loan cap"
    assert res["counts"]["PASS"] == 11
    assert res["counts"]["CONTRADICTED"] == 1
    assert res["counts"]["MISSING"] == 1


def test_repaired_briefing_scores_13_of_13():
    loan = [b for b in LOAN_BULLETS if "has been introduced" not in b]
    mpc = MPC_BULLETS + [
        "One-week repo auctions remain suspended; funding is provided at the overnight lending rate.",
    ]
    res = score(_payload(loan=loan, mpc=mpc))
    assert res["score"] == 1.0, res["results"]


def test_stale_bare_indexes_finds_exactly_the_january_overdraft_bullet():
    bullets = [{"text": t} for t in LOAN_BULLETS]
    assert stale_bare_indexes(bullets) == [6]
    # Transition bullets carry both values and are never strippable.
    assert stale_bare_indexes([{"text": LOAN_BULLETS[2]}]) == []
    # The other sections hold nothing strippable.
    assert stale_bare_indexes([{"text": t} for t in MPC_BULLETS + RR_BULLETS]) == []


def test_section_missing_facts_names_the_repo_suspension():
    missing = section_missing_facts("Monetary Policy Stance",
                                    [{"text": t} for t in MPC_BULLETS])
    assert [f["id"] for f in missing] == ["repo_suspended"]
    healed = MPC_BULLETS + ["One-week repo auctions remain halted."]
    assert section_missing_facts("Monetary Policy Stance",
                                 [{"text": t} for t in healed]) == []


def test_suspension_accepts_the_ways_it_is_actually_worded():
    for phrasing in ("suspended", "halted", "paused", "will not be conducted",
                     "are no longer held", "ceased"):
        bullets = [{"text": f"One-week repo auctions {phrasing}."}]
        missing = {f["id"] for f in
                   section_missing_facts("Monetary Policy Stance", bullets)}
        assert "repo_suspended" not in missing, phrasing


def test_retry_addendum_names_the_rule_but_never_the_value():
    """The repair hint must not leak the answer, or the checklist stops
    measuring extraction and starts measuring echo — on either attempt."""
    for f in FACTS:
        for attempt in (1, 2):
            text = retry_addendum([f], attempt)
            assert f["hint"] in text
            if f["value"] is not None:
                assert not _num_present(text, f["value"]), \
                    f"{f['id']}: hint leaks the current value {f['value']}"


def test_retry_addendum_escalates_on_the_second_attempt():
    """Deterministic calls make an identical retry a no-op; attempt 2 must
    differ from attempt 1 or it cannot change the outcome."""
    fact = FACTS[0]
    first = retry_addendum([fact], 1)
    second = retry_addendum([fact], 2)
    assert first != second
    assert "REQUIRED" in second and "REQUIRED" not in first


def test_missing_section_detection_survives_the_refactor():
    payload = _payload()
    payload["categories"] = [c for c in payload["categories"]
                             if c["name"] != "Loan Growth Caps"]
    res = score(payload)
    assert res["missing_sections"] == ["Loan Growth Caps"]


def test_optional_sections_may_be_empty():
    """TL Deposit Share has had no release in the feed since 2025; an honest
    empty section must not fail the gate (it did, every week from 2026-11-01)."""
    payload = _payload()
    payload["categories"] = [c for c in payload["categories"]
                             if c["name"] not in OPTIONAL_SECTIONS]
    assert score(payload)["missing_sections"] == []


# --- refreshing the checklist from the feed (2026-12-13) -------------------
#
# The production feed as of 2026-12-13, trimmed to the sentences that carry
# the rules. Against the frozen 2026-08-16 values a correct briefing of this
# week scored 46% and was rejected.

FEED_2026_12 = [
    {"id": "tcmb:ANO2026-53", "date": "2026-12-10", "title": "Press Release on Interest Rates",
     "body": "The Monetary Policy Committee (the Committee) has decided to keep the policy rate "
             "(the one-week repo auction rate) at 36 percent. The Committee has also maintained "
             "the Central Bank overnight lending rate and the overnight borrowing rate at 39 "
             "percent and 34.5 percent, respectively."},
    {"id": "tcmb:ANO2026-52", "date": "2026-11-26", "title": "Press Release on Macroprudential Framework",
     "body": "The CBRT has decided to raise the remuneration rate applied to required reserves "
             "maintained for Turkish lira deposits from 86% to 90% of the CBRT's weighted "
             "average funding cost."},
    {"id": "tcmb:ANO2026-51", "date": "2026-11-26", "title": "Press Release on Turkish Lira Liquidity Management",
     "body": "The Central Bank of the Republic of Türkiye (CBRT) has decided to temporarily "
             "suspend one-week repo auctions conducted as part of its open market operations."},
    {"id": "tcmb:ANO2026-49", "date": "2026-11-11", "title": "Press Release on Macroprudential Framework",
     "body": "- Loan growth limits have been changed as follows.\n\n"
             "| Growth Limits (For Eight Weeks) | Former Ratio | New Ratio |\n"
             "| --- | --- | --- |\n"
             "| General purpose loans extended to consumers | 3% | 3.5% |\n"
             "| Vehicle loans extended to consumers | 3% | 3.5% |\n"
             "| Turkish lira loans extended to SMEs | 5% | 5.5% |\n"
             "| Turkish lira loans extended to non-SME enterprises | 2% | 2.5% |\n"},
    {"id": "tcmb:ANO2026-45", "date": "2026-10-22", "title": "Press Release on Interest Rates",
     "body": "The Monetary Policy Committee (the Committee) has decided to reduce the policy rate "
             "(the one-week repo auction rate) from 37 percent to 36 percent. The Committee has "
             "also lowered the Central Bank overnight lending rate from 40 percent to 39 percent "
             "and the overnight borrowing rate from 35.5 percent to 34.5 percent."},
    {"id": "tcmb:ANO2026-43", "date": "2026-10-01", "title": "Press Release on Macroprudential Framework",
     "body": "- The growth limit for SME loans has been raised from 4.5% to 5%.\n"
             "- The ratios for maintaining TRY required reserves in blocked accounts have been lowered."},
    {"id": "tcmb:ANO2026-35", "date": "2026-08-23", "title": "Press Release on Turkish Lira Liquidity Management",
     "body": "The CBRT decided to resume the one-week repo auctions that were suspended on March 1, 2026."},
    {"id": "tcmb:ANO2026-21", "date": "2026-05-23", "title": "Press Release on Macroprudential Framework",
     "body": "In view of loan growth developments, the CBRT has introduced the following changes.\n\n"
             "| Growth Limits (For Eight Weeks) | Former Ratio | New Ratio |\n"
             "| --- | --- | --- |\n"
             "| General purpose loans extended to consumers | 4% | 3% |\n"
             "| Vehicle loans extended to consumers | 4% | 3% |\n"
             "| Overdraft account limits extended to consumers | 2% | 1% |\n"
             "| Turkish lira loans extended to SMEs | 5% | 4.5% |\n"
             "| Turkish lira loans extended to non-SME enterprises | 3% | 2% |\n"},
    {"id": "tcmb:ANO2026-11", "date": "2026-03-01", "title": "Press Release on Turkish Lira Liquidity Management",
     "body": "Considering the developments in financial markets, it has been decided to suspend "
             "the one-week repo auctions for a period of time."},
    {"id": "tcmb:ANO2026-06", "date": "2026-01-31", "title": "Press Release on Macroprudential Framework",
     "body": "- The eight-week growth limit for foreign currency loans has been reduced to 0.5% from 1%,\n"
             "- An eight-week growth limit of 2% has been introduced for overdraft account limits "
             "allocated to consumers."},
]


def _fresh(items):
    facts = copy.deepcopy(FACTS)
    refresh_facts(items, facts)
    return {f["id"]: f for f in facts}, facts


def test_refresh_reads_todays_rules_from_the_instruments():
    by_id, _ = _fresh(FEED_2026_12)
    want = {"policy_rate": ("36", "37"), "on_lending": ("39", "40"),
            "on_borrowing": ("34.5", "35.5"), "loan_general": ("3.5", "3"),
            "loan_vehicle": ("3.5", "3"), "loan_sme": ("5.5", "5"),
            "loan_nonsme": ("2.5", "2"), "loan_fx": ("0.5", "1")}
    for fid, (value, stale) in want.items():
        assert (by_id[fid]["value"], by_id[fid]["stale"]) == (value, stale), fid
    # Introduced at 2% (January), cut to 1% (May): the later table wins.
    assert (by_id["loan_overdraft"]["value"], by_id["loan_overdraft"]["stale"]) == ("1", "2")
    # Not parsed from the feed: keeps the hand-verified value.
    assert by_id["rr_fx_short"]["value"] == "32"
    assert by_id["loan_sme"]["source"].startswith("tcmb:ANO2026-49")


def test_refresh_does_not_touch_the_module_list_when_given_a_copy():
    before = copy.deepcopy(FACTS)
    _fresh(FEED_2026_12)
    assert FACTS == before


def test_refreshed_hints_still_never_leak_the_value():
    _, facts = _fresh(FEED_2026_12)
    for f in facts:
        if f["value"] is not None:
            assert not _num_present(retry_addendum([f], 2), f["value"]), f["id"]


def test_the_2026_11_01_failure_a_correct_cap_is_no_longer_stripped():
    """With the frozen list, 5% was the SME cap's 'superseded' value, so the
    2026-11-01 run stripped the correct bullet and its retry pulled 4.5% back.
    Refreshed to the 2026-10-01 release, 5% is current and 4.5% is stale."""
    oct_feed = [it for it in FEED_2026_12 if it["date"] <= "2026-10-01"]
    _, facts = _fresh(oct_feed)
    correct = [{"text": "Eight-week growth limit for TL SME loans: 5%."}]
    outdated = [{"text": "Eight-week growth limit for TL SME loans: 4.5%."}]
    assert stale_bare_indexes(correct, facts) == []
    assert stale_bare_indexes(outdated, facts) == [0]


def test_a_correct_december_briefing_passes_the_refreshed_checklist():
    _, facts = _fresh(FEED_2026_12)
    payload = _payload(
        loan=["Eight-week growth limits: general-purpose loans 3.5%, raised from 3%.",
              "Vehicle loans 3.5%, raised from 3%.",
              "Overdraft account limits 1%.",
              "TL loans to SMEs 5.5%, raised from 5%.",
              "TL loans to non-SME enterprises 2.5%, raised from 2%.",
              "Foreign currency loans 0.5%."],
        mpc=["The policy rate (one-week repo auction rate) was held at 36 percent.",
             "The overnight lending rate is 39 percent and the overnight borrowing rate 34.5 percent.",
             "One-week repo auctions were suspended again on 26 November 2026."],
    )
    res = score(payload, facts)
    assert res["score"] == 1.0, [r for r in res["results"] if r["verdict"] != "PASS"]


def test_repo_status_follows_the_latest_liquidity_release():
    resumed_feed = [it for it in FEED_2026_12 if it["date"] <= "2026-10-22"]
    _, facts = _fresh(resumed_feed)
    active = [{"text": "One-week repo auctions are active again; they were resumed on 23 August 2026."}]
    suspended = [{"text": "One-week repo auctions remain suspended."}]
    assert section_missing_facts("Monetary Policy Stance", active, facts) \
        == [f for f in section_missing_facts("Monetary Policy Stance", active, facts)
            if f["id"] != "repo_suspended"]
    assert "repo_suspended" in {
        f["id"] for f in section_missing_facts("Monetary Policy Stance", suspended, facts)}
    # And on today's feed the suspension is the current fact again.
    _, facts = _fresh(FEED_2026_12)
    assert "repo_suspended" not in {
        f["id"] for f in section_missing_facts("Monetary Policy Stance", suspended, facts)}


def test_live_2026_12_19_repo_bullets():
    """The 2026-12-19 briefing said the auctions had RESUMED (true in August,
    superseded on 26 November) and the gate passed it, because "the easing
    cycle was paused" satisfied the suspension keyword on its own."""
    mpc = [
        "The policy rate (one-week repo auction rate) is set at 36%.",
        "At the Monetary Policy Committee meeting on December 10, 2026, the policy "
        "rate was kept unchanged at 36% (the easing cycle was paused).",
        "One-week repo auctions were resumed on August 23, 2026.",
    ]
    bullets = [{"text": t} for t in mpc]
    assert "repo_suspended" in {
        f["id"] for f in section_missing_facts("Monetary Policy Stance", bullets)}
    assert stale_bare_indexes(bullets) == [2]
    # A transition naming both statuses is not stale, and it satisfies the fact.
    both = [{"text": "One-week repo auctions, resumed on 23 August, were paused "
                     "again on 26 November 2026."}]
    assert stale_bare_indexes(both) == []
    assert "repo_suspended" not in {
        f["id"] for f in section_missing_facts("Monetary Policy Stance", both)}
