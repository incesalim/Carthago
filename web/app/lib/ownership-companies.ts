/**
 * What the banks own, read from KAP's §7 grid: each row is either an
 * institution the sector holds together (KKB, BKM, Takasbank…) or a company
 * in one line of business. Patterns match the folded name (foldName: capitals,
 * no diacritics), so İ/I and "A.Ş."/"AŞ" spellings of one company meet.
 */
export type L2 = { tr: string; en: string };
const l = (tr: string, en: string): L2 => ({ tr, en });

/** Capitals without diacritics, single spaces; for matching only. */
export function foldName(s: string | null | undefined): string {
  return (s ?? "").replace(/ı/g, "i").normalize("NFKD").replace(/[̀-ͯ]/g, "").toUpperCase().replace(/\s+/g, " ").trim();
}

export interface JointDef { id: string; match: RegExp; name: L2; what: L2; /** The institution is itself a bank. */ bank?: boolean }
export const JOINT: readonly JointDef[] = [
  { id: "tskb", bank: true, match: /SINAI KALKINMA BANKASI/, name: l("TSKB", "TSKB"), what: l("Kalkınma bankası", "Development bank") },
  { id: "atbank", bank: true, match: /^ARAP-TURK BANKASI/, name: l("Arap Türk Bankası", "Arab Turkish Bank"), what: l("Mevduat bankası", "Deposit bank") },
  { id: "takas", bank: true, match: /TAKAS VE SAKLAMA BANKASI/, name: l("Takasbank", "Takasbank"), what: l("Takas ve saklama", "Clearing and custody") },
  { id: "kkb", match: /KREDI KAYIT BUROSU/, name: l("Kredi Kayıt Bürosu (KKB)", "Credit Bureau (KKB)"), what: l("Kredi sicili ve risk bilgisi", "Credit records and risk data") },
  { id: "bilesim", match: /^BILESIM FINANSAL/, name: l("Bileşim", "Bileşim"), what: l("Kart ve ödeme altyapısı", "Card and payment infrastructure") },
  { id: "bif", match: /^BIRLESIK IPOTEK/, name: l("Birleşik İpotek Finansmanı", "Birleşik İpotek Finansmanı"), what: l("İpotek menkul kıymetleştirme", "Mortgage refinancing") },
  { id: "bvy", match: /^BIRLESIM VARLIK/, name: l("Birleşim Varlık Yönetim", "Birleşim Varlık Yönetim"), what: l("Sorunlu kredi alımı", "Buys problem loans") },
  { id: "bkm", match: /^BANKALAR ?ARASI KART/, name: l("Bankalararası Kart Merkezi (BKM)", "Interbank Card Center (BKM)"), what: l("Kart takası", "Card clearing") },
  { id: "jcr", match: /^JCR AVRASYA/, name: l("JCR Avrasya", "JCR Eurasia"), what: l("Kredi derecelendirme", "Credit rating") },
  { id: "kgf", match: /KREDI GARANTI FONU/, name: l("Kredi Garanti Fonu (KGF)", "Credit Guarantee Fund (KGF)"), what: l("KOBİ kredi kefaleti", "Guarantees for SME loans") },
  { id: "ige", match: /^IHRACA+TI GELISTIRME/, name: l("İhracatı Geliştirme (İGE)", "Export guarantee company (İGE)"), what: l("İhracat kredi kefaleti", "Guarantees for export loans") },
  { id: "tcmb", match: /^(T\.C\. ?|TURKIYE CUMHURIYET )MERKEZ BANKASI/, name: l("TCMB", "CBRT"), what: l("Merkez bankası", "Central bank") },
  { id: "bist", match: /^BORSA ISTANBUL/, name: l("Borsa İstanbul", "Borsa İstanbul"), what: l("Borsa", "Stock exchange") },
];

