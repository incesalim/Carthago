/**
 * Rates, on the front frame.
 *
 * Opens with the frame the economy section uses and six weekly measures from
 * lib/rates-measures; the body follows the money: the central bank's rate and
 * funding, how far it has reached bank pricing, the margin left between loans
 * and deposits, and the lira.
 *
 * No "Data as of" picker: it would add a URL per month per measure for
 * crawlers to walk. Cron-fed via scripts/refresh.py → src/scrapers/evds_scraper.py.
 */
import type { Metadata } from "next";
import { localizeMetadata } from "@/i18n/metadata";
import { getText } from "@/i18n/server";
import { evdsMulti } from "@/app/lib/metrics";
import { RATES_SPEC, weekSample } from "@/app/lib/rates-measures";
import { asLocale, dayShort, yearAgoIndex, type Pt } from "@/app/lib/findings";
import { fmtChange, fmtValue } from "@/app/lib/macro";
import { passThrough, policyCycle, sinceBase } from "@/app/lib/pass-through";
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
  title: "Turkish Banking — Interest Rates",
  description: "Lending and deposit interest rates in Türkiye's banking sector from CBRT and BDDK data.",
  alternates: { canonical: "/rates" },
};

export async function generateMetadata(): Promise<Metadata> {
  return localizeMetadata(pageMetadata);
}

type L2 = { en: string; tr: string };
type Group = readonly { code: string; label: L2 }[];

const CORRIDOR: Group = [
  { code: "TP.PY.P02.1H", label: { en: "Policy rate", tr: "Politika faizi" } },
  { code: "TP.PY.P02.ON", label: { en: "Overnight lending", tr: "Gecelik borç verme" } },
  { code: "TP.PY.P01.ON", label: { en: "Overnight borrowing", tr: "Gecelik borçlanma" } },
  { code: "TP.APIFON4", label: { en: "Funding cost", tr: "Fonlama maliyeti" } },
];
const FX: Group = [
  { code: "TP.DK.USD.A", label: { en: "Dollar", tr: "Dolar" } },
  { code: "TP.DK.EUR.A", label: { en: "Euro", tr: "Euro" } },
];
const STERIL: Group = [
  { code: "TP.APIFON2.IHA", label: { en: "Deposit auctions", tr: "Depo ihaleleri" } },
  { code: "TP.APIFON2.KOT", label: { en: "Overnight window", tr: "Kotasyon" } },
  { code: "TP.APIFON2.LIK", label: { en: "Liquidity bills", tr: "Likidite senetleri" } },
];
const LENDING: Group = [
  { code: "TP.KTFTUK", label: { en: "Consumer loans", tr: "Tüketici kredileri" } },
  { code: "TP.KTF17", label: { en: "Commercial loans", tr: "Ticari krediler" } },
  { code: "TP.KTF12", label: { en: "Housing loans", tr: "Konut kredileri" } },
  { code: "TP.TRY.MT06", label: { en: "Deposits", tr: "Mevduat" } },
];
/** Shortest maturity first. */
const MATURITY: Group = [
  { code: "TP.TRY.MT01", label: { en: "Up to 1 month", tr: "1 aya kadar" } },
  { code: "TP.TRY.MT02", label: { en: "1–3 months", tr: "1–3 ay" } },
  { code: "TP.TRY.MT03", label: { en: "3–6 months", tr: "3–6 ay" } },
  { code: "TP.TRY.MT04", label: { en: "6–12 months", tr: "6–12 ay" } },
  { code: "TP.TRY.MT05", label: { en: "Over 12 months", tr: "12 aydan uzun" } },
];
/** The bank rates the pass-through compares with the policy rate. */
const PASS: Record<string, { code: string; label: L2 }> = {
  DEP: { code: "TP.TRY.MT06", label: { en: "Deposits", tr: "Mevduat" } },
  COM: { code: "TP.KTF17", label: { en: "Commercial loans", tr: "Ticari krediler" } },
  CON: { code: "TP.KTFTUK", label: { en: "Consumer loans", tr: "Tüketici kredileri" } },
  HOU: { code: "TP.KTF12", label: { en: "Housing loans", tr: "Konut kredileri" } },
};
const CODES = [...new Set([
  ...[CORRIDOR, FX, STERIL, LENDING, MATURITY].flat().map((s) => s.code),
  "TP.KTF18", "TP.KTF17.USD", "TP.USD.MT06", "TP.KTF17.EUR", "TP.EUR.MT06",
])];

