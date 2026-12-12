"use client";

/**
 * "Lending to its own group" — the bank's loans to its risk group (its
 * subsidiaries and associates, its shareholders, and other companies in the
 * group), against its loan book, its capital and its peers
 * (lib/note-summary.ts). Descriptive only: every sentence is computed.
 */
import { Card } from "@/app/components/ui/card";
import SmallMultiplesTrend from "@/app/components/SmallMultiplesTrend";
import { nf } from "@/app/lib/chart-format";
import type { PeerBandRow } from "@/app/lib/bank-brief";
import type { RelatedLendingRow } from "@/app/lib/note-summary";
import { formatUnitLabel } from "@/i18n/format";
import { useText } from "@/i18n/use-text";

const PARTIES = [
  { key: "subsidiaries", label: "Subsidiaries and associates" },
  { key: "shareholders", label: "Shareholders" },
  { key: "otherGroup", label: "Other companies in the group" },
] as const;

export default function RelatedLendingPanel({
  bankName,
  rows,
  peerMid,
  rankLabel,
  field,
  band,
  universe,
}: {
  bankName: string;
  /** This bank's rows, ascending by period. */
  rows: RelatedLendingRow[];
  /** Peers' median share of loans at this bank's latest quarter. */
  peerMid: number | null;
  /** Place by share of loans, highest first ("5th"). */
  rankLabel: string | null;
  field: number;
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
    return formatUnitLabel(`₺${nf(x, x >= 10 ? 0 : x >= 1 ? 1 : 2, locale)}bn`, tx.locale);
  };
  const quarter = tx(latest.period);

  const parts: string[] = [
    latest.pctLoans != null
      ? tx("At {0}, {1} had {2} of cash loans outstanding to its own risk group, {3} of its loan book.", {
          0: quarter, 1: bankName, 2: bn(latest.cash), 3: pct(latest.pctLoans, 2),
        })
      : tx("At {0}, {1} had {2} of cash loans outstanding to its own risk group.", { 0: quarter, 1: bankName, 2: bn(latest.cash) }),
  ];
  if (peerMid != null && universe && latest.pctLoans != null) {
    parts.push(tx("The median for {0} was {1}.", { 0: tx(universe), 1: pct(peerMid, 2) }));
  }
  if (latest.pctCapital != null) {
    parts.push(
      latest.nonCash != null && latest.nonCash > 0
        ? tx("With {0} of non-cash loans such as guarantees, lending to the group came to {1} of its regulatory capital.", {
            0: bn(latest.nonCash), 1: pct(latest.pctCapital),
          })
        : tx("That came to {0} of its regulatory capital.", { 0: pct(latest.pctCapital) }),
    );
  }
  if (rankLabel && field > 1) {
    parts.push(
      rankLabel === "1st" || rankLabel === "1."
        ? tx("It is the highest of the {0} banks whose note could be read for {1}.", { 0: field, 1: quarter })
        : tx("It is {0} highest of the {1} banks whose note could be read for {2}.", { 0: rankLabel, 1: field, 2: quarter }),
    );
  }

  const parties = PARTIES.map((p) => ({ ...p, v: latest[p.key] })).filter((p) => p.v != null) as Array<
    (typeof PARTIES)[number] & { v: number }
  >;
  const maxParty = Math.max(...parties.map((p) => p.v), 1e-9);
  const trend = rows
    .filter((r) => r.pctLoans != null)
    .map((r) => ({ period: r.period, bank_type_code: "RG", value: r.pctLoans }));

  return (
    <Card className="mt-4 p-5">
      <h3 className="text-[15px] font-semibold text-foreground">{tx("Lending to its own group")}</h3>
      <p className="mt-0.5 max-w-[40rem] text-[13px] leading-snug text-muted-foreground">
        {tx("Loans to the bank's risk group: its subsidiaries and associates, its shareholders and other companies under common control, from the audited notes.")}
      </p>

      <div className="mt-4 grid gap-5 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
        <div>
          <div className="flex flex-wrap items-baseline gap-x-6 gap-y-2">
            {latest.pctLoans != null && (
              <div>
                <div className="text-[12px] text-muted-foreground">{tx("Cash loans to the group, % of loans")}</div>
                <div className="text-[28px] font-semibold tabular-nums text-foreground">{pct(latest.pctLoans, 2)}</div>
              </div>
            )}
            {peerMid != null && universe && latest.pctLoans != null && (
              <div>
                <div className="text-[12px] text-muted-foreground">{tx("Median of {0}", { 0: tx(universe) })}</div>
                <div className="text-[28px] font-semibold tabular-nums text-muted-foreground">{pct(peerMid, 2)}</div>
              </div>
            )}
            {latest.pctCapital != null && (
              <div>
                <div className="text-[12px] text-muted-foreground">{tx("All group loans, % of capital")}</div>
                <div className="text-[28px] font-semibold tabular-nums text-foreground">{pct(latest.pctCapital)}</div>
              </div>
            )}
          </div>
          <p className="mt-3 text-[14px] leading-snug text-foreground">{parts.join(" ")}</p>

          {parties.length > 0 && (
            <>
              <h4 className="mt-5 text-[12px] font-semibold text-muted-foreground">{tx("Cash loans by borrower, {0}", { 0: quarter })}</h4>
              <div className="mt-2 space-y-3">
                {parties.map((p) => (
                  <div key={p.key} className="text-[13px]">
                    <div className="flex items-baseline justify-between gap-3">
                      <span className="text-muted-foreground">{tx(p.label)}</span>
                      <span className="tabular-nums text-foreground">{bn(p.v)}</span>
                    </div>
                    <div className="mt-1 h-2.5 rounded-full bg-muted">
                      <div className="h-2.5 rounded-full" style={{ width: `${(p.v / maxParty) * 100}%`, background: "var(--chart-1)" }} />
                    </div>
                  </div>
                ))}
              </div>
            </>
          )}
        </div>

        {trend.length >= 3 && (
          <SmallMultiplesTrend
            data={trend}
            seriesLabels={{ RG: "Cash loans to the group, % of loans" }}
            title={tx("How it has moved")}
            description={tx("Each quarter the note was printed and read.")}
            yFormat="pct"
            decimals={2}
            deltaPeriods={4}
            deltaLabel="4q"
            height={150}
            columns={1}
            independentScales
            bands={band ? { RG: band } : undefined}
            bandLabel={universe ?? undefined}
          />
        )}
      </div>

      <p className="mt-4 text-[12px] leading-snug text-muted-foreground">
        {tx(
          "From the audited note on transactions with the bank's risk group, closing balances at the quarter end. Loans to the bank's own leasing, factoring or other subsidiaries count here, so the figure describes how the group funds itself rather than judging it. The loan book is the staging note's gross loans; capital is total regulatory capital.",
        )}
      </p>
    </Card>
  );
}
