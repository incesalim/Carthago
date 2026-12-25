/**
 * Shared number formatting for the dashboard charts.
 *
 * `nf` defaults to en-US for existing analytical callers; locale is explicit,
 * never mutable module state. `formatters`/`FormatKind` are the
 * common y-axis/tooltip value formats shared by ALL chart wrappers
 * (TrendChart, TimeSeriesChart, StackedArea, BarByBank, Sparkline) — don't
 * re-declare a local dict.
 */

// Typographic minus (U+2212), as the rest of the page prints it, and no sign
// on a value that rounds to zero ("−0.0%" reads as a fall that did not happen).
export const nf = (v: number, d: number, locale = "en-US") =>
  new Intl.NumberFormat(locale, {
    minimumFractionDigits: d,
    maximumFractionDigits: d,
    signDisplay: "negative",
  }).format(v).replace("-", "−");

/** "2026-01-01" → "2026-Q1" (quarterly period start at month 01/04/07/10). */
export const fmtQuarter = (d: string) =>
  `${String(d).slice(0, 4)}-Q${Math.floor((Number(String(d).slice(5, 7)) - 1) / 3) + 1}`;

const ppSign = (v: number, d: number) => (Math.abs(v) < 0.5 * 10 ** -d ? "" : v < 0 ? "−" : "+");

/** Money with the sign before the symbol: "−₺506 bn", never "₺−506 bn". */
const lira = (s: string) => (s.startsWith("−") ? `−₺${s.slice(1)}` : `₺${s}`);

export type FormatKind = "pct" | "trn" | "bn" | "raw" | "rate" | "fx" | "pp";

export const formatters: Record<FormatKind, (v: number, d: number) => string> = {
  pct: (v, d) => `${nf(v, d)}%`,
  trn: (v, d) => `${lira(nf(v / 1_000_000, d))} trn`,
  bn: (v, d) => `${lira(nf(v / 1_000, d))} bn`,
  raw: (v, d) => nf(v, d),
  // rate = a plain number that is semantically an interest rate (call-site clarity).
  rate: (v, d) => nf(v, d),
  fx: (v, d) => lira(nf(v, d)),
  // pp = a change in a percentage, signed; a value that rounds to zero carries no sign.
  pp: (v, d) => `${ppSign(v, d)}${nf(Math.abs(v), d)} pp`,
};

/** Display-only formatters; input units remain the same in both languages. */
export function createFormatters(locale: string): typeof formatters {
  if (locale !== "tr") return formatters;
  const number = (v: number, d: number) => nf(v, d, "tr-TR");
  return {
    pct: (v, d) => `%${number(v, d)}`,
    trn: (v, d) => `${lira(number(v / 1_000_000, d))} trilyon`,
    bn: (v, d) => `${lira(number(v / 1_000, d))} milyar`,
    raw: number,
    rate: number,
    fx: (v, d) => lira(number(v, d)),
    pp: (v, d) => `${ppSign(v, d)}${number(Math.abs(v), d)} puan`,
  };
}
