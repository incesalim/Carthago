import type { ReactNode } from "react";
import Link from "next/link";
import { useText } from "@/i18n/use-text";
import { cadenceLabel, type ObservationMeta } from "@/app/lib/cadence";
import { CHAPTERS, RELATED_SECTORS, SECTOR_PAGES, sectorParent, type SectorKey } from "@/app/lib/sector-pages";
import { DataAsOf } from "./DataAsOf";
import { asOfQuery } from "@/app/lib/as-of";
import type { AsOfView } from "@/app/lib/as-of-server";
import styles from "./sector-report.module.css";

export { SectorContents } from "./sector-contents";

/** `front` lays the page on the front frame's white: the whole page, or only its
 *  head (wrapped in `data-front-head`) with the body on the cool ground. */
export function SectorReport({ children, front }: { children: ReactNode; front?: "page" | "head" }) {
  return <main data-sector-page data-sector-report data-front={front} className={styles.report}>{children}</main>;
}

export function SectorHeader({ sector, record, observations, asOf }: {
  sector: SectorKey;
  record?: ReactNode;
  observations?: ObservationMeta[];
  /** "Data as of" on a chapter: the bar, and the month carried back to the overview. */
  asOf?: AsOfView | null;
}) {
  const tx = useText();
  const page = SECTOR_PAGES[sector];
  const parent = sectorParent(sector);
  const dates = observations?.filter((item, i, all) => all.findIndex(other =>
    other.cadence === item.cadence && other.asOf === item.asOf && other.source === item.source) === i);
  // At "latest" nothing is cut, so weekly and daily figures run past the
  // newest month. Say how far, beside the month, so the two never disagree.
  const newer = asOf && asOf.month === asOf.latest
    ? (observations ?? [])
      .filter((o) => (o.cadence === "weekly" || o.cadence === "daily") && /^\d{4}-\d{2}-\d{2}$/.test(o.asOf ?? "") && o.asOf!.slice(0, 7) > asOf.month)
      .map((o) => ({ date: o.asOf!, cadence: o.cadence as "weekly" | "daily" }))
      .sort((a, b) => a.date.localeCompare(b.date)).at(-1)
    : undefined;
  return <header className={styles.header}>
    <div className={styles.breadcrumb}>
      {sector === "overview" ? <span>{tx("Banking sector")}</span> : <Link href={`/${asOf ? asOfQuery(asOf.month === asOf.latest ? null : asOf.month, "yoy") : ""}`}>{tx("Banking sector")}</Link>}
      {parent && <><span aria-hidden="true">/</span><Link href={`${SECTOR_PAGES[parent].href}${asOf && asOf.month !== asOf.latest ? `?asof=${asOf.month}` : ""}`}>{tx(SECTOR_PAGES[parent].title)}</Link></>}
      {sector !== "overview" && <><span aria-hidden="true">/</span><span>{tx(page.title)}</span></>}
    </div>
    <h1>{tx(page.title)}</h1>
    <p className={styles.description}>{tx(page.description)}</p>
    {asOf && <DataAsOf path={page.href} month={asOf.month} latest={asOf.latest} months={asOf.months} cmp="yoy" compare={false} newer={newer} />}
    {/* One date control on a chapter: "Data as of". The cadences behind the
        page's figures sit in the coverage notes, not in a second date row. */}
    {(dates?.length || record) && <details className={styles.dataNotes}>
      <summary>{tx("Data coverage and definitions")}</summary>
      <ul>{(dates ?? []).map((item, i) => <li key={i}>
        <strong>{tx(cadenceLabel(item.cadence))}</strong>{" · "}{tx(item.asOf)}
        {item.window && <>{" · "}{tx(item.window)}</>}
        {item.basis && <>{" · "}{tx(item.basis)}</>}
        {item.source && <>{" · "}{tx(item.source)}</>}
      </li>)}{record && <li>{tx(record)}</li>}</ul>
    </details>}
  </header>;
}

/** The chapter header for a page outside the sector catalogue (/banks): the
 *  same breadcrumb, title, description and record line, so every report page
 *  opens the same way. */
