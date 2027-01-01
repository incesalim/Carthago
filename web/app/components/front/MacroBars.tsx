import type { Locale } from "@/app/lib/findings";
import { fmtChange, fmtValue, type MUnit } from "@/app/lib/macro";
import e from "./economy.module.css";

/**
 * A signed horizontal bar list on one zero line, for "which part moved":
 * consumer-price groups, producer sectors, budget lines. Rows are sorted by
 * value, largest first, so the order always means something; a missing value
 * keeps its row and prints a dash (null is not zero). Bars are one colour:
 * a price change is a magnitude here, not a good or bad direction.
 */
export function MacroBars({ rows, unit, dp, l, head, note, signedValues = false, keepOrder = false }: {
  rows: { label: string; value: number | null; sub?: string }[];
  unit: MUnit;
  dp: number;
  l: Locale;
  head: [string, string];
  note?: string;
  /** Print values with a sign (a change) rather than as levels. */
  signedValues?: boolean;
  /** Keep the rows' own order, for a scale that already has one (age groups). */
  keepOrder?: boolean;
}) {
  const vals = rows.map((r) => r.value).filter((v): v is number => v != null && Number.isFinite(v));
  const lo = Math.min(0, ...vals), hi = Math.max(0, ...vals), span = hi - lo || 1;
  const zero = (-lo / span) * 100;
  const sorted = keepOrder ? rows : [...rows].sort((a, b) => (b.value ?? -Infinity) - (a.value ?? -Infinity) || a.label.localeCompare(b.label, l));
  const fmt = (v: number | null) => (signedValues ? fmtChange(v, unit, dp, l) : fmtValue(v, unit, dp, l));
  return <div className={e.bars}>
    <div className={e.barsHead}><span>{head[0]}</span><span /><span>{head[1]}</span></div>
    {sorted.map((r) => {
      const v = r.value;
      const w = v == null ? 0 : (Math.abs(v) / span) * 100;
      const left = v == null ? zero : v >= 0 ? zero : zero - w;
      return <div key={r.label} className={e.barRow}>
        <span className={e.barLabel}>{r.label}</span>
        <span className={e.barTrack} aria-hidden="true">
          <span className={e.barZero} style={{ left: `${zero}%` }} />
          {v != null && <span className={e.barFill} data-neg={String(v < 0)} style={{ left: `${left}%`, width: `${w}%` }} />}
        </span>
        <span className={e.barVal}>{fmt(v)}{r.sub && <span className={e.barSub}>{r.sub}</span>}</span>
      </div>;
    })}
    {note && <p className={e.barsNote}>{note}</p>}
  </div>;
}
