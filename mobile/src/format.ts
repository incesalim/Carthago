/**
 * Every number and date that reaches the screen, in the reader's language.
 * Mirrors the website's printing (web/app/lib/findings.ts, macro.ts): "%3,24" in
 * Turkish, "3.24%" in English, U+2212 for minus.
 *
 *   • null is an em dash, NEVER 0. A missing disclosure and a disclosed zero are
 *     different facts.
 *   • Nothing here derives a figure. Values arrive in percentage points and
 *     thousand TL; this file only prints them.
 */
import type { FindingUnit } from "./api/types";

export type Locale = "en" | "tr";
export const DASH = "—";
const MINUS = "−";

const MONTHS = {
  en: ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"],
  tr: ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"],
};
const MON = {
  en: ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
  tr: ["Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"],
};
const DAYS = {
  en: ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"],
  tr: ["Pazar", "Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi"],
};
type N = number | null | undefined;
const bad = (v: N): v is null | undefined => v == null || !Number.isFinite(v);

/** Türkiye has kept UTC+3 all year since 2016; Hermes on some phones ships no time-zone data. */
const istanbul = (iso: string) => new Date(Date.parse(iso) + 3 * 3600_000);

function make(l: Locale) {
  const tr = l === "tr";
  /** Magnitude with grouping, no sign. */
  const dec = (v: number, dp: number) => {
    const [i, d] = Math.abs(v).toFixed(dp).split(".");
    return `${i.replace(/\B(?=(\d{3})+(?!\d))/g, tr ? "." : ",")}${d ? `${tr ? "," : "."}${d}` : ""}`;
  };
  const neg = (v: number, dp: number) => (Number(v.toFixed(dp)) < 0 ? MINUS : "");
  const sign = (v: number, dp: number) => { const r = Number(v.toFixed(dp)); return r > 0 ? "+" : r < 0 ? MINUS : "±"; };

  /** First letter up, minding the Turkish i. */
  const cap = (s: string) => (tr && s[0] === "i" ? "İ" : s.charAt(0).toUpperCase()) + s.slice(1);

  const num = (v: N, dp = 0) => (bad(v) ? DASH : `${neg(v, dp)}${dec(v, dp)}`);
  const pct = (v: N, dp = 1) => (bad(v) ? DASH : tr ? `%${neg(v, dp)}${dec(v, dp)}` : `${neg(v, dp)}${dec(v, dp)}%`);
  const pp = (v: N, dp = 1) => (bad(v) ? DASH : `${sign(v, dp)}${dec(v, dp)} ${tr ? "puan" : "pp"}`);
  const signedPct = (v: N, dp = 1) => (bad(v) ? DASH : tr ? `${sign(v, dp)}%${dec(v, dp)}` : `${sign(v, dp)}${dec(v, dp)}%`);

  /** Thousand TL, the one scale this API sends amounts in. */
  const tl = (v: N) => {
    if (bad(v)) return DASH;
    const a = Math.abs(v);
    if (a >= 1e9) return `${neg(v, 0)}₺${dec(v / 1e9, 2)} ${tr ? "trilyon" : "trn"}`;
    if (a >= 1e6) return `${neg(v, 0)}₺${dec(v / 1e6, a >= 1e8 ? 0 : 1)} ${tr ? "milyar" : "bn"}`;
    return `${neg(v, 0)}₺${dec(v / 1e3, 0)} ${tr ? "milyon" : "mn"}`;
  };
  /** The same amount where a column is narrow: "₺10,12 trn", "₺884 mlr". */
  const tlShort = (v: N) => tl(v).replace("trilyon", "tn").replace("milyar", "mlr").replace("milyon", "mn");

  const value = (v: N, unit: FindingUnit, dp: number) => {
    if (bad(v)) return DASH;
    if (unit === "pct") return pct(v, dp);
    if (unit === "fx") return `${neg(v, dp)}₺${dec(v, dp)}`;
    if (unit === "usdbn") return tr ? `${neg(v, dp)}$${dec(v, dp)} milyar` : `${neg(v, dp)}$${dec(v, dp)}bn`;
    return `${neg(v, dp)}${dec(v, dp)} ${tr ? "milyon" : "mn"}`;
  };
  const tick = (v: number, unit: FindingUnit | "tl", dp: number) => {
    if (unit === "pct") return pct(v, dp);
    if (unit === "tl") return Math.abs(v) >= 1e9 ? `₺${dec(v / 1e9, 1)}${tr ? "tn" : "trn"}` : `₺${dec(v / 1e6, 0)}${tr ? "mlr" : "bn"}`;
    return `${neg(v, dp)}${unit === "fx" ? "₺" : unit === "usdbn" ? "$" : ""}${dec(v, dp)}`;
  };
  const change = (v: N, unit: FindingUnit, dp: number) => {
    if (bad(v)) return DASH;
    if (unit === "pct") return pp(v, dp);
    if (unit === "fx") return signedPct(v, dp);
    if (unit === "usdbn") return tr ? `${sign(v, dp)}$${dec(v, dp)} milyar` : `${sign(v, dp)}$${dec(v, dp)}bn`;
    return `${sign(v, dp)}${dec(v, dp)} ${tr ? "milyon" : "mn"}`;
  };

  /** '2026Q3' → "3Ç 2026"; '2026-10' → "Eki 2026"; '2026-12-18' → "18 Ara 2026". */
  const period = (p: string | null | undefined): string => {
    if (!p) return DASH;
    const q = /^(\d{4})Q([1-4])$/.exec(p);
    if (q) return tr ? `${q[2]}Ç ${q[1]}` : `Q${q[2]} ${q[1]}`;
    const m = /^(\d{4})-(\d{2})(?:-(\d{2}))?/.exec(p);
    if (!m) return p;
    return `${m[3] ? `${Number(m[3])} ` : ""}${MON[l][Number(m[2]) - 1]} ${m[1]}`;
  };
  const monthLong = (p: string) => `${MONTHS[l][Number(p.slice(5, 7)) - 1]} ${p.slice(0, 4)}`;
  /** A calendar window as the server words it ("JAN ~12", "JAN 24 – FEB 21"), day first. */
  const due = (when: string) => when.replace(/([A-Z]{3}) (~?)(\d{1,2})/g, (all, m: string, approx: string, d: string) => {
    const i = MON.en.findIndex((x) => x.toUpperCase() === m);
    return i < 0 ? all : `${approx}${d} ${MON[l][i]}`;
  });
  /** The period a release will cover: "November" or "Q4". */
  const record = (r: string) => {
    const i = MONTHS.en.indexOf(r);
    if (i >= 0) return MONTHS[l][i];
    const q = /^Q([1-4])$/.exec(r);
    return q && tr ? `${q[1]}. çeyrek` : r;
  };

  const time = (iso: string) => istanbul(iso).toISOString().slice(11, 16);
  /** The Istanbul calendar day of an instant, 'YYYY-MM-DD'. */
  const dayKey = (iso: string) => istanbul(iso).toISOString().slice(0, 10);
  /** Today and yesterday in Istanbul, as `dayKey`s. */
  const recentDays = () => [0, 1].map((n) => dayKey(new Date(Date.now() - n * 86_400_000).toISOString()));
  const dayTitle = (key: string) => {
    const d = new Date(`${key}T12:00:00Z`);
    const wd = DAYS[l][d.getUTCDay()], day = d.getUTCDate(), mo = MONTHS[l][d.getUTCMonth()];
    return tr ? `${day} ${mo} ${wd}` : `${wd} ${day} ${mo}`;
  };
  const ago = (at: string | number) => {
    const then = typeof at === "number" ? at : Date.parse(at);
    if (!Number.isFinite(then)) return DASH;
    const mins = Math.max(0, Math.round((Date.now() - then) / 60000));
    if (mins < 1) return tr ? "az önce" : "just now";
    if (mins < 60) return tr ? `${mins} dk önce` : `${mins} min ago`;
    const h = Math.round(mins / 60);
    if (h < 24) return tr ? `${h} saat önce` : `${h} h ago`;
    const d = Math.round(h / 24);
    return tr ? `${d} gün önce` : `${d} ${d === 1 ? "day" : "days"} ago`;
  };
  return { cap, num, pct, pp, signedPct, tl, tlShort, value, tick, change, period, monthLong, due, record, time, dayKey, recentDays, dayTitle, ago };
}

export type Formatters = ReturnType<typeof make>;
export const formatters: Record<Locale, Formatters> = { en: make("en"), tr: make("tr") };
