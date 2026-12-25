/**
 * Regions, on the front frame: banking by province, from BDDK FinTürk
 * (`bddk_province_stats`).
 *
 * Opens with the frame the economy section uses and four quarterly measures
 * from lib/regions-measures; the body is one map with eight measures and five
 * bank groups, then the three big cities' shares over time. Every figure is a
 * quotient of published FinTürk columns; location is the booking branch, which
 * the page states beside the map.
 */
import type { Metadata } from "next";
import { localizeMetadata } from "@/i18n/metadata";
import { getText } from "@/i18n/server";
import { readAsOf } from "@/app/lib/as-of-server";
import { asLocale, quarterShort, type Pt } from "@/app/lib/findings";
import { fmtValue, periodMonth } from "@/app/lib/macro";
import { chartRows } from "@/app/lib/digital-math";
import { REGIONS_SPEC } from "@/app/lib/regions-measures";
import {
  REGION_GROUPS, concentrationSeries, concentrationTotals, populationBreak, provinceRowsAt, provinceValues,
  regionPeriods, regionSectorSeries, yearEarlier, type RegionGroup,
} from "@/app/lib/regions";
import { EconomyFrame, parseEconomy } from "@/app/components/front/EconomyFrame";
import { FullTable } from "@/app/components/front/economy-body";
import { ReportDirectory, SectorContents, SectorFooter, SectorGrid, SectorSection } from "@/app/components/sector-report";
import { GlobalRangeSelector } from "@/app/components/range-context";
import TimeSeriesChart from "@/app/components/TimeSeriesChart";
import { nf } from "@/app/lib/chart-format";
import fs from "@/app/components/front/front.module.css";
import rs from "@/app/components/sector-report.module.css";
import x from "@/app/economy/economy-body.module.css";
import { RegionMap, type GroupData } from "./RegionMap";
import { PROVINCE_SHAPES } from "./province-shapes";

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

/** '2026-09' → '2026Q3', the frame's quarter key. */
const toQuarter = (period: string) => `${period.slice(0, 4)}Q${Math.ceil(Number(period.slice(5, 7)) / 3)}`;

const CITIES = [
  { code: "IST", label: { en: "İstanbul", tr: "İstanbul" } },
  { code: "ANK", label: { en: "Ankara", tr: "Ankara" } },
  { code: "IZM", label: { en: "İzmir", tr: "İzmir" } },
  { code: "REST", label: { en: "Other 78 provinces and abroad", tr: "Diğer 78 il ve yurt dışı" } },
] as const;
type City = (typeof CITIES)[number]["code"];
const PROVINCE_NAMES = new Map(PROVINCE_SHAPES.map((p) => [p.code, p.name]));

