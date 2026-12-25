import Link from "next/link";
import type { ReactNode } from "react";
import {
  GROUP_LABEL, MONTHLY_CODE, WEEKLY_CODE, groupSentence, headline, monthLong, monthShort, periodLong, periodShort, pct, pp, windowStart,
  STREAK_MIN, trAbl, type Analysis, type GroupMove, type Locale, type Pt,
} from "@/app/lib/findings";
import { FrontChart, type ChartSeries } from "./FrontChart";
import { DrawerKeys, MonthSelect } from "./client-bits";
import s from "./front.module.css";

/**
 * Server parts of the front frame. Every control is a link: the view is the
 * URL (`m`, `asof`, `cmp`, `range`, `g`, `src`, `pin`), the server computes
 * every figure for it, and Back/Forward and sharing work without client state.
 */

export type Query = Record<string, string | undefined>;
export function hrefWith(path: string, q: Query, patch: Query = {}): string {
  const next = new URLSearchParams();
  const merged = { ...q, ...patch };
  for (const [k, v] of Object.entries(merged)) if (v != null && v !== "") next.set(k, v);
  const qs = next.toString();
  return `${path}${qs ? `?${qs}` : ""}`;
}
export const queryWithout = (q: Query, ...keys: string[]) => {
  const out = new URLSearchParams();
  for (const [k, v] of Object.entries(q)) if (v != null && v !== "" && !keys.includes(k)) out.set(k, v);
  return out.toString();
};

