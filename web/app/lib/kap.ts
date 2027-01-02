/**
 * KAP ownership-structure queries against D1 (`kap_ownership` table).
 *
 * Rows come from each bank's KAP Genel Bilgi Formu §5, refreshed weekly by
 * the bulletin-lane cron (see docs/OPERATIONS.md §KAP ownership). `as_of` is
 * the KAP filing date — ownership rows can be years old if the structure
 * hasn't changed; free-float rows are refreshed near-daily by KAP.
 */
import { cachedAll } from "./db";

export type KapItem =
  | "shareholder"
  | "indirect_shareholder"
  | "free_float"
  | "paid_in_capital"
  | "capital_ceiling"
  | "subsidiary";

export interface KapOwnershipRow {
  item: KapItem;
  seq: number;
  /** Shareholder / subsidiary name, or the share-class ISIN for free_float rows. */
  holder: string | null;
  /** Nominal amount. TL for ownership rows (caveat: in the non-listed form
   *  variant some banks repeat the percentage here — ratio_pct is
   *  authoritative); for subsidiary rows it is in `currency`. */
  share_tl: number | null;
  ratio_pct: number | null;
  voting_pct: number | null;
  as_of: string | null;
  /** subsidiary rows: ISO currency of share_tl (TRY/EUR/USD/…). */
  currency: string | null;
  /** subsidiary rows: scope of activities (Turkish, as filed). */
  activity: string | null;
  /** subsidiary rows: relation type (Bağlı Ortaklık / İştirak / …). */
  relation: string | null;
}

// Grid-label readers (total / residual rows, ranking) live in a pure module
// so client components can use them without pulling in the D1 client.
export {
  disclosedShareholders,
  foldGridLabel,
  isResidualHolder,
  isTotalRow,
  largestDisclosedShareholder,
  type DisclosedShareholders,
} from "./kap-labels";

/** Conjunctions and articles stay lower case inside a name. */
const SMALL_WORDS = new Set(["ve", "ile", "veya", "and", "of", "the", "for", "de", "da"]);

/** Initialisms KAP prints in capitals that must stay in capitals
 *  ("ZİRAAT PORTFÖY BIST LİKİT…" is not "Bıst"). Compared on the filed word. */
const KEEP_CAPS = new Set([
  "BIST", "KAP", "BES", "TMSF", "TVF", "KOBİ", "ETF", "HSBC", "ING", "BBVA", "BNP", "BNPP", "TEB", "QNB",
  "ICBC", "ADQ", "NBD", "UK", "USA", "LLC", "LLP", "PJSC", "OJSC", "PLC", "RSC", "NV", "BV", "AG", "CO",
]);

/** Title-case, Turkish-aware (so İ/ı fold correctly). Only an all-capitals
 *  name is recased: a name filed in mixed case ("HSBC Middle East Holdings
 *  B.V.") already carries its own casing and is returned as filed. */
export function titleCaseTr(s: string): string {
  const words = s.split(/\s+/).filter(Boolean);
  if (/\p{Ll}/u.test(s)) return words.join(" ");
  // Turkish casing only for a Turkish name: lower-casing "BANCO BILBAO" in
  // tr-TR maps I to dotless ı ("Bılbao"). A name with no Turkish letter at
  // all is cased in English.
  const locale = /[ÇĞİÖŞÜçğıöşü]/.test(s) ? "tr-TR" : "en-US";
  return words
    .map((filed, i) => {
      const w = filed.toLocaleLowerCase(locale);
      // An abbreviation with dots ("T.C.", "T.A.O") stays in capitals.
      if (/^(\p{L}\.)+\p{L}?\.?$/u.test(w) || KEEP_CAPS.has(filed.replace(/[.,;:]+$/, ""))) return filed;
      if (i > 0 && SMALL_WORDS.has(w)) return w;
      // Each part of a hyphenated name is a word ("Samruk-Kazyna").
      return w.replace(/(^|-)(\p{L})/gu, (_, sep: string, c: string) => sep + c.toLocaleUpperCase(locale));
    })
    .join(" ");
}

/** "AK PORTFÖY YÖNETİMİ A.Ş." → "Ak Portföy Yönetimi" — strip the legal suffix,
 *  title-case, and cap to the first few words so it reads as a chip. */
export function holderShortName(name: string | null): string {
  let s = (name ?? "").trim();
  s = s.replace(/\s*ANON[İI]M\s+Ş[İI]RKET[İI]\s*$/giu, "");
  s = s.replace(/\s*A\.?\s*Ş\.?\s*$/iu, "");
  s = s.replace(/,?\s+S\.\s*A\.?\s*$/iu, "");
  s = titleCaseTr(s);
  const words = s.split(/\s+/).filter(Boolean);
  return words.length > 4 ? `${words.slice(0, 4).join(" ")}…` : s;
}

/** All ownership rows for one bank, grid order preserved. */
export async function bankOwnership(ticker: string): Promise<KapOwnershipRow[]> {
  return cachedAll<KapOwnershipRow>(
    `SELECT item, seq, holder, share_tl, ratio_pct, voting_pct, as_of,
            currency, activity, relation
     FROM kap_ownership
     WHERE bank_ticker = ?
     ORDER BY item, seq`,
    [ticker],
  );
}

export type KapOwnershipRowWithBank = KapOwnershipRow & { bank_ticker: string };

/**
 * Ownership + subsidiary rows for EVERY bank in one query (~330 rows) —
 * feeds buildOwnershipGraph() for the /ownership sector network.
 */
export async function sectorOwnership(): Promise<KapOwnershipRowWithBank[]> {
  return cachedAll<KapOwnershipRowWithBank>(
    `SELECT bank_ticker, item, seq, holder, share_tl, ratio_pct, voting_pct,
            as_of, currency, activity, relation
     FROM kap_ownership
     WHERE item IN ('shareholder', 'indirect_shareholder', 'subsidiary', 'free_float')
     ORDER BY bank_ticker, item, seq`,
    [],
  );
}
