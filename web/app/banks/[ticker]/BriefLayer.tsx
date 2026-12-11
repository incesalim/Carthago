import { useText } from "@/i18n/use-text";
import * as React from "react";
import Link from "next/link";
import { SecHead, Flags, Movers, type Flag, type MoverRow } from "@/app/components/desk";
import { cn } from "@/app/lib/cn";
import {
  CAR_TARGET,
  ordinal,
  peerRead,
  type BriefFlag,
  type EngineGate,
  type PeerStat,
  type PeerFieldSpec,
} from "@/app/lib/bank-brief";

/**
 * The per-bank brief — the layer the old page never had.
 *
 * "Where it stands" is the signature: only a per-bank page can place this bank
 * on the field's distribution, which is what turns "19th of 34" into a reading.
 * Everything here is computed in `lib/bank-brief.ts`; this file only draws it.
 * Sections whose inputs don't resolve are omitted, and the engine states WHY.
 */

// ---------------------------------------------------------------------------
// Where it stands — the peer strip
// ---------------------------------------------------------------------------

function Strip({ s, spec }: { s: PeerStat; spec: PeerFieldSpec }) {
  const tx = useText();
  // HTML, not a fixed-width SVG: it fills its column at any width, so a phone
  // gets no scrollbar, and the labels stay 12px instead of scaling down.
  const pct = (v: number) => ((Math.min(Math.max(v, spec.lo), spec.hi) - spec.lo) / (spec.hi - spec.lo)) * 100;
  const me = pct(s.value);
  const med = pct(s.median);
  const overflow = s.max > spec.hi;
  // Keep the median's note clear of the axis-end numbers.
  const medLabel = Math.min(Math.max(med, 16), 84);
  return (
    <div
      role="img"
      aria-label={tx("{0}: {1}, median {2}, {3} of {4}", {0: spec.label, 1: s.value.toFixed(spec.decimals), 2: s.median.toFixed(spec.decimals), 3: ordinal(s.rank, tx.locale), 4: s.n})}
      className="relative mx-2 h-[54px] text-[12px] leading-4 tabular-nums"
    >
      <span className="absolute top-0 -translate-x-1/2 whitespace-nowrap font-semibold text-data" style={{ left: `${me}%` }}>
        {tx(`${s.value.toFixed(spec.decimals)}%`)}
      </span>
      <span className="absolute inset-x-0 top-[24px] h-[3px] rounded-full bg-border" aria-hidden="true" />
      <span className="absolute top-[18px] h-[15px] w-[1.5px] -translate-x-1/2 bg-muted-foreground" style={{ left: `${med}%` }} aria-hidden="true" />
      <span className="absolute top-[20.5px] size-[10px] -translate-x-1/2 rounded-full bg-data ring-2 ring-card" style={{ left: `${me}%` }} aria-hidden="true" />
      <span className="absolute left-0 top-[36px] text-faint">{tx(String(spec.lo))}</span>
      <span className="absolute right-0 top-[36px] text-faint">{tx(`${spec.hi}${overflow ? "+" : ""}`)}</span>
      <span className="absolute top-[36px] -translate-x-1/2 whitespace-nowrap text-muted-foreground" style={{ left: `${medLabel}%` }}>
        {tx("median {0}", {0: s.median.toFixed(spec.decimals)})}
      </span>
    </div>
  );
}

export function WhereItStands({
  stats,
  ctx,
}: {
  stats: Array<{ spec: PeerFieldSpec; stat: PeerStat }>;
  // `filings` gates the "build-out" reading: past BUILD_OUT_QUARTERS, a cost base
  // above income is a franchise problem, not a young bank finding its feet.
  ctx: { buffer?: number | null; realRoe?: number | null; filings?: number | null };
}) {
  const tx = useText();
  if (stats.length === 0) return null;
  return (
    <section>
      <SecHead
        title={tx("Where it stands")}
        meta={tx("Among the {0} {1} reporting. The dot is this bank, the tick the median.", {0: stats[0].stat.n, 1: tx(stats[0].stat.universe)})}
        className="mb-2.5 mt-8"
      />
      <div className="border-t-2 border-foreground">
        {stats.map(({ spec, stat }) => (
          <div
            key={spec.key}
            className="grid items-center gap-4 border-b border-hair py-2.5 lg:grid-cols-[minmax(110px,2fr)_minmax(230px,6fr)_minmax(150px,2.7fr)]"
          >
            <div>
              <div className="text-[13px] font-semibold text-foreground">{tx(spec.label)}</div>
              <div className="text-[12px] text-muted-foreground">{tx(spec.sub)}</div>
            </div>
            <Strip s={stat} spec={spec} />
            <p className="text-[13px] leading-snug text-muted-foreground">
              {tx(peerRead(spec.key, stat, ctx, tx.locale))}
            </p>
          </div>
        ))}
      </div>
    </section>
  );
}

