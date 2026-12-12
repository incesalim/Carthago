"use client";

import { useEffect, useRef, useState, type PointerEvent as ReactPointerEvent } from "react";

/**
 * The period under the cursor or finger, for the chart kit's readouts.
 *
 * Pointer events, not Recharts' mouse/touch hooks: one path for mouse, pen and
 * finger. The plot's edges come from its own horizontal gridline, so the period
 * under the pointer is exact whatever width the y-axis took. A finger leaves
 * the reading where it lifted; the next touch outside the plot clears it.
 *
 * Spread `handlers` on every plot element that should drive the focus, and put
 * `ref` on an element that contains all of them. On a category axis periods
 * sit evenly; on a time axis pass each period's position in `xs` (ascending,
 * same order) and the nearest one to the pointer wins.
 */
export function usePlotFocus(periods: readonly string[], xs?: readonly number[]) {
  const [focus, setFocus] = useState<string | null>(null);
  const touchHold = useRef(false);
  const ownDown = useRef<Event | null>(null);
  const ref = useRef<HTMLDivElement | null>(null);

  const fromPointer = (event: ReactPointerEvent<HTMLElement>) => {
    const grid = event.currentTarget.querySelector<SVGLineElement>(".recharts-cartesian-grid-horizontal line");
    const svg = grid?.ownerSVGElement;
    if (!grid || !svg || periods.length === 0) return;
    const box = svg.getBoundingClientRect();
    const left = box.left + Number(grid.getAttribute("x1"));
    const right = box.left + Number(grid.getAttribute("x2"));
    const t = Math.min(1, Math.max(0, (event.clientX - left) / Math.max(1, right - left)));
    if (!xs || xs.length !== periods.length) {
      setFocus(periods[Math.round(t * (periods.length - 1))] ?? null);
      return;
    }
    const target = xs[0] + t * (xs[xs.length - 1] - xs[0]);
    let lo = 0;
    let hi = xs.length - 1;
    while (hi - lo > 1) {
      const mid = (lo + hi) >> 1;
      if (xs[mid] <= target) lo = mid; else hi = mid;
    }
    setFocus(periods[Math.abs(xs[hi] - target) < Math.abs(target - xs[lo]) ? hi : lo] ?? null);
  };

  const handlers = {
    onPointerMove: fromPointer,
    onPointerDown: (event: ReactPointerEvent<HTMLElement>) => {
      touchHold.current = event.pointerType !== "mouse";
      ownDown.current = event.nativeEvent;
      fromPointer(event);
    },
    // Moving from one small multiple to the next crosses a gap or a facet
    // title. Leaving a plot for somewhere else inside `ref` keeps the reading,
    // so the readout and every facet hold steady instead of snapping back to
    // the latest period and forward again; leaving `ref` clears it (below).
    onPointerLeave: (event: ReactPointerEvent<HTMLElement>) => {
      if (touchHold.current) return;
      const to = event.relatedTarget;
      if (to instanceof Node && ref.current?.contains(to)) return;
      setFocus(null);
    },
  };

  useEffect(() => {
    const box = ref.current;
    if (focus == null || !box) return;
    const leave = (event: PointerEvent) => { if (event.pointerType === "mouse" || !touchHold.current) setFocus(null); };
    box.addEventListener("pointerleave", leave);
    return () => box.removeEventListener("pointerleave", leave);
  }, [focus]);

  useEffect(() => {
    if (focus == null || !touchHold.current) return;
    const clear = (event: PointerEvent) => {
      // The touch that set the reading reaches the document too, after its
      // target may already have re-rendered away: skip that one event.
      if (event === ownDown.current) return;
      if (!ref.current?.contains(event.target as Node)) { touchHold.current = false; setFocus(null); }
    };
    document.addEventListener("pointerdown", clear);
    return () => document.removeEventListener("pointerdown", clear);
  }, [focus]);

  return { focus, setFocus, handlers, ref };
}
