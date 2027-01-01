import { GlobalRangeSelector } from "@/app/components/range-context";
import { readAsOf } from "@/app/lib/as-of-server";
import { SectorContents, SectorSection, SectorDirectory, SectorFooter, SectorGrid, SectorPanel } from "@/app/components/sector-report";
/**
 * Market Risk tab — CAMELS "S" (Sensitivity to market risk). Homes spine S8
 * (the dashboard audit's P0). Per-bank §4 audit data aggregated "of reporting
 * banks": FX net open position and the interest-rate repricing gap.
 *
 * Securities mark-to-market (the third S-signal) is a documented fast-follow —
 * see web/app/lib/market-risk.ts.
 */
import { localizeMetadata } from "@/i18n/metadata";
import { getText } from "@/i18n/server";
import type { Metadata } from "next";
import { ChartCard } from "@/app/components/ui/chart-card";
import {
  Vital,
} from "@/app/components/desk";
import SectorTrend from "@/app/components/SectorTrend";
import SectorBalanceBridge from "@/app/components/SectorBalanceBridge";
import SectorBreakdown from "@/app/components/SectorBreakdown";
import StackedArea from "@/app/components/StackedArea";
import { marketRiskBulletinDetail } from "@/app/lib/sector-bddk-detail";
import BopFlowChart from "@/app/components/BopFlowChart";
import {
  fxNopToCapital,
  fxByCurrency,
  FX_CURRENCY_BARS,
  repricingGap1y,
  repricingLadder,
  niiSensitivity,
} from "@/app/lib/market-risk";
import Takeaway from "@/app/components/Takeaway";
import { marketRiskInsights } from "@/app/lib/insights";
import { seriesFinding } from "@/app/lib/chart-findings";
import { EconomyFrame, parseEconomy } from "@/app/components/front/EconomyFrame";
import { MARKET_RISK_SPEC, frontPts } from "@/app/lib/funding-detail-measures";
import { asLocale, type Pt } from "@/app/lib/findings";
import fs from "@/app/components/front/front.module.css";
import rs from "@/app/components/sector-report.module.css";
import { withLlmHeadline } from "@/app/lib/read-headlines";

export const dynamic = "force-dynamic";

const pageMetadata: Metadata = {
  title: "Turkish Banks — Market Risk (FX & Repricing)",
  description: "Market-risk profile of Türkiye's banks — FX net open position and interest-rate repricing gaps from BRSA disclosures.",
  alternates: { canonical: "/market-risk" },
};

export async function generateMetadata(): Promise<Metadata> {
  return localizeMetadata(pageMetadata);
}

const SECTOR = { SECTOR: "Sector (reporting banks)" };

// The ≤1y buckets of the repricing ladder, keyed by their display labels
// (market-risk.ts BUCKET_LABEL) — used to derive the ₺bn short-gap vital.

