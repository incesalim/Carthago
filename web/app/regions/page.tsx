/**
 * Regions — banking by province, from BDDK FinTürk (`bddk_province_stats`).
 *
 * The site's first geographic view. One map, eight measures, five bank groups,
 * then how concentrated lending and deposits are in the three big cities over
 * time. Every figure is a quotient of published FinTürk columns; location is
 * the booking branch, which the page states beside the map.
 */
import type { Metadata } from "next";
import { localizeMetadata } from "@/i18n/metadata";
import { getText } from "@/i18n/server";
import { readAsOf } from "@/app/lib/as-of-server";
import {
  ReportDirectory,
  ReportHeader,
  SectorContents,
  SectorFooter,
  SectorGrid,
  SectorMetrics,
  SectorOpening,
  SectorReport,
  SectorSection,
} from "@/app/components/sector-report";
import { DataAsOf } from "@/app/components/DataAsOf";
import { Vital } from "@/app/components/desk";
import SectorTrend from "@/app/components/SectorTrend";
import { GlobalRangeSelector } from "@/app/components/range-context";
import { nf } from "@/app/lib/chart-format";
import { signed } from "@/app/lib/prose";
import { formatDateLabel } from "@/i18n/format";
import {
  CONCENTRATION_LABELS,
  REGION_GROUPS,
  concentrationSeries,
  concentrationTotals,
  provinceRowsAt,
  populationBreak,
  quarterName,
  regionPeriods,
  regionSectorSeries,
  yearEarlier,
  type RegionGroup,
} from "@/app/lib/regions";
import { RegionMap, type GroupData } from "./RegionMap";

export const dynamic = "force-dynamic";

const pageMetadata: Metadata = {
  title: "Turkish Banks — Banking by Province",
  description:
    "Where Türkiye's loans, deposits and bad loans sit: a province map of BDDK FinTürk data, by bank group, quarterly since 2007.",
  alternates: { canonical: "/regions" },
};

export async function generateMetadata(): Promise<Metadata> {
  return localizeMetadata(pageMetadata);
}

const toDate = (period: string) => `${period}-01`;

