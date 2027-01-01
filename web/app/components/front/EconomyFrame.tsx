import Link from "next/link";
import type { ReactNode } from "react";
import type { Locale, Pt } from "@/app/lib/findings";
import {
  MACRO, MACRO_STREAK_MIN, analyseMacro, fmtChange, fmtValue, historyPosition, macroHeadline, macroWindowStart,
  periodLongM, periodShortM, type MacroAnalysis, type MacroMeasure,
} from "@/app/lib/macro";
import type { AsOfView } from "@/app/lib/as-of-server";
import { FrontChart } from "./FrontChart";
import { Band, Dateline, SourceDrawer, SourceLink, hrefWith, type BandItem, type DrawerSpec, type Query } from "./front-parts";
import s from "./front.module.css";
import e from "./economy.module.css";

/**
 * The economy section's opening on the front frame, the same shape as a
 * sector chapter's (ChapterJourney): the dateline with "Data as of", one
 * measure leading with its computed finding and chart, a band of the page's
 * measures (a click makes that measure lead), and the sources. The overview
 * adds "Against its own history": each measure placed in its own five-year
 * range, since measures in six different units share no common scale.
 *
 * A page outside the section (/digital, /funds, /non-bank and the other data
 * pages) uses the same frame with its own measure registry and breadcrumb.
 *
 * URL is the view: m (leading measure; the page's first is the default),
 * asof, range, src (source drawer).
 */

type L2 = Record<Locale, string>;

export interface EconomySpec {
  path: string;
  /** The page's name in the breadcrumb; omitted on the overview. */
  crumb?: L2;
  band: L2;
  /** Measure ids from `registry`; the first leads by default. */
  measures: readonly string[];
  /** Where the measures are defined: lib/macro MACRO unless a page outside the economy section brings its own. */
  registry?: Record<string, MacroMeasure>;
  /** The whole breadcrumb, for a page outside the economy section. */
  crumbs?: { href?: string; label: L2 }[];
  next: { label: L2; href: string }[];
  /** Show "Against its own history" under the band. */
  history?: boolean;
  /** Where each measure is analysed on this page (an anchor), overriding the measure's own link. */
  anchors?: Record<string, string>;
}

export interface EconomyView { m: string; range: "2y" | "3y" | "all"; src: string | null; q: Query; asof: AsOfView | null }

export function parseEconomy(raw: Record<string, string | string[] | undefined>, spec: EconomySpec, asof: AsOfView | null): EconomyView {
  const one = (k: string) => { const v = raw[k]; return Array.isArray(v) ? v[0] : v; };
  const mRaw = one("m"), r = one("range"), srcRaw = one("src");
  const m = mRaw && spec.measures.includes(mRaw) ? mRaw : spec.measures[0];
  const range: EconomyView["range"] = r === "2y" || r === "all" ? r : "3y";
  const src = srcRaw && spec.measures.includes(srcRaw) ? srcRaw : null;
  const q: Query = {
    asof: asof && asof.month !== asof.latest ? asof.month : undefined,
    range: range === "3y" ? undefined : range, m: m === spec.measures[0] ? undefined : m, src: src ?? undefined,
  };
  return { m, range, src, q, asof };
}

