"use client";

import { useEffect, useId, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";

/**
 * A circled "i" that shows a short definition beside a label, so the label
 * row stays one line instead of carrying its formula underneath.
 *
 * Hover or keyboard focus shows it; a click or tap pins it open until the
 * next click, a tap elsewhere or Escape — a touch screen has no hover, so a
 * hover-only tooltip would be unreachable there. Flat like every surface:
 * card fill and hairline, no shadow.
 *
 * The panel is portalled to <body> and placed with fixed coordinates, so no
 * scroll container clips it and no sticky table cell paints over it (both
 * happened in the Compare scorecard, 2026-12-19). It is clamped inside the
 * viewport on both sides and flips above the icon near the bottom edge.
 */
export function InfoTip({
  label,
  children,
  className = "",
}: {
  /** Accessible name of the button, e.g. "About Risk cost". */
  label: string;
  children: ReactNode;
  className?: string;
}) {
  const [hover, setHover] = useState(false);
  const [pinned, setPinned] = useState(false);
  const [pos, setPos] = useState<{ left: number; top: number } | null>(null);
  const id = useId();
  const root = useRef<HTMLSpanElement>(null);
  const panel = useRef<HTMLSpanElement>(null);
  const open = hover || pinned;

  useEffect(() => {
    if (!pinned) return;
    const close = () => {
      setPinned(false);
      setHover(false);
    };
    const onDown = (e: PointerEvent) => {
      const t = e.target as Node;
      if (!root.current?.contains(t) && !panel.current?.contains(t)) close();
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") close();
    };
    document.addEventListener("pointerdown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("pointerdown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [pinned]);

  useLayoutEffect(() => {
    if (!open) return;
    const place = () => {
      const btn = root.current?.getBoundingClientRect();
      const box = panel.current?.getBoundingClientRect();
      if (!btn) return;
      const w = box?.width ?? 0;
      const h = box?.height ?? 0;
      const margin = 12;
      const left = Math.max(margin, Math.min(btn.left - 8, window.innerWidth - margin - w));
      const below = btn.bottom + 6;
      const top = below + h > window.innerHeight - margin && btn.top - 6 - h > margin ? btn.top - 6 - h : below;
      setPos({ left, top });
    };
    place();
    // Measure once more after the panel has its real size.
    const raf = requestAnimationFrame(place);
    window.addEventListener("scroll", place, true);
    window.addEventListener("resize", place);
    return () => {
      cancelAnimationFrame(raf);
      window.removeEventListener("scroll", place, true);
      window.removeEventListener("resize", place);
      setPos(null);
    };
  }, [open]);

  return (
    <span
      ref={root}
      className={`relative inline-flex align-[-2px] ${className}`}
      onMouseEnter={() => setHover(true)}
      onMouseLeave={() => setHover(false)}
    >
      <button
        type="button"
        aria-label={label}
        aria-expanded={open}
        aria-describedby={open ? id : undefined}
        onClick={() => setPinned((p) => !p)}
        onFocus={() => setHover(true)}
        onBlur={() => setHover(false)}
        className={`inline-flex size-[15px] items-center justify-center rounded-full border font-sans text-[10px] font-semibold leading-none transition-colors duration-150 ${
          open ? "border-foreground text-foreground" : "border-faint text-faint hover:border-foreground hover:text-foreground"
        }`}
      >
        i
      </button>
      {open &&
        typeof document !== "undefined" &&
        createPortal(
          <span
            ref={panel}
            role="tooltip"
            id={id}
            style={{ left: pos?.left ?? 0, top: pos?.top ?? 0, visibility: pos ? "visible" : "hidden" }}
            className="fixed z-[70] block w-max max-w-[min(18rem,calc(100vw-24px))] rounded-md border border-border bg-card px-2.5 py-1.5 text-left text-[12px] font-normal leading-snug text-muted-foreground"
          >
            {children}
          </span>,
          document.body,
        )}
    </span>
  );
}
