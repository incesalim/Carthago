/**
 * Budget — the central-government budget, on the front frame.
 *
 * Opens with the economy frame (components/front/EconomyFrame): the budget and
 * primary balances as shares of GDP, the share of taxes spent on interest, and
 * real tax revenue. The body reads the balance in lira, then revenue and
 * spending each against inflation (every line here is nominal lira, so the
 * deflator is the first thing to take out), then the two published measures
 * of the deficit side by side: the central-government budget this page is
 * built on and the Treasury's cash general budget, which the overview's
 * forecast scorecard reads.
 *
 * Data + derivations: app/lib/budget.ts (central government, merkezi yönetim
 * bütçesi) and app/lib/economy.ts (general budget TP.KB.GEN*, CPI).
 */
import type { Metadata } from "next";
import { localizeMetadata } from "@/i18n/metadata";
import { getText } from "@/i18n/server";
import { getBudgetData } from "@/app/lib/budget";
import { getEconomyData } from "@/app/lib/economy";
import { readEconomyAsOf } from "@/app/lib/economy-asof";
import { asLocale, monthLong } from "@/app/lib/findings";
import { MACRO, analyseMacro, fmtValue, macroHeadline, toMacroPts } from "@/app/lib/macro";
import { EconomyFrame, parseEconomy } from "@/app/components/front/EconomyFrame";
import { ECONOMY } from "@/app/components/front/economy-pages";
import { MacroBars } from "@/app/components/front/MacroBars";
import { FigureTable, FullTable, num } from "@/app/components/front/economy-body";
import { ReportDirectory, SectorContents, SectorFooter, SectorGrid, SectorPanel, SectorSection } from "@/app/components/sector-report";
import { GlobalRangeSelector } from "@/app/components/range-context";
import TimeSeriesChart from "@/app/components/TimeSeriesChart";
import fs from "@/app/components/front/front.module.css";
import rs from "@/app/components/sector-report.module.css";

export const dynamic = "force-dynamic";

const pageMetadata: Metadata = {
  title: "Turkey Budget — Central Government Balance",
  description: "Türkiye's central-government budget: the deficit and primary balance against GDP, tax revenue and spending in real terms, and interest costs.",
  alternates: { canonical: "/economy/budget" },
};

export async function generateMetadata(): Promise<Metadata> {
  return localizeMetadata(pageMetadata);
}

/** Budget line labels in Turkish; English is the data layer's own label. */
const LINE_TR: Record<string, string> = {
  "Petroleum/gas SCT": "Akaryakıt ve doğalgaz ÖTV'si",
  "Stamp duty": "Damga vergisi",
  "Fees": "Harçlar",
  "Corporate tax": "Kurumlar vergisi",
  "Domestic VAT": "Dahilde alınan KDV",
  "SCT (ÖTV)": "ÖTV",
  "Income tax": "Gelir vergisi",
  "Capital transfers": "Sermaye transferleri",
  "Lending": "Borç verme",
  "Soc. security premium": "SGK devlet primi",
  "Goods & services": "Mal ve hizmet alımları",
  "Capital expenditure": "Sermaye giderleri",
  "Personnel": "Personel giderleri",
  "Current transfers": "Cari transferler",
};

