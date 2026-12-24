/**
 * The /news headline feed (D1 `news_feed`, migration 0063).
 *
 * Written hourly on weekdays by scripts/sync_news_feed.py. One row is one line:
 * official filings and releases, plus newspaper headlines with a link only.
 *
 * Every reader (the page, the bank page, the mobile API) goes through ONE
 * query, so the feed costs one cache entry however many pages show it.
 */
import { bankDisplayName } from "./bank_names";
import { cachedAll } from "./db";

export type FeedSource = "kap" | "tcmb_data" | "tcmb" | "bddk" | "resmigazete" | "press";

export interface FeedRow {
  source: FeedSource;
  external_id: string;
  published_at: string; // ISO-8601 UTC
  has_time: number; // 0 = the source gives a date and no clock time
  outlet: string;
  title: string;
  title_en: string | null;
  url: string;
  bank_tickers: string | null;
}

export interface FeedSourceRow {
  feed: string;
  label: string;
  checked_at: string;
  ok_at: string | null;
  failures: number;
}

/** About two weeks of lines. The query walks the date index, newest first. */
const FEED_ROWS = 600;
/** Shorter than the site's hour: the feed itself moves hourly. */
const FEED_REVALIDATE_SECONDS = 600;

export async function newsFeed(): Promise<FeedRow[]> {
  return cachedAll<FeedRow>(
    `SELECT n.source, n.external_id, n.published_at, n.has_time, n.outlet, n.title,
            COALESCE(n.title_en, t.title) AS title_en, n.url, n.bank_tickers
       FROM news_feed n
       LEFT JOIN news_item_translations t
         ON t.source = n.source AND t.external_id = n.external_id AND t.language = 'en'
      ORDER BY n.published_at DESC
      LIMIT ${FEED_ROWS}`,
    [],
    FEED_REVALIDATE_SECONDS,
  );
}

export async function newsFeedSources(): Promise<FeedSourceRow[]> {
  return cachedAll<FeedSourceRow>(
    `SELECT feed, label, checked_at, ok_at, failures FROM news_feed_sources`,
    [],
    FEED_REVALIDATE_SECONDS,
  );
}

/**
 * The stories that name one bank, newest first. `listed` holds the KAP ids the
 * page already prints in its filings list; those lines are left out. The list
 * cannot replace the feed's KAP lines: for a bank not traded on BIST it holds
 * financial reports only, so a loan sale or a rating would show nowhere.
 */
export function feedForBank(
  rows: FeedRow[], ticker: string, limit: number, listed: ReadonlySet<string> = new Set(),
): Story[] {
  const t = ticker.toUpperCase();
  return groupStories(rows.filter((r) => tickersOf(r).includes(t)
    && !(r.source === "kap" && listed.has(r.external_id)))).slice(0, limit);
}

export function tickersOf(row: Pick<FeedRow, "bank_tickers">): string[] {
  return (row.bank_tickers ?? "").split(",").filter(Boolean);
}

export type FeedGroup = "official" | "kap" | "press";

/** The three filters on the page. TCMB data and releases, BDDK and the
 *  Official Gazette are one group: the authorities. */
export function groupOf(source: FeedSource): FeedGroup {
  if (source === "press") return "press";
  return source === "kap" ? "kap" : "official";
}

// ---------------------------------------------------------------------------
// The same story in several papers

const STOP = new Set(
  ("ve ile icin bir bu da de den dan ten tan nin nun in un e a mi ne nasil olarak yeni son "
    + "aciklandi acikladi belli oldu iste milyon milyar bin yuzde tl").split(" "),
);

/** Words that carry the story: folded, suffix after an apostrophe dropped,
 *  cut to six letters so Turkish endings still match ("limitleri"/"limiti"). */
