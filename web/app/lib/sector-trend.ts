/** Presentation-only transforms for sector charts. Source rows stay untouched. */
import { chartSeriesIndex } from "./chart-series";
export interface SectorTrendPoint {
  period: string;
  bank_type_code: string;
  value: number | null;
}

export interface SectorTrendReference {
  value: number;
  label: string;
}

export type SectorTrendRow = { period: string; [key: string]: string | number | null };

const GROUP_ORDER = ["Sector", "State", "Public", "Domestic", "Private", "Foreign", "Participation", "Dev & Inv"];

export function sectorSeriesCodes(data: SectorTrendPoint[], labels: Record<string, string>) {
  const codes = [...new Set([...Object.keys(labels), ...data.map((row) => row.bank_type_code)])];
  const rank = (code: string) => {
    // "State ROE" is still the State line: without the suffix strip it fell
    // back to code order and Private (10005) led State (10006).
    const index = GROUP_ORDER.indexOf((labels[code] ?? "").replace(/ ROE$/, ""));
    return index < 0 ? Number.MAX_SAFE_INTEGER : index;
  };
  return codes.sort((a, b) => rank(a) - rank(b));
}

/** Missing points are explicit nulls, so a line never bridges a missing cell. */
export function pivotSectorTrend(data: SectorTrendPoint[], codes: string[]): SectorTrendRow[] {
  const periods = new Map<string, SectorTrendRow>();
  for (const row of data) {
    let period = periods.get(row.period);
    if (!period) {
      period = { period: row.period };
      for (const code of codes) period[code] = null;
      periods.set(row.period, period);
    }
    period[row.bank_type_code] = typeof row.value === "number" && Number.isFinite(row.value) ? row.value : null;
  }
  return [...periods.values()].sort((a, b) => a.period.localeCompare(b.period));
}

export function sectorLatestValues(data: SectorTrendPoint[], codes: string[], deltaPeriods?: number, deltaBasis: "periods" | "published" = "periods") {
  return codes.map((code) => {
    const rows = data.filter((row) => row.bank_type_code === code)
      .toSorted((a, b) => a.period.localeCompare(b.period));
    const index = rows.findLastIndex((row) => typeof row.value === "number" && Number.isFinite(row.value));
    const current = rows[index];
    const comparisonRows = deltaBasis === "published" ? rows.filter((row) => typeof row.value === "number" && Number.isFinite(row.value)) : rows;
    const comparisonIndex = deltaBasis === "published" ? comparisonRows.length - 1 : index;
    const prior = deltaPeriods != null && deltaPeriods > 0 ? comparisonRows[comparisonIndex - deltaPeriods] : undefined;
    return {
      code,
      value: current?.value ?? null,
      period: current?.period ?? null,
      delta: current?.value != null && prior?.value != null && Number.isFinite(prior.value)
        ? current.value - prior.value : null,
    };
  });
}

export type SectorCadence = "day" | "week" | "month" | "quarter" | "year";

/** The series' publication rhythm, from the median gap between its periods. */
export function sectorCadence(periods: string[]): SectorCadence {
  const times = [...new Set(periods)].sort().map((p) => Date.parse(p.length === 7 ? `${p}-01` : p)).filter(Number.isFinite);
  if (times.length < 2) return "month";
  const gaps = times.slice(1).map((t, i) => (t - times[i]) / 86_400_000).sort((a, b) => a - b);
  const median = gaps[Math.floor(gaps.length / 2)];
  if (median <= 2) return "day";
  if (median <= 10) return "week";
  if (median <= 45) return "month";
  if (median <= 120) return "quarter";
  return "year";
}

/**
 * Each series' value at a chosen period (the hovered one), or at its latest
 * published period when `period` is null — with the change on the previous
 * published observation and over `deltaPeriods`. A series with no value at the
 * chosen period reads null there: the readout never borrows a neighbour.
 */
export type SectorReading = { code: string; value: number | null; period: string | null; delta: number | null; change: number | null };

/**
 * A reader for one series: the value at a period (`null` = its latest
 * published value), the change from the previous published value, and the
 * change over `deltaPeriods`. Sorting and indexing happen once, so the readout
 * can ask about every period (to size itself for the longest text) cheaply.
 */
export function sectorReader(
  data: SectorTrendPoint[],
  code: string,
  deltaPeriods?: number,
  deltaBasis: "periods" | "published" = "periods",
): (period: string | null) => SectorReading {
  const finite = (row: SectorTrendPoint | undefined) => row != null && typeof row.value === "number" && Number.isFinite(row.value);
  const rows = data.filter((row) => row.bank_type_code === code)
    .toSorted((a, b) => a.period.localeCompare(b.period));
  const published = rows.filter(finite);
  const rowIndex = new Map<string, number>();
  rows.forEach((row, i) => { if (!rowIndex.has(row.period)) rowIndex.set(row.period, i); });
  const pubIndex = new Map<string, number>();
  published.forEach((row, i) => { if (!pubIndex.has(row.period)) pubIndex.set(row.period, i); });
  const lastFinite = rows.findLastIndex(finite);
  return (period) => {
    const index = period == null ? lastFinite : (rowIndex.get(period) ?? -1);
    const current = index >= 0 && finite(rows[index]) ? rows[index] : undefined;
    if (!current) return { code, value: null, period: period ?? null, delta: null, change: null };
    const at = pubIndex.get(current.period) ?? -1;
    const previous = at > 0 ? published[at - 1] : undefined;
    const prior = deltaPeriods != null && deltaPeriods > 0
      ? (deltaBasis === "published" ? published[at - deltaPeriods] : rows[index - deltaPeriods])
      : undefined;
    const value = current.value as number;
    return {
      code,
      value,
      period: current.period,
      delta: prior != null && finite(prior) ? value - (prior.value as number) : null,
      change: previous ? value - (previous.value as number) : null,
    };
  };
}

