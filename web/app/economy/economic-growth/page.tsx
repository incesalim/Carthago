/**
 * Growth and jobs — TÜİK national accounts and the labour force survey, on the
 * front frame.
 *
 * Opens with the economy frame (components/front/EconomyFrame): GDP growth,
 * industrial production, unemployment and employment, one leading with its
 * computed finding. The body answers, in order: what drove growth (the
 * expenditure contributions), how monthly activity and the size of the
 * economy moved, which demand components and which sectors grew, and what
 * happened to jobs. Every sentence is computed from the series drawn under it.
 *
 * Data + derivations: app/lib/growth.ts (chain-volume indices → y/y and
 * contributions) and app/lib/economy.ts (industrial production, labour).
 */
import type { Metadata } from "next";
import { localizeMetadata } from "@/i18n/metadata";
import { getText } from "@/i18n/server";
import { getGrowthData } from "@/app/lib/growth";
import { getEconomyData } from "@/app/lib/economy";
import { readEconomyAsOf } from "@/app/lib/economy-asof";
import { asLocale } from "@/app/lib/findings";
import { MACRO, analyseMacro, fmtChange, fmtValue, macroHeadline, toMacroPts } from "@/app/lib/macro";
import { EconomyFrame, parseEconomy } from "@/app/components/front/EconomyFrame";
import { ECONOMY } from "@/app/components/front/economy-pages";
import { MacroBars } from "@/app/components/front/MacroBars";
import { CONTEXT_FILL, FigureTable, FullTable, INK_LINE, barSeries, qLabel } from "@/app/components/front/economy-body";
import { ReportDirectory, SectorContents, SectorFooter, SectorGrid, SectorPanel, SectorSection } from "@/app/components/sector-report";
import { GlobalRangeSelector } from "@/app/components/range-context";
import TimeSeriesChart from "@/app/components/TimeSeriesChart";
import BopFlowChart, { type BarSeries } from "@/app/components/BopFlowChart";
import { ChartCard } from "@/app/components/ui/chart-card";
import fs from "@/app/components/front/front.module.css";
import rs from "@/app/components/sector-report.module.css";

export const dynamic = "force-dynamic";

const pageMetadata: Metadata = {
  title: "Turkey Economic Growth — GDP and Jobs",
  description: "Türkiye GDP growth, its demand drivers and sectors, industrial production and the labour market, from TÜİK.",
  alternates: { canonical: "/economy/economic-growth" },
};

export async function generateMetadata(): Promise<Metadata> {
  return localizeMetadata(pageMetadata);
}

/** The expenditure contributions, in the order national accounts list them. */
const COMPONENTS = [
  { key: "consumption", en: "Household consumption", tr: "Hanehalkı tüketimi" },
  { key: "government", en: "Government consumption", tr: "Kamu tüketimi" },
  { key: "investment", en: "Fixed investment", tr: "Sabit yatırım" },
  { key: "inventories", en: "Inventories and errors", tr: "Stok değişimi ve hata" },
  { key: "exports", en: "Exports", tr: "İhracat" },
  { key: "imports", en: "Imports", tr: "İthalat" },
] as const;

