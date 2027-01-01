/**
 * How many points each main group added to consumer inflation.
 *
 * TÜİK's own figures (`TUIK.CONTRIB.CPI_{M,Y}_01..13`, monthly and annual),
 * not weight × change: the ingest keeps a month only when its 13 groups add up
 * to the published rate, so the parts here always make the whole.
 */
export const CPI_CONTRIBUTION_CODES = ["TUIK.CONTRIB.CPI_M_01", "TUIK.CONTRIB.CPI_Y_13"] as const;

/** Display label by COICOP 2018 main group. */
const GROUPS: Record<string, string> = {
  "01": "Food & non-alc. bev.",
  "02": "Alcohol & tobacco",
  "03": "Clothing & footwear",
  "04": "Housing & utilities",
  "05": "Furnishings",
  "06": "Health",
  "07": "Transport",
  "08": "Communication",
  "09": "Recreation & culture",
  "10": "Education",
  "11": "Restaurants & hotels",
  "12": "Insurance & finance",
  "13": "Personal care & misc",
};

export interface GroupPart {
  label: string;
  value: number;
  /** The month before, null when it is not held. */
  prev: number | null;
}

export interface CpiContributions {
  period: string; // YYYY-MM
  annual: GroupPart[];
  monthly: GroupPart[];
  /** The groups' sum: the annual rate itself, in percent. */
  annualTotal: number;
  monthlyTotal: number;
}

/** The latest month held complete for both spans, largest part first; null when there is none. */
export function latestContributions(rows: { code: string; period_date: string; value: number }[]): CpiContributions | null {
  const held = new Map(rows.map((r) => [`${r.code}|${r.period_date}`, r.value]));
  const at = (span: "M" | "Y", group: string, date: string) => held.get(`TUIK.CONTRIB.CPI_${span}_${group}|${date}`) ?? null;
  const groups = Object.keys(GROUPS).sort();
  const complete = (date: string) => groups.every((g) => at("M", g, date) != null && at("Y", g, date) != null);
  const date = [...new Set(rows.map((r) => r.period_date))].sort().filter(complete).at(-1);
  if (!date) return null;
  const y = Number(date.slice(0, 4)), m = Number(date.slice(5, 7));
  const before = m === 1 ? `${y - 1}-12-01` : `${y}-${String(m - 1).padStart(2, "0")}-01`;
  const parts = (span: "M" | "Y"): GroupPart[] => groups
    .map((g) => ({ label: GROUPS[g], value: at(span, g, date) as number, prev: at(span, g, before) }))
    .sort((a, b) => b.value - a.value);
  const annual = parts("Y"), monthly = parts("M");
  const sum = (p: GroupPart[]) => p.reduce((s, r) => s + r.value, 0);
  return { period: date.slice(0, 7), annual, monthly, annualTotal: sum(annual), monthlyTotal: sum(monthly) };
}
