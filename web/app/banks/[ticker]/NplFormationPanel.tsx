"use client";

/**
 * "New bad loans" — how fast this bank's loans turn non-performing, against
 * its peers, from the audited NPL roll-forward (lib/npl-formation.ts). Every
 * sentence is computed from the rows passed in; directions follow the numbers.
 */
import Link from "next/link";
import { Card } from "@/app/components/ui/card";
import SmallMultiplesTrend from "@/app/components/SmallMultiplesTrend";
import { nf } from "@/app/lib/chart-format";
import type { PeerBandRow } from "@/app/lib/bank-brief";
import type { FormationRow } from "@/app/lib/npl-formation";
import { formatUnitLabel } from "@/i18n/format";
import { useText } from "@/i18n/use-text";

export default function NplFormationPanel({
  bankName,
  rows,
  rankLabel,
  field,
  band,
  universe,
}: {
  bankName: string;
  /** This bank's rows, ascending by period. */
  rows: FormationRow[];
  /** Place in the latest quarter, fastest formation first, as an ordinal ("8th"). */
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
  // Thousand TL as filed → ₺bn.
  const bn = (thousand: number) => {
    const x = thousand / 1e6;
    return formatUnitLabel(`₺${nf(x, x >= 10 ? 0 : 1, locale)}bn`, tx.locale);
  };
  const peerMid = band?.find((b) => b.period === latest.period)?.mid ?? null;
  const quarter = tx(latest.period);

  const parts: string[] = [
    tx("In the year to {0}, {1} booked {2} of loans as newly non-performing, an annualised {3} of its average loan book.", {
      0: quarter,
      1: bankName,
      2: bn(latest.additions),
      3: pct(latest.rate, 2),
    }),
  ];
  if (peerMid != null && universe) {
    parts.push(
      tx(
        latest.rate > peerMid
          ? "That is faster than the median for {0}, {1}."
          : latest.rate < peerMid
            ? "That is slower than the median for {0}, {1}."
            : "That matches the median for {0}, {1}.",
        { 0: tx(universe), 1: pct(peerMid, 2) },
      ),
    );
  }
  if (latest.collections != null) {
    parts.push(
      latest.disposals != null && latest.disposals > 0
        ? tx("Over the same months it collected {0} from bad loans and wrote off or sold {1}.", { 0: bn(latest.collections), 1: bn(latest.disposals) })
        : tx("Over the same months it collected {0} from bad loans.", { 0: bn(latest.collections) }),
    );
  }
  if (rankLabel && field > 1) {
    parts.push(
      rankLabel === "1st" || rankLabel === "1."
        ? tx("It is the fastest of the {0} banks that filed {1}.", { 0: field, 1: quarter })
        : tx("It is {0} fastest of the {1} banks that filed {2}.", { 0: rankLabel, 1: field, 2: quarter }),
    );
  }

  const trend = rows.map((r) => ({ period: r.period, bank_type_code: "FORM", value: r.rate }));

  return (
    <Card className="mt-4 p-5">
      <h3 className="text-[15px] font-semibold text-foreground">{tx("New bad loans")}</h3>
      <p className="mt-0.5 max-w-[40rem] text-[13px] leading-snug text-muted-foreground">
        {tx("How fast performing loans turn non-performing, from the bank's audited bad-loan roll-forward.")}
      </p>

      <div className="mt-4 grid gap-5 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
        <div>
          <div className="flex flex-wrap items-baseline gap-x-6 gap-y-2">
            <div>
              <div className="text-[12px] text-muted-foreground">{tx("New bad loans, annualised")}</div>
              <div className="text-[28px] font-semibold tabular-nums text-foreground">{pct(latest.rate, 2)}</div>
            </div>
            {peerMid != null && universe && (
              <div>
                <div className="text-[12px] text-muted-foreground">{tx("Median of {0}", { 0: tx(universe) })}</div>
                <div className="text-[28px] font-semibold tabular-nums text-muted-foreground">{pct(peerMid, 2)}</div>
              </div>
            )}
            {latest.collectedShare != null && (
              <div>
                <div className="text-[12px] text-muted-foreground">{tx("Collections against new bad loans")}</div>
                <div className="text-[28px] font-semibold tabular-nums text-foreground">{pct(latest.collectedShare, 0)}</div>
              </div>
            )}
          </div>
          <p className="mt-3 text-[14px] leading-snug text-foreground">
            {parts.join(" ")}{" "}
            <Link href="/asset-quality" className="text-primary hover:underline">{tx("Sector asset quality")}</Link>
          </p>
        </div>

        {trend.length >= 3 && (
          <SmallMultiplesTrend
            data={trend}
            seriesLabels={{ FORM: "New bad loans, annualised, % of loans" }}
            title={tx("How it has moved")}
            description={tx("Year-to-date flows each quarter, annualised.")}
            yFormat="pct"
            decimals={2}
            deltaPeriods={4}
            deltaLabel="4q"
            height={150}
            columns={1}
            independentScales
            bands={band ? { FORM: band } : undefined}
            bandLabel={universe ?? undefined}
          />
        )}
      </div>

      <p className="mt-4 text-[12px] leading-snug text-muted-foreground">
        {tx(
          "New bad loans are the additions to groups III, IV and V in the audited roll-forward, excluding moves between those groups. The flows run from January, so a Q1 figure is multiplied by four and a Q3 figure by four thirds; the loan book is the average of the prior year end and the quarter end. Collections include repayments on older bad loans, so they can exceed the new ones.",
        )}
      </p>
    </Card>
  );
}
