/**
 * front-page — the home page's words, computed (DESIGN.md "The opening block",
 * rule 7).
 *
 * The Front Page layout leads every chapter with a FINDING as its heading
 * ("Every bank group's NPL ratio is higher than a year ago"), not a topic
 * ("NPL ratio"). A heading that asserts something about the data has to be
 * decided by the data, so each builder here takes the same rows the chapter's
 * figure draws and returns:
 *
 *   - `title`: the finding, or the chapter's TOPIC when the rows don't support
 *     one (`topic: true`). Failing closed is the contract, as in lib/prose.ts.
 *   - `lede`: zero or more computed sentences. A sentence whose operands are
 *     missing is left out, never printed with a dash in it.
 *
 * Each branch is a whole sentence template, not a sentence with a direction
 * word slotted in, so the Turkish catalogue can phrase every case properly.
 * Pure and synchronous: no D1, no React. Tests: front-page.test.ts.
 */
import type { Text } from "@/i18n/text";
import { intlLocale } from "@/i18n/config";
import { BANK_TYPES } from "./metrics";
import { streak, type Pt } from "./desk";
import { signed, signedPct } from "./prose";

export type { Pt };

export interface Chapter {
  title: string;
  /** True when `title` is the fallback topic, not a finding. */
  topic: boolean;
  lede: string[];
  /** Points the chapter's figure should label: the operands of the heading. */
  marks?: { period: string; value: number; label: string }[];
}

/** The capital-adequacy lines BDDK sets (DESIGN.md / insights.ts CAR_TARGET). */
export const CAR_TARGET = 12;
export const CAR_MINIMUM = 8;

// ─────────────────────────────────────────────────────────── formatting ──

const clean = (s: Pt[]): { period: string; value: number }[] =>
  s.filter((p): p is { period: string; value: number } => p.value != null && Number.isFinite(p.value));

const last = (s: Pt[]) => clean(s).at(-1) ?? null;

/** 44.4 → "44" in a heading; one decimal in prose (`d`). */
const n = (v: number, d = 1) => v.toFixed(d);

/** 'YYYY-MM' or 'YYYY-MM-DD' → a UTC Date (month → its first day). */
export function parsePeriod(p: string): Date | null {
  const m = /^(\d{4})-(\d{2})(?:-(\d{2}))?/.exec(p);
  if (!m) return null;
  return new Date(Date.UTC(Number(m[1]), Number(m[2]) - 1, Number(m[3] ?? 1)));
}

/** Date words for prose. Weekly periods name the day, monthly ones the month. */
export function dateWords(
  p: string | null | undefined,
  locale: string,
  style: "day" | "dayShort" | "month" | "monthLong",
): string {
  if (!p) return "—";
  const d = parsePeriod(p);
  if (!d) return p;
  const opts: Intl.DateTimeFormatOptions =
    style === "day"
      ? { day: "numeric", month: "long", year: "numeric" }
      : style === "dayShort"
        ? { day: "numeric", month: "short", year: "numeric" }
        : style === "monthLong"
        ? { month: "long", year: "numeric" }
        : { month: "short", year: "numeric" };
  return new Intl.DateTimeFormat(intlLocale(locale), { ...opts, timeZone: "UTC" }).format(d);
}

/** Shift a 'YYYY-MM' period by whole months. */
export function shiftMonth(p: string, months: number): string {
  const d = parsePeriod(p);
  if (!d) return p;
  d.setUTCMonth(d.getUTCMonth() + months);
  return `${d.getUTCFullYear()}-${String(d.getUTCMonth() + 1).padStart(2, "0")}`;
}

/** The value at an exact period, or null — never the nearest neighbour. */
export function at(s: Pt[], period: string): number | null {
  return s.find((p) => p.period.slice(0, 7) === period.slice(0, 7))?.value ?? null;
}

/** The observation one year before the latest, matched by period, not offset. */
export function yearAgo(s: Pt[]): { period: string; value: number } | null {
  const now = last(s);
  if (!now) return null;
  const p = shiftMonth(now.period, -12);
  const v = at(s, p);
  return v == null ? null : { period: p, value: v };
}

