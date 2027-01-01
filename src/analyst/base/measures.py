"""The ratios, written once as formulas over the items.

In a formula a bare name is a stock at the quarter end. `q` is the flow of one
quarter, `ttm` of four quarters, `avg` the mean of the two quarter ends, `avg5`
of the last five, `ago(x, n)` the value n quarters earlier.

`needs` keeps out a ratio on a base too small to mean anything: a bank with
almost no foreign currency loans has no foreign currency loan yield.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Measure:
    key: str
    theme: str
    name: str
    unit: str  # pct, pp, times
    formula: str
    reading: str  # what a high value means, and what the figure does not say
    needs: str = ""
    weight: float = 1.0  # how much a surprise in it matters to the analyst
    flow: bool = False  # the result of a single quarter: noisy, and it repeats the season of the year
    group: str | None = None  # the formula for banks added up, where the measure is a printed ratio; "" where there is none


MEASURES: dict[str, Measure] = {}


def _m(theme, key, name, formula, reading, unit="pct", needs="", weight=1.0, flow=False, group=None):
    if key in MEASURES:
        raise ValueError(key)
    MEASURES[key] = Measure(key, theme, name, unit, formula, reading, needs, weight, flow, group)


SECURITIES = "(sec_fvtpl + sec_fvoci + sec_amortised)"
EARNING = f"(cash_cb + banks + money_market + {SECURITIES} + loans + leasing + factoring)"
LOANS = "(loans_standard + loans_watch + npl)"
INCOME = "(q(nii) + q(fees) + q(dividends) + q(trading) + q(other_income))"
INCOME_TTM = INCOME.replace("q(", "ttm(")
OPEX = "(q(personnel) + q(other_opex))"
OPEX_TTM = OPEX.replace("q(", "ttm(")
_avg = "avg({})".format

t = "profitability"
_m(t, "roe", "Return on equity, quarter annualised", "400 * q(net_profit) / avg(equity)",
   "Nominal; compare with inflation. One quarter times four, so one-offs count four times.", weight=1.5, flow=True)
_m(t, "roe_ttm", "Return on equity, four quarters", "100 * ttm(net_profit) / avg5(equity)", "Nominal; the steadier of the two.", weight=1.5)
_m(t, "roa", "Return on assets, quarter annualised", "400 * q(net_profit) / avg(assets)", "Profit per asset, before the effect of leverage.", flow=True)
_m(t, "roa_ttm", "Return on assets, four quarters", "100 * ttm(net_profit) / avg5(assets)", "Profit per asset, before the effect of leverage.")
_m(t, "nim", "Net interest margin, quarter annualised", f"400 * q(nii) / {_avg(EARNING)}",
   "Interest (profit share) earned less paid, over earning assets including cash at the central bank. Swap cost is not in it: read with nim_with_swaps.", weight=1.5, flow=True)
_m(t, "nim_with_swaps", "Margin with derivative and FX result, quarter annualised",
   f"400 * (q(nii) + q(trading_derivatives) + q(trading_fx)) / {_avg(EARNING)}",
   "Adds the derivative and FX lines, where the cost of swap funding stands. It also takes in trading gains, so it is an estimate of the swap-adjusted margin, not the bank's own figure.", flow=True)
_m(t, "fees_to_assets", "Net fees over assets, quarter annualised", "400 * q(fees) / avg(assets)", "Income that needs no balance sheet.", flow=True)
_m(t, "fee_share", "Net fees in total income", f"100 * q(fees) / {INCOME}", "High when margins are thin too: read with the margin.", needs=f"{INCOME} > 0", flow=True)
_m(t, "trading_loss_to_nii", "Trading loss over net interest income", "-100 * q(trading) / q(nii)", "Mostly the price of swapping foreign currency into TL. Below zero trading earned.", needs="q(nii) > 0.0025 * avg(assets)", flow=True)
_m(t, "trading_to_assets", "Trading result over assets, quarter annualised", "400 * q(trading) / avg(assets)", "A loss is often the cost of swap funding, not a failed bet.", flow=True)
_m(t, "other_income_share", "Other operating income in total income", f"100 * q(other_income) / {INCOME}", "Mostly provisions released and asset sales: income that may not repeat.", needs=f"{INCOME} > 0", flow=True)
_m(t, "cost_income", "Cost to income", f"100 * {OPEX} / {INCOME}", "Lower is leaner; income moves it more often than cost does.", needs=f"{INCOME} > 0", weight=1.2, flow=True)
_m(t, "cost_income_ttm", "Cost to income, four quarters", f"100 * {OPEX_TTM} / {INCOME_TTM}", "Lower is leaner; income moves it more often than cost does.", needs=f"{INCOME_TTM} > 0")
_m(t, "opex_to_assets", "Operating cost over assets, quarter annualised", f"400 * {OPEX} / avg(assets)", "Cost without the noise of income.", flow=True)
_m(t, "fees_cover_costs", "Net fees over operating cost", f"100 * q(fees) / {OPEX}", "100 means fees pay for the whole organisation.", flow=True)
_m(t, "opex_growth", "Operating cost growth, year on year", f"100 * ({OPEX} / ({OPEX.replace('q(', 'q_ago(')}) - 1)", "Nominal; compare with inflation and with income_growth.", flow=True)
_m(t, "income_growth", "Total income growth, year on year", f"100 * ({INCOME} / ({INCOME.replace('q(', 'q_ago(')}) - 1)", "Nominal.", needs=f"{INCOME.replace('q(', 'q_ago(')} > 0", flow=True)
_m(t, "before_provisions", "Profit before provisions over assets, quarter annualised", f"400 * ({INCOME} - {OPEX}) / avg(assets)", "What the bank earns before any loan goes bad.", weight=1.2, flow=True)
_m(t, "tax_rate", "Tax over profit before tax, four quarters", "100 * ttm(tax) / ttm(pre_tax)", "Far from the legal rate means deferred tax or exempt income is shaping net profit.", needs="ttm(pre_tax) > 0.001 * assets")
_m(t, "leverage_times", "Assets over equity", "assets / equity", "Lifts return on equity without lifting earnings.", unit="times")
_m(t, "operating_result", "Net operating result over equity, quarter annualised", "400 * q(operating_profit) / avg(equity)", "After provisions and cost, before associates and tax: what the bank's own business earned.", flow=True)
_m(t, "profit_from_elsewhere", "Net profit the bank's own business does not explain, over equity, quarter annualised", "400 * (q(net_profit) - 0.7 * q(operating_profit)) / avg(equity)",
   "Associates, a tax line below the legal 30%, monetary position. Large next to a weak operating_result means the profit was not earned in banking.", unit="pp", flow=True)
_m(t, "interest_collected", "Interest collected in cash over interest booked, four quarters", "100 * ttm(cash_interest_in) / ttm(int_income)",
   "Below 100 income is booked before the money comes: indexed bonds do that, and so do loans whose interest is added to the debt.")
_m(t, "personnel_growth", "Personnel cost growth, year on year", "100 * (q(personnel) / q_ago(personnel) - 1)", "Nominal; compare with inflation.", needs="q_ago(personnel) > 0", flow=True)
_m(t, "oci_to_equity", "Other comprehensive income over equity, four quarters", "100 * ttm(oci) / avg5(equity)", "Gains and losses that pass by the income statement.")

t = "yields"
_m(t, "loan_yield", "Loan yield, quarter annualised", f"400 * q(int_loans) / {_avg('loans')}", "Interest on loans over gross loans.", needs="avg(loans) > 0.02 * avg(assets)", flow=True)
_m(t, "loan_yield_tl", "TL loan yield, quarter annualised", "400 * q(int_loans_tl) / avg(loans_tl)", "Lease receivables are not in the base.", needs="avg(loans_tl) > 0.02 * avg(assets)", weight=1.2, flow=True)
_m(t, "loan_yield_fc", "Foreign currency loan yield, quarter annualised", "400 * q(int_loans_fc) / avg(loans_fc)", "The base moves with the exchange rate.", needs="avg(loans_fc) > 0.02 * avg(assets)", flow=True)
_m(t, "deposit_cost", "Deposit cost, quarter annualised", "400 * q(int_deposits) / avg(deposits)", "Demand deposits lower it: read with demand_share.", needs="avg(deposits) > 0.02 * avg(assets)", flow=True)
_m(t, "deposit_cost_tl", "TL deposit cost, quarter annualised", "400 * q(int_deposits_tl) / avg(deposits_tl)", "Over all TL deposits, demand included.", needs="avg(deposits_tl) > 0.02 * avg(assets)", weight=1.2, flow=True)
_m(t, "deposit_cost_fc", "Foreign currency deposit cost, quarter annualised", "400 * q(int_deposits_fc) / avg(deposits_fc)", "Gold accounts are in the base and pay almost nothing.", needs="avg(deposits_fc) > 0.02 * avg(assets)", flow=True)
_m(t, "spread_tl", "TL loan yield less TL deposit cost", "400 * q(int_loans_tl) / avg(loans_tl) - 400 * q(int_deposits_tl) / avg(deposits_tl)", "The core of the margin in lira.", unit="pp", needs="min(avg(loans_tl), avg(deposits_tl)) > 0.02 * avg(assets)", weight=1.5, flow=True)
_m(t, "securities_yield", "Securities yield, quarter annualised", f"400 * q(int_securities) / {_avg(SECURITIES)}", "Jumps when CPI-linked bonds reset their inflation assumption.", needs=f"{_avg(SECURITIES)} > 0.02 * avg(assets)", flow=True)
_m(t, "borrowing_cost", "Cost of loans received, quarter annualised", "400 * q(int_borrowings) / avg(borrowings)", "Mostly foreign currency.", needs="avg(borrowings) > 0.02 * avg(assets)", flow=True)
for key, name in (("rate_loans_tl", "Printed average TL loan rate"), ("rate_deposits_tl", "Printed average TL deposit rate"), ("rate_loans_usd", "Printed average USD loan rate"),
                  ("rate_deposits_usd", "Printed average USD deposit rate"), ("rate_loans_eur", "Printed average EUR loan rate"), ("rate_deposits_eur", "Printed average EUR deposit rate")):
    _m(t, key, name, key, "The rate the bank itself discloses; participation banks disclose none.", needs=f"{key} > 0", group="")

t = "asset_quality"
_m(t, "npl_ratio", "Non-performing loan ratio", f"100 * npl / {LOANS}", "Falls also when loans grow, are written off or sold: read with npl_inflow and npl_ratio_before_exits.", weight=1.6)
_m(t, "npl_ratio_before_exits", "NPL ratio with four quarters of write-offs and sales put back", f"100 * (npl + ttm(npl_written_off) + ttm(npl_sold)) / ({LOANS} + ttm(npl_written_off) + ttm(npl_sold))", "What the ratio would be without loans leaving the books.", weight=1.3)
_m(t, "stage2_ratio", "Loans under close monitoring", f"100 * loans_watch / {LOANS}", "Banks set their own stage 2 thresholds: compare changes before levels.", weight=1.5)
_m(t, "problem_loans", "Stage 2 and stage 3 loans", f"100 * (loans_watch + npl) / {LOANS}", "Moves between the two stages cancel out here.", weight=1.2)
_m(t, "restructured_ratio", "Restructured loans", f"100 * loans_restructured / {LOANS}", "Under close monitoring and already restructured: the next place to look for bad loans.", weight=1.3)
_m(t, "restructured_in_stage2", "Restructured loans in stage 2", "100 * loans_restructured / loans_watch", "How much of stage 2 is already in trouble.", needs=f"loans_watch > 0.002 * {LOANS}")
_m(t, "npl_coverage", "Provisions over non-performing loans", "100 * npl_provisions / npl", "Falls when fresh non-performing loans come in, even if policy is unchanged: read with npl_fresh_share.", needs=f"npl > 0.0005 * {LOANS}", weight=1.4)
_m(t, "allowance_to_loans", "All expected loss allowances over loans", "100 * ecl_stock / loans", "Covers all amortised-cost assets, mostly loans.", needs="loans > 0.02 * assets")
_m(t, "allowance_to_npl", "All expected loss allowances over non-performing loans", "100 * ecl_stock / npl", "Above 100 means allowances exceed bad loans.", needs=f"npl > 0.0005 * {LOANS}")
_m(t, "npl_fresh_share", "Group III in non-performing loans", "100 * npl_group3 / npl", "High means recent trouble.", needs=f"npl > 0.0005 * {LOANS}")
_m(t, "npl_inflow", "New non-performing loans over performing loans, quarter annualised", "400 * q(npl_added) / avg(loans_standard + loans_watch)", "The speed at which loans go bad; write-offs and sales cannot hide it.", weight=1.6, flow=True)
_m(t, "npl_net_inflow", "New non-performing loans less collections, quarter annualised", "400 * (q(npl_added) - q(npl_collected)) / avg(loans_standard + loans_watch)", "What is left after collections.", weight=1.3, flow=True)
_m(t, "npl_collection", "Collections over new non-performing loans", "100 * q(npl_collected) / q(npl_added)", "How much of the inflow is recovered in cash.", needs="q(npl_added) > 0.0001 * loans", flow=True)
_m(t, "npl_exits", "Write-offs and sales over opening non-performing loans", "100 * (q(npl_written_off) + q(npl_sold)) / ago(npl, 1)", "Lowers the NPL ratio without anything being repaid.", needs=f"ago(npl, 1) > 0.0005 * {LOANS}", weight=1.2, flow=True)
_m(t, "cost_of_risk", "Expected loss charge over loans, quarter annualised", "400 * q(ecl) / avg(loans)", "Gross: releases that banks book in other income are not deducted.", needs="avg(loans) > 0.02 * avg(assets)", weight=1.5, flow=True)
_m(t, "cost_of_risk_ttm", "Expected loss charge over loans, four quarters", "100 * ttm(ecl) / avg5(loans)", "Gross: releases that banks book in other income are not deducted.", needs="avg5(loans) > 0.02 * avg5(assets)", weight=1.2)
_m(t, "ecl_stage3_share", "Stage 3 in the expected loss charge, four quarters", "100 * ttm(ecl_stage3) / ttm(ecl)", "High means the charge follows loans that already went bad.", needs="ttm(ecl) > 0.001 * loans")
_m(t, "ecl_to_before_provisions", "Expected loss charge over profit before provisions", f"100 * q(ecl) / ({INCOME} - {OPEX})", "How much of the earning power goes to credit losses.", needs=f"({INCOME} - {OPEX}) > 0", weight=1.2, flow=True)
_m(t, "npl_to_equity", "Non-performing loans net of provisions over equity", "100 * (npl - npl_provisions) / equity", "What equity would lose if nothing more came back.")
_m(t, "npl_restructured_share", "Non-performing loans that had been restructured", "100 * npl_restructured / npl", "Loans given a second chance that failed again. Not every bank prints it.", needs=f"npl > 0.0005 * {LOANS}")
for key, name in (("card_loans", "Individual cards"), ("consumer_loans", "Consumer loans"), ("export_loans", "Export loans")):
    _m(t, f"{key}_watch_ratio", f"{name}: share under close monitoring", f"100 * {key}_watch / {key}", "Of performing loans of the kind.", needs=f"{key} > 0.01 * loans")

t = "loan_book"
_m(t, "loan_growth_year", "Loan growth, year on year", "100 * (loans / ago(loans, 4) - 1)", "Nominal, foreign currency loans at the day's rate.", needs="ago(loans, 4) > 0.02 * assets", weight=1.2)
_m(t, "loan_growth_quarter", "Loan growth, quarter on quarter", "100 * (loans / ago(loans, 1) - 1)", "Nominal, foreign currency loans at the day's rate.", needs="ago(loans, 1) > 0.02 * assets", weight=1.2)
_m(t, "loan_growth_tl_year", "TL loan growth, year on year", "100 * (loans_tl / ago(loans_tl, 4) - 1)", "No exchange rate effect.", needs="ago(loans_tl, 4) > 0.02 * ago(assets, 4)")
_m(t, "asset_growth_year", "Asset growth, year on year", "100 * (assets / ago(assets, 4) - 1)", "Nominal.")
_m(t, "asset_growth_quarter", "Asset growth, quarter on quarter", "100 * (assets / ago(assets, 1) - 1)", "Nominal.")
_m(t, "cash_share", "Cash and central bank in assets", "100 * cash_cb / assets", "Required reserves and idle money together.")
_m(t, "loans_to_assets", "Loans in assets", "100 * loans / assets", "How much of the bank is lending.")
_m(t, "securities_to_assets", "Securities in assets", f"100 * {SECURITIES} / assets", "Mostly government bonds.")
_m(t, "fc_loan_share", "Foreign currency in loans", "100 * loans_fc / loans", "Moves with the exchange rate too.", needs="loans > 0.02 * assets")
_m(t, "loans_abroad_share", "Loans abroad", "100 * loans_abroad / loans", "Country risk outside Türkiye.", needs="loans > 0.02 * assets")
for key, name in (("card_loans", "Individual cards"), ("consumer_loans", "Consumer loans"), ("export_loans", "Export loans"), ("financial_sector_loans", "Loans to the financial sector"),
                  ("housing_loans", "TL housing loans"), ("general_purpose_loans", "TL general purpose loans"), ("overdrafts", "TL individual overdrafts"), ("instalment_commercial", "Instalment commercial loans and corporate cards")):
    _m(t, f"{key}_share", f"{name} in loans", f"100 * {key} / loans", "Mix of the loan book.", needs="loans > 0.02 * assets", weight=0.8)
_m(t, "related_loans_to_own_funds", "Loans to the bank's own risk group over own funds", "100 * related_loans / own_funds", "Lending to owners and affiliates.", weight=1.2)
_m(t, "growth_over_capital", "Loan growth less CET1 growth, year on year", "100 * (loans / ago(loans, 4) - cet1 / ago(cet1, 4))", "Above zero the loan book outgrows the capital under it.", unit="pp", needs="ago(loans, 4) > 0.02 * assets")
_m(t, "guarantee_growth_year", "Guarantee growth, year on year", "100 * (guarantees / ago(guarantees, 4) - 1)", "Nominal; credit given without funding it.", needs="ago(guarantees, 4) > 0.02 * ago(assets, 4)")
_m(t, "card_limit_growth_year", "Undrawn card limits, growth year on year", "100 * (card_limits / ago(card_limits, 4) - 1)", "Falls when the bank cuts limits, or when customers use them.", needs="ago(card_limits, 4) > 0.02 * ago(assets, 4)")
_m(t, "guarantees_to_loans", "Guarantees over loans", "100 * guarantees / loans", "Credit risk that is not on the balance sheet.", needs="loans > 0.02 * assets")

t = "sectors"
for s, name in (("agriculture", "Agriculture"), ("manufacturing", "Manufacturing"), ("energy", "Energy"), ("construction", "Construction"), ("trade", "Trade"), ("tourism", "Tourism"), ("transport", "Transport"), ("real_estate", "Real estate")):
    _m(t, f"{s}_exposure_share", f"{name} in risk exposure", f"100 * sector_{s}_exposure / sector_all_exposure", "Second and fourth quarter only. The base is all exposure, with the state and banks in it.", weight=0.8)
    _m(t, f"{s}_stage3", f"{name}: stage 3 loans over exposure", f"100 * sector_{s}_stage3 / sector_{s}_exposure", "Second and fourth quarter only. The base is risk exposure after conversion, not loans: compare banks, not the NPL ratio.", needs=f"sector_{s}_exposure > 0.005 * sector_all_exposure", weight=0.9)
    _m(t, f"{s}_stage2", f"{name}: stage 2 loans over exposure", f"100 * sector_{s}_stage2 / sector_{s}_exposure", "Second and fourth quarter only. The base is risk exposure after conversion, not loans.", needs=f"sector_{s}_exposure > 0.005 * sector_all_exposure", weight=0.9)

t = "funding"
TERM = "deposits > 0.02 * assets"
FUNDING = "(deposits + borrowings + money_market_debt + issued + subordinated)"
_m(t, "loan_to_deposit", "Loans over deposits", "100 * loans / deposits", "Above 100 means loans need other funding.", needs=TERM)
_m(t, "loan_to_deposit_tl", "TL loans over TL deposits", "100 * loans_tl / deposits_tl", "Above 100 means lira loans rest on foreign currency or market funding.", needs="deposits_tl > 0.02 * assets")
_m(t, "loan_to_deposit_fc", "Foreign currency loans over foreign currency deposits", "100 * loans_fc / deposits_fc", "Low means foreign currency deposits are placed elsewhere or swapped.", needs="deposits_fc > 0.02 * assets")
_m(t, "deposit_growth_year", "Deposit growth, year on year", "100 * (deposits / ago(deposits, 4) - 1)", "Nominal.", needs="ago(deposits, 4) > 0.02 * ago(assets, 4)")
_m(t, "deposit_growth_quarter", "Deposit growth, quarter on quarter", "100 * (deposits / ago(deposits, 1) - 1)", "Nominal.", needs="ago(deposits, 1) > 0.02 * ago(assets, 1)")
_m(t, "fc_deposit_share", "Foreign currency and gold in deposits", "100 * deposits_fc / deposits", "Moves with the exchange rate too.", needs=TERM)
_m(t, "gold_share", "Gold accounts in deposits", "100 * deposits_gold / deposits", "Moves with the gold price too.", needs=TERM)
_m(t, "demand_share", "Demand deposits", "100 * deposits_demand / deposits", "Free funding that can leave at once.", needs=TERM, weight=1.3)
_m(t, "short_term_share", "Deposits due within a month, demand included", "100 * (deposits_demand + deposits_to_1m) / deposits", "How soon the funding is repriced.", needs=TERM)
_m(t, "deposits_within_3m", "Deposits due within three months, demand included", "100 * (deposits_demand + deposits_to_1m + deposits_1_3m) / deposits", "How soon the funding is repriced.", needs=TERM)
_m(t, "insured_share", "Household deposits under insurance", "100 * deposits_insured / (deposits_insured + deposits_over_limit)", "High means small, steady savers. Deposit banks only.", needs="(deposits_insured + deposits_over_limit) > 0.005 * assets")
_m(t, "market_funding_share", "Funding other than deposits", f"100 * ({FUNDING} - deposits) / {FUNDING}", "Loans received, repo, bonds and subordinated debt.", needs=f"{FUNDING} > 0.02 * assets")
_m(t, "fc_borrowed_share", "Foreign currency borrowed from banks and markets in funding", f"100 * (borrowings_fc + money_market_debt_fc + issued_fc) / {FUNDING}", "What has to be rolled over abroad.", needs="assets > 0")
_m(t, "borrowings_short_share", "Short-term part of loans received", "100 * borrowings_short / borrowings_note", "What has to be renewed within a year.", needs="borrowings_note > 0.02 * assets")
_m(t, "wholesale_share", "Large customers and banks in unsecured funding", "100 * wholesale_funding / (retail_funding + wholesale_funding)", "From the liquidity table, the average of the quarter: money that leaves faster than household savings.", needs="(retail_funding + wholesale_funding) > 0.02 * assets")
_m(t, "related_deposit_share", "Deposits of the bank's own risk group", "100 * related_deposits / deposits", "Funding from owners and affiliates.", needs=TERM)

t = "liquidity_and_market_risk"
_m(t, "lcr", "Liquidity coverage ratio", "lcr", "Average of the quarter; the floor is 100.", weight=1.2, group="")
_m(t, "lcr_fc", "Liquidity coverage ratio, foreign currency", "lcr_fc", "Average of the quarter; the floor is 80.", group="")
_m(t, "nsfr", "Net stable funding ratio", "nsfr", "The floor is 100.", needs="nsfr > 0", group="100 * stable_funding / stable_funding_needed")
_m(t, "hqla_to_assets", "High quality liquid assets over assets", "100 * hqla / assets", "The buffer itself, without the outflow assumptions.")
_m(t, "liquidity_gap_1m", "Liquidity gap up to one month over assets", "100 * (liquidity_gap1 + liquidity_gap2) / assets", "Contract maturities: demand deposits count as due today, so it is negative at most banks.")
_m(t, "repricing_gap_1m", "Repricing gap up to one month over assets", "100 * repricing_gap1 / assets", "Negative: liabilities reprice first, so a rate cut helps. Derivatives are included.", weight=1.2)
_m(t, "repricing_gap_1y", "Repricing gap up to one year over assets", "100 * (repricing_gap1 + repricing_gap2 + repricing_gap3) / assets", "Negative: liabilities reprice first, so a rate cut helps. Derivatives are included.", weight=1.2)
_m(t, "nii_per_100bp", "Effect of +100 bp on a year's net interest income, rough",
   "100 * 0.01 * (repricing_gap1 * 23 / 24 + repricing_gap2 * 10 / 12 + repricing_gap3 * 4.5 / 12) / ttm(nii)",
   "An estimate from the repricing table: every item reprices in the middle of its band and all rates move alike. Deposit rates do not behave so.", needs="ttm(nii) > 0.002 * assets")
_m(t, "fx_position", "Net foreign currency position over own funds", "100 * (fx_on_balance + fx_off_balance) / own_funds", "With derivatives. The legal limit is 5 either way, measured on a weekly average.", weight=1.1)
_m(t, "fx_hedged_gap", "On-balance foreign currency position over assets", "100 * fx_on_balance / assets", "Negative: foreign currency funding turned into lira, mostly through swaps.")
_m(t, "hidden_loss", "Unrealised result on amortised-cost securities over equity", "100 * (held_to_maturity_fair - held_to_maturity_book) / equity", "Negative: losses that neither profit nor equity shows.")
_m(t, "forward_deals_to_assets", "Commitments to trade assets at a later date, over assets", "100 * forward_deals / assets", "Mostly currency deals that settle within days: the quarter end decides the figure.")
_m(t, "derivatives_to_assets", "Derivatives notional over assets", "100 * derivatives_notional / assets", "Both legs are counted.")

t = "capital"
_m(t, "cet1_ratio", "CET1 ratio", "cet1_ratio", "As printed, with any BDDK relief of the day in it.", weight=1.6, group="100 * cet1 / rwa")
_m(t, "tier1_ratio", "Tier 1 ratio", "tier1_ratio", "As printed.", group="100 * (cet1 + at1) / rwa")
_m(t, "car", "Capital adequacy ratio", "car", "As printed. BDDK expects 12.", weight=1.4, group="100 * own_funds / rwa")
_m(t, "cet1_headroom", "CET1 above 4.5 plus the buffer requirement", "cet1_ratio - 4.5 - buffer_requirement", "Room before dividends are restricted; the other capital floors may bind first.", unit="pp", needs="buffer_requirement < 15", weight=1.2, group="")
_m(t, "debt_in_own_funds", "AT1 and tier 2 in own funds", "100 * (own_funds - cet1) / own_funds", "Borrowed capital: the gap between the headline ratio and CET1.", weight=1.2)
_m(t, "rwa_density", "Risk-weighted assets over assets", "100 * rwa / assets", "Low can mean safe assets or relief in the risk weights.")
_m(t, "rwa_growth_year", "Growth of risk-weighted assets, year on year", "100 * (rwa / ago(rwa, 4) - 1)", "Against asset_growth_year it shows whether risk grows faster than the bank.")
_m(t, "market_rwa_share", "Market risk in risk-weighted assets", "100 * rwa_market / rwa", "Trading book and foreign currency.")
_m(t, "operational_rwa_share", "Operational risk in risk-weighted assets", "100 * rwa_operational / rwa", "Steps up every year, when last year's income enters the formula.")
_m(t, "capital_headroom", "Room above the nearest capital floor, buffers included", "min(min(cet1_ratio - 4.5, tier1_ratio - 6), car - 8) - buffer_requirement",
   "The smallest of CET1 over 4.5, tier 1 over 6 and total capital over 8, less the buffer requirement. Below zero the bank is using its buffers and may not pay dividends freely.", unit="pp", needs="buffer_requirement < 15", weight=1.2, group="")
_m(t, "leverage_ratio", "Leverage ratio", "leverage_ratio", "The floor is 3.", group="100 * (cet1 + at1) / leverage_exposure")
_m(t, "capital_generation", "Four quarters' profit over CET1 of a year ago", "100 * ttm(net_profit) / ago(cet1, 4)", "How fast the bank can grow without new capital, before dividends.", weight=1.2)
_m(t, "tier2_points", "Tier 2 in the capital ratio", "100 * tier2 / rwa", "Falls when a subordinated bond comes within five years of its end: each year a fifth of it stops counting.", unit="pp")
_m(t, "intangibles_to_equity", "Intangible assets over equity", "100 * intangibles / equity", "Software and licences; deducted from CET1.")
_m(t, "funds_and_projects_to_equity", "Funds, property projects and partnerships at fair value, over equity", "100 * funds_and_projects / equity", "The bank itself values most of it, and the change goes to profit.")
_m(t, "subsidiaries_to_equity", "Equity investments over equity", "100 * subsidiaries / equity", "Capital that works in other companies; what they earn or lose comes back here.")
_m(t, "deferred_tax_to_equity", "Deferred tax asset over equity", "100 * deferred_tax / equity", "Capital that depends on future profit.")
_m(t, "other_provisions_to_equity", "Other provisions over equity", "100 * other_provisions / equity", "Free provisions stand here: reserves the auditor may object to.")


# Tags of data/context/turkiye_baglam.json: a rule change that carries one of them can move the measure for every bank.
AFFECTS: dict[str, tuple[str, ...]] = {}
for _tags, _keys in (
    (("sermaye_yeterliligi", "risk_agirligi"), "cet1_ratio tier1_ratio car cet1_headroom rwa_density rwa_growth_year market_rwa_share"),
    (("politika_faizi", "zorunlu_karsilik"), "nim nim_with_swaps spread_tl loan_yield loan_yield_tl deposit_cost deposit_cost_tl securities_yield before_provisions roe cost_income"),
    (("takipteki_krediler", "yeniden_yapilandirma"), "npl_ratio npl_ratio_before_exits npl_inflow npl_net_inflow npl_coverage problem_loans restructured_ratio stage2_ratio cost_of_risk"),
    (("kredi_tl", "kredi_yp", "ticari_kredi"), "loan_growth_year loan_growth_quarter loan_growth_tl_year"),
    (("kredi_karti", "tuketici_kredisi", "kmh"), "card_loans_share consumer_loans_share overdrafts_share card_loans_watch_ratio consumer_loans_watch_ratio"),
    (("likidite", "zorunlu_karsilik"), "lcr lcr_fc nsfr hqla_to_assets"),
    (("mevduat_tl", "kkm", "dolarizasyon"), "deposit_growth_year deposit_growth_quarter fc_deposit_share demand_share loan_to_deposit_tl"),
    (("yp_pozisyon", "swap_turev"), "fx_position fx_hedged_gap derivatives_to_assets trading_to_assets"),
    (("enflasyon_muhasebesi",), "tax_rate deferred_tax_to_equity"),
):
    for _k in _keys.split():
        AFFECTS[MEASURES[_k].key] = _tags
