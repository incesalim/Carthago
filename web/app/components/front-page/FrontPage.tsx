/**
 * The Front Page layout pieces (DESIGN.md "The opening block", "Chapters").
 *
 * Server components with no state: the page computes every string (lib/
 * front-page.ts) and hands it over already translated. The only client piece
 * is TrendFigure, which draws the charts.
 *
 *   <Opening>    the full-bleed ultramarine block — dateline, headline, hero
 *                chart, caption, the row of dated headline figures
 *   <Body>       the measure: a contents list beside the chapters (above them
 *                below `lg`)
 *   <Chapter>    finding as heading, computed lede, the evidence, a caption and
 *                the link to the full analysis
 */
import Link from "next/link";
import type { ReactNode } from "react";

/** The shell's measure — same width and gutters as the top bar (Nav.tsx), so
 *  the page and the bar line up. */
export const WRAP = "mx-auto w-full max-w-[1440px] px-4 sm:px-6 lg:px-9";

export interface Figure {
  value: string;
  label: string;
  /** Cadence and date, e.g. "Week to 20 Nov 2026". Never omitted: the row
   *  mixes weekly, monthly and audited figures. */
  date: string;
}

export function Opening({
  dateline, headline, chart, caption, figures,
}: {
  dateline: string;
  headline: string[];
  chart: ReactNode;
  caption: string;
  figures: Figure[];
}) {
  return (
    <header className="bg-block text-block-foreground">
      <div className={`${WRAP} pt-8 pb-10 sm:pt-12 sm:pb-12`}>
        <p className="text-[15px] font-medium text-block-muted">{dateline}</p>
        <h1 className="mt-3 max-w-[26ch] text-[34px] leading-[1.08] font-bold tracking-[-0.02em] text-balance sm:text-[48px] lg:text-[56px]">
          {headline.join(" ")}
        </h1>
        <div className="mt-8 sm:mt-10">{chart}</div>
        <p className="mt-2 text-[13px] text-block-muted">{caption}</p>
        <dl className="mt-8 grid grid-cols-2 gap-x-6 gap-y-6 border-t border-block-muted/30 pt-6 md:grid-cols-4">
          {figures.map((f) => (
            <div key={f.label} className="min-w-0">
              <dt className="sr-only">{f.label}</dt>
              <dd className="text-[26px] leading-none font-semibold tabular-nums sm:text-[32px]">{f.value}</dd>
              <dd className="mt-2 text-[14px] leading-snug">{f.label}</dd>
              <dd className="text-[13px] leading-snug text-block-muted">{f.date}</dd>
            </div>
          ))}
        </dl>
      </div>
    </header>
  );
}

export function Body({
  contents, contentsLabel, note, children,
}: {
  contents: { id: string; label: string }[];
  contentsLabel: string;
  note?: string;
  children: ReactNode;
}) {
  return (
    <div className={`${WRAP} grid gap-8 py-10 sm:py-14 lg:grid-cols-[200px_minmax(0,1fr)] lg:gap-14`}>
      <nav aria-label={contentsLabel} className="lg:sticky lg:top-6 lg:self-start">
        <p className="text-[13px] font-semibold text-muted-foreground">{contentsLabel}</p>
        <ul className="mt-3 flex flex-wrap gap-x-5 gap-y-2 lg:flex-col lg:gap-y-2.5">
          {contents.map((c) => (
            <li key={c.id}>
              <a href={`#${c.id}`} className="text-[15px] text-foreground underline-offset-4 hover:text-primary hover:underline">
                {c.label}
              </a>
            </li>
          ))}
        </ul>
        {note && <p className="mt-6 hidden text-[13px] leading-relaxed text-faint lg:block">{note}</p>}
      </nav>
      <div className="min-w-0">{children}</div>
    </div>
  );
}

export function Chapter({
  id, title, lede, children, caption, link,
}: {
  id: string;
  title: string;
  lede: string[];
  children?: ReactNode;
  caption?: ReactNode;
  link?: { href: string; label: string };
}) {
  return (
    <section id={id} aria-labelledby={`${id}-h`} className="scroll-mt-20 border-t border-border pt-8 pb-12 first:border-t-0 first:pt-0 sm:pb-14">
      <h2 id={`${id}-h`} className="max-w-[34ch] text-[28px] leading-[1.12] font-bold tracking-[-0.015em] text-balance sm:text-[34px]">
        {title}
      </h2>
      {lede.length > 0 && (
        <p className="mt-4 max-w-[68ch] text-[17px] leading-[1.6] text-foreground/85">{lede.join(" ")}</p>
      )}
      {children && <div className="mt-7">{children}</div>}
      {(caption || link) && (
        <p className="mt-3 max-w-[90ch] text-[13px] leading-relaxed text-faint">
          {caption}
          {caption && link ? " " : null}
          {link && (
            <Link href={link.href} className="font-semibold text-primary underline underline-offset-4">
              {link.label}
            </Link>
          )}
        </p>
      )}
    </section>
  );
}

