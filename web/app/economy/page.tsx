/**
 * Economy — the macro backdrop the banks work in, on the front frame.
 *
 * Opens like a sector chapter (components/front/EconomyFrame): one computed
 * finding leading with its chart, a band of six measures, and each measure
 * placed in its own five-year range. The body then carries what no single
 * economy chapter owns and a bank reader needs most: the monetary stance, how
 * banks price lira, the lira itself, and the external buffers (reserves,
 * dollarisation, companies' FX exposure). Growth and jobs,
 * inflation, the balance of payments, foreign trade and the budget each have
 * their own page; their charts are not repeated here.
 *
 * Reserves: only the PUBLISHED gross drives a figure. The net line is our own
 * derivation, labelled as one, and nothing swap-adjusted prints (measured
 * 2026-08-07: a swap-adjusted line sat ~$5bn under the reported figure every
 * week; TCMB publishes no net-reserves series to reproduce it from).
 *
 * Out of scope (no data source here): CDS spreads, OIS pricing and sovereign
 * yield curves, and the GDP nowcast / FCI composite (proprietary).
 */
import type { Metadata } from "next";
import { localizeMetadata } from "@/i18n/metadata";
import { getText } from "@/i18n/server";
import { getEconomyData, monthlyAverage, scoreBaseline, BBVA_BASELINE } from "@/app/lib/economy";
import { getBudgetData } from "@/app/lib/budget";
import { corporateFxPosition, latestOf } from "@/app/lib/external-position";
import { readEconomyAsOf } from "@/app/lib/economy-asof";
import { asLocale } from "@/app/lib/findings";
import { MACRO, analyseMacro, fmtValue, macroHeadline, toMacroPts } from "@/app/lib/macro";
import { EconomyFrame, parseEconomy } from "@/app/components/front/EconomyFrame";
import { ECONOMY } from "@/app/components/front/economy-pages";
import { ReportDirectory, SectorContents, SectorFooter, SectorGrid, SectorSection } from "@/app/components/sector-report";
import { GlobalRangeSelector } from "@/app/components/range-context";
import TimeSeriesChart from "@/app/components/TimeSeriesChart";
import SectorTrend from "@/app/components/SectorTrend";
import { Table, TableBody, TableCell, TableCellNum, TableHead, TableHeader, TableRow } from "@/app/components/ui";
import { signed } from "@/app/lib/prose";
import fs from "@/app/components/front/front.module.css";
import rs from "@/app/components/sector-report.module.css";

export const dynamic = "force-dynamic";

const pageMetadata: Metadata = {
  title: "Turkish Economy — Macro Dashboard",
  description: "Türkiye's macro backdrop for the banking sector — inflation, the policy rate, the lira, growth, the current account and the budget, with how they reach bank pricing, from official data.",
  alternates: { canonical: "/economy" },
};

export async function generateMetadata(): Promise<Metadata> {
  return localizeMetadata(pageMetadata);
}


