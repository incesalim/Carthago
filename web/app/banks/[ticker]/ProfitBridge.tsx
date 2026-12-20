import { useText } from "@/i18n/use-text";
import { intlLocale } from "@/i18n/config";
import { nf } from "@/app/lib/chart-format";
import type { ProfitBridge as Bridge, BridgeColumn } from "@/app/lib/profit-bridge";

/**
 * How the profit was built: ONE vertical bridge (2026-12-20). It replaced the
 * Waterfall / Flow pair, whose waterfall rows stretched to the right edge and
 * whose flow drew its nodes black. The first two columns split interest by
 * source and by destination, so the flow's information is kept.
 *
 * Every bar is on the same ₺ scale; columns sit at a fixed pitch, so the eye
 * never travels further than one column to read a value (the old complaint).
 * Server component: nothing here moves under the pointer.
 */

// Segment shades, darkest first: one hue per side, lightness carries order.
const SHADES = [1, 0.72, 0.5, 0.32, 0.2];

const W = 1216;
const H = 340;
const MT = 34;
const MB = 50;
const ML = 168;

function splitLabel(label: string, max = 13): [string, string] {
  const words = label.split(" ");
  const a: string[] = [];
  const b: string[] = [];
  let len = 0;
  for (const w of words) {
    if (b.length === 0 && len + w.length <= max) {
      a.push(w);
      len += w.length + 1;
    } else b.push(w);
  }
  return [a.join(" "), b.join(" ")];
}

