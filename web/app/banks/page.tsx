/**
 * /banks — the directory of every bank with audit coverage, as a REGISTER.
 *
 * It used to be a wall of 38 near-identical cards. The figures below aren't new
 * extraction: `bankSummaries()` was already fetching total assets (and spending
 * it only on the sort), and the ratio columns come from `heatmapPanel()` — the
 * same cached panel /cross-bank runs on. So the page finally prints what it
 * already knew.
 *
 * Ratios are AT THE RECORD QUARTER, not at each bank's own latest: mixing
 * periods down a column would make the medians meaningless. A bank that has not
 * filed the record quarter shows "—" and an amber period instead.
 */
import { localizeMetadata } from "@/i18n/metadata";
import { getText } from "@/i18n/server";
import type { Metadata } from "next";
import { bankSummaries } from "@/app/lib/audit";
import { heatmapPanel, latestCommonPeriod } from "@/app/lib/heatmap";
import {
  BANK_NAMES,
  BANK_TYPE_BY_TICKER,
  BANK_TYPE_BADGE_LABELS,
  isPeerExcluded,
} from "@/app/lib/bank_names";
import { Vital } from "@/app/components/desk";
import { median, quantile } from "@/app/lib/heatmap-normalize";
import { SectorReport, ReportHeader, SectorMetrics, SectorSection, ReportDirectory, SectorFooter } from "@/app/components/sector-report";
import Register, { type RegisterRow } from "./Register";

export const dynamic = "force-dynamic";

const pageMetadata: Metadata = {
  title: "Turkish Banks — Financials & Profiles",
  description:
    "Per-bank financials for every bank in Türkiye: balance sheet, income statement, capital, asset quality and profitability from audited BRSA reports.",
  alternates: { canonical: "/banks" },
};

export async function generateMetadata(): Promise<Metadata> {
  return localizeMetadata(pageMetadata);
}

// 10006 State · 10005 Private·Domestic · 10007 Private·Foreign ·
// 10003 Participation · 10004 Dev & Inv.
const GROUP_ORDER = ["10006", "10005", "10007", "10003", "10004"];

/** A bank with fewer than three years on file is a recent entrant, not a gap. */
const YOUNG_QUARTERS = 12;

function quarterLabel(p: string | null | undefined): string {
  const m = p ? /^(\d{4})Q([1-4])$/.exec(p) : null;
  return m ? `Q${m[2]} ${m[1]}` : p || "—";
}

const trn = (v: number) => `₺${(v / 1e9).toFixed(1)}`;