const W = {
  en: {
    economy: "Economy", markets: "Markets and macro", sources: "Sources on this page", next: "Continue",
    monthly: "monthly", quarterly: "quarterly", weekly: "weekly", range: "Range", all: "All", yoy: "y/y",
    analysis: "Full analysis", history: "Against its own history", historySub: (y: number) => `Each measure in its own range over the past ${y} years, with a year earlier`,
    low: "Low", high: "High", now: "Latest", yearAgo: "A year earlier", change: "On a year earlier",
    historyNote: "Each row has its own scale: the left end is the lowest reading in the window and the right end the highest. Select a row to make it lead.",
    run: (n: number, up: boolean, f: "M" | "Q" | "W", since: string) => `${up ? "Up" : "Down"} ${n} ${{ M: "months", Q: "quarters", W: "weeks" }[f]} in a row · since ${since}`,
    definition: "Definition", unit: "Unit", derivation: "Derivation", period: "Period", source: "Source", codes: "Series code", original: "Original publisher", values: "Values", openApi: "Open in the Carthago API",
    units: { pct: "Percent", fx: "Turkish lira per unit of foreign currency", usdbn: "US dollars, billions", mn: "Millions of people", count: "Millions of transactions", trytrn: "Turkish lira, trillions", trybn: "Turkish lira, billions", num: "Number" },
  },
  tr: {
    economy: "Ekonomi", markets: "Piyasalar ve makro", sources: "Bu sayfadaki kaynaklar", next: "Devam",
    monthly: "aylık", quarterly: "çeyreklik", weekly: "haftalık", range: "Aralık", all: "Tümü", yoy: "yıllık",
    analysis: "Ayrıntılı analiz", history: "Kendi geçmişine göre", historySub: (y: number) => `Her gösterge son ${y} yıldaki kendi aralığında, bir yıl önceki değeriyle`,
    low: "En düşük", high: "En yüksek", now: "Son", yearAgo: "Bir yıl önce", change: "Yıllık değişim",
    historyNote: "Her satırın kendi ölçeği var: sol uç dönemdeki en düşük, sağ uç en yüksek değerdir. Başa almak için bir satır seçin.",
    run: (n: number, up: boolean, f: "M" | "Q" | "W", since: string) => `${n} ${{ M: "aydır", Q: "çeyrektir", W: "haftadır" }[f]} üst üste ${up ? "yükseliş" : "düşüş"} · ${since} itibarıyla`,
    definition: "Tanım", unit: "Birim", derivation: "Hesaplama", period: "Dönem", source: "Kaynak", codes: "Seri kodu", original: "Asıl yayıncı", values: "Değerler", openApi: "Carthago API'de aç",
    units: { pct: "Yüzde", fx: "Döviz başına Türk lirası", usdbn: "Milyar ABD doları", mn: "Milyon kişi", count: "Milyon işlem", trytrn: "Trilyon Türk lirası", trybn: "Milyar Türk lirası", num: "Adet" },
  },
} as const;

const freqLabel = (f: "M" | "Q" | "W", l: Locale) => (f === "Q" ? W[l].quarterly : f === "W" ? W[l].weekly : W[l].monthly);

/** The text column of the lead; `ghost` lays an invisible copy that only holds space. */
function LeadText({ a, l, links, ghost }: { a: MacroAnalysis; l: Locale; links: ReactNode; ghost?: boolean }) {
  const m = a.m, hl = macroHeadline(a, l), g = ghost ? ` ${s.ghost}` : "";
  return <>
    <p className={`${s.kicker}${g}`}>{m.label[l]}</p>
    {ghost ? <p className={`${s.headline}${g}`}>{hl.text}</p> : <h1 className={s.headline} id="front-headline" data-kind={hl.kind}>{hl.text}</h1>}
    {a.last && <div className={`${s.lf}${g}`}>
      <div className={s.lfNum}>{fmtValue(a.last.value, m.unit, m.dp, l)}</div>
      <div className={s.lfMeta}>
        <div className={s.lfChg}>
          {a.chgPrev != null && <span><b>{fmtChange(a.chgPrev, m.unit, m.chgDp, l)}</b> {l === "tr" ? `önceki ${m.freq === "Q" ? "çeyreğe" : m.freq === "W" ? "haftaya" : "aya"} göre` : `on the ${m.freq === "Q" ? "quarter" : m.freq === "W" ? "week" : "month"}`}</span>}
          {a.chgYear != null && <span><b>{fmtChange(a.chgYear, m.unit, m.chgDp, l)}</b> {l === "tr" ? "yıllık" : "on the year"}</span>}
        </div>
        <div className={s.lfDate}><span className={s.dotNow} aria-hidden="true" />{periodLongM(a.last.period, m.freq, l)}
          {a.year && <span className={s.lfPrior}><span className={s.dotPrior} aria-hidden="true" />{periodShortM(a.year.period, m.freq, l)} {fmtValue(a.year.value, m.unit, m.dp, l)}</span>}
        </div>
      </div>
    </div>}
    <p className={`${s.lede}${g}`}><span className={s.muted}>{m.note[l]}</span></p>
    <div className={`${s.links}${g}`}>{links}</div>
  </>;
}

