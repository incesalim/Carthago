import { localizeMetadata } from "@/i18n/metadata";
import { getText } from "@/i18n/server";
import Link from "next/link";
import { SectorContents, SectorDirectory, SectorFooter, SectorGrid, SectorSection } from "@/app/components/sector-report";
import rs from "@/app/components/sector-report.module.css";
import { bankSummaries } from "@/app/lib/audit";
import { auditRatioLatestPeriod } from "@/app/lib/audit-ratios";
import { BANK_COUNT } from "@/app/lib/bank_names";
import SectorTrend from "@/app/components/SectorTrend";
import SectorBreakdown from "@/app/components/SectorBreakdown";
import { sectorBalanceSheetStructure, sectorOperatingNetwork, operatingNetworkViews } from "@/app/lib/sector-overview";
import { parseAsOf } from "@/app/lib/as-of";
import { FRONT_MEASURES, MEASURES, asLocale, dayShort, monthShort, parseRange, quarterShort, type Compare, type GroupId } from "@/app/lib/findings";
import { analyseAt, loadFrontSeries, upTo } from "@/app/lib/front-data";
import {
  Band, Dateline, FindingsIndex, Lead, ReleaseList, SourceDrawer, SourceLink, WhoMoved, hrefWith, measureBandItems, measureSpec, UI, type Query,
} from "@/app/components/front/front-parts";
import s from "@/app/components/front/front.module.css";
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

const HOME_TEXT = {
  en: {
    chapter: (label: string) => `${label}: the chapter`,
    weekly: "Weekly bulletin", monthly: "Monthly bulletin", cpi: "Consumer prices", audited: "Audited filings",
    weeklySub: "BDDK · loans, deposits, securities", monthlySub: "BDDK · balance sheet, income, ratios", cpiSub: "TÜİK via TCMB EVDS",
    auditedSub: (n: number | null) => (n ? `BRSA · ${n} banks` : "BRSA · quarterly reports"),
    reference: "Sector at a glance", referenceLatest: "Balance sheet structure and the operating network are shown for the latest month only.", back: "Back to latest",
  },
  tr: {
    chapter: (label: string) => `${label}: bölümün tamamı`,
    weekly: "Haftalık bülten", monthly: "Aylık bülten", cpi: "Tüketici fiyatları", audited: "Bağımsız denetim raporları",
    weeklySub: "BDDK · krediler, mevduat, menkul kıymetler", monthlySub: "BDDK · bilanço, gelir tablosu, rasyolar", cpiSub: "TÜİK, TCMB EVDS üzerinden",
    auditedSub: (n: number | null) => (n ? `BDDK · ${n} banka` : "BDDK · çeyreklik raporlar"),
    reference: "Sektöre genel bakış", referenceLatest: "Bilanço yapısı ve şube ağı yalnızca en güncel ay için gösterilir.", back: "En güncele dön",
  },
} as const;

/** The audited quarter a month can see: the newest quarter that has ended by then. */
const quarterAtOrBefore = (month: string) => {
  const y = Number(month.slice(0, 4)), mo = Number(month.slice(5, 7));
  const q = Math.floor(mo / 3);
  return q === 0 ? `${y - 1}Q4` : `${y}Q${q}`;
};

/**
 * The front page, direction A (approved 2026-12-12).
 *
 * One computed finding leads, with its figure, its chart and its source; the
 * band of six measures switches the lead; "Who moved?" compares the bank
 * groups; the rest of the findings and the releases in view sit below.
 *
 * Every control is a link and the URL is the view: `m` measure, `asof` view
 * month, `cmp=prev` against the previous period, `range`, `g` open group,
 * `src` source drawer, `pin` a pinned month. Findings speak about the view
 * month; a pinned month moves the readout and "Who moved?" only.
 */
