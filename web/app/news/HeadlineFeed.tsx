"use client";

/**
 * The headline feed: one line per event, newest first, grouped by day. Each
 * headline opens the original (a KAP filing, a TCMB release, the paper's own
 * page); a line from TCMB's weekly data opens our chart of the series.
 *
 * Filters are component state, never the URL: a query parameter would give
 * crawlers new pages to fetch.
 */
import { useText } from "@/i18n/use-text";
import Link from "next/link";
import { useState } from "react";
import type { FeedDay, FeedGroup, FeedLine } from "@/app/lib/news-feed";

const FILTERS: { key: FeedGroup | "all"; label: string }[] = [
  { key: "all", label: "All lines" },
  { key: "official", label: "TCMB, BDDK, Official Gazette" },
  { key: "kap", label: "KAP filings" },
  { key: "press", label: "Press" },
];

/** Days on screen before "Show earlier days". */
const DAYS_SHOWN = 4;

const OUT = { target: "_blank", rel: "noopener noreferrer" } as const;

function Headline({ line }: { line: FeedLine }) {
  const className = "text-foreground underline-offset-4 hover:underline focus-visible:underline";
  const text = <span lang={line.lang} translate="no">{line.title}</span>;
  return line.internal
    ? <Link href={line.url} className={className}>{text}</Link>
    : <a href={line.url} {...OUT} className={className}>{text}</a>;
}

function Line({ line }: { line: FeedLine }) {
  const tx = useText();
  return (
    <li className="grid grid-cols-[3rem_minmax(0,1fr)] gap-x-3 border-b border-border py-2 sm:grid-cols-[3rem_6.5rem_minmax(0,1fr)] sm:items-baseline">
      <span className="text-[13px] tabular-nums text-muted-foreground">{line.time ?? ""}</span>
      <span
        translate="no"
        className={`text-[12px] sm:text-[13px] ${line.group === "press" ? "text-muted-foreground" : "font-medium text-foreground"}`}
      >
        {line.outlet}
      </span>
      <div className="col-span-2 min-w-0 text-[15px] leading-snug sm:col-span-1">
        <Headline line={line} />
        {line.banks.length > 0 && (
          <span className="whitespace-nowrap" data-bank-mark-skip="">
            {line.banks.map((b) => (
              <Link
                key={b.ticker}
                href={`/banks/${b.ticker}`}
                title={b.name}
                className="ml-2 text-[12px] font-medium text-primary underline-offset-4 hover:underline"
              >
                {b.ticker}
              </Link>
            ))}
          </span>
        )}
        {line.also.length > 0 && (
          <span className="ml-2 text-[12px] text-muted-foreground">
            {tx("also in")}{" "}
            {line.also.map((a, i) => (
              <span key={a.url}>
                {i > 0 && ", "}
                <a href={a.url} {...OUT} translate="no" className="underline underline-offset-4 hover:text-foreground">{a.outlet}</a>
              </span>
            ))}
          </span>
        )}
      </div>
    </li>
  );
}

export default function HeadlineFeed({ days }: { days: FeedDay[] }) {
  const tx = useText();
  const [filter, setFilter] = useState<FeedGroup | "all">("all");
  const [all, setAll] = useState(false);

  const matching = days
    .map((d) => ({ ...d, lines: filter === "all" ? d.lines : d.lines.filter((l) => l.group === filter) }))
    .filter((d) => d.lines.length > 0);
  const shown = all ? matching : matching.slice(0, DAYS_SHOWN);

  return (
    <div>
      <div className="flex flex-wrap gap-1.5" role="group" aria-label={tx("Filter by source")}>
        {FILTERS.map((f) => (
          <button
            key={f.key}
            type="button"
            aria-pressed={filter === f.key}
            onClick={() => setFilter(f.key)}
            className={`rounded-full border px-2.5 py-1 text-xs font-medium transition-colors ${
              filter === f.key
                ? "border-foreground bg-foreground text-background"
                : "border-border text-muted-foreground hover:bg-accent hover:text-foreground"
            }`}
          >
            {tx(f.label)}
          </button>
        ))}
      </div>

      {shown.length === 0 && (
        <p className="mt-6 text-sm text-muted-foreground">{tx("No line from this source in the last two weeks.")}</p>
      )}
      {shown.map((d) => (
        <section key={d.day} className="mt-6">
          <h3 className="border-b border-foreground/30 pb-1.5 text-[13px] font-semibold text-foreground">{d.label}</h3>
          <ol>{d.lines.map((l) => <Line key={l.id} line={l} />)}</ol>
        </section>
      ))}
      {matching.length > shown.length && (
        <button
          type="button"
          onClick={() => setAll(true)}
          className="mt-4 text-[13px] font-medium text-primary underline-offset-4 hover:underline"
        >
          {tx("Show earlier days")}
        </button>
      )}
    </div>
  );
}