export const UI = {
  en: {
    dataAsOf: "Data as of", latest: "Latest", historical: "Historical view", reset: "Back to latest",
    MONTHS: ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"],
    prevMonth: "Previous month", nextMonth: "Next month",
    source: "Source and definition", onMonth: "on the month", onWeek: "on the week", onYear: "on the year",
    weekly: "weekly", monthly: "monthly", quarterly: "quarterly", streakRun: (n: number, up: boolean, w: boolean, since: string) => `${up ? "Up" : "Down"} ${n} ${w ? "weeks" : "months"} in a row · since ${since}`, inflationAvg: "Inflation, 12-month average",
    range: "Range", all: "All",
    nplNote: "The stock of non-performing loans as a share of all loans, not the rate of new defaults.",
    weeklyNote: "Weekly bulletin. Nominal: not adjusted for inflation.",
    ttmNote: "Trailing 12 months, from BDDK's year-to-date ratio.",
    ldrExcluded: "Development & investment banks are not shown: they take no deposits, so the ratio is not defined.",
    noDeposits: "Development & investment banks are not shown: they take no deposits.",
    weeklyShareNote: "Weekly bulletin. A share of two published balances.",
    measures: "Six measures", yoyS: "y/y", mom: "m/m", wow: "w/w",
    whoMoved: "Who moved?", byGroup: "by bank group", vsPrevSub: "against the previous period", vsYearSub: "against a year earlier",
    vsPrev: "Previous period", vsYear: "Year earlier", measure: "Measure",
    prior: "Prior", current: "Current", change: "Change", sectorRef: "Sector", tapHint: "Select a group to see its trend",
    coverageNote: "BDDK's published group aggregates. Groups overlap and do not add up to the sector.",
    table: "Table", noPriorYear: (p: string) => `No figure from a year before ${p} in the data. Compare with the previous period instead.`, noPriorPrev: (p: string) => `No figure for the period before ${p} in the data.`,
    otherFindings: "Other findings", releases: "Releases in this view",
    definition: "Definition", unit: "Unit", numerator: "Numerator", denominator: "Denominator", period: "Period", coverage: "Coverage", sourceTable: "Source table", seriesCode: "Series code", original: "Original publisher", values: "Values", exportCsv: "Download CSV", close: "Close", derivation: "Derivation",
    percent: "Percent", percentChange: "Percent change on a year earlier", sectorCoverage: "All banks in Türkiye (BDDK sector aggregate)", openApi: "Open in the Carthago API",
    pinned: "Pinned", pinHint: "Click or tap a month to pin it across the page. Click the latest month to unpin.", pinChip: "Pinned month", unpin: "Unpin",
  },
  tr: {
    dataAsOf: "Veri tarihi", latest: "En güncel", historical: "Geçmiş görünüm", reset: "En güncele dön",
    MONTHS: ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"],
    prevMonth: "Önceki ay", nextMonth: "Sonraki ay",
    source: "Kaynak ve tanım", onMonth: "aylık", onWeek: "haftalık", onYear: "yıllık",
    weekly: "haftalık", monthly: "aylık", quarterly: "çeyreklik", streakRun: (n: number, up: boolean, w: boolean, since: string) => `${n} ${w ? "haftadır" : "aydır"} üst üste ${up ? "yükseliş" : "düşüş"} · ${since}'${trAbl(since.slice(-4))} beri`, inflationAvg: "Enflasyon, 12 aylık ortalama",
    range: "Aralık", all: "Tümü",
    nplNote: "Takipteki kredi stokunun toplam kredilere oranı; yeni temerrüt oranı değildir.",
    weeklyNote: "Haftalık bülten. Nominal: enflasyondan arındırılmamıştır.",
    ttmNote: "Son 12 ay; BDDK'nın yılbaşından bu yana oranından hesaplanır.",
    ldrExcluded: "Kalkınma ve yatırım bankaları gösterilmez: mevduat toplamadıkları için oran tanımsızdır.",
    noDeposits: "Kalkınma ve yatırım bankaları gösterilmez: mevduat toplamazlar.",
    weeklyShareNote: "Haftalık bülten. Yayımlanan iki bakiyenin oranı.",
    measures: "Altı gösterge", yoyS: "yıllık", mom: "aylık", wow: "haftalık",
    whoMoved: "Kim ayrıştı?", byGroup: "banka grubuna göre", vsPrevSub: "önceki döneme kıyasla", vsYearSub: "bir yıl öncesine kıyasla",
    vsPrev: "Önceki dönem", vsYear: "Bir yıl önce", measure: "Gösterge",
    prior: "Önceki", current: "Güncel", change: "Değişim", sectorRef: "Sektör", tapHint: "Eğilimini görmek için bir grup seçin",
    coverageNote: "BDDK'nın yayımladığı grup toplamları. Gruplar kesişir; toplamları sektörü vermez.",
    table: "Tablo", noPriorYear: (p: string) => `Veride ${p} tarihinden bir yıl önceye ait değer yok. Önceki dönemle karşılaştırın.`, noPriorPrev: (p: string) => `Veride ${p} öncesine ait değer yok.`,
    otherFindings: "Diğer bulgular", releases: "Bu görünümdeki yayınlar",
    definition: "Tanım", unit: "Birim", numerator: "Pay", denominator: "Payda", period: "Dönem", coverage: "Kapsam", sourceTable: "Kaynak tablo", seriesCode: "Seri kodu", original: "Asıl yayıncı", values: "Değerler", exportCsv: "CSV indir", close: "Kapat", derivation: "Hesaplama",
    percent: "Yüzde", percentChange: "Bir yıl öncesine göre yüzde değişim", sectorCoverage: "Türkiye'deki tüm bankalar (BDDK sektör toplamı)", openApi: "Carthago API'de aç",
    pinned: "Sabit", pinHint: "Bir ayı tüm sayfada sabitlemek için tıklayın ya da dokunun. Kaldırmak için en son aya tıklayın.", pinChip: "Sabit ay", unpin: "Kaldır",
  },
} as const;