export default function ProfitBridge({
  bridge,
  title,
  lead,
  unit,
}: {
  bridge: Bridge;
  title: string;
  lead: string | null;
  unit: string;
}) {
  const tx = useText();
  const loc = intlLocale(tx.locale);
  // ₺ thousands → ₺ bn; small banks need more decimals so a line never reads 0.
  const dec = (v: number) => (Math.abs(v) >= 1e8 ? 0 : Math.abs(v) >= 1e6 ? 1 : 2);
  const bn = (v: number) => nf(v / 1e6, dec(v), loc);
  const roundsToZero = (v: number) => Number((v / 1e6).toFixed(dec(v))) === 0;
  const cols = bridge.columns;
  const [lo, hi] = bridge.domain;
  const pitch = (W - ML) / cols.length;
  const bw = Math.min(60, pitch * 0.58);
  const y = (v: number) => MT + (1 - (v - lo) / (hi - lo || 1)) * (H - MT - MB);
  const isTotal = (c: BridgeColumn) => c.kind === "sub" || c.kind === "res" || c.id === "interest_income";
  const color = (c: BridgeColumn) =>
    c.kind === "sub" || c.kind === "res" ? "var(--data)" : c.value >= 0 ? "var(--positive)" : "var(--negative)";
  const valueText = (c: BridgeColumn) =>
    `${roundsToZero(c.value) ? "" : c.value < 0 ? "−" : isTotal(c) ? "" : "+"}${bn(Math.abs(c.value))}`;
  const maxAbs = Math.max(...cols.map((c) => Math.abs(c.value)), 1);

  return (
    <section className="mb-8">
      <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1">
        <h2 className="text-[22px] font-semibold tracking-[-0.015em] text-foreground">{title}</h2>
        <span className="text-[13px] text-faint">{unit}</span>
      </div>
      {lead && <p className="mt-1 max-w-[88ch] text-[15px] leading-[1.55] text-foreground">{lead}</p>}

      {/* Desktop and tablet: the vertical bridge. */}
      <svg
        viewBox={`0 0 ${W} ${H}`}
        width="100%"
        className="mt-3 hidden md:block"
        role="img"
        aria-label={title}
        style={{ fontVariantNumeric: "tabular-nums" }}
      >
        <line x1={0} x2={W} y1={y(0)} y2={y(0)} stroke="var(--foreground)" />
        {cols.map((c, i) => {
          const cx = ML + pitch * i + pitch / 2;
          const x = cx - bw / 2;
          const top = Math.max(c.from, c.to);
          const bot = Math.min(c.from, c.to);
          const next = cols[i + 1];
          const [l1, l2] = splitLabel(tx(c.label));
          const tot = isTotal(c);
          let segs: React.ReactNode = null;
          if (c.segments && c.segments.length > 0) {
            const opening = c.id === "interest_income";
            const ordered = opening ? c.segments : [...c.segments].reverse();
            let acc = opening ? 0 : bot;
            // Right-side labels run into the next column: keep each one above
            // that column's value text, or drop it when the segment can't hold it.
            const nextTextTop = !opening && next ? y(Math.max(next.from, next.to)) - 26 : Infinity;
            segs = ordered.map((s, j) => {
              const shade = SHADES[Math.min(opening ? j : ordered.length - 1 - j, SHADES.length - 1)];
              const y1 = y(acc + s.value);
              const y0 = y(acc);
              acc += s.value;
              const h = y0 - y1;
              const ly = Math.min((y0 + y1) / 2 + 5, nextTextTop);
              const showLabel = h > 17 && ly - 12 >= y1;
              return (
                <g key={s.label}>
                  <rect
                    x={x}
                    y={y1}
                    width={bw}
                    height={Math.max(h, 0.5)}
                    fill={opening ? "var(--data)" : "var(--negative)"}
                    fillOpacity={shade}
                    stroke="var(--card)"
                    strokeWidth={1}
                  />
                  {showLabel && (
                    <text
                      x={opening ? x - 8 : x + bw + 8}
                      y={ly}
                      textAnchor={opening ? "end" : "start"}
                      fontSize={13}
                      fill="var(--muted-foreground)"
                    >
                      {tx(s.label)} <tspan fill="var(--foreground)">{bn(s.value)}</tspan>
                    </text>
                  )}
                </g>
              );
            });
          }
          return (
            <g key={c.id}>
              {segs ?? (
                <rect
                  x={x}
                  y={y(top)}
                  width={bw}
                  height={Math.max(y(bot) - y(top), 1.5)}
                  fill={c.id === "interest_income" ? "var(--data)" : color(c)}
                />
              )}
              {next && (
                <line
                  x1={x + bw}
                  x2={ML + pitch * (i + 1) + pitch / 2 - bw / 2}
                  y1={y(c.to)}
                  y2={y(c.to)}
                  stroke="var(--faint)"
                  strokeDasharray="2 2"
                />
              )}
              <text
                x={cx}
                y={y(top) - 8}
                textAnchor="middle"
                fontSize={14}
                fontWeight={tot ? 700 : 500}
                fill={tot ? "var(--foreground)" : color(c)}
              >
                {valueText(c)}
              </text>
              <text x={cx} y={H - MB + 20} textAnchor="middle" fontSize={13} fontWeight={tot ? 600 : 400} fill={tot ? "var(--foreground)" : "var(--muted-foreground)"}>
                {l1}
              </text>
              {l2 && (
                <text x={cx} y={H - MB + 37} textAnchor="middle" fontSize={13} fontWeight={tot ? 600 : 400} fill={tot ? "var(--foreground)" : "var(--muted-foreground)"}>
                  {l2}
                </text>
              )}
            </g>
          );
        })}
      </svg>

      {/* Phone: the same steps as rows, the bar track capped. */}
      <div className="mt-3 md:hidden">
        {cols.map((c) => {
          const tot = isTotal(c);
          return (
            <div
              key={c.id}
              className={`grid grid-cols-[minmax(0,9.5rem)_1fr_4rem] items-center gap-2 py-[5px] text-[14px] ${
                tot ? "border-b border-foreground font-semibold" : "border-b border-hair"
              }`}
            >
              <span>{tx(c.label)}</span>
              <span className="block h-2 bg-hair">
                <span
                  className="block h-full"
                  style={{ width: `${(Math.abs(c.value) / maxAbs) * 100}%`, background: c.id === "interest_income" ? "var(--data)" : color(c) }}
                />
              </span>
              <span className="text-right tabular-nums" style={{ color: tot ? "var(--foreground)" : color(c) }}>
                {valueText(c)}
              </span>
            </div>
          );
        })}
      </div>
    </section>
  );
}
