/**
 * Non-Bank → Share of Banking — how much of "banking business" the non-bank
 * credit sectors do. Three views:
 *   1. Asset share   — non-bank assets ÷ (banking + non-bank), KPI + trend.
 *   2. Credit share  — non-bank lending book ÷ (bank loans + non-bank), trend.
 *   3. Segment view  — each sector's lending book as a share of total bank loans.
 *
 * Same-source comparison (both BDDK bulletins, Million TL). Data: app/lib/non-bank.ts.
 */
import { localizeMetadata } from "@/i18n/metadata";
import { getText } from "@/i18n/server";
import type { Metadata } from "next";
import { getNonBankData, type Point } from "@/app/lib/non-bank";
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
import TimeSeriesChart from "@/app/components/TimeSeriesChart";

export const dynamic = "force-dynamic";

const pageMetadata: Metadata = {
  title: "Non-Bank Finance — Share of Banking",
  description: "How large Türkiye's leasing, factoring and financing sector is relative to total bank assets.",
  alternates: { canonical: "/non-bank/share-of-banking" },
};

export async function generateMetadata(): Promise<Metadata> {
  return localizeMetadata(pageMetadata);
}

const fmtTrn = (v: number | null) =>
  v == null ? "—" : `₺${new Intl.NumberFormat("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(v / 1_000_000)} trn`;
