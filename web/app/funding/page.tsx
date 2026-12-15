import { SectorContents, SectorGrid, SectorSection, SectorDirectory, SectorFooter } from "@/app/components/sector-report";
import { ChapterJourney, parseChapter } from "@/app/components/front/ChapterJourney";
import { CHAPTERS } from "@/app/components/front/chapters";
import { loadFrontSeries } from "@/app/lib/front-data";
import { asLocale } from "@/app/lib/findings";
import fs from "@/app/components/front/front.module.css";
import rs from "@/app/components/sector-report.module.css";
/**
 * Funding and liquidity — the chapter that merges Deposits, Liquidity and the
 * repricing gap from Market Risk (redesign plan, phase 5). It keeps seven
 * figures: deposit growth nominal and real by group, dollarisation, TL and FC
 * loan/deposit for public and private banks, LCR and NSFR, the demand-deposit
 * share, net CBRT funding and the one-year repricing gap. Everything else stays
 * on the three detail pages, which are this chapter's reference layer.
 */
import { readAsOf } from "@/app/lib/as-of-server";
import { groupShares, shareChange, shareMove } from "@/app/lib/group-share";
import { signed } from "@/app/lib/prose";
import { pct } from "@/app/lib/overview";
import { localizeMetadata } from "@/i18n/metadata";
import { getText } from "@/i18n/server";
import type { Metadata } from "next";
import Link from "next/link";
import {
  weeklySeries,
  weeklyGrowth,
  weeklyOwnershipRatio,
  weeklyDollarization,
  evdsMulti,
  WEEKLY_BANK_TYPES,
  WEEKLY_BANK_TYPE_LABELS,
  LIQ_OWNERSHIP_LABELS,
  LIQ_DOLLARIZATION_LABELS,
  type WeeklyRow,
  type TimeSeriesRow,
} from "@/app/lib/metrics";
import { sectorLiquidityRatios, AUDIT_LIQUIDITY_LABELS } from "@/app/lib/audit-ratios";
import { repricingGap1y } from "@/app/lib/market-risk";
import { lastVal, monthLabel } from "@/app/lib/desk";
import { GlobalRangeSelector } from "@/app/components/range-context";
import SectorTrend from "@/app/components/SectorTrend";
import { bankExternalBorrowing, latestOf } from "@/app/lib/external-position";
import { cpiYoYByMonth, nominalVsReal, REAL_TERMS_LABELS } from "@/app/lib/real-terms";

export const dynamic = "force-dynamic";

const pageMetadata: Metadata = {
  title: "Turkish Banks — Funding and Liquidity",
  description:
    "How Türkiye's banks fund themselves: deposit growth, dollarisation, loan-to-deposit, LCR and NSFR, CBRT funding and the repricing gap.",
  alternates: { canonical: "/funding" },
};

export async function generateMetadata(): Promise<Metadata> {
  return localizeMetadata(pageMetadata);
}

const MEVDUAT = "mevduat";
const DEPOSITS = "4.0.1";
const LOANS = { category: "krediler", item_id: "1.0.1" };
const DEMAND_PARTS = ["4.0.3", "4.0.6", "4.0.9"];

const fmtPct = (v: number | null | undefined, d = 1) => pct(v, d);

/** Demand deposits as a share of total deposits, paired by date and group. */
function demandShare(total: WeeklyRow[], parts: WeeklyRow[][]): TimeSeriesRow[] {
  const demand = new Map<string, number>();
  for (const rows of parts)
    for (const r of rows)
      if (r.value != null) demand.set(r.period, (demand.get(r.period) ?? 0) + r.value);
  return total.flatMap((r) => {
    const d = demand.get(r.period);
    return d == null || r.value == null || r.value === 0
      ? []
      : [{ period: r.period, bank_type_code: r.bank_type_code, value: (d * 100) / r.value }];
  });
}

