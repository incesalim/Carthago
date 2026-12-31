/**
 * Computed findings for the economy section's front frame.
 *
 * The sector chapters lead with a finding built in lib/findings.ts; that
 * engine is about bank groups and ratios in percent. The economy's measures
 * are single national series in several units (a rate in percent, the lira
 * per dollar, dollars of reserves, a share of GDP, millions of people) and
 * three cadences (monthly, quarterly, weekly), so they get their own small
 * engine on the same rules:
 *
 *  - Every sentence is built from the series, cut at the view date before it
 *    gets here. Each branch is a whole sentence per language.
 *  - Headline priority: a streak (6+ months, 4+ quarters or 8+ weeks of moves
 *    one way; a gap or a missing value breaks it), a high or low run (12+
 *    months, 6+ quarters or 26+ weeks), a move on a year earlier above the
 *    measure's threshold, and otherwise the plain level.
 *  - A comparison is a calendar comparison (previous period, or the same
 *    period a year earlier). A gap gives no comparison, never a neighbour.
 *  - A balance that is in deficit at both ends of the comparison is described
 *    as a deficit that widened or narrowed: "the deficit is lower" would be
 *    true of the number and wrong to a reader.
 *
 * Pure: no D1, no React. Safe to import from client components (FrontChart).
 * Tests: macro.test.ts.
 */
import {
  MINUS, extreme, monthLong, monthShort, dayShort, prevIndex, quarterShort, shiftMonth, trAbl, yearAgoIndex,
  type Extreme, type Locale, type Pt,
} from "./findings";

export type MFreq = "M" | "Q" | "W";
/** pct: a rate or share in percent (change in points). fx: lira per unit (change in percent).
 *  usdbn: US dollars, billions (change in dollars). mn: millions (change in millions).
 *  count: a flow counted in millions, transactions in a quarter (change in percent).
 *  trytrn: Turkish lira, trillions (change in percent). trybn: Turkish lira, billions (change in lira).
 *  num: a plain count, funds or branches (change in the same count). */
export type MUnit = "pct" | "fx" | "usdbn" | "mn" | "count" | "trytrn" | "trybn" | "num";
/** The units the mobile app's wire format knows; the economy section's measures stay inside them. */
type AppUnit = "pct" | "fx" | "usdbn" | "mn";
type L2 = Record<Locale, string>;

export interface MacroMeasure {
  id: string;
  freq: MFreq;
  unit: MUnit;
  dp: number;
  chgDp: number;
  /** Smallest move on a year earlier, in change units, worth a headline. */
  yoyMin: number;
  /** Band label. */
  label: L2;
  /** Full name: the chart title and the drawer title. */
  metric: L2;
  /** Headline subject, lower case, as it reads mid-sentence. */
  subj: L2;
  /** For a balance: the deficit's name, used when it is a deficit at both ends. */
  deficit?: L2;
  /** The value is a share of GDP: a level sentence says so ("3.4% of GDP"). */
  gdpShare?: boolean;
  /** One line under the figure: basis, cadence, caveat. */
  note: L2;
  def: L2;
  /** Publisher and table, one line. */
  source: L2;
  deriv?: L2;
  /** What the unit counts, for the source drawer; the frame's own wording for the unit otherwise. */
  unitText?: L2;
  /** EVDS codes behind it, or codes of our own API (BDDK.…, which the drawer links); empty when there is neither. */
  codes: string[];
  original: string;
  /** Where the measure is analysed in full (a page or an anchor). */
  analysis?: string;
}

const EVDS = "https://evds3.tcmb.gov.tr";
const TCMB_EVDS: L2 = { en: "TCMB, via EVDS", tr: "TCMB, EVDS üzerinden" };
const TUIK_EVDS: L2 = { en: "TÜİK, via TCMB EVDS", tr: "TÜİK, TCMB EVDS üzerinden" };
const TUIK: L2 = { en: "TÜİK", tr: "TÜİK" };
const TUIK_SITE = "https://veriportali.tuik.gov.tr";
const TUIK_TRADE: L2 = { en: "TÜİK, Foreign Trade Statistics", tr: "TÜİK, Dış Ticaret İstatistikleri" };

