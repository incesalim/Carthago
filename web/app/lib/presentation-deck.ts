/**
 * Deck HTML builder — the sector deck as a print-ready 16:9 HTML document in
 * the site's own "Front Page" language (web/DESIGN.md): a white page, one
 * ultramarine opening (the cover), Familjen Grotesk only, ink rules and
 * hairlines, ultramarine spent on the measure.
 *
 * Who opens it, and why: someone who wants the month's sector picture in ten
 * minutes, or has to present it — the reader of a bank research house's
 * monthly sector outlook. So it reads like one: the cover with its data dates,
 * the six key findings, a scorecard by bank group, one slide per chapter
 * (credit, funding, asset quality, capital, profitability: a computed headline,
 * the chart that draws it, who moved, the chapter's other measures), and the
 * sources. Every sentence and figure comes from `DeckModel` (lib/presentation-
 * data.ts), i.e. from the engine the home page uses; nothing here computes a
 * claim. A missing value prints "—", never 0.
 *
 * Pure string builder (no DOM, no React). Served by app/api/presentation; the
 * browser's print → "Save as PDF" is the render step (Workers can't run
 * headless Chrome; scripts/generate_presentation.py prints it unattended).
 */
import {
  GROUP_LABEL, GROUPS, groupSentence, headline, pct, periodLong, periodShort, pp, trAbl, windowStart,
  type Analysis, type GroupMove, type Locale, type Measure, type Pt,
} from "./findings";
import type { DeckChapter, DeckModel } from "./presentation-data";

export interface DeckOptions {
  /** Site origin for the font and logo files (absolute, so a saved copy still finds them). */
  origin: string;
  /** Overrides the cover title. */
  title?: string;
  /** 'YYYY-MM-DD'. */
  generatedAt?: string;
  autoPrint?: boolean;
  /** Query string (without lang) for the preview's language links. */
  query?: string;
}

// Tokens: web/app/globals.css (light). The deck is a printed document, so it
// has no dark variant.
const C = {
  card: "#FFFFFF", ground: "#F6F7F9", ink: "#10131A", ink2: "#4E5562", faint: "#61687A",
  border: "#DCDFE5", hair: "#ECEEF2", data: "#2236D4", block: "#2236D4", blockMuted: "#D3D8FF",
};

type L2 = Record<Locale, string>;
const T = {
  en: {
    lang: "en",
    title: "Turkish banking sector",
    kind: "Monthly sector outlook",
    monthly: "Monthly bulletin", weekly: "Weekly bulletin",
    sources: (cpi: boolean) => `Source: BDDK monthly and weekly bulletins${cpi ? "; inflation: TÜİK, via TCMB EVDS" : ""}.`,
    generated: (d: string) => `Generated ${d} from the live data`,
    historical: "Historical view",
    keyTitle: "Key findings",
    keySub: (m: string) => `The home page's six measures, ${m}. Change against a year earlier.`,
    yoy: "on the year",
    scoreTitle: "Scorecard by bank group",
    scoreSub: "Latest value and change against a year earlier, as BDDK publishes each group.",
    scoreDash: "— not defined for the group, or no figure in the data (never zero).",
    whoMoved: "Who moved?", byGroup: "By bank group, against a year earlier",
    current: "Current", change: "Change",
    sectorRef: "Dashed line: sector",
    also: "Also in this chapter",
    sourceLbl: "Source",
    srcTitle: "Sources and definitions",
    srcCols: ["Measure", "Source table", "Latest"],
    about: "About this deck",
    aboutText: "Every figure, headline and comparison here is computed by the same engine, on the same data date, as the home page and the chapter pages of carthago.app, so the deck and the site cannot disagree. The deck is rebuilt from the live data each time it is opened.",
    terms: "Not investment advice. The data belongs to its publishers (BDDK, TÜİK) and its reuse is subject to their terms.",
    toolbar: "Sector deck. To save a PDF, press Ctrl / Cmd + P and choose “Save as PDF”.",
    save: "Save as PDF",
    empty: "No data yet.",
    coverageNote: "BDDK's published group aggregates. Groups overlap and do not add up to the sector.",
    nplNote: "The stock of non-performing loans as a share of all loans, not the rate of new defaults.",
    weeklyNote: "Weekly bulletin. Nominal: not adjusted for inflation.",
    weeklyShareNote: "Weekly bulletin. A share of two published balances.",
    ttmNote: "Trailing 12 months, from BDDK's year-to-date ratio.",
    ldrExcluded: "Development & investment banks are not shown: they take no deposits, so the ratio is not defined.",
    noDeposits: "Development & investment banks are not shown: they take no deposits.",
    inflationAvg: "Inflation, 12-month average",
    streakRun: (n: number, up: boolean, w: boolean, since: string) => `${up ? "Up" : "Down"} ${n} ${w ? "weeks" : "months"} in a row · since ${since}`,
    last3y: "last three years",
    noPrior: "No figure a year earlier in the data.",
  },
  tr: {
    lang: "tr",
    title: "Türk bankacılık sektörü",
    kind: "Aylık sektör görünümü",
    monthly: "Aylık bülten", weekly: "Haftalık bülten",
    sources: (cpi: boolean) => `Kaynak: BDDK aylık ve haftalık bültenleri${cpi ? "; enflasyon: TÜİK, TCMB EVDS üzerinden" : ""}.`,
    generated: (d: string) => `${d} tarihinde güncel veriden üretildi`,
    historical: "Geçmiş görünüm",
    keyTitle: "Öne çıkanlar",
    keySub: (m: string) => `Ana sayfadaki altı gösterge, ${m}. Değişim bir yıl öncesine göre.`,
    yoy: "yıllık",
    scoreTitle: "Banka gruplarına göre karne",
    scoreSub: "Son değer ve bir yıl öncesine göre değişim; her grup BDDK'nın yayımladığı gibi.",
    scoreDash: "— grup için tanımsız ya da veride değer yok (sıfır değildir).",
    whoMoved: "Kim ayrıştı?", byGroup: "Banka grubuna göre, bir yıl öncesine kıyasla",
    current: "Güncel", change: "Değişim",
    sectorRef: "Kesikli çizgi: sektör",
    also: "Bu bölümde ayrıca",
    sourceLbl: "Kaynak",
    srcTitle: "Kaynaklar ve tanımlar",
    srcCols: ["Gösterge", "Kaynak tablo", "Son veri"],
    about: "Bu sunum hakkında",
    aboutText: "Buradaki her rakam, başlık ve karşılaştırma carthago.app ana sayfası ve bölüm sayfalarıyla aynı hesaplamadan, aynı veri tarihinde üretilir; sunum ile site birbirinden farklı rakam veremez. Sunum her açılışta güncel veriden yeniden oluşturulur.",
    terms: "Yatırım tavsiyesi değildir. Veriler yayımcılarına (BDDK, TÜİK) aittir; yeniden kullanımı onların koşullarına tabidir.",
    toolbar: "Sektör sunumu. PDF olarak kaydetmek için Ctrl / Cmd + P'ye basıp “PDF olarak kaydet”i seçin.",
    save: "PDF olarak kaydet",
    empty: "Henüz veri yok.",
    coverageNote: "BDDK'nın yayımladığı grup toplamları. Gruplar kesişir; toplamları sektörü vermez.",
    nplNote: "Takipteki kredi stokunun toplam kredilere oranı; yeni temerrüt oranı değildir.",
    weeklyNote: "Haftalık bülten. Nominal: enflasyondan arındırılmamıştır.",
    weeklyShareNote: "Haftalık bülten. Yayımlanan iki bakiyenin oranı.",
    ttmNote: "Son 12 ay; BDDK'nın yılbaşından bu yana oranından hesaplanır.",
    ldrExcluded: "Kalkınma ve yatırım bankaları gösterilmez: mevduat toplamadıkları için oran tanımsızdır.",
    noDeposits: "Kalkınma ve yatırım bankaları gösterilmez: mevduat toplamazlar.",
    inflationAvg: "Enflasyon, 12 aylık ortalama",
    streakRun: (n: number, up: boolean, w: boolean, since: string) => `${n} ${w ? "haftadır" : "aydır"} üst üste ${up ? "yükseliş" : "düşüş"} · ${since}'${trAbl(since.slice(-4))} beri`,
    last3y: "son üç yıl",
    noPrior: "Veride bir yıl öncesine ait değer yok.",
  },
} as const;

