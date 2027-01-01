/**
 * The app's marks: the website's front chart, its group ranges and its peer
 * strips, drawn for a phone.
 *
 * What holds across them:
 *   • Arithmetic here is layout only. Every value printed is one the API sent.
 *   • A null breaks the line. It is never bridged and never drawn at zero.
 *   • One series is the subject, in ultramarine. Anything it is read against is
 *     grey and differs in dash or shape as well, so nothing depends on hue.
 *   • Reading a period happens in the row ABOVE the plot, whose height never
 *     changes. Nothing floats under the finger and nothing moves.
 */
import { useMemo, useState } from "react";
import { View } from "react-native";
import { Gesture, GestureDetector } from "react-native-gesture-handler";
import Svg, { Circle, Line, Path, Rect } from "react-native-svg";

import type { WirePoint } from "../api/types";
import { useI18n } from "../i18n";
import { useTheme } from "../theme";
import { Text, useGrow } from "./ui";

type Pt = { x: number; y: number };

/** An SVG path that lifts the pen over a missing value. */
function linePath(points: (Pt | null)[]): string {
  let d = "", down = false;
  for (const p of points) {
    if (!p) { down = false; continue; }
    d += `${down ? "L" : "M"}${p.x.toFixed(1)} ${p.y.toFixed(1)}`;
    down = true;
  }
  return d;
}

/** Round axis values covering [lo, hi] in about three steps. */
function ticks(lo: number, hi: number): { at: number[]; dp: number } {
  const span = hi - lo || Math.abs(hi) || 1;
  const raw = span / 3;
  const mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= raw) ?? 10 * mag;
  const from = Math.floor(lo / step + 1e-9), to = Math.ceil(hi / step - 1e-9);
  const at = Array.from({ length: to - from + 1 }, (_, i) => (from + i) * step);
  let dp = 0;
  while (dp < 3 && Math.abs(step * 10 ** dp - Math.round(step * 10 ** dp)) > 1e-6) dp++;
  return { at, dp };
}

const yearOf = (t: string) => t.slice(0, 4);

export interface Band { t: string; lo: number | null; mid: number | null; hi: number | null }

/**
 * One series over time. `other` is what it is read against: a second series
 * (inflation) or the peers' median, drawn dashed; `bands` is their middle half.
 */
