/**
 * Balance of payments — TCMB's monthly BoP statistics, on the front frame.
 *
 * Opens with the economy frame (components/front/EconomyFrame): the 12-month
 * current account in dollars and as a share of GDP, the core balance without
 * gold and energy, and gross reserves. The body follows the account: what the
 * balance is made of, how it was financed, what foreign investors did
 * (monthly BoP and the weekly securities statistics, which lead it), and the
 * borrowing, trade-credit and deposit legs. Reserves themselves are read on
 * the overview (/economy#buffers), so they are not drawn twice.
 *
 * Data + derivations: app/lib/bop.ts (monthly flows, 12-month sums) and
 * app/lib/portfolio-flows.ts (weekly non-resident securities flows).
 */
import type { Metadata } from "next";
import { localizeMetadata } from "@/i18n/metadata";
import { getText } from "@/i18n/server";
import { getBopData } from "@/app/lib/bop";
import { getEconomyData } from "@/app/lib/economy";
import { getPortfolioFlowsData } from "@/app/lib/portfolio-flows";
import { readEconomyAsOf } from "@/app/lib/economy-asof";
import { asLocale, dayShort, monthLong } from "@/app/lib/findings";
import { fmtValue, toMacroPts } from "@/app/lib/macro";
import { EconomyFrame, parseEconomy } from "@/app/components/front/EconomyFrame";
import { ECONOMY } from "@/app/components/front/economy-pages";
import { FigureTable, FullTable, INK_LINE } from "@/app/components/front/economy-body";
import { ReportDirectory, SectorContents, SectorFooter, SectorGrid, SectorSection } from "@/app/components/sector-report";
import { GlobalRangeSelector } from "@/app/components/range-context";
import TimeSeriesChart from "@/app/components/TimeSeriesChart";
import BopFlowChart from "@/app/components/BopFlowChart";
import { ChartCard } from "@/app/components/ui/chart-card";
import fs from "@/app/components/front/front.module.css";
import rs from "@/app/components/sector-report.module.css";

export const dynamic = "force-dynamic";

const pageMetadata: Metadata = {
  title: "Turkey Balance of Payments — Current Account",
  description: "Türkiye's current account, how it is financed, foreign portfolio flows and external borrowing, from the CBRT's balance-of-payments statistics.",
  alternates: { canonical: "/economy/balance-of-payments" },
};

export async function generateMetadata(): Promise<Metadata> {
  return localizeMetadata(pageMetadata);
}

/** Labels of the summary table, in the order TCMB's release lists them. */
const TABLE_TR: Record<string, string> = {
  "Current account": "Cari işlemler dengesi",
  "Gold balance": "Altın dengesi",
  "Energy balance": "Enerji dengesi",
  "Core balance (ex gold & energy)": "Çekirdek denge (altın ve enerji hariç)",
  "Trade balance (goods)": "Dış ticaret dengesi (mal)",
  "Services balance": "Hizmetler dengesi",
  "Travel income (net)": "Seyahat geliri (net)",
  "Direct investment (net)": "Doğrudan yatırımlar (net)",
  "Portfolio investment (net)": "Portföy yatırımları (net)",
  "Other investment (net)": "Diğer yatırımlar (net)",
  "Net errors & omissions": "Net hata ve noksan",
  "Reserve assets": "Rezerv varlıklar",
};