export default async function RatesPage({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const tx = await getText();
  const l = asLocale(tx.locale);
  const t = (en: string, tr: string) => (l === "tr" ? tr : en);
  const [data, raw] = await Promise.all([evdsMulti(CODES, 5), searchParams]);
  const view = parseEconomy(raw, RATES_SPEC, null);

  const pts = (code: string) => (data[code] ?? []).filter((r) => r.value != null).map((r) => ({ period: r.period_date, value: r.value }));
  const chart = (s: { period: string; value: number }[]) => s.map((r) => ({ period_date: r.period, value: r.value }));
  // The sterilization series are published in million TL.
  const billions = (group: Group) => Object.fromEntries(group.map((s) => [s.label[l], chart(pts(s.code).map((r) => ({ ...r, value: r.value / 1000 })))]));
  const lines = (group: Group) => Object.fromEntries(group.map((s) => [s.label[l], data[s.code] ?? []]));
  /** Loan rate minus deposit rate on the weeks both were published. */
  const spread = (loan: string, deposit: string) => {
    const dep = new Map(pts(deposit).map((r) => [r.period, r.value]));
    return pts(loan).flatMap((r) => { const d = dep.get(r.period); return d == null ? [] : [{ period: r.period, value: r.value - d }]; });
  };

  // ── formatting ──
  const pct = (v: number | null | undefined, dp = 2) => fmtValue(v, "pct", dp, l);
  const pp = (v: number | null | undefined, dp = 2) => fmtChange(v, "pct", dp, l);
  const nr = (v: number) => num(v, 2, l);
  const points = (v: number) => nr(Math.abs(v));
  const day = (p: string | null | undefined) => (p ? dayShort(p, l) : "—");

  // ── the six measures ──
  const policyD = pts("TP.PY.P02.1H"), tl = spread("TP.KTF18", "TP.TRY.MT06");
  const usdSpread = spread("TP.KTF17.USD", "TP.USD.MT06"), eurSpread = spread("TP.KTF17.EUR", "TP.EUR.MT06");
  const series: Record<string, Pt[]> = {
    policy: weekSample(policyD), funding: weekSample(pts("TP.APIFON4")), deposit: pts("TP.TRY.MT06"),
    loan: pts("TP.KTF17"), spread: tl, usd: weekSample(pts("TP.DK.USD.A")),
  };
  const now = (code: string) => pts(code).at(-1);
  const policyNow = now("TP.PY.P02.1H"), fundNow = now("TP.APIFON4"), lendNow = now("TP.PY.P02.ON"), borrowNow = now("TP.PY.P01.ON");
  const gap = fundNow && policyNow ? fundNow.value - policyNow.value : null;

  // ── pass-through: the current policy cycle, found from the series ──
  // Base = the policy rate just before the cycle's first move; each bank rate's
  // change since then against the policy rate's (lib/pass-through.ts).
  const cycle = policyCycle(policyD);
  const passSeries = Object.fromEntries(Object.entries(PASS).map(([k, r]) => [k, pts(r.code)]));
  const pass = cycle ? passThrough(cycle, passSeries) : [];
  const passRows = cycle ? sinceBase(cycle, policyD, passSeries) : [];
  const passLine = (k: string) => passRows.flatMap((r) => (r.bank_type_code === k && r.value != null ? [{ period_date: r.period, value: r.value }] : []));
  const move = cycle ? cycle.latest.value - cycle.base.value : null;
  const base = day(cycle?.base.period);
  const max = Math.max(100, ...pass.map((r) => Math.abs(r.ratio)));
  const most = pass.length ? pass.reduce((a, b) => (b.ratio > a.ratio ? b : a)) : null;
  const least = pass.length ? pass.reduce((a, b) => (b.ratio < a.ratio ? b : a)) : null;

  // ── a year earlier, for the table ──
  const tableRows = [
    ...LENDING.map((s) => ({ code: s.code, label: s.label[l] })),
    ...MATURITY.map((s) => ({ code: s.code, label: t(`Deposits, ${s.label.en.toLowerCase()}`, `Mevduat, ${s.label.tr}`) })),
  ].map((s) => {
    const p = pts(s.code), last = p.at(-1), yi = yearAgoIndex(p, p.length - 1, "W"), was = yi < 0 ? null : p[yi];
    return { ...s, last, was, chg: last && was ? last.value - was.value : null };
  });

  const tcmb = t("TCMB, via EVDS", "TCMB, EVDS üzerinden");
  const survey = t("TCMB weekly bank rate survey, via EVDS", "TCMB haftalık banka faizleri, EVDS üzerinden");
  const tlNow = tl.at(-1), usdNow = usdSpread.at(-1), eurNow = eurSpread.at(-1);
  const sections = [
    { id: "policy", label: t("Policy and funding", "Politika ve fonlama") }, { id: "transmission", label: t("Pass-through", "Aktarım") },
    { id: "spreads", label: t("Spreads", "Faiz farkları") }, { id: "lira", label: t("The lira", "Türk lirası") },
  ];

  return (
    <main>
      <div className={fs.front} style={{ minHeight: 0 }}>
        <EconomyFrame spec={RATES_SPEC} series={series} l={l} view={view} />
      </div>
      <div data-sector-report data-chapter className={rs.report} style={{ minHeight: 0 }}>
        <SectorContents front={[{ id: "front-headline", label: t("Summary", "Özet") }]} sections={sections} controls={<GlobalRangeSelector compact />} />

        <SectorSection id="policy" title={t("What the central bank charges", "Merkez bankasının faizi")}
          description={gap != null && lendNow && borrowNow && t(
            `Banks pay the central bank ${pct(fundNow?.value)} on average, ${Math.abs(gap) < 0.05 ? "in line with the policy rate" : `${points(gap)} points ${gap > 0 ? "above" : "below"} the policy rate`}. The overnight corridor runs from ${pct(borrowNow.value)} to ${pct(lendNow.value)}.`,
            `Bankalar merkez bankasına ortalama ${pct(fundNow?.value)} ödüyor; ${Math.abs(gap) < 0.05 ? "bu, politika faiziyle aynı düzeyde" : `bu, politika faizinin ${points(gap)} puan ${gap > 0 ? "üstünde" : "altında"}`}. Gecelik faiz koridoru ${pct(borrowNow.value)} ile ${pct(lendNow.value)} arasında.`)}>
          <SectorGrid>
            <TimeSeriesChart
              series={lines(CORRIDOR)} title={t("Policy rate, corridor and funding cost", "Politika faizi, koridor ve fonlama maliyeti")}
              description={t("Percent, daily.", "Yüzde, günlük.")} source={tcmb} yFormat="pct" decimals={2} height={300}
            />
            <TimeSeriesChart
              series={billions(STERIL)} title={t("Lira the central bank takes back", "Merkez bankasının çektiği lira")}
              description={t("₺ billion, daily, by channel.", "Milyar ₺, günlük, kanala göre.")} source={tcmb} yFormat="raw" decimals={0} height={300}
            />
          </SectorGrid>
        </SectorSection>

        <SectorSection id="transmission" title={t("How far it has reached bank rates", "Banka faizlerine ne kadar yansıdı")}
          description={cycle && move != null && most && least && most !== least && t(
            `The policy rate has ${move < 0 ? "fallen" : "risen"} ${points(move)} points since ${base}, in ${cycle.moves} ${cycle.moves === 1 ? "step" : "steps"}. ${PASS[most.key].label.en} followed the most and ${PASS[least.key].label.en.toLowerCase()} the least.`,
            `Politika faizi ${base} tarihinden bu yana ${cycle.moves} adımda ${points(move)} puan ${move < 0 ? "indi" : "arttı"}. En çok izleyen ${PASS[most.key].label.tr.toLocaleLowerCase("tr")}, en az izleyen ${PASS[least.key].label.tr.toLocaleLowerCase("tr")} oldu.`)}>
          {cycle && move != null && pass.length > 0 && (
            <SectorGrid ratio="wide-left">
              <TimeSeriesChart
                series={{ [t("Policy rate", "Politika faizi")]: passLine("POLICY"), ...Object.fromEntries(Object.entries(PASS).map(([k, r]) => [r.label[l], passLine(k)])) }}
                title={t(`Change since ${base}`, `${base} tarihinden bu yana değişim`)}
                description={t("Percentage points, each rate against its own level when the cycle began.", "Yüzde puan; her faiz, döngünün başındaki kendi düzeyine göre.")}
                source={survey} yFormat="raw" decimals={2} hero={t("Policy rate", "Politika faizi")} height={300}
              />
              <SectorPanel
                title={cycle.direction < 0 ? t("Share of the cut passed on", "İndirimin yansıyan kısmı") : t("Share of the rise passed on", "Artışın yansıyan kısmı")}
                description={t("Each bank rate's change as a share of the policy rate's.", "Her banka faizindeki değişimin, politika faizindeki değişime oranı.")}
              >
                <div className="mt-3 flex flex-col gap-5" role="list">
                  {pass.map((r) => (
                    <div key={r.key} role="listitem" className="text-[14px]">
                      <div className="flex items-baseline justify-between gap-3">
                        <span className="text-foreground">{PASS[r.key].label[l]}</span>
                        <span className="tabular-nums text-foreground">
                          <b className="font-semibold">{pct(r.ratio, 0)}</b>
                          <span className="ml-2 text-[13px] text-muted-foreground">{pp(r.delta)}</span>
                        </span>
                      </div>
                      <div className="relative mt-1.5 h-2.5 rounded-sm bg-[var(--muted)]">
                        <div className="absolute inset-y-0 left-0 rounded-sm bg-[var(--data)]" style={{ width: `${(Math.max(0, r.ratio) / max) * 100}%` }} />
                        <div className="absolute -inset-y-1 w-px bg-foreground" style={{ left: `${(100 / max) * 100}%` }} aria-hidden />
                      </div>
                    </div>
                  ))}
                </div>
                <p className="mt-5 text-[13px] leading-snug text-muted-foreground">
                  {t("The line marks 100%: the bank rate has moved as far as the policy rate. A share below zero means it moved the other way.",
                    "Çizgi %100'ü gösterir: banka faizi politika faizi kadar değişmiştir. Sıfırın altı, ters yönde değiştiği anlamına gelir.")}
                </p>
              </SectorPanel>
            </SectorGrid>
          )}
          <SectorGrid>
            <TimeSeriesChart
              series={lines(LENDING)} title={t("Loan and deposit rates", "Kredi ve mevduat faizleri")}
              description={t("Percent, new lira business in the week.", "Yüzde, hafta içinde açılan TL işlemler.")} source={survey} yFormat="pct" decimals={2} height={300}
            />
            <TimeSeriesChart
              series={lines(MATURITY)} title={t("Deposit rates by maturity", "Vadeye göre mevduat faizleri")}
              description={t("Percent, new lira deposits in the week.", "Yüzde, hafta içinde açılan TL mevduat.")} source={survey} yFormat="pct" decimals={2} height={300}
            />
          </SectorGrid>
        </SectorSection>

        <SectorSection id="spreads" title={t("What is left between the two", "İkisi arasında kalan")}
          description={tlNow && t(
            `In lira, new commercial loans earned ${points(tlNow.value)} points ${tlNow.value >= 0 ? "more" : "less"} than new deposits cost in the week to ${day(tlNow.period)}.${usdNow && eurNow ? ` In foreign currency the gap was ${nr(usdNow.value)} points in dollars and ${nr(eurNow.value)} in euros.` : ""}`,
            `${day(tlNow.period)} haftasında yeni ticari kredilerin TL faizi, yeni mevduatın faizinden ${points(tlNow.value)} puan ${tlNow.value >= 0 ? "yüksekti" : "düşüktü"}.${usdNow && eurNow ? ` Yabancı parada fark dolarda ${nr(usdNow.value)}, euroda ${nr(eurNow.value)} puandı.` : ""}`)}>
          <SectorGrid>
            <TimeSeriesChart
              series={{ [t("Commercial loans less deposits", "Ticari kredi eksi mevduat")]: chart(tl) }}
              title={t("Lira: loan rate less deposit rate", "TL: kredi faizi eksi mevduat faizi")}
              description={t("Points. Overdraft accounts and corporate cards excluded.", "Puan. Kredili mevduat hesabı ve kurumsal kartlar hariç.")}
              source={survey} yFormat="raw" decimals={2} height={300}
            />
            <TimeSeriesChart
              series={{ [t("Dollar", "Dolar")]: chart(usdSpread), [t("Euro", "Euro")]: chart(eurSpread) }}
              title={t("Foreign currency: the same gap", "Yabancı para: aynı fark")}
              description={t("Points, commercial loans less deposits in each currency.", "Puan, her para biriminde ticari kredi eksi mevduat.")}
              source={survey} yFormat="raw" decimals={2} height={300}
            />
          </SectorGrid>
        </SectorSection>

        <SectorSection id="lira" title={t("The lira", "Türk lirası")}
          description={t("Central bank buying rates for the dollar and the euro. A rising line is a weaker lira.", "Merkez bankasının dolar ve euro alış kurları. Yükselen çizgi, değer kaybeden liradır.")}>
          <SectorGrid columns={1}>
            <TimeSeriesChart
              series={lines(FX)} title={t("Lira per dollar and per euro", "Dolar ve euro kuru")}
              description={t("₺, daily.", "₺, günlük.")} source={tcmb} yFormat="fx" decimals={2} height={300}
            />
          </SectorGrid>
        </SectorSection>

        <div className={x.tables}>
          <FullTable summary={t("Loan and deposit rates against a year earlier", "Kredi ve mevduat faizleri, bir yıl öncesiyle")}>
            <div className="overflow-x-auto">
              <table className={x.table}>
                <thead><tr><th scope="col" /><th scope="col">{t("Latest", "Son")}</th><th scope="col">{t("A year earlier", "Bir yıl önce")}</th><th scope="col">{t("Change", "Değişim")}</th></tr></thead>
                <tbody>{tableRows.map((r) => <tr key={r.code}><th scope="row">{r.label}</th><td>{pct(r.last?.value)}</td><td>{pct(r.was?.value)}</td><td>{pp(r.chg)}</td></tr>)}</tbody>
              </table>
            </div>
            <p>{t(`New lira business, week to ${day(tableRows[0]?.last?.period)}. Source: TCMB.`, `Yeni TL işlemler, ${day(tableRows[0]?.last?.period)} haftası. Kaynak: TCMB.`)}</p>
          </FullTable>
        </div>

        <ReportDirectory
          title={t("Related", "İlgili")}
          links={[
            { href: "/funding", title: t("Funding and liquidity", "Fonlama ve likidite"), description: t("Deposits, liquidity and market risk", "Mevduat, likidite ve piyasa riski") },
            { href: "/credit", title: t("Credit", "Krediler"), description: t("Loan growth, mix and FX share", "Kredi büyümesi, bileşimi ve YP payı") },
            { href: "/economy", title: t("Economy", "Ekonomi"), description: t("Growth, inflation and the external balance", "Büyüme, enflasyon ve dış denge") },
          ]}
        />
        <SectorFooter />
      </div>
    </main>
  );
}