export default async function RegionsPage({ searchParams }: { searchParams: Promise<{ asof?: string }> }) {
  const asOf = await readAsOf(searchParams);
  const tx = await getText();
  const locale = tx.locale === "tr" ? "tr-TR" : "en-US";
  const pctText = (v: number | null | undefined, d = 1) =>
    v == null ? "—" : tx.locale === "tr" ? `%${nf(v, d, locale)}` : `${nf(v, d, locale)}%`;

  const periods = await regionPeriods();
  const latest = periods.at(-1) ?? null;
  const prior = latest ? yearEarlier(latest) : null;

  const [groupRows, loanTotals, depositTotals, sectorSeries] = await Promise.all([
    provinceRowsAt([latest, prior].filter((p): p is string => p != null)),
    concentrationTotals("sector", "loans_total"),
    concentrationTotals("sector", "deposits_total"),
    regionSectorSeries(),
  ]);

  const mapData = Object.fromEntries(
    REGION_GROUPS.map((g) => [
      g,
      {
        rows: groupRows.find((x) => x.period === latest && x.group === g)?.rows ?? [],
        prior: groupRows.find((x) => x.period === prior && x.group === g)?.rows ?? [],
      },
    ]),
  ) as Record<RegionGroup, GroupData>;

  const loanShare = concentrationSeries(loanTotals).map((r) => ({ ...r, period: toDate(r.period) }));
  const depositShare = concentrationSeries(depositTotals).map((r) => ({ ...r, period: toDate(r.period) }));
  const shareOf = (rows: typeof loanShare, code: string) => rows.filter((r) => r.bank_type_code === code);
  const istLoans = shareOf(loanShare, "IST");
  const istDeps = shareOf(depositShare, "IST");
  const at = (rows: { period: string; value: number | null }[], period: string | null) =>
    period ? rows.find((r) => r.period === toDate(period))?.value ?? null : null;

  const over100 = sectorSeries.map((r) => ({ period: toDate(r.period), value: r.over_100 }));
  const branchSeries = sectorSeries.map((r) => ({ period: toDate(r.period), value: r.branches }));
  const latestSeries = sectorSeries.at(-1);
  const popBreak = populationBreak(sectorSeries);
  const populationNote = popBreak
    ? tx(
        "BDDK divides this quarter's per-person figures by a population of {0} million, against up to {1} million in earlier quarters, apparently adults only. Compare provinces within this quarter, not with other quarters.",
        { 0: nf(popBreak.population / 1e6, 1, locale), 1: nf(popBreak.earlier / 1e6, 1, locale) },
      )
    : undefined;
  const priorSeries = prior ? sectorSeries.find((r) => r.period === prior) : undefined;

  const quarter = quarterName(latest);
  const quarterLabel = formatDateLabel(quarter, tx.locale);
  const ppChange = (now: number | null, then: number | null) =>
    now == null || then == null ? null : tx("{0} pp on a year earlier", { 0: signed(now - then, (x) => nf(x, 1, locale)) });

  if (!latest) {
    return (
      <SectorReport>
        <ReportHeader
          crumbs={[{ label: "Banking sector", href: "/" }, { label: "Regions" }]}
          title="Banking by province"
          description="Loans, deposits, bad loans and branches for each of Türkiye's 81 provinces, by bank group."
        />
        <SectorSection id="map" title={tx("Province map")}>
          <p className="text-[14px] text-muted-foreground">{tx("No published observations in the selected period.")}</p>
        </SectorSection>
        <SectorFooter />
      </SectorReport>
    );
  }

  return (
    <SectorReport>
      <ReportHeader
        crumbs={[{ label: "Banking sector", href: "/" }, { label: "Regions" }]}
        title="Banking by province"
        description="Loans, deposits, bad loans and branches for each of Türkiye's 81 provinces, by bank group."
        record={
          <>
            {tx("Latest data: ")}
            <b className="font-normal text-foreground">{quarterLabel}</b>
            {" · "}
            {tx("BDDK FinTürk, quarterly since 2007")}
          </>
        }
        observations={[{ cadence: "quarterly", role: "current", asOf: quarter, source: "BDDK FinTürk" }]}
      />
      {asOf && <DataAsOf path="/regions" month={asOf.month} latest={asOf.latest} months={asOf.months} cmp="yoy" compare={false} />}
      <SectorContents
        sections={[
          { id: "overview", label: "Key indicators" },
          { id: "map", label: "Province map" },
          { id: "concentration", label: "The three big cities" },
        ]}
        controls={<GlobalRangeSelector compact />}
      />

      <SectorOpening>
        <SectorMetrics>
          <Vital
            label={tx("İstanbul's share of loans")}
            value={at(istLoans, latest) != null ? nf(at(istLoans, latest)!, 1, locale) : "—"}
            unit="%"
            series={istLoans.slice(-13)}
            decimals={1}
            note={ppChange(at(istLoans, latest), at(istLoans, prior)) ?? undefined}
            observation={{ cadence: "quarterly", role: "current", asOf: quarter, basis: "Cash loans booked in İstanbul ÷ all cash loans, all banks" }}
          />
          <Vital
            label={tx("İstanbul's share of deposits")}
            value={at(istDeps, latest) != null ? nf(at(istDeps, latest)!, 1, locale) : "—"}
            unit="%"
            series={istDeps.slice(-13)}
            decimals={1}
            note={ppChange(at(istDeps, latest), at(istDeps, prior)) ?? undefined}
            observation={{ cadence: "quarterly", role: "current", asOf: quarter, basis: "Deposits collected in İstanbul ÷ all deposits, all banks" }}
          />
          <Vital
            label={tx("Provinces lending more than they collect")}
            value={latestSeries ? String(latestSeries.over_100) : "—"}
            unit={latestSeries ? tx("of {0}", { 0: String(latestSeries.provinces) }) : undefined}
            series={over100.slice(-13)}
            format="raw"
            decimals={0}
            note={
              priorSeries && latestSeries
                ? tx("{0} a year earlier", { 0: String(priorSeries.over_100) })
                : undefined
            }
            observation={{ cadence: "quarterly", role: "current", asOf: quarter, basis: "Provinces where cash loans exceed deposits, all banks" }}
          />
          <Vital
            label={tx("Domestic bank branches")}
            value={latestSeries?.branches != null ? nf(latestSeries.branches, 0, locale) : "—"}
            series={branchSeries.slice(-13)}
            format="raw"
            decimals={0}
            note={
              latestSeries?.branches != null && priorSeries?.branches != null
                ? tx("{0} on a year earlier", { 0: signed(latestSeries.branches - priorSeries.branches, (x) => nf(x, 0, locale)) })
                : undefined
            }
            observation={{ cadence: "quarterly", role: "current", asOf: quarter, basis: "Bank branches in Türkiye's 81 provinces, all banks" }}
          />
        </SectorMetrics>
      </SectorOpening>

      <SectorSection
        id="map"
        title={tx("Province map")}
        description={tx(
          "A loan or deposit counts in the province of the branch that books it. Large company loans are often booked at head-office branches, which lifts İstanbul and Ankara and lowers the rest; branches abroad are left off the map.",
        )}
      >
        <RegionMap data={mapData} quarter={quarterLabel} populationNote={populationNote} />
      </SectorSection>

      <SectorSection
        id="concentration"
        title={tx("The three big cities")}
        description={tx("Shares of all cash loans and of all deposits booked in İstanbul, Ankara and İzmir, all banks, quarterly.")}
      >
        <SectorGrid columns={2} ratio="balanced">
          <SectorTrend
            data={loanShare}
            seriesLabels={CONCENTRATION_LABELS}
            yFormat="pct"
            decimals={1}
            hero="IST"
            deltaPeriods={4}
            deltaLabel="4q"
            title={tx("Share of cash loans")}
            description={tx("% of all cash loans, by booking province · İstanbul {0} in {1}", { 0: pctText(at(istLoans, latest)), 1: quarterLabel })}
            height={300}
            mode="trend"
          />
          <SectorTrend
            data={depositShare}
            seriesLabels={CONCENTRATION_LABELS}
            yFormat="pct"
            decimals={1}
            hero="IST"
            deltaPeriods={4}
            deltaLabel="4q"
            title={tx("Share of deposits")}
            description={tx("% of all deposits, by collecting province · İstanbul {0} in {1}", { 0: pctText(at(istDeps, latest)), 1: quarterLabel })}
            height={300}
            mode="trend"
          />
        </SectorGrid>
      </SectorSection>

      <ReportDirectory
        title="Related sector analysis"
        links={[
          { href: "/credit", title: "Credit", description: "Loan growth, mix and pricing for the whole sector." },
          { href: "/funding", title: "Funding and liquidity", description: "Deposits, dollarisation, loan-to-deposit and liquidity buffers." },
          { href: "/asset-quality", title: "Asset quality", description: "Non-performing loans, staging and provisions." },
        ]}
      />
      <SectorFooter />
    </SectorReport>
  );
}
