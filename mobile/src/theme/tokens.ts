/**
 * "Front Page" — the palette, ported from web/app/globals.css (2026-11-30).
 * The website moved to Familjen Grotesk at the same time; this app keeps its
 * own type families (below) until it is redesigned in its own right.
 *
 * These hexes are COPIES, and copies drift. The rule that keeps them honest is
 * the same one web/DESIGN.md sets for chart-theme.ts: the token names here match
 * the CSS custom properties one-for-one, so a change on either side is a
 * one-line diff in a file with the same shape. `npm run check:tokens`
 * (scripts/check-tokens.mjs) re-reads globals.css and fails if any value here
 * has fallen behind — contrast and hierarchy are arithmetic nobody re-verifies
 * by eye after nudging a hex.
 *
 * One deliberate DIVERGENCE from the website, not a porting mistake:
 *
 *   On the website `card` is the white page and `background` is the cool ground
 *   that analytical workspaces and bands sit on. On the phone `card` IS the
 *   screen, and `background` demotes to what separates grouped sections.
 *   Inverting them would give a phone-shaped app a permanent grey border.
 */

export interface Palette {
  /** Screen behind grouped sections (the paper ground, demoted — see above). */
  background: string;
  /** The sheet. On the phone this is the screen fill. */
  card: string;
  foreground: string;
  mutedForeground: string;
  faint: string;
  muted: string;
  /** Sheet edge + card hairlines. */
  border: string;
  /** Inner row hairlines — one step quieter than `border`. */
  hair: string;
  /** Ultramarine. In this app: links and routes ONLY (see mobile/AGENTS.md). */
  primary: string;
  primaryForeground: string;
  /** Chart hero ultramarine: lines, KPI figures, sparklines. */
  data: string;
  /** The non-hero mark — context lines, peer ticks, coverage meters. */
  context: string;
  positive: string;
  negative: string;
  warning: string;
  /** Categorical chart ramp, ultramarine-led. Not used by this app's charts — see the
   *  colorblind note in src/components/charts.tsx — but kept in lockstep so the
   *  drift gate covers the whole system rather than a subset of it. */
  chart: readonly string[];
}

export const light: Palette = {
  background: "#F6F7F9",
  card: "#FFFFFF",
  foreground: "#10131A",
  mutedForeground: "#4E5562",
  faint: "#61687A",
  muted: "#EDEFF3",
  border: "#DCDFE5",
  hair: "#ECEEF2",
  primary: "#2236D4",
  primaryForeground: "#FFFFFF",
  data: "#2236D4",
  context: "#A9B0BC",
  positive: "#16714D",
  negative: "#A93F3E",
  warning: "#825D0E",
  chart: ["#2236D4", "#3A81D7", "#37A585", "#BD8040", "#8E4771", "#556E1C"],
};

export const dark: Palette = {
  background: "#0B0E16",
  card: "#12151F",
  foreground: "#E8EAF0",
  mutedForeground: "#A9B0BE",
  faint: "#878FA0",
  muted: "#1B1F2B",
  border: "#2A3040",
  hair: "#1E2331",
  primary: "#8D9BFF",
  primaryForeground: "#0B0E16",
  data: "#8D9BFF",
  context: "#4B5263",
  positive: "#4FB98A",
  negative: "#E0716B",
  warning: "#D9A83F",
  chart: ["#5063D9", "#7099DC", "#42AE8E", "#C68956", "#9A587F", "#637C2D"],
};

/**
 * Type scale. The Desk gets its hierarchy from weight and size in ONE family,
 * not from a second typeface — so this is a size ramp, not a set of styles.
 *
 * Sizes run larger than the website's. The site prints 8.5px mono captions,
 * which is legible at a laptop's viewing distance and illegible at arm's length
 * on a phone; the floor here is 11. Where the site's caption tracking was tuned
 * for 8.5px it is re-tuned, not copied.
 */
export const type = {
  display: 28,
  title: 21,
  heading: 16,
  body: 15,
  small: 13,
  caption: 11,
} as const;

/** 4pt grid. The website's spacing is on a 4px grid too, so the rhythm carries. */
export const space = {
  xs: 4,
  sm: 8,
  md: 12,
  lg: 16,
  xl: 24,
  xxl: 32,
} as const;

/** 8px — "document, not app-chrome", per the website's `--radius`. */
export const radius = 8;

/**
 * Font families, by the names expo-font registers them under in the root
 * layout. The layout holds the splash until they resolve, and hides it even if
 * they fail — a bare custom family name renders nothing on Android, so a failed
 * font load must not be able to produce a blank app.
 */
export const font = {
  sans: "InstrumentSans_400Regular",
  sansMedium: "InstrumentSans_500Medium",
  sansSemibold: "InstrumentSans_600SemiBold",
  /** Labels and EVERY figure — the Desk's rule, and the reason columns align. */
  mono: "IBMPlexMono_400Regular",
  monoMedium: "IBMPlexMono_500Medium",
} as const;