// ---------------------------------------------------------------------------
// The engine — the margin ladder, or the reason it can't be built
// ---------------------------------------------------------------------------

export interface EngineRow {
  label: string;
  note?: string;
  value: number;
  unit: "%" | "pp";
  /** Bar direction: an inflow, an outflow, or a subtotal. */
  kind: "in" | "out" | "total" | "sub";
  /** Denominator for the bar width. */
  scale: number;
}

/** "24.31%" / "%24,31", "1.6pp" / "1,6 puan": sign, number and unit as one
 * string, so Turkish puts the percent sign first as the charts do. */
function engineValue(r: EngineRow, tx: ReturnType<typeof useText>): string {
  const sign = r.value < 0 ? "−" : "";
  const num = tx(Math.abs(r.value).toFixed(r.unit === "pp" ? 1 : 2));
  if (r.unit === "pp") return sign + tx("{0}pp", { 0: num });
  return tx.locale === "tr" ? `${sign}%${num}` : `${sign}${num}%`;
}

export function Engine({
  gate,
  rows,
  chart,
}: {
  gate: EngineGate;
  rows: EngineRow[];
  /** The margin-bridge chart the old Performance section already rendered. */
  chart?: React.ReactNode;
}) {
  const tx = useText();
  return (
    <section>
      <SecHead title={tx("How it earns")} meta={tx("Trailing twelve months")} className="mb-2.5 mt-8" />
      <div className="grid gap-7 lg:grid-cols-[5fr_7fr]">
        <div>
          {gate.ready ? (
            <div className="border-t-2 border-foreground">
              {rows.map((r) => (
                <div
                  key={r.label}
                  className={cn(
                    // Phone: label and value on one line, the bar under them.
                    "grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-3.5 gap-y-1.5 py-2 lg:grid-cols-[minmax(130px,3fr)_minmax(110px,4fr)_auto]",
                    r.kind === "total" ? "border-b-2 border-foreground" : "border-b border-hair",
                  )}
                >
                  <div>
                    <div
                      className={cn(
                        "text-[12px]",
                        r.kind === "total" ? "font-bold text-foreground" : r.kind === "sub" ? "pl-3 text-muted-foreground" : "text-foreground",
                      )}
                    >
                      {tx(r.label)}
                    </div>
                    {r.note && <div className="text-[12px] text-faint">{tx(r.note)}</div>}
                  </div>
                  <div className="relative h-2.5 rounded-[1px] bg-muted max-lg:order-last max-lg:col-span-2">
                    <span
                      className={cn(
                        "absolute inset-y-0 left-0 rounded-[1px]",
                        r.kind === "out" ? "bg-negative" : r.value < 0 ? "bg-negative" : "bg-data",
                      )}
                      style={{ width: `${Math.min((Math.abs(r.value) / r.scale) * 100, 100)}%` }}
                    />
                  </div>
                  <div
                    className={cn(
                      "text-right font-mono font-semibold tabular-nums",
                      r.kind === "total" ? "text-[15px]" : "text-[13px]",
                      r.value < 0 ? "text-negative" : "text-foreground",
                    )}
                  >
                    {engineValue(r, tx)}
                  </div>
                </div>
              ))}
              {gate.fundingNote && (
                <p className="mt-2.5 text-[12px] leading-relaxed text-faint">{tx(gate.fundingNote)}</p>
              )}
            </div>
          ) : (
            <div className="rounded-lg border border-dashed border-border bg-muted p-4">
              <h4 className="text-[12px] font-bold text-foreground">{tx("Not available for this bank yet")}</h4>
              <p className="mt-1 text-[12px] leading-relaxed text-muted-foreground">{tx(gate.reason)}</p>
            </div>
          )}
        </div>
        <div>{tx(chart)}</div>
      </div>
    </section>
  );
}

// ---------------------------------------------------------------------------
// The franchise — what the balance sheet is made of
// ---------------------------------------------------------------------------

export interface FundingSlice {
  label: string;
  value: number;
  className: string;
}

