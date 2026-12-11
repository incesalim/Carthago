/**
 * Banking by province — BDDK FinTürk (`bddk_province_stats`).
 *
 * One row per quarter × province × bank group. Money columns are thousand TL
 * as published; per-capita columns are TL per person. NULL means BDDK printed
 * no value and stays null through every measure here.
 *
 * Location is the BOOKING branch: a corporate loan booked at a head-office
 * branch counts in İstanbul or Ankara wherever the borrower operates. The page
 * says so next to every map.
 */
import { cachedAll } from "./db";

export const REGION_GROUPS = ["sector", "state", "private", "foreign", "participation"] as const;
export type RegionGroup = (typeof REGION_GROUPS)[number];

export const REGION_GROUP_LABELS: Record<RegionGroup, string> = {
  sector: "All banks",
  state: "State banks",
  private: "Private domestic",
  foreign: "Foreign-owned",
  participation: "Participation",
};

export interface ProvinceRow {
  period: string;
  province_code: string;
  province_name: string;
  loans_total: number | null;
  loans_npl: number | null;
  deposits_total: number | null;
  deposits_savings_fc: number | null;
  deposits_other_fc: number | null;
  gold_deposits_total: number | null;
  branches: number | null;
  population_per_branch: number | null;
  loans_per_capita: number | null;
  deposits_per_capita: number | null;
}

export const REGION_MEASURES = [
  "loan_deposit",
  "loans_pc",
  "deposits_pc",
  "npl_ratio",
  "loan_growth",
  "fx_share",
  "gold_share",
  "people_per_branch",
] as const;
export type RegionMeasure = (typeof REGION_MEASURES)[number];

export interface MeasureSpec {
  label: string;
  /** What the number is, in the reader's words. */
  definition: string;
  unit: "%" | "₺" | "people";
  decimals: number;
  /** A reference value worth marking on the legend (100% loan-to-deposit). */
  reference?: { value: number; label: string };
}

export const MEASURE_SPECS: Record<RegionMeasure, MeasureSpec> = {
  loan_deposit: {
    label: "Loans to deposits",
    definition: "Cash loans booked in the province ÷ deposits collected there. Above 100%, banks lend more there than they collect.",
    unit: "%",
    decimals: 0,
    reference: { value: 100, label: "100%: lends what it collects" },
  },
  loans_pc: {
    label: "Loans per person",
    definition: "Cash loans booked in the province ÷ its population, ₺ per person.",
    unit: "₺",
    decimals: 0,
  },
  deposits_pc: {
    label: "Deposits per person",
    definition: "Deposits collected in the province ÷ its population, ₺ per person.",
    unit: "₺",
    decimals: 0,
  },
  npl_ratio: {
    label: "NPL ratio",
    definition: "Non-performing loans ÷ cash loans booked in the province.",
    unit: "%",
    decimals: 1,
  },
  loan_growth: {
    label: "Loan growth, 12 months",
    definition: "Change in cash loans booked in the province over four quarters, nominal.",
    unit: "%",
    decimals: 0,
  },
  fx_share: {
    label: "FX share of deposits",
    definition: "Foreign-currency deposits (savings and other) ÷ all deposits in the province.",
    unit: "%",
    decimals: 0,
  },
  gold_share: {
    label: "Gold deposits",
    definition: "Gold deposit accounts ÷ all deposits in the province.",
    unit: "%",
    decimals: 1,
  },
  people_per_branch: {
    label: "People per branch",
    definition: "Province population ÷ bank branches there. Higher means thinner coverage.",
    unit: "people",
    decimals: 0,
  },
};

const ratio = (num: number | null, den: number | null, scale = 100): number | null =>
  num == null || den == null || den === 0 ? null : (num / den) * scale;

/** One measure for one province row; `prior` is the same province four quarters earlier. */
export function measureValue(m: RegionMeasure, row: ProvinceRow, prior?: ProvinceRow | null): number | null {
  switch (m) {
    case "loan_deposit":
      return ratio(row.loans_total, row.deposits_total);
    case "loans_pc": {
      // BDDK's own per-person loan figure divides performing loans only; use
      // all cash loans, as the national figure and the definition do.
      const pop = impliedPopulation(row);
      return row.loans_total == null || !pop ? null : (row.loans_total * 1000) / pop;
    }
    case "deposits_pc":
      return row.deposits_per_capita;
    case "npl_ratio":
      return ratio(row.loans_npl, row.loans_total);
    case "loan_growth": {
      const g = ratio(row.loans_total, prior?.loans_total ?? null, 1);
      return g == null ? null : (g - 1) * 100;
    }
    case "fx_share":
      return row.deposits_savings_fc == null && row.deposits_other_fc == null
        ? null
        : ratio((row.deposits_savings_fc ?? 0) + (row.deposits_other_fc ?? 0), row.deposits_total);
    case "gold_share":
      return ratio(row.gold_deposits_total, row.deposits_total);
    case "people_per_branch":
      return row.population_per_branch;
  }
}