export default async function RegionsPage({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const asOf = await readAsOf(searchParams);
  const tx = await getText();
  const l = asLocale(tx.locale);
  const t = (en: string, tr: string) => (l === "tr" ? tr : en);
  const locale = l === "tr" ? "tr-TR" : "en-US";
  const view = parseEconomy(await searchParams, REGIONS_SPEC, asOf);

  const periods = await regionPeriods();
  const latest = periods.at(-1) ?? null;
  const prior = latest ? yearEarlier(latest) : null;
  const [groupRows, loanTotals, depositTotals, sectorSeries] = await Promise.all([
    provinceRowsAt([latest, prior].filter((p): p is string => p != null)),
    concentrationTotals("sector", "loans_total"),
    concentrationTotals("sector", "deposits_total"),
    regionSectorSeries(),
  ]);
  const rowsAt = (period: string | null, g: RegionGroup) => groupRows.find((r) => r.period === period && r.group === g)?.rows ?? [];
  const mapData = Object.fromEntries(
    REGION_GROUPS.map((g) => [g, { rows: rowsAt(latest, g), prior: rowsAt(prior, g) }]),
  ) as Record<RegionGroup, GroupData>;

  const byCity = (totals: typeof loanTotals) => {
    const rows = concentrationSeries(totals);
    return Object.fromEntries(CITIES.map((c) => [c.code, rows.filter((r) => r.bank_type_code === c.code).map((r) => ({ period: toQuarter(r.period), value: r.value }))])) as Record<City, Pt[]>;
  };
  const loans = byCity(loanTotals), deposits = byCity(depositTotals);
  const series: Record<string, Pt[]> = {
    loans: loans.IST, deposits: deposits.IST,
    lenders: sectorSeries.map((r) => ({ period: toQuarter(r.period), value: r.over_100 })),
    branches: sectorSeries.map((r) => ({ period: toQuarter(r.period), value: r.branches })),
  };

  const pct = (v: number | null | undefined, dp = 1) => fmtValue(v, "pct", dp, l);
  const quarter = latest ? quarterShort(toQuarter(latest), l) : "—";
  const popBreak = populationBreak(sectorSeries);
  const populationNote = popBreak
    ? tx(
        "BDDK divides this quarter's per-person figures by a population of {0} million, against up to {1} million in earlier quarters, apparently adults only. Compare provinces within this quarter, not with other quarters.",
        { 0: nf(popBreak.population / 1e6, 1, locale), 1: nf(popBreak.earlier / 1e6, 1, locale) },
      )
    : undefined;

  // ── the map's own finding: how many provinces borrow more than they save, and the two ends ──
  const ratio = provinceValues("loan_deposit", mapData.sector.rows, mapData.sector.prior)
    .filter((v): v is typeof v & { value: number } => v.value != null).sort((a, b) => b.value - a.value);
  const top = ratio[0], bottom = ratio.at(-1), over = sectorSeries.at(-1);
  const name = (v: { code: string; name: string }) => PROVINCE_NAMES.get(v.code) ?? v.name;
  const last = (pts: Pt[]) => pts.at(-1)?.value ?? null, yearBack = (pts: Pt[]) => pts.at(-5)?.value ?? null;
  const three = (s: Record<City, Pt[]>) => (last(s.REST) == null ? null : 100 - (last(s.REST) as number));
  const quarters = loans.IST.slice(-12).reverse().map((p) => p.period);
  const atQ = (pts: Pt[], q: string) => pts.find((p) => p.period === q)?.value ?? null;
  const source = t("BDDK FinTürk; Carthago calculation", "BDDK FinTürk; Carthago hesabı");
  const cityLines = (s: Record<City, Pt[]>) => Object.fromEntries(CITIES.map((c) => [c.label[l], chartRows(s[c.code].map((p) => ({ ...p, period: periodMonth(p.period, "Q") })), "Q")]));

  return (
    <main>
      <div className={fs.front} style={{ minHeight: 0 }}>
        <EconomyFrame spec={REGIONS_SPEC} series={series} l={l} view={view} />
      </div>
      <div data-sector-report data-chapter className={rs.report} style={{ minHeight: 0 }}>
        <SectorContents
          front={[{ id: "front-headline", label: t("Summary", "Özet") }]}
          sections={[{ id: "map", label: t("Province map", "İl haritası") }, { id: "concentration", label: t("The three big cities", "Üç büyük şehir") }]}
          controls={<GlobalRangeSelector compact />}
        />

        <SectorSection id="map" title={t("Province map", "İl haritası")}
          description={top && bottom && over && t(
            `Loans exceed deposits in ${over.over_100} of ${over.provinces} provinces. The ratio runs from ${pct(top.value, 0)} in ${name(top)} to ${pct(bottom.value, 0)} in ${name(bottom)}. A loan counts where its branch is, and large company loans are often booked at head-office branches.`,
            `${over.provinces} ilin ${over.over_100} tanesinde krediler mevduattan büyük. Kredilerin mevduata oranı ${name(top)} için ${pct(top.value, 0)}, ${name(bottom)} için ${pct(bottom.value, 0)}. Kredi, kaydını yapan şubenin ilinde sayılır; büyük şirket kredileri çoğu zaman merkez şubelerde kaydedilir.`)}>
          {latest
            ? <RegionMap data={mapData} quarter={quarter} populationNote={populationNote} />
            : <p className="text-[14px] text-muted-foreground">{t("No quarter has been published for this date.", "Bu tarih için yayımlanmış çeyrek yok.")}</p>}
        </SectorSection>

        <SectorSection id="concentration" title={t("The three big cities", "Üç büyük şehir")}
          description={latest && t(
            `İstanbul, Ankara and İzmir together book ${pct(three(loans))} of loans and collect ${pct(three(deposits))} of deposits. Over the year Ankara's share of loans went from ${pct(yearBack(loans.ANK))} to ${pct(last(loans.ANK))}.`,
            `İstanbul, Ankara ve İzmir birlikte kredilerin ${pct(three(loans))}, mevduatın ${pct(three(deposits))} kadarını topluyor. Ankara'nın kredi payı bir yılda ${pct(yearBack(loans.ANK))} düzeyinden ${pct(last(loans.ANK))} düzeyine geldi.`)}>
          <SectorGrid>
            <TimeSeriesChart
              series={cityLines(loans)} xFormat="quarter" title={t("Share of cash loans", "Nakdi kredilerdeki pay")}
              description={t("Percent of all cash loans, by the province that books them.", "Tüm nakdi kredilerin yüzdesi, kaydedildiği ile göre.")}
              source={source} yFormat="pct" decimals={1} hero={CITIES[0].label[l]} height={300}
            />
            <TimeSeriesChart
              series={cityLines(deposits)} xFormat="quarter" title={t("Share of deposits", "Mevduattaki pay")}
              description={t("Percent of all deposits, by the province that collects them.", "Tüm mevduatın yüzdesi, toplandığı ile göre.")}
              source={source} yFormat="pct" decimals={1} hero={CITIES[0].label[l]} height={300}
            />
          </SectorGrid>
        </SectorSection>

        <div className={x.tables}>
          <FullTable summary={t("City shares by quarter, past three years", "Çeyreklere göre şehir payları, son üç yıl")}>
            <div className="overflow-x-auto">
              <table className={x.table}>
                <thead>
                  <tr><th scope="col">{t("Quarter", "Çeyrek")}</th>{[loans, deposits].flatMap((_, i) => CITIES.slice(0, 3).map((c) => <th key={`${i}${c.code}`} scope="col">{c.label[l]}, {i ? t("deposits", "mevduat") : t("loans", "kredi")}</th>))}</tr>
                </thead>
                <tbody>{quarters.map((q) => <tr key={q}><th scope="row" style={{ whiteSpace: "nowrap" }}>{quarterShort(q, l)}</th>{[loans, deposits].flatMap((s, i) => CITIES.slice(0, 3).map((c) => <td key={`${i}${c.code}`}>{pct(atQ(s[c.code], q))}</td>))}</tr>)}</tbody>
              </table>
            </div>
            <p>{t("Percent of the national total, branches abroad included in the total. Source: BDDK FinTürk.", "Ülke toplamının yüzdesi; toplama yurt dışı şubeler dahildir. Kaynak: BDDK FinTürk.")}</p>
          </FullTable>
        </div>

        <ReportDirectory
          title={t("Related", "İlgili")}
          links={[
            { href: "/credit", title: t("Credit", "Krediler"), description: t("Loan growth, mix and pricing for the whole sector", "Sektörün kredi büyümesi, bileşimi ve fiyatlaması") },
            { href: "/funding", title: t("Funding and liquidity", "Fonlama ve likidite"), description: t("Deposits, dollarisation and liquidity buffers", "Mevduat, dolarizasyon ve likidite tamponları") },
            { href: "/asset-quality", title: t("Asset quality", "Aktif kalitesi"), description: t("Problem loans, staging and provisions", "Takipteki krediler, aşamalar ve karşılıklar") },
          ]}
        />
        <SectorFooter />
      </div>
    </main>
  );
}
