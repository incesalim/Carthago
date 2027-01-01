/**
 * The words of a bank's "Among peers" block: measure names and definitions, the
 * peer universes, and the computed headline over a `HeroPick`. The bank page
 * (banks/[ticker]/Overview.tsx) and the mobile API (lib/app-findings.ts) both
 * read these, so the site and the app say the same sentence about a bank.
 * Text is EN/TR inline because the Turkish sentences need case suffixes.
 */
import type { Locale } from "./findings";
import type { HeroPick, PeerRow, PeerUniverse } from "./bank-overview";
import type { MetricKey } from "./heatmap";

export type L2 = Record<Locale, string>;
export const t2 = (en: string, tr: string): L2 => ({ en, tr });

export const MET: Partial<Record<MetricKey, { name: L2; def: L2 }>> = {
  total_assets: { name: t2("Total assets", "Toplam aktifler"), def: t2("Balance-sheet size", "Bilanço büyüklüğü") },
  car: { name: t2("Capital adequacy", "Sermaye yeterliliği"), def: t2("Total own funds ÷ risk-weighted assets", "Toplam özkaynak ÷ risk ağırlıklı varlıklar") },
  cet1: { name: t2("CET1 ratio", "Çekirdek sermaye oranı"), def: t2("Common equity tier 1 ÷ risk-weighted assets", "Ana sermaye (CET1) ÷ risk ağırlıklı varlıklar") },
  npl_ratio: { name: t2("NPL ratio", "Takipteki kredi oranı"), def: t2("Stage 3 loans ÷ gross loans", "Üçüncü aşama ÷ brüt krediler") },
  npl_coverage: { name: t2("NPL coverage", "Karşılık oranı"), def: t2("Stage 3 provisions ÷ non-performing loans", "Üçüncü aşama karşılığı ÷ takipteki krediler") },
  roe: { name: t2("Return on equity", "Özkaynak kârlılığı"), def: t2("Last 12 months' net profit ÷ average equity", "Son 12 ay net kâr ÷ ortalama özkaynak") },
  nim: { name: t2("Net interest margin", "Net faiz marjı"), def: t2("Last 12 months' net interest ÷ average interest-earning assets", "Son 12 ay net faiz ÷ ortalama faiz getiren aktifler") },
  cost_income: { name: t2("Cost / income", "Gider / gelir"), def: t2("Last 12 months' operating expenses ÷ income; lower is better", "Son 12 ay faaliyet giderleri ÷ gelirler; düşük olan iyi") },
  lcr: { name: t2("Liquidity coverage", "Likidite karşılama oranı"), def: t2("High-quality liquid assets ÷ 30-day net outflows", "Yüksek kaliteli likit varlık ÷ 30 günlük net çıkış") },
};
export const GROUP: Record<PeerRow["spec"]["group"], L2> = {
  scale: t2("Scale", "Ölçek"),
  capital: t2("Capital", "Sermaye"),
  quality: t2("Asset quality", "Aktif kalitesi"),
  returns: t2("Profitability", "Kârlılık"),
  liquidity: t2("Liquidity", "Likidite"),
};
/** "23 deposit banks" / "23 mevduat bankası" (Turkish keeps the noun singular after a numeral). */
export const UNI_N: Record<PeerUniverse, L2> = {
  deposit: t2("deposit banks", "mevduat bankası"),
  participation: t2("participation banks", "katılım bankası"),
  devinv: t2("development & investment banks", "kalkınma ve yatırım bankası"),
  all: t2("banks", "banka"),
};
export const UNI_PL: Record<PeerUniverse, L2> = {
  deposit: t2("Deposit banks", "Mevduat bankaları"),
  participation: t2("Participation banks", "Katılım bankaları"),
  devinv: t2("Development & investment banks", "Kalkınma ve yatırım bankaları"),
  all: t2("All banks", "Tüm bankalar"),
};
export const UNI_LOC: Record<PeerUniverse, string> = {
  deposit: "mevduat bankalarında",
  participation: "katılım bankalarında",
  devinv: "kalkınma ve yatırım bankalarında",
  all: "tüm bankalarda",
};
export const uniCount = (n: number, u: PeerUniverse, l: Locale) => `${n} ${UNI_N[u][l]}`;
/** "The deposit-bank median" / "Mevduat bankalarının medyanı". */
export const MEDIAN_OF: Record<PeerUniverse, L2> = {
  deposit: t2("the deposit-bank median", "mevduat bankalarının medyanı"),
  participation: t2("the participation-bank median", "katılım bankalarının medyanı"),
  devinv: t2("the development & investment bank median", "kalkınma ve yatırım bankalarının medyanı"),
  all: t2("the median across all banks", "tüm bankaların medyanı"),
};
export const cap = (s: string) => s.charAt(0).toLocaleUpperCase("tr") + s.slice(1);
export const rankText = (rank: number, n: number, l: Locale) => (l === "tr" ? `${n} içinde ${rank}.` : `${rank} of ${n}`);

/** Whether a hero's streak is a rise (a run the wrong way on a "lower is better" measure is one). */
export const heroUp = (hero: HeroPick): boolean =>
  hero.row.spec.higherIsBetter ? hero.kind === "better_streak" : hero.kind === "worse_streak";

/** The bank page's headline: one whole sentence per story and language. */
export function heroHeadline(hero: HeroPick, l: Locale): string {
  const r = hero.row;
  const name = MET[r.spec.key]?.name[l] ?? r.spec.key;
  const plural = r.spec.key === "total_assets";
  const up = heroUp(hero);
  const aboveMed = r.value > r.median;
  const favourable = r.spec.higherIsBetter ? aboveMed : !aboveMed;
  const side = l === "tr" ? (aboveMed ? "üstünde" : "altında") : aboveMed ? "above" : "below";
  const highest = (hero.kind === "worst") !== r.spec.higherIsBetter;
  if (hero.kind === "worse_streak" || hero.kind === "better_streak") {
    const move = l === "tr" ? `${name} ${hero.streak} çeyrektir ${up ? "yükseliyor" : "düşüyor"}` : `${name} ${plural ? "have" : "has"} ${up ? "risen" : "fallen"} for ${hero.streak} quarters in a row`;
    const better = hero.kind === "better_streak";
    if (l === "tr") return `${move}; ${better ? "" : favourable ? "hâlâ " : ""}emsal medyanın ${better || favourable ? "" : "da "}${side}`;
    // The move and the position agree ("and is") or pull apart ("but is").
    return `${move} ${better === favourable ? "and" : "but"} ${plural ? "are" : "is"} ${!better && favourable ? "still " : ""}${side} the peer median`;
  }
  if (hero.kind === "worst" || hero.kind === "best") {
    return l === "tr"
      ? `${name} ${uniCount(r.n, r.universe, l)} arasında en ${highest ? "yüksek" : "düşük"}`
      : `${name}: the ${highest ? "highest" : "lowest"} of ${uniCount(r.n, r.universe, l)}`;
  }
  return l === "tr"
    ? `${name} emsal medyanın ${side}: ${rankText(r.rank, r.n, l)} sırada`
    : `${name} ${plural ? "are" : "is"} ${side} the peer median: ${rankText(r.rank, r.n, l)}`;
}