export function TimeChart({
  points, otherLabel, other, bands, threshold, run, yearAgo, value, tick, height: plot = 200, label,
}: {
  points: WirePoint[];
  other?: (number | null)[];
  otherLabel?: string;
  bands?: Band[];
  threshold?: { v: number; label: string } | null;
  run?: { from: string; text: string } | null;
  /** Period of the year-earlier reading, marked with an open dot. */
  yearAgo?: string | null;
  value: (v: number | null) => string;
  tick: (v: number, dp: number) => string;
  height?: number;
  /** What a screen reader hears. */
  label: string;
}) {
  const { colors, type } = useTheme();
  const { f } = useI18n();
  const g = useGrow();
  const [width, setWidth] = useState(0);
  const [at, setAt] = useState<number | null>(null);

  const n = points.length;
  const top = 26 * g, bottom = 22 * g, right = 8;
  // With larger text two readings may need a second line; it is reserved, not grown into.
  const readout = 24 * g * (other && g > 1.05 ? 2 : 1);
  // Larger text takes its room from outside the plot, not from the plot.
  const height = plot + 48 * (g - 1);
  const m = useMemo(() => {
    const all = [
      ...points.map((p) => p.v), ...(other ?? []), ...(bands ?? []).flatMap((b) => [b.lo, b.hi]),
    ].filter((v): v is number => v != null && Number.isFinite(v));
    const lo = Math.min(...all), hi = Math.max(...all);
    // A regulatory line is drawn when it is near enough to read the series against.
    const near = threshold && threshold.v < lo && lo - threshold.v < (hi - lo) * 0.9 ? threshold.v : null;
    return { ...ticks(near ?? lo, hi), any: all.length > 1, near };
  }, [points, other, bands, threshold]);

  const labels = m.any ? m.at.map((v) => tick(v, m.dp)) : [];
  const left = Math.max(24, ...labels.map((s) => s.length * 8 * g + 12));
  const plotW = Math.max(0, width - left - right), plotH = height - top - bottom;
  const y0 = m.at[0] ?? 0, y1 = m.at[m.at.length - 1] ?? 1;
  const X = (i: number) => left + (n > 1 ? (i / (n - 1)) * plotW : plotW);
  const Y = (v: number) => top + (1 - (v - y0) / (y1 - y0 || 1)) * plotH;
  const pt = (v: number | null | undefined, i: number) => (v == null ? null : { x: X(i), y: Y(v) });

  let last = n - 1;
  while (last > 0 && points[last]?.v == null) last--;
  const shown = at ?? last;
  const runAt = run ? points.findIndex((p) => p.t === run.from) : -1;
  const yearIdx = yearAgo ? points.findIndex((p) => p.t === yearAgo) : -1;
  const years = points.flatMap((p, i) => (i > 0 && yearOf(p.t) !== yearOf(points[i - 1].t) ? [i] : []));
  // Every year where there is room for its name, otherwise every second one.
  const every = years.length > 1 && (years[1] - years[0]) / Math.max(1, n - 1) * plotW < 34 * g ? 2 : 1;

  const read = (x: number) => {
    if (!plotW || n < 2) return;
    setAt(Math.max(0, Math.min(n - 1, Math.round(((x - left) / plotW) * (n - 1)))));
  };
  // Sideways reads the chart, up and down still scrolls the page.
  const pan = Gesture.Pan().runOnJS(true).activeOffsetX([-6, 6]).failOffsetY([-10, 10])
    .onStart((e) => read(e.x)).onUpdate((e) => read(e.x)).onFinalize(() => setAt(null));

  if (!m.any) return <View style={{ height: height + readout }} />;

  const bandPath = bands ? segments(bands).map((seg) => {
    const up = seg.map((i) => `${X(i).toFixed(1)} ${Y(bands[i].hi!).toFixed(1)}`);
    const down = [...seg].reverse().map((i) => `${X(i).toFixed(1)} ${Y(bands[i].lo!).toFixed(1)}`);
    return `M${[...up, ...down].join("L")}Z`;
  }).join("") : "";

  return (
    <View accessible accessibilityRole="image" accessibilityLabel={label}>
      <View aria-hidden style={{ height: readout, flexDirection: "row", flexWrap: "wrap", alignItems: "center", columnGap: 12 }}>
        <Text size={type.small} tone="muted" tabular numberOfLines={1} style={{ minWidth: 76 * g }}>{f.period(points[shown]?.t)}</Text>
        <Key color={colors.data} swatch={!!other} value={value(points[shown]?.v ?? null)} />
        {other ? <Key color={colors.faint} swatch dashed name={otherLabel} value={value(other[shown] ?? null)} /> : null}
      </View>
      <GestureDetector gesture={pan}>
        <View style={{ height, touchAction: "pan-y" } as object} onLayout={(e) => setWidth(e.nativeEvent.layout.width)}>
          {width > 0 ? (
            <>
              <Svg width={width} height={height}>
                {runAt >= 0 ? <Rect x={X(runAt)} y={top} width={X(last) - X(runAt)} height={plotH} fill={colors.data} opacity={0.08} /> : null}
                {m.at.map((v) => <Line key={v} x1={left} x2={width - right} y1={Y(v)} y2={Y(v)} stroke={v === 0 ? colors.context : colors.border} strokeWidth={1} />)}
                {years.map((i) => <Line key={i} x1={X(i)} x2={X(i)} y1={top + plotH} y2={top + plotH + 4} stroke={colors.context} strokeWidth={1} />)}
                {bandPath ? <Path d={bandPath} fill={colors.context} opacity={0.28} /> : null}
                {m.near != null ? <Line x1={left} x2={width - right} y1={Y(m.near)} y2={Y(m.near)} stroke={colors.negative} strokeWidth={1} strokeDasharray="2 3" /> : null}
                {other ? <Path d={linePath(other.map(pt))} stroke={colors.faint} strokeWidth={1.5} strokeDasharray="5 4" fill="none" /> : null}
                <Path d={linePath(points.map((p, i) => pt(p.v, i)))} stroke={colors.data} strokeWidth={2.25} fill="none" strokeLinejoin="round" strokeLinecap="round" />
                {at != null ? <Line x1={X(at)} x2={X(at)} y1={top} y2={top + plotH} stroke={colors.foreground} strokeWidth={1} /> : null}
                {yearIdx >= 0 && points[yearIdx].v != null ? <Circle cx={X(yearIdx)} cy={Y(points[yearIdx].v!)} r={4} fill={colors.card} stroke={colors.data} strokeWidth={2} /> : null}
                {points[shown]?.v != null ? <Circle cx={X(shown)} cy={Y(points[shown].v!)} r={5} fill={colors.data} stroke={colors.card} strokeWidth={2} /> : null}
              </Svg>
              {/* Axis text is laid out by the platform, not by SVG, so it keeps the app's face on both systems. */}
              {m.at.map((v, i) => <Tick key={v} left={0} width={left - 6} top={Y(v) - 8 * g} align="right">{labels[i]}</Tick>)}
              {years.map((i, k) => (years.length - 1 - k) % every === 0 && X(i) < width - 20 * g
                ? <Tick key={i} left={X(i) - 20 * g} width={40 * g} top={height - 17 * g} align="center">{yearOf(points[i].t)}</Tick> : null)}
              {run && runAt >= 0 ? <RunLabel text={run.text} x0={X(runAt)} x1={X(last)} left={left} right={width - right} /> : null}
              {m.near != null && threshold ? <Tick left={left + 4} width={plotW} top={Y(m.near) - 17 * g} align="left">{`${threshold.label} ${tick(threshold.v, 0)}`}</Tick> : null}
            </>
          ) : null}
        </View>
      </GestureDetector>
    </View>
  );
}

