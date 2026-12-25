/**
 * /banks/[ticker] — per-bank drill-down.
 *
 * Standardized financial statements (Balance Sheet / Income Statement / Cash
 * Flow) in a Yahoo-Finance-style layout: single continuous table, period-end
 * dates as column headers, computed subtotals (Total Assets, Total Liabilities,
 * Total Liabilities + Equity, plus P&L subtotals) shown in bold. Missing values
 * render as "--".
 *
 * Controls (URL params, server-rendered):
 *   ?statement=bs|is|cf — which statement
 *   ?mode=abs           — the filed figure, TL thousands
 *   ?mode=yoy           — nominal YoY % vs the same quarter a year earlier
 *   ?mode=real          — the same YoY DEFLATED by CPI (nominal | CPI | real |
 *                         verdict). Under 30-40% inflation the nominal column
 *                         says almost nothing: `realGrowth` DIVIDES, it does not
 *                         subtract — 40% against 32% CPI is +6.1% real, not +8.
 *   ?mode=size          — common-size: every line as a % of total assets (BS) or
 *                         of interest income (IS), plus — on the balance sheet —
 *                         the SECTOR MEDIAN share and this bank's gap to it.
 *   ?per=q|ytd|ttm|fy   — the period basis of every flow figure (income
 *                         statement + cash flow are filed year-to-date): the
 *                         quarter alone (default), as filed, the last twelve
 *                         months, or full years. The balance sheet reads q as
 *                         quarter-ends and fy as year-ends. q and ytd add a
 *                         leading last-twelve-months column. (Old ?view=annual
 *                         links land on fy.)
 *   ?at=YYYYQN          — the column the profit bridge reads (default: latest)
 *   ?kind=consolidated|unconsolidated
 *
 * All three statements map to BRSA hierarchy codes (see
 * web/app/lib/standard_lines.ts) with canonical English labels — the raw
 * `item_name` is never displayed, so banks are comparable line-for-line.
 *
 * Above the table sits the SHAPE layer — the balance sheet as two composition
 * columns (what it owns / what funds it, each line with its share and its REAL
 * growth), the income statement as a waterfall (how the profit is built) or an
 * interest-flow fan (where the money comes from and goes). Derived in
 * `lib/bank-financials.ts` + `lib/pl-shape.ts`; both reconcile to the filing.
 */
import { localizeMetadata } from "@/i18n/metadata";
import { formatNumberLabel } from "@/i18n/format";
import { useText } from "@/i18n/use-text";
import { getText } from "@/i18n/server";
import type { Metadata } from "next";
import type { ReactElement } from "react";
import Link from "next/link";
import { Section, Stat } from "@/app/components/ui";
import { cpiFromIndex, lastVal, monthLabel } from "@/app/lib/desk";
import { ordinal, peerBandsOf } from "@/app/lib/bank-brief";
import {
  balanceSheetLead,
  compositionRows,
  cpiForPeriod,
  realRead,
  type CompLine,
  type StatementMode,
} from "@/app/lib/bank-financials";
import {
  bankPeriods,
  balanceSheetMultiPeriod,
  balanceSheetLineNames,
  profitLossMultiPeriod,
  profitLossRowsMultiPeriod,
  plRolesByPeriod,
  cashFlowMultiPeriod,
  bankProfile,
  sectorLineShares,
  validationByPeriod,
  SECTOR_TOTAL_ASSETS_KEY,
  SECTOR_TOTAL_LE_KEY,
  SECTOR_TOTAL_LIABILITIES_KEY,
} from "@/app/lib/audit";
import { ordOf, periodFromOrd, ttmEndingAt, yoyPct } from "@/app/lib/period-math";
import { remapPlLines } from "@/app/lib/pl-sankey";
import type { PlRow } from "@/app/lib/audit";
import { newsByTicker } from "@/app/lib/news";
import { feedForBank, newsFeed } from "@/app/lib/news-feed";
import { earningsByTicker } from "@/app/lib/earnings";
import { callsByTicker, TRANSCRIPT_BANKS } from "@/app/lib/transcripts";
import { bankOwnership, holderShortName, largestDisclosedShareholder } from "@/app/lib/kap";
import { heatmapPanel } from "@/app/lib/heatmap";
import { evdsSeries } from "@/app/lib/metrics";
import { marketSharePanel, bankShareSeries } from "@/app/lib/market-share";
import { bankMarketRiskDetail, rateShockPanel, type RateShockRow } from "@/app/lib/market-risk";
import RateShockPanel from "./RateShockPanel";
import CapitalRoomNote from "./CapitalRoomNote";
import { capitalRoom } from "@/app/lib/capital-room";
import { formationForBank, nplFormation, type FormationRow } from "@/app/lib/npl-formation";
import NplFormationPanel from "./NplFormationPanel";
import { depositProfiles, relatedLendingRows, type DepositProfileRow, type RelatedLendingRow } from "@/app/lib/note-summary";
import DepositProfilePanel from "./DepositProfilePanel";
import RelatedLendingPanel from "./RelatedLendingPanel";
import { BankTabs, type BankTab } from "./BankTabs";
import { bankPeriodWindow } from "./period-window";
import { queryChoice, type QueryValue } from "@/app/lib/query-params";
import MarketRiskSection from "./MarketRiskSection";
import AnalystSection from "./AnalystSection";
import OwnershipSummary from "./OwnershipSummary";
import EarningsDisclosures from "./EarningsDisclosures";
import CallTranscripts from "./CallTranscripts";
import BankNewsSection from "./BankNewsSection";
import BsShape from "./BsShape";
import ProfitBridge from "./ProfitBridge";
import { BalanceBlock, OverviewLead, PeerBlock, ProfitBlock } from "./Overview";
import { balanceMix, niiBridge, peerTable, pickHero, profitStructure, quarterSlices, stageTable } from "@/app/lib/bank-overview";
import { fleetBsLines, fleetPlRoles, fleetPlRows, fleetStages, type BsLine } from "@/app/lib/bank-overview-data";
import type { BankStages } from "@/app/lib/audit";
import { buildInterestFlow, buildWaterfall } from "@/app/lib/pl-shape";
import { buildProfitBridge } from "@/app/lib/profit-bridge";
import { basisSeries, basisSpan, basisValue, derivePlRows, type FlowBasis } from "@/app/lib/pl-basis";
import CopyTableButton from "@/app/components/CopyTableButton";
import { ReportHeader, SectorFooter, SectorReport } from "@/app/components/sector-report";
import { GlobalRangeSelector } from "@/app/components/range-context";
import {
  BS_ASSET_LINES,
  BS_ASSET_ROMAN_HIERARCHIES,
  BS_LIAB_LINES,
  BS_LIAB_ROMAN_HIERARCHIES,
  BS_EQUITY_HIERARCHY,
  BS_LIAB_LINES_PARTICIPATION,
  BS_LIAB_ROMAN_HIERARCHIES_PARTICIPATION,
  BS_EQUITY_HIERARCHY_PARTICIPATION,
  PL_LINES,
  CF_LINES,
  CF_ROMAN_HIERARCHIES,
  indentLevel,
  type StandardLine,
} from "@/app/lib/standard_lines";
import { bankDisplayName, BANK_TYPE_BADGE_LABELS, BANK_TYPE_BY_TICKER } from "@/app/lib/bank_names";
import { notFound } from "next/navigation";

/** '2026Q3' → 'Q3 2026'. */
const quarterText = (p: string) => p.replace(/^(\d{4})Q([1-4])$/, "Q$2 $1");

export const dynamic = "force-dynamic";

interface Props {
  params: Promise<{ ticker: string }>;
  searchParams: Promise<{ view?: QueryValue; per?: QueryValue; at?: QueryValue; zeros?: QueryValue; kind?: QueryValue; statement?: QueryValue; mode?: QueryValue; tab?: QueryValue; m?: QueryValue }>;
}

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const tx = await getText();
  const { ticker: rawTicker } = await params;
  const ticker = rawTicker.toUpperCase();
  const name = bankDisplayName(ticker);
  const title = tx("{0} — Financials & Analysis", {0: name});
  const description = tx("Audited BRSA financials for {0} ({1}): balance sheet, income statement, cash flow, capital, asset quality and profitability — quarterly, from official Turkish banking-sector reports.", {0: name, 1: ticker});
  return localizeMetadata({
    title,
    description,
    alternates: { canonical: `/banks/${ticker}` },
    openGraph: { title: tx("{0} · Carthago", {0: title}), description, url: `https://carthago.app/banks/${ticker}` },
  });
}

const NF = new Intl.NumberFormat("en-US", { maximumFractionDigits: 0 });
// Filed in TL thousands, shown in TL millions: ten-digit cells were
// unreadable and the last three digits are rounding at this scale.
const fmtTl = (v: number | null | undefined) => (v == null ? "--" : NF.format(v / 1000));

/** YoY-growth cell: signed percentage, one decimal. "--" when underivable. */
const PF = new Intl.NumberFormat("en-US", { maximumFractionDigits: 1, signDisplay: "exceptZero" });
const fmtPct = (v: number | null | undefined) => (v == null ? "--" : `${PF.format(v)}%`);

/** Common-size cell: an UNSIGNED share (the "+" of a signed formatter would read
 *  as growth). Contra lines still print negative — the sign is the deduction. */
const SF = new Intl.NumberFormat("en-US", { maximumFractionDigits: 1 });
const fmtShare = (v: number | null | undefined) => (v == null ? "--" : `${SF.format(v)}%`);

/** The lens toggle — four readings of the same filed rows, one URL param. */
const LENS_LABEL: Record<StatementMode, string> = {
  abs: "Amount",
  yoy: "YoY %",
  real: "Real YoY %",
  size: "Share %",
};

