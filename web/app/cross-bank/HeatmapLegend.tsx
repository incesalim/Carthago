"use client";

/**
 * Colour key for the cross-bank heatmaps. Draws the same five `scoreToTile`
 * steps the cells use, so the legend can never drift from the encoding.
 *  - "directional" — red→green worse/better quintiles (most ratio metrics).
 *  - "neutral"     — ultramarine low→high quintiles for metrics with no
 *                    better side (size, mix, yields); labelled as such.
 *  - "both"        — the snapshot grid mixes directional + neutral columns.
 * Always ends with the hatched "no data" chip the empty cells wear.
 */
import { useText } from "@/i18n/use-text";
import { NO_DATA_FILL, scoreToTile } from "@/app/lib/heatmap-normalize";

type Mode = "directional" | "neutral" | "both";

/** Mid-points of the five quintiles. */
const STEPS = [0.1, 0.3, 0.5, 0.7, 0.9];

function Ramp({ neutral }: { neutral?: boolean }) {
  return (
    <span className="flex gap-[2px]" aria-hidden>
      {STEPS.map((s) => (
        <span
          key={s}
          style={{ background: scoreToTile(s, neutral)!.bg }}
          className="h-3 w-[22px] rounded-[2px]"
        />
      ))}
    </span>
  );
}

export default function HeatmapLegend({
  mode,
  worse = "Worse",
  better = "Better",
}: {
  mode: Mode;
  /** End labels of the directional ramp — the over-time grid's "own history"
   *  scale reads "its worst" / "its best" instead. */
  worse?: string;
  better?: string;
}) {
  const tx = useText();
  return (
    <div className="flex flex-wrap items-center gap-x-5 gap-y-1.5 text-[12.5px] text-muted-foreground">
      {(mode === "directional" || mode === "both") && (
        <span className="flex items-center gap-2">
          <span>{tx(worse)}</span>
          <Ramp />
          <span>{tx(better)}</span>
        </span>
      )}
      {(mode === "neutral" || mode === "both") && (
        <span
          className="flex items-center gap-2"
          title={tx("For these metrics a higher value is neither better nor worse, so blue only shows low to high.")}
        >
          {/* Say why it is blue, so nobody has to ask (Salim, 2026-12-19). */}
          <span className="font-medium text-foreground">{tx("No better side:")}</span>
          <span>{tx("Lower")}</span>
          <Ramp neutral />
          <span>{tx("Higher")}</span>
        </span>
      )}
      <span className="flex items-center gap-2">
        <span
          aria-hidden
          className="h-3 w-[22px] rounded-[2px] border border-hair"
          style={{ background: NO_DATA_FILL }}
        />
        <span>{tx("No data")}</span>
      </span>
    </div>
  );
}
