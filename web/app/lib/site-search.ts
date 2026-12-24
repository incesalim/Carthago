/**
 * The masthead search: banks by ticker or name, measures by their common
 * names and abbreviations (NPL/TGA, CAR/SYR, ROE…), and pages by title, in
 * English and Turkish, with or without Turkish letters.
 *
 * Pure and synchronous: every entry is a constant here, so the box answers on
 * the first keystroke with no request. Display labels stay English source
 * strings; the component translates them with `tx`.
 */
import { BANK_NAMES } from "./bank_names";
import { normalizeSearchText } from "./search-text";

export type SearchResult =
  | { kind: "bank"; ticker: string; name: string; href: string }
  | { kind: "measure"; label: string; page: string; href: string }
  | { kind: "page"; label: string; section: string; href: string };

/** Other names people type for a bank: brand, English forms, short forms. */
const BANK_ALIASES: Record<string, string[]> = {
  GARAN: ["garanti", "bbva"],
  ISCTR: ["isbank", "is bankasi", "türkiye iş bankası"],
  YKBNK: ["yapi kredi", "ykb"],
  VAKBN: ["vakifbank", "vakiflar"],
  ZIRAAT: ["ziraat"],
  HALKB: ["halk"],
  QNBFB: ["qnb finansbank", "finansbank"],
  DENIZ: ["denizbank"],
  KUVEYT: ["kuveyt turk"],
  EXIM: ["eximbank"],
  KLNMA: ["kalkinma"],
  TSKB: ["sinai kalkinma"],
  TEB: ["turk ekonomi bankasi"],
};

/** Measures: what a reader calls them, and the chapter that holds them. */
const MEASURES: { label: string; page: string; href: string; words: string[] }[] = [
  { label: "NPL ratio", page: "Asset quality", href: "/asset-quality", words: ["npl", "tga", "takipteki", "takip", "non-performing", "bad loans", "asset quality", "aktif kalitesi", "sorunlu kredi"] },
  { label: "Stage 2 and provisions", page: "Asset quality", href: "/asset-quality", words: ["stage", "asama", "provision", "karsilik", "coverage", "ecl", "beklenen zarar"] },
  { label: "Capital adequacy", page: "Capital", href: "/capital", words: ["car", "syr", "capital adequacy", "sermaye yeterliligi", "sermaye", "cet1", "cekirdek sermaye", "leverage", "kaldirac"] },
  { label: "Loan growth", page: "Credit", href: "/credit", words: ["credit", "kredi", "loans", "loan growth", "kredi buyumesi", "buyume", "growth"] },
  { label: "Return on equity", page: "Profitability", href: "/profitability", words: ["roe", "roa", "return on equity", "ozkaynak karliligi", "karlilik", "profit", "kar"] },
  { label: "Net interest margin", page: "Profitability", href: "/profitability", words: ["nim", "margin", "marj", "net faiz", "cost income", "gider gelir"] },
  { label: "Loans to deposits", page: "Funding and liquidity", href: "/funding", words: ["ldr", "loan to deposit", "kredi mevduat", "deposits", "mevduat", "funding", "fonlama"] },
  { label: "Liquidity coverage", page: "Funding and liquidity", href: "/funding", words: ["lcr", "liquidity", "likidite", "likidite karsilama"] },
  { label: "Interest rates", page: "Rates", href: "/rates", words: ["rate", "rates", "faiz", "policy rate", "politika faizi", "deposit rate", "mevduat faizi", "loan rate", "kredi faizi"] },
  { label: "Inflation", page: "Inflation", href: "/economy/inflation", words: ["inflation", "enflasyon", "cpi", "tufe"] },
  { label: "FX position", page: "Market risk", href: "/market-risk", words: ["fx", "doviz", "yp", "net open position", "acik pozisyon", "repricing", "yeniden fiyatlama"] },
];

