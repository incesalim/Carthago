import Link from "next/link";
import { GROUPS, MEASURES, monthShort, periodShort, type Compare, type GroupId, type Locale } from "@/app/lib/findings";
import { analyseAt, type FrontSeries } from "@/app/lib/front-data";
import {
  Band, Dateline, Lead, SourceDrawer, SourceLink, WhoMoved, hrefWith, measureBandItems, measureSpec, UI, type BandItem, type Query,
} from "./front-parts";
import s from "./front.module.css";

/**
 * A sector chapter's opening on the front frame (direction A, approved with
 * the Asset Quality journey on 2026-12-12): the dateline, one measure leading
 * with its computed finding and chart, a band of the chapter's measures (a
 * click makes that measure lead), "Who moved?" on the leading measure, and
 * the sources. The chapter's own sections follow below it on the report frame.
 *
 * URL is the view: m (leading measure; the chapter's first is the default),
 * asof, cmp=prev, range, g (open group), src (drawer), pin (a month before the
 * view month; monthly leads only). A pin moves "Who moved?", never headlines.
 */

type L2 = Record<Locale, string>;

export interface ChapterSpec {
  path: string;
  /** The chapter's name in the breadcrumb. */
  crumb: L2;
  /** Accessible name of the band. */
  band: L2;
  /** Measure ids from lib/findings MEASURES; the first leads by default. */
  measures: readonly string[];
  next: { label: L2; href: string }[];
}

export interface ChapterView {
  month: string;
  cmp: Compare;
  range: "2y" | "3y" | "all";
  m: string;
  open: GroupId | null;
  src: string | null;
  pin: string | null;
  q: Query;
}

export function parseChapter(raw: Record<string, string | string[] | undefined>, spec: ChapterSpec, months: string[], latest: string, extraSrc: readonly string[] = []): ChapterView {
  const one = (k: string) => { const v = raw[k]; return Array.isArray(v) ? v[0] : v; };
  const requested = one("asof");
  const month = requested && months.includes(requested) ? requested : latest;
  const cmp: Compare = one("cmp") === "prev" ? "prev" : "yoy";
  const r = one("range");
  const range: "2y" | "3y" | "all" = r === "2y" || r === "all" ? r : "3y";
  const mRaw = one("m");
  const m = mRaw && spec.measures.includes(mRaw) ? mRaw : spec.measures[0];
  const g = one("g");
  const open = g && (GROUPS as string[]).includes(g) ? (g as GroupId) : null;
  const srcRaw = one("src");
  const src = srcRaw && (spec.measures.includes(srcRaw) || extraSrc.includes(srcRaw)) ? srcRaw : null;
  const pinRaw = one("pin");
  const pin = MEASURES[m].freq === "M" && pinRaw && /^\d{4}-\d{2}$/.test(pinRaw) && pinRaw < month && months.includes(pinRaw) ? pinRaw : null;
  const q: Query = {
    asof: month === latest ? undefined : month, cmp: cmp === "prev" ? "prev" : undefined, range: range === "3y" ? undefined : range,
    m: m === spec.measures[0] ? undefined : m, g: open ?? undefined, src: src ?? undefined, pin: pin ?? undefined,
  };
  return { month, cmp, range, m, open, src, pin, q };
}

const W = {
  en: {
    sector: "Sector",
    compare: (metric: string) => `Compare banks: ${metric}, audited quarterly`,
    sources: "Sources on this page", next: "Continue",
    monthly: "BDDK monthly bulletin", weekly: "BDDK weekly bulletin",
  },
  tr: {
    sector: "Sektör",
    compare: (metric: string) => `Banka karşılaştırması: ${metric}, denetlenmiş çeyreklik`,
    sources: "Bu sayfadaki kaynaklar", next: "Devam",
    monthly: "BDDK aylık bülten", weekly: "BDDK haftalık bülten",
  },
};

/** /cross-bank opens its over-time view on the metric; it has no month, so asof is not carried. */
export const compareHref = (metric: string) => `/cross-bank?view=time&m=${metric}`;

