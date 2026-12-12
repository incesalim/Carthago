import type { Metadata } from "next";
import { notFound } from "next/navigation";
import SectorTrend from "@/app/components/SectorTrend";
import SectorBreakdown from "@/app/components/SectorBreakdown";
import TimeSeriesChart from "@/app/components/TimeSeriesChart";
import TrendChart from "@/app/components/TrendChart";
import SmallMultiplesTrend from "@/app/components/SmallMultiplesTrend";
import { Identity, WhereItStands } from "@/app/banks/[ticker]/BriefLayer";
import { BankTabs } from "@/app/banks/[ticker]/BankTabs";
import { GlobalRangeSelector } from "@/app/components/range-context";
import { PEER_FIELDS } from "@/app/lib/bank-brief";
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

/** Synthetic weekday series from 2025-01-01: daily rates beside monthly ones. */
function daily(start: number, drift: number, wobble: number, n = 300) {
  const out: { period_date: string; value: number }[] = [];
  const d = new Date(Date.UTC(2025, 0, 1));
  for (let i = 0; out.length < n; i++) {
    if (d.getUTCDay() % 6 !== 0) out.push({ period_date: d.toISOString().slice(0, 10), value: Number((start + drift * out.length + wobble * Math.sin(out.length / 20)).toFixed(2)) });
    d.setUTCDate(d.getUTCDate() + 1);
  }
  return out;
}
/** Synthetic weekly growth rates from 2025-08-22. */
function weekly(code: string, level: number, wobble: number, n = 68) {
  return Array.from({ length: n }, (_, i) => ({
    period: new Date(Date.UTC(2025, 7, 22 + 7 * i)).toISOString().slice(0, 10),
    bank_type_code: code,
    value: Number((level + wobble * Math.sin(i / 4)).toFixed(2)),
  }));
}
const monthly = (rows: { period: string; value: number }[]) => rows.map((r) => ({ period_date: `${r.period}-01`, value: r.value }));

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
      <SectorSection id="series" title="Time series" description="Economy and rates charts: daily beside monthly, quarters.">
        <SectorGrid columns={2} ratio="balanced">
          <TimeSeriesChart title="Policy and loan rates" yFormat="pct" decimals={2} height={280} plain
            series={{ "Policy rate": daily(47.5, -0.03, 0.2), "Commercial loan rate": monthly(series("x", 55, -0.25, 1.5, 14)) }}
            source="% · TCMB EVDS" annotations={[{ period: "2025-03-20", label: "Rate cut" }]} />
          <TimeSeriesChart title="USD/TRY" yFormat="fx" decimals={2} height={280} plain
            series={{ "USD/TRY": daily(35.2, 0.025, 0.4) }} source="TRY per USD · TCMB EVDS" />
          <TrendChart title="Deposit share by bank group" yFormat="pct" decimals={1} height={280} plain
            data={groups.flatMap((g, i) => series(g, 20 + i * 4, 0.04 * (i - 2), 0.6))} seriesLabels={labels} source="% · BDDK" />
          <TrendChart title="Net income, quarterly" yFormat="raw" decimals={0} height={280} plain zeroLine
            data={series("10001", -20, 4, 30, 12).map((r) => ({ ...r, period: r.period }))} seriesLabels={{ "10001": "Sector" }} source="TRY bn · BDDK" />
        </SectorGrid>
      </SectorSection>
      <SectorSection id="bank" title="Bank page parts" description="Tabs strip, identity line and the peer strips.">
        <BankTabs ticker="GARAN" active="desk" controls={<GlobalRangeSelector compact />} />
        <Identity items={[{ k: "Branches", v: "812" }, { k: "Staff", v: "18,240" }, { k: "Largest disclosed shareholder", v: "BBVA 86.0%" }]} />
        <WhereItStands ctx={{ buffer: 4.6, realRoe: -2, filings: 40 }}
          stats={PEER_FIELDS.map((spec, i) => ({ spec, stat: { value: [16.6, 2.4, 26.7, 6.76, 38][i], median: [17.9, 2.9, 24.1, 5.2, 41][i], min: 0, max: [40, 9, 60, 20, 150][i], rank: [15, 8, 8, 6, 10][i], n: 23, universe: "deposit banks" } }))} />
      </SectorSection>
      <SectorSection id="multiples" title="Small multiples" description="Bank page: one bank against its peer band.">
        <SmallMultiplesTrend title="Profitability against peers" yFormat="pct" decimals={1} columns={3} independentScales
          seriesLabels={{ ROE: "Return on equity", NIM: "Net interest margin", CAR: "Capital adequacy" }} bandLabel="deposit banks"
          data={[...series("ROE", 30, -0.3, 3), ...series("NIM", 4, 0.03, 0.4), ...series("CAR", 17, 0.02, 0.6)]}
          bands={Object.fromEntries(["ROE", "NIM", "CAR"].map((c, k) => [c, series(c, [28, 4.2, 16][k], 0, 0.5).map((r) => ({ period: r.period, lo: r.value * 0.85, mid: r.value, hi: r.value * 1.15 }))]))} />
        <SmallMultiplesTrend title="Growth against a cap" yFormat="pct" decimals={1} columns={2} zeroLine oneInk
          seriesLabels={{ A: "Capped series A", B: "Capped series B" }} limitLabel="Cap" valueLabel="8-week growth"
          data={["A", "B"].flatMap((c, k) => weekly(c, [3.2, 4.4][k], [0.6, 1.2][k]))}
          limits={Object.fromEntries(["A", "B"].map((c, k) => [c, weekly(c, 0, 0).map((r, i) => ({ period: r.period, value: [i < 20 ? 4 : i < 50 ? 3 : 3.5, i < 30 ? 5 : 5.5][k] }))]))} />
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
