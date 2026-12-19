"use client";

/**
 * Cross-bank heatmap shell: toggles between the Snapshot grid (banks × metrics
 * at the record quarter) and the Over-time grid (banks × quarters for one
 * metric). Both are scoped to the peer frame chosen upstairs on the scorecard —
 * a grid that ranked a different population than the strips above it would be
 * two answers to the same question.
 */
import { useText } from "@/i18n/use-text";
import { useMemo } from "react";
import type { MetricDef, MetricKey } from "@/app/lib/heatmap";
import type { BoardBank } from "./picks";
import { Segmented } from "@/app/components/ui";
import HeatmapGrid from "./HeatmapGrid";
import HeatmapOverTime, { type PanelCell } from "./HeatmapOverTime";

interface Props {
  metrics: MetricDef[];
  /** The framed banks, in display order. */
  banks: BoardBank[];
  periods: string[];
  /** The FULL panel — filtered to the frame here. */
  panel: PanelCell[];
  period: string;
  /** Tickers picked on the scorecard — pinned to the top of the grid. */
  picks: string[];
  frameLabel: string;
  /** Snapshot or over time, and the over-time metric: held by the board so
   *  both live in the URL. */
  view: ViewKind;
  onView: (v: ViewKind) => void;
  metricKey: MetricKey;
  onMetric: (k: MetricKey) => void;
}

export type ViewKind = "snapshot" | "time";

export default function HeatmapView({
  metrics,
  banks,
  periods,
  panel,
  period,
  picks,
  frameLabel,
  view,
  onView,
  metricKey,
  onMetric,
}: Props) {
  const tx = useText();

  const inFrame = useMemo(() => new Set(banks.map((b) => b.ticker)), [banks]);
  const framedPanel = useMemo(
    () => panel.filter((c) => inFrame.has(c.ticker)),
    [panel, inFrame],
  );

  /** Snapshot rows at the record quarter, raw values only — the grid scores
   *  them itself so the population is always exactly what is on screen. */
  const rows = useMemo(() => {
    const raw = new Map<string, (number | null)[]>();
    for (const c of panel) if (c.period === period) raw.set(c.ticker, c.raw);
    return banks
      .filter((b) => raw.has(b.ticker))
      .map((b) => ({ ...b, raw: raw.get(b.ticker)! }));
  }, [banks, panel, period]);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-x-5 gap-y-2">
        <Segmented<ViewKind>
          aria-label="Grid view"
          className="[&>button]:text-[13px]"
          value={view}
          onChange={onView}
          options={[
            { value: "snapshot", label: "Snapshot" },
            { value: "time", label: "Over time" },
          ]}
        />
        <span className="ml-auto text-[13px] text-muted-foreground">
          {tx(frameLabel)} · {tx(banks.length === 1 ? "1 bank" : "{0} banks", { 0: banks.length })}
        </span>
      </div>

      {view === "snapshot" ? (
        <HeatmapGrid metrics={metrics} rows={rows} picks={picks} />
      ) : (
        <HeatmapOverTime
          metrics={metrics}
          banks={banks}
          periods={periods}
          panel={framedPanel}
          picks={picks}
          metricKey={metricKey}
          onMetric={onMetric}
        />
      )}
    </div>
  );
}