/** "₺29.28 trn". BDDK tables (monthly and weekly) store million TL; BRSA
 *  audit filings store thousand TL — the caller names which. */
export const trn = (v: number, unit: "million" | "thousand", d = 2) =>
  `₺${(v / (unit === "million" ? 1e6 : 1e9)).toFixed(d)} trn`;

/** Bank-group nouns for prose. Monthly and weekly code schemes differ, so the
 *  caller passes labels keyed by its own codes. */
export const GROUP_NOUNS: Record<string, string> = {
  Domestic: "domestic private banks",
  State: "state banks",
  Foreign: "foreign banks",
  Participation: "participation banks",
  "Dev & Inv": "development and investment banks",
};

// ──────────────────────────────────────────────────────────── opening ──

/**
 * The opening headline: up to two claims — the year's nominal loan growth
 * (weekly) and the run of the NPL ratio (monthly). An empty array means "print
 * the topic".
 */
export function openingClaims(
  d: { loansYoY: Pt[]; npl: Pt[] },
  tx: Text,
): string[] {
  const out: string[] = [];
  const g = last(d.loansYoY)?.value;
  if (g != null) {
    const v = Math.abs(g) >= 10 ? n(Math.abs(g), 0) : n(Math.abs(g), 1);
    out.push(
      Math.abs(g) < 0.5
        ? tx("Nominal lending is flat on a year ago.")
        : g > 0
          ? tx("Nominal lending is up {0}% in a year.", { 0: v })
          : tx("Nominal lending is down {0}% in a year.", { 0: v }),
    );
  }
  const up = streak(d.npl, "up");
  const down = streak(d.npl, "down");
  const npl = last(d.npl)?.value;
  if (up >= 3) out.push(tx("The share of loans going bad has risen for {0} months straight.", { 0: up }));
  else if (down >= 3) out.push(tx("The share of loans going bad has fallen for {0} months straight.", { 0: down }));
  else if (npl != null) out.push(tx("The share of loans going bad is {0}%.", { 0: n(npl, 2) }));
  return out;
}

// ───────────────────────────────────────────────────────────── credit ──

/**
 * Credit: the turn in 52-week nominal loan growth over the past year, which
 * bank groups are growing fastest and slowest, and (when the bridge is
 * available) the real, constant-FX growth of the book.
 */
export function creditChapter(
  d: {
    /** Sector 52-week nominal growth, weekly. */
    yoy: Pt[];
    /** Latest 52-week growth per bank group: label = GROUP_NOUNS key. */
    groups: { label: string; value: number | null }[];
    /** Real, constant-FX growth (creditBridge.realFxAdj), or null. */
    realFx?: number | null;
  },
  tx: Text,
): Chapter {
  const topic = { title: tx("Credit"), topic: true, lede: [] as string[] };
  const s = clean(d.yoy);
  const now = s.at(-1);
  if (!now) return topic;
  const w = s.slice(-52);
  let peak = w[0], trough = w[0];
  for (const p of w) {
    if (p.value > peak.value) peak = p;
    if (p.value < trough.value) trough = p;
  }
  const loc = tx.locale;
  let title: string;
  const lede: string[] = [];
  const mark = (p: { period: string; value: number }) => ({ ...p, label: `${n(p.value)}%` });
  let marks = [mark(now)];
  if (peak.value - now.value >= 2 && peak.period < now.period) {
    marks = [mark(peak), mark(now)];
    title = tx("Annual loan growth has slowed from {0}% to {1}% since {2}", {
      0: n(peak.value, 0), 1: n(now.value, 0), 2: dateWords(peak.period, loc, "monthLong"),
    });
    lede.push(tx("Nominal lending growth peaked at {0}% in the year to {1} and has slowed to {2}% since.", {
      0: n(peak.value), 1: dateWords(peak.period, loc, "day"), 2: n(now.value),
    }));
  } else if (now.value - trough.value >= 2 && trough.period < now.period) {
    marks = [mark(trough), mark(now)];
    title = tx("Annual loan growth has picked up from {0}% to {1}% since {2}", {
      0: n(trough.value, 0), 1: n(now.value, 0), 2: dateWords(trough.period, loc, "monthLong"),
    });
    lede.push(tx("Nominal lending growth bottomed at {0}% in the year to {1} and has picked up to {2}% since.", {
      0: n(trough.value), 1: dateWords(trough.period, loc, "day"), 2: n(now.value),
    }));
  } else {
    title = tx("Annual loan growth has stayed between {0}% and {1}% for a year", {
      0: n(trough.value, 0), 1: n(peak.value, 0),
    });
    lede.push(tx("Nominal lending grew {0}% in the year to {1}.", {
      0: n(now.value), 1: dateWords(now.period, loc, "day"),
    }));
  }
  const groups = d.groups
    .filter((g): g is { label: string; value: number } => g.value != null && GROUP_NOUNS[g.label] != null)
    .sort((a, b) => b.value - a.value);
  if (groups.length >= 2) {
    const hi = groups[0], lo = groups.at(-1)!;
    lede.push(tx("Among bank groups, {0} are growing fastest, at {1}%, and {2} slowest, at {3}%.", {
      0: GROUP_NOUNS[hi.label], 1: n(hi.value), 2: GROUP_NOUNS[lo.label], 3: n(lo.value),
    }));
  }
  if (d.realFx != null && Number.isFinite(d.realFx)) {
    lede.push(
      d.realFx >= 0
        ? tx("Stripping out currency and price effects, the loan book grew {0}% in real, constant-FX terms.", { 0: n(d.realFx) })
        : tx("Stripping out currency and price effects, the loan book shrank {0}% in real, constant-FX terms.", { 0: n(-d.realFx) }),
    );
  }
  return { title, topic: false, lede, marks };
}

