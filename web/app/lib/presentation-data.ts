/**
 * Presentation data — the sector deck's content, computed by the SAME engine as
 * the home page and the chapter openings (lib/front-data.ts + lib/findings.ts).
 *
 * Why this module is small: the deck used to assemble its own figures from
 * metrics.ts and the legacy per-tab "reads", and the two disagreed in print —
 * the cover's loan growth (monthly balance sheet, October) was 34.6% while the
 * credit slide's headline (weekly bulletin, December) said 32.7%, with neither
 * date on the page. Now every figure, headline and comparison in the deck is an
 * `Analysis` from `analyseAt`, the function the home page calls, at the same
 * view month and against a year earlier. The deck can therefore only say what
 * carthago.app says, and it names the bulletin date beside each figure.
 *
 * `buildDeckModel` is pure (tests: presentation-data.test.ts); the route calls
 * `presentationData`, which reads D1 through `loadFrontSeries`.
 */
import { CHAPTERS } from "@/app/components/front/chapters";
import { analyseAt, loadFrontSeries, type FrontSeries } from "./front-data";
import { FRONT_MEASURES, MEASURES, type Analysis, type Locale, type Measure } from "./findings";

type L2 = Record<Locale, string>;

export interface DeckChapterSpec {
  id: string;
  path: string;
  title: L2;
  measures: readonly string[];
}

/** Chapters in the site's sector order (Nav: credit, funding, asset quality, capital, profitability). */
export const DECK_CHAPTERS: readonly DeckChapterSpec[] = [
  { id: "credit", path: CHAPTERS.credit.path, title: CHAPTERS.credit.crumb, measures: CHAPTERS.credit.measures },
  { id: "funding", path: CHAPTERS.funding.path, title: CHAPTERS.funding.crumb, measures: CHAPTERS.funding.measures },
  { id: "asset-quality", path: "/asset-quality", title: { en: "Asset quality", tr: "Aktif kalitesi" }, measures: ["npl", "cov"] },
  { id: "capital", path: CHAPTERS.capital.path, title: CHAPTERS.capital.crumb, measures: CHAPTERS.capital.measures },
  { id: "profitability", path: CHAPTERS.profitability.path, title: CHAPTERS.profitability.crumb, measures: CHAPTERS.profitability.measures },
];

/** Rows of the bank-group scorecard, in chapter order. */
export const SCORE_MEASURES = ["credit", "deposits", "ldr", "npl", "cov", "car", "nim", "roe"] as const;

/** Old per-tab slugs (`?tabs=`) mapped onto the chapters that absorbed them. */
const TAB_ALIASES: Record<string, string> = { deposits: "funding", liquidity: "funding", "market-risk": "funding" };

export interface DeckChapter {
  spec: DeckChapterSpec;
  lead: Analysis;
  others: Analysis[];
}

export interface DeckModel {
  locale: Locale;
  /** The view month (monthly bulletin), 'YYYY-MM'. */
  month: string;
  /** Whether `month` is the newest month in the data (weekly measures then run to their newest week). */
  latest: boolean;
  /** Newest weekly-bulletin date any weekly figure in the deck stands on, or null. */
  week: string | null;
  /** The home page's six measures, in the home page's band order. */
  summary: Analysis[];
  score: Analysis[];
  chapters: DeckChapter[];
  /** Every measure the deck prints, for the sources slide: chapter order, then any the chapters leave out. */
  measures: Measure[];
}

export function deckMeasureIds(chapters: readonly DeckChapterSpec[] = DECK_CHAPTERS): string[] {
  return [...new Set<string>([...chapters.flatMap((c) => c.measures), ...FRONT_MEASURES, ...SCORE_MEASURES])];
}

/** Resolve `?tabs=a,b` to chapter specs (unknown slugs dropped, aliases folded, order kept). */
export function selectChapters(tabs: string | null | undefined): DeckChapterSpec[] {
  if (!tabs) return [...DECK_CHAPTERS];
  const byId = new Map(DECK_CHAPTERS.map((c) => [c.id, c]));
  const ids = tabs.split(",").map((t) => t.trim()).filter(Boolean).map((t) => TAB_ALIASES[t] ?? t);
  return [...new Set(ids)].map((id) => byId.get(id)).filter((c): c is DeckChapterSpec => c !== undefined);
}

/**
 * Everything the deck prints for one view month. `month` must be one of
 * `fs.months` (the route falls back to the latest); comparisons are a year
 * earlier, as on the home page by default.
 */
export function buildDeckModel(fs: FrontSeries, month: string, locale: Locale, chapters: readonly DeckChapterSpec[] = DECK_CHAPTERS): DeckModel {
  const cache = new Map<string, Analysis>();
  const at = (id: string) => {
    let a = cache.get(id);
    if (!a) { a = analyseAt(fs, id, month, "yoy"); cache.set(id, a); }
    return a;
  };
  const summary = FRONT_MEASURES.map(at);
  const score = SCORE_MEASURES.map(at);
  const deckChapters = chapters.map((spec) => {
    const [lead, ...others] = spec.measures.map(at);
    return { spec, lead, others };
  });
  const weeks = [...cache.values()].filter((a) => a.m.freq === "W" && a.last).map((a) => a.last!.period).sort();
  return {
    locale,
    month,
    latest: month === fs.latest,
    week: weeks.at(-1) ?? null,
    summary,
    score,
    chapters: deckChapters,
    measures: deckMeasureIds(chapters).map((id) => MEASURES[id]),
  };
}

/** Read the series once and build the model; null when the database holds no month yet. */
export async function presentationData(opts: { locale: Locale; asof?: string | null; tabs?: string | null }): Promise<DeckModel | null> {
  const chapters = selectChapters(opts.tabs);
  const fs = await loadFrontSeries({ measures: deckMeasureIds(chapters) });
  if (!fs.latest) return null;
  const month = opts.asof && fs.months.includes(opts.asof) ? opts.asof : fs.latest;
  return buildDeckModel(fs, month, opts.locale, chapters);
}
