"use client";

/**
 * The province map: one measure at a time, 81 provinces in five quantile
 * classes of the data hue, a readout that holds the hovered province (or the
 * national figure at rest) beside the map rather than over it, and the
 * highest and lowest provinces listed under it with their values.
 */
import { useMemo, useState } from "react";
import { useText } from "@/i18n/use-text";
import { nf } from "@/app/lib/chart-format";
import { cn } from "@/app/lib/cn";
import { Segmented } from "@/app/components/ui";
import {
  MEASURE_SPECS,
  REGION_GROUPS,
  REGION_GROUP_LABELS,
  REGION_MEASURES,
  classOf,
  nationalValue,
  provinceValues,
  quantileBreaks,
  type ProvinceRow,
  type RegionGroup,
  type RegionMeasure,
} from "@/app/lib/regions";
import { MAP_VIEWBOX, PROVINCE_SHAPES } from "./province-shapes";

// Five steps of the data hue; the lightest still clears the white page.
const CLASS_OPACITY = [0.14, 0.32, 0.52, 0.74, 0.96];
// Title-case Turkish names from the map file; BDDK prints them in capitals.
const SHAPE_NAMES = new Map(PROVINCE_SHAPES.map((p) => [p.code, p.name]));

export interface GroupData {
  rows: ProvinceRow[];
  prior: ProvinceRow[];
}

const PER_PERSON: ReadonlySet<RegionMeasure> = new Set(["loans_pc", "deposits_pc", "people_per_branch"]);