/** The period basis of a flow statement (IS + CF are filed year-to-date). */
const PER_LABEL: Record<FlowBasis, string> = {
  q: "Quarter",
  ytd: "Year to date",
  ttm: "Last 12 months",
  fy: "Full year",
};
const PER_HINT: Record<string, string> = {
  q: "Each column is one quarter on its own: year to date minus the previous quarter's year to date.",
  ytd: "Each column is as filed: from January to the quarter end.",
  ttm: "Each column is the twelve months ending that quarter.",
  fy: "Each column is one calendar year.",
  bs_q: "Each column is the balance sheet at a quarter end.",
  bs_fy: "Each column is the balance sheet at a year end.",
};
const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
const LENS_HINT: Record<StatementMode, string> = {
  abs: "The figure as filed, in TL millions",
  yoy: "Nominal % vs the same quarter a year earlier",
  real: "That growth deflated by CPI — (1+nominal)/(1+CPI)−1, not a subtraction",
  size: "Every line as a % of total assets (balance sheet) or interest income (income statement), against the sector median",
};


/** One rendered table cell. The lens decides both the text AND its tone —
 *  a real-growth verdict is green/red, a common-size gap past ±5pp is amber. */
interface Cell {
  text: string;
  tone?: "pos" | "neg" | "warn" | "muted";
}

const TONE_CLASS: Record<NonNullable<Cell["tone"]>, string> = {
  pos: "text-positive",
  neg: "text-negative",
  warn: "text-warning",
  muted: "text-faint",
};

interface RowProps {
  label: string;
  cells: Cell[];
  /** A COMPUTED subtotal (Net interest income, Total assets, …) — the sums that
   *  carry the argument. Ruled top and bottom. */
  divider?: boolean;
  /** Indent depth 0/1/2 — drives left padding + text muting. */
  depth?: number;
  /** Index of the cell the profit bridge reads — tinted. */
  sel?: number;
}

/** Tailwind padding by indent depth (0 = top-level, 1 = sub, 2 = sub-sub). */
const INDENT_PL = ["pl-0", "pl-6", "pl-10"];

/**
 * Three tiers, because the statement has three kinds of line — and the old table
 * gave all of them the same weight and the same rule, which is what made it a wall:
 *
 *   SUBTOTAL   the sums (Net interest income, Gross operating profit, Total assets)
 *              — bold ink, ruled above and below. These are the argument.
 *   COMPONENT  a top-level line that feeds a sum (Interest income, Personnel
 *              expenses) — medium weight, one faint hairline.
 *   DETAIL     its breakdown (Interest from loans, Fees paid) — muted, smaller,
 *              indented, and NO rule at all, so the breakdown reads as one cluster
 *              hanging off its parent instead of thirty free-standing rows.
 */
function Row({ label, cells, divider, depth = 0, sel }: RowProps) {
  const tx = useText();
  const pl = INDENT_PL[Math.min(depth, INDENT_PL.length - 1)];
  const detail = depth >= 1 && !divider;

  const rowCls = divider
    ? "border-y border-foreground hover:bg-muted"
    : detail
      ? "hover:bg-muted"
      : "border-b border-hair hover:bg-muted";

  // DESIGN.md type scale: secondary 14, notes 13, nothing below 13.
  const labelCls = divider
    ? "py-2 text-[14px] font-semibold text-foreground"
    : detail
      ? "py-[3px] text-[13px] text-muted-foreground"
      : "py-[6px] text-[14px] font-medium text-foreground";

  const figCls = divider
    ? "py-2 text-[14px] font-semibold text-foreground"
    : detail
      ? "py-[3px] text-[13px] text-muted-foreground"
      : "py-[6px] text-[14px] text-foreground";

  return (
    <tr className={rowCls}>
      <td className={`pr-3 ${pl} ${labelCls}`}>{tx(label)}</td>
      {cells.map((c, i) => (
        <td
          key={i}
          className={`pl-4 text-right tabular-nums whitespace-nowrap ${figCls} ${
            c.tone ? `${TONE_CLASS[c.tone]} ${divider ? "font-semibold" : ""}` : ""
          }`}
          style={i === sel ? { background: "color-mix(in srgb, var(--data) 7%, transparent)" } : undefined}
        >
          {tx(c.text)}
        </td>
      ))}
    </tr>
  );
}

/** Mono-caps band that splits the statement into its blocks (Assets · Funding). */
function GroupRow({ label, span }: { label: string; span: number }) {
  const tx = useText();
  return (
    <tr>
      <td
        colSpan={span}
        className="border-b border-border pt-4 pb-1 text-[13px] text-faint"
      >
        {tx(label)}
      </td>
    </tr>
  );
}

/** A labelled control group — the label states what the control reaches. */
function ControlGroup({ label, hint, children }: { label: string; hint?: string; children: React.ReactNode }) {
  const tx = useText();
  return (
    <div>
      <div className="mb-1.5 text-[13px] text-faint">{tx(label)}</div>
      <div className="inline-flex flex-wrap overflow-hidden rounded-md border border-border">{children}</div>
      {hint && <div className="mt-1.5 hidden max-w-[44ch] text-[13px] leading-snug text-faint md:block">{tx(hint)}</div>}
    </div>
  );
}

/** One segment of a segmented control: every option visible, the chosen one filled. */
function Toggle({
  href,
  on,
  title,
  children,
}: {
  href: string;
  on: boolean;
  title?: string;
  children: React.ReactNode;
}) {
  const tx = useText();
  return (
    <Link
      href={href}
      scroll={false}
      title={tx(title)}
      aria-current={on ? "true" : undefined}
      className={
        on
          ? "border-r border-border bg-foreground px-3 py-1.5 text-[14px] font-semibold text-background last:border-r-0"
          : "border-r border-border px-3 py-1.5 text-[14px] text-muted-foreground transition-colors last:border-r-0 hover:bg-muted hover:text-foreground"
      }
    >
      {children}
    </Link>
  );
}

type PeriodSeries = Map<string, number | null>;

/** A line's raw period→value series from the pivot map (over every queried
 *  period — the mode/TTM transform reads prior-year periods from it). */
function lineSeries(
  pivot: Map<string, PeriodSeries>,
  line: StandardLine,
  statement: string,
): PeriodSeries {
  const key = statement ? `${statement}::${line.hierarchy}` : line.hierarchy;
  return pivot.get(key) ?? new Map();
}

/** Sum non-null values across a list of BRSA hierarchy codes, per period.
 *  Used for synthetic Total Assets / Total Liabilities rows — pass the
 *  Roman-numeral parent codes (BS_ASSET_ROMAN_HIERARCHIES etc.) to avoid
 *  double-counting sub-items that are also displayed individually. */
function sumSeries(
  pivot: Map<string, PeriodSeries>,
  hierarchies: string[],
  statement: string,
): PeriodSeries {
  const allPeriods = new Set<string>();
  for (const h of hierarchies) {
    const m = pivot.get(`${statement}::${h}`);
    if (m) for (const p of m.keys()) allPeriods.add(p);
  }
  const out: PeriodSeries = new Map();
  for (const p of allPeriods) {
    let total = 0;
    let any = false;
    for (const h of hierarchies) {
      const v = pivot.get(`${statement}::${h}`)?.get(p);
      if (v != null) {
        total += v;
        any = true;
      }
    }
    out.set(p, any ? total : null);
  }
  return out;
}