/** The economy section's measures. They also go to the mobile app, so they keep to its units. */
export const MACRO: Record<string, MacroMeasure & { unit: AppUnit }> = {
  cpi: {
    id: "cpi", freq: "M", unit: "pct", dp: 1, chgDp: 1, yoyMin: 1, analysis: "/economy/inflation",
    label: { en: "Inflation", tr: "Enflasyon" },
    metric: { en: "Consumer prices, change on a year earlier", tr: "Tüketici fiyatları, yıllık değişim" },
    subj: { en: "annual consumer inflation", tr: "yıllık tüketici enflasyonu" },
    note: { en: "CPI, all items, 2025 = 100.", tr: "TÜFE, genel endeks, 2025 = 100." },
    def: { en: "The consumer price index this month against the same month a year earlier.", tr: "Tüketici fiyat endeksinin bu ayki değerinin bir yıl önceki aynı aya oranı." },
    source: TUIK,
    deriv: { en: "Carthago computes the change from the published index: this month ÷ the same month a year earlier − 1.", tr: "Carthago değişimi yayımlanan endeksten hesaplar: bu ay ÷ bir yıl önceki aynı ay − 1." },
    codes: ["TP.TUKFIY2025.GENEL"], original: TUIK_SITE,
  },
  core: {
    id: "core", freq: "M", unit: "pct", dp: 1, chgDp: 1, yoyMin: 1, analysis: "#headline",
    label: { en: "Core inflation", tr: "Çekirdek enflasyon" },
    metric: { en: "Core consumer prices (C index), change on a year earlier", tr: "Çekirdek tüketici fiyatları (C endeksi), yıllık değişim" },
    subj: { en: "core inflation", tr: "çekirdek enflasyon" },
    note: { en: "C index: CPI without energy, food and non-alcoholic drinks, alcohol, tobacco and gold.", tr: "C endeksi: enerji, gıda ve alkolsüz içecekler, alkollü içecekler, tütün ve altın hariç TÜFE." },
    def: { en: "The special-scope C index against the same month a year earlier.", tr: "Özel kapsamlı C endeksinin bir yıl önceki aynı aya göre değişimi." },
    source: TUIK,
    deriv: { en: "Carthago computes the change from the published index.", tr: "Carthago değişimi yayımlanan endeksten hesaplar." },
    codes: ["TP.FE25.OKTG04"], original: TUIK_SITE,
  },
  ppi: {
    id: "ppi", freq: "M", unit: "pct", dp: 1, chgDp: 1, yoyMin: 1, analysis: "#producer",
    label: { en: "Producer prices", tr: "Üretici fiyatları" },
    metric: { en: "Domestic producer prices, change on a year earlier", tr: "Yurt içi üretici fiyatları, yıllık değişim" },
    subj: { en: "annual producer-price inflation", tr: "yıllık üretici fiyat enflasyonu" },
    note: { en: "Domestic PPI (Yİ-ÜFE).", tr: "Yurt içi ÜFE (Yİ-ÜFE)." },
    def: { en: "The domestic producer price index against the same month a year earlier.", tr: "Yurt içi üretici fiyat endeksinin bir yıl önceki aynı aya göre değişimi." },
    source: TUIK,
    deriv: { en: "Carthago computes the change from the published index.", tr: "Carthago değişimi yayımlanan endeksten hesaplar." },
    codes: ["TP.YURTICIUFE.BE36"], original: TUIK_SITE,
  },
  exp12m: {
    id: "exp12m", freq: "M", unit: "pct", dp: 1, chgDp: 1, yoyMin: 1, analysis: "#expectations",
    label: { en: "Expected inflation", tr: "Beklenen enflasyon" },
    metric: { en: "Inflation expected 12 months ahead, market participants", tr: "12 ay sonrası enflasyon beklentisi, piyasa katılımcıları" },
    subj: { en: "the inflation markets expect a year ahead", tr: "piyasanın bir yıl sonrası için beklediği enflasyon" },
    note: { en: "CBRT Survey of Market Participants.", tr: "TCMB Piyasa Katılımcıları Anketi." },
    def: { en: "The median expectation for annual CPI inflation twelve months ahead, from the CBRT's monthly survey of market participants.", tr: "TCMB'nin aylık piyasa katılımcıları anketinden on iki ay sonrası yıllık TÜFE enflasyonu beklentisi." },
    source: TCMB_EVDS, codes: ["TP.PKAUO.S01.E.U"], original: EVDS,
  },
  policy: {
    id: "policy", freq: "M", unit: "pct", dp: 1, chgDp: 1, yoyMin: 2, analysis: "#stance",
    label: { en: "Policy rate", tr: "Politika faizi" },
    metric: { en: "CBRT one-week repo rate, monthly average", tr: "TCMB bir hafta vadeli repo faizi, aylık ortalama" },
    subj: { en: "the policy rate", tr: "politika faizi" },
    note: { en: "Monthly average of the daily rate; the current month is the average so far.", tr: "Günlük faizin aylık ortalaması; içinde bulunulan ay, bugüne kadarki ortalamadır." },
    def: { en: "The CBRT's one-week repo auction rate, the policy rate, averaged over the days of each month.", tr: "TCMB'nin bir hafta vadeli repo ihale faizinin (politika faizi) her ayın günleri üzerinden ortalaması." },
    source: TCMB_EVDS, codes: ["TP.PY.P02.1H"], original: EVDS,
  },
  real: {
    id: "real", freq: "M", unit: "pct", dp: 1, chgDp: 1, yoyMin: 2, analysis: "#stance",
    label: { en: "Real policy rate", tr: "Reel politika faizi" },
    metric: { en: "Ex-ante real funding rate", tr: "Beklenen reel fonlama faizi" },
    subj: { en: "the real funding rate", tr: "reel fonlama faizi" },
    note: { en: "CBRT funding cost deflated by the 12-month-ahead expectation.", tr: "TCMB fonlama maliyeti, 12 ay sonrası enflasyon beklentisiyle arındırılmış." },
    def: { en: "The CBRT's effective cost of funding, deflated by the inflation market participants expect twelve months ahead.", tr: "TCMB'nin etkin fonlama maliyetinin, piyasa katılımcılarının on iki ay sonrası için beklediği enflasyonla arındırılmış hali." },
    source: TCMB_EVDS,
    deriv: { en: "(1 + funding cost) ÷ (1 + expected inflation) − 1, with the funding cost as a monthly average of the daily series.", tr: "(1 + fonlama maliyeti) ÷ (1 + beklenen enflasyon) − 1; fonlama maliyeti günlük serinin aylık ortalamasıdır." },
    codes: ["TP.APIFON4", "TP.PKAUO.S01.E.U"], original: EVDS,
  },
  usdtry: {
    id: "usdtry", freq: "M", unit: "fx", dp: 2, chgDp: 1, yoyMin: 5, analysis: "#lira",
    label: { en: "US dollar", tr: "ABD doları" },
    metric: { en: "Lira per US dollar, monthly average", tr: "ABD doları kuru, aylık ortalama" },
    subj: { en: "the dollar's price in lira", tr: "doların TL karşılığı" },
    note: { en: "Monthly average of the CBRT's daily buying rate; the current month averages the days so far.", tr: "TCMB günlük döviz alış kurunun aylık ortalaması; içinde bulunulan ay, şimdiye kadarki günlerin ortalamasıdır." },
    def: { en: "Turkish lira per US dollar, the CBRT's indicative buying rate, averaged over each month.", tr: "TCMB gösterge niteliğindeki döviz alış kurunun (TL/ABD doları) aylık ortalaması." },
    source: TCMB_EVDS, codes: ["TP.DK.USD.A"], original: EVDS,
  },
  gdp: {
    id: "gdp", freq: "Q", unit: "pct", dp: 1, chgDp: 1, yoyMin: 1.5, analysis: "/economy/economic-growth",
    label: { en: "Growth", tr: "Büyüme" },
    metric: { en: "GDP, real change on a year earlier", tr: "GSYH, yıllık reel değişim" },
    subj: { en: "real GDP growth", tr: "reel GSYH büyümesi" },
    note: { en: "Chain-linked volume, quarterly, not seasonally adjusted.", tr: "Zincirlenmiş hacim, çeyreklik, mevsimsellikten arındırılmamış." },
    def: { en: "Gross domestic product in chain-linked volume terms against the same quarter a year earlier.", tr: "Zincirlenmiş hacim cinsinden gayrisafi yurt içi hasılanın bir yıl önceki aynı çeyreğe göre değişimi." },
    source: TUIK_EVDS,
    deriv: { en: "Carthago computes the change from the published volume index: this quarter ÷ the same quarter a year earlier − 1.", tr: "Carthago değişimi yayımlanan hacim endeksinden hesaplar: bu çeyrek ÷ bir yıl önceki aynı çeyrek − 1." },
    codes: ["TP.GSYIH20.CY.B1GQ"], original: EVDS,
  },
  ip: {
    id: "ip", freq: "M", unit: "pct", dp: 1, chgDp: 1, yoyMin: 2, analysis: "#activity",
    label: { en: "Industrial production", tr: "Sanayi üretimi" },
    metric: { en: "Industrial production, change on a year earlier", tr: "Sanayi üretimi, yıllık değişim" },
    subj: { en: "industrial production growth", tr: "sanayi üretimi büyümesi" },
    note: { en: "Seasonally and calendar adjusted index, 2021 = 100.", tr: "Mevsim ve takvim etkisinden arındırılmış endeks, 2021 = 100." },
    def: { en: "The industrial production index against the same month a year earlier.", tr: "Sanayi üretim endeksinin bir yıl önceki aynı aya göre değişimi." },
    source: TUIK,
    deriv: { en: "Carthago computes the change from the published index.", tr: "Carthago değişimi yayımlanan endeksten hesaplar." },
    codes: ["TP.TSANAYMT2021.BCD"], original: TUIK_SITE,
  },
  unemp: {
    id: "unemp", freq: "M", unit: "pct", dp: 1, chgDp: 1, yoyMin: 0.5, analysis: "#jobs",
    label: { en: "Unemployment", tr: "İşsizlik" },
    metric: { en: "Unemployment rate, seasonally adjusted", tr: "İşsizlik oranı, mevsimsellikten arındırılmış" },
    subj: { en: "unemployment", tr: "işsizlik oranı" },
    note: { en: "Household labour force survey, seasonally adjusted.", tr: "Hanehalkı işgücü anketi, mevsimsellikten arındırılmış." },
    def: { en: "The unemployed as a share of the labour force.", tr: "İşsizlerin işgücüne oranı." },
    source: TUIK, codes: ["TP.MEA.TOPLAM.TIG08"], original: TUIK_SITE,
  },
  employed: {
    id: "employed", freq: "M", unit: "mn", dp: 1, chgDp: 2, yoyMin: 0.3, analysis: "#jobs",
    label: { en: "Employment", tr: "İstihdam" },
    metric: { en: "People in work, seasonally adjusted", tr: "İstihdam edilenler, mevsimsellikten arındırılmış" },
    subj: { en: "employment", tr: "istihdam" },
    note: { en: "Household labour force survey, millions of people.", tr: "Hanehalkı işgücü anketi, milyon kişi." },
    def: { en: "People aged 15 and over in employment.", tr: "15 ve daha yukarı yaştaki istihdam edilen kişiler." },
    source: TUIK, codes: ["TP.MEA.TOPLAM.TIG03"], original: TUIK_SITE,
  },
  caGdp: {
    id: "caGdp", gdpShare: true, freq: "M", unit: "pct", dp: 1, chgDp: 1, yoyMin: 0.5, analysis: "/economy/balance-of-payments",
    label: { en: "Current account", tr: "Cari denge" },
    metric: { en: "Current account balance, 12 months, share of GDP", tr: "Cari işlemler dengesi, 12 aylık, GSYH'ye oranı" },
    subj: { en: "the current account balance", tr: "cari işlemler dengesi" },
    deficit: { en: "current account deficit", tr: "cari açık" },
    note: { en: "Rolling 12 months against trailing four-quarter GDP, converted at the average dollar rate of the same window.", tr: "12 aylık toplam, aynı dönemin ortalama dolar kuruyla çevrilmiş son dört çeyrek GSYH'ye oranlanır." },
    def: { en: "The 12-month current account balance as a share of nominal GDP over the trailing four quarters, both in dollars.", tr: "12 aylık cari işlemler dengesinin son dört çeyrek nominal GSYH'ye oranı; ikisi de dolar cinsinden." },
    source: TCMB_EVDS,
    deriv: { en: "GDP in lira is converted at the average USD/TRY across the same twelve months, not the spot rate.", tr: "TL cinsinden GSYH, anlık kurla değil aynı on iki ayın ortalama USD/TRY kuruyla çevrilir." },
    codes: ["TP.ODANA6.Q01", "TP.GSYIH20.BY.B1GQ", "TP.DK.USD.A"], original: EVDS,
  },
  ca12m: {
    id: "ca12m", freq: "M", unit: "usdbn", dp: 1, chgDp: 1, yoyMin: 3, analysis: "#current-account",
    label: { en: "Current account, 12m", tr: "Cari denge, 12 ay" },
    metric: { en: "Current account balance, rolling 12 months", tr: "Cari işlemler dengesi, 12 aylık toplam" },
    subj: { en: "the 12-month current account balance", tr: "12 aylık cari işlemler dengesi" },
    deficit: { en: "12-month current account deficit", tr: "12 aylık cari açık" },
    note: { en: "Balance of payments, US dollars.", tr: "Ödemeler dengesi, ABD doları." },
    def: { en: "The current account balance summed over the latest twelve months.", tr: "Cari işlemler dengesinin son on iki aylık toplamı." },
    source: TCMB_EVDS, codes: ["TP.ODANA6.Q01"], original: EVDS,
  },
  caCore: {
    id: "caCore", freq: "M", unit: "usdbn", dp: 1, chgDp: 1, yoyMin: 3, analysis: "#current-account",
    label: { en: "Ex gold and energy", tr: "Altın ve enerji hariç" },
    metric: { en: "Current account excluding gold and energy, rolling 12 months", tr: "Altın ve enerji hariç cari denge, 12 aylık toplam" },
    subj: { en: "the current account excluding gold and energy", tr: "altın ve enerji hariç cari denge" },
    deficit: { en: "current account deficit excluding gold and energy", tr: "altın ve enerji hariç cari açık" },
    note: { en: "The balance once the two volatile import bills are set aside.", tr: "Oynak iki ithalat kalemi dışarıda bırakıldığında kalan denge." },
    def: { en: "The current account balance without trade in non-monetary gold and energy, summed over twelve months.", tr: "Parasal olmayan altın ve enerji ticareti hariç cari işlemler dengesinin on iki aylık toplamı." },
    source: TCMB_EVDS, codes: ["TP.HARICCARIACIK.K10"], original: EVDS,
  },
  reserves: {
    id: "reserves", freq: "W", unit: "usdbn", dp: 1, chgDp: 1, yoyMin: 5, analysis: "#reserves",
    label: { en: "Gross reserves", tr: "Brüt rezervler" },
    metric: { en: "CBRT gross international reserves", tr: "TCMB brüt uluslararası rezervleri" },
    subj: { en: "the gross reserve stock", tr: "brüt rezervler" },
    note: { en: "Weekly, as TCMB publishes it.", tr: "Haftalık, TCMB'nin yayımladığı gibi." },
    def: { en: "The central bank's official reserve assets: foreign currency and gold.", tr: "Merkez bankasının resmi rezerv varlıkları: döviz ve altın." },
    source: TCMB_EVDS, codes: ["TP.AB.TOPLAM"], original: EVDS,
  },
  exports: {
    id: "exports", freq: "M", unit: "usdbn", dp: 1, chgDp: 1, yoyMin: 5, analysis: "#flows",
    label: { en: "Exports, 12m", tr: "İhracat, 12 ay" },
    metric: { en: "Exports, rolling 12 months", tr: "İhracat, 12 aylık toplam" },
    subj: { en: "12-month exports", tr: "12 aylık ihracat" },
    note: { en: "Customs basis, US dollars.", tr: "Gümrük verisi, ABD doları." },
    def: { en: "Goods exports summed over the latest twelve months, customs basis.", tr: "Son on iki ayın mal ihracatı toplamı, gümrük verisi." },
    source: TUIK_TRADE, codes: ["TUIK.TRADE.EXPORTS"], original: TUIK_SITE,
  },
  imports: {
    id: "imports", freq: "M", unit: "usdbn", dp: 1, chgDp: 1, yoyMin: 5, analysis: "#flows",
    label: { en: "Imports, 12m", tr: "İthalat, 12 ay" },
    metric: { en: "Imports, rolling 12 months", tr: "İthalat, 12 aylık toplam" },
    subj: { en: "12-month imports", tr: "12 aylık ithalat" },
    note: { en: "Customs basis, US dollars.", tr: "Gümrük verisi, ABD doları." },
    def: { en: "Goods imports summed over the latest twelve months, customs basis.", tr: "Son on iki ayın mal ithalatı toplamı, gümrük verisi." },
    source: TUIK_TRADE, codes: ["TUIK.TRADE.IMPORTS"], original: TUIK_SITE,
  },
  tradeBal: {
    id: "tradeBal", freq: "M", unit: "usdbn", dp: 1, chgDp: 1, yoyMin: 3, analysis: "#balance",
    label: { en: "Trade balance, 12m", tr: "Dış ticaret dengesi, 12 ay" },
    metric: { en: "Trade balance, rolling 12 months", tr: "Dış ticaret dengesi, 12 aylık toplam" },
    subj: { en: "the 12-month trade balance", tr: "12 aylık dış ticaret dengesi" },
    deficit: { en: "12-month trade deficit", tr: "12 aylık dış ticaret açığı" },
    note: { en: "Exports less imports, customs basis.", tr: "İhracat eksi ithalat, gümrük verisi." },
    def: { en: "Goods exports less goods imports, summed over the latest twelve months.", tr: "Son on iki ayın mal ihracatı eksi mal ithalatı." },
    source: TUIK_TRADE, codes: ["TUIK.TRADE.EXPORTS", "TUIK.TRADE.IMPORTS"], original: TUIK_SITE,
  },
  coverage: {
    id: "coverage", freq: "M", unit: "pct", dp: 1, chgDp: 1, yoyMin: 2, analysis: "#balance",
    label: { en: "Export cover", tr: "İhracatın ithalatı karşılama" },
    metric: { en: "Exports as a share of imports, 12 months", tr: "İhracatın ithalatı karşılama oranı, 12 aylık" },
    subj: { en: "export cover of imports", tr: "ihracatın ithalatı karşılama oranı" },
    note: { en: "Rolling 12-month exports ÷ imports.", tr: "12 aylık ihracat ÷ ithalat." },
    def: { en: "Twelve months of exports as a share of twelve months of imports.", tr: "On iki aylık ihracatın on iki aylık ithalata oranı." },
    source: TUIK_TRADE, codes: ["TUIK.TRADE.EXPORTS", "TUIK.TRADE.IMPORTS"], original: TUIK_SITE,
  },
  budgetGdp: {
    id: "budgetGdp", gdpShare: true, freq: "M", unit: "pct", dp: 1, chgDp: 1, yoyMin: 0.5, analysis: "/economy/budget",
    label: { en: "Budget balance", tr: "Bütçe dengesi" },
    metric: { en: "Central government budget balance, 12 months, share of GDP", tr: "Merkezi yönetim bütçe dengesi, 12 aylık, GSYH'ye oranı" },
    subj: { en: "the budget balance", tr: "bütçe dengesi" },
    deficit: { en: "budget deficit", tr: "bütçe açığı" },
    note: { en: "Central government, rolling 12 months against trailing four-quarter GDP.", tr: "Merkezi yönetim, 12 aylık toplamın son dört çeyrek GSYH'ye oranı." },
    def: { en: "The central government budget balance summed over twelve months, as a share of nominal GDP over the trailing four quarters.", tr: "Merkezi yönetim bütçe dengesinin on iki aylık toplamının son dört çeyrek nominal GSYH'ye oranı." },
    source: { en: "Ministry of Treasury and Finance, via TCMB EVDS", tr: "Hazine ve Maliye Bakanlığı, TCMB EVDS üzerinden" },
    codes: ["TP.KB.GEL001", "TP.KB.GID001", "TP.GSYIH20.BY.B1GQ"], original: EVDS,
  },
  primaryGdp: {
    id: "primaryGdp", gdpShare: true, freq: "M", unit: "pct", dp: 1, chgDp: 1, yoyMin: 0.5, analysis: "#balance",
    label: { en: "Primary balance", tr: "Faiz dışı denge" },
    metric: { en: "Central government primary balance, 12 months, share of GDP", tr: "Merkezi yönetim faiz dışı dengesi, 12 aylık, GSYH'ye oranı" },
    subj: { en: "the primary balance", tr: "faiz dışı denge" },
    deficit: { en: "primary deficit", tr: "faiz dışı açık" },
    note: { en: "The balance before interest payments.", tr: "Faiz ödemeleri öncesi denge." },
    def: { en: "Revenue less non-interest spending, summed over twelve months, as a share of trailing four-quarter GDP.", tr: "Gelirler eksi faiz dışı harcamalar, on iki aylık toplamın son dört çeyrek GSYH'ye oranı." },
    source: { en: "Ministry of Treasury and Finance, via TCMB EVDS", tr: "Hazine ve Maliye Bakanlığı, TCMB EVDS üzerinden" },
    codes: ["TP.KB.GEL001", "TP.KB.GID002", "TP.GSYIH20.BY.B1GQ"], original: EVDS,
  },
  interestShare: {
    id: "interestShare", freq: "M", unit: "pct", dp: 1, chgDp: 1, yoyMin: 2, analysis: "#spending",
    label: { en: "Interest / taxes", tr: "Faiz / vergi" },
    metric: { en: "Interest spending as a share of tax revenue, 12 months", tr: "Faiz harcamalarının vergi gelirlerine oranı, 12 aylık" },
    subj: { en: "the share of tax revenue spent on interest", tr: "vergi gelirlerinin faize giden payı" },
    note: { en: "Rolling 12-month sums of both.", tr: "İkisinin de 12 aylık toplamı." },
    def: { en: "Central government interest expenditure as a share of tax revenue, both summed over twelve months.", tr: "Merkezi yönetim faiz harcamalarının vergi gelirlerine oranı; ikisi de on iki aylık toplam." },
    source: { en: "Ministry of Treasury and Finance, via TCMB EVDS", tr: "Hazine ve Maliye Bakanlığı, TCMB EVDS üzerinden" },
    codes: ["TP.KB.GID152", "TP.KB.GEL003"], original: EVDS,
  },
  taxReal: {
    id: "taxReal", freq: "M", unit: "pct", dp: 1, chgDp: 1, yoyMin: 3, analysis: "#revenue",
    label: { en: "Real tax revenue", tr: "Reel vergi geliri" },
    metric: { en: "Tax revenue, real change on a year earlier", tr: "Vergi gelirleri, yıllık reel değişim" },
    subj: { en: "real tax revenue growth", tr: "reel vergi geliri artışı" },
    note: { en: "Monthly tax revenue deflated by CPI.", tr: "Aylık vergi geliri, TÜFE ile arındırılmış." },
    def: { en: "Tax revenue this month against the same month a year earlier, after consumer inflation.", tr: "Bu ayki vergi gelirinin bir yıl önceki aynı aya göre, tüketici enflasyonundan arındırılmış değişimi." },
    source: { en: "Ministry of Treasury and Finance, via TCMB EVDS; inflation: TÜİK", tr: "Hazine ve Maliye Bakanlığı, TCMB EVDS üzerinden; enflasyon: TÜİK" },
    deriv: { en: "(1 + nominal growth) ÷ (1 + CPI inflation) − 1, month on the same month a year earlier.", tr: "(1 + nominal artış) ÷ (1 + TÜFE enflasyonu) − 1; bir yıl önceki aynı aya göre." },
    codes: ["TP.KB.GEL003", "TP.TUKFIY2025.GENEL"], original: EVDS,
  },
};

