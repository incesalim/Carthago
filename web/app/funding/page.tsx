import {
  SectorReport,
  SectorHeader,
  SectorContents,
  SectorMetrics,
  SectorOpening,
  SectorGrid,
  SectorSection,
  SectorDirectory,
  SectorFooter,
} from "@/app/components/sector-report";
/**
 * Funding and liquidity — the chapter that merges Deposits, Liquidity and the
 * repricing gap from Market Risk (redesign plan, phase 5). It keeps seven
 * figures: deposit growth nominal and real by group, dollarisation, TL and FC
 * loan/deposit for public and private banks, LCR and NSFR, the demand-deposit
 * share, net CBRT funding and the one-year repricing gap. Everything else stays
 * on the three detail pages, which are this chapter's reference layer.
 */
import { readAsOf } from "@/app/lib/as-of-server";
import { groupShares, shareMove } from "@/app/lib/group-share";
import { signed } from "@/app/lib/prose";
import { shiftMonth } from "@/app/lib/as-of";
import { metricChange, pct } from "@/app/lib/overview";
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
import { Vital } from "@/app/components/desk";
import { lastVal, monthLabel } from "@/app/lib/desk";
import { LDR_WEEKLY_TL } from "@/app/lib/ldr";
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

function weekLabel(p: string | null | undefined, withYear = true): string {
  const m = p ? /^\d{4}-\d{2}-(\d{2})/.exec(p) : null;
  return m ? `${m[1]} ${monthLabel(p, withYear)}` : monthLabel(p, withYear);
}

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

/** Trailing ~year of points (sparkline window for weekly and daily cadences). */
function lastYearWindow<T extends { period: string }>(s: T[]): T[] {
  const last = s.at(-1)?.period;
  if (!last) return s;
  const d = new Date(last);
  d.setUTCDate(d.getUTCDate() - 364);
  const cut = d.toISOString().slice(0, 10);
  return s.filter((r) => r.period >= cut);
}

