/**
 * The measures that open the three reference pages of Funding and liquidity
 * (/deposits, /liquidity, /market-risk) on the front frame, in the shape
 * lib/macro defines, and each page's frame spec. A measure keeps the cadence
 * it is published at: weekly bulletin, monthly ratio or quarterly filing.
 */
import type { EconomySpec } from "@/app/components/front/EconomyFrame";
import type { Pt } from "./findings";
import type { MacroMeasure } from "./macro";

const BDDK = "https://www.bddk.org.tr";
const EVDS = "https://evds3.tcmb.gov.tr";
const WEEKLY = { en: "BDDK weekly bulletin; Carthago calculation", tr: "BDDK haftalık bülteni; Carthago hesabı" };
const FILINGS = { en: "Banks' quarterly BRSA reports; Carthago calculation", tr: "Bankaların çeyreklik BDDK raporları; Carthago hesabı" };
const TCMB = { en: "TCMB, via EVDS", tr: "TCMB, EVDS üzerinden" };
const YEAR = { en: "On the same week a year earlier.", tr: "Bir yıl önceki aynı haftaya göre." };
const PUBLIC = { en: "State-owned banks.", tr: "Kamu bankaları." };
const PRIVATE = { en: "Domestic private and foreign-owned banks.", tr: "Yerli özel ve yabancı sermayeli bankalar." };
const FLOOR = { en: "The regulatory minimum is 100%.", tr: "Yasal alt sınır %100." };

/** Chart rows for one series → the frame's points. */
export const frontPts = (rows: readonly { period: string; value: number | null }[]): Pt[] => rows.map((r) => ({ period: r.period, value: r.value }));

