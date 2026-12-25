/**
 * /actions — what Türkiye's banks DID, read out of the KAP filing stream.
 *
 * Replaces /earnings (a link directory) and /disclosures (a reverse-chron KAP
 * feed, 27% of it coupon plumbing). Every figure is computed at request time by
 * `bankActions()` (app/lib/kap-actions.ts) from the same news_items rows the
 * daily news cron already refreshes — no new source, table, column or workflow.
 * The classifier is deterministic (no LLM sets a category), and only
 * provably-mechanical filings are suppressed; see the lib header.
 *
 * `?ticker=AKBNK` renders one bank's acts (absorbs the old /disclosures?ticker=).
 */
import { localizeMetadata } from "@/i18n/metadata";
import { useText } from "@/i18n/use-text";
import { getText } from "@/i18n/server";
import type { Text } from "@/i18n/text";
import type { Metadata } from "next";
import type { ReactNode } from "react";
import Link from "next/link";
import { firstQueryValue, type QueryValue } from "@/app/lib/query-params";
import {
  bankActions,
  groupActs,
  type ActGroup,
  type ActionsData,
  type ClassifiedRow,
} from "@/app/lib/kap-actions";
import { latestEarnings, type EarningsEvent } from "@/app/lib/earnings";
import { ListPage } from "@/app/components/front/ListFront";
import { FullTable } from "@/app/components/front/economy-body";
import x from "@/app/economy/economy-body.module.css";
import {
  ReportDirectory,
  SectorFooter,
  SectorSection,
} from "@/app/components/sector-report";
import { BANK_NAMES } from "@/app/lib/bank_names";
import BankMark from "@/app/components/BankMark";

export const dynamic = "force-dynamic";

const pageMetadata: Metadata = {
  title: "Turkish Banks — Corporate Actions",
  description:
    "What Türkiye's banks are doing, classified from KAP filings: wholesale funding and capital instruments, rights issues and dividends, rating actions, and results season.",
  alternates: { canonical: "/actions" },
};

export async function generateMetadata(): Promise<Metadata> {
  return localizeMetadata(pageMetadata);
}

interface Props {
  searchParams: Promise<{ ticker?: QueryValue }>;
}

// ── formatting ──────────────────────────────────────────────────────────
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
function shortDate(iso: string | null | undefined): string {
  if (!iso) return "—";
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso);
  if (!m) return iso.slice(0, 10);
  return `${MONTHS[Number(m[2]) - 1] ?? m[2]} ${Number(m[3])}`;
}
function fmtPeriod(p: string | null): string {
  if (!p || p.length < 6) return p ?? "";
  return `${p.slice(4)} ${p.slice(0, 4)}`; // 2026Q1 → Q1 2026
}

/** The act in the reader's language: the kind of act and its stage are separate
 *  labels, and a rating names its agency. A Turkish subject passes through. */
function sayAct(tx: Text, gloss: string): string {
  const stage = /^(.+) — (CMB approval|completed)$/.exec(gloss);
  if (stage) return `${tx(stage[1])}, ${tx(stage[2])}`;
  const rating = /^(.+) rating action$/.exec(gloss);
  return rating && rating[1] !== "Credit" ? tx("{0} rating action", { 0: rating[1] }) : tx(gloss);
}

// ── small view pieces ───────────────────────────────────────────────────

/** One classified KAP act as a table row: date · bank · English gloss (with the
 *  Turkish original beneath, so the gloss is checkable) · an optional right cell. */
function FilingRow({ r, right, more }: { r: ClassifiedRow; right?: ReactNode; more?: ReactNode }) {
  const tx = useText();
  return (
    <tr>
      <td className="border-b border-hair py-2.5 pr-3 align-top text-[13px] whitespace-nowrap text-muted-foreground tabular-nums">
        {tx(shortDate(r.published_at))}
      </td>
      <td className="border-b border-hair py-2.5 pr-3 align-top">
        <Link
          href={`/actions?ticker=${r.ticker}`}
          className="inline-flex items-center gap-1.5 text-[13px] font-semibold text-foreground hover:text-primary"
        >
          <BankMark ticker={r.ticker} size={16} />
          {tx(r.ticker)}
        </Link>
      </td>
      <td className="border-b border-hair py-2.5 pr-3 align-top">
        <a
          href={r.url}
          target="_blank"
          rel="noopener noreferrer"
          className="text-[13.5px] leading-snug text-foreground hover:underline"
        >
          {sayAct(tx, r.gloss)}
        </a>
        {more}
        {r.summary && r.summary.trim() && (
          <span className="mt-0.5 block text-[13px] leading-snug text-faint line-clamp-1">
            {tx(r.summary)}
          </span>
        )}
      </td>
      {right !== undefined && (
        <td className="border-b border-hair py-2.5 align-top text-right whitespace-nowrap">{right}</td>
      )}
    </tr>
  );
}

