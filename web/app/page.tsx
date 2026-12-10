import { localizeMetadata } from "@/i18n/metadata";
import { getText } from "@/i18n/server";
import { intlLocale } from "@/i18n/config";
import Link from "next/link";
import {
  ratioCar,
  ratioLdr,
  ratioNim,
  ratioNpl,
  ratioRoa,
  ratioRoe,
  totalLoansYoY,
  totalDepositsYoY,
  weeklySeries,
  weeklyGrowth,
  evdsSeries,
  BANK_TYPES,
  PRIMARY_BANK_TYPES,
  WEEKLY_BANK_TYPES,
  WEEKLY_BANK_TYPE_LABELS,
  BANK_TYPE_LABELS,
} from "@/app/lib/metrics";
import { perBankCapital } from "@/app/lib/audit-ratios";
import { bankSummaries } from "@/app/lib/audit";
import { marketSharePanel } from "@/app/lib/market-share";
import { BANK_COUNT, BANK_NAMES } from "@/app/lib/bank_names";
import { cpiFromIndex, lastVal, latestByGroup } from "@/app/lib/desk";
import { realRate, cpiYoYByMonth } from "@/app/lib/real-terms";
import { creditBridge, fxAdjustedGrowth } from "@/app/lib/credit";
import { stageLadder } from "@/app/lib/credit-risk";
import { signed } from "@/app/lib/prose";
import { sectorBalanceSheetStructure, sectorOperatingNetwork, operatingNetworkViews } from "@/app/lib/sector-overview";
import {
  CAR_MINIMUM,
  CAR_TARGET,
  assetQualityChapter,
  balanceSheetChapter,
  banksChapter,
  capitalChapter,
  creditChapter,
  dateWords,
  groupYearChanges,
  groupsChapter,
  networkChapter,
  openingClaims,
  profitabilityChapter,
  shares,
  trn,
  yearAgo,
  type BankAssetRow,
} from "@/app/lib/front-page";
import { Body, Chapter, DataTable, Opening, Panel, Panels, ShareBars, WRAP } from "@/app/components/front-page/FrontPage";
import TrendFigure, { type TrendSeries } from "@/app/components/front-page/TrendFigure";
import { SectorFooter } from "@/app/components/sector-report";
import type { TimeSeriesRow } from "@/app/lib/metrics";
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

const pct = (v: number | null | undefined, d = 2) => (v == null ? "—" : `${v.toFixed(d)}%`);

// Weekly bulletin codes — the constant-FX credit bridge is built on them, the
// same series /credit uses, so the landing page cannot print a different real
// loan-growth figure from the Credit page.
const KREDI = "krediler";
const TOTAL_LOANS = "1.0.1";
const WEEKLY_GROUPS = [
  WEEKLY_BANK_TYPES.PRIVATE,
  WEEKLY_BANK_TYPES.STATE,
  WEEKLY_BANK_TYPES.FOREIGN,
  WEEKLY_BANK_TYPES.PARTICIPATION,
  WEEKLY_BANK_TYPES.DEV_INV,
];

/** Panel names for the bank groups (monthly codes), in display order. */
const GROUP_PANEL: Record<string, string> = {
  [BANK_TYPES.STATE]: "State banks",
  [BANK_TYPES.PRIVATE]: "Domestic private banks",
  [BANK_TYPES.FOREIGN]: "Foreign banks",
  [BANK_TYPES.PARTICIPATION]: "Participation banks",
  [BANK_TYPES.DEV_INV]: "Development and investment banks",
};
// Integer-like keys enumerate in numeric order, so the order is kept here.
const GROUP_ORDER = [BANK_TYPES.STATE, BANK_TYPES.PRIVATE, BANK_TYPES.FOREIGN, BANK_TYPES.PARTICIPATION, BANK_TYPES.DEV_INV];

/** '2026Q1' (audit-lane format) → 'Q1 2026'. */
function quarterLabel(p: string | null): string {
  if (!p) return "latest quarter";
  const q = /^(\d{4})Q([1-4])$/.exec(p);
  return q ? `Q${q[2]} ${q[1]}` : p;
}

