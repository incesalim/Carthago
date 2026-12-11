/**
 * Non-Bank Financial Institutions — overview.
 *
 * BDDK-supervised non-bank sectors that compete with bank lending: financial
 * leasing, factoring, and financing companies (the credit-substitution group).
 * Data: app/lib/non-bank.ts (BDDK BultenAylikBdmk monthly bulletin). The
 * "Share of Banking" sub-page quantifies their penetration of bank business.
 */
import { localizeMetadata } from "@/i18n/metadata";
import { getText } from "@/i18n/server";
import type { Metadata } from "next";
import { getNonBankData, SECTORS, type SectorLatest } from "@/app/lib/non-bank";
import {
  Table,
  TableHeader,
  TableBody,
  TableRow,
  TableHead,
  TableCell,
  TableCellNum,
  toneFor,
} from "@/app/components/ui";
import { ChartRow, Vital } from "@/app/components/desk";
import {
  ReportDirectory,
  ReportHeader,
  SectorContents,
  SectorFooter,
  SectorMetrics,
  SectorPanel,
  SectorReport,
  SectorSection,
} from "@/app/components/sector-report";
import { lastVal, monthLabel, signedPp, valAgo } from "@/app/lib/desk";
import { GlobalRangeSelector } from "@/app/components/range-context";
import StackedArea, { type StackPoint } from "@/app/components/StackedArea";
import { nf } from "@/app/lib/chart-format";

export const dynamic = "force-dynamic";

const pageMetadata: Metadata = {
  title: "Turkish Non-Bank Financial Sector",
  description: "Türkiye's non-bank financial sector — leasing, factoring and financing companies and their size relative to banks.",
  alternates: { canonical: "/non-bank" },
};

export async function generateMetadata(): Promise<Metadata> {
  return localizeMetadata(pageMetadata);
}

const fmtTrn = (v: number | null) => (v == null ? "—" : `₺${nf(v / 1_000_000, 2)} trn`);
const fmtBn = (v: number | null) => (v == null ? "—" : `₺${nf(v / 1_000, 0)} bn`);
const fmtPct = (v: number | null, d = 1) => (v == null ? "—" : `${nf(v, d)}%`);

/** Wide StackedArea rows → long-form {period, bank_type_code, value} for ChartRow. */
function stackToLong(stack: StackPoint[]): { period: string; bank_type_code: string; value: number | null }[] {
  const out: { period: string; bank_type_code: string; value: number | null }[] = [];
  for (const row of stack) {
    for (const s of SECTORS) {
      const v = row[s.code];
      out.push({
        period: String(row.period),
        bank_type_code: s.code,
        value: typeof v === "number" ? v : null,
      });
    }
  }
  return out;
}

