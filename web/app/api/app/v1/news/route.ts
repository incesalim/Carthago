/**
 * GET /api/app/v1/news — the headline feed, for the mobile app.
 *
 * Query: ?source=press|google_news|all (default all), ?limit=1..100 (default 50).
 *
 * The two source names are the installed app's, kept so it needs no update: it
 * labels `press` REGULATORS and `google_news` PRESS, and since 2026-12-24 that
 * is what each returns (official lines, newspaper lines). The feed is the same
 * query the /news page reads (lib/news-feed.ts).
 */
import { latestRegulationBriefing } from "@/app/lib/news";
import { groupOf, newsFeed, tickersOf, type FeedRow } from "@/app/lib/news-feed";
import {
  appApiDisabled,
  disabledResponse,
  errorResponse,
  appResponse,
} from "../_shared";

export { OPTIONS } from "../_shared";
export const dynamic = "force-dynamic";

const MAX_LIMIT = 100;
const DEFAULT_LIMIT = 50;

const wire = (n: FeedRow) => ({
  id: `${n.source}:${n.external_id}`,
  publishedAt: n.published_at,
  title: n.title,
  // Headline and link only: the papers' text is not ours to pass on.
  summary: null,
  url: n.url,
  source: n.source,
  category: n.outlet,
  language: "tr" as const,
  tickers: tickersOf(n),
});

const inTab = (n: FeedRow, tab: string) =>
  tab === "all" || (groupOf(n.source) === "press") === (tab === "google_news");

export async function GET(req: Request) {
  if (await appApiDisabled()) return disabledResponse();

  const url = new URL(req.url);
  const source = url.searchParams.get("source") ?? "all";
  if (!["all", "press", "google_news"].includes(source)) {
    return errorResponse(`Unknown source '${source}'. Use press, google_news or all.`);
  }

  const rawLimit = Number(url.searchParams.get("limit") ?? DEFAULT_LIMIT);
  if (!Number.isFinite(rawLimit) || rawLimit < 1) {
    return errorResponse("limit must be a positive integer.");
  }
  const limit = Math.min(Math.floor(rawLimit), MAX_LIMIT);

  const [rows, briefing] = await Promise.all([
    newsFeed(),
    // The briefing is an extra; a missing or malformed one must not cost the
    // reader their feed.
    latestRegulationBriefing().catch(() => null),
  ]);
  const items = rows.filter((n) => inTab(n, source)).slice(0, limit).map(wire);

  return appResponse("news", {
    source,
    count: items.length,
    items,
    // Carries its own provenance: which model wrote it, over what window, from
    // how many items. The app prints that under the briefing — an LLM summary
    // is never shown as if it were a filed figure.
    briefing: briefing
      ? {
          generatedAt: briefing.generated_at,
          windowDays: briefing.window_days,
          itemCount: briefing.item_count,
          model: briefing.model,
          categories: briefing.categories,
        }
      : null,
  });
}
