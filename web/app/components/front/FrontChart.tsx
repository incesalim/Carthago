"use client";

import { useEffect, useRef, useState, type KeyboardEvent, type PointerEvent } from "react";
import { useRouter } from "next/navigation";
import { pct, pp, periodShort, quarterShort, type Locale, type Pt } from "@/app/lib/findings";
import { changeKind, fmtChange, fmtTick, fmtValue, type MUnit } from "@/app/lib/macro";
import s from "./front.module.css";

/**
 * The front frame's figure: one SVG line chart with the readout ABOVE the plot
 * (no floating tooltip, PR 150), direct labels instead of a legend, the solid
 * current dot and hollow year-earlier dot, and an optional pinned month.
 *
 * Pinning is navigation: a click, tap or Enter puts `?pin=` in the URL and the
 * server renders every compatible chart and table at that month. Clicking the
 * latest point or the pinned point again removes the pin. The readout rests on
 * the pinned month when there is one, otherwise on the chart's title.
 */

type F = "M" | "W" | "Q";
export interface ChartSeries { id: string; pts: Pt[]; kind: "hero" | "ink"; label?: string }

export interface FrontChartProps {
  series: ChartSeries[];
  freq: F;
  dp: number;
  locale: Locale;
  title: string;
  freqLabel: string;
  source: string;
  height: number;
  compactHeight: number;
  yearAgo?: string | null;
  streakBase?: string | null;
  streakLabel?: string;
  reference?: { pts: Pt[]; label: string } | null;
  /** A shaded range behind the lines (e.g. the peers' middle half), per period of the hero series. */
  band?: { period: string; lo: number | null; hi: number | null }[] | null;
  /** "dot": date and value beside the last point (one series); "side": series names at the right edge. */
  endLabels?: "dot" | "side";
  /** Period on this chart's axis to mark as pinned. */
  pin?: string | null;
  /** Make the chart pinnable: the URL path and the query without `pin`. */
  pinBase?: { path: string; query: string; quarterEnd?: boolean } | null;
  pinnedLabel?: string;
  pinHint?: string;
  /** Keep the hint's line when the chart is not pinnable, so a pinnable and an unpinnable chart in the same slot are one height. */
  holdHint?: boolean;
  /** Other source lines this chart's slot can show: held as invisible copies so the line wraps to the same height for every measure. */
  holdSources?: string[];
  zeroBase?: boolean;
  extraByIndex?: string[];
  /** Units other than percent (the economy frame): values, ticks and changes print in this unit. */
  unit?: MUnit;
}

const fmtP = (p: string, f: F, l: Locale) => (f === "Q" ? quarterShort(p, l) : periodShort(p, f === "W" ? "W" : "M", l));
const qEnd = (q: string) => `${q.slice(0, 4)}-${String(Number(q.slice(5)) * 3).padStart(2, "0")}`;

function niceTicks(lo: number, hi: number, n: number) {
  const span = hi - lo || 1, raw = span / n, mag = Math.pow(10, Math.floor(Math.log10(raw)));
  const step = [1, 2, 2.5, 5, 10].map((x) => x * mag).find((x) => span / x <= n + 0.5) ?? mag * 10;
  const out: number[] = [];
  for (let t = Math.floor(lo / step) * step; t <= hi + step * 1e-3; t += step) out.push(Number(t.toFixed(6)));
  return out;
}
const tickDp = (ticks: number[]) => { const st = ticks.length > 1 ? Math.abs(ticks[1] - ticks[0]) : 1; return st >= 1 ? 0 : st >= 0.1 ? 1 : 2; };