export default async function BanksPage() {
  const tx = await getText();
  const [summaries, period] = await Promise.all([bankSummaries(), latestCommonPeriod()]);
  const panel = await heatmapPanel();

  // The recency benchmark: the newest quarter ANY bank has filed.
  const through = summaries.reduce(
    (m, b) => (b.latest_period > m ? b.latest_period : m),
    "",
  );
  // Ratios at the record quarter (the quarter a quorum has filed).
  const record = period ?? through;
  const ratios = new Map(
    panel.filter((r) => r.period === record).map((r) => [r.bank_ticker, r]),
  );

  const rows: RegisterRow[] = summaries.map((b) => {
    const code = BANK_TYPE_BY_TICKER[b.bank_ticker] ?? "other";
    const m = ratios.get(b.bank_ticker);
    return {
      ticker: b.bank_ticker,
      name: BANK_NAMES[b.bank_ticker] ?? b.bank_ticker,
      groupCode: code,
      groupLabel: BANK_TYPE_BADGE_LABELS[code] ?? "Other",
      assets: b.total_assets,
      periods: b.periods,
      latest: b.latest_period,
      roe: m?.roe ?? null,
      npl: m?.npl_ratio ?? null,
      nim: m?.nim ?? null,
      car: m?.car ?? null,
      excluded: isPeerExcluded(b.bank_ticker),
    };
  });

  const groups: [string, string][] = [
    ...GROUP_ORDER.filter((c) => rows.some((r) => r.groupCode === c)),
    ...[...new Set(rows.map((r) => r.groupCode))].filter((c) => !GROUP_ORDER.includes(c)),
  ].map((c) => [c, BANK_TYPE_BADGE_LABELS[c] ?? "Other"]);

  const maxPeriods = Math.max(...rows.map((r) => r.periods), 1);

  // ---- the vitals — aggregates of the directory itself ----------------------
  // Every size figure is over the LENDING banks: Takasbank is a CCP holding
  // member collateral, so folding its balance sheet into "combined assets" or a
  // market share would be a category error (see PEER_EXCLUDED_TICKERS).
  const lenders = rows
    .filter((r) => !r.excluded && r.assets != null)
    .sort((a, b) => (b.assets as number) - (a.assets as number)) as (RegisterRow & {
    assets: number;
  })[];
  const combined = lenders.reduce((s, r) => s + r.assets, 0);
  const top5 = lenders.slice(0, 5).reduce((s, r) => s + r.assets, 0);
  const top5Share = combined > 0 ? (top5 / combined) * 100 : null;

  const filed = rows.filter((r) => r.latest === through);
  const late = rows.filter((r) => r.latest !== through);
  // Medians over the lending banks at the record quarter (null stays missing).
  const medRoe = median(lenders.map((r) => r.roe));
  const medCar = median(lenders.map((r) => r.car));
  const medNpl = median(lenders.map((r) => r.npl));

  // Quarterly history for the indicator sparklines: combined assets and the
  // top-5 share, over the lending banks, only for quarters nearly every bank
  // has filed (a half-filed latest quarter would read as a collapse).
  const lenderSet = new Set(lenders.map((r) => r.ticker));
  const byPeriod = new Map<string, number[]>();
  for (const r of panel) {
    if (!lenderSet.has(r.bank_ticker) || r.total_assets == null) continue;
    const list = byPeriod.get(r.period) ?? [];
    list.push(r.total_assets);
    byPeriod.set(r.period, list);
  }
  const quorum = Math.max(...[...byPeriod.values()].map((v) => v.length), 1) * 0.9;
  const history = [...byPeriod.entries()]
    .filter(([, v]) => v.length >= quorum)
    .sort(([a], [b]) => a.localeCompare(b))
    .slice(-13);
  const assetSeries = history.map(([period, v]) => ({ period, value: v.reduce((x, y) => x + y, 0) / 1e3 }));
  const shareSeries = history.map(([period, v]) => {
    const sorted = [...v].sort((x, y) => y - x);
    const total = sorted.reduce((x, y) => x + y, 0);
    return { period, value: total > 0 ? (sorted.slice(0, 5).reduce((x, y) => x + y, 0) / total) * 100 : null };
  });
  // The medians get the same quarters, so all five cells carry a trend.
  const historyPeriods = new Set(history.map(([period]) => period));
  const medianSeries = (key: "roe" | "npl_ratio" | "car", scale: number) => {
    const byQ = new Map<string, (number | null)[]>();
    for (const r of panel) {
      if (!lenderSet.has(r.bank_ticker) || !historyPeriods.has(r.period)) continue;
      const list = byQ.get(r.period) ?? [];
      list.push(r[key] ?? null);
      byQ.set(r.period, list);
    }
    return [...byQ.entries()]
      .sort(([a], [b]) => a.localeCompare(b))
      .map(([period, v]) => {
        const m = median(v);
        return { period, value: m != null ? m * scale : null };
      });
  };
  const roeSeries = medianSeries("roe", 100);
  const nplSeries = medianSeries("npl_ratio", 100);
  const carSeries = medianSeries("car", 1);
  // The middle half of the field: where a typical bank sits, said once per cell.
  const middleHalf = (xs: (number | null)[], scale: number, d: number) => {
    const lo = quantile(xs, 0.25);
    const hi = quantile(xs, 0.75);
    return lo != null && hi != null
      ? tx("Middle half of banks: {0}–{1}%.", { 0: (lo * scale).toFixed(d), 1: (hi * scale).toFixed(d) })
      : null;
  };

  return (
    <SectorReport>
      <ReportHeader
        crumbs={[{ label: "Banks" }]}
        title="Banks"
        description="Every bank in Türkiye, from its audited quarterly filings: size, returns, asset quality and capital, ranked within its ownership group."
        record={<>{tx("Latest data: ")}<b className="font-normal text-foreground">{tx(quarterLabel(through))}</b>{" · "}{late.length > 0
          ? tx("{0} of {1} banks have filed it; still on an earlier quarter: {2}", { 0: filed.length, 1: rows.length, 2: late.map((r) => r.name).join(", ") })
          : tx("all {0} banks have filed it", { 0: rows.length })}</>}
        observations={[{ cadence: "quarterly", asOf: quarterLabel(through), source: "BRSA quarterly reports, solo" }]}
      />

      <SectorMetrics>
        <Vital
          label={tx("Combined assets")}
          value={combined > 0 ? trn(combined) : "—"}
          unit="trn"
          format="trn"
          decimals={1}
          series={assetSeries}
          note={tx("{0} banks' audited quarter-end balance sheets. Takasbank, a clearing house, is left out of every total and median.", { 0: lenders.length })}
        />
        <Vital
          label={tx("Top-5 asset share")}
          value={top5Share != null ? top5Share.toFixed(1) : "—"}
          unit="%"
          format="pct"
          decimals={1}
          series={shareSeries}
          note={tx("{0}.", { 0: lenders.slice(0, 5).map((r) => r.name).join(", ") })}
        />
        <Vital
          label={tx("Median return on equity")}
          value={medRoe != null ? (medRoe * 100).toFixed(1) : "—"}
          unit="%"
          format="pct"
          decimals={1}
          series={roeSeries}
          note={middleHalf(lenders.map((r) => r.roe), 100, 1)}
        />
        <Vital
          label={tx("Median NPL ratio")}
          value={medNpl != null ? (medNpl * 100).toFixed(2) : "—"}
          unit="%"
          format="pct"
          decimals={2}
          series={nplSeries}
          note={middleHalf(lenders.map((r) => r.npl), 100, 2)}
        />
        <Vital
          label={tx("Median capital adequacy")}
          value={medCar != null ? medCar.toFixed(1) : "—"}
          unit="%"
          format="pct"
          decimals={1}
          series={carSeries}
          note={middleHalf(lenders.map((r) => r.car), 1, 1)}
        />
      </SectorMetrics>

      <SectorSection
        id="register"
        title="All banks"
        description={tx("Ratios at {0}. Group rows show the group’s total assets and its median ratios, so each bank reads against its own peers.", { 0: quarterLabel(record) })}
      >
        <Register rows={rows} groups={groups} latest={through} maxPeriods={maxPeriods} youngQuarters={YOUNG_QUARTERS} />
      </SectorSection>

      <ReportDirectory
        title="Related"
        links={[
          { href: "/cross-bank", title: "Compare", description: "Banks side by side, metric by metric" },
          { href: "/ownership", title: "Ownership", description: "Shareholders and subsidiaries" },
          { href: "/actions", title: "Actions", description: "Buybacks, issues and capital events" },
        ]}
      />
      <SectorFooter />
    </SectorReport>
  );
}