// ───────────────────────────────────────────── dateline ──
export function Dateline({ path, q, months, month, latest, l, crumbs, pin }: {
  path: string; q: Query; months: string[]; month: string; latest: string; l: Locale;
  crumbs?: { href?: string; label: string }[]; pin?: string | null;
}) {
  const t = UI[l];
  const i = months.indexOf(month);
  const prev = i > 0 ? months[i - 1] : null, next = i >= 0 && i < months.length - 1 ? months[i + 1] : null;
  const asofHref = (m: string | null) => hrefWith(path, q, { asof: m == null || m === latest ? undefined : m, pin: q.pin && m && q.pin >= m ? undefined : q.pin });
  return <div className={s.dateline}>
    <div className={s.dlLeft}>
      <span className={s.dlK}>{t.dataAsOf}</span>
      {prev ? <Link className={s.dlStep} href={asofHref(prev)} scroll={false} aria-label={t.prevMonth}>‹</Link> : <span className={s.dlStep} aria-disabled="true">‹</span>}
      <MonthSelect path={path} query={queryWithout(q, "asof")} months={months} month={month} latest={latest} label={t.dataAsOf} latestLabel={t.latest} monthNames={[...t.MONTHS]} />
      {next ? <Link className={s.dlStep} href={asofHref(next)} scroll={false} aria-label={t.nextMonth}>›</Link> : <span className={s.dlStep} aria-disabled="true">›</span>}
      {month !== latest && <><span className={s.dlHist}>{t.historical}</span><Link className={s.dlReset} href={asofHref(null)} scroll={false}>{t.reset}</Link></>}
      {pin && <span className={s.pinChip}>{t.pinChip} <b>{monthLong(pin, l)}</b><Link href={hrefWith(path, q, { pin: undefined })} scroll={false} aria-label={`${t.unpin} ${monthLong(pin, l)}`}>{t.unpin}</Link></span>}
    </div>
    {crumbs && <div className={s.dlRight}><nav className={s.crumb} aria-label="Breadcrumb">
      {crumbs.map((c, k) => <span key={k} style={{ display: "contents" }}>
        {k > 0 && <span aria-hidden="true">/</span>}
        {c.href ? <Link href={c.href}>{c.label}</Link> : <span aria-current={k === crumbs.length - 1 ? "page" : undefined}>{c.label}</span>}
      </span>)}
    </nav></div>}
  </div>;
}

// ───────────────────────────────────────────── lead ──
export function changeLine(a: Analysis, l: Locale): ReactNode {
  const t = UI[l], m = a.m;
  return <>
    {a.mom != null && <span><b>{pp(a.mom, m.chgDp, l)}</b> {m.freq === "W" ? t.onWeek : t.onMonth}</span>}
    {a.yoy != null && <span><b>{pp(a.yoy, m.chgDp, l)}</b> {t.onYear}</span>}
  </>;
}

/** Why a group is missing from a measure: development & investment banks take no deposits. */
const excludedNote = (m: Analysis["m"], l: Locale) => (!m.excludes?.includes("devinv") ? "" : m.id === "ldr" ? UI[l].ldrExcluded : UI[l].noDeposits);

/** The text column of the lead for one measure: kicker, headline, figure, lede, links.
 *  `ghost` renders an invisible, inert copy that only holds space (see Lead). */
function LeadText({ a, l, links, ghost }: { a: Analysis; l: Locale; links: ReactNode; ghost?: boolean }) {
  const t = UI[l], m = a.m;
  const hl = headline(a, l);
  const note = [m.id === "npl" ? t.nplNote : m.freq === "W" ? (m.unit === "percent" ? t.weeklyShareNote : t.weeklyNote) : m.ttm ? t.ttmNote : "", excludedNote(m, l)].filter(Boolean).join(" ");
  const gs = groupSentence(a, l);
  const g = ghost ? ` ${s.ghost}` : "";
  return <>
    <p className={`${s.kicker}${g}`}>{m.label[l]}</p>
    {ghost
      ? <p className={`${s.headline}${g}`}>{hl.text}</p>
      : <h1 className={s.headline} id="front-headline" data-kind={hl.kind}>{hl.text}</h1>}
    {a.last && <div className={`${s.lf}${g}`}>
      <div className={s.lfNum}>{pct(a.last.value, m.dp, l)}</div>
      <div className={s.lfMeta}>
        <div className={s.lfChg}>{changeLine(a, l)}</div>
        <div className={s.lfDate}><span className={s.dotNow} aria-hidden="true" />{periodLong(a.last.period, m.freq, l)}
          {a.year && <span className={s.lfPrior}><span className={s.dotPrior} aria-hidden="true" />{periodShort(a.year.period, m.freq, l)} {pct(a.year.value, m.dp, l)}</span>}
        </div>
      </div>
    </div>}
    <p className={`${s.lede}${g}`}>{gs && <span>{gs} </span>}{note && <span className={s.muted}>{note}</span>}</p>
    <div className={`${s.links}${g}`}>{links}</div>
  </>;
}