export default async function GrowthPage({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const asof = await readEconomyAsOf(searchParams);
  const tx = await getText();
  const l = asLocale(tx.locale);
  const t = (en: string, tr: string) => (l === "tr" ? tr : en);
  const [g, e, raw] = await Promise.all([getGrowthData(), getEconomyData(), searchParams]);
  const spec = ECONOMY.growth;
  const view = parseEconomy(raw, spec, asof);
  const series = {
    gdp: toMacroPts(e.gdpGrowth, "Q"),
    ip: toMacroPts(e.ipGrowth, "M"),
    unemp: toMacroPts(e.unemployment, "M"),
    employed: toMacroPts(e.employedMn, "M"),
  };
  const pct = (v: number | null | undefined, dp = 1) => fmtValue(v, "pct", dp, l);
  const pts = (v: number | null | undefined) => fmtChange(v, "pct", 1, l);
  const comp = (k: (typeof COMPONENTS)[number]) => t(k.en, k.tr);

  // What drove the latest quarter: the largest addition and the largest subtraction.
  const lastC = g.s2.at(-1);
  const qTxt = (q: string) => (l === "tr" ? qLabel(q, l) : /^\d{4}-Q[1-4]$/.test(q) ? `Q${q.slice(-1)} ${q.slice(0, 4)}` : q);
  const quarter = lastC ? qTxt(String(lastC.x)) : qTxt(g.asOfLabel);
  const contrib = COMPONENTS.map((c) => ({ c, v: typeof lastC?.[c.key] === "number" ? (lastC[c.key] as number) : null }));
  const known = contrib.filter((r): r is { c: (typeof COMPONENTS)[number]; v: number } => r.v != null);
  const top = known.reduce<(typeof known)[number] | null>((a, r) => (a == null || r.v > a.v ? r : a), null);
  const drag = known.reduce<(typeof known)[number] | null>((a, r) => (a == null || r.v < a.v ? r : a), null);
  const ipA = analyseMacro(MACRO.ip, series.ip);
  const unempA = analyseMacro(MACRO.unemp, series.unemp);

  // Sectors: the latest quarter's growth across the production table.
  const prodCol = g.prodTable.quarters.length - 1;
  const prodRows = g.prodTable.rows.filter((r) => r.label !== "GDP" && r.label !== "Taxes less subsidies" && !r.label.startsWith("Gross value added"));
  const mainSectors = prodRows.filter((r) => !r.indent).map((r) => ({ label: tx(r.label), v: r.values[prodCol] ?? null }));
  const ranked = mainSectors.filter((r): r is { label: string; v: number } => r.v != null).sort((a, b) => b.v - a.v);
  const consNow = g.expYoY["Household consumption"]?.at(-1)?.value ?? null;
  const invNow = g.expYoY["Fixed investment"]?.at(-1)?.value ?? null;
  const partNow = e.participation.at(-1)?.value ?? null, partYear = e.participation.at(-13)?.value ?? null;

  const sections = [
    { id: "gdp", label: t("What drove growth", "Büyümenin kaynakları") },
    { id: "activity", label: t("Monthly activity", "Aylık faaliyet") },
    { id: "drivers", label: t("Demand", "Talep") },
    { id: "sectors", label: t("Sectors", "Sektörler") },
    { id: "jobs", label: t("Jobs", "İstihdam") },
  ];
  const tuikSrc = t("TÜİK national accounts, via TCMB EVDS", "TÜİK ulusal hesaplar, TCMB EVDS üzerinden");

  return (
    <main>
      <div className={fs.front} style={{ minHeight: 0 }}>
        <EconomyFrame spec={spec} series={series} l={l} view={view} />
      </div>
      <div data-sector-report data-chapter className={rs.report} style={{ minHeight: 0 }}>
        <SectorContents front={[{ id: "front-headline", label: t("Summary", "Özet") }]} sections={sections} controls={<GlobalRangeSelector compact />} />

        <SectorSection id="gdp" title={t("What drove growth", "Büyümeyi ne sürükledi")}
          description={top && top.v > 0 ? `${t(`${comp(top.c)} added ${pts(top.v).replace("+", "")} in ${quarter}`, `${quarter} döneminde ${comp(top.c).toLocaleLowerCase("tr")} büyümeye ${pts(top.v).replace("+", "")} ekledi`)}${drag && drag.v < 0 ? t(`; ${comp(drag.c).toLowerCase()} took off ${pts(Math.abs(drag.v)).replace("+", "")}.`, `; ${comp(drag.c).toLocaleLowerCase("tr")} ${pts(Math.abs(drag.v)).replace("+", "")} düşürdü.`) : "."}` : undefined}>
          <SectorGrid ratio="wide-left">
            <ChartCard title={t("Contributions to growth (points)", "Büyümeye katkılar (puan)")}
              description={t("Each component's change on a year earlier as a share of GDP a year earlier; the line is GDP growth. Imports count against growth. Inventories are what is left over.", "Her bileşenin bir yıl önceye göre değişiminin bir yıl önceki GSYH'ye oranı; çizgi GSYH büyümesi. İthalat büyümeden düşülür. Stok değişimi kalan farktır.")}
              source={t("TÜİK national accounts, via TCMB EVDS; Carthago calculation", "TÜİK ulusal hesaplar, TCMB EVDS üzerinden; Carthago hesabı")}>
              <BopFlowChart appearance="sector" respectRange data={l === "tr" ? g.s2.map((r) => ({ ...r, x: qLabel(String(r.x), l) })) : g.s2} unit=" pp" decimals={1} height={320}
                bars={COMPONENTS.map((c) => ({ key: c.key, label: comp(c), ...(c.key === "inventories" ? { fill: CONTEXT_FILL } : {}) })) satisfies BarSeries[]}
                line={{ key: "gdp", label: t("GDP growth", "GSYH büyümesi"), color: INK_LINE }} />
            </ChartCard>
            <SectorPanel title={t(`The latest quarter, ${quarter}`, `Son çeyrek, ${quarter}`)} description={t("Points of GDP growth", "GSYH büyümesine katkı, puan")}>
              <MacroBars l={l} unit="pct" dp={1} signedValues
                head={[t("Component", "Bileşen"), t("Points", "Puan")]}
                rows={contrib.map((r) => ({ label: comp(r.c), value: r.v }))} />
            </SectorPanel>
          </SectorGrid>
        </SectorSection>

        <SectorSection id="activity" title={t("Monthly activity and the size of the economy", "Aylık faaliyet ve ekonominin büyüklüğü")}
          description={ipA.empty ? undefined : `${macroHeadline(ipA, l).text}. ${t("Industry reports monthly, so it moves before the quarterly accounts do.", "Sanayi aylık açıklanır; çeyreklik hesaplardan önce hareket eder.")}`}>
          <SectorGrid>
            <TimeSeriesChart
              series={{ [t("Industrial production", "Sanayi üretimi")]: e.ipGrowth }}
              title={t("Industrial production, change on a year earlier", "Sanayi üretimi, yıllık değişim")}
              description={t("Seasonally and calendar adjusted index, 2021 = 100.", "Mevsim ve takvim etkisinden arındırılmış endeks, 2021 = 100.")}
              source={t("TÜİK, via TCMB EVDS", "TÜİK, TCMB EVDS üzerinden")}
              yFormat="pct" decimals={1} height={300}
            />
            <TimeSeriesChart
              series={{ [t("Nominal GDP, last four quarters", "Nominal GSYH, son dört çeyrek")]: e.nominalGdp4q }}
              title={t("Nominal GDP, last four quarters (₺ trillion)", "Nominal GSYH, son dört çeyrek (trilyon ₺)")}
              description={t("Current prices. The denominator under every share-of-GDP figure on this site.", "Cari fiyatlarla. Sitedeki her GSYH oranının paydası.")}
              source={tuikSrc}
              yFormat="raw" xFormat="quarter" decimals={1} height={300}
            />
          </SectorGrid>
        </SectorSection>

        <SectorSection id="drivers" title={t("Demand", "Talep")}
          description={consNow != null && invNow != null
            ? t(`On a year earlier, household consumption ${consNow < 0 ? "shrank" : "grew"} ${pct(Math.abs(consNow))} in ${qTxt(g.asOfLabel)} and fixed investment ${invNow < 0 ? "shrank" : "grew"} ${pct(Math.abs(invNow))}. Consumption carries retail credit; investment is what long commercial loans fund.`,
              `${qTxt(g.asOfLabel)} döneminde hanehalkı tüketimi bir yıl öncesine göre ${pct(Math.abs(consNow))} ${consNow < 0 ? "azaldı" : "arttı"}, sabit yatırım ${pct(Math.abs(invNow))} ${invNow < 0 ? "azaldı" : "arttı"}. Tüketim bireysel krediyi, yatırım uzun vadeli ticari krediyi taşır.`)
            : undefined}>
          <SectorGrid>
            <TimeSeriesChart
              series={{
                [t("Household consumption", "Hanehalkı tüketimi")]: g.expYoY["Household consumption"] ?? [],
                [t("Fixed investment", "Sabit yatırım")]: g.expYoY["Fixed investment"] ?? [],
                [t("Government consumption", "Kamu tüketimi")]: g.expYoY["Government consumption"] ?? [],
              }}
              title={t("Domestic demand, change on a year earlier", "İç talep, yıllık değişim")}
              description={t("Chain-linked volume.", "Zincirlenmiş hacim.")}
              source={tuikSrc} yFormat="pct" xFormat="quarter" decimals={1} height={300}
            />
            <TimeSeriesChart
              series={{
                [t("Exports", "İhracat")]: g.expYoY["Exports"] ?? [],
                [t("Imports", "İthalat")]: g.expYoY["Imports"] ?? [],
              }}
              title={t("Exports and imports, change on a year earlier", "İhracat ve ithalat, yıllık değişim")}
              description={t("Goods and services, chain-linked volume.", "Mal ve hizmet, zincirlenmiş hacim.")}
              source={tuikSrc} yFormat="pct" xFormat="quarter" decimals={1} height={300}
            />
          </SectorGrid>
          {g.hasTuik && (
            <SectorGrid>
              <TimeSeriesChart
                series={{
                  [t("Durable goods", "Dayanıklı mallar")]: barSeries(g.s5cons, "durable"),
                  [t("Semi-durable goods", "Yarı dayanıklı mallar")]: barSeries(g.s5cons, "semidur"),
                  [t("Non-durable goods", "Dayanıksız mallar")]: barSeries(g.s5cons, "nondur"),
                  [t("Services", "Hizmetler")]: barSeries(g.s5cons, "services"),
                }}
                title={t("Household consumption by durability", "Dayanıklılığa göre hanehalkı tüketimi")}
                description={t("Change on a year earlier. Durables swing most with credit conditions.", "Yıllık değişim. Kredi koşullarıyla en çok dayanıklı mallar dalgalanır.")}
                source={t("TÜİK national accounts detail", "TÜİK ulusal hesaplar ayrıntısı")} yFormat="pct" xFormat="quarter" decimals={1} height={300}
              />
              <TimeSeriesChart
                series={{
                  [t("Construction", "İnşaat")]: barSeries(g.s4inv, "construction"),
                  [t("Machinery and equipment", "Makine ve teçhizat")]: barSeries(g.s4inv, "machinery"),
                  [t("Other assets", "Diğer varlıklar")]: barSeries(g.s4inv, "other"),
                }}
                title={t("Fixed investment by type", "Türüne göre sabit yatırım")}
                description={t("Change on a year earlier.", "Yıllık değişim.")}
                source={t("TÜİK national accounts detail", "TÜİK ulusal hesaplar ayrıntısı")} yFormat="pct" xFormat="quarter" decimals={1} height={300}
              />
            </SectorGrid>
          )}
          <FullTable summary={t("Quarter by quarter: the expenditure side", "Çeyrek çeyrek: harcama yöntemi")}>
            <FigureTable l={l} corner={t("Change on a year earlier, %", "Yıllık değişim, %")} cols={g.expTable.quarters.map((q) => qLabel(q, l))}
              rows={g.expTable.rows.map((r) => ({ label: tx(r.label), values: r.values, indent: r.indent, key: r.label === "GDP" }))} />
          </FullTable>
        </SectorSection>

        <SectorSection id="sectors" title={t("Growth by sector", "Sektörlere göre büyüme")}
          description={ranked.length >= 2
            ? t(`${ranked[0].label} was strongest in ${qTxt(g.asOfLabel)}, at ${pct(ranked[0].v)}; ${ranked.at(-1)!.label.toLowerCase()} was weakest, at ${pct(ranked.at(-1)!.v)}. Value added, chain-linked volume.`,
              `${qTxt(g.asOfLabel)} döneminde en güçlü sektör ${ranked[0].label.toLocaleLowerCase("tr")} (${pct(ranked[0].v)}); en zayıfı ${ranked.at(-1)!.label.toLocaleLowerCase("tr")} (${pct(ranked.at(-1)!.v)}). Katma değer, zincirlenmiş hacim.`)
            : undefined}>
          <SectorGrid ratio="wide-left">
            <TimeSeriesChart
              series={{
                [t("Industry", "Sanayi")]: g.prodYoY["Industry"] ?? [],
                [t("Services", "Hizmetler")]: g.prodYoY["Services"] ?? [],
                [t("Construction", "İnşaat")]: g.prodYoY["Construction"] ?? [],
                [t("Agriculture", "Tarım")]: g.prodYoY["Agriculture"] ?? [],
              }}
              title={t("Value added by sector, change on a year earlier", "Sektörlere göre katma değer, yıllık değişim")}
              description={t("Unadjusted chain-volume index.", "Arındırılmamış zincirlenmiş hacim endeksi.")}
              source={tuikSrc} yFormat="pct" xFormat="quarter" decimals={1} height={320}
            />
            <SectorPanel title={t(`Every sector, ${qTxt(g.asOfLabel)}`, `Tüm sektörler, ${qTxt(g.asOfLabel)}`)} description={t("Change on a year earlier", "Yıllık değişim")}>
              <MacroBars l={l} unit="pct" dp={1}
                head={[t("Sector", "Sektör"), t("Growth", "Büyüme")]}
                rows={prodRows.map((r) => ({ label: tx(r.label), value: r.values[prodCol] ?? null }))} />
            </SectorPanel>
          </SectorGrid>
          <FullTable summary={t("Quarter by quarter: the production side", "Çeyrek çeyrek: üretim yöntemi")}>
            <FigureTable l={l} corner={t("Change on a year earlier, %", "Yıllık değişim, %")} cols={g.prodTable.quarters.map((q) => qLabel(q, l))}
              rows={g.prodTable.rows.map((r) => ({ label: tx(r.label), values: r.values, indent: r.indent, key: r.label === "GDP" }))} />
            <p>{t("TÜİK headlines a few sub-sectors on the calendar-adjusted series, which EVDS does not publish, so those rows can differ from its bulletin by up to about 1.5 points. The GDP total matches.", "TÜİK bazı alt sektörleri takvim etkisinden arındırılmış seriyle açıklar; bu seri EVDS'de yok, bu yüzden o satırlar bültenden 1,5 puana kadar farklı olabilir. GSYH toplamı birebir tutar.")}</p>
          </FullTable>
        </SectorSection>

        <SectorSection id="jobs" title={t("Jobs", "İstihdam")}
          description={unempA.empty ? undefined : `${macroHeadline(unempA, l).text}.${partNow != null ? ` ${t(`${pct(partNow)} of working-age people are in the labour force${partYear != null ? `, ${pts(partNow - partYear)} on a year earlier` : ""}: a falling rate can hide weakness that unemployment alone misses.`, `Çalışma çağındaki nüfusun ${pct(partNow)} kadarı işgücünde${partYear != null ? ` (bir yıl öncesine göre ${pts(partNow - partYear)})` : ""}: düşen katılım, işsizlik oranının tek başına göstermediği zayıflığı gizleyebilir.`)}` : ""}`}>
          <SectorGrid>
            <TimeSeriesChart
              series={{
                [t("Unemployment rate", "İşsizlik oranı")]: e.unemployment,
                [t("Participation rate", "İşgücüne katılım oranı")]: e.participation,
              }}
              hero={t("Unemployment rate", "İşsizlik oranı")}
              title={t("Unemployment and participation", "İşsizlik ve işgücüne katılım")}
              description={t("Percent, seasonally adjusted. Participation is the labour force as a share of people aged 15 and over.", "Yüzde, mevsimsellikten arındırılmış. Katılım, işgücünün 15 yaş ve üzeri nüfusa oranı.")}
              source={t("TÜİK labour force survey, via TCMB EVDS", "TÜİK işgücü anketi, TCMB EVDS üzerinden")}
              yFormat="pct" decimals={1} height={300}
            />
            <TimeSeriesChart
              series={{ [t("People in work", "İstihdam edilenler")]: e.employedMn }}
              title={t("People in work (millions)", "İstihdam edilenler (milyon kişi)")}
              description={t("Aged 15 and over, seasonally adjusted.", "15 yaş ve üzeri, mevsimsellikten arındırılmış.")}
              source={t("TÜİK labour force survey, via TCMB EVDS", "TÜİK işgücü anketi, TCMB EVDS üzerinden")}
              yFormat="raw" decimals={1} height={300}
            />
          </SectorGrid>
        </SectorSection>

        <ReportDirectory
          title={t("Related", "İlgili")}
          links={[
            { href: "/economy", title: t("Economy", "Ekonomi"), description: t("The whole backdrop on one page", "Tüm makro görünüm tek sayfada") },
            { href: "/credit", title: t("Credit", "Krediler"), description: t("Loan growth, mix and FX share", "Kredi büyümesi, dağılımı ve döviz payı") },
            { href: "/asset-quality", title: t("Asset quality", "Aktif kalitesi"), description: t("Non-performing loans and provisions", "Takipteki krediler ve karşılıklar") },
          ]}
        />
        <SectorFooter />
      </div>
    </main>
  );
}
