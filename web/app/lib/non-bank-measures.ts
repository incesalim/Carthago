/**
 * The measures that open /non-bank and /non-bank/share-of-banking on the front
 * frame, in the shape lib/macro defines (one national series each, monthly),
 * and the two pages' frame specs.
 */
import type { EconomySpec } from "@/app/components/front/EconomyFrame";
import type { MacroMeasure } from "./macro";

const BDDK = "https://www.bddk.org.tr";
const NB = { en: "BDDK, non-bank monthly bulletin", tr: "BDDK, banka dışı mali kuruluşlar aylık bülteni" };
const BOTH = { en: "BDDK, non-bank and banking sector monthly bulletins; Carthago calculation", tr: "BDDK, banka dışı ve bankacılık sektörü aylık bültenleri; Carthago hesabı" };
const THREE = { en: "Leasing, factoring and financing companies together.", tr: "Finansal kiralama, faktoring ve finansman şirketleri birlikte." };
const BOOK = { en: "The lending book is each company's financial assets at amortised cost, net of provisions: lease and factoring receivables and financing loans.", tr: "Kredi portföyü, şirketlerin itfa edilmiş maliyetle ölçülen net finansal varlıklarıdır: kiralama ve faktoring alacakları ile finansman kredileri." };

const segment = (id: string, label: MacroMeasure["label"], subj: MacroMeasure["subj"], note: MacroMeasure["note"]): MacroMeasure => ({
  id, freq: "M", unit: "pct", dp: 2, chgDp: 2, yoyMin: 0.1, label, subj, note,
  metric: { en: `${label.en}, percent of bank loans`, tr: `${label.tr}, banka kredilerine oranı` },
  def: { en: `${BOOK.en} It is divided by the banking sector's loans.`, tr: `${BOOK.tr} Bankacılık sektörünün kredilerine bölünür.` },
  source: BOTH, codes: [], original: BDDK,
});