/**
 * The lead: a measure's headline, figure and chart. `alts` are the other
 * measures this slot can show on the page (the band's). Their text is laid
 * into the same grid cells as invisible copies, so each row is as tall as its
 * tallest version and switching measures never changes the lead's height:
 * the band and everything below stay put.
 */
export function Lead({ a, l, path, q, range, links, alts = [], pin, pinnable }: {
  a: Analysis; l: Locale; path: string; q: Query; range: "2y" | "3y" | "all";
  links: ReactNode | ((a: Analysis) => ReactNode); alts?: Analysis[]; pin?: string | null; pinnable?: boolean;
}) {
  const t = UI[l], m = a.m;
  const linksFor = (x: Analysis) => (typeof links === "function" ? links(x) : links);
  const streakOn = a.streak.n >= STREAK_MIN[m.freq];
  const pinSec = pin ? a.sec.findIndex((r) => r.period === pin) : -1;
  const yi = a.year ? a.sec.indexOf(a.year) : -1;
  const must = [yi, pinSec].filter((i) => i >= 0);
  const from = windowStart(a.sec.length, m.freq, range, must.length ? Math.min(...must) : undefined);
  const pts = a.sec.slice(from);
  const ghosts = alts.filter((x) => x.m.id !== m.id);
  return <section className={`${s.grid12} ${s.lead}`} aria-labelledby="front-headline">
    <LeadText a={a} l={l} links={linksFor(a)} />
    {ghosts.length > 0 && <div className={s.ghosts} aria-hidden="true" inert>
      {ghosts.map((x) => <LeadText key={x.m.id} a={x} l={l} links={linksFor(x)} ghost />)}
    </div>}
    <figure className={s.leadFig}>
      <div className={s.rangeRow}>
        <span className={s.seg} role="group" aria-label={t.range}>
          {(["2y", "3y", "all"] as const).map((k) => <Link key={k} href={hrefWith(path, q, { range: k === "3y" ? undefined : k })} scroll={false} aria-current={String(range === k) as "true" | "false"}>{k === "all" ? t.all : k.toUpperCase()}</Link>)}
        </span>
      </div>
      {a.empty ? <p className={s.mvEmpty}>{m.metric[l]} —</p> : <FrontChart
        series={[{ id: m.id, pts, kind: "hero" }]} freq={m.freq} dp={m.dp} locale={l}
        title={m.metric[l]} freqLabel={m.freq === "W" ? t.weekly : t.monthly} source={m.table[l]}
        height={330} compactHeight={200}
        yearAgo={a.year?.period ?? null}
        streakBase={streakOn ? a.sec[a.streak.baseIdx]?.period : null} streakLabel={streakOn ? t.streakRun(a.streak.n, a.streak.dir > 0, m.freq === "W", periodShort(a.sec[a.streak.baseIdx].period, m.freq, l)) : undefined}
        reference={a.cpi ? { pts: a.cpi.series, label: t.inflationAvg } : null}
        pin={pinSec >= 0 ? pin : null}
        pinBase={pinnable ? { path, query: queryWithout(q, "pin") } : null}
        pinnedLabel={t.pinned} pinHint={t.pinHint} holdHint={ghosts.length > 0} holdSources={ghosts.map((x) => x.m.table[l])} />}
    </figure>
  </section>;
}

export function SourceLink({ href, l }: { href: string; l: Locale }) {
  return <Link href={href} scroll={false} className={s.srcLink} aria-haspopup="dialog"><span className={s.srcGlyph} aria-hidden="true">§</span>{UI[l].source}</Link>;
}

