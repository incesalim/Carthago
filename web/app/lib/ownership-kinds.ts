/** Types and constants shared with client components; no data access. */
export type OwnerKind = "state" | "private" | "foreign";
/** "rest": holders a bank does not name, and index funds. Never free float. */
export type Kind = OwnerKind | "rest";
export const OWNER_KINDS: readonly OwnerKind[] = ["state", "private", "foreign"];

export interface Segment { owner: string | null; name: string; short: string; kind: Kind; country: string | null; countryName: string | null; pct: number }
export interface HolderLine { name: string; kind: Kind; pct: number | null; split: string | null }
export interface Company { name: string; pct: number | null }
export interface OwnedBank {
  ticker: string; name: string;
  /** Latest audited total assets, and the share of them among the banks shown. */
  assets: number | null; weight: number;
  /** Kind of the largest named owner. */
  kind: OwnerKind; lead: Segment | null;
  segments: Segment[]; holders: HolderLine[];
  asOf: string | null;
  companies: Record<string, Company[]>; nCompanies: number;
  joint: Company[];
}
