/**
 * Cross-bank heatmap — pure normalization + color helpers.
 *
 * NO D1 / server imports: usable from both the server page (to precompute
 * scores) and the "use client" grid components. Colour is emitted as CSS
 * referencing the theme tokens in globals.css (--heat-pos / --heat-neg /
 * --data / --card), so cells track light/dark automatically — never a
 * hard-coded hex.
 */

export type Direction = "higher_better" | "higher_worse" | "neutral";

/**
 * Per-column percentile rank over the non-null values, direction-adjusted so
 * 1 = best. Ties share their average rank; `higher_worse` columns are inverted
 * (1 - p) so high values score low. Null inputs stay null (excluded from the
 * distribution) and keep their slot, so the output aligns 1:1 with the input.
 *
 * Percentile rank (not min-max) is deliberate: it is robust to mega-bank
 * outliers (acute on total assets) and uses the full color range. The raw value
 * is always shown in-cell, so color encodes rank and text encodes level.
 */
export function normalizeColumn(
  values: (number | null)[],
  dir: Direction,
): (number | null)[] {
  const present: { i: number; v: number }[] = [];
  values.forEach((v, i) => {
    if (v != null && Number.isFinite(v)) present.push({ i, v });
  });
  const n = present.length;
  const out: (number | null)[] = values.map(() => null);
  if (n === 0) return out;
  if (n === 1) {
    out[present[0].i] = 0.5; // lone value sits mid-range (neutral color)
    return out;
  }

  // Ascending sort; assign each value its average 1-based rank across ties.
  const sorted = [...present].sort((a, b) => a.v - b.v);
  const rankByIndex = new Map<number, number>();
  let k = 0;
  while (k < sorted.length) {
    let j = k;
    while (j + 1 < sorted.length && sorted[j + 1].v === sorted[k].v) j++;
    const avgRank = (k + 1 + (j + 1)) / 2; // mean of the tied 1-based positions
    for (let t = k; t <= j; t++) rankByIndex.set(sorted[t].i, avgRank);
    k = j + 1;
  }

  for (const { i } of present) {
    const p = (rankByIndex.get(i)! - 1) / (n - 1); // 0 = worst value, 1 = best value (ascending)
    out[i] = dir === "higher_worse" ? 1 - p : p;
  }
  return out;
}

/** A heatmap cell's fill and the ink that sits on it. */
export interface Tile {
  bg: string;
  fg: string;
}

/**
 * Map a 0..1 score to one of FIVE tiles — each a fifth of the banks shown.
 *
 *  - directional (default): full red, light red, grey, light green, full
 *    green. The ends carry the token at full strength with `--card` as ink
 *    (white on light, near-black on dark), which clears 4.5:1 in both themes;
 *    the inner steps are 22% tints under ordinary ink.
 *  - neutral: an ultramarine (`--data`) ramp, low to high, always under ink —
 *    size and mix metrics have no good side, so no green or red.
 *
 * Five discrete steps replaced a continuous ramp capped at a 26% tint
 * (2026-12-19): most cells read as the same pale pink, so the colour sorted
 * nothing. Quintiles name what the colour means — "worst fifth" — and the value
 * is still printed in every cell. Null score → null (the cell is hatched).
 */
export function scoreToTile(score: number | null, neutral = false): Tile | null {
  if (score == null || !Number.isFinite(score)) return null;
  const q = Math.min(4, Math.max(0, Math.floor(score * 5)));
  const ink = "var(--foreground)";
  if (neutral) {
    const mix = [6, 12, 20, 30, 42][q];
    return { bg: `color-mix(in oklch, var(--data) ${mix}%, var(--card))`, fg: ink };
  }
  switch (q) {
    case 0:
      return { bg: "var(--heat-neg)", fg: "var(--card)" };
    case 1:
      return { bg: "color-mix(in oklch, var(--heat-neg) 22%, var(--card))", fg: ink };
    case 3:
      return { bg: "color-mix(in oklch, var(--heat-pos) 22%, var(--card))", fg: ink };
    case 4:
      return { bg: "var(--heat-pos)", fg: "var(--card)" };
    default:
      return { bg: "color-mix(in oklch, var(--foreground) 6%, var(--card))", fg: ink };
  }
}

/** The hatch a cell wears when the bank filed no value. */
export const NO_DATA_FILL =
  "repeating-linear-gradient(135deg, var(--card) 0 3px, var(--hair) 3px 4px)";

/** Median of the finite values (null when empty). */
export function median(xs: (number | null)[]): number | null {
  const s = xs.filter((v): v is number => v != null && Number.isFinite(v)).sort((a, b) => a - b);
  if (!s.length) return null;
  const i = s.length >> 1;
  return s.length % 2 ? s[i] : (s[i - 1] + s[i]) / 2;
}

/** Linear-interpolated quantile (q in 0..1) over the finite values. */
export function quantile(xs: (number | null)[], q: number): number | null {
  const s = xs.filter((v): v is number => v != null && Number.isFinite(v)).sort((a, b) => a - b);
  if (!s.length) return null;
  const p = (s.length - 1) * q;
  const lo = Math.floor(p);
  const hi = Math.ceil(p);
  return lo === hi ? s[lo] : s[lo] + (s[hi] - s[lo]) * (p - lo);
}

/**
 * Format a raw metric value for display. Mirrors the en-US number style used
 * across the dashboard (BarByBank.tsx). NOTE: bank_audit_*.amount_total is in
 * THOUSAND-TL (BankCard.tsx), so trillions = value / 1e9 and billions =
 * value / 1e6 (not /1e6 and /1e3 as the sector-aggregate tables use).
 */
export function formatMetricValue(
  value: number | null,
  unit: "pct" | "pts" | "trn" | "bn" | "raw" | "mult",
  decimals: number,
): string {
  if (value == null || !Number.isFinite(value)) return "—";
  const nf = new Intl.NumberFormat("en-US", {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  });
  switch (unit) {
    case "pct":
      return `${nf.format(value * 100)}%`;
    // Already in percentage POINTS (the audited §4 ratios are stored that way —
    // CAR 15.5 means 15.5%). Multiplying again printed "1,553.0%".
    case "pts":
      return `${nf.format(value)}%`;
    case "trn":
      return `₺${nf.format(value / 1e9)} trn`;
    case "bn":
      return `₺${nf.format(value / 1e6)} bn`;
    case "mult":
      return `${nf.format(value)}×`;
    default:
      return nf.format(value);
  }
}

/** Unit a heatmap column states once in its header, so cells carry bare numbers. */
export function metricUnitLabel(unit: "pct" | "pts" | "trn" | "bn" | "raw" | "mult"): string {
  switch (unit) {
    case "pct":
    case "pts":
      return "%";
    case "trn":
      return "₺ trn";
    case "bn":
      return "₺ bn";
    case "mult":
      return "×";
    default:
      return "";
  }
}

/**
 * The number alone, in the reader's locale (`tr` → 4,00), scaled like
 * formatMetricValue but without the unit — the column header carries it.
 * Negative values take a true minus sign.
 */
export function formatMetricBare(
  value: number | null,
  unit: "pct" | "pts" | "trn" | "bn" | "raw" | "mult",
  decimals: number,
  locale: string,
): string {
  if (value == null || !Number.isFinite(value)) return "—";
  const scaled =
    unit === "pct" ? value * 100 : unit === "trn" ? value / 1e9 : unit === "bn" ? value / 1e6 : value;
  return new Intl.NumberFormat(locale === "tr" ? "tr-TR" : "en-US", {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  })
    .format(scaled)
    .replace("-", "−");
}
