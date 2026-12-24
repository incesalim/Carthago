/**
 * The /news headline feed (D1 `news_feed`, migration 0063).
 *
 * Written hourly on weekdays by scripts/sync_news_feed.py. One row is one line.
 *
 * Newspaper headlines (source 'press') are collected for our own use and are
 * never served: their publishers' terms ask for permission (Salim, 2026-12-24).
 * newsFeed() leaves them out, and bot-sql.ts does the same for the public bot.
 *
 * Every reader (the page, the bank page, the mobile API) goes through ONE
 * query, so the feed costs one cache entry however many pages show it.
 */
import { bankDisplayName } from "./bank_names";
import { cachedAll } from "./db";

export type FeedSource = "kap" | "tcmb_data" | "tcmb" | "bddk" | "resmigazete";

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

/** Several weeks of lines. The query walks the date index, newest first. */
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
      WHERE n.source <> 'press'
      ORDER BY n.published_at DESC
      LIMIT ${FEED_ROWS}`,
    [],
    FEED_REVALIDATE_SECONDS,
  );
}

export async function newsFeedSources(): Promise<FeedSourceRow[]> {
  return cachedAll<FeedSourceRow>(
    `SELECT feed, label, checked_at, ok_at, failures FROM news_feed_sources WHERE feed NOT LIKE 'press:%'`,
    [],
    FEED_REVALIDATE_SECONDS,
  );
}

/**
 * The lines that name one bank, newest first. `listed` holds the KAP ids the
 * page already prints in its filings list; those lines are left out. The list
 * cannot replace the feed's KAP lines: for a bank not traded on BIST it holds
 * financial reports only, so a loan sale or a rating would show nowhere.
 */
export function feedForBank(
  rows: FeedRow[], ticker: string, limit: number, listed: ReadonlySet<string> = new Set(),
): FeedRow[] {
  const t = ticker.toUpperCase();
  return rows.filter((r) => tickersOf(r).includes(t)
    && !(r.source === "kap" && listed.has(r.external_id))).slice(0, limit);
}

export function tickersOf(row: Pick<FeedRow, "bank_tickers">): string[] {
  return (row.bank_tickers ?? "").split(",").filter(Boolean);
}

export type FeedGroup = "official" | "kap";

/** The two filters on the page. TCMB data and releases, BDDK and the
 *  Official Gazette are one group: the authorities. */
export function groupOf(source: FeedSource): FeedGroup {
  return source === "kap" ? "kap" : "official";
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
  // At the same minute, by id: the order must not change between two visits.
  const sorted = [...rows].sort((a, b) =>
    b.published_at.slice(0, 16).localeCompare(a.published_at.slice(0, 16))
    || a.external_id.localeCompare(b.external_id));
  for (const row of sorted) {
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
      banks: tickersOf(row).map((t) => ({ ticker: t, name: bankDisplayName(t) })),
    };
    const list = days.get(day);
    if (list) list.push(line);
    else days.set(day, [line]);
  }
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
