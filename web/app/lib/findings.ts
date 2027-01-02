/**
 * Computed findings for the front page and the chapter journeys.
 *
 * Every sentence a reader sees on the front page's first screen is built here
 * from the series, never typed in. A finding speaks about the view date (the
 * reader's "Data as of" month): series must be cut at that month BEFORE they
 * reach these functions, so a claim can never describe data the charts do not
 * show.
 *
 * Rules (build spec, 2026-12-11):
 *  - Headline priority: inflation reference (ROE only), a streak (6+ months or
 *    8+ weeks of moves one way; a skipped period or a missing value breaks
 *    it), a high or low run (12+ months or 26+ weeks; "in data back to …" only
 *    with more than 24 months or 104 weeks of history), a year-on-year move
 *    above the measure's threshold, and otherwise the plain level.
 *  - A comparison is a calendar comparison: the previous month or the same
 *    month a year earlier; for weekly data the week 3–11 days earlier, or the
 *    week 357–371 days earlier. A gap gives no comparison, never a neighbour.
 *  - Each branch is a whole sentence per language, so Turkish can be phrased
 *    properly (suffixes after numerals and years are computed, not guessed).
 *
 * Pure: no D1, no React. Tests: findings.test.ts.
 */

export type Locale = "en" | "tr";
export type Freq = "M" | "W";
export type Compare = "yoy" | "prev";
export type GroupId = "sector" | "state" | "domestic" | "foreign" | "participation" | "devinv";

export interface Pt {
  period: string; // 'YYYY-MM' (M) or 'YYYY-MM-DD' (W)
  value: number | null;
}

export const GROUPS: GroupId[] = ["sector", "state", "domestic", "foreign", "participation", "devinv"];
/** BDDK monthly-bulletin group codes. */
export const MONTHLY_CODE: Record<GroupId, string> = { sector: "10001", domestic: "10005", state: "10006", foreign: "10007", participation: "10003", devinv: "10004" };
/** BDDK weekly-bulletin group codes: a different numbering from the monthly tables. */
export const WEEKLY_CODE: Record<GroupId, string> = { sector: "10001", domestic: "10003", state: "10004", foreign: "10005", participation: "10006", devinv: "10007" };

export const GROUP_LABEL: Record<GroupId, Record<Locale, string>> = {
  sector: { en: "Sector", tr: "Sektör" },
  state: { en: "State", tr: "Kamu" },
  domestic: { en: "Domestic private", tr: "Yerli özel" },
  foreign: { en: "Foreign", tr: "Yabancı" },
  participation: { en: "Participation", tr: "Katılım" },
  devinv: { en: "Development & investment", tr: "Kalkınma ve yatırım" },
};

const MONTHS: Record<Locale, string[]> = {
  en: ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"],
  tr: ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"],
};
const MON: Record<Locale, string[]> = {
  en: ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
  tr: ["Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"],
};

export const asLocale = (l: string | undefined): Locale => (l === "tr" ? "tr" : "en");

// ───────────────────────────────────────────── formatting ──
export const MINUS = "−";
const dec = (v: number, dp: number, l: Locale) => {
  const s = Math.abs(v).toFixed(dp);
  return l === "tr" ? s.replace(".", ",") : s;
};
/** "3.24%" / "%3,24"; null → "—". */
export function pct(v: number | null | undefined, dp: number, l: Locale): string {
  if (v == null || !Number.isFinite(v)) return "—";
  const sign = v < 0 && Number(v.toFixed(dp)) !== 0 ? MINUS : "";
  return l === "tr" ? `%${sign}${dec(v, dp, l)}` : `${sign}${dec(v, dp, l)}%`;
}
/** "+0.18" / "−0,18" / "±0.00". */
export function signed(v: number | null | undefined, dp: number, l: Locale): string {
  if (v == null || !Number.isFinite(v)) return "—";
  const r = Number(v.toFixed(dp));
  return `${r > 0 ? "+" : r < 0 ? MINUS : "±"}${dec(r, dp, l)}`;
}
/** "+0.18 pp" / "+0,18 puan". */
export const pp = (v: number | null | undefined, dp: number, l: Locale) => (v == null ? "—" : `${signed(v, dp, l)} ${l === "tr" ? "puan" : "pp"}`);
/** "+84.4%" / "+%84,4" — a growth rate, not a level. */
export function signedPct(v: number | null | undefined, dp: number, l: Locale): string {
  if (v == null || !Number.isFinite(v)) return "—";
  const s = signed(v, dp, l);
  return l === "tr" ? `${s[0]}%${s.slice(1)}` : `${s}%`;
}
export const monthLong = (p: string, l: Locale) => `${MONTHS[l][Number(p.slice(5, 7)) - 1]} ${p.slice(0, 4)}`;
export const monthShort = (p: string, l: Locale) => `${MON[l][Number(p.slice(5, 7)) - 1]} ${p.slice(0, 4)}`;
export const dayShort = (d: string, l: Locale) => `${Number(d.slice(8, 10))} ${MON[l][Number(d.slice(5, 7)) - 1]} ${d.slice(0, 4)}`;
export const periodShort = (p: string, f: Freq, l: Locale) => (f === "W" ? dayShort(p, l) : monthShort(p, l));
export const periodLong = (p: string, f: Freq, l: Locale) => (f === "W" ? (l === "tr" ? `${dayShort(p, l)} haftası` : `week to ${dayShort(p, l)}`) : monthLong(p, l));
export const quarterShort = (q: string, l: Locale) => (l === "tr" ? `${q.slice(5)}Ç ${q.slice(0, 4)}` : `Q${q.slice(5)} ${q.slice(0, 4)}`);
export const quarterLong = (q: string, l: Locale) => (l === "tr" ? `${q.slice(0, 4)} ${q.slice(5)}. çeyrek` : `Q${q.slice(5)} ${q.slice(0, 4)}`);
const sentence = (s: string) => s.charAt(0).toLocaleUpperCase("tr") + s.slice(1);