/** Population behind BDDK's own per-person figures (deposits in thousand TL ÷
 *  deposits per person in TL). Per-person loans divide performing loans, not
 *  the total, so deposits are the clean way back to the population. */
export function impliedPopulation(row: ProvinceRow): number | null {
  return row.deposits_total == null || !row.deposits_per_capita ? null : (row.deposits_total * 1000) / row.deposits_per_capita;
}

export interface ProvinceValue {
  code: string;
  name: string;
  value: number | null;
}

/** Every domestic province's value for a measure ('abroad' is not on the map). */
export function provinceValues(m: RegionMeasure, rows: ProvinceRow[], prior: ProvinceRow[]): ProvinceValue[] {
  const before = new Map(prior.map((r) => [r.province_code, r]));
  return rows
    .filter((r) => r.province_code !== "abroad")
    .map((r) => ({ code: r.province_code, name: r.province_name, value: measureValue(m, r, before.get(r.province_code)) }));
}

/** The same measure for the whole country, from summed provinces (abroad included where it adds up). */
export function nationalValue(m: RegionMeasure, rows: ProvinceRow[], prior: ProvinceRow[]): number | null {
  const sum = (rs: ProvinceRow[], k: keyof ProvinceRow) => {
    const vals = rs.map((r) => r[k]).filter((v): v is number => typeof v === "number");
    return vals.length ? vals.reduce((a, b) => a + b, 0) : null;
  };
  const domestic = rows.filter((r) => r.province_code !== "abroad");
  const pop = domestic.map(impliedPopulation).filter((v): v is number => v != null).reduce((a, b) => a + b, 0) || null;
  switch (m) {
    case "loan_deposit":
      return ratio(sum(rows, "loans_total"), sum(rows, "deposits_total"));
    case "npl_ratio":
      return ratio(sum(rows, "loans_npl"), sum(rows, "loans_total"));
    case "loan_growth": {
      const g = ratio(sum(rows, "loans_total"), sum(prior, "loans_total"), 1);
      return g == null ? null : (g - 1) * 100;
    }
    case "fx_share": {
      const fc = sum(rows, "deposits_savings_fc");
      const fo = sum(rows, "deposits_other_fc");
      return fc == null && fo == null ? null : ratio((fc ?? 0) + (fo ?? 0), sum(rows, "deposits_total"));
    }
    case "gold_share":
      return ratio(sum(rows, "gold_deposits_total"), sum(rows, "deposits_total"));
    case "loans_pc":
      return pop == null ? null : ((sum(domestic, "loans_total") ?? 0) * 1000) / pop;
    case "deposits_pc":
      return pop == null ? null : ((sum(domestic, "deposits_total") ?? 0) * 1000) / pop;
    case "people_per_branch": {
      const b = sum(domestic, "branches");
      return pop == null || !b ? null : pop / b;
    }
  }
}

/**
 * BDDK's per-person figures divide by a population it supplies. Population
 * never falls, so when the latest quarter's base is more than 10% below an
 * earlier quarter's it is on another definition (2025 used ~67.7m against
 * ~85m either side). Returns both bases then, else null.
 */
export function populationBreak(
  series: { population: number | null }[],
): { population: number; earlier: number } | null {
  const last = series.at(-1)?.population;
  const earlier = Math.max(0, ...series.slice(0, -1).map((r) => r.population ?? 0));
  return last != null && earlier > 0 && last < earlier * 0.9 ? { population: last, earlier } : null;
}

/** Quantile class breaks (n−1 inner edges) over the non-null values. */
export function quantileBreaks(values: (number | null)[], classes = 5): number[] {
  const v = values.filter((x): x is number => x != null && Number.isFinite(x)).sort((a, b) => a - b);
  if (v.length < classes) return [];
  const edges: number[] = [];
  for (let i = 1; i < classes; i++) {
    const pos = (v.length - 1) * (i / classes);
    const lo = Math.floor(pos);
    const hi = Math.ceil(pos);
    edges.push(v[lo] + (v[hi] - v[lo]) * (pos - lo));
  }
  return edges;
}

export function classOf(value: number | null, breaks: number[]): number | null {
  if (value == null || !Number.isFinite(value)) return null;
  let k = 0;
  while (k < breaks.length && value > breaks[k]) k++;
  return k;
}

/** Share of the national total held by named provinces, per quarter. */
export interface ShareRow {
  period: string;
  bank_type_code: string;
  value: number | null;
}