const MONTHS: Record<Locale, string[]> = {
  en: ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"],
  tr: ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"],
};
const dayLong = (d: string, l: Locale) => `${Number(d.slice(8, 10))} ${MONTHS[l][Number(d.slice(5, 7)) - 1]} ${d.slice(0, 4)}`;
const monthLong = (p: string, l: Locale) => `${MONTHS[l][Number(p.slice(5, 7)) - 1]} ${p.slice(0, 4)}`;

function esc(s: string): string {
  return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/'/g, "&#x27;");
}
const pad2 = (n: number) => String(n).padStart(2, "0");
const lbl = (m: Measure, l: Locale, short = false) => (short ? m.short ?? m.label : m.label)[l];
/** A measure's name where the chapter is not said around it (the NPL ratio's band label is the chapter's). */
const rowName = (m: Measure, l: Locale) => (m.id === "npl" ? m.metric : m.short ?? m.label)[l];

/** The note a measure's figure carries on the site (front-parts LeadText). */
function baseNote(m: Measure, l: Locale): string {
  const t = T[l];
  return m.id === "npl" ? t.nplNote : m.freq === "W" ? (m.unit === "percent" ? t.weeklyShareNote : t.weeklyNote) : m.ttm ? t.ttmNote : "";
}
function measureNote(m: Measure, l: Locale): string {
  const t = T[l];
  const base = baseNote(m, l);
  const ex = !m.excludes?.includes("devinv") ? "" : m.id === "ldr" ? t.ldrExcluded : t.noDeposits;
  return [base, ex].filter(Boolean).join(" ");
}

function changeText(a: Analysis, l: Locale): string {
  return a.yoy == null ? "" : `${pp(a.yoy, a.m.chgDp, l)} ${T[l].yoy}`;
}
const dateText = (a: Analysis, l: Locale) => (a.last ? periodLong(a.last.period, a.m.freq, l) : "");

// ───────────────────────────────────────────── marks ──

function niceTicks(lo: number, hi: number, n: number): number[] {
  const span = hi - lo || 1, raw = span / n, mag = Math.pow(10, Math.floor(Math.log10(raw)));
  const step = [1, 2, 2.5, 5, 10].map((x) => x * mag).find((x) => span / x <= n + 0.5) ?? mag * 10;
  const out: number[] = [];
  for (let t = Math.floor(lo / step) * step; t <= hi + step * 1e-3; t += step) out.push(Number(t.toFixed(6)));
  return out;
}
const tickDp = (ticks: number[]) => { const st = ticks.length > 1 ? Math.abs(ticks[1] - ticks[0]) : 1; return st >= 1 ? 0 : st >= 0.1 ? 1 : 2; };
const f1 = (v: number) => v.toFixed(1);

/**
 * The lead chart: the sector line over three years (widened to keep the year-
 * earlier point and a streak's start in view), the solid current dot and the
 * hollow year-earlier dot, a shaded streak band when the headline is a streak,
 * and the inflation reference where the measure carries one — FrontChart's
 * vocabulary, drawn static.
 */
