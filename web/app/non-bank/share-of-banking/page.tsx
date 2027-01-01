/**
 * Non-bank lenders' share of banking, on the front frame: their part of assets
 * and credit, whether they are gaining on banks, and each sector's lending
 * book against bank loans. Both sides come from BDDK bulletins in Million TL
 * (lib/non-bank); the measures are in lib/non-bank-measures.
 *
 * No "Data as of" picker: it would add a URL per month per measure for
 * crawlers to walk.
 */
import type { Metadata } from "next";
import { localizeMetadata } from "@/i18n/metadata";
import { getText } from "@/i18n/server";
import { SECTORS, nonBankBook } from "@/app/lib/non-bank";
import { SHARE_SPEC } from "@/app/lib/non-bank-measures";
import { addMonths, at, chartRows, lastPeriod, perSeries, yoyAt } from "@/app/lib/digital-math";
import { asLocale, monthLong, type Pt } from "@/app/lib/findings";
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
  title: "Non-Bank Finance — Share of Banking",
  description: "How large Türkiye's leasing, factoring and financing sector is relative to total bank assets.",
  alternates: { canonical: "/non-bank/share-of-banking" },
};

export async function generateMetadata(): Promise<Metadata> {
  return localizeMetadata(pageMetadata);
}

const yoySeries = (pts: readonly Pt[]): Pt[] => pts.map((p) => ({ period: p.period, value: yoyAt(pts, p.period) }));

