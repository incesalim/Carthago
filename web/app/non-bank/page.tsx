/**
 * Non-bank lenders, on the front frame.
 *
 * The BDDK-supervised companies that lend alongside banks: financial leasing,
 * factoring and financing companies. Opens with the frame the economy section
 * uses and four measures from lib/non-bank-measures; the body shows size after
 * inflation and then the three sectors side by side. The share they hold of
 * the banks' business has its own page (/non-bank/share-of-banking).
 *
 * No "Data as of" picker: it would add a URL per month per measure for
 * crawlers to walk.
 */
import type { Metadata } from "next";
import { localizeMetadata } from "@/i18n/metadata";
import { getText } from "@/i18n/server";
import { SECTORS, nonBankBook } from "@/app/lib/non-bank";
import { NON_BANK_SPEC } from "@/app/lib/non-bank-measures";
import { addMonths, at, chartRows, lastPeriod, perSeries, yoyAt } from "@/app/lib/digital-math";
import { constantStock, cpiByMonth, priceBase, realStockYoy } from "@/app/lib/stock-math";
import { evdsSeries } from "@/app/lib/metrics";
import { asLocale, monthLong, monthShort, type Pt } from "@/app/lib/findings";
import { fmtChange, fmtValue } from "@/app/lib/macro";
import { EconomyFrame, parseEconomy } from "@/app/components/front/EconomyFrame";
import { FullTable, num } from "@/app/components/front/economy-body";
import { ReportDirectory, SectorContents, SectorFooter, SectorGrid, SectorPanel, SectorSection } from "@/app/components/sector-report";
import { GlobalRangeSelector } from "@/app/components/range-context";
import TimeSeriesChart from "@/app/components/TimeSeriesChart";
import fs from "@/app/components/front/front.module.css";
import rs from "@/app/components/sector-report.module.css";
import x from "@/app/economy/economy-body.module.css";

export const dynamic = "force-dynamic";

const pageMetadata: Metadata = {
  title: "Turkish Non-Bank Financial Sector",
  description: "Türkiye's non-bank financial sector — leasing, factoring and financing companies and their size relative to banks.",
  alternates: { canonical: "/non-bank" },
};

export async function generateMetadata(): Promise<Metadata> {
  return localizeMetadata(pageMetadata);
}

/** Million TL → another scale. */
const scaled = (pts: readonly Pt[], k: number): Pt[] => pts.map((p) => ({ period: p.period, value: p.value == null ? null : p.value * k }));