export const DEPOSITS_MEASURES: Record<string, MacroMeasure> = {
  growth: {
    id: "growth", freq: "W", unit: "pct", dp: 1, chgDp: 1, yoyMin: 2,
    label: { en: "Deposit growth", tr: "Mevduat büyümesi" },
    metric: { en: "Deposits, change on a year earlier", tr: "Mevduat, yıllık değişim" },
    subj: { en: "yearly deposit growth", tr: "yıllık mevduat büyümesi" },
    note: { en: "All currencies, in lira, before inflation.", tr: "Tüm para birimleri, TL karşılığı, enflasyon dahil." },
    def: { en: `Total deposits of the banking sector in lira. ${YEAR.en}`, tr: `Bankacılık sektörünün TL karşılığı toplam mevduatı. ${YEAR.tr}` },
    source: WEEKLY, codes: [], original: BDDK,
  },
  real: {
    id: "real", freq: "W", unit: "pct", dp: 1, chgDp: 1, yoyMin: 2,
    label: { en: "Real growth", tr: "Reel büyüme" },
    metric: { en: "Deposits, real change on a year earlier", tr: "Mevduat, yıllık reel değişim" },
    subj: { en: "real deposit growth", tr: "reel mevduat büyümesi" },
    note: { en: "After consumer inflation. Below zero, deposits lose to prices.", tr: "Tüketici enflasyonundan arındırılmış. Sıfırın altında mevduat fiyatların gerisinde kalır." },
    def: { en: "Yearly deposit growth deflated by yearly consumer inflation in the same month.", tr: "Yıllık mevduat büyümesinin aynı ayın yıllık tüketici enflasyonuyla arındırılmış hali." },
    source: { en: "BDDK; TÜİK consumer prices; Carthago calculation", tr: "BDDK; TÜİK tüketici fiyatları; Carthago hesabı" },
    deriv: { en: "(1 + deposit growth) ÷ (1 + inflation) − 1.", tr: "(1 + mevduat büyümesi) ÷ (1 + enflasyon) − 1." },
    codes: ["TP.TUKFIY2025.GENEL"], original: BDDK,
  },
  lira: {
    id: "lira", freq: "W", unit: "pct", dp: 1, chgDp: 1, yoyMin: 2,
    label: { en: "Lira deposits", tr: "TL mevduat büyümesi" },
    metric: { en: "Lira deposits, change on a year earlier", tr: "TL mevduat, yıllık değişim" },
    subj: { en: "yearly growth in lira deposits", tr: "yıllık TL mevduat büyümesi" },
    note: { en: "Lira accounts only, so the exchange rate plays no part.", tr: "Yalnız TL hesaplar; kur etkisi yoktur." },
    def: { en: `Lira deposits of the banking sector. ${YEAR.en}`, tr: `Bankacılık sektörünün TL mevduatı. ${YEAR.tr}` },
    source: WEEKLY, codes: [], original: BDDK,
  },
  fx: {
    id: "fx", freq: "W", unit: "pct", dp: 1, chgDp: 1, yoyMin: 1,
    label: { en: "FX share", tr: "YP payı" },
    metric: { en: "Foreign-currency share of deposits", tr: "Mevduatta yabancı para payı" },
    subj: { en: "the foreign-currency share of deposits", tr: "mevduatta yabancı para payı" },
    note: { en: "Gold accounts included. A weaker lira raises it too.", tr: "Altın hesapları dahil. Liranın değer kaybı da payı yükseltir." },
    def: { en: "Foreign-currency and precious-metal deposits, at their lira value, divided by all deposits.", tr: "Döviz ve kıymetli maden mevduatının TL karşılığının toplam mevduata oranı." },
    source: WEEKLY, codes: [], original: BDDK,
  },
  demand: {
    id: "demand", freq: "W", unit: "pct", dp: 1, chgDp: 1, yoyMin: 1,
    label: { en: "Demand share", tr: "Vadesiz payı" },
    metric: { en: "Demand deposits, share of the total", tr: "Vadesiz mevduatın toplamdaki payı" },
    subj: { en: "the share of demand deposits", tr: "vadesiz mevduatın payı" },
    note: { en: "Money banks pay little for, and savers can withdraw at any time.", tr: "Bankaya maliyeti düşük, sahibinin her an çekebileceği para." },
    def: { en: "Demand deposits of households, companies and public bodies divided by all deposits.", tr: "Gerçek kişi, ticari ve resmî kuruluş vadesiz mevduatının toplam mevduata oranı." },
    source: WEEKLY, codes: [], original: BDDK,
  },
  ldr: {
    id: "ldr", freq: "M", unit: "pct", dp: 1, chgDp: 1, yoyMin: 1,
    label: { en: "Loans / deposits", tr: "Kredi / mevduat" },
    metric: { en: "Loans as a share of deposits", tr: "Kredilerin mevduata oranı" },
    subj: { en: "the loan-to-deposit ratio", tr: "kredi/mevduat oranı" },
    note: { en: "All currencies. Development and investment banks take no deposits and are left out.", tr: "Tüm para birimleri. Mevduat toplamayan kalkınma ve yatırım bankaları hariç." },
    def: { en: "The ratio BDDK publishes: cash loans divided by deposits, excluding development and investment banks.", tr: "BDDK'nın yayımladığı oran: nakdi kredilerin mevduata oranı, kalkınma ve yatırım bankaları hariç." },
    source: { en: "BDDK monthly bulletin, ratios", tr: "BDDK aylık bülteni, rasyolar" }, codes: [], original: BDDK,
  },
};

