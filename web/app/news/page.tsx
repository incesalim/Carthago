/**
 * /news — the headline feed: what moved in Turkish banking, line by line.
 *
 * Official sources first hand (KAP, TCMB, BDDK, Resmî Gazete); newspapers as
 * headline and link only (Salim, 2026-12-24). The rows are written by
 * scripts/sync_news_feed.py; the rules for what counts as news live there.
 */
import { ReportDirectory, ReportHeader, SectorFooter, SectorReport } from "@/app/components/sector-report";
import { localizeMetadata } from "@/i18n/metadata";
import { getText } from "@/i18n/server";
import type { Metadata } from "next";
import { getLocale } from "next-intl/server";
import { dayLabel, feedDays, istanbulTime, lastChecked, newsFeed, newsFeedSources, quietSources } from "@/app/lib/news-feed";
import HeadlineFeed from "./HeadlineFeed";

export const dynamic = "force-dynamic";

const pageMetadata: Metadata = {
  title: "Turkish Banking News",
  description: "Turkish banking headlines as they come out: KAP filings, TCMB data and decisions, BDDK, the Official Gazette and the economy press.",
  alternates: { canonical: "/news" },
};

export async function generateMetadata(): Promise<Metadata> {
  return localizeMetadata(pageMetadata);
}

export default async function NewsPage() {
  const [tx, locale, rows, sources] = await Promise.all([getText(), getLocale(), newsFeed(), newsFeedSources()]);
  const days = feedDays(rows, locale);
  const checked = lastChecked(sources);
  const quiet = quietSources(sources);
  // Turkey time in both languages, day included: a Sunday reader sees that the
  // last check was Saturday's.
  const stamp = (iso: string) => {
    const day = new Date(Date.parse(iso) + 3 * 3_600_000).toISOString().slice(0, 10);
    return `${dayLabel(day, locale)} ${istanbulTime(iso)}`;
  };

  return (
    <SectorReport>
      <ReportHeader
        crumbs={[{ label: "More" }, { label: "News" }]}
        title="News"
        description="Bank filings from KAP, TCMB data and decisions, BDDK and the Official Gazette, taken from the source, beside headlines from three news outlets. Each line opens the original; TCMB's weekly figures open our chart."
        record={checked && (
          <>
            {tx("Last checked {0}, Turkey time. Checked hourly on weekdays, 08:35 to 20:35, and once a day at weekends.", { 0: stamp(checked) })}
            {locale === "en" && " Headlines stay in the language they were published in."}
            {quiet.length > 0 && (
              <>{" "}<strong className="font-semibold text-foreground">
                {tx("Not answering: {0}.", {
                  0: quiet.map((s) => (s.ok_at ? `${s.label} (${tx("last read {0}", { 0: stamp(s.ok_at) })})` : s.label)).join(", "),
                })}
              </strong></>
            )}
          </>
        )}
      />

      {days.length === 0
        ? <p className="mt-6 text-sm text-muted-foreground">{tx("No headlines yet.")}</p>
        : <HeadlineFeed days={days} />}

      <ReportDirectory
        title="Related"
        links={[
          { href: "/regulation", title: "Regulation", description: "Rules in force and the regulators' decisions" },
          { href: "/actions", title: "Actions", description: "Buybacks, issues and capital events" },
          { href: "/banks", title: "Banks", description: "Size, returns, asset quality and capital, bank by bank" },
        ]}
      />

      <SectorFooter />
    </SectorReport>
  );
}