export default async function BudgetPage({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const asof = await readEconomyAsOf(searchParams);
  const tx = await getText();
  const l = asLocale(tx.locale);
  const t = (en: string, tr: string) => (l === "tr" ? tr : en);
  const [d, e, raw] = await Promise.all([getBudgetData(), getEconomyData(), searchParams]);
  const spec = ECONOMY.budget;
  const view = parseEconomy(raw, spec, asof);
  const series = {
    budgetGdp: toMacroPts(d.pctGdp["Budget balance"], "M"),
    primaryGdp: toMacroPts(d.pctGdp["Primary balance"], "M"),
    interestShare: toMacroPts(d.interestShare, "M"),
    taxReal: toMacroPts(d.real["Tax revenues (real y/y)"], "M"),
  };
  const pct = (v: number | null | undefined) => fmtValue(v, "pct", 1, l);
  const bn = (v: number | null | undefined) => (v == null ? "—" : `${v < 0 ? "−" : ""}₺${num(Math.abs(v), 0, l)} ${t("bn", "milyar")}`);
  const line = (k: string) => (l === "tr" ? LINE_TR[k] ?? tx(k) : k);
  const taxA = analyseMacro(MACRO.taxReal, series.taxReal);
  const month = d.latestPeriod || null;
  const cpiNow = month ? e.cpiYoY.find((p) => p.period_date.slice(0, 7) === month)?.value ?? null : null;
  const change = (r: Record<string, number | string | null | undefined>) =>
    typeof r.now === "number" && typeof r.prev === "number" && r.prev !== 0 ? (r.now / r.prev - 1) * 100 : null;
  const lineRows = (rows: typeof d.s2) => rows.map((r) => ({
    label: line(String(r.x)), value: change(r),
    sub: typeof r.now === "number" ? bn(r.now) : undefined,
  }));
  const primRealNow = d.real["Primary expenditure (real y/y)"]?.at(-1)?.value ?? null;
  const intRealNow = d.real["Interest expenditure (real y/y)"]?.at(-1)?.value ?? null;
  const genNow = e.budgetPctGdp.at(-1)?.value ?? null, cenNow = d.balancePctGdpNow;
  const monthTxt = month ? monthLong(month, l) : "";
  const cpiNote = cpiNow != null ? t(` Consumer prices rose ${pct(cpiNow)} over the same year: a line growing more slowly shrank in real terms.`, ` Aynı yılda tüketici fiyatları ${pct(cpiNow)} arttı: bundan yavaş artan kalem reel olarak küçüldü.`) : "";

  const sections = [
    { id: "balance", label: t("The balance", "Denge") },
    { id: "revenue", label: t("Revenue", "Gelirler") },
    { id: "spending", label: t("Spending", "Harcamalar") },
    { id: "bases", label: t("Two measures", "İki ölçü") },
  ];
  const src = t("Ministry of Treasury and Finance, via TCMB EVDS", "Hazine ve Maliye Bakanlığı, TCMB EVDS üzerinden");
  const srcReal = t("Ministry of Treasury and Finance, via TCMB EVDS; inflation: TÜİK; Carthago calculation", "Hazine ve Maliye Bakanlığı, TCMB EVDS üzerinden; enflasyon: TÜİK; Carthago hesabı");
  const srcGdp = t("Ministry of Treasury and Finance and TÜİK, via TCMB EVDS; Carthago calculation", "Hazine ve Maliye Bakanlığı ve TÜİK, TCMB EVDS üzerinden; Carthago hesabı");

  return (
    <main>
      <div className={fs.front} style={{ minHeight: 0 }}>
        <EconomyFrame spec={spec} series={series} l={l} view={view} />
      </div>
      <div data-sector-report data-chapter className={rs.report} style={{ minHeight: 0 }}>
        <SectorContents front={[{ id: "front-headline", label: t("Summary", "Özet") }]} sections={sections} controls={<GlobalRangeSelector compact />} />

        <SectorSection id="balance" title={t("The balance in lira", "Lira cinsinden denge")}
          description={d.balance12m != null && d.primary12m != null ? t(`Over the last 12 months the budget balance is ${bn(d.balance12m)}; before interest it is ${bn(d.primary12m)}. Lira figures grow with prices, so the share of GDP above is the one that compares across years.`, `Son 12 ayda bütçe dengesi ${bn(d.balance12m)}; faiz öncesi ${bn(d.primary12m)}. TL rakamlar fiyatlarla büyür; yıllar arasında karşılaştırılabilen, yukarıdaki GSYH oranıdır.`) : undefined}>
          <SectorGrid>
            <TimeSeriesChart
              series={{
                [t("Budget balance", "Bütçe dengesi")]: d.s1["Budget balance"] ?? [],
                [t("Primary balance", "Faiz dışı denge")]: d.s1["Primary balance"] ?? [],
              }}
              hero={t("Budget balance", "Bütçe dengesi")}
              title={t("Budget and primary balance, last 12 months (₺ bn)", "Bütçe ve faiz dışı denge, son 12 ay (milyar ₺)")}
              description={t("Sum of the last 12 months, current lira.", "Son 12 ayın toplamı, cari TL.")}
              source={src} yFormat="raw" decimals={0} height={300}
            />
            <TimeSeriesChart
              series={{ [t("Budget balance", "Bütçe dengesi")]: d.s5["Budget balance"] ?? [] }}
              title={t("Budget balance, month by month (₺ bn)", "Aylık bütçe dengesi (milyar ₺)")}
              description={t("Single months swing with the tax calendar and one-off payments; the 12-month sum beside it smooths them.", "Tek tek aylar vergi takvimi ve tek seferlik ödemelerle dalgalanır; yandaki 12 aylık toplam bunu düzeltir.")}
              source={src} yFormat="raw" decimals={0} height={300}
            />
          </SectorGrid>
        </SectorSection>

        <SectorSection id="revenue" title={t("Revenue against inflation", "Enflasyona göre gelirler")}
          description={taxA.empty ? undefined : `${macroHeadline(taxA, l).text}.${cpiNote}`}>
          <SectorGrid ratio="wide-left">
            <TimeSeriesChart
              series={{
                [t("Real", "Reel")]: d.taxNominalVsReal["Real (CPI-deflated)"] ?? [],
                [t("Nominal", "Nominal")]: d.taxNominalVsReal["Nominal"] ?? [],
              }}
              hero={t("Real", "Reel")}
              title={t("Tax revenue, change on a year earlier", "Vergi gelirleri, yıllık değişim")}
              description={t("The same series twice: in lira, and after consumer inflation. The gap between the lines is the price level.", "Aynı seri iki kez: TL cinsinden ve tüketici enflasyonundan arındırılmış. Çizgiler arasındaki fark fiyat düzeyidir.")}
              source={srcReal} yFormat="pct" decimals={1} height={320}
            />
            <SectorPanel title={t(`Taxes by type, ${monthTxt}`, `Türlerine göre vergiler, ${monthTxt}`)} description={t("Change on the same month a year earlier, in lira; this month's take beneath", "Bir yıl önceki aynı aya göre değişim, TL; altında bu ayki tahsilat")}>
              <MacroBars l={l} unit="pct" dp={1}
                head={[t("Tax", "Vergi"), t("Change", "Değişim")]}
                rows={lineRows(d.s3)} />
            </SectorPanel>
          </SectorGrid>
        </SectorSection>

        <SectorSection id="spending" title={t("Spending against inflation", "Enflasyona göre harcamalar")}
          description={primRealNow != null && intRealNow != null
            ? t(`After inflation, non-interest spending is ${pct(Math.abs(primRealNow))} ${primRealNow < 0 ? "lower" : "higher"} than a year earlier and interest spending ${pct(Math.abs(intRealNow))} ${intRealNow < 0 ? "lower" : "higher"}.`,
              `Enflasyondan arındırıldığında faiz dışı harcamalar bir yıl öncesine göre ${pct(Math.abs(primRealNow))} ${primRealNow < 0 ? "azaldı" : "arttı"}, faiz harcamaları ${pct(Math.abs(intRealNow))} ${intRealNow < 0 ? "azaldı" : "arttı"}.`)
            : undefined}>
          <SectorGrid ratio="wide-left">
            <TimeSeriesChart
              series={{
                [t("Non-interest spending", "Faiz dışı harcamalar")]: d.real["Primary expenditure (real y/y)"] ?? [],
                [t("Interest", "Faiz")]: d.real["Interest expenditure (real y/y)"] ?? [],
                [t("Tax revenue", "Vergi gelirleri")]: d.real["Tax revenues (real y/y)"] ?? [],
              }}
              hero={t("Non-interest spending", "Faiz dışı harcamalar")}
              title={t("Spending and revenue after inflation, change on a year earlier", "Enflasyondan arındırılmış harcama ve gelir, yıllık değişim")}
              description={t("Each month against the same month a year earlier, deflated by consumer prices.", "Her ay, bir yıl önceki aynı aya göre, tüketici fiyatlarıyla arındırılmış.")}
              source={srcReal} yFormat="pct" decimals={1} height={320}
            />
            <SectorPanel title={t(`Spending by type, ${monthTxt}`, `Türlerine göre harcamalar, ${monthTxt}`)} description={t("Change on the same month a year earlier, in lira; this month's spending beneath", "Bir yıl önceki aynı aya göre değişim, TL; altında bu ayki harcama")}>
              <MacroBars l={l} unit="pct" dp={1}
                head={[t("Item", "Kalem"), t("Change", "Değişim")]}
                rows={lineRows(d.s2)} />
            </SectorPanel>
          </SectorGrid>
        </SectorSection>

        <SectorSection id="bases" title={t("Two measures of the deficit", "Açığın iki ölçüsü")}
          description={t(`The central-government budget, which this page reads, and the Treasury's general budget on a cash basis, which is narrower.${genNow != null && cenNow != null ? ` Over the last 12 months they put the balance at ${pct(cenNow)} and ${pct(genNow)} of GDP.` : ""} The forecast scored on the economy overview quotes the first; check which one a figure uses before comparing.`,
            `Bu sayfanın okuduğu merkezi yönetim bütçesi ve Hazine'nin nakit bazlı, daha dar kapsamlı genel bütçesi.${genNow != null && cenNow != null ? ` Son 12 ayda dengeyi GSYH'ye oranla sırasıyla ${pct(cenNow)} ve ${pct(genNow)} olarak gösteriyorlar.` : ""} Ekonomi özetinde karnesi tutulan tahmin ilkini kullanır; karşılaştırmadan önce bir rakamın hangisine dayandığına bakın.`)}>
          <SectorGrid>
            <TimeSeriesChart
              series={{
                [t("Central government", "Merkezi yönetim")]: d.pctGdp["Budget balance"] ?? [],
                [t("General budget, cash", "Genel bütçe, nakit")]: e.budgetPctGdp,
              }}
              hero={t("Central government", "Merkezi yönetim")}
              title={t("Budget balance, share of GDP", "Bütçe dengesi, GSYH'ye oranı")}
              description={t("12-month balance over GDP of the last four quarters.", "12 aylık denge, son dört çeyrek GSYH'ye oranla.")}
              source={srcGdp} yFormat="pct" decimals={1} height={300}
            />
            <TimeSeriesChart
              series={{
                [t("Central government", "Merkezi yönetim")]: d.pctGdp["Primary balance"] ?? [],
                [t("General budget, cash", "Genel bütçe, nakit")]: e.primaryPctGdp,
              }}
              hero={t("Central government", "Merkezi yönetim")}
              title={t("Primary balance, share of GDP", "Faiz dışı denge, GSYH'ye oranı")}
              description={t("The balance before interest, 12 months over GDP of the last four quarters.", "Faiz öncesi denge, 12 aylık toplamın son dört çeyrek GSYH'ye oranı.")}
              source={srcGdp} yFormat="pct" decimals={1} height={300}
            />
          </SectorGrid>
          <FullTable summary={t(`The budget in one table${monthTxt ? `, ${monthTxt}` : ""}`, `Tek tabloda bütçe${monthTxt ? `, ${monthTxt}` : ""}`)}>
            <FigureTable l={l} dp={0} corner={t("₺ million", "Milyon ₺")}
              cols={[t("Month", "Ay"), t("12 months", "12 ay"), t("Month, a year earlier", "Ay, bir yıl önce"), t("12 months, a year earlier", "12 ay, bir yıl önce")]}
              rows={d.table.map((r) => ({ label: tx(r.label), values: r.cells, indent: r.indent, key: r.label === "Budget balance" || r.label === "Primary balance" }))} />
          </FullTable>
        </SectorSection>

        <ReportDirectory
          title={t("Related", "İlgili")}
          links={[
            { href: "/economy", title: t("Economy", "Ekonomi"), description: t("The whole backdrop on one page", "Tüm makro görünüm tek sayfada") },
            { href: "/economy/inflation", title: t("Inflation", "Enflasyon"), description: t("The deflator under every lira figure here", "Buradaki her TL rakamının arkasındaki fiyat düzeyi") },
            { href: "/funding", title: t("Funding", "Fonlama"), description: t("Banks' holdings of government debt and their funding", "Bankaların devlet borçlanma senetleri ve fonlaması") },
          ]}
        />
        <SectorFooter />
      </div>
    </main>
  );
}