// ─────────────────────────────────────────────────────── asset quality ──

export interface GroupChange {
  code: string;
  label: string;
  now: number;
  ago: number;
  period: string;
}

/** Each group's latest value and its value twelve months earlier. */
export function groupYearChanges(
  rows: { period: string; bank_type_code: string; value: number | null }[],
  labels: Record<string, string>,
): GroupChange[] {
  const out: GroupChange[] = [];
  for (const code of Object.keys(labels)) {
    const s = rows.filter((r) => r.bank_type_code === code).sort((a, b) => a.period.localeCompare(b.period));
    const now = last(s);
    const ago = yearAgo(s);
    if (now && ago) out.push({ code, label: labels[code], now: now.value, ago: ago.value, period: now.period });
  }
  return out;
}

/**
 * Asset quality: how many bank groups' NPL ratios sit above their level a year
 * ago, the sector's path over those twelve months, the group that moved most,
 * and the Stage 2 watchlist the ratio leaves out.
 */
export function assetQualityChapter(
  d: {
    rows: { period: string; bank_type_code: string; value: number | null }[];
    labels: Record<string, string>;
    /** Stage 2 share of loans, %, or null. */
    stage2?: number | null;
  },
  tx: Text,
): Chapter {
  const topic = { title: tx("Asset quality"), topic: true, lede: [] as string[] };
  const all = groupYearChanges(d.rows, d.labels);
  const sector = all.find((g) => g.code === BANK_TYPES.SECTOR);
  const groups = all.filter((g) => g.code !== BANK_TYPES.SECTOR);
  if (groups.length === 0) return topic;
  const EPS = 0.005;
  const higher = groups.filter((g) => g.now - g.ago > EPS).length;
  const lower = groups.filter((g) => g.ago - g.now > EPS).length;
  const title =
    higher === groups.length
      ? tx("Every bank group's NPL ratio is higher than a year ago")
      : lower === groups.length
        ? tx("Every bank group's NPL ratio is lower than a year ago")
        : tx("{0} of {1} bank groups have a higher NPL ratio than a year ago", { 0: higher, 1: groups.length });
  const lede: string[] = [];
  const loc = tx.locale;
  if (sector) {
    const sRows = d.rows
      .filter((r) => r.bank_type_code === BANK_TYPES.SECTOR)
      .sort((a, b) => a.period.localeCompare(b.period));
    const rises = streak(sRows, "up");
    const falls = streak(sRows, "down");
    const vals = { 0: n(sector.ago, 2), 1: n(sector.now, 2), 2: dateWords(shiftMonth(sector.period, -12), loc, "month"), 3: dateWords(sector.period, loc, "month") };
    const delta = sector.now - sector.ago;
    lede.push(
      Math.abs(delta) <= EPS
        ? tx("The sector ratio was {1}% in {3}, the same as in {2}.", vals)
        : delta > 0
          ? rises >= 12
            ? tx("The sector ratio rose from {0}% to {1}% between {2} and {3}, increasing in each of those twelve months.", vals)
            : tx("The sector ratio rose from {0}% to {1}% between {2} and {3}.", vals)
          : falls >= 12
            ? tx("The sector ratio fell from {0}% to {1}% between {2} and {3}, decreasing in each of those twelve months.", vals)
            : tx("The sector ratio fell from {0}% to {1}% between {2} and {3}.", vals),
    );
  }
  const mover = [...groups].sort((a, b) => Math.abs(b.now - b.ago) - Math.abs(a.now - a.ago))[0];
  const md = mover.now - mover.ago;
  const noun = GROUP_NOUNS[mover.label];
  if (noun && Math.abs(md) > EPS) {
    lede.push(
      md > 0
        ? tx("Of the groups, {0} moved most, up {1} points to {2}%.", { 0: noun, 1: n(md, 2), 2: n(mover.now, 2) })
        : tx("Of the groups, {0} moved most, down {1} points to {2}%.", { 0: noun, 1: n(-md, 2), 2: n(mover.now, 2) }),
    );
  }
  if (d.stage2 != null && Number.isFinite(d.stage2)) {
    lede.push(tx("A further {0}% of loans sit in Stage 2, the watchlist the NPL ratio leaves out.", { 0: n(d.stage2, 2) }));
  }
  return { title, topic: false, lede };
}

