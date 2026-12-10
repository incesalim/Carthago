"use client";

/**
 * Theme-aware colours for Recharts.
 *
 * Recharts paints SVG via presentation attributes (`stroke`, `fill`) which
 * can't read CSS variables, so chart chrome is resolved here in JS against the
 * active next-themes theme. Series colours mirror the `--chart-*` token order
 * defined in globals.css.
 *
 * LOCKSTEP RULE: `tooltipBg`/`tooltipBorder` mirror `--card`/`--border` in
 * globals.css — any change to those tokens MUST be applied here in the same
 * commit, or tooltips/end-dot rings drift off the card surface.
 */
import { useTheme } from "next-themes";
import { chartSeriesIndex, chartSeriesTone } from "./chart-series";

export interface ChartTheme {
  /** Active theme — use this instead of sniffing palette[0] for a light check. */
  mode: "light" | "dark";
  /** Categorical series palette (matches --chart-1..6). */
  palette: string[];
  grid: string;
  axis: string;
  /** Band highlight behind the hovered category (bar charts). */
  cursor: string;
  /** Hover crosshair — the vertical hairline dropped at the hovered date. */
  crosshair: string;
  reference: string;
  tooltipBg: string;
  tooltipBorder: string;
  tooltipText: string;
  /** Hero line in hero+context mode (the series the eye should track). */
  hero: string;
  /** Context lines at rest — thin grey; clears the grid, sits behind the hero. */
  context: string;
  /** A context line when its end-label is hovered/pinned — darkened ink, NOT
   *  the hero ultramarine, so an isolated context line can't impersonate the hero. */
  contextActive: string;
  /** Muted text ink for direct end-labels (between axis tone and full ink). */
  inkMuted: string;
  /** Direction marks. Green/red state DATA DIRECTION only (DESIGN.md rule 3) —
   *  never decoration. LOCKSTEP with --negative / --positive / --warning. */
  negative: string;
  positive: string;
  warning: string;
}

// "Front Page" chart chrome — ultramarine hero + grey context (mirror
// --chart-1..6), whisper hairline grid, faint axis ticks, white-page tooltip.
// Exported so the PNG export (chart-export.tsx) can remap a dark capture back to
// these light values — Recharts bakes theme colours into SVG attributes at render
// time, so the exporter can't re-theme React; it substitutes DARK → LIGHT instead.
export const LIGHT: ChartTheme = {
  mode: "light",
  palette: ["#2236D4", "#3A81D7", "#37A585", "#BD8040", "#8E4771", "#556E1C"],
  grid: "#ECEEF2",       // = --hair
  axis: "#61687A",       // = --faint: these are tick LABELS, i.e. text
  cursor: "rgba(34,54,212,0.06)",
  crosshair: "#C5CAD3",
  reference: "#9AA1AD",
  tooltipBg: "#FFFFFF",
  tooltipBorder: "#DCDFE5",
  tooltipText: "#10131A",
  hero: "#2236D4",
  context: "#A9B0BC",
  contextActive: "#3F4654",
  inkMuted: "#4E5562",   // = --muted-foreground
  negative: "#A93F3E",
  positive: "#16714D",
  warning: "#825D0E",
};

// Dark: the categorical marks are re-stepped for the dark page, and the hero is
// the lifted, text-safe ultramarine (= --data), so a lone hero line reads as
// clearly as a KPI figure. In categorical mode the sector mark is palette[0].
export const DARK: ChartTheme = {
  mode: "dark",
  palette: ["#5063D9", "#7099DC", "#42AE8E", "#C68956", "#9A587F", "#637C2D"],
  grid: "#1E2331",       // = --hair (dark)
  axis: "#878FA0",       // = --faint (dark)
  cursor: "rgba(141,155,255,0.10)",
  crosshair: "#39404F",
  reference: "#646C7C",
  tooltipBg: "#12151F",
  tooltipBorder: "#2A3040",
  tooltipText: "#E8EAF0",
  hero: "#8D9BFF",
  context: "#4B5263",
  contextActive: "#C9CFDB",
  inkMuted: "#A9B0BE",
  negative: "#E0716B",
  positive: "#4FB98A",
  warning: "#D9A83F",
};

/** Resolve the chart palette for the active theme (defaults to light pre-mount). */
export function useChartTheme(): ChartTheme {
  const { resolvedTheme } = useTheme();
  return resolvedTheme === "dark" ? DARK : LIGHT;
}

/** Resolve stable semantic identities; labels disambiguate bulletin codes. */
export function seriesColor(
  t: ChartTheme,
  key: string,
  fallbackIndex: number,
  label?: string,
): string {
  const tone = chartSeriesTone(key, label);
  if (tone) return t[tone];
  const idx = chartSeriesIndex(key, fallbackIndex, label);
  return t.palette[idx % t.palette.length];
}

/**
 * The hover crosshair: a vertical hairline at the hovered date, on every chart
 * with a time axis. Recharts draws one by default but hard-codes `stroke:#ccc`,
 * which is invisible against the dark sheet and too heavy against the light one
 * — pass this to `<Tooltip cursor>` so the line is a hairline in both.
 * Bar charts keep the band highlight (`t.cursor`) instead: a line down the
 * middle of a bar reads as a gridline, a band reads as "this column".
 */
export function crosshairCursor(t: ChartTheme) {
  return { stroke: t.crosshair, strokeWidth: 1 } as const;
}

/**
 * The left gutter, written down once.
 *
 * Recharts gives a <YAxis> a DEFAULT width of 60px, and that width sits ON TOP
 * OF `margin.left` — so a `left: 60` margin pushed the plot 120px in from the
 * sheet's text column, parking every line chart well to the right of its own
 * heading. Instead: let the axis size itself to its ticks (`width="auto"`,
 * Recharts ≥3.1 — a "₺1,234 bn" tick gets the room it needs, a "0%" tick
 * doesn't take it), and keep only a thin margin so the leftmost x-tick label,
 * which is centred on its tick, can't clip at the SVG boundary.
 *
 * Every chart with a value (non-category) y-axis uses this pair. A category
 * y-axis — BarByBank's bank names — is content, not scale furniture, and keeps
 * its own explicit width.
 */
export const Y_AXIS_WIDTH = "auto" as const;
export const PLOT_MARGIN_LEFT = 8;

/** Shared Recharts tooltip styling for a given theme. */
export function tooltipStyles(t: ChartTheme) {
  return {
    contentStyle: {
      background: t.tooltipBg,
      border: `1px solid ${t.tooltipBorder}`,
      borderRadius: 8,
      boxShadow: "0 4px 16px rgba(0,0,0,0.10)",
      fontSize: 11,
      padding: "6px 10px",
      color: t.tooltipText,
    } as const,
    labelStyle: { color: t.tooltipText, fontWeight: 600, marginBottom: 2 } as const,
    itemStyle: { color: t.tooltipText, padding: 0 } as const,
  };
}
