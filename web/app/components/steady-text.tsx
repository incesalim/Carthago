import type { CSSProperties, ReactNode } from "react";

/**
 * Text that changes as the pointer moves (a readout's date, value or note)
 * must never change the size of its box: when it did, a longer value pushed
 * its neighbours onto a new line and the plot under the readout jumped
 * (Salim, 2026-12-19, seen on many pages).
 *
 * `SteadyText` reserves the width of the longest text the slot can ever show:
 * the candidates sit invisibly in the same grid cell as the live text, so the
 * cell is as wide as the widest of them whichever one is showing. It never
 * wraps; if the container is narrower than the widest candidate, it shrinks
 * and ends in an ellipsis rather than adding a line.
 *
 * Pass every string the slot can show (or `widestTexts(...)` of them) as
 * `sizes`. `align="end"` right-aligns the live text inside the reserved width;
 * left unset, the CSS variable `--steady-align` decides (default `start`), so a
 * stylesheet can align it per layout.
 */
export function SteadyText({ children, sizes, align = "start", className, style, title }: {
  children: ReactNode;
  sizes: readonly string[];
  align?: "start" | "end";
  className?: string;
  style?: CSSProperties;
  title?: string;
}) {
  const cell: CSSProperties = {
    gridArea: "1 / 1",
    minWidth: 0,
    overflow: "hidden",
    textOverflow: "ellipsis",
    whiteSpace: "nowrap",
    justifySelf: align ?? "var(--steady-align, start)",
    maxWidth: "100%",
  };
  return <span data-steady-text className={className} title={title}
    style={{ display: "inline-grid", gridTemplateColumns: "minmax(0, max-content)", maxWidth: "100%", verticalAlign: "bottom", ...style }}>
    {sizes.map((size, i) => <span key={i} aria-hidden="true" style={{ ...cell, visibility: "hidden" }}>{size}</span>)}
    <span style={cell}>{children}</span>
  </span>;
}

/**
 * The few longest distinct strings: figures use tabular digits, so length is
 * a close proxy for width, and keeping the top few covers the narrow
 * characters (`,`, `.`, `1`) without rendering one hidden span per period.
 */
export function widestTexts(texts: Iterable<string | null | undefined>, keep = 4): string[] {
  const distinct = new Set<string>();
  for (const text of texts) if (text) distinct.add(text);
  return [...distinct].sort((a, b) => b.length - a.length).slice(0, keep);
}
