/**
 * Rates — TCMB EVDS series cached in D1, on the chapter frame.
 *
 * Cron-fed via scripts/refresh.py → src/scrapers/evds_scraper.py.
 */
import { localizeMetadata } from "@/i18n/metadata";
import { getText } from "@/i18n/server";
import type { Metadata } from "next";
import { evdsMulti, latestPeriod } from "@/app/lib/metrics";
import { GlobalRangeSelector } from "@/app/components/range-context";
import { ChartRow, Vital } from "@/app/components/desk";
import {
  ReportDirectory,
  ReportHeader,
  SectorContents,
  SectorFooter,
  SectorGrid,
  SectorMetrics,
  SectorPanel,
  SectorReport,
  SectorSection,
} from "@/app/components/sector-report";
import { lastVal, monthLabel, signedPp, valAgo } from "@/app/lib/desk";
import TimeSeriesChart from "@/app/components/TimeSeriesChart";
import TrendChart from "@/app/components/TrendChart";
import SectorTrend from "@/app/components/SectorTrend";
import { formatDateLabel } from "@/i18n/format";
import { passThrough, policyCycle, sinceBase } from "@/app/lib/pass-through";

export const dynamic = "force-dynamic";

const pageMetadata: Metadata = {
  title: "Turkish Banking — Interest Rates",
  description: "Lending and deposit interest rates in Türkiye's banking sector from CBRT and BDDK data.",
  alternates: { canonical: "/rates" },
};

export async function generateMetadata(): Promise<Metadata> {
  return localizeMetadata(pageMetadata);
}

const RATE_CORRIDOR = {
  "TP.PY.P02.1H": "Policy (1-week repo)",
  "TP.PY.P02.ON": "Overnight lending",
  "TP.PY.P01.ON": "Overnight borrowing",
  "TP.APIFON4":   "CBRT effective funding",
};

const FX = {
  "TP.DK.USD.A": "USD / TRY",
  "TP.DK.EUR.A": "EUR / TRY",
};

const STERIL = {
  "TP.APIFON2.IHA": "Auction (TL deposit)",
  "TP.APIFON2.KOT": "Quotation",
  "TP.APIFON2.LIK": "Liquidity bills",
};

const LENDING = {
  "TP.KTFTUK":   "Consumer",
  "TP.KTF17":    "Commercial",
  "TP.KTF12":    "Housing",
  "TP.TRY.MT06": "Deposit (TL)",
};

// TL deposit rates by maturity bucket (TCMB weekly flow survey) — mirrors the
// BBVA liquidity section's deposit-cost ladder. MT06 above is the blended total.
const DEP_MATURITY = {
  "TP.TRY.MT01": "≤1m",
  "TP.TRY.MT02": "1-3m",
  "TP.TRY.MT03": "3-6m",
  "TP.TRY.MT04": "6-12m",
  "TP.TRY.MT05": ">12m",
};

// TL loan–deposit spread = commercial loan (excl. overdraft, KTF18) − blended
// TL deposit (MT06). BBVA's "TL interest-rate spread"; goes negative when
// deposit competition outruns loan pricing.
const SPREAD_LOAN = "TP.KTF18";
const SPREAD_DEPOSIT = "TP.TRY.MT06";

// FC interest-rate spread = FC commercial-loan rate − FC deposit rate, per
// currency (BBVA's "FC interest-rate spread"). USD and EUR shown separately.
const FC_SPREADS = [
  { key: "USD", loan: "TP.KTF17.USD", deposit: "TP.USD.MT06", label: "USD (loan − deposit)" },
  { key: "EUR", loan: "TP.KTF17.EUR", deposit: "TP.EUR.MT06", label: "EUR (loan − deposit)" },
] as const;


/** Record<label, {period_date, value}[]> (TimeSeriesChart shape) → long rows for ChartRow rails. */
const tsRows = (s: Record<string, { period_date: string; value: number | null }[]>) =>
  Object.entries(s).flatMap(([k, pts]) =>
    pts.map((p) => ({ period: p.period_date, bank_type_code: k, value: p.value })),
  );

/** Trailing ~year of points, thinned to ≤60 (sparkline window for daily/weekly cadences). */
function sparkWindow<T extends { period: string }>(s: T[]): T[] {
  const last = s.at(-1)?.period;
  if (!last) return s;
  const d = new Date(last);
  d.setUTCDate(d.getUTCDate() - 364);
  const cut = d.toISOString().slice(0, 10);
  const w = s.filter((r) => r.period >= cut);
  const step = Math.max(1, Math.ceil(w.length / 60));
  return w.filter((_, i) => i % step === 0 || i === w.length - 1);
}