// ───────────────────────────────────────────── formatting ──
const dec = (v: number, dp: number, l: Locale) => {
  const [i, f] = Math.abs(v).toFixed(dp).split(".");
  const tr = l === "tr";
  return `${i.replace(/\B(?=(\d{3})+(?!\d))/g, tr ? "." : ",")}${f ? `${tr ? "," : "."}${f}` : ""}`;
};
const signOf = (v: number, dp: number) => {
  const r = Number(v.toFixed(dp));
  return r > 0 ? "+" : r < 0 ? MINUS : "±";
};
const neg = (v: number, dp: number) => (Number(v.toFixed(dp)) < 0 ? MINUS : "");

/** Word joiner: keeps a sign with the "₺", "$" or "%" that follows it when the line wraps. */
const WJ = "\u2060";
const glued = (sign: string) => (sign ? sign + WJ : "");

/** A level, as it prints beside a figure: "30.1%", "₺51.16", "−$38.4bn", "32.4 mn". */
export function fmtValue(v: number | null | undefined, unit: MUnit, dp: number, l: Locale): string {
  if (v == null || !Number.isFinite(v)) return "—";
  const d = dec(v, dp, l), s = neg(v, dp);
  switch (unit) {
    case "pct": return l === "tr" ? `%${s}${d}` : `${s}${d}%`;
    case "fx": return `${s}₺${d}`;
    case "usdbn": return l === "tr" ? `${glued(s)}$${d} milyar` : `${glued(s)}$${d}bn`;
    case "mn":
    case "count": return l === "tr" ? `${s}${d} milyon` : `${s}${d} mn`;
    case "trytrn": return l === "tr" ? `${glued(s)}₺${d} trilyon` : `${glued(s)}₺${d}trn`;
    case "trybn": return l === "tr" ? `${glued(s)}₺${d} milyar` : `${glued(s)}₺${d}bn`;
    case "num": return `${s}${d}`;
  }
}