export const LIQUIDITY_MEASURES: Record<string, MacroMeasure> = {
  private: {
    id: "private", freq: "W", unit: "pct", dp: 1, chgDp: 1, yoyMin: 2,
    label: { en: "Lira loans / deposits, private", tr: "TL kredi / mevduat, özel" },
    metric: { en: "Private banks, lira loans over deposits", tr: "Özel bankalar, TL kredinin mevduata oranı" },
    subj: { en: "private banks' lira loan-to-deposit ratio", tr: "özel bankalarda TL kredi/mevduat oranı" },
    note: { en: `${PRIVATE.en} At 100%, every lira deposited has been lent.`, tr: `${PRIVATE.tr} %100'de, toplanan her lira krediye gitmiştir.` },
    def: { en: `Lira loans divided by lira deposits. ${PRIVATE.en}`, tr: `TL kredilerin TL mevduata oranı. ${PRIVATE.tr}` },
    source: WEEKLY, codes: [], original: BDDK,
  },
  state: {
    id: "state", freq: "W", unit: "pct", dp: 1, chgDp: 1, yoyMin: 2,
    label: { en: "Lira loans / deposits, state", tr: "TL kredi / mevduat, kamu" },
    metric: { en: "State banks, lira loans over deposits", tr: "Kamu bankaları, TL kredinin mevduata oranı" },
    subj: { en: "state banks' lira loan-to-deposit ratio", tr: "kamu bankalarında TL kredi/mevduat oranı" },
    note: { en: `${PUBLIC.en} At 100%, every lira deposited has been lent.`, tr: `${PUBLIC.tr} %100'de, toplanan her lira krediye gitmiştir.` },
    def: { en: `Lira loans divided by lira deposits. ${PUBLIC.en}`, tr: `TL kredilerin TL mevduata oranı. ${PUBLIC.tr}` },
    source: WEEKLY, codes: [], original: BDDK,
  },
  lcr: {
    id: "lcr", freq: "Q", unit: "pct", dp: 0, chgDp: 0, yoyMin: 5,
    label: { en: "Liquidity coverage", tr: "Likidite karşılama" },
    metric: { en: "Liquidity coverage ratio (LCR)", tr: "Likidite karşılama oranı (LKO)" },
    subj: { en: "the liquidity coverage ratio", tr: "likidite karşılama oranı" },
    note: { en: `Cash-like assets against a month of stress. ${FLOOR.en}`, tr: `Bir aylık sıkışıklığa karşı nakde çevrilebilir varlıklar. ${FLOOR.tr}` },
    def: { en: "High-quality liquid assets divided by the net cash outflow expected in thirty days of stress. The sector figure is the asset-weighted median of reporting banks.", tr: "Yüksek kaliteli likit varlıkların, otuz günlük stres döneminde beklenen net nakit çıkışına oranı. Sektör rakamı, raporlayan bankaların aktif ağırlıklı medyanıdır." },
    source: FILINGS, codes: [], original: BDDK,
  },
  nsfr: {
    id: "nsfr", freq: "Q", unit: "pct", dp: 0, chgDp: 0, yoyMin: 3,
    label: { en: "Stable funding", tr: "İstikrarlı fonlama" },
    metric: { en: "Net stable funding ratio (NSFR)", tr: "Net istikrarlı fonlama oranı (NİFO)" },
    subj: { en: "the net stable funding ratio", tr: "net istikrarlı fonlama oranı" },
    note: { en: `Funding that stays for a year against assets that need it. ${FLOOR.en}`, tr: `Bir yıl kalıcı fonlamanın, buna ihtiyaç duyan varlıklara oranı. ${FLOOR.tr}` },
    def: { en: "Available stable funding divided by required stable funding. The sector figure is the asset-weighted median of reporting banks.", tr: "Mevcut istikrarlı fonlamanın gerekli istikrarlı fonlamaya oranı. Sektör rakamı, raporlayan bankaların aktif ağırlıklı medyanıdır." },
    source: FILINGS, codes: [], original: BDDK,
  },
  cbrt: {
    id: "cbrt", freq: "W", unit: "trybn", dp: 0, chgDp: 0, yoyMin: 1e9,
    label: { en: "Net CBRT funding", tr: "Net TCMB fonlaması" },
    metric: { en: "Net CBRT funding of banks, ₺ billion", tr: "TCMB'nin net fonlaması, milyar ₺" },
    subj: { en: "net central bank funding", tr: "net TCMB fonlaması" },
    note: { en: "Below zero, banks hold spare lira and the central bank takes it back.", tr: "Sıfırın altında bankaların elinde fazla lira vardır ve merkez bankası bunu geri çeker." },
    def: { en: "Lira the CBRT lends to banks minus the lira it takes back from them. Each week shows its last published day.", tr: "TCMB'nin bankalara verdiği lira eksi bankalardan geri çektiği lira. Her hafta, yayımlanan son günüyle gösterilir." },
    source: TCMB, codes: ["TP.APIFON3"], original: EVDS,
  },
  reserves: {
    id: "reserves", freq: "W", unit: "usdbn", dp: 1, chgDp: 1, yoyMin: 5,
    label: { en: "Net reserves", tr: "Net rezervler" },
    metric: { en: "CBRT net reserves, $ billion", tr: "TCMB net rezervleri, milyar $" },
    subj: { en: "the central bank's net reserves", tr: "merkez bankasının net rezervleri" },
    note: { en: "Swaps included. Derived from the central bank's balance sheet.", tr: "Swaplar dahil. Merkez bankası bilançosundan hesaplanır." },
    def: { en: "The CBRT's foreign-currency assets minus its foreign-currency liabilities, in dollars. The CBRT does not publish a net figure.", tr: "TCMB'nin döviz varlıkları eksi döviz yükümlülükleri, dolar cinsinden. TCMB net rakam yayımlamaz." },
    source: { en: "TCMB, via EVDS; Carthago calculation", tr: "TCMB, EVDS üzerinden; Carthago hesabı" }, codes: ["TP.BL054", "TP.BL122", "TP.DK.USD.A"], original: EVDS,
  },
};

