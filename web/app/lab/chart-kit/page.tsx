import type { Metadata } from "next";
import { notFound } from "next/navigation";
import SectorTrend from "@/app/components/SectorTrend";
import SectorBreakdown from "@/app/components/SectorBreakdown";
import { ReportHeader, SectorGrid, SectorReport, SectorSection } from "@/app/components/sector-report";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Chart kit review", robots: { index: false, follow: false } };

/** Synthetic monthly series: a design-review fixture, never real figures. */
function series(code: string, start: number, drift: number, wobble: number, n = 37) {
  return Array.from({ length: n }, (_, i) => {
    const m = 9 + i;
    const period = `${2023 + Math.floor(m / 12)}-${String((m % 12) + 1).padStart(2, "0")}`;
    return { period, bank_type_code: code, value: Number((start + drift * i + wobble * Math.sin(i / 3)).toFixed(2)) };
  });
}

export default function ChartKitReview() {
  // The kit is reviewed locally with synthetic data; it is not a public route.
  if (process.env.NODE_ENV !== "development") notFound();
  const groups = ["10001", "10003", "10004", "10005", "10006"];
  const labels: Record<string, string> = { "10001": "Sector", "10003": "State", "10004": "Domestic private", "10005": "Foreign", "10006": "Participation" };
  return (
    <SectorReport>
      <ReportHeader crumbs={[{ label: "Lab" }, { label: "Chart kit" }]} title="Chart kit review"
        description="Synthetic series for reviewing type, alignment and interaction. Not real figures." />
      <SectorSection id="trends" title="Trend cards" description="Single series, two series and a reference line.">
        <SectorGrid columns={2} ratio="balanced">
          <SectorTrend data={series("10001", 3.6, -0.02, 0.4)} seriesLabels={{ "10001": "Sector" }} yFormat="pct" decimals={2}
            title="NPL ratio" deltaPeriods={12} deltaLabel="12m" height={260} source="%, monthly · non-performing ÷ total loans · BDDK monthly bulletin" />
          <SectorTrend data={[...series("10001", 30, -0.3, 3), ...series("CPI", 60, -0.9, 1)]} hero="10001"
            seriesLabels={{ "10001": "Sector ROE", CPI: "CPI 12m avg" }} yFormat="pct" decimals={1}
            title="Return on equity and inflation" description="Sector ROE is below average inflation." deltaPeriods={12} deltaLabel="12m" height={260} />
          <SectorTrend data={series("10001", 4.4, 0.02, 0.5)} seriesLabels={{ "10001": "Sector" }} yFormat="pct" decimals={2}
            title="Net interest margin" deltaPeriods={12} deltaLabel="12m" height={260} />
          <SectorTrend data={series("10001", 78, 0.25, 2)} seriesLabels={{ "10001": "Sector" }} yFormat="pct" decimals={1}
            title="Loan / deposit" deltaPeriods={12} deltaLabel="12m" height={260} references={[{ value: 100, label: "Loans equal deposits" }]} />
        </SectorGrid>
      </SectorSection>
      <SectorSection id="groups" title="Bank groups" description="Rail layout and facets.">
        <SectorTrend data={groups.flatMap((g, i) => series(g, 15 + i * 2, 0.05 * (i - 2), 1 + i / 2))} seriesLabels={labels}
          yFormat="pct" decimals={1} title="Capital adequacy by bank group" deltaPeriods={12} deltaLabel="12m"
          references={[{ value: 12, label: "BDDK target" }]} />
        <SectorTrend mode="groups" data={groups.flatMap((g, i) => series(g, 15 + i * 2, 0.05 * (i - 2), 1 + i / 2))} seriesLabels={labels}
          yFormat="pct" decimals={1} title="Capital adequacy, group by group" deltaPeriods={12} deltaLabel="12m" />
      </SectorSection>
      <SectorSection id="breakdown" title="Breakdown" description="Ranking sorted largest first.">
        <SectorGrid>
          <SectorBreakdown title="Asset composition" mode="ranking" format="trn" series={[{ key: "amount", label: "Amount" }]}
            data={[{ id: "a", label: "Loans", values: { amount: 18_000_000 } }, { id: "b", label: "Securities", values: { amount: 2_400_000 } }, { id: "c", label: "Cash and central bank", values: { amount: 2_900_000 } }]} />
          <SectorBreakdown title="Funding composition" mode="ranking" format="trn" series={[{ key: "amount", label: "Amount" }]}
            data={[{ id: "a", label: "Deposits", values: { amount: 19_000_000 } }, { id: "b", label: "Debt securities and subordinated debt", values: { amount: 1_400_000 } }, { id: "c", label: "Equity", values: { amount: 2_100_000 } }]} />
        </SectorGrid>
      </SectorSection>
    </SectorReport>
  );
}