export default async function NonBankPage({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const tx = await getText();
  const l = asLocale(tx.locale);
  const t = (en: string, tr: string) => (l === "tr" ? tr : en);
  const [b, cpiRows, raw] = await Promise.all([nonBankBook(), evdsSeries("TP.TUKFIY2025.GENEL", 10), searchParams]);
  const cpi = cpiByMonth(cpiRows);
  const view = parseEconomy(raw, NON_BANK_SPEC, null);

  // ── formatting ──
  const pct = (v: number | null, dp = 1) => fmtValue(v, "pct", dp, l);
  const rel = (v: number | null) => fmtChange(v, "count", 1, l); // a signed percent
  const n = (v: number | null, dp = 0) => num(v, dp, l);
  const month = (p: string | null) => (p ? monthLong(p, l) : "—");

  // ── size ──
  const M = lastPeriod(b.total.assets), YA = M ? addMonths(M, -12) : null;
  const base = priceBase(b.total.assets, cpi);
  const realYoy = realStockYoy(b.total.assets, cpi), realNow = at(realYoy, base);
  const equity = perSeries(b.total.equity, b.total.assets, 100);
  const rows = SECTORS.map((s) => ({
    code: s.code, label: s.label[l], assets: at(b.sectors.assets[s.code], M), book: at(b.sectors.credit[s.code], M),
    share: at(perSeries(b.sectors.assets[s.code], b.total.assets, 100), M), yoy: yoyAt(b.sectors.assets[s.code], M),
    real: at(realStockYoy(b.sectors.assets[s.code], cpi), base), bookYoy: yoyAt(b.sectors.credit[s.code], M),
    equity: at(perSeries(b.sectors.equity[s.code], b.sectors.assets[s.code], 100), M), equityWas: at(perSeries(b.sectors.equity[s.code], b.sectors.assets[s.code], 100), YA),
  }));
  const bySize = rows.filter((r) => r.assets != null).sort((a, z) => (z.assets as number) - (a.assets as number));
  const byGrowth = rows.filter((r) => r.real != null).sort((a, z) => (z.real as number) - (a.real as number));
  const largest = bySize[0], fast = byGrowth[0], slow = byGrowth.at(-1);
  const moved = realNow == null ? "" : t(
    ` After inflation the three together ${realNow < 0 ? "shrank" : "grew"} ${pct(Math.abs(realNow))} over the year to ${month(base)}`,
    ` Enflasyondan arındırınca üçü birlikte ${month(base)} ile biten yılda ${pct(Math.abs(realNow))} ${realNow < 0 ? "küçüldü" : "büyüdü"}`);
  const spread = fast && slow && fast !== slow
    ? t(`, from ${rel(slow.real)} in ${slow.label.toLowerCase()} to ${rel(fast.real)} in ${fast.label.toLowerCase()}.`, `; en hızlısı ${fast.label} (${rel(fast.real)}), en yavaşı ${slow.label} (${rel(slow.real)}).`) : moved ? "." : "";

  const bddk = t("BDDK, non-bank monthly bulletin", "BDDK, banka dışı mali kuruluşlar aylık bülteni");
  const months = b.total.assets.filter((p) => p.value != null).slice(-24).reverse().map((p) => p.period);
  const series = { assets: scaled(b.total.assets, 1e-6), real: realYoy, book: scaled(b.total.credit, 1e-6), equity };
  const sections = [{ id: "size", label: t("Size", "Büyüklük") }, { id: "sectors", label: t("The three sectors", "Üç sektör") }];

  return (
    <main>
      <div className={fs.front} style={{ minHeight: 0 }}>
        <EconomyFrame spec={NON_BANK_SPEC} series={series} l={l} view={view} />
      </div>
      <div data-sector-report data-chapter className={rs.report} style={{ minHeight: 0 }}>
        <SectorContents front={[{ id: "front-headline", label: t("Summary", "Özet") }]} sections={sections} controls={<GlobalRangeSelector compact />} />

        <SectorSection id="size" title={t("How big they are", "Ne kadar büyükler")}
          description={largest && t(
            `${largest.label} is the largest of the three sectors, with ${pct(largest.share)} of their assets.${moved}${spread}`,
            `Üç sektörün en büyüğü ${largest.label}; aktiflerdeki payı ${pct(largest.share)}.${moved}${spread}`)}>
          <SectorGrid ratio="wide-left">
            <TimeSeriesChart
              series={Object.fromEntries(SECTORS.map((s) => [s.label[l], chartRows(scaled(constantStock(b.sectors.assets[s.code], cpi, base), 1e-3), "M")]))}
              title={t("Assets after inflation", "Enflasyondan arındırılmış aktifler")}
              description={t(`₺ billion, in ${month(base)} prices.`, `Milyar ₺, ${month(base)} fiyatlarıyla.`)}
              source={t("BDDK; TÜİK consumer prices; Carthago calculation", "BDDK; TÜİK tüketici fiyatları; Carthago hesabı")} decimals={0} height={300}
            />
            <SectorPanel title={t("Assets by sector", "Sektörlere göre aktifler")} description={month(M)}>
              <div className="overflow-x-auto">
                <table className={x.table}>
                  <thead><tr><th scope="col" /><th scope="col">{t("Assets, ₺bn", "Milyar ₺")}</th><th scope="col">{t("Share", "Pay")}</th><th scope="col">{t("Year", "Yıllık")}</th><th scope="col">{t("Real", "Reel")}</th></tr></thead>
                  <tbody>
                    {rows.map((r) => <tr key={r.code}><th scope="row">{r.label}</th><td>{n((r.assets ?? NaN) / 1000)}</td><td>{pct(r.share)}</td><td>{rel(r.yoy)}</td><td>{rel(r.real)}</td></tr>)}
                    <tr data-key="true"><th scope="row">{t("Total", "Toplam")}</th><td>{n((at(b.total.assets, M) ?? NaN) / 1000)}</td><td>{pct(at(b.total.assets, M) == null ? null : 100, 0)}</td><td>{rel(yoyAt(b.total.assets, M))}</td><td>{rel(realNow)}</td></tr>
                  </tbody>
                </table>
              </div>
              <p className={rs.sectionDescription} style={{ marginTop: 12, fontSize: 13 }}>{t("Year: change on a year earlier. Real: the same after consumer inflation.", "Yıllık: bir yıl öncesine göre değişim. Reel: aynı değişimin tüketici enflasyonundan arındırılmış hali.")}</p>
            </SectorPanel>
          </SectorGrid>
        </SectorSection>

        <SectorSection id="sectors" title={t("Lending and capital, sector by sector", "Sektör sektör kredi ve sermaye")}
          description={t(
            `Together they lend ${fmtValue((at(b.total.credit, M) ?? NaN) / 1e6, "trytrn", 2, l)} against equity of ${fmtValue((at(b.total.equity, M) ?? NaN) / 1e3, "trybn", 0, l)}: ${pct(at(equity, M))} of assets, ${pct(at(equity, YA))} a year earlier.`,
            `Üçünün kredi portföyü ${fmtValue((at(b.total.credit, M) ?? NaN) / 1e6, "trytrn", 2, l)}, özkaynağı ${fmtValue((at(b.total.equity, M) ?? NaN) / 1e3, "trybn", 0, l)}. Özkaynağın aktife oranı ${pct(at(equity, M))}; bir yıl önce ${pct(at(equity, YA))} idi.`)}>
          <SectorGrid>
            <TimeSeriesChart
              series={Object.fromEntries(SECTORS.map((s) => [s.label[l], chartRows(realStockYoy(b.sectors.credit[s.code], cpi), "M")]))}
              title={t("Lending book, real growth", "Kredi portföyü, reel büyüme")}
              description={t("Change on a year earlier after consumer inflation.", "Bir yıl öncesine göre, tüketici enflasyonundan arındırılmış değişim.")}
              source={t("BDDK; TÜİK consumer prices; Carthago calculation", "BDDK; TÜİK tüketici fiyatları; Carthago hesabı")} yFormat="pct" decimals={1} height={300}
            />
            <TimeSeriesChart
              series={Object.fromEntries(SECTORS.map((s) => [s.label[l], chartRows(perSeries(b.sectors.equity[s.code], b.sectors.assets[s.code], 100), "M")]))}
              title={t("Equity as a share of assets", "Özkaynağın aktife oranı")}
              description={t("A higher line means more of the balance sheet is the owners' own money.", "Çizgi yükseldikçe bilançonun daha büyük kısmı ortakların kendi parasıdır.")}
              source={bddk} yFormat="pct" decimals={1} height={300}
            />
          </SectorGrid>
          <SectorGrid columns={1}>
            <SectorPanel title={t("The three sectors side by side", "Üç sektör yan yana")} description={month(M)}>
              <div className="overflow-x-auto">
                <table className={x.table}>
                  <thead><tr>
                    <th scope="col" /><th scope="col">{t("Lending book, ₺bn", "Kredi portföyü, milyar ₺")}</th><th scope="col">{t("Year", "Yıllık")}</th>
                    <th scope="col">{t("Equity / assets", "Özkaynak / aktif")}</th><th scope="col">{t("A year earlier", "Bir yıl önce")}</th>
                  </tr></thead>
                  <tbody>{rows.map((r) => <tr key={r.code}><th scope="row">{r.label}</th><td>{n((r.book ?? NaN) / 1000)}</td><td>{rel(r.bookYoy)}</td><td>{pct(r.equity)}</td><td>{pct(r.equityWas)}</td></tr>)}</tbody>
                </table>
              </div>
            </SectorPanel>
          </SectorGrid>
        </SectorSection>

        <div className={x.tables}>
          <FullTable summary={t("Assets month by month, past two years", "Aylara göre aktifler, son iki yıl")}>
            <div className="overflow-x-auto">
              <table className={x.table}>
                <thead><tr><th scope="col">{t("Month", "Ay")}</th>{SECTORS.map((s) => <th key={s.code} scope="col">{s.label[l]}</th>)}<th scope="col">{t("Total", "Toplam")}</th></tr></thead>
                <tbody>{months.map((p) => <tr key={p}><th scope="row" style={{ whiteSpace: "nowrap" }}>{monthShort(p, l)}</th>{SECTORS.map((s) => <td key={s.code}>{n((at(b.sectors.assets[s.code], p) ?? NaN) / 1000, 1)}</td>)}<td>{n((at(b.total.assets, p) ?? NaN) / 1000, 1)}</td></tr>)}</tbody>
              </table>
            </div>
            <p>{t("₺ billion, nominal. Source: BDDK.", "Milyar ₺, nominal. Kaynak: BDDK.")}</p>
          </FullTable>
          <FullTable summary={t("What is covered", "Kapsam")}>
            <p>{t("The three sectors that stand in for bank credit. Asset-management companies, which buy problem loans from banks, and savings-finance companies are left out. The lending book is each sector's financial assets at amortised cost: lease receivables, factoring receivables and financing loans. The sums match the sector totals the Financial Institutions Association publishes.",
              "Banka kredisinin yerini tutabilen üç sektör. Bankalardan sorunlu kredi satın alan varlık yönetim şirketleri ve tasarruf finansman şirketleri dahil değildir. Kredi portföyü, her sektörün itfa edilmiş maliyetle ölçülen finansal varlıklarıdır: kiralama alacakları, faktoring alacakları ve finansman kredileri. Toplamlar, Finansal Kurumlar Birliği'nin yayımladığı sektör toplamlarıyla örtüşür.")}</p>
          </FullTable>
        </div>

        <ReportDirectory
          title={t("Related", "İlgili")}
          links={[
            { href: "/non-bank/share-of-banking", title: t("Share of banking", "Bankacılıktaki pay"), description: t("How much of the banks' business they hold", "Bankaların işinin ne kadarını yapıyorlar") },
            { href: "/credit", title: t("Credit", "Krediler"), description: t("The banks' own loan book", "Bankaların kendi kredi portföyü") },
            { href: "/funds", title: t("Funds", "Fonlar"), description: t("Mutual and pension fund assets", "Yatırım ve emeklilik fonlarının büyüklüğü") },
          ]}
        />
        <SectorFooter />
      </div>
    </main>
  );
}
