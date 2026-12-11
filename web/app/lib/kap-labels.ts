/**
 * Readers for the KAP Genel Bilgi Formu §5 shareholder grid. Pure: no D1, so
 * server pages, client graphs and tests share one definition of the grid's
 * "Toplam" total and "Diğer" residual lines.
 */
import type { KapOwnershipRow } from "./kap";

/**
 * Fold a KAP grid label for matching: Turkish and ASCII spellings compare
 * equal ("Diğer", "DİĞER", "DIGER", "diger"), whitespace is collapsed, and a
 * trailing English gloss is dropped ("Diğer (Other)", "Toplam / Total").
 * For matching only; never display the folded form.
 */
export function foldGridLabel(name: string | null): string {
  return (name ?? "")
    .replace(/[ıİ]/g, (c) => (c === "ı" ? "i" : "I"))
    .normalize("NFKD")
    .replace(/[\u0300-\u036f]/g, "")
    .toUpperCase()
    .replace(/\s+/g, " ")
    .trim()
    .replace(/\s*\([^)]*\)$/, "")
    .replace(/\s*\/.*$/, "")
    .replace(/[\s.:;,-]+$/, "")
    .trim();
}

const TOTAL_LABELS = new Set(["TOPLAM", "GENEL TOPLAM", "TOTAL", "GRAND TOTAL"]);
const RESIDUAL_LABELS = new Set([
  "DIGER", "DIGERLERI", "DIGER ORTAKLAR", "DIGER PAY SAHIPLERI", "DIGER HISSEDARLAR",
  "HALKA ACIK", "HALKA ACIK KISIM", "HALKA ACIK OLAN KISIM",
  "OTHER", "OTHERS", "OTHER SHAREHOLDERS", "FREE FLOAT", "PUBLIC",
]);

/** The grid's "Toplam" / "Toplam (Total)" line: an aggregate, never a holder.
 *  Exact match on purpose: a genuine name may start with "Total". */
export function isTotalRow(name: string | null): boolean {
  return TOTAL_LABELS.has(foldGridLabel(name));
}

/**
 * The grid's catch-all line ("Diğer", "Diğer (Other)", "Halka açık"). It is
 * whatever the named holders leave of 100%, not an owner and NOT a verified
 * free float: anything picking "the owner" skips it (the bank page once
 * crowned Akbank's owner as "Diğer 55.8%" while Sabancı Holding sat at 40.8%).
 * The authoritative free float is the separate `free_float` item.
 */
export function isResidualHolder(name: string | null): boolean {
  return RESIDUAL_LABELS.has(foldGridLabel(name));
}

export interface DisclosedShareholders {
  /** Named holders, largest first; a missing ratio sorts last, ties keep KAP's order. */
  named: KapOwnershipRow[];
  /** The catch-all rows ("Diğer"), in grid order. */
  residual: KapOwnershipRow[];
  /** The grid's own total line, when filed. */
  total: KapOwnershipRow | null;
}

/** Split one bank's direct-shareholder grid into named holders, residual and total. */
export function disclosedShareholders(rows: KapOwnershipRow[]): DisclosedShareholders {
  const grid = rows.filter((r) => r.item === "shareholder");
  const named = grid
    .filter((r) => (r.holder ?? "").trim() !== "" && !isTotalRow(r.holder) && !isResidualHolder(r.holder))
    .sort((a, b) => {
      if (a.ratio_pct == null || b.ratio_pct == null) {
        return (a.ratio_pct == null ? 1 : 0) - (b.ratio_pct == null ? 1 : 0) || a.seq - b.seq;
      }
      return b.ratio_pct - a.ratio_pct || a.seq - b.seq;
    });
  return {
    named,
    residual: grid.filter((r) => isResidualHolder(r.holder)),
    total: grid.find((r) => isTotalRow(r.holder)) ?? null,
  };
}

/**
 * The largest named shareholder(s) by disclosed capital share. Every holder
 * tied at the top is returned, so no tie is broken silently. Only a positive
 * disclosed ratio can rank: a missing ratio is unknown, not zero. Null when no
 * named holder has one (totals-only grids, residual-only grids, no rows).
 */
export function largestDisclosedShareholder(
  rows: KapOwnershipRow[],
): { holders: KapOwnershipRow[]; ratioPct: number } | null {
  const ranked = disclosedShareholders(rows).named.filter(
    (r): r is KapOwnershipRow & { ratio_pct: number } => r.ratio_pct != null && r.ratio_pct > 0,
  );
  if (ranked.length === 0) return null;
  const top = ranked[0].ratio_pct;
  return { holders: ranked.filter((r) => r.ratio_pct === top), ratioPct: top };
}