export const NON_BANK_MEASURES: Record<string, MacroMeasure> = {
  assets: {
    id: "assets", freq: "M", unit: "trytrn", dp: 2, chgDp: 1, yoyMin: 2,
    label: { en: "Total assets", tr: "Toplam aktif" },
    metric: { en: "Assets of non-bank lenders, ₺ trillion", tr: "Banka dışı finansın aktifleri, trilyon ₺" },
    subj: { en: "the value of non-bank lenders' assets", tr: "banka dışı finansın aktif toplamı" },
    note: THREE,
    def: { en: "Total assets of financial leasing, factoring and financing companies at month end. Asset-management companies, which buy problem loans from banks, and savings-finance companies are not included.", tr: "Finansal kiralama, faktoring ve finansman şirketlerinin ay sonu toplam aktifleri. Bankalardan sorunlu kredi satın alan varlık yönetim şirketleri ve tasarruf finansman şirketleri dahil değildir." },
    source: NB, codes: [], original: BDDK,
  },
  real: {
    id: "real", freq: "M", unit: "pct", dp: 1, chgDp: 1, yoyMin: 3,
    label: { en: "Real growth", tr: "Reel büyüme" },
    metric: { en: "Assets, real change on a year earlier", tr: "Aktifler, yıllık reel değişim" },
    subj: { en: "real growth in non-bank lenders' assets", tr: "banka dışı finansın reel büyümesi" },
    note: { en: "Total assets after consumer inflation.", tr: "Toplam aktifler, tüketici enflasyonundan arındırılmış." },
    def: { en: "Total assets at month end against the same month a year earlier, after consumer inflation.", tr: "Ay sonu toplam aktiflerin bir yıl önceki aynı aya göre, tüketici enflasyonundan arındırılmış değişimi." },
    source: { en: "BDDK; TÜİK consumer prices; Carthago calculation", tr: "BDDK; TÜİK tüketici fiyatları; Carthago hesabı" },
    deriv: { en: "(Assets ÷ assets a year earlier) ÷ (CPI ÷ CPI a year earlier) − 1.", tr: "(Aktif ÷ bir yıl önceki aktif) ÷ (TÜFE ÷ bir yıl önceki TÜFE) − 1." },
    codes: ["TP.TUKFIY2025.GENEL"], original: BDDK,
  },
  book: {
    id: "book", freq: "M", unit: "trytrn", dp: 2, chgDp: 1, yoyMin: 2,
    label: { en: "Lending book", tr: "Kredi portföyü" },
    metric: { en: "Lending book, ₺ trillion", tr: "Kredi portföyü, trilyon ₺" },
    subj: { en: "non-bank lenders' lending book", tr: "banka dışı finansın kredi portföyü" },
    note: { en: "Lease receivables, factoring receivables and financing loans, net.", tr: "Kiralama alacakları, faktoring alacakları ve finansman kredileri, net." },
    def: BOOK, source: NB, codes: [], original: BDDK,
  },
  equity: {
    id: "equity", freq: "M", unit: "pct", dp: 1, chgDp: 1, yoyMin: 0.5,
    label: { en: "Equity / assets", tr: "Özkaynak / aktif" },
    metric: { en: "Equity as a share of assets", tr: "Özkaynağın aktife oranı" },
    subj: { en: "non-bank lenders' equity as a share of assets", tr: "banka dışı finansta özkaynağın aktife oranı" },
    note: THREE,
    def: { en: "Shareholders' equity of the three sectors divided by their total assets.", tr: "Üç sektörün özkaynak toplamının aktif toplamına oranı." },
    source: NB, codes: [], original: BDDK,
  },
  assetShare: {
    id: "assetShare", freq: "M", unit: "pct", dp: 2, chgDp: 2, yoyMin: 0.1,
    label: { en: "Share of assets", tr: "Aktif payı" },
    metric: { en: "Non-bank share of assets", tr: "Aktiflerde banka dışı pay" },
    subj: { en: "non-bank lenders' share of assets", tr: "banka dışı kuruluşların aktif payı" },
    note: { en: "Non-bank assets against bank and non-bank assets together.", tr: "Banka dışı aktiflerin, banka ve banka dışı aktif toplamına oranı." },
    def: { en: "Assets of leasing, factoring and financing companies divided by those assets plus the banking sector's.", tr: "Finansal kiralama, faktoring ve finansman şirketlerinin aktiflerinin, bunlar ile bankacılık sektörü aktiflerinin toplamına oranı." },
    source: BOTH, codes: [], original: BDDK,
  },
  creditShare: {
    id: "creditShare", freq: "M", unit: "pct", dp: 2, chgDp: 2, yoyMin: 0.1,
    label: { en: "Share of credit", tr: "Kredi payı" },
    metric: { en: "Non-bank share of credit", tr: "Kredilerde banka dışı pay" },
    subj: { en: "non-bank lenders' share of credit", tr: "banka dışı kuruluşların kredi payı" },
    note: { en: "The non-bank lending book against bank loans plus that book.", tr: "Banka dışı kredi portföyünün, banka kredileri ile bu portföyün toplamına oranı." },
    def: { en: `${BOOK.en} The share divides it by bank loans plus the book itself.`, tr: `${BOOK.tr} Pay, bu portföyün banka kredileri ile kendisinin toplamına oranıdır.` },
    source: BOTH, codes: [], original: BDDK,
  },
  gap: {
    id: "gap", freq: "M", unit: "pct", dp: 1, chgDp: 1, yoyMin: 2,
    label: { en: "Growth gap", tr: "Büyüme farkı" },
    metric: { en: "Credit growth, non-bank less banks, points", tr: "Kredi büyümesi, banka dışı eksi banka, puan" },
    subj: { en: "the growth gap between non-bank lenders and banks", tr: "banka dışı kuruluşlarla bankaların büyüme farkı" },
    note: { en: "Above zero, non-bank lenders grow faster than banks.", tr: "Sıfırın üstünde, banka dışı kuruluşlar bankalardan hızlı büyüyor demektir." },
    def: { en: "Yearly growth of the non-bank lending book minus yearly growth of bank loans, both in lira.", tr: "Banka dışı kredi portföyünün yıllık büyümesi eksi banka kredilerinin yıllık büyümesi; ikisi de TL cinsinden." },
    source: BOTH, unitText: { en: "Percentage points", tr: "Yüzde puan" }, codes: [], original: BDDK,
  },
  leasing: segment("leasing", { en: "Leasing", tr: "Finansal kiralama" }, { en: "leasing's book against bank loans", tr: "finansal kiralamanın banka kredilerine oranı" },
    { en: "Competes with equipment and investment loans.", tr: "Makine ve yatırım kredileriyle yarışır." }),
  factoring: segment("factoring", { en: "Factoring", tr: "Faktoring" }, { en: "factoring's book against bank loans", tr: "faktoringin banka kredilerine oranı" },
    { en: "Competes with working-capital loans.", tr: "İşletme sermayesi kredileriyle yarışır." }),
  financing: segment("financing", { en: "Financing", tr: "Finansman şirketleri" }, { en: "financing companies' book against bank loans", tr: "finansman şirketlerinin banka kredilerine oranı" },
    { en: "Competes with car and consumer loans.", tr: "Taşıt ve ihtiyaç kredileriyle yarışır." }),
};

const MARKETS = { label: { en: "Markets and macro", tr: "Piyasalar ve makro" } };

export const NON_BANK_SPEC: EconomySpec = {
  path: "/non-bank",
  registry: NON_BANK_MEASURES,
  crumbs: [MARKETS, { label: { en: "Non-bank lenders", tr: "Banka dışı finans" } }],
  band: { en: "Non-bank lenders at a glance", tr: "Banka dışı finansın özeti" },
  measures: ["assets", "real", "book", "equity"],
  anchors: { assets: "#size", real: "#size", book: "#sectors", equity: "#sectors" },
  next: [
    { label: { en: "How much of the banks' business they hold", tr: "Bankacılıktaki payları" }, href: "/non-bank/share-of-banking" },
    { label: { en: "The banks' own loan book", tr: "Bankaların kendi kredileri" }, href: "/credit" },
  ],
};

export const SHARE_SPEC: EconomySpec = {
  path: "/non-bank/share-of-banking",
  registry: NON_BANK_MEASURES,
  crumbs: [MARKETS, { href: "/non-bank", label: { en: "Non-bank lenders", tr: "Banka dışı finans" } }, { label: { en: "Share of banking", tr: "Bankacılıktaki pay" } }],
  band: { en: "Share of banking at a glance", tr: "Bankacılıktaki payın özeti" },
  measures: ["creditShare", "assetShare", "gap", "leasing", "factoring", "financing"],
  anchors: { creditShare: "#over-time", assetShare: "#over-time", gap: "#growth", leasing: "#segments", factoring: "#segments", financing: "#segments" },
  next: [
    { label: { en: "Size and growth of each sector", tr: "Her sektörün büyüklüğü ve büyümesi" }, href: "/non-bank" },
    { label: { en: "The banks' own loan book", tr: "Bankaların kendi kredileri" }, href: "/credit" },
  ],
};
