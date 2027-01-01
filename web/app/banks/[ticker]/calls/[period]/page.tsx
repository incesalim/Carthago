/**
 * /banks/[ticker]/calls/[period] — the earnings-call transcript reader.
 *
 * One call, rendered turn by turn with the speaker and the role the source
 * tagged them with. Deliberately plain: this is a document to read, so the page
 * is a column of prose with a mono meta band above it, not a dashboard.
 *
 * Two honesty notes are rendered from the row's own counters rather than
 * asserted in prose:
 *   - unresolved speaker markers ('[indiscernible]'), which is why analyst
 *     identity on these transcripts is not something to key on;
 *   - that the figures spoken aloud are transcription, not extraction — the
 *     audited numbers live in the bank_audit_* lanes and on the bank page.
 */
import { getText } from "@/i18n/server";
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { callDetail, TRANSCRIPT_BANKS } from "@/app/lib/transcripts";
import { bankDisplayName } from "@/app/lib/bank_names";
import { SecHead } from "@/app/components/desk";
import { SectorFooter } from "@/app/components/sector-report";
import { ListPage } from "@/app/components/front/ListFront";
import { nf } from "@/app/lib/chart-format";

export const dynamic = "force-dynamic";

interface Props {
  params: Promise<{ ticker: string; period: string }>;
}

/** "2026Q1" → "Q1 2026". */
function fmtPeriod(p: string): string {
  return p.length < 6 ? p : `${p.slice(4)} ${p.slice(0, 4)}`;
}

/** ISO date → "28 Apr 2026". */
function fmtDate(iso: string | null): string | null {
  if (!iso) return null;
  const t = Date.parse(iso);
  if (Number.isNaN(t)) return null;
  return new Date(t).toLocaleDateString("en-GB", {
    day: "2-digit",
    month: "short",
    year: "numeric",
  });
}

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const tx = await getText();
  const { ticker: raw, period: rawPeriod } = await params;
  const ticker = raw.toUpperCase();
  const period = rawPeriod.toUpperCase();
  const name = bankDisplayName(ticker);
  const title = tx("{0} — {1} earnings call transcript", {0: name, 1: fmtPeriod(period)});
  return {
    title,
    description: tx("Full transcript of the {0} ({1}) {2} earnings call: management remarks and the analyst Q&A.", {0: name, 1: ticker, 2: fmtPeriod(period)}),
    alternates: { canonical: `/banks/${ticker}/calls/${period}` },
  };
}

export default async function CallTranscriptPage({ params }: Props) {
  const tx = await getText();
  const { ticker: raw, period: rawPeriod } = await params;
  const ticker = raw.toUpperCase();
  const period = rawPeriod.toUpperCase();

  if (!TRANSCRIPT_BANKS.has(ticker)) notFound();
  const call = await callDetail(ticker, period);
  if (!call) notFound();

  const name = bankDisplayName(ticker);
  const t = (en: string, tr: string) => (tx.locale === "tr" ? tr : en);
  const count = (v: number | null) => (v == null ? "—" : nf(v, 0, tx.locale === "tr" ? "tr-TR" : "en-US"));
  const date = fmtDate(call.call_date);
  const unresolved = call.indiscernible_count ?? 0;

  return (
    <ListPage
      crumbs={[{ label: t("Banks", "Bankalar"), href: "/banks" }, { label: name, href: `/banks/${ticker}` }, { label: t("Earnings call", "Sonuç toplantısı") }]}
      name={name}
      headline={t(`${fmtPeriod(period)} earnings call`, `${period.slice(0, 4)} ${period.slice(5)}. çeyrek sonuç toplantısı`)}
      record={<>{date ? tx("Call held {0}", { 0: date }) : tx("Call date not stated by the source")}{" · "}<a href={call.source_url} target="_blank" rel="noopener noreferrer" className="text-primary hover:underline">{tx("source ↗")}</a></>}
      cells={[
        { label: t("Turns", "Söz alma"), value: count(call.turn_count) },
        { label: t("Words", "Kelime"), value: count(call.word_count) },
        { label: t("Speakers", "Konuşmacı"), value: count(call.speaker_count) },
        { label: t("Analyst turns", "Analistlerin söz alması"), value: count(call.analyst_turn_count) },
      ]}
      front={<div className="max-w-[820px]">
      <p className="mt-6 text-[14px] leading-relaxed text-muted-foreground">{tx("Machine transcription of the bank's own investor call.")}{unresolved > 0 && (
          <>
            {" "}{tx("The source left ")}{tx(nf(unresolved, 0))}{tx(" speaker reference")}{tx(unresolved === 1 ? "" : "s")}{tx(" unresolved in this call, so who asked a given question is not reliable here.")}</>
        )}{" "}{tx("Figures are spoken aloud and transcribed, not extracted — the audited numbers are on the")}{" "}
        <Link href={`/banks/${ticker}`} className="text-primary hover:underline">
          {tx(ticker)}{tx(" financials")}</Link>
        .
      </p>

      <div className="mt-8">
        <SecHead title={tx("Transcript")} meta={tx(call.title ?? undefined)} />
        {call.turns.length === 0 ? (
          <p className="mt-3 text-[14px] italic text-muted-foreground">{tx("The stored transcript for this call has no readable turns. Follow the source link above.")}</p>
        ) : (
          <div className="mt-4 space-y-6">
            {call.turns.map((turn) => (
              <article key={turn.seq}>
                <div className="mb-1 flex items-baseline gap-2">
                  <span className="text-[14px] font-bold text-foreground">
                    {tx(turn.speaker ?? "Unattributed")}
                  </span>
                  {turn.role && (
                    <span className="text-[13px] text-muted-foreground">
                      {tx(turn.role)}
                    </span>
                  )}
                </div>
                <p className="whitespace-pre-line text-[16px] leading-relaxed text-foreground">
                  {tx(turn.text)}
                </p>
              </article>
            ))}
          </div>
        )}
      </div>

      </div>}
    >
      <SectorFooter />
    </ListPage>
  );
}