/** Runs of indices where a band is defined, so a gap stays a gap. */
function segments(bands: Band[]): number[][] {
  const out: number[][] = [];
  let cur: number[] = [];
  bands.forEach((b, i) => {
    if (b.lo != null && b.hi != null) cur.push(i);
    else { if (cur.length > 1) out.push(cur); cur = []; }
  });
  if (cur.length > 1) out.push(cur);
  return out;
}

function Tick({ children, left, width, top, align }: { children: string; left: number; width: number; top: number; align: "left" | "right" | "center" }) {
  const { type } = useTheme();
  return (
    <View aria-hidden pointerEvents="none" style={{ position: "absolute", left, width, top }}>
      <Text size={type.caption} tone="faint" tabular numberOfLines={1} leading={1.3} style={{ textAlign: align }}>{children}</Text>
    </View>
  );
}

/** Centred over the shaded run, but never past the plot's own edges. */
function RunLabel({ text, x0, x1, left, right }: { text: string; x0: number; x1: number; left: number; right: number }) {
  const { type } = useTheme();
  const [w, setW] = useState(0);
  const x = Math.max(left, Math.min(right - w, (x0 + x1) / 2 - w / 2));
  return (
    <View aria-hidden pointerEvents="none" onLayout={(e) => setW(Math.ceil(e.nativeEvent.layout.width))} style={{ position: "absolute", top: 4, left: w ? x : 0, opacity: w ? 1 : 0 }}>
      <Text size={type.caption} weight="medium" tone="primary" numberOfLines={1} leading={1.3}>{text}</Text>
    </View>
  );
}

function Key({ color, name, value, swatch, dashed }: { color: string; name?: string; value: string; swatch: boolean; dashed?: boolean }) {
  const { type } = useTheme();
  return (
    <View style={{ flexDirection: "row", alignItems: "center", gap: 6, flexShrink: 1 }}>
      {swatch ? (
        <Svg width={14} height={4}><Line x1={0} x2={14} y1={2} y2={2} stroke={color} strokeWidth={2} strokeDasharray={dashed ? "4 3" : undefined} /></Svg>
      ) : null}
      {name ? <Text size={type.small} tone="muted" numberOfLines={1} style={{ flexShrink: 1 }}>{name}</Text> : null}
      <Text size={type.small} weight="semibold" tabular numberOfLines={1} style={{ flexShrink: 0 }}>{value}</Text>
    </View>
  );
}

