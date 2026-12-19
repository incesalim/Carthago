"use client";

import { useEffect, useId, useLayoutEffect, useRef, useState, type ReactNode } from "react";

/**
 * A circled "i" that shows a short definition beside a label, so the label
 * row stays one line instead of carrying its formula underneath.
 *
 * Hover or keyboard focus shows it; a click or tap pins it open until the
 * next click, a tap elsewhere or Escape — a touch screen has no hover, so a
 * hover-only tooltip would be unreachable there. Flat like every surface:
 * card fill and hairline, no shadow. The panel shifts left when it would run
 * past the viewport's right edge.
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
  const [shift, setShift] = useState(0);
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
      if (!root.current?.contains(e.target as Node)) close();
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
    if (!open || !panel.current) {
      setShift(0);
      return;
    }
    const over = panel.current.getBoundingClientRect().right - (window.innerWidth - 12);
    if (over > 0) setShift(-over);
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
      {open && (
        <span
          ref={panel}
          role="tooltip"
          id={id}
          style={shift ? { transform: `translateX(${shift}px)` } : undefined}
          className="absolute -left-2 top-full z-30 mt-1.5 block w-max max-w-[18rem] rounded-md border border-border bg-card px-2.5 py-1.5 text-left text-[12px] font-normal leading-snug text-muted-foreground"
        >
          {children}
        </span>
      )}
    </span>
  );
}