export default async function MarketRiskPage({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  // "Data as of": set the month for this request before anything is read.
  const asOf = await readAsOf(searchParams);
  const tx = await getText();
  const l = asLocale(tx.locale);
  const view = parseEconomy(await searchParams, MARKET_RISK_SPEC, asOf);
  const [nop, byCcy, gap1y, ladder, nii, bulletin] = await Promise.all([
    fxNopToCapital(),
    fxByCurrency(),
    repricingGap1y(),
    repricingLadder(),
    niiSensitivity(),
    marketRiskBulletinDetail(),
  ]);

  // "The Read" — deterministic, computed from the same series the charts show.
  const read = marketRiskInsights({ nop, gap1y }, tx.locale);

  // Largest single-currency net position, off the latest by-currency row.
  const ccyLast = byCcy.at(-1) ?? null;
  const ccyEntries = ccyLast
    ? (["USD", "EUR", "Other"] as const)
        .map((k) => ({ k: k === "Other" ? "other FC" : k, v: ccyLast[k] }))
        .filter((e): e is { k: string; v: number } => typeof e.v === "number")
    : [];
  const bigCcy = ccyEntries.length
    ? ccyEntries.reduce((a, b) => (Math.abs(b.v) > Math.abs(a.v) ? b : a))
    : null;

  const signedBn = (v: number, d = 0) => `${v >= 0 ? "+" : "−"}${Math.abs(v).toFixed(d)}`;

  const sectorAssessment = await withLlmHeadline("market-risk", read, tx.locale);

  const front: Record<string, Pt[]> = {
    nop: frontPts(nop), gap: frontPts(gap1y),
    net: bulletin.fx.history.filter((r) => r.bank_type_code === "NET").map((r) => ({ period: r.period, value: r.value == null ? null : r.value / 1000 })),
    fairValue: bulletin.securities.map((r) => ({ period: r.period, value: r.fvpl == null || r.fvoci == null ? null : r.fvpl + r.fvoci })),
  };

  return (
    <main>
      <div className={fs.front} style={{ minHeight: 0 }}>
        <EconomyFrame spec={MARKET_RISK_SPEC} series={front} l={l} view={view} />
      </div>
      <div data-sector-report data-chapter className={rs.report} style={{ minHeight: 0 }}>
<SectorContents
        front={[{ id: "front-headline", label: "Overview" }]} sections={[{id: "fx-position", label: "FX position"}, {id: "securities", label: "Securities portfolio"}, {id: "repricing", label: "Repricing gap"}, ...(nii.scenarios.length > 0 ? [{id: "scenarios", label: "Rate scenarios"}] : []), {id: "commitments", label: "Off-balance-sheet commitments"}]} controls={<GlobalRangeSelector compact />} />
<SectorSection id="fx-position" title={tx("FX position")} description={tx("Monthly bulletin totals show the whole sector. Quarterly financial statements add the currency breakdown for reporting banks.")}>
<SectorGrid ratio="balanced">
  <SectorBalanceBridge rows={bulletin.fx.bridge} title={tx("On- and off-balance-sheet FX positions")}
    description={tx("FX assets less FX liabilities. Opposing positions reconcile to the published net position; these are not gross derivative amounts.")}
    source={tx("Source: BDDK monthly bulletin · Table 13")} asOf={bulletin.fx.period} />
  <SectorTrend data={bulletin.fx.history} seriesLabels={{ INSIDE: "On-balance-sheet FX position", OUTSIDE: "Off-balance-sheet FX position", NET: "Net FX position" }}
    title={tx("Monthly FX position history")} hero="NET" zeroLine yFormat="bn" decimals={0} height={290}
    description={tx("Monthly sector totals · TL billion · a small net position can sit between two large opposing positions.")}
    source={tx("Source: BDDK monthly bulletin · Table 13")} />
</SectorGrid>
<SectorGrid ratio="balanced">
<SectorTrend mode="trend" references={[{ value: 20, label: tx("Upper regulatory limit") }, { value: -20, label: tx("Lower regulatory limit") }]} height={320}
          data={nop}
          seriesLabels={SECTOR}
          title={tx("FX net open position relative to capital")}
          description={<><span className="block">{tx(seriesFinding(nop.filter((r) => r.bank_type_code === "SECTOR"), { noun: "The FX net open position", decimals: 1 }, tx.locale) ??
              "FX net open position / regulatory capital (%)")}</span><span className="mt-1 block">{tx("FX net open position / regulatory capital, %, quarterly · Σ of reporting banks")}</span></>}
          source={tx("Source: BRSA quarterly filings (§4)")}
          yFormat="pct"
          decimals={1}
          zeroLine
        />
<ChartCard plain title={tx("FX net position by currency (₺bn) — net long (+) / short (−)")}>
              <BopFlowChart appearance="sector" respectRange data={byCcy} bars={FX_CURRENCY_BARS.map(({ key, label }) => ({ key, label }))} unit=" ₺bn" decimals={0} />
            <div className="mt-5 border-t border-border pt-3">
<Vital
          label={tx("Largest FX book")}
          value={bigCcy != null ? signedBn(bigCcy.v) : "—"}
          unit="₺bn"
          note={
            bigCcy != null ? (
              <>{tx("net")}{" "}
                <b
                  className={
                    bigCcy.v >= 0 ? "font-semibold text-positive" : "font-semibold text-negative"
                  }
                >
                  {tx(bigCcy.v >= 0 ? "long" : "short")}
                </b>{" "}
                {tx(bigCcy.k)} · {tx(ccyLast?.x)}
              </>
            ) : undefined
          }
        />
</div>
</ChartCard>
</SectorGrid>
<Takeaway data={sectorAssessment} variant="report" />

</SectorSection>
<SectorSection id="securities" title={tx("Securities portfolio")}
  description={tx("The accounting treatment of the sector's securities portfolio, from the weekly bulletin.")}>
  <StackedArea data={bulletin.securities} plain
    series={[{ key: "fvpl", label: "Fair value through profit or loss" }, { key: "fvoci", label: "Fair value through other comprehensive income" }, { key: "amortized", label: "Amortized cost" }]}
    title={tx("Securities by accounting classification")}
    description={tx("Share of the total securities portfolio. A change in the mix alone does not establish a reclassification or a valuation loss.")}
    source={tx("Source: BDDK weekly bulletin · securities accounting classes")}
    yFormat="pct" decimals={1} height={320} />
</SectorSection>
<SectorSection id="repricing" title={tx("Repricing gap")} description={tx("The repricing/maturity gap — rate-sensitive assets minus liabilities by bucket. A large net gap in the near buckets means net interest income is exposed to a rate move. Participation banks that don't disclose the schedule are excluded.")}>
<SectorGrid ratio="balanced">
<ChartCard plain title={tx("Repricing gap by bucket (₺bn){0}", { 0: ladder.period ? ` · ${ladder.period}` : "" })}>
              <BopFlowChart appearance="sector" data={ladder.data} bars={[{ key: "gap", label: "Net repricing gap" }]} unit=" ₺bn" decimals={0} />
            </ChartCard>
<SectorTrend mode="trend" height={320}
              data={gap1y}
              seriesLabels={SECTOR}
              title={tx("Repricing gap within one year")}
              yFormat="pct"
              decimals={1}
              zeroLine
            />
</SectorGrid>
</SectorSection>
{nii.scenarios.length > 0 && (<SectorSection id="scenarios" title={tx("Rate scenarios")} description={tx("First-order one-year ΔNII from a parallel shift, off the {0} sector repricing ladder (≤1y buckets, bucket midpoints). Assumes no repricing beta or behavioral offsets — a sizing device, not a forecast.", { 0: nii.period ?? "latest" })}>
<SectorGrid ratio="wide-left">
<ChartCard plain title={tx("Estimated annual change in net interest income")}
  description={tx("Parallel interest-rate shifts, basis points · change in net interest income, TL bn")}
  source={tx("Source: BRSA quarterly filings (§4)")}>
  <BopFlowChart appearance="sector"
    data={nii.scenarios.map(s => ({ x: tx("{0}{1} bps", { 0: s.bps > 0 ? "+" : "", 1: s.bps }), nii: s.niiBn }))}
    bars={[{ key: "nii", label: "Change in net interest income", fill: { light: "#2236D4", dark: "#8D9BFF" } }]}
    unit=" ₺bn" decimals={0} height={260}
  />
</ChartCard>
<SectorPanel title={tx("Scenario comparison")}>
<div className="overflow-x-auto"><table className="w-full border-collapse text-sm tabular-nums">
    <caption className="sr-only">{tx("Interest-rate sensitivity by scenario")}</caption>
    <thead><tr className="border-b border-border text-left text-muted-foreground"><th className="pb-3 pr-3 font-medium">{tx("Rate change")}</th><th className="pb-3 pr-3 text-right font-medium">{tx("Change in net interest income")}</th><th className="pb-3 text-right font-medium">{tx("Share of rate-sensitive assets")}</th></tr></thead>
    <tbody>{nii.scenarios.map(s => <tr key={s.bps} className="border-b border-hair"><th className="py-4 pr-3 text-left font-medium whitespace-nowrap">{tx("{0}{1} bps", { 0: s.bps > 0 ? "+" : "", 1: s.bps })}</th><td className="py-4 pr-3 text-right font-mono whitespace-nowrap">{tx((s.niiBn >= 0 ? "+" : "−") + "₺" + Math.abs(s.niiBn).toFixed(0) + "bn")}</td><td className="py-4 text-right font-mono whitespace-nowrap">{s.pctRsa != null ? tx((s.pctRsa >= 0 ? "+" : "") + s.pctRsa.toFixed(2) + "%") : "—"}</td></tr>)}</tbody>
  </table></div>
</SectorPanel>
</SectorGrid>
</SectorSection>)}
<SectorSection id="commitments" title={tx("Off-balance-sheet commitments")}
  description={tx("The composition of commitments other than derivatives, including unused credit card limits.")}>
  <SectorBreakdown data={bulletin.commitments.rows} mode="ranking" format="pct" decimals={1} totalLabel="Nominal commitment amount" totalFormat="bn"
    series={[{ key: "share", label: "Share of non-derivative commitments" }]}
    title={tx("Non-derivative commitments by type")}
    description={tx("Shares use the published non-derivative commitment total. Recorded nominal amounts are neither drawn loans nor expected losses or certain future payments.")}
    source={tx("Source: BDDK monthly bulletin · Table 14")} asOf={bulletin.commitments.period} />
</SectorSection>
<SectorDirectory sector="market-risk" asOf={asOf} />
<SectorFooter />
      </div>
    </main>
  );
}
