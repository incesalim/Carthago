/**
 * The six measures that open /funds on the front frame, in the shape lib/macro
 * defines (one national series each, monthly), and the page's frame spec.
 */
import type { EconomySpec } from "@/app/components/front/EconomyFrame";
import type { MacroMeasure } from "./macro";

const TEFAS = "https://www.tefas.gov.tr";
const SRC = { en: "TEFAS, daily fund data", tr: "TEFAS, günlük fon verileri" };
const SAMPLE = { en: "Last trading day of each month; the current month shows the latest trading day.", tr: "Her ayın son işlem günü; içinde bulunulan ay, son işlem gününü gösterir." };

export const FUND_MEASURES: Record<string, MacroMeasure> = {
  assets: {
    id: "assets", freq: "M", unit: "trytrn", dp: 2, chgDp: 1, yoyMin: 2,
    label: { en: "Fund assets", tr: "Fon büyüklüğü" },
    metric: { en: "Total fund assets, ₺ trillion", tr: "Fonların toplam büyüklüğü, trilyon ₺" },
    subj: { en: "the value of fund assets", tr: "fonların toplam büyüklüğü" },
    note: SAMPLE,
    def: { en: "The portfolio value of mutual funds, pension funds and exchange-traded funds on the last trading day of the month. Real-estate and venture-capital funds are left out because they are not priced daily.", tr: "Yatırım, emeklilik ve borsa yatırım fonlarının ayın son işlem günündeki portföy büyüklüğü. Gayrimenkul ve girişim sermayesi fonları günlük fiyatlanmadığı için dışarıda bırakılmıştır." },
    source: SRC, codes: [], original: TEFAS,
  },
  real: {
    id: "real", freq: "M", unit: "pct", dp: 1, chgDp: 1, yoyMin: 5,
    label: { en: "Real growth", tr: "Reel büyüme" },
    metric: { en: "Fund assets, real change on a year earlier", tr: "Fon büyüklüğü, yıllık reel değişim" },
    subj: { en: "real growth in fund assets", tr: "fon büyüklüğünün reel artışı" },
    note: { en: "Fund assets after consumer inflation.", tr: "Fon büyüklüğü, tüketici enflasyonundan arındırılmış." },
    def: { en: "Fund assets at month end against the same month a year earlier, after consumer inflation. It ends at the last month TÜİK has published an index for.", tr: "Ay sonu fon büyüklüğünün bir yıl önceki aynı aya göre, tüketici enflasyonundan arındırılmış değişimi. TÜİK'in endeks yayımladığı son ayda biter." },
    source: { en: "TEFAS; TÜİK consumer prices; Carthago calculation", tr: "TEFAS; TÜİK tüketici fiyatları; Carthago hesabı" },
    deriv: { en: "(Assets ÷ assets a year earlier) ÷ (CPI ÷ CPI a year earlier) − 1.", tr: "(Büyüklük ÷ bir yıl önceki büyüklük) ÷ (TÜFE ÷ bir yıl önceki TÜFE) − 1." },
    codes: ["TP.TUKFIY2025.GENEL"], original: TEFAS,
  },
  moneyMarket: {
    id: "moneyMarket", freq: "M", unit: "pct", dp: 1, chgDp: 1, yoyMin: 2,
    label: { en: "Money-market funds", tr: "Para piyasası fonları" },
    metric: { en: "Money-market funds' share of mutual-fund assets", tr: "Para piyasası fonlarının yatırım fonları içindeki payı" },
    subj: { en: "money-market funds' share", tr: "para piyasası fonlarının payı" },
    note: { en: "Of mutual-fund assets. The category closest to a deposit.", tr: "Yatırım fonları içinde. Mevduata en yakın fon türü." },
    def: { en: "Assets of mutual funds whose name marks them as money-market funds, as a share of all mutual-fund assets.", tr: "Adında para piyasası fonu olduğu belirtilen yatırım fonlarının büyüklüğünün tüm yatırım fonları içindeki payı." },
    source: SRC, deriv: { en: "Categories are read from fund names.", tr: "Kategoriler fon adlarından okunur." }, codes: [], original: TEFAS,
  },
  depositLike: {
    id: "depositLike", freq: "M", unit: "pct", dp: 1, chgDp: 1, yoyMin: 2,
    label: { en: "Held in deposits, repo", tr: "Mevduat ve repodaki pay" },
    metric: { en: "Deposits and repo in mutual-fund portfolios", tr: "Yatırım fonu portföylerinde mevduat ve repo payı" },
    subj: { en: "funds' share in deposits and repo", tr: "fonların mevduat ve repodaki payı" },
    note: { en: "Of mutual-fund portfolios, money-market instruments included.", tr: "Yatırım fonu portföyleri içinde; para piyasası araçları dahil." },
    def: { en: "Deposits, repo and money-market instruments as a share of mutual-fund portfolios, each fund weighted by its assets.", tr: "Mevduat, repo ve para piyasası araçlarının yatırım fonu portföyleri içindeki payı; her fon büyüklüğüyle ağırlıklandırılır." },
    source: SRC, codes: [], original: TEFAS,
  },
  investors: {
    id: "investors", freq: "M", unit: "mn", dp: 1, chgDp: 1, yoyMin: 0.5,
    label: { en: "Investor accounts", tr: "Yatırımcı hesabı" },
    metric: { en: "Investor accounts, millions", tr: "Yatırımcı hesabı, milyon" },
    subj: { en: "the number of investor accounts", tr: "yatırımcı hesabı sayısı" },
    note: { en: "Counted once per fund held: someone in three funds counts three times.", tr: "Tutulan her fon için bir kez sayılır: üç fonu olan kişi üç kez sayılır." },
    def: { en: "Investor accounts summed over mutual and pension funds. TEFAS does not publish the count for exchange-traded funds.", tr: "Yatırım ve emeklilik fonlarının yatırımcı hesabı toplamı. TEFAS, borsa yatırım fonları için bu sayıyı yayımlamıyor." },
    source: SRC, unitText: { en: "Millions of accounts, counted per fund", tr: "Milyon hesap, fon bazında sayılır" }, codes: [], original: TEFAS,
  },
  count: {
    id: "count", freq: "M", unit: "num", dp: 0, chgDp: 0, yoyMin: 25,
    label: { en: "Number of funds", tr: "Fon sayısı" },
    metric: { en: "Funds with a price at month end", tr: "Ay sonunda fiyatlanan fon sayısı" },
    subj: { en: "the number of funds", tr: "fon sayısı" },
    note: { en: "Mutual, pension and exchange-traded funds.", tr: "Yatırım, emeklilik ve borsa yatırım fonları." },
    def: { en: "Mutual, pension and exchange-traded funds with a published price on the last trading day of the month.", tr: "Ayın son işlem gününde fiyatı yayımlanan yatırım, emeklilik ve borsa yatırım fonlarının sayısı." },
    source: SRC, unitText: { en: "Funds", tr: "Fon" }, codes: [], original: TEFAS,
  },
};

export const FUNDS_SPEC: EconomySpec = {
  path: "/funds",
  registry: FUND_MEASURES,
  crumbs: [{ label: { en: "Markets and macro", tr: "Piyasalar ve makro" } }, { label: { en: "Funds", tr: "Fonlar" } }],
  band: { en: "Funds at a glance", tr: "Fonların özeti" },
  measures: ["assets", "real", "moneyMarket", "depositLike", "investors", "count"],
  anchors: { assets: "#size", real: "#size", moneyMarket: "#categories", depositLike: "#holdings", investors: "#investors", count: "#investors" },
  next: [
    { label: { en: "Which kinds of fund the money went to", tr: "Para hangi fon türlerine gitti" }, href: "#categories" },
    { label: { en: "What mutual funds hold", tr: "Yatırım fonlarının portföyünde ne var" }, href: "#holdings" },
    { label: { en: "The bank deposits funds compete with", tr: "Fonların yarıştığı banka mevduatı" }, href: "/deposits" },
  ],
};