// ───────────────────────────────────────────── Turkish suffixes ──
/** Ablative after a year or number: 2022'den, 2023'ten, 2026'dan, 30'dan. */
export function trAbl(n: number | string): string {
  const y = String(n), last = Number(y.slice(-1)), tens = Number(y.slice(-2, -1));
  if (last === 0) return ({ 1: "dan", 2: "den", 3: "dan", 4: "tan", 5: "den", 6: "tan", 7: "den", 8: "den", 9: "dan", 0: "den" } as Record<number, string>)[tens];
  return ({ 1: "den", 2: "den", 3: "ten", 4: "ten", 5: "ten", 6: "dan", 7: "den", 8: "den", 9: "dan" } as Record<number, string>)[last];
}
/** Possessive after a numeral: 33'ü, 32'si, 30'u, 5'i. */
export function trPoss(k: number): string {
  const d = k % 10, t = Math.floor(k / 10) % 10;
  if (d) return ({ 1: "i", 2: "si", 3: "ü", 4: "ü", 5: "i", 6: "sı", 7: "si", 8: "i", 9: "u" } as Record<number, string>)[d];
  if (k > 0 && k % 1000 !== 0 && t === 0) return "ü"; // yüz
  return ({ 0: "ı", 1: "u", 2: "si", 3: "u", 4: "ı", 5: "si", 6: "ı", 7: "i", 8: "i", 9: "ı" } as Record<number, string>)[t];
}
/** Dative after a numeral: 37'ye, 30'a, 35'e. */
export function trDat(k: number): string {
  const d = k % 10, t = Math.floor(k / 10) % 10;
  if (d) return ({ 1: "e", 2: "ye", 3: "e", 4: "e", 5: "e", 6: "ya", 7: "ye", 8: "e", 9: "a" } as Record<number, string>)[d];
  return ({ 0: "a", 1: "a", 2: "ye", 3: "a", 4: "a", 5: "ye", 6: "a", 7: "e", 8: "e", 9: "a" } as Record<number, string>)[t];
}

// ───────────────────────────────────────────── periods ──
const MONTH_RE = /^(\d{4})-(\d{2})$/;
export function shiftMonth(p: string, n: number): string {
  const m = MONTH_RE.exec(p.slice(0, 7));
  if (!m) return p;
  const t = Number(m[1]) * 12 + Number(m[2]) - 1 + n;
  return `${Math.floor(t / 12)}-${String((t % 12) + 1).padStart(2, "0")}`;
}
const dayDiff = (a: string, b: string) => (Date.parse(a + "T00:00:00Z") - Date.parse(b + "T00:00:00Z")) / 86_400_000;

/** Index of the previous period, or −1 when it is missing (a gap is not a neighbour). */
export function prevIndex(pts: readonly Pt[], i: number, f: Freq): number {
  const j = i - 1;
  if (j < 0) return -1;
  if (f === "M") return pts[j].period === shiftMonth(pts[i].period, -1) ? j : -1;
  const d = dayDiff(pts[i].period, pts[j].period);
  return d >= 3 && d <= 11 ? j : -1;
}
/** Index of the same period a year earlier, or −1. Weekly: the week 357–371 days back, nearest to 364. */
export function yearAgoIndex(pts: readonly Pt[], i: number, f: Freq): number {
  if (f === "M") {
    const target = shiftMonth(pts[i].period, -12);
    for (let j = i - 1; j >= 0; j--) {
      if (pts[j].period === target) return j;
      if (pts[j].period < target) break;
    }
    return -1;
  }
  let best = -1, bestGap = Infinity;
  for (let j = i - 1; j >= 0; j--) {
    const d = dayDiff(pts[i].period, pts[j].period);
    if (d > 371) break;
    if (d >= 357 && Math.abs(d - 364) < bestGap) { best = j; bestGap = Math.abs(d - 364); }
  }
  return best;
}