/** '2026Q1' or '2026-03…' → 'Q1 2026'. */
function quarterLabel(p: string | null | undefined): string {
  if (!p) return "latest quarter";
  const q = /^(\d{4})Q([1-4])$/.exec(p);
  if (q) return `Q${q[2]} ${q[1]}`;
  const m = /^(\d{4})-(\d{2})/.exec(p);
  return m ? `Q${Math.ceil(Number(m[2]) / 3)} ${m[1]}` : "latest quarter";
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

export default async function FundingPage({ searchParams }: { searchParams: Promise<{ asof?: string }> }) {
  // "Data as of": set the month for this request before anything is read.
  const asOf = await readAsOf(searchParams);
  const tx = await getText();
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
  const realSeries = realVsNominal.filter((r) => r.bank_type_code === "REAL");
  const dShare = demandShare(depSector, demandParts);
  const dollSector = dollarization.filter((r) => r.bank_type_code === "SECTOR");
  const tlLdrPub = tlLtd.filter((r) => r.bank_type_code === "PUBLIC");
  const tlLdrPriv = tlLtd.filter((r) => r.bank_type_code === "PRIVATE");
  const lcrS = liqRatios.filter((r) => r.bank_type_code === "LCR");
  const nsfrS = liqRatios.filter((r) => r.bank_type_code === "NSFR");
  // APIFON3 is million TL; the chart's "bn" format divides by 1000.
  const netFunding = (evds["TP.APIFON3"] ?? []).map((r) => ({
    period: r.period_date,
    bank_type_code: "NETFUND",
    value: r.value,
  }));
  const netFundingBn = netFunding.map((r) => ({ period: r.period, value: r.value / 1000 }));

  const depYoYNow = lastVal(yoySector);
  const realNow = lastVal(realSeries);
  const dollNow = lastVal(dollSector);
  const dShareNow = lastVal(dShare);
  const pubNow = lastVal(tlLdrPub);
  const privNow = lastVal(tlLdrPriv);
  const lcrNow = lastVal(lcrS);
  const nsfrNow = lastVal(nsfrS);
  const fundNow = lastVal(netFundingBn);
  const gapNow = lastVal(gap1y);
  const auditQ = quarterLabel(lcrS.at(-1)?.period ?? liqRatios.at(-1)?.period);
  const recWeek = weekLabel(depSector.at(-1)?.period);

  // ---- what changed — computed lines at the chapter's month ----------------
  // Weekly and quarterly series: no "months in a row" runs, each line is the
  // change against the same month a year earlier.
  // At the latest view the weekly bulletin runs past the monthly calendar that
  // sets asOf.month, so the chapter month is the last weekly print's month.
  const chapterMonth = (asOf && asOf.month !== asOf.latest ? asOf.month : null) ?? depSector.at(-1)?.period.slice(0, 7) ?? "";
  const compare12 = shiftMonth(chapterMonth, -12);
  const changes = chapterMonth
    ? [
        metricChange("Deposit growth, 52w", yoySector, chapterMonth, compare12, 1, tx, false),
        metricChange("FC share of deposits", dollSector, chapterMonth, compare12, 1, tx, false),
        metricChange("Demand share", dShare, chapterMonth, compare12, 1, tx, false),
        metricChange("TL loan / deposit, private banks", tlLdrPriv, chapterMonth, compare12, 1, tx, false),
        metricChange("LCR", lcrS, chapterMonth, compare12, 0, tx, false),
      ].filter((c): c is NonNullable<typeof c> => c != null)
    : [];

  return (
    <SectorReport>
      <SectorHeader
        asOf={asOf}
        sector="funding"
        record={
          <>
            {tx("Latest data: ")}
            <b className="font-normal text-foreground">{tx("week ending {0}", { 0: recWeek })}</b>
            {" · "}
            {tx(auditQ)}
            {tx(" filings + weekly")}
          </>
        }
        observations={[
          { cadence: "weekly", role: "current", asOf: depSector.at(-1)?.period, window: "52w context", basis: "BDDK weekly bulletin" },
          { cadence: "daily", role: "current", asOf: netFundingBn.at(-1)?.period, basis: "TCMB net funding balance" },
          { cadence: "quarterly", role: "audited", asOf: auditQ, basis: "BRSA LCR, NSFR and repricing filings" },
        ]}
      />
      <SectorContents
        sections={[
          { id: "overview", label: "Key indicators" },
          { id: "changes", label: "What changed" },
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
      <SectorOpening>
        <SectorMetrics>
          <Vital
            label={tx("Deposit growth, 52w")}
            value={depYoYNow != null ? depYoYNow.toFixed(1) : "—"}
            unit="%"
            series={lastYearWindow(yoySector)}
            decimals={1}
            note={realNow != null ? <>{tx("{0} in real terms", { 0: fmtPct(realNow) })}</> : undefined}
            observation={{ cadence: "weekly", role: "current", asOf: yoySector.at(-1)?.period, window: "52w context", basis: "BDDK weekly bulletin, sector" }}
          />
          <Vital
            label={tx("FC share of deposits")}
            value={dollNow != null ? dollNow.toFixed(1) : "—"}
            unit="%"
            series={lastYearWindow(dollSector)}
            decimals={1}
            observation={{ cadence: "weekly", role: "current", asOf: dollSector.at(-1)?.period, window: "52w context", basis: "FX deposits ÷ total deposits, sector" }}
          />
          <Vital
            label={tx("Demand share")}
            value={dShareNow != null ? dShareNow.toFixed(1) : "—"}
            unit="%"
            series={lastYearWindow(dShare)}
            decimals={1}
            observation={{ cadence: "weekly", role: "current", asOf: dShare.at(-1)?.period, window: "52w context", basis: "Demand deposits ÷ total deposits, sector" }}
          />
          <Vital
            label={tx("{0} — private", { 0: LDR_WEEKLY_TL.label })}
            value={privNow != null ? privNow.toFixed(1) : "—"}
            unit="%"
            series={lastYearWindow(tlLdrPriv)}
            decimals={1}
            note={pubNow != null ? <>{tx("Public banks {0}", { 0: fmtPct(pubNow) })}</> : undefined}
            observation={{ cadence: "weekly", role: "current", asOf: tlLdrPriv.at(-1)?.period, window: "52w context", basis: LDR_WEEKLY_TL.basis }}
          />
          <Vital
            label={tx("LCR")}
            value={lcrNow != null ? lcrNow.toFixed(0) : "—"}
            unit="%"
            series={lcrS.slice(-13)}
            decimals={0}
            note={nsfrNow != null ? <>{tx("NSFR {0} · audited {1}", { 0: fmtPct(nsfrNow, 0), 1: auditQ })}</> : undefined}
            observation={{ cadence: "quarterly", role: "audited", asOf: lcrS.at(-1)?.period, basis: "BRSA filings, asset-weighted median of reporting banks" }}
          />
          <Vital
            label={tx("Net CBRT funding")}
            value={fundNow != null ? fundNow.toFixed(0) : "—"}
            unit={tx.locale === "tr" ? "milyar ₺" : "₺bn"}
            series={lastYearWindow(netFundingBn)}
            format="raw"
            decimals={0}
            note={
              fundNow != null ? (
                <>
                  {tx(
                    fundNow >= 0
                      ? "The system has a TL surplus; banks place the excess at the CBRT."
                      : "The system has a TL shortage; banks borrow from the CBRT.",
                  )}
                </>
              ) : undefined
            }
            observation={{ cadence: "daily", role: "current", asOf: netFundingBn.at(-1)?.period, basis: "TCMB net funding balance" }}
          />
        </SectorMetrics>
      </SectorOpening>

      <SectorSection
        id="changes"
        title={tx("What changed")}
        description={tx("Computed from the weekly bulletin for {0}.", { 0: monthLabel(chapterMonth) })}
      >
        {changes.length === 0 ? (
          <p className="text-[14px] text-muted-foreground">{tx("No published observations in the selected period.")}</p>
        ) : (
          <ul className="divide-y divide-hair border-y border-hair">
            {changes.map((c) => (
              <li key={c.label} className="py-2.5 text-[15px] leading-relaxed text-foreground">
                <strong className="font-semibold">{c.label}</strong> {c.text}
              </li>
            ))}
          </ul>
        )}
      </SectorSection>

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
            zeroLine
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
        description={tx("Who holds the sector's deposits: each ownership group's share, weekly since the bulletin began. Development and investment banks take no deposits and are left out.")}
      >
        <SectorGrid columns={1}>
          <SectorTrend
            data={depShares}
            seriesLabels={depShareLabels}
            title={tx("Share of sector deposits by bank group")}
            description={
              depShareMover
                ? tx("{0} banks' share moved most over 52 weeks: {1} pp, to {2}.", {
                    0: tx(WEEKLY_BANK_TYPE_LABELS[depShareMover.c]),
                    1: signed(depShareMover.m.now - depShareMover.m.then, (x) => x.toFixed(1)),
                    2: fmtPct(depShareMover.m.now),
                  })
                : tx("Each group's deposits as a share of the sector, weekly.")
            }
            yFormat="pct"
            decimals={1}
            hero={WEEKLY_BANK_TYPES.STATE}
            deltaPeriods={52}
            deltaLabel="52w"
            height={240}
            mode="trend"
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
    </SectorReport>
  );
}
