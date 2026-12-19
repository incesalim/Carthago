/**
 * GET /api/presentation — the sector deck as a print-ready HTML document.
 * Figures and headlines come from the home page's engine (lib/presentation-
 * data.ts → loadFrontSeries + analyseAt), laid out by lib/presentation-deck.ts.
 * The browser's print → "Save as PDF" produces the PDF (the Worker runtime
 * can't run headless Chrome — that path is scripts/generate_presentation.py).
 *
 * Query params:
 *   ?lang=tr|en     language (default tr: the sources are Turkish)
 *   ?print=1        fire the print dialog once fonts load (admin "PDF" links)
 *   ?asof=YYYY-MM   a past view month, as the home page's "Data as of"
 *   ?tabs=a,b       only these chapters, in this order (credit, funding,
 *                   asset-quality, capital, profitability; old slugs deposits,
 *                   liquidity and market-risk fold into funding)
 *   ?title=…        override the cover title
 *
 * Returns the same public figures as the home page, so not admin-gated.
 */
import { asLocale } from "@/app/lib/findings";
import { buildDeckHtml } from "@/app/lib/presentation-deck";
import { presentationData } from "@/app/lib/presentation-data";

export const dynamic = "force-dynamic";

export async function GET(req: Request) {
  const url = new URL(req.url);
  const sp = url.searchParams;
  const locale = asLocale(sp.get("lang") ?? "tr");
  const asof = sp.get("asof");
  const tabs = sp.get("tabs");
  const model = await presentationData({ locale, asof: asof && /^\d{4}-\d{2}$/.test(asof) ? asof : null, tabs });

  const keep = new URLSearchParams();
  for (const k of ["asof", "tabs", "title"]) { const v = sp.get(k); if (v) keep.set(k, v); }
  const html = buildDeckHtml(model, {
    origin: url.origin,
    title: sp.get("title") ?? undefined,
    autoPrint: sp.get("print") === "1",
    generatedAt: new Date().toISOString().slice(0, 10),
    query: keep.toString(),
  }, locale);

  return new Response(html, {
    headers: {
      "content-type": "text/html; charset=utf-8",
      "cache-control": "no-store",
    },
  });
}