// ───────────────────────────────────────────── band ──
export function Spark({ pts, w = 56, h = 20 }: { pts: Pt[]; w?: number; h?: number }) {
  const v = pts.map((r) => r.value).filter((q): q is number => q != null);
  if (v.length < 2) return null;
  const lo = Math.min(...v), hi = Math.max(...v);
  const x = (i: number) => 1 + (i / Math.max(1, pts.length - 1)) * (w - 4);
  const y = (q: number) => 2 + (1 - (q - lo) / (hi - lo || 1)) * (h - 4);
  const d = pts.map((r, i) => (r.value == null ? "" : `${i && pts[i - 1].value != null ? "L" : "M"}${x(i).toFixed(1)},${y(r.value).toFixed(1)}`)).join("");
  const lastV = pts[pts.length - 1].value;
  return <svg width={w} height={h} viewBox={`0 0 ${w} ${h}`} className={s.spark} aria-hidden="true"><path d={d} />{lastV != null && <circle cx={x(pts.length - 1)} cy={y(lastV)} r={2.4} />}</svg>;
}

export interface BandItem { key: string; label: string; value: string; change: string; date: string; source?: string; href: string; current?: boolean; spark?: Pt[] }
export function Band({ items, label }: { items: BandItem[]; label: string }) {
  return <nav className={s.band} aria-label={label} style={{ ["--n" as string]: items.length } as React.CSSProperties}>
    {items.map((it) => <Link key={it.key} href={it.href} scroll={it.href.includes("#")} className={s.ms} aria-current={it.current ? "true" : undefined}>
      <span className={s.msLabel}>{it.label}</span>
      <span className={s.msRow}><span className={s.msVal}>{it.value}</span>{it.spark && <Spark pts={it.spark} />}</span>
      <span className={s.msChg}>{it.change} <span className={s.msDate}>{it.date}</span></span>
      {it.source && <span className={s.msSrc}>{it.source}</span>}
    </Link>)}
  </nav>;
}

export function measureBandItems(analyses: Analysis[], current: string, l: Locale, cmp: "yoy" | "prev", hrefFor: (id: string) => string, short = false): BandItem[] {
  const t = UI[l];
  return analyses.map((a) => {
    const m = a.m;
    const chg = a.empty ? null : cmp === "prev" ? a.mom : a.yoy;
    const sparkFrom = windowStart(a.sec.length, m.freq, "2y");
    return {
      key: m.id, label: (short ? m.short ?? m.label : m.label)[l], value: a.empty || !a.last ? "—" : pct(a.last.value, m.dp, l),
      change: chg == null ? "" : `${pp(chg, m.chgDp, l)} ${cmp === "prev" ? (m.freq === "W" ? t.wow : t.mom) : t.yoyS}`,
      date: a.last ? periodShort(a.last.period, m.freq, l) : "", href: hrefFor(m.id), current: m.id === current,
      spark: a.empty ? undefined : a.sec.slice(sparkFrom),
    };
  });
}

// ───────────────────────────────────────────── who moved ──
function niceTicks(lo: number, hi: number, n = 4) {
  const span = hi - lo || 1, raw = span / n, mag = Math.pow(10, Math.floor(Math.log10(raw)));
  const step = [1, 2, 2.5, 5, 10].map((x) => x * mag).find((x) => span / x <= n + 0.5) ?? mag * 10;
  const out: number[] = [];
  for (let v = Math.floor(lo / step) * step; v <= hi + step * 1e-3; v += step) out.push(Number(v.toFixed(6)));
  return out;
}
const tickDp = (ticks: number[]) => { const st = ticks.length > 1 ? Math.abs(ticks[1] - ticks[0]) : 1; return st >= 1 ? 0 : st >= 0.1 ? 1 : 2; };