export function concentrationSeries(
  totals: { period: string; ist: number | null; ank: number | null; izm: number | null; all: number | null }[],
): ShareRow[] {
  const out: ShareRow[] = [];
  for (const t of totals) {
    if (!t.all) continue;
    const share = (v: number | null) => (v == null ? null : (v / t.all!) * 100);
    const rest = t.ist == null || t.ank == null || t.izm == null ? null : t.all - t.ist - t.ank - t.izm;
    out.push(
      { period: t.period, bank_type_code: "IST", value: share(t.ist) },
      { period: t.period, bank_type_code: "ANK", value: share(t.ank) },
      { period: t.period, bank_type_code: "IZM", value: share(t.izm) },
      { period: t.period, bank_type_code: "REST", value: share(rest) },
    );
  }
  return out;
}

export const CONCENTRATION_LABELS: Record<string, string> = {
  IST: "İstanbul",
  ANK: "Ankara",
  IZM: "İzmir",
  REST: "Other 78 provinces and abroad",
};

// --------------------------------------------------------------------------- queries

const PROVINCE_COLS = `period, province_code, province_name, loans_total, loans_npl, deposits_total,
  deposits_savings_fc, deposits_other_fc, gold_deposits_total, branches, population_per_branch,
  loans_per_capita, deposits_per_capita`;

/** Quarters held, oldest first (the "Data as of" cut applies). */
export async function regionPeriods(): Promise<string[]> {
  const rows = await cachedAll<{ period: string }>(
    `SELECT DISTINCT period FROM bddk_province_stats ORDER BY period`,
  );
  return rows.map((r) => r.period);
}

export type GroupRows = Record<RegionGroup, ProvinceRow[]>;

/** Every map group's rows for the given quarters, split by group. */
export async function provinceRowsAt(periods: string[]): Promise<{ period: string; group: RegionGroup; rows: ProvinceRow[] }[]> {
  if (periods.length === 0) return [];
  const rows = await cachedAll<ProvinceRow & { bank_group: RegionGroup }>(
    `SELECT bank_group, ${PROVINCE_COLS} FROM bddk_province_stats
     WHERE period IN (${periods.map(() => "?").join(", ")})
       AND bank_group IN (${REGION_GROUPS.map(() => "?").join(", ")})
     ORDER BY period, province_code`,
    [...periods, ...REGION_GROUPS],
  );
  const out: { period: string; group: RegionGroup; rows: ProvinceRow[] }[] = [];
  for (const period of periods)
    for (const group of REGION_GROUPS)
      out.push({ period, group, rows: rows.filter((r) => r.period === period && r.bank_group === group) });
  return out;
}

/** Sector-wide series per quarter: provinces lending more than they collect,
 *  domestic branches, and the population behind BDDK's per-person figures. */
export async function regionSectorSeries(): Promise<
  { period: string; over_100: number; provinces: number; population: number | null; branches: number | null }[]
> {
  return cachedAll(
    `SELECT period,
        SUM(CASE WHEN deposits_total > 0 AND loans_total > deposits_total THEN 1 ELSE 0 END) AS over_100,
        SUM(CASE WHEN deposits_total > 0 AND loans_total IS NOT NULL THEN 1 ELSE 0 END) AS provinces,
        SUM(CASE WHEN deposits_per_capita > 0 THEN deposits_total * 1000.0 / deposits_per_capita END) AS population,
        SUM(branches) AS branches
     FROM bddk_province_stats
     WHERE bank_group = 'sector' AND province_code <> 'abroad'
     GROUP BY period ORDER BY period`,
  );
}

/** Per quarter, a group's totals for İstanbul, Ankara, İzmir and all provinces (incl. abroad). */
export async function concentrationTotals(
  group: RegionGroup,
  column: "loans_total" | "deposits_total",
): Promise<{ period: string; ist: number | null; ank: number | null; izm: number | null; all: number | null }[]> {
  return cachedAll(
    `SELECT period,
        SUM(CASE WHEN province_code = '34' THEN ${column} END) AS ist,
        SUM(CASE WHEN province_code = '06' THEN ${column} END) AS ank,
        SUM(CASE WHEN province_code = '35' THEN ${column} END) AS izm,
        SUM(${column}) AS "all"
     FROM bddk_province_stats WHERE bank_group = ? GROUP BY period ORDER BY period`,
    [group],
  );
}

/** '2026-09' → 'Q3 2026'. */
export function quarterName(period: string | null | undefined): string {
  const m = period ? /^(\d{4})-(\d{2})$/.exec(period) : null;
  return m ? `Q${Math.ceil(Number(m[2]) / 3)} ${m[1]}` : "—";
}

/** The period four quarters before. */
export function yearEarlier(period: string): string {
  return `${Number(period.slice(0, 4)) - 1}${period.slice(4)}`;
}