function Lead({ a, alts, l, path, q, range, links }: {
  a: MacroAnalysis; alts: MacroAnalysis[]; l: Locale; path: string; q: Query; range: EconomyView["range"]; links: (a: MacroAnalysis) => ReactNode;
}) {
  const m = a.m, w = W[l];
  const streakOn = a.streak.n >= MACRO_STREAK_MIN[m.freq];
  const yi = a.year ? a.sec.indexOf(a.year) : -1;
  const from = macroWindowStart(a.sec.length, m.freq, range, yi >= 0 ? yi : undefined);
  const pts: Pt[] = a.sec.slice(from);
  const ghosts = alts.filter((x) => x.m.id !== m.id);
  return <section className={`${s.grid12} ${s.lead}`} aria-labelledby="front-headline">
    <LeadText a={a} l={l} links={links(a)} />
    {ghosts.length > 0 && <div className={s.ghosts} aria-hidden="true" inert>
      {ghosts.map((x) => <LeadText key={x.m.id} a={x} l={l} links={links(x)} ghost />)}
    </div>}
    <figure className={s.leadFig}>
      <div className={s.rangeRow}>
        <span className={s.seg} role="group" aria-label={w.range}>
          {(["2y", "3y", "all"] as const).map((k) => <Link key={k} href={hrefWith(path, q, { range: k === "3y" ? undefined : k })} scroll={false} aria-current={String(range === k) as "true" | "false"}>{k === "all" ? w.all : k.toUpperCase()}</Link>)}
        </span>
      </div>
      {a.empty ? <p className={s.mvEmpty}>{m.metric[l]} —</p> : <FrontChart
        series={[{ id: m.id, pts, kind: "hero" }]} freq={m.freq} dp={m.dp} unit={m.unit} locale={l}
        title={m.metric[l]} freqLabel={freqLabel(m.freq, l)} source={m.source[l]}
        height={330} compactHeight={200} yearAgo={a.year?.period ?? null}
        streakBase={streakOn ? a.sec[a.streak.baseIdx]?.period : null}
        streakLabel={streakOn ? w.run(a.streak.n, a.streak.dir > 0, m.freq, periodShortM(a.sec[a.streak.baseIdx].period, m.freq, l)) : undefined}
        holdSources={ghosts.map((x) => x.m.source[l])} />}
    </figure>
  </section>;
}

/** The six cells are narrow: a full scale word would push the figure onto two lines there. */
const shortScale = (v: string) => v.replace(" milyon", " mn").replace(" trilyon", " trn").replace(" milyar", " mr");
function bandItems(analyses: MacroAnalysis[], current: string, l: Locale, hrefFor: (id: string) => string): BandItem[] {
  return analyses.map((a) => {
    const m = a.m;
    const from = macroWindowStart(a.sec.length, m.freq, "2y");
    return {
      key: m.id, label: m.label[l], value: a.empty || !a.last ? "—" : shortScale(fmtValue(a.last.value, m.unit, m.dp, l)),
      change: a.chgYear == null ? "" : `${fmtChange(a.chgYear, m.unit, m.chgDp, l)} ${W[l].yoy}`,
      date: a.last ? periodShortM(a.last.period, m.freq, l) : "", href: hrefFor(m.id), current: m.id === current,
      spark: a.empty ? undefined : a.sec.slice(from),
    };
  });
}