function GroupTrend({ g, sector, a, l }: { g: GroupMove; sector?: GroupMove; a: Analysis; l: Locale }) {
  const m = a.m, t = UI[l];
  const n = m.freq === "W" ? 104 : 24;
  const gs = (g.series ?? []).slice(-n);
  if (gs.length < 2) return null;
  // Same axis as the group: the sector line is matched to the group's periods.
  const secBy = new Map((sector?.series ?? []).map((r) => [r.period, r.value]));
  const ss: Pt[] = gs.map((r) => ({ period: r.period, value: secBy.get(r.period) ?? null }));
  const name = GROUP_LABEL[g.group][l];
  const series: ChartSeries[] = g.group === "sector" || !sector
    ? [{ id: "g", pts: gs, kind: "hero" }]
    : [{ id: "g", pts: gs, kind: "hero", label: name }, { id: "sec", pts: ss, kind: "ink", label: GROUP_LABEL.sector[l] }];
  return <div className={s.mvTrend}>
    <FrontChart series={series} freq={m.freq} dp={m.dp} locale={l}
      title={`${name} · ${m.metric[l]}`} freqLabel={m.freq === "W" ? t.weekly : t.monthly} source={m.table[l]}
      height={272} compactHeight={200} endLabels={series.length > 1 ? "side" : "dot"} />
  </div>;
}

export function WhoMoved({ a, l, path, q, open, metricSwitch }: {
  a: Analysis; l: Locale; path: string; q: Query; open: string | null;
  metricSwitch?: { id: string; label: string; current: boolean; href: string }[];
}) {
  const t = UI[l], m = a.m;
  const cmpLinks = <span className={s.seg} role="group" aria-label={t.vsYear}>
    <Link href={hrefWith(path, q, { cmp: "prev" })} scroll={false} aria-current={String(a.cmp === "prev") as "true" | "false"}>{t.vsPrev}</Link>
    <Link href={hrefWith(path, q, { cmp: undefined })} scroll={false} aria-current={String(a.cmp !== "prev") as "true" | "false"}>{t.vsYear}</Link>
  </span>;
  const head = <div className={s.mvHead}>
    <div>
      <h2 className={s.mvTitle}>{t.whoMoved}</h2>
      <p className={s.mvSub}>{m.metric[l]}, {t.byGroup}, {a.cmp === "prev" ? t.vsPrevSub : t.vsYearSub}{a.last ? ` · ${periodShort(a.last.period, m.freq, l)}` : ""}</p>
    </div>
    <div className={s.mvCtl}>
      {metricSwitch && <span className={s.seg} role="group" aria-label={t.measure}>{metricSwitch.map((ms) => <Link key={ms.id} href={ms.href} scroll={false} aria-current={String(ms.current) as "true" | "false"}>{ms.label}</Link>)}</span>}
      {cmpLinks}
    </div>
  </div>;
  if (a.empty || !a.last) return <section className={s.moved} id="who-moved" aria-label={t.whoMoved}>{head}</section>;
  const rows = a.groups.filter((g) => g.eligible);
  const sector = rows.find((g) => g.group === "sector");
  if (!sector) return <section className={s.moved} id="who-moved" aria-label={t.whoMoved}>{head}
    <p className={s.mvEmpty}>{(a.cmp === "prev" ? t.noPriorPrev : t.noPriorYear)(periodLong(a.last.period, m.freq, l))}</p></section>;
  const others = rows.filter((g) => g.group !== "sector").sort((p, r) => (r.change as number) - (p.change as number));
  const excluded = a.groups.filter((g) => !g.eligible && g.group !== "sector");
  const all = rows.flatMap((g) => [g.now as number, g.prior as number]);
  let lo = Math.min(...all), hi = Math.max(...all);
  const pad = (hi - lo) * 0.06 || 0.5;
  lo -= pad; hi += pad;
  const xs = (v: number) => ((v - lo) / (hi - lo)) * 100;
  const ticks = niceTicks(lo, hi, 4).filter((v) => v >= lo && v <= hi);
  const secX = xs(sector.now as number);
  const notes: string[] = [t.coverageNote];
  if (excluded.some((g) => g.reason === "undefined")) notes.push(excludedNote(m, l));
  if (m.freq === "W") notes.push(m.unit === "percent" ? t.weeklyShareNote : t.weeklyNote);
  if (m.ttm) notes.push(t.ttmNote);
  const row = (g: GroupMove, isSector: boolean) => {
    const isOpen = open === g.group;
    const a1 = xs(g.prior as number), a2 = xs(g.now as number);
    return <div key={g.group} role="listitem">
      <Link href={hrefWith(path, q, { g: isOpen ? undefined : g.group })} scroll={false} className={s.mvRow} data-sector={String(isSector)} aria-expanded={isOpen}>
        <span className={s.mvName}>{GROUP_LABEL[g.group][l]}</span>
        <span className={s.mvPlot} aria-hidden="true">
          {!isSector && <span className={s.mvSecRef} style={{ left: `${secX}%` }} />}
          <span className={s.mvLink} style={{ left: `${Math.min(a1, a2)}%`, width: `${Math.abs(a2 - a1)}%` }} />
          <span className={s.mvDot} data-k="prior" style={{ left: `${a1}%` }} />
          <span className={s.mvDot} data-k="now" style={{ left: `${a2}%` }} />
        </span>
        <span className={s.mvNums}><span>{pct(g.now, m.dp, l)}</span><span className={s.mvChg}>{pp(g.change, m.chgDp, l)}</span></span>
      </Link>
      {isOpen && <GroupTrend g={g} sector={sector} a={a} l={l} />}
    </div>;
  };
  const priorP = sector.priorPeriod as string;
  return <section className={s.moved} id="who-moved" aria-label={t.whoMoved}>
    {head}
    <div className={s.mvScale} aria-hidden="true">
      <span />
      <span className={s.mvScaleP}>{ticks.map((v) => <span key={v} className={s.mvTk} style={{ left: `${xs(v)}%` }}>{pct(v, tickDp(ticks), l)}</span>)}</span>
      <span className={s.mvScaleR}><span>{t.current}</span><span>{t.change}</span></span>
    </div>
    <div role="list">{row(sector, true)}{others.map((g) => row(g, false))}</div>
    <div className={s.mvLegend}>
      <span><span className={s.dotPrior} />{t.prior} · {periodShort(priorP, m.freq, l)}</span>
      <span><span className={s.dotNow} />{t.current} · {periodShort(a.last.period, m.freq, l)}</span>
      <span><span className={s.secRef} />{t.sectorRef}</span>
      <span className={s.mvHint}>{t.tapHint}</span>
    </div>
    <p className={s.mvNotes}>{notes.join(" ")}</p>
    <details className={s.details}>
      <summary>{t.table}</summary>
      <table className={s.table}>
        <thead><tr><th scope="col" /><th scope="col">{t.prior} ({periodShort(priorP, m.freq, l)})</th><th scope="col">{t.current} ({periodShort(a.last.period, m.freq, l)})</th><th scope="col">{t.change}</th></tr></thead>
        <tbody>{[sector, ...others].map((g) => <tr key={g.group}><th scope="row">{GROUP_LABEL[g.group][l]}</th><td>{pct(g.prior, m.dp, l)}</td><td>{pct(g.now, m.dp, l)}</td><td>{pp(g.change, m.chgDp, l)}</td></tr>)}</tbody>
      </table>
    </details>
  </section>;
}

