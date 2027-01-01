/**
 * Foreign trade — TÜİK's customs trade statistics, on the front frame.
 *
 * Opens with the economy frame (components/front/EconomyFrame): the 12-month
 * trade balance, exports, imports and export cover. The body reads the gap
 * and what it is without energy, how fast each side is growing, what kind of
 * goods cross the border (BEC groups), and the energy bill with the oil price
 * and the terms of trade. The current account, which adds services, income
 * and the financing, is on /economy/balance-of-payments.
 *
 * Data + derivations: app/lib/foreign-trade.ts (12-month sums, cover,
 * unit-value terms of trade).
 */
import type { Metadata } from "next";
import { localizeMetadata } from "@/i18n/metadata";
import { getText } from "@/i18n/server";
import { getForeignTradeData } from "@/app/lib/foreign-trade";
import { readEconomyAsOf } from "@/app/lib/economy-asof";
import { asLocale, monthLong } from "@/app/lib/findings";
import { fmtValue, toMacroPts } from "@/app/lib/macro";
import { EconomyFrame, parseEconomy } from "@/app/components/front/EconomyFrame";
import { ECONOMY } from "@/app/components/front/economy-pages";
import { INK_LINE } from "@/app/components/front/economy-body";
import { ReportDirectory, SectorContents, SectorFooter, SectorGrid, SectorSection } from "@/app/components/sector-report";
import { GlobalRangeSelector } from "@/app/components/range-context";
import TimeSeriesChart from "@/app/components/TimeSeriesChart";
import BopFlowChart from "@/app/components/BopFlowChart";
import { ChartCard } from "@/app/components/ui/chart-card";
import fs from "@/app/components/front/front.module.css";
import rs from "@/app/components/sector-report.module.css";

export const dynamic = "force-dynamic";

const pageMetadata: Metadata = {
  title: "Turkey Foreign Trade — Exports & Imports",
  description: "Türkiye's trade balance, exports and imports, goods by type, the energy bill and the terms of trade, from TÜİK.",
  alternates: { canonical: "/economy/foreign-trade" },
};

export async function generateMetadata(): Promise<Metadata> {
  return localizeMetadata(pageMetadata);
}

const MON_TR: Record<string, string> = { Jan: "Oca", Feb: "Şub", Mar: "Mar", Apr: "Nis", May: "May", Jun: "Haz", Jul: "Tem", Aug: "Ağu", Sep: "Eyl", Oct: "Eki", Nov: "Kas", Dec: "Ara" };

/** 12 months back on a monthly series: the change of the latest value on it, as a percent. */
function yearChange(rows: { period_date: string; value: number }[]): number | null {
  const now = rows.at(-1), then = rows.at(-13);
  return now && then && then.value ? (now.value / then.value - 1) * 100 : null;
}