export function storyWords(title: string): Set<string> {
  const folded = title
    .toLocaleLowerCase("tr")
    .replace(/['’]\p{L}+/gu, "")
    .replace(/ı/g, "i")
    .normalize("NFD")
    .replace(/\p{M}/gu, "");
  const words = folded.match(/[a-z0-9]+/g) ?? [];
  return new Set(words.filter((w) => w.length > 1 && !STOP.has(w)).map((w) => w.slice(0, 6)));
}

/** Shared words over all words of both headlines. */
const SAME_STORY_SHARE = 0.4;
const SAME_STORY_WORDS = 3;
const SAME_STORY_HOURS = 36;

export function isSameStory(a: Set<string>, b: Set<string>): boolean {
  let shared = 0;
  for (const w of a) if (b.has(w)) shared++;
  return shared >= SAME_STORY_WORDS && shared / (a.size + b.size - shared) >= SAME_STORY_SHARE;
}

export interface Story {
  row: FeedRow;
  /** Other papers' versions of the same headline, earliest first. */
  also: FeedRow[];
}

/**
 * Newspaper lines that tell one story collapse into the earliest of them, the
 * others kept as links beside it. Official lines are never merged: two filings
 * with the same words are two filings.
 */
export function groupStories(rows: FeedRow[]): Story[] {
  const oldestFirst = [...rows].sort((a, b) => a.published_at.localeCompare(b.published_at));
  const stories: { story: Story; words: Set<string>; at: number }[] = [];
  for (const row of oldestFirst) {
    if (row.source !== "press") {
      stories.push({ story: { row, also: [] }, words: new Set(), at: 0 });
      continue;
    }
    const words = storyWords(row.title);
    const at = Date.parse(row.published_at);
    const home = stories.find((s) => s.story.row.source === "press"
      && at - s.at <= SAME_STORY_HOURS * 3_600_000 && isSameStory(s.words, words));
    if (home) home.story.also.push(row);
    else stories.push({ story: { row, also: [] }, words, at });
  }
  // Newest first; at the same minute the source before the papers quoting it.
  return stories.map((s) => s.story).sort((a, b) =>
    b.row.published_at.slice(0, 16).localeCompare(a.row.published_at.slice(0, 16))
    || Number(a.row.source === "press") - Number(b.row.source === "press")
    || a.row.external_id.localeCompare(b.row.external_id));
}

// ---------------------------------------------------------------------------
// What the page prints

export interface FeedLine {
  id: string;
  group: FeedGroup;
  /** '14:30' Turkey time; null when the source gives a date only. */
  time: string | null;
  title: string;
  lang: "tr" | "en";
  url: string;
  /** Our own page behind the line (TCMB weekly data), not an outside link. */
  internal: boolean;
  outlet: string;
  also: { outlet: string; url: string }[];
  banks: { ticker: string; name: string }[];
}

export interface FeedDay {
  day: string; // YYYY-MM-DD, Turkey time
  label: string;
  lines: FeedLine[];
}

const TZ = "Europe/Istanbul";
const DAY_FMT = new Intl.DateTimeFormat("en-CA", { timeZone: TZ, year: "numeric", month: "2-digit", day: "2-digit" });
const TIME_FMT = new Intl.DateTimeFormat("en-GB", { timeZone: TZ, hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
const SITE = "https://carthago.app";

export function istanbulTime(iso: string): string {
  return TIME_FMT.format(new Date(iso));
}

export function dayLabel(day: string, locale: string): string {
  return new Intl.DateTimeFormat(locale === "en" ? "en-GB" : "tr-TR", {
    timeZone: "UTC", weekday: "long", day: "numeric", month: "long",
  }).format(new Date(`${day}T12:00:00Z`));
}

/** Days newest first, lines newest first. A line without a clock time sits where
 *  the job first saw it (or at noon, when it was found on a later day). */
export function feedDays(rows: FeedRow[], locale: string): FeedDay[] {
  const days = new Map<string, FeedLine[]>();
  for (const { row, also } of groupStories(rows)) {
    if (Number.isNaN(Date.parse(row.published_at))) continue;
    const day = DAY_FMT.format(new Date(row.published_at));
    const en = locale === "en" && row.title_en ? row.title_en : null;
    const internal = row.url.startsWith(`${SITE}/`);
    const line: FeedLine = {
      id: `${row.source}:${row.external_id}`,
      group: groupOf(row.source),
      time: row.has_time ? istanbulTime(row.published_at) : null,
      title: en ?? row.title,
      lang: en ? "en" : "tr",
      url: internal ? row.url.slice(SITE.length) : row.url,
      internal,
      outlet: row.outlet,
      also: also.map((a) => ({ outlet: a.outlet, url: a.url })),
      banks: tickersOf(row).map((t) => ({ ticker: t, name: bankDisplayName(t) })),
    };
    const list = days.get(day);
    if (list) list.push(line);
    else days.set(day, [line]);
  }
  // groupStories returns newest first, so the days are already in order.
  return [...days.entries()].map(([day, lines]) => ({ day, label: dayLabel(day, locale), lines }));
}

/** Sources that have not answered for a while; the page names them. One or two
 *  misses are ordinary and say nothing to a reader. */
export function quietSources(sources: FeedSourceRow[]): FeedSourceRow[] {
  return sources
    .filter((s) => s.failures >= 6)
    .sort((a, b) => a.label.localeCompare(b.label, "tr"));
}

export function lastChecked(sources: FeedSourceRow[]): string | null {
  return sources.reduce<string | null>((m, s) => (m == null || s.checked_at > m ? s.checked_at : m), null);
}