// ───────────────────────────────────────────── findings and releases ──
export function FindingsIndex({ analyses, current, l, hrefFor }: { analyses: Analysis[]; current: string; l: Locale; hrefFor: (id: string) => string }) {
  return <section className={s.findings}>
    <h2 className={s.secTitle}>{UI[l].otherFindings}</h2>
    <ol className={s.list}>{analyses.filter((a) => a.m.id !== current).map((a) => <li key={a.m.id}>
      <Link href={hrefFor(a.m.id)} className={s.fi}>
        <span className={s.fiK}>{a.m.label[l]}</span>
        <span className={s.fiH}>{headline(a, l).text}</span>
        <span className={s.fiV}>{a.last ? pct(a.last.value, a.m.dp, l) : "—"}<span className={s.fiD}>{a.last ? periodShort(a.last.period, a.m.freq, l) : ""}</span></span>
      </Link>
    </li>)}</ol>
  </section>;
}

export function ReleaseList({ title, items }: { title: string; items: { date: string; label: string; sub?: string; href: string }[] }) {
  return <section className={s.releases}>
    <h2 className={s.secTitle}>{title}</h2>
    <ul className={s.list}>{items.map((r, i) => <li key={i} className={s.rl}>
      <span className={s.rlD}>{r.date}</span>
      <a className={s.rlK} href={r.href} rel="noopener">{r.label}</a>
      {r.sub && <span className={s.rlS}>{r.sub}</span>}
    </li>)}</ul>
  </section>;
}