export default async function ForeignTradePage({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const asof = await readEconomyAsOf(searchParams);
  const tx = await getText();
  const l = asLocale(tx.locale);
  const t = (en: string, tr: string) => (l === "tr" ? tr : en);
  const [d, raw] = await Promise.all([getForeignTradeData(), searchParams]);
  const spec = ECONOMY.trade;
  const view = parseEconomy(raw, spec, asof);
  const exp12 = d.levels.Exports ?? [], imp12 = d.levels.Imports ?? [];
  const series = {
    tradeBal: toMacroPts(d.s1["Trade balance"], "M"),
    exports: toMacroPts(exp12, "M"),
    imports: toMacroPts(imp12, "M"),
    coverage: toMacroPts(d.coverage["Coverage ratio"], "M"),
  };
  const usd = (v: number | null | undefined) => fmtValue(v, "usdbn", 1, l);
  const pct = (v: number | null | undefined) => fmtValue(v, "pct", 1, l);
  const exEnergyNow = d.s1["ex energy"]?.at(-1)?.value ?? null;
  const expG = yearChange(exp12), impG = yearChange(imp12);
  const month = exp12.at(-1)?.period_date.slice(0, 7) ?? null;
  const imps = ["Intermediate goods", "Investment goods", "Consumption goods"].map((k) => d.becImp[k]?.at(-1)?.value ?? null);
  const impTotal = imps.every((v) => v != null) ? imps.reduce<number>((a, v) => a + (v as number), 0) : null;
  const interShare = impTotal && imps[0] != null ? (imps[0] / impTotal) * 100 : null;
  const energyLast = [...d.energy].reverse().find((r) => typeof r.deficit === "number" && typeof r.brent === "number");
  const energyMonth = (() => {
    const m = /^([A-Z][a-z]{2}) (\d{2})$/.exec(String(energyLast?.x ?? ""));
    const i = m ? Object.keys(MON_TR).indexOf(m[1]) : -1;
    return m && i >= 0 ? monthLong(`20${m[2]}-${String(i + 1).padStart(2, "0")}`, l) : null;
  })();
  const energyNow = typeof energyLast?.deficit === "number" ? energyLast.deficit : null;
  const brentNow = typeof energyLast?.brent === "number" ? energyLast.brent : null;
  const energyRows = l === "tr" ? d.energy.map((r) => ({ ...r, x: String(r.x).replace(/^([A-Z][a-z]{2})/, (k) => MON_TR[k] ?? k) })) : d.energy;

  const sections = [
    { id: "balance", label: t("The balance", "Denge") },
    { id: "flows", label: t("Exports and imports", "İhracat ve ithalat") },
    { id: "goods", label: t("By type of good", "Mal türüne göre") },
    { id: "energy", label: t("Energy and prices", "Enerji ve fiyatlar") },
  ];
  const src = t("TÜİK foreign-trade statistics, via TCMB EVDS", "TÜİK dış ticaret istatistikleri, TCMB EVDS üzerinden");
  // The totals are read off TÜİK's bulletin itself; the goods groups come via EVDS.
  const srcTotals = t("TÜİK, Foreign Trade Statistics bulletin", "TÜİK, Dış Ticaret İstatistikleri bülteni");
  const srcBalance = t("TÜİK, Foreign Trade Statistics bulletin; energy: TCMB EVDS", "TÜİK, Dış Ticaret İstatistikleri bülteni; enerji: TCMB EVDS");
  const usd12 = (en: string, tr: string) => t(`USD bn, sum of the last 12 months${en}`, `Milyar ABD doları, son 12 ayın toplamı${tr}`);

  return (
    <main>
      <div className={fs.front} style={{ minHeight: 0 }}>
        <EconomyFrame spec={spec} series={series} l={l} view={view} />
      </div>
      <div data-sector-report data-chapter className={rs.report} style={{ minHeight: 0 }}>
        <SectorContents front={[{ id: "front-headline", label: t("Summary", "Özet") }]} sections={sections} controls={<GlobalRangeSelector compact />} />

        <SectorSection id="balance" title={t("The trade balance, with and without energy", "Enerjiyle ve enerjisiz dış ticaret dengesi")}
          description={exEnergyNow != null ? t(`Without the energy bill the 12-month balance is ${usd(exEnergyNow)}.`, `Enerji faturası hariç 12 aylık denge ${usd(exEnergyNow)}.`) : undefined}>
          <SectorGrid>
            <TimeSeriesChart
              series={{
                [t("Trade balance", "Dış ticaret dengesi")]: d.s1["Trade balance"] ?? [],
                [t("Without energy", "Enerji hariç")]: d.s1["ex energy"] ?? [],
              }}
              hero={t("Trade balance", "Dış ticaret dengesi")}
              title={t("Trade balance, last 12 months", "Dış ticaret dengesi, son 12 ay")}
              description={usd12(". Customs basis.", ". Gümrük verisi.")}
              source={srcBalance} yFormat="raw" decimals={1} height={300}
            />
            <TimeSeriesChart
              series={{ [t("Exports as a share of imports", "İhracatın ithalatı karşılama oranı")]: d.coverage["Coverage ratio"] ?? [] }}
              title={t("How much of the import bill exports pay for", "İhracat ithalatın ne kadarını karşılıyor")}
              description={t("Percent, 12 months of exports over 12 months of imports.", "Yüzde, 12 aylık ihracatın 12 aylık ithalata oranı.")}
              source={srcTotals} yFormat="pct" decimals={1} height={300}
            />
          </SectorGrid>
        </SectorSection>

        <SectorSection id="flows" title={t("Exports and imports", "İhracat ve ithalat")}
          description={expG != null && impG != null && month
            ? t(`In the 12 months to ${monthLong(month, l)} exports were ${pct(Math.abs(expG))} ${expG < 0 ? "lower" : "higher"} than in the 12 months before, and imports ${pct(Math.abs(impG))} ${impG < 0 ? "lower" : "higher"}.`,
              `${monthLong(month, l)} itibarıyla son 12 ayda ihracat bir önceki 12 aya göre ${pct(Math.abs(expG))} ${expG < 0 ? "azaldı" : "arttı"}, ithalat ${pct(Math.abs(impG))} ${impG < 0 ? "azaldı" : "arttı"}.`)
            : undefined}>
          <SectorGrid>
            <TimeSeriesChart
              series={{ [t("Exports", "İhracat")]: exp12, [t("Imports", "İthalat")]: imp12 }}
              title={t("Exports and imports, last 12 months", "İhracat ve ithalat, son 12 ay")}
              description={usd12(".", ".")}
              source={srcTotals} yFormat="raw" decimals={0} height={300}
            />
            <TimeSeriesChart
              series={{
                [t("Exports", "İhracat")]: d.growth["Exports (y/y)"] ?? [],
                [t("Imports", "İthalat")]: d.growth["Imports (y/y)"] ?? [],
              }}
              title={t("Monthly trade, change on a year earlier", "Aylık ticaret, yıllık değişim")}
              description={t("Each month against the same month a year earlier, in dollars. Calendar and holiday timing move single months.", "Her ay, bir yıl önceki aynı aya göre, dolar cinsinden. Takvim ve bayram etkisi tek tek ayları oynatır.")}
              source={srcTotals} yFormat="pct" decimals={0} height={300}
            />
          </SectorGrid>
        </SectorSection>

        <SectorSection id="goods" title={t("What crosses the border", "Sınırdan ne geçiyor")}
          description={interShare != null
            ? t(`Intermediate goods, the inputs factories use, are ${pct(interShare)} of imports over the last 12 months.`,
              `Ara mallar, yani fabrikaların kullandığı girdiler, son 12 aylık ithalatın ${pct(interShare)} kadarı.`)
            : t("Goods by Broad Economic Category.", "Geniş Ekonomik Gruplara göre mallar.")}>
          <SectorGrid>
            <TimeSeriesChart
              series={{
                [t("Intermediate goods", "Ara malları")]: d.becImp["Intermediate goods"] ?? [],
                [t("Consumption goods", "Tüketim malları")]: d.becImp["Consumption goods"] ?? [],
                [t("Investment goods", "Yatırım malları")]: d.becImp["Investment goods"] ?? [],
              }}
              title={t("Imports by type of good", "Mal türüne göre ithalat")}
              description={usd12(". Broad Economic Categories.", ". Geniş Ekonomik Gruplar.")}
              source={src} yFormat="raw" decimals={0} height={300}
            />
            <TimeSeriesChart
              series={{
                [t("Intermediate goods", "Ara malları")]: d.becExp["Intermediate goods"] ?? [],
                [t("Consumption goods", "Tüketim malları")]: d.becExp["Consumption goods"] ?? [],
                [t("Investment goods", "Yatırım malları")]: d.becExp["Investment goods"] ?? [],
              }}
              title={t("Exports by type of good", "Mal türüne göre ihracat")}
              description={usd12(". Broad Economic Categories.", ". Geniş Ekonomik Gruplar.")}
              source={src} yFormat="raw" decimals={0} height={300}
            />
          </SectorGrid>
        </SectorSection>

        <SectorSection id="energy" title={t("The energy bill and the terms of trade", "Enerji faturası ve dış ticaret hadleri")}
          description={energyNow != null && brentNow != null && energyMonth
            ? t(`In the 12 months to ${energyMonth} the energy balance was ${usd(energyNow)}; Brent averaged $${brentNow.toFixed(1)} a barrel that month. The terms of trade compare export prices with import prices.`,
              `${energyMonth} itibarıyla son 12 aylık enerji dengesi ${usd(energyNow)}; Brent o ay varil başına ortalama ${brentNow.toFixed(1).replace(".", ",")} dolar. Dış ticaret hadleri ihracat fiyatlarını ithalat fiyatlarıyla karşılaştırır.`)
            : undefined}>
          <SectorGrid>
            <ChartCard title={t("Energy balance and the oil price", "Enerji dengesi ve petrol fiyatı")}
              description={t("Bars: energy balance, USD bn, sum of the last 12 months. Line: Brent, dollars a barrel, right axis.", "Çubuklar: enerji dengesi, milyar ABD doları, son 12 ayın toplamı. Çizgi: Brent, varil başına dolar, sağ eksen.")}
              source={t("TCMB balance of payments and EVDS", "TCMB ödemeler dengesi ve EVDS")}>
              <BopFlowChart appearance="sector" respectRange data={energyRows} decimals={1} height={300}
                bars={[{ key: "deficit", label: t("Energy balance, 12 months", "Enerji dengesi, 12 ay") }]}
                line={{ key: "brent", label: t("Brent, right axis", "Brent, sağ eksen"), color: INK_LINE, rightAxis: true }} />
            </ChartCard>
            <TimeSeriesChart
              series={{ [t("Terms of trade", "Dış ticaret hadleri")]: d.terms["Terms of trade"] ?? [] }}
              title={t("Terms of trade", "Dış ticaret hadleri")}
              description={t("Export unit-value index over import unit-value index, times 100. Above 100, a unit of exports buys more imports than in the base year.", "İhracat birim değer endeksinin ithalat birim değer endeksine oranı, 100 ile çarpılmış. 100'ün üstünde, bir birim ihracat baz yıldakinden fazla ithalat alır.")}
              source={t("TÜİK, Foreign Trade Indices", "TÜİK, Dış Ticaret Endeksleri")} yFormat="raw" decimals={1} height={300}
            />
          </SectorGrid>
        </SectorSection>

        <ReportDirectory
          title={t("Related", "İlgili")}
          links={[
            { href: "/economy/balance-of-payments", title: t("Balance of payments", "Ödemeler dengesi"), description: t("The current account and how it is financed", "Cari denge ve finansmanı") },
            { href: "/economy", title: t("Economy", "Ekonomi"), description: t("The whole backdrop on one page", "Tüm makro görünüm tek sayfada") },
            { href: "/credit", title: t("Credit", "Krediler"), description: t("Loan growth, mix and FX share", "Kredi büyümesi, dağılımı ve döviz payı") },
          ]}
        />
        <SectorFooter />
      </div>
    </main>
  );
}
