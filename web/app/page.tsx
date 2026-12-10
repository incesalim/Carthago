import { SectorReport, SectorHeader, SectorContents, SectorOpening, SectorMetrics, SectorGrid, SectorSection, SectorDirectory, SectorFooter } from "@/app/components/sector-report";
import { localizeMetadata } from "@/i18n/metadata";
import { getText } from "@/i18n/server";
import Link from "next/link";
import {
  ratioCar,
  ratioLdr,
  ratioNim,
  ratioNpl,
  ratioRoe,
  totalAssets,
  weeklyGrowth,
  evdsSeries,
  BANK_TYPES,
  WEEKLY_BANK_TYPES,
  type TimeSeriesRow,
} from "@/app/lib/metrics";
import { bankSummaries } from "@/app/lib/audit";
import { BANK_COUNT } from "@/app/lib/bank_names";
import { cpiFromIndex, monthLabel } from "@/app/lib/desk";
import { realRate } from "@/app/lib/real-terms";
import { Vital } from "@/app/components/desk";
import SectorTrend from "@/app/components/SectorTrend";
import SectorBreakdown from "@/app/components/SectorBreakdown";
import { DataAsOf } from "@/app/components/DataAsOf";
import { GlobalRangeSelector } from "@/app/components/range-context";
import { sectorBalanceSheetStructure, sectorOperatingNetwork, operatingNetworkViews } from "@/app/lib/sector-overview";
import { availableMonths, compareMonth, cutAt, parseAsOf, parseCompare, valueAt } from "@/app/lib/as-of";
import { deltaNote, pct, signedPt, tile, whatChanged, type Tile } from "@/app/lib/overview";
import type { Metadata } from "next";

export const dynamic = "force-dynamic";

/**
 * The one number in our metadata that is a CLAIM about the data: how many banks
 * we hold audited filings for. It was typed as "32" and was still saying so at
 * 38 — the text Google indexes, wrong for months, because nothing computed it.
 *
 * `bankSummaries()` is the same source /banks counts its rows from, so the two
 * can't disagree. It's KV-cached (`cachedAll`), and if D1 is unreachable we fall
 * back to the compile-time universe rather than shipping a stale integer.
 */
async function auditedBankCount(): Promise<number> {
  try {
    return (await bankSummaries()).length || BANK_COUNT;
  } catch {
    return BANK_COUNT;
  }
}

export async function generateMetadata(): Promise<Metadata> {
  const tx = await getText();
  const n = await auditedBankCount();
  return localizeMetadata({
    // Absolute title bypasses the "· Carthago" template so the home page leads
    // with the target phrase. This is the page that competes for "Turkish
    // banking sector data".
    title: {
      absolute: "Turkish Banking Sector Data, Financials & Analytics — Carthago",
    },
    description: tx("Live data on Türkiye's banking sector: {0} banks' audited BRSA financials, BDDK aggregates, capital adequacy, NPLs, liquidity, profitability and macro context — updated every quarter, free.", {0: n}),
    keywords: [
      "Turkish banking sector",
      "Turkish banks data",
      "BDDK data",
      "BRSA bank financials",
      "Türkiye banking",
      "Turkish bank ratios",
      "capital adequacy",
      "non-performing loans",
    ],
    alternates: { canonical: "/" },
    openGraph: {
      title: "Turkish Banking Sector Data, Financials & Analytics",
      description: tx("{0} banks' audited BRSA financials, BDDK aggregates and macro context for Türkiye's banking sector — updated quarterly, free.", {0: n}),
      url: "https://carthago.app",
    },
  });
}

const datasetJsonLd = {
  "@context": "https://schema.org",
  "@type": "Dataset",
  name: "Turkish Banking Sector Data",
  description:
    "Quarterly audited financials for Türkiye's banks (balance sheet, income statement, capital, asset quality, liquidity, profitability) from BRSA reports, plus BDDK sector aggregates and macro context.",
  url: "https://carthago.app",
  keywords: ["Turkish banking sector", "BDDK", "BRSA", "bank financials", "Türkiye"],
  isAccessibleForFree: true,
  spatialCoverage: "Türkiye",
  creator: { "@type": "Organization", name: "Carthago", url: "https://carthago.app" },
};