/** One programme on one row: the newest filing, and every earlier one behind it. */
function ActRow({ g }: { g: ActGroup }) {
  const tx = useText();
  const rest = g.rows.slice(1);
  const oldest = g.rows[g.rows.length - 1];
  return <FilingRow r={g.head} more={rest.length > 0 && (
    <details className="mt-1 text-[13px] text-muted-foreground">
      <summary className="cursor-pointer text-primary">
        {tx.locale === "tr" ? `${g.rows.length} bildirim, ilki ${tx(shortDate(oldest.published_at))}` : `${g.rows.length} filings, the first on ${shortDate(oldest.published_at)}`}
      </summary>
      <span className="mt-1 flex flex-wrap gap-x-3 gap-y-1">
        {rest.map((r) => <a key={r.external_id} href={r.url} target="_blank" rel="noopener noreferrer" className="hover:text-foreground hover:underline">{tx(shortDate(r.published_at))}</a>)}
      </span>
    </details>
  )} />;
}

function TableHead({ cols }: { cols: string[] }) {
  const tx = useText();
  return (
    <thead>
      <tr>
        {cols.map((c, i) => (
          <th
            key={c}
            className={`border-b border-hair pb-1.5 text-[13px] font-normal text-faint ${
              i === cols.length - 1 && cols.length > 3 ? "text-right" : "text-left"
            }`}
          >
            {tx(c)}
          </th>
        ))}
      </tr>
    </thead>
  );
}

function Tag({ kind, children }: { kind: "offshore" | "domestic" | "tier2" | "muted"; children: ReactNode }) {
  const tone =
    kind === "offshore"
      ? "text-data border-data/30"
      : kind === "tier2"
        ? "text-warning border-warning/40"
        : kind === "domestic"
          ? "text-muted-foreground border-hair"
          : "text-faint border-hair";
  return (
    <span className={`rounded-[2px] border px-1.5 py-0.5 text-[13px] ${tone}`}>
      {children}
    </span>
  );
}

/** A white panel on the report ground — every table on this page sits in one. */
function Panel({ children }: { children: ReactNode }) {
  return <div className="min-w-0 overflow-x-auto rounded-[10px] border border-border bg-card px-5 py-4">{children}</div>;
}

function FundingTag({ r }: { r: ClassifiedRow }) {
  const tx = useText();
  if (/tier-2/i.test(r.gloss)) return <Tag kind="tier2">{tx("tier 2")}</Tag>;
  if (r.offshore) return <Tag kind="offshore">{tx("offshore")}</Tag>;
  return <Tag kind="domestic">{tx("domestic")}</Tag>;
}

/** Per-bank funding bars — the mockup's strip, computed from `funding.byBank`. */
function FundingStrip({ data }: { data: ActionsData }) {
  const tx = useText();
  const t = (en: string, tr: string) => (tx.locale === "tr" ? tr : en);
  const max = data.funding.byBank[0]?.n ?? 1;
  return (
    <div className="grid gap-1.5">
      {data.funding.byBank.map((b) => (
        <div key={b.ticker} className="grid grid-cols-[84px_1fr_118px] items-center gap-3">
          <Link
            href={`/actions?ticker=${b.ticker}`}
            className="flex items-center gap-1.5 text-[13px] font-semibold text-foreground hover:text-primary"
          >
            <BankMark ticker={b.ticker} size={16} />
            {tx(b.ticker)}
          </Link>
          <span className="h-3 rounded-[1px]" aria-hidden>
            <span
              className="block h-3 rounded-[1px] bg-data"
              style={{ width: `${Math.max(4, (b.n / max) * 100).toFixed(1)}%` }}
            />
          </span>
          <span className="text-right text-[13px] text-muted-foreground tabular-nums">
            {tx(b.n)}
            <span className="text-faint"> · {tx(b.offshore)}{t(" abroad", " yurt dışı")}</span>
          </span>
        </div>
      ))}
    </div>
  );
}