export const MARKET_RISK_MEASURES: Record<string, MacroMeasure> = {
  nop: {
    id: "nop", freq: "Q", unit: "pct", dp: 1, chgDp: 1, yoyMin: 1,
    label: { en: "FX position / capital", tr: "YP pozisyon / özkaynak" },
    metric: { en: "Net FX position over regulatory capital", tr: "Net döviz pozisyonunun özkaynağa oranı" },
    subj: { en: "banks' net FX position over capital", tr: "bankaların özkaynağa oranla döviz pozisyonu" },
    note: { en: "The legal limit is 20% either way.", tr: "Yasal sınır, iki yönde de %20." },
    def: { en: "Net foreign-currency position, derivatives included, divided by regulatory capital, summed over reporting banks. Above zero, banks gain when the lira weakens.", tr: "Türevler dahil net döviz pozisyonunun yasal özkaynağa oranı, raporlayan bankaların toplamı. Sıfırın üstünde bankalar liranın değer kaybından kazanır." },
    source: FILINGS, codes: [], original: BDDK,
  },
  gap: {
    id: "gap", freq: "Q", unit: "pct", dp: 1, chgDp: 1, yoyMin: 1,
    label: { en: "One-year rate gap", tr: "Bir yıllık faiz açığı" },
    metric: { en: "Repricing gap within a year, share of assets", tr: "Bir yıl içinde yeniden fiyatlama farkı / aktif" },
    subj: { en: "the one-year repricing gap", tr: "bir yıllık yeniden fiyatlama farkı" },
    note: { en: "Below zero, more debt than assets reprices within a year, so rate cuts help.", tr: "Sıfırın altında, bir yıl içinde yükümlülükler varlıklardan fazla yeniden fiyatlanır; faiz indirimi lehtedir." },
    def: { en: "Assets minus liabilities whose interest rate resets within one year, divided by total assets, summed over reporting banks. Participation banks that do not publish the schedule are left out.", tr: "Faizi bir yıl içinde değişecek varlıklar eksi yükümlülüklerin toplam aktife oranı, raporlayan bankaların toplamı. Tabloyu yayımlamayan katılım bankaları dahil değildir." },
    source: FILINGS, codes: [], original: BDDK,
  },
  net: {
    id: "net", freq: "M", unit: "trybn", dp: 0, chgDp: 0, yoyMin: 1e9,
    label: { en: "Net FX position", tr: "Net döviz pozisyonu" },
    metric: { en: "Net FX position, ₺ billion", tr: "Net döviz pozisyonu, milyar ₺" },
    subj: { en: "the sector's net FX position", tr: "sektörün net döviz pozisyonu" },
    note: { en: "On- and off-balance-sheet positions together, the whole sector.", tr: "Bilanço içi ve bilanço dışı pozisyonların toplamı, tüm sektör." },
    def: { en: "The banking sector's net general foreign-currency position in the monthly bulletin.", tr: "Bankacılık sektörünün aylık bültendeki yabancı para net genel pozisyonu." },
    source: { en: "BDDK monthly bulletin", tr: "BDDK aylık bülteni" }, codes: [], original: BDDK,
  },
  fairValue: {
    id: "fairValue", freq: "W", unit: "pct", dp: 1, chgDp: 1, yoyMin: 1,
    label: { en: "Securities at market value", tr: "Piyasa değerli menkul" },
    metric: { en: "Securities carried at market value, share", tr: "Piyasa değeriyle izlenen menkul payı" },
    subj: { en: "the share of securities carried at market value", tr: "piyasa değeriyle izlenen menkul kıymetlerin payı" },
    note: { en: "Their price moves reach profit or equity; the rest are held at cost.", tr: "Fiyat değişimleri kâra veya özkaynağa yansır; kalanı maliyetle izlenir." },
    def: { en: "Securities at fair value through profit or loss and through other comprehensive income, divided by the whole portfolio.", tr: "Gerçeğe uygun değer farkı kâr/zarara ve diğer kapsamlı gelire yansıtılan menkul kıymetlerin toplam portföye oranı." },
    source: WEEKLY, codes: [], original: BDDK,
  },
};

