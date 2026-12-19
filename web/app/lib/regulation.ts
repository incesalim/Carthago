/**
 * /regulation — the regime in force, compiled from the instruments that set it.
 *
 * The feed table (news_items) holds the regulators' own text. This module turns
 * that text into *state*: the policy corridor, the reserve ratios, the date each
 * one binds, and the board decisions keyed on the date they were TAKEN rather
 * than the date we happened to scrape them.
 *
 * Three rules the design depends on (see docs/knowledge/regulation-tab-redesign-2026-07-12.md):
 *
 *  1. FIGURES ARE COMPILED, NOT WRITTEN. Nothing here comes from the LLM
 *     briefing. The policy rate is read from EVDS and *reconciled* against the
 *     press release; a disagreement raises a flag rather than picking a winner.
 *  2. WHAT CANNOT BE READ IS PRINTED. TCMB ships most macroprudential releases
 *     without a parseable parameter table (10 of the last 12). A rule we can
 *     classify but cannot parse becomes an `unreadRules` entry, so the band
 *     declares its own incompleteness instead of implying the regime is six
 *     numbers wide.
 *  3. UNKNOWN IS A STATE. Classification has three outcomes, not two — an
 *     unrecognised release is `unclassified` and counted, never silently
 *     dropped into "not regulation".
 */
import { cachedAll } from "./db";
import type { Briefing, NewsItem } from "./news";

// ─────────────────────────────────────────────────────────── Turkish text
//
// THE SOURCE IS TURKISH. Since 2026-12-19 TCMB is read from its Turkish site,
// like BDDK always was (Salim: "Kaynağımız tek dilli olmalı" — one source
// language, the original; the English page is a translation). Every parser
// below reads the Turkish wording; the English patterns are kept beside them
// because the archive held TCMB's English releases until the re-fetch, and a
// reader that silently returned nothing on either would print "—" as fact.
//
// The Turkish readers were written against all 297 TCMB releases of 2022-2026
// and checked release by release against the English readers on the English
// versions of the same releases (docs/knowledge — regulation-turkish-source).
//
// Turkish matching runs on `trLower` text: JavaScript's /i does not fold the
// dotted capital İ ("KOBİ", "İlişkin"), so case is folded the Turkish way first
// and the patterns are written in lower case.
const trLower = (s: string) => s.toLocaleLowerCase("tr");
/** "35,5" → 35.5 — Turkish decimal comma. */
const trNum = (s: string) => Number(s.replace(",", "."));
/** A Turkish number: "37", "4,5". */
const N = String.raw`(\d+(?:,\d+)?)`;
/** A suffix glued on with an apostrophe: "37’den", "4,5’a", "40’ta". */
const SFX = String.raw`(?:['’]\p{L}*)?`;
const TR_MONTHS: Record<string, string> = {
  ocak: "01", şubat: "02", mart: "03", nisan: "04", mayıs: "05", haziran: "06",
  temmuz: "07", ağustos: "08", eylül: "09", ekim: "10", kasım: "11", aralık: "12",
};

// ─────────────────────────────────────────────────────────── types

/** What kind of thing a feed item is. `unclassified` is deliberate — see rule 3.
 *  `licence` = a payment / e-money institution licence (Resmî Gazete), kept
 *  apart from bank board decisions so it does not crowd them. */
export type InstrumentKind = "rate" | "rule" | "board" | "licence" | "other" | "unclassified";

/** An instrument actually changes the rules; comms and housekeeping do not. */
export function isInstrument(kind: InstrumentKind): boolean {
  return kind === "rate" || kind === "rule" || kind === "board" || kind === "licence";
}

/** Resmî Gazete rows arrive classified: src/news/sources/resmi_gazete.py
 *  stores the filter's category (tested on every 2026 act). */
const GAZETTE_KIND: Record<string, InstrumentKind> = {
  regulation: "rule",
  bddk_board: "board",
  tmsf: "board",
  payment_licence: "licence",
};

export interface BoardDecision {
  /** ISO date the BOARD took the decision — parsed from the title, not published_at. */
  decidedAt: string;
  /** BDDK's sequential Kurul Kararı number. */
  decisionNo: number;
  /** The title with the "(date - no)" prefix stripped. */
  subject: string;
}

export interface Corridor {
  policy: number;
  lending: number | null;
  borrowing: number | null;
  /** Publication date of the release that set it. */
  decidedAt: string;
  url: string;
}

export interface ReserveChange {
  /** The table row: "Demand deposits and deposits with maturities up to 1 month". */
  label: string;
  /**
   * The table's HEADER cell — "Foreign currency deposits/participation funds".
   * Without it the row label is dangerously incomplete: "demand deposits …up to
   * 1 month" reads as a LIRA ratio, and it is not one.
   */
  group: string;
  prev: number;
  next: number;
}

/** "Foreign currency deposits…" + "…up to 1 month" → "FX deposits · ≤1 month". */
export function reserveCellLabel(c: ReserveChange): string {
  // The label is site copy (it goes through the dictionary), so the Turkish
  // table headers map onto the same English labels as the English ones.
  const g = trLower(c.group);
  const prefix = /foreign currency|\bfx\b|yabancı para|döviz/.test(g)
    ? "FX deposits"
    : /turkish lira|\btl\b|türk lirası/.test(g)
      ? "TL deposits"
      : c.group.length > 0 && c.group.length <= 24
        ? c.group
        : "Reserve ratio";

  const l = trLower(c.label);
  // 2024's lira tables have no header: the row names the deposit class itself,
  // in either language ("Kısa vadeli TL mevduat 1" = "Short-term TRY deposits 1").
  const term = /kısa vadeli|short-term/.test(l) ? "short-term" : /uzun vadeli|long-term/.test(l) ? "long-term" : null;
  if (term && /\bkkm\b/.test(l)) return `KKM · ${term}`;
  if (term && /\btl\b|\btry\b|turkish lira|türk lirası/.test(l)) return `TL deposits · ${term}`;
  if (/yp mevduat için tl|maintenance of try for fx/.test(l)) return "TL kept for FX deposits";

  const m = /up to (\d+)\s*(month|year)/.exec(l);
  const t = /(\d+)\s*(ay|yıl)\p{L}*\s+kadar/u.exec(l);
  const suffix = m
    ? `≤${m[1]} ${m[2]}`
    : t
      ? `≤${t[1]} ${t[2] === "ay" ? "month" : "year"}`
      : /longer|daha uzun|(?:yıldan|aydan) uzun/.test(l)
        ? "longer maturities"
        : c.label.length > 22
          ? `${c.label.slice(0, 20)}…`
          : c.label;

  return `${prefix} · ${suffix}`;
}

export interface ReserveState {
  changes: ReserveChange[];
  /** Ratios abolished outright, e.g. the 2.5% additional TL reserve. */
  terminated: { label: string; was: number }[];
  /** The date the release says the new ratios start being maintained. */
  bindsOn: string | null;
  decidedAt: string;
  url: string;
}

/** A release we classified as a rule but could extract no parameters from. */
export interface UnreadRule {
  title: string;
  publishedAt: string;
  url: string;
  /** Body length — the tell: a rule release under ~600 chars lost its table. */
  bodyLength: number;
}

export interface PolicyPoint {
  date: string;
  rate: number;
}

export interface DecisionLagRow extends BoardDecision {
  publishedAt: string;
  /** Days between the decision and its arrival in the feed. */
  lagDays: number;
}

// ─────────────────────────────────────────────────────────── title parsing

/**
 * BDDK prints the decision date AND the board-decision number in the title:
 *
 *   "(12.03.2026 - 11428) Siemens Finansman A.Ş.'ye faaliyet izni ... Kurul Kararı"
 *     └ decided        └ no.
 *
 * We store `published_at` = the day we scraped it, which lags the decision by a
 * mean of 309 days (worst: 629). Sorting the archive by publication therefore
 * presents a 2024 decision as 2026 news. Parse the real date out of the title.
 *
 * Only ~33 of 603 BDDK titles carry the prefix; the rest return null and fall
 * back to the publication date, marked as such in the UI.
 */
const BOARD_TITLE_RE = /^\((\d{2})\.(\d{2})\.(\d{4})\s*[-–]\s*(\d+)\)\s*(.*)$/;

// The Gazette's title for the same decision:
//   "Bankacılık Düzenleme ve Denetleme Kurulunun 26/02/2026 Tarihli ve 11424 Sayılı Kararı"
const GAZETTE_BOARD_RE = /Denetleme Kurulunun\s+(\d{2})\/(\d{2})\/(\d{4})\s+Tarihli ve\s+(\d+)\s+Sayılı Kararı\s*(.*)$/u;

