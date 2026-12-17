import type { ReactNode } from "react";
import type { Locale } from "@/app/lib/findings";
import x from "@/app/economy/economy-body.module.css";

/**
 * Small pieces the economy report bodies share: a plain figure table, the
 * collapsed "full table" block, and conversions between the bar-row shape
 * the data libs return and the series shape TimeSeriesChart draws.
 */

/** A figure with the locale's digit grouping and decimal mark and a true minus; null prints a dash. */
export function num(v: number | null | undefined, dp: number, l: Locale): string {
  if (v == null || !Number.isFinite(v)) return "—";
  const a = Math.abs(v);
  const s = a.toLocaleString(l === "tr" ? "tr-TR" : "en-GB", { minimumFractionDigits: dp, maximumFractionDigits: dp });
  const sign = v < 0 && Number(a.toFixed(dp)) !== 0 ? "−" : "";
  return sign + s;
}

/** "2026-Q3" → "2026-Ç3" in Turkish. */
export const qLabel = (q: string, l: Locale) => (l === "tr" ? q.replace("-Q", "-Ç") : q);

/** A quarter label "2026-Q3" → the quarter's first day, the date TimeSeriesChart keys on. */
const quarterDate = (q: string) => {
  const m = /^(\d{4})-Q([1-4])$/.exec(q);
  return m ? `${m[1]}-${String((Number(m[2]) - 1) * 3 + 1).padStart(2, "0")}-01` : null;
};

/** One key of quarterly bar rows ({x: "2026-Q3", key: value}) as a dated series. */
export function barSeries(rows: readonly Record<string, number | string | null | undefined>[], key: string) {
  return rows.flatMap((r) => {
    const d = quarterDate(String(r.x)), v = r[key];
    return d != null && typeof v === "number" && Number.isFinite(v) ? [{ period_date: d, value: v }] : [];
  });
}

/** Context grey and page ink as fill pairs, for a residual bar or an overlay line. */
export const CONTEXT_FILL = { light: "#A9B0BC", dark: "#4B5263" };
export const INK_LINE = { light: "#10131A", dark: "#E8EAF0" };

/** A grid of figures: periods across, labelled rows down; a key row is set bold. */
export function FigureTable({ corner, cols, rows, dp = 1, l }: {
  corner?: string;
  cols: string[];
  rows: { label: string; values: (number | null)[]; indent?: boolean; key?: boolean }[];
  dp?: number;
  l: Locale;
}) {
  return (
    <div className="overflow-x-auto">
      <table className={x.table}>
        <thead><tr><th scope="col">{corner ?? ""}</th>{cols.map((c) => <th key={c} scope="col">{c}</th>)}</tr></thead>
        <tbody>{rows.map((r) => (
          <tr key={r.label} data-key={r.key ? "true" : undefined} data-indent={r.indent ? "true" : undefined}>
            <th scope="row">{r.label}</th>
            {r.values.map((v, i) => <td key={i}>{num(v, dp, l)}</td>)}
          </tr>
        ))}</tbody>
      </table>
    </div>
  );
}

/** A full table kept out of the reading line: closed until asked for. */
export function FullTable({ summary, label, children }: { summary: string; label?: string; children: ReactNode }) {
  return (
    <section className={x.history} aria-label={label ?? summary}>
      <details>
        <summary>{summary}</summary>
        <div>{children}</div>
      </details>
    </section>
  );
}