/** An axis tick: the unit's sign without the scale word (the title carries it). */
export function fmtTick(v: number, unit: MUnit, dp: number, l: Locale): string {
  const d = dec(v, dp, l), s = neg(v, dp);
  switch (unit) {
    case "pct": return l === "tr" ? `%${s}${d}` : `${s}${d}%`;
    case "fx":
    case "trytrn":
    case "trybn": return `${s}₺${d}`;
    case "usdbn": return `${s}$${d}`;
    case "mn":
    case "count":
    case "num": return `${s}${d}`;
  }
}

/** How a measure's change is counted: points for a rate, percent for a price or a nominal lira stock, units otherwise. */
export const changeKind = (unit: MUnit): "pp" | "rel" | "abs" => (unit === "pct" ? "pp" : unit === "fx" || unit === "count" || unit === "trytrn" ? "rel" : "abs");

/** A change: "+0.3 pp" / "+0,3 puan", "+20.0%" / "+%20,0", "−$4.1bn" / "−$4,1 milyar". */
export function fmtChange(v: number | null | undefined, unit: MUnit, dp: number, l: Locale): string {
  if (v == null || !Number.isFinite(v)) return "—";
  const s = signOf(v, dp), d = dec(Number(v.toFixed(dp)), dp, l);
  switch (changeKind(unit)) {
    case "pp": return `${s}${d} ${l === "tr" ? "puan" : "pp"}`;
    case "rel": return l === "tr" ? `${glued(s)}%${d}` : `${s}${d}%`;
    case "abs": {
      const cur = unit === "usdbn" ? "$" : unit === "trybn" ? "₺" : "";
      if (cur) return l === "tr" ? `${glued(s)}${cur}${d} milyar` : `${glued(s)}${cur}${d}bn`;
      return unit === "num" ? `${s}${d}` : l === "tr" ? `${s}${d} milyon` : `${s}${d} mn`;
    }
  }
}

