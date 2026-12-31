/**
 * Inflation — consumer and producer prices from TÜİK, on the front frame.
 *
 * Opens with the economy frame (components/front/EconomyFrame): headline,
 * core, producer prices and the market's expectation, one of them leading
 * with its computed finding. The body follows the questions a bank reader
 * asks: where the rate is and what underlies it, how fast prices are rising
 * month by month and how broad the rise is, which groups made it and which
 * producer sectors moved, and what markets expect against what they expected a
 * year ago.
 *
 * Data + derivations: app/lib/inflation.ts (index levels → y/y, m/m, core,
 * diffusion) and app/lib/cpi-contributions.ts (TÜİK's own group contributions).
 */
import type { Metadata } from "next";
import { localizeMetadata } from "@/i18n/metadata";
import { getText } from "@/i18n/server";
import { getInflationData, type CoreRow, type Table1Row } from "@/app/lib/inflation";
import { getEconomyData } from "@/app/lib/economy";
import { readEconomyAsOf } from "@/app/lib/economy-asof";
import { asLocale, monthLong } from "@/app/lib/findings";
import type { GroupPart } from "@/app/lib/cpi-contributions";
import { MACRO, analyseMacro, fmtChange, fmtValue, macroHeadline, toMacroPts } from "@/app/lib/macro";
import { EconomyFrame, parseEconomy } from "@/app/components/front/EconomyFrame";
import { ECONOMY } from "@/app/components/front/economy-pages";
import { MacroBars } from "@/app/components/front/MacroBars";
import { ReportDirectory, SectorContents, SectorFooter, SectorGrid, SectorPanel, SectorSection } from "@/app/components/sector-report";
import { GlobalRangeSelector } from "@/app/components/range-context";
import TimeSeriesChart from "@/app/components/TimeSeriesChart";
import fs from "@/app/components/front/front.module.css";
import rs from "@/app/components/sector-report.module.css";
import x from "../economy-body.module.css";

export const dynamic = "force-dynamic";

const pageMetadata: Metadata = {
  title: "Turkey Inflation — CPI & PPI",
  description: "Türkiye inflation — CPI, core inflation, producer prices (Yİ-ÜFE) and inflation expectations, from TÜİK and the CBRT.",
  alternates: { canonical: "/economy/inflation" },
};

export async function generateMetadata(): Promise<Metadata> {
  return localizeMetadata(pageMetadata);
}

/** Move a monthly series forward by n months: a forecast made at t, placed at the month it forecast. */
function shiftForward(rows: { period_date: string; value: number }[], n: number) {
  return rows.map((r) => {
    const y = Number(r.period_date.slice(0, 4)), m = Number(r.period_date.slice(5, 7)) - 1 + n;
    return { period_date: `${y + Math.floor(m / 12)}-${String((m % 12) + 1).padStart(2, "0")}-01`, value: r.value };
  });
}

