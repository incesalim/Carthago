/** Visitor-facing subjects shared by sector analysis and the signal research index. */
export const SECTOR_PAGES = {
  overview: { href: "/", title: "Sector overview", description: "The Turkish banking sector: balance sheet, funding, profitability and risk." },
  credit: { href: "/credit", title: "Credit", description: "Loan growth, currency effects and lending by product and bank group." },
  funding: { href: "/funding", title: "Funding and liquidity", description: "Deposit growth, dollarisation, loan-to-deposit, liquidity buffers, CBRT funding and the repricing gap." },
  deposits: { href: "/deposits", title: "Deposit detail", description: "Deposit growth, currency composition, maturities and loan funding.", parent: "funding" },
  liquidity: { href: "/liquidity", title: "Liquidity detail", description: "Lira funding, foreign-currency liquidity, reserves and regulatory ratios.", parent: "funding" },
  "asset-quality": { href: "/asset-quality", title: "Asset Quality", description: "Non-performing loans, credit stages, provisions and portfolio risk." },
  capital: { href: "/capital", title: "Capital", description: "Capital adequacy, capital composition, leverage and risk-weighted assets." },
  profitability: { href: "/profitability", title: "Profitability", description: "Profit formation, interest margins, operating costs and returns." },
  "market-risk": { href: "/market-risk", title: "Market risk detail", description: "Foreign-exchange positions, repricing gaps and interest-rate scenarios.", parent: "funding" },
} as const;

export type SectorKey = keyof typeof SECTOR_PAGES;

/**
 * The chapter a detail page belongs to: /deposits, /liquidity and /market-risk
 * are the reference layer of Funding and liquidity (redesign phase 5).
 */
export function sectorParent(key: SectorKey): SectorKey | null {
  const page = SECTOR_PAGES[key];
  return "parent" in page ? page.parent : null;
}

/** The chapters a reader browses: every sector page that is not a detail page. */
export const CHAPTERS = (Object.keys(SECTOR_PAGES) as SectorKey[]).filter(
  (key) => key !== "overview" && sectorParent(key) == null,
);

export const RELATED_SECTORS: Record<SectorKey, SectorKey[]> = {
  overview: ["credit", "funding", "asset-quality"],
  credit: ["funding", "asset-quality"],
  funding: ["credit", "profitability"],
  deposits: ["funding", "liquidity"],
  liquidity: ["funding", "deposits"],
  "asset-quality": ["credit", "capital"],
  capital: ["asset-quality", "profitability"],
  profitability: ["funding", "capital"],
  "market-risk": ["funding", "profitability"],
};