// ───────────────────────────────────────────── periods ──
/** 'YYYYQn' → n quarters later. */
export function shiftQuarter(q: string, n: number): string {
  const m = /^(\d{4})Q([1-4])$/.exec(q);
  if (!m) return q;
  const t = Number(m[1]) * 4 + Number(m[2]) - 1 + n;
  return `${Math.floor(t / 4)}Q${(t % 4) + 1}`;
}

/** EVDS 'YYYY-MM-DD' rows to this engine's periods: 'YYYY-MM', 'YYYYQn' (quarter of the month) or the date itself. */
export function toMacroPts(rows: readonly { period_date: string; value: number | null }[] | undefined, f: MFreq): Pt[] {
  if (!rows) return [];
  const key = (d: string) => (f === "W" ? d.slice(0, 10) : f === "Q" ? `${d.slice(0, 4)}Q${Math.floor((Number(d.slice(5, 7)) - 1) / 3) + 1}` : d.slice(0, 7));
  const by = new Map<string, number | null>();
  for (const r of rows) by.set(key(r.period_date), r.value == null || !Number.isFinite(r.value) ? null : r.value);
  return [...by.entries()].sort((a, b) => a[0].localeCompare(b[0])).map(([period, value]) => ({ period, value }));
}

function prevIdx(pts: readonly Pt[], i: number, f: MFreq): number {
  if (f === "W") return prevIndex(pts, i, "W");
  const j = i - 1;
  if (j < 0) return -1;
  const want = f === "Q" ? shiftQuarter(pts[i].period, -1) : shiftMonth(pts[i].period, -1);
  return pts[j].period === want ? j : -1;
}
function yearIdx(pts: readonly Pt[], i: number, f: MFreq): number {
  if (f === "W") return yearAgoIndex(pts, i, "W");
  const want = f === "Q" ? shiftQuarter(pts[i].period, -4) : shiftMonth(pts[i].period, -12);
  for (let j = i - 1; j >= 0; j--) {
    if (pts[j].period === want) return j;
    if (pts[j].period < want) break;
  }
  return -1;
}

