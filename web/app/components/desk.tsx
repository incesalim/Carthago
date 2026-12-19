import { useText } from "@/i18n/use-text";
import * as React from "react";
import Link from "next/link";
import Sparkline from "@/app/components/Sparkline";
import { cn } from "@/app/lib/cn";
import { cadenceLabel, type ObservationMeta } from "@/app/lib/cadence";
import BankMark from "@/app/components/BankMark";

/**
 * "The Desk" briefing layer — the shared skeleton every tab's brief is built
 * from: a page header with a record line, a market tape, the vitals band,
 * movers, transmission ("the backdrop → the banks"), rule-based flags,
 * standings, and the "In depth" evidence divider.
 *
 * Design contract (web/DESIGN.md): no boxes inside the sheet — hierarchy comes
 * from hairlines (`border-hair`), two ink rules (`border-foreground`), mono
 * figures and type weight. Blue is reserved for route links; green/red state
 * data direction only; amber marks thresholds.
 */

// ---------------------------------------------------------------------------
// Header + tape
// ---------------------------------------------------------------------------

export function DeskHeader({
  title,
  record,
  right,
  observations,
}: {
  title: React.ReactNode;
  /** Mono record line, e.g. "Record May 2026 · vs Apr". */
  record?: React.ReactNode;
  /** Right-aligned mono note, e.g. the automation-honesty line. */
  right?: React.ReactNode;
  /** The page's observation clocks, ordered primary to contextual. */
  observations?: ObservationMeta[];
}) {
  const tx = useText();
  return (
    <header data-desk-header>
      <div className="flex flex-wrap items-baseline gap-x-4 gap-y-1">
        <h1 className="text-[30px] font-semibold leading-tight tracking-[-0.03em] text-foreground">{tx(title)}</h1>
        {record && (
          <span className="text-[13px] text-muted-foreground">
            {tx(record)}
          </span>
        )}
        {right && (
          <span className="ml-auto hidden text-[12px] text-faint sm:inline">
            {tx(right)}
          </span>
        )}
      </div>
      {observations && observations.length > 0 && (
        <ObservationRail items={observations} className="mt-2.5" />
      )}
    </header>
  );
}

function ObservationText({ item }: { item: ObservationMeta }) {
  const tx = useText();
  return (
    <>
      <b className="font-semibold text-foreground">{tx(cadenceLabel(item.cadence))}</b>
      {item.role && <span>{tx(item.role)}</span>}
      {item.asOf && <span>{tx("as of {0}", { 0: item.asOf })}</span>}
      {item.window && <span>{tx(item.window)}</span>}
      {item.basis && <span>{tx(item.basis)}</span>}
      {item.source && <span>{tx(item.source)}</span>}
    </>
  );
}

/** Visible page-level clock hand-off: cadence, freshness, window and basis. */
export function ObservationRail({
  items,
  className,
}: {
  items: ObservationMeta[];
  className?: string;
}) {
  return (
    <div data-observation-rail className={cn("flex flex-wrap border-y border-hair", className)}>
      {items.map((item, index) => (
        <div
          key={`${item.cadence}-${item.role ?? ""}-${item.asOf ?? ""}-${index}`}
          className="flex flex-wrap items-baseline gap-x-1.5 border-r border-hair px-3 py-2 text-[12px] text-muted-foreground first:pl-0 last:border-r-0"
        >
          <ObservationText item={item} />
        </div>
      ))}
    </div>
  );
}

/** Section-level cadence hand-off for pages that legitimately use several clocks. */
export function CadenceBand({
  title,
  observation,
  children,
  className,
}: {
  title: React.ReactNode;
  observation: ObservationMeta;
  children: React.ReactNode;
  className?: string;
}) {
  const tx = useText();
  return (
    <section data-cadence-band className={cn("mt-8 border-t border-hair pt-2.5", className)}>
      <div className="mb-3 flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
        <h2 className="text-[17px] font-semibold tracking-[-0.015em] text-foreground">{tx(title)}</h2>
        <span className="flex flex-wrap items-baseline gap-x-1.5 text-[12px] text-faint">
          <ObservationText item={observation} />
        </span>
      </div>
      {children}
    </section>
  );
}

/** Visible evidence grouping inside the brief. */
export function EvidenceSection({
  title,
  meta,
  children,
}: {
  title: React.ReactNode;
  meta?: React.ReactNode;
  children: React.ReactNode;
}) {
  const tx = useText();
  return (
    <section className="mt-8 border-t border-hair pt-2.5">
      <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <h2 className="text-[17px] font-semibold tracking-[-0.015em] text-foreground">{tx(title)}</h2>
        {meta && (
          <span className="ml-auto text-[12px] text-faint">
            {tx(meta)}
          </span>
        )}
      </div>
      <div className="mt-4 space-y-8">{children}</div>
    </section>
  );
}