export default async function NonBankPage() {
  const tx = await getText();
  const d = await getNonBankData();

  // ---- the brief's computed vitals -----------------------------------------
  // Total non-bank assets per period = sum of the three sectors (Million TL).
  const totalAssets = d.sectorAssetsStack.map((r) => ({
    period: String(r.period),
    value: SECTORS.reduce((sum, s) => {
      const v = r[s.code];
      return sum + (typeof v === "number" ? v : 0);
    }, 0),
  }));
  const assetsNow = lastVal(totalAssets);
  const assetsAgo = valAgo(totalAssets, 12);
  const assetsYoY = assetsNow != null && assetsAgo != null && assetsAgo > 0 ? (assetsNow / assetsAgo - 1) * 100 : null;

  const assetShareSeries = (d.shareTrend["Share of sector assets"] ?? []).map((p) => ({
    period: p.period_date,
    value: p.value,
  }));
  const creditShareSeries = (d.shareTrend["Share of sector credit"] ?? []).map((p) => ({
    period: p.period_date,
    value: p.value,
  }));
  const assetShareNow = lastVal(assetShareSeries);
  const assetShareAgo = valAgo(assetShareSeries, 12);
  const assetShareD = assetShareNow != null && assetShareAgo != null ? assetShareNow - assetShareAgo : null;

  const largest = d.sectors.length > 0 ? d.sectors.reduce((a, b) => (b.assets > a.assets ? b : a)) : null;
  const largestShare = largest && d.nbfiAssets > 0 ? (100 * largest.assets) / d.nbfiAssets : null;
  const fastest =
    d.sectors
      .filter((s) => s.growthYoY != null)
      .sort((a, b) => (b.growthYoY as number) - (a.growthYoY as number))[0] ?? null;

  const stackLong = stackToLong(d.sectorAssetsStack);

  const vitals = (
    <>
      <Vital
        label={tx("Non-bank assets")}
        value={`₺${nf(d.nbfiAssets / 1_000_000, 2)}`}
        unit="trn"
        series={totalAssets.slice(-13)}
        format="trn"
        decimals={2}
        note={
          assetsYoY != null
            ? tx("{0}% on a year earlier. Leasing, factoring and financing combined.", { 0: `${assetsYoY >= 0 ? "+" : "−"}${nf(Math.abs(assetsYoY), 1)}` })
            : tx("Leasing, factoring and financing combined.")
        }
      />
      <Vital
        label={tx("Share of banking assets")}
        value={d.assetSharePct != null ? nf(d.assetSharePct, 2) : "—"}
        unit="%"
        series={assetShareSeries.slice(-13)}
        decimals={2}
        note={
          assetShareD != null
            ? tx("{0} over 12 months.", { 0: signedPp(assetShareD, 2) })
            : tx("Non-bank assets ÷ banking plus non-bank assets.")
        }
      />
      <Vital
        label={tx("Share of system credit")}
        value={d.creditSharePct != null ? nf(d.creditSharePct, 2) : "—"}
        unit="%"
        series={creditShareSeries.slice(-13)}
        decimals={2}
        note={tx("Lending book {0} against bank loans of {1}.", { 0: fmtTrn(d.nbfiCredit), 1: fmtTrn(d.bankCredit) })}
      />
      <Vital
        label={tx("Largest segment")}
        value={largestShare != null ? nf(largestShare, 0) : "—"}
        unit="%"
        note={largest ? tx("{0}: {1} of the sector’s assets.", { 0: tx(largest.label), 1: fmtBn(largest.assets) }) : undefined}
      />
      <Vital
        label={tx("Fastest growth, y/y")}
        value={fastest?.growthYoY != null ? nf(fastest.growthYoY, 1) : "—"}
        unit="%"
        note={fastest ? tx("{0}, assets against a year earlier.", { 0: tx(fastest.label) }) : undefined}
      />
    </>
  );

  return (
    <SectorReport>
      <ReportHeader
        crumbs={[{ label: "Markets and macro" }, { label: "Non-bank" }]}
        title={tx("Non-bank lenders")}
        description={tx("The BDDK-supervised companies that lend alongside banks: financial leasing, factoring and financing companies. How big they are, how fast they grow, and how much of the credit market they hold.")}
        record={
          d.hasData ? (
            <>{tx("Latest data: ")}<b className="font-normal text-foreground">{tx(monthLabel(d.asOfPeriod))}</b>{tx(" · BDDK monthly bulletin")}</>
          ) : undefined
        }
      />

      {!d.hasData ? (
        <SectorSection
          id="overview"
          title={tx("No data yet")}
          description={tx("The non-bank sector figures have not been loaded yet. This page fills in once the first monthly bulletin is in.")}
        >
          <div />
        </SectorSection>
      ) : (
        <>
          <SectorContents
            sections={[
              { id: "overview", label: "Key indicators" },
              { id: "size", label: "Size over time" },
              { id: "sectors", label: "By sector" },
              { id: "scope", label: "Scope and source" },
            ]}
            controls={<GlobalRangeSelector compact />}
          />
          <SectorMetrics>{vitals}</SectorMetrics>

          <SectorSection
            id="size"
            title={tx("Size over time")}
            description={tx("Total assets of each sector, stacked. Monthly from 2020, where the banking aggregate begins.")}
          >
            <ChartRow
              data={stackLong}
              labels={Object.fromEntries(SECTORS.map((s) => [s.code, s.label]))}
              deltaPeriods={12}
              deltaLabel="12m"
              fmt={(v) => `₺${nf(v / 1_000, 0)} bn`}
            >
              <StackedArea
                data={d.sectorAssetsStack}
                series={[
                  { key: "leasing", label: "Financial leasing" },
                  { key: "factoring", label: "Factoring" },
                  { key: "financing", label: "Financing cos." },
                ]}
                title={tx("Non-bank sector assets (₺ bn, stacked)")}
                yFormat="bn"
                colorKeys
              />
            </ChartRow>
          </SectorSection>

          <SectorSection
            id="sectors"
            title={tx("By sector")}
            description={tx("Snapshot at {0}. The lending book is each sector's financial assets at amortized cost: lease receivables, factoring receivables and financing loans. Growth compares total assets with a year earlier.", { 0: d.asOfLabel })}
          >
            <SectorPanel>
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>{tx("Sector")}</TableHead>
                    <TableHead className="text-right">{tx("Assets (₺ bn)")}</TableHead>
                    <TableHead className="text-right">{tx("Lending book (₺ bn)")}</TableHead>
                    <TableHead className="text-right">{tx("Equity (₺ bn)")}</TableHead>
                    <TableHead className="text-right">{tx("Assets, y/y")}</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {d.sectors.map((s: SectorLatest) => (
                    <TableRow key={s.code}>
                      <TableCell>{tx(s.label)}</TableCell>
                      <TableCellNum>{fmtBn(s.assets)}</TableCellNum>
                      <TableCellNum>{fmtBn(s.credit)}</TableCellNum>
                      <TableCellNum>{fmtBn(s.equity)}</TableCellNum>
                      {/* Growth column: green genuinely means "good" here. */}
                      <TableCellNum
                        tone={
                          s.growthYoY != null && s.growthYoY > 0
                            ? "positive"
                            : toneFor(s.growthYoY)
                        }
                      >
                        {fmtPct(s.growthYoY)}
                      </TableCellNum>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </SectorPanel>
          </SectorSection>

          <SectorSection id="scope" title={tx("Scope and source")}>
            <SectorPanel>
              <div className="max-w-[72ch] space-y-3 text-[14px] leading-relaxed text-muted-foreground">
                <p>{tx("This page covers the three sectors that substitute for bank credit. Asset-management companies, which buy problem loans from banks, and savings-finance companies are left out.")}</p>
                <p>{tx("Figures come from the BDDK monthly bulletin for non-bank financial institutions and reconcile to the sector totals the Financial Institutions Association publishes.")}</p>
              </div>
            </SectorPanel>
          </SectorSection>
        </>
      )}

      <ReportDirectory
        title="Related"
        links={[
          { href: "/non-bank/share-of-banking", title: "Share of banking", description: "How much of bank business these lenders hold" },
          { href: "/credit", title: "Credit", description: "The banks' own loan book" },
          { href: "/funds", title: "Funds", description: "Mutual and pension fund assets" },
        ]}
      />
      <SectorFooter />
    </SectorReport>
  );
}
