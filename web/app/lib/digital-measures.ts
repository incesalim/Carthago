/**
 * The six measures that open /digital on the front frame, in the shape
 * lib/macro defines (one national series each, quarterly or monthly), and the
 * page's frame spec. Definitions follow TBB's and TKBB's own notes.
 */
import type { EconomySpec } from "@/app/components/front/EconomyFrame";
import type { MacroMeasure } from "./macro";

const TBB = "https://www.tbb.org.tr";
const TKBB = "https://tkbb.org.tr";
const TBB_DIGITAL = { en: "TBB, digital, internet and mobile banking statistics", tr: "TBB, dijital, internet ve mobil bankacılık istatistikleri" };
const PER_BANK = { en: "Counted per bank: someone active at three banks counts three times.", tr: "Banka bazında sayılır: üç bankada aktif olan bir kişi üç kez sayılır." };

export const DIGITAL_MEASURES: Record<string, MacroMeasure> = {
  mobile: {
    id: "mobile", freq: "Q", unit: "mn", dp: 1, chgDp: 1, yoyMin: 1,
    label: { en: "Active mobile customers", tr: "Aktif mobil müşteri" },
    metric: { en: "Active mobile banking customers, millions", tr: "Aktif mobil bankacılık müşterisi, milyon" },
    subj: { en: "the number of active mobile customers", tr: "aktif mobil müşteri sayısı" },
    note: PER_BANK,
    def: { en: "Individual and corporate customers who logged in to mobile banking or made a transaction there at least once in the past three months, at the end of the quarter. Participation banks are not included.", tr: "Son üç ayda mobil bankacılığa en az bir kez giriş yapmış veya işlem yapmış bireysel ve kurumsal müşteriler, çeyrek sonu. Katılım bankaları dahil değildir." },
    source: TBB_DIGITAL, unitText: { en: "Millions of customers, counted per bank", tr: "Milyon müşteri, banka bazında sayılır" },
    codes: [], original: TBB,
  },
  transfers: {
    id: "transfers", freq: "Q", unit: "count", dp: 0, chgDp: 1, yoyMin: 5,
    label: { en: "Mobile transfers", tr: "Mobil transfer" },
    metric: { en: "Money transfers made on mobile, millions per quarter", tr: "Mobilden yapılan para transferi, çeyrekte milyon işlem" },
    subj: { en: "the number of mobile transfers", tr: "mobil transfer sayısı" },
    note: { en: "EFT, book transfers and foreign-currency transfers, including those between a customer's own accounts.", tr: "EFT, havale ve döviz transferleri; kişinin kendi hesapları arasındaki aktarımlar dahil." },
    def: { en: "The number of EFT, book and foreign-currency transfers completed in mobile banking during the quarter, individual and corporate customers together.", tr: "Çeyrek içinde mobil bankacılıktan tamamlanan EFT, havale ve döviz transferi sayısı; bireysel ve kurumsal müşteriler birlikte." },
    source: TBB_DIGITAL, codes: [], original: TBB,
  },
  realTransfers: {
    id: "realTransfers", freq: "Q", unit: "pct", dp: 1, chgDp: 1, yoyMin: 5,
    label: { en: "Transfer value, real growth", tr: "Transfer tutarı, reel" },
    metric: { en: "Value of mobile transfers, real change on a year earlier", tr: "Mobil transfer tutarı, yıllık reel değişim" },
    subj: { en: "real growth in mobile transfer value", tr: "mobil transfer tutarının reel büyümesi" },
    note: { en: "Lira value of mobile transfers after consumer inflation.", tr: "Mobil transferlerin TL tutarı, tüketici enflasyonundan arındırılmış." },
    def: { en: "The lira value of transfers completed in mobile banking during the quarter against the same quarter a year earlier, after consumer inflation.", tr: "Çeyrek içinde mobil bankacılıktan yapılan transferlerin TL tutarının bir yıl önceki aynı çeyreğe göre, tüketici enflasyonundan arındırılmış değişimi." },
    source: { en: "TBB and TÜİK; Carthago calculation", tr: "TBB ve TÜİK; Carthago hesabı" },
    deriv: { en: "(value ÷ value a year earlier) ÷ (quarter-average CPI ÷ quarter-average CPI a year earlier) − 1.", tr: "(tutar ÷ bir yıl önceki tutar) ÷ (çeyrek ortalaması TÜFE ÷ bir yıl önceki çeyrek ortalaması TÜFE) − 1." },
    codes: [], original: TBB,
  },
  phonePayments: {
    id: "phonePayments", freq: "Q", unit: "count", dp: 0, chgDp: 0, yoyMin: 10,
    label: { en: "Mobile payments", tr: "Mobil ödeme" },
    metric: { en: "Mobile payments, millions per quarter", tr: "Mobil ödemeler, çeyrekte milyon işlem" },
    subj: { en: "the number of mobile payments", tr: "mobil ödeme sayısı" },
    note: { en: "Paying at a card terminal or online with the phone, by QR code or contactless. Bills and taxes are counted separately.", tr: "Telefonla POS'ta veya sanal POS'ta, karekod ya da temassız yapılan ödemeler. Fatura ve vergiler ayrı sayılır." },
    def: { en: "“Mobil ödemeler” under TBB's section III.5: payments made with the phone at a physical or virtual card terminal, by QR code, NFC or in the car. TBB publishes the number of these payments, not their value.", tr: "TBB'nin III.5 “Mobilden Gerçekleşen İşlemler” bölümündeki “Mobil ödemeler” satırı: POS veya sanal POS'ta karekod, NFC ya da araçta ödemeyle yapılan işlemler. TBB bu ödemelerin yalnızca sayısını yayımlar, tutarını yayımlamaz." },
    source: TBB_DIGITAL, codes: [], original: TBB,
  },
  remote: {
    id: "remote", freq: "M", unit: "pct", dp: 1, chgDp: 1, yoyMin: 1,
    label: { en: "Acquired remotely", tr: "Uzaktan edinim" },
    metric: { en: "New individual customers acquired remotely, share, three months", tr: "Uzaktan edinilen yeni bireysel müşterilerin payı, üç aylık" },
    subj: { en: "the share of new customers acquired remotely", tr: "yeni müşterilerde uzaktan edinimin payı" },
    note: { en: "Video call or courier, against branch. Bulk payroll and institution sign-ups are left out.", tr: "Şubeye karşı görüntülü görüşme veya kurye. Toplu maaş ve kurum edinimleri hariç." },
    def: { en: "New individual customers finalised by a video call with a representative or an ID check by courier, as a share of those plus customers finalised at a branch.", tr: "Müşteri temsilcisiyle görüntülü görüşme veya kuryeyle kimlik doğrulama yoluyla edinilen yeni bireysel müşterilerin, bunlar ile şubeden edinilenlerin toplamı içindeki payı." },
    source: { en: "TBB, remote and branch customer acquisition statistics", tr: "TBB, uzaktan ve şubeden müşteri edinimi istatistikleri" },
    deriv: { en: "(video call + courier) ÷ (video call + courier + branch), each summed over the month and the two before it. April 2022 is taken from TBB's own editions of that year, because the current workbook repeats April 2023 on that line. In 2026 TBB moved bulk sign-ups it had counted under branch, for August 2025 to April 2026; the revised figures are used.", tr: "(görüntülü görüşme + kurye) ÷ (görüntülü görüşme + kurye + şube); her biri ilgili ay ve önceki iki ayın toplamı. Nisan 2022, TBB'nin o yılki dosyalarından alındı; bugünkü dosya o satırda Nisan 2023'ü tekrar ediyor. TBB 2026'da, Ağustos 2025 ile Nisan 2026 arasında şube altında saydığı toplu edinimleri ayırdı; revize rakamlar kullanılıyor." },
    codes: [], original: TBB,
  },
  participation: {
    id: "participation", freq: "Q", unit: "pct", dp: 1, chgDp: 1, yoyMin: 0.2,
    label: { en: "Participation banks' share", tr: "Katılım bankaları payı" },
    metric: { en: "Participation banks' share of active digital customers", tr: "Aktif dijital müşterilerde katılım bankalarının payı" },
    subj: { en: "participation banks' share of active digital customers", tr: "katılım bankalarının aktif dijital müşteri payı" },
    note: { en: "Two associations' counts, each with its own definition of active: read the direction, not the exact level.", tr: "İki birliğin sayımı, her birinin aktif tanımı ayrı: kesin düzeyi değil, yönü okuyun." },
    def: { en: "Active digital customers of participation banks (TKBB) as a share of those plus the active digital customers TBB reports.", tr: "Katılım bankalarının aktif dijital müşterilerinin (TKBB), bunlar ile TBB'nin açıkladığı aktif dijital müşterilerin toplamı içindeki payı." },
    source: { en: "TKBB and TBB; Carthago calculation", tr: "TKBB ve TBB; Carthago hesabı" },
    deriv: { en: "TKBB total ÷ (TKBB total + TBB total).", tr: "TKBB toplamı ÷ (TKBB toplamı + TBB toplamı)." },
    codes: [], original: TKBB,
  },
};

export const DIGITAL_SPEC: EconomySpec = {
  path: "/digital",
  registry: DIGITAL_MEASURES,
  crumbs: [{ label: { en: "Markets and macro", tr: "Piyasalar ve makro" } }, { label: { en: "Digital banking", tr: "Dijital bankacılık" } }],
  band: { en: "Digital banking at a glance", tr: "Dijital bankacılık özeti" },
  measures: ["mobile", "transfers", "realTransfers", "phonePayments", "remote", "participation"],
  anchors: { mobile: "#channels", transfers: "#transactions", realTransfers: "#transactions", phonePayments: "#transactions", remote: "#acquisition", participation: "#participation" },
  next: [
    { label: { en: "Who moves the money: mobile and internet side by side", tr: "Parayı kim taşıyor: mobil ve internet yan yana" }, href: "#channels" },
    { label: { en: "What people do on the phone, after inflation", tr: "Telefonda ne yapılıyor, enflasyondan arındırılmış" }, href: "#transactions" },
    { label: { en: "How new customers arrive", tr: "Yeni müşteri nereden geliyor" }, href: "#acquisition" },
  ],
};
