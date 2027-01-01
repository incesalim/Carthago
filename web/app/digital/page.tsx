/**
 * Digital banking, on the front frame.
 *
 * Opens with the frame the economy section uses (components/front/EconomyFrame)
 * and six measures from lib/digital-measures. The body follows the questions a
 * bank reader asks: which channel customers use and who moves the money, what
 * they do there once inflation is taken out, how much credit starts there, how
 * new customers arrive, who they are, and how participation banks compare.
 *
 * Sources: TBB's quarterly digital statistics (lib/digital), its monthly
 * acquisition report (lib/acquisition) and TKBB's Veri Peteği (lib/tkbb).
 * All sector totals; neither association publishes bank-level figures. Growth
 * in lira is always shown against consumer prices (lib/digital-math).
 *
 * There is no "Data as of" picker: it would add a URL per month per measure,
 * and these statistics are revised in place, so an old view would not be what
 * was published then.
 */
import type { Metadata } from "next";
import { localizeMetadata } from "@/i18n/metadata";
import { getText } from "@/i18n/server";
import { digitalBook, AGE_GROUPS, AGE_LABELS } from "@/app/lib/digital";
import { acquisitionBook, REMOTE_METHODS, type AcquisitionEntity } from "@/app/lib/acquisition";
import { tkbbBook } from "@/app/lib/tkbb";
import { DIGITAL_SPEC } from "@/app/lib/digital-measures";
import {
  addMonths, at, chartRows, constantPrices, lastPeriod, perSeries, quarterDelta, realYoyAt, realYoySeries, shareOf, shareSeries,
  sumSeries, trailing, windowTotals, yoyAt,
} from "@/app/lib/digital-math";
import { evdsSeries } from "@/app/lib/metrics";
import { asLocale, monthLong, monthShort, type Pt } from "@/app/lib/findings";
import { fmtChange, fmtValue, periodLongM, periodShortM, toMacroPts } from "@/app/lib/macro";
import { EconomyFrame, parseEconomy } from "@/app/components/front/EconomyFrame";
import { MacroBars } from "@/app/components/front/MacroBars";
import { FullTable, num } from "@/app/components/front/economy-body";
import { ReportDirectory, SectorContents, SectorFooter, SectorGrid, SectorPanel, SectorSection } from "@/app/components/sector-report";
import { GlobalRangeSelector } from "@/app/components/range-context";
import TimeSeriesChart from "@/app/components/TimeSeriesChart";
import fs from "@/app/components/front/front.module.css";
import rs from "@/app/components/sector-report.module.css";
import x from "@/app/economy/economy-body.module.css";

export const dynamic = "force-dynamic";

const pageMetadata: Metadata = {
  title: "Turkish Digital & Mobile Banking",
  description: "Digital, internet and mobile banking adoption in Türkiye — active users and remote vs branch acquisition from TBB data.",
  alternates: { canonical: "/digital" },
};

export async function generateMetadata(): Promise<Metadata> {
  return localizeMetadata(pageMetadata);
}

/** 'YYYY-MM' quarter end → the frame's 'YYYYQn'. */
const quarterOf = (p: string) => `${p.slice(0, 4)}Q${Math.ceil(Number(p.slice(5, 7)) / 3)}`;
const quarterPts = (pts: Pt[]) => toMacroPts(pts.map((p) => ({ period_date: p.period, value: p.value })), "Q");
/** The same quarter in the first year of data and every three years, ending at the latest. */
function selectedQuarters(pts: Pt[], latest: string | null): string[] {
  if (!latest) return [];
  const all = new Set(pts.filter((p) => p.value != null).map((p) => p.period));
  return [-108, -72, -36, 0].map((d) => addMonths(latest, d)).filter((p) => all.has(p));
}

