/**
 * Non-bank lenders: financial leasing, factoring and financing companies, and
 * how much of the banks' business they hold.
 *
 * Compares the BDDK non-bank monthly bulletin (`nonbank_balance_sheet`)
 * against the in-D1 banking-sector aggregate (`balance_sheet`,
 * bank_type_code = 10001). Both bulletins are published in Million TL, so the
 * two sides are directly comparable and same-source.
 *
 * Scope: the three credit-substitution sectors (they compete with bank
 * lending). VYŞ asset-management is a COMPLEMENT (buys NPLs from banks) and
 * savings-finance isn't in this bulletin — both are out of scope here.
 *
 * Every series is Million TL by 'YYYY-MM'; a figure a sector did not report is
 * null, so a total over the three exists only where all three reported.
 */
import { cachedAll } from "@/app/lib/db";
import { shareSeries, sumSeries } from "./digital-math";
import type { Locale, Pt } from "./findings";

/** Largest first, by assets. */
export const SECTORS = [
  { code: "leasing", label: { en: "Leasing", tr: "Finansal kiralama" } },
  { code: "factoring", label: { en: "Factoring", tr: "Faktoring" } },
  { code: "financing", label: { en: "Financing companies", tr: "Finansman şirketleri" } },
] as const satisfies readonly { code: string; label: Record<Locale, string> }[];
export type SectorCode = (typeof SECTORS)[number]["code"];

interface NbAgg {
  sector_code: string;
  year: number;
  month: number;
  assets: number | null; // VARLIK TOPLAMI
  credit: number | null; // roman-V amortized-cost financial assets (the lending book)
  equity: number | null; // XIV. ÖZKAYNAKLAR
}

interface BankAgg {
  year: number;
  month: number;
  assets: number | null; // TOPLAM AKTİFLER
  credit: number | null; // Krediler (net loans)
}

/** One aggregate row per (sector, period): assets, lending book, equity. */
function nbfiRows() {
  return cachedAll<NbAgg>(
    `SELECT sector_code, year, month,
        MAX(CASE WHEN item_name = 'VARLIK TOPLAMI' THEN amount_total END) AS assets,
        MAX(CASE WHEN item_name LIKE 'V. İTFA EDİLMİŞ MALİYETİ%' THEN amount_total END) AS credit,
        MAX(CASE WHEN item_name LIKE 'XIV. ÖZKAYNAKLAR%' THEN amount_total END) AS equity
     FROM nonbank_balance_sheet
     WHERE source = 'bddk'
     GROUP BY sector_code, year, month
     ORDER BY year, month`,
  );
}

/** Banking-sector aggregate (bank_type_code 10001): total assets + net loans. */
function bankRows() {
  return cachedAll<BankAgg>(
    `SELECT year, month,
        MAX(CASE WHEN item_name = 'TOPLAM AKTİFLER' THEN amount_total END) AS assets,
        MAX(CASE WHEN item_name LIKE 'Krediler%' THEN amount_total END) AS credit
     FROM balance_sheet
     WHERE bank_type_code = '10001' AND currency = 'TL'
     GROUP BY year, month
     ORDER BY year, month`,
  );
}

type Field = "assets" | "credit" | "equity";
export interface NonBankBook {
  /** Per sector, Million TL. */
  sectors: Record<Field, Record<SectorCode, Pt[]>>;
  /** The three sectors together, Million TL. */
  total: Record<Field, Pt[]>;
  bank: Record<"assets" | "credit", Pt[]>;
  /** Non-bank ÷ (bank + non-bank), percent. */
  share: Record<"assets" | "credit", Pt[]>;
}

const key = (r: { year: number; month: number }) => `${r.year}-${String(r.month).padStart(2, "0")}`;

/** The two bulletins' rows as series. Pure, for the tests. */
export function toBook(nb: readonly NbAgg[], bk: readonly BankAgg[]): NonBankBook {
  const periods = [...new Set(nb.map(key))].sort();
  const cell = new Map(nb.map((r) => [`${r.sector_code}|${key(r)}`, r]));
  const field = (f: Field) => Object.fromEntries(SECTORS.map((s) => [s.code,
    periods.map((period) => ({ period, value: cell.get(`${s.code}|${period}`)?.[f] ?? null }))])) as Record<SectorCode, Pt[]>;
  const sectors = { assets: field("assets"), credit: field("credit"), equity: field("equity") };
  const all = (f: Field) => sumSeries(...SECTORS.map((s) => sectors[f][s.code]));
  const total = { assets: all("assets"), credit: all("credit"), equity: all("equity") };
  const bank = {
    assets: bk.map((r) => ({ period: key(r), value: r.assets })),
    credit: bk.map((r) => ({ period: key(r), value: r.credit })),
  };
  return { sectors, total, bank, share: { assets: shareSeries(total.assets, bank.assets), credit: shareSeries(total.credit, bank.credit) } };
}

export async function nonBankBook(): Promise<NonBankBook> {
  const [nb, bk] = await Promise.all([nbfiRows(), bankRows()]);
  return toBook(nb, bk);
}