const DETAIL_PAGES = [
  {
    href: "/deposits",
    title: "Deposit detail",
    body: "The four-week pace, balances by bank group, depositor structure, balance brackets, the maturity ladder by currency and customer, and the published monthly loan-to-deposit ratio.",
  },
  {
    href: "/liquidity",
    title: "Liquidity detail",
    body: "TL deposit growth for public and private banks, non-deposit funding, syndications and securitisation, repo collateral, liquidity by horizon, CBRT reserves and residents' FX savings.",
  },
  {
    href: "/market-risk",
    title: "Market risk detail",
    body: "The FX position against capital, the securities portfolio, the repricing ladder by bucket, rate scenarios and off-balance-sheet commitments.",
  },
];

export default async function FundingPage({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  // The opening reads its own series uncut (it needs the months after the view
  // date), so start it before the request's "Data as of" cut is set.
  const journeyP = loadFrontSeries({ measures: CHAPTERS.funding.measures });
  // "Data as of": set the month for this request before anything else is read.
  const asOf = await readAsOf(searchParams);
  const tx = await getText();
  const l = asLocale(tx.locale);
  const all = Object.values(WEEKLY_BANK_TYPES);
  const sector = [WEEKLY_BANK_TYPES.SECTOR];
  // Development & investment banks take almost no deposits, so their deposit
  // growth swings to −100% and stretches the shared axis (as on /deposits).
  const growthCodes = all.filter((c) => c !== WEEKLY_BANK_TYPES.DEV_INV);

  const [depSector, demandParts, yoyAll, tlLtd, fcLtd, dollarization, evds, liqRatios, gap1y, depLevelsAll] = await Promise.all([
    weeklySeries(MEVDUAT, DEPOSITS, "TOTAL", sector, 156),
    Promise.all(DEMAND_PARTS.map((id) => weeklySeries(MEVDUAT, id, "TOTAL", sector, 156))),
    weeklyGrowth(MEVDUAT, DEPOSITS, "TOTAL", 52, growthCodes, 104),
    weeklyOwnershipRatio(LOANS.category, LOANS.item_id, MEVDUAT, DEPOSITS, "TL"),
    weeklyOwnershipRatio(LOANS.category, LOANS.item_id, MEVDUAT, DEPOSITS, "FX"),
    weeklyDollarization(),
    evdsMulti(["TP.APIFON3"], 3),
    sectorLiquidityRatios(),
    repricingGap1y(),
    // Every group's deposits since the weekly bulletin began (2019-11), for shares.
    weeklySeries(MEVDUAT, DEPOSITS, "TOTAL", all, 380),
  ]);
  const frontSeries = await journeyP;
  const latestMonth = asOf?.latest ?? frontSeries.latest ?? "";
  const view = parseChapter(await searchParams, CHAPTERS.funding, frontSeries.months, latestMonth);
  const [cpiYoY, extBorrowing] = await Promise.all([cpiYoYByMonth(), bankExternalBorrowing()]);
  const rollBanks = latestOf(extBorrowing.rollover, "banks");
  const extShort = latestOf(extBorrowing.debt, "short");
  const extLong = latestOf(extBorrowing.debt, "long");
  const hasExternal = extBorrowing.rollover.length > 0 || extBorrowing.debt.length > 0;

  // Each bank group's share of sector deposits; the finding names the group
  // whose share moved most over 52 published weeks.
  // Development and investment banks take no deposits: the bulletin prints a
  // residual line for them that rounds to 0.0% every week, so they are left
  // out rather than drawn as a flat line at zero.
  const depGroups = all.filter((c) => c !== WEEKLY_BANK_TYPES.SECTOR && c !== WEEKLY_BANK_TYPES.DEV_INV);
  const depShares = groupShares(depLevelsAll, WEEKLY_BANK_TYPES.SECTOR).filter((r) => r.bank_type_code !== WEEKLY_BANK_TYPES.DEV_INV);
  const depShareLabels = Object.fromEntries(depGroups.map((c) => [c, WEEKLY_BANK_TYPE_LABELS[c]]));
  const depShareMover = depGroups
    .map((c) => ({ c, m: shareMove(depShares, c, 52) }))
    .filter((x): x is { c: (typeof depGroups)[number]; m: NonNullable<ReturnType<typeof shareMove>> } => x.m != null)
    .sort((a, b) => Math.abs(b.m.now - b.m.then) - Math.abs(a.m.now - a.m.then))[0];

  const yoySector = yoyAll.filter((r) => r.bank_type_code === WEEKLY_BANK_TYPES.SECTOR);
  const realVsNominal = nominalVsReal(yoySector, cpiYoY);
  const dShare = demandShare(depSector, demandParts);
  // APIFON3 is million TL; the chart's "bn" format divides by 1000.
  const netFunding = (evds["TP.APIFON3"] ?? []).map((r) => ({
    period: r.period_date,
    bank_type_code: "NETFUND",
    value: r.value,
  }));

  const gapNow = lastVal(gap1y);


  return (
    <main>
      <div className={fs.front} style={{ minHeight: 0 }}>
        <ChapterJourney spec={CHAPTERS.funding} fs={frontSeries} l={l} view={view} latest={latestMonth} />
      </div>
      <div data-sector-report data-chapter className={rs.report} style={{ minHeight: 0 }}>
<SectorContents front
        sections={[
          { id: "deposits", label: "Deposit growth" },
          { id: "mix", label: "Currency and maturity" },
          { id: "loan-deposit", label: "Loan-to-deposit" },
          { id: "buffers", label: "Liquidity buffers" },
          ...(hasExternal ? [{ id: "external", label: "External borrowing" }] : []),
          { id: "repricing", label: "Repricing gap" },
          { id: "bank-groups", label: "Bank groups" },
          { id: "reference", label: "More detail" },
        ]}
        controls={<GlobalRangeSelector compact />}
      />

<SectorSection
        id="deposits"
        title={tx("Deposit growth")}
        description={tx("Deposit growth over 52 weeks, nominal and deflated by CPI, and by bank group.")}
      >
        <SectorGrid columns={2} ratio="balanced">
          <SectorTrend
            data={realVsNominal}
            seriesLabels={REAL_TERMS_LABELS}
            deltaPeriods={52}
            deltaLabel="52w"
            yFormat="pct"
            decimals={1}
            zeroLine
            title={tx("Deposit growth — nominal and real")}
            description={tx("deposit growth 52w, %, weekly · nominal vs CPI-deflated")}
            height={320}
            mode="trend"
          />
          <SectorTrend
            data={yoyAll}
            seriesLabels={Object.fromEntries(growthCodes.map((c) => [c, WEEKLY_BANK_TYPE_LABELS[c]]))}
            metric="deposit_growth_52w"
            deltaPeriods={13}
            deltaLabel="13w"
            title={tx("Deposit growth by bank group")}
            description={tx("deposit growth 52w, %, weekly · development and investment banks excluded")}
            height={320}
            hero={WEEKLY_BANK_TYPES.SECTOR}
            mode="groups"
          />
        </SectorGrid>
      </SectorSection>

      <SectorSection
        id="mix"
        title={tx("Currency and maturity")}
        description={tx("The foreign-currency share of deposits and the share held on demand.")}
      >
        <SectorGrid columns={2} ratio="balanced">
          <SectorTrend
            data={dollarization}
            seriesLabels={LIQ_DOLLARIZATION_LABELS}
            deltaPeriods={52}
            deltaLabel="52w"
            yFormat="pct"
            decimals={1}
            hero="SECTOR"
            title={tx("Deposit dollarization — FC share of deposits")}
            description={tx("fc share of total deposits, %, weekly · sector / public / private")}
            height={320}
            mode="trend"
          />
          <SectorTrend
            data={dShare}
            seriesLabels={{ [WEEKLY_BANK_TYPES.SECTOR]: "Demand" }}
            deltaPeriods={52}
            deltaLabel="52w"
            yFormat="pct"
            decimals={1}
            title={tx("Demand share of total deposits")}
            description={tx("demand ÷ total deposits, %, weekly · sector")}
            height={320}
            mode="trend"
          />
        </SectorGrid>
      </SectorSection>

      <SectorSection
        id="loan-deposit"
        title={tx("Loan-to-deposit")}
        description={tx("Weekly TL and foreign-currency loan-to-deposit ratios for public and private banks.")}
      >
        <SectorGrid columns={2} ratio="balanced">
          <SectorTrend
            data={tlLtd}
            seriesLabels={LIQ_OWNERSHIP_LABELS}
            deltaPeriods={52}
            deltaLabel="52w"
            yFormat="pct"
            decimals={0}
            hero="PRIVATE"
            title={tx("TL loan / deposit — public vs private")}
            description={tx("TL loans / TL deposits, %, weekly · public and private banks")}
            height={320}
            mode="trend"
            references={[{ value: 100, label: tx("Loans equal deposits") }]}
          />
          <SectorTrend
            data={fcLtd}
            seriesLabels={LIQ_OWNERSHIP_LABELS}
            deltaPeriods={52}
            deltaLabel="52w"
            yFormat="pct"
            decimals={0}
            hero="PUBLIC"
            title={tx("FC loan / deposit — public vs private")}
            description={tx("fc loans ÷ fc deposits, %, weekly · public vs private")}
            height={320}
            mode="trend"
            references={[{ value: 100, label: tx("Loans equal deposits") }]}
          />
        </SectorGrid>
      </SectorSection>

      <SectorSection
        id="buffers"
        title={tx("Liquidity buffers")}
        description={tx("Audited LCR and NSFR, and the daily net funding position against the CBRT.")}
      >
        <SectorGrid columns={2} ratio="balanced">
          <SectorTrend
            data={liqRatios.filter((row) => row.bank_type_code !== "LEV")}
            seriesLabels={{ LCR: AUDIT_LIQUIDITY_LABELS.LCR, NSFR: AUDIT_LIQUIDITY_LABELS.NSFR }}
            deltaPeriods={4}
            deltaLabel="4q"
            yFormat="pct"
            decimals={0}
            title={tx("Liquidity coverage and stable funding")}
            description={tx("LCR and NSFR, %, quarterly · regulatory minimum 100%")}
            height={320}
            hero="LCR"
            mode="trend"
            references={[{ value: 100, label: tx("Regulatory minimum") }]}
          />
          <SectorTrend
            data={netFunding}
            seriesLabels={{ NETFUND: "Net funding" }}
            yFormat="bn"
            decimals={0}
            zeroLine
            title={tx("Net CBRT funding")}
            description={tx("Above zero, the system has a TL surplus placed at the CBRT; below zero, banks borrow the shortfall from the CBRT. ₺ bn, daily.")}
            height={320}
            mode="trend"
          />
        </SectorGrid>
      </SectorSection>

      {hasExternal && (
      <SectorSection
        id="external"
        title={tx("External borrowing")}
        description={tx("Banks fund part of their FX lending abroad, through syndicated loans, eurobonds and other borrowing. How much of what falls due is replaced, and how long the remaining debt runs, is the funding test TCMB's Financial Stability Report watches.")}
      >
        <SectorGrid columns={2}>
          {extBorrowing.rollover.length > 0 && (
            <SectorTrend
              data={extBorrowing.rollover}
              seriesLabels={{ banks: "Banks", other: "Other sectors" }}
              title={tx("External debt rollover ratio")}
              description={rollBanks
                ? tx("Banks {0}% in {1}. Above 100, new external borrowing more than replaced the debt that matured.", { 0: rollBanks.value.toFixed(0), 1: monthLabel(rollBanks.period) })
                : undefined}
              source={tx("Source: TCMB external debt rollover ratios (EVDS), loans · monthly · %")}
              yFormat="pct"
              decimals={0}
              references={[{ value: 100, label: tx("100%") }]}
              hero="banks"
              height={280}
              mode="trend"
            />
          )}
          {extBorrowing.debt.length > 0 && (
            <SectorTrend
              data={extBorrowing.debt}
              seriesLabels={{ long: "Long term", short: "Short term" }}
              title={tx("Banks' external loans and bonds")}
              description={extShort && extLong
                ? tx("{0}: ${1}bn long term, ${2}bn short term, by original maturity.", { 0: tx("Q{0} {1}", { 0: String(Math.ceil(Number(extLong.period.slice(5, 7)) / 3)), 1: extLong.period.slice(0, 4) }), 1: extLong.value.toFixed(1), 2: extShort.value.toFixed(1) })
                : undefined}
              source={tx("Source: TCMB private sector external loans and debt securities by borrower (EVDS) · quarterly · USD bn")}
              yFormat="raw"
              decimals={0}
              hero="long"
              height={280}
              mode="trend"
            />
          )}
        </SectorGrid>
      </SectorSection>
      )}

      <SectorSection
        id="repricing"
        title={tx("Repricing gap")}
        description={tx("Rate-sensitive assets minus liabilities repricing within one year, as a share of rate-sensitive assets. Below zero, liabilities reprice first. Participation banks that don't disclose the schedule are excluded.")}
      >
        <SectorGrid columns={1}>
          <SectorTrend
            data={gap1y}
            seriesLabels={{ SECTOR: "Sector (reporting banks)" }}
            title={tx("Repricing gap within one year")}
            description={gapNow != null ? tx("{0} of rate-sensitive assets in the latest filing", { 0: fmtPct(gapNow) }) : undefined}
            yFormat="pct"
            decimals={1}
            zeroLine
            height={280}
            mode="trend"
          />
        </SectorGrid>
      </SectorSection>

      <SectorSection
        id="bank-groups"
        title={tx("Bank groups")}
        description={tx("Which ownership groups are gaining or losing the sector's deposits, weekly. Development and investment banks take no deposits and are left out.")}
      >
        <SectorGrid columns={1}>
          <SectorTrend
                data={shareChange(depShares)}
                seriesLabels={depShareLabels}
                title={tx("Who gained share of sector deposits")}
                description={<>{depShareMover
                    ? tx("{0} banks' share moved most over 52 weeks: {1} pp, to {2}.", {
                        0: tx(WEEKLY_BANK_TYPE_LABELS[depShareMover.c]),
                        1: signed(depShareMover.m.now - depShareMover.m.then, (x) => x.toFixed(1)),
                        2: fmtPct(depShareMover.m.now),
                      })
                    : null}{" "}{(() => { const now = Object.keys(depShareLabels).map((c) => { const m = shareMove(depShares, c, 0); return m ? `${tx(WEEKLY_BANK_TYPE_LABELS[c])} ${fmtPct(m.now)}` : null; }).filter(Boolean).join(", "); return now ? tx("Each group's share of the sector against the same week a year earlier, in percentage points. Shares now: {0}.", { 0: now }) : null; })()}</>}
                yFormat="pp"
                decimals={1}
                hero={WEEKLY_BANK_TYPES.STATE}
                zeroLine
                height={380}
                plain
              />
        </SectorGrid>
      </SectorSection>

      <SectorSection
        id="reference"
        title={tx("More detail")}
        description={tx("The rest of the deposit, liquidity and market-risk series, on their own pages.")}
      >
        <ul className="grid gap-4 sm:grid-cols-3">
          {DETAIL_PAGES.map((p) => (
            <li key={p.href} className="border-t border-hair pt-3">
              <Link
                href={`${p.href}${asOf && asOf.month !== asOf.latest ? `?asof=${asOf.month}` : ""}`}
                className="text-[15px] font-semibold text-primary"
              >
                {tx(p.title)}
              </Link>
              <p className="mt-1 text-[14px] leading-relaxed text-muted-foreground">{tx(p.body)}</p>
            </li>
          ))}
        </ul>
      </SectorSection>

      <SectorDirectory sector="funding" asOf={asOf} />
      <SectorFooter />
      </div>
    </main>
  );
}
