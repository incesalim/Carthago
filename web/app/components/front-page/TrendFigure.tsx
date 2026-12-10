"use client";

/**
 * TrendFigure — the Front Page line chart (DESIGN.md "Choosing the mark").
 *
 * One component for the opening block's hero chart (tone="brand": white on
 * ultramarine), the chapter figures and each panel of a small multiple. It is
 * hand-drawn SVG rather than Recharts because the editorial grammar wants
 * things Recharts makes awkward: tick labels sitting on their gridlines, the
 * first and last values labelled on the line, named marks, and a shared
 * domain across panels.
 *
 * Contract:
 *   - one y axis, recessive grid, no legend box: the hero series is the one in
 *     the chapter heading, context series are grey and named in the tooltip;
 *   - a line breaks at a null and at a time gap longer than 1.6 cadence steps,
 *     so a missing week reads as missing, not as a straight interpolation;
 *   - hover (pointer) and arrow keys (focus) drop a crosshair with a tooltip
 *     naming every series at that date.
 */
import { useCallback, useEffect, useId, useMemo, useRef, useState, type KeyboardEvent } from "react";
import { useChartTheme } from "@/app/lib/chart-theme";
import { useText } from "@/i18n/use-text";
import { intlLocale } from "@/i18n/config";

export interface TrendPoint {
  t: string;
  v: number | null;
}

export interface TrendSeries {
  key: string;
  label: string;
  points: TrendPoint[];
  role?: "hero" | "context" | "dashed";
}

export type ValueKind =
  | { kind: "pct"; decimals?: number }
  | { kind: "trn"; unit: "million" | "thousand"; decimals?: number }
  | { kind: "count" }
  | { kind: "pp"; decimals?: number };

export interface TrendFigureProps {
  series: TrendSeries[];
  value: ValueKind;
  cadence: "week" | "month";
  /** Accessible name of the chart. */
  label: string;
  height?: number;
  tone?: "default" | "brand";
  /** Fixed y domain — small multiples pass one shared domain. */
  domain?: [number, number];
  /** Pull zero into the domain. */
  zero?: boolean;
  references?: { v: number; label: string }[];
  /** Named points: a dot plus a label at the series value on that date. */
  marks?: { t: string; label: string; series?: string; side?: "above" | "below" }[];
  /** Label the hero line's first and last values on the line. */
  endLabels?: boolean;
  /** Small-multiple panel: three gridlines, first/last dates only. */
  compact?: boolean;
}

const DAY = 86_400_000;

function toTime(t: string): number {
  const m = /^(\d{4})-(\d{2})(?:-(\d{2}))?/.exec(t);
  return m ? Date.UTC(Number(m[1]), Number(m[2]) - 1, Number(m[3] ?? 1)) : NaN;
}

function niceStep(span: number, count: number): number {
  const raw = span / Math.max(1, count);
  const mag = 10 ** Math.floor(Math.log10(raw));
  const f = raw / mag;
  return (f <= 1 ? 1 : f <= 2 ? 2 : f <= 2.5 ? 2.5 : f <= 5 ? 5 : 10) * mag;
}

function ticks(lo: number, hi: number, count: number): number[] {
  const step = niceStep(hi - lo || 1, count);
  const out: number[] = [];
  for (let v = Math.ceil(lo / step) * step; v <= hi + step * 1e-9; v += step) out.push(Number(v.toFixed(10)));
  return out;
}

export function formatValue(v: number, k: ValueKind, locale: string, tick = false): string {
  switch (k.kind) {
    case "pct": {
      const d = tick ? (Number.isInteger(v) ? 0 : 1) : (k.decimals ?? 1);
      return `${v.toFixed(d)}%`;
    }
    case "pp":
      return `${v >= 0 ? "+" : "−"}${Math.abs(v).toFixed(k.decimals ?? 2)} pts`;
    case "trn": {
      const t = v / (k.unit === "million" ? 1e6 : 1e9);
      const s = `₺${t.toFixed(tick ? (Number.isInteger(t) ? 0 : 1) : (k.decimals ?? 2))}`;
      return tick ? s : `${s} ${locale === "tr" ? "trilyon" : "trn"}`;
    }
    case "count":
      return new Intl.NumberFormat(intlLocale(locale), { notation: tick ? "compact" : "standard", maximumFractionDigits: tick ? 1 : 0 }).format(v);
  }
}