/** Each measure in its own five-year range: lowest at the left, highest at the right. */
function History({ analyses, l, hrefFor, current }: { analyses: MacroAnalysis[]; l: Locale; hrefFor: (id: string) => string; current: string }) {
  const w = W[l], years = 5;
  const rows = analyses.map((a) => ({ a, h: historyPosition(a, years) })).filter((r) => r.h);
  if (!rows.length) return null;
  const x = (v: number, lo: number, hi: number) => (hi === lo ? 50 : ((v - lo) / (hi - lo)) * 100);
  return <section className={`${s.moved} ${e.history}`} id="history" aria-labelledby="history-title">
    <div className={s.mvHead}>
      <div>
        <h2 className={s.mvTitle} id="history-title">{w.history}</h2>
        <p className={s.mvSub}>{w.historySub(years)}</p>
      </div>
    </div>
    <div className={`${e.hScale}`} aria-hidden="true">
      <span />
      <span className={e.hScaleP}><span>{w.low}</span><span>{w.high}</span></span>
      <span className={e.hScaleR}><span>{w.now}</span><span>{w.change}</span></span>
    </div>
    <div role="list">{rows.map(({ a, h }) => {
      const m = a.m, H = h!;
      const lo = H.lo.value as number, hi = H.hi.value as number;
      const xn = x(H.now.value as number, lo, hi), xp = H.prior ? x(H.prior.value as number, lo, hi) : null;
      return <div role="listitem" key={m.id}>
        <Link href={hrefFor(m.id)} className={e.hRow} aria-current={m.id === current ? "true" : undefined}>
          <span className={e.hName}>{m.label[l]}<span className={e.hDate}>{periodShortM(H.now.period, m.freq, l)}</span></span>
          <span className={e.hPlot}>
            <span className={e.hTrack} aria-hidden="true" />
            {xp != null && <span className={s.mvLink} style={{ left: `${Math.min(xp, xn)}%`, width: `${Math.abs(xn - xp)}%` }} aria-hidden="true" />}
            {xp != null && <span className={s.mvDot} data-k="prior" style={{ left: `${xp}%` }} aria-hidden="true" />}
            <span className={s.mvDot} data-k="now" style={{ left: `${xn}%` }} aria-hidden="true" />
            <span className={e.hLo}>{fmtValue(lo, m.unit, m.dp, l)} <span className={e.hWhen}>{periodShortM(H.lo.period, m.freq, l)}</span></span>
            <span className={e.hHi}><span className={e.hWhen}>{periodShortM(H.hi.period, m.freq, l)}</span> {fmtValue(hi, m.unit, m.dp, l)}</span>
            <span className="sr-only">{`${w.low} ${fmtValue(lo, m.unit, m.dp, l)}, ${w.high} ${fmtValue(hi, m.unit, m.dp, l)}`}</span>
          </span>
          <span className={s.mvNums}><span>{fmtValue(H.now.value, m.unit, m.dp, l)}</span><span className={s.mvChg}>{fmtChange(a.chgYear, m.unit, m.chgDp, l)}</span></span>
        </Link>
      </div>;
    })}</div>
    <div className={s.mvLegend}>
      <span><span className={s.dotPrior} />{w.yearAgo}</span>
      <span><span className={s.dotNow} />{w.now}</span>
    </div>
    <p className={s.mvNotes}>{w.historyNote}</p>
  </section>;
}

function drawerSpec(a: MacroAnalysis, l: Locale, asof: string | null): DrawerSpec | null {
  const m = a.m, w = W[l];
  if (a.empty || !a.last) return null;
  return {
    title: m.metric[l],
    dl: [
      [w.definition, m.def[l]],
      [w.unit, m.unitText?.[l] ?? w.units[m.unit]],
      m.deriv ? [w.derivation, m.deriv[l]] : null,
      [w.period, periodLongM(a.last.period, m.freq, l)],
      [w.source, m.source[l]],
      m.codes.length ? [w.codes, <span key="c">{m.codes.map((code, i) => <span key={code}>{i > 0 && " · "}<code>{code}</code>{code.startsWith("BDDK.") && <> <a href={`/api/v1/series?series=${code}`} rel="noopener">{w.openApi}</a></>}</span>)}</span>] : null,
      [w.original, <a key="o" href={m.original} rel="noopener">{m.original.replace("https://", "")}</a>],
    ],
    head: [w.period, m.metric[l]],
    rows: a.sec.slice(-13).reverse().map((r) => [periodShortM(r.period, m.freq, l), fmtValue(r.value, m.unit, m.dp, l)]),
    csvName: `carthago-${m.id}${asof ? `-asof-${asof}` : ""}.csv`,
    csv: [`period,${m.id}`, ...a.sec.map((r) => `${r.period},${r.value == null ? "" : r.value.toFixed(4)}`)].join("\n"),
  };
}