// ── results season (from bank_earnings, not news_items) ──────────────────
interface SeasonBank {
  ticker: string;
  filed: string | null;
  period: string | null;
  filingUrl: string | null;
  deckUrl: string | null;
  deckPeriod: string | null;
}
function buildSeason(events: EarningsEvent[]): { rows: SeasonBank[]; season: string | null; decks: number } {
  const byBank = new Map<string, SeasonBank>();
  for (const e of events) {
    const b =
      byBank.get(e.ticker) ??
      ({ ticker: e.ticker, filed: null, period: null, filingUrl: null, deckUrl: null, deckPeriod: null } as SeasonBank);
    if (e.kind === "results_filing" && (b.filed == null || e.event_date > b.filed)) {
      b.filed = e.event_date;
      b.period = e.period;
      b.filingUrl = e.url;
    }
    if (e.kind === "presentation_deck" && (b.deckPeriod == null || (e.period ?? "") > (b.deckPeriod ?? ""))) {
      b.deckUrl = e.url;
      b.deckPeriod = e.period;
    }
    byBank.set(e.ticker, b);
  }
  const rows = [...byBank.values()]
    .filter((b) => b.filed || b.deckUrl)
    .sort((a, b) => (b.filed ?? "").localeCompare(a.filed ?? ""));
  const season =
    rows
      .map((r) => r.period)
      .filter((p): p is string => !!p)
      .sort()
      .at(-1) ?? null;
  const decks = rows.filter((r) => r.deckUrl).length;
  return { rows, season, decks };
}