/** The month a period falls in, for cutting at a view month ('YYYYQn' counts at its last month). */
export function periodMonth(p: string, f: MFreq): string {
  if (f === "Q") return `${p.slice(0, 4)}-${String(Number(p.slice(5)) * 3).padStart(2, "0")}`;
  return p.slice(0, 7);
}

const MON: Record<Locale, string[]> = {
  en: ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"],
  tr: ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"],
};
export const periodShortM = (p: string, f: MFreq, l: Locale) => (f === "Q" ? quarterShort(p, l) : f === "W" ? dayShort(p, l) : monthShort(p, l));
export const periodLongM = (p: string, f: MFreq, l: Locale) =>
  f === "Q" ? (l === "tr" ? `${p.slice(0, 4)} ${p.slice(5)}. çeyrek` : `Q${p.slice(5)} ${p.slice(0, 4)}`)
    : f === "W" ? (l === "tr" ? `${dayShort(p, l)} haftası` : `the week to ${dayShort(p, l)}`)
      : monthLong(p, l);

// ───────────────────────────────────────────── analysis ──
export interface MacroStreak { n: number; dir: 1 | -1 | 0; baseIdx: number }

export function macroStreak(pts: readonly Pt[], f: MFreq): MacroStreak {
  let n = 0, dir: 1 | -1 | 0 = 0;
  for (let i = pts.length - 1; i > 0; i--) {
    const j = prevIdx(pts, i, f);
    const a = pts[i].value, b = j >= 0 ? pts[j].value : null;
    if (j < 0 || a == null || b == null) break;
    const s = a > b ? 1 : a < b ? -1 : 0;
    if (s === 0) break;
    if (dir === 0) dir = s;
    if (s !== dir) break;
    n++;
  }
  return { n, dir, baseIdx: pts.length - 1 - n };
}

