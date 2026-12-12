"use client";

/**
 * One computed sentence under the bank page's capital figures: how much more
 * risk-weighted assets the bank's capital carries at BDDK's 12% target, and
 * whether the last two quarters used that room up (lib/capital-room.ts).
 */
import Link from "next/link";
import { nf } from "@/app/lib/chart-format";
import { signed } from "@/app/lib/prose";
import type { RoomSummary } from "@/app/lib/capital-room";
import { useText } from "@/i18n/use-text";

export default function CapitalRoomNote({ summary, ticker, bankName }: { summary: RoomSummary; ticker: string; bankName: string }) {
  const tx = useText();
  const r = summary.rows.find((x) => x.bank_ticker === ticker);
  if (!r) return null;
  const locale = tx.locale === "tr" ? "tr-TR" : "en-US";
  const pct = (v: number, d = 1) => {
    const n = nf(Math.abs(v), d, locale);
    const neg = v < 0 && n !== nf(0, d, locale) ? "−" : "";
    return tx.locale === "tr" ? `${neg}%${n}` : `${neg}${n}%`;
  };
  const sgn = (v: number) => signed(v, (x) => pct(x, 1));
  const rank = [...summary.rows].sort((a, b) => b.roomPct - a.roomPct).findIndex((x) => x.bank_ticker === ticker) + 1;

  const room = r.roomPct >= 0
    ? tx("{0}'s capital could carry {1} more risk-weighted assets before its ratio reaches the 12% target.", { 0: bankName, 1: pct(r.roomPct, 0) })
    : tx("{0}'s capital ratio is below the 12% target.", { 0: bankName });
  let pace = "";
  if (r.capitalGrowth != null && r.rwaGrowth != null) {
    const moves = { 0: tx(summary.priorPeriod), 1: tx(summary.period), 2: sgn(r.capitalGrowth), 3: sgn(r.rwaGrowth) };
    if (r.quartersToTarget == null) pace = tx("From {0} to {1} capital moved {2} and risk-weighted assets {3}, so the room widened.", moves);
    else if (r.quartersToTarget > 0) {
      pace = r.quartersToTarget > 12
        ? tx("From {0} to {1} capital moved {2} and risk-weighted assets {3}; at that pace the ratio would take more than three years to reach 12%.", moves)
        : tx("From {0} to {1} capital moved {2} and risk-weighted assets {3}; at that pace the ratio would reach 12% in about {4} quarters.", { ...moves, 4: nf(r.quartersToTarget, 0, locale) });
    }
  }
  return (
    <p className="mt-3 text-[13px] leading-snug text-muted-foreground">
      {room} {pace} {tx("Ranks {0} of {1} by room, most first.", { 0: rank, 1: summary.rows.length })}{" "}
      <Link href="/capital#room" className="text-primary hover:underline">{tx("All banks")}</Link>
    </p>
  );
}
