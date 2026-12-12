"use client";

/**
 * "How quickly deposits can leave" — the bank's deposits by remaining
 * maturity and the share of its savings inside the insurance limit, against
 * its peers (lib/note-summary.ts). Every sentence is computed from the rows.
 */
import { Card } from "@/app/components/ui/card";
import SmallMultiplesTrend from "@/app/components/SmallMultiplesTrend";
import { nf } from "@/app/lib/chart-format";
import type { PeerBandRow } from "@/app/lib/bank-brief";
import type { DepositProfileRow } from "@/app/lib/note-summary";
import { formatUnitLabel } from "@/i18n/format";
import { useText } from "@/i18n/use-text";

const BUCKETS = [
  { key: "demand", label: "On demand", alpha: 1 },
  { key: "upTo1m", label: "Up to 1 month", alpha: 0.7 },
  { key: "m1to3", label: "1–3 months", alpha: 0.45 },
  { key: "m3to12", label: "3–12 months", alpha: 0.25 },
  { key: "over1y", label: "Over 1 year", alpha: 0.12 },
] as const;
type BucketKey = (typeof BUCKETS)[number]["key"];

export default function DepositProfilePanel({
  bankName,
  rows,
  peerLatest,
  rankLabel,
  field,
  band,
  universe,
}: {
  bankName: string;
  /** This bank's rows, ascending by period. */
  rows: DepositProfileRow[];
  /** Peer median per bucket and for the insured share, at this bank's latest quarter. */
  peerLatest: (Record<BucketKey, number> & { insured: number | null; n: number }) | null;
  /** Place by share due within a month, most short-dated first ("3rd"). */
  rankLabel: string | null;
  field: number;
  /** Peers' share due within a month, by period (peerBandsOf). */
  band: PeerBandRow[] | null;
  universe: string | null;
}) {
  const tx = useText();
  const locale = tx.locale === "tr" ? "tr-TR" : "en-US";
  const latest = rows.at(-1);
  if (!latest) return null;

  const pct = (v: number, d = 1) => (tx.locale === "tr" ? `%${nf(v, d, locale)}` : `${nf(v, d, locale)}%`);
  const bn = (thousand: number) => {
    const x = thousand / 1e6;
    return formatUnitLabel(`₺${nf(x, x >= 10 ? 0 : 1, locale)}bn`, tx.locale);
  };
  const quarter = tx(latest.period);
  const peerWithin = peerLatest ? peerLatest.demand + peerLatest.upTo1m : null;

  const parts: string[] = [
    tx("At {0}, {1} of {2}'s {3} of deposits were on demand or due within a month.", {
      0: quarter, 1: pct(latest.withinMonth), 2: bankName, 3: bn(latest.total),
    }),
  ];
  if (peerWithin != null && universe) {
    parts.push(tx("The median for {0} was {1}.", { 0: tx(universe), 1: pct(peerWithin) }));
  }
  if (latest.insured != null) {
    parts.push(tx("{0} of its savings deposits sat inside the deposit-insurance limit.", { 0: pct(latest.insured) }));
  }
  if (rankLabel && field > 1) {
    parts.push(
      rankLabel === "1st" || rankLabel === "1."
        ? tx("It is the most short-dated of the {0} banks whose note could be read for {1}.", { 0: field, 1: quarter })
        : tx("It is {0} most short-dated of the {1} banks whose note could be read for {2}.", { 0: rankLabel, 1: field, 2: quarter }),
    );
  }

  const trend = rows.map((r) => ({ period: r.period, bank_type_code: "SHORT", value: r.withinMonth }));
  // Peer medians are taken bucket by bucket, so they need not sum to 100:
  // the bar is drawn on its own sum, the table prints the medians as they are.
  const bar = (shares: Record<BucketKey, number>) => {
    const sum = BUCKETS.reduce((a, b) => a + Math.max(0, shares[b.key]), 0) || 1;
    return (
      <div className="flex h-3 w-full overflow-hidden rounded-full bg-muted" aria-hidden>
        {BUCKETS.map((b) => (
          <div key={b.key} style={{ width: `${(Math.max(0, shares[b.key]) / sum) * 100}%`, background: "var(--chart-1)", opacity: b.alpha }} />
        ))}
      </div>
    );
  };

  return (
    <Card className="mt-4 p-5">
      <h3 className="text-[15px] font-semibold text-foreground">{tx("How quickly deposits can leave")}</h3>
      <p className="mt-0.5 max-w-[40rem] text-[13px] leading-snug text-muted-foreground">
        {tx("Deposits by time left to maturity, and how much of the savings is insured, from the bank's audited notes.")}
      </p>

      <div className="mt-4 grid gap-5 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
        <div>
          <div className="flex flex-wrap items-baseline gap-x-6 gap-y-2">
            <div>
              <div className="text-[12px] text-muted-foreground">{tx("Due within a month")}</div>
              <div className="text-[28px] font-semibold tabular-nums text-foreground">{pct(latest.withinMonth)}</div>
            </div>
            {peerWithin != null && universe && (
              <div>
                <div className="text-[12px] text-muted-foreground">{tx("Median of {0}", { 0: tx(universe) })}</div>
                <div className="text-[28px] font-semibold tabular-nums text-muted-foreground">{pct(peerWithin)}</div>
              </div>
            )}
            {latest.insured != null && (
              <div>
                <div className="text-[12px] text-muted-foreground">{tx("Savings inside the insurance limit")}</div>
                <div className="text-[28px] font-semibold tabular-nums text-foreground">{pct(latest.insured)}</div>
              </div>
            )}
          </div>
          <p className="mt-3 text-[14px] leading-snug text-foreground">{parts.join(" ")}</p>

          <h4 className="mt-5 text-[12px] font-semibold text-muted-foreground">{tx("Time left to maturity, {0}", { 0: quarter })}</h4>
          <div className="mt-2 grid grid-cols-[minmax(0,7rem)_minmax(0,1fr)] items-center gap-x-3 gap-y-2 text-[13px]">
            <div className="truncate text-foreground">{bankName}</div>
            {bar(latest)}
            {peerLatest && universe && (
              <>
                <div className="truncate text-muted-foreground">{tx("Median")}</div>
                {bar(peerLatest)}
              </>
            )}
          </div>
          <table className="mt-3 w-full text-[13px] tabular-nums">
            <thead>
              <tr className="text-[12px] text-muted-foreground">
                <th className="py-1 text-left font-normal" />
                <th className="py-1 text-right font-normal">{tx("This bank")}</th>
                {peerLatest && <th className="py-1 text-right font-normal">{tx("Median")}</th>}
              </tr>
            </thead>
            <tbody>
              {BUCKETS.map((b) => (
                <tr key={b.key} className="border-t border-hair">
                  <td className="py-1 text-left">
                    <span className="mr-2 inline-block h-2.5 w-2.5 rounded-sm align-middle" style={{ background: "var(--chart-1)", opacity: b.alpha }} aria-hidden />
                    {tx(b.label)}
                  </td>
                  <td className="py-1 text-right text-foreground">{pct(latest[b.key])}</td>
                  {peerLatest && <td className="py-1 text-right text-muted-foreground">{pct(peerLatest[b.key])}</td>}
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {trend.length >= 3 && (
          <SmallMultiplesTrend
            data={trend}
            seriesLabels={{ SHORT: "Due within a month, % of deposits" }}
            title={tx("How it has moved")}
            description={tx("On demand plus up to one month, each quarter the note was printed and read.")}
            yFormat="pct"
            decimals={1}
            deltaPeriods={4}
            deltaLabel="4q"
            height={150}
            columns={1}
            independentScales
            bands={band ? { SHORT: band } : undefined}
            bandLabel={universe ?? undefined}
          />
        )}
      </div>

      <p className="mt-4 text-[12px] leading-snug text-muted-foreground">
        {tx(
          "From the audited notes on deposits by maturity and on deposit insurance. The five buckets add up to the note's total, which matches the balance sheet; a filing whose buckets do not add up is left out rather than estimated. Up to one month includes 7-day notice accounts, and over one year includes accumulating accounts. The insured share covers savings deposits only.",
        )}
      </p>
    </Card>
  );
}
