"use client";

import { useState } from "react";
import { useText } from "@/i18n/use-text";
import { SteadyText, widestTexts } from "./steady-text";

/**
 * The chart kit's readout: series names and values outside the SVG, where
 * names and units can wrap safely. It shows the latest values at rest and
 * follows the cursor or finger (`usePlotFocus`) when one is on the plot, so
 * nothing floats over the lines.
 *
 * Hover or focus an entry to isolate its line; click to pin it.
 *
 * Nothing in it changes size as the pointer moves: the heading, each value and
 * each note reserve the width of the longest text they can show (`sizes`,
 * `headingSizes`, see SteadyText) and never wrap, so a longer value can't push
 * an entry onto a new row and the plot below never jumps.
 */
export function ChartReadout({ entries, heading, headingSizes, focused = false, active, pinned, onHover, onPin }: {
  entries: {
    key: string; name: string; value: string; color: string; note?: string;
    /** Every value this entry can show (at rest and at each period). */
    sizes?: readonly string[];
    /** Every note this entry can show. */
    noteSizes?: readonly string[];
  }[];
  /** "Latest · Nov 2026" at rest, or the focused date. */
  heading?: string;
  /** Every heading the readout can show. */
  headingSizes?: readonly string[];
  focused?: boolean;
  active: string | null;
  pinned: string | null;
  onHover: (key: string | null) => void;
  onPin: (key: string) => void;
}) {
  const tx = useText();
  const single = entries.length === 1;
  // A note (a series' own date when it lags) comes and goes as the pointer
  // moves; once one has shown, every entry keeps the line, so the plot under
  // the readout never jumps up and down.
  const [reserveNote, setReserveNote] = useState(false);
  const notesPossible = entries.some((entry) => entry.note || entry.noteSizes?.length);
  if (!reserveNote && notesPossible) setReserveNote(true);
  return <div data-chart-readout className="mb-3">
    {heading && <div aria-live="polite"
      className={`mb-1.5 text-[14px] leading-5 tabular-nums ${focused ? "text-foreground" : "text-muted-foreground"}`}>
      <SteadyText sizes={widestTexts([heading, ...(headingSizes ?? [])], 6)}>{heading}</SteadyText>
    </div>}
    <div className="flex flex-wrap gap-x-7 gap-y-2" role="group" aria-label={tx("Values")}>
      {entries.map(entry => <button key={entry.key} type="button" aria-pressed={pinned === entry.key}
        onClick={() => onPin(entry.key)}
        onMouseEnter={() => onHover(entry.key)} onMouseLeave={() => onHover(null)}
        onFocus={() => onHover(entry.key)} onBlur={() => onHover(null)}
        className="min-w-0 cursor-pointer text-left focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-primary"
        style={{ opacity: active && active !== entry.key ? 0.45 : 1 }}>
        {!single && <span className="flex items-center gap-2 text-[14px] leading-5 text-muted-foreground">
          <span aria-hidden="true" className="h-0.5 w-4 shrink-0 rounded-full" style={{ background: entry.color }} />
          {entry.name}
        </span>}
        <span className={`${single ? "text-[24px] leading-8" : "ml-6 text-[17px] leading-6"} block font-medium tabular-nums text-foreground`}>
          <SteadyText sizes={widestTexts([entry.value, ...(entry.sizes ?? [])])}>{entry.value}</SteadyText>
        </span>
        {(entry.note || reserveNote) && <span className={`${single ? "" : "ml-6"} block text-[13px] leading-[18px] text-muted-foreground`} aria-hidden={entry.note ? undefined : true}>
          <SteadyText sizes={widestTexts([entry.note, ...(entry.noteSizes ?? [])])}>{entry.note || "\u00a0"}</SteadyText>
        </span>}
      </button>)}
    </div>
  </div>;
}
