/**
 * /news — banking-sector press feed.
 *
 * Journalism about Turkish banks aggregated from financial-media RSS feeds
 * (Bloomberg HT, Dünya, Ekonomim, AA, Hürriyet, NTV …), keyword-filtered to
 * banking-relevant items by src/news/sources/press.py. Distinct from
 * /regulation, which carries the primary regulator feeds (TCMB + BDDK) and
 * per-bank KAP disclosures.
 *
 * We store only headline + link + a short snippet; every card links out to
 * the original article at the source outlet.
 */
import { ReportDirectory, ReportHeader, SectorFooter, SectorMetrics, SectorReport, SectorSection } from "@/app/components/sector-report";
import { localizeMetadata } from "@/i18n/metadata";
import { getText } from "@/i18n/server";
import type { Metadata } from "next";
import Link from "next/link";
import { latestPress } from "@/app/lib/news";
import {
  Vital,
} from "@/app/components/desk";
import { monthLabel } from "@/app/lib/desk";
import PressFeed from "./PressFeed";

export const dynamic = "force-dynamic";

const pageMetadata: Metadata = {
  title: "Turkish Banking News",
  description: "Latest news on Türkiye's banking sector and individual banks, aggregated and tagged by bank.",
  alternates: { canonical: "/news" },
};

export async function generateMetadata(): Promise<Metadata> {
  return localizeMetadata(pageMetadata);
}

const DAY_MS = 86_400_000;

/**
 * Items published within `days` of `anchor` (skips unparseable dates). The
 * anchor is the feed's own newest item, not wall-clock: the page reports the
 * record it holds, so a stale feed reads as stale rather than as a quiet week.
 */
function countWithin(items: { published_at: string }[], days: number, anchor: number): number {
  return items.filter((it) => {
    const t = Date.parse(it.published_at);
    return Number.isFinite(t) && anchor - t <= days * DAY_MS;
  }).length;
}

/** 'YYYY-MM-DD…' → 'Jul 10'. */
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
function shortDate(iso: string | null | undefined): string {
  if (!iso) return "—";
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso);
  if (!m) return iso.slice(0, 10);
  return `${MONTHS[Number(m[2]) - 1] ?? m[2]} ${Number(m[3])}`;
}

export default async function NewsPage() {
  const tx = await getText();
  const items = await latestPress(160);
  const latest = items[0]?.published_at;

  // ---- the brief's computed vitals — counts and dates from the fetched feed
  const anchor = Date.parse(latest ?? "");
  const base = Number.isFinite(anchor) ? anchor : 0;
  const items7 = countWithin(items, 7, base);
  const items30 = countWithin(items, 30, base);

  // Most-tagged bank across the fetched window (news_item_banks → `tickers`).
  const bankCounts = new Map<string, number>();
  for (const it of items) {
    for (const t of (it.tickers ?? "").split(",")) {
      if (t) bankCounts.set(t, (bankCounts.get(t) ?? 0) + 1);
    }
  }
  const topBank = [...bankCounts.entries()].sort((a, b) => b[1] - a[1])[0];

  const outletCount = new Set(items.map((it) => it.category ?? "Press")).size;

  return (
    <SectorReport>
      <ReportHeader
        crumbs={[{"label": "More"}, {"label": "News"}]}
        title={tx("Sector news")}
        description={tx("Press coverage of Türkiye's banks, gathered daily from news feeds and tagged by bank. Each item links to the original; source text stays in its own language.")}
        record={
          <>{tx("Latest data: ")}<b className="font-normal text-foreground">{tx(monthLabel(latest))}</b>{tx(" · press RSS, refreshed daily · cards link out")}</>
        }
      />

      <SectorMetrics>
        <Vital
          label={tx("7 days to the record")}
          value={String(items7)}
          unit="items"
          note={tx("{0} in the 30 days to {1} — counted from the fetched window", {0: items30, 1: shortDate(latest)})}
        />
        <Vital
          label={tx("Most-tagged bank")}
          value={topBank ? topBank[0] : "—"}
          note={
            topBank ? (
              <>{tx("tagged in ")}{tx(topBank[1])}{tx(" of ")}{tx(items.length)}{tx(" fetched items ·")}{" "}
                <Link href={`/banks/${topBank[0]}`} className="font-semibold text-primary">{tx("/banks/")}{tx(topBank[0])}
                </Link>
              </>
            ) : (
              "no bank tags in the fetched window"
            )
          }
        />
        <Vital
          label={tx("Outlets")}
          value={String(outletCount)}
          note={tx("distinct sources across {0} fetched items", {0: items.length})}
        />
        <Vital
          label={tx("Latest item")}
          value={shortDate(latest)}
          note={
            <>{tx("Official regulator releases are on")}{" "}
              <Link href="/regulation" className="font-semibold text-primary">{tx("Regulation")}</Link>
            </>
          }
        />
      </SectorMetrics>
      <SectorSection id="coverage" title={tx("Latest coverage")}>
        {items.length === 0 ? (
          <section className="rounded-[10px] border border-dashed border-border bg-card p-5 text-[14px] text-muted-foreground">
            <strong className="font-semibold">{tx("No press items yet.")}</strong>{tx(" The feed populates after the next daily news refresh. Until then, the official regulator feeds are on")}{" "}
            <Link href="/regulation" className="underline hover:text-foreground">{tx("Regulation")}</Link>
            .
          </section>
        ) : (
          <PressFeed items={items} />
        )}
      </SectorSection>

      <ReportDirectory
        title="Related"
        links={[{"href": "/regulation", "title": "Regulation", "description": "Rules in force and the regulators' decisions"}, {"href": "/actions", "title": "Actions", "description": "Buybacks, issues and capital events"}, {"href": "/banks", "title": "Banks", "description": "Size, returns, asset quality and capital, bank by bank"}]}
      />

      <SectorFooter />
    </SectorReport>
  );
}