/** The trailing `months` of a monthly series, as chart points. */
const recent = (s: { period: string; value: number | null }[], months = 37) =>
  s.slice(-months).map((p) => ({ t: p.period, v: p.value }));

const bySeries = (rows: TimeSeriesRow[], code: string) =>
  rows.filter((r) => r.bank_type_code === code).sort((a, b) => a.period.localeCompare(b.period));

export default async function OverviewPage() {
  const tx = await getText();
  const loc = tx.locale;
  const sector = [BANK_TYPES.SECTOR];

  const [
    balanceStructure, operatingNetwork,
    sCar, sNpl, sNim, sRoe, sLoansYoY, sDepositsYoY,
    nplGroups, carGroups, roeGroups, nimGroups, ldrGroups, roaGroups,
    league, sharePanel, cpiRaw, fundingRaw,
    loansWeekly, weeklyLoansYoY, groupLoansYoY, tlWeekly, fxWeekly, usdTryRaw, cpiYoYMap, ladder,
  ] = await Promise.all([
    sectorBalanceSheetStructure(), sectorOperatingNetwork(),
    ratioCar(sector),
    ratioNpl(sector),
    ratioNim(sector),
    ratioRoe(sector),
    totalLoansYoY(sector),
    totalDepositsYoY(sector),

    ratioNpl(PRIMARY_BANK_TYPES),
    ratioCar(PRIMARY_BANK_TYPES),
    ratioRoe(PRIMARY_BANK_TYPES),
    ratioNim(PRIMARY_BANK_TYPES),
    ratioLdr(PRIMARY_BANK_TYPES),
    ratioRoa(PRIMARY_BANK_TYPES),

    perBankCapital(),
    marketSharePanel(),
    evdsSeries("TP.TUKFIY2025.GENEL", 10),
    evdsSeries("TP.APIFON4", 1),

    weeklySeries(KREDI, TOTAL_LOANS, "TOTAL", [WEEKLY_BANK_TYPES.SECTOR], 156),
    weeklyGrowth(KREDI, TOTAL_LOANS, "TOTAL", 52, [WEEKLY_BANK_TYPES.SECTOR], 156),
    weeklyGrowth(KREDI, TOTAL_LOANS, "TOTAL", 52, WEEKLY_GROUPS, 4),
    weeklySeries(KREDI, TOTAL_LOANS, "TL", [WEEKLY_BANK_TYPES.SECTOR], 156),
    weeklySeries(KREDI, TOTAL_LOANS, "FX", [WEEKLY_BANK_TYPES.SECTOR], 156),
    evdsSeries("TP.DK.USD.A", 4),
    cpiYoYByMonth(),
    stageLadder(),
  ]);

  // ---- backdrop: inflation, funding, the constant-FX credit bridge ----------
  const cpi = cpiFromIndex(
    (cpiRaw as { period_date: string; value: number | null }[]).filter(
      (r): r is { period_date: string; value: number } => r.value != null,
    ),
  );
  const cpiAvgNow = lastVal(cpi.avg12);
  const funding = (fundingRaw as { period_date: string; value: number | null }[])
    .filter((r) => r.value != null)
    .at(-1)?.value ?? null;
  const roeNow = lastVal(sRoe);
  // Fisher, not roe − cpi: at a ~32% CPI the shortcut is ~1.8pp adrift. The base
  // is the 12m AVERAGE because ROE is earned across the year, not at a point.
  const roeReal = realRate(roeNow, cpiAvgNow);

  // THE real credit number: strip the FX revaluation and CPI, exactly as
  // /credit does.
  const usdTryRows = (usdTryRaw as { period_date: string; value: number | null }[])
    .filter((r): r is { period_date: string; value: number } => r.value != null);
  const fxAdjSeries = fxAdjustedGrowth(
    tlWeekly.map((r) => ({ period: r.period, value: r.value })),
    fxWeekly.map((r) => ({ period: r.period, value: r.value })),
    usdTryRows,
  );
  const bridge = creditBridge(weeklyLoansYoY, fxAdjSeries, cpiYoYMap);

  // ---- the opening block ------------------------------------------------------
  const lastWeek = loansWeekly.at(-1) ?? null;
  const headline = openingClaims({ loansYoY: weeklyLoansYoY, npl: sNpl }, tx);
  const monthOf = (s: { period: string }[]) => dateWords(s.at(-1)?.period, loc, "month");
  const figures = [
    {
      value: lastWeek ? tx(trn(lastWeek.value, "million")) : "—",
      label: tx("Total loans"),
      date: lastWeek ? tx("Week to {0}", { 0: dateWords(lastWeek.period, loc, "dayShort") }) : "—",
    },
    { value: pct(lastVal(sNpl)), label: tx("NPL ratio"), date: tx("Monthly, {0}", { 0: monthOf(sNpl) }) },
    { value: pct(lastVal(sCar)), label: tx("Capital adequacy"), date: tx("Monthly, {0}", { 0: monthOf(sCar) }) },
    { value: pct(roeNow), label: tx("Return on equity, annualised"), date: tx("Monthly, {0}", { 0: monthOf(sRoe) }) },
  ];

  // ---- chapters ---------------------------------------------------------------
  const latestWeeklyGroup = latestByGroup(groupLoansYoY);
  const credit = creditChapter({
    yoy: weeklyLoansYoY,
    groups: WEEKLY_GROUPS.map((code) => ({ label: WEEKLY_BANK_TYPE_LABELS[code], value: latestWeeklyGroup.get(code)?.value ?? null })),
    realFx: bridge.realFxAdj,
  }, tx);

  const quality = assetQualityChapter({ rows: nplGroups, labels: BANK_TYPE_LABELS, stage2: ladder?.stage2Share ?? null }, tx);
  const nplChanges = new Map(groupYearChanges(nplGroups, BANK_TYPE_LABELS).map((g) => [g.code, g]));
  const sectorNpl = recent(bySeries(nplGroups, BANK_TYPES.SECTOR));
  const nplPanels = GROUP_ORDER.map((code) => ({ code, points: recent(bySeries(nplGroups, code)) }));
  const nplMax = Math.max(0, ...[...nplPanels.flatMap((p) => p.points), ...sectorNpl].map((p) => p.v ?? 0));
  const nplDomain: [number, number] = [0, Math.max(1, Math.ceil(nplMax))];

  const capital = capitalChapter({ car: sCar }, tx);
  const profit = profitabilityChapter({ roe: sRoe, nim: sNim, cpiAvg: cpiAvgNow, realRoe: roeReal, funding }, tx);
  const yearChange = (s: TimeSeriesRow[]) => {
    const now = lastVal(s), ago = yearAgo(s);
    return now != null && ago ? tx("{0} pts on a year ago", { 0: signed(now - ago.value, (v) => v.toFixed(2)) }) : undefined;
  };

  const balance = balanceSheetChapter({
    period: balanceStructure.period || null,
    total: balanceStructure.total,
    assets: balanceStructure.assets,
    funding: balanceStructure.funding,
    loansYoY: lastVal(sLoansYoY),
    depositsYoY: lastVal(sDepositsYoY),
  }, tx);
  const assetShares = shares(balanceStructure.assets);
  const fundingShares = shares(balanceStructure.funding);

  // Banks: audited unconsolidated assets for the quarter the capital league
  // reads, against the same quarter a year earlier. Takasbank is excluded at
  // the source (peersOnly) — its balance sheet is member collateral.
  const quarter = league.period;
  const yearAgoQuarter = quarter ? quarter.replace(/^(\d{4})/, (y) => String(Number(y) - 1)) : null;
  const carByTicker = new Map(league.rows.map((r) => [r.bank_ticker, r.car]));
  const assetsAgo = new Map(sharePanel.filter((r) => r.period === yearAgoQuarter).map((r) => [r.bank_ticker, r.assets]));
  const bankRows: BankAssetRow[] = sharePanel
    .filter((r): r is typeof r & { assets: number } => r.period === quarter && r.assets != null && r.assets > 0)
    .map((r) => ({
      ticker: r.bank_ticker,
      name: BANK_NAMES[r.bank_ticker] ?? r.bank_ticker,
      assets: r.assets,
      assetsAgo: assetsAgo.get(r.bank_ticker) ?? null,
      car: carByTicker.get(r.bank_ticker) ?? null,
    }))
    .sort((a, b) => b.assets - a.assets);
  const banks = banksChapter({ rows: bankRows, quarter: quarterLabel(quarter) }, tx);

  const latest = (rows: TimeSeriesRow[]) => latestByGroup(rows);
  const roeLatest = latest(roeGroups);
  const groups = groupsChapter({
    roe: GROUP_ORDER.map((code) => ({ label: BANK_TYPE_LABELS[code], value: roeLatest.get(code)?.value ?? null })),
    period: roeLatest.get(BANK_TYPES.SECTOR)?.period ?? null,
  }, tx);
  const groupMetrics = [
    { key: "car", label: "Capital adequacy", rows: latest(carGroups) },
    { key: "npl", label: "NPL ratio", rows: latest(nplGroups) },
    { key: "nim", label: "Net interest margin", rows: latest(nimGroups) },
    { key: "ldr", label: "Loans to deposits", rows: latest(ldrGroups) },
    { key: "roe", label: "ROE", rows: roeLatest },
    { key: "roa", label: "ROA", rows: latest(roaGroups) },
  ];

  const network = operatingNetworkViews(operatingNetwork);
  const counts = (id: number) => operatingNetwork.network
    .filter((r) => r.item_order === id && network.basePeriod != null && r.period >= network.basePeriod)
    .map((r) => ({ period: r.period, value: r.value }));
  const netSeries = [
    { id: 2, label: "Domestic branches", s: counts(2) },
    { id: 5, label: "ATMs", s: counts(5) },
    { id: 6, label: "Domestic staff", s: counts(6) },
  ];
  const net = networkChapter({ branches: netSeries[0].s, atms: netSeries[1].s, staff: netSeries[2].s }, tx);
  const fmtCount = (v: number | null | undefined) =>
    v == null ? "—" : new Intl.NumberFormat(intlLocale(loc), { maximumFractionDigits: 0 }).format(v);

  const contents = [
    { id: "credit", label: tx("Credit") },
    { id: "asset-quality", label: tx("Asset quality") },
    { id: "capital", label: tx("Capital") },
    { id: "profitability", label: tx("Profitability") },
    { id: "balance-sheet", label: tx("Balance sheet") },
    { id: "banks", label: tx("Banks") },
    { id: "groups", label: tx("Bank groups") },
    { id: "network", label: tx("Branches and staff") },
  ];

  const heroSeries: TrendSeries[] = [{
    key: "loans", label: tx("Total loans"), role: "hero",
    points: loansWeekly.map((r) => ({ t: r.period, v: r.value })),
  }];

  return (
    <main>
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify({ ...datasetJsonLd, name: tx(datasetJsonLd.name), description: tx(datasetJsonLd.description), inLanguage: tx.locale }) }}
      />
      <Opening
        dateline={lastWeek
          ? tx("Turkish banking, week to {0}", { 0: dateWords(lastWeek.period, loc, "day") })
          : tx("Turkish banking")}
        headline={headline.length ? headline : [tx("The Turkish banking sector")]}
        chart={<TrendFigure series={heroSeries} value={{ kind: "trn", unit: "million" }} cadence="week" tone="brand"
          height={260} endLabels label={tx("Total loans of all banks, weekly, last three years")} />}
        caption={tx("Total loans of all banks, BDDK weekly bulletin, nominal lira.")}
        figures={figures}
      />

      <Body
        contents={contents}
        contentsLabel={tx("On this page")}
        note={tx("Weekly figures run to {0}, monthly to {1}, audited filings to {2}.", {
          0: lastWeek ? dateWords(lastWeek.period, loc, "dayShort") : "—",
          1: monthOf(sNpl),
          2: quarterLabel(quarter),
        })}
      >
        <Chapter id="credit" title={credit.title} lede={credit.lede}
          caption={tx("Change in total loans over 52 weeks, nominal and including currency effects, BDDK weekly bulletin. A break marks a week with no bulletin a year earlier to compare against.")}
          link={{ href: "/credit", label: tx("Full credit analysis") }}>
          <TrendFigure
            series={[{ key: "yoy", label: tx("Loan growth, 52 weeks"), role: "hero", points: weeklyLoansYoY.map((r) => ({ t: r.period, v: r.value })) }]}
            value={{ kind: "pct", decimals: 1 }} cadence="week" height={280}
            marks={(credit.marks ?? []).map((m) => ({ t: m.period, label: m.label }))}
            label={tx("Annual growth of total loans, weekly")} />
        </Chapter>

        <Chapter id="asset-quality" title={quality.title} lede={quality.lede}
          caption={tx("Gross non-performing loans as a share of cash loans, BDDK monthly. The grey line in each panel is the sector; all panels share one scale.")}
          link={{ href: "/asset-quality", label: tx("Full asset-quality analysis") }}>
          <Panels min={160}>
            {nplPanels.map((p) => {
              const g = nplChanges.get(p.code);
              return (
                <Panel key={p.code} label={tx(GROUP_PANEL[p.code])} now={pct(g?.now)}
                  change={g ? tx("{0} pts on a year ago", { 0: signed(g.now - g.ago, (v) => v.toFixed(2)) }) : undefined}>
                  <TrendFigure compact height={150} domain={nplDomain} cadence="month" value={{ kind: "pct", decimals: 2 }}
                    label={tx("NPL ratio, {0}, against the sector", { 0: tx(GROUP_PANEL[p.code]) })}
                    series={[
                      { key: p.code, label: tx(GROUP_PANEL[p.code]), role: "hero", points: p.points },
                      { key: "sector", label: tx("Sector"), role: "context", points: sectorNpl },
                    ]} />
                </Panel>
              );
            })}
          </Panels>
        </Chapter>

        <Chapter id="capital" title={capital.title} lede={capital.lede}
          caption={tx("Regulatory capital over risk-weighted assets, sector, BDDK monthly.")}
          link={{ href: "/capital", label: tx("Full capital analysis") }}>
          <TrendFigure
            series={[{ key: "car", label: tx("Capital adequacy"), role: "hero", points: recent(sCar) }]}
            value={{ kind: "pct", decimals: 2 }} cadence="month" height={280}
            references={[
              { v: CAR_TARGET, label: tx("BDDK target, {0}%", { 0: CAR_TARGET }) },
              { v: CAR_MINIMUM, label: tx("Statutory minimum, {0}%", { 0: CAR_MINIMUM }) },
            ]}
            marks={(capital.marks ?? []).map((m) => ({ t: m.period, label: m.label, side: "below" as const }))}
            label={tx("Sector capital adequacy ratio, monthly")} />
        </Chapter>

        <Chapter id="profitability" title={profit.title} lede={profit.lede}
          caption={tx("Both ratios are BDDK year-to-date figures, annualised, so each January restarts the count. Each panel has its own scale.")}
          link={{ href: "/profitability", label: tx("Full profitability analysis") }}>
          <Panels min={280}>
            {[
              { key: "roe", label: "Return on equity, annualised", s: sRoe },
              { key: "nim", label: "Net interest margin", s: sNim },
            ].map((p) => (
              <Panel key={p.key} label={tx(p.label)} now={pct(lastVal(p.s))} change={yearChange(p.s)}>
                <TrendFigure compact height={190} cadence="month" value={{ kind: "pct", decimals: 2 }}
                  label={tx(p.label)}
                  series={[{ key: p.key, label: tx(p.label), role: "hero", points: recent(p.s) }]} />
              </Panel>
            ))}
          </Panels>
        </Chapter>

        <Chapter id="balance-sheet" title={balance.title} lede={balance.lede}
          caption={tx("BDDK monthly balance sheet. Loans include non-performing balances and exclude expected loss allowances. Each side is shown as a share of its own total; the figure does not assign funding sources to individual assets.")}
          link={{ href: "/deposits", label: tx("Full deposits and funding analysis") }}>
          {assetShares && fundingShares && (
            <ShareBars sides={[
              { title: tx("Assets"), rows: assetShares.map((r) => ({ id: r.id, label: tx(r.label), value: tx(trn(r.amount, "million")), share: r.share })) },
              { title: tx("Funding"), rows: fundingShares.map((r) => ({ id: r.id, label: tx(r.label), value: tx(trn(r.amount, "million")), share: r.share })) },
            ]} />
          )}
        </Chapter>

        <Chapter id="banks" title={banks.title} lede={banks.lede}
          caption={tx("Unconsolidated audited filings, {0}. Growth is nominal, on {1}. Takasbank is left out: its balance sheet is mostly member collateral.", {
            0: quarterLabel(quarter), 1: quarterLabel(yearAgoQuarter),
          })}
          link={{ href: "/banks", label: tx("Compare all {0} banks", { 0: bankRows.length }) }}>
          <DataTable
            caption={tx("Largest banks by total assets, {0}", { 0: quarterLabel(quarter) })}
            columns={[
              { key: "bank", label: tx("Bank") },
              { key: "assets", label: tx("Total assets"), numeric: true },
              { key: "growth", label: tx("Growth on a year"), numeric: true },
              { key: "car", label: tx("Capital adequacy"), numeric: true },
            ]}
            rows={bankRows.slice(0, 8).map((b) => ({
              key: b.ticker,
              cells: {
                bank: <Link href={`/banks/${b.ticker}`} className="text-foreground underline decoration-border underline-offset-4 hover:text-primary hover:decoration-primary">{b.name}</Link>,
                assets: tx(trn(b.assets, "thousand")),
                growth: b.assetsAgo != null && b.assetsAgo > 0 ? signed(((b.assets - b.assetsAgo) / b.assetsAgo) * 100, (v) => `${v.toFixed(1)}%`) : "—",
                car: pct(b.car),
              },
            }))}
          />
        </Chapter>

        <Chapter id="groups" title={groups.title} lede={groups.lede}
          caption={tx("BDDK monthly bulletin. Returns are year-to-date, annualised. The loan-to-deposit ratio is BDDK's published TL+FC figure (Table 15), which leaves out development and investment banks.")}>
          <DataTable
            caption={tx("Latest ratios by bank group")}
            minWidth={680}
            columns={[{ key: "group", label: tx("Bank group") }, ...groupMetrics.map((m) => ({ key: m.key, label: tx(m.label), numeric: true }))]}
            rows={[BANK_TYPES.SECTOR, ...GROUP_ORDER].map((code) => ({
              key: code,
              strong: code === BANK_TYPES.SECTOR,
              cells: {
                group: code === BANK_TYPES.SECTOR ? tx("Sector") : tx(GROUP_PANEL[code]),
                ...Object.fromEntries(groupMetrics.map((m) => [m.key,
                  // The published ratio leaves development & investment banks
                  // out (LDR_PUBLISHED); the 0 BDDK prints for them is not a ratio.
                  m.key === "ldr" && code === BANK_TYPES.DEV_INV
                    ? "—"
                    : pct(m.rows.get(code)?.value, m.key === "ldr" || m.key === "car" || m.key === "roe" ? 1 : 2)])),
              },
            }))}
          />
        </Chapter>

        <Chapter id="network" title={net.title} lede={net.lede}
          caption={tx("BDDK monthly bulletin. Each panel has its own scale. The table gives overseas branches' share of each group's own loans, assets and deposits, {0}; overseas subsidiaries are outside this measure.", {
            0: dateWords(network.overseasPeriod, loc, "month"),
          })}>
          <Panels>
            {netSeries.map((p) => (
              <Panel key={p.id} label={tx(p.label)} now={fmtCount(p.s.at(-1)?.value)}>
                <TrendFigure compact height={140} cadence="month" value={{ kind: "count" }} label={tx(p.label)}
                  series={[{ key: String(p.id), label: tx(p.label), role: "hero", points: p.s.map((r) => ({ t: r.period, v: r.value })) }]} />
              </Panel>
            ))}
          </Panels>
          <div className="mt-8">
            <DataTable
              caption={tx("Overseas branches' share within bank groups")}
              columns={[
                { key: "group", label: tx("Bank group") },
                { key: "1", label: tx("Loan share"), numeric: true },
                { key: "2", label: tx("Asset share"), numeric: true },
                { key: "3", label: tx("Deposit share"), numeric: true },
              ]}
              rows={network.overseas.map((r) => ({
                key: r.id,
                cells: { group: tx(r.label), "1": pct(r.values["1"]), "2": pct(r.values["2"]), "3": pct(r.values["3"]) },
              }))}
            />
          </div>
        </Chapter>
      </Body>
      <div className={WRAP}>
        <SectorFooter />
      </div>
    </main>
  );
}