const nf2 = (v: number) =>
  new Intl.NumberFormat("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(v);
const fmtPct = (v: number | null, d = 2) =>
  v == null ? "—" : `${new Intl.NumberFormat("en-US", { minimumFractionDigits: d, maximumFractionDigits: d }).format(v)}%`;

/** {label → Point[]} trend map → long-form {period, bank_type_code, value} for ChartRow. */
function trendToLong(trend: Record<string, Point[]>): { period: string; bank_type_code: string; value: number | null }[] {
  const out: { period: string; bank_type_code: string; value: number | null }[] = [];
  for (const [label, points] of Object.entries(trend)) {
    for (const p of points) out.push({ period: p.period_date, bank_type_code: label, value: p.value });
  }
  return out.sort((a, b) => a.period.localeCompare(b.period));
}

export default async function ShareOfBankingPage() {
  const tx = await getText();
  const d = await getNonBankData();
  const maxSegShare = Math.max(0.01, ...d.sectors.map((s) => s.shareOfBankLoans ?? 0));

  // ---- the brief's computed vitals -----------------------------------------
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
  const creditShareNow = lastVal(creditShareSeries);
  const creditShareAgo = valAgo(creditShareSeries, 12);
  const creditShareD = creditShareNow != null && creditShareAgo != null ? creditShareNow - creditShareAgo : null;

  // The bank book expressed as a multiple of the non-bank lending book.
  const bankMultiple = d.nbfiCredit > 0 && d.bankCredit > 0 ? d.bankCredit / d.nbfiCredit : null;

  const topSegment =
    d.sectors
      .filter((s) => s.shareOfBankLoans != null)
      .sort((a, b) => (b.shareOfBankLoans as number) - (a.shareOfBankLoans as number))[0] ?? null;

  const shareLong = trendToLong(d.shareTrend);

  return (
    <SectorReport>
      <ReportHeader
        crumbs={[{ label: "Markets and macro" }, { label: "Non-bank", href: "/non-bank" }, { label: "Share of banking" }]}
        title={tx("Share of banking")}
        description={tx("How much of the banks' business the leasing, factoring and financing companies hold, by assets, by credit and segment by segment. Both sides come from BDDK bulletins in the same unit.")}
        record={
          d.hasData ? (
            <>{tx("Latest data: ")}<b className="font-normal text-foreground">{tx(monthLabel(d.asOfPeriod))}</b>{tx(" · BDDK monthly bulletins")}</>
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
              { id: "penetration", label: "Penetration over time" },
              { id: "segments", label: "By segment" },
              { id: "scope", label: "Scope and source" },
            ]}
            controls={<GlobalRangeSelector compact />}
          />
          <SectorMetrics>
            <Vital
              label={tx("Share of banking assets")}
              value={d.assetSharePct != null ? nf2(d.assetSharePct) : "—"}
              unit="%"
              series={assetShareSeries.slice(-13)}
              decimals={2}
              note={
                assetShareD != null
                  ? tx("{0} over 12 months. Non-bank assets ÷ banking plus non-bank assets.", { 0: signedPp(assetShareD, 2) })
                  : tx("Non-bank assets ÷ banking plus non-bank assets.")
              }
            />
            <Vital
              label={tx("Share of system credit")}
              value={d.creditSharePct != null ? nf2(d.creditSharePct) : "—"}
              unit="%"
              series={creditShareSeries.slice(-13)}
              decimals={2}
              note={
                creditShareD != null
                  ? tx("{0} over 12 months. Non-bank lending book ÷ bank loans plus that book.", { 0: signedPp(creditShareD, 2) })
                  : tx("Non-bank lending book ÷ bank loans plus that book.")
              }
            />
            <Vital
              label={tx("Non-bank lending book")}
              value={d.nbfiCredit > 0 ? `₺${nf2(d.nbfiCredit / 1_000_000)}` : "—"}
              unit="trn"
              note={
                bankMultiple != null
                  ? tx("Bank loans are {0}, {1} times this book.", { 0: fmtTrn(d.bankCredit), 1: bankMultiple.toFixed(0) })
                  : tx("Bank loans are {0}.", { 0: fmtTrn(d.bankCredit) })
              }
            />
            <Vital
              label={tx("Top segment vs bank loans")}
              value={topSegment?.shareOfBankLoans != null ? nf2(topSegment.shareOfBankLoans) : "—"}
              unit="%"
              note={topSegment ? tx("{0}, the largest lending book against bank loans.", { 0: tx(topSegment.label) }) : undefined}
            />
          </SectorMetrics>

          <SectorSection
            id="penetration"
            title={tx("Penetration over time")}
            description={tx("Non-bank share of the system, monthly. The asset share sets non-bank assets against banking plus non-bank assets. The credit share sets the non-bank lending book against bank loans plus that book, which is closer to what borrowers actually use.")}
          >
            <ChartRow
              data={shareLong}
              labels={{
                "Share of sector assets": "Sector assets",
                "Share of sector credit": "Sector credit",
              }}
              deltaPeriods={12}
              deltaLabel="12m"
              fmt={(v) => `${nf2(v)}%`}
            >
              <TimeSeriesChart
                series={d.shareTrend}
                title={tx("Non-bank share of banking (%)")}
                yFormat="pct"
                decimals={2}
                height={360}
              />
            </ChartRow>
          </SectorSection>

          <SectorSection
            id="segments"
            title={tx("By segment")}
            description={tx("Each sector's lending book as a share of total bank loans of {0} at {1}. Each one competes with a different slice of bank credit: leasing with equipment and investment loans, factoring with working-capital loans, financing companies with car and consumer loans.", { 0: fmtTrn(d.bankCredit), 1: d.asOfLabel })}
          >
            <SectorPanel description={tx("Bars are scaled to the largest segment.")}>
              <div className="space-y-3.5">
                {d.sectors.map((s) => {
                  const share = s.shareOfBankLoans;
                  return (
                    <div key={s.code} className="flex items-center gap-4">
                      <div className="w-40 shrink-0 text-[14px] text-foreground">{tx(s.label)}</div>
                      <div className="relative h-5 flex-1 overflow-hidden rounded-[4px] bg-muted">
                        {share != null && (
                          <div
                            className="absolute inset-y-0 left-0 rounded-[4px] bg-primary/75"
                            style={{ width: `${(share / maxSegShare) * 100}%` }}
                          />
                        )}
                      </div>
                      <div className="w-20 shrink-0 text-right text-[14px] font-medium tabular-nums text-foreground">
                        {fmtPct(share)}
                      </div>
                    </div>
                  );
                })}
              </div>
            </SectorPanel>
          </SectorSection>

          <SectorSection id="scope" title={tx("Scope and source")}>
            <SectorPanel>
              <div className="max-w-[72ch] space-y-3 text-[14px] leading-relaxed text-muted-foreground">
                <p>{tx("The comparison covers the three sectors that substitute for bank credit. Asset-management companies are left out because they complement banks rather than compete with them: they buy problem loans from banks instead of lending. Savings-finance companies are not in this BDDK bulletin. Including both would add about 0.8 points.")}</p>
              </div>
            </SectorPanel>
          </SectorSection>
        </>
      )}

      <ReportDirectory
        title="Related"
        links={[
          { href: "/non-bank", title: "Non-bank lenders", description: "Size and growth of each sector" },
          { href: "/credit", title: "Credit", description: "The banks' own loan book" },
          { href: "/funding", title: "Funding and liquidity", description: "How banks pay for their lending" },
        ]}
      />
      <SectorFooter />
    </SectorReport>
  );
}