export function parseBoardDecision(title: string): BoardDecision | null {
  const m = BOARD_TITLE_RE.exec(title.trim()) ?? GAZETTE_BOARD_RE.exec(title.trim());
  if (!m) return null;
  const [, dd, mm, yyyy, no, subject] = m;
  const month = Number(mm);
  const day = Number(dd);
  if (month < 1 || month > 12 || day < 1 || day > 31) return null;
  return {
    decidedAt: `${yyyy}-${mm}-${dd}`,
    decisionNo: Number(no),
    subject: subject.trim(),
  };
}

// ─────────────────────────────────────────────────────────── classification

// Ordered, first match wins. Every pattern below was written against the real
// feed, and the NOISE list is a regression set: an SSL certificate, a journal
// issue, a Hong Kong memorandum and the results of a cleaning-staff recruitment
// exam were all being counted as "regulatory instruments" by the page this
// replaces.
//
// NOISE is tested BEFORE the rule patterns, because Turkish announcement titles
// are promiscuous: "Makro İhtiyati Önlemlere İlişkin Basın Duyurusu" is a rule,
// but "BDDK Altıncı Stratejik Planı Hakkında Basın Açıklaması" is not, and both
// end in the same words.
const RATE_RE = /press release on interest rates/i;

const NOISE_RE =
  // TCMB housekeeping and comms
  /certificate|memorandum of understanding|general assembly|meeting of the (?:council|financial stability)|briefing|obituary|appoint|summary of the monetary policy committee|inflation report|banknote|survey|website|data delivery|external debt|balance of payments|working paper|conference|seminar|award/i;

const NOISE_TR_RE =
  // BDDK housekeeping: journals, annual reports, statistics, staff exams,
  // strategic plans, fraud warnings — none of which change a rule.
  /dergi|faaliyet raporu|bülten|istatistik|temel göstergeler|stratejik plan|sınav|personel alımı|işçi|dolandırıcılık|etkinlik|çalıştay|anma|atama/i;

// A rule CHANGES A BINDING PARAMETER. Turkish and English both, because BDDK
// writes in Turkish and TCMB in English, and the regime is one regime.
const RULE_RE =
  /macroprudential|reserve requirement|required reserves|securities maintenance|liquidity management|forward selling|rediscount|remuneration of required reserves/i;

const RULE_TR_RE =
  /makro ?ihtiyati|yeniden yapılandırıl|kredi kartı|ihtiyaç kredi|taksit|azami (?:faiz|oran|vade)|limit|sınır|yönetmelik|tebliğ|değişiklik yapılmasına/i;

const BOARD_RE = /kurul karar|faaliyet izni|kuruluş izni|kurulmasına izin|iptaline ilişkin/i;

// TCMB's TURKISH titles — matched on `trLower` text. Kept apart from the BDDK
// lists above, which were tuned on BDDK's own titles: "limit" or "sınır" is a
// rule there, but a TCMB title about raising FAST transaction limits is a
// payment-system notice, and the English title never matched as a rule.
const TCMB_RATE_TR = /^faiz oranlarına ilişkin basın duyurusu$/;
const TCMB_SUMMARY_TR = /para politikası kurulu toplantı özeti/;
const TCMB_NOISE_TR =
  /sertifika|mutabakat|genel kurul|toplantısına ilişkin|bilgilendirme toplantı|vefat|taziye|atanma|atama|enflasyon raporu|banknot|anket|internet sitesi|veri dağıtım|dış borç|ödemeler dengesi|çalışma tebliğ|konferans|seminer|ödül|yarışma|dergi/;
const TCMB_RULE_TR =
  /makro ?ihtiyati|zorunlu karşılık|menkul kıymet tesis|likidite yönetim|vadeli döviz satım|reeskont|fast sistemi/;

/**
 * rate | rule | board = an instrument (it changes something a bank must obey).
 * other = comms and housekeeping (the SSL cert, the journal, the staff exam).
 * unclassified = we do not recognise it — COUNTED AND PRINTED, never quietly
 * folded into "not regulation". An unrecognised release might be a rule; the
 * page says how many it could not place rather than pretending to know.
 */