function leadChart(a: Analysis, l: Locale, W: number, H: number): { svg: string; legend: string } {
  const m = a.m, t = T[l];
  const sec = a.sec;
  let legend = "";
  if (sec.length < 2) return { svg: "", legend };
  const kind = headline(a, l).kind;
  const yaFull = a.year ? sec.findIndex((p) => p.period === a.year!.period) : -1;
  let from = windowStart(sec.length, m.freq, "3y", yaFull >= 0 ? yaFull : undefined);
  const stFull = kind === "streak" ? a.streak.baseIdx : -1;
  if (stFull >= 0 && stFull < from) from = Math.max(0, stFull - (m.freq === "W" ? 4 : 2));
  const pts = sec.slice(from);
  const n = pts.length;
  const ref = a.cpi ? a.cpi.series.filter((r) => r.value != null && r.period >= pts[0].period.slice(0, 7) && r.period <= pts[n - 1].period.slice(0, 7)) : [];
  const vals = [...pts.map((p) => p.value as number), ...ref.map((r) => r.value as number)];
  const vmin = Math.min(...vals), vmax = Math.max(...vals);
  let lo = vmin, hi = vmax;
  const padV = (hi - lo) * 0.12 || 1;
  lo -= padV; hi += padV;
  if (lo < 0 && vmin >= 0) lo = 0;
  const ticks = niceTicks(lo, hi, 4);
  lo = Math.min(lo, ticks[0]); hi = Math.max(hi, ticks[ticks.length - 1]);
  const padL = 52, padR = 16, padT = stFull >= 0 ? 30 : 20, padB = 28;
  const x = (i: number) => padL + (i / Math.max(1, n - 1)) * (W - padL - padR);
  const y = (v: number) => padT + (1 - (v - lo) / (hi - lo)) * (H - padT - padB);
  const idx = (p: string) => pts.findIndex((q) => q.period === p);
  const d = pts.map((p, i) => `${i ? "L" : "M"}${f1(x(i))},${f1(y(p.value as number))}`).join("");
  const parts: string[] = [];
  const dp = tickDp(ticks);
  for (const tk of ticks) {
    if (tk < lo - 1e-9 || tk > hi + 1e-9) continue;
    parts.push(`<line x1="${padL}" x2="${W - padR}" y1="${f1(y(tk))}" y2="${f1(y(tk))}" stroke="${C.hair}"/>`);
    parts.push(`<text x="${padL - 8}" y="${f1(y(tk) + 4.5)}" text-anchor="end" class="tick">${esc(pct(tk, dp, l))}</text>`);
  }
  pts.forEach((p, i) => {
    const first = m.freq === "M" ? p.period.slice(5, 7) === "01" : i > 0 && p.period.slice(0, 4) !== pts[i - 1].period.slice(0, 4);
    if (!first) return;
    parts.push(`<line x1="${f1(x(i))}" x2="${f1(x(i))}" y1="${H - padB}" y2="${H - padB + 5}" stroke="${C.border}"/>`);
    parts.push(`<text x="${f1(x(i))}" y="${H - 6}" text-anchor="middle" class="tick">${p.period.slice(0, 4)}</text>`);
  });
  parts.push(`<line x1="${padL}" x2="${W - padR}" y1="${H - padB}" y2="${H - padB}" stroke="${C.border}"/>`);
  // streak band
  const sb = stFull >= 0 ? idx(sec[stFull].period) : -1;
  if (sb >= 0) {
    parts.push(`<rect x="${f1(x(sb))}" y="${padT - 8}" width="${f1(x(n - 1) - x(sb))}" height="${f1(H - padT - padB + 8)}" fill="${C.data}" fill-opacity="0.06"/>`);
    const label = t.streakRun(a.streak.n, a.streak.dir > 0, m.freq === "W", periodShort(sec[stFull].period, m.freq, l));
    const atEnd = x(sb) + 6 + label.length * 7 > W - padR;
    parts.push(`<text x="${f1(atEnd ? x(n - 1) : x(sb) + 6)}" y="${padT - 14}" text-anchor="${atEnd ? "end" : "start"}" class="mark">${esc(label)}</text>`);
  }
  // Labels are placed after the lines, each in the first candidate spot that
  // keeps clear of every line and of the labels placed before it.
  const heroXY = pts.map((p, i) => [x(i), y(p.value as number)] as const);
  const refXY = ref.map((r) => { const j = pts.findIndex((q) => q.period.slice(0, 7) === r.period.slice(0, 7)); return j < 0 ? null : ([x(j), y(r.value as number)] as const); })
    .filter((v): v is readonly [number, number] => v !== null);
  const lines = [heroXY, refXY];
  const boxes: Box[] = [];
  if (sb >= 0) boxes.push([padL, 0, W, padT - 6]);
  const place = (cands: { x: number; y: number; anchor: "start" | "end"; w: number; h: number }[]) => {
    for (const c of cands) {
      const b: Box = [c.anchor === "end" ? c.x - c.w : c.x, c.y - c.h + 3, c.anchor === "end" ? c.x : c.x + c.w, c.y + 4];
      if (b[0] < padL || b[2] > W - 2 || b[1] < 0 || b[3] > H - padB) continue;
      if (boxes.some((o) => overlaps(o, b)) || lines.some((ln) => hitsLine(ln, b))) continue;
      boxes.push(b);
      return c;
    }
    return null;
  };
  if (ref.length > 1) {
    const rd = refXY.map(([px, py], i) => `${i ? "L" : "M"}${f1(px)},${f1(py)}`).join("");
    parts.push(`<path d="${rd}" fill="none" stroke="${C.faint}" stroke-width="1.25" stroke-dasharray="4 3"/>`);
  }
  parts.push(`<path d="${d}" fill="none" stroke="${C.data}" stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round"/>`);
  // current dot and value
  const lv = pts[n - 1].value as number, lx = x(n - 1), ly = y(lv);
  const nowTxt = pct(lv, m.dp, l), nowW = nowTxt.length * 9 + 4;
  parts.push(`<circle cx="${f1(lx)}" cy="${f1(ly)}" r="5.5" fill="${C.data}" stroke="${C.card}" stroke-width="2"/>`);
  boxes.push([lx - 8, ly - 8, lx + 8, ly + 8]);
  const nowAt = place([
    { x: lx - 10, y: ly - 12, anchor: "end", w: nowW, h: 15 }, { x: lx - 10, y: ly + 22, anchor: "end", w: nowW, h: 15 },
    { x: lx - 2, y: ly - 14, anchor: "end", w: nowW, h: 15 }, { x: lx - 2, y: ly + 24, anchor: "end", w: nowW, h: 15 },
    { x: lx - 14, y: ly + 5, anchor: "end", w: nowW, h: 15 },
  ]);
  if (nowAt) parts.push(`<text x="${f1(nowAt.x)}" y="${f1(nowAt.y)}" text-anchor="end" class="nowl">${esc(nowTxt)}</text>`);
  // year-earlier dot and its date and value
  const ya = a.year ? idx(a.year.period) : -1;
  if (ya >= 0) {
    const v = pts[ya].value as number, cx = x(ya), cy = y(v);
    const txt = `${periodShort(pts[ya].period, m.freq, l)}  ${pct(v, m.dp, l)}`, w = txt.length * 7 + 6;
    parts.push(`<circle cx="${f1(cx)}" cy="${f1(cy)}" r="5" fill="${C.card}" stroke="${C.data}" stroke-width="2"/>`);
    boxes.push([cx - 7, cy - 7, cx + 7, cy + 7]);
    const at = place([
      { x: cx + 9, y: cy - 11, anchor: "start", w, h: 13 }, { x: cx + 9, y: cy + 20, anchor: "start", w, h: 13 },
      { x: cx - 9, y: cy - 11, anchor: "end", w, h: 13 }, { x: cx - 9, y: cy + 20, anchor: "end", w, h: 13 },
      { x: cx + 4, y: cy - 22, anchor: "start", w, h: 13 }, { x: cx - 4, y: cy + 32, anchor: "end", w, h: 13 },
      { x: cx + 4, y: cy + 32, anchor: "start", w, h: 13 }, { x: cx - 4, y: cy - 22, anchor: "end", w, h: 13 },
    ]);
    if (at) parts.push(`<text x="${f1(at.x)}" y="${f1(at.y)}" text-anchor="${at.anchor}" class="dl"><tspan class="dld">${esc(periodShort(pts[ya].period, m.freq, l))}</tspan>  <tspan class="dlv">${esc(pct(v, m.dp, l))}</tspan></text>`);
  }
  // inflation reference label: beside its last point, else where it runs furthest from the measure
  if (refXY.length > 1) {
    const lr = ref[ref.length - 1];
    const txt = `${t.inflationAvg} ${pct(lr.value, 1, l)}`, w = txt.length * 7 + 6;
    const [rx, ry] = refXY[refXY.length - 1];
    const cands = [{ x: rx - 4, y: ry - 9, anchor: "end" as const, w, h: 13 }, { x: rx - 4, y: ry + 18, anchor: "end" as const, w, h: 13 }];
    const order = refXY.map(([px, py], i) => ({ px, py, gap: Math.abs(py - (heroXY.find((h) => Math.abs(h[0] - px) < 0.5)?.[1] ?? py)), i }))
      .filter((r) => r.px > padL + w / 2 && r.px < W - padR - w / 2).sort((p, q) => q.gap - p.gap).slice(0, 8);
    for (const r of order) cands.push({ x: r.px + w / 2, y: r.py - 9, anchor: "end", w, h: 13 }, { x: r.px + w / 2, y: r.py + 18, anchor: "end", w, h: 13 });
    const at = place(cands);
    if (at) parts.push(`<text x="${f1(at.x)}" y="${f1(at.y)}" text-anchor="end" class="refl">${esc(txt)}</text>`);
    else legend = txt;
  }
  return { legend, svg: `<svg viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" role="img" aria-label="${esc(`${lbl(m, l)}, ${periodShort(pts[0].period, m.freq, l)} – ${periodShort(pts[n - 1].period, m.freq, l)}`)}">${parts.join("")}</svg>` };
}