export function ChapterJourney({ spec, fs, l, view, latest, extraBand = [], extraSources = [], drawer }: {
  spec: ChapterSpec; fs: FrontSeries; l: Locale; view: ChapterView; latest: string;
  /** Band items that are not bulletin measures (an audited quarter, say); they link within the page. */
  extraBand?: BandItem[];
  /** Source rows for those items: date, publisher, detail, href. */
  extraSources?: { date: string; label: string; detail: string; href: string }[];
  /** A drawer for an extra source id; measure drawers are built here. */
  drawer?: ReturnType<typeof measureSpec>;
}) {
  const { path } = spec;
  const { month, cmp, range, m, open, src, pin, q } = view;
  const w = W[l];
  const asof = q.asof ?? null;
  const analyses = spec.measures.map((id) => analyseAt(fs, id, month, cmp));
  const lead = analyses.find((a) => a.m.id === m) ?? analyses[0];
  const moved = pin ? analyseAt(fs, m, pin, cmp) : lead;
  const hrefFor = (id: string) => hrefWith(path, q, { m: id === spec.measures[0] ? undefined : id, g: undefined, pin: undefined, src: undefined });
  const band = [...measureBandItems(analyses, m, l, cmp, hrefFor, true), ...extraBand];
  // Two measures fit a switch beside "Who moved?"; with more, the band above is the switch.
  const metricSwitch = spec.measures.length === 2 ? analyses.map((a) => ({
    id: a.m.id, label: (a.m.short ?? a.m.label)[l], current: a.m.id === m, href: `${hrefFor(a.m.id)}#who-moved`,
  })) : undefined;
  const srcA = src ? analyses.find((a) => a.m.id === src) : undefined;
  const spec2 = srcA ? measureSpec(srcA, l, asof) : src ? drawer ?? null : null;

  // One source row per published table, dated by its newest figure in view.
  const seen = new Set<string>();
  const rows: { date: string; label: string; detail: string; href: string }[] = [];
  for (const a of analyses) {
    const key = a.m.table[l];
    if (seen.has(key)) continue;
    seen.add(key);
    rows.push({ date: a.last ? periodShort(a.last.period, a.m.freq, l) : monthShort(month, l), label: a.m.freq === "W" ? w.weekly : w.monthly, detail: a.m.table[l].replace(/^BDDK (monthly|weekly) bulletin, |^BDDK (aylık|haftalık) bülten, /, ""), href: a.m.original });
  }
  rows.push(...extraSources);

  return <>
    <Dateline path={path} q={q} months={fs.months} month={month} latest={latest} l={l} pin={pin}
      crumbs={[{ href: asof ? `/?asof=${asof}` : "/", label: w.sector }, { label: spec.crumb[l] }]} />
    <Lead a={lead} l={l} path={path} q={q} range={range} pin={pin} pinnable={lead.m.freq === "M"}
      alts={analyses}
      links={(x) => <>
        <SourceLink href={hrefWith(path, q, { src: x.m.id })} l={l} />
        {MEASURES[x.m.id].compare && <Link href={compareHref(MEASURES[x.m.id].compare!)}>{w.compare(x.m.metric[l])}</Link>}
      </>} />
    <Band items={band} label={spec.band[l]} />
    <WhoMoved a={moved} l={l} path={path} q={q} open={open} metricSwitch={metricSwitch} />
    <section className={`${s.grid12} ${s.sources}`} aria-label={w.sources}>
      <div className={s.srcCol}>
        <h2 className={s.secTitle}>{w.sources}</h2>
        <ul className={s.list}>{rows.map((r, i) => <li key={i} className={s.rl}>
          <span className={s.rlD}>{r.date}</span>
          {r.href.startsWith("/") || r.href.startsWith("#") ? <Link className={s.rlK} href={r.href}>{r.label}</Link> : <a className={s.rlK} href={r.href} rel="noopener">{r.label}</a>}
          <span className={s.rlS}>{r.detail}</span>
        </li>)}</ul>
      </div>
      <div className={s.nextCol}>
        <h2 className={s.secTitle}>{w.next}</h2>
        <ul className={s.list}>{spec.next.map(({ label, href }) => <li key={href} className={s.next}>
          <Link href={href.startsWith("#") || !asof || href.startsWith("/cross-bank") ? href : `${href}${href.includes("?") ? "&" : "?"}asof=${asof}`}>{label[l]}<span aria-hidden="true"> →</span></Link>
        </li>)}</ul>
      </div>
    </section>
    <SourceDrawer spec={spec2} closeHref={hrefWith(path, q, { src: undefined })} l={l} />
  </>;
}

export { UI };