export default async function ShareOfBankingPage({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const tx = await getText();
  const l = asLocale(tx.locale);
  const t = (en: string, tr: string) => (l === "tr" ? tr : en);
  const [b, raw] = await Promise.all([nonBankBook(), searchParams]);
  const view = parseEconomy(raw, SHARE_SPEC, null);

  // ── formatting ──
  const pct = (v: number | null, dp = 2) => fmtValue(v, "pct", dp, l);
  const pp = (v: number | null) => fmtChange(v, "pct", 2, l);
  const rel = (v: number | null) => fmtChange(v, "count", 1, l); // a signed percent
  const n = (v: number | null, dp = 0) => num(v, dp, l);
  const trn = (mTl: number | null) => fmtValue(mTl == null ? null : mTl / 1e6, "trytrn", 2, l);
  const month = (p: string | null) => (p ? monthLong(p, l) : "—");

  const M = lastPeriod(b.share.credit), YA = M ? addMonths(M, -12) : null;
  const first = b.share.credit[0]?.period ?? null;
  const nbYoy = yoySeries(b.total.credit), bankYoy = yoySeries(b.bank.credit);
  const gap: Pt[] = nbYoy.map((p) => { const k = at(bankYoy, p.period); return { period: p.period, value: p.value == null || k == null ? null : p.value - k }; });
  const segments = Object.fromEntries(SECTORS.map((s) => [s.code, perSeries(b.sectors.credit[s.code], b.bank.credit, 100)])) as Record<(typeof SECTORS)[number]["code"], Pt[]>;
  const rows = SECTORS.map((s) => {
    const now = at(segments[s.code], M), was = at(segments[s.code], YA);
    return { code: s.code, label: s.label[l], book: at(b.sectors.credit[s.code], M), now, was, chg: now == null || was == null ? null : now - was, yoy: yoyAt(b.sectors.credit[s.code], M) };
  });
  const movers = rows.filter((r) => r.chg != null).sort((a, z) => (z.chg as number) - (a.chg as number));
  const up = movers.filter((r) => Number((r.chg as number).toFixed(2)) > 0), down = movers.filter((r) => Number((r.chg as number).toFixed(2)) < 0).reverse();
  const nbNow = at(nbYoy, M), bankNow = at(bankYoy, M), bankBook = at(b.bank.credit, M), nbBook = at(b.total.credit, M);
  const faster = nbNow != null && bankNow != null ? nbNow > bankNow : null;

  const both = t("BDDK, two monthly bulletins; Carthago calculation", "BDDK, iki aylık bülten; Carthago hesabı");
  const series = { creditShare: b.share.credit, assetShare: b.share.assets, gap, ...segments };
  const sections = [
    { id: "over-time", label: t("Share over time", "Zaman içinde pay") },
    { id: "growth", label: t("Growth against banks", "Bankalara göre büyüme") },
    { id: "segments", label: t("Sector by sector", "Sektör sektör") },
  ];
  const lines = (r: typeof rows) => r.map((k) => `${k.label} (${pp(k.chg)})`).join(", ");

  return (
    <main>
      <div className={fs.front} style={{ minHeight: 0 }}>
        <EconomyFrame spec={SHARE_SPEC} series={series} l={l} view={view} />
      </div>
      <div data-sector-report data-chapter className={rs.report} style={{ minHeight: 0 }}>
        <SectorContents front={[{ id: "front-headline", label: t("Summary", "Özet") }]} sections={sections} controls={<GlobalRangeSelector compact />} />

        <SectorSection id="over-time" title={t("Their share of the system", "Sistemdeki payları")}
          description={t(
            `Non-bank lenders hold ${pct(at(b.share.credit, M))} of credit and ${pct(at(b.share.assets, M))} of assets. In ${month(first)} the shares were ${pct(at(b.share.credit, first))} and ${pct(at(b.share.assets, first))}. They hold more of the credit than of the assets because most of their balance sheet is lending.`,
            `Banka dışı kuruluşların kredilerdeki payı ${pct(at(b.share.credit, M))}, aktiflerdeki payı ${pct(at(b.share.assets, M))}. ${month(first)} döneminde bu paylar ${pct(at(b.share.credit, first))} ve ${pct(at(b.share.assets, first))} idi. Kredi payı aktif payından yüksek, çünkü bilançolarının büyük kısmı kredidir.`)}>
          <SectorGrid ratio="wide-left">
            <TimeSeriesChart
              series={{ [t("Share of credit", "Kredi payı")]: chartRows(b.share.credit, "M"), [t("Share of assets", "Aktif payı")]: chartRows(b.share.assets, "M") }}
              title={t("Non-bank share of credit and assets", "Kredilerde ve aktiflerde banka dışı pay")}
              description={t("Percent of banks and non-bank lenders together.", "Bankalar ile banka dışı kuruluşların toplamı içinde yüzde.")}
              source={both} yFormat="pct" decimals={2} height={300}
            />
            <SectorPanel title={t("The two sides", "İki taraf")} description={month(M)}>
              <table className={x.table}>
                <thead><tr><th scope="col">{t("₺ trillion", "Trilyon ₺")}</th><th scope="col">{t("Banks", "Bankalar")}</th><th scope="col">{t("Non-bank", "Banka dışı")}</th></tr></thead>
                <tbody>
                  <tr><th scope="row">{t("Credit", "Kredi")}</th><td>{n((bankBook ?? NaN) / 1e6, 2)}</td><td>{n((nbBook ?? NaN) / 1e6, 2)}</td></tr>
                  <tr><th scope="row">{t("Assets", "Aktif")}</th><td>{n((at(b.bank.assets, M) ?? NaN) / 1e6, 2)}</td><td>{n((at(b.total.assets, M) ?? NaN) / 1e6, 2)}</td></tr>
                  <tr><th scope="row">{t("Credit, year", "Kredi, yıllık")}</th><td>{rel(bankNow)}</td><td>{rel(nbNow)}</td></tr>
                  <tr><th scope="row">{t("Assets, year", "Aktif, yıllık")}</th><td>{rel(yoyAt(b.bank.assets, M))}</td><td>{rel(yoyAt(b.total.assets, M))}</td></tr>
                </tbody>
              </table>
              <p className={rs.sectionDescription} style={{ marginTop: 12, fontSize: 13 }}>{t("Year: change on a year earlier, in lira.", "Yıllık: bir yıl öncesine göre TL cinsinden değişim.")}</p>
            </SectorPanel>
          </SectorGrid>
        </SectorSection>

        <SectorSection id="growth" title={t("Are they gaining on banks?", "Bankalara yetişiyorlar mı?")}
          description={faster == null ? undefined : t(
            `The non-bank book grew ${pct(nbNow, 1)} over the year to ${month(M)} and bank loans ${pct(bankNow, 1)}, so banks are ${faster ? "losing" : "gaining"} share.`,
            `${month(M)} ile biten yılda banka dışı portföy ${pct(nbNow, 1)}, banka kredileri ${pct(bankNow, 1)} büyüdü; bankalar pay ${faster ? "kaybediyor" : "kazanıyor"}.`)}>
          <SectorGrid>
            <TimeSeriesChart
              series={{ [t("Non-bank lenders", "Banka dışı kuruluşlar")]: chartRows(nbYoy, "M"), [t("Banks", "Bankalar")]: chartRows(bankYoy, "M") }}
              title={t("Credit growth on a year earlier", "Yıllık kredi büyümesi")} description={t("Percent, in lira.", "Yüzde, TL cinsinden.")}
              source={both} yFormat="pct" decimals={1} height={300}
            />
            <TimeSeriesChart
              series={Object.fromEntries(SECTORS.map((s) => [s.label[l], chartRows(segments[s.code], "M")]))}
              title={t("Each sector's book against bank loans", "Her sektörün portföyünün banka kredilerine oranı")} description={t("Percent of bank loans.", "Banka kredilerinin yüzdesi.")}
              source={both} yFormat="pct" decimals={2} height={300}
            />
          </SectorGrid>
        </SectorSection>

        <SectorSection id="segments" title={t("Sector by sector", "Sektör sektör")}
          description={t(
            `Against bank loans of ${trn(bankBook)}.${up.length ? ` Gained over the year: ${lines(up)}.` : ""}${down.length ? ` Lost: ${lines(down)}.` : ""} Leasing competes with equipment and investment loans, factoring with working-capital loans, and financing companies with car and consumer loans.`,
            `Karşılaştırma ${trn(bankBook)} tutarındaki banka kredileriyle.${up.length ? ` Yıl içinde oranı artanlar: ${lines(up)}.` : ""}${down.length ? ` Azalanlar: ${lines(down)}.` : ""} Finansal kiralama makine ve yatırım kredileriyle, faktoring işletme sermayesi kredileriyle, finansman şirketleri taşıt ve ihtiyaç kredileriyle yarışır.`)}>
          <SectorGrid columns={1}>
            <SectorPanel title={t("Lending book against bank loans", "Kredi portföyünün banka kredilerine oranı")} description={month(M)}>
              <div className="overflow-x-auto">
                <table className={x.table}>
                  <thead><tr><th scope="col" /><th scope="col">{t("Book, ₺bn", "Portföy, milyar ₺")}</th><th scope="col">{t("Year", "Yıllık")}</th><th scope="col">{t("Of bank loans", "Banka kredilerine oranı")}</th><th scope="col">{t("A year earlier", "Bir yıl önce")}</th><th scope="col">{t("Change", "Fark")}</th></tr></thead>
                  <tbody>
                    {rows.map((r) => <tr key={r.code}><th scope="row">{r.label}</th><td>{n((r.book ?? NaN) / 1000)}</td><td>{rel(r.yoy)}</td><td>{pct(r.now)}</td><td>{pct(r.was)}</td><td>{pp(r.chg)}</td></tr>)}
                  </tbody>
                </table>
              </div>
            </SectorPanel>
          </SectorGrid>
        </SectorSection>

        <div className={x.tables}>
          <FullTable summary={t("What is covered", "Kapsam")}>
            <p>{t("The three sectors that stand in for bank credit. Asset-management companies are left out because they buy problem loans from banks instead of lending against them. Savings-finance companies are not in this BDDK bulletin.",
              "Banka kredisinin yerini tutabilen üç sektör. Varlık yönetim şirketleri dahil değildir; bankalarla kredi için yarışmaz, onlardan sorunlu kredi satın alırlar. Tasarruf finansman şirketleri bu BDDK bülteninde yer almaz.")}</p>
          </FullTable>
        </div>

        <ReportDirectory
          title={t("Related", "İlgili")}
          links={[
            { href: "/non-bank", title: t("Non-bank lenders", "Banka dışı finans"), description: t("Size and growth of each sector", "Her sektörün büyüklüğü ve büyümesi") },
            { href: "/credit", title: t("Credit", "Krediler"), description: t("The banks' own loan book", "Bankaların kendi kredi portföyü") },
            { href: "/funding", title: t("Funding and liquidity", "Fonlama ve likidite"), description: t("How banks pay for their lending", "Bankalar kredilerini nasıl fonluyor") },
          ]}
        />
        <SectorFooter />
      </div>
    </main>
  );
}