type Box = [number, number, number, number];
const overlaps = (a: Box, b: Box) => a[0] < b[2] && b[0] < a[2] && a[1] < b[3] && b[1] < a[3];
/** Whether a polyline passes through a box (segments sampled finely enough for a 13px label). */
function hitsLine(ln: readonly (readonly [number, number])[], b: Box): boolean {
  const pad = 3;
  for (let i = 0; i < ln.length; i++) {
    const [x1, y1] = ln[i], [x0, y0] = i ? ln[i - 1] : ln[i];
    const steps = Math.max(1, Math.ceil(Math.hypot(x1 - x0, y1 - y0) / 3));
    for (let k = 0; k <= steps; k++) {
      const px = x0 + ((x1 - x0) * k) / steps, py = y0 + ((y1 - y0) * k) / steps;
      if (px > b[0] - pad && px < b[2] + pad && py > b[1] - pad && py < b[3] + pad) return true;
    }
  }
  return false;
}

function spark(pts: Pt[], W: number, H: number): string {
  const v = pts.filter((p) => p.value != null) as { period: string; value: number }[];
  if (v.length < 2) return "";
  const lo = Math.min(...v.map((p) => p.value)), hi = Math.max(...v.map((p) => p.value));
  const x = (i: number) => 2 + (i / (v.length - 1)) * (W - 6);
  const y = (val: number) => 3 + (1 - (val - lo) / (hi - lo || 1)) * (H - 6);
  const d = v.map((p, i) => `${i ? "L" : "M"}${f1(x(i))},${f1(y(p.value))}`).join("");
  return `<svg class="spark" viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" aria-hidden="true"><path d="${d}" fill="none" stroke="${C.ink}" stroke-width="1.5" stroke-linejoin="round"/><circle cx="${f1(x(v.length - 1))}" cy="${f1(y(v[v.length - 1].value))}" r="2.75" fill="${C.data}"/></svg>`;
}
const sparkOf = (a: Analysis) => a.sec.slice(windowStart(a.sec.length, a.m.freq, "2y"));