// Weekly bulletin codes: total loans, the series /credit uses.
const KREDI = "krediler";
const TOTAL_LOANS = "1.0.1";


/**
 * The live overview (redesign phase 3, 2026-12-10).
 *
 * One month at a time: `?asof=YYYY-MM` reads the sector as it stood then,
 * `?cmp=prev` compares with the month before instead of a year ago. Every
 * series is cut at the month on the server BEFORE a figure or sentence is
 * computed, so the tiles, "What changed" and the chart titles describe exactly
 * what the charts draw. Interpretation lives nowhere: sentences are computed
 * (lib/overview.ts), and the chapters carry the depth.
 */
export default async function OverviewPage({
  searchParams,
}: {
  searchParams: Promise<{ asof?: string; cmp?: string }>;
}) {
  const tx = await getText();
  const params = await searchParams;
  const cmp = parseCompare(params.cmp);
  const sector = [BANK_TYPES.SECTOR];

  const [carAll, nplAll, nimAll, ldrAll, roeAll, assetsAll, loanGrowthAll, cpiRaw, bankCount, balanceStructure, operatingNetwork] = await Promise.all([
    ratioCar(sector),
    ratioNpl(sector),
    ratioNim(sector),
    ratioLdr(sector),
    ratioRoe(sector),
    totalAssets(sector),
    weeklyGrowth(KREDI, TOTAL_LOANS, "TOTAL", 52, [WEEKLY_BANK_TYPES.SECTOR], 520),
    evdsSeries("TP.TUKFIY2025.GENEL", 12),
    auditedBankCount(),
    sectorBalanceSheetStructure(),
    sectorOperatingNetwork(),
  ]);

  // The month: the reader's, if we hold it, else the newest Table 15 month.
  const months = availableMonths(nplAll);
  const latest = months.at(-1) ?? null;
  const requested = parseAsOf(params.asof);
  const month = requested && months.includes(requested) ? requested : latest;
  if (!month || !latest) {
    return <SectorReport><SectorHeader sector="overview" /><p className="py-10 text-muted-foreground">{tx("No published observations in the selected period.")}</p></SectorReport>;
  }
  const compare = compareMonth(month, cmp);
  const isLatest = month === latest;

  const cut = (rows: TimeSeriesRow[]) => cutAt(rows, month, (r) => r.period);
  const car = cut(carAll), npl = cut(nplAll), nim = cut(nimAll), ldr = cut(ldrAll), roe = cut(roeAll), assets = cut(assetsAll);
  const loanGrowth = cut(loanGrowthAll);
  const cpi = cpiFromIndex(
    (cpiRaw as { period_date: string; value: number | null }[])
      .filter((r): r is { period_date: string; value: number } => r.value != null),
  );
  const cpiAvg = cutAt(cpi.avg12, month, (r) => r.period);
  const cpiYoY = cutAt(cpi.yoy, month, (r) => r.period);

  // ---- tiles -----------------------------------------------------------------
  const tCar = tile(car, month, compare);
  const tNpl = tile(npl, month, compare);
  const tNim = tile(nim, month, compare);
  const tRoe = tile(roe, month, compare);
  const tLdr = tile(ldr, month, compare);
  const tLoans = tile(loanGrowth, month, compare);
  const roeReal = realRate(tRoe.value, valueAt(cpiAvg, month)?.value);
  const loansReal = realRate(tLoans.value, tLoans.period ? valueAt(cpiYoY, tLoans.period.slice(0, 7))?.value : null);
  const assetsNow = valueAt(assets, month);

  const changes = whatChanged({ npl, car, ldr, roe, cpiAvg, month, compare }, tx);

  // ---- chart titles: computed from the same cut rows the charts draw ----------
  // "Net interest margin: 3.07%, +0.57 pt against Oct 2025" — the tile's own
  // figures, so a chart title can never disagree with the tile above it.
  const heading = (label: string, t: Tile, decimals: number) =>
    t.value == null ? tx(label)
      : t.delta == null || t.comparePeriod == null ? tx("{0}: {1}", { 0: tx(label), 1: pct(t.value, decimals) })
        : tx("{0}: {1}, {2} against {3}", { 0: tx(label), 1: pct(t.value, decimals), 2: signedPt(t.delta, decimals), 3: monthLabel(t.comparePeriod) });
  const roeWithCpi: TimeSeriesRow[] = [
    ...roe,
    ...cpiAvg.filter((r) => r.value != null).map((r) => ({ period: r.period, bank_type_code: "CPI", value: r.value as number })),
  ];
  const network = operatingNetworkViews(operatingNetwork);

  return (
    <SectorReport>
      <SectorHeader sector="overview" record={<>
        {tx("{0} banks", { 0: bankCount })}
        {assetsNow?.value != null && <>{" · "}{tx("₺{0} trn assets", { 0: (assetsNow.value / 1_000_000).toFixed(1) })}</>}
        {" · "}{tx("BDDK monthly, weekly and audited data")}
      </>} />
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify({ ...datasetJsonLd, name: tx(datasetJsonLd.name), description: tx(datasetJsonLd.description), inLanguage: tx.locale }) }}
      />
      <DataAsOf path="/" month={month} latest={latest} months={months} cmp={cmp} />
      <SectorContents sections={[{ id: "overview", label: "Key indicators" }, { id: "changes", label: "What changed" }, { id: "trends", label: "Trends" }, ...(isLatest ? [{ id: "balance-sheet", label: "Balance sheet structure" }, { id: "operating-network", label: "Operating network" }] : [])]} controls={<GlobalRangeSelector compact />} />

      <SectorOpening><SectorMetrics>
        <Vital label={tx("Capital adequacy")} value={tCar.value != null ? tCar.value.toFixed(1) : "—"} unit="%" decimals={1}
          series={tCar.spark} note={deltaNote(tCar, 1, tx) ?? undefined} />
        <Vital label={tx("NPL ratio")} value={tNpl.value != null ? tNpl.value.toFixed(2) : "—"} unit="%"
          series={tNpl.spark} note={deltaNote(tNpl, 2, tx) ?? undefined} />
        <Vital label={tx("Net interest margin")} value={tNim.value != null ? tNim.value.toFixed(2) : "—"} unit="%"
          series={tNim.spark} note={deltaNote(tNim, 2, tx) ?? undefined} />
        <Vital label={tx("Return on equity")} value={tRoe.value != null ? tRoe.value.toFixed(1) : "—"} unit="%" decimals={1}
          series={tRoe.spark}
          note={[deltaNote(tRoe, 1, tx), roeReal != null ? tx("real {0}", { 0: pct(roeReal, 1) }) : null].filter(Boolean).join(" · ") || undefined} />
        <Vital label={tx("Loan / deposit")} value={tLdr.value != null ? tLdr.value.toFixed(1) : "—"} unit="%" decimals={1}
          series={tLdr.spark} note={deltaNote(tLdr, 1, tx) ?? undefined} />
        <Vital label={tx("Loan growth, y/y")} value={tLoans.value != null ? tLoans.value.toFixed(1) : "—"} unit="%" decimals={1}
          series={tLoans.spark}
          note={[tLoans.period ? tx("weekly, {0}", { 0: tLoans.period }) : null, loansReal != null ? tx("real {0}", { 0: pct(loansReal, 1) }) : null].filter(Boolean).join(" · ") || undefined} />
      </SectorMetrics></SectorOpening>

      <SectorSection id="changes" title={tx("What changed")} description={tx("Computed from the published series for {0}.", { 0: monthLabel(month) })}>
        {changes.length === 0
          ? <p className="text-[14px] text-muted-foreground">{tx("No published observations in the selected period.")}</p>
          : <ul className="divide-y divide-hair border-y border-hair">
              {changes.map((c) => <li key={c.label} className="py-2.5 text-[15px] leading-relaxed text-foreground">
                <strong className="font-semibold">{c.label}</strong>{" "}{c.text}
              </li>)}
            </ul>}
      </SectorSection>

      <SectorSection id="trends" title={tx("Trends")} description={tx("The sector's headline ratios up to {0}. Each chapter carries the detail.", { 0: monthLabel(month) })}>
        <SectorGrid columns={2} ratio="balanced">
          <SectorTrend data={npl} metric="npl_ratio" seriesLabels={{ [BANK_TYPES.SECTOR]: "Sector" }}
            title={heading("NPL ratio", tNpl, 2)} deltaPeriods={12} deltaLabel="12m" height={260} />
          <SectorTrend data={roeWithCpi} metric="roe" hero={BANK_TYPES.SECTOR}
            seriesLabels={{ [BANK_TYPES.SECTOR]: "Sector ROE", CPI: "CPI 12m avg" }}
            title={tx(roeReal == null ? "Return on equity and inflation" : roeReal < 0 ? "Return on equity is below average inflation" : "Return on equity is above average inflation")}
            deltaPeriods={12} deltaLabel="12m" height={260} />
          <SectorTrend data={nim} metric="nim" seriesLabels={{ [BANK_TYPES.SECTOR]: "Sector" }}
            title={heading("Net interest margin", tNim, 2)} deltaPeriods={12} deltaLabel="12m" height={260} />
          <SectorTrend data={ldr} metric="ldr" seriesLabels={{ [BANK_TYPES.SECTOR]: "Sector" }}
            title={heading("Loan / deposit", tLdr, 1)} deltaPeriods={12} deltaLabel="12m" height={260}
            references={[{ value: 100, label: "100% reference" }]} />
        </SectorGrid>
      </SectorSection>

      {isLatest ? <>
        <SectorSection id="balance-sheet" title={tx("Balance sheet structure")} description={tx("How the sector's assets and funding are distributed.")}>
          <SectorGrid>
            <SectorBreakdown title={tx("Asset composition")} data={balanceStructure.assets} series={[{ key: "amount", label: "Amount" }]}
              mode="ranking" format="trn" maxValue={balanceStructure.total ?? undefined} asOf={balanceStructure.period}
              source={tx("BDDK monthly balance sheet. Loans include non-performing balances and exclude expected loss allowances. Both charts use the same scale.")} />
            <SectorBreakdown title={tx("Funding composition")} data={balanceStructure.funding} series={[{ key: "amount", label: "Amount" }]}
              mode="ranking" format="trn" maxValue={balanceStructure.total ?? undefined} asOf={balanceStructure.period}
              source={tx("BDDK monthly balance sheet. Each side reconciles to its published total; the charts do not assign funding sources to individual assets.")} />
          </SectorGrid>
        </SectorSection>
        <SectorSection id="operating-network" title={tx("Operating network")} description={tx("Domestic distribution and the share of overseas branches within bank groups.")}>
          <SectorGrid>
            <SectorTrend data={network.history} seriesLabels={{ "2": "Domestic branches", "5": "ATMs", "6": "Domestic employees" }}
              title={tx("Branches, ATMs and employees")}
              description={tx("Common starting period: {0} = 100", { 0: network.basePeriod ?? "—" })}
              source={tx("BDDK monthly bulletin · counts indexed to a common starting month. Changes do not establish a causal link with digital banking.")}
              yFormat="raw" height={290} references={[{ value: 100, label: "Starting period" }]} />
            <SectorBreakdown title={tx("Overseas branches within bank groups")} data={network.overseas}
              series={[{ key: "1", label: "Loan share" }, { key: "2", label: "Asset share" }, { key: "3", label: "Deposit share" }]}
              mode="paired" format="pct" asOf={network.overseasPeriod}
              source={tx("BDDK published ratios. Each share uses its own bank group's corresponding total. Overseas subsidiaries are outside this branch measure.")} />
          </SectorGrid>
        </SectorSection>
      </> : (
        <p className="mt-6 text-[13px] text-faint">
          {tx("Balance sheet structure and the operating network are shown for the latest month only.")}{" "}
          <Link href="/" className="font-medium text-primary">{tx("Back to latest")}</Link>
        </p>
      )}

      <SectorDirectory />
      <SectorFooter />
    </SectorReport>
  );
}