/** A panel header + figure for small multiples. Pass one shared domain. */
export function Panels({ children, min = 230 }: { children: ReactNode; min?: number }) {
  return (
    <div className="grid gap-x-6 gap-y-8" style={{ gridTemplateColumns: `repeat(auto-fit, minmax(min(100%, ${min}px), 1fr))` }}>
      {children}
    </div>
  );
}

export function Panel({ label, now, change, children }: { label: string; now: string; change?: string; children: ReactNode }) {
  return (
    <div className="min-w-0">
      {/* Two-line header box, so a long group name wraps without pushing its
          panel's chart out of line with its neighbours'. */}
      <div className="flex min-h-[2.75rem] items-end justify-between gap-3 border-b border-border pb-1.5">
        <span className="line-clamp-2 text-[15px] leading-tight font-semibold">{label}</span>
        <span className="shrink-0 text-[15px] font-semibold tabular-nums">{now}</span>
      </div>
      {change && <p className="mt-1 text-[13px] text-muted-foreground tabular-nums">{change}</p>}
      <div className="mt-2">{children}</div>
    </div>
  );
}

/** Each side's parts as a share of its own total — a bar per part, values
 *  printed, so the figure reads without a tooltip. */
export function ShareBars({
  sides,
}: {
  sides: { title: string; rows: { id: string; label: string; value: string; share: number }[] }[];
}) {
  return (
    <div className="grid gap-10 sm:grid-cols-2 sm:gap-8">
      {sides.map((side) => (
        <div key={side.title} className="min-w-0">
          <h3 className="border-b border-border pb-1.5 text-[15px] font-semibold">{side.title}</h3>
          <ul className="mt-1">
            {side.rows.map((r) => (
              <li key={r.id} className="border-b border-hair py-2.5">
                <div className="flex items-baseline justify-between gap-3 text-[14px]">
                  <span className="min-w-0">{r.label}</span>
                  <span className="shrink-0 tabular-nums">
                    <span className="font-semibold">{r.share.toFixed(1)}%</span>
                    <span className="ml-2 text-muted-foreground">{r.value}</span>
                  </span>
                </div>
                <div className="mt-1.5 h-2 w-full bg-muted" aria-hidden="true">
                  <div className="h-full rounded-r-[4px] bg-data" style={{ width: `${Math.max(0.5, r.share)}%` }} />
                </div>
              </li>
            ))}
          </ul>
        </div>
      ))}
    </div>
  );
}

/** A plain comparison table: hairline rows, tabular figures, numbers right. */
export function DataTable({
  caption, columns, rows, minWidth = 0,
}: {
  caption: string;
  /** Below this width the table scrolls sideways instead of squeezing. */
  minWidth?: number;
  columns: { key: string; label: string; numeric?: boolean }[];
  rows: { key: string; strong?: boolean; cells: Record<string, ReactNode> }[];
}) {
  return (
    <div className="-mx-4 overflow-x-auto px-4 sm:mx-0 sm:px-0">
      <table className="w-full border-collapse text-[14px] tabular-nums" style={{ minWidth }}>
        <caption className="sr-only">{caption}</caption>
        <thead>
          <tr className="border-b border-border">
            {columns.map((c) => (
              <th key={c.key} scope="col" className={`pb-2 font-medium text-muted-foreground ${c.numeric ? "pl-4 text-right" : "pr-4 text-left"}`}>
                {c.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.key} className={`border-b border-hair ${r.strong ? "font-semibold" : ""}`}>
              {columns.map((c, i) => {
                const Cell = i === 0 ? "th" : "td";
                return (
                  <Cell key={c.key} scope={i === 0 ? "row" : undefined}
                    className={`py-2.5 ${i === 0 ? "font-[inherit]" : ""} ${c.numeric ? "pl-4 text-right" : "pr-4 text-left"} ${i === 0 && !r.strong ? "font-normal" : ""}`}>
                    {r.cells[c.key] ?? "—"}
                  </Cell>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