// ──────────────────────────────────────────────────────────── capital ──

export interface CapitalStep {
  period: string;
  from: number;
  to: number;
  delta: number;
}

/**
 * The largest one-month move in the trailing two years, if it is a step — at
 * least 1.5 points — followed by at least three months that all sit within
 * half a point of their own mean. Otherwise null.
 */
export function capitalStep(car: Pt[]): (CapitalStep & { mid: number; lo: number; hi: number }) | null {
  const s = clean(car).slice(-25);
  let best: CapitalStep | null = null;
  let bestIdx = -1;
  for (let i = 1; i < s.length; i++) {
    const delta = s[i].value - s[i - 1].value;
    if (!best || Math.abs(delta) > Math.abs(best.delta)) {
      best = { period: s[i].period, from: s[i - 1].value, to: s[i].value, delta };
      bestIdx = i;
    }
  }
  if (!best || Math.abs(best.delta) < 1.5) return null;
  const after = s.slice(bestIdx);
  if (after.length < 4) return null;
  const vals = after.map((p) => p.value);
  const mid = vals.reduce((a, b) => a + b, 0) / vals.length;
  if (vals.some((v) => Math.abs(v - mid) > 0.5)) return null;
  return { ...best, mid, lo: Math.min(...vals), hi: Math.max(...vals) };
}