/** "Who moved?" — sector first, then the groups by change, prior hollow and current solid on one scale. */
function whoMoved(a: Analysis, l: Locale): string {
  const t = T[l], m = a.m;
  const rows = a.groups.filter((g) => g.eligible);
  const sector = rows.find((g) => g.group === "sector");
  const head = `<div class="mv-head"><div class="mv-title">${t.whoMoved}</div><div class="mv-sub">${esc(t.byGroup)}</div></div>`;
  if (!sector) return `<div class="mv">${head}<p class="mv-empty">${esc(t.noPrior)}</p></div>`;
  const others = rows.filter((g) => g.group !== "sector").sort((p, q) => (q.change as number) - (p.change as number) || GROUPS.indexOf(p.group) - GROUPS.indexOf(q.group));
  const all = rows.flatMap((g) => [g.now as number, g.prior as number]);
  let lo = Math.min(...all), hi = Math.max(...all);
  const padV = (hi - lo) * 0.06 || 0.5;
  lo -= padV; hi += padV;
  const xs = (v: number) => ((v - lo) / (hi - lo)) * 100;
  // The plot is narrow (~140px): at most three ticks, so their labels never touch.
  let ticks = niceTicks(lo, hi, 4).filter((v) => v >= lo && v <= hi);
  while (ticks.length > 3) ticks = ticks.filter((_, i) => i % 2 === 0);
  const secX = xs(sector.now as number);
  const row = (g: GroupMove, isSector: boolean) => {
    const a1 = xs(g.prior as number), a2 = xs(g.now as number);
    return `<div class="mv-row${isSector ? " is-sector" : ""}">
      <span class="mv-name">${esc(GROUP_LABEL[g.group][l])}</span>
      <span class="mv-plot">${isSector ? "" : `<span class="mv-ref" style="left:${f1(secX)}%"></span>`}<span class="mv-link" style="left:${f1(Math.min(a1, a2))}%;width:${f1(Math.abs(a2 - a1))}%"></span><span class="mv-dot prior" style="left:${f1(a1)}%"></span><span class="mv-dot now" style="left:${f1(a2)}%"></span></span>
      <span class="mv-num">${esc(pct(g.now, m.dp, l))}</span><span class="mv-chg">${esc(pp(g.change, m.chgDp, l))}</span>
    </div>`;
  };
  return `<div class="mv">${head}
    <div class="mv-scale"><span></span><span class="mv-ticks">${ticks.map((v) => `<span style="left:${f1(xs(v))}%">${esc(pct(v, tickDp(ticks), l))}</span>`).join("")}</span><span class="mv-h">${t.current}</span><span class="mv-h">${t.change}</span></div>
    ${row(sector, true)}${others.map((g) => row(g, false)).join("")}
    <div class="mv-legend"><span><i class="lg now"></i>${esc(a.last ? periodShort(a.last.period, m.freq, l) : "")}</span><span><i class="lg prior"></i>${esc(sector.priorPeriod ? periodShort(sector.priorPeriod, m.freq, l) : "")}</span><span><i class="lg ref"></i>${esc(t.sectorRef)}</span></div>
  </div>`;
}

// ───────────────────────────────────────────── slides ──

function foot(l: Locale, origin: string, page: number, total: number, note = ""): string {
  return `<footer class="foot"><p class="foot-note">${esc(note)}</p><span class="foot-brand"><img src="${esc(origin)}/logo.png" alt="" width="18" height="18">carthago.app<span class="foot-n">${page} / ${total}</span></span></footer>`;
}

function running(model: DeckModel, l: Locale, section?: string): string {
  return `<div class="run"><span>${esc(section ?? T[l].kind)}</span><span>${esc(T[l].title)} · ${esc(monthLong(model.month, l))}</span></div>`;
}

function coverSlide(model: DeckModel, l: Locale, o: DeckOptions): string {
  const t = T[l];
  const cpi = model.measures.some((m) => m.cpiRef);
  const dates = [
    `<span><b>${t.monthly}</b> ${esc(monthLong(model.month, l))}</span>`,
    model.week ? `<span><b>${t.weekly}</b> ${esc(periodLong(model.week, "W", l))}</span>` : "",
  ].filter(Boolean).join("");
  return `<section class="slide cover">
    <div class="brand"><img src="${esc(o.origin)}/logo-dark.png" alt="" width="40" height="40"><span>Carthago</span></div>
    <div class="cover-main">
      <p class="cover-kind">${esc(t.kind)}${model.latest ? "" : ` · ${esc(t.historical)}`}</p>
      <h1 class="cover-title">${esc(o.title || t.title)}</h1>
      <p class="cover-month">${esc(monthLong(model.month, l))}</p>
    </div>
    <div class="cover-foot">
      <div class="cover-dates">${dates}</div>
      <p>${esc(t.sources(cpi))}</p>
      <p>carthago.app${o.generatedAt ? ` · ${esc(t.generated(dayLong(o.generatedAt, l)))}` : ""}</p>
    </div>
  </section>`;
}

function keySlide(model: DeckModel, l: Locale, o: DeckOptions, page: number, total: number): string {
  const t = T[l];
  const cells = model.summary.map((a) => {
    const hl = headline(a, l).text;
    return `<div class="key">
      <p class="key-label">${esc(lbl(a.m, l))}</p>
      <p class="key-hl">${esc(hl)}</p>
      <div class="key-fig"><span class="fig">${esc(a.last ? pct(a.last.value, a.m.dp, l) : "—")}</span>${spark(sparkOf(a), 96, 30)}</div>
      <p class="key-chg"><b>${esc(changeText(a, l))}</b><span>${esc(dateText(a, l))}</span></p>
    </div>`;
  }).join("");
  return `<section class="slide">
    ${running(model, l)}
    <h2 class="title">${esc(t.keyTitle)}</h2>
    <p class="sub">${esc(t.keySub(monthLong(model.month, l)))}</p>
    <div class="keys">${cells}</div>
    ${foot(l, o.origin, page, total, [...new Set(model.summary.map((a) => baseNote(a.m, l)).filter(Boolean))].join(" "))}
  </section>`;
}

function scoreSlide(model: DeckModel, l: Locale, o: DeckOptions, page: number, total: number): string {
  const t = T[l];
  const head = `<tr><th></th>${GROUPS.map((g) => `<th${g === "sector" ? ' class="is-sector"' : ""}>${esc(GROUP_LABEL[g][l])}</th>`).join("")}</tr>`;
  const body = model.score.map((a) => {
    const cells = GROUPS.map((g) => {
      const gm = a.groups.find((x) => x.group === g);
      const cls = g === "sector" ? ' class="is-sector"' : "";
      if (!gm || !gm.eligible) return `<td${cls}><span class="v">—</span></td>`;
      return `<td${cls}><span class="v">${esc(pct(gm.now, a.m.dp, l))}</span><span class="c">${esc(pp(gm.change, a.m.chgDp, l))}</span></td>`;
    }).join("");
    return `<tr><th scope="row"><span class="rl">${esc(rowName(a.m, l))}</span><span class="rd">${esc(dateText(a, l))}</span></th>${cells}</tr>`;
  }).join("");
  return `<section class="slide">
    ${running(model, l)}
    <h2 class="title">${esc(t.scoreTitle)}</h2>
    <p class="sub">${esc(t.scoreSub)}</p>
    <table class="score"><thead>${head}</thead><tbody>${body}</tbody></table>
    ${foot(l, o.origin, page, total, `${t.scoreDash} ${t.coverageNote}`)}
  </section>`;
}

