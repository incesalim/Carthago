/**
 * /data — "Data and methods", the reference layer's front door.
 *
 * Answers "where does this number come from" in one place: what each source
 * carries and how current our copy of it is, how every registered figure is
 * defined, how to take the data away (chart CSVs and the public API), and where
 * the longer method notes live.
 *
 * Nothing here is typed by hand that the data or the registry already knows.
 * Freshness reads the same status the /pipeline graph reads; definitions come
 * from the metric registry, so a caption and this table cannot disagree; the
 * API coverage is the same query the /api/v1 index runs.
 */
import { localizeMetadata } from "@/i18n/metadata";
import { useText } from "@/i18n/use-text";
import { getText } from "@/i18n/server";
import type { Metadata } from "next";
import Link from "next/link";
import { getPipelineStatus, type PipelineStatusMap } from "@/app/lib/pipeline-status";
import { METRICS, type MetricDef } from "@/app/lib/metric-registry";
import { allDirect } from "@/app/lib/db";
import { ScrollX } from "@/app/components/ui/scroll-x";

export const dynamic = "force-dynamic";

const pageMetadata: Metadata = {
  title: "Data and methods",
  description:
    "Where each Carthago figure comes from: sources and how current they are, metric definitions, chart downloads, the public API and the method notes.",
  alternates: { canonical: "/data" },
};

export async function generateMetadata(): Promise<Metadata> {
  return localizeMetadata(pageMetadata);
}

/** Sources with a live status row; `key` is the pipeline-status key. */
const SOURCES: { key: string; name: string; what: string; cadence: string }[] = [
  { key: "monthly", name: "BDDK monthly bulletin", what: "sector and bank-group balance sheet, income statement, loans, deposits and published ratios", cadence: "monthly" },
  { key: "weekly", name: "BDDK weekly bulletin", what: "loans and deposits by ownership group and currency", cadence: "weekly" },
  { key: "audit", name: "BRSA quarterly reports", what: "per-bank financial statements and footnotes, extracted from the filed PDFs", cadence: "quarterly" },
  { key: "evds", name: "TCMB EVDS", what: "policy rate, CPI, reserves, exchange rates, balance of payments, sector rates", cadence: "daily to monthly" },
  { key: "kap", name: "KAP", what: "ownership structure, subsidiaries, company disclosures", cadence: "as filed" },
  { key: "tbb_digital", name: "TBB", what: "digital-banking and channel statistics", cadence: "quarterly" },
  { key: "tkbb_digital", name: "TKBB", what: "participation-bank digital statistics", cadence: "quarterly" },
  { key: "tefas", name: "TEFAS", what: "mutual and pension fund sizes and returns", cadence: "daily" },
];

/** Method notes on /methodology, by anchor. */
const METHOD_NOTES: { id: string; title: string; what: string }[] = [
  { id: "basis", title: "One quantity, several bases", what: "Why a ratio can differ between the monthly bulletin, the weekly bulletin and a bank’s own filing." },
  { id: "computation", title: "How recurring figures are computed", what: "Real terms, year-to-date flows, trailing twelve months, sector sums and date-paired growth." },
  { id: "comparability", title: "Where our definitions differ from the market", what: "Margin without swap adjustment, cost / income on the BRSA subtotal, solo filings by default." },
  { id: "coverage", title: "Coverage", what: "Which banks are held, and the one bank left out of peer statistics." },
  { id: "checks", title: "Checks before publishing", what: "Statement footing, reconciliation and the gates that run on every change." },
  { id: "corrections", title: "Corrections", what: "How to report a figure that disagrees with a filing, and why first-published months are kept." },
];

const LINK = "font-semibold text-primary underline-offset-2 hover:underline";

function Section({ id, title, children }: { id: string; title: string; children: React.ReactNode }) {
  const tx = useText();
  return (
    <section id={id} className="border-t border-hair pt-5">
      <h2 className="mb-2 text-[15px] font-semibold tracking-tight text-foreground">{tx(title)}</h2>
      <div className="space-y-3 text-[13.5px] leading-relaxed text-foreground">{children}</div>
    </section>
  );
}

function Th({ children }: { children: React.ReactNode }) {
  return <th scope="col" className="py-1.5 pr-3 font-normal">{children}</th>;
}