export function FrontChart(p: FrontChartProps) {
  const box = useRef<HTMLDivElement | null>(null);
  const [W, setW] = useState(720);
  const router = useRouter();
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const ro = new ResizeObserver(() => setW(Math.max(280, Math.round(el.clientWidth))));
    ro.observe(el);
    setW(Math.max(280, Math.round(el.clientWidth)));
    return () => ro.disconnect();
  }, []);

  const l = p.locale;
  const U = p.unit;
  const fv = (v: number | null | undefined, dp: number) => (U ? fmtValue(v, U, dp, l) : pct(v, dp, l));
  const ft = (v: number, dp: number) => (U ? fmtTick(v, U, dp, l) : pct(v, dp, l));
  /** Beside a dot: the unit's sign without the scale word, which the title carries. */
  const fl = (v: number | null | undefined, dp: number) => (U && v != null ? fmtTick(v, U, dp, l) : fv(v, dp));
  const fd = (now: number, then: number) => (!U ? pp(now - then, p.dp, l)
    : fmtChange(changeKind(U) === "rel" ? (then ? (now / then - 1) * 100 : null) : now - then, U, changeKind(U) === "rel" ? 1 : p.dp, l));
  const pts0 = p.series[0]?.pts ?? [];
  const n = pts0.length;
  const pinIdx = p.pin ? pts0.findIndex((r) => r.period === p.pin) : -1;
  const idle = pinIdx >= 0 ? pinIdx : n - 1;
  const [focus, setFocus] = useState<number | null>(null);
  const fi = focus ?? idle;

  if (!n) return <div ref={box} className={s.chartBox} />;
  const compact = W < 560;
  const H = compact ? p.compactHeight : p.height;
  const side = p.endLabels === "side";
  const padL = compact ? 36 : 46, padR = side ? (compact ? 92 : 112) : 14, padT = p.streakBase ? 28 : 18, padB = 26;
  const refPts = p.reference?.pts.filter((r) => r.value != null && r.period >= pts0[0].period && r.period <= pts0[n - 1].period) ?? [];
  const bandPts = (p.band ?? []).filter((b) => b.lo != null && b.hi != null && pts0.some((r) => r.period === b.period));
  const vals = [...p.series.flatMap((q) => q.pts.map((r) => r.value)), ...refPts.map((r) => r.value), ...bandPts.flatMap((b) => [b.lo, b.hi])].filter((v): v is number => v != null);
  let lo = Math.min(...vals), hi = Math.max(...vals);
  const pad = (hi - lo) * 0.12 || 1;
  lo -= pad; hi += pad;
  if (p.zeroBase || (lo < 0 && Math.min(...vals) >= 0)) lo = 0;
  const ticks = niceTicks(lo, hi, compact ? 3 : 4);
  lo = Math.min(lo, ticks[0]); hi = Math.max(hi, ticks[ticks.length - 1]);
  const x = (i: number) => padL + (i / Math.max(1, n - 1)) * (W - padL - padR);
  const y = (v: number) => padT + (1 - (v - lo) / (hi - lo)) * (H - padT - padB);
  const idxOf = (period: string | null | undefined) => (period ? pts0.findIndex((r) => r.period === period) : -1);
  const path = (arr: Pt[]) => arr.map((r, i) => (r.value == null ? null : `${i && arr[i - 1].value != null ? "L" : "M"}${x(i).toFixed(1)},${y(r.value).toFixed(1)}`)).filter(Boolean).join("");
  const refPath = refPts.map((r, i) => { const j = idxOf(r.period); return j < 0 ? null : `${i ? "L" : "M"}${x(j).toFixed(1)},${y(r.value as number).toFixed(1)}`; }).filter(Boolean).join("");

  const sbIdx = idxOf(p.streakBase);
  const yaIdx = idxOf(p.yearAgo);
  const last = pts0[n - 1];
  const hero = p.series[0];
  // While the pointer is on the plot, a label that its focus line would cross
  // steps aside (the readout above the plot carries the value meanwhile).
  const fx = focus != null && focus !== pinIdx && focus !== n - 1 ? x(focus) : null;
  const clearOf = (x0: number, x1: number) => fx == null || fx < x0 - 6 || fx > x1 + 6;
  const tw = (t: string) => t.length * 7;
  // The streak label runs along the top edge; other labels keep out of its box.
  const sbIdx0 = idxOf(p.streakBase);
  const sbW = tw(p.streakLabel ?? "");
  const sbAtEnd = sbIdx0 >= 0 && x(sbIdx0) + 6 + sbW > W - padR;
  const sbBox: [number, number, number, number] | null = sbIdx0 >= 0 && p.streakLabel
    ? [sbAtEnd ? x(n - 1) - sbW : x(sbIdx0) + 6, padT - 26, sbAtEnd ? x(n - 1) : x(sbIdx0) + 6 + sbW, padT - 8] : null;
  type Box = [number, number, number, number];
  /** How much of a label's box the measure's own line runs through. */
  const onLine = ([x0, y0, x1, y1]: Box) => {
    let hits = 0;
    for (let i = 1; i < n; i++) {
      const a = hero.pts[i - 1].value, b = hero.pts[i].value;
      if (a == null || b == null || x(i) < x0 || x(i - 1) > x1) continue;
      for (let k = 0; k <= 6; k++) {
        const px = x(i - 1) + ((x(i) - x(i - 1)) * k) / 6, py = y(a + ((b - a) * k) / 6);
        if (px >= x0 && px <= x1 && py >= y0 && py <= y1) hits++;
      }
    }
    return hits;
  };
  const meets = (a: Box, b: Box) => a[0] < b[2] && a[2] > b[0] && a[1] < b[3] && a[3] > b[1];
  // The latest label ends at its dot, above or below the line, whichever is clear.
  const lastPlace = (() => {
    if (side || last.value == null) return null;
    const w = tw(`${fmtP(last.period, p.freq, l)}  ${fl(last.value, p.dp)}`), rx = x(n - 1) - 10, cy = y(last.value);
    const rising = last.value >= (hero.pts[Math.max(0, n - 3)].value ?? last.value);
    const spots = (rising ? [-8, 20, -24, 36] : [20, -8, 36, -24]).map((d) => ({ ty: cy + d, box: [rx - w, cy + d - 12, rx, cy + d + 3] as Box }))
      .filter((q) => q.ty > padT - 4 && q.ty < H - padB - 2);
    const best = spots.sort((a, b) => onLine(a.box) - onLine(b.box))[0];
    return { rx, ty: best?.ty ?? cy - 8, box: best?.box ?? ([rx - w, cy - 20, rx, cy - 5] as Box) };
  })();
  // The year-earlier label takes the corner of its dot that is clear of the line and of the latest label.
  const yearPlace = (() => {
    const v = yaIdx >= 0 ? hero.pts[yaIdx].value : null;
    if (v == null) return null;
    const cx = x(yaIdx), cy = y(v), w = tw(`${fmtP(pts0[yaIdx].period, p.freq, l)}  ${fl(v, p.dp)}`);
    const right0 = cx < W - 150, up0 = (hero.pts[Math.min(n - 1, yaIdx + 2)].value ?? v) >= v ? !right0 : right0;
    const spots = [[right0, up0], [right0, !up0], [!right0, up0], [!right0, !up0]].map(([right, up]) => {
      const ty = up ? cy - 11 : cy + 19, x0 = right ? cx + 9 : cx - 9 - w;
      const box: Box = [x0, ty - 12, x0 + w, ty + 3];
      const out = x0 < padL || x0 + w > W || ty < padT - 4 || ty > H - padB - 2;
      return { cx, cy, right, ty, box, cost: onLine(box) + (lastPlace && meets(box, lastPlace.box) ? 100 : 0) + (sbBox && meets(box, sbBox) ? 50 : 0) + (out ? 200 : 0) };
    });
    return spots.reduce((a, b) => (b.cost < a.cost ? b : a));
  })();
  const hitsStreak = (x0: number, y0: number, x1: number, y1: number) => !!sbBox && x0 < sbBox[2] && x1 > sbBox[0] && y0 < sbBox[3] && y1 > sbBox[1];

  const toIdx = (ev: PointerEvent<SVGSVGElement>) => {
    const r = ev.currentTarget.getBoundingClientRect();
    const px = ((ev.clientX - r.left) / r.width) * W;
    return Math.max(0, Math.min(n - 1, Math.round(((px - padL) / (W - padL - padR)) * (n - 1))));
  };
  const pinTo = (i: number) => {
    if (!p.pinBase) return;
    const q = new URLSearchParams(p.pinBase.query);
    const unpin = i === n - 1 || i === pinIdx;
    if (unpin) q.delete("pin"); else q.set("pin", p.pinBase.quarterEnd ? qEnd(pts0[i].period) : pts0[i].period.slice(0, 7));
    const qs = q.toString();
    setFocus(null);
    router.push(`${p.pinBase.path}${qs ? `?${qs}` : ""}`, { scroll: false });
  };
  const onKey = (ev: KeyboardEvent<SVGSVGElement>) => {
    const k = ev.key;
    if (k === "ArrowLeft") setFocus(Math.max(0, fi - 1));
    else if (k === "ArrowRight") setFocus(Math.min(n - 1, fi + 1));
    else if (k === "Home") setFocus(0);
    else if (k === "End") setFocus(n - 1);
    else if (k === "Escape") setFocus(null);
    else if ((k === "Enter" || k === " ") && p.pinBase) pinTo(fi);
    else return;
    ev.preventDefault();
  };

  // readout
  const atRest = fi === n - 1 && pinIdx !== n - 1;
  const r = pts0[fi];
  const refAt = refPts.find((q) => q.period === r.period);
  const readout = atRest
    ? <><span className={s.roTitle}>{p.title}</span><span className={s.roFreq}>{p.freqLabel}</span></>
    : <>
        {fi === pinIdx && <span className={s.roPin}>{p.pinnedLabel}</span>}
        <span className={s.roDate}>{fmtP(r.period, p.freq, l)}</span>
        {p.series.map((q) => <span key={q.id} className={s.roVal} data-s={q.id}>{p.series.length > 1 ? `${q.label} ` : ""}{fv(q.pts[fi]?.value, p.dp)}</span>)}
        {p.series.length === 1 && r.value != null && last.value != null && <span className={s.roDelta}>{fd(last.value, r.value)} → {fmtP(last.period, p.freq, l)}</span>}
        {refAt && p.reference && <span className={s.roRef}>{p.reference.label} {pct(refAt.value, 1, l)}</span>}
        {p.extraByIndex?.[fi] && <span className={s.roRef}>{p.extraByIndex[fi]}</span>}
      </>;

  // x ticks: first period of each year
  const xTicks = pts0.map((q, i) => {
    const first = p.freq === "M" ? q.period.slice(5, 7) === "01" : p.freq === "Q" ? q.period.slice(5) === "1" : i > 0 && q.period.slice(0, 4) !== pts0[i - 1].period.slice(0, 4);
    return first ? i : -1;
  }).filter((i) => i >= 0);

  // end labels for the side layout, nudged apart
  const ends = side ? p.series.map((q) => ({ q, yv: y(q.pts[n - 1]?.value ?? 0) })).sort((a, b) => a.yv - b.yv) : [];
  for (let i = 1; i < ends.length; i++) if (ends[i].yv - ends[i - 1].yv < 34) ends[i].yv = ends[i - 1].yv + 34;

  return <div ref={box} className={s.chartBox}>
    <div className={s.chartTop}><div className={s.readout} aria-live="polite">{readout}</div></div>
    <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} className={s.svg} role="img" tabIndex={0}
      aria-label={`${p.title}, ${fmtP(pts0[0].period, p.freq, l)} – ${fmtP(last.period, p.freq, l)}`}
      onPointerMove={(e) => setFocus(toIdx(e))}
      onPointerDown={(e) => setFocus(toIdx(e))}
      onPointerLeave={(e) => { if (e.pointerType === "mouse") setFocus(null); }}
      onClick={() => pinTo(fi)}
      onKeyDown={onKey}>
      {ticks.filter((t) => t >= lo - 1e-9 && t <= hi + 1e-9).map((t) => <g key={t}>
        <line x1={padL} x2={W - padR} y1={y(t)} y2={y(t)} className={s.grid} />
        <text x={padL - 8} y={y(t) + 4} className={s.tick} textAnchor="end">{ft(t, tickDp(ticks))}</text>
      </g>)}
      {xTicks.map((i) => <g key={i}>
        <line x1={x(i)} x2={x(i)} y1={H - padB} y2={H - padB + 5} className={s.axis} />
        <text x={x(i)} y={H - 6} className={s.tick} textAnchor="middle">{pts0[i].period.slice(0, 4)}</text>
      </g>)}
      <line x1={padL} x2={W - padR} y1={H - padB} y2={H - padB} className={s.axis} />
      {bandPts.length > 1 && (() => {
        const at = bandPts.map((b) => ({ i: idxOf(b.period), lo: b.lo as number, hi: b.hi as number })).filter((b) => b.i >= 0);
        const d = `M${at.map((b) => `${x(b.i).toFixed(1)},${y(b.hi).toFixed(1)}`).join("L")}L${[...at].reverse().map((b) => `${x(b.i).toFixed(1)},${y(b.lo).toFixed(1)}`).join("L")}Z`;
        return <path d={d} className={s.peerBand} />;
      })()}
      {sbIdx >= 0 && <rect x={x(sbIdx)} y={padT - 8} width={x(n - 1) - x(sbIdx)} height={H - padT - padB + 8} className={s.band} />}
      {refPath && <path d={refPath} className={s.ref} />}
      {refPts.length > 0 && p.reference && (() => {
        const lr = refPts[refPts.length - 1], j = idxOf(lr.period);
        if (j < 0) return null;
        // The reference label sits beside its line, on whichever side keeps it
        // clear of the year-ago and latest labels (boxes estimated from text length).
        const text = `${p.reference.label} ${pct(lr.value, 1, l)}`;
        const rx = x(j) - 4, ry = y(lr.value as number), w = text.length * 7.2;
        const boxes: [number, number, number, number][] = sbBox ? [sbBox] : [];
        if (yearPlace) boxes.push(yearPlace.box);
        if (lastPlace) boxes.push(lastPlace.box);
        else if (last.value != null) { const ly = y(last.value); boxes.push([x(n - 1) - 130, ly - 22, x(n - 1) + 6, ly + 22]); }
        const clear = (ty: number) => !boxes.some(([x0, y0, x1, y1]) => rx - w < x1 && rx > x0 && ty - 13 < y1 && ty + 3 > y0);
        const pref = (lr.value as number) > (last.value ?? 0) ? [ry - 8, ry + 16] : [ry + 16, ry - 8];
        const ty = pref.find(clear);
        if (ty != null) return clearOf(rx - w, rx) ? <text x={rx} y={ty} className={s.refLabel} textAnchor="end">{text}</text> : null;
        // Crowded at the end: name the line where it runs furthest from the
        // measure instead (its value is in the readout above the plot).
        let bj = -1, gap = 0;
        for (const r of refPts) {
          const k = idxOf(r.period), hv = k >= 0 ? hero.pts[k]?.value : null;
          if (k < 0 || hv == null || x(k) > W - padR - 160 || x(k) < padL + 100) continue;
          const g = Math.abs(y(r.value as number) - y(hv));
          if (g > gap) { gap = g; bj = k; }
        }
        if (bj < 0) return null;
        const rv = refPts.find((r) => idxOf(r.period) === bj)?.value as number, hv = hero.pts[bj].value as number;
        const bw = tw(p.reference.label);
        if (!clearOf(x(bj) - bw / 2, x(bj) + bw / 2)) return null;
        let ly = rv >= hv ? y(rv) - 14 : y(rv) + 22;
        if (hitsStreak(x(bj) - bw / 2, ly - 13, x(bj) + bw / 2, ly + 3)) ly = rv >= hv ? y(rv) + 22 : y(rv) - 14;
        return <text x={x(bj)} y={ly} className={s.refLabel} textAnchor="middle">{p.reference.label}</text>;
      })()}
      {p.series.map((q) => <path key={q.id} d={path(q.pts)} className={`${q.kind === "hero" ? s.hero : s.inkLine}`} />)}
      {pinIdx >= 0 && <line x1={x(pinIdx)} x2={x(pinIdx)} y1={padT - 6} y2={H - padB} className={s.pinLine} />}
      {pinIdx >= 0 && p.series.map((q) => q.pts[pinIdx]?.value != null && <rect key={q.id} x={x(pinIdx) - 4} y={y(q.pts[pinIdx].value as number) - 4} width={8} height={8} className={s.pinDot} />)}
      {sbIdx >= 0 && hero.pts[sbIdx].value != null && <>
        <circle cx={x(sbIdx)} cy={y(hero.pts[sbIdx].value as number)} r={3.5} className={s.markTick} />
        {(() => {
          const lbl = p.streakLabel ?? "", w = tw(lbl);
          const atEnd = x(sbIdx) + 6 + w > W - padR;
          // Sits above the top of the focus line, so it never needs to step aside.
          return <text x={atEnd ? x(n - 1) : x(sbIdx) + 6} y={padT - 12} className={s.markLabel} textAnchor={atEnd ? "end" : "start"}>{lbl}</text>;
        })()}
      </>}
      {yearPlace && <>
        <circle cx={yearPlace.cx} cy={yearPlace.cy} r={5} className={s.dotPrior} />
        {clearOf(yearPlace.box[0], yearPlace.box[2]) && <text x={yearPlace.right ? yearPlace.cx + 9 : yearPlace.cx - 9} y={yearPlace.ty} className={s.dotLabel} textAnchor={yearPlace.right ? "start" : "end"}>
          <tspan className={s.dlDate}>{fmtP(pts0[yaIdx].period, p.freq, l)}  </tspan><tspan className={s.dlVal}>{fl(hero.pts[yaIdx].value, p.dp)}</tspan>
        </text>}
      </>}
      {p.series.map((q) => q.pts[n - 1]?.value != null && <circle key={q.id} cx={x(n - 1)} cy={y(q.pts[n - 1].value as number)} r={5.5} className={q.kind === "hero" ? s.dotNow : s.dotInk} />)}
      {lastPlace && clearOf(lastPlace.box[0], lastPlace.box[2]) && <text x={lastPlace.rx} y={lastPlace.ty} className={s.dotLabel} textAnchor="end">
        <tspan className={s.dlDate}>{fmtP(last.period, p.freq, l)}  </tspan><tspan className={s.dlValNow}>{fl(last.value, p.dp)}</tspan>
      </text>}
      {ends.map((e) => <g key={e.q.id}>
        <text x={x(n - 1) + 10} y={e.yv - 2} className={`${s.endLabel} ${e.q.kind === "hero" ? s.endS2 : ""}`}>{e.q.label}</text>
        <text x={x(n - 1) + 10} y={e.yv + 14} className={`${s.endVal} ${e.q.kind === "hero" ? s.endS2 : ""}`}>{fv(e.q.pts[n - 1]?.value, p.dp)}</text>
      </g>)}
      {focus != null && focus !== pinIdx && focus !== n - 1 && <>
        <line x1={x(focus)} x2={x(focus)} y1={padT - 2} y2={H - padB} className={s.focusLine} />
        {hero.pts[focus]?.value != null && <circle cx={x(focus)} cy={y(hero.pts[focus].value as number)} r={4.5} className={s.focusDot} />}
      </>}
    </svg>
    {p.holdSources?.some((x) => x !== p.source)
      ? <div className={s.stack}>
        <p className={s.chartSrc}>{p.source} · carthago.app</p>
        {[...new Set(p.holdSources)].filter((x) => x !== p.source).map((x) => <p key={x} className={`${s.chartSrc} ${s.ghost}`} aria-hidden="true">{x} · carthago.app</p>)}
      </div>
      : <p className={s.chartSrc}>{p.source} · carthago.app</p>}
    {p.pinHint && (p.pinBase ? <p className={s.pinHint}>{p.pinHint}</p> : p.holdHint && <p className={`${s.pinHint} ${s.ghost}`} aria-hidden="true">{p.pinHint}</p>)}
  </div>;
}
