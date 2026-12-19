"use client";

/**
 * Room to grow — the extra risk-weighted assets each bank's capital carries
 * before its ratio falls to BDDK's 12% target, and whether the last six
 * months' capital growth kept up with RWA (lib/capital-room.ts). Every
 * sentence is computed from the summary passed in.
 */
import Link from "next/link";
import { nf } from "@/app/lib/chart-format";
import { signed } from "@/app/lib/prose";
import { bankDisplayName } from "@/app/lib/bank_names";
import type { RoomRow, RoomSummary } from "@/app/lib/capital-room";
import { formatUnitLabel } from "@/i18n/format";
import { useText } from "@/i18n/use-text";
import BankMark from "@/app/components/BankMark";

const SHOW = 12;

function useFormats() {
  const tx = useText();
  const locale = tx.locale === "tr" ? "tr-TR" : "en-US";
  // Turkish puts the sign before the percent sign: −%21, not %−21.
  const pct = (v: number, d = 1) => {
    const n = nf(Math.abs(v), d, locale);
    const neg = v < 0 && n !== nf(0, d, locale) ? "−" : "";
    return tx.locale === "tr" ? `${neg}%${n}` : `${neg}${n}%`;
  };
  const sgnPct = (v: number | null) => (v == null ? "—" : signed(v, (x) => pct(x, 1)));
  // Thousand TL → ₺ trn.
  const trn = (v: number) => formatUnitLabel(`₺${nf(Math.abs(v) / 1e9, 1)}trn`, tx.locale);
  const quarters = (q: number | null) => {
    if (q == null) return tx("Ratio rising");
    if (q === 0) return tx("Below 12% now");
    if (q > 12) return tx("More than three years");
    return tx("About {0} quarters", { 0: nf(q, 0, locale) });
  };
  return { tx, pct, sgnPct, trn, quarters };
}

export default function CapitalRoom({ summary }: { summary: RoomSummary }) {
  const { tx, pct, sgnPct, trn } = useFormats();

  const { sector, rows, period, priorPeriod } = summary;
  const shown = rows.slice(0, SHOW);
  const rest = rows.slice(SHOW);
  // Scale to 150% so one very well-capitalised bank does not flatten the rest.
  const maxRoom = Math.min(150, Math.max(50, ...rows.map((r) => r.roomPct)));

  return (
    <div className="space-y-6">
      {sector && (
        <div className="grid gap-4 sm:grid-cols-3">
          <Figure
            label={tx("Room at the 12% target")}
            value={trn(sector.room)}
            note={tx(sector.room >= 0
              ? "Extra risk-weighted assets the {0} banks' capital could carry, {1} more than today."
              : "The {0} banks' capital falls short of 12% of their risk-weighted assets.", { 0: summary.n, 1: pct(sector.roomPct, 0) })}
          />
          <Figure
            label={tx("Capital / RWA growth, {0} → {1}", { 0: tx(priorPeriod), 1: tx(period) })}
            value={`${sgnPct(sector.capitalGrowth)} / ${sgnPct(sector.rwaGrowth)}`}
            note={tx(sector.rwaGrowth > sector.capitalGrowth
              ? "Capital grew less than risk-weighted assets, so the sector ratio fell."
              : "Capital grew at least as fast as risk-weighted assets, so the sector ratio held or rose.")}
          />
          <Figure
            label={tx("Banks using up room")}
            value={tx("{0} of {1}", { 0: summary.outgrowing, 1: rows.length })}
            note={tx(summary.below > 0
              ? "Risk-weighted assets outgrew capital at these banks over six months; {0} already below 12%."
              : "Risk-weighted assets outgrew capital at these banks over six months.", { 0: summary.below })}
          />
        </div>
      )}

      <div>
        <div className="mb-2 flex flex-wrap items-baseline justify-between gap-2">
          <h3 className="text-[14px] font-semibold text-foreground">{tx("Tightest first")}</h3>
          <p className="text-[12px] text-muted-foreground">{tx("Of the {0} banks that filed {1}", { 0: rows.length, 1: tx(period) })}</p>
        </div>
        <table className="w-full border-collapse text-[13px]">
          <thead>
            <tr className="border-b border-border text-left text-[12px] text-muted-foreground">
              <th scope="col" className="py-1.5 pr-3 font-medium">{tx("Bank")}</th>
              <th scope="col" className="py-1.5 pr-3 text-right font-medium">{tx("Capital ratio")}</th>
              <th scope="col" className="hidden py-1.5 pr-3 font-medium sm:table-cell">{tx("More risk-weighted assets at 12%")}</th>
              <th scope="col" className="hidden py-1.5 pr-3 text-right font-medium sm:table-cell">{tx("Capital / RWA, 6 months")}</th>
              <th scope="col" className="py-1.5 text-right font-medium">{tx("At that pace, 12% in")}</th>
            </tr>
          </thead>
          <tbody>
            {shown.map((r) => <Row key={r.bank_ticker} r={r} maxRoom={maxRoom} />)}
          </tbody>
        </table>
        {rest.length > 0 && (
          <details className="mt-2">
            <summary className="cursor-pointer text-[13px] text-primary">{tx("All {0} banks", { 0: rows.length })}</summary>
            <table className="mt-1 w-full border-collapse text-[13px]">
              <tbody>{rest.map((r) => <Row key={r.bank_ticker} r={r} maxRoom={maxRoom} />)}</tbody>
            </table>
          </details>
        )}
      </div>

      <p className="text-[12px] leading-snug text-muted-foreground">
        {tx("The 12% is BDDK's target ratio, not the legal floor (8% plus buffers); it is the line banks manage to. Room is total capital ÷ 12% minus risk-weighted assets. The pace is the last two quarters' growth, because BDDK's January 2026 change to how risk-weighted assets are measured would distort a year-on-year comparison. It assumes both kept growing at that rate: a sizing, not a forecast.")}
      </p>
    </div>
  );

}