export default async function EconomyPage({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const asof = await readEconomyAsOf(searchParams);
  const tx = await getText();
  const l = asLocale(tx.locale);
  const t = (en: string, tr: string) => (l === "tr" ? tr : en);
  const [d, budget, corpFx, raw] = await Promise.all([
    getEconomyData(), getBudgetData(), corporateFxPosition(), searchParams,
  ]);
  const spec = ECONOMY.overview;
  const view = parseEconomy(raw, spec, asof);
  const series = {
    cpi: toMacroPts(d.cpiYoY, "M"),
    policy: toMacroPts(d.policyRate, "M"),
    usdtry: toMacroPts(monthlyAverage(d.usdtry), "M"),
    gdp: toMacroPts(d.gdpGrowth, "Q"),
    caGdp: toMacroPts(d.caPctGdp, "M"),
    budgetGdp: toMacroPts(budget.pctGdp["Budget balance"], "M"),
  };

  // Section reads: the frame's engine on series the sections draw.
  const realA = analyseMacro(MACRO.real, toMacroPts(d.realRate, "M"));
  const usdA = analyseMacro(MACRO.usdtry, series.usdtry);
  const reservesA = analyseMacro(MACRO.reserves, d.reserves.points.map((p) => ({ period: p.period, value: p.gross })));
  const corpNet = latestOf(corpFx, "net");
  const corpShort = latestOf(corpFx, "shortNet");
  const corpPosition = corpFx.filter((r) => r.bank_type_code === "net" || r.bank_type_code === "shortNet");
  const corpGross = corpFx.filter((r) => r.bank_type_code === "assets" || r.bank_type_code === "liabilities");
  const hhFx = d.householdFx.at(-1)?.value ?? null, hhGold = d.householdGold.at(-1)?.value ?? null;
  const spreadNow = d.loanDepositSpread.at(-1)?.value ?? null;
  const usd = (v: number | null) => fmtValue(v, "usdbn", 1, l);

  const scored = scoreBaseline(d);
  const scoredCount = scored.filter((r) => r.realized != null).length;

  const sections = [
    { id: "stance", label: t("Monetary stance", "Para politikası") },
    { id: "pricing", label: t("Bank pricing", "Banka fiyatlaması") },
    { id: "lira", label: t("The lira", "Türk lirası") },
    { id: "buffers", label: t("Reserves and dollarisation", "Rezervler ve dolarizasyon") },
    ...(corpPosition.length ? [{ id: "companies", label: t("Companies' FX", "Şirketlerin dövizi") }] : []),
    { id: "baseline", label: t("A forecast, scored", "Bir tahminin karnesi") },
  ];

  return (
    <main>
      <div className={fs.front} style={{ minHeight: 0 }}>
        <EconomyFrame spec={spec} series={series} l={l} view={view} />
      </div>
      <div data-sector-report data-chapter className={rs.report} style={{ minHeight: 0 }}>
        <SectorContents front={[{ id: "front-headline", label: t("Summary", "Özet") }, { id: "history", label: t("Against its history", "Kendi geçmişine göre") }]}
          sections={sections} controls={<GlobalRangeSelector compact />} />

        <SectorSection id="stance" title={t("Monetary stance", "Para politikası duruşu")}
          description={realA.empty ? t("The policy rate and the CBRT's funding cost against inflation and what markets expect of it.", "Politika faizi ve TCMB fonlama maliyeti; enflasyon ve beklentilerle birlikte.")
            : `${macroHeadline(realA, l).text}. ${t("The real rate is the CBRT's funding cost deflated by the inflation markets expect a year ahead.", "Reel faiz, TCMB fonlama maliyetinin piyasanın bir yıl sonrası için beklediği enflasyonla arındırılmış halidir.")}`}>
          <SectorGrid ratio="wide-left">
            <TimeSeriesChart
              series={{
                [t("Policy rate", "Politika faizi")]: d.policyRate,
                [t("CBRT funding cost", "TCMB fonlama maliyeti")]: d.fundingMonthly,
                [t("Inflation, y/y", "Enflasyon, yıllık")]: d.cpiYoY,
                [t("Expected in 12 months", "12 ay sonrası beklenti")]: d.exp12m,
              }}
              hero={t("CBRT funding cost", "TCMB fonlama maliyeti")}
              title={t("Policy rate, funding cost and inflation", "Politika faizi, fonlama maliyeti ve enflasyon")}
              description={t("Monthly averages of the daily rates; inflation is CPI on a year earlier; the expectation is the CBRT survey of market participants.", "Günlük faizlerin aylık ortalamaları; enflasyon yıllık TÜFE; beklenti TCMB piyasa katılımcıları anketinden.")}
              source={t("TCMB and TÜİK, via EVDS", "TCMB ve TÜİK, EVDS üzerinden")}
              yFormat="pct" decimals={1} height={320}
            />
            <TimeSeriesChart
              series={{ [t("Real funding rate", "Reel fonlama faizi")]: d.realRate }}
              title={t("The real policy rate", "Reel politika faizi")}
              description={t("Funding cost deflated by expected inflation, compounded.", "Fonlama maliyeti, beklenen enflasyonla bileşik olarak arındırılmış.")}
              source={t("TCMB, via EVDS", "TCMB, EVDS üzerinden")}
              yFormat="pct" decimals={1} height={320}
            />
          </SectorGrid>
        </SectorSection>

        <SectorSection id="pricing" title={t("How banks price lira", "Bankalar TL'yi nasıl fiyatlıyor")}
          description={spreadNow != null
            ? t(`Commercial loans are priced ${Math.abs(spreadNow).toFixed(1)} points ${spreadNow >= 0 ? "over" : "under"} lira deposits: the sector's gross margin before funding mix, fees and the cost of risk.`, `Ticari krediler TL mevduatın ${Math.abs(spreadNow).toFixed(1).replace(".", ",")} puan ${spreadNow >= 0 ? "üzerinden" : "altından"} fiyatlanıyor: fonlama yapısı, ücretler ve risk maliyeti öncesi brüt marj.`)
            : t("Deposit and loan pricing against the policy rate.", "Politika faizine göre mevduat ve kredi fiyatlaması.")}>
          <SectorGrid ratio="wide-left">
            <TimeSeriesChart
              series={{
                [t("Policy rate", "Politika faizi")]: d.policyRate,
                [t("Lira deposit rate", "TL mevduat faizi")]: d.depositRate,
                [t("Commercial loan rate", "Ticari kredi faizi")]: d.loanCommercial,
              }}
              hero={t("Lira deposit rate", "TL mevduat faizi")}
              title={t("From the policy rate to deposits and loans", "Politika faizinden mevduat ve krediye")}
              description={t("Weekly bank-rate statistics, as monthly averages so the three sit on one cadence.", "Haftalık banka faiz istatistikleri; üçü aynı sıklıkta olsun diye aylık ortalama.")}
              source={t("TCMB, via EVDS", "TCMB, EVDS üzerinden")}
              yFormat="pct" decimals={1} height={320}
            />
            <TimeSeriesChart
              series={{ [t("Commercial loan − deposit", "Ticari kredi − mevduat")]: d.loanDepositSpread }}
              title={t("Loan–deposit spread", "Kredi–mevduat makası")}
              description={t("Percentage points.", "Yüzde puan.")}
              source={t("TCMB, via EVDS", "TCMB, EVDS üzerinden")}
              yFormat="raw" decimals={1} height={320}
            />
          </SectorGrid>
          <SectorGrid>
            <TimeSeriesChart
              series={{
                [t("Commercial", "Ticari")]: d.loanCommercial,
                [t("Consumer", "İhtiyaç")]: d.loanConsumer,
                [t("Housing", "Konut")]: d.loanHousing,
              }}
              title={t("Loan rates by segment", "Kesimlere göre kredi faizleri")}
              description={t("Monthly averages of the weekly flow rates.", "Haftalık akım faizlerinin aylık ortalamaları.")}
              source={t("TCMB, via EVDS", "TCMB, EVDS üzerinden")}
              yFormat="pct" decimals={1} height={300}
            />
            <TimeSeriesChart
              series={{
                [t("Real funding rate", "Reel fonlama faizi")]: d.realRate,
                [t("Real deposit rate", "Reel mevduat faizi")]: d.realDepositRate,
              }}
              title={t("Real rates: the central bank and the saver", "Reel faizler: merkez bankası ve tasarruf sahibi")}
              description={t("Both deflated by the same 12-month-ahead expectation, so the two compare.", "İkisi de aynı 12 ay sonrası beklentiyle arındırılmış; karşılaştırılabilir.")}
              source={t("TCMB, via EVDS", "TCMB, EVDS üzerinden")}
              yFormat="pct" decimals={1} height={300}
            />
          </SectorGrid>
        </SectorSection>

        <SectorSection id="lira" title={t("The lira", "Türk lirası")}
          description={usdA.empty ? undefined : `${macroHeadline(usdA, l).text}. ${t("The real effective rate says whether that move outran inflation at home and abroad.", "Reel efektif kur, bu hareketin yurt içi ve yurt dışı enflasyonu aşıp aşmadığını gösterir.")}`}>
          <SectorGrid>
            <TimeSeriesChart
              series={{ "USD/TRY": d.usdtry, "EUR/TRY": d.eurtry }}
              hero="USD/TRY"
              title={t("Lira per dollar and euro", "Dolar ve euro kuru")}
              description={t("Daily CBRT buying rate.", "TCMB günlük döviz alış kuru.")}
              source={t("TCMB, via EVDS", "TCMB, EVDS üzerinden")}
              yFormat="fx" decimals={2} height={300}
            />
            <TimeSeriesChart
              series={{ [t("Real effective exchange rate", "Reel efektif döviz kuru")]: d.reer }}
              title={t("Real effective exchange rate", "Reel efektif döviz kuru")}
              description={t("CPI based. A higher reading is a stronger lira in real terms.", "TÜFE bazlı. Yüksek değer, reel olarak daha güçlü TL demektir.")}
              source={t("TCMB, via EVDS", "TCMB, EVDS üzerinden")}
              yFormat="rate" decimals={1} height={300}
            />
          </SectorGrid>
        </SectorSection>

        <SectorSection id="buffers" title={t("Reserves and dollarisation", "Rezervler ve dolarizasyon")}
          description={reservesA.empty ? undefined : `${macroHeadline(reservesA, l).text}${d.importCover != null ? t(`, ${d.importCover.toFixed(1)} months of the goods import bill.`, `; bu, ${d.importCover.toFixed(1).replace(".", ",")} aylık mal ithalatına denk.`) : "."} ${t("Households hold", "Hanehalkının elinde")} ${usd(hhFx)} ${t("in foreign-currency deposits and", "döviz mevduatı ve")} ${usd(hhGold)} ${t("in precious metals.", "kıymetli maden var.")}`}>
          <SectorGrid ratio="wide-left">
            <TimeSeriesChart
              series={{
                [t("Gross reserves (published)", "Brüt rezervler (yayımlanan)")]: d.reserves.points.map((p) => ({ period_date: p.period, value: p.gross })),
                [t("Net FX position (our derivation)", "Net döviz pozisyonu (bizim hesabımız)")]: d.reserves.points.map((p) => ({ period_date: p.period, value: p.net })),
              }}
              hero={t("Gross reserves (published)", "Brüt rezervler (yayımlanan)")}
              title={t("Central bank reserves", "Merkez bankası rezervleri")}
              description={t("USD bn, weekly. Gross as TCMB publishes it; the net line is FX assets less FX liabilities on the CBRT balance sheet, at the same day's dollar rate.", "Milyar ABD doları, haftalık. Brüt, TCMB'nin yayımladığı gibi; net çizgi TCMB bilançosundaki döviz varlıkları eksi döviz yükümlülükleri, aynı günün kuruyla.")}
              source={t("TCMB, via EVDS", "TCMB, EVDS üzerinden")}
              yFormat="raw" decimals={1} height={320}
            />
            <TimeSeriesChart
              series={{
                [t("FX deposits (USD + EUR)", "Döviz mevduatı (USD + EUR)")]: d.householdFx,
                [t("Precious metals", "Kıymetli madenler")]: d.householdGold,
              }}
              title={t("Households' FX and gold", "Hanehalkının dövizi ve altını")}
              description={t("USD bn, from the CBRT's household financial-assets table.", "Milyar ABD doları; TCMB hanehalkı finansal varlıklar tablosundan.")}
              source={t("TCMB, via EVDS", "TCMB, EVDS üzerinden")}
              yFormat="raw" decimals={1} height={320}
            />
          </SectorGrid>
          <p className="max-w-[80ch] text-[13px] text-faint">{t("No swap-adjusted reserve figure is shown. The “net reserves excluding swaps” quoted in the press is an analyst calculation, not a TCMB release, and the deduction it implies matches no published series. Our derived net is close to the reported net but not the same number, so it is labelled as ours.", "Swap hariç rezerv rakamı gösterilmiyor. Basında geçen “swap hariç net rezerv” bir TCMB yayını değil, analist hesabıdır ve ima ettiği düşüş hiçbir yayımlanmış seriyle örtüşmez. Bizim hesapladığımız net, açıklanan nete yakındır ama aynı sayı değildir; bu yüzden bizim hesabımız olarak etiketlenir.")}</p>
        </SectorSection>

        {corpPosition.length > 0 && (
          <SectorSection id="companies" title={t("Companies' currency exposure", "Şirketlerin döviz pozisyonu")}
            description={corpNet && corpShort
              ? t(`Non-financial companies owe far more foreign currency than they hold: a net position of ${usd(corpNet.value)}. What a sharp lira move tests first is the short-term position, ${usd(corpShort.value)}.`,
                `Finansal olmayan şirketlerin döviz borcu, döviz varlığını çok aşıyor: net pozisyon ${usd(corpNet.value)}. Sert bir kur hareketinin önce sınadığı, kısa vadeli pozisyondur: ${usd(corpShort.value)}.`)
              : undefined}>
            <SectorGrid>
              <SectorTrend
                data={corpPosition}
                seriesLabels={{ net: t("Net FX position", "Net döviz pozisyonu"), shortNet: t("Short-term net FX position", "Kısa vadeli net döviz pozisyonu") }}
                title={t("Companies' net FX position", "Şirketlerin net döviz pozisyonu")}
                source={t("TCMB, FX assets and liabilities of non-financial companies (EVDS) · monthly · USD bn", "TCMB, finansal kesim dışındaki firmaların döviz varlık ve yükümlülükleri (EVDS) · aylık · milyar ABD doları")}
                yFormat="raw" decimals={0} zeroLine hero="net" deltaPeriods={12} deltaLabel="12m" height={280}
              />
              <SectorTrend
                data={corpGross}
                seriesLabels={{ assets: t("FX assets", "Döviz varlıkları"), liabilities: t("FX liabilities", "Döviz yükümlülükleri") }}
                title={t("Companies' FX assets and liabilities", "Şirketlerin döviz varlık ve yükümlülükleri")}
                source={t("TCMB (EVDS) · monthly · USD bn", "TCMB (EVDS) · aylık · milyar ABD doları")}
                yFormat="raw" decimals={0} hero="liabilities" height={280}
              />
            </SectorGrid>
          </SectorSection>
        )}

        <SectorSection id="baseline" title={t("A published forecast, scored", "Yayımlanmış bir tahminin karnesi")}
          description={t(`${BBVA_BASELINE.source} (${BBVA_BASELINE.asOf}) against what the series have printed since. ${scoredCount} of ${scored.length} rows can be scored from data we hold on the same basis; the rest say why not.`,
            `${BBVA_BASELINE.source} (${BBVA_BASELINE.asOf}), sonrasında açıklanan verilerle karşılaştırılıyor. ${scored.length} satırın ${scoredCount} tanesi aynı bazda tuttuğumuz verilerle puanlanabiliyor; diğerleri nedenini söylüyor.`)}>
          <div className="overflow-x-auto">
            <Table wrapperClassName="rounded-[10px] border border-border bg-card">
              <TableHeader>
                <TableRow className="bg-muted/50">
                  <TableHead />
                  {BBVA_BASELINE.years.map((y) => <TableHead key={y} className="text-right">{y}</TableHead>)}
                  <TableHead className="text-right">{t(`${BBVA_BASELINE.forecastYear} actual`, `${BBVA_BASELINE.forecastYear} gerçekleşen`)}</TableHead>
                  <TableHead className="text-right">{t("vs forecast", "tahmine göre")}</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {scored.map((r) => (
                  <TableRow key={r.label}>
                    <TableCell className="py-2">{tx(r.label)}</TableCell>
                    {r.values.map((v, i) => (
                      <TableCellNum key={i} tone={i === r.values.length - 1 ? "neutral" : "muted"} className={`py-2 ${i === r.values.length - 1 ? "font-semibold" : ""}`}>{tx(v)}</TableCellNum>
                    ))}
                    <TableCellNum tone="neutral" className="py-2 font-semibold">
                      {tx(r.realized ?? "—")}
                      {r.n != null && <span className="ml-1 font-normal text-faint">({r.n})</span>}
                    </TableCellNum>
                    <TableCellNum tone="muted" className="py-2">
                      {r.gap != null ? signed(r.gap) : <span className="text-faint">{tx(r.note)}</span>}
                    </TableCellNum>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
          <p className="max-w-[80ch] text-[13px] text-faint">{t(`“Actual” is the mean of the ${BBVA_BASELINE.forecastYear} observations we hold; the figure in brackets is how many. End-of-period rows are scored only once December prints. The two budget rows are not scored: the forecast is central government, and the scorecard reads the general budget. A third party's published scenario, carried for context: not our forecast.`,
            `“Gerçekleşen”, elimizdeki ${BBVA_BASELINE.forecastYear} gözlemlerinin ortalamasıdır; parantez içindeki sayı kaç gözlem olduğunu gösterir. Dönem sonu satırları Aralık verisi açıklanınca puanlanır. İki bütçe satırı puanlanmaz: tahmin merkezi yönetime ait, karne ise genel bütçeyi okuyor. Üçüncü bir tarafın yayımlanmış senaryosudur, bağlam için verilir: bizim tahminimiz değildir.`)}</p>
        </SectorSection>

        <ReportDirectory
          title={t("The economy, chapter by chapter", "Bölüm bölüm ekonomi")}
          links={[
            { href: "/economy/economic-growth", title: t("Growth and jobs", "Büyüme ve istihdam"), description: t("GDP, what drove it, industry and the labour market", "GSYH, büyümenin kaynakları, sanayi ve işgücü piyasası") },
            { href: "/economy/inflation", title: t("Inflation", "Enflasyon"), description: t("Headline, core and producer prices, and expectations", "Manşet, çekirdek ve üretici fiyatları, beklentiler") },
            { href: "/economy/balance-of-payments", title: t("Balance of payments", "Ödemeler dengesi"), description: t("The current account and how it is financed", "Cari denge ve finansmanı") },
            { href: "/economy/foreign-trade", title: t("Foreign trade", "Dış ticaret"), description: t("Exports, imports and the energy bill", "İhracat, ithalat ve enerji faturası") },
            { href: "/economy/budget", title: t("Budget", "Bütçe"), description: t("The deficit, taxes and spending", "Açık, vergiler ve harcamalar") },
            { href: "/rates", title: t("Rates", "Faizler"), description: t("Deposit and loan rates in full", "Mevduat ve kredi faizleri, tüm ayrıntısıyla") },
          ]}
        />
        <SectorFooter />
      </div>
    </main>
  );
}