const SECTOR = { href: "/", label: { en: "Banking sector", tr: "Bankacılık sektörü" } };
const FUNDING = { href: "/funding", label: { en: "Funding and liquidity", tr: "Fonlama ve likidite" } };

export const DEPOSITS_SPEC: EconomySpec = {
  path: "/deposits", registry: DEPOSITS_MEASURES,
  crumbs: [SECTOR, FUNDING, { label: { en: "Deposits", tr: "Mevduat" } }],
  band: { en: "Deposits at a glance", tr: "Mevduatın özeti" },
  measures: ["growth", "real", "lira", "fx", "demand", "ldr"],
  anchors: { growth: "#growth", real: "#growth", lira: "#currency", fx: "#currency", demand: "#maturity", ldr: "#loan-funding" },
  next: [
    { label: { en: "Liquidity in lira and foreign currency", tr: "Lira ve döviz likiditesi" }, href: "/liquidity" },
    { label: { en: "What banks pay for deposits", tr: "Bankaların mevduata ödediği faiz" }, href: "/rates" },
  ],
};

export const LIQUIDITY_SPEC: EconomySpec = {
  path: "/liquidity", registry: LIQUIDITY_MEASURES,
  crumbs: [SECTOR, FUNDING, { label: { en: "Liquidity", tr: "Likidite" } }],
  band: { en: "Liquidity at a glance", tr: "Likiditenin özeti" },
  measures: ["private", "state", "lcr", "nsfr", "cbrt", "reserves"],
  anchors: { private: "#lira-funding", state: "#lira-funding", lcr: "#liquidity-ratios", nsfr: "#liquidity-ratios", cbrt: "#lira-funding", reserves: "#reserves" },
  next: [
    { label: { en: "Deposit growth, currency and maturity", tr: "Mevduatın büyümesi, para birimi ve vadesi" }, href: "/deposits" },
    { label: { en: "The central bank's rates", tr: "Merkez bankası faizleri" }, href: "/rates" },
  ],
};

export const MARKET_RISK_SPEC: EconomySpec = {
  path: "/market-risk", registry: MARKET_RISK_MEASURES,
  crumbs: [SECTOR, FUNDING, { label: { en: "Market risk", tr: "Piyasa riski" } }],
  band: { en: "Market risk at a glance", tr: "Piyasa riskinin özeti" },
  measures: ["nop", "gap", "net", "fairValue"],
  anchors: { nop: "#fx-position", gap: "#repricing", net: "#fx-position", fairValue: "#securities" },
  next: [
    { label: { en: "How banks fund themselves", tr: "Bankaların fonlaması" }, href: "/funding" },
    { label: { en: "Interest margins", tr: "Faiz marjları" }, href: "/profitability" },
  ],
};