export function sectorValuesAt(
  data: SectorTrendPoint[],
  codes: string[],
  period: string | null,
  deltaPeriods?: number,
  deltaBasis: "periods" | "published" = "periods",
): SectorReading[] {
  return codes.map((code) => sectorReader(data, code, deltaPeriods, deltaBasis)(period));
}

/**
 * Regular time ticks: the first period of each year (labelled "2024"), or of
 * each quarter/month on short ranges, so every chart steps the same way
 * instead of Recharts' evenly spaced but irregular dates.
 */
export function sectorTimeTicks(periods: string[]): { ticks: string[]; unit: "year" | "quarter" | "month" } {
  const sorted = [...new Set(periods)].sort();
  if (sorted.length < 2) return { ticks: sorted, unit: "month" };
  const ym = (p: string) => Number(p.slice(0, 4)) * 12 + Number(p.slice(5, 7)) - 1;
  const span = ym(sorted[sorted.length - 1]) - ym(sorted[0]);
  const unit = span >= 24 ? "year" : span >= 6 ? "quarter" : "month";
  const key = (p: string) => unit === "year" ? p.slice(0, 4) : unit === "quarter" ? `${p.slice(0, 4)}-${Math.floor((Number(p.slice(5, 7)) - 1) / 3)}` : p.slice(0, 7);
  const firsts: string[] = [];
  let last = "";
  for (const p of sorted) {
    const k = key(p);
    if (k !== last) { firsts.push(p); last = k; }
  }
  // The first period only counts if it opens its bucket (Jan, a quarter's first month, …).
  const opens = (p: string) => unit === "month" || (unit === "year" ? p.slice(5, 7) === "01" : (Number(p.slice(5, 7)) - 1) % 3 === 0);
  let ticks = firsts.filter((p, i) => i > 0 || opens(p));
  if (unit === "year" && ticks.length > 7) {
    const step = Math.ceil(ticks.length / 6);
    ticks = ticks.filter((p) => Number(p.slice(0, 4)) % step === 0);
  }
  // Five quarter labels are what a phone-width plot holds; past that, half-years.
  if (unit === "quarter" && ticks.length > 5) ticks = ticks.filter((p) => (Number(p.slice(5, 7)) - 1) % 6 < 3);
  return { ticks, unit };
}

function niceStep(value: number): number {
  const magnitude = 10 ** Math.floor(Math.log10(value));
  const fraction = value / magnitude;
  const factor = [1, 2, 2.5, 5, 10].find((item) => item >= fraction) ?? 10;
  return factor * magnitude;
}

/** Line-chart scale: bounded by observed values and every stated reference. */
export function sectorTrendScale(
  values: Array<number | null>,
  references: SectorTrendReference[] = [],
  zeroLine = false,
): { domain: [number, number]; ticks: number[]; step: number } {
  const finite = values.filter((value): value is number => typeof value === "number" && Number.isFinite(value));
  for (const reference of references) if (Number.isFinite(reference.value)) finite.push(reference.value);
  if (zeroLine) finite.push(0);
  if (finite.length === 0) return { domain: [0, 1], ticks: [0, 0.25, 0.5, 0.75, 1], step: 0.25 };

  let low = Infinity;
  let high = -Infinity;
  for (const value of finite) { low = Math.min(low, value); high = Math.max(high, value); }
  const span = high - low || Math.max(Math.abs(high) * 0.2, 1);
  const padding = span * 0.07;
  let paddedLow = low - padding;
  let paddedHigh = high + padding;
  // Zero remains the edge when the data and requested baseline share a sign.
  if (zeroLine && low === 0) paddedLow = 0;
  if (zeroLine && high === 0) paddedHigh = 0;
  // Padding never carries an all-positive (or all-negative) series across
  // zero: an axis tick at "-0%" describes nothing.
  if (low >= 0 && high > 0 && paddedLow < 0) paddedLow = 0;
  if (high <= 0 && low < 0 && paddedHigh > 0) paddedHigh = 0;
  const step = niceStep((paddedHigh - paddedLow) / 4);
  const start = Math.floor(paddedLow / step);
  const end = Math.ceil(paddedHigh / step);
  const round = (value: number) => Number(value.toPrecision(12));
  const ticks = Array.from({ length: end - start + 1 }, (_, i) => round((start + i) * step));
  return { domain: [ticks[0], ticks[ticks.length - 1]], ticks, step };
}

/** Plot marks for weekly/monthly ownership groups share semantic colours. */
export function sectorPaletteIndex(label: string, fallback: number): number {
  return chartSeriesIndex(label, fallback);
}