export function classifyInstrument(
  item: Pick<NewsItem, "source" | "title"> & { body_text?: string | null; category?: string | null },
): InstrumentKind {
  const t = item.title;
  if (item.source === "resmigazete") return GAZETTE_KIND[item.category ?? ""] ?? "unclassified";
  if (RATE_RE.test(t)) return "rate";

  // Turkish letters mark a Turkish title, except in the country's own name,
  // which TCMB's English titles carry too ("…of the Republic of Türkiye…").
  if (item.source === "tcmb" && /[çğıöşüİ]/i.test(t.replace(/türkiye/gi, ""))) {
    // TCMB in Turkish. Same decision tree as the English branch below.
    const tl = trLower(t.replace(/&rsquo;|&#39;/g, "’"));
    if (TCMB_RATE_TR.test(tl)) {
      // TCMB also titled two 2023 reference-rate notices "Faiz Oranlarına
      // İlişkin Basın Duyurusu"; only a release that states the policy rate is
      // a rate decision (the English titles told them apart).
      return parsePolicyRate(item.body_text) != null || item.body_text == null ? "rate" : "other";
    }
    if (TCMB_SUMMARY_TR.test(tl)) return parseGrowthCaps(item.body_text).length > 0 ? "rule" : "other";
    if (TCMB_NOISE_TR.test(tl) || NOISE_TR_RE.test(t)) return "other";
    if (TCMB_RULE_TR.test(tl)) return "rule";
    return "unclassified";
  }

  // The MPC Summary reads like comms — "a summary of a decision already made" —
  // and was classified as such. But it is 8,000 characters, and it is the ONLY
  // document that states the 8-week loan growth limits in machine-readable prose:
  // the macroprudential release that sets them ships no table at all. A document
  // carrying binding parameters no other release exposes is not comms.
  if (/summary of the monetary policy committee/i.test(t) && parseGrowthCaps(item.body_text).length > 0) {
    return "rule";
  }

  if (NOISE_RE.test(t) || NOISE_TR_RE.test(t)) return "other";
  if (RULE_RE.test(t) || RULE_TR_RE.test(t)) return "rule";
  if (BOARD_RE.test(t)) return "board";
  return "unclassified";
}

// ─────────────────────────────────────────────────────────── corridor

/**
 * The MPC release states the corridor in one regular sentence, in both the
 * "hold" and the "change" phrasings:
 *
 *   "...decided to keep the policy rate (the one-week repo auction rate) at 37 percent."
 *   "...to reduce the policy rate (the one-week repo auction rate) from 38 percent to 37 percent."
 *   "The Committee has also maintained the Central Bank overnight lending rate and the
 *    overnight borrowing rate at 40 percent and 35.5 percent, respectively."
 *
 * 48 of 48 releases since 2022 parse. A phrasing we do not match returns null,
 * and the caller prints "not stated in the last release" — never the previous
 * value dressed up as current.
 */
// Two phrasings, and the order matters: "from 39.5 percent TO 38 percent" must
// yield the NEW rate, so the "to" form is tried first and the "at" form is the
// fallback for holds ("keep the policy rate … at 37 percent").
//
// Do NOT bound these with [^.] to keep them inside one sentence: a rate like
// "39.5" contains a full stop, so [^.] stops dead at the decimal and silently
// drops every decision whose OLD rate had a decimal — 8 of 48, including five
// of the cycle's largest moves. Bound by line and by length instead.
const POLICY_TO_RE = /policy rate\b[^\n]{0,200}?\bto\s+([\d.]+)\s*percent/i;
const POLICY_AT_RE = /policy rate\b[^\n]{0,200}?\b(?:constant\s+)?at\s+([\d.]+)\s*percent/i;
const OVERNIGHT_RE =
  /overnight lending rate and (?:the )?overnight borrowing rate\s+(?:at|to)\s+([\d.]+)\s*percent and\s+([\d.]+)\s*percent/i;

// Turkish, one sentence for every decision since 2022:
//   "…politika faizi olan bir hafta vadeli repo ihale faiz oranının yüzde 36’da sabit tutulmasına…"
//   "…oranının yüzde 37’den yüzde 36’ya indirilmesine…" / "…yüzde 45’ten yüzde 50 düzeyine yükseltilmesine…"
// The optional second "yüzde" is the NEW rate; a hold states one.
// The interim meeting of 20 March 2025 writes the accusative ("oranını … sabit tutmuştur").
const POLICY_TR_RE = new RegExp(
  String.raw`politika faizi olan bir hafta vadeli repo ihale faiz oranın(?:ın|ı)\s+yüzde\s+${N}${SFX}(?:\s+yüzde\s+${N})?`,
  "u",
);
//   "…gecelik vadede borç verme faiz oranını yüzde 39’da, gecelik vadede borçlanma faiz oranını ise yüzde 34,5’te sabit tutmuştur."
//   "…borç verme faiz oranını yüzde 40’tan yüzde 39’a, … borçlanma faiz oranını ise yüzde 35,5’ten yüzde 34,5’e indirmiştir."
const OVERNIGHT_TR_RE = new RegExp(
  String.raw`borç verme faiz oranını\s+yüzde\s+${N}${SFX}(?:\s+yüzde\s+${N}${SFX})?[^\n]{0,60}?borçlanma faiz oranını(?:\s+ise)?\s+yüzde\s+${N}${SFX}(?:\s+yüzde\s+${N})?`,
  "u",
);

export function parsePolicyRate(body: string | null | undefined): number | null {
  if (!body) return null;
  const tr = POLICY_TR_RE.exec(trLower(body));
  if (tr) return trNum(tr[2] ?? tr[1]);
  const m = POLICY_TO_RE.exec(body) ?? POLICY_AT_RE.exec(body);
  return m ? Number(m[1]) : null;
}

export function parseOvernight(
  body: string | null | undefined,
): { lending: number; borrowing: number } | null {
  if (!body) return null;
  const tr = OVERNIGHT_TR_RE.exec(trLower(body));
  if (tr) return { lending: trNum(tr[2] ?? tr[1]), borrowing: trNum(tr[4] ?? tr[3]) };
  const m = OVERNIGHT_RE.exec(body);
  return m ? { lending: Number(m[1]), borrowing: Number(m[2]) } : null;
}

/** The corridor as set by the most recent rate decision we can parse. */
export function deriveCorridor(items: NewsItem[]): Corridor | null {
  const rates = items
    .filter((it) => classifyInstrument(it) === "rate")
    .sort((a, b) => b.published_at.localeCompare(a.published_at));
  for (const it of rates) {
    const policy = parsePolicyRate(it.body_text);
    if (policy == null) continue;
    const on = parseOvernight(it.body_text);
    return {
      policy,
      lending: on?.lending ?? null,
      borrowing: on?.borrowing ?? null,
      decidedAt: it.published_at.slice(0, 10),
      url: it.url,
    };
  }
  return null;
}

/**
 * The whole rate cycle, reconstructed from the releases: 14% → 8.5% (Feb 2023)
 * → 50% (Mar 2024) → 37%. 48 decisions, 24 of them changes. The page has stored
 * every one of these for four years and never drawn a line.
 */
export function derivePolicyPath(items: NewsItem[]): PolicyPoint[] {
  return items
    .filter((it) => classifyInstrument(it) === "rate")
    .map((it) => ({ date: it.published_at.slice(0, 10), rate: parsePolicyRate(it.body_text) }))
    .filter((p): p is PolicyPoint => p.rate != null)
    .sort((a, b) => a.date.localeCompare(b.date));
}

/** Points where the rate actually moved (the path is a step function). */
export function rateChanges(path: PolicyPoint[]): PolicyPoint[] {
  return path.filter((p, i) => i === 0 || p.rate !== path[i - 1].rate);
}

/** Consecutive meetings at the current rate, not counting the one that set it. */
export function meetingsHeld(path: PolicyPoint[]): number {
  if (path.length === 0) return 0;
  const now = path[path.length - 1].rate;
  let n = 0;
  for (let i = path.length - 1; i > 0; i--) {
    if (path[i].rate !== now) break;
    if (path[i - 1].rate !== now) break; // path[i] is the change itself
    n++;
  }
  return n;
}

// ─────────────────────────────────────────────────────────── reserve ratios

// The scraper converts the release's <table> to a Markdown pipe table
// (src/news/_htmltext.py). When TCMB ships one, it looks like:
//
//   | Foreign currency deposits… | Previous Ratio | New Ratio |
//   | --- | --- | --- |
//   | Demand deposits … up to 1 month | 30% | 32% |
//
// When TCMB does NOT ship one — which is the common case — there is nothing to
// parse, and the release becomes an `unreadRule`.
const PCT_RE = /(-?[\d.,]+)\s*%/;
// Turkish prints the sign first: "%30", "%3,5". A range ("%22-28") is not one
// ratio and reads as null, as the English "22-28%" effectively did.
const PCT_TR_RE = /^%\s*(\d+(?:,\d+)?)$/;

function pct(cell: string): number | null {
  const tr = PCT_TR_RE.exec(cell.trim());
  if (tr) return trNum(tr[1]);
  const m = PCT_RE.exec(cell);
  if (!m) return null;
  const v = Number(m[1].replace(",", "."));
  return Number.isFinite(v) ? v : null;
}

export function parseReserveChanges(body: string | null | undefined): ReserveChange[] {
  if (!body) return [];
  const out: ReserveChange[] = [];
  for (const block of body.split(/\n{2,}/)) {
    const lines = block.trim().split("\n");
    if (lines.length < 3 || !lines.every((l) => l.trim().startsWith("|"))) continue;
    const headerCells = lines[0]
      .trim()
      .replace(/^\||\|$/g, "")
      .split("|")
      .map((c) => c.trim());
    const header = trLower(lines[0]);
    const english = header.includes("previous") && header.includes("new");
    // Turkish heads its loan-growth-cap table "Önceki Oran | Yeni Oran" too
    // (English says "Former Ratio" there), so a cap table is told apart by its
    // own first cell — it is read by parseCapChanges, not as reserve ratios.
    const turkish = header.includes("önceki") && header.includes("yeni") && !header.includes("büyüme sınır");
    if (!english && !turkish) continue;
    const group = headerCells[0] ?? "";
    for (const line of lines.slice(2)) {
      const cells = line
        .trim()
        .replace(/^\||\|$/g, "")
        .split("|")
        .map((c) => c.trim());
      if (cells.length < 3) continue;
      const prev = pct(cells[1]);
      const next = pct(cells[2]);
      if (prev == null || next == null) continue;
      out.push({ label: cells[0], group, prev, next });
    }
  }
  return out;
}

/**
 * "The additional Turkish lira reserve requirement ratio for FX deposits…,
 *  which was introduced in 2023 and is currently applied at 2.5%, has been
 *  terminated."
 *
 * A rule ending is a rule change. The label is the subject up to the first
 * subordinate clause — otherwise it swallows the whole sentence and prints a
 * paragraph where a cell label belongs.
 */
const TERMINATED_RE = /([^.\n]*?)\s*(?:,?\s*which (?:was|is)[^,]*)?,?\s*(?:is |are )?currently applied at\s+([\d.]+)\s*%[^.]*?has been terminated/gi;

// "…mevcut durumda yüzde 2,5 oranında uygulanan döviz cinsinden mevduat/katılım
//  fonu için Türk lirası cinsinden ilave zorunlu karşılık tesisi uygulaması
//  yürürlükten kaldırılmıştır." Turkish puts the subject AFTER the ratio.
const TERMINATED_TR_RE = new RegExp(
  String.raw`yüzde\s+${N}\s+oranında uygulanan\s+([^.\n]{3,200}?)\s+yürürlükten kaldırıl`,
  "gu",
);

export function parseTerminated(body: string | null | undefined): { label: string; was: number }[] {
  if (!body) return [];
  const out: { label: string; was: number }[] = [];
  for (const m of trLower(body).matchAll(TERMINATED_TR_RE)) {
    out.push({ label: m[2].trim() || "Reserve requirement", was: trNum(m[1]) });
  }
  for (const m of body.matchAll(TERMINATED_RE)) {
    const label = m[1]
      .replace(/^[-\s]+/, "")
      .replace(/,.*$/, "") // drop everything after the first comma — that is prose
      .trim();
    out.push({ label: label || "Reserve requirement", was: Number(m[2]) });
  }
  return out;
}

/**
 * "The reserve requirements according to new ratios will be maintained on July 17, 2026."
 * The binding date is stated in prose, not held in a column. Most releases state
 * none — those return null and the UI says so rather than inventing one.
 */
const MONTHS: Record<string, string> = {
  january: "01", february: "02", march: "03", april: "04", may: "05", june: "06",
  july: "07", august: "08", september: "09", october: "10", november: "11", december: "12",
};
const BINDS_RE =
  /(?:maintained on|enter into force on|effective (?:as of|from)|applied (?:as of|from))\s+([A-Za-z]+)\s+(\d{1,2}),?\s+(\d{4})/i;

// "Yeni oranlar üzerinden zorunlu karşılık tesisi 17 Temmuz 2026 tarihinde yapılacaktır."
// "Yeni oranlar üzerinden tesis 16 Ocak 2026 tarihinde yapılacaktır."
// "…zorunlu karşılıklar 27 Eylül 2024 tarihinde tesis edilecektir."
const BINDS_TR_RE =
  /(?:tesis(?:i)?\s+(\d{1,2})\s+(\p{L}+)\s+(\d{4})\s+tarihinde\s+yapılacak|zorunlu karşılıklar\s+(\d{1,2})\s+(\p{L}+)\s+(\d{4})\s+tarihinde\s+tesis edilecek)/u;

export function parseBindingDate(body: string | null | undefined): string | null {
  if (!body) return null;
  const tr = BINDS_TR_RE.exec(trLower(body));
  if (tr) {
    const [d, mon, y] = tr[1] ? [tr[1], tr[2], tr[3]] : [tr[4], tr[5], tr[6]];
    if (TR_MONTHS[mon]) return `${y}-${TR_MONTHS[mon]}-${String(Number(d)).padStart(2, "0")}`;
  }
  const m = BINDS_RE.exec(body);
  if (!m) return null;
  const mm = MONTHS[m[1].toLowerCase()];
  if (!mm) return null;
  return `${m[3]}-${mm}-${String(Number(m[2])).padStart(2, "0")}`;
}

/** The reserve regime as set by the most recent macropru release we can parse. */
export function deriveReserves(items: NewsItem[]): ReserveState | null {
  const rules = items
    .filter((it) => classifyInstrument(it) === "rule")
    .sort((a, b) => b.published_at.localeCompare(a.published_at));
  for (const it of rules) {
    const changes = parseReserveChanges(it.body_text);
    const terminated = parseTerminated(it.body_text);
    if (changes.length === 0 && terminated.length === 0) continue;
    return {
      changes,
      terminated,
      bindsOn: parseBindingDate(it.body_text),
      decidedAt: it.published_at.slice(0, 10),
      url: it.url,
    };
  }
  return null;
}

/**
 * Rules we classified but could not read. This is the honesty counter: the
 * 23 May 2026 release sets credit "Growth Limits (For Eight Weeks)" and we hold
 * 342 characters of it — the heading, then the footer. A band that omits it
 * silently is worse than the feed-counting page it replaces.
 *
 * Scoped to the last `days` so it describes the regime now, not 2022.
 */
export function unreadRules(items: NewsItem[], anchor: string, days = 365): UnreadRule[] {
  const cutoff = Date.parse(anchor) - days * 86_400_000;
  return items
    .filter((it) => classifyInstrument(it) === "rule")
    .filter((it) => {
      const t = Date.parse(it.published_at);
      return Number.isFinite(t) && t >= cutoff;
    })
    .filter(
      (it) =>
        parseReserveChanges(it.body_text).length === 0 && parseTerminated(it.body_text).length === 0,
    )
    .map((it) => ({
      title: it.title,
      publishedAt: it.published_at.slice(0, 10),
      url: it.url,
      bodyLength: it.body_text?.length ?? 0,
    }))
    .sort((a, b) => b.publishedAt.localeCompare(a.publishedAt));
}

// ─────────────────────────────────────────────────────────── the clock

/** Board decisions keyed on the date they were taken, with the publication lag. */
export function decisionLags(items: NewsItem[]): DecisionLagRow[] {
  const out: DecisionLagRow[] = [];
  for (const it of items) {
    if (it.source !== "bddk") continue;
    const d = parseBoardDecision(it.title);
    if (!d) continue;
    const pub = it.published_at.slice(0, 10);
    const lag = Math.round((Date.parse(pub) - Date.parse(d.decidedAt)) / 86_400_000);
    if (!Number.isFinite(lag)) continue;
    out.push({ ...d, publishedAt: pub, lagDays: lag });
  }
  return out.sort((a, b) => a.decidedAt.localeCompare(b.decidedAt));
}

// ─────────────────────────────────────────────────────────── licensing

/** Not every licence is the same licence, and the page must not say it is. */
export type LicenceKind = "operating" | "establishment" | "revocation";

export interface LicenceRow {
  decision: DecisionLagRow;
  /** The institution named in the decision. */
  institution: string;
  kind: LicenceKind;
  /** Ticker if we cover it; null if we do not. */
  ticker: string | null;
}

const LICENCE_RE = /faaliyet izni|kurulmasına izin|kuruluş izni/i;
const REVOKE_RE = /iptal/i;
const ESTABLISH_RE = /kurulmasına izin|kuruluş izni/i;

/**
 * BDDK licenses banks, leasing companies, factoring houses, asset managers,
 * financing companies and e-money issuers from the SAME numbered decision
 * sequence. A "licensed institution missing from `banks`" flag that does not
 * filter to banks therefore fires on Real Varlık Yönetim (an asset manager) and
 * Pratik Finansman (a financing company) — institutions that will never be in
 * the bank universe, because they are not banks. The flag becomes noise, which
 * is worse than no flag.
 */
const BANK_RE = /\bbanka|\bbank\b|katılım|katilim/i;
const NON_BANK_RE =
  /varlık yönetim|finansman|faktoring|finansal kiralama|elektronik para|ödeme hizmet|ödeme kuruluş|sigorta|aracı kurum|portföy|leasing/i;

/** Is the institution named in this decision a BANK (not a leasing/e-money/AMC)? */
export function isBankInstitution(name: string): boolean {
  return BANK_RE.test(name) && !NON_BANK_RE.test(name);
}

/** "Enpara Bank A.Ş.'ye faaliyet izni verilmesine ilişkin Kurul Kararı" → "Enpara Bank" */
export function institutionOf(subject: string): string {
  const m = /^(.*?)\s*A\.?Ş\.?/i.exec(subject);
  return (m ? m[1] : subject.split(/\s+/).slice(0, 4).join(" ")).trim();
}

/** Fold Turkish casing so "İKTİSAT" matches "iktisat". */
function fold(s: string): string {
  return s
    .replace(/İ/g, "i")
    .replace(/I/g, "ı")
    .toLocaleLowerCase("tr")
    .replace(/[^a-zçğıöşü ]/g, " ")
    .replace(/\s+/g, " ")
    .trim();
}

// Words that appear in almost every Turkish bank's name and therefore identify
// nobody. Matching on substrings without stripping these is how "İş Bankası"
// (→ "bankası") comes to "match" Marin Yatırım Bankası, Adil Katılım Bankası
// and Aytemiz Yatırım Bankası — three banks it has nothing to do with.
const NAME_STOPWORDS = new Set([
  "bank", "bankasi", "bankası", "bankas", "banka", "katilim", "katılım",
  "yatirim", "yatırım", "finans", "finansman", "as", "aş", "a", "ş", "ve",
  "turkiye", "türkiye", "t", "anonim", "sirketi", "şirketi",
]);

/** The identifying tokens of a name — what is left once the boilerplate goes. */
function core(name: string): string[] {
  return fold(name)
    .split(" ")
    .filter((w) => w.length > 1 && !NAME_STOPWORDS.has(w));
}

/**
 * Licensing decisions, matched against the bank universe.
 *
 * The register is a LEAD INDICATOR: it named Enpara, Colendi and Ziraat Dinamik
 * 491–568 days before we onboarded them by hand. Crucially the match works on
 * an institution we have never seen — an *unmatched* name is the signal, so no
 * alias file needs updating first.
 *
 * Two states, not one. `licensed ∧ ticker ∉ banks` alone would false-alarm on
 * FUPS Bank, which is absent deliberately (licensed Oct-2024, zero reports
 * filed). The caller separates "covered" from "not covered" and says which.
 */
export function licences(lags: DecisionLagRow[], banks: { ticker: string; name: string }[]): LicenceRow[] {
  const index = banks
    .map((b) => ({ ...b, core: core(b.name) }))
    .filter((b) => b.core.length > 0);

  return lags
    .filter((d) => LICENCE_RE.test(d.subject))
    .filter((d) => isBankInstitution(institutionOf(d.subject)))
    .map((decision) => {
      const institution = institutionOf(decision.subject);
      const kind: LicenceKind = REVOKE_RE.test(decision.subject)
        ? "revocation"
        : ESTABLISH_RE.test(decision.subject)
          ? "establishment"
          : "operating";
      const key = core(institution);

      // Every identifying token of the bank must appear in the institution's
      // name. Where several banks qualify ("Ziraat" ⊂ "Ziraat Dinamik"), the
      // most specific wins — otherwise Ziraat Bankası would claim Ziraat
      // Dinamik's licence.
      const hit =
        key.length > 0
          ? index
              .filter((b) => b.core.every((w) => key.includes(w)))
              .sort((a, b) => b.core.length - a.core.length)[0]
          : undefined;

      return { decision, institution, kind, ticker: hit?.ticker ?? null };
    })
    .sort((a, b) => b.decision.lagDays - a.decision.lagDays);
}

// ─────────────────────────────────────────────────────────── queries

/**
 * TCMB + BDDK with bodies — the instruments themselves.
 *
 * Fetched PER SOURCE, deliberately. A flat `ORDER BY published_at DESC LIMIT n`
 * looks equivalent and is not: BDDK dumped 29 board decisions into a two-week
 * window in March 2026, and that batch crowds TCMB out of the window — which
 * silently truncated the rate path from 48 decisions to 38 and lost five years
 * of the cycle. The composition of the window must not depend on how the
 * regulator happens to batch its publishing.
 */
export async function regulationFeed(tcmbLimit = 300, bddkLimit = 260, gazetteLimit = 160): Promise<NewsItem[]> {
  const cols = `n.source, n.external_id, n.published_at, n.ticker, n.category, n.title, n.summary, n.url, n.language, n.body_text, t.title AS title_en`;
  // English titles ride along for the English page only (display text; the
  // parsers below read `title` and `body_text`, the Turkish original).
  const from = `news_items n LEFT JOIN news_item_translations t
      ON t.source = n.source AND t.external_id = n.external_id AND t.language = 'en'`;
  const rows = await cachedAll<NewsItem>(
    `SELECT * FROM (SELECT ${cols} FROM ${from} WHERE n.source = 'tcmb' ORDER BY n.published_at DESC LIMIT ?)
     UNION ALL
     SELECT * FROM (SELECT ${cols} FROM ${from} WHERE n.source = 'bddk' ORDER BY n.published_at DESC LIMIT ?)
     UNION ALL
     SELECT * FROM (SELECT ${cols} FROM ${from} WHERE n.source = 'resmigazete' ORDER BY n.published_at DESC LIMIT ?)`,
    [tcmbLimit, bddkLimit, gazetteLimit],
  );
  return dedupeGazetteBoard(rows).sort((a, b) => b.published_at.localeCompare(a.published_at));
}

/**
 * A BDDK board decision can arrive twice: on BDDK's own list and in the
 * Gazette. BDDK's copy wins (it carries the body the page reads); the Gazette
 * copy stays only for a decision BDDK has not listed.
 */
export function dedupeGazetteBoard<T extends Pick<NewsItem, "source" | "title" | "category">>(rows: T[]): T[] {
  const bddkNos = new Set(
    rows.filter((r) => r.source === "bddk").map((r) => parseBoardDecision(r.title)?.decisionNo).filter((n) => n != null),
  );
  return rows.filter((r) => {
    if (r.source !== "resmigazete" || r.category !== "bddk_board") return true;
    const no = parseBoardDecision(r.title)?.decisionNo;
    return no == null || !bddkNos.has(no);
  });
}

/**
 * The policy rate as an independent series. The boldest figure on the page does
 * not rest on one regex: EVDS is the value, the press release is the citation,
 * and the two are reconciled (they agree at 37%).
 */
export async function policyRateFromEvds(): Promise<{ date: string; value: number } | null> {
  const rows = await cachedAll<{ period_date: string; value: number }>(
    `SELECT period_date, value
       FROM evds_series
      WHERE code = 'TP.PY.P02.1H' AND value IS NOT NULL
      ORDER BY period_date DESC
      LIMIT 1`,
  );
  const r = rows[0];
  return r ? { date: r.period_date.slice(0, 10), value: r.value } : null;
}

export async function bankNames(): Promise<{ ticker: string; name: string }[]> {
  return cachedAll<{ ticker: string; name: string }>(`SELECT ticker, name FROM banks`);
}

// ─────────────────────────────────────────────────────────── loan growth caps

export interface GrowthCap {
  label: string;
  prev: number;
  next: number;
  /** The caps this row stands for (two when general-purpose and vehicle merge). */
  keys?: CapKey[];
  /** The day the value in force was set. */
  since?: string;
}

export interface GrowthCaps {
  caps: GrowthCap[];
  decidedAt: string;
  url: string;
  title: string;
}

/**
 * The 8-week loan growth limits.
 *
 * These were long treated here as unreadable: the macroprudential release that
 * SETS them ships no table (we hold 342 characters of the 23 May one). But the
 * MPC SUMMARY recaps them, in a document we already store in full, in one
 * regular sentence:
 *
 *   "growth limits imposed for eight-week periods were reduced from 4% to 3% in
 *    general purpose and vehicle loans extended to consumers, from 2% to 1% in
 *    overdraft account limits extended to consumers, from 5% to 4.5% in Turkish
 *    lira loans extended to SMEs, and from 3% to 2% in Turkish lira loans
 *    extended to non-SME enterprises."
 *
 * One regex gets all four. That summary is 8,000 characters and was classified
 * as "comms about a decision already made" — which is exactly what hid the caps.
 */
const CAP_CLAUSE_RE = /from\s+([\d.]+)%\s+to\s+([\d.]+)%\s+in\s+([^,.;]+)/gi;

/** "general purpose and vehicle loans extended to consumers" → "General-purpose & vehicle" */
function capLabel(raw: string): string {
  const s = raw.toLowerCase();
  if (/non-sme/.test(s)) return "TL loans to non-SMEs";
  if (/\bsme/.test(s)) return "TL loans to SMEs";
  if (/overdraft/.test(s)) return "Consumer overdraft";
  if (/general purpose/.test(s) && /vehicle/.test(s)) return "General-purpose & vehicle";
  if (/foreign currency/.test(s)) return "FX loans";
  const t = raw.trim().replace(/\s+/g, " ");
  return t.charAt(0).toUpperCase() + t.slice(1, 40);
}

// The MPC summary's Turkish run-on sentence, one clause per cap:
//   "…uygulanan büyüme sınırları; tüketicilere kullandırılan ihtiyaç kredileri ile
//    taşıt kredilerinde yüzde 4’ten yüzde 3’e, tüketicilere tahsis edilen kredili
//    mevduat hesabı limitlerinde yüzde 2’den yüzde 1’e, KOBİ’lere kullandırılan
//    Türk lirası kredilerde yüzde 5’ten yüzde 4,5’a, KOBİ dışı işletmelere
//    kullandırılan Türk lirası kredilerde yüzde 3’ten 2’ye indirilmiştir."
// The last clause drops its second "yüzde" — TCMB's own text, so it is optional.
const CAP_CLAUSE_TR_RE = new RegExp(String.raw`([^,;]{3,160}?)\s+yüzde\s+${N}['’]\p{L}+\s+(?:yüzde\s+)?${N}['’]\p{L}+`, "gu");

/** The cap a Turkish label names, as a CapKey list ("ihtiyaç … ile taşıt" is two). */
function capKeysTr(raw: string): CapKey[] {
  const s = trLower(raw);
  if (/kredili mevduat/.test(s)) return ["overdraft"];
  if (/kobi dışı/.test(s)) return ["nonsme"];
  if (/kobi/.test(s)) return ["sme"];
  if (/yabancı para|\byp\b|döviz/.test(s)) return ["fx"];
  const keys: CapKey[] = [];
  if (/ihtiyaç/.test(s)) keys.push("gpl");
  if (/taşıt/.test(s)) keys.push("vehicle");
  return keys;
}

const CAP_KEY_LABEL: Record<CapKey, string> = {
  gpl: "General-purpose", vehicle: "Vehicle", overdraft: "Consumer overdraft",
  sme: "TL loans to SMEs", nonsme: "TL loans to non-SMEs", fx: "FX loans",
};

function parseGrowthCapsTr(body: string): GrowthCap[] {
  const text = trLower(body);
  const at = text.search(/büyüme sınırları\s*[;:]/);
  if (at < 0) return [];
  const end = text.indexOf("\n\n", at);
  const para = text.slice(at, end > 0 ? end : at + 900);
  if (!/(?:indiril|düşürül|yükseltil|artırıl|belirlen|getiril)/.test(para)) return [];
  const out: GrowthCap[] = [];
  for (const c of para.slice(para.search(/[;:]/) + 1).matchAll(CAP_CLAUSE_TR_RE)) {
    const keys = capKeysTr(c[1]);
    if (keys.length === 0) continue;
    const label = keys.length === 2 ? "General-purpose & vehicle" : CAP_KEY_LABEL[keys[0]];
    out.push({ label, prev: trNum(c[2]), next: trNum(c[3]) });
  }
  return out;
}

export function parseGrowthCaps(body: string | null | undefined): GrowthCap[] {
  if (!body) return [];
  const tr = parseGrowthCapsTr(body);
  if (tr.length > 0) return tr;

  // Bound the search to the PARAGRAPH that announces the limits. An 8,000-char
  // summary is full of other "from x% to y%" prose (inflation, reserves,
  // commissions) and any of it would otherwise be read as a cap.
  //
  // Do NOT bound with [^.] to "stay in the sentence" — a cap of 4.5% contains a
  // full stop, so the match dies at the decimal and silently returns two caps
  // instead of four. That is the same trap that ate a third of the policy-rate
  // path; it is pinned by a test below.
  const at = body.search(/growth limits/i);
  if (at < 0) return [];
  const end = body.indexOf("\n\n", at);
  const para = body.slice(at, end > 0 ? end : at + 700);
  if (!/(?:reduced|increased|set|revised|introduced)/i.test(para)) return [];

  const out: GrowthCap[] = [];
  for (const c of para.matchAll(CAP_CLAUSE_RE)) {
    const prev = Number(c[1]);
    const next = Number(c[2]);
    if (!Number.isFinite(prev) || !Number.isFinite(next)) continue;
    out.push({ label: capLabel(c[3]), prev, next });
  }
  return out;
}

/**
 * The 8-week regime. TCMB moved loan growth from four-week to eight-week cycles
 * on 16 August 2025 (MPC summary, 18 September 2025). A cap stated before then
 * limits a different window and is not comparable, so the timeline starts here.
 */
export const CAP_REGIME_START = "2025-08-15";

export type CapKey = "gpl" | "vehicle" | "overdraft" | "sme" | "nonsme" | "fx";

export interface CapChange {
  key: CapKey;
  /** The ratio the instrument says it replaced; null when it introduces a cap. */
  prev: number | null;
  next: number;
  date: string;
  url: string;
  title: string;
}

export interface CapStep {
  from: string;
  value: number;
  url: string;
  title: string;
}

function capKey(raw: string): CapKey | null {
  const s = raw.toLowerCase();
  if (/overdraft/.test(s)) return "overdraft";
  if (/non-sme/.test(s)) return "nonsme";
  if (/\bsmes?\b/.test(s)) return "sme";
  if (/foreign currency|\bfx\b/.test(s)) return "fx";
  if (/general[- ]purpose/.test(s)) return "gpl";
  if (/vehicle/.test(s)) return "vehicle";
  return null;
}

const CAP_TABLE_ROW_RE = /^\|\s*([^|]+?)\s*\|\s*%?([\d.]+)\s*%?\s*\|\s*%?([\d.]+)\s*%?\s*\|/gm;
// "The growth limit for SME loans has been raised from 4.5% to 5%." A label never
// contains a full stop, but a ratio can (4.5%), so the label is bounded, not the ratio.
const CAP_FROM_TO_RE =
  /growth limit for ([^.;:]{3,120}?) (?:has been|have been|was|were) (?:raised|reduced|lowered|increased|cut|revised) from ([\d.]+)% to ([\d.]+)%/gi;
const CAP_TO_FROM_RE =
  /growth limit for ([^.;:]{3,120}?) (?:has been|have been|was|were) (?:raised|reduced|lowered|increased|cut|revised) to ([\d.]+)% from ([\d.]+)%/gi;
const CAP_INTRODUCED_RE =
  /growth limit of ([\d.]+)% (?:has been|was) introduced for ([^.;:]{3,120})/gi;

/**
 * Every cap change one TCMB document states, in any of the three shapes TCMB
 * uses: the press release's table, the press release's bullets, and the MPC
 * summary's run-on sentence. "General purpose and vehicle loans" is one clause
 * that sets two caps.
 */
// Turkish press-release shapes:
//   table  "| Büyüme Sınırları (Sekiz Haftalık) | Önceki Oran | Yeni Oran |" … "| … | %4 | %3 |"
//   prose  "KOBİ kredileri için yüzde 4,5 olan büyüme sınırı yüzde 5’e yükseltilmiştir."
//   prose  "KOBİ kredilerinin sekiz haftalık büyüme sınırı yüzde 4,5’ten yüzde 5’e yükseltilmiştir."
//   new    "…kredili mevduat hesabı limitlerine büyüme sınırı getirilerek sekiz haftalık
//           dönemler için büyüme sınırı yüzde 2 olarak belirlenmiştir."
// A label is bounded by the clause (no comma), so a sentence that lists
// exemptions first does not lend its other loan types to the cap.
const CAP_TABLE_ROW_TR_RE = /^\|\s*([^|]+?)\s*\|\s*%\s*(\d+(?:,\d+)?)\s*\|\s*%\s*(\d+(?:,\d+)?)\s*\|/gm;
// Before the 8-week regime the cap was monthly ("yüzde 1,5 olan aylık büyüme sınırı").
const CAP_OLAN_TR_RE = new RegExp(
  String.raw`([^.,;:\n]{3,140}?)\s+yüzde\s+${N}\s+olan\s+(?:sekiz haftalık\s+|aylık\s+)?büyüme sınırı\s+yüzde\s+${N}['’]\p{L}*\s+(?:yükseltil|düşürül|indiril|artırıl)`,
  "gu",
);
const CAP_FROM_TO_TR_RE = new RegExp(
  String.raw`([^.,;:\n]{3,140}?)\s+büyüme sınırı\s+yüzde\s+${N}['’]\p{L}+\s+yüzde\s+${N}['’]\p{L}*\s+(?:yükseltil|düşürül|indiril|artırıl)`,
  "gu",
);
const CAP_INTRODUCED_TR_RE = new RegExp(
  String.raw`([^.,;:\n]{3,160}?)\s+büyüme sınırı getiril[^.;\n]{0,80}?yüzde\s+${N}`,
  "gu",
);

export function parseCapChanges(item: Pick<NewsItem, "published_at" | "url" | "title" | "body_text">): CapChange[] {
  const body = item.body_text;
  if (body && /büyüme sınır/.test(trLower(body))) return parseCapChangesTr(item, body);
  if (!body || !/growth limit/i.test(body)) return [];
  const date = item.published_at.slice(0, 10);
  const out: CapChange[] = [];
  const push = (label: string, prev: number | null, next: number) => {
    if (!Number.isFinite(next) || (prev != null && !Number.isFinite(prev))) return;
    const s = label.toLowerCase();
    const keys: CapKey[] =
      /general[- ]purpose/.test(s) && /vehicle/.test(s) ? ["gpl", "vehicle"] : [capKey(label)].filter((k): k is CapKey => k != null);
    for (const key of keys) {
      if (out.some((c) => c.key === key)) continue;
      out.push({ key, prev, next, date, url: item.url, title: item.title });
    }
  };

  if (/growth limits?\s*\(for eight weeks\)/i.test(body)) {
    for (const m of body.matchAll(CAP_TABLE_ROW_RE)) push(m[1], Number(m[2]), Number(m[3]));
  }
  for (const m of body.matchAll(CAP_FROM_TO_RE)) push(m[1], Number(m[2]), Number(m[3]));
  for (const m of body.matchAll(CAP_TO_FROM_RE)) push(m[1], Number(m[3]), Number(m[2]));
  for (const m of body.matchAll(CAP_INTRODUCED_RE)) push(m[2], null, Number(m[1]));
  for (const c of parseGrowthCaps(body)) {
    // The summary's clause form reuses the existing, regression-tested reader.
    const s = c.label;
    if (s === "General-purpose & vehicle") {
      push("general purpose and vehicle loans", c.prev, c.next);
    } else {
      const key = s === "TL loans to non-SMEs" ? "non-SME" : s === "TL loans to SMEs" ? "SMEs" : s === "Consumer overdraft" ? "overdraft" : s === "FX loans" ? "foreign currency" : s;
      push(key, c.prev, c.next);
    }
  }
  return out;
}

function parseCapChangesTr(item: Pick<NewsItem, "published_at" | "url" | "title">, body: string): CapChange[] {
  const date = item.published_at.slice(0, 10);
  const text = trLower(body);
  const out: CapChange[] = [];
  const push = (label: string, prev: number | null, next: number) => {
    if (!Number.isFinite(next) || (prev != null && !Number.isFinite(prev))) return;
    for (const key of capKeysTr(label)) {
      if (out.some((c) => c.key === key)) continue;
      out.push({ key, prev, next, date, url: item.url, title: item.title });
    }
  };
  if (/büyüme sınırları\s*\(sekiz haftalık\)/.test(text)) {
    for (const m of text.matchAll(CAP_TABLE_ROW_TR_RE)) push(m[1], trNum(m[2]), trNum(m[3]));
  }
  for (const m of text.matchAll(CAP_OLAN_TR_RE)) push(m[1], trNum(m[2]), trNum(m[3]));
  for (const m of text.matchAll(CAP_FROM_TO_TR_RE)) push(m[1], trNum(m[2]), trNum(m[3]));
  for (const m of text.matchAll(CAP_INTRODUCED_TR_RE)) push(m[1], null, trNum(m[2]));
  for (const c of parseGrowthCapsTr(body)) {
    const keys: CapKey[] = c.label === "General-purpose & vehicle"
      ? ["gpl", "vehicle"]
      : (Object.keys(CAP_KEY_LABEL) as CapKey[]).filter((k) => CAP_KEY_LABEL[k] === c.label);
    for (const key of keys) {
      if (out.some((o) => o.key === key)) continue;
      out.push({ key, prev: c.prev, next: c.next, date, url: item.url, title: item.title });
    }
  }
  return out;
}

/**
 * Cap changes in the 8-week regime, oldest first. An MPC summary restates the
 * press release weeks later; a change already stated in the previous 60 days is
 * the same decision, not a new one, and keeps the earlier (decision) date.
 */
export function capChanges(items: NewsItem[]): CapChange[] {
  const docs = items
    .filter((it) => it.source === "tcmb" && it.published_at.slice(0, 10) >= CAP_REGIME_START)
    .sort((a, b) => a.published_at.localeCompare(b.published_at));
  const out: CapChange[] = [];
  for (const it of docs) {
    for (const c of parseCapChanges(it)) {
      const dup = out.some(
        (o) =>
          o.key === c.key &&
          o.next === c.next &&
          (o.prev === c.prev || c.prev == null || o.prev == null) &&
          Date.parse(c.date) - Date.parse(o.date) <= 60 * 86_400_000,
      );
      if (!dup) out.push(c);
    }
  }
  return out;
}

/**
 * Each cap as a step function from the regime start. Before a cap's first
 * change in the regime, it stood at the "former ratio" that change states.
 */
export function capTimelines(changes: CapChange[]): Map<CapKey, CapStep[]> {
  const out = new Map<CapKey, CapStep[]>();
  for (const c of changes) {
    const steps = out.get(c.key) ?? [];
    if (steps.length === 0 && c.prev != null && c.date > CAP_REGIME_START) {
      steps.push({ from: CAP_REGIME_START, value: c.prev, url: c.url, title: c.title });
    }
    steps.push({ from: c.date, value: c.next, url: c.url, title: c.title });
    out.set(c.key, steps);
  }
  return out;
}

export function capAt(steps: CapStep[] | undefined, date: string): number | null {
  if (!steps) return null;
  let v: number | null = null;
  for (const s of steps) if (s.from <= date) v = s.value;
  return v;
}

const CAP_LABEL: Record<CapKey, string> = {
  gpl: "General-purpose",
  vehicle: "Vehicle",
  overdraft: "Consumer overdraft",
  sme: "TL loans to SMEs",
  nonsme: "TL loans to non-SMEs",
  fx: "FX loans",
};

/**
 * The caps in force, each with the ratio it replaced, read from every TCMB
 * document since the 8-week regime began. Reading only the latest document that
 * restates all of them went stale the day TCMB published a change as a table:
 * the November 2026 release raised four caps and the page kept June's.
 */
export function deriveGrowthCaps(items: NewsItem[]): GrowthCaps | null {
  const changes = capChanges(items);
  if (changes.length === 0) return null;
  const timelines = capTimelines(changes);
  const caps: GrowthCap[] = [];
  const order: CapKey[] = ["gpl", "vehicle", "overdraft", "sme", "nonsme", "fx"];
  const current = (k: CapKey) => {
    const steps = timelines.get(k);
    if (!steps || steps.length === 0) return null;
    const last = steps[steps.length - 1];
    const prevStep = steps.length > 1 ? steps[steps.length - 2] : null;
    const change = [...changes].reverse().find((c) => c.key === k);
    return { next: last.value, prev: prevStep?.value ?? change?.prev ?? last.value, since: last.from };
  };
  const gpl = current("gpl");
  const veh = current("vehicle");
  const merged = gpl && veh && gpl.next === veh.next && gpl.prev === veh.prev;
  for (const k of order) {
    const c = current(k);
    if (!c) continue;
    if (merged && k === "vehicle") continue;
    caps.push({
      label: merged && k === "gpl" ? "General-purpose & vehicle" : CAP_LABEL[k],
      prev: c.prev,
      next: c.next,
      keys: merged && k === "gpl" ? ["gpl", "vehicle"] : [k],
      since: c.since,
    });
  }
  const latest = changes[changes.length - 1];
  return { caps, decidedAt: latest.date, url: latest.url, title: latest.title };
}

// ─────────────────────────────────────────────────────────── cap tracker

export type CapTrackCode = "gplveh" | "sme" | "nonsme" | "fx";

export interface CapTracker {
  data: { period: string; bank_type_code: CapTrackCode; value: number | null }[];
  limits: Record<CapTrackCode, { period: string; value: number | null }[]>;
  latest: string | null;
}

/**
 * Sector loan growth over eight weeks, set against each cap.
 *
 * Rolling: balance at week t over the print nearest 56 days earlier (±3 days,
 * for holiday-shifted weeks), paired by DATE.
 * TCMB counts fixed eight-week cycles bank by bank; the rolling sector figure is
 * the pace, not the compliance test. Commercial balances include the exempt
 * loans (export, investment, agriculture, tradesmen, KOSGEB, CGF), so those
 * panels can run above the line without any bank breaching it. Consumer
 * general-purpose and vehicle loans carry no such exemption.
 *
 * Weekly bulletin, sector (10001), TL column:
 *   general-purpose & vehicle = 1.0.6 İhtiyaç − 1.0.23 KMH (memo item inside İhtiyaç) + 1.0.5 Taşıt
 *   SMEs = 1.0.11 · non-SMEs = 1.0.12 − 1.0.11
 * FX loans = 1.0.1 FX column ÷ USD/TRY on the same date, so the lira's fall is not
 * read as growth (EUR loans still move with EUR/USD).
 * Overdraft is capped on LIMITS, which the bulletin does not publish; it is left out.
 */
export async function capTracker(items: NewsItem[]): Promise<CapTracker> {
  const empty: CapTracker = { data: [], limits: { gplveh: [], sme: [], nonsme: [], fx: [] }, latest: null };
  const since = new Date(Date.parse(CAP_REGIME_START) - 70 * 86_400_000).toISOString().slice(0, 10);
  const [rows, usd] = await Promise.all([
    cachedAll<{ period_date: string; item_id: string; currency: string; value: number | null }>(
      `SELECT period_date, item_id, currency, value
         FROM weekly_series
        WHERE bank_type_code = '10001'
          AND ((currency = 'TL' AND item_id IN ('1.0.5', '1.0.6', '1.0.23', '1.0.11', '1.0.12'))
            OR (currency = 'FX' AND item_id = '1.0.1'))
          AND period_date >= ?
        ORDER BY period_date`,
      [since],
    ),
    cachedAll<{ period_date: string; value: number | null }>(
      `SELECT period_date, value FROM evds_series
        WHERE code = 'TP.DK.USD.A' AND value IS NOT NULL AND period_date >= ?
        ORDER BY period_date`,
      [since],
    ),
  ]);
  if (rows.length === 0) return empty;

  const byDate = new Map<string, Map<string, number | null>>();
  for (const r of rows) {
    const d = r.period_date.slice(0, 10);
    if (!byDate.has(d)) byDate.set(d, new Map());
    byDate.get(d)!.set(`${r.item_id}:${r.currency}`, r.value);
  }
  const usdRows = usd.map((u) => ({ d: u.period_date.slice(0, 10), v: u.value as number }));
  // The rate on the bulletin's Friday, or the last published one within four days.
  const usdOn = (d: string): number | null => {
    let v: number | null = null;
    for (const u of usdRows) {
      if (u.d > d) break;
      if (Date.parse(d) - Date.parse(u.d) <= 4 * 86_400_000) v = u.v;
    }
    return v;
  };
  const level = (d: string, code: CapTrackCode): number | null => {
    const m = byDate.get(d);
    if (!m) return null;
    const g = (k: string) => m.get(k) ?? null;
    switch (code) {
      case "gplveh": {
        const a = g("1.0.6:TL"), b = g("1.0.23:TL"), c = g("1.0.5:TL");
        return a != null && b != null && c != null ? a - b + c : null;
      }
      case "sme":
        return g("1.0.11:TL");
      case "nonsme": {
        const a = g("1.0.12:TL"), b = g("1.0.11:TL");
        return a != null && b != null ? a - b : null;
      }
      case "fx": {
        const a = g("1.0.1:FX"), r = usdOn(d);
        return a != null && r != null && r > 0 ? a / r : null;
      }
    }
  };

  const timelines = capTimelines(capChanges(items));
  const capKeyOf: Record<CapTrackCode, CapKey> = { gplveh: "gpl", sme: "sme", nonsme: "nonsme", fx: "fx" };
  const codes: CapTrackCode[] = ["gplveh", "sme", "nonsme", "fx"];
  const allDates = [...byDate.keys()].sort();
  const dates = allDates.filter((d) => d >= CAP_REGIME_START);
  // Holidays move a print a day or two (2026-03-19, 04-30, 05-26), so the
  // base is the print nearest to 56 days back, within three days either way.
  const baseFor = (d: string): string | null => {
    const target = Date.parse(d) - 56 * 86_400_000;
    let best: string | null = null;
    let gap = 3.5 * 86_400_000;
    for (const c of allDates) {
      const g = Math.abs(Date.parse(c) - target);
      if (g < gap) { gap = g; best = c; }
    }
    return best;
  };
  const out = empty;
  for (const d of dates) {
    const base = baseFor(d);
    for (const code of codes) {
      const now = level(d, code);
      const then = base == null ? null : level(base, code);
      const value = now != null && then != null && then > 0 ? (100 * now) / then - 100 : null;
      out.data.push({ period: d, bank_type_code: code, value });
      out.limits[code].push({ period: d, value: capAt(timelines.get(capKeyOf[code]), d) });
    }
  }
  out.latest = dates.at(-1) ?? null;
  return out;
}

// ─────────────────────────────────────────────────────────── the changelog

export interface ChangeRow {
  category: string;
  /** English — what the gates checked. */
  text: string;
  /** Turkish, where the briefing wrote it (the Turkish page prints this). */
  textTr: string | null;
  /** Publication date of the instrument the claim cites. */
  date: string;
  url: string;
  title: string;
  /** English title of the cited instrument, for the English page. */
  titleEn: string | null;
  /** The compiled parameter this claim agrees with, if any. */
  agrees: string | null;
  /** What the instrument actually says, where the claim conflicts with it. */
  conflicts: string | null;
}

/**
 * Cross-checks. Where the model states a figure the parser has ALSO read out of
 * the instrument, the two are compared: agreement earns a ✓, a conflict earns a
 * ✗ that prints what the instrument says.
 *
 * The conflict is real and current. The briefing reports the 4.5% cap as
 * applying to "commercial loans (excluding overdraft)"; the instrument says
 * "Turkish lira loans extended to SMEs" — a narrower set — and states a separate
 * 3%→2% cap for non-SMEs that the briefing omits altogether.
 */
function buildChecks(
  corridor: Corridor | null,
  reserves: ReserveState | null,
  caps: GrowthCaps | null,
): { re: RegExp; agrees?: string; conflicts?: string }[] {
  const out: { re: RegExp; agrees?: string; conflicts?: string }[] = [];
  if (corridor) {
    out.push({
      re: new RegExp(`policy rate[^.]*?\\b${corridor.policy}\\b`, "i"),
      agrees: `policy rate ${corridor.policy}%`,
    });
    if (corridor.lending != null) {
      out.push({
        re: new RegExp(`overnight lending[^.]*?\\b${corridor.lending}\\b`, "i"),
        agrees: `O/N lending ${corridor.lending}%`,
      });
    }
    if (corridor.borrowing != null) {
      out.push({
        re: new RegExp(`overnight borrowing[^.]*?${corridor.borrowing}`, "i"),
        agrees: `O/N borrowing ${corridor.borrowing}%`,
      });
    }
  }
  for (const c of reserves?.changes ?? []) {
    out.push({
      re: new RegExp(`${c.prev}%\\s*to\\s*${c.next}%`, "i"),
      agrees: `reserve ratio ${c.prev}→${c.next}%`,
    });
  }
  for (const t of reserves?.terminated ?? []) {
    out.push({
      re: /additional turkish lira reserve requirement[^.]*terminat/i,
      agrees: `${t.was}% add-on ended`,
    });
  }
  const sme = caps?.caps.find((c) => c.label === "TL loans to SMEs");
  if (sme) {
    out.push({
      re: /commercial loans \(excluding overdraft\)/i,
      conflicts: `instrument: TL loans to SMEs, ${sme.prev}% → ${sme.next}%`,
    });
  }
  return out;
}

/**
 * The briefing's claims, re-keyed on the date of the instrument each one cites.
 *
 * The briefing groups by BBVA-style section — a taxonomy. Useful for reference,
 * useless for the question a reader arrives with ("what changed since I last
 * looked?"). The bullets carry `source_ids`, the instruments carry dates, so the
 * same content sorts into a changelog.
 *
 * A claim that cites nothing is NOT published: an unsourced sentence from a model
 * is not something a reader can check.
 */
export function buildChangelog(
  briefing: Briefing | null,
  lookup: Map<string, { title: string; title_en?: string | null; url: string; published_at: string }>,
  corridor: Corridor | null,
  reserves: ReserveState | null,
  caps: GrowthCaps | null,
): ChangeRow[] {
  if (!briefing) return [];
  const checks = buildChecks(corridor, reserves, caps);
  const rows: ChangeRow[] = [];

  for (const cat of briefing.categories) {
    for (const b of cat.bullets) {
      const hits = b.source_ids
        .map((id) => lookup.get(id))
        .filter((x): x is { title: string; title_en?: string | null; url: string; published_at: string } => x != null);
      if (hits.length === 0) continue;
      const newest = hits.reduce((a, c) => (c.published_at > a.published_at ? c : a));

      let agrees: string | null = null;
      let conflicts: string | null = null;
      for (const c of checks) {
        if (!c.re.test(b.text)) continue;
        if (c.conflicts) {
          conflicts = c.conflicts;
          break;
        }
        if (c.agrees && !agrees) agrees = c.agrees;
      }

      rows.push({
        category: cat.name,
        text: b.text,
        textTr: b.text_tr ?? null,
        date: newest.published_at.slice(0, 10),
        url: newest.url,
        title: newest.title,
        titleEn: newest.title_en ?? null,
        agrees: conflicts ? null : agrees,
        conflicts,
      });
    }
  }
  return rows.sort((a, b) => b.date.localeCompare(a.date));
}

// ─────────────────────────────────────────────────────────── reserves held

export interface RatioPoint {
  date: string;
  tl: number | null;
  fx: number | null;
}

/**
 * What banks actually hold against deposits — required reserves ÷ deposits, from
 * the weekly BDDK bulletin. The rule states a ratio; this is the ratio that
 * lands, after exemptions and maturity mix.
 *
 * Paired BY DATE, never by row offset: the weekly feed can omit a currency leg,
 * and a row-offset LAG would silently misalign the series.
 */
export async function reserveRatioSeries(): Promise<RatioPoint[]> {
  const rows = await cachedAll<{ period_date: string; currency: string; item_id: string; value: number }>(
    `SELECT period_date, currency, item_id, value
       FROM weekly_series
      WHERE bank_type_code = '10001'
        AND item_id IN ('5.0.4', '4.0.1')
        AND currency IN ('TL', 'FX')
        AND period_date >= '2022-01-01'
      ORDER BY period_date`,
  );
  const res = new Map<string, Map<string, number>>();
  const dep = new Map<string, Map<string, number>>();
  for (const r of rows) {
    const target = r.item_id === "5.0.4" ? res : dep;
    if (!target.has(r.period_date)) target.set(r.period_date, new Map());
    target.get(r.period_date)!.set(r.currency, r.value);
  }
  const out: RatioPoint[] = [];
  for (const [date, r] of [...res.entries()].sort()) {
    const d = dep.get(date);
    if (!d) continue;
    const ratio = (c: string) => {
      const rv = r.get(c);
      const dv = d.get(c);
      return rv != null && dv != null && dv > 0 ? (100 * rv) / dv : null;
    };
    out.push({ date: date.slice(0, 10), tl: ratio("TL"), fx: ratio("FX") });
  }
  return out;
}