/** Capital: a step and the level it settled at, or the year's change. */
export function capitalChapter(d: { car: Pt[] }, tx: Text): Chapter {
  const topic = { title: tx("Capital"), topic: true, lede: [] as string[] };
  const now = last(d.car);
  if (!now) return topic;
  const loc = tx.locale;
  const buffer = now.value - CAR_TARGET;
  const bufferLine =
    buffer >= 0
      ? tx("It is {0} points above BDDK's {1}% target ratio.", { 0: n(buffer, 2), 1: CAR_TARGET })
      : tx("It is {0} points below BDDK's {1}% target ratio.", { 0: n(-buffer, 2), 1: CAR_TARGET });
  const step = capitalStep(d.car);
  if (step) {
    const vals = {
      0: n(Math.abs(step.delta), 2), 1: dateWords(step.period, loc, "monthLong"), 2: n(step.mid, 1),
      3: n(step.from, 2), 4: dateWords(shiftMonth(step.period, -1), loc, "month"), 5: n(step.to, 2),
      6: dateWords(step.period, loc, "month"), 7: n(step.lo, 2), 8: n(step.hi, 2),
    };
    return {
      title: step.delta < 0
        ? tx("Capital adequacy dropped {0} points in {1} and has held near {2}% since", vals)
        : tx("Capital adequacy jumped {0} points in {1} and has held near {2}% since", vals),
      topic: false,
      marks: [{ period: step.period, value: step.to, label: tx("{0} pts", { 0: signed(step.delta, (x) => x.toFixed(2)) }) }],
      lede: [
        step.delta < 0
          ? tx("The ratio fell from {3}% in {4} to {5}% in {6}, and has stayed between {7}% and {8}% in every month since.", vals)
          : tx("The ratio rose from {3}% in {4} to {5}% in {6}, and has stayed between {7}% and {8}% in every month since.", vals),
        bufferLine,
      ],
    };
  }
  const ago = yearAgo(d.car);
  const lede = [tx("The ratio was {0}% in {1}.", { 0: n(now.value, 2), 1: dateWords(now.period, loc, "month") }), bufferLine];
  if (ago && Math.abs(now.value - ago.value) >= 0.5) {
    const delta = now.value - ago.value;
    return {
      title: delta < 0
        ? tx("Capital adequacy is {0} points lower than a year ago, at {1}%", { 0: n(-delta, 2), 1: n(now.value, 2) })
        : tx("Capital adequacy is {0} points higher than a year ago, at {1}%", { 0: n(delta, 2), 1: n(now.value, 2) }),
      topic: false,
      lede,
    };
  }
  return {
    title: buffer >= 0
      ? tx("Capital adequacy stands at {0}%, {1} points above the {2}% target", { 0: n(now.value, 2), 1: n(buffer, 2), 2: CAR_TARGET })
      : tx("Capital adequacy stands at {0}%, {1} points below the {2}% target", { 0: n(now.value, 2), 1: n(-buffer, 2), 2: CAR_TARGET }),
    topic: false,
    lede,
  };
}

// ──────────────────────────────────────────────────────── profitability ──

type Way = "up" | "down" | "flat";
const way = (delta: number, band: number): Way => (delta >= band ? "up" : delta <= -band ? "down" : "flat");

/** Margin × returns over the year, as nine whole headlines. */
const MARGIN_RETURNS: Record<Way, Record<Way, string>> = {
  up: {
    up: "Over the year, the margin widened and returns rose",
    down: "Over the year, the margin widened and returns fell",
    flat: "Over the year, the margin widened and returns held steady",
  },
  down: {
    up: "Over the year, the margin narrowed and returns rose",
    down: "Over the year, the margin narrowed and returns fell",
    flat: "Over the year, the margin narrowed and returns held steady",
  },
  flat: {
    up: "Over the year, the margin held steady and returns rose",
    down: "Over the year, the margin held steady and returns fell",
    flat: "Over the year, the margin and returns both held steady",
  },
};

/**
 * Profitability: the year's move in ROE and NIM (BDDK year-to-date,
 * annualised, so the comparison is month-on-same-month), plus the real
 * return against 12-month average inflation and the TCMB funding cost.
 */