export interface TapeEntry {
  k: string;
  v: string;
  /** Signed % change — colours the chip green/red. */
  chg?: number | null;
}

/** Flat market strip between two hairlines — no card, no scroll animation. */
export function Tape({ items }: { items: TapeEntry[] }) {
  const tx = useText();
  if (!items.length) return null;
  return (
    <div className="mt-3 flex gap-5 overflow-x-auto whitespace-nowrap border-y border-border py-2 font-mono text-[12px]">
      {items.map((it) => (
        <div key={it.k} className="flex items-baseline gap-1.5">
          <span className="text-[12px] text-faint">{tx(it.k)}</span>
          <span className="font-semibold text-foreground">{tx(it.v)}</span>
          {it.chg != null && (
            <span className={it.chg >= 0 ? "text-positive" : "text-negative"}>
              {tx(it.chg >= 0 ? "+" : "")}
              {tx(it.chg.toFixed(2))}%
            </span>
          )}
        </div>
      ))}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Section head
// ---------------------------------------------------------------------------

export function SecHead({
  title,
  meta,
  href,
  hrefLabel,
  action,
  className,
}: {
  title: React.ReactNode;
  /** Mono-caps annotation on the right (method, basis, count). */
  meta?: React.ReactNode;
  href?: string;
  hrefLabel?: React.ReactNode;
  /** A control that belongs to this section (bank-type switch, range pills). */
  action?: React.ReactNode;
  className?: string;
}) {
  const tx = useText();
  return (
    <div data-section-head className={cn("flex flex-wrap items-baseline gap-x-3 gap-y-1", className)}>
      <h2 className="text-[17px] font-semibold tracking-[-0.015em] text-foreground">{tx(title)}</h2>
      {href && (
        <Link href={href} className="text-[12px] font-semibold text-primary">
          {tx(hrefLabel ?? "→")}
        </Link>
      )}
      {action}
      {meta && (
        <span className="ml-auto text-[12px] text-faint">
          {tx(meta)}
        </span>
      )}
    </div>
  );
}

/** The three visible reading layers shared by every sector brief. */
export function LayerHead({
  id,
  index,
  title,
  description,
  meta,
  className,
}: {
  id?: string;
  index: "01" | "02" | "03";
  title: React.ReactNode;
  description?: React.ReactNode;
  meta?: React.ReactNode;
  className?: string;
}) {
  const tx = useText();
  return (
    <div id={id} data-layer-head className={cn("grid gap-x-4 gap-y-1 border-t-2 border-foreground pt-3 sm:grid-cols-[2.25rem_minmax(0,1fr)_auto] sm:items-start", className)}>
      <span className="font-mono text-[12px] font-semibold tracking-[0.12em] text-faint">{index}</span>
      <div className="min-w-0">
        <h2 className="text-[22px] font-semibold tracking-[-0.02em] text-foreground">{tx(title)}</h2>
        {description && (
          <p className="mt-1 max-w-[80ch] text-[13px] leading-relaxed text-muted-foreground">
            {tx(description)}
          </p>
        )}
      </div>
      {meta && (
        <span className="text-[12px] text-faint sm:text-right">
          {tx(meta)}
        </span>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Vitals band — the signature element
// ---------------------------------------------------------------------------

const VITALS_COLS: Record<number, string> = {
  // Each band also resets the left padding of every row-START cell, so the
  // first column sits flush at every breakpoint (a cell's own first:pl-0 only
  // reached the first row, which left the second row indented).
  2: "sm:grid-cols-2 xl:grid-cols-2 sm:[&>*:nth-child(odd)]:pl-0",
  3: "sm:grid-cols-3 xl:grid-cols-3 sm:[&>*:nth-child(3n+1)]:pl-0",
  4: "sm:grid-cols-2 xl:grid-cols-4 sm:max-xl:[&>*:nth-child(odd)]:pl-0 xl:[&>*:nth-child(4n+1)]:pl-0",
  // Five- and six-cell bands used to become one long row at desktop widths.
  // Three columns keeps the sparkline near a readable 2:1–4:1 aspect ratio
  // and gives cadence + note text enough measure to scan naturally.
  5: "sm:grid-cols-2 lg:grid-cols-6 lg:[&>*:nth-child(-n+3)]:col-span-2 lg:[&>*:nth-child(n+4)]:col-span-3 sm:max-lg:[&>*:nth-child(odd)]:pl-0 lg:[&>*:nth-child(4)]:pl-0",
  6: "sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-3 sm:max-lg:[&>*:nth-child(odd)]:pl-0 lg:[&>*:nth-child(3n+1)]:pl-0",
};

export function Vitals({
  children,
  cols = 6,
  /** Top rule: the ink two-pixel rule opens the brief's band; the evidence
   *  layer's band repeats the same grid one step quieter. */
  rule = "ink",
  className,
}: {
  children: React.ReactNode;
  /** Cell count at xl (default 6) — pass the number of <Vital> children. */
  cols?: 2 | 3 | 4 | 5 | 6;
  rule?: "ink" | "hair";
  className?: string;
}) {
  return (
    <div
      data-vitals
      className={cn(
        "grid w-full max-w-[72rem] grid-cols-2 [&>*:only-child]:col-span-full",
        rule === "ink" ? "border-t-2 border-t-foreground" : "border-t border-t-hair",
        VITALS_COLS[cols] ?? VITALS_COLS[6],
        className,
      )}
    >
      {children}
    </div>
  );
}

export function Vital({
  label,
  value,
  unit,
  note,
  noteTitle,
  peer,
  series,
  format = "pct",
  decimals = 2,
  observation,
}: {
  label: string;
  value: string;
  unit?: string;
  /** One computed line under the sparkline; may embed a route link. */
  note?: React.ReactNode;
  /**
   * Plain-text form of `note`, carried as the card's tooltip instead of a
   * visible supporting line. The key-indicator band uses this so its figures
   * read as number + sparkline, with the observation one hover away.
   */
  noteTitle?: string;
  /** Optional peer bar (see <PeerBar/>) — where this cell sits vs the sector. */
  peer?: React.ReactNode;
  series?: { period: string; value: number | null }[];
  format?: "pct" | "trn" | "raw";
  decimals?: number;
  observation?: ObservationMeta;
}) {
  const tx = useText();
  // The observation contract travels as a plain-text tooltip on the whole card.
  // It never renders as a second grey paragraph under the sparkline: the KPI
  // band stays a dense grid of number + supporting line, and cadence, date,
  // window and basis are one hover away (the header carries the page-level
  // coverage detail).
  const observationTitle = observation
    ? [
        cadenceLabel(observation.cadence),
        observation.role,
        observation.asOf,
        observation.window,
        observation.basis,
        observation.source,
      ]
        .filter((part): part is string => Boolean(part))
        .map((part) => tx(part))
        .join(" · ")
    : "";
  const title = [noteTitle, observationTitle].filter(Boolean).join(" · ");
  return (
    <div
      data-vital
      title={title || undefined}
      className="min-w-0 border-b border-r border-hair px-4 py-4 max-sm:odd:pl-0 sm:first:pl-0"
    >
      <div data-vital-label className="text-[12px] font-medium text-muted-foreground">{tx(label)}</div>
      <div data-vital-value className="mt-0.5 font-mono text-[24px] font-semibold tracking-tight text-foreground">
        {/* Turkish writes the percent sign first ("%16,8"), as the charts do. */}
        {unit === "%" && tx.locale === "tr" ? <>
          <small className="text-[12px] font-normal text-faint" style={{ marginLeft: 0, marginRight: 2 }}>%</small>{tx(value)}
        </> : <>
          {tx(value)}
          {unit && <small className="ml-0.5 text-[12px] font-normal text-faint">{tx(unit)}</small>}
        </>}
      </div>
      {series && series.length > 0 && (
        // A sparkline is a compact trend glyph, not a full-width chart. Capping
        // the plot keeps one- and two-cell bands from stretching it into a
        // 20–35:1 strip on wide desktop screens.
        <div data-vital-spark className="mt-2 h-12 w-full max-w-[26rem]">
          <Sparkline
            data={series.filter((r) => r.value != null).map((r) => ({ period: r.period, value: r.value as number }))}
            format={format}
            decimals={decimals}
          />
        </div>
      )}
      {tx(peer)}
      {note && !noteTitle && <div data-vital-note className="mt-1.5 text-[12px] leading-snug text-muted-foreground">{tx(note)}</div>}
    </div>
  );
}

/**
 * Where a group's value sits in the league of bank-type groups, with the sector
 * marked. Navy fill = this group, grey tick = the sector — no new colour, and
 * the scale is the observed spread across groups, not an invented axis.
 */
export function PeerBar({
  value,
  sector,
  lo,
  hi,
  decimals = 1,
}: {
  value: number;
  sector: number;
  lo: number;
  hi: number;
  decimals?: number;
}) {
  const tx = useText();
  const span = hi - lo || 1;
  const pos = (v: number) => Math.max(0, Math.min(100, ((v - lo) / span) * 100));
  return (
    <div className="mt-1.5 flex items-center gap-1.5 font-mono text-[12px] text-faint">
      <span className="relative h-[3px] flex-1 bg-muted">
        <span
          className="absolute inset-y-0 left-0 bg-data"
          style={{ width: `${pos(value).toFixed(1)}%` }}
        />
        <span
          className="absolute -top-[2px] -bottom-[2px] w-[1.5px] bg-context"
          style={{ left: `${pos(sector).toFixed(1)}%` }}
        />
      </span>
      <span className="whitespace-nowrap">{tx("sector ")}{tx(sector.toFixed(decimals))}</span>
    </div>
  );
}

/**
 * Level figures above a band — the sizes the ratios are ratios *of* (assets and
 * the three growth rates). One hairline row, no cells.
 */
export function Levels({
  items,
}: {
  items: { k: string; v: string; unit?: string }[];
}) {
  const tx = useText();
  return (
    <div data-levels className="grid grid-cols-2 border-b border-hair sm:grid-cols-4">
      {items.map((it) => (
        <div
          key={it.k}
          className="border-r border-hair px-4 py-2.5 last:border-r-0 max-sm:odd:pl-0 sm:first:pl-0"
        >
          <div className="text-[12px] text-faint">
            {tx(it.k)}
          </div>
          <div className="mt-0.5 font-mono text-[15px] font-semibold text-foreground">
            {tx(it.v)}
            {it.unit && <small className="ml-0.5 text-[12px] font-normal text-faint">{tx(it.unit)}</small>}
          </div>
        </div>
      ))}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Movers
// ---------------------------------------------------------------------------

export interface MoverRow {
  label: string;
  /** Computed sub-note under the metric name. */
  note?: string;
  prev: number | null;
  curr: number | null;
  /** Formats prev/curr (defaults to 2-dp percent). */
  fmt?: (v: number) => string;
  /** Delta decimals (pp). */
  deltaDecimals?: number;
  /** Delta unit — "pp" for a ratio, e.g. "trn" when the row is a level. */
  deltaUnit?: string;
  /** Which direction is good — colours the delta. */
  good?: "up" | "down" | "neutral";
}

export function Movers({ from, to, rows }: { from: string; to: string; rows: MoverRow[] }) {
  const tx = useText();
  const fmtDefault = (v: number) => `${v.toFixed(2)}%`;
  return (
    <table data-movers className="w-full border-collapse">
      <thead>
        <tr>
          {["Metric", from, to, "Δ"].map((h, i) => (
            <th
              key={h}
              className={cn(
                "border-b border-foreground pb-1.5 text-[12px] font-medium text-faint",
                i === 0 ? "text-left" : "text-right",
              )}
            >
              {tx(h)}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {rows.map((r) => {
          const f = r.fmt ?? fmtDefault;
          const dec = r.deltaDecimals ?? 2;
          const raw = r.curr != null && r.prev != null ? r.curr - r.prev : null;
          // A change that rounds to nothing prints as an unsigned, uncoloured
          // zero: "−0.00pp" in red reads as a fall that did not happen.
          const d = raw != null && Number(Math.abs(raw).toFixed(dec)) === 0 ? 0 : raw;
          const tone =
            d == null || r.good === "neutral" || d === 0
              ? "text-foreground"
              : (r.good === "down" ? -d : d) >= 0
                ? "text-positive"
                : "text-negative";
          return (
            <tr key={r.label}>
              <td className="border-b border-hair py-1.5 pr-2 text-[12px] font-medium text-foreground">
                {tx(r.label)}
                {r.note && (
                  <span className="block text-[12px] font-normal text-faint">{tx(r.note)}</span>
                )}
              </td>
              <td className="border-b border-hair py-1.5 text-right font-mono text-[12px] text-faint">
                {tx(r.prev != null ? f(r.prev) : "—")}
              </td>
              <td className="border-b border-hair py-1.5 pl-2 text-right font-mono text-[12px] font-semibold text-foreground">
                {tx(r.curr != null ? f(r.curr) : "—")}
              </td>
              <td className={cn("border-b border-hair py-1.5 pl-2 text-right font-mono text-[12px] font-semibold", tone)}>
                {tx(d != null
                  ? `${d > 0 ? "+" : d < 0 ? "−" : ""}${Math.abs(d).toFixed(dec)}${r.deltaUnit ?? "pp"}`
                  : "—")}
              </td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}

// ---------------------------------------------------------------------------
// Compare — two populations, one measure per row
// ---------------------------------------------------------------------------

export interface CompareRow {
  label: string;
  note?: string;
  a: number | null;
  b: number | null;
  fmt?: (v: number) => string;
  /** Decimals on the a−b gap. */
  gapDecimals?: number;
}

/**
 * Two named populations side by side (public vs private, TL vs FX …) with the
 * gap computed. Where a page's whole analytical frame is a split, the split
 * should be a table — not something the reader infers from four charts.
 */
export function Compare({
  a,
  b,
  rows,
}: {
  /** Column headers, e.g. "Public" / "Private". */
  a: string;
  b: string;
  rows: CompareRow[];
}) {
  const tx = useText();
  const f = (r: CompareRow, v: number | null) =>
    v == null ? "—" : (r.fmt ?? ((x: number) => `${x.toFixed(1)}%`))(v);
  return (
    <table className="w-full border-collapse">
      <thead>
        <tr>
          {["Measure", a, b, "Gap"].map((h, i) => (
            <th
              key={h}
              className={cn(
                "border-b border-foreground pb-1.5 text-[12px] font-medium text-faint",
                i === 0 ? "text-left" : "text-right",
              )}
            >
              {tx(h)}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {rows.map((r) => {
          const gap = r.a != null && r.b != null ? r.a - r.b : null;
          return (
            <tr key={r.label}>
              <td className="border-b border-hair py-1.5 pr-2 text-[12px] text-foreground">
                {tx(r.label)}
                {r.note && (
                  <span className="block text-[12px] text-faint">{tx(r.note)}</span>
                )}
              </td>
              <td className="border-b border-hair py-1.5 pl-2 text-right font-mono text-[12px] font-semibold text-foreground">
                {tx(f(r, r.a))}
              </td>
              <td className="border-b border-hair py-1.5 pl-2 text-right font-mono text-[12px] font-semibold text-foreground">
                {tx(f(r, r.b))}
              </td>
              <td className="border-b border-hair py-1.5 pl-2 text-right font-mono text-[12px] text-faint">
                {tx(gap != null
                  ? `${gap >= 0 ? "+" : "−"}${Math.abs(gap).toFixed(r.gapDecimals ?? 1)}pp`
                  : "—")}
              </td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}

// ---------------------------------------------------------------------------
// Transmission — the backdrop → the banks
// ---------------------------------------------------------------------------

export interface TransmissionItem {
  k: string;
  v: string;
  unit?: string;
  effect: React.ReactNode;
}

export function Transmission({ items }: { items: TransmissionItem[] }) {
  const tx = useText();
  return (
    <div data-transmission>
      {items.map((it) => (
        <div
          key={it.k}
          className="grid grid-cols-[minmax(100px,3fr)_minmax(180px,8fr)] gap-3.5 border-b border-hair py-2"
        >
          <div>
            <div className="text-[12px] text-muted-foreground">{tx(it.k)}</div>
            <div className="mt-0.5 font-mono text-[15px] font-semibold text-foreground">
              {tx(it.v)}
              {it.unit && <small className="ml-0.5 text-[12px] font-normal text-faint">{tx(it.unit)}</small>}
            </div>
          </div>
          <p className="text-[12px] leading-relaxed text-foreground">{tx(it.effect)}</p>
        </div>
      ))}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Flags — rule-based, rules printed
// ---------------------------------------------------------------------------

export interface Flag {
  code: string;
  active: boolean;
  body: React.ReactNode;
  /** The literal rule, printed whether the flag fires or not. */
  rule: string;
  /** One line stating what the test measured when it did NOT fire. */
  clear?: React.ReactNode;
}

export function Flags({
  flags,
  quietNote,
  showCleared = false,
  variant,
}: {
  flags: Flag[];
  quietNote?: string;
  /**
   * Print the rules that did NOT fire, with their tests. Automation honesty: a
   * quiet page should be evidence that the tests ran, not an absence of work.
   * Each cleared rule needs a `clear` line saying what the test measured.
   */
  showCleared?: boolean;
  variant?: "report";
}) {
  const tx = useText();
  const active = flags.filter((f) => f.active);
  const cleared = flags.filter((f) => !f.active && f.clear);

  if (variant === "report") {
    const visible = showCleared ? [...active, ...cleared] : active;
    return <div data-sector-monitoring>
      {active.length === 0 && <p className="mb-3 text-[12px] leading-relaxed text-muted-foreground">{tx("No monitoring threshold is currently exceeded.")}</p>}
      <ul className="divide-y divide-hair">
        {visible.map(f => <li key={f.code} className="py-3">
          <div className="flex gap-3 text-[12px] leading-[1.7]">
            <span aria-hidden="true" className={f.active ? "text-warning" : "text-muted-foreground"}>{f.active ? "●" : "—"}</span>
            <div>{tx(f.active ? f.body : f.clear)}
              <details className="mt-2 text-[12px] text-muted-foreground">
                <summary className="w-fit cursor-pointer underline decoration-border underline-offset-4">{tx("Monitoring criterion")}</summary>
                <p className="mt-2 break-words text-[12px]">{tx(f.rule)}</p>
              </details>
            </div>
          </div>
        </li>)}
      </ul>
    </div>;
  }

  const clearedList = showCleared && cleared.length > 0 && (
    <>
      <h5 className="mb-1 mt-3 text-[12px] font-semibold text-muted-foreground">{tx("Rules that did not fire")}</h5>
      <table className="w-full border-collapse">
        <tbody>
          {cleared.map((f) => (
            <tr key={f.code}>
              <td className="w-4 border-b border-hair py-1.5 align-top font-mono text-[12px] font-semibold text-positive">
                ✓
              </td>
              <td className="border-b border-hair py-1.5 pr-2 text-[12px] leading-snug text-muted-foreground">
                {tx(f.clear)}
              </td>
              <td className="border-b border-hair py-1.5 text-right align-top text-[12px] whitespace-nowrap text-faint">
                {tx(f.rule)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );

  if (active.length === 0) {
    return (
      <div>
        <div className="flex gap-3 border-b border-hair py-2">
          <span className="min-w-5 pt-0.5 font-mono text-[12px] font-semibold text-positive">—</span>
          <p className="text-[12px] leading-relaxed">
            <b className="font-semibold">{tx("No flags active.")}</b> {tx(quietNote)}
          </p>
        </div>
        {tx(clearedList)}
      </div>
    );
  }
  return (
    <div>
      {active.map((f, i) => (
        <div key={f.code} className="flex gap-3 border-b border-hair py-2">
          <span className="min-w-5 pt-0.5 font-mono text-[12px] font-semibold text-negative">
            F{tx(i + 1)}
          </span>
          <p className="text-[12px] leading-relaxed">
            {tx(f.body)}
            <span className="mt-0.5 block text-[12px] text-faint">{tx(f.rule)}</span>
          </p>
        </div>
      ))}
      {tx(clearedList)}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Standings
// ---------------------------------------------------------------------------

export interface StandingsGroup {
  heading: string;
  /** `ticker` set → the row is a bank and carries its mark. */
  rows: { rank: number; name: string; ticker?: string; value: string; tone?: "up" | "dn" }[];
}

export function Standings({ groups }: { groups: StandingsGroup[] }) {
  const tx = useText();
  return (
    <div>
      {groups.map((g) => (
        <React.Fragment key={g.heading}>
          <h5 className="mb-1 mt-2.5 text-[12px] font-semibold text-muted-foreground first:mt-0">
            {tx(g.heading)}
          </h5>
          <table className="w-full border-collapse">
            <tbody>
              {g.rows.map((r) => (
                <tr key={r.name}>
                  <td className="w-5 border-b border-hair py-1 font-mono text-[12px] text-faint">
                    {tx(r.rank)}
                  </td>
                  <td className="border-b border-hair py-1 text-[12px] text-foreground">
                    {r.ticker ? (
                      <span className="flex items-center gap-1.5">
                        <BankMark ticker={r.ticker} size={16} />
                        {tx(r.name)}
                      </span>
                    ) : (
                      tx(r.name)
                    )}
                  </td>
                  <td
                    className={cn(
                      "border-b border-hair py-1 text-right font-mono text-[12px] font-semibold",
                      r.tone === "up" ? "text-positive" : r.tone === "dn" ? "text-negative" : "text-foreground",
                    )}
                  >
                    {tx(r.value)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </React.Fragment>
      ))}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Chart row — a chart constrained to 2/3 width with a computed reading rail
// ---------------------------------------------------------------------------

interface SeriesRow {
  period: string;
  bank_type_code: string;
  value: number | null;
}

/**
 * Lay a lone chart out at two-thirds width with a computed side column —
 * full-bleed width is reserved for hero charts (DESIGN.md). The rail is
 * derived from the SAME rows the chart renders: one line per series (latest +
 * change over `deltaPeriods`), or, for a single-series chart, its latest /
 * change / window high / low.
 */
export function ChartRow({
  data,
  labels = {},
  fmt,
  deltaPeriods = 12,
  deltaLabel = "12m",
  children,
}: {
  data: SeriesRow[];
  labels?: Record<string, string>;
  /** Value formatter (defaults to 2-dp percent). */
  fmt?: (v: number) => string;
  /** How many trailing periods the Δ column spans (12 monthly ≈ 52 weekly ≈ 1y). */
  deltaPeriods?: number;
  deltaLabel?: string;
  children: React.ReactNode;
}) {
  const tx = useText();
  const f = fmt ?? ((v: number) => `${v.toFixed(2)}%`);
  const byKey = new Map<string, { period: string; value: number }[]>();
  for (const r of data) {
    if (r.value == null) continue;
    const arr = byKey.get(r.bank_type_code) ?? [];
    arr.push({ period: r.period, value: r.value });
    byKey.set(r.bank_type_code, arr);
  }
  for (const arr of byKey.values()) arr.sort((a, b) => (a.period < b.period ? -1 : 1));

  const keys = [...byKey.keys()];
  const latestPeriod = [...byKey.values()]
    .map((arr) => arr.at(-1)?.period ?? "")
    .sort()
    .at(-1);

  const rows: { name: string; value: string; delta: string }[] = [];
  if (keys.length > 1) {
    for (const k of keys) {
      const arr = byKey.get(k)!;
      const cur = arr.at(-1)!.value;
      const ago = arr.at(-1 - deltaPeriods)?.value ?? null;
      rows.push({
        name: labels[k] ?? k,
        value: f(cur),
        delta: ago != null ? `${cur - ago >= 0 ? "+" : "−"}${f(Math.abs(cur - ago))}` : "—",
      });
    }
    rows.sort((a, b) => parseFloat(b.value.replace(/[^\d.-]/g, "")) - parseFloat(a.value.replace(/[^\d.-]/g, "")));
  } else if (keys.length === 1) {
    const arr = byKey.get(keys[0])!;
    const cur = arr.at(-1)!.value;
    const ago = arr.at(-1 - deltaPeriods)?.value ?? null;
    let hi = arr[0], lo = arr[0];
    for (const p of arr) {
      if (p.value > hi.value) hi = p;
      if (p.value < lo.value) lo = p;
    }
    rows.push({ name: "Latest", value: f(cur), delta: "" });
    if (ago != null)
      rows.push({
        name: `Δ ${deltaLabel}`,
        value: `${cur - ago >= 0 ? "+" : "−"}${f(Math.abs(cur - ago)).replace(/^[+−-]/, "")}`,
        delta: "",
      });
    rows.push({ name: "High", value: f(hi.value), delta: hi.period.slice(0, 7) });
    rows.push({ name: "Low", value: f(lo.value), delta: lo.period.slice(0, 7) });
  }

  return (
    <div data-chart-row className="grid grid-cols-1 gap-5 lg:grid-cols-[minmax(0,1fr)_300px]">
      {children && <div className="min-w-0">{children}</div>}
      <div data-chart-read className="rounded-[10px] border border-border bg-card p-5">
        <h5 className="mb-2 text-[14px] font-semibold text-muted-foreground">
          {tx(keys.length > 1 ? tx("Latest · {0} · Δ {1}", {0: latestPeriod ?? "", 1: deltaLabel}) : tx("The read · {0}", {0: latestPeriod ?? ""}))}
        </h5>
        <table className="w-full border-collapse">
          <tbody>
            {rows.map((r) => (
              <tr key={r.name}>
                <td className="border-b border-hair py-2 text-[14px] text-foreground">{tx(r.name)}</td>
                <td className="border-b border-hair py-2 text-right text-[14px] font-semibold tabular-nums text-foreground">
                  {tx(r.value)}
                </td>
                <td className="w-20 border-b border-hair py-2 text-right text-[13px] tabular-nums text-muted-foreground">
                  {tx(r.delta)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

/**
 * A chart's read, on one mono line under the mark: the hero series' latest and
 * its change over `deltaPeriods`, plus the leading and trailing group. Computed
 * from the SAME rows the chart renders, so a reader gets the finding without
 * hovering — and a screenshot still carries it.
 */
export function ChartFoot({
  data,
  labels = {},
  heroCode = "10001",
  decimals = 1,
  deltaPeriods = 12,
  deltaLabel = "12m",
  rankGroups = false,
}: {
  data: SeriesRow[];
  labels?: Record<string, string>;
  heroCode?: string;
  decimals?: number;
  deltaPeriods?: number;
  deltaLabel?: string;
  /** Show High/Low: only for one measure compared across bank groups. */
  rankGroups?: boolean;
}) {
  const tx = useText();
  const byKey = new Map<string, { period: string; value: number }[]>();
  for (const r of data) {
    if (r.value == null) continue;
    const arr = byKey.get(r.bank_type_code) ?? [];
    arr.push({ period: r.period, value: r.value });
    byKey.set(r.bank_type_code, arr);
  }
  for (const arr of byKey.values()) arr.sort((a, b) => (a.period < b.period ? -1 : 1));
  if (!byKey.size) return null;

  const f = (v: number) => v.toFixed(decimals);
  const hero = byKey.get(heroCode);
  const heroNow = hero?.at(-1)?.value ?? null;
  const heroAgo = hero?.at(-1 - deltaPeriods)?.value ?? null;
  const delta = heroNow != null && heroAgo != null ? heroNow - heroAgo : null;

  const peers = [...byKey.entries()]
    .filter(([code, arr]) => code !== heroCode && arr.length > 0)
    .map(([code, arr]) => ({ code, value: arr.at(-1)!.value }))
    .sort((a, b) => b.value - a.value);
  const top = peers[0];
  const bottom = peers.at(-1);

  const items: { k: string; v: string }[] = [];
  if (heroNow != null) items.push({ k: labels[heroCode] ?? "Sector", v: f(heroNow) });
  if (delta != null)
    items.push({ k: `Δ ${deltaLabel}`, v: `${delta >= 0 ? "+" : "−"}${f(Math.abs(delta))}` });
  // High/Low only when the caller says the series are one measure across
  // groups. Ranking LCR against NSFR and the leverage ratio, or ranking a
  // group with no deposits at −100%, told the reader something false.
  if (rankGroups && top) items.push({ k: "High", v: `${tx(labels[top.code] ?? top.code)} ${f(top.value)}` });
  if (rankGroups && bottom && bottom !== top)
    items.push({ k: "Low", v: `${tx(labels[bottom.code] ?? bottom.code)} ${f(bottom.value)}` });

  return (
    <div data-chart-foot className="flex flex-wrap gap-x-4 gap-y-1 text-[12px] text-faint">
      {items.map((it) => (
        <span key={it.k} className="flex items-baseline gap-1.5">
          <span>{tx(it.k)}</span>
          <b className="font-semibold text-foreground">{tx(it.v)}</b>
        </span>
      ))}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Depth divider + colophon
// ---------------------------------------------------------------------------

/** The reference layer below the brief: full history and detailed cuts. */
export function Depth({
  id,
  meta,
  action,
  children,
}: {
  id?: string;
  meta?: React.ReactNode;
  action?: React.ReactNode;
  children: React.ReactNode;
}) {
  const tx = useText();
  return (
    <section id={id} data-depth className="mt-12 border-t-2 border-foreground pt-3">
      <div className="grid gap-x-4 gap-y-2 sm:grid-cols-[minmax(0,1fr)_auto] sm:items-start">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-3">
            <h2 className="text-[22px] font-semibold tracking-[-0.02em] text-foreground">{tx("All series")}</h2>
            {action && <span className="max-w-full">{action}</span>}
          </div>
          <p className="mt-1 max-w-[80ch] text-[13px] leading-relaxed text-muted-foreground">
            {tx("Full history, bank-group comparisons and detailed breakdowns.")}
          </p>
        </div>
        {meta && (
          <span className="text-[12px] text-faint sm:text-right">
            {tx(meta)}
          </span>
        )}
      </div>
      <div className="mt-7 space-y-10">{children}</div>
    </section>
  );
}

/** Page colophon — sources, rules, no-advice line. */
export function Colophon({ children }: { children?: React.ReactNode }) {
  const tx = useText();
  return (
    <footer className="mt-10 border-t border-border pt-4 text-[12px] leading-relaxed text-faint">
      {tx(children ??
        // BIST was removed from this list on 2026-08-04. The lane was retired on
        // 2026-08-01 because Yahoo's terms forbid redistribution, and the colophon
        // kept claiming it — on a site whose whole promise is that the sources are
        // exactly what it says they are. An external reviewer read this line and
        // reported back that carthago carries BIST prices and valuation inputs.
        // Do not re-add a source here before the lane that serves it exists.
        "Compiled, not written — every figure computed from BDDK · BRSA · TCMB · TÜİK · KAP source series. Flag rules are printed where they fire. No forecasts. Analytical information, not investment advice.")}
      {/* Outside the `children ??` fallback on purpose: pages that pass their own
          colophon text still carry the privacy link. A notice reachable only from
          the pages that forgot to override the default is not reachable. */}
      <span className="ml-1">
        ·{" "}
        <Link href="/about" className="text-primary hover:underline">{tx("About")}</Link>{" "}
        ·{" "}
        <Link href="/methodology" className="text-primary hover:underline">{tx("Methodology")}</Link>{" "}
        ·{" "}
        <Link href="/privacy" className="text-primary hover:underline">{tx("Privacy")}</Link>
      </span>
    </footer>
  );
}