/** A line with no axis, for a row in a list. The last reading carries a dot. */
export function Sparkline({ points, width = 72, height = 30 }: { points: WirePoint[]; width?: number; height?: number }) {
  const { colors } = useTheme();
  const v = points.map((p) => p.v).filter((x): x is number => x != null);
  if (v.length < 2) return <View style={{ width, height }} />;
  const lo = Math.min(...v), hi = Math.max(...v), pad = 4;
  const xy = points.map((p, i) => p.v == null ? null : {
    x: pad + (i / (points.length - 1)) * (width - pad * 2),
    y: hi === lo ? height / 2 : pad + (1 - (p.v - lo) / (hi - lo)) * (height - pad * 2),
  });
  const end = xy.reduce<Pt | null>((a, p) => p ?? a, null)!;
  return (
    <Svg width={width} height={height} aria-hidden>
      <Path d={linePath(xy)} stroke={colors.data} strokeWidth={1.75} fill="none" strokeLinejoin="round" />
      <Circle cx={end.x} cy={end.y} r={2.75} fill={colors.data} />
    </Svg>
  );
}

/** A year earlier (open) to now (filled) on a scale shared by every row above and below. */
export function RangeDots({ prior, now, lo, hi, lead }: { prior: number | null; now: number | null; lo: number; hi: number; lead?: boolean }) {
  const { colors } = useTheme();
  const [w, setW] = useState(0);
  const X = (v: number) => 7 + ((v - lo) / (hi - lo || 1)) * (w - 14);
  const c = lead ? colors.foreground : colors.data;
  return (
    <View aria-hidden style={{ flex: 1, height: 20 }} onLayout={(e) => setW(e.nativeEvent.layout.width)}>
      {w > 0 ? (
        <Svg width={w} height={20}>
          <Line x1={0} x2={w} y1={10} y2={10} stroke={colors.border} strokeWidth={1} />
          {prior != null && now != null ? <Line x1={X(prior)} x2={X(now)} y1={10} y2={10} stroke={c} strokeWidth={3} opacity={0.35} /> : null}
          {prior != null ? <Circle cx={X(prior)} cy={10} r={4.5} fill={colors.card} stroke={c} strokeWidth={2} /> : null}
          {now != null ? <Circle cx={X(now)} cy={10} r={5.5} fill={c} /> : null}
        </Svg>
      ) : null}
    </View>
  );
}

/** One bank among its peers: every peer a dot, their middle half a bar, the median a tick. */
export function PeerStrip({ field, value, lo, hi, q1, q3, median, log }: {
  field: number[]; value: number; lo: number; hi: number; q1: number; q3: number; median: number; log: boolean;
}) {
  const { colors } = useTheme();
  const [w, setW] = useState(0);
  const s = (v: number) => (log ? Math.log10(Math.max(v, 1e-9)) : v);
  const X = (v: number) => 7 + Math.max(0, Math.min(1, (s(v) - s(lo)) / (s(hi) - s(lo) || 1))) * (w - 14);
  return (
    <View aria-hidden style={{ flex: 1, height: 22 }} onLayout={(e) => setW(e.nativeEvent.layout.width)}>
      {w > 0 ? (
        <Svg width={w} height={22}>
          <Rect x={X(q1)} y={4} width={Math.max(1, X(q3) - X(q1))} height={14} rx={3} fill={colors.context} opacity={0.28} />
          {field.map((v, i) => <Circle key={i} cx={X(v)} cy={11} r={2.75} fill={colors.faint} opacity={0.65} />)}
          <Line x1={X(median)} x2={X(median)} y1={2} y2={20} stroke={colors.mutedForeground} strokeWidth={1.75} />
          <Circle cx={X(value)} cy={11} r={6} fill={colors.data} stroke={colors.card} strokeWidth={2} />
        </Svg>
      ) : null}
    </View>
  );
}

/** Parts of one whole on a single bar. Widths are the only thing computed. */
export function StackBar({ parts }: { parts: { key: string; v: number | null; color: string }[] }) {
  return (
    <View aria-hidden style={{ flexDirection: "row", height: 18, gap: 2, borderRadius: 4, overflow: "hidden" }}>
      {parts.map((p) => (p.v == null || p.v <= 0 ? null : <View key={p.key} style={{ flexGrow: p.v, flexBasis: 0, minWidth: 3, backgroundColor: p.color }} />))}
    </View>
  );
}