export function EconomyFrame({ spec, series, l, view }: {
  spec: EconomySpec;
  /** measure id → series (lib/macro toMacroPts), already cut at the view month by the request. */
  series: Record<string, Pt[]>;
  l: Locale;
  view: EconomyView;
}) {
  const { path } = spec, { m, range, src, q, asof } = view, w = W[l];
  const month = asof && asof.month !== asof.latest ? asof.month : null;
  const analyses = spec.measures.map((id) => analyseMacro((spec.registry ?? MACRO)[id], series[id] ?? [], month));
  const lead = analyses.find((a) => a.m.id === m) ?? analyses[0];
  const hrefFor = (id: string) => hrefWith(path, q, { m: id === spec.measures[0] ? undefined : id, src: undefined });
  const srcA = src ? analyses.find((a) => a.m.id === src) : undefined;
  const crumbs = spec.crumbs ? spec.crumbs.map((c) => ({ href: c.href && q.asof ? `${c.href}?asof=${q.asof}` : c.href, label: c.label[l] })) : spec.crumb
    ? [{ href: `/economy${q.asof ? `?asof=${q.asof}` : ""}`, label: w.economy }, { label: spec.crumb[l] }]
    : [{ label: w.markets }, { label: w.economy }];
  const linksFor = (x: MacroAnalysis) => <>
    <SourceLink href={hrefWith(path, q, { src: x.m.id })} l={l} />
    {(() => {
      const to = spec.anchors?.[x.m.id] ?? x.m.analysis;
      if (!to || to === path) return null;
      return <Link href={to.startsWith("/") && q.asof ? `${to}?asof=${q.asof}` : to}>{w.analysis} →</Link>;
    })()}
  </>;
  const rows: { date: string; label: string; detail: string; href: string }[] = [];
  const seen = new Set<string>();
  for (const a of analyses) {
    const key = `${a.m.source.en}|${a.m.codes.join()}`;
    if (seen.has(key)) continue;
    seen.add(key);
    rows.push({ date: a.last ? periodShortM(a.last.period, a.m.freq, l) : "", label: a.m.source[l], detail: a.m.metric[l], href: hrefWith(path, q, { src: a.m.id }) });
  }
  return <>
    {asof
      ? <Dateline path={path} q={q} months={asof.months} month={asof.month} latest={asof.latest} l={l} crumbs={crumbs} />
      : <div className={s.dateline}><div className={s.dlLeft} /><div className={s.dlRight}><nav className={s.crumb} aria-label="Breadcrumb">{crumbs.map((c, k) => <span key={k} style={{ display: "contents" }}>{k > 0 && <span aria-hidden="true">/</span>}{c.href ? <Link href={c.href}>{c.label}</Link> : <span aria-current={k === crumbs.length - 1 ? "page" : undefined}>{c.label}</span>}</span>)}</nav></div></div>}
    <Lead a={lead} alts={analyses} l={l} path={path} q={q} range={range} links={linksFor} />
    <Band items={bandItems(analyses, m, l, hrefFor)} label={spec.band[l]} />
    {spec.history && <History analyses={analyses} l={l} hrefFor={hrefFor} current={m} />}
    <section className={`${s.grid12} ${s.sources}`} aria-label={w.sources}>
      <div className={s.srcCol}>
        <h2 className={s.secTitle}>{w.sources}</h2>
        <ul className={s.list}>{rows.map((r, i) => <li key={i} className={s.rl}>
          <span className={s.rlD}>{r.date}</span>
          <Link className={s.rlK} href={r.href} scroll={false}>{r.label}</Link>
          <span className={s.rlS}>{r.detail}</span>
        </li>)}</ul>
      </div>
      <div className={s.nextCol}>
        <h2 className={s.secTitle}>{w.next}</h2>
        <ul className={s.list}>{spec.next.map(({ label, href }) => <li key={href} className={s.next}>
          <Link href={href.startsWith("#") || !q.asof ? href : `${href}${href.includes("?") ? "&" : "?"}asof=${q.asof}`}>{label[l]}<span aria-hidden="true"> →</span></Link>
        </li>)}</ul>
      </div>
    </section>
    <SourceDrawer spec={srcA ? drawerSpec(srcA, l, q.asof ?? null) : null} closeHref={hrefWith(path, q, { src: undefined })} l={l} />
  </>;
}