const HEAD = "border-b border-border text-left font-mono text-[9.5px] uppercase tracking-[0.05em] text-faint";
const ROW = "border-b border-hair align-top";

interface ApiCoverage {
  series_count: number;
  dataset_count: number;
  start_date: string | null;
  end_date: string | null;
}

async function apiCoverage(): Promise<ApiCoverage | null> {
  try {
    const [row] = await allDirect<ApiCoverage>(
      `SELECT COUNT(*) AS series_count,
              COUNT(DISTINCT dataset) AS dataset_count,
              MIN(start_date) AS start_date,
              MAX(end_date) AS end_date
         FROM api_series`,
    );
    return row && row.series_count > 0 ? row : null;
  } catch {
    return null;
  }
}

/** A stored timestamp's date part, or null. */
function dayOf(ts: string | null): string | null {
  return ts && /^\d{4}-\d{2}-\d{2}/.test(ts) ? ts.slice(0, 10) : null;
}

export default async function DataPage() {
  const tx = await getText();
  const [status, api] = await Promise.all([
    getPipelineStatus().catch((): PipelineStatusMap => ({})),
    apiCoverage(),
  ]);
  const metrics = Object.values(METRICS as Record<string, MetricDef>);
  const dash = <span className="text-faint">—</span>;

  return (
    <div className="mx-auto max-w-3xl px-5 py-8 lg:px-8 lg:py-10">
      <header className="mb-6">
        <h1 className="text-[26px] font-semibold tracking-tight text-foreground">{tx("Data and methods")}</h1>
        <p className="mt-1 font-mono text-[10px] uppercase tracking-[0.06em] text-faint">{tx("Where each number comes from")}</p>
      </header>

      <nav aria-label={tx("On this page")} className="mb-7 flex flex-wrap gap-x-4 gap-y-1 text-[12.5px]">
        <a href="#sources" className={LINK}>{tx("Sources")}</a>
        <a href="#definitions" className={LINK}>{tx("Definitions")}</a>
        <a href="#downloads" className={LINK}>{tx("Downloads and API")}</a>
        <a href="#methods" className={LINK}>{tx("Method notes")}</a>
      </nav>

      <div className="space-y-6">
        <Section id="sources" title="Sources">
          <p>{tx("Each source is used for what it publishes. The latest period is the newest observation held here; last loaded is the date that observation arrived.")}</p>
          <ScrollX label={tx("Sources table — scrolls horizontally")}>
            <table className="w-full min-w-[36rem] border-collapse text-[12.5px]">
              <thead>
                <tr className={HEAD}>
                  <Th>{tx("Source")}</Th>
                  <Th>{tx("What it carries")}</Th>
                  <Th>{tx("Cadence")}</Th>
                  <Th>{tx("Latest period")}</Th>
                  <Th>{tx("Last loaded")}</Th>
                </tr>
              </thead>
              <tbody>
                {SOURCES.map((s) => {
                  const st = status[s.key];
                  const latest = st?.latest ? String(st.latest).slice(0, 10) : null;
                  const loaded = dayOf(st?.lastRefresh ?? null);
                  return (
                    <tr key={s.key} className={ROW}>
                      <td className="py-1.5 pr-3 font-medium text-foreground">{tx(s.name)}</td>
                      <td className="py-1.5 pr-3 text-muted-foreground">{tx(s.what)}</td>
                      <td className="whitespace-nowrap py-1.5 pr-3 text-muted-foreground">{tx(s.cadence)}</td>
                      <td className="whitespace-nowrap py-1.5 pr-3 tabular-nums text-foreground">{latest ? tx(latest) : dash}</td>
                      <td className="whitespace-nowrap py-1.5 tabular-nums text-muted-foreground">{loaded ? tx(loaded) : dash}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </ScrollX>
          <p className="text-[12.5px] text-muted-foreground">{tx("TÜİK series (CPI detail, national accounts, foreign trade) arrive through TCMB EVDS. Market prices are not published here: the share-price feed was removed because its terms forbid redistribution.")}</p>
        </Section>

        <Section id="definitions" title="Definitions">
          <p>{tx("The figures that appear on more than one page share one definition. Every chart that shows one of them prints this caption under it, and its home chapter carries the full history and every cut.")}</p>
          <ScrollX label={tx("Definitions table — scrolls horizontally")}>
            <table className="w-full min-w-[40rem] border-collapse text-[12.5px]">
              <thead>
                <tr className={HEAD}>
                  <Th>{tx("Figure")}</Th>
                  <Th>{tx("Frequency and window")}</Th>
                  <Th>{tx("Definition")}</Th>
                  <Th>{tx("Source")}</Th>
                </tr>
              </thead>
              <tbody>
                {metrics.map((m) => (
                  <tr key={m.label} className={ROW}>
                    <td className="py-1.5 pr-3 font-medium">
                      <Link href={m.home} className={LINK}>{tx(m.label)}</Link>
                    </td>
                    <td className="py-1.5 pr-3 text-muted-foreground">{[tx(m.cadence), m.window ? tx(m.window) : null].filter(Boolean).join(", ")}</td>
                    <td className="py-1.5 pr-3 text-foreground">{tx(m.basis)}</td>
                    <td className="py-1.5 text-muted-foreground">{tx(m.source)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </ScrollX>
        </Section>

        <Section id="downloads" title="Downloads and API">
          <p>{tx("Every chart has buttons to download its data as CSV and the chart itself as PNG. The CSV holds the values as plotted, with the same units and dates.")}</p>
          <p>
            {tx("The bulletin series are also served by a public, read-only API with no key.")}
            {api && (
              <>
                {" "}
                {tx("It holds {0} series in {1} datasets, from {2} to {3}.", {
                  0: api.series_count.toLocaleString("en-US"),
                  1: api.dataset_count,
                  2: api.start_date ? tx(api.start_date.slice(0, 7)) : "—",
                  3: api.end_date ? tx(api.end_date.slice(0, 7)) : "—",
                })}
              </>
            )}
          </p>
          <ul className="ml-4 list-disc space-y-1.5 marker:text-faint">
            <li>
              <a href="/api/v1" className={`${LINK} font-mono text-[12px]`}>/api/v1</a>{" "}
              <span className="text-muted-foreground">{tx("the index: endpoints, the series code format and worked examples")}</span>
            </li>
            <li>
              <a href="/api/v1/categories" className={`${LINK} font-mono text-[12px]`}>/api/v1/categories</a>{" "}
              <span className="text-muted-foreground">{tx("datasets and bank-group codes")}</span>
            </li>
            <li>
              <a href="/api/v1/serieList?type=csv" className={`${LINK} font-mono text-[12px]`}>/api/v1/serieList</a>{" "}
              <span className="text-muted-foreground">{tx("the series catalogue, as JSON or CSV")}</span>
            </li>
            <li>
              <code className="font-mono text-[12px] text-foreground">/api/v1/series</code>{" "}
              <span className="text-muted-foreground">{tx("observations for chosen series codes, as JSON or CSV")}</span>
            </li>
            <li>
              <a href="/api/v1/openapi.json" className={`${LINK} font-mono text-[12px]`}>/api/v1/openapi.json</a>{" "}
              <span className="text-muted-foreground">{tx("OpenAPI schema, for Postman, Swagger UI or a client generator")}</span>
            </li>
          </ul>
          <p className="text-[12.5px] text-muted-foreground">{tx("The data belongs to the institutions that publish it, and reuse stays subject to their terms. Please cite the original source, and Carthago as the distributor.")}</p>
        </Section>

        <Section id="methods" title="Method notes">
          <ul className="space-y-2.5">
            {METHOD_NOTES.map((n) => (
              <li key={n.id}>
                <Link href={`/methodology#${n.id}`} className={LINK}>{tx(n.title)}</Link>
                <span className="block text-[12.5px] text-muted-foreground">{tx(n.what)}</span>
              </li>
            ))}
          </ul>
        </Section>
      </div>

      <footer className="mt-9 border-t border-border pt-3 font-mono text-[8.5px] uppercase leading-relaxed tracking-[0.04em] text-faint">
        <Link href="/methodology" className="text-primary">{tx("Methodology")}</Link> ·{" "}
        <Link href="/about" className="text-primary">{tx("About")}</Link> ·{" "}
        <Link href="/" className="text-primary">{tx("Back to the dashboard")}</Link>
      </footer>
    </div>
  );
}
