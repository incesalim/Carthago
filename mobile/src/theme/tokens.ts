/**
 * "Front Page" — the palette, ported from web/app/globals.css (2026-11-30).
 * The app moved onto the site's type family and frame on 2026-12-25.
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
  /** Ultramarine: what navigates (links, the active tab, the selected measure). */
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
 * Type scale. One family; hierarchy comes from size and weight. The floor is 12
 * (chart ticks, sources): nothing a reader needs is set smaller, and there are
 * no spaced capitals anywhere.
 */
export const type = {
  figure: 40,
  headline: 28,
  title: 22,
  heading: 17,
  body: 15,
  small: 13,
  caption: 12,
} as const;

/** 4pt grid, the website's. `gutter` is the page margin. */
export const space = {
  xs: 4,
  sm: 8,
  md: 12,
  lg: 16,
  xl: 24,
  xxl: 32,
  gutter: 16,
} as const;

export const radius = 10;

/**
 * Familjen Grotesk, by the names expo-font registers in the root layout. It is
 * the website's face, chosen there because it draws ₺ and every Turkish letter
 * and keeps `.` `,` `%` narrow under tabular figures; the previous pair
 * (Instrument Sans + Plex Mono) had no ₺ in the text face.
 */
export const font = {
  regular: "FamiljenGrotesk_400Regular",
  medium: "FamiljenGrotesk_500Medium",
  semibold: "FamiljenGrotesk_600SemiBold",
} as const;