function chapterSlide(model: DeckModel, ch: DeckChapter, n: number, l: Locale, o: DeckOptions, page: number, total: number): string {
  const t = T[l], a = ch.lead, m = a.m;
  const title = ch.spec.title[l];
  const hl = headline(a, l).text;
  const gs = groupSentence(a, l);
  const chart = leadChart(a, l, 620, ch.others.length ? 300 : 370);
  const note = [measureNote(m, l), `${t.sourceLbl}: ${m.table[l]}.`].filter(Boolean).join(" ");
  const band = ch.others.length ? `<div class="band" style="--n:${ch.others.length}">
      ${ch.others.map((b) => `<div class="ms">
        <div class="ms-t"><span class="ms-l">${esc(rowName(b.m, l))}</span><span class="ms-d">${esc(dateText(b, l))}</span></div>
        <div class="ms-v"><span class="ms-fig">${esc(b.last ? pct(b.last.value, b.m.dp, l) : "—")}</span><span class="ms-c">${esc(changeText(b, l))}</span></div>
        ${spark(sparkOf(b), ch.others.length === 1 ? 420 : 110, 30)}
      </div>`).join("")}
    </div>` : "";
  return `<section class="slide chapter">
    ${running(model, l, `${pad2(n)} · ${title}`)}
    <h2 class="hl">${esc(hl)}</h2>
    <p class="figline"><span class="fig">${esc(a.last ? pct(a.last.value, m.dp, l) : "—")}</span><span class="chg"><b>${esc(changeText(a, l))}</b> · ${esc(dateText(a, l))}</span>${gs ? `<span class="gs">${esc(gs)}</span>` : ""}</p>
    <div class="body">
      <figure class="lead"><figcaption>${esc(m.metric[l])} · ${esc(GROUP_LABEL.sector[l])}, ${esc(t.last3y)}</figcaption>${chart.svg}${chart.legend ? `<p class="lg-line"><i class="lg ref"></i>${esc(chart.legend)}</p>` : ""}</figure>
      ${whoMoved(a, l)}
    </div>
    ${band}
    ${foot(l, o.origin, page, total, note)}
  </section>`;
}

function sourcesSlide(model: DeckModel, l: Locale, o: DeckOptions, page: number, total: number): string {
  const t = T[l];
  const byId = new Map<string, Analysis>();
  for (const a of [...model.summary, ...model.score, ...model.chapters.flatMap((c) => [c.lead, ...c.others])]) byId.set(a.m.id, a);
  const rows = model.measures.map((m) => {
    const a = byId.get(m.id);
    return `<tr><td>${esc(m.metric[l])}</td><td>${esc(m.table[l])}</td><td class="num">${esc(a?.last ? periodShort(a.last.period, m.freq, l) : "—")}</td></tr>`;
  }).join("");
  return `<section class="slide">
    ${running(model, l)}
    <h2 class="title">${esc(t.srcTitle)}</h2>
    <table class="src"><thead><tr>${t.srcCols.map((c) => `<th>${esc(c)}</th>`).join("")}</tr></thead><tbody>${rows}</tbody></table>
    <div class="about"><p><b>${esc(t.about)}.</b> ${esc(t.aboutText)}</p><p>${esc(t.terms)}</p></div>
    ${foot(l, o.origin, page, total)}
  </section>`;
}

// ───────────────────────────────────────────── document ──

