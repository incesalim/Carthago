"use client";

/**
 * "If rates move" — the bank's first-order 12-month net-interest-income
 * sensitivity to a parallel rate shift, from its own §4 repricing ladder
 * (lib/market-risk.ts rateShockRows). Linear in the shift, so the chooser only
 * scales the +1 point row; the peer median scales with it. Every sentence is
 * computed from the rows passed in.
 */
import { useState } from "react";
import { Card } from "@/app/components/ui/card";
import { Segmented } from "@/app/components/ui";
import SmallMultiplesTrend from "@/app/components/SmallMultiplesTrend";
import { nf } from "@/app/lib/chart-format";
import { signed } from "@/app/lib/prose";
import type { PeerBandRow } from "@/app/lib/bank-brief";
import type { RateShockRow } from "@/app/lib/market-risk";
import { formatUnitLabel } from "@/i18n/format";
import { useText } from "@/i18n/use-text";

const SHOCKS = [-5, -2.5, -1, 1, 2.5, 5] as const;
type Shock = (typeof SHOCKS)[number];

export default function RateShockPanel({
  bankName,
  rows,
  band,
  universe,
}: {
  bankName: string;
  /** This bank's rows, ascending by period. */
  rows: RateShockRow[];
  /** Peers' % of capital per +1 point, by period (peerBandsOf). */
  band: PeerBandRow[] | null;
  universe: string | null;
}) {
  const tx = useText();
  const locale = tx.locale === "tr" ? "tr-TR" : "en-US";
  const [shock, setShock] = useState<Shock>(1);
  const latest = rows.at(-1);
  if (!latest) return null;

  const peerMid = band?.find((b) => b.period === latest.period)?.mid ?? null;
  const nii = latest.niiBn * shock;
  const pct = latest.pctCapital == null ? null : latest.pctCapital * shock;
  const peer = peerMid == null ? null : peerMid * shock;
  const bn = (v: number) => formatUnitLabel(signed(v, (x) => `₺${x.toFixed(x >= 10 ? 0 : 1)}bn`), tx.locale);
  const pp = (v: number) => signed(v, (x) => (tx.locale === "tr" ? `%${nf(x, 1, locale)}` : `${nf(x, 1, locale)}%`));
  const shockLabel = (s: number) =>
    tx.locale === "tr" ? `${signed(s, (x) => nf(x, x % 1 ? 1 : 0, locale))} puan` : `${signed(s, (x) => nf(x, x % 1 ? 1 : 0, locale))} pt`;
  const quarter = latest.period.replace(/^(\d{4})Q([1-4])$/, tx.locale === "tr" ? "$1 $2.Ç" : "Q$2 $1");

  // Direction words follow the computed sign, never the other way round.
  const sentence =
    nii === 0
      ? tx("A {0} parallel move leaves {1}'s next-12-month net interest income unchanged on its {2} repricing ladder.", {
          0: shockLabel(shock), 1: bankName, 2: quarter,
        })
      : tx(
          nii > 0
            ? "A {0} parallel move would add about {1} to {2}'s net interest income over the next 12 months, on its {3} repricing ladder."
            : "A {0} parallel move would take about {1} off {2}'s net interest income over the next 12 months, on its {3} repricing ladder.",
          { 0: shockLabel(shock), 1: bn(Math.abs(nii)).replace(/^\+/, ""), 2: bankName, 3: quarter },
        );

  const maxAbs = Math.max(...latest.buckets.map((b) => Math.abs(b.niiBn * shock)), 1e-9);
  const trend = rows
    .filter((r) => r.pctCapital != null)
    .map((r) => ({ period: r.period, bank_type_code: "SHOCK", value: r.pctCapital }));

  return (
    <Card className="mt-4 p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h3 className="text-[15px] font-semibold text-foreground">{tx("If rates move")}</h3>
          <p className="mt-0.5 max-w-[40rem] text-[13px] leading-snug text-muted-foreground">
            {tx("First-order change in net interest income over 12 months from a parallel shift in rates, off the bank's own repricing ladder.")}
          </p>
        </div>
        <Segmented
          aria-label={tx("Rate shift")}
          options={SHOCKS.map((s) => ({ value: String(s), label: shockLabel(s) }))}
          value={String(shock)}
          onChange={(v) => setShock(Number(v) as Shock)}
          className="flex-wrap"
        />
      </div>

      <div className="mt-4 grid gap-5 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
        <div>
          <div className="flex flex-wrap items-baseline gap-x-6 gap-y-2">
            <div>
              <div className="text-[12px] text-muted-foreground">{tx("Net interest income, 12 months")}</div>
              <div className="text-[28px] font-semibold tabular-nums text-foreground">{bn(nii)}</div>
            </div>
            <div>
              <div className="text-[12px] text-muted-foreground">{tx("Of regulatory capital")}</div>
              <div className="text-[28px] font-semibold tabular-nums text-foreground">{pct == null ? "—" : pp(pct)}</div>
            </div>
            {peer != null && universe && (
              <div>
                <div className="text-[12px] text-muted-foreground">{tx("Median of {0}", { 0: tx(universe) })}</div>
                <div className="text-[28px] font-semibold tabular-nums text-muted-foreground">{pp(peer)}</div>
              </div>
            )}
          </div>
          <p className="mt-3 text-[14px] leading-snug text-foreground">{sentence}</p>

          <h4 className="mt-5 text-[12px] font-semibold text-muted-foreground">{tx("Where it comes from, by repricing bucket")}</h4>
          <div className="mt-2 space-y-2">
            {latest.buckets.map((b) => {
              const v = b.niiBn * shock;
              const w = (Math.abs(v) / maxAbs) * 50;
              return (
                <div key={b.label} className="flex items-center gap-3 text-[13px]">
                  <div className="w-14 shrink-0 text-muted-foreground">{tx(b.label)}</div>
                  <div className="relative h-2.5 flex-1">
                    <div className="absolute inset-y-0 left-1/2 w-px bg-border" aria-hidden />
                    <div
                      className="absolute top-1/2 h-2.5 -translate-y-1/2 rounded-full"
                      style={{
                        width: `${w}%`,
                        background: v >= 0 ? "var(--positive)" : "var(--negative)",
                        ...(v >= 0 ? { left: "50%" } : { right: "50%" }),
                      }}
                    />
                  </div>
                  <div className="w-20 shrink-0 text-right tabular-nums text-foreground">{bn(v)}</div>
                </div>
              );
            })}
          </div>
        </div>

        {trend.length >= 3 && (
          <SmallMultiplesTrend
            data={trend}
            seriesLabels={{ SHOCK: "Per 1-point rise, % of capital" }}
            title={tx("How the exposure has moved")}
            description={tx("Same rule each quarter, for a 1-point rise.")}
            yFormat="pct"
            decimals={1}
            deltaPeriods={4}
            deltaLabel="4q"
            height={150}
            columns={1}
            independentScales
            bands={band ? { SHOCK: band } : undefined}
            bandLabel={universe ?? undefined}
          />
        )}
      </div>

      <p className="mt-4 text-[12px] leading-snug text-muted-foreground">
        {tx(
          "Assumes every lira and FX rate shifts by the same amount at once, each position reprices at its bucket's midpoint and earns the new rate for the rest of the year, and the balance sheet does not change. Deposit pricing lags, prepayments and positions beyond a year are left out, so this is a sizing, not a forecast.",
        )}
      </p>
    </Card>
  );
}