// ── page ─────────────────────────────────────────────────────────────────
export default async function ActionsPage({ searchParams }: Props) {
  const tx = await getText();
  const t = (en: string, tr: string) => (tx.locale === "tr" ? tr : en);
  const sp = await searchParams;
  const ticker = firstQueryValue(sp.ticker)?.trim().toUpperCase() || undefined;

  const [data, earnings] = await Promise.all([
    bankActions({ ticker }),
    latestEarnings(400),
  ]);

  const season = buildSeason(
    ticker ? earnings.filter((e) => e.ticker === ticker) : earnings,
  );

  const weeks = Math.max(1, Math.round(data.window.days / 7));
  const universe = data.filerUniverse || 11;

  // ── per-ticker focused view ────────────────────────────────────────────
  if (ticker) {
    const bank = BANK_NAMES[ticker] ?? ticker;
    const acts = data.funding.total + data.counts.capital + data.counts.rating + data.counts.material + data.counts.governance;
    const sections: [string, ClassifiedRow[], boolean][] = [
      ["Wholesale funding and capital instruments", data.funding.rows, true],
      ["Capital and shareholder events", data.capital, false],
      ["Rating actions", data.rating, false],
      ["Other material events", data.material, false],
      ["Governance and management", data.governance, false],
    ];
    return (
      <ListPage
        crumbs={[{ label: t("Banks", "Bankalar"), href: "/banks" }, { label: bank, href: `/banks/${ticker}` }, { label: t("Actions", "İşlemler") }]}
        name={bank}
        headline={t(`${acts} corporate actions filed over ${weeks} weeks`, `${weeks} haftada ${acts} kurumsal işlem bildirimi`)}
        lede={t(`Everything ${bank} filed on KAP that records an act. Routine notices are counted, not shown.`, `${bank} için KAP'ta bir işlemi kaydeden tüm bildirimler. Rutin bildirimler sayılır, gösterilmez.`)}
        record={<>{t("KAP filings, daily. Latest ", "KAP bildirimleri, günlük. Son bildirim ")}<b>{tx(shortDate(data.window.last))}</b></>}
        cells={[
          { label: t("Funding filings", "Fonlama bildirimleri"), value: String(data.funding.total), note: t(`${data.funding.offshore} to foreign markets`, `${data.funding.offshore} tanesi yurt dışına`) },
          { label: t("Capital events", "Sermaye olayları"), value: String(data.counts.capital) },
          { label: t("Rating actions", "Kredi notu işlemleri"), value: String(data.counts.rating) },
          { label: t("Other material events", "Diğer önemli olaylar"), value: String(data.counts.material) },
        ]}
      >
        {sections
          .filter(([, rows]) => rows.length > 0)
          .map(([title, rows, isFunding]) => (
            <SectorSection
              key={title}
              id={title.toLowerCase().replace(/[^a-z]+/g, "-")}
              title={tx(title)}
              description={tx(rows.length === 1 ? "1 filing." : "{0} filings.", { 0: rows.length })}
            >
              <Panel>
                <table className="w-full border-collapse">
                  <TableHead cols={isFunding ? ["Date", "Bank", "Act", "Type"] : ["Date", "Bank", "Act"]} />
                  <tbody>
                    {isFunding
                      ? rows.map((r) => <FilingRow key={r.external_id} r={r} right={<FundingTag r={r} />} />)
                      : groupActs(rows).map((g) => <ActRow key={g.head.external_id} g={g} />)}
                  </tbody>
                </table>
              </Panel>
            </SectorSection>
          ))}

        {season.rows.length > 0 && (
          <SectorSection id="results" title={tx("Results and presentations")} description={tx("KAP results filings and investor-relations decks.")}>
            <Panel>
              <table className="w-full border-collapse">
                <TableHead cols={["Filed", "Report", "Deck"]} />
                <tbody>
                  {season.rows.map((b) => (
                    <tr key={b.ticker}>
                      <td className="border-b border-hair py-2.5 pr-3 text-[13px] whitespace-nowrap text-muted-foreground tabular-nums">
                        {tx(shortDate(b.filed))}
                      </td>
                      <td className="border-b border-hair py-2.5 pr-3 text-[13.5px] text-foreground">
                        {b.filingUrl ? (
                          <a href={b.filingUrl} target="_blank" rel="noopener noreferrer" className="hover:underline">
                            {tx(fmtPeriod(b.period) || "Financial report")}{tx(" — KAP filing ↗")}</a>
                        ) : (
                          "—"
                        )}
                      </td>
                      <td className="border-b border-hair py-2.5 text-right text-[13px]">
                        {b.deckUrl ? (
                          <a href={b.deckUrl} target="_blank" rel="noopener noreferrer" className="text-primary hover:underline">
                            {tx(fmtPeriod(b.deckPeriod))}{tx(" deck ↗")}</a>
                        ) : (
                          <span className="text-faint">—</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </Panel>
          </SectorSection>
        )}

        {data.routineCount > 0 && (
          <p className="mt-8 text-[13px] text-muted-foreground">
            {tx(data.routineCount)}{tx(" routine filing")}{tx(data.routineCount === 1 ? "" : "s")}{tx(" suppressed for ")}{tx(ticker)}{tx(" — coupon payments, redemptions, dematerialisation notices and information forms.")}{" "}
            <a href={`https://www.kap.org.tr/en/bldsm/${ticker}`} target="_blank" rel="noopener noreferrer" className="text-primary hover:underline">{tx("All ")}{tx(ticker)}{tx(" filings on KAP ↗")}</a>
          </p>
        )}

        <ReportDirectory
          title="Related"
          links={[
            { href: `/banks/${ticker}`, title: ticker, description: "The bank's page: results, trends and peers" },
            { href: "/actions", title: "All bank actions", description: "Funding, ratings and capital events across the sector" },
            { href: "/ownership", title: "Ownership", description: "Shareholders and subsidiaries" },
          ]}
        />
        <SectorFooter />
      </ListPage>
    );
  }

  // ── cross-bank view ────────────────────────────────────────────────────

  // Computed headline facts — counts only. The KAP feed holds ~10 weeks with no
  // history, so no trend verb ("reopened", "surged") is asserted; the numbers
  // carry it. Second line names the standout events only when they exist.
  const rights = data.capital.find((r) => /Rights/i.test(r.gloss));
  const buyback = data.capital.find((r) => /buyback/i.test(r.gloss));
  const legal = data.material.find((r) => /Litigation/i.test(r.gloss));
  const nplSales = data.material.filter((r) => /NPL/i.test(r.gloss));

  const capital = groupActs(data.capital);
  const capBits: string[] = [];
  if (rights) capBits.push(tx("a rights issue at {0}", {0: rights.ticker}));
  if (buyback) capBits.push(tx("a buyback at {0}", {0: buyback.ticker}));
  if (nplSales.length)
    capBits.push(
      tx("{0} loan-portfolio sale{1} ({2})", {0: nplSales.length, 1: nplSales.length === 1 ? "" : "s", 2: [...new Set(nplSales.map((r) => r.ticker))].join(", ")}),
    );
  if (legal) capBits.push(tx("a live legal proceeding at {0}", {0: legal.ticker}));

  return (
    <ListPage
      crumbs={[{ label: t("Banks", "Bankalar"), href: "/banks" }, { label: t("Actions", "İşlemler") }]}
      name={t("Bank actions", "Banka işlemleri")}
      headline={t(
        `Banks made ${data.funding.total} funding filings in ${weeks} weeks`,
        `Bankalar ${weeks} haftada ${data.funding.total} fonlama bildirimi yaptı`,
      )}
      lede={t("What the banks did, read from their KAP filings: wholesale funding, capital and shareholder events, rating actions and results. Routine notices are counted, not shown.", "Bankaların ne yaptığı, KAP bildirimlerinden: toptan fonlama, sermaye ve ortaklık olayları, kredi notu işlemleri ve sonuçlar. Rutin bildirimler sayılır, gösterilmez.")}
      record={<>{t("KAP filings, daily. Latest ", "KAP bildirimleri, günlük. Son bildirim ")}<b>{tx(shortDate(data.window.last))}</b></>}
      cells={[
        { label: t("Funding filings", "Fonlama bildirimleri"), value: String(data.funding.total), note: t(`Over ${weeks} weeks on record`, `Kayıttaki ${weeks} haftada`), href: "#funding" },
        { label: t("To foreign markets", "Yurt dışına"), value: String(data.funding.offshore), note: t("Bonds, GMTN programmes, syndications", "Tahvil, GMTN programı, sendikasyon"), href: "#funding" },
        { label: t("Banks raising funds", "Fonlama yapan bankalar"), value: String(data.funding.funders), note: t(`Of the ${universe} that file on KAP`, `KAP'a bildirim yapan ${universe} banka içinde`), href: "#funding" },
        { label: t("Capital events", "Sermaye olayları"), value: String(data.counts.capital), note: rights ? t(`Including a rights issue at ${rights.ticker}`, `${rights.ticker} bedelli artırımı dahil`) : t("Rights issues, dividends, buybacks", "Bedelli artırım, temettü, geri alım"), href: "#capital" },
        { label: t("Rating actions", "Kredi notu işlemleri"), value: String(data.counts.rating), note: t(`At ${data.bankCounts.rating} banks`, `${data.bankCounts.rating} bankada`), href: "#ratings" },
        { label: t("Results season", "Sonuç dönemi"), value: season.season ? tx(fmtPeriod(season.season)) : "—", note: t(`${season.rows.filter((r) => r.filed).length} banks filed, ${season.decks} decks collected`, `${season.rows.filter((r) => r.filed).length} banka raporladı, ${season.decks} sunum toplandı`), href: "#results" },
      ]}
    >
        {/* Wholesale funding, opened by the computed read */}
        <SectorSection
          id="funding"
          title={tx("Wholesale funding and capital instruments")}
          description={
            <>
              <p className="text-foreground">
                <b className="font-semibold">{tx(data.funding.funders)}</b>{tx(" of the ")}{tx(universe)}{tx(" banks that file on KAP raised wholesale funding in the ")}{tx(weeks)}{tx(" weeks on record — ")}<b className="font-semibold tabular-nums">{tx(data.funding.total)}</b>{" "}{tx("issuance approvals, ")}<b className="font-semibold tabular-nums">{tx(data.funding.offshore)}</b>{tx(" of them to foreign markets (bonds, GMTN programmes, Tier-2 sub-debt, syndication).")}</p>
              {capBits.length > 0 && (
                <p className="mt-1.5">{tx("Beyond funding, the window holds ")}{tx(capBits.join("; "))}{tx(". Everything else in the KAP stream —")}{" "}
                  {tx(data.routineCount)}{tx(" coupon notices, redemptions and information forms — is counted below, not shown.")}</p>
              )}
            </>
          }
        >
          <Panel>
            <div className="grid gap-8 lg:grid-cols-[minmax(260px,340px)_1fr]">
              <div>
                <h3 className="mb-3 text-[13px] font-semibold text-foreground">{tx("Filings per bank")}</h3>
                <FundingStrip data={data} />
                <p className="mt-3 text-[13px] leading-snug text-muted-foreground">{tx("Counts, not amounts.")}</p>
              </div>
              <div>
                <table className="w-full border-collapse">
                  <TableHead cols={["Date", "Bank", "Act", "Type"]} />
                  <tbody>
                    {data.funding.rows.slice(0, 12).map((r) => (
                      <FilingRow key={r.external_id} r={r} right={<FundingTag r={r} />} />
                    ))}
                  </tbody>
                </table>
                {data.funding.rows.length > 12 && (
                  <p className="mt-2 text-[13px] text-faint">{tx("latest 12 of ")}{tx(data.funding.rows.length)}
                  </p>
                )}
              </div>
            </div>
          </Panel>
        </SectorSection>

        {/* Capital events */}
        {data.capital.length > 0 && (
          <SectorSection id="capital" title={tx("Capital and shareholder events")} description={tx("Rights issues, dividends, buybacks and issuance ceilings.")}>
            <Panel>
            <table className="w-full border-collapse">
              <TableHead cols={["Date", "Bank", "Act"]} />
              <tbody>
                {capital.slice(0, 12).map((g) => <ActRow key={g.head.external_id} g={g} />)}
              </tbody>
            </table>
            {capital.length > 12 && (
              <div className={x.tables}><FullTable summary={t(`${capital.length - 12} older events`, `Daha eski ${capital.length - 12} olay`)}>
                <table className="w-full border-collapse">
                  <TableHead cols={["Date", "Bank", "Act"]} />
                  <tbody>{capital.slice(12).map((g) => <ActRow key={g.head.external_id} g={g} />)}</tbody>
                </table>
              </FullTable></div>
            )}
            </Panel>
          </SectorSection>
        )}

        {/* Rating actions */}
        {data.rating.length > 0 && (
          <SectorSection id="ratings" title={tx("Rating actions")} description={tx("{0} filings across {1} banks.", {0: data.rating.length, 1: data.bankCounts.rating})}>
            <Panel>
            <table className="w-full border-collapse">
              <TableHead cols={["Date", "Bank", "Agency", "Filing"]} />
              <tbody>
                {data.rating.map((r) => (
                  <tr key={r.external_id}>
                    <td className="border-b border-hair py-2.5 pr-3 text-[13px] whitespace-nowrap text-muted-foreground tabular-nums">
                      {tx(shortDate(r.published_at))}
                    </td>
                    <td className="border-b border-hair py-2.5 pr-3">
                      <Link href={`/actions?ticker=${r.ticker}`} className="inline-flex items-center gap-1.5 text-[13px] font-semibold text-foreground hover:text-primary">
                        <BankMark ticker={r.ticker} size={16} />
                        {tx(r.ticker)}
                      </Link>
                    </td>
                    <td className="border-b border-hair py-2.5 pr-3 text-[13px] font-medium text-foreground">
                      {tx(r.agency ?? "—")}
                    </td>
                    <td className="border-b border-hair py-2.5 text-right text-[13px]">
                      <a href={r.url} target="_blank" rel="noopener noreferrer" className="text-foreground hover:underline">
                        {tx(r.summary?.trim() || "rating filing")} ↗
                      </a>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            </Panel>
          </SectorSection>
        )}

        {/* Other material events */}
        {data.material.length > 0 && (
          <SectorSection id="material" title={tx("Other material events")} description={tx("Portfolio sales, litigation and business development: genuine events that are not funding, capital, ratings or results. Anything the classifier cannot place lands here, visible and never suppressed.")}>
            <Panel>
            <table className="w-full border-collapse">
              <TableHead cols={["Date", "Bank", "Act"]} />
              <tbody>
                {data.material.slice(0, 12).map((r) => (
                  <FilingRow key={r.external_id} r={r} />
                ))}
              </tbody>
            </table>
                        </Panel>
          </SectorSection>
        )}

        {/* Results season */}
        {season.rows.length > 0 && (
          <SectorSection id="results" title={tx("Results season")} description={tx(season.season ? tx("{0}: KAP filing dates and investor-relations decks.", {0: fmtPeriod(season.season)}) : "KAP filing dates and investor-relations decks.")}>
            <Panel>
            <table className="w-full border-collapse">
              <TableHead cols={["Filed", "Bank", "Report", "Deck"]} />
              <tbody>
                {season.rows.map((b) => (
                  <tr key={b.ticker}>
                    <td className="border-b border-hair py-2.5 pr-3 text-[13px] whitespace-nowrap text-muted-foreground tabular-nums">
                      {tx(shortDate(b.filed))}
                    </td>
                    <td className="border-b border-hair py-2.5 pr-3">
                      <Link href={`/actions?ticker=${b.ticker}`} className="inline-flex items-center gap-1.5 text-[13px] font-semibold text-foreground hover:text-primary">
                        <BankMark ticker={b.ticker} size={16} />
                        {tx(b.ticker)}
                      </Link>
                    </td>
                    <td className="border-b border-hair py-2.5 pr-3 text-[13px] text-foreground">
                      {b.filingUrl ? (
                        <a href={b.filingUrl} target="_blank" rel="noopener noreferrer" className="hover:underline">
                          {tx(fmtPeriod(b.period) || "Financial report")}{tx(" — KAP filing ↗")}</a>
                      ) : (
                        <span className="text-faint">{tx("deck only")}</span>
                      )}
                    </td>
                    <td className="border-b border-hair py-2.5 text-right text-[13px]">
                      {b.deckUrl ? (
                        <a href={b.deckUrl} target="_blank" rel="noopener noreferrer" className="text-primary hover:underline">
                          {tx(fmtPeriod(b.deckPeriod))}{tx(" deck ↗")}</a>
                      ) : (
                        <span className="text-faint">—</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="mt-3 text-[13px] leading-snug text-faint">{tx("Turkish banks do not file earnings-call invitations on KAP and no free transcript feed exists, so there is no call calendar. Results filings and decks cover the ")}{tx(season.decks ? "listed" : "")}{tx(" banks with public IR archives.")}</p>
            </Panel>
          </SectorSection>
        )}

        {/* Governance */}
        {data.governance.length > 0 && (
          <SectorSection id="governance" title={tx("Governance and management")} description={tx("The latest {1} of {0} filings.", {0: data.governance.length, 1: Math.min(8, data.governance.length)})}>
            <Panel>
            <table className="w-full border-collapse">
              <TableHead cols={["Date", "Bank", "Act"]} />
              <tbody>
                {data.governance.slice(0, 8).map((r) => (
                  <FilingRow key={r.external_id} r={r} />
                ))}
              </tbody>
            </table>
            </Panel>
          </SectorSection>
        )}

        {/* Suppressed routine */}
        <SectorSection id="routine" title={tx("Suppressed as routine")} description={tx("Counted, not shown.")}>
          <Panel>
          <div className="flex flex-wrap items-baseline gap-x-4 gap-y-1">
            <span className="text-[20px] font-semibold text-muted-foreground tabular-nums">
              {tx(data.routineCount)}
            </span>
            <span className="max-w-[62ch] text-[13px] leading-snug text-muted-foreground">{tx("coupon-payment notices, redemptions, dematerialisation notices, issuance-ceiling maintenance, company-information forms and third-party IPO intermediation — filings a bank makes because a rule requires it, not because anything happened.")}</span>
          </div>
          {data.routineSample.length > 0 && (
            <details className="mt-3">
              <summary className="cursor-pointer text-[13px] text-primary">{tx("Show a sample")}</summary>
              <table className="mt-2 w-full border-collapse">
                <TableHead cols={["Date", "Bank", "Filing"]} />
                <tbody>
                  {data.routineSample.map((r) => (
                    <FilingRow key={r.external_id} r={r} />
                  ))}
                </tbody>
              </table>
            </details>
          )}
          </Panel>
        </SectorSection>

        {/* The gap */}
        <SectorSection id="gap" title={tx("What this page cannot say yet")}>
          <div className="max-w-[80ch] space-y-2 border-l-2 border-warning pl-4 text-[14px] leading-relaxed text-muted-foreground">
            <p>{tx("Each KAP filing has a detail form with the amount, ISIN, maturity and coupon. This page reads only the title and summary line, so it can say that a bank went to foreign markets but not for how much, for how long or at what price.")}{" "}<b className="font-semibold text-foreground">{tx("It counts acts; it does not measure them.")}</b></p>
            <p>{tx("The feed reaches back to ")}<b className="font-semibold text-foreground">{tx(shortDate(data.window.first))}</b>{tx(" — KAP's own window — so a quarter-on-quarter issuance series needs a backfill before it can exist.")}</p>
          </div>
        </SectorSection>

      <ReportDirectory
        title="Related"
        links={[
          { href: "/banks", title: "Banks", description: "Size, returns, asset quality and capital, bank by bank" },
          { href: "/ownership", title: "Ownership", description: "Shareholders and subsidiaries" },
          { href: "/regulation", title: "Regulation", description: "Rules in force and the regulators' decisions" },
        ]}
      />
      <SectorFooter />
    </ListPage>
  );
}
