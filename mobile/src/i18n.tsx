/**
 * Language: Turkish or English, the phone's own unless the reader picks one.
 *
 * Two kinds of text reach a screen. Findings, metric names and definitions come
 * from the API in both languages (`Text2`) because they are the website's own
 * computed sentences. The chrome around them is here. Nothing in this file may
 * state a figure or a direction.
 */
import AsyncStorage from "@react-native-async-storage/async-storage";
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

import { formatters, type Formatters, type Locale } from "./format";

const KEY = "carthago-prefs:locale";

/** The phone's language without a native module: Hermes and browsers both answer this. */
function deviceLocale(): Locale {
  try {
    return Intl.DateTimeFormat().resolvedOptions().locale.toLowerCase().startsWith("tr") ? "tr" : "en";
  } catch {
    return "en";
  }
}

const en = {
  tabs: { index: "Sector", banks: "Banks", economy: "Economy", news: "News" },
  switchLanguage: "Türkçe", switchHint: "Switch to Turkish", back: "Back", close: "Close", open: "Open",
  loading: "Loading", errOffline: "No connection", errOfflineSub: "Nothing is saved on this phone for this page yet. It opens once you are online.",
  errServer: "This page could not be loaded", errServerSub: "The server did not answer as expected. It is not your phone.",
  gate: { checking: "Connecting", upgrade: "Update Carthago to continue", upgradeSub: "This version can no longer show the latest data correctly. Install the newest version, or use the website.", down: "Carthago cannot be reached", downSub: "Check your connection and try again. Nothing is saved on this phone yet." },
  retry: "Try again", noData: "No data yet.", cached: (ago: string) => `Saved copy, ${ago}`, offline: "Could not refresh",
  freq: { M: "monthly", W: "weekly", Q: "quarterly" },
  vsPrev: { M: "on the month", W: "on the week", Q: "on the quarter" }, vsYear: "on the year",
  range: "Range", years: (n: number) => `${n}Y`,
  run: { M: "months", W: "weeks", Q: "quarters" },
  runText: (n: number, unit: string, up: boolean) => `${n} ${unit} ${up ? "up" : "down"} in a row`,
  chartHint: "Drag across the chart to read any period.",
  sector: {
    dataFor: (p: string) => `Data for ${p}`, measures: "Six measures", moved: "Who moved?",
    movedSub: (metric: string, date: string) => `${metric}. By bank group, ${date} against a year earlier.`,
    before: "A year earlier", now: "Latest", sectorLine: "Sector", movedNote: "BDDK's published group totals. Groups overlap and do not add up to the sector.",
    others: "Other findings", ahead: "Coming up", aheadNote: "Dates marked ~ are estimated from past release timing.",
  },
  banks: {
    title: "Banks", meta: (n: number, q: string) => `${n} banks, ${q}`, search: "Search for a bank", clear: "Clear search", none: (q: string) => `No bank matches “${q}”.`,
    all: "All banks", group: "Bank group", high: "Highest first", low: "Lowest first", flip: "Reverse the order",
    ccp: "Clearing house, not ranked", nm: "Not ranked",
    metrics: { totalAssets: "Assets", roe: "ROE", npl: "NPL", car: "Capital", nim: "Margin", costIncome: "Cost / income" },
    defs: {
      totalAssets: "Total assets, bank-only", roe: "Last 12 months' net profit ÷ average equity", npl: "Stage 3 loans ÷ gross loans",
      car: "Own funds ÷ risk-weighted assets", nim: "Last 12 months' net interest ÷ average interest-earning assets", costIncome: "Last 12 months' operating expenses ÷ income",
    },
    source: "Audited quarterly filings, bank-only.",
    types: { "10006": "State", "10005": "Domestic private", "10007": "Foreign", "10003": "Participation", "10004": "Development & investment" } as Record<string, string>,
  },
  bank: {
    basis: "audited, bank-only", median: "Median", middle: "Middle half", threshold: "Regulatory line",
    medianIs: (who: string, v: string, lower: number) => `${who} is ${v}; ${lower} ${lower === 1 ? "bank is" : "banks are"} lower.`,
    among: "Among peers", amongSub: (u: string, q: string) => `${u}, ${q}. Rank runs best to worst. Tap a measure to chart it.`,
    others: "Other peers", rank: (r: number, n: number) => `${r} of ${n}`,
    stages: "Loan stages", stagesSub: "Loans by IFRS 9 stage and the provisions held against each", stage: ["Stage 1, performing", "Stage 2, watch", "Stage 3, non-performing"], total: "Total loans", coverage: "Provisions", balance: "Loans",
    earnings: "Earnings quality", earningsSub: "ROE with movements in free provisions taken out", reported: "ROE as reported", adjusted: "ROE, adjusted", free: "Free provisions held",
    franchise: "Network", branches: "Branches", abroad: "of which abroad", staff: "Employees",
    kap: "Disclosures", kapSub: "Public Disclosure Platform (KAP)", web: "Full statements and history on carthago.app",
    ccp: "A clearing house, not a lender, so it is left out of every peer ranking.",
    ccpNote: "Peer ratios are not computed for a clearing house: its capital and liquidity answer a different question. The filed statements are on carthago.app.",
    noPeers: "Too few banks have filed this quarter to rank against.",
  },
  economy: { title: "Economy", note: "Monthly averages for rates and the lira; the current month covers the days so far." },
  news: {
    title: "News", all: "All", official: "Authorities", kap: "KAP", today: "Today", yesterday: "Yesterday", empty: "Nothing here in the latest lines.",
    briefing: "Regulation in force", briefingSub: (n: number, ago: string) => `${n} rules, updated ${ago}`, updated: (ago: string) => `Updated ${ago}`,
    briefingBy: (n: number, date: string) => `Summarised by an AI model from ${n} official texts on ${date}. Check the source text before relying on it.`,
    source: "Official sources only: KAP, TCMB, BDDK.",
  },
  ahead: { mpc: "TCMB rate decision", "mpc-minutes": "TCMB meeting summary", "inflation-report": "TCMB Inflation Report", fsr: "TCMB Financial Stability Report", "bddk-monthly": "BDDK monthly bulletin", "brsa-filings": "Banks' quarterly reports" } as Record<string, string>,
  site: "Open carthago.app", disclaimer: "Information only, not investment advice.",
};