export default async function BankDetailPage({ params, searchParams }: Props) {
  const tx = await getText();
  const { ticker: rawTicker } = await params;
  const sp = await searchParams;
  const ticker = rawTicker.toUpperCase();

  const allPeriodMeta = await bankPeriods(ticker);
  if (allPeriodMeta.length === 0) notFound();

  const kind = queryChoice(sp.kind, ["consolidated", "unconsolidated"], "unconsolidated");
  const statement = queryChoice(sp.statement, ["bs", "is", "cf"], "bs");
  // The period basis. Old links carried ?view=annual|quarterly; annual still
  // means full years. The balance sheet is point-in-time: only q / fy apply.
  const legacyAnnual = queryChoice(sp.view, ["annual", "quarterly"], "quarterly") === "annual";
  const rawPer: FlowBasis = queryChoice(sp.per, ["q", "ytd", "ttm", "fy"], legacyAnnual ? "fy" : "q");
  const per: FlowBasis = statement === "bs" && (rawPer === "ytd" || rawPer === "ttm") ? "q" : rawPer;
  const view: "annual" | "quarterly" = per === "fy" ? "annual" : "quarterly";
  // Each tab IS the page: the server renders one view, not all of them stacked.
  // (The old jump-nav anchored into a single 6,700px document that stated most
  // numbers twice — the brief said them, then the legacy cards said them again.)
  const TAB_IDS: BankTab[] = ["desk", "financials", "risk", "ownership", "news"];
  const tab = queryChoice(sp.tab, TAB_IDS, "desk");

  const rawMode = queryChoice(sp.mode, ["abs", "yoy", "real", "size"], "abs");
  // Common-size needs a denominator with meaning: total assets (balance sheet)
  // or interest income (income statement). The cash-flow statement has neither —
  // a % of "net change in cash" is noise, not a lens — so the Size option is not
  // offered there, and a URL that asks for it lands back on the filed figures.
  const mode: StatementMode =
    rawMode === "size" && statement === "cf" ? "abs" : rawMode;
  // Participation banks (BDDK type 10003) file a different BRSA liabilities
  // layout — equity at XIV., not XVI. It decides the label catalog, the roman
  // ranges AND which banks the sector median may be taken over.
  const isParticipation = BANK_TYPE_BY_TICKER[ticker] === "10003";
  // Helper to build URLs that preserve the other params.
  const url = (overrides: Partial<{ per: string; kind: string; statement: string; mode: string; at: string }>) => {
    const params = new URLSearchParams({
      // Every statement control lives on the Financials tab — carry the tab, or
      // changing a lens would drop the reader back onto the Desk.
      tab: "financials",
      statement: overrides.statement ?? statement,
      per: overrides.per ?? per,
      mode: overrides.mode ?? mode,
      kind: overrides.kind ?? kind,
    });
    if (overrides.at) params.set("at", overrides.at);
    return `/banks/${ticker}?${params.toString()}`;
  };

  const allPeriods = Array.from(
    new Set(allPeriodMeta.filter((p) => p.kind === kind).map((p) => p.period)),
  ).sort().reverse();
  const { periods, queryPeriods, balanceSheetPeriods } = bankPeriodWindow(allPeriods, view, view === "quarterly" ? 5 : 4);
  const latestOrd = periods[0] ? ordOf(periods[0]) : null;
  // The Overview's windows, on the bank's latest filed quarter: the three YTD
  // legs of its trailing twelve months (fleet-wide, for the peer medians), six
  // quarters of its own P&L (five single quarters), and the year-ago balance sheet.
  const deskAt = tab === "desk" ? (allPeriods[0] ?? null) : null;
  const deskOrd = deskAt ? ordOf(deskAt) : null;
  const ttmLegs = deskAt && deskOrd != null
    ? [deskAt, `${Number(deskAt.slice(0, 4)) - 1}Q4`, `${Number(deskAt.slice(0, 4)) - 1}${deskAt.slice(4)}`]
    : [];
  const deskQuarters = deskOrd != null ? [5, 4, 3, 2, 1, 0].map((k) => periodFromOrd(deskOrd - k)) : [];

  const [bsPivot, bsNames, plPivot, plRows, plRoles, cfPivot, kapItems, profile, validation, ownership, heatmap, sharePanel, earnings, calls, mrDetail, newsRows, cpiRaw, sectorShares, shockPanel, roomSummary, formationPanel, depositPanel, relatedPanel, fleetPl, fleetRoles, fleetBs, fleetStg, deskPl, deskRoles] =
    await Promise.all([
      balanceSheetMultiPeriod(ticker, kind, balanceSheetPeriods),
      balanceSheetLineNames(ticker, kind, periods),
      profitLossMultiPeriod(ticker, kind, queryPeriods),
      // The bridge re-reads the filed rows on the chosen basis, which needs the
      // prior-quarter and prior-year legs: fetch the whole query window.
      statement === "is"
        ? profitLossRowsMultiPeriod(ticker, kind, queryPeriods)
        : Promise.resolve({} as Record<string, PlRow[]>),
      // Which row IS the gross / net-operating / pre-tax / bottom line UNDER THIS
      // FILER'S OWN numbering. Not decoration: the compressed template some
      // participation banks file shifts every ordinal below VIII, and reading it
      // against the standard ones drew DUNYAK's net operating profit as an
      // expense with a blank bottom line.
      statement === "is"
        ? plRolesByPeriod(ticker, kind, periods)
        : Promise.resolve({} as Record<string, Record<string, string>>),
      cashFlowMultiPeriod(ticker, kind, queryPeriods),
      newsByTicker(ticker, 12),
      bankProfile(ticker),
      validationByPeriod(ticker, kind),
      bankOwnership(ticker),
      // Fleet-wide derived metrics + market share (both cached); filtered to this
      // ticker below. heatmapPanel carries the margin engine, marketSharePanel the
      // competitive shares — same source of truth as /cross-bank.
      heatmapPanel(kind),
      marketSharePanel(kind),
      earningsByTicker(ticker, 24),
      // Earnings-call transcripts. Only 8 listed banks hold an English call at
      // all, so the query is skipped for the rest rather than issuing a select
      // that can only ever return nothing.
      TRANSCRIPT_BANKS.has(ticker)
        ? callsByTicker(ticker, 40)
        : Promise.resolve([]),
      bankMarketRiskDetail(kind, ticker),
      // The shared /news query, cut to this bank in code: one cache entry for
      // every bank page.
      newsFeed(),
      // The deflator — every "real terms" read on this page (real ROE, and the
      // Financials real-growth lens) comes off this one series.
      evdsSeries("TP.TUKFIY2025.GENEL", 10),
      // The peer column of the common-size lens. ONE cached D1 select per
      // (kind, latest period), shared by every bank page on that quarter — and
      // only issued when the balance sheet is actually being read common-size.
      statement === "bs" && mode === "size" && periods[0]
        ? sectorLineShares(kind, periods[0], isParticipation ? "participation" : "deposit")
        : Promise.resolve(null),
      // Rate sensitivity for the market-risk tab, fleet-wide (for the peer
      // band); one cached select per kind, only when that tab is open.
      tab === "risk" ? rateShockPanel(kind) : Promise.resolve([] as RateShockRow[]),
      // Room to grow at the 12% target, fleet-wide for the field size.
      tab === "risk" ? capitalRoom(kind) : Promise.resolve(null),
      tab === "risk" ? nplFormation(kind) : Promise.resolve([] as FormationRow[]),
      tab === "risk" ? depositProfiles(kind) : Promise.resolve([] as DepositProfileRow[]),
      tab === "ownership" ? relatedLendingRows(kind) : Promise.resolve([] as RelatedLendingRow[]),
      // The Overview's fleet reads: one cached select each, shared by every
      // bank page on the same quarter.
      deskAt ? fleetPlRows(kind, ttmLegs) : Promise.resolve({} as Record<string, Record<string, PlRow[]>>),
      deskAt ? fleetPlRoles(kind, [deskAt]) : Promise.resolve({} as Record<string, Record<string, Record<string, string>>>),
      // Five quarter-ends: the NII bridge averages balances over the trailing year.
      deskAt && deskOrd != null ? fleetBsLines(kind, [0, 1, 2, 3, 4].map((k) => periodFromOrd(deskOrd - k))) : Promise.resolve([] as BsLine[]),
      deskAt ? fleetStages(kind, deskAt) : Promise.resolve([] as BankStages[]),
      deskAt ? profitLossRowsMultiPeriod(ticker, kind, deskQuarters) : Promise.resolve({} as Record<string, PlRow[]>),
      deskAt ? plRolesByPeriod(ticker, kind, deskQuarters) : Promise.resolve({} as Record<string, Record<string, string>>),
    ]);

  // Profitability & margins section inputs — this bank's rows, oldest→newest.
  const perfRows = heatmap
    .filter((r) => r.bank_ticker === ticker)
    .sort((a, b) => (a.period < b.period ? -1 : 1));
  const shareRows = bankShareSeries(sharePanel, ticker);
  const perfLatest = perfRows[perfRows.length - 1];
  // Rate shock (market-risk tab): this bank's rows and its peers' band, both
  // as % of capital per +1 point.
  const shockRows = shockPanel.filter((r) => r.bank_ticker === ticker);
  const shockBand = shockRows.length
    ? peerBandsOf(shockPanel.map((r) => ({ bank_ticker: r.bank_ticker, period: r.period, value: r.pctCapital })), ticker)
    : null;
  // New bad loans (risk tab): this bank's formation history, its rank in the
  // latest quarter, and the peers' band on the same rate.
  const formation = formationForBank(formationPanel, ticker);
  const formationBand = formation
    ? peerBandsOf(formationPanel.map((r) => ({ bank_ticker: r.bank_ticker, period: r.period, value: r.rate })), ticker)
    : null;
  // Deposit maturity (risk tab) and risk-group lending (ownership tab), from
  // the audit-note summaries: this bank's rows, its peers' band on the
  // headline share, and its place in its latest quarter.
  const placeIn = <T extends { bank_ticker: string; period: string }>(rows: T[], period: string, value: (r: T) => number | null) => {
    const field = rows.filter((r) => r.period === period && value(r) != null).sort((a, b) => (value(b) as number) - (value(a) as number));
    const rank = field.findIndex((r) => r.bank_ticker === ticker) + 1;
    return { rankLabel: rank > 0 ? ordinal(rank, tx.locale) : null, field: field.length };
  };
  const depositOwn = depositPanel.filter((r) => r.bank_ticker === ticker);
  const depositLatest = depositOwn.at(-1) ?? null;
  const bandFor = <T extends { bank_ticker: string; period: string }>(rows: T[], value: (r: T) => number | null) =>
    peerBandsOf(rows.map((r) => ({ bank_ticker: r.bank_ticker, period: r.period, value: value(r) })), ticker);
  const depositBand = depositLatest ? bandFor(depositPanel, (r) => r.withinMonth) : null;
  const depositPeer = (() => {
    if (!depositLatest || !depositBand) return null;
    const midAt = (value: (r: DepositProfileRow) => number | null) =>
      bandFor(depositPanel, value)?.rows.find((b) => b.period === depositLatest.period) ?? null;
    const keys = ["demand", "upTo1m", "m1to3", "m3to12", "over1y"] as const;
    const mids = keys.map((k) => midAt((r) => r[k])?.mid ?? null);
    if (mids.some((m) => m == null)) return null;
    const ins = midAt((r) => r.insured);
    return {
      demand: mids[0]!, upTo1m: mids[1]!, m1to3: mids[2]!, m3to12: mids[3]!, over1y: mids[4]!,
      insured: ins?.mid ?? null, n: midAt((r) => r.demand)?.n ?? 0,
    };
  })();
  const depositPlace = depositLatest ? placeIn(depositPanel, depositLatest.period, (r) => r.withinMonth) : null;
  const relatedOwn = relatedPanel.filter((r) => r.bank_ticker === ticker);
  const relatedLatest = relatedOwn.at(-1) ?? null;
  const relatedBand = relatedLatest ? bandFor(relatedPanel, (r) => r.pctLoans) : null;
  const relatedPlace = relatedLatest ? placeIn(relatedPanel, relatedLatest.period, (r) => r.pctLoans) : null;
  // Market-risk (CAMELS S) section inputs.
  const hasMarketRisk =
    (!!perfLatest &&
      (perfLatest.fx_nop != null ||
        perfLatest.repricing_gap_1y != null ||
        perfLatest.lcr != null)) ||
    mrDetail.hasData;


  // Rank-in-field (display-study Phase 4): this bank's place among the banks
  // reporting the same quarter, per metric — the "are we winning?" context every
  // number needs. Same panel as /cross-bank, so the ranks reconcile.
  const rankOf = (
    key: "total_assets" | "roe" | "nim" | "car" | "cet1" | "cost_income",
    higherIsBetter = true,
  ): { rank: number; n: number } | null => {
    if (!perfLatest) return null;
    const field = heatmap
      .filter((r) => r.period === perfLatest.period && r[key] != null)
      .sort((a, b) => (higherIsBetter ? (b[key] as number) - (a[key] as number) : (a[key] as number) - (b[key] as number)));
    const i = field.findIndex((r) => r.bank_ticker === ticker);
    return i === -1 ? null : { rank: i + 1, n: field.length };
  };
  // Locale-aware ("5th" / "5.") and named with its field, so a rank among
  // every reporting bank never reads like one among a peer group.
  const ord = (n: number) => ordinal(n, tx.locale);
  // (The old rank chips are gone: the identity strip carries the assets rank and
  // "Where it stands" places every other metric on the field's distribution —
  // which is the same fact, said once, with the distance to the median attached.)
  // The deflator for real ROE (12-month average CPI) and the Financials real lens.
  const cpi = cpiFromIndex(
    (cpiRaw as { period_date: string; value: number | null }[]).filter(
      (r): r is { period_date: string; value: number } => r.value != null,
    ),
  );
  const cpi12m = lastVal(cpi.avg12);
  // Compare reads the bank-only panel; offer it only when this bank is on it.
  const inComparePanel = perfRows.length > 0;
  // Per-bank Capital section (the audit's add_missing gap) — audited §4 buffers.
  const hasCapital = !!perfLatest && (perfLatest.car != null || perfLatest.cet1 != null);

  const identityItems: Array<{ k: string; v: ReactElement | string }> = [];
  // The assets rank is the total-assets vital's note; it is not repeated here.
  const loc = tx.locale === "tr" ? "tr-TR" : "en-US";
  if (profile?.branches_total) identityItems.push({ k: "Branches", v: profile.branches_total.toLocaleString(loc) });
  if (profile?.personnel) identityItems.push({ k: "Staff", v: profile.personnel.toLocaleString(loc) });
  // Largest disclosed NAMED shareholder, read through the same split the
  // Ownership tab uses: the "Toplam" total and the "Diğer" residual never
  // rank (the residual is the biggest row for a dispersed bank and once
  // crowned Akbank's owner as "Diğer 55.8%" beside Sabancı Holding's 40.8%),
  // and it is never presented as free float. A tie names every tied holder.
  const largest = largestDisclosedShareholder(ownership);
  const shareFmt = (v: number) => formatNumberLabel(`${v.toFixed(1)}%`, tx.locale);
  identityItems.push({
    k: "Largest disclosed shareholder",
    v: largest
      ? largest.holders.length === 1
        ? `${holderShortName(largest.holders[0].holder)} ${shareFmt(largest.ratioPct)}`
        : tx("{0}, {1} each", {
            0: largest.holders.map((r) => holderShortName(r.holder)).join(" · "),
            1: shareFmt(largest.ratioPct),
          })
      : ownership.some((r) => r.item === "shareholder")
        ? tx("No shareholder named in the filing")
        : tx("No KAP shareholder data on file"),
  });

  // ⚠ on a period column = that quarter's extraction failed one or more
  // internal-sum identity checks (TL+FC=Total, parent=Σchildren, TOTAL=Σromans,
  // assets=liabilities+equity) — treat its figures with care. Scoped to the
  // statement(s) the DISPLAYED table shows: a footnote failure (stages, equity,
  // cash-flow) must not flag the Balance Sheet if its own figures are clean.
  const WARN_STATEMENTS: Record<string, string[]> = {
    bs: ["assets", "liabilities", "cross"],
    is: ["profit_loss"],
    cf: ["cash_flow"],
  };
  const STATEMENT_LABEL: Record<string, string> = {
    bs: "balance sheet",
    is: "income statement",
    cf: "cash flow statement",
  };
  const periodWarning = (p: string): string | null => {
    const byStmt = validation.get(p);
    if (!byStmt) return null;
    let failed = 0;
    let passed = 0;
    for (const s of WARN_STATEMENTS[statement] ?? []) {
      const c = byStmt.get(s);
      if (c) {
        failed += c.checks_failed;
        passed += c.checks_passed;
      }
    }
    if (failed === 0) return null;
    const label = STATEMENT_LABEL[statement] ?? statement;
    return tx("{0} of {1} internal-sum checks failed for this quarter's {2} extraction — figures may be incomplete or misread.", {0: failed, 1: failed + passed, 2: label});
  };
  const anyWarning = periods.some((p) => periodWarning(p) !== null);

  // ── The lens ──────────────────────────────────────────────────────────────
  // Four readings of the same filed rows, all off the same URL param so every one
  // of them is server-rendered and shareable:
  //   abs  — the filed figure (TL thousands)
  //   yoy  — nominal % vs the same quarter a year earlier
  //   real — that nominal y/y DEFLATED by CPI, plus a verdict word
  //   size — common-size: % of total assets (BS) / of interest income (IS), and
  //          on the balance sheet the SECTOR MEDIAN share and the gap to it
  //
  // A leading TTM column (trailing-twelve-month) is shown for the income statement
  // + cash flow in quarterly view only (at Q4 annual view, TTM equals the Q4 YTD
  // column). P&L and cash flow are YTD-cumulative within the year, so TTM
  // de-cumulates; the balance sheet is point-in-time (no TTM).
  const isReal = mode === "real";
  const isSize = mode === "size";
  // Flow statements (IS + CF) are filed year-to-date; `per` re-reads every
  // column on one basis. The leading last-twelve-months column is offered where
  // the columns themselves are not already twelve months (q, ytd).
  const isFlow = statement !== "bs";
  const showTtm = isFlow && (per === "q" || per === "ytd") && !isReal;
  const showPeers = isSize && statement === "bs" && sectorShares != null;
  const latestPeriod = periods[0] ?? null;

  // The deflator, matched to the quarter the table is read at.
  const cpiPick = cpiForPeriod(cpi.yoy, latestPeriod);

  // Common-size denominators, one per rendered column: total assets for the
  // balance sheet, interest income for the income statement. Same roman-total
  // arithmetic as the synthetic "Total Assets" row, so a share and the row it
  // divides agree by construction.
  const denomSeries: PeriodSeries =
    statement === "bs"
      ? sumSeries(bsPivot, BS_ASSET_ROMAN_HIERARCHIES, "assets")
      : (plPivot.get("I.") ?? new Map());

  const byOrdOf = (series: PeriodSeries): Map<number, number> => {
    const byOrd = new Map<number, number>();
    for (const [p, v] of series) {
      const o = ordOf(p);
      if (o != null && v != null) byOrd.set(o, v);
    }
    return byOrd;
  };
  // Absolute value per rendered column (TTM first when applicable). Deduction
  // lines are carried as positive magnitudes upstream — the accounting sign is
  // applied HERE, on the displayed figure, never to a growth rate.
  const colsAbs = (series: PeriodSeries, contra: boolean): (number | null)[] => {
    const byOrd = byOrdOf(series);
    const signed = (v: number | null): number | null => (v == null ? null : contra ? -v : v);
    const row = periods.map((p) => {
      const o = ordOf(p);
      if (!isFlow || o == null) return signed(series.get(p) ?? null);
      return signed(basisValue(byOrd, o, per));
    });
    if (!showTtm || latestOrd == null) return row;
    return [signed(ttmEndingAt(byOrd, latestOrd)), ...row];
  };
  // Nominal y/y per rendered column — computed on the MAGNITUDE, so a rising
  // expense reads +%.
  const colsYoy = (series: PeriodSeries): (number | null)[] => {
    const byOrd = byOrdOf(series);
    const row = periods.map((p) => {
      const o = ordOf(p);
      if (o == null) return null;
      if (!isFlow) return yoyPct(byOrd.get(o) ?? null, byOrd.get(o - 4) ?? null);
      return yoyPct(basisValue(byOrd, o, per), basisValue(byOrd, o - 4, per));
    });
    if (!showTtm || latestOrd == null) return row;
    return [yoyPct(ttmEndingAt(byOrd, latestOrd), ttmEndingAt(byOrd, latestOrd - 4)), ...row];
  };
  const denomCols = colsAbs(denomSeries, false);
  const colsSize = (series: PeriodSeries, contra: boolean): (number | null)[] =>
    colsAbs(series, contra).map((v, i) => {
      const d = denomCols[i];
      return v == null || d == null || d === 0 ? null : (v / d) * 100;
    });

  const numCells = (
    vals: (number | null)[],
    fmt: (v: number | null | undefined) => string,
  ): Cell[] => vals.map((v) => ({ text: fmt(v) }));

  /** The sector-median + gap pair, in the SAME display sign as the bank's own
   *  share (the peer map carries contra lines as magnitudes, as the pivot does).
   *  "--" whenever the peer set doesn't hold the line — never a fabricated 0. */
  const peerCells = (key: string | null, own: number | null, contra: boolean): Cell[] => {
    if (!showPeers) return [];
    const raw = key == null ? undefined : sectorShares!.shares.get(key);
    if (raw == null) return [{ text: "--", tone: "muted" }, { text: "--", tone: "muted" }];
    const med = contra ? -raw : raw;
    if (own == null) return [{ text: `${med.toFixed(1)}%` }, { text: "--", tone: "muted" }];
    const gap = own - med;
    return [
      { text: `${med.toFixed(1)}%` },
      {
        text: `${gap >= 0 ? "+" : "−"}${Math.abs(gap).toFixed(1)}`,
        tone: Math.abs(gap) >= 5 ? "warn" : undefined,
      },
    ];
  };

  /** The real lens: one row = nominal y/y | CPI y/y | real y/y | verdict, all at
   *  the latest displayed period. `realGrowth` DIVIDES — (1+n)/(1+cpi)−1. */
  const realCells = (series: PeriodSeries): Cell[] => {
    // A flow line is compared on the chosen basis (the quarter alone against
    // the same quarter a year earlier, by default), not as nine-month YTD.
    const r = realRead(isFlow ? basisSeries(series, per) : series, latestPeriod, cpiPick?.value ?? null);
    const tone = r.real == null ? undefined : r.real > 3 ? "pos" : r.real < -3 ? "neg" : "warn";
    return [
      { text: fmtPct(r.nominal) },
      { text: r.cpi == null ? "--" : `${PF.format(r.cpi)}%`, tone: "muted" },
      { text: fmtPct(r.real), tone },
      { text: r.verdict ?? "--", tone },
    ];
  };

  /** Every lens, for one catalog line. Pass `peerKey: null` to withhold the peer
   *  median — used for the two lines whose BRSA code is genuinely ambiguous
   *  fleet-wide (asset 2.3 is Factoring for some banks, Securities at Amortized
   *  Cost for others, and the banks that file it with a blank item_name can't be
   *  told apart), so a median across them would compare unlike lines. */
  const cellsForLine = (
    line: StandardLine,
    pivot: Map<string, PeriodSeries>,
    stmt: string,
    peerKey?: string | null,
  ): Cell[] => {
    const raw = lineSeries(pivot, line, stmt);
    // Fold contra lines to magnitude first — BRSA banks file them with either
    // sign — so the display sign is uniform fleet-wide.
    const series: PeriodSeries = line.contra
      ? new Map([...raw].map(([p, v]) => [p, v == null ? null : Math.abs(v)] as [string, number | null]))
      : raw;
    if (isReal) return realCells(series);
    if (isSize) {
      const shares = colsSize(series, !!line.contra);
      const key = peerKey === undefined ? `${stmt}::${line.hierarchy}` : peerKey;
      return [...numCells(shares, fmtShare), ...peerCells(key, shares[0] ?? null, !!line.contra)];
    }
    if (mode === "yoy") return numCells(colsYoy(series), fmtPct);
    return numCells(colsAbs(series, !!line.contra), fmtTl);
  };
  /** The lines whose peer median is withheld (see `cellsForLine`). */
  const AMBIGUOUS_PEER_LINES = new Set(["factoring_recv", "securities_amc"]);

  /**
   * Does this line exist in THIS bank's filing, in any displayed period?
   *
   * BRSA code 2.3 is Factoring on the deposit template and Securities-at-
   * Amortized-Cost on the participation one, so exactly one of the two labels is
   * always wrong for a given bank. The old table kept both rows and blanked the
   * inapplicable one to "--".
   *
   * That blank invited exactly the wrong reading. Ziraat's "Securities at
   * Amortized Cost" row was empty — but the bank holds ₺440bn of government paper
   * at amortized cost; its template files it under 2.4.1 because 2.3 is taken by
   * Factoring. Printing 0 there would have asserted the opposite of the truth.
   * So: drop the row the bank doesn't file, and show the 2.4 breakdown (2.4.1
   * Government Debt Securities / 2.4.2 Other) where the securities actually live.
   */
  const linePresent = (line: StandardLine, pivot: Map<string, PeriodSeries>, stmt: string): boolean => {
    const series = lineSeries(pivot, line, stmt);
    return periods.some((p) => series.get(p) != null);
  };

  /** A synthetic subtotal row (Total Assets / Total Liabilities / Total L&E). */
  const cellsForTotal = (series: PeriodSeries, peerKey: string): Cell[] => {
    if (isReal) return realCells(series);
    if (isSize) {
      const shares = colsSize(series, false);
      return [...numCells(shares, fmtShare), ...peerCells(peerKey, shares[0] ?? null, false)];
    }
    if (mode === "yoy") return numCells(colsYoy(series), fmtPct);
    return numCells(colsAbs(series, false), fmtTl);
  };

  const colCount = isReal
    ? 4
    : periods.length + (showTtm ? 1 : 0) + (showPeers ? 2 : 0);
  const unitLabel =
    mode === "yoy"
      ? "Year-over-year % change"
      : isReal
        ? "Year-over-year %, nominal and deflated"
        : isSize
          ? statement === "bs"
            ? "% of total assets"
            : "% of interest income"
          : "All numbers in TL millions";

  // Shared table header row. The lens decides the columns: period-end dates
  // (abs / yoy / size), plus the peer pair on a common-size balance sheet, or the
  // nominal→CPI→real→verdict quartet for one quarter on the real lens.
  const TH = "py-2 pl-4 text-right text-[13px] font-normal text-faint whitespace-nowrap";
  // The statement table labels rows by ordinal, so it has to use THIS filer's
  // numbering or a compressed-template bank gets its net operating profit
  // printed as "Other Operating Expenses". Latest period's roles are
  // representative — the table's columns are all one filer, one template.
  const plLinesForFiler = remapPlLines(
    PL_LINES,
    plRows[periods[0]] ?? [],
    plRoles[periods[0]],
  );

  // ── The profit bridge ────────────────────────────────────────────────────
  // It reads ONE column of the table — the latest, or the one the reader
  // picked (?at=) — on the same period basis as the table, and its title says
  // which months that is, so "Q3" is never ambiguous between the quarter alone,
  // nine months and twelve.
  const atPeriod = statement === "is" ? queryChoice(sp.at, periods, periods[0] ?? "") : "";
  const selCol = statement === "is" && !isReal && atPeriod ? periods.indexOf(atPeriod) + (showTtm ? 1 : 0) : undefined;
  const bridgeRows = statement === "is" && atPeriod ? derivePlRows(plRows, atPeriod, per) : null;
  const bridge = bridgeRows
    ? buildProfitBridge(buildWaterfall(bridgeRows, plRoles[atPeriod]), buildInterestFlow(bridgeRows))
    : null;
  const span = atPeriod ? basisSpan(atPeriod, per) : null;
  const monthName = (m: number) => tx(MONTHS[m - 1]);
  const qOf = atPeriod.slice(-1);
  const bridgePeriodText = !span
    ? atPeriod
    : per === "q"
      ? tx("Q{0} {1} alone, {2}–{3}", { 0: qOf, 1: span.toYear, 2: monthName(span.fromMonth), 3: monthName(span.toMonth) })
      : per === "ttm"
        ? tx("last 12 months, {0} {1}–{2} {3}", { 0: monthName(span.fromMonth), 1: span.fromYear, 2: monthName(span.toMonth), 3: span.toYear })
        : per === "fy"
          ? tx("full year {0}", { 0: span.toYear })
          : tx("first {0} months of {1}, {2}–{3}", { 0: span.toMonth, 1: span.toYear, 2: monthName(span.fromMonth), 3: monthName(span.toMonth) });
  const bridgeTitle = tx("How the profit was built · {0}", { 0: bridgePeriodText });
  const pct1 = (v: number) => v.toFixed(1);
  const leadParts = bridge
    ? [
        bridge.facts.expensePer100 != null
          ? tx("Of every ₺100 of interest income, ₺{0} goes out again as interest expense", { 0: pct1(bridge.facts.expensePer100) })
          : null,
        bridge.facts.feesCoverCosts != null
          ? tx("net fees cover {0}% of operating costs", { 0: bridge.facts.feesCoverCosts.toFixed(0) })
          : null,
        bridge.facts.taxRate != null ? tx("tax takes {0}% of pre-tax profit", { 0: pct1(bridge.facts.taxRate) }) : null,
      ].filter((x): x is string => x != null)
    : [];
  const bridgeLead = leadParts.length ? `${leadParts.join("; ")}.` : null;
  // Lines filed as exactly zero in every displayed period say nothing; they
  // are folded away behind a toggle (a line never filed stays, as "--").
  const showZeros = sp.zeros === "1";
  const zeroPlIds = new Set(
    statement === "is"
      ? plLinesForFiler
          .filter((line) => !line.subtotal && periods.every((p) => lineSeries(plPivot, line, "").get(p) === 0))
          .map((line) => line.id)
      : [],
  );

  const periodHeaderRow = (
    <tr className="border-b border-foreground">
      <th className="py-2 pl-0 text-left text-[13px] font-normal text-faint">{tx("Line item")}</th>
      {isReal ? (
        <>
          <th className={TH}>{tx("Nominal y/y")}</th>
          <th className={TH}>{tx("CPI y/y")}</th>
          <th className={`${TH} text-foreground`}>{tx("Real y/y")}</th>
          <th className={TH}>{tx("Verdict")}</th>
        </>
      ) : (
        <>
          {showTtm && (
            <th className={TH}>{tx("Last 12 months")}</th>
          )}
          {periods.map((p, i) => (
            <th
              key={p}
              className={`${TH} ${selCol === i + (showTtm ? 1 : 0) ? "font-semibold text-foreground" : ""}`}
              style={selCol === i + (showTtm ? 1 : 0) ? { boxShadow: "inset 0 -2px 0 var(--data)" } : undefined}
            >
              {/* "2026Q3" → "Q3 2026" / "2026 3.Ç", as everywhere else on the page. */}
              {statement === "is" && !isReal ? (
                <Link href={url({ at: p })} scroll={false} className="hover:text-foreground" title={tx("Read this column in the bridge above")}>
                  {tx(p)}
                </Link>
              ) : tx(p)}
              {periodWarning(p) && (
                <span title={tx(periodWarning(p)!)} className="ml-1 cursor-help text-amber-600">⚠</span>
              )}
            </th>
          ))}
          {showPeers && (
            <>
              <th className={TH}>{tx("Sector median")}</th>
              <th className={TH}>{tx("Gap (pp)")}</th>
            </>
          )}
        </>
      )}
    </tr>
  );
  // Cash flow renders from the CF_LINES catalog (codes are consistent across
  // banks). True only if some displayed period actually has CF data — else the
  // CF branch shows a "not available" note instead of an all-"--" table.
  const hasCfData = periods.some((p) => {
    for (const m of cfPivot.values()) if (m.get(p) != null) return true;
    return false;
  });

  // Participation banks (BDDK type 10003) file a different BRSA liabilities
  // layout — equity at XIV., not XVI., with fewer roman items — so they need a
  // separate label catalog + roman ranges. Assets and the income statement
  // share the deposit-bank hierarchy, so only liabilities switch.
  const liabLines = isParticipation ? BS_LIAB_LINES_PARTICIPATION : BS_LIAB_LINES;
  const liabRomans = isParticipation
    ? BS_LIAB_ROMAN_HIERARCHIES_PARTICIPATION
    : BS_LIAB_ROMAN_HIERARCHIES;
  const equityHierarchy = isParticipation
    ? BS_EQUITY_HIERARCHY_PARTICIPATION
    : BS_EQUITY_HIERARCHY;
  // The equity roman + its dotted sub-items, used to split the catalog.
  const equityRomanPrefix = isParticipation ? "XIV" : "XVI";
  const equityDotPrefix = isParticipation ? "14." : "16.";

  // Computed totals. Sum BRSA Roman-numeral parents — never sub-items
  // (e.g. "2.1 Loans" is inside "II. Amortized Cost"; including both would
  // double-count). Equity is summed separately; Total L&E folds it back in.
  const totalAssetsSeries = sumSeries(bsPivot, BS_ASSET_ROMAN_HIERARCHIES, "assets");
  const totalLiabSeries = sumSeries(bsPivot, liabRomans, "liabilities");
  const totalLeSeries = sumSeries(bsPivot, [...liabRomans, equityHierarchy], "liabilities");
  const totalAssets = cellsForTotal(totalAssetsSeries, SECTOR_TOTAL_ASSETS_KEY);
  const totalLiab = cellsForTotal(totalLiabSeries, SECTOR_TOTAL_LIABILITIES_KEY);
  const totalLE = cellsForTotal(totalLeSeries, SECTOR_TOTAL_LE_KEY);

  // Split the liability catalog at the equity boundary so the synthetic
  // "Total Liabilities" subtotal slots in *before* the equity block.
  const liabPreEquity = liabLines.filter(
    (l) => !l.hierarchy.startsWith(equityRomanPrefix) && !l.hierarchy.startsWith(equityDotPrefix),
  );
  const equityBlock = liabLines.filter(
    (l) => l.hierarchy.startsWith(equityRomanPrefix) || l.hierarchy.startsWith(equityDotPrefix),
  );

  // ── The shape (balance sheet) ─────────────────────────────────────────────
  // What this bank OWNS and what FUNDS it, as two composition columns — the read
  // the table can't give: each roman parent's share of total assets and its REAL
  // growth. The roman parents partition the balance sheet exactly, so the columns
  // close to 100% (anything unaccounted lands in an explicit "Other" row); "of
  // which Loans" is nested inside the amortized-cost parent and NOT re-counted.
  const taLatest = latestPeriod ? (totalAssetsSeries.get(latestPeriod) ?? null) : null;
  const assetLabelOf = (h: string) =>
    BS_ASSET_LINES.find((l) => l.hierarchy === h)?.label ?? h;
  const liabLabelOf = (h: string) => liabLines.find((l) => l.hierarchy === h)?.label ?? h;
  const assetCompLines: CompLine[] = [
    ...BS_ASSET_ROMAN_HIERARCHIES.map((h) => ({ hierarchy: h, label: assetLabelOf(h) })),
    { hierarchy: "2.1", label: "Loans", sub: true },
  ];
  const fundingCompLines: CompLine[] = [
    ...liabRomans.map((h) => ({ hierarchy: h, label: liabLabelOf(h) })),
    { hierarchy: equityHierarchy, label: "Shareholders' Equity" },
  ];
  const shapeCpi = cpiPick?.value ?? null;
  const assetComp =
    latestPeriod && taLatest
      ? compositionRows(bsPivot, "assets", assetCompLines, latestPeriod, taLatest, shapeCpi)
      : [];
  const fundingComp =
    latestPeriod && taLatest
      ? compositionRows(bsPivot, "liabilities", fundingCompLines, latestPeriod, taLatest, shapeCpi)
      : [];
  const shapeLead = balanceSheetLead(
    realRead(totalAssetsSeries, latestPeriod, shapeCpi),
    realRead(bsPivot.get("assets::2.1") ?? new Map(), latestPeriod, shapeCpi),
    realRead(bsPivot.get("liabilities::I.") ?? new Map(), latestPeriod, shapeCpi),
    tx.locale === "tr" ? "tr" : "en",
  );
  const cpiNote = cpiPick
    ? cpiPick.matched
      ? tx("CPI y/y read at the quarter end ({0}): {1}% · real = (1+nominal)/(1+CPI)−1, a deflation, not a subtraction", {0: monthLabel(cpiPick.month), 1: cpiPick.value.toFixed(1)})
      : tx("CPI y/y taken from the latest print ({0}): {1}% — the series does not yet reach {2} · real = (1+nominal)/(1+CPI)−1", {0: monthLabel(cpiPick.month), 1: cpiPick.value.toFixed(1), 2: latestPeriod ?? "this quarter"})
    : "CPI is not available for this quarter — real growth is left blank rather than guessed";

  // In-page jump-nav: only list groups that actually render (the ownership
  // group is conditional on having a KAP form), so every anchor resolves.
  const hasOwnership = ownership.length > 0;
  const bankNews = feedForBank(newsRows, ticker, 10,
    new Set(kapItems.filter((k) => k.source === "kap").map((k) => k.external_id)));
  const hasBankNews = bankNews.length > 0;
  // Tabs with nothing to say for this bank are not offered at all.
  const hiddenTabs: BankTab[] = [
    ...(hasMarketRisk || hasCapital ? [] : (["risk"] as BankTab[])),
    ...(hasOwnership ? [] : (["ownership"] as BankTab[])),
    ...(hasBankNews || earnings.length > 0 || kapItems.length > 0 ? [] : (["news"] as BankTab[])),
  ];
  const finQuery = `statement=${statement}&per=${per}&mode=${mode}&kind=${kind}`;

  // ── The Overview (lib/bank-overview.ts) ─────────────────────────────────
  // One peer basis throughout (licence class); every block whose inputs do
  // not resolve is left out rather than drawn half-empty.
  const ovLocale = tx.locale === "tr" ? "tr" : "en";
  const ovName = bankDisplayName(ticker);
  const ovAt = deskAt;
  const ovPeers = ovAt ? peerTable(heatmap, ticker, ovAt) : [];
  const ovHero = pickHero(ovPeers, typeof sp.m === "string" ? sp.m : null);
  const ovProfit = ovAt ? profitStructure(heatmap, fleetPl, fleetRoles, ticker, ovAt) : null;
  const ovAssets = new Map(perfRows.map((r) => [r.period, r.total_assets]));
  const ovQuarters = ovAt ? quarterSlices(deskPl, deskRoles, ovAssets, deskQuarters.slice(1)) : [];
  const ovMix = ovAt ? balanceMix(fleetBs, ticker, ovAt) : null;
  const ovNii = ovAt ? niiBridge(heatmap, fleetPl, fleetBs, ticker, ovAt) : null;
  const ovStages = ovAt ? stageTable(fleetStg, ticker) : null;
  const ovShare = (() => {
    const last = shareRows[shareRows.length - 1];
    if (!last || last.period !== ovAt) return null;
    const ago = shareRows.find((r) => ovAt && ordOf(r.period) === (ordOf(ovAt) ?? 0) - 4);
    return { assets: [last.assets_share, ago?.assets_share ?? null] as [number | null, number | null], deposits: [last.deposits_share, ago?.deposits_share ?? null] as [number | null, number | null] };
  })();
  const ovSpan = ovAt ? basisSpan(ovAt, "ttm") : null;
  const ovSpanText = ovSpan
    ? tx("Last 12 months · {0} {1}–{2} {3}", { 0: tx(MONTHS[ovSpan.fromMonth - 1]), 1: ovSpan.fromYear, 2: tx(MONTHS[ovSpan.toMonth - 1]), 3: ovSpan.toYear })
    : "";
  const ovHref = (key: string) => {
    const q = new URLSearchParams(finQuery);
    q.set("m", key);
    return `/banks/${ticker}?${q.toString()}`;
  };

  return (
    <SectorReport front={tab === "desk" ? "page" : "head"}>
      {/* The chapter frame (2026-12-11): the same breadcrumb, title, record
          line and pinned strip as every chapter. The bank's views are the
          strip's tabs, the chart period sits at its right end, and the name is
          printed once (the logo beside the title said it a second time). */}
      <div data-front-head>
      <ReportHeader
        crumbs={[{ label: "Banks", href: "/banks" }, { label: bankDisplayName(ticker) }]}
        title={bankDisplayName(ticker)}
        action={inComparePanel ? (
          <Link href={`/cross-bank?banks=${encodeURIComponent(ticker)}`}>
            {tx("Compare with peers")}<span aria-hidden="true">→</span>
          </Link>
        ) : undefined}
        record={<>
          {tx(ticker)}
          {BANK_TYPE_BY_TICKER[ticker] && <>{" · "}{tx(BANK_TYPE_BADGE_LABELS[BANK_TYPE_BY_TICKER[ticker]] ?? "Other")}</>}
          {allPeriods[0] && <>{" · "}{tx("Latest data: ")}<b className="font-normal text-foreground">{tx(quarterText(allPeriods[0]))}</b></>}
          {" · "}{tx(tab === "financials" && kind === "consolidated" ? "Audited quarterly filings, consolidated" : "Audited quarterly filings, bank-only")}
          {tab === "desk" && identityItems.map((it) => (
            <span key={it.k}>{" · "}{tx(it.k)}: <b className="font-medium text-foreground">{it.v}</b></span>
          ))}
        </>}
      />
      <BankTabs ticker={ticker} active={tab} hide={hiddenTabs} query={finQuery} controls={tab === "desk" ? undefined : <GlobalRangeSelector compact />} />
      </div>

      {/* ══ THE DESK ═══════════════════════════════════════════════════════
          The brief: who this bank is, where it stands in the field, what moved,
          what the rules say, what the balance sheet earns and what it is made
          of. It REPLACES the old Overview / Performance / Capital cards — those
          stated the same numbers a second time, which is what made this page
          seven screens long. */}
      {tab === "desk" && (
      <>
      {ovHero && (
        <OverviewLead
          hero={ovHero}
          bank={ovName}
          l={ovLocale}
          compareHref={`/cross-bank?view=time&m=${ovHero.row.spec.key}&banks=${encodeURIComponent(ticker)}`}
        />
      )}
      <PeerBlock rows={ovPeers} selected={ovHero?.row.spec.key ?? null} bank={ovName} l={ovLocale} hrefFor={ovHref} />
      {ovProfit && <ProfitBlock ps={ovProfit} qs={ovQuarters} nii={ovNii} bank={ovName} cpi={cpi12m} l={ovLocale} spanText={ovSpanText} />}
      {ovMix && (
        <BalanceBlock
          bm={ovMix}
          stages={ovStages}
          coverage={ovPeers.find((r) => r.spec.key === "npl_coverage") ?? null}
          share={ovShare}
          bank={ovName}
          l={ovLocale}
        />
      )}

      {/* ── The analyst's read ────────────────────────────────────────────
          Comparability badge (live: opinion + assurance + unit) and the
          latest machine-checked memo (pending until the analyst tables reach
          D1 — the component degrades silently, read-headlines style). */}
      <div className="mt-12"><AnalystSection ticker={ticker} kind={kind} /></div>
      </>
      )}

      {/* ── Market risk (CAMELS S) ────────────────────────────────────────
          FX net open position + interest-rate repricing gap from §4 footnotes. */}
      {tab === "risk" && hasMarketRisk && (
        <div className="mb-8 mt-6">
          <MarketRiskSection rows={perfRows} detail={mrDetail} />
          {shockRows.length > 0 && (
            <RateShockPanel bankName={bankDisplayName(ticker)} rows={shockRows} band={shockBand?.rows ?? null} universe={shockBand?.universe ?? null} />
          )}
        </div>
      )}

      {/* ── Capital (audited §4) ──────────────────────────────────────────
          Per-bank solvency buffers — the audit's add_missing gap. LCR lives in
          the Market Risk tiles above; this block is the capital side. */}
      {tab === "risk" && hasCapital && perfLatest && (
        <div className="mb-8">
          <Section
            title={tx("Capital")}
            description={tx("Audited capital ratios at {0}. The 12% is BDDK's target ratio; ranks are among the {1} banks that filed the quarter.", {0: perfLatest.period, 1: rankOf("car")?.n ?? "—"})}
            contentClassName=""
          >
            <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
              <Stat
                label={tx("Capital adequacy")}
                value={perfLatest.car != null ? `${perfLatest.car.toFixed(1)}%` : "—"}
                hint={tx(rankOf("car") ? tx("{0} of {1}", {0: ord(rankOf("car")!.rank), 1: rankOf("car")!.n}) : undefined)}
              />
              <Stat
                label={tx("Buffer over the 12% target")}
                value={perfLatest.car != null ? `${(perfLatest.car - 12).toFixed(1)}pp` : "—"}
                hint={tx("Capital adequacy − 12%")}
              />
              <Stat
                label={tx("CET1 ratio")}
                value={perfLatest.cet1 != null ? `${perfLatest.cet1.toFixed(1)}%` : "—"}
                hint={tx(rankOf("cet1") ? tx("{0} of {1}", {0: ord(rankOf("cet1")!.rank), 1: rankOf("cet1")!.n}) : undefined)}
              />
              <Stat
                label={tx("AT1 and Tier 2")}
                value={
                  perfLatest.car != null && perfLatest.cet1 != null
                    ? `${(perfLatest.car - perfLatest.cet1).toFixed(1)}pp`
                    : "—"
                }
                hint={tx("Capital adequacy − CET1")}
              />
            </div>
            {roomSummary && <CapitalRoomNote summary={roomSummary} ticker={ticker} bankName={bankDisplayName(ticker)} />}
          </Section>
        </div>
      )}

      {/* ── New bad loans (audited NPL roll-forward) ──────────────────────
          Formation rate against peers; after the Capital block on the same tab. */}
      {tab === "risk" && formation && (
        <div className="mb-8">
          <NplFormationPanel
            bankName={bankDisplayName(ticker)}
            rows={formation.own}
            rankLabel={formation.rank > 0 ? ord(formation.rank) : null}
            field={formation.field}
            band={formationBand?.rows ?? null}
            universe={formationBand?.universe ?? null}
          />
        </div>
      )}

      {/* ── How quickly deposits can leave (audited deposit-maturity note) ── */}
      {tab === "risk" && depositLatest && (
        <div className="mb-8">
          <DepositProfilePanel
            bankName={bankDisplayName(ticker)}
            rows={depositOwn}
            peerLatest={depositPeer}
            rankLabel={depositPlace?.rankLabel ?? null}
            field={depositPlace?.field ?? 0}
            band={depositBand?.rows ?? null}
            universe={depositBand?.universe ?? null}
          />
        </div>
      )}

      {/* ── Financials ────────────────────────────────────────────────────
          The page's core: the SHAPE layer (composition / waterfall / flow) above
          the standardized BS / IS / CF tables, with the lens + statement controls. */}
      {tab === "financials" && (
      <div className="mb-8 mt-6">
        <Section title={tx("Financials")} contentClassName="">
          {/* The controls, ABOVE the shape they drive — and grouped by scope, because
              they do not all reach the same distance. Statement, basis and periods
              re-read the filings, so they change the shape AND the table. The lens
              is a way of *reading* the same rows: it now drives the composition's
              trailing column too, so no control is inert on what sits above it. */}
          <div className="mb-6 flex flex-wrap items-start gap-x-8 gap-y-4 border-b border-border pb-4">
            <ControlGroup label={tx("Statement")}>
              {(["bs", "is", "cf"] as const).map((s2) => (
                <Toggle key={s2} href={url({ statement: s2 })} on={s2 === statement}>
                  {tx(s2 === "bs" ? "Balance sheet" : s2 === "is" ? "Income statement" : "Cash flow")}
                </Toggle>
              ))}
            </ControlGroup>

            <ControlGroup label={tx("Period")} hint={PER_HINT[statement === "bs" ? `bs_${per}` : per]}>
              {(statement === "bs" ? (["q", "fy"] as const) : (["q", "ytd", "ttm", "fy"] as const)).map((b) => (
                <Toggle key={b} href={url({ per: b })} on={b === per}>
                  {tx(statement === "bs" ? (b === "fy" ? "Year-end" : "Quarter-end") : PER_LABEL[b])}
                </Toggle>
              ))}
            </ControlGroup>

            <ControlGroup label={tx("Show as")}>
              {(statement === "cf"
                ? (["abs", "yoy", "real"] as const)
                : (["abs", "yoy", "real", "size"] as const)
              ).map((m) => (
                <Toggle key={m} href={url({ mode: m })} on={m === mode} title={tx(LENS_HINT[m])}>
                  {tx(LENS_LABEL[m])}
                </Toggle>
              ))}
            </ControlGroup>

            <ControlGroup label={tx("Scope")}>
              {(["unconsolidated", "consolidated"] as const).map((k) => (
                <Toggle key={k} href={url({ kind: k })} on={k === kind}>
                  {tx(k === "unconsolidated" ? "Bank-only" : "Consolidated")}
                </Toggle>
              ))}
            </ControlGroup>
          </div>

          {/* The shape — what the statement IS, before what it says. Balance sheet:
              two composition columns. Income statement: the waterfall, or the
              interest flow. Cash flow has no shape layer — just the table. */}
          {statement === "bs" && (
            <BsShape
              assets={assetComp}
              funding={fundingComp}
              lens={mode}
              lead={shapeLead}
              meta={tx("{0} · share of total assets", {0: latestPeriod ?? "—"})}
              footnote={cpiNote}
            />
          )}
          {statement === "is" && (
            bridge ? (
              <ProfitBridge bridge={bridge} title={bridgeTitle} lead={bridgeLead} unit={tx("₺ billion")} />
            ) : (
              <p className="mb-6 text-[14px] text-muted-foreground">{tx("The profit bridge for {0} cannot be drawn: the filing does not reconcile on this basis or a needed quarter is missing. The filed rows are in the table below.", {0: bridgePeriodText})}</p>
            )
          )}

          {/* Balance Sheet — single table, assets and liabilities together */}
          {statement === "bs" && (
          <section className="group mb-6">
            <div className="flex items-baseline justify-between gap-3 pb-2">
              <h2 className="text-[18px] font-semibold text-foreground">{tx("Balance Sheet")}</h2>
              <div className="flex items-center gap-2">
                <span className="text-[13px] text-faint">{tx(unitLabel)}</span>
                <CopyTableButton />
              </div>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full border-collapse">
                <thead className="text-muted-foreground">{tx(periodHeaderRow)}</thead>
                <tbody>
                  <GroupRow label={tx("Assets — what it owns")} span={colCount + 1} />
                  {(() => {
                    // Standard, uniform layout for every bank. Asset code 2.3 holds
                    // Factoring (deposit layout) OR Securities at Amortized Cost
                    // (participation / Garanti); 2.4 holds Other OR the ECL (which
                    // audit.ts remaps to 2.ecl). Keep BOTH the Factoring and Securities
                    // rows always present — the one that doesn't apply to this bank
                    // renders blank rather than being relabelled or dropped (which had
                    // caused inconsistent labels + a duplicate ECL row).
                    const n23 = bsNames.get("assets::2.3") ?? "";
                    const n24 = bsNames.get("assets::2.4") ?? "";
                    const layoutB = /beklenen\s*zarar|expected\s*credit/i.test(n24)
                      || (!/fakto?ring/i.test(n23) && /menkul|securit|amorti[sz]|maliyet|itfa/i.test(n23));
                    return BS_ASSET_LINES.filter((line) => {
                      // The template-alternative row that this bank does not file.
                      if (line.id === "factoring_recv" && layoutB) return false;
                      if (line.id === "securities_amc" && !layoutB) return false;
                      // A breakdown line the bank never filed (2.4.1 / 2.4.2 exist on
                      // 28 of 36 banks) — a row of "--" says nothing.
                      if (indentLevel(line.hierarchy) >= 2 && !linePresent(line, bsPivot, "assets")) return false;
                      return true;
                    }).map((line) => (
                      <Row
                        key={line.id}
                        label={tx(line.label)}
                        cells={cellsForLine(
                          line,
                          bsPivot,
                          "assets",
                          AMBIGUOUS_PEER_LINES.has(line.id) ? null : undefined,
                        )}
                        depth={indentLevel(line.hierarchy)}
                      />
                    ));
                  })()}
                  <Row label={tx("Total Assets")} cells={totalAssets} divider />
                  <GroupRow label={tx("Liabilities & equity — what pays for it")} span={colCount + 1} />
                  {liabPreEquity.map((line) => (
                    <Row
                      key={line.id}
                      label={tx(line.label)}
                      cells={cellsForLine(line, bsPivot, "liabilities")}
                      depth={indentLevel(line.hierarchy)}
                    />
                  ))}
                  <Row label={tx("Total Liabilities")} cells={totalLiab} divider />
                  {equityBlock.map((line) => (
                    <Row
                      key={line.id}
                      label={tx(line.label)}
                      cells={cellsForLine(line, bsPivot, "liabilities")}
                      depth={indentLevel(line.hierarchy)}
                    />
                  ))}
                  <Row label={tx("Total Liabilities & Equity")} cells={totalLE} divider />
                </tbody>
              </table>
            </div>
          </section>
          )}

          {/* Income Statement — standardized table. The flow diagram no longer sits
              below it: the waterfall + interest fan are the SHAPE layer above. */}
          {statement === "is" && (
          <section className="group">
            <div className="flex items-baseline justify-between gap-3 pb-2">
              <h2 className="text-[18px] font-semibold text-foreground">{tx("Income Statement")}</h2>
              <div className="flex items-center gap-2">
                <span className="text-[13px] text-faint">{tx(unitLabel)}</span>
                <CopyTableButton />
              </div>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full border-collapse">
                <thead className="text-muted-foreground">{tx(periodHeaderRow)}</thead>
                <tbody>
                  {/* Only the six sums that close a block are subtotals; the rest are
                      components with their breakdown nested under them. Passing
                      `divider={line.bold}` (as this did) ruled EVERY top-level line —
                      thirty identical bands, no hierarchy. */}
                  {plLinesForFiler
                    .filter((line) => showZeros || !zeroPlIds.has(line.id))
                    .map((line) => (
                    <Row
                      key={line.id}
                      label={tx(line.label)}
                      cells={cellsForLine(line, plPivot, "")}
                      divider={line.subtotal}
                      depth={indentLevel(line.hierarchy)}
                      sel={selCol}
                    />
                  ))}
                </tbody>
              </table>
            </div>
            {zeroPlIds.size > 0 && (
              <p className="mt-2 text-[13px] text-faint">
                {showZeros
                  ? tx("Lines that are zero in every period are shown.")
                  : tx("{0} lines that are zero in every period are hidden.", { 0: zeroPlIds.size })}{" "}
                <Link href={`${url({ at: atPeriod })}${showZeros ? "" : "&zeros=1"}`} scroll={false} className="text-primary hover:underline">
                  {tx(showZeros ? "Hide them" : "Show them")}
                </Link>
              </p>
            )}
          </section>
          )}

          {/* Cash Flow — standardized via the CF_LINES catalog (BRSA hierarchy
              codes are consistent across banks). Empty → "not available" note. */}
          {statement === "cf" && (
            !hasCfData ? (
              <section className="rounded-[10px] border border-border bg-card px-5 py-4 text-xs text-muted-foreground">{tx("Cash flow statement not available for these periods.")}</section>
            ) : (
            <section className="group">
              <div className="flex items-baseline justify-between gap-3 pb-2">
                <h2 className="text-[18px] font-semibold text-foreground">{tx("Cash Flow")}</h2>
                <div className="flex items-center gap-2">
                  <span className="text-[13px] text-faint">{tx(unitLabel)}</span>
                  <CopyTableButton />
                </div>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full border-collapse">
                  <thead className="text-muted-foreground">{tx(periodHeaderRow)}</thead>
                  <tbody>
                    {CF_LINES.map((line) =>
                      line.header ? (
                        <tr key={line.id}>
                          <td
                            colSpan={colCount + 1}
                            className="border-b border-border pb-1 pt-4 text-[12px] text-faint"
                          >
                            {tx(line.label)}
                          </td>
                        </tr>
                      ) : (
                        <Row
                          key={line.id}
                          label={tx(line.label)}
                          cells={cellsForLine(line, cfPivot, "")}
                          divider={CF_ROMAN_HIERARCHIES.includes(line.hierarchy)}
                          depth={indentLevel(line.hierarchy)}
                        />
                      ),
                    )}
                  </tbody>
                </table>
              </div>
            </section>
            )
          )}

          <p className="mt-3 text-[13px] leading-relaxed text-muted-foreground">{tx("Lines aligned by BRSA hierarchy code. \"--\" indicates the line was not reported for that period or did not extract.")}{statement === "bs" && (
              <>{tx(" \"Total Assets\", \"Total Liabilities\", and \"Total Liabilities & Equity\" are computed as sums of the Roman-numeral rows. Lines labelled \"(-)\" are deductions shown as magnitudes.")}</>
            )}
            {statement === "cf" && (
              <>{tx(" Section totals (Roman numerals) follow the BRSA chain V = I+II+III+IV and VII = V+VI; amounts are cumulative year-to-date.")}</>
            )}
            {mode === "yoy" && (
              <>{tx(" Cells show year-over-year % change vs the same quarter one year earlier; \"--\" where the prior-year period is unavailable.")}</>
            )}
            {isReal && (
              <>
                {" "}{tx("Real growth deflates the nominal rate:")}{" "}{tx("(1 + nominal) / (1 + CPI) − 1 — a division, not a subtraction. Columns are the latest displayed quarter (")}{tx(latestPeriod ?? "—")}{tx(") against the same quarter a year earlier. ")}{tx(cpiNote)}{tx(". The verdict band is real > +3% growing, −3% to +3% standing still, < −3% shrinking.")}</>
            )}
            {isSize && statement === "bs" && (
              <>
                {" "}{tx("Every line is shown as a % of total assets (the sum of the Roman-numeral rows).")}{" "}
                {tx(showPeers && sectorShares
                  ? tx("\"Sector median\" is the median share across the {0} {1} banks that filed {2} on the same BRSA template — the two templates put different line-items on the same Roman numeral, so a median across both would compare unlike lines. A peer that filed the quarter but not the line counts as zero. \"Gap\" is this bank's share minus that median, in percentage points; ±5pp or wider is marked amber. The median is withheld (\"--\") for Factoring Receivables and Securities at Amortized Cost: both are filed under code 2.3, and banks that leave the line unnamed cannot be told apart — so no peer set can be formed for them without guessing.", {0: sectorShares.n, 1: isParticipation ? "participation" : "deposit / development", 2: latestPeriod})
                  : "The sector median is unavailable for this quarter.")}
              </>
            )}
            {isSize && statement === "is" && (
              <>{tx(" Every line is shown as a % of interest / profit-share income (BRSA line I.) — the denominator that makes two banks of different size comparable line-for-line.")}</>
            )}
            {isFlow && (
              <>{" "}{tx(PER_HINT[per])}{showTtm && <>{" "}{tx("\"Last 12 months\" is the twelve months ending the latest quarter, built from the year-to-date filings.")}</>}</>
            )}
            {anyWarning && (
              <> <span className="text-amber-600">⚠</span>{tx(" marks a period whose extraction failed internal-sum validation (TL+FC=Total, subtotal=Σcomponents) — treat those figures with care.")}</>
            )}
          </p>
        </Section>
      </div>
      )}

      {/* ── Ownership ─────────────────────────────────────────────────────
          KAP view: disclosed-shareholder bars (residual last, never called
          free float) + §7 subsidiary chips. */}
      {tab === "ownership" && hasOwnership && (
        <div className="mb-8 mt-6">
          <Section title={tx("Ownership")} contentClassName="">
            <OwnershipSummary rows={ownership} />
          </Section>
          {relatedLatest && (
            <RelatedLendingPanel
              bankName={bankDisplayName(ticker)}
              rows={relatedOwn}
              peerMid={relatedBand?.rows.find((b) => b.period === relatedLatest.period)?.mid ?? null}
              rankLabel={relatedPlace?.rankLabel ?? null}
              field={relatedPlace?.field ?? 0}
              band={relatedBand?.rows ?? null}
              universe={relatedBand?.universe ?? null}
            />
          )}
        </div>
      )}

      {/* ── In the News ───────────────────────────────────────────────────
          The /news lines that name this bank, less the filings listed below
          (deterministic name→ticker matcher). Only renders when tagged items
          exist, so quiet banks don't get an empty section. */}
      {tab === "news" && hasBankNews && (
        <div className="mb-8 mt-6">
          <Section title={tx("In the news")} contentClassName="">
            <BankNewsSection items={bankNews} />
          </Section>
        </div>
      )}

      {/* ── Earnings & Disclosures ────────────────────────────────────────
          Compact results/presentation list + recent KAP filings, side by side. */}
      {tab === "news" && (
        <div className="mb-8">
          <Section title={tx("Results and disclosures")} contentClassName="">
            <EarningsDisclosures earnings={earnings} disclosures={kapItems} ticker={ticker} />
          </Section>
        </div>
      )}

      {/* ── Earnings calls ────────────────────────────────────────────────
          What management actually said, quarter by quarter. Rendered only for
          the banks that hold an English call — for the rest the block would be
          a permanent empty state about someone else's editorial decision. */}
      {tab === "news" && TRANSCRIPT_BANKS.has(ticker) && (
        <div className="mb-8">
          <Section title={tx("Earnings calls")} contentClassName="">
            <CallTranscripts calls={calls} ticker={ticker} holdsCalls />
          </Section>
        </div>
      )}

      <SectorFooter />
    </SectorReport>
  );
}
