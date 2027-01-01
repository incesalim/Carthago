/**
 * Funds, on the front frame: TEFAS fund-market statistics.
 *
 * Opens with the frame the economy section uses (components/front/EconomyFrame)
 * and six measures from lib/funds-measures. The body asks how big the market is
 * once inflation is taken out, which kinds of fund the money went to, what
 * mutual funds hold, who invests, and which funds are largest.
 *
 * Series sample the month-end trading day (lib/funds). There is no "Data as of"
 * picker: it would add a URL per month per measure for crawlers to walk.
 */
import type { Metadata } from "next";
import { localizeMetadata } from "@/i18n/metadata";
import { getText } from "@/i18n/server";
import {
  ALLOCATION_SERIES, CATEGORY_SERIES, FUND_TYPES, allocationStack, categoryStack, fundBook, monthlyByType, stackSeries, stackShare, topFunds,
} from "@/app/lib/funds";
import { FUNDS_SPEC } from "@/app/lib/funds-measures";
import { addMonths, at, chartRows, lastPeriod, perSeries, sumSeries, yoyAt } from "@/app/lib/digital-math";
import { belowHigh, constantStock, cpiByMonth, priceBase, realStockYoy } from "@/app/lib/stock-math";
import { evdsSeries } from "@/app/lib/metrics";
import { asLocale, dayShort, monthLong } from "@/app/lib/findings";
import { fmtChange, fmtValue } from "@/app/lib/macro";
import { EconomyFrame, parseEconomy } from "@/app/components/front/EconomyFrame";
import { FullTable, num } from "@/app/components/front/economy-body";
import { ReportDirectory, SectorContents, SectorFooter, SectorGrid, SectorPanel, SectorSection } from "@/app/components/sector-report";
import { GlobalRangeSelector } from "@/app/components/range-context";
import StackedArea from "@/app/components/StackedArea";
import TimeSeriesChart from "@/app/components/TimeSeriesChart";
import fs from "@/app/components/front/front.module.css";
import rs from "@/app/components/sector-report.module.css";
import x from "@/app/economy/economy-body.module.css";

export const dynamic = "force-dynamic";

const pageMetadata: Metadata = {
  title: "Turkish Investment Funds (TEFAS)",
  description: "Turkish mutual and investment funds from TEFAS — assets under management, flows and allocation by fund type.",
  alternates: { canonical: "/funds" },
};

export async function generateMetadata(): Promise<Metadata> {
  return localizeMetadata(pageMetadata);
}