export default async function BopPage({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const asof = await readEconomyAsOf(searchParams);
  const tx = await getText();
  const l = asLocale(tx.locale);
  const t = (en: string, tr: string) => (l === "tr" ? tr : en);
  const [d, e, pf, raw] = await Promise.all([getBopData(), getEconomyData(), getPortfolioFlowsData(), searchParams]);
  const spec = ECONOMY.bop;
  const view = parseEconomy(raw, spec, asof);
  const series = {
    ca12m: toMacroPts(e.ca12m, "M"),
    caGdp: toMacroPts(e.caPctGdp, "M"),
    caCore: toMacroPts(e.caExGoldEnergy12m, "M"),
    reserves: e.reserves.points.map((p) => ({ period: p.period, value: p.gross })),
  };
  const usd = (v: number | null | undefined) => fmtValue(v, "usdbn", 1, l);
  const coreNow = e.caExGoldEnergy12m.at(-1)?.value ?? null;
  const lastMonth = d.fdi12m.at(-1)?.period_date.slice(0, 7) ?? null;
  const fdiNow = d.fdi12m.at(-1)?.value ?? null, portNow = d.port12m.at(-1)?.value ?? null;
  const lastWeek = pf.flows.at(-1) ? String(pf.flows.at(-1)!.x).slice(0, 10) : null;
  const weekLabel = lastWeek ? dayShort(lastWeek, l) : pf.asOfLabel;
  const caMonth = e.ca12m.at(-1)?.period_date.slice(0, 7) ?? null;
  const m = (en: string, tr: string) => t(`USD bn, ${en}`, `Milyar ABD doları, ${tr}`);

  const sections = [
    { id: "current-account", label: t("The current account", "Cari denge") },
    { id: "financing", label: t("Financing", "Finansman") },
    { id: "portfolio", label: t("Foreign investors", "Yabancı yatırımcı") },
    { id: "borrowing", label: t("Borrowing and deposits", "Borçlanma ve mevduat") },
  ];
  const src = t("TCMB balance-of-payments statistics, via EVDS", "TCMB ödemeler dengesi istatistikleri, EVDS üzerinden");

  return (
    <main>
      <div className={fs.front} style={{ minHeight: 0 }}>
        <EconomyFrame spec={spec} series={series} l={l} view={view} />
      </div>
      <div data-sector-report data-chapter className={rs.report} style={{ minHeight: 0 }}>
        <SectorContents front={[{ id: "front-headline", label: t("Summary", "Özet") }]} sections={sections} controls={<GlobalRangeSelector compact />} />

        <SectorSection id="current-account" title={t("What the current account is made of", "Cari denge neyden oluşuyor")}
          description={coreNow != null ? t(`Without gold and energy the 12-month balance is ${usd(coreNow)}: the part that reflects the rest of the economy's demand for imports.`, `Altın ve enerji hariç 12 aylık denge ${usd(coreNow)}: ekonominin geri kalanının ithalat talebini yansıtan kısım.`) : undefined}>
          <SectorGrid>
            <TimeSeriesChart
              series={{
                [t("Current account", "Cari denge")]: d.s1["Current account"] ?? [],
                [t("Without energy", "Enerji hariç")]: d.s1["ex energy"] ?? [],
                [t("Without gold and energy", "Altın ve enerji hariç")]: d.s1["Core (ex gold & energy)"] ?? [],
              }}
              hero={t("Current account", "Cari denge")}
              title={t("Current account, last 12 months", "Cari denge, son 12 ay")}
              description={m("sum of the last 12 months.", "son 12 ayın toplamı.")}
              source={src} yFormat="raw" decimals={1} height={300}
            />
            <TimeSeriesChart
              series={{
                [t("Goods", "Mal ticareti")]: d.s2["Trade balance (goods)"] ?? [],
                [t("Travel", "Seyahat")]: d.s2["Net tourism (travel)"] ?? [],
              }}
              title={t("Goods deficit and travel surplus, last 12 months", "Mal açığı ve seyahat fazlası, son 12 ay")}
              description={m("sum of the last 12 months. Travel is foreign visitors' spending here less residents' spending abroad.", "son 12 ayın toplamı. Seyahat, yabancı ziyaretçilerin burada harcadığı eksi yerleşiklerin yurt dışında harcadığı.")}
              source={src} yFormat="raw" decimals={1} height={300}
            />
          </SectorGrid>
        </SectorSection>

        <SectorSection id="financing" title={t("How the account is financed", "Cari denge nasıl finanse ediliyor")}
          description={t("Every month the current account is matched by the financial account: net foreign investment, and what is left over shows up in reserves and in errors and omissions.", "Her ay cari dengenin karşılığı finans hesabındadır: net yabancı yatırım; kalan fark rezervlerde ve net hata-noksanda görünür.")}>
          <SectorGrid>
            <ChartCard title={t("Financing of the current account", "Cari dengenin finansmanı")}
              description={m("monthly. A current-account deficit shows as a negative bar.", "aylık. Cari açık eksi çubuk olarak görünür.")} source={src}>
              <BopFlowChart appearance="sector" respectRange grouped data={d.s10} unit=" bn" decimals={1} height={300}
                bars={[
                  { key: "need", label: t("Current account", "Cari denge") },
                  { key: "nfi", label: t("Net foreign investment", "Net yabancı yatırım") },
                ]}
                line={{ key: "resNeo", label: t("Reserves less errors and omissions", "Rezervler eksi net hata-noksan"), color: INK_LINE, dotted: true }} />
            </ChartCard>
            <ChartCard title={t("Money coming in, by type", "Gelen para, türüne göre")}
              description={m("monthly, liabilities taken on to non-residents.", "aylık, yurt dışı yerleşiklere karşı üstlenilen yükümlülükler.")} source={src}>
              <BopFlowChart appearance="sector" respectRange data={d.s3} unit=" bn" decimals={1} height={300}
                bars={[
                  { key: "fdi", label: t("Direct investment", "Doğrudan yatırım") },
                  { key: "portfolio", label: t("Portfolio", "Portföy") },
                  { key: "loans", label: t("Loans", "Krediler") },
                  { key: "trade", label: t("Trade credit", "Ticari kredi") },
                ]} />
            </ChartCard>
          </SectorGrid>
          <FullTable summary={t(`The account in one table${caMonth ? `, ${monthLong(caMonth, l)}` : ""}`, `Tek tabloda ödemeler dengesi${caMonth ? `, ${monthLong(caMonth, l)}` : ""}`)}>
            <FigureTable l={l} dp={0} corner={t("USD million", "Milyon ABD doları")}
              cols={[t("Month", "Ay"), t("12 months", "12 ay"), t("Month, a year earlier", "Ay, bir yıl önce"), t("12 months, a year earlier", "12 ay, bir yıl önce")]}
              rows={d.table.map((r) => ({ label: l === "tr" ? (TABLE_TR[r.label] ?? tx(r.label)) : r.label, values: r.cells, key: r.label === "Current account" }))} />
          </FullTable>
        </SectorSection>

        <SectorSection id="portfolio" title={t("What foreign investors did", "Yabancı yatırımcı ne yaptı")}
          description={fdiNow != null && portNow != null && lastMonth
            ? t(`In the 12 months to ${monthLong(lastMonth, l)} direct investment brought in ${usd(fdiNow)} and portfolio investment ${usd(portNow)}. The weekly securities figures below run ahead of the monthly account.`,
              `${monthLong(lastMonth, l)} itibarıyla son 12 ayda doğrudan yatırım ${usd(fdiNow)}, portföy yatırımı ${usd(portNow)} getirdi. Aşağıdaki haftalık menkul kıymet verileri aylık hesabın önünden gider.`)
            : undefined}>
          <SectorGrid>
            <ChartCard title={t("Direct investment", "Doğrudan yatırım")}
              description={m("monthly bars, with the 12-month sum on the right axis.", "aylık çubuklar; sağ eksende 12 aylık toplam.")} source={src}>
              <BopFlowChart appearance="sector" respectRange data={d.s4} unit=" bn" decimals={1} height={300}
                bars={[
                  { key: "realEstate", label: t("Real estate", "Gayrimenkul") },
                  { key: "other", label: t("Other", "Diğer") },
                ]}
                line={{ key: "twelveM", label: t("12-month sum", "12 aylık toplam"), color: INK_LINE, rightAxis: true }} />
            </ChartCard>
            <ChartCard title={t("Portfolio investment", "Portföy yatırımı")}
              description={m("monthly bars, with the 12-month sum on the right axis.", "aylık çubuklar; sağ eksende 12 aylık toplam.")} source={src}>
              <BopFlowChart appearance="sector" respectRange data={d.s5} unit=" bn" decimals={1} height={300}
                bars={[
                  { key: "equity", label: t("Equity and fund shares", "Hisse senedi ve fon payı") },
                  { key: "debt", label: t("Debt securities", "Borç senetleri") },
                ]}
                line={{ key: "twelveM", label: t("12-month sum", "12 aylık toplam"), color: INK_LINE, rightAxis: true }} />
            </ChartCard>
          </SectorGrid>
          <SectorGrid>
            <ChartCard title={t("Weekly net purchases by non-residents", "Yurt dışı yerleşiklerin haftalık net alımları")}
              description={t(`USD million, to the week of ${weekLabel}. Equities on Borsa İstanbul and government bonds.`, `Milyon ABD doları, ${weekLabel} haftasına kadar. Borsa İstanbul hisse senetleri ve devlet tahvilleri.`)}
              source={t("TCMB securities statistics, via EVDS", "TCMB menkul kıymet istatistikleri, EVDS üzerinden")}>
              <BopFlowChart appearance="sector" respectRange data={pf.flows} unit=" m" decimals={0} height={300}
                bars={[
                  { key: "equity", label: t("Equities", "Hisse senedi") },
                  { key: "bonds", label: t("Government bonds", "Devlet tahvili") },
                ]} />
            </ChartCard>
            <TimeSeriesChart
              series={pf.holdings}
              title={t("What non-residents hold (USD bn)", "Yabancıların elindeki stok (milyar ABD doları)")}
              description={t("The stock behind the weekly flow: what could be sold, not what was.", "Haftalık akımın arkasındaki stok: satılabilecek olan, satılan değil.")}
              source={t("TCMB securities statistics, via EVDS", "TCMB menkul kıymet istatistikleri, EVDS üzerinden")}
              yFormat="raw" decimals={1} height={300}
            />
          </SectorGrid>
        </SectorSection>

        <SectorSection id="borrowing" title={t("Borrowing, trade credit and deposits", "Borçlanma, ticari kredi ve mevduat")}
          description={t("The other investment legs: loans from abroad by who borrowed, trade credit, and currency and deposits held across the border. Errors and omissions are the flows the statistics cannot place.", "Diğer yatırım kalemleri: borçluya göre yurt dışından krediler, ticari kredi ve sınır ötesi tutulan efektif ve mevduat. Net hata-noksan, istatistiklerin yerini bulamadığı akımlardır.")}>
          <SectorGrid>
            <ChartCard title={t("Loans from abroad, by borrower", "Borçluya göre yurt dışından krediler")}
              description={m("monthly, net borrowing.", "aylık, net borçlanma.")} source={src}>
              <BopFlowChart appearance="sector" respectRange data={d.s6} unit=" bn" decimals={1} height={300}
                bars={[
                  { key: "banks", label: t("Banks", "Bankalar") },
                  { key: "gov", label: t("General government", "Genel yönetim") },
                  { key: "other", label: t("Other sectors", "Diğer sektörler") },
                ]} />
            </ChartCard>
            <TimeSeriesChart
              series={{
                [t("Residents' deposits abroad", "Yerleşiklerin yurt dışı mevduatı")]: d.s8["Net acquisition of assets"] ?? [],
                [t("Non-residents' deposits here", "Yurt dışı yerleşiklerin buradaki mevduatı")]: d.s8["Net incurrence of liabilities"] ?? [],
              }}
              title={t("Currency and deposits, last 12 months", "Efektif ve mevduat, son 12 ay")}
              description={m("sum of the last 12 months. Banks' deposits abroad are part of the first line.", "son 12 ayın toplamı. Bankaların yurt dışındaki mevduatı ilk çizgiye dahildir.")}
              source={src} yFormat="raw" decimals={1} height={300}
            />
          </SectorGrid>
          <SectorGrid>
            <TimeSeriesChart
              series={{ [t("Trade credit", "Ticari kredi")]: d.s7["Trade credits (net liab.)"] ?? [] }}
              title={t("Trade credit, last 12 months", "Ticari kredi, son 12 ay")}
              description={m("sum of the last 12 months, net credit taken from foreign suppliers.", "son 12 ayın toplamı, yabancı tedarikçilerden alınan net kredi.")}
              source={src} yFormat="raw" decimals={1} height={300}
            />
            <TimeSeriesChart
              series={{ [t("Net errors and omissions", "Net hata ve noksan")]: d.s9["Net errors & omissions"] ?? [] }}
              title={t("Net errors and omissions, last 12 months", "Net hata ve noksan, son 12 ay")}
              description={m("sum of the last 12 months. A positive figure is money that came in without a recorded source.", "son 12 ayın toplamı. Artı değer, kaydı bulunmayan bir kaynaktan gelen paradır.")}
              source={src} yFormat="raw" decimals={1} height={300}
            />
          </SectorGrid>
        </SectorSection>

        <ReportDirectory
          title={t("Related", "İlgili")}
          links={[
            { href: "/economy", title: t("Economy", "Ekonomi"), description: t("Reserves, the lira and the policy rate", "Rezervler, TL ve politika faizi") },
            { href: "/economy/foreign-trade", title: t("Foreign trade", "Dış ticaret"), description: t("Exports, imports and the goods gap", "İhracat, ithalat ve mal açığı") },
            { href: "/funding", title: t("Funding", "Fonlama"), description: t("Banks' borrowing abroad and their rollover", "Bankaların yurt dışı borçlanması ve çevirme oranı") },
          ]}
        />
        <SectorFooter />
      </div>
    </main>
  );
}