function Row({ r, maxRoom }: { r: RoomRow; maxRoom: number }) {
  const { pct, sgnPct, quarters } = useFormats();
  const w = Math.min(100, (Math.max(0, r.roomPct) / maxRoom) * 100);
  return (
    <tr className="border-b border-hair align-middle">
      <td className="py-1.5 pr-3">
        <Link href={`/banks/${r.bank_ticker}?tab=risk`} className="flex items-center gap-2 text-foreground hover:text-primary">
          <BankMark ticker={r.bank_ticker} />
          {bankDisplayName(r.bank_ticker)}
        </Link>
      </td>
      <td className="py-1.5 pr-3 text-right tabular-nums">{pct(r.car)}</td>
      <td className="hidden py-1.5 pr-3 sm:table-cell">
        <div className="flex items-center gap-2">
          <div className="relative h-2 flex-1 rounded-sm bg-[var(--muted)]">
            <div className="absolute inset-y-0 left-0 rounded-sm bg-[var(--data)]" style={{ width: `${w}%` }} />
          </div>
          <span className="w-12 text-right tabular-nums text-muted-foreground">{pct(r.roomPct, 0)}</span>
        </div>
      </td>
      <td className="hidden whitespace-nowrap py-1.5 pr-3 text-right tabular-nums sm:table-cell">
        {sgnPct(r.capitalGrowth)} <span className="text-muted-foreground">/</span> {sgnPct(r.rwaGrowth)}
      </td>
      <td className="py-1.5 text-right">{quarters(r.quartersToTarget)}</td>
    </tr>
  );
}

function Figure({ label, value, note }: { label: string; value: string; note: string }) {
  return (
    <div className="min-w-0">
      <p className="text-[12px] text-muted-foreground">{label}</p>
      <p className="mt-1 text-[24px] font-semibold tabular-nums text-foreground">{value}</p>
      <p className="mt-1 text-[12px] leading-snug text-muted-foreground">{note}</p>
    </div>
  );
}