const tr: typeof en = {
  tabs: { index: "Sektör", banks: "Bankalar", economy: "Ekonomi", news: "Haberler" },
  switchLanguage: "English", switchHint: "İngilizceye geç", back: "Geri", close: "Kapat", open: "Aç",
  loading: "Yükleniyor", errOffline: "Bağlantı yok", errOfflineSub: "Bu sayfa için telefonda kayıtlı veri yok. Bağlantı gelince açılacak.",
  errServer: "Sayfa yüklenemedi", errServerSub: "Sunucu beklenen yanıtı vermedi. Sorun telefonunuzda değil.",
  gate: { checking: "Bağlanıyor", upgrade: "Devam etmek için Carthago'yu güncelleyin", upgradeSub: "Bu sürüm artık güncel veriyi doğru gösteremiyor. Yeni sürümü yükleyin ya da siteyi kullanın.", down: "Carthago'ya ulaşılamıyor", downSub: "Bağlantınızı kontrol edip yeniden deneyin. Telefonda henüz kayıtlı veri yok." },
  retry: "Yeniden dene", noData: "Henüz veri yok.", cached: (ago) => `Kayıtlı kopya, ${ago}`, offline: "Yenilenemedi",
  freq: { M: "aylık", W: "haftalık", Q: "çeyreklik" },
  vsPrev: { M: "aylık", W: "haftalık", Q: "çeyreklik" }, vsYear: "yıllık",
  range: "Aralık", years: (n) => `${n}Y`,
  run: { M: "ay", W: "hafta", Q: "çeyrek" },
  runText: (n, unit, up) => `${n} ${unit} üst üste ${up ? "yükseliş" : "düşüş"}`,
  chartHint: "Herhangi bir dönemi okumak için parmağınızı grafikte gezdirin.",
  sector: {
    dataFor: (p) => `${p} verisi`, measures: "Altı gösterge", moved: "Kim ayrıştı?",
    movedSub: (metric, date) => `${metric}. Banka gruplarına göre, ${date} ve bir yıl öncesi.`,
    before: "Bir yıl önce", now: "Güncel", sectorLine: "Sektör", movedNote: "BDDK'nın yayımladığı grup toplamları. Gruplar kesişir; toplamları sektörü vermez.",
    others: "Diğer bulgular", ahead: "Takvim", aheadNote: "~ işaretli tarihler geçmiş yayın zamanlarından tahmin edilir.",
  },
  banks: {
    title: "Bankalar", meta: (n, q) => `${n} banka, ${q}`, search: "Banka ara", clear: "Aramayı temizle", none: (q) => `“${q}” ile eşleşen banka yok.`,
    all: "Tüm bankalar", group: "Banka grubu", high: "Yüksekten düşüğe", low: "Düşükten yükseğe", flip: "Sırayı ters çevir",
    ccp: "Takas kurumu, sıralanmaz", nm: "Sıralanmaz",
    metrics: { totalAssets: "Aktifler", roe: "Özkaynak kârlılığı", npl: "Takipteki kredi", car: "Sermaye", nim: "Marj", costIncome: "Gider / gelir" },
    defs: {
      totalAssets: "Toplam aktifler, solo", roe: "Son 12 ay net kâr ÷ ortalama özkaynak", npl: "Üçüncü aşama ÷ brüt krediler",
      car: "Özkaynak ÷ risk ağırlıklı varlıklar", nim: "Son 12 ay net faiz ÷ ortalama faiz getiren aktifler", costIncome: "Son 12 ay faaliyet giderleri ÷ gelirler",
    },
    source: "Denetimli çeyreklik raporlar, solo.",
    types: { "10006": "Kamu", "10005": "Yerli özel", "10007": "Yabancı", "10003": "Katılım", "10004": "Kalkınma ve yatırım" },
  },
  bank: {
    basis: "denetimli, solo", median: "Medyan", middle: "Orta yarı", threshold: "Yasal eşik",
    medianIs: (who, v, lower) => `${who} ${v}; ${lower} bankanın değeri daha düşük.`,
    among: "Emsaller arasında", amongSub: (u, q) => `${u}, ${q}. Sıra, iyiden kötüye. Grafiğe almak için bir göstergeye dokunun.`,
    others: "Diğer emsaller", rank: (r, n) => `${n} banka içinde ${r}.`,
    stages: "Kredi aşamaları", stagesSub: "TFRS 9 aşamalarına göre krediler ve ayrılan karşılıklar", stage: ["1. aşama, canlı", "2. aşama, yakın izleme", "3. aşama, takipteki"], total: "Toplam krediler", coverage: "Karşılık", balance: "Kredi",
    earnings: "Kâr kalitesi", earningsSub: "Serbest karşılık hareketleri çıkarıldığında özkaynak kârlılığı", reported: "Raporlanan", adjusted: "Düzeltilmiş", free: "Serbest karşılık stoku",
    franchise: "Şube ağı", branches: "Şube", abroad: "yurt dışında", staff: "Çalışan",
    kap: "Bildirimler", kapSub: "Kamuyu Aydınlatma Platformu (KAP)", web: "Tüm tablolar ve geçmiş carthago.app'te",
    ccp: "Kredi veren bir banka değil, takas kurumu; bu yüzden emsal sıralamalarına girmez.",
    ccpNote: "Takas kurumu için emsal oranları hesaplanmaz: sermayesi ve likiditesi başka bir soruyu yanıtlar. Raporlanan tablolar carthago.app'te.",
    noPeers: "Bu çeyrekte sıralama yapacak kadar banka rapor yayımlamadı.",
  },
  economy: { title: "Ekonomi", note: "Faiz ve kur aylık ortalamadır; içinde bulunulan ay, şimdiye kadarki günleri kapsar." },
  news: {
    title: "Haberler", all: "Tümü", official: "Resmî kurumlar", kap: "KAP", today: "Bugün", yesterday: "Dün", empty: "Son satırlarda bu türden haber yok.",
    briefing: "Yürürlükteki düzenlemeler", briefingSub: (n, ago) => `${n} kural, ${ago} güncellendi`, updated: (ago) => `${ago.charAt(0).toLocaleUpperCase("tr")}${ago.slice(1)} güncellendi`,
    briefingBy: (n, date) => `${n} resmî metinden bir yapay zekâ modeli tarafından özetlendi (${date}). Dayanak almadan önce kaynak metne bakın.`,
    source: "Yalnızca resmî kaynaklar: KAP, TCMB, BDDK.",
  },
  ahead: { mpc: "TCMB faiz kararı", "mpc-minutes": "TCMB toplantı özeti", "inflation-report": "TCMB Enflasyon Raporu", fsr: "TCMB Finansal İstikrar Raporu", "bddk-monthly": "BDDK aylık bülteni", "brsa-filings": "Bankaların çeyrek raporları" },
  site: "carthago.app'i aç", disclaimer: "Bilgi amaçlıdır, yatırım tavsiyesi değildir.",
};

interface I18n { l: Locale; t: typeof en; f: Formatters; setLocale: (l: Locale) => void }
const Ctx = createContext<I18n | null>(null);

export function LocaleProvider({ children }: { children: ReactNode }) {
  const [l, setL] = useState<Locale>(deviceLocale);
  useEffect(() => {
    let live = true;
    AsyncStorage.getItem(KEY).then((v) => { if (live && (v === "tr" || v === "en")) setL(v); }).catch(() => {});
    return () => { live = false; };
  }, []);
  const setLocale = useCallback((next: Locale) => {
    setL(next);
    AsyncStorage.setItem(KEY, next).catch(() => {});
  }, []);
  const value = useMemo<I18n>(() => ({ l, t: l === "tr" ? tr : en, f: formatters[l], setLocale }), [l, setLocale]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useI18n(): I18n {
  const v = useContext(Ctx);
  if (!v) throw new Error("useI18n() called outside <LocaleProvider>");
  return v;
}