export default async function DigitalPage({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const tx = await getText();
  const l = asLocale(tx.locale);
  const t = (en: string, tr: string) => (l === "tr" ? tr : en);
  const [b, acq, part, cpiRows, raw] = await Promise.all([digitalBook(), acquisitionBook(), tkbbBook(), evdsSeries("TP.TUKFIY2025.GENEL", 10), searchParams]);
  const cpi = new Map(cpiRows.map((r) => [r.period_date.slice(0, 7), r.value]));
  const view = parseEconomy(raw, DIGITAL_SPEC, null);

  // ── formatting ──
  const pct = (v: number | null, dp = 1) => fmtValue(v, "pct", dp, l);
  const chg = (v: number | null, dp = 1) => fmtChange(v, "count", dp, l); // a signed percent
  const n = (v: number | null, dp = 0) => num(v, dp, l);
  const mn = (v: number | null, dp = 1) => (v == null ? "—" : `${n(v, dp)} ${t("million", "milyon")}`);
  const q = (p: string | null) => (p ? periodLongM(quarterOf(p), "Q", l) : "—");
  const qs = (p: string | null) => (p ? periodShortM(quarterOf(p), "Q", l) : "—");
  /** "rose 27.3%" / "%27,3 arttı", by sign. */
  const moved = (v: number | null) => (v == null ? t("has no comparison", "karşılaştırılamıyor")
    : l === "tr" ? `${pct(Math.abs(v))} ${v < 0 ? "azaldı" : "arttı"}` : `${v < 0 ? "fell" : "rose"} ${pct(Math.abs(v))}`);
  const S = {
    tbb: t("TBB, digital banking statistics", "TBB, dijital bankacılık istatistikleri"), tbbAcq: t("TBB, customer acquisition statistics", "TBB, müşteri edinimi istatistikleri"),
    tbbCpi: t("TBB; TÜİK consumer prices; Carthago calculation", "TBB; TÜİK tüketici fiyatları; Carthago hesabı") };

  // ── customers ──
  const Q = lastPeriod(b.mobActive), YA = Q ? addMonths(Q, -12) : null;
  const individuals = sumSeries(b.indMobileOnly, b.indBoth, b.indInternetOnly);
  const mobileOnlyShare = perSeries(b.indMobileOnly, individuals, 100);
  const mix = [
    { label: t("Mobile only", "Yalnızca mobil"), pts: b.indMobileOnly },
    { label: t("Both", "İkisi birden"), pts: b.indBoth },
    { label: t("Internet only", "Yalnızca internet"), pts: b.indInternetOnly },
  ];
  const mixCols = selectedQuarters(individuals, Q);
  const firstQ = mobileOnlyShare.find((p) => p.value != null)?.period ?? null;

  // ── mobile and internet side by side ──
  const avgMob = perSeries(b.mobTransferV, b.mobTransferN, 1000), avgInt = perSeries(b.intTransferV, b.intTransferN, 1000); // ₺bn ÷ mn → ₺
  const corpMob = perSeries(b.mobCorpTransferV, b.mobTransferV, 100), corpInt = perSeries(b.intCorpTransferV, b.intTransferV, 100);
  const sides: [string, string, string][] = [
    [t("Active customers, million", "Aktif müşteri, milyon"), n(at(b.mobActive, Q), 1), n(at(b.intActive, Q), 1)],
    [t("Transfers, million", "Transfer sayısı, milyon"), n(at(b.mobTransferN, Q)), n(at(b.intTransferN, Q))],
    [t("Transfer value, ₺ trillion", "Transfer tutarı, trilyon ₺"), n((at(b.mobTransferV, Q) ?? NaN) / 1000, 1), n((at(b.intTransferV, Q) ?? NaN) / 1000, 1)],
    [t("Average transfer, ₺", "Ortalama transfer, ₺"), n(at(avgMob, Q)), n(at(avgInt, Q))],
    [t("Companies' share of the value", "Tutarda şirketlerin payı"), pct(at(corpMob, Q)), pct(at(corpInt, Q))],
  ];
  const intShareNow = shareOf(at(b.intTransferV, Q), at(b.mobTransferV, Q));

  // ── transactions ──
  const TQ = lastPeriod(b.mobTransferV);
  const nomV = yoyAt(b.mobTransferV, TQ), realV = realYoyAt(b.mobTransferV, cpi, TQ), cntV = yoyAt(b.mobTransferN, TQ);
  const realAvg = realYoyAt(avgMob, cpi, TQ);
  const mobConst = constantPrices(b.mobTransferV, cpi, TQ), intConst = constantPrices(b.intTransferV, cpi, TQ);
  const trn = (pts: Pt[]) => pts.map((p) => ({ period: p.period, value: p.value == null ? null : p.value / 1000 }));
  const done = [
    { label: t("Money transfers", "Para transferi"), v: b.mobTransferV, c: b.mobTransferN, i: b.intTransferV },
    { label: t("Investment, deposits and FX", "Yatırım, mevduat ve döviz"), v: b.mobInvestV, c: b.mobInvestN, i: b.intInvestV },
    { label: t("Card debt and cash advances", "Kart borcu ve nakit avans"), v: b.mobCardV, c: b.mobCardN, i: b.intCardV },
    { label: t("Bills, taxes, loan and other payments", "Fatura, vergi, kredi ve diğer ödemeler"), v: b.mobPaymentV, c: b.mobPaymentN, i: b.intPaymentV },
    { label: t("Other financial transactions", "Diğer finansal işlemler"), v: b.mobOtherV, c: b.mobOtherN, i: b.intOtherV },
  ].map((r) => ({
    ...r, now: at(r.v, TQ), cnt: at(r.c, TQ), yoy: yoyAt(r.v, TQ), real: realYoyAt(r.v, cpi, TQ),
    avg: at(perSeries(r.v, r.c, 1000), TQ), share: shareOf(at(r.v, TQ), at(r.i, TQ)),
  })).sort((a, z) => (z.now ?? -1) - (a.now ?? -1));
  const phone = at(b.mobPhonePayN, TQ), bills = at(b.mobBillN, TQ), phoneYoy = yoyAt(b.mobPhonePayN, TQ);

  // ── credit ──
  const CQ = lastPeriod(b.mobInstantV);
  const instAvg = perSeries(b.mobInstantV, b.mobInstantN, 1000);
  const instConst = constantPrices(b.mobInstantV, cpi, CQ);

  // ── acquisition ──
  const ind = acq.individual;
  const branch3 = trailing(ind, ["branch"]), remote3 = trailing(ind, REMOTE_METHODS), bulk3 = trailing(ind, ["bulk"]);
  const remoteShare = shareSeries(remote3, branch3);
  const pRemoteShare = shareSeries(trailing(part.monthly, ["remote"]), trailing(part.monthly, ["branch"]));
  const M = lastPeriod(remoteShare), MA = M ? addMonths(M, -12) : null;
  const th = (pts: Pt[]) => pts.map((p) => ({ period: p.period, value: p.value == null ? null : p.value / 1000 }));
  const years = M ? [-36, -24, -12, 0].map((d) => addMonths(M, d)).map((p) => ({ p, w: windowTotals(ind, p, 12) })).filter((r) => r.w) : [];
  const methods = [
    ["branch", t("Branch", "Şube")], ["remote_rep", t("Video call", "Görüntülü görüşme")], ["remote_courier", t("Courier", "Kurye")], ["bulk", t("Bulk (payroll, institutions)", "Toplu (maaş, kurum)")],
  ] as const;
  const remoteOf = (w: Record<string, number> | null | undefined) => (w ? REMOTE_METHODS.reduce((s, k) => s + (w[k] ?? 0), 0) : null);
  const wShare = (w: Record<string, number> | null | undefined) => shareOf(remoteOf(w), w?.branch);
  const kinds: { e: AcquisitionEntity; label: string }[] = [
    { e: "individual", label: t("Individuals", "Bireyler") }, { e: "merchant", label: t("Sole traders", "Gerçek kişi tacirler") }, { e: "legal", label: t("Companies", "Tüzel kişiler") },
  ];
  const byKind = kinds.map((k) => ({ ...k, w: M ? windowTotals(acq[k.e], M, 12) : null, y: MA ? windowTotals(acq[k.e], MA, 12) : null }));

  // ── who ──
  const women = perSeries(b.women, sumSeries(b.women, b.men), 100);
  const WQ = lastPeriod(women);
  const age = (g: (typeof AGE_GROUPS)[number]) => b[`age_${g}`];
  const ages = sumSeries(...AGE_GROUPS.map(age));
  const olderShare = perSeries(sumSeries(age("56_65"), age("66")), ages, 100);
  const ageCols = selectedQuarters(ages, WQ);

  // ── participation ──
  const P = part.quarterly;
  const PQ = lastPeriod(P.active);
  const pShare = shareSeries(P.active, b.allActive);
  const bTransferN = sumSeries(b.mobTransferN, b.intTransferN);
  const provTotal = at(P.active, PQ), topProv = part.provinces[0];
  const compare: [string, string, string][] = [
    [t("Active digital customers, million", "Aktif dijital müşteri, milyon"), n(at(P.active, PQ), 1), n(at(b.allActive, PQ), 1)],
    [t("Change on a year earlier", "Yıllık değişim"), chg(yoyAt(P.active, PQ)), chg(yoyAt(b.allActive, PQ))],
    [t("Mobile only", "Yalnızca mobil kullanan"), pct(at(perSeries(P.mobileOnly, P.active, 100), PQ)), pct(at(perSeries(b.allMobileOnly, b.allActive, 100), PQ))],
    [t("Mobile and internet", "Mobil ve internet birlikte"), pct(at(perSeries(P.both, P.active, 100), PQ)), pct(at(perSeries(b.allBoth, b.allActive, 100), PQ))],
    [t("Internet only", "Yalnızca internet kullanan"), pct(at(perSeries(P.internetOnly, P.active, 100), PQ)), pct(at(perSeries(b.allInternetOnly, b.allActive, 100), PQ))],
    [t("Transfers in the quarter, million", "Çeyrekte transfer, milyon"), n(at(P.transferN, PQ)), n(at(bTransferN, PQ))],
    [t("Transfers per active customer, quarter", "Aktif müşteri başına transfer, çeyrek"), n(at(perSeries(P.transferN, P.active), PQ), 1), n(at(perSeries(bTransferN, b.allActive), PQ), 1)],
    [t("New customers acquired remotely", "Yeni müşteride uzaktan edinim"), pct(at(pRemoteShare, lastPeriod(pRemoteShare))), pct(at(remoteShare, M))],
  ];

  const series = {
    mobile: quarterPts(b.mobActive), transfers: quarterPts(b.mobTransferN), realTransfers: quarterPts(realYoySeries(b.mobTransferV, cpi)),
    phonePayments: quarterPts(b.mobPhonePayN), remote: remoteShare, participation: quarterPts(pShare),
  };

  const sections = [
    { id: "channels", label: t("Channels", "Kanallar") },
    { id: "transactions", label: t("Transactions", "İşlemler") },
    { id: "credit", label: t("Credit", "Kredi") },
    { id: "acquisition", label: t("New customers", "Yeni müşteriler") },
    { id: "who", label: t("Age and gender", "Yaş ve cinsiyet") },
    { id: "participation", label: t("Participation banks", "Katılım bankaları") },
  ];
  const L = {
    mobile: t("Mobile banking", "Mobil bankacılık"), internet: t("Internet banking", "İnternet bankacılığı"),
    branch: t("Branch", "Şube"), remote: t("Video call or courier", "Görüntülü görüşme veya kurye"), bulk: t("Bulk (payroll, institutions)", "Toplu (maaş, kurum)"),
    part: t("Participation banks", "Katılım bankaları"), banks: t("Other banks (TBB)", "Diğer bankalar (TBB)"),
  };
  const constNote = t(`₺ trillion per quarter, in ${q(TQ)} prices.`, `Çeyrekte trilyon ₺, ${q(TQ)} fiyatlarıyla.`);
  const history = b.mobActive.map((p) => p.period).slice(-20).reverse();
  const netMob = quarterDelta(b.mobRegistered);
  const quarterly: [string, Pt[], number][] = [
    [t("Mobile, active (mn)", "Mobil, aktif (mn)"), b.mobActive, 1], [t("Internet, active (mn)", "İnternet, aktif (mn)"), b.intActive, 1],
    [t("Mobile, registered (mn)", "Mobil, kayıtlı (mn)"), b.mobRegistered, 1], [t("Net new registered (mn)", "Net yeni kayıtlı (mn)"), netMob, 1], [t("Internet, registered (mn)", "İnternet, kayıtlı (mn)"), b.intRegistered, 1],
    [t("Mobile transfers (mn)", "Mobil transfer (mn)"), b.mobTransferN, 0], [t("Mobile transfers (₺bn)", "Mobil transfer (mr ₺)"), b.mobTransferV, 0],
    [t("Internet transfers (mn)", "İnternet transfer (mn)"), b.intTransferN, 1], [t("Internet transfers (₺bn)", "İnternet transfer (mr ₺)"), b.intTransferV, 0],
    [t("Bills, mobile (mn)", "Fatura, mobil (mn)"), b.mobBillN, 1], [t("Bills, internet (mn)", "Fatura, internet (mn)"), b.intBillN, 1],
    [t("Loan applications (mn)", "Kredi başvurusu (mn)"), b.mobLoanApps, 1], [t("Card applications (mn)", "Kart başvurusu (mn)"), b.mobCardApps, 1],
    [t("Instant loans (mn)", "Anlık kredi (mn)"), b.mobInstantN, 1], [t("Instant loans (₺bn)", "Anlık kredi (mr ₺)"), b.mobInstantV, 0],
  ];
  const months = [...ind.keys()].sort().slice(-24).reverse();

  return (
    <main>
      <div className={fs.front} style={{ minHeight: 0 }}>
        <EconomyFrame spec={DIGITAL_SPEC} series={series} l={l} view={view} />
      </div>
      <div data-sector-report data-chapter className={rs.report} style={{ minHeight: 0 }}>
        <SectorContents front={[{ id: "front-headline", label: t("Summary", "Özet") }]} sections={sections} controls={<GlobalRangeSelector compact />} />

        <SectorSection id="channels" title={t("Mobile and internet banking", "Mobil ve internet bankacılığı")}
          description={t(
            `${pct(at(mobileOnlyShare, Q))} of active individual customers use mobile only; in ${q(firstQ)} it was ${pct(at(mobileOnlyShare, firstQ))}. Internet banking has ${mn(at(b.intActive, Q))} active customers left, but it still carries ${pct(intShareNow)} of the money transferred, and ${pct(at(corpInt, Q))} of that comes from companies.`,
            `Aktif bireysel müşterilerde yalnızca mobil kullananların payı ${pct(at(mobileOnlyShare, Q))}; ${q(firstQ)} döneminde ${pct(at(mobileOnlyShare, firstQ))} idi. İnternet bankacılığında ${mn(at(b.intActive, Q))} aktif müşteri kaldı, ama transfer tutarının ${pct(intShareNow)} kadarı hâlâ bu kanaldan geçiyor; bu tutarda şirketlerin payı ${pct(at(corpInt, Q))}.`)}>
          <SectorGrid>
            <TimeSeriesChart
              series={{ [L.mobile]: chartRows(b.mobActive, "Q"), [L.internet]: chartRows(b.intActive, "Q") }}
              title={t("Active customers by channel", "Kanala göre aktif müşteri")}
              description={t("Millions, end of quarter. A customer who uses both channels is in both lines.", "Milyon, çeyrek sonu. İki kanalı da kullanan müşteri iki çizgide de yer alır.")}
              source={S.tbb} xFormat="quarter" decimals={1} height={300}
            />
            <TimeSeriesChart
              series={{
                [t("Registered", "Kayıtlı")]: chartRows(b.mobRegistered, "Q"),
                [t("Logged in within a year", "Son bir yılda giriş yapmış")]: chartRows(b.mobLastYear, "Q"),
                [t("Active in the past three months", "Son üç ayda aktif")]: chartRows(b.mobActive, "Q"),
              }}
              title={t("Mobile: from registered to active", "Mobil: kayıtlıdan aktife")}
              description={t(`Millions. ${pct(at(perSeries(b.mobActive, b.mobRegistered, 100), Q))} of registered customers were active in ${q(Q)}. Registration is per bank, so the base is far larger than the number of people.`,
                `Milyon. ${q(Q)} itibarıyla kayıtlı müşterilerin aktif olan kısmı ${pct(at(perSeries(b.mobActive, b.mobRegistered, 100), Q))}. Kayıt banka bazındadır; bu yüzden kayıtlı sayı kişi sayısının çok üstündedir.`)}
              source={S.tbb} xFormat="quarter" decimals={1} height={300}
            />
          </SectorGrid>
          <SectorGrid>
            <SectorPanel title={t("The two channels side by side", "İki kanal yan yana")} description={q(Q)}>
              <table className={x.table}>
                <thead><tr><th scope="col" /><th scope="col">{t("Mobile", "Mobil")}</th><th scope="col">{t("Internet", "İnternet")}</th></tr></thead>
                <tbody>{sides.map(([k, a, z]) => <tr key={k}><th scope="row">{k}</th><td>{a}</td><td>{z}</td></tr>)}</tbody>
              </table>
            </SectorPanel>
            <SectorPanel title={t("How individuals bank", "Bireyler hangi kanalı kullanıyor")} description={t("Share of active individual customers", "Aktif bireysel müşteriler içindeki pay")}>
              <div className="overflow-x-auto">
                <table className={x.table}>
                  <thead><tr><th scope="col" />{mixCols.map((p) => <th key={p} scope="col">{qs(p)}</th>)}</tr></thead>
                  <tbody>{mix.map((r) => <tr key={r.label}><th scope="row">{r.label}</th>{mixCols.map((p) => <td key={p}>{pct(at(perSeries(r.pts, individuals, 100), p))}</td>)}</tr>)}
                    <tr data-key="true"><th scope="row">{t("Total, million", "Toplam, milyon")}</th>{mixCols.map((p) => <td key={p}>{n(at(individuals, p), 1)}</td>)}</tr></tbody>
                </table>
              </div>
            </SectorPanel>
          </SectorGrid>
        </SectorSection>

        <SectorSection id="transactions" title={t("What moves through mobile", "Mobilden ne geçiyor")}
          description={t(
            `The value of mobile transfers ${moved(nomV)} on the year to ${q(TQ)}; after inflation it ${moved(realV)}. Their number ${moved(cntV)}, so the average transfer, ₺${n(at(avgMob, TQ))}, ${moved(realAvg)} in real terms.`,
            `Mobil transfer tutarı ${q(TQ)} itibarıyla yıllık ${moved(nomV)}; enflasyondan arındırınca ${moved(realV)}. Transfer sayısı ${moved(cntV)}; ortalama transfer (₺${n(at(avgMob, TQ))}) reel olarak ${moved(realAvg)}.`)}>
          <SectorGrid>
            <TimeSeriesChart
              series={{ [L.mobile]: chartRows(trn(mobConst), "Q"), [L.internet]: chartRows(trn(intConst), "Q") }}
              title={t("Transfer value after inflation", "Enflasyondan arındırılmış transfer tutarı")}
              description={constNote}
              source={S.tbbCpi} xFormat="quarter" decimals={1} height={300}
            />
            <TimeSeriesChart
              series={{
                [t("Mobile payments", "Mobil ödeme")]: chartRows(b.mobPhonePayN, "Q"),
                [t("Bill payments", "Fatura ödemesi")]: chartRows(b.mobBillN, "Q"),
                [t("Cash withdrawals", "Para çekme")]: chartRows(b.mobPhoneCashN, "Q"),
              }}
              title={t("Paying with the phone", "Telefonla ödeme")}
              description={t(`Millions per quarter. Mobile payments ${moved(phoneYoy)} on the year and ${phone != null && bills != null && phone > bills ? "now outnumber" : "stand below"} bill payments. TBB publishes their number, not their value.`,
                `Çeyrekte milyon işlem. Mobil ödemeler yıllık ${moved(phoneYoy)}; sayıları fatura ödemelerinin ${phone != null && bills != null && phone > bills ? "üstünde" : "altında"}. TBB bu ödemelerin sayısını yayımlıyor, tutarını yayımlamıyor.`)}
              source={S.tbb} xFormat="quarter" decimals={0} height={300}
            />
          </SectorGrid>
          <SectorGrid columns={1}>
            <SectorPanel title={t("What is done on mobile", "Mobilde yapılan işlemler")} description={t(`${q(TQ)}, largest value first`, `${q(TQ)}, tutara göre sıralı`)}>
              <div className="overflow-x-auto">
                <table className={x.table}>
                  <thead><tr>
                    <th scope="col" /><th scope="col">{t("Value, ₺trn", "Tutar, trn ₺")}</th><th scope="col">{t("Year", "Yıllık")}</th><th scope="col">{t("Real", "Reel")}</th>
                    <th scope="col">{t("Number, mn", "Adet, mn")}</th><th scope="col">{t("Average, ₺", "Ortalama, ₺")}</th><th scope="col">{t("Mobile share", "Mobilin payı")}</th>
                  </tr></thead>
                  <tbody>{done.map((r) => <tr key={r.label}>
                    <th scope="row" style={{ minWidth: 140 }}>{r.label}</th><td>{n(r.now == null ? null : r.now / 1000, 1)}</td><td>{chg(r.yoy)}</td><td>{chg(r.real)}</td><td>{n(r.cnt)}</td><td>{n(r.avg)}</td><td>{pct(r.share, 0)}</td>
                  </tr>)}</tbody>
                </table>
              </div>
              <p className={rs.sectionDescription} style={{ marginTop: 12, fontSize: 13 }}>{t("Real: change in value after consumer inflation. Mobile share: mobile's part of the value moved through mobile and internet together.", "Reel: tutarın tüketici enflasyonundan arındırılmış değişimi. Mobilin payı: mobil ve internet toplam tutarı içindeki pay.")}</p>
            </SectorPanel>
          </SectorGrid>
        </SectorSection>

        <SectorSection id="credit" title={t("Credit that starts on the phone", "Telefondan başlayan kredi")}
          description={t(
            `Customers sent ${mn(at(b.mobLoanApps, CQ))} loan applications from mobile in ${q(CQ)} (${chg(yoyAt(b.mobLoanApps, CQ))} on the year). Banks paid out ${mn(at(b.mobInstantN, CQ))} instant loans worth ₺${n(at(b.mobInstantV, CQ))} billion: ₺${n(at(instAvg, CQ))} on average, which ${moved(realYoyAt(instAvg, cpi, CQ))} in real terms.`,
            `${q(CQ)} döneminde mobilden ${mn(at(b.mobLoanApps, CQ))} kredi başvurusu yapıldı (yıllık ${chg(yoyAt(b.mobLoanApps, CQ))}). Bankalar ₺${n(at(b.mobInstantV, CQ))} milyar tutarında ${mn(at(b.mobInstantN, CQ))} anlık kredi kullandırdı; ortalama ₺${n(at(instAvg, CQ))}, reel olarak ${moved(realYoyAt(instAvg, cpi, CQ))}.`)}>
          <SectorGrid>
            <TimeSeriesChart
              series={{
                [t("Loan applications", "Kredi başvurusu")]: chartRows(b.mobLoanApps, "Q"),
                [t("Credit-card applications", "Kredi kartı başvurusu")]: chartRows(b.mobCardApps, "Q"),
                [t("Instant loans paid out", "Kullandırılan anlık kredi")]: chartRows(b.mobInstantN, "Q"),
              }}
              title={t("Applications and instant loans", "Başvurular ve anlık krediler")}
              description={t("Millions per quarter, mobile. One person can apply to several banks, so the lines are not an approval rate.", "Çeyrekte milyon adet, mobil. Bir kişi birden çok bankaya başvurabilir; çizgiler onay oranı olarak okunmamalı.")}
              source={S.tbb} xFormat="quarter" decimals={1} height={300}
            />
            <TimeSeriesChart
              series={{ [t("Instant loans, after inflation", "Anlık kredi, enflasyondan arındırılmış")]: chartRows(instConst, "Q") }}
              title={t("Instant loans paid out, after inflation", "Enflasyondan arındırılmış anlık kredi tutarı")}
              description={t(`₺ billion per quarter, in ${q(CQ)} prices.`, `Çeyrekte milyar ₺, ${q(CQ)} fiyatlarıyla.`)}
              source={S.tbbCpi} xFormat="quarter" decimals={0} height={300}
            />
          </SectorGrid>
        </SectorSection>

        <SectorSection id="acquisition" title={t("How new customers arrive", "Yeni müşteri nereden geliyor")}
          description={M == null ? undefined : t(
            `In the three months to ${monthLong(M, l)}, ${pct(at(remoteShare, M))} of new individual customers came by video call or courier rather than through a branch; a year earlier it was ${pct(at(remoteShare, MA))}. Bulk sign-ups under payroll and institution agreements are shown apart: they do not rest on a person applying, and a single agreement can move them by hundreds of thousands.`,
            `${monthLong(M, l)} ile biten üç ayda yeni bireysel müşterilerde görüntülü görüşme ve kuryenin şubeye karşı payı ${pct(at(remoteShare, M))}; bir yıl önce ${pct(at(remoteShare, MA))} idi. Maaş ve kurum anlaşmalarıyla yapılan toplu edinim ayrı gösteriliyor: tek tek başvuruya dayanmaz ve bir anlaşma sayıyı yüz binlerce oynatabilir.`)}>
          <SectorGrid>
            <TimeSeriesChart
              series={{ [L.branch]: chartRows(th(branch3), "M"), [L.remote]: chartRows(th(remote3), "M"), [L.bulk]: chartRows(th(bulk3), "M") }}
              title={t("New individual customers by method", "Yönteme göre yeni bireysel müşteri")}
              description={t("Thousands, trailing three months.", "Bin kişi, son üç ayın toplamı.")}
              source={S.tbbAcq} decimals={0} height={300}
            />
            <TimeSeriesChart
              series={{ [L.banks]: chartRows(remoteShare, "M"), [L.part]: chartRows(pRemoteShare, "M") }}
              title={t("Acquired remotely, two groups of banks", "Uzaktan edinimin payı, iki banka grubu")}
              description={t("Share of remote plus branch, trailing three months. TBB: individuals; TKBB: all customer types, from mid-2025.", "Uzaktan ve şube toplamı içindeki pay, son üç ay. TBB: bireyler; TKBB: tüm müşteri türleri, 2025 ortasından itibaren.")}
              source={t("TBB, TKBB; Carthago calculation", "TBB, TKBB; Carthago hesabı")} yFormat="pct" decimals={1} height={300}
            />
          </SectorGrid>
          <SectorGrid>
            <SectorPanel title={t("Twelve-month totals, individuals", "On iki aylık toplam, bireyler")} description={M ? t(`Thousands, twelve months to ${monthLong(M, l).split(" ")[0]}`, `Bin kişi, ${monthLong(M, l).split(" ")[0]} ile biten on iki ay`) : undefined}>
              <div className="overflow-x-auto">
                <table className={x.table}>
                  <thead><tr><th scope="col" />{years.map((y) => <th key={y.p} scope="col">{y.p.slice(0, 4)}</th>)}</tr></thead>
                  <tbody>
                    {methods.map(([k, label]) => <tr key={k}><th scope="row">{label}</th>{years.map((y) => <td key={y.p}>{n((y.w![k] ?? NaN) / 1000)}</td>)}</tr>)}
                    <tr data-key="true"><th scope="row">{t("Remote share, bulk left out", "Uzaktan payı, toplu hariç")}</th>{years.map((y) => <td key={y.p}>{pct(wShare(y.w))}</td>)}</tr>
                  </tbody>
                </table>
              </div>
            </SectorPanel>
            <SectorPanel title={t("By type of customer", "Müşteri türüne göre")} description={M ? t(`Twelve months to ${monthLong(M, l)}`, `${monthLong(M, l)} ile biten on iki ay`) : undefined}>
              <div className="overflow-x-auto">
                <table className={x.table}>
                  <thead><tr><th scope="col" /><th scope="col">{t("Branch, thousand", "Şube, bin")}</th><th scope="col">{t("Remote, thousand", "Uzaktan, bin")}</th><th scope="col">{t("Remote share", "Uzaktan payı")}</th><th scope="col">{t("A year earlier", "Bir yıl önce")}</th></tr></thead>
                  <tbody>{byKind.map((r) => <tr key={r.e}><th scope="row">{r.label}</th><td>{n((r.w?.branch ?? NaN) / 1000)}</td><td>{n((remoteOf(r.w) ?? NaN) / 1000)}</td><td>{pct(wShare(r.w))}</td><td>{pct(wShare(r.y))}</td></tr>)}</tbody>
                </table>
              </div>
            </SectorPanel>
          </SectorGrid>
        </SectorSection>

        <SectorSection id="who" title={t("Age and gender", "Yaş ve cinsiyet")}
          description={t(
            `Women are ${pct(at(women, WQ))} of active individual customers (${pct(at(women, YA))} a year earlier). Customers aged 56 and over are ${pct(at(olderShare, WQ))}; in ${q(firstQ)} they were ${pct(at(olderShare, firstQ))}.`,
            `Aktif bireysel müşterilerde kadınların payı ${pct(at(women, WQ))} (bir yıl önce ${pct(at(women, YA))}). 56 yaş ve üstünün payı ${pct(at(olderShare, WQ))}; ${q(firstQ)} döneminde ${pct(at(olderShare, firstQ))} idi.`)}>
          <SectorGrid>
            <SectorPanel title={t("Growth by age group", "Yaş grubuna göre büyüme")} description={t(`Active individual customers, change on a year earlier, ${q(WQ)}`, `Aktif bireysel müşteri, yıllık değişim, ${q(WQ)}`)}>
              <MacroBars unit="count" dp={1} l={l} signedValues keepOrder head={[t("Age", "Yaş"), t("Year", "Yıllık")]}
                rows={AGE_GROUPS.map((g) => ({ label: AGE_LABELS[g], value: yoyAt(age(g), WQ), sub: `${n(at(age(g), WQ), 1)} mn` })).concat({ label: t("All ages", "Tüm yaşlar"), value: yoyAt(ages, WQ), sub: `${n(at(ages, WQ), 1)} mn` })} />
            </SectorPanel>
            <TimeSeriesChart
              series={{ [t("Women's share", "Kadınların payı")]: chartRows(women, "Q") }}
              title={t("Women's share of active customers", "Aktif müşterilerde kadınların payı")}
              description={t("Active individual customers, internet and mobile together.", "Aktif bireysel müşteriler, internet ve mobil birlikte.")}
              source={S.tbb} xFormat="quarter" yFormat="pct" decimals={1} height={300}
            />
          </SectorGrid>
        </SectorSection>

        <SectorSection id="participation" title={t("Participation banks", "Katılım bankaları")}
          description={t(
            `Participation banks had ${mn(at(P.active, PQ), 1)} active digital customers in ${q(PQ)} (${chg(yoyAt(P.active, PQ))} on the year). They are not in TBB's figures above; TKBB counts them with its own definition of active, so compare directions rather than levels.${topProv && provTotal ? ` ${topProv.name} alone holds ${pct(topProv.now / 1e4 / provTotal, 0)} of them.` : ""}`,
            `Katılım bankalarının ${q(PQ)} itibarıyla ${mn(at(P.active, PQ), 1)} aktif dijital müşterisi var (yıllık ${chg(yoyAt(P.active, PQ))}). Bu müşteriler yukarıdaki TBB sayılarında yer almaz; TKBB kendi aktif tanımını kullanır. Düzeyleri değil, yönü karşılaştırın.${topProv && provTotal ? ` En çok müşteri ${topProv.name} ilinde: toplamın ${pct(topProv.now / 1e4 / provTotal, 0)} kadarı.` : ""}`)}>
          <SectorGrid ratio="wide-left">
            <TimeSeriesChart
              series={{ [L.part]: chartRows(P.active, "Q") }}
              title={t("Active digital customers, participation banks", "Katılım bankalarında aktif dijital müşteri")}
              description={t("Millions, individual and corporate together.", "Milyon, bireysel ve kurumsal birlikte.")}
              source="TKBB Veri Peteği" xFormat="quarter" decimals={1} height={300}
            />
            <SectorPanel title={t("Against other banks", "Diğer bankalarla karşılaştırma")} description={q(PQ)}>
              <table className={x.table}>
                <thead><tr><th scope="col" /><th scope="col">{t("Participation", "Katılım")}</th><th scope="col">{t("Other (TBB)", "Diğer (TBB)")}</th></tr></thead>
                <tbody>{compare.map(([k, a, z]) => <tr key={k}><th scope="row">{k}</th><td>{a}</td><td>{z}</td></tr>)}</tbody>
              </table>
            </SectorPanel>
          </SectorGrid>
        </SectorSection>

        <div className={x.tables}>
          <FullTable summary={t("Quarterly figures, past five years", "Çeyreklik rakamlar, son beş yıl")}>
            <div className="overflow-x-auto">
              <table className={x.table}>
                <thead><tr><th scope="col">{t("Quarter", "Çeyrek")}</th>{quarterly.map(([k]) => <th key={k} scope="col">{k}</th>)}</tr></thead>
                <tbody>{history.map((p) => <tr key={p}><th scope="row" style={{ whiteSpace: "nowrap" }}>{qs(p)}</th>{quarterly.map(([k, pts, dp]) => <td key={k}>{n(at(pts, p), dp)}</td>)}</tr>)}</tbody>
              </table>
            </div>
            <p>{t("Values are nominal. Registered customers and transactions are mobile unless the column says internet. Source: TBB.", "Tutarlar nominaldir. Sütunda internet yazmıyorsa rakam mobil bankacılığa aittir. Kaynak: TBB.")}</p>
          </FullTable>
          <FullTable summary={t("Age groups, share of active individual customers", "Yaş grupları, aktif bireysel müşteri içindeki pay")}>
            <div className="overflow-x-auto">
              <table className={x.table}>
                <thead><tr><th scope="col">{t("Age", "Yaş")}</th>{ageCols.map((p) => <th key={p} scope="col">{qs(p)}</th>)}</tr></thead>
                <tbody>{AGE_GROUPS.map((g) => <tr key={g}><th scope="row">{AGE_LABELS[g]}</th>{ageCols.map((p) => <td key={p}>{pct(at(perSeries(age(g), ages, 100), p))}</td>)}</tr>)}</tbody>
              </table>
            </div>
          </FullTable>
          {part.provinces.length > 0 && <FullTable summary={t("Participation banks' active digital customers by province", "İllere göre katılım bankalarının aktif dijital müşterisi")}>
            <div className="overflow-x-auto">
              <table className={x.table}>
                <thead><tr><th scope="col">{t("Province", "İl")}</th><th scope="col">{t("Customers", "Müşteri")}</th><th scope="col">{t("Share", "Pay")}</th><th scope="col">{t("Year", "Yıllık")}</th></tr></thead>
                <tbody>{part.provinces.map((r) => <tr key={r.slug}><th scope="row">{r.name}</th><td>{n(r.now)}</td><td>{pct(provTotal ? r.now / 1e4 / provTotal : null)}</td><td>{chg(r.year ? (r.now / r.year - 1) * 100 : null)}</td></tr>)}</tbody>
              </table>
            </div>
            <p>{t(`${q(PQ)}. Customers registered abroad are in the total but not listed. Source: TKBB Veri Peteği.`, `${q(PQ)}. Yurt dışında kayıtlı müşteriler toplama dahildir, listede yer almaz. Kaynak: TKBB Veri Peteği.`)}</p>
          </FullTable>}
          <FullTable summary={t("New individual customers month by month, past two years", "Aylara göre yeni bireysel müşteri, son iki yıl")}>
            <div className="overflow-x-auto">
              <table className={x.table}>
                <thead><tr><th scope="col">{t("Month", "Ay")}</th>{methods.map(([k, label]) => <th key={k} scope="col">{label}</th>)}<th scope="col">{t("Remote applications", "Uzaktan başvuru")}</th></tr></thead>
                <tbody>{months.map((p) => { const r = ind.get(p)!; return <tr key={p}><th scope="row">{monthShort(p, l)}</th>{methods.map(([k]) => <td key={k}>{n(r[k] ?? null)}</td>)}<td>{n(r.remote_application ?? null)}</td></tr>; })}</tbody>
              </table>
            </div>
            <p>{t("People. An application is not yet a customer. Source: TBB.", "Kişi. Başvuru henüz müşteri değildir. Kaynak: TBB.")}</p>
          </FullTable>

        </div>

        <ReportDirectory
          title={t("Related", "İlgili")}
          links={[
            { href: "/credit", title: t("Credit", "Krediler"), description: t("Consumer loans and cards across the sector", "Sektörde tüketici kredileri ve kartlar") },
            { href: "/non-bank", title: t("Non-bank", "Banka dışı finans"), description: t("Leasing, factoring and finance companies", "Leasing, faktoring ve finansman şirketleri") },
            { href: "/data", title: t("Data and methods", "Veri ve yöntem"), description: t("Sources, definitions and the API", "Kaynaklar, tanımlar ve API") },
          ]}
        />
        <SectorFooter />
      </div>
    </main>
  );
}