export function profitabilityChapter(
  d: { roe: Pt[]; nim: Pt[]; cpiAvg?: number | null; realRoe?: number | null; funding?: number | null },
  tx: Text,
): Chapter {
  const topic = { title: tx("Profitability"), topic: true, lede: [] as string[] };
  const roe = last(d.roe), nim = last(d.nim);
  const roeAgo = yearAgo(d.roe), nimAgo = yearAgo(d.nim);
  if (!roe || !nim || !roeAgo || !nimAgo) return topic;
  const loc = tx.locale;
  const title = tx(MARGIN_RETURNS[way(nim.value - nimAgo.value, 0.25)][way(roe.value - roeAgo.value, 1)]);
  const r = { 0: n(roe.value, 2), 1: dateWords(roe.period, loc, "month"), 2: n(roeAgo.value, 2) };
  const m = { 0: n(nim.value, 2), 1: n(nimAgo.value, 2) };
  const lede = [
    roe.value >= roeAgo.value
      ? tx("Annualised return on equity was {0}% in {1}, up from {2}% a year earlier.", r)
      : tx("Annualised return on equity was {0}% in {1}, down from {2}% a year earlier.", r),
    Math.abs(nim.value - nimAgo.value) < 0.005
      ? tx("The net interest margin was {0}%, unchanged on a year earlier.", m)
      : nim.value > nimAgo.value
        ? tx("The net interest margin rose to {0}% from {1}% over the same months.", m)
        : tx("The net interest margin fell to {0}% from {1}% over the same months.", m),
  ];
  if (d.realRoe != null && d.cpiAvg != null) {
    lede.push(tx("Deflated by 12-month average inflation of {0}%, the return on equity is {1} in real terms.", {
      0: n(d.cpiAvg), 1: signedPct(d.realRoe, 1),
    }));
  }
  if (d.funding != null) {
    lede.push(tx("The TCMB's weighted average funding cost is {0}%.", { 0: n(d.funding, 2) }));
  }
  return { title, topic: false, lede };
}

// ──────────────────────────────────────────────────────── balance sheet ──

export interface BreakdownLike {
  id: string;
  label: string;
  values: Record<string, number | null>;
}

/** Shares of a side's own total, or null when any part is missing. */
export function shares(rows: BreakdownLike[]): { id: string; label: string; amount: number; share: number }[] | null {
  if (rows.some((r) => r.values.amount == null)) return null;
  const total = rows.reduce((a, r) => a + (r.values.amount as number), 0);
  if (!(total > 0)) return null;
  return rows.map((r) => ({ id: r.id, label: r.label, amount: r.values.amount as number, share: ((r.values.amount as number) / total) * 100 }));
}

/** Balance sheet: what loans are of assets and deposits of funding. */
export function balanceSheetChapter(
  d: {
    period: string | null;
    total: number | null;
    assets: BreakdownLike[];
    funding: BreakdownLike[];
    loansYoY?: number | null;
    depositsYoY?: number | null;
  },
  tx: Text,
): Chapter {
  const topic = { title: tx("Balance sheet"), topic: true, lede: [] as string[] };
  const a = shares(d.assets), f = shares(d.funding);
  const loans = a?.find((r) => r.id === "loans");
  const deposits = f?.find((r) => r.id === "deposits");
  if (!loans || !deposits) return topic;
  const loc = tx.locale;
  const lede: string[] = [];
  if (d.total != null && d.period) {
    lede.push(tx("The sector's total assets were {0} in {1}.", { 0: trn(d.total, "million"), 1: dateWords(d.period, loc, "month") }));
  }
  const securities = a?.find((r) => r.id === "securities");
  const equity = f?.find((r) => r.id === "equity");
  if (securities && equity) {
    lede.push(tx("Securities make up {0}% of assets, and equity funds {1}%.", { 0: n(securities.share), 1: n(equity.share) }));
  }
  if (d.loansYoY != null && d.depositsYoY != null && d.period) {
    lede.push(tx("Over the year to {0}, loans grew {1}% and deposits {2}%, both nominal and including currency effects.", {
      0: dateWords(d.period, loc, "month"), 1: n(d.loansYoY), 2: n(d.depositsYoY),
    }));
  }
  return {
    title: tx("Loans make up {0}% of the sector's assets, and deposits fund {1}%", { 0: n(loans.share, 0), 1: n(deposits.share, 0) }),
    topic: false,
    lede,
  };
}

// ────────────────────────────────────────────────────────────── banks ──

export interface BankAssetRow {
  ticker: string;
  name: string;
  assets: number;
  assetsAgo: number | null;
  car: number | null;
}