export interface LineDef { id: string; name: L2; match: RegExp }
/** First match wins; "other" takes the rest. This is also the column order. */
export const LINES: readonly LineDef[] = [
  { id: "abroad", name: l("Yurt dışı banka", "Bank abroad"), match: /^GETINSHA|BANK AG\b|BANK INTERNATIONAL|^HALKBANK A\.?D|^DHB |^JSC DENIZ|^JOINT STOCK COMPANY ISBANK|KIBRIS|WORLD VAKIF|^YAPI KREDI BANK |^BANQUE |BANKING UNIT/ },
  { id: "lease", name: l("Finansal kiralama", "Leasing"), match: /FINANSAL KIRALAMA|\bIJARA\b/ },
  { id: "factoring", name: l("Faktoring", "Factoring"), match: /FAKTORING/ },
  { id: "broker", name: l("Aracı kurum", "Brokerage"), match: /\bMENKUL (DEGERLER|KIYMETLER)|^YATIRIM FINANSMAN/ },
  { id: "asset", name: l("Portföy yönetimi", "Asset management"), match: /PORTFOY/ },
  { id: "insurance", name: l("Sigorta ve emeklilik", "Insurance and pensions"), match: /SIGORTA|EMEKLILIK|REASURANS/ },
  { id: "pay", name: l("Ödeme ve e-para", "Payments and e-money"), match: /\bODEME|ELEKTRONIK PARA/ },
  { id: "reit", name: l("GYO", "REIT"), match: /GAYRIMENKUL YATIRIM ORT/ },
  { id: "sukuk", name: l("Varlık kiralama", "Sukuk issuer"), match: /VARLIK KIRALAMA/ },
  { id: "tech", name: l("Teknoloji", "Technology"), match: /TEKNOLOJI|YAZILIM|BILISIM|BILGI ISLEM|ELEKTRONIK BILGI/ },
  { id: "other", name: l("Diğer şirketler", "Other companies"), match: /^/ },
];

/** Names KAP files in a form no casing rule can repair, or too long to read. */
export const COMPANY_NAMES: readonly [RegExp, L2][] = [
  [/^KIBRIS VAKIFLAR/, l("Kıbrıs Vakıflar Bankası", "Kıbrıs Vakıflar Bankası")],
  [/WORLD VAKIF/, l("World Vakıf UBB", "World Vakıf UBB")],
  [/^JOINT STOCK COMPANY ISBANK GEORGIA/, l("İşbank Gürcistan", "İşbank Georgia")],
  [/^JOINT STOCK COMPANY ISBANK/, l("İşbank Rusya", "İşbank Russia")],
  [/^ISBANK AG/, l("İşbank AG (Almanya)", "İşbank AG (Germany)")],
  [/^TURKIYE SISE VE CAM/, l("Şişecam", "Şişecam")],
  [/^MOKA UNITED/, l("Moka United", "Moka United")],
  [/^BANQUE DE COMMERCE/, l("Banque de Commerce et de Placements", "Banque de Commerce et de Placements")],
  [/^YAPI KREDI BANK NEDERLAND/, l("Yapı Kredi Bank Nederland", "Yapı Kredi Bank Nederland")],
  [/^YAPI KREDI BANK AZERBAYCAN/, l("Yapı Kredi Bank Azerbaycan", "Yapı Kredi Bank Azerbaijan")],
  [/^YAPI KREDI BANK DEUTSCHLAND/, l("Yapı Kredi Bank Deutschland", "Yapı Kredi Bank Deutschland")],
  [/^YAPI KREDI HOLDING/, l("Yapı Kredi Holding B.V.", "Yapı Kredi Holding B.V.")],
  [/^ALLIANZ YASAM/, l("Allianz Yaşam ve Emeklilik", "Allianz Yaşam ve Emeklilik")],
  [/^GARANTI BANK INTERNATIONAL/, l("Garanti BBVA International", "Garanti BBVA International")],
  [/^DHB BANK/, l("DHB Bank (Hollanda)", "DHB Bank (Netherlands)")],
  [/^HALKBANK A\.?D.*BEOGRAD/, l("Halkbank Sırbistan", "Halkbank Serbia")],
  [/^HALKBANK A\.?D.*SKOPJE/, l("Halkbank Kuzey Makedonya", "Halkbank North Macedonia")],
  [/^VAKIFBANK INTERNATIONAL/, l("VakıfBank International AG", "VakıfBank International AG")],
  [/^IBTECH/, l("Ibtech", "Ibtech")], [/^INTERTECH/, l("Intertech", "Intertech")], [/^IS NET /, l("İş Net", "İş Net")],
  [/TII-IVCI/, l("İstanbul Venture Capital Initiative alt fonu", "İstanbul Venture Capital Initiative sub-fund")],
  [/^STICHTING CUSTODY/, l("Stichting Custody Services YKB", "Stichting Custody Services YKB")],
  [/^YAPI KREDI KULTUR/, l("Yapı Kredi Kültür Sanat Yayıncılık", "Yapı Kredi Kültür Sanat Yayıncılık")],
  [/^ROKETSAN/, l("Roketsan", "Roketsan")],
];