/** Value ~a year (364 d) before the latest point, paired by DATE not row offset. */
function valYearAgoByDate(s: { period: string; value: number | null }[]): number | null {
  const last = s.at(-1)?.period;
  if (!last) return null;
  const d = new Date(last);
  d.setUTCDate(d.getUTCDate() - 364);
  const cut = d.toISOString().slice(0, 10);
  for (let i = s.length - 1; i >= 0; i--) {
    if (s[i].period <= cut) return s[i].value;
  }
  return null;
}

export default async function RatesPage() {
  const tx = await getText();
  const allCodes = [
    ...Object.keys(RATE_CORRIDOR),
    ...Object.keys(FX),
    ...Object.keys(STERIL),
    ...Object.keys(LENDING),
    ...Object.keys(DEP_MATURITY),
    SPREAD_LOAN,
    ...FC_SPREADS.flatMap((s) => [s.loan, s.deposit]),
  ];
  const data = await evdsMulti(allCodes, 5);

  // Spread of a loan series minus a deposit series, aligned on the deposit
  // survey's dates. Returns TrendPoints keyed by `code`.
  const spreadOf = (loanCode: string, depCode: string, code: string) => {
    const depMap = new Map((data[depCode] ?? []).map((r) => [r.period_date, r.value]));
    return (data[loanCode] ?? [])
      .filter((r) => depMap.has(r.period_date))
      .map((r) => ({
        period: r.period_date,
        bank_type_code: code,
        value: r.value - depMap.get(r.period_date)!,
      }));
  };

  // TL loan–deposit spread.
  const spread = spreadOf(SPREAD_LOAN, SPREAD_DEPOSIT, "SPREAD");
  // FC loan–deposit spread (USD + EUR on one chart).
  const fcSpread = FC_SPREADS.flatMap((s) => spreadOf(s.loan, s.deposit, s.key));
  const fcSpreadLabels = Object.fromEntries(FC_SPREADS.map((s) => [s.key, s.label]));

  const byLabel = (group: Record<string, string>) => {
    const out: Record<string, { period_date: string; value: number }[]> = {};
    for (const [code, label] of Object.entries(group)) {
      out[label] = data[code] ?? [];
    }
    return out;
  };
  const depLadder = byLabel(DEP_MATURITY);


  // ---- the brief's computed vitals -----------------------------------------
  const pts = (code: string) =>
    (data[code] ?? []).map((r) => ({ period: r.period_date, value: r.value }));

  const policyS = pts("TP.PY.P02.1H");                 // daily
  const fundS = pts("TP.APIFON4");                     // daily
  const depS = pts("TP.TRY.MT06");                     // weekly survey
  const loanS = pts("TP.KTF17");                       // weekly survey
  const spreadS = spread.map((r) => ({ period: r.period, value: r.value })); // weekly
  const usdS = pts("TP.DK.USD.A");                     // daily

  const policyNow = lastVal(policyS);
  const policyYrAgo = valYearAgoByDate(policyS);
  const policyYoY = policyNow != null && policyYrAgo != null ? policyNow - policyYrAgo : null;
  const fundNow = lastVal(fundS);
  const fundGap = fundNow != null && policyNow != null ? fundNow - policyNow : null;
  const depNow = lastVal(depS);
  const dep13w = valAgo(depS, 13);
  const depD13 = depNow != null && dep13w != null ? depNow - dep13w : null;
  const loanNow = lastVal(loanS);
  const loan13w = valAgo(loanS, 13);
  const loanD13 = loanNow != null && loan13w != null ? loanNow - loan13w : null;
  const spreadNow = lastVal(spreadS);
  const usdNow = lastVal(usdS);
  const usdYrAgo = valYearAgoByDate(usdS);
  const usdYoY =
    usdNow != null && usdYrAgo != null && usdYrAgo > 0 ? (usdNow / usdYrAgo - 1) * 100 : null;

  const recMonth = monthLabel(latestPeriod(...Object.values(data)));

  const pp = (v: number) => signedPp(v, 2);

  // ---- pass-through: the current policy cycle, found from the series -------
  // Base = the policy rate just before the cycle's first move; each bank rate's
  // change since then against the policy rate's (lib/pass-through.ts).
  const PASS_RATES: Record<string, { code: string; label: string }> = {
    DEP: { code: "TP.TRY.MT06", label: "TL deposits" },
    COM: { code: "TP.KTF17", label: "Commercial loans" },
    CON: { code: "TP.KTFTUK", label: "Consumer loans" },
    HOU: { code: "TP.KTF12", label: "Housing loans" },
  };
  const cycle = policyCycle(policyS.filter((r): r is { period: string; value: number } => r.value != null));
  const passSeries = Object.fromEntries(
    Object.entries(PASS_RATES).map(([k, r]) => [k, pts(r.code).filter((x): x is { period: string; value: number } => x.value != null)]),
  );
  const pass = cycle ? passThrough(cycle, passSeries) : [];
  const passRows = cycle ? sinceBase(cycle, policyS.filter((r): r is { period: string; value: number } => r.value != null), passSeries) : [];
  const passLabels = { POLICY: "Policy rate", ...Object.fromEntries(Object.entries(PASS_RATES).map(([k, r]) => [k, r.label])) };
  const policyMove = cycle ? cycle.latest.value - cycle.base.value : null;
  const baseDate = cycle ? formatDateLabel(cycle.base.period, tx.locale) : null;
  const passMax = Math.max(100, ...pass.map((x) => Math.abs(x.ratio)));

  return (
    <SectorReport>
      <ReportHeader
        crumbs={[{ label: "Markets and macro" }, { label: "Rates" }]}
        title={tx("Rates")}
        description={tx("The policy rate and the central bank's funding, how bank deposit and loan pricing follows them, the margin between the two, and the lira. Daily central bank series and the weekly bank rate survey.")}
        record={<>{tx("Latest data: ")}<b className="font-normal text-foreground">{tx(recMonth)}</b>{tx(" · TCMB daily series and weekly rate survey")}</>}
      />
      <SectorContents
        sections={[
          { id: "overview", label: "Key indicators" },
          { id: "policy", label: "Policy and funding" },
          { id: "transmission", label: "Transmission" },
          { id: "spreads", label: "Spreads" },
          { id: "lira", label: "The lira" },
        ]}
        controls={<GlobalRangeSelector compact />}
      />
      <SectorMetrics>
        <Vital
          label={tx("Policy rate")}
          value={policyNow != null ? policyNow.toFixed(2) : "—"}
          unit="%"
          series={sparkWindow(policyS)}
          note={policyYoY != null ? tx("{0} on a year earlier. One-week repo.", { 0: pp(policyYoY) }) : tx("One-week repo.")}
        />
        <Vital
          label={tx("CBRT effective funding")}
          value={fundNow != null ? fundNow.toFixed(2) : "—"}
          unit="%"
          series={sparkWindow(fundS)}
          note={fundGap != null ? tx("{0} against the policy rate.", { 0: pp(fundGap) }) : undefined}
        />
        <Vital
          label={tx("TL deposit rate")}
          value={depNow != null ? depNow.toFixed(2) : "—"}
          unit="%"
          series={sparkWindow(depS)}
          note={depD13 != null ? tx("{0} over 13 weeks. All maturities, blended.", { 0: pp(depD13) }) : tx("All maturities, blended.")}
        />
        <Vital
          label={tx("Commercial loan rate")}
          value={loanNow != null ? loanNow.toFixed(2) : "—"}
          unit="%"
          series={sparkWindow(loanS)}
          note={loanD13 != null ? tx("{0} over 13 weeks.", { 0: pp(loanD13) }) : undefined}
        />
        <Vital
          label={tx("TL loan–deposit spread")}
          value={spreadNow != null ? spreadNow.toFixed(2) : "—"}
          unit="pp"
          series={sparkWindow(spreadS)}
          note={
            spreadNow != null
              ? tx(spreadNow >= 0
                  ? "Commercial loans, excluding overdrafts, price above deposits."
                  : "Deposits price above commercial loans, excluding overdrafts.")
              : undefined
          }
        />
        <Vital
          label={tx("USD / TRY")}
          value={usdNow != null ? usdNow.toFixed(2) : "—"}
          unit="₺"
          series={sparkWindow(usdS)}
          format="raw"
          note={
            usdYoY != null
              ? tx("{0}% on a year earlier.", { 0: `${usdYoY >= 0 ? "+" : "−"}${Math.abs(usdYoY).toFixed(1)}` })
              : undefined
          }
        />
      </SectorMetrics>

      <SectorSection
        id="policy"
        title={tx("Policy and funding")}
        description={tx("The rate corridor, and the channels through which the central bank drains lira from banks.")}
      >
        <SectorGrid>
          <TimeSeriesChart
            series={byLabel(RATE_CORRIDOR)}
            title={tx("Policy rate, overnight corridor and effective funding (%)")}
            yFormat="pct"
            decimals={2}
          />
          <TimeSeriesChart
            series={byLabel(STERIL)}
            title={tx("Sterilization by channel (TL bn)")}
            yFormat="raw"
            decimals={0}
          />
        </SectorGrid>
      </SectorSection>

      {/* No "policy cuts reach deposits first": that presumed an easing cycle.
          The description states the signed year-on-year move instead. */}
      <SectorSection
        id="transmission"
        title={tx("Transmission")}
        description={
          policyYoY != null
            ? tx("How bank pricing follows the policy rate, which is {0} on a year earlier. Deposit rates reprice within weeks, loan rates with a lag.", { 0: pp(policyYoY) })
            : tx("How bank pricing follows the policy rate. Deposit rates reprice within weeks, loan rates with a lag.")
        }
      >
        {cycle && policyMove != null && pass.length > 0 && (
          <SectorGrid columns={1}>
            <SectorPanel
              title={tx(cycle.direction < 0 ? "How much of the easing has reached bank rates" : "How much of the tightening has reached bank rates")}
              description={tx("The policy rate is {0} since {1}, over {2} moves. Each bar is a bank rate's change over the same span as a share of that move.", {
                0: pp(policyMove), 1: baseDate ?? "", 2: String(cycle.moves),
              })}
            >
              <div className="mt-2 grid gap-x-10 gap-y-3 sm:grid-cols-2" role="list">
                {pass.map((x) => {
                  const w = (Math.max(0, x.ratio) / passMax) * 100;
                  const ref = (100 / passMax) * 100;
                  return (
                    <div key={x.key} role="listitem" className="text-[13px]">
                      <div className="flex items-baseline justify-between gap-3">
                        <span className="text-foreground">{tx(PASS_RATES[x.key].label)}</span>
                        <span className="tabular-nums text-foreground">
                          <b className="font-semibold">{tx.locale === "tr" ? `%${x.ratio.toFixed(0)}` : `${x.ratio.toFixed(0)}%`}</b>
                          <span className="ml-2 text-muted-foreground">{tx(pp(x.delta))}</span>
                        </span>
                      </div>
                      <div className="relative mt-1 h-2.5 rounded-sm bg-[var(--muted)]">
                        <div className="absolute inset-y-0 left-0 rounded-sm bg-[var(--data)]" style={{ width: `${w}%` }} />
                        <div className="absolute -inset-y-1 w-px bg-foreground" style={{ left: `${ref}%` }} aria-hidden />
                      </div>
                    </div>
                  );
                })}
              </div>
              <p className="mt-3 text-[12px] leading-snug text-muted-foreground">
                {tx("The line marks 100%: the bank rate has moved as far as the policy rate. Weekly survey of new business rates; a share below zero means the rate moved the other way.")}
              </p>
            </SectorPanel>
            <SectorTrend
              data={passRows}
              seriesLabels={passLabels}
              title={tx("Change since {0}, pp", { 0: baseDate ?? "" })}
              description={tx("Policy rate and bank rates, each against its level when the cycle began.")}
              yFormat="raw"
              decimals={2}
              hero="POLICY"
              zeroLine
              height={240}
              mode="trend"
            />
          </SectorGrid>
        )}
        <ChartRow data={tsRows(byLabel(LENDING))} deltaPeriods={52} deltaLabel="52w">
          <TimeSeriesChart
            series={byLabel(LENDING)}
            title={tx("Loan and deposit rates (weekly survey, %)")}
            yFormat="pct"
            decimals={2}
          />
        </ChartRow>
        <ChartRow data={tsRows(depLadder)} deltaPeriods={52} deltaLabel="52w">
          <TimeSeriesChart
            series={depLadder}
            title={tx("TL deposit rates by maturity (weekly survey, %)")}
            yFormat="pct"
            decimals={2}
          />
        </ChartRow>
      </SectorSection>

      <SectorSection
        id="spreads"
        title={tx("Spreads")}
        description={tx("Commercial loan rates minus deposit rates, in lira and in foreign currency. Below zero, deposits cost more than commercial loans earn.")}
      >
        <SectorGrid>
          <TrendChart
            data={spread}
            seriesLabels={{ SPREAD: "Commercial (ex-overdraft) − deposit" }}
            title={tx("TL loan–deposit spread (pp)")}
            yFormat="pct"
            decimals={2}
            zeroLine
          />
          <TrendChart
            data={fcSpread}
            seriesLabels={fcSpreadLabels}
            title={tx("FC loan–deposit spread, USD and EUR (pp)")}
            yFormat="pct"
            decimals={2}
            zeroLine
          />
        </SectorGrid>
      </SectorSection>

      <SectorSection
        id="lira"
        title={tx("The lira")}
        description={tx("Central bank buying rates for the dollar and the euro, daily.")}
      >
        <SectorGrid columns={1}>
          <TimeSeriesChart
            series={byLabel(FX)}
            title={tx("USD / TRY and EUR / TRY")}
            yFormat="fx"
            decimals={2}
          />
        </SectorGrid>
      </SectorSection>

      <ReportDirectory
        title="Related"
        links={[
          { href: "/funding", title: "Funding and liquidity", description: "Deposits, liquidity and market risk" },
          { href: "/credit", title: "Credit", description: "Loan growth, mix and FX share" },
          { href: "/economy", title: "Economy", description: "Growth, inflation and the external balance" },
        ]}
      />
      <SectorFooter />
    </SectorReport>
  );
}