/** Banks: concentration of reported assets, and the range of capital ratios. */
export function banksChapter(d: { rows: BankAssetRow[]; quarter: string }, tx: Text): Chapter {
  const topic = { title: tx("Banks"), topic: true, lede: [] as string[] };
  const rows = [...d.rows].sort((a, b) => b.assets - a.assets);
  const total = rows.reduce((s, r) => s + r.assets, 0);
  if (rows.length < 4 || !(total > 0)) return topic;
  const top = rows[0];
  const four = rows.slice(0, 4);
  const lede = [
    tx("The {0} banks with audited {1} filings hold {2} of assets.", { 0: rows.length, 1: d.quarter, 2: trn(total, "thousand") }),
    tx("The four largest, {0}, {1}, {2} and {3}, account for {4}% of it.", {
      0: four[0].name, 1: four[1].name, 2: four[2].name, 3: four[3].name,
      4: n((four.reduce((s, r) => s + r.assets, 0) / total) * 100, 0),
    }),
  ];
  const withCar = rows.filter((r): r is BankAssetRow & { car: number } => r.car != null).sort((a, b) => a.car - b.car);
  if (withCar.length >= 2) {
    const lo = withCar[0], hi = withCar.at(-1)!;
    lede.push(tx("Capital adequacy ranges from {0}% at {1} to {2}% at {3}.", { 0: n(lo.car, 2), 1: lo.name, 2: n(hi.car, 2), 3: hi.name }));
  }
  return {
    title: tx("{0} alone holds {1}% of the assets that banks reported", { 0: top.name, 1: n((top.assets / total) * 100, 1) }),
    topic: false,
    lede,
  };
}

// ────────────────────────────────────────────────────────── bank groups ──

/** Bank groups: which group earns the highest return on equity. */
export function groupsChapter(
  d: { roe: { label: string; value: number | null }[]; period: string | null },
  tx: Text,
): Chapter {
  const topic = { title: tx("Bank groups"), topic: true, lede: [] as string[] };
  const ranked = d.roe
    .filter((g): g is { label: string; value: number } => g.value != null && GROUP_NOUNS[g.label] != null)
    .sort((a, b) => b.value - a.value);
  if (ranked.length < 2) return topic;
  const hi = ranked[0], lo = ranked.at(-1)!;
  const noun = GROUP_NOUNS[hi.label];
  return {
    title: tx("Among bank groups, {0} earn the highest return on equity, at {1}%", { 0: noun, 1: n(hi.value, 1) }),
    topic: false,
    lede: [
      tx("Returns are lowest among {0}, at {1}%. The table sets each group's latest ratios beside the sector's, for {2}.", {
        0: GROUP_NOUNS[lo.label], 1: n(lo.value, 1), 2: dateWords(d.period, tx.locale, "month"),
      }),
    ],
  };
}

// ──────────────────────────────────────────────────── operating network ──

/** Operating network: counts now and their change since the base month. */
export function networkChapter(
  d: { branches: Pt[]; atms: Pt[]; staff: Pt[] },
  tx: Text,
): Chapter {
  const title = tx("Branches, ATMs and staff");
  const b = clean(d.branches), a = clean(d.atms), s = clean(d.staff);
  const bn = b.at(-1), an = a.at(-1), sn = s.at(-1);
  if (!bn || !an || !sn) return { title, topic: true, lede: [] };
  const loc = tx.locale;
  const fmt = (v: number) => new Intl.NumberFormat(intlLocale(loc), { maximumFractionDigits: 0 }).format(v);
  const lede = [
    tx("Banks ran {0} domestic branches and {1} ATMs, with {2} domestic staff, in {3}.", {
      0: fmt(bn.value), 1: fmt(an.value), 2: fmt(sn.value), 3: dateWords(bn.period, loc, "month"),
    }),
  ];
  const b0 = b[0], a0 = a[0], s0 = s[0];
  if (b0 && a0 && s0 && b0.period === a0.period && a0.period === s0.period && b0.period < bn.period) {
    const ch = (now: number, then: number) => signedPct(((now - then) / then) * 100, 1);
    lede.push(tx("Since {0}, the branch count has changed by {1}, ATMs by {2} and staff by {3}.", {
      0: dateWords(b0.period, loc, "month"), 1: ch(bn.value, b0.value), 2: ch(an.value, a0.value), 3: ch(sn.value, s0.value),
    }));
  }
  return { title, topic: true, lede };
}