export default async function InflationPage({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const asof = await readEconomyAsOf(searchParams);
  const tx = await getText();
  const l = asLocale(tx.locale);
  const t = (en: string, tr: string) => (l === "tr" ? tr : en);
  const [d, e, raw] = await Promise.all([getInflationData(), getEconomyData(), searchParams]);
  const spec = ECONOMY.inflation;
  const view = parseEconomy(raw, spec, asof);
  const cpiRows = d.s1["CPI (y/y)"] ?? [], coreRows = d.s1["Core C (y/y)"] ?? [], ppiRows = d.s1["PPI / Yİ-ÜFE (y/y)"] ?? [];
  const series = {
    cpi: toMacroPts(cpiRows, "M"), core: toMacroPts(coreRows, "M"), ppi: toMacroPts(ppiRows, "M"), exp12m: toMacroPts(d.exp12m, "M"),
  };
  const pct = (v: number | null, dp = 1) => fmtValue(v, "pct", dp, l);
  const coreA = analyseMacro(MACRO.core, series.core);
  const expA = analyseMacro(MACRO.exp12m, series.exp12m);
  const gap = d.coreYoY != null && d.cpiYoY != null ? d.coreYoY - d.cpiYoY : null;
  const above = d.diffusionNow != null ? Math.round((d.diffusionNow / 100) * d.diffusionOf) : null;
  const mmNow = d.table1[0]?.cpiMM ?? null;
  const lastMonth = cpiRows.at(-1)?.period_date.slice(0, 7) ?? null;
  const monthTxt = lastMonth ? monthLong(lastMonth, l) : d.asOfLabel;
  const ppiMonthTxt = d.ppiPeriod ? monthLong(d.ppiPeriod, l) : monthTxt;
  const migMonthTxt = d.migPeriod ? monthLong(d.migPeriod, l) : monthTxt;
  const hhNow = e.hhExp12m.at(-1)?.value ?? null, mktNow = e.exp12m.at(-1)?.value ?? null;
  const expectedThen = shiftForward(e.exp12m, 12).filter((r) => cpiRows.some((c) => c.period_date === r.period_date));

  // The parts of the rate, named without case endings: the labels are data.
  const parts = d.contributions;
  const partsMonth = parts ? monthLong(parts.period, l) : "";
  const pts = (v: number, dp = 1) => fmtValue(v, "num", dp, l);
  const top = parts?.annual.slice(0, 3) ?? [];
  const topShare = parts && parts.annualTotal > 0 ? (100 * top.reduce((s, r) => s + r.value, 0)) / parts.annualTotal : null;
  const topList = top.map((r) => `${tx(r.label).toLocaleLowerCase(l)} ${pts(r.value)}`).join(", ");
  const partRows = (rows: GroupPart[]) => rows.map((r) => ({
    label: tx(r.label), value: r.value, sub: r.prev != null ? `${t("prior", "önceki")} ${fmtChange(r.prev, "num", 2, l)}` : undefined,
  }));

  const sections = [
    { id: "headline", label: t("Headline and core", "Manşet ve çekirdek") },
    { id: "monthly", label: t("Month by month", "Aylık") },
    { id: "groups", label: t("By group", "Gruplara göre") },
    { id: "producer", label: t("Producer prices", "Üretici fiyatları") },
    { id: "expectations", label: t("Expectations", "Beklentiler") },
  ];

  return (
    <main>
      <div className={fs.front} style={{ minHeight: 0 }}>
        <EconomyFrame spec={spec} series={series} l={l} view={view} />
      </div>
      <div data-sector-report data-chapter className={rs.report} style={{ minHeight: 0 }}>
        <SectorContents front={[{ id: "front-headline", label: t("Summary", "Özet") }]} sections={sections} controls={<GlobalRangeSelector compact />} />

        <SectorSection id="headline" title={t("Headline, core and producer prices", "Manşet, çekirdek ve üretici fiyatları")}
          description={coreA.empty ? undefined : `${macroHeadline(coreA, l).text}.${gap != null ? ` ${t(`The core rate is ${Math.abs(gap).toFixed(1)} points ${gap <= 0 ? "below" : "above"} the headline.`, `Çekirdek oran manşetin ${Math.abs(gap).toFixed(1).replace(".", ",")} puan ${gap <= 0 ? "altında" : "üstünde"}.`)}` : ""} ${t("Core C leaves out energy, food, alcohol, tobacco and gold: the closest read on the underlying trend.", "Çekirdek C endeksi enerji, gıda, alkol, tütün ve altını dışarıda bırakır: eğilime en yakın gösterge.")}`}>
          <SectorGrid ratio="wide-left">
            <TimeSeriesChart
              series={{
                [t("Consumer prices", "Tüketici fiyatları")]: cpiRows,
                [t("Core (C index)", "Çekirdek (C endeksi)")]: coreRows,
                [t("Producer prices", "Üretici fiyatları")]: ppiRows,
              }}
              hero={t("Consumer prices", "Tüketici fiyatları")}
              title={t("Annual inflation", "Yıllık enflasyon")}
              description={t("Change on the same month a year earlier.", "Bir yıl önceki aynı aya göre değişim.")}
              source="TÜİK"
              yFormat="pct" decimals={1} height={320}
            />
            <SectorPanel title={t("The core indices", "Çekirdek endeksler")} description={t(`${monthTxt}, percent change`, `${monthTxt}, yüzde değişim`)}>
              <table className={x.table}>
                <thead><tr><th scope="col" /><th scope="col">{t("Month", "Aylık")}</th><th scope="col">{t("Since Dec", "Aralık'tan beri")}</th><th scope="col">{t("Year", "Yıllık")}</th><th scope="col">{t("12m avg", "12 ay ort.")}</th></tr></thead>
                <tbody>{d.core.map((r: CoreRow) => <tr key={r.label} data-key={r.label.startsWith("C ") ? "true" : undefined}>
                  <th scope="row">{tx(r.label)}</th><td>{pct(r.mm, 2)}</td><td>{pct(r.cum)}</td><td>{pct(r.yy)}</td><td>{pct(r.avg12)}</td>
                </tr>)}</tbody>
              </table>
            </SectorPanel>
          </SectorGrid>
        </SectorSection>

        <SectorSection id="monthly" title={t("Month by month", "Aylık seyir")}
          description={mmNow != null && above != null
            ? t(`Prices ${mmNow < 0 ? "fell" : "rose"} ${pct(Math.abs(mmNow), 2)} in ${monthTxt}. ${above} of the ${d.diffusionOf} consumer-price groups rose faster than the index as a whole: breadth counts groups, so it says how widespread a move is, not how large.`,
              `Fiyatlar ${monthTxt} ayında ${pct(Math.abs(mmNow), 2)} ${mmNow < 0 ? "düştü" : "arttı"}. ${d.diffusionOf} tüketici fiyat grubunun ${above} tanesi genel endeksten hızlı arttı: yaygınlık grup sayar; hareketin büyüklüğünü değil, ne kadar geniş olduğunu söyler.`)
            : undefined}>
          <SectorGrid>
            <TimeSeriesChart
              series={{ [t("Consumer prices, month on month", "Tüketici fiyatları, aylık")]: d.cpiMoM }}
              title={t("Monthly inflation", "Aylık enflasyon")}
              description={t("Change on the previous month. January carries the yearly repricing of administered prices and wages.", "Bir önceki aya göre değişim. Ocak ayı, yönetilen fiyatların ve ücretlerin yıllık güncellemesini taşır.")}
              source="TÜİK"
              yFormat="pct" decimals={2} height={300}
            />
            <TimeSeriesChart
              series={{ [t("Groups rising faster than the index", "Endeksten hızlı artan gruplar")]: d.diffusion }}
              title={t("How broad the rise is", "Artışın yaygınlığı")}
              description={t(`Share of the ${d.diffusionOf} main groups whose monthly change beats the index. A month shows only when every group reports.`, `Aylık değişimi endeksi geçen ana grupların ${d.diffusionOf} grup içindeki payı. Yalnızca tüm grupların açıklandığı aylar gösterilir.`)}
              source={t("TÜİK; Carthago calculation", "TÜİK; Carthago hesabı")}
              yFormat="pct" decimals={0} height={300}
            />
          </SectorGrid>
        </SectorSection>

        <SectorSection id="groups" title={t("Consumer prices by group", "Gruplara göre tüketici fiyatları")}
          description={parts && topShare != null
            ? t(`The three groups that added most to the ${pts(parts.annualTotal)} points of annual inflation in ${partsMonth}: ${topList}. Together they made ${pct(topShare, 0)} of it.`,
              `${partsMonth} itibarıyla ${pts(parts.annualTotal)} puanlık yıllık enflasyona en çok katkı yapan üç grup: ${topList} puan. Üçünün toplam içindeki payı ${pct(topShare, 0)}.`)
            : t(`Monthly change by main group of the basket, ${monthTxt}, with the month before beneath each figure.`, `Sepetin ana gruplarına göre aylık değişim, ${monthTxt}; her rakamın altında bir önceki ay.`)}>
          {parts && <SectorGrid>
            <SectorPanel title={t("What made annual inflation", "Yıllık enflasyonu oluşturan gruplar")}
              description={t(`Points of the annual rate, ${partsMonth}. The groups add up to ${pct(parts.annualTotal)}.`, `Yıllık orana katkı, puan, ${partsMonth}. Grupların toplamı ${pct(parts.annualTotal)}.`)}>
              <MacroBars l={l} unit="num" dp={2} signedValues head={[t("Group", "Grup"), t("Points", "Puan")]} rows={partRows(parts.annual)}
                note={t("Source: TÜİK. A contribution counts both the price change and how much households spend on the group.", "Kaynak: TÜİK. Katkı, hem fiyat değişimini hem de hanelerin o gruba yaptığı harcamanın payını hesaba katar.")} />
            </SectorPanel>
            <SectorPanel title={t("What made the month", "Aylık enflasyonu oluşturan gruplar")}
              description={t(`Points of the monthly rate, ${partsMonth}. The groups add up to ${pct(parts.monthlyTotal, 2)}.`, `Aylık orana katkı, puan, ${partsMonth}. Grupların toplamı ${pct(parts.monthlyTotal, 2)}.`)}>
              <MacroBars l={l} unit="num" dp={2} signedValues head={[t("Group", "Grup"), t("Points", "Puan")]} rows={partRows(parts.monthly)}
                note={t("Source: TÜİK. The month before beneath each figure.", "Kaynak: TÜİK. Her rakamın altında bir önceki ay.")} />
            </SectorPanel>
          </SectorGrid>}
          <SectorPanel title={t("Each group's own price change", "Grupların kendi fiyat değişimi")}
            description={t(`Change on the previous month, ${monthTxt}, with the month before beneath each figure.`, `Bir önceki aya göre değişim, ${monthTxt}; her rakamın altında bir önceki ay.`)}>
            <MacroBars l={l} unit="pct" dp={2}
              head={[t("Group", "Grup"), t("Month on month", "Aylık")]}
              rows={d.groupMoves.map((g) => ({ label: tx(g.label), value: g.curr, sub: g.prev != null ? `${t("prior", "önceki")} ${pct(g.prev, 2)}` : undefined }))}
              note={t("Source: TÜİK. A small group can move a lot and add little to inflation.", "Kaynak: TÜİK. Sepetteki payı küçük bir grup çok artıp enflasyona az katkı yapabilir.")} />
          </SectorPanel>
        </SectorSection>

        <SectorSection id="producer" title={t("Producer prices", "Üretici fiyatları")}
          description={d.ppiYoY != null && d.cpiYoY != null
            ? t(`Domestic producer prices are ${pct(d.ppiYoY)} up on a year earlier, against ${pct(d.cpiYoY)} for consumer prices. A gap between the two is a margin squeezed somewhere between factory and shop.`, `Yurt içi üretici fiyatları bir yıl öncesine göre ${pct(d.ppiYoY)} arttı; tüketici fiyatlarında artış ${pct(d.cpiYoY)}. İkisi arasındaki fark, fabrika ile raf arasında bir yerde sıkışan marjdır.`)
            : undefined}>
          <MacroBars l={l} unit="pct" dp={2}
            head={[t("Sector", "Sektör"), t("Month on month", "Aylık")]}
            rows={d.ppiMoves.map((g) => ({ label: tx(g.label), value: g.curr, sub: g.prev != null ? `${t("prior", "önceki")} ${pct(g.prev, 2)}` : undefined }))}
            note={t(`Selected sectors of the domestic PPI (Yİ-ÜFE), ${ppiMonthTxt}.`, `Yurt içi ÜFE'nin (Yİ-ÜFE) seçili sektörleri, ${ppiMonthTxt}.`)} />
          {d.hasMig && (
            <SectorPanel title={t("By main industrial grouping", "Ana sanayi gruplarına göre")} description={t(`${migMonthTxt}, percent change. From TÜİK's bulletin; not in EVDS.`, `${migMonthTxt}, yüzde değişim. TÜİK bülteninden; EVDS'de yer almaz.`)}>
              <table className={x.table}>
                <thead><tr><th scope="col" /><th scope="col">{t("Month", "Aylık")}</th><th scope="col">{t("Year", "Yıllık")}</th></tr></thead>
                <tbody>{d.mig.map((r) => <tr key={r.label}><th scope="row">{tx(r.label)}</th><td>{pct(r.mm, 2)}</td><td>{pct(r.yy)}</td></tr>)}</tbody>
              </table>
            </SectorPanel>
          )}
        </SectorSection>

        <SectorSection id="expectations" title={t("What markets expect", "Piyasa ne bekliyor")}
          description={expA.empty ? undefined : `${macroHeadline(expA, l).text}.${hhNow != null && mktNow != null ? ` ${t(`Households expect ${pct(hhNow)}, a gap of ${Math.abs(hhNow - mktNow).toFixed(1)} points; their survey has too few readings stored here to chart.`, `Hanehalkı ${pct(hhNow)} bekliyor; fark ${Math.abs(hhNow - mktNow).toFixed(1).replace(".", ",")} puan. Hanehalkı anketinin burada tutulan gözlemi grafik çizmeye yetmiyor.`)}` : ""}`}>
          <SectorGrid>
            <TimeSeriesChart
              series={{
                [t("End of this year", "Bu yıl sonu")]: e.expCurrentYearEnd,
                [t("End of next year", "Gelecek yıl sonu")]: e.expNextYearEnd,
                [t("12 months ahead", "12 ay sonrası")]: e.exp12m,
              }}
              hero={t("12 months ahead", "12 ay sonrası")}
              title={t("Inflation expectations", "Enflasyon beklentileri")}
              description={t("CBRT Survey of Market Participants, annual CPI inflation expected.", "TCMB Piyasa Katılımcıları Anketi, beklenen yıllık TÜFE enflasyonu.")}
              source={t("TCMB, via EVDS", "TCMB, EVDS üzerinden")}
              yFormat="pct" decimals={1} height={300}
            />
            <TimeSeriesChart
              series={{
                [t("Inflation", "Gerçekleşen enflasyon")]: cpiRows,
                [t("Expected 12 months earlier", "12 ay önce beklenen")]: expectedThen,
              }}
              hero={t("Inflation", "Gerçekleşen enflasyon")}
              title={t("What was expected, and what came", "Beklenen ve gerçekleşen")}
              description={t("Each month's annual inflation against the 12-months-ahead expectation surveyed a year before it.", "Her ayın yıllık enflasyonu, bir yıl önce o ay için anketle ölçülen 12 ay sonrası beklentiyle.")}
              source={t("TÜİK; TCMB, via EVDS; Carthago alignment", "TÜİK; TCMB, EVDS üzerinden; Carthago eşlemesi")}
              yFormat="pct" decimals={1} height={300}
            />
          </SectorGrid>
        </SectorSection>

        <section className={x.history} aria-label={t("Monthly history", "Aylık geçmiş")}>
          <details>
            <summary>{t("Monthly history: consumer and producer prices", "Aylık geçmiş: tüketici ve üretici fiyatları")}</summary>
            <div className="overflow-x-auto">
              <table className={x.table}>
                <thead>
                  <tr><th scope="col" /><th scope="colgroup" colSpan={2}>{t("Consumer prices", "Tüketici fiyatları")}</th><th scope="colgroup" colSpan={2}>{t("Producer prices", "Üretici fiyatları")}</th></tr>
                  <tr><th scope="col">{t("Month", "Ay")}</th><th scope="col">{t("Month", "Aylık")}</th><th scope="col">{t("Year", "Yıllık")}</th><th scope="col">{t("Month", "Aylık")}</th><th scope="col">{t("Year", "Yıllık")}</th></tr>
                </thead>
                <tbody>{d.table1.map((r: Table1Row) => <tr key={r.month}>
                  <th scope="row">{tx(r.month)}</th><td>{pct(r.cpiMM, 2)}</td><td>{pct(r.cpiYY)}</td><td>{pct(r.ppiMM, 2)}</td><td>{pct(r.ppiYY)}</td>
                </tr>)}</tbody>
              </table>
            </div>
          </details>
        </section>

        <ReportDirectory
          title={t("Related", "İlgili")}
          links={[
            { href: "/economy", title: t("Economy", "Ekonomi"), description: t("The whole backdrop on one page", "Tüm makro görünüm tek sayfada") },
            { href: "/rates", title: t("Rates", "Faizler"), description: t("Deposit and loan rates against the policy rate", "Politika faizine göre mevduat ve kredi faizleri") },
            { href: "/profitability", title: t("Profitability", "Kârlılık"), description: t("Bank returns against inflation", "Enflasyona karşı banka kârlılığı") },
          ]}
        />
        <SectorFooter />
      </div>
    </main>
  );
}
