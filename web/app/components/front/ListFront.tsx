import Link from "next/link";
import type { ReactNode } from "react";
import type { Pt } from "@/app/lib/findings";
import { Spark } from "./front-parts";
import rs from "@/app/components/sector-report.module.css";
import s from "./front.module.css";
import x from "./list-front.module.css";

/**
 * A list or tool page (a directory, a register, a feed) on the front frame:
 * the same white opening as a chapter, without a leading measure. The page's
 * name sits over one computed statement; what the page is and how fresh it is
 * sit beside it; the figures that sum the list up are the band. The list
 * itself follows on the cool ground.
 *
 * Text arrives already in the reader's language.
 */
export interface ListCell {
  label: string;
  value: string;
  note?: ReactNode;
  spark?: Pt[];
  /** Where on this page (or the site) the figure is taken apart. */
  href?: string;
}

export function ListPage({ crumbs, name, headline, lede, record, cells = [], bandLabel, front, children }: {
  crumbs: { href?: string; label: string }[];
  /** The page's name over the headline; omitted when the headline is the name. */
  name?: string;
  headline: string;
  lede?: ReactNode;
  record?: ReactNode;
  /** Four or six, so the band has no hole on a tablet. */
  cells?: ListCell[];
  bandLabel?: string;
  /** Content that belongs on the white opening itself, under the band. */
  front?: ReactNode;
  children?: ReactNode;
}) {
  return <main>
    <div className={s.front} style={{ minHeight: 0 }}>
      <div className={s.dateline}><div className={s.dlLeft} /><div className={s.dlRight}>
        <nav className={s.crumb} aria-label="Breadcrumb">{crumbs.map((c, k) => <span key={c.label} style={{ display: "contents" }}>
          {k > 0 && <span aria-hidden="true">/</span>}
          {c.href ? <Link href={c.href}>{c.label}</Link> : <span aria-current={k === crumbs.length - 1 ? "page" : undefined}>{c.label}</span>}
        </span>)}</nav>
      </div></div>
      <header className={x.open}>
        <div className={x.head}>
          {name && <p className={s.kicker}>{name}</p>}
          <h1 className={x.headline} id="front-headline">{headline}</h1>
        </div>
        {(lede || record) && <div className={x.side}>
          {lede && <p>{lede}</p>}
          {record && <div className={x.record}>{record}</div>}
        </div>}
      </header>
      {cells.length > 0 && <div className={`${s.band} ${x.band}`} role="group" aria-label={bandLabel ?? name ?? headline} style={{ ["--n" as string]: cells.length } as React.CSSProperties}>
        {cells.map((c) => {
          const body = <>
            <span className={s.msLabel}>{c.label}</span>
            <span className={s.msRow}><span className={s.msVal}>{c.value}</span>{c.spark && <Spark pts={c.spark} />}</span>
            {c.note && <span className={x.note}>{c.note}</span>}
          </>;
          return c.href ? <Link key={c.label} href={c.href} className={s.ms}>{body}</Link> : <div key={c.label} className={s.ms}>{body}</div>;
        })}
      </div>}
      {front ? <div className={x.front}>{front}</div> : <div className={x.end} />}
    </div>
    {children && <div data-sector-report data-chapter className={rs.report} style={{ minHeight: 0 }}>{children}</div>}
  </main>;
}

/** A page of prose (about, privacy, methods): the same opening, then one reading column. */
export function TextPage({ title, note, children }: { title: string; note?: ReactNode; children: ReactNode }) {
  return <ListPage crumbs={[{ label: title }]} headline={title} record={note} front={<div className={x.text}>{children}</div>} />;
}