export interface Streak { n: number; dir: 1 | -1 | 0; baseIdx: number }
/** Consecutive moves one way ending at the last point. A gap or missing value breaks the run. */
export function streak(pts: readonly Pt[], f: Freq): Streak {
  let n = 0, dir: 1 | -1 | 0 = 0;
  for (let i = pts.length - 1; i > 0; i--) {
    const j = prevIndex(pts, i, f);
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

export interface Extreme { dir: 1 | -1; sinceIdx: number; run: number; sinceStart: boolean }
/** "Highest since X": walk back until a value beats the last one. A run that meets a missing value makes no claim. */
export function extreme(pts: readonly Pt[]): Extreme | null {
  const k = pts.length - 1;
  const L = pts[k]?.value;
  if (L == null) return null;
  const out: (Extreme & { brokeOnNull: boolean })[] = [];
  for (const dir of [1, -1] as const) {
    let j = k - 1;
    while (j >= 0 && pts[j].value != null && (dir > 0 ? (pts[j].value as number) <= L : (pts[j].value as number) >= L)) j--;
    out.push({ dir, sinceIdx: j, run: k - j - 1, sinceStart: j < 0, brokeOnNull: j >= 0 && pts[j].value == null });
  }
  return out.filter((r) => !r.brokeOnNull).sort((a, b) => b.run - a.run)[0] ?? null;
}

// ───────────────────────────────────────────── measures ──
type L2 = Record<Locale, string>;
export interface Measure {
  id: string;
  freq: Freq;
  dp: number;
  chgDp: number;
  /** Smallest year-on-year move, in points, worth a headline. */
  yoyMin: number;
  label: L2;
  metric: L2;
  subj: L2;
  unit: "percent" | "percentChange";
  ttm?: boolean;
  cpiRef?: boolean;
  /** Groups for which the ratio is not defined (stored as 0.0 upstream). */
  excludes?: GroupId[];
  analysis: string;
  def: L2;
  num: L2;
  den: L2;
  table: L2;
  deriv?: L2;
  code: string; // {c} = group code
  /** A derived share: Σ num ÷ den, all published series ({c} = group code). */
  parts?: { num: string[]; den: string };
  original: string;
  /** /cross-bank over-time metric for the same concept on audited bank data. */
  compare?: string;
  /** Shorter label for a chapter's band, where the chapter name is already said. */
  short?: L2;
}

const BDDK_MONTHLY = "https://www.bddk.org.tr/BultenAylik";
const BDDK_WEEKLY = "https://www.bddk.org.tr/BultenHaftalik";
const TTM_DERIV: L2 = {
  en: "BDDK publishes a year-to-date ratio. Trailing 12 months = December of last year + (this year's annualised YTD − last year's annualised YTD for the same month) × month ÷ 12.",
  tr: "BDDK yılbaşından bu yana oran yayımlar. Son 12 ay = geçen yılın Aralık değeri + (bu yılın yıllıklandırılmış oranı − geçen yılın aynı ayının yıllıklandırılmış oranı) × ay ÷ 12.",
};

export const MEASURES: Record<string, Measure> = {
  credit: {
    id: "credit", freq: "W", dp: 1, chgDp: 1, yoyMin: 2, analysis: "/credit", unit: "percentChange",
    label: { en: "Credit growth", tr: "Kredi büyümesi" },
    metric: { en: "Total loans, change on a year earlier", tr: "Toplam krediler, yıllık değişim" },
    subj: { en: "loan growth", tr: "kredi büyümesi" },
    def: { en: "Total loans outstanding at all banks, Turkish lira and foreign-currency loans together as published in lira, compared with the same week a year earlier. Nominal.", tr: "Tüm bankaların toplam kredi bakiyesi (TP ve YP birlikte, yayımlandığı gibi TL cinsinden), bir yıl önceki aynı haftayla karşılaştırılır. Nominaldir." },
    num: { en: "Total loans this week (Krediler, 1.0.1, TL + FX)", tr: "Bu haftaki toplam krediler (Krediler, 1.0.1, TP + YP)" },
    den: { en: "Total loans in the week 52 weeks earlier (matched by date)", tr: "52 hafta önceki haftanın toplam kredileri (tarihle eşlenir)" },
    table: { en: "BDDK weekly bulletin, loans table, item 1.0.1 (total)", tr: "BDDK haftalık bülten, krediler tablosu, kalem 1.0.1 (toplam)" },
    deriv: { en: "Carthago computes the change from the published balance: this week ÷ the week a year earlier − 1, matching weeks by date.", tr: "Carthago değişimi yayımlanan bakiyeden hesaplar: bu hafta ÷ bir yıl önceki hafta − 1; haftalar tarihle eşlenir." },
    code: "BDDK.WLOAN.I1_0_1.{c}.TOT", original: BDDK_WEEKLY,
    short: { en: "Loan growth, all", tr: "Kredi büyümesi, toplam" },
  },
  npl: {
    id: "npl", freq: "M", dp: 2, chgDp: 2, yoyMin: 0.1, analysis: "/asset-quality", unit: "percent",
    label: { en: "Asset quality", tr: "Aktif kalitesi" },
    metric: { en: "NPL ratio", tr: "Takipteki kredi oranı" },
    subj: { en: "the NPL ratio", tr: "takipteki kredi oranı" },
    def: { en: "Gross non-performing loans as a share of total cash loans.", tr: "Brüt takipteki alacakların toplam nakdi kredilere oranı." },
    num: { en: "Non-performing loans, gross (Takipteki alacaklar, brüt)", tr: "Takipteki alacaklar (brüt)" },
    den: { en: "Total cash loans (Toplam nakdi krediler), as BDDK defines it", tr: "BDDK'nın tanımladığı toplam nakdi krediler" },
    table: { en: "BDDK monthly bulletin, Table 15 (ratios), row 1", tr: "BDDK aylık bülten, Tablo 15 (rasyolar), satır 1" },
    deriv: { en: "Published by BDDK as a ratio, and printed as published. Its denominator is not the balance-sheet line Krediler (Table 1, item 10), so the two balance-sheet amounts do not reproduce it.", tr: "BDDK oran olarak yayımlar; yayımlandığı gibi gösterilir. Paydası bilançodaki Krediler kalemi (Tablo 1, kalem 10) değildir; bu iki bilanço tutarı oranı vermez." },
    code: "BDDK.T15.I001.{c}.VAL", original: BDDK_MONTHLY, compare: "npl_ratio",
  },
  car: {
    id: "car", freq: "M", dp: 1, chgDp: 1, yoyMin: 0.5, analysis: "/capital", unit: "percent",
    label: { en: "Capital", tr: "Sermaye" },
    metric: { en: "Capital adequacy ratio", tr: "Sermaye yeterliliği oranı" },
    subj: { en: "capital adequacy", tr: "sermaye yeterliliği" },
    def: { en: "Regulatory capital as a share of risk-weighted assets.", tr: "Yasal özkaynakların risk ağırlıklı kalemler toplamına oranı." },
    num: { en: "Regulatory capital (Yasal özkaynak)", tr: "Yasal özkaynak" },
    den: { en: "Total risk-weighted items (Risk ağırlıklı kalemler toplamı)", tr: "Risk ağırlıklı kalemler toplamı" },
    table: { en: "BDDK monthly bulletin, Table 15 (ratios)", tr: "BDDK aylık bülten, Tablo 15 (rasyolar)" },
    code: "BDDK.T15.I030.{c}.VAL", original: BDDK_MONTHLY, compare: "car",
    short: { en: "Capital adequacy", tr: "Sermaye yeterliliği" },
  },
  nim: {
    id: "nim", freq: "M", dp: 2, chgDp: 2, yoyMin: 0.25, analysis: "/profitability", unit: "percent", ttm: true,
    label: { en: "Margin", tr: "Marj" },
    metric: { en: "Net interest margin, trailing 12 months", tr: "Net faiz marjı, son 12 ay" },
    subj: { en: "the net interest margin", tr: "net faiz marjı" },
    def: { en: "Net interest income over the last twelve months as a share of average total assets.", tr: "Son on iki aydaki net faiz gelirinin ortalama toplam aktiflere oranı." },
    num: { en: "Net interest income (Net faiz geliri)", tr: "Net faiz geliri (gideri)" },
    den: { en: "Average total assets (Ortalama toplam aktifler)", tr: "Ortalama toplam aktifler" },
    table: { en: "BDDK monthly bulletin, Table 15 (ratios)", tr: "BDDK aylık bülten, Tablo 15 (rasyolar)" },
    deriv: TTM_DERIV,
    code: "BDDK.T15.I012.{c}.VAL", original: BDDK_MONTHLY, compare: "nim",
    short: { en: "Net interest margin", tr: "Net faiz marjı" },
  },
  roe: {
    id: "roe", freq: "M", dp: 1, chgDp: 1, yoyMin: 2, analysis: "/profitability", unit: "percent", ttm: true, cpiRef: true,
    label: { en: "ROE", tr: "Özkaynak kârlılığı" },
    metric: { en: "Return on equity, trailing 12 months", tr: "Özkaynak kârlılığı, son 12 ay" },
    subj: { en: "return on equity", tr: "özkaynak kârlılığı" },
    def: { en: "Net profit over the last twelve months as a share of average shareholders' equity.", tr: "Son on iki aydaki net kârın ortalama özkaynaklara oranı." },
    num: { en: "Net profit for the period (Dönem net kârı)", tr: "Dönem net kârı (zararı)" },
    den: { en: "Average shareholders' equity (Ortalama özkaynaklar)", tr: "Ortalama özkaynaklar" },
    table: { en: "BDDK monthly bulletin, Table 15 (ratios), row 9", tr: "BDDK aylık bülten, Tablo 15 (rasyolar), satır 9" },
    deriv: { en: `${TTM_DERIV.en} Inflation reference: 12-month average of annual CPI inflation (TÜİK).`, tr: `${TTM_DERIV.tr} Enflasyon referansı: yıllık TÜFE enflasyonunun 12 aylık ortalaması (TÜİK).` },
    code: "BDDK.T15.I009.{c}.VAL", original: BDDK_MONTHLY, compare: "roe",
  },
  ldr: {
    id: "ldr", freq: "M", dp: 1, chgDp: 1, yoyMin: 2, analysis: "/funding", unit: "percent", excludes: ["devinv"],
    label: { en: "Loans / deposits", tr: "Kredi / mevduat" },
    metric: { en: "Loan-to-deposit ratio", tr: "Kredi/mevduat oranı" },
    subj: { en: "the loan-to-deposit ratio", tr: "kredi/mevduat oranı" },
    def: { en: "Total cash loans as a share of total deposits, excluding development and investment banks.", tr: "Toplam nakdi kredilerin toplam mevduata oranı; kalkınma ve yatırım bankaları hariç." },
    num: { en: "Total cash loans (Toplam nakdi krediler)", tr: "Toplam nakdi krediler" },
    den: { en: "Total deposits (Toplam mevduat)", tr: "Toplam mevduat" },
    table: { en: "BDDK monthly bulletin, Table 15 (ratios), development and investment banks excluded", tr: "BDDK aylık bülten, Tablo 15 (rasyolar), kalkınma ve yatırım bankaları hariç" },
    code: "BDDK.T15.I027.{c}.VAL", original: BDDK_MONTHLY,
  },
  cov: {
    id: "cov", freq: "M", dp: 1, chgDp: 1, yoyMin: 1, analysis: "/asset-quality", unit: "percent",
    label: { en: "NPL coverage", tr: "Karşılık oranı" },
    metric: { en: "Provisions against non-performing loans", tr: "Takipteki alacak karşılık oranı" },
    subj: { en: "coverage", tr: "karşılık oranı" },
    def: { en: "Specific (Stage 3) provisions set aside against non-performing loans, as a share of gross non-performing loans.", tr: "Takipteki alacaklar için ayrılan özel (üçüncü aşama) karşılıkların brüt takipteki alacaklara oranı." },
    num: { en: "Stage 3 provisions (Temerrüt, özel karşılık; Table 1, item 15)", tr: "Üçüncü aşama karşılıklar (Temerrüt, özel karşılık; Tablo 1, kalem 15)" },
    den: { en: "Non-performing loans, gross (Takipteki alacaklar; Table 1, item 11)", tr: "Brüt takipteki alacaklar (Tablo 1, kalem 11)" },
    table: { en: "BDDK monthly bulletin, Table 15 (ratios), row 2", tr: "BDDK aylık bülten, Tablo 15 (rasyolar), satır 2" },
    deriv: { en: "Checked on 11 December 2026: Table 1 item 15 ÷ item 11 reproduces this ratio in every month from January 2022 to October 2026, to within 0.03 points.", tr: "11 Aralık 2026'da kontrol edildi: Tablo 1 kalem 15 ÷ kalem 11, Ocak 2022–Ekim 2026 arasındaki her ayda bu oranı 0,03 puan farkla verir." },
    code: "BDDK.T15.I002.{c}.VAL", original: BDDK_MONTHLY, compare: "npl_coverage",
  },
  rwa: {
    id: "rwa", freq: "M", dp: 1, chgDp: 1, yoyMin: 1, analysis: "/capital", unit: "percent",
    label: { en: "Risk weights", tr: "Risk ağırlıkları" },
    short: { en: "RWA density", tr: "Risk ağırlığı yoğunluğu" },
    metric: { en: "Risk-weighted asset density", tr: "Risk ağırlıklı varlık yoğunluğu" },
    subj: { en: "risk-weighted asset density", tr: "risk ağırlıklı varlık yoğunluğu" },
    def: { en: "Total risk-weighted items, net, as a share of total risk-weighted items, gross, as BDDK publishes it. A lower figure means the book carries lighter risk weights.", tr: "BDDK'nın yayımladığı biçimiyle net risk ağırlıklı kalemler toplamının brüt risk ağırlıklı kalemler toplamına oranı. Düşük oran, portföyün daha hafif risk ağırlıkları taşıdığını gösterir." },
    num: { en: "Total risk-weighted items, net (Risk ağırlıklı kalemler toplamı, net)", tr: "Risk ağırlıklı kalemler toplamı (net)" },
    den: { en: "Total risk-weighted items, gross (Risk ağırlıklı kalemler toplamı, brüt)", tr: "Risk ağırlıklı kalemler toplamı (brüt)" },
    table: { en: "BDDK monthly bulletin, Table 15 (ratios), row 31", tr: "BDDK aylık bülten, Tablo 15 (rasyolar), satır 31" },
    code: "BDDK.T15.I031.{c}.VAL", original: BDDK_MONTHLY,
  },
  roa: {
    id: "roa", freq: "M", dp: 2, chgDp: 2, yoyMin: 0.3, analysis: "/profitability", unit: "percent", ttm: true,
    label: { en: "ROA", tr: "Aktif kârlılığı" },
    short: { en: "Return on assets", tr: "Aktif kârlılığı" },
    metric: { en: "Return on assets, trailing 12 months", tr: "Aktif kârlılığı, son 12 ay" },
    subj: { en: "return on assets", tr: "aktif kârlılığı" },
    def: { en: "Net profit over the last twelve months as a share of average total assets.", tr: "Son on iki aydaki net kârın ortalama toplam aktiflere oranı." },
    num: { en: "Net profit for the period (Dönem net kârı)", tr: "Dönem net kârı (zararı)" },
    den: { en: "Average total assets (Ortalama toplam aktifler)", tr: "Ortalama toplam aktifler" },
    table: { en: "BDDK monthly bulletin, Table 15 (ratios), row 8", tr: "BDDK aylık bülten, Tablo 15 (rasyolar), satır 8" },
    deriv: TTM_DERIV,
    code: "BDDK.T15.I008.{c}.VAL", original: BDDK_MONTHLY, compare: "roa",
  },
  opex: {
    id: "opex", freq: "M", dp: 2, chgDp: 2, yoyMin: 0.2, analysis: "/profitability", unit: "percent", ttm: true,
    label: { en: "Operating costs", tr: "Faaliyet giderleri" },
    short: { en: "Operating costs / assets", tr: "Faaliyet giderleri / aktifler" },
    metric: { en: "Operating expenses to average assets, trailing 12 months", tr: "Faaliyet giderlerinin ortalama aktiflere oranı, son 12 ay" },
    subj: { en: "operating costs relative to assets", tr: "faaliyet giderlerinin aktiflere oranı" },
    def: { en: "Operating expenses over the last twelve months as a share of average total assets.", tr: "Son on iki aydaki faaliyet giderlerinin ortalama toplam aktiflere oranı." },
    num: { en: "Operating expenses (İşletme giderleri)", tr: "İşletme giderleri" },
    den: { en: "Average total assets (Ortalama toplam aktifler)", tr: "Ortalama toplam aktifler" },
    table: { en: "BDDK monthly bulletin, Table 15 (ratios), row 15", tr: "BDDK aylık bülten, Tablo 15 (rasyolar), satır 15" },
    deriv: TTM_DERIV,
    code: "BDDK.T15.I015.{c}.VAL", original: BDDK_MONTHLY,
  },
  creditTl: {
    id: "creditTl", freq: "W", dp: 1, chgDp: 1, yoyMin: 2, analysis: "/credit", unit: "percentChange",
    label: { en: "Lira loan growth", tr: "TL kredi büyümesi" },
    short: { en: "Loan growth, lira", tr: "Kredi büyümesi, TL" },
    metric: { en: "Turkish lira loans, change on a year earlier", tr: "TL krediler, yıllık değişim" },
    subj: { en: "lira loan growth", tr: "TL kredi büyümesi" },
    def: { en: "Turkish lira loans outstanding at all banks, compared with the same week a year earlier. Nominal.", tr: "Tüm bankaların TL kredi bakiyesi, bir yıl önceki aynı haftayla karşılaştırılır. Nominaldir." },
    num: { en: "Turkish lira loans this week (Krediler, 1.0.1, TL)", tr: "Bu haftaki TL krediler (Krediler, 1.0.1, TP)" },
    den: { en: "Turkish lira loans in the week 52 weeks earlier (matched by date)", tr: "52 hafta önceki haftanın TL kredileri (tarihle eşlenir)" },
    table: { en: "BDDK weekly bulletin, loans table, item 1.0.1 (Turkish lira)", tr: "BDDK haftalık bülten, krediler tablosu, kalem 1.0.1 (TP)" },
    deriv: { en: "Carthago computes the change from the published balance: this week ÷ the week a year earlier − 1, matching weeks by date.", tr: "Carthago değişimi yayımlanan bakiyeden hesaplar: bu hafta ÷ bir yıl önceki hafta − 1; haftalar tarihle eşlenir." },
    code: "BDDK.WLOAN.I1_0_1.{c}.TL", original: BDDK_WEEKLY,
  },
  fxLoans: {
    id: "fxLoans", freq: "W", dp: 1, chgDp: 1, yoyMin: 1, analysis: "/credit", unit: "percent",
    label: { en: "FX share of loans", tr: "Kredilerde YP payı" },
    metric: { en: "Foreign-currency loans, share of total loans", tr: "Yabancı para kredilerin toplam kredilere oranı" },
    subj: { en: "the foreign-currency share of loans", tr: "kredilerde yabancı para payı" },
    def: { en: "Foreign-currency loans, valued in lira as published, as a share of total loans. A weaker lira raises it without any new lending.", tr: "Yayımlandığı gibi TL karşılığıyla yabancı para kredilerin toplam kredilere oranı. TL'nin değer kaybı, yeni kredi olmadan da oranı yükseltir." },
    num: { en: "Foreign-currency loans (Krediler, 1.0.1, FX)", tr: "Yabancı para krediler (Krediler, 1.0.1, YP)" },
    den: { en: "Total loans (Krediler, 1.0.1, TL + FX)", tr: "Toplam krediler (Krediler, 1.0.1, TP + YP)" },
    table: { en: "BDDK weekly bulletin, loans table, item 1.0.1", tr: "BDDK haftalık bülten, krediler tablosu, kalem 1.0.1" },
    deriv: { en: "Carthago divides the two published balances for the same week.", tr: "Carthago aynı haftanın iki yayımlanmış bakiyesini böler." },
    code: "BDDK.WLOAN.I1_0_1.{c}.FX", parts: { num: ["BDDK.WLOAN.I1_0_1.{c}.FX"], den: "BDDK.WLOAN.I1_0_1.{c}.TOT" }, original: BDDK_WEEKLY,
  },
  deposits: {
    id: "deposits", freq: "W", dp: 1, chgDp: 1, yoyMin: 2, analysis: "/funding", unit: "percentChange", excludes: ["devinv"],
    label: { en: "Deposit growth", tr: "Mevduat büyümesi" },
    metric: { en: "Total deposits, change on a year earlier", tr: "Toplam mevduat, yıllık değişim" },
    subj: { en: "deposit growth", tr: "mevduat büyümesi" },
    def: { en: "Total deposits at all banks, lira and foreign-currency together as published in lira, compared with the same week a year earlier. Nominal. Development and investment banks take no deposits.", tr: "Tüm bankalardaki toplam mevduat (TP ve YP birlikte, yayımlandığı gibi TL cinsinden), bir yıl önceki aynı haftayla karşılaştırılır. Nominaldir. Kalkınma ve yatırım bankaları mevduat kabul etmez." },
    num: { en: "Total deposits this week (Mevduat, 4.0.1, TL + FX)", tr: "Bu haftaki toplam mevduat (Mevduat, 4.0.1, TP + YP)" },
    den: { en: "Total deposits in the week 52 weeks earlier (matched by date)", tr: "52 hafta önceki haftanın toplam mevduatı (tarihle eşlenir)" },
    table: { en: "BDDK weekly bulletin, deposits table, item 4.0.1 (total)", tr: "BDDK haftalık bülten, mevduat tablosu, kalem 4.0.1 (toplam)" },
    deriv: { en: "Carthago computes the change from the published balance: this week ÷ the week a year earlier − 1, matching weeks by date.", tr: "Carthago değişimi yayımlanan bakiyeden hesaplar: bu hafta ÷ bir yıl önceki hafta − 1; haftalar tarihle eşlenir." },
    code: "BDDK.WDEP.I4_0_1.{c}.TOT", original: BDDK_WEEKLY,
  },
  fxDeposits: {
    id: "fxDeposits", freq: "W", dp: 1, chgDp: 1, yoyMin: 1, analysis: "/funding", unit: "percent", excludes: ["devinv"],
    label: { en: "FX share of deposits", tr: "Mevduatta YP payı" },
    metric: { en: "Foreign-currency deposits, share of total deposits", tr: "Yabancı para mevduatın toplam mevduata oranı" },
    subj: { en: "the foreign-currency share of deposits", tr: "mevduatta yabancı para payı" },
    def: { en: "Foreign-currency deposits, valued in lira as published, as a share of total deposits. A weaker lira raises it without any new saving in foreign currency.", tr: "Yayımlandığı gibi TL karşılığıyla yabancı para mevduatın toplam mevduata oranı. TL'nin değer kaybı, yeni döviz birikimi olmadan da oranı yükseltir." },
    num: { en: "Foreign-currency deposits (Mevduat, 4.0.1, FX)", tr: "Yabancı para mevduat (Mevduat, 4.0.1, YP)" },
    den: { en: "Total deposits (Mevduat, 4.0.1, TL + FX)", tr: "Toplam mevduat (Mevduat, 4.0.1, TP + YP)" },
    table: { en: "BDDK weekly bulletin, deposits table, item 4.0.1", tr: "BDDK haftalık bülten, mevduat tablosu, kalem 4.0.1" },
    deriv: { en: "Carthago divides the two published balances for the same week.", tr: "Carthago aynı haftanın iki yayımlanmış bakiyesini böler." },
    code: "BDDK.WDEP.I4_0_1.{c}.FX", parts: { num: ["BDDK.WDEP.I4_0_1.{c}.FX"], den: "BDDK.WDEP.I4_0_1.{c}.TOT" }, original: BDDK_WEEKLY,
  },
  demand: {
    id: "demand", freq: "W", dp: 1, chgDp: 1, yoyMin: 1, analysis: "/funding", unit: "percent", excludes: ["devinv"],
    label: { en: "Demand deposits", tr: "Vadesiz mevduat" },
    short: { en: "Demand deposit share", tr: "Vadesiz mevduat payı" },
    metric: { en: "Demand deposits, share of total deposits", tr: "Vadesiz mevduatın toplam mevduata oranı" },
    subj: { en: "the demand-deposit share", tr: "vadesiz mevduat payı" },
    def: { en: "Deposits withdrawable on demand, from individuals, businesses and official and other bodies together, as a share of total deposits.", tr: "Gerçek kişilerin, ticari kuruluşların ve resmi ve diğer kuruluşların vadesiz mevduatı toplamının toplam mevduata oranı." },
    num: { en: "Demand deposits (Mevduat, items 4.0.3 + 4.0.6 + 4.0.9)", tr: "Vadesiz mevduat (Mevduat, kalem 4.0.3 + 4.0.6 + 4.0.9)" },
    den: { en: "Total deposits (Mevduat, 4.0.1)", tr: "Toplam mevduat (Mevduat, 4.0.1)" },
    table: { en: "BDDK weekly bulletin, deposits table, items 4.0.1 to 4.0.9", tr: "BDDK haftalık bülten, mevduat tablosu, kalem 4.0.1–4.0.9" },
    deriv: { en: "Carthago adds the three published demand lines and divides by total deposits for the same week.", tr: "Carthago yayımlanan üç vadesiz kalemi toplar ve aynı haftanın toplam mevduatına böler." },
    code: "BDDK.WDEP.I4_0_3.{c}.TOT",
    parts: { num: ["BDDK.WDEP.I4_0_3.{c}.TOT", "BDDK.WDEP.I4_0_6.{c}.TOT", "BDDK.WDEP.I4_0_9.{c}.TOT"], den: "BDDK.WDEP.I4_0_1.{c}.TOT" },
    original: BDDK_WEEKLY,
  },
};
/** The six measures of the front page, in band order. */
export const FRONT_MEASURES = ["credit", "npl", "car", "nim", "roe", "ldr"] as const;

// ───────────────────────────────────────────── analysis ──
export interface GroupMove {
  group: GroupId;
  eligible: boolean;
  reason?: "undefined" | "missing" | "noprior";
  now?: number;
  prior?: number;
  priorPeriod?: string;
  change?: number;
  series?: Pt[];
}

export interface Analysis {
  m: Measure;
  empty: boolean;
  sec: Pt[];
  last: Pt | null;
  prev: Pt | null;
  year: Pt | null;
  mom: number | null;
  yoy: number | null;
  streak: Streak;
  extreme: Extreme | null;
  cpi: { now: number; series: Pt[] } | null;
  groups: GroupMove[];
  cmp: Compare;
}

/**
 * Analyse one measure. `series` are already cut at the view date, one per
 * group, oldest first, with null kept for a missing period (never 0).
 */
export function analyse(m: Measure, series: Partial<Record<GroupId, Pt[]>>, cmp: Compare, cpiAvg?: Pt[]): Analysis {
  const sec = (series.sector ?? []).filter((r) => r.value != null);
  const base: Analysis = { m, empty: true, sec, last: null, prev: null, year: null, mom: null, yoy: null, streak: { n: 0, dir: 0, baseIdx: 0 }, extreme: null, cpi: null, groups: [], cmp };
  if (!sec.length) return base;
  const k = sec.length - 1;
  const last = sec[k];
  const pi = prevIndex(sec, k, m.freq), yi = yearAgoIndex(sec, k, m.freq);
  const prev = pi >= 0 ? sec[pi] : null, year = yi >= 0 ? sec[yi] : null;
  let cpi: Analysis["cpi"] = null;
  if (m.cpiRef && cpiAvg) {
    const c = cpiAvg.filter((r) => r.value != null && r.period.slice(0, 7) <= last.period.slice(0, 7));
    const cl = c.at(-1);
    if (cl && cl.period.slice(0, 7) === last.period.slice(0, 7)) cpi = { now: cl.value as number, series: c };
  }
  const groups: GroupMove[] = GROUPS.map((g) => {
    if (m.excludes?.includes(g)) return { group: g, eligible: false, reason: "undefined" };
    const s = (series[g] ?? []).filter((r) => r.value != null);
    const i = s.findIndex((r) => r.period === last.period);
    if (i < 0) return { group: g, eligible: false, reason: "missing" };
    const j = cmp === "prev" ? prevIndex(s, i, m.freq) : yearAgoIndex(s, i, m.freq);
    if (j < 0) return { group: g, eligible: false, reason: "noprior" };
    const now = s[i].value as number, prior = s[j].value as number;
    return { group: g, eligible: true, now, prior, priorPeriod: s[j].period, change: now - prior, series: s.slice(0, i + 1) };
  });
  return {
    m, empty: false, sec, last, prev, year,
    mom: prev ? (last.value as number) - (prev.value as number) : null,
    yoy: year ? (last.value as number) - (year.value as number) : null,
    streak: streak(sec, m.freq), extreme: extreme(sec), cpi, groups, cmp,
  };
}

export type HeadlineKind = "topic" | "cpi" | "streak" | "extreme" | "yoy" | "level";
export const STREAK_MIN: Record<Freq, number> = { M: 6, W: 8 };

/** The finding: one whole sentence per branch and language. */
export function headline(a: Analysis, l: Locale): { kind: HeadlineKind; text: string } {
  const { m } = a;
  const subj = m.subj[l];
  const W = m.freq === "W";
  if (a.empty || !a.last) return { kind: "topic", text: sentence(m.metric[l]) };
  const lv = a.last.value as number;
  const v = pct(lv, m.dp, l);
  if (a.cpi) {
    const below = lv < a.cpi.now;
    const c = pct(a.cpi.now, 1, l);
    return { kind: "cpi", text: l === "en"
      ? `Return on equity, ${v}, is ${below ? "below" : "above"} average inflation of ${c}`
      : `Özkaynak kârlılığı (${v}) ortalama enflasyonun (${c}) ${below ? "altında" : "üstünde"}` };
  }
  if (a.streak.n >= STREAK_MIN[m.freq]) {
    const up = a.streak.dir > 0, n = a.streak.n;
    return { kind: "streak", text: l === "en"
      ? `${sentence(subj)} has ${up ? "risen" : "fallen"} for ${n} straight ${W ? "weeks" : "months"}`
      : `${sentence(subj)} ${n} ${W ? "haftadır" : "aydır"} kesintisiz ${up ? "yükseliyor" : "düşüyor"}` };
  }
  const exMin = W ? 26 : 12, histMin = W ? 104 : 24;
  const ex = a.extreme;
  if (ex && ex.run >= exMin && (!ex.sinceStart || a.sec.length > histMin)) {
    const hi = ex.dir > 0;
    const p = ex.sinceStart ? a.sec[0].period : a.sec[ex.sinceIdx].period;
    const y = p.slice(0, 4), mon = MONTHS[l][Number(p.slice(5, 7)) - 1];
    if (ex.sinceStart) return { kind: "extreme", text: l === "en"
      ? `${sentence(subj)} is at its ${hi ? "highest" : "lowest"} in data back to ${mon} ${y}`
      : `${sentence(subj)}, verinin başladığı ${mon} ${y}'${trAbl(y)} bu yana en ${hi ? "yüksek" : "düşük"} düzeyde` };
    return { kind: "extreme", text: l === "en"
      ? `${sentence(subj)} is at its ${hi ? "highest" : "lowest"} since ${mon} ${y}`
      : `${sentence(subj)} ${mon} ${y}'${trAbl(y)} bu yana en ${hi ? "yüksek" : "düşük"} düzeyde` };
  }
  if (a.yoy != null && Math.abs(a.yoy) >= m.yoyMin) {
    const up = a.yoy > 0, d = dec(a.yoy, m.chgDp, l);
    return { kind: "yoy", text: l === "en"
      ? `${sentence(subj)} is ${d} points ${up ? "higher" : "lower"} than a year earlier`
      : `${sentence(subj)} bir yıl öncesine göre ${d} puan daha ${up ? "yüksek" : "düşük"}` };
  }
  return { kind: "level", text: l === "en"
    ? `${sentence(subj)} was ${v} in ${periodLong(a.last.period, m.freq, l)}`
    : `${sentence(subj)} ${periodLong(a.last.period, m.freq, l)} itibarıyla ${v}` };
}

/** "4 of 5 groups are higher than a year earlier." — or "" when fewer than two groups compare. */
export function groupSentence(a: Analysis, l: Locale): string {
  const el = a.groups.filter((g) => g.eligible && g.group !== "sector");
  if (el.length < 2) return "";
  const up = el.filter((g) => Number((g.change as number).toFixed(a.m.chgDp)) > 0).length;
  const down = el.filter((g) => Number((g.change as number).toFixed(a.m.chgDp)) < 0).length;
  const higher = up >= down, k = higher ? up : down, n = el.length;
  if (l === "en") return `${k} of ${n} groups ${a.cmp === "prev" ? `are ${higher ? "higher" : "lower"} than in the previous period` : `are ${higher ? "higher" : "lower"} than a year earlier`}.`;
  return `${n} grubun ${k}'${trPoss(k)} ${a.cmp === "prev" ? "önceki döneme" : "bir yıl öncesine"} göre daha ${higher ? "yüksek" : "düşük"}.`;
}

/** Points for the lead chart's window: 2y/3y/all, widened to include a marked index. */
export function windowStart(len: number, f: Freq, range: "2y" | "3y" | "all", mustInclude?: number): number {
  const n = f === "W" ? { "2y": 104, "3y": 156, all: 1e9 }[range] : { "2y": 24, "3y": 36, all: 1e9 }[range];
  let from = Math.max(0, len - 1 - n);
  if (mustInclude != null && mustInclude >= 0 && mustInclude < from) from = Math.max(0, mustInclude - (f === "W" ? 4 : 2));
  return from;
}

export const parseRange = (v: string | undefined): "2y" | "3y" | "all" => (v === "2y" || v === "all" ? v : "3y");