export default async function FundsPage({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const tx = await getText();
  const l = asLocale(tx.locale);
  const t = (en: string, tr: string) => (l === "tr" ? tr : en);
  const [monthly, categories, allocation, top, cpiRows, raw] = await Promise.all([
    monthlyByType(), categoryStack("YAT"), allocationStack("YAT"), topFunds(), evdsSeries("TP.TUKFIY2025.GENEL", 10), searchParams,
  ]);
  const b = fundBook(monthly), cpi = cpiByMonth(cpiRows);
  const view = parseEconomy(raw, FUNDS_SPEC, null);

  // ── formatting ──
  const pct = (v: number | null, dp = 1) => fmtValue(v, "pct", dp, l);
  const trn = (v: number | null, dp = 2) => fmtValue(v, "trytrn", dp, l);
  const bn = (v: number | null) => fmtValue(v, "trybn", 0, l);
  const rel = (v: number | null) => fmtChange(v, "count", 1, l); // a signed percent
  const n = (v: number | null, dp = 0) => num(v, dp, l);
  const month = (p: string | null) => (p ? monthLong(p, l) : "—");

  // ── size ──
  const total = sumSeries(b.aum.YAT, b.aum.EMK, b.aum.BYF);
  const M = lastPeriod(total), YA = M ? addMonths(M, -12) : null;
  const base = priceBase(total, cpi);
  const realYoy = realStockYoy(total, cpi);
  const high = belowHigh(total);
  const realNow = at(realYoy, base);
  const realMove = realNow == null ? "" : t(
    ` After inflation it ${realNow < 0 ? "shrank" : "grew"} ${pct(Math.abs(realNow))} over the year to ${month(base)}.`,
    ` Enflasyondan arındırınca ${month(base)} ile biten bir yılda ${pct(Math.abs(realNow))} ${realNow < 0 ? "küçüldü" : "büyüdü"}.`);
  const investors = sumSeries(b.investors.YAT, b.investors.EMK);
  const funds = sumSeries(b.funds.YAT, b.funds.EMK, b.funds.BYF);

  // ── categories ──
  const catKeys = CATEGORY_SERIES.map((c) => c.key);
  const cats = CATEGORY_SERIES.map((c) => {
    const s = stackSeries(categories, c.key), sh = stackShare(categories, c.key, catKeys);
    const now = at(s, M), then = at(s, YA);
    return { key: c.key, label: c.label[l], now, share: at(sh, M), was: at(sh, YA), chg: now == null || then == null ? null : (now - then) * 1000 };
  });
  const named = cats.filter((c) => c.key !== "rest" && c.now != null).sort((a, z) => (z.now as number) - (a.now as number));
  const moved = cats.filter((c) => c.key !== "rest" && c.chg != null).sort((a, z) => (z.chg as number) - (a.chg as number));
  const gain = moved[0], loss = moved.at(-1);
  const moveText = !gain || !loss || gain === loss ? "" : (gain.chg as number) <= 0
    ? t(` Every main category is smaller than a year earlier; the largest fall is in ${loss.label.toLowerCase()} funds (${bn(loss.chg)}).`, ` Ana türlerin hepsi bir yıl öncesine göre küçüldü; en büyük düşüş: ${loss.label} (${bn(loss.chg)}).`)
    : t(` Over twelve months the largest rise was in ${gain.label.toLowerCase()} funds (${fmtChange(gain.chg, "trybn", 0, l)})${(loss.chg as number) < 0 ? ` and the largest fall in ${loss.label.toLowerCase()} funds (${bn(loss.chg)})` : ""}.`,
      ` On iki ayda en çok artan tür: ${gain.label} (${fmtChange(gain.chg, "trybn", 0, l)})${(loss.chg as number) < 0 ? `; en çok azalan: ${loss.label} (${bn(loss.chg)})` : ""}.`);

  // ── holdings ──
  const allocKeys = ALLOCATION_SERIES.map((a) => a.key);
  const holds = ALLOCATION_SERIES.map((a) => {
    const sh = stackShare(allocation, a.key, allocKeys);
    const now = at(sh, M), then = at(sh, YA);
    return { key: a.key, label: a.label[l], now, then, chg: now == null || then == null ? null : now - then };
  });
  const holdMove = holds.filter((h) => h.key !== "other" && h.chg != null).sort((a, z) => Math.abs(z.chg as number) - Math.abs(a.chg as number))[0];

  // ── largest funds ──
  const byType = FUND_TYPES.map((f) => ({ ...f, rows: top.filter((r) => r.fon_tipi === f.key) }));
  const mutual = byType[0].rows;
  const top15 = mutual.length ? mutual.reduce((s, r) => s + (r.aum_bn ?? 0), 0) : null;
  const mutualNow = at(b.aum.YAT, M);
  const topShare = top15 != null && mutualNow ? (top15 / (mutualNow * 1000)) * 100 : null;
  const fundTable = (rows: typeof top, withInvestors: boolean) => (
    <div className="overflow-x-auto">
      <table className={x.table}>
        <thead><tr>
          <th scope="col">{t("Fund", "Fon")}</th><th scope="col">{t("Code", "Kod")}</th><th scope="col">{t("Manager", "Yönetici")}</th>
          <th scope="col">{t("Assets, ₺bn", "Büyüklük, milyar ₺")}</th>{withInvestors && <th scope="col">{t("Investors", "Yatırımcı")}</th>}
        </tr></thead>
        <tbody>{rows.map((r) => <tr key={r.fon_kodu}>
          <th scope="row" style={{ minWidth: 220 }}>{r.fon_unvan ?? r.fon_kodu}</th><td>{r.fon_kodu}</td><td>{r.manager ?? "—"}</td>
          <td>{n(r.aum_bn, 1)}</td>{withInvestors && <td>{n(r.investor_count)}</td>}
        </tr>)}</tbody>
      </table>
    </div>
  );

  const series = {
    assets: total, real: realYoy, moneyMarket: stackShare(categories, "money_market", catKeys), depositLike: stackShare(allocation, "money_market", allocKeys),
    investors, count: funds,
  };
  const tefas = t("TEFAS, last trading day of each month", "TEFAS, her ayın son işlem günü");
  const sections = [
    { id: "size", label: t("Size", "Büyüklük") },
    { id: "categories", label: t("Where the money went", "Para nereye gitti") },
    { id: "holdings", label: t("What they hold", "Portföy") },
    { id: "investors", label: t("Investors", "Yatırımcılar") },
    { id: "largest", label: t("Largest funds", "En büyük fonlar") },
  ];

  return (
    <main>
      <div className={fs.front} style={{ minHeight: 0 }}>
        <EconomyFrame spec={FUNDS_SPEC} series={series} l={l} view={view} />
      </div>
      <div data-sector-report data-chapter className={rs.report} style={{ minHeight: 0 }}>
        <SectorContents front={[{ id: "front-headline", label: t("Summary", "Özet") }]} sections={sections} controls={<GlobalRangeSelector compact />} />

        <SectorSection id="size" title={t("How big the fund market is", "Fon piyasası ne kadar büyük")}
          description={high && t(
            `Funds held ${trn(high.last.value)} in ${month(high.last.period)}, ${high.below > 0 ? `${pct(high.below)} below the high of ${month(high.high.period)} (${trn(high.high.value)})` : "the highest in the data"}.${realMove}`,
            `Fonların büyüklüğü ${month(high.last.period)} itibarıyla ${trn(high.last.value)}; ${high.below > 0 ? `${month(high.high.period)} zirvesinin (${trn(high.high.value)}) ${pct(high.below)} altında` : "verideki en yüksek düzey"}.${realMove}`)}>
          <SectorGrid ratio="wide-left">
            <TimeSeriesChart
              series={Object.fromEntries(FUND_TYPES.map((f) => [f.label[l], chartRows(constantStock(b.aum[f.key], cpi, base), "M")]))}
              title={t("Fund assets after inflation", "Enflasyondan arındırılmış fon büyüklüğü")}
              description={t(`₺ trillion, in ${month(base)} prices.`, `Trilyon ₺, ${month(base)} fiyatlarıyla.`)}
              source={t("TEFAS; TÜİK consumer prices; Carthago calculation", "TEFAS; TÜİK tüketici fiyatları; Carthago hesabı")} decimals={1} height={300}
            />
            <SectorPanel title={t("By type of fund", "Fon türüne göre")} description={month(M)}>
              <div className="overflow-x-auto">
                <table className={x.table}>
                  <thead><tr><th scope="col" /><th scope="col">{t("Assets, ₺bn", "Milyar ₺")}</th><th scope="col">{t("Share", "Pay")}</th><th scope="col">{t("Year", "Yıllık")}</th></tr></thead>
                  <tbody>
                    {FUND_TYPES.map((f) => <tr key={f.key}><th scope="row">{f.label[l]}</th><td>{n((at(b.aum[f.key], M) ?? NaN) * 1000)}</td><td>{pct(at(perSeries(b.aum[f.key], total, 100), M))}</td><td>{rel(yoyAt(b.aum[f.key], M))}</td></tr>)}
                    <tr data-key="true"><th scope="row">{t("Total", "Toplam")}</th><td>{n((at(total, M) ?? NaN) * 1000)}</td><td>{pct(at(total, M) == null ? null : 100, 0)}</td><td>{rel(yoyAt(total, M))}</td></tr>
                  </tbody>
                </table>
              </div>
              <p className={rs.sectionDescription} style={{ marginTop: 12, fontSize: 13 }}>{t("Year: nominal change. Real-estate and venture-capital funds are left out: they are not priced daily.", "Yıllık: nominal değişim. Gayrimenkul ve girişim sermayesi fonları günlük fiyatlanmadığı için yer almaz.")}</p>
            </SectorPanel>
          </SectorGrid>
        </SectorSection>

        <SectorSection id="categories" title={t("Where mutual-fund money went", "Yatırım fonlarında para nereye gitti")}
          description={named.length < 2 ? undefined : t(
            `${named[0].label} funds hold ${pct(named[0].share)} of mutual-fund assets and ${named[1].label.toLowerCase()} funds ${pct(named[1].share)}.${moveText}`,
            `Yatırım fonlarının en büyük iki türü: ${named[0].label} (${pct(named[0].share)}) ve ${named[1].label} (${pct(named[1].share)}).${moveText}`)}>
          <SectorGrid ratio="wide-left">
            <StackedArea data={categories} series={CATEGORY_SERIES.map((c) => ({ key: c.key, label: c.label[l] }))}
              title={t("Mutual-fund assets by category", "Türüne göre yatırım fonları")} description={t("Share of mutual-fund assets.", "Yatırım fonları içindeki pay.")} source={tefas}
              percentStack decimals={1} height={300} />
            <SectorPanel title={t("Categories a year apart", "Bir yıl arayla türler")} description={`${month(YA)} – ${month(M)}`}>
              <div className="overflow-x-auto">
                <table className={x.table}>
                  <thead><tr><th scope="col" /><th scope="col">{t("Now, ₺bn", "Son, milyar ₺")}</th><th scope="col">{t("Change, ₺bn", "Fark, milyar ₺")}</th><th scope="col">{t("Share", "Pay")}</th></tr></thead>
                  <tbody>{cats.map((c) => <tr key={c.key}><th scope="row">{c.label}</th><td>{n((c.now ?? NaN) * 1000)}</td><td>{fmtChange(c.chg, "num", 0, l)}</td><td>{pct(c.share)}</td></tr>)}</tbody>
                </table>
              </div>
              <p className={rs.sectionDescription} style={{ marginTop: 12, fontSize: 13 }}>{t("Categories are read from fund names. The change includes price moves as well as money paid in or taken out.", "Türler fon adlarından okunur. Fark, giren ve çıkan paranın yanında fiyat hareketini de içerir.")}</p>
            </SectorPanel>
          </SectorGrid>
        </SectorSection>

        <SectorSection id="holdings" title={t("What mutual funds hold", "Yatırım fonlarının portföyünde ne var")}
          description={holds[0].now == null ? undefined : t(
            `Deposits, repo and money-market instruments are ${pct(holds[0].now)} of portfolios.${holdMove ? ` The largest move over the year is in ${holdMove.label.toLowerCase()}: ${fmtChange(holdMove.chg, "pct", 1, l)}, to ${pct(holdMove.now)}.` : ""}`,
            `Portföylerin ${pct(holds[0].now)} kadarı mevduat, repo ve para piyasası araçlarında.${holdMove ? ` Yıl içinde en çok değişen kalem: ${holdMove.label} (${fmtChange(holdMove.chg, "pct", 1, l)}, son pay ${pct(holdMove.now)}).` : ""}`)}>
          <SectorGrid ratio="wide-left">
            <StackedArea data={allocation} series={ALLOCATION_SERIES.map((a) => ({ key: a.key, label: a.label[l] }))}
              title={t("Portfolio mix of mutual funds", "Yatırım fonlarının portföy dağılımı")} description={t("Share of portfolios, weighted by fund size.", "Portföy içindeki pay, fon büyüklüğüyle ağırlıklı.")} source={tefas}
              percentStack decimals={1} height={320} />
            <SectorPanel title={t("The mix a year apart", "Bir yıl arayla dağılım")} description={`${month(YA)} – ${month(M)}`}>
              <div className="overflow-x-auto">
                <table className={x.table}>
                  <thead><tr><th scope="col" /><th scope="col">{t("A year earlier", "Bir yıl önce")}</th><th scope="col">{t("Now", "Son")}</th><th scope="col">{t("Change", "Fark")}</th></tr></thead>
                  <tbody>{holds.map((h) => <tr key={h.key}><th scope="row">{h.label}</th><td>{pct(h.then)}</td><td>{pct(h.now)}</td><td>{fmtChange(h.chg, "pct", 1, l)}</td></tr>)}</tbody>
                </table>
              </div>
            </SectorPanel>
          </SectorGrid>
        </SectorSection>

        <SectorSection id="investors" title={t("Who invests", "Kim yatırım yapıyor")}
          description={t(
            `Pension funds have ${n(at(b.investors.EMK, M), 1)} million accounts and mutual funds ${n(at(b.investors.YAT, M), 1)} million. An account is one person in one fund, so these are not numbers of people. TEFAS does not report investors in exchange-traded funds.`,
            `Emeklilik fonlarında ${n(at(b.investors.EMK, M), 1)} milyon, yatırım fonlarında ${n(at(b.investors.YAT, M), 1)} milyon hesap var. Hesap, bir kişinin bir fondaki payıdır; bu yüzden sayılar kişi sayısı değildir. TEFAS borsa yatırım fonlarının yatırımcı sayısını açıklamıyor.`)}>
          <SectorGrid>
            <TimeSeriesChart
              series={{ [FUND_TYPES[0].label[l]]: chartRows(b.investors.YAT, "M"), [FUND_TYPES[1].label[l]]: chartRows(b.investors.EMK, "M") }}
              title={t("Investor accounts", "Yatırımcı hesabı")} description={t("Millions, counted once per fund held.", "Milyon, tutulan her fon için bir kez sayılır.")} source={tefas} decimals={1} height={300}
            />
            <TimeSeriesChart
              series={Object.fromEntries(FUND_TYPES.map((f) => [f.label[l], chartRows(b.funds[f.key], "M")]))}
              title={t("Number of funds", "Fon sayısı")} description={t("Funds with a price on the last trading day.", "Son işlem gününde fiyatı olan fonlar.")} source={tefas} decimals={0} height={300}
            />
          </SectorGrid>
        </SectorSection>

        {mutual.length > 0 && <SectorSection id="largest" title={t("Largest funds", "En büyük fonlar")}
          description={t(
            `The ${mutual.length} largest mutual funds hold ${pct(topShare)} of all mutual-fund assets.`,
            `En büyük ${mutual.length} yatırım fonu, tüm yatırım fonlarının ${pct(topShare)} kadarını tutuyor.`)}>
          <SectorGrid columns={1}>
            <SectorPanel title={t("Ten largest mutual funds", "En büyük on yatırım fonu")} description={dayShort(mutual[0].date, l)}>
              {fundTable(mutual.slice(0, 10), true)}
            </SectorPanel>
          </SectorGrid>
        </SectorSection>}

        <div className={x.tables}>
          {byType.filter((f) => f.rows.length > 0).map((f) => <FullTable key={f.key} summary={t(`${f.label.en}: the ${f.rows.length} largest`, `${f.label.tr}: en büyük ${f.rows.length}`)}>
            {fundTable(f.rows, f.key !== "BYF")}
            <p>{dayShort(f.rows[0].date, l)}. {t("Source: TEFAS.", "Kaynak: TEFAS.")}</p>
          </FullTable>)}
        </div>

        <ReportDirectory
          title={t("Related", "İlgili")}
          links={[
            { href: "/deposits", title: t("Deposits", "Mevduat"), description: t("The bank money funds compete with", "Fonların yarıştığı banka parası") },
            { href: "/rates", title: t("Rates", "Faizler"), description: t("Deposit, loan and policy rates", "Mevduat, kredi ve politika faizleri") },
            { href: "/data", title: t("Data and methods", "Veri ve yöntem"), description: t("Sources, definitions and the API", "Kaynaklar, tanımlar ve API") },
          ]}
        />
        <SectorFooter />
      </div>
    </main>
  );
}