function css(origin: string): string {
  const o = esc(origin);
  return `
@font-face { font-family: "Familjen Grotesk"; font-style: normal; font-weight: 400 700; font-display: block;
  src: url(${o}/fonts/familjen-grotesk-latin-ext-wght-normal.woff2) format("woff2");
  unicode-range: U+0100-02BA, U+02BD-02C5, U+02C7-02CC, U+02CE-02D7, U+02DD-02FF, U+0304, U+0308, U+0329, U+1D00-1DBF, U+1E00-1E9F, U+1EF2-1EFF, U+2020, U+20A0-20AB, U+20AD-20C0, U+2113, U+2C60-2C7F, U+A720-A7FF; }
@font-face { font-family: "Familjen Grotesk"; font-style: normal; font-weight: 400 700; font-display: block;
  src: url(${o}/fonts/familjen-grotesk-latin-wght-normal.woff2) format("woff2");
  unicode-range: U+0000-00FF, U+0131, U+0152-0153, U+02BB-02BC, U+02C6, U+02DA, U+02DC, U+0304, U+0308, U+0329, U+2000-206F, U+20AC, U+2122, U+2191, U+2193, U+2212, U+2215, U+FEFF, U+FFFD; }
@page { size: 1280px 720px; margin: 0; }
* { box-sizing: border-box; margin: 0; padding: 0; }
html { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
body { font-family: "Familjen Grotesk", system-ui, sans-serif; color: ${C.ink}; background: ${C.ground}; font-size: 15px; line-height: 1.4; }
b { font-weight: 600; }
.slide { position: relative; width: 1280px; height: 720px; overflow: hidden; background: ${C.card};
  display: flex; flex-direction: column; padding: 36px 64px 0; break-after: page; page-break-after: always; }
.slide:last-child { break-after: auto; page-break-after: auto; }

.run { display: flex; justify-content: space-between; font-size: 13px; color: ${C.faint}; padding-bottom: 10px; border-bottom: 1px solid ${C.border}; margin-bottom: 26px; }
.run span:first-child { color: ${C.ink}; font-weight: 600; }
.title { font-size: 40px; font-weight: 700; letter-spacing: -0.028em; line-height: 1.05; }
.sub { font-size: 16px; color: ${C.ink2}; margin-top: 8px; }
.fig { color: ${C.data}; font-weight: 700; letter-spacing: -0.02em; font-variant-numeric: tabular-nums; }
.foot { margin-top: auto; display: flex; justify-content: space-between; align-items: flex-end; gap: 32px; padding: 12px 0 22px; border-top: 1px solid ${C.hair}; }
.foot-note { font-size: 13px; color: ${C.faint}; max-width: 900px; line-height: 1.35; }
.foot-brand { display: inline-flex; align-items: center; gap: 7px; font-size: 13px; color: ${C.ink2}; font-weight: 600; white-space: nowrap; }
.foot-n { margin-left: 10px; color: ${C.faint}; font-weight: 400; font-variant-numeric: tabular-nums; }

/* cover: the one ultramarine opening */
.cover { background: ${C.block}; color: #fff; padding: 52px 72px 44px; }
.brand { display: flex; align-items: center; gap: 12px; font-size: 24px; font-weight: 700; letter-spacing: -0.01em; }
.cover-main { margin: auto 0; }
.cover-kind { font-size: 20px; font-weight: 600; color: ${C.blockMuted}; margin-bottom: 18px; }
.cover-title { font-size: 84px; font-weight: 700; letter-spacing: -0.035em; line-height: 1; max-width: 1000px; }
.cover-month { font-size: 84px; font-weight: 700; letter-spacing: -0.035em; line-height: 1.05; color: ${C.blockMuted}; }
.cover-foot { border-top: 1px solid rgba(255,255,255,.35); padding-top: 18px; font-size: 15px; color: ${C.blockMuted}; display: grid; gap: 6px; }
.cover-dates { display: flex; gap: 36px; font-size: 18px; color: #fff; margin-bottom: 4px; }
.cover-dates b { font-weight: 600; color: ${C.blockMuted}; margin-right: 8px; }

/* key findings */
.keys { margin-top: 24px; display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); grid-template-rows: 1fr 1fr; column-gap: 36px; flex: 1; min-height: 0; padding-bottom: 18px; }
.key { border-top: 2px solid ${C.ink}; padding: 12px 0 14px; display: flex; flex-direction: column; min-width: 0; }
.key-label { font-size: 14px; font-weight: 600; color: ${C.ink2}; }
.key-hl { font-size: 20px; font-weight: 700; letter-spacing: -0.015em; line-height: 1.2; margin-top: 6px; }
.key-fig { margin-top: auto; display: flex; align-items: flex-end; justify-content: space-between; gap: 12px; padding-top: 10px; }
.key-fig .fig { font-size: 40px; line-height: 1; }
.key-chg { display: flex; justify-content: space-between; gap: 12px; font-size: 14px; color: ${C.ink2}; margin-top: 8px; }
.key-chg b { color: ${C.ink}; white-space: nowrap; }
.key-chg span { text-align: right; }

/* scorecard */
.score { margin-top: 16px; width: 100%; border-collapse: collapse; font-variant-numeric: tabular-nums; table-layout: fixed; }
.score th, .score td { text-align: right; padding: 6px 10px; border-bottom: 1px solid ${C.hair}; vertical-align: top; }
.score thead th { font-size: 14px; font-weight: 600; color: ${C.ink2}; border-bottom: 2px solid ${C.ink}; padding-top: 0; vertical-align: bottom; }
.score thead th:first-child { width: 250px; }
.score tbody th { text-align: left; font-weight: 400; }
.score .rl { display: block; font-size: 15px; font-weight: 600; line-height: 1.25; }
.score .rd { display: block; font-size: 13px; color: ${C.faint}; line-height: 1.2; }
.score .v { display: block; font-size: 17px; font-weight: 600; line-height: 1.25; }
.score .c { display: block; font-size: 13px; color: ${C.ink2}; line-height: 1.2; }
.score .is-sector { background: ${C.ground}; }
.score td.is-sector .v { color: ${C.data}; }

/* chapter */
.kicker { font-size: 14px; font-weight: 600; color: ${C.ink2}; margin-top: -6px; }
.hl { font-size: 38px; font-weight: 700; letter-spacing: -0.028em; line-height: 1.08; margin-top: 6px; max-width: 1150px; text-wrap: balance; }
.figline { display: flex; align-items: baseline; gap: 18px; margin-top: 12px; flex-wrap: wrap; }
.figline .fig { font-size: 38px; line-height: 1; }
.figline .chg { font-size: 16px; color: ${C.ink2}; }
.figline .chg b { color: ${C.ink}; }
.figline .gs { font-size: 16px; color: ${C.ink2}; }
.body { display: grid; grid-template-columns: 620px minmax(0, 1fr); column-gap: 44px; margin-top: 18px; flex: 1; min-height: 0; }
.lead figcaption { font-size: 14px; font-weight: 600; color: ${C.ink2}; padding-bottom: 6px; border-bottom: 2px solid ${C.ink}; margin-bottom: 4px; }
.lead svg { display: block; }
.lg-line { display: flex; align-items: center; gap: 8px; font-size: 13px; color: ${C.ink2}; margin-top: -2px; }
.tick { font-size: 13px; fill: ${C.faint}; font-variant-numeric: tabular-nums; }
.mark { font-size: 13px; fill: ${C.ink2}; font-weight: 600; }
.refl { font-size: 13px; fill: ${C.ink2}; }
.dl { font-size: 13px; font-variant-numeric: tabular-nums; }
.dld { fill: ${C.faint}; } .dlv { fill: ${C.ink}; font-weight: 600; }
.nowl { font-size: 15px; font-weight: 700; fill: ${C.data}; font-variant-numeric: tabular-nums; }

.mv-head { padding-bottom: 6px; border-bottom: 2px solid ${C.ink}; }
.mv-title { font-size: 14px; font-weight: 600; }
.mv-sub { display: none; }
.mv-scale, .mv-row { display: grid; grid-template-columns: 192px minmax(0, 1fr) 58px 84px; column-gap: 10px; align-items: center; }
.mv-scale { height: 26px; font-size: 13px; color: ${C.faint}; border-bottom: 1px solid ${C.border}; }
.mv-ticks { position: relative; height: 100%; }
.mv-ticks span { position: absolute; top: 5px; transform: translateX(-50%); white-space: nowrap; font-variant-numeric: tabular-nums; }
.mv-h { text-align: right; }
.mv-row { height: 38px; border-bottom: 1px solid ${C.hair}; font-variant-numeric: tabular-nums; }
.mv-row.is-sector .mv-name, .mv-row.is-sector .mv-num { font-weight: 700; }
.mv-name { font-size: 15px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.mv-plot { position: relative; height: 100%; }
.mv-ref { position: absolute; top: 6px; bottom: 6px; border-left: 1.5px dashed ${C.faint}; }
.mv-link { position: absolute; top: calc(50% - 1px); height: 2px; background: rgba(34,54,212,.5); }
.mv-dot { position: absolute; top: calc(50% - 6px); width: 12px; height: 12px; margin-left: -6px; border-radius: 50%; }
.mv-dot.prior { background: ${C.card}; border: 2px solid ${C.data}; }
.mv-dot.now { background: ${C.data}; }
.mv-num, .mv-chg { text-align: right; font-size: 15px; white-space: nowrap; }
.mv-chg { font-weight: 600; }
.mv-legend { display: flex; gap: 16px; margin-top: 8px; font-size: 13px; color: ${C.ink2}; }
.mv-legend span { display: inline-flex; align-items: center; gap: 6px; }
.lg { display: inline-block; width: 10px; height: 10px; border-radius: 50%; }
.lg.now { background: ${C.data}; } .lg.prior { border: 2px solid ${C.data}; }
.lg.ref { width: 0; height: 12px; border-radius: 0; border-left: 1.5px dashed ${C.faint}; }
.mv-empty { font-size: 15px; color: ${C.ink2}; padding-top: 12px; }

.band { display: grid; grid-template-columns: repeat(var(--n), minmax(0, 1fr)); border-top: 2px solid ${C.ink}; margin-top: 14px; }
.ms { display: grid; grid-template-columns: minmax(0, 1fr) auto; grid-template-rows: auto auto; column-gap: 16px; padding: 10px 18px 12px; align-items: end; }
.ms:first-child { padding-left: 0; }
.ms + .ms { border-left: 1px solid ${C.border}; }
.ms-t { grid-column: 1 / -1; display: flex; justify-content: space-between; gap: 10px; font-size: 14px; }
.ms-l { font-weight: 600; color: ${C.ink2}; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.ms-d { color: ${C.faint}; font-size: 13px; white-space: nowrap; }
.ms-v { display: flex; align-items: baseline; gap: 10px; margin-top: 2px; white-space: nowrap; }
.ms-fig { font-size: 26px; font-weight: 700; letter-spacing: -0.015em; font-variant-numeric: tabular-nums; }
.ms-c { font-size: 14px; color: ${C.ink2}; }
.ms .spark { display: block; }

/* sources */
.src { margin-top: 20px; width: 100%; border-collapse: collapse; font-size: 13px; }
.src th { text-align: left; font-size: 13px; font-weight: 600; color: ${C.ink2}; border-bottom: 2px solid ${C.ink}; padding: 0 12px 5px 0; }
.src td { padding: 4px 12px 4px 0; border-bottom: 1px solid ${C.hair}; vertical-align: top; line-height: 1.3; }
.src td:first-child { width: 42%; color: ${C.ink}; }
.src td:nth-child(2) { color: ${C.ink2}; }
.src .num, .src th:last-child { text-align: right; white-space: nowrap; padding-right: 0; font-variant-numeric: tabular-nums; }
.about { margin-top: 14px; display: grid; grid-template-columns: 2fr 1fr; gap: 36px; font-size: 13px; color: ${C.ink2}; line-height: 1.45; }
.about b { color: ${C.ink}; }

/* on-screen preview chrome, hidden when printing */
.toolbar { position: fixed; top: 0; left: 0; right: 0; z-index: 10; display: flex; align-items: center; gap: 16px; justify-content: center;
  padding: 10px 16px; background: ${C.card}; border-bottom: 1px solid ${C.border}; font-size: 14px; }
.toolbar a { color: ${C.data}; } .toolbar a[aria-current="true"] { color: ${C.ink}; font-weight: 600; text-decoration: none; }
.toolbar button { font: inherit; font-weight: 600; cursor: pointer; color: #fff; background: ${C.data}; border: 0; border-radius: 6px; padding: 6px 14px; }
@media screen { body { display: flex; flex-direction: column; align-items: center; gap: 20px; padding: 64px 16px 32px; } .slide { box-shadow: 0 1px 2px rgba(16,19,26,.06), 0 8px 28px rgba(16,19,26,.10); } }
@media print { .toolbar { display: none !important; } body { background: #fff; } }
`;
}