// ───────────────────────────────────────────── source drawer ──
export interface DrawerSpec {
  title: string;
  dl: ([string, ReactNode] | null)[];
  head: string[];
  rows: string[][];
  csvName: string;
  csv: string;
}

export function measureSpec(a: Analysis, l: Locale, asof: string | null): DrawerSpec | null {
  const t = UI[l], m = a.m;
  if (a.empty || !a.last) return null;
  const sec = m.freq === "W" ? WEEKLY_CODE.sector : MONTHLY_CODE.sector;
  const codes = (m.parts ? [...m.parts.num, m.parts.den] : [m.code]).map((c) => c.replace("{c}", sec));
  const nNum = m.parts?.num.length ?? 1;
  return {
    title: m.metric[l],
    dl: [
      [t.definition, m.def[l]],
      [t.unit, m.unit === "percent" ? t.percent : t.percentChange],
      [t.numerator, m.num[l]],
      [t.denominator, m.den[l]],
      m.deriv ? [t.derivation, m.deriv[l]] : null,
      [t.period, periodLong(a.last.period, m.freq, l)],
      [t.coverage, t.sectorCoverage],
      [t.sourceTable, m.table[l]],
      [t.seriesCode, <span key="c">{codes.map((code, i) => <span key={code}>{i > 0 && (i === nNum ? " ÷ " : " + ")}<code>{code}</code> · <a href={`/api/v1/series?series=${code}`} rel="noopener">{t.openApi}</a></span>)}</span>],
      [t.original, <a key="o" href={m.original} rel="noopener">{m.original.replace("https://", "")}</a>],
    ],
    head: [t.period, m.metric[l]],
    rows: a.sec.slice(-13).reverse().map((r) => [periodShort(r.period, m.freq, l), pct(r.value, m.dp, l)]),
    csvName: `carthago-${m.id}-sector${asof ? `-asof-${asof}` : ""}.csv`,
    csv: [`period,${m.id === "credit" ? "loans_yoy_pct" : m.unit === "percentChange" ? `${m.id}_yoy_pct` : `${m.id}_pct`}`, ...a.sec.map((r) => `${r.period},${r.value == null ? "" : r.value.toFixed(4)}`)].join("\n"),
  };
}

export function SourceDrawer({ spec, closeHref, l }: { spec: DrawerSpec | null; closeHref: string; l: Locale }) {
  if (!spec) return null;
  const t = UI[l];
  return <>
    <Link href={closeHref} scroll={false} className={s.scrim} aria-label={t.close} tabIndex={-1} />
    <div className={s.drawer} role="dialog" aria-modal="true" aria-labelledby="front-drawer-title">
      <div className={s.drHead}>
        <div><p className={s.drK}>{t.source}</p><h2 id="front-drawer-title" className={s.drTitle}>{spec.title}</h2></div>
        <Link id="front-drawer-close" href={closeHref} scroll={false} className={s.drClose} aria-label={t.close}>×</Link>
      </div>
      <dl className={s.drDl}>{spec.dl.filter((x): x is [string, ReactNode] => x != null).map(([k, v]) => <div key={k} style={{ display: "contents" }}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
      <h3 className={s.drSub}>{t.values}</h3>
      <div className={s.drScroll}><table className={s.table}>
        <thead><tr>{spec.head.map((c) => <th key={c} scope="col">{c}</th>)}</tr></thead>
        <tbody>{spec.rows.map((r) => <tr key={r[0]}><th scope="row">{r[0]}</th>{r.slice(1).map((c, i) => <td key={i}>{c}</td>)}</tr>)}</tbody>
      </table></div>
      <a className={s.drCsv} href={`data:text/csv;charset=utf-8,${encodeURIComponent(spec.csv)}`} download={spec.csvName}>{t.exportCsv}</a>
      <DrawerKeys closeHref={closeHref} />
    </div>
  </>;
}

export { monthShort };
