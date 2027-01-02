import { trPoss } from "@/app/lib/findings";
import { nf } from "@/app/lib/chart-format";

export type Lang = "tr" | "en";

/** A stake or share: "%46,1" / "46.1%". Whole numbers carry no decimals. */
export function pct(v: number | null, l: Lang, d = 1): string {
  if (v == null) return "–";
  const wrap = (s: string) => (l === "tr" ? `%${s}` : `${s}%`);
  if (v > 0 && v < 0.05) return l === "tr" ? "<%0,1" : "<0.1%";
  if (v < 100 && v >= 99.95) return wrap("100");
  return wrap(nf(v, Number.isInteger(v) ? 0 : d, l === "tr" ? "tr-TR" : "en-US"));
}

/** Turkish possessive on a share, by the digit spoken last: %46'sı, %19,6'sı. */
export function pctPoss(v: number, d = 0): string {
  const s = nf(v, d, "tr-TR"), last = Number(s.slice(-1));
  return d > 0 && last !== 0 ? `%${s}'${trPoss(last)}` : `%${d > 0 ? s.slice(0, s.indexOf(",")) : s}'${trPoss(Math.round(v))}`;
}

/** "16 bankanın 14'ünde": possessive plus locative on a count. */
export function trInCount(n: number): string {
  const p = trPoss(n);
  return `${n}'${p}n${/[ıua]$/.test(p) ? "da" : "de"}`;
}