export function RegionMap({
  data,
  quarter,
  populationNote,
}: {
  data: Record<RegionGroup, GroupData>;
  quarter: string;
  /** Shown under per-person measures when BDDK's population base breaks in this quarter. */
  populationNote?: string;
}) {
  const tx = useText();
  const locale = tx.locale === "tr" ? "tr-TR" : "en-US";
  const [measure, setMeasure] = useState<RegionMeasure>("loan_deposit");
  const [group, setGroup] = useState<RegionGroup>("sector");
  const [hover, setHover] = useState<string | null>(null);

  const thousands = (v: number) => (tx.locale === "tr" ? `₺${nf(v / 1000, 0, locale)} bin` : `₺${nf(v / 1000, 0, locale)}k`);
  const spec = MEASURE_SPECS[measure];
  const { rows, prior } = data[group];

  const fmt = (v: number | null, d = spec.decimals) => {
    if (v == null || !Number.isFinite(v)) return "—";
    const n = nf(v, d, locale);
    if (spec.unit === "%") return tx.locale === "tr" ? `%${n}` : `${n}%`;
    if (spec.unit === "₺") return `₺${n}`;
    return n;
  };

  // Legend edges sit under 64px swatches: lira in thousands so they never run together.
  const fmtEdge = (v: number | null) =>
    v != null && Number.isFinite(v) && spec.unit === "₺" ? thousands(v) : fmt(v);

  const values = useMemo(
    () => provinceValues(measure, rows, prior).map((v) => ({ ...v, name: SHAPE_NAMES.get(v.code) ?? v.name })),
    [measure, rows, prior],
  );
  const byCode = useMemo(() => new Map(values.map((v) => [v.code, v])), [values]);
  const breaks = useMemo(() => quantileBreaks(values.map((v) => v.value)), [values]);
  const national = useMemo(() => nationalValue(measure, rows, prior), [measure, rows, prior]);
  const ranked = useMemo(
    () => values.filter((v) => v.value != null).sort((a, b) => (b.value as number) - (a.value as number)),
    [values],
  );
  const rankOf = useMemo(() => new Map(ranked.map((v, i) => [v.code, i + 1])), [ranked]);
  const nationals = useMemo(
    () => Object.fromEntries(REGION_MEASURES.map((m) => [m, nationalValue(m, rows, prior)])) as Record<RegionMeasure, number | null>,
    [rows, prior],
  );

  const hovered = hover ? byCode.get(hover) : null;
  const lo = ranked.at(-1)?.value ?? null;
  const hi = ranked[0]?.value ?? null;
  const refInRange = spec.reference && lo != null && hi != null && spec.reference.value > lo && spec.reference.value < hi;
  const refClass = refInRange ? classOf(spec.reference!.value, breaks) : null;
  const groupHasData = values.some((v) => v.value != null);

  return (
    <div className="grid gap-6 lg:grid-cols-[15rem_minmax(0,1fr)]">
      {/* measures, each with the national figure, so the list itself is a reading */}
      <div>
        <h3 className="mb-2 text-[13px] font-semibold text-muted-foreground">{tx("Measure")}</h3>
        <ul className="divide-y divide-hair border-y border-hair" aria-label={tx("Measure")}>
          {REGION_MEASURES.map((m) => {
            const active = m === measure;
            const s = MEASURE_SPECS[m];
            const v = nationals[m];
            const shown =
              v == null
                ? "—"
                : s.unit === "%"
                  ? tx.locale === "tr" ? `%${nf(v, s.decimals, locale)}` : `${nf(v, s.decimals, locale)}%`
                  : s.unit === "₺" ? thousands(v) : nf(v, 0, locale);
            return (
              <li key={m}>
                <button
                  type="button"
                  aria-pressed={active}
                  onClick={() => setMeasure(m)}
                  className={cn(
                    "flex w-full items-baseline justify-between gap-3 px-2 py-2 text-left text-[14px] transition-colors",
                    active ? "bg-primary/10 font-semibold text-primary" : "text-foreground hover:bg-accent",
                  )}
                >
                  <span>{tx(s.label)}</span>
                  <span className={cn("tabular-nums text-[13px]", active ? "text-primary" : "text-muted-foreground")}>{shown}</span>
                </button>
              </li>
            );
          })}
        </ul>
        <p className="mt-2 text-[13px] leading-snug text-muted-foreground">
          {tx("Figures beside each measure are national, {0}.", { 0: tx(REGION_GROUP_LABELS[group]).toLowerCase() })}
        </p>
      </div>

      <div className="min-w-0">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="text-[17px] font-semibold text-foreground">
              {tx("{0} by province, {1}", { 0: tx(spec.label), 1: quarter })}
            </h3>
            <p className="mt-0.5 max-w-[46rem] text-[13px] leading-snug text-muted-foreground">{tx(spec.definition)}</p>
            {populationNote && PER_PERSON.has(measure) && (
              <p className="mt-1.5 max-w-[46rem] border-l-2 border-[var(--data)] pl-2 text-[13px] leading-snug text-foreground">
                {populationNote}
              </p>
            )}
          </div>
          <Segmented
            aria-label="Bank group"
            options={REGION_GROUPS.map((g) => ({ value: g, label: REGION_GROUP_LABELS[g] }))}
            value={group}
            onChange={setGroup}
            className="flex-wrap"
          />
        </div>

        <div className="mt-3 grid gap-4 xl:grid-cols-[minmax(0,1fr)_14rem]">
          <svg
            viewBox={MAP_VIEWBOX}
            role="img"
            aria-label={tx("{0} by province, {1}", { 0: tx(spec.label), 1: quarter })}
            className="h-auto w-full"
            onMouseLeave={() => setHover(null)}
          >
            {PROVINCE_SHAPES.map((p) => {
              const v = byCode.get(p.code)?.value ?? null;
              const k = classOf(v, breaks);
              const isHover = hover === p.code;
              return (
                <path
                  key={p.code}
                  d={p.d}
                  fill={k == null ? "var(--muted)" : "var(--data)"}
                  fillOpacity={k == null ? 1 : CLASS_OPACITY[k]}
                  stroke={isHover ? "var(--foreground)" : "var(--card)"}
                  strokeWidth={isHover ? 1.6 : 0.7}
                  strokeLinejoin="round"
                  onMouseEnter={() => setHover(p.code)}
                  onClick={() => setHover(p.code)}
                  onFocus={() => setHover(p.code)}
                  tabIndex={0}
                  aria-label={`${p.name}: ${fmt(v)}`}
                  className="cursor-default outline-none"
                >
                  <title>{`${p.name}: ${fmt(v)}`}</title>
                </path>
              );
            })}
            {/* the hovered outline drawn last so its stroke sits on top */}
            {hover && (() => {
              const p = PROVINCE_SHAPES.find((s) => s.code === hover);
              return p ? <path d={p.d} fill="none" stroke="var(--foreground)" strokeWidth={1.6} pointerEvents="none" /> : null;
            })()}
          </svg>

          {/* readout rail: the hovered province, else the national figure */}
          <div className="border-t-2 border-t-foreground pt-2 xl:self-start" aria-live="polite">
            <div className="text-[13px] font-semibold text-muted-foreground">
              {hovered ? hovered.name : tx("Türkiye")}
            </div>
            <div className="mt-1 text-[30px] font-semibold leading-none tabular-nums text-data">
              {fmt(hovered ? hovered.value : national)}
            </div>
            <div className="mt-2 text-[13px] leading-snug text-muted-foreground">
              {hovered
                ? hovered.value == null
                  ? tx("Not published for this group.")
                  : tx("{0} of {1} provinces · Türkiye {2}", { 0: String(rankOf.get(hovered.code)), 1: String(ranked.length), 2: fmt(national) })
                : groupHasData
                  ? tx("Point at or tap a province for its figure and rank.")
                  : tx("Not published for this group.")}
            </div>
          </div>
        </div>

        {/* legend: the five classes with their edges, and the reference where it falls */}
        {breaks.length > 0 && (
          <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-2 text-[13px] text-muted-foreground">
            <div className="flex items-center" aria-label={tx("Legend")}>
              {CLASS_OPACITY.map((o, i) => (
                <div key={i} className="flex flex-col items-start">
                  <span
                    className={cn("block h-2.5 w-16", refClass === i && "outline outline-1 outline-foreground")}
                    style={{ background: "var(--data)", opacity: o }}
                  />
                  <span className="mt-1 h-4 tabular-nums">{i === 0 ? fmtEdge(lo) : fmtEdge(breaks[i - 1])}</span>
                </div>
              ))}
              <div className="flex flex-col items-start">
                <span className="block h-2.5 w-0" />
                <span className="mt-1 h-4 tabular-nums">{fmtEdge(hi)}</span>
              </div>
            </div>
            <span>{tx("Five equal-count groups of provinces.")}</span>
            {refInRange && <span>{tx("Outlined: the group holding {0}.", { 0: tx(spec.reference!.label) })}</span>}
            <span className="inline-flex items-center gap-1.5">
              <span className="inline-block h-2.5 w-3.5" style={{ background: "var(--muted)" }} />
              {tx("Not published")}
            </span>
          </div>
        )}

        {/* the ends of the ranking, with values */}
        {ranked.length >= 10 && (
          <div className="mt-5 grid gap-5 sm:grid-cols-2">
            {[
              { title: "Highest", list: ranked.slice(0, 5), offset: 0 },
              { title: "Lowest", list: ranked.slice(-5).reverse(), offset: -1 },
            ].map((col) => (
              <div key={col.title}>
                <h4 className="border-b border-foreground pb-1 text-[13px] font-semibold text-muted-foreground">{tx(col.title)}</h4>
                <ol className="divide-y divide-hair">
                  {col.list.map((v) => (
                    <li
                      key={v.code}
                      className="flex items-baseline justify-between gap-3 py-1.5 text-[14px]"
                      onMouseEnter={() => setHover(v.code)}
                      onMouseLeave={() => setHover(null)}
                    >
                      <span>
                        <span className="mr-2 inline-block w-6 tabular-nums text-muted-foreground">{rankOf.get(v.code)}</span>
                        {v.name}
                      </span>
                      <span className="tabular-nums text-foreground">{fmt(v.value)}</span>
                    </li>
                  ))}
                </ol>
              </div>
            ))}
          </div>
        )}

        <details className="mt-5 text-[14px]">
          <summary className="cursor-pointer text-primary">{tx("All 81 provinces")}</summary>
          <table className="mt-2 w-full max-w-[36rem] text-[13px]">
            <thead>
              <tr className="border-b border-foreground text-left text-muted-foreground">
                <th className="py-1 pr-2 font-semibold">#</th>
                <th className="py-1 pr-2 font-semibold">{tx("Province")}</th>
                <th className="py-1 text-right font-semibold">{tx(spec.label)}</th>
              </tr>
            </thead>
            <tbody>
              {[...ranked, ...values.filter((v) => v.value == null)].map((v) => (
                <tr key={v.code} className="border-b border-hair">
                  <td className="py-1 pr-2 tabular-nums text-muted-foreground">{rankOf.get(v.code) ?? "—"}</td>
                  <td className="py-1 pr-2">{v.name}</td>
                  <td className="py-1 text-right tabular-nums">{fmt(v.value)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </details>
      </div>
    </div>
  );
}