export function ReportHeader({ crumbs, title, description, record, observations, action }: {
  crumbs: { label: string; href?: string }[];
  title: string;
  /** One route onward from the title, e.g. a bank page's Compare link. */
  action?: ReactNode;
  /** Optional: a page whose title says what it is needs no generic line under it. */
  description?: string;
  record?: ReactNode;
  observations?: ObservationMeta[];
}) {
  const tx = useText();
  return <header className={styles.header}>
    {/* A lone crumb that repeats the title is noise; it shows from depth two. */}
    {!(crumbs.length === 1 && crumbs[0].label === title) && <div className={styles.breadcrumb}>
      {crumbs.map((c, i) => <span key={c.label} className="contents">
        {i > 0 && <span aria-hidden="true">/</span>}
        {c.href ? <Link href={c.href}>{tx(c.label)}</Link> : <span>{tx(c.label)}</span>}
      </span>)}
    </div>}
    {action ? <div className={styles.titleRow}><h1>{tx(title)}</h1>{action}</div> : <h1>{tx(title)}</h1>}
    {description && <p className={styles.description}>{tx(description)}</p>}
    {record && <div className={styles.record}>{tx(record)}</div>}
    {observations && <div className={styles.observations}>
      {observations.map((item, i) => <div key={i}>
        <strong>{tx(cadenceLabel(item.cadence))}</strong>
        {item.asOf && <span>{tx(item.asOf)}</span>}
        {item.source && <span>{tx(item.source)}</span>}
      </div>)}
    </div>}
  </header>;
}

/** Cards to the pages next to this one, in the chapter directory's style. */
export function ReportDirectory({ title, links }: { title: string; links: { href: string; title: string; description: string }[] }) {
  const tx = useText();
  return <nav className={styles.directory} aria-label={tx(title)}>
    <h2>{tx(title)}</h2>
    <div>{links.map(l => <Link key={l.href} href={l.href}>
      <span className={styles.directoryTitle}>{tx(l.title)}<span aria-hidden="true">↗</span></span>
      <span>{tx(l.description)}</span>
    </Link>)}</div>
  </nav>;
}

export function SectorMetrics({ children, title = "Key indicators", lead }: {
  children: ReactNode;
  title?: string;
  /** A row above the grid — e.g. the level figures the ratios are ratios of. */
  lead?: ReactNode;
}) {
  const tx = useText();
  return <section id="overview" className={styles.metrics} aria-label={tx(title)}>
    <h2>{tx(title)}</h2>
    {lead}
    <div className={styles.metricsGrid}>{children}</div>
  </section>;
}

/** Current figures lead into the first charts; the assessment follows them. */
export function SectorOpening({ children }: { children: ReactNode }) {
  return <div className={styles.opening}>{children}</div>;
}

export function SectorGrid({ children, columns = 2, ratio = "balanced" }: {
  children: ReactNode;
  columns?: 1 | 2 | 3;
  ratio?: "balanced" | "wide-left" | "wide-right";
}) {
  return <div className={styles.grid} data-columns={columns} data-ratio={ratio}>{children}</div>;
}

export function SectorPanel({ children, title, description }: {
  children: ReactNode;
  title?: ReactNode;
  description?: ReactNode;
}) {
  const tx = useText();
  return <div data-sector-panel className={styles.panel}>
    {(title || description) && <header className={styles.panelHeader}>
      {title && <h3>{tx(title)}</h3>}
      {description && <p>{tx(description)}</p>}
    </header>}
    {children}
  </div>;
}

export function SectorSection({ id, title, description, children }: {
  id: string;
  title: ReactNode;
  description?: ReactNode;
  children: ReactNode;
}) {
  const tx = useText();
  return <section id={id} data-sector-section className={styles.section} aria-labelledby={`${id}-title`}>
    <header className={styles.sectionHeader}>
      <h2 id={`${id}-title`}>{tx(title)}</h2>
      {description && <div className={styles.sectionDescription}>{tx(description)}</div>}
    </header>
    <div className={styles.sectionBody}>{children}</div>
  </section>;
}

export function SectorDirectory({ sector = "overview", asOf }: { sector?: SectorKey; asOf?: AsOfView | null }) {
  const q = asOf && asOf.month !== asOf.latest ? `?asof=${asOf.month}` : "";
  const tx = useText();
  const keys = sector === "overview"
    ? CHAPTERS
    : RELATED_SECTORS[sector];
  return <nav className={styles.directory} aria-label={tx(sector === "overview" ? "Explore the banking sector" : "Related sector analysis")}>
    <h2>{tx(sector === "overview" ? "Explore the banking sector" : "Related sector analysis")}</h2>
    <div>{keys.map(key => <Link key={key} href={`${SECTOR_PAGES[key].href}${q}`}>
      <span className={styles.directoryTitle}>{tx(SECTOR_PAGES[key].title)}<span aria-hidden="true">↗</span></span>
      <span>{tx(SECTOR_PAGES[key].description)}</span>
    </Link>)}</div>
  </nav>;
}

export function SectorFooter() {
  const tx = useText();
  return <footer className={styles.footer}>
    <p>{tx("Sources: BDDK, BRSA financial statements, TCMB, TÜİK and KAP. Reporting dates and calculation bases are stated with the indicators. Scenarios are illustrative, not forecasts. Analytical information, not investment advice.")}</p>
    <div><Link href="/data">{tx("Data and methods")}</Link><Link href="/methodology">{tx("Methodology")}</Link><Link href="/about">{tx("About")}</Link><Link href="/privacy">{tx("Privacy")}</Link></div>
  </footer>;
}