export interface MacroAnalysis {
  m: MacroMeasure;
  empty: boolean;
  /** The series, non-null values only, oldest first, cut at the view date. */
  sec: Pt[];
  last: Pt | null;
  prev: Pt | null;
  year: Pt | null;
  /** Change on the previous period and on a year earlier, in the measure's change units. */
  chgPrev: number | null;
  chgYear: number | null;
  streak: MacroStreak;
  extreme: Extreme | null;
}

const change = (unit: MUnit, now: number, then: number) => (changeKind(unit) === "rel" ? (then ? (now / then - 1) * 100 : null) : now - then);

export function analyseMacro(m: MacroMeasure, series: readonly Pt[], month: string | null = null): MacroAnalysis {
  const sec = series.filter((r) => r.value != null && (month == null || periodMonth(r.period, m.freq) <= month));
  const base: MacroAnalysis = { m, empty: true, sec, last: null, prev: null, year: null, chgPrev: null, chgYear: null, streak: { n: 0, dir: 0, baseIdx: 0 }, extreme: null };
  if (!sec.length) return base;
  const k = sec.length - 1;
  const last = sec[k];
  const pi = prevIdx(sec, k, m.freq), yi = yearIdx(sec, k, m.freq);
  const prev = pi >= 0 ? sec[pi] : null, year = yi >= 0 ? sec[yi] : null;
  const lv = last.value as number;
  return {
    m, empty: false, sec, last, prev, year,
    chgPrev: prev ? change(m.unit, lv, prev.value as number) : null,
    chgYear: year ? change(m.unit, lv, year.value as number) : null,
    streak: macroStreak(sec, m.freq), extreme: extreme(sec),
  };
}

export const MACRO_STREAK_MIN: Record<MFreq, number> = { M: 6, Q: 4, W: 8 };
const EXTREME_MIN: Record<MFreq, number> = { M: 12, Q: 6, W: 26 };
const HISTORY_MIN: Record<MFreq, number> = { M: 24, Q: 12, W: 104 };
/** Capitalise the first letter in the sentence's own language: Turkish turns "i" into "İ", English must not. */
const sentence = (s: string, l: Locale) => s.charAt(0).toLocaleUpperCase(l === "tr" ? "tr" : "en") + s.slice(1);

export type MacroHeadlineKind = "topic" | "streak" | "extreme" | "yoy" | "level";

