/**
 * The metric registry: one definition per published figure.
 *
 * A chart, a vital and a sentence that show the same figure must agree on its
 * unit, precision, cadence, calculation window and source. Before this file
 * each call site typed those itself, so the same ROE was "annualized" in one
 * caption, "ann." in another and unlabelled in a third. A surface that names a
 * `metric` takes all of it from here, and the caption it prints is built, not
 * typed (`metricCaption`).
 *
 * Add a metric when a second surface needs it, not before. The English strings
 * are catalogue keys: each has a Turkish entry in i18n/tr.json.
 */

import type { Cadence } from "./cadence";
import type { FormatKind } from "./chart-format";

export interface MetricDef {
  /** Short label for legends, tables and vitals. */
  label: string;
  format: FormatKind;
  decimals: number;
  cadence: Cadence;
  /** Calculation window when it is not the plain observation: "YTD annualized", "52-week", "trailing 12 months". */
  window?: string;
  /** Population, currency or definition — what a reader needs to compare it with another source. */
  basis: string;
  source: string;
  /** Direction that reads as an improvement; null when neither does. */
  better: "up" | "down" | null;
  /** The chapter that carries the figure's full history and every cut. */
  home: string;
}

const T15 = "BDDK monthly bulletin, Table 15";
const BDDK_IS = "BDDK monthly bulletin, income statement";
const BDDK_WEEKLY = "BDDK weekly bulletin";

export const METRICS = {
  npl_ratio: { label: "NPL ratio", format: "pct", decimals: 2, cadence: "monthly", basis: "non-performing / total cash loans, gross", source: T15, better: "down", home: "/asset-quality" },
  npl_coverage: { label: "NPL coverage", format: "pct", decimals: 1, cadence: "monthly", basis: "specific provisions / non-performing loans", source: T15, better: "up", home: "/asset-quality" },
  car: { label: "Capital adequacy", format: "pct", decimals: 1, cadence: "monthly", basis: "regulatory capital / risk-weighted assets", source: T15, better: "up", home: "/capital" },
  ldr: { label: "Loan / deposit", format: "pct", decimals: 1, cadence: "monthly", basis: "TL+FC, development & investment banks excluded", source: T15, better: null, home: "/funding" },
  roe: { label: "ROE", format: "pct", decimals: 1, cadence: "monthly", window: "trailing 12 months, from the published YTD ratio", basis: "net profit / average equity", source: T15, better: "up", home: "/profitability" },
  roa: { label: "ROA", format: "pct", decimals: 2, cadence: "monthly", window: "trailing 12 months, from the published YTD ratio", basis: "net profit / average assets", source: T15, better: "up", home: "/profitability" },
  nim: { label: "Net interest margin", format: "pct", decimals: 2, cadence: "monthly", window: "trailing 12 months, from the published YTD ratio", basis: "net interest income / average assets", source: T15, better: "up", home: "/profitability" },
  opex_assets: { label: "Operating costs / assets", format: "pct", decimals: 2, cadence: "monthly", window: "trailing 12 months, from the published YTD ratio", basis: "non-interest expense / average assets", source: T15, better: "down", home: "/profitability" },
  fees_revenue: { label: "Fees / revenue", format: "pct", decimals: 1, cadence: "monthly", window: "year to date", basis: "fees and commissions / total revenue", source: T15, better: "up", home: "/profitability" },
  cost_income: { label: "Cost / income", format: "pct", decimals: 1, cadence: "monthly", window: "trailing 12 months", basis: "non-interest expense / (net interest + non-interest income), sector", source: BDDK_IS, better: "down", home: "/profitability" },
  loan_growth_52w: { label: "Loan growth", format: "pct", decimals: 1, cadence: "weekly", window: "52-week change", basis: "nominal, TL+FC, FX moves included", source: BDDK_WEEKLY, better: null, home: "/credit" },
  deposit_growth_52w: { label: "Deposit growth", format: "pct", decimals: 1, cadence: "weekly", window: "52-week change", basis: "nominal, TL+FC, FX moves included", source: BDDK_WEEKLY, better: null, home: "/funding" },
  cpi_12m_avg: { label: "CPI, 12-month average", format: "pct", decimals: 1, cadence: "monthly", window: "12-month average of y/y", basis: "consumer prices, 2025 = 100", source: "TÜİK via TCMB EVDS", better: null, home: "/economy/inflation" },
} as const satisfies Record<string, MetricDef>;

export type MetricId = keyof typeof METRICS;

export function metric(id: MetricId): MetricDef {
  return METRICS[id];
}

/** Unit word for a caption: what the axis numbers are. */
const UNIT: Record<FormatKind, string | null> = {
  pct: "%",
  rate: "%",
  trn: "₺ trillion",
  bn: "₺ billion",
  fx: null,
  raw: null,
  pp: "pp",
};

type Translate = (text: string) => string;
const identity: Translate = (text) => text;

/**
 * The caption every surface prints under a registered figure:
 * "%, monthly, trailing 12 months, from the published YTD ratio · net profit / average
 * equity · BDDK monthly bulletin, Table 15". Parts are translated one by one
 * so the Turkish catalogue never has to hold a combined sentence.
 */
export function metricCaption(id: MetricId, tx: Translate = identity): string {
  const m: MetricDef = METRICS[id];
  const unit = UNIT[m.format];
  const head = [unit, tx(m.cadence), m.window ? tx(m.window) : null].filter(Boolean).join(", ");
  return [head, tx(m.basis), tx(m.source)].join(" · ");
}