/** Pages by title. `section` is the menu they sit under. */
const PAGES: { label: string; section: string; href: string; words?: string[] }[] = [
  { label: "Overview", section: "Sector", href: "/", words: ["home", "ana sayfa", "genel bakis"] },
  { label: "Credit", section: "Sector", href: "/credit" },
  { label: "Funding and liquidity", section: "Sector", href: "/funding" },
  { label: "Asset quality", section: "Sector", href: "/asset-quality" },
  { label: "Capital", section: "Sector", href: "/capital" },
  { label: "Profitability", section: "Sector", href: "/profitability" },
  { label: "Regions", section: "Sector", href: "/regions", words: ["province", "il", "iller", "bolge"] },
  { label: "Banks", section: "Banks", href: "/banks", words: ["bankalar", "bank list"] },
  { label: "Compare", section: "Banks", href: "/cross-bank", words: ["karsilastir", "peer", "versus"] },
  { label: "Ownership", section: "Banks", href: "/ownership", words: ["shareholder", "ortaklik", "sahiplik"] },
  { label: "Actions", section: "Banks", href: "/actions", words: ["buyback", "issue", "ihrac", "islemler"] },
  { label: "Rates", section: "Markets", href: "/rates" },
  { label: "Funds", section: "Markets", href: "/funds", words: ["fon", "fonlar", "pension", "emeklilik"] },
  { label: "Digital", section: "Markets", href: "/digital", words: ["dijital", "mobile", "mobil"] },
  { label: "Non-bank", section: "Markets", href: "/non-bank", words: ["leasing", "factoring", "faktoring", "finansman"] },
  { label: "Economy", section: "Markets", href: "/economy", words: ["ekonomi", "gdp", "gsyh", "budget", "butce", "balance of payments", "odemeler dengesi"] },
  { label: "Regulation", section: "More", href: "/regulation", words: ["mevzuat", "duzenleme"] },
  { label: "Data and methods", section: "More", href: "/data", words: ["veri", "methodology", "yontem", "api", "download"] },
  { label: "News", section: "More", href: "/news", words: ["haber", "haberler", "press", "basin", "headlines", "kap", "son dakika"] },
];

/**
 * How well a normalized query hits a set of normalized words: 3 for a whole
 * word, 2 for a prefix, 1 for a substring of at least 3 letters, 0 for none.
 * Spaces are ignored on the second pass ("isbankasi" finds "İş Bankası").
 */
function score(q: string, words: string[]): number {
  const qs = q.replace(/\s+/g, "");
  let best = 0;
  for (const w of words) {
    const ws = w.replace(/\s+/g, "");
    if (w === q || ws === qs) return 3;
    if (w.startsWith(q) || ws.startsWith(qs) || w.split(/\s+/).some((part) => part.startsWith(q))) best = Math.max(best, 2);
    else if (q.length >= 3 && (w.includes(q) || ws.includes(qs))) best = Math.max(best, 1);
  }
  return best;
}

const norm = normalizeSearchText;
const BANK_INDEX = Object.entries(BANK_NAMES).map(([ticker, name]) => ({
  ticker,
  name,
  tick: norm(ticker),
  words: [name, ...(BANK_ALIASES[ticker] ?? [])].map(norm),
}));

/** A ticker matches whole or from its start only: "akb" is Akbank, not the
 *  middle of VAKBN. */
const tickerScore = (q: string, tick: string) => (tick === q ? 3 : tick.startsWith(q) ? 2 : 0);

/**
 * Results for a query: banks first (a ticker or name is the most specific
 * thing a reader types), then measures, then pages; at most `limit`.
 * `translate` maps an English label to the reader's language, so a Turkish
 * reader also finds "Sermaye" by typing the Turkish page title.
 */
export function searchSite(query: string, translate: (s: string) => string = (s) => s, limit = 8): SearchResult[] {
  const q = norm(query);
  if (!q) return [];
  const banks = BANK_INDEX
    .map((b) => ({ b, s: Math.max(tickerScore(q.replace(/\s+/g, ""), b.tick), score(q, b.words)) }))
    .filter((x) => x.s > 0)
    .sort((x, y) => y.s - x.s || x.b.name.localeCompare(y.b.name, "tr"))
    .slice(0, 6)
    .map(({ b }): SearchResult => ({ kind: "bank", ticker: b.ticker, name: b.name, href: `/banks/${b.ticker}` }));
  const measures = MEASURES
    .map((m) => ({ m, s: score(q, [m.label, translate(m.label), ...m.words].map(norm)) }))
    .filter((x) => x.s > 0)
    .sort((x, y) => y.s - x.s)
    .map(({ m }): SearchResult => ({ kind: "measure", label: m.label, page: m.page, href: m.href }));
  const seen = new Set(measures.map((m) => m.href));
  const pages = PAGES
    .map((p) => ({ p, s: score(q, [p.label, translate(p.label), ...(p.words ?? [])].map(norm)) }))
    .filter((x) => x.s > 0 && !seen.has(x.p.href))
    .sort((x, y) => y.s - x.s)
    .map(({ p }): SearchResult => ({ kind: "page", label: p.label, section: p.section, href: p.href }));
  return [...banks, ...measures, ...pages].slice(0, limit);
}