/** The finding: one whole sentence per branch and language. */
export function macroHeadline(a: MacroAnalysis, l: Locale): { kind: MacroHeadlineKind; text: string } {
  const { m } = a;
  if (a.empty || !a.last) return { kind: "topic", text: sentence(m.metric[l], l) };
  const subj = m.subj[l], Subj = sentence(subj, l);
  const lv = a.last.value as number;
  const units = { M: { en: "months", tr: "aydır" }, Q: { en: "quarters", tr: "çeyrektir" }, W: { en: "weeks", tr: "haftadır" } }[m.freq];
  const deficitAt = (...vals: (number | null | undefined)[]) => !!m.deficit && vals.every((v) => v != null && v < 0);
  const Def = m.deficit ? sentence(m.deficit[l], l) : "";

  if (a.streak.n >= MACRO_STREAK_MIN[m.freq]) {
    const up = a.streak.dir > 0, n = a.streak.n;
    if (deficitAt(lv, a.sec[a.streak.baseIdx]?.value)) return { kind: "streak", text: l === "en"
      ? `The ${m.deficit!.en} has ${up ? "narrowed" : "widened"} for ${n} straight ${units.en}`
      : `${Def} ${n} ${units.tr} kesintisiz ${up ? "daralıyor" : "genişliyor"}` };
    return { kind: "streak", text: l === "en"
      ? `${Subj} has ${up ? "risen" : "fallen"} for ${n} straight ${units.en}`
      : `${Subj} ${n} ${units.tr} kesintisiz ${up ? "yükseliyor" : "düşüyor"}` };
  }

  const ex = a.extreme;
  if (ex && ex.run >= EXTREME_MIN[m.freq] && (!ex.sinceStart || a.sec.length > HISTORY_MIN[m.freq])) {
    const hi = ex.dir > 0;
    const p = ex.sinceStart ? a.sec[0].period : a.sec[ex.sinceIdx].period;
    const y = p.slice(0, 4);
    const when = m.freq === "Q" ? { en: `Q${p.slice(5)} ${y}`, tr: `${y} ${p.slice(5)}. çeyrek` } : m.freq === "W" ? { en: dayShort(p, "en"), tr: dayShort(p, "tr") } : { en: `${MON.en[Number(p.slice(5, 7)) - 1]} ${y}`, tr: `${MON.tr[Number(p.slice(5, 7)) - 1]} ${y}` };
    const trSince = m.freq === "Q" ? `${when.tr}ten` : `${when.tr}'${trAbl(y)}`;
    const deficit = deficitAt(lv);
    const word = deficit ? { en: hi ? "narrowest" : "widest", tr: hi ? "en dar" : "en geniş" } : { en: hi ? "highest" : "lowest", tr: hi ? "en yüksek" : "en düşük" };
    const who = deficit ? { en: `The ${m.deficit!.en}`, tr: Def } : { en: Subj, tr: Subj };
    if (ex.sinceStart) return { kind: "extreme", text: l === "en"
      ? `${who.en} is at its ${word.en} in data back to ${when.en}`
      : `${who.tr}, verinin başladığı ${trSince} bu yana ${word.tr} düzeyde` };
    return { kind: "extreme", text: l === "en"
      ? `${who.en} is at its ${word.en} since ${when.en}`
      : `${who.tr} ${trSince} bu yana ${word.tr} düzeyde` };
  }

  if (a.chgYear != null && a.year && Math.abs(a.chgYear) >= m.yoyMin) {
    const up = a.chgYear > 0;
    const d = dec(a.chgYear, m.chgDp, l);
    const amount = { pp: { en: `${d} points`, tr: `${d} puan` }, rel: { en: `${d}%`, tr: `%${d}` }, abs: m.unit === "usdbn" ? { en: `$${d}bn`, tr: `${d} milyar dolar` } : m.unit === "trybn" ? { en: `₺${d}bn`, tr: `₺${d} milyar` } : m.unit === "num" ? { en: d, tr: d } : { en: `${d} million`, tr: `${d} milyon` } }[changeKind(m.unit)];
    if (deficitAt(lv, a.year.value)) return { kind: "yoy", text: l === "en"
      ? `The ${m.deficit!.en} is ${amount.en} ${up ? "narrower" : "wider"} than a year earlier`
      : `${Def} bir yıl öncesine göre ${amount.tr} ${up ? "daraldı" : "genişledi"}` };
    return { kind: "yoy", text: l === "en"
      ? `${Subj} is ${amount.en} ${up ? "higher" : "lower"} than a year earlier`
      : `${Subj} bir yıl öncesine göre ${amount.tr} daha ${up ? "yüksek" : "düşük"}` };
  }

  if (m.gdpShare) {
    const deficit = deficitAt(lv);
    const g = fmtValue(deficit ? -lv : lv, m.unit, m.dp, l), when = periodLongM(a.last.period, m.freq, l);
    return { kind: "level", text: l === "en"
      ? `${deficit ? `The ${m.deficit!.en}` : Subj} was ${g} of GDP in ${when}`
      : `${deficit ? Def : Subj} ${when} itibarıyla GSYH'ye oranla ${g}` };
  }
  const v = fmtValue(lv, m.unit, m.dp, l);
  return { kind: "level", text: l === "en"
    ? `${Subj} was ${v} in ${periodLongM(a.last.period, m.freq, l)}`
    : `${Subj} ${periodLongM(a.last.period, m.freq, l)} itibarıyla ${v}` };
}

/** Points for the lead chart's window (2y/3y/all), widened to include a marked index. */
export function macroWindowStart(len: number, f: MFreq, range: "2y" | "3y" | "all", mustInclude?: number): number {
  const n = { M: { "2y": 24, "3y": 36 }, Q: { "2y": 8, "3y": 12 }, W: { "2y": 104, "3y": 156 } }[f];
  const span = range === "all" ? 1e9 : n[range];
  let from = Math.max(0, len - 1 - span);
  if (mustInclude != null && mustInclude >= 0 && mustInclude < from) from = Math.max(0, mustInclude - (f === "W" ? 4 : f === "Q" ? 1 : 2));
  return from;
}

/** Where the latest value sits in its own range over a window (default five years). */
export interface HistoryPosition { lo: Pt; hi: Pt; now: Pt; prior: Pt | null; from: string; share: number }
export function historyPosition(a: MacroAnalysis, years = 5): HistoryPosition | null {
  if (a.empty || !a.last) return null;
  const n = { M: 12, Q: 4, W: 52 }[a.m.freq] * years;
  const win = a.sec.slice(-(n + 1));
  if (win.length < 3) return null;
  let lo = win[0], hi = win[0];
  for (const p of win) { if ((p.value as number) < (lo.value as number)) lo = p; if ((p.value as number) > (hi.value as number)) hi = p; }
  const span = (hi.value as number) - (lo.value as number);
  return { lo, hi, now: a.last, prior: a.year, from: win[0].period, share: span ? ((a.last.value as number) - (lo.value as number)) / span : 0.5 };
}