export function buildDeckHtml(model: DeckModel | null, opts: DeckOptions, locale: Locale = model?.locale ?? "tr"): string {
  const l = locale, t = T[l];
  let slides: string[];
  if (!model) slides = [`<section class="slide"><h2 class="title">${esc(t.empty)}</h2></section>`];
  else {
    const total = 4 + model.chapters.length;
    slides = [
      coverSlide(model, l, opts),
      keySlide(model, l, opts, 2, total),
      scoreSlide(model, l, opts, 3, total),
      ...model.chapters.map((ch, i) => chapterSlide(model, ch, i + 1, l, opts, 4 + i, total)),
      sourcesSlide(model, l, opts, total, total),
    ];
  }
  const q = opts.query ? `&${opts.query}` : "";
  const toolbar = `<div class="toolbar"><span>${esc(t.toolbar)}</span>
    <span><a href="?lang=tr${esc(q)}" aria-current="${l === "tr"}">Türkçe</a> · <a href="?lang=en${esc(q)}" aria-current="${l === "en"}">English</a></span>
    <button type="button" id="print">${esc(t.save)}</button></div>`;
  const script = `<script>document.getElementById("print").addEventListener("click",function(){window.print();});${opts.autoPrint
    ? `window.addEventListener("load",function(){document.fonts.ready.then(function(){setTimeout(function(){window.print();},300);});});` : ""}</script>`;
  const docTitle = model ? `${opts.title || t.title} · ${monthLong(model.month, l)} · Carthago` : "Carthago";
  return `<!doctype html>\n<html lang="${t.lang}">\n<head>\n<meta charset="utf-8">\n<meta name="viewport" content="width=device-width, initial-scale=1">\n`
    + `<title>${esc(docTitle)}</title>\n<link rel="icon" href="${esc(opts.origin)}/logo.png">\n<style>${css(opts.origin)}</style>\n</head>\n`
    + `<body>\n${toolbar}\n${slides.join("\n")}\n${script}\n</body>\n</html>\n`;
}

export type { L2 };