export default function TrendFigure({
  series, value, cadence, label, height = 260, tone = "default", domain, zero, references = [], marks = [], endLabels, compact,
}: TrendFigureProps) {
  const tx = useText();
  const t = useChartTheme();
  const locale = tx.locale;
  const wrap = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(0);
  const [hover, setHover] = useState<number | null>(null);
  const tipId = useId();

  useEffect(() => {
    const el = wrap.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => setWidth(Math.round(e.contentRect.width)));
    ro.observe(el);
    setWidth(Math.round(el.getBoundingClientRect().width));
    return () => ro.disconnect();
  }, []);

  const brand = tone === "brand";
  const ink = {
    hero: brand ? "#FFFFFF" : t.hero,
    context: brand ? "rgba(255,255,255,0.5)" : t.context,
    grid: brand ? "rgba(255,255,255,0.2)" : t.grid,
    axis: brand ? "var(--block-muted)" : t.axis,
    label: brand ? "#FFFFFF" : t.inkMuted,
    ref: brand ? "rgba(255,255,255,0.7)" : t.reference,
    cross: brand ? "rgba(255,255,255,0.6)" : t.crosshair,
    surface: brand ? "var(--block)" : "var(--card)",
  };

  const dateFmt = useMemo(
    () => new Intl.DateTimeFormat(intlLocale(locale), cadence === "week"
      ? { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" }
      : { month: "short", year: "numeric", timeZone: "UTC" }),
    [locale, cadence],
  );

  const model = useMemo(() => {
    const times = [...new Set(series.flatMap((s) => s.points.map((p) => toTime(p.t))))].filter(Number.isFinite).sort((a, b) => a - b);
    if (times.length < 2) return null;
    const vals = series.flatMap((s) => s.points.map((p) => p.v)).filter((v): v is number => v != null && Number.isFinite(v));
    references.forEach((r) => vals.push(r.v));
    if (zero) vals.push(0);
    if (!vals.length) return null;
    let [lo, hi] = domain ?? [Math.min(...vals), Math.max(...vals)];
    if (!domain) {
      const pad = (hi - lo || Math.abs(hi) || 1) * 0.08;
      lo = zero && lo >= 0 ? 0 : lo - pad;
      hi = hi + pad;
    }
    const yt = ticks(lo, hi, compact ? 3 : 4);
    if (!domain) { lo = Math.min(lo, yt[0]); hi = Math.max(hi, yt.at(-1)!); }
    return { times, lo, hi, yt: yt.filter((v) => v >= lo - 1e-9 && v <= hi + 1e-9) };
  }, [series, references, zero, domain, compact]);

  const top = endLabels || marks.length ? 26 : 12;
  const bottom = 22;
  const left = 0;
  const right = endLabels ? 4 : 2;
  const plotW = Math.max(0, width - left - right);
  const plotH = height - top - bottom;

  const x = useCallback((ms: number) => {
    if (!model) return 0;
    const [a, b] = [model.times[0], model.times.at(-1)!];
    return left + ((ms - a) / (b - a || 1)) * plotW;
  }, [model, plotW]);
  const y = useCallback((v: number) => {
    if (!model) return 0;
    return top + (1 - (v - model.lo) / (model.hi - model.lo || 1)) * plotH;
  }, [model, plotH, top]);

  const gap = (cadence === "week" ? 7 : 31) * DAY * 1.6;
  const paths = useMemo(() => series.map((s) => {
    let d = "";
    let prev: number | null = null;
    for (const p of s.points) {
      const ms = toTime(p.t);
      if (p.v == null || !Number.isFinite(ms)) { prev = null; continue; }
      const cmd = prev == null || ms - prev > gap ? "M" : "L";
      d += `${cmd}${x(ms).toFixed(1)},${y(p.v).toFixed(1)}`;
      prev = ms;
    }
    return { s, d };
  }), [series, x, y, gap]);

  if (!model) return <div ref={wrap} style={{ height }} />;

  const hero = series.find((s) => (s.role ?? "hero") === "hero") ?? series[0];
  const heroPts = hero.points.filter((p): p is { t: string; v: number } => p.v != null);
  const first = heroPts[0], lastPt = heroPts.at(-1);

  // x labels: year starts, or first/last dates on a compact panel.
  const xLabels: { ms: number; text: string; anchor: "start" | "middle" | "end" }[] = [];
  const t0 = model.times[0], t1 = model.times.at(-1)!;
  if (compact) {
    xLabels.push({ ms: t0, text: dateFmt.format(t0), anchor: "start" }, { ms: t1, text: dateFmt.format(t1), anchor: "end" });
  } else {
    for (let yr = new Date(t0).getUTCFullYear() + 1; yr <= new Date(t1).getUTCFullYear(); yr++) {
      const ms = Date.UTC(yr, 0, 1);
      const px = x(ms);
      if (px > 24 && px < plotW - 24) xLabels.push({ ms, text: String(yr), anchor: "middle" });
    }
  }

  const hoverMs = hover != null ? model.times[hover] : null;
  const rows = hoverMs != null
    ? series.map((s) => ({ s, p: s.points.find((p) => toTime(p.t) === hoverMs) ?? null }))
    : [];

  const pick = (clientX: number) => {
    const el = wrap.current;
    if (!el) return;
    const px = clientX - el.getBoundingClientRect().left;
    let best = 0, bd = Infinity;
    model.times.forEach((ms, i) => { const d = Math.abs(x(ms) - px); if (d < bd) { bd = d; best = i; } });
    setHover(best);
  };
  const onKey = (e: KeyboardEvent) => {
    if (e.key !== "ArrowLeft" && e.key !== "ArrowRight" && e.key !== "Home" && e.key !== "End" && e.key !== "Escape") return;
    e.preventDefault();
    const n = model.times.length;
    if (e.key === "Escape") return setHover(null);
    if (e.key === "Home") return setHover(0);
    if (e.key === "End") return setHover(n - 1);
    setHover((h) => Math.min(n - 1, Math.max(0, (h ?? n - 1) + (e.key === "ArrowLeft" ? -1 : 1))));
  };

  const fmt = (v: number) => formatValue(v, value, locale);
  const tipLeft = hoverMs != null ? Math.min(Math.max(x(hoverMs), 70), Math.max(70, width - 70)) : 0;

  return (
    <div
      ref={wrap}
      className="relative select-none outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
      style={{ height, touchAction: "pan-y" }}
      tabIndex={0}
      role="group"
      aria-label={label}
      aria-describedby={hover != null ? tipId : undefined}
      onPointerMove={(e) => pick(e.clientX)}
      onPointerDown={(e) => pick(e.clientX)}
      onPointerLeave={() => setHover(null)}
      onBlur={() => setHover(null)}
      onKeyDown={onKey}
    >
      {width > 0 && (
        <svg width={width} height={height} role="img" aria-label={label} className="block overflow-visible">
          {model.yt.map((v) => (
            <line key={v} x1={left} x2={left + plotW} y1={y(v)} y2={y(v)} stroke={ink.grid} strokeWidth={v === 0 ? 1.25 : 1} />
          ))}
          {references.map((r) => (
            <g key={r.label}>
              <line x1={left} x2={left + plotW} y1={y(r.v)} y2={y(r.v)} stroke={ink.ref} strokeWidth={1} strokeDasharray="4 3" />
              <text x={left + plotW} y={y(r.v) - 4} fill={ink.axis} fontSize={11} textAnchor="end">{r.label}</text>
            </g>
          ))}
          {xLabels.map((l) => (
            <text key={l.ms} x={x(l.ms)} y={height - 6} fill={ink.axis} fontSize={11} textAnchor={l.anchor}>{l.text}</text>
          ))}
          {paths.filter((p) => p.s !== hero).map(({ s, d }) => (
            <path key={s.key} d={d} fill="none" stroke={s.role === "dashed" ? ink.label : ink.context}
              strokeWidth={s.role === "dashed" ? 1.5 : 1.5} strokeDasharray={s.role === "dashed" ? "5 4" : undefined}
              strokeLinejoin="round" strokeLinecap="round" />
          ))}
          {paths.filter((p) => p.s === hero).map(({ s, d }) => (
            <path key={s.key} d={d} fill="none" stroke={ink.hero} strokeWidth={brand ? 2.5 : 2} strokeLinejoin="round" strokeLinecap="round" />
          ))}
          {/* Tick labels sit on their gridlines and paint over the lines, with
              a halo in the surface colour so a line passing through stays legible. */}
          {model.yt.map((v) => (
            <text key={v} x={left} y={y(v) - 4} fill={ink.axis} fontSize={11} stroke={ink.surface} strokeWidth={3} paintOrder="stroke"
              style={{ fontVariantNumeric: "lining-nums tabular-nums" }}>
              {formatValue(v, value, locale, true)}
            </text>
          ))}
          {endLabels && first && lastPt && (
            <>
              <circle cx={x(toTime(first.t))} cy={y(first.v)} r={3.5} fill={ink.hero} stroke={ink.surface} strokeWidth={2} />
              <text x={x(toTime(first.t))} y={y(first.v) - 10} fill={ink.label} fontSize={12} fontWeight={600} textAnchor="start" stroke={ink.surface} strokeWidth={4} paintOrder="stroke" style={{ fontVariantNumeric: "lining-nums tabular-nums" }}>
                {fmt(first.v)}
              </text>
              <circle cx={x(toTime(lastPt.t))} cy={y(lastPt.v)} r={4} fill={ink.hero} stroke={ink.surface} strokeWidth={2} />
              <text x={x(toTime(lastPt.t))} y={y(lastPt.v) - 10} fill={ink.label} fontSize={12} fontWeight={600} textAnchor="end" stroke={ink.surface} strokeWidth={4} paintOrder="stroke" style={{ fontVariantNumeric: "lining-nums tabular-nums" }}>
                {fmt(lastPt.v)}
              </text>
            </>
          )}
          {marks.map((m) => {
            const s = series.find((q) => q.key === m.series) ?? hero;
            const p = s.points.find((q) => q.t === m.t && q.v != null);
            if (!p || p.v == null) return null;
            const cx = x(toTime(p.t)), cy = y(p.v);
            // Unless told, put the label on the side the line is NOT coming
            // from: below a point the series fell into, above one it rose to.
            const i = s.points.indexOf(p);
            const before = s.points.slice(Math.max(0, i - 4), i).map((q) => q.v).filter((v): v is number => v != null);
            const below = m.side ? m.side === "below" : before.length > 0 && before.reduce((a, b) => a + b, 0) / before.length > p.v;
            const anchor = cx < 60 ? "start" : cx > plotW - 60 ? "end" : "middle";
            return (
              <g key={m.t + m.label}>
                <circle cx={cx} cy={cy} r={3.5} fill={ink.hero} stroke={ink.surface} strokeWidth={2} />
                <text x={cx} y={below ? cy + 18 : cy - 10} fill={ink.label} fontSize={12} fontWeight={600} textAnchor={anchor}
                  stroke={ink.surface} strokeWidth={4} paintOrder="stroke" style={{ fontVariantNumeric: "lining-nums tabular-nums" }}>
                  {m.label}
                </text>
              </g>
            );
          })}
          {hoverMs != null && (
            <g pointerEvents="none">
              <line x1={x(hoverMs)} x2={x(hoverMs)} y1={top - 6} y2={top + plotH} stroke={ink.cross} strokeWidth={1} />
              {rows.map(({ s, p }) => p && p.v != null && (
                <circle key={s.key} cx={x(hoverMs)} cy={y(p.v)} r={4} fill={s === hero ? ink.hero : ink.context} stroke={ink.surface} strokeWidth={2} />
              ))}
            </g>
          )}
        </svg>
      )}
      {hoverMs != null && (
        <div
          id={tipId}
          role="status"
          className="pointer-events-none absolute z-10 min-w-[8.5rem] rounded-md border border-border bg-popover px-2.5 py-1.5 text-[12px] leading-snug text-popover-foreground shadow-sm"
          style={{ left: tipLeft, top: 0, transform: `translate(-50%, ${-Math.min(8, top)}px)` }}
        >
          <div className="text-muted-foreground">{dateFmt.format(hoverMs)}</div>
          {rows.map(({ s, p }) => (
            <div key={s.key} className="flex items-baseline justify-between gap-3 tabular-nums">
              {series.length > 1 && <span className="text-muted-foreground">{tx(s.label)}</span>}
              <span className="font-semibold">{p && p.v != null ? fmt(p.v) : "—"}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