export function Franchise({
  assets,
  funding,
  stats,
  stages,
  chart,
}: {
  assets: number;
  funding: FundingSlice[];
  stats: Array<{ k: string; v: string; note?: string }>;
  stages?: React.ReactNode;
  chart?: React.ReactNode;
}) {
  const tx = useText();
  const deposits = funding[0];
  const depShare = deposits ? (deposits.value / assets) * 100 : null;
  return (
    <section>
      <SecHead title={tx("Funding and loan book")} meta={tx("Latest quarter")} className="mb-2.5 mt-8" />
      <div className="grid gap-7 lg:grid-cols-2">
        <div>
          {depShare != null && (
            <p className="mb-1 text-[12px] text-foreground">
              <b className="font-bold">
                {tx(depShare > 50 ? "Funded by depositors, not markets." : "Deposit-light — still funded by its own capital.")}
              </b>{" "}{tx("Deposits cover ")}{tx(depShare.toFixed(0))}{tx("% of the balance sheet.")}</p>
          )}
          <div className="mt-1 flex h-6 overflow-hidden rounded-[2px]">
            {funding.map((f) => (
              <span
                key={f.label}
                className={f.className}
                style={{ width: `${(f.value / assets) * 100}%` }}
                title={tx(`${f.label} — ${((f.value / assets) * 100).toFixed(1)}%`)}
              />
            ))}
          </div>
          <div className="mt-2 flex flex-wrap gap-x-3.5 gap-y-1 text-[12px] text-muted-foreground">
            {funding.map((f) => (
              <span key={f.label} className="inline-flex items-center gap-1.5">
                <i className={cn("inline-block size-2 rounded-[2px]", f.className)} aria-hidden />
                {tx(f.label)}{" "}
                <b className="font-mono font-semibold text-foreground">{tx(((f.value / assets) * 100).toFixed(1))}%</b>
              </span>
            ))}
          </div>
          <table className="mt-4 w-full border-collapse">
            <tbody>
              {stats.map((s) => (
                <tr key={s.k}>
                  <td className="border-b border-hair py-1.5 text-[12px] text-foreground">{tx(s.k)}</td>
                  <td className="border-b border-hair py-1.5 text-right font-mono text-[12px] font-semibold tabular-nums text-foreground">
                    {tx(s.v)}
                  </td>
                  <td className="border-b border-hair py-1.5 pl-3 text-right font-mono text-[12px] text-faint">
                    {tx(s.note ?? "")}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="space-y-4">
          {tx(stages)}
          {tx(chart)}
        </div>
      </div>
    </section>
  );
}

// ---------------------------------------------------------------------------
// Movers + flags, side by side (the sector tabs' pairing, per bank)
// ---------------------------------------------------------------------------

export function MoversAndFlags({
  from,
  to,
  movers,
  flags,
}: {
  from: string;
  to: string;
  movers: MoverRow[];
  flags: BriefFlag[];
}) {
  const tx = useText();
  if (movers.length === 0 && flags.length === 0) return null;
  const active = flags.filter((f) => f.kind !== "ok").length;
  const asDeskFlags: Flag[] = flags.map((f) => ({
    code: f.id,
    active: true,
    body: (
      <>
        <b className="font-semibold">{tx(f.title)}.</b> {tx(f.detail)}
      </>
    ),
    rule: f.rule,
  }));
  return (
    <div className="mt-8 grid gap-x-10 gap-y-8 lg:grid-cols-[5fr_7fr]">
      <div>
        <SecHead title={tx("What changed")} meta={tx("{0} → {1}", {0: from, 1: to})} className="mb-2.5" />
        <Movers from={from} to={to} rows={movers} />
      </div>
      <div>
        <SecHead title={tx("Flags")} meta={tx("{0} of the rules crossed their threshold", {0: active})} className="mb-2.5" />
        {/* The Desk Flags component prints the rule under each body; an "ok" flag
            renders as the quiet no-flags line. */}
        {active > 0 ? (
          <Flags flags={asDeskFlags.filter((_, i) => flags[i].kind !== "ok")} />
        ) : (
          <Flags flags={[]} quietNote={flags.find((f) => f.kind === "ok")?.detail ?? "No rule crossed its threshold this quarter."} />
        )}
        {active > 0 &&
          flags
            .filter((f) => f.kind === "ok")
            .map((f) => (
              <div key={f.id} className="flex gap-3 border-b border-hair py-2">
                <span className="min-w-5 pt-0.5 text-[12px] font-semibold text-positive">—</span>
                <p className="text-[13px] leading-relaxed">
                  <b className="font-semibold">{tx(f.title)}.</b> {tx(f.detail)}
                  <span className="mt-0.5 block text-[12px] text-muted-foreground">{tx(f.rule)}</span>
                </p>
              </div>
            ))}
      </div>
    </div>
  );
}

export { CAR_TARGET };

/** The identity strip — the facts this bank actually has, nothing invented. */
export function Identity({ items }: { items: Array<{ k: string; v: React.ReactNode }> }) {
  const tx = useText();
  return (
    // Wraps rather than scrolling: a phone gets a second line, not a clipped
    // row with a scrollbar under it.
    <div className="mt-3 flex flex-wrap gap-x-6 gap-y-1 border-y border-border py-2">
      {items.map((it) => (
        <div key={it.k} className="flex min-w-0 items-baseline gap-1.5">
          <span className="text-[12px] text-muted-foreground">{tx(it.k)}</span>
          <span className="text-[13px] font-semibold tabular-nums text-foreground">{tx(it.v)}</span>
        </div>
      ))}
    </div>
  );
}

/** A route link inside a computed note. */
export const Go = ({ href, children }: { href: string; children: React.ReactNode }) => (
  <Link href={href} className="font-semibold text-primary">
    {children}
  </Link>
);