export default async function FrontPage({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const tx = await getText();
  const l = asLocale(tx.locale);
  const t = UI[l], h = HOME_TEXT[l];
  const raw = await searchParams;
  const one = (k: string) => { const v = raw[k]; return Array.isArray(v) ? v[0] : v; };

  const [fs, bankCount, auditedLatest, balanceStructure, operatingNetwork] = await Promise.all([
    loadFrontSeries(),
    auditedBankCount(),
    auditRatioLatestPeriod().catch(() => null),
    sectorBalanceSheetStructure(),
    sectorOperatingNetwork(),
  ]);

  const latest = fs.latest;
  if (!latest) {
    return <main className={s.front}><p className={s.mvEmpty}>{tx("No published observations in the selected period.")}</p></main>;
  }

  // ── the view, from the URL; defaults are left out of every link ──
  const mParam = one("m");
  const mId: string = mParam && (FRONT_MEASURES as readonly string[]).includes(mParam) ? mParam : "npl";
  const requested = parseAsOf(one("asof"));
  const month = requested && fs.months.includes(requested) ? requested : latest;
  const cmp: Compare = one("cmp") === "prev" ? "prev" : "yoy";
  const range = parseRange(one("range"));
  const gParam = one("g");
  const open = gParam && ["sector", "state", "domestic", "foreign", "participation", "devinv"].includes(gParam) ? (gParam as GroupId) : null;
  const src = one("src");
  const monthly = MEASURES[mId].freq === "M";
  const pinParam = parseAsOf(one("pin"));
  const pin = monthly && pinParam && pinParam < month && fs.months.includes(pinParam) ? pinParam : null;
  const q: Query = {
    m: mId === "npl" ? undefined : mId,
    asof: month === latest ? undefined : month,
    cmp: cmp === "prev" ? "prev" : undefined,
    range: range === "3y" ? undefined : range,
    g: open ?? undefined,
    src: src && (FRONT_MEASURES as readonly string[]).includes(src) ? src : undefined,
    pin: pin ?? undefined,
  };
  const asof = q.asof ?? null;

  const analyses = FRONT_MEASURES.map((id) => analyseAt(fs, id, month, cmp));
  const lead = analyses.find((a) => a.m.id === mId)!;
  const moved = pin ? analyseAt(fs, mId, pin, cmp) : lead;
  const hrefFor = (id: string) => hrefWith("/", q, { m: id === "npl" ? undefined : id, g: undefined, pin: undefined, src: undefined });

  // ── releases in this view: the newest of each source on or before the view month ──
  const credit = analyses.find((a) => a.m.id === "credit");
  const cpiLast = upTo(fs.cpiAvg, month).filter((r) => r.value != null).at(-1);
  const auditedQ = auditedLatest ? (auditedLatest <= quarterAtOrBefore(month) ? auditedLatest : quarterAtOrBefore(month)) : null;
  const viewQ = asof ? `?asof=${asof}` : "";
  const releases = [
    credit?.last ? { date: dayShort(credit.last.period, l), label: h.weekly, sub: h.weeklySub, href: `/credit${viewQ}` } : null,
    { date: monthShort(month, l), label: h.monthly, sub: h.monthlySub, href: `/asset-quality${viewQ}` },
    cpiLast ? { date: monthShort(cpiLast.period, l), label: h.cpi, sub: h.cpiSub, href: "/economy/inflation" } : null,
    auditedQ ? { date: quarterShort(auditedQ, l), label: h.audited, sub: h.auditedSub(month === latest ? bankCount : null), href: "/banks" } : null,
  ].filter((r): r is NonNullable<typeof r> => r != null);

  const srcA = q.src ? analyses.find((a) => a.m.id === q.src) : undefined;
  const isLatest = month === latest;
  const network = operatingNetworkViews(operatingNetwork);

  return (
    <main>
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify({ ...datasetJsonLd, name: tx(datasetJsonLd.name), description: tx(datasetJsonLd.description), inLanguage: tx.locale }) }}
      />
      <div className={s.front} style={{ minHeight: 0 }}>
        <Dateline path="/" q={q} months={fs.months} month={month} latest={latest} l={l} pin={pin} />
        <Lead a={lead} l={l} path="/" q={q} range={range} pin={pin} pinnable={monthly}
          alts={analyses}
          links={(x) => <>
            <SourceLink href={hrefWith("/", q, { src: x.m.id })} l={l} />
            <Link href={`${x.m.analysis}${viewQ}`}>{h.chapter(x.m.label[l])}</Link>
          </>} />
        <Band items={measureBandItems(analyses, mId, l, cmp, hrefFor)} label={t.measures} />
        <WhoMoved a={moved} l={l} path="/" q={q} open={open} />
        <div id="findings" className={`${s.grid12} ${s.lower}`}>
          <FindingsIndex analyses={analyses} current={mId} l={l} hrefFor={hrefFor} />
          <ReleaseList title={t.releases} items={releases} />
        </div>
      </div>

      <div data-sector-report className={rs.report} style={{ minHeight: 0 }}>
        <SectorContents front sections={[{ id: "findings", label: "Other findings" },
          ...(isLatest ? [{ id: "balance-sheet", label: "Balance sheet structure" }, { id: "operating-network", label: "Operating network" }] : [])]} />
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
          <p className="text-[14px] text-muted-foreground">
            {h.referenceLatest}{" "}
            <Link href={hrefWith("/", q, { asof: undefined, pin: undefined })} className="font-medium text-primary">{h.back}</Link>
          </p>
        )}
        <SectorDirectory asOf={{ month, latest, months: fs.months }} />
        <SectorFooter />
      </div>

      <SourceDrawer spec={srcA ? measureSpec(srcA, l, asof) : null} closeHref={hrefWith("/", q, { src: undefined })} l={l} />
    </main>
  );
}
