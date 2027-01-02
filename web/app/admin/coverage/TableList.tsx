"use client";

/**
 * Every table of one report and how it was read, in the report panel. Opened
 * for the question "which tables do we have from this report, and in what
 * state": what is verified, what was read without a second check, what is
 * doubtful, what was corrected by hand, what is printed and not read, and what
 * the report does not hold. `Rows` is pure; `TableList` fetches the bank's list.
 */
import { useEffect, useState } from "react";
import { nf } from "@/app/lib/chart-format";
import type { ReportStatus, SaidEntry, TableEntry, TableLists, TableState } from "@/app/lib/report-dataset";

const STATE: Record<TableState, { mark: string; cls: string; word: string }> = {
  verified: { mark: "✓", cls: "text-positive", word: "verified" },
  read: { mark: "○", cls: "text-muted-foreground", word: "read, part of it without a second check" },
  hand: { mark: "✎", cls: "text-info", word: "completed or corrected by hand" },
  doubtful: { mark: "?", cls: "text-warning", word: "holds doubtful figures" },
  partial: { mark: "◐", cls: "text-warning", word: "some of its rows were not read" },
  own: { mark: "◫", cls: "text-muted-foreground", word: "read under the bank's own column headings" },
  unread: { mark: "×", cls: "text-negative", word: "printed, not read" },
  expected: { mark: "!", cls: "text-negative", word: "expected, not found in the report" },
  none: { mark: "–", cls: "text-faint", word: "the report says there is nothing to give" },
};
const ORDER = ["unread", "expected", "partial", "doubtful", "hand", "own", "read", "verified", "none"] as const;
const MAIN = "Main statements";
const SECTIONS: [string, string[]][] = [
  [MAIN, ["Mali tablolar", "Nazım hesaplar", "Kapsamlı gelir", "Kâr dağıtımı"]],
  ["Financial strength and risk", ["Mali bünye"]],
  ["Notes on assets", ["Aktif dipnotları"]],
  ["Notes on liabilities", ["Pasif dipnotları"]],
  ["Notes on off-balance sheet items", ["Nazım hesap dipnotları"]],
  ["Notes on the income statement", ["Gelir tablosu dipnotları"]],
  ["Risk group", ["Risk grubu"]],
];
const REST = "Other notes the banks print";
const sectionOf = (name: string) => SECTIONS.find(([, names]) => names.includes(name))?.[0] ?? REST;

/** What the text of a report states and no table prints. */
const SAID: Record<string, string> = {
  branches_domestic: "Branches in Türkiye", branches_foreign: "Branches abroad", branches_total: "Branches", personnel: "Staff",
  free_provision: "Free provision, TL thousand",
};
const SAID_STATE: Record<SaidEntry[3], TableState> = { proven: "verified", read: "read", doubtful: "doubtful" };

function Said({ entries }: { entries: SaidEntry[] }) {
  return (
    <table className="mt-5 w-full text-[13px]">
      <thead>
        <tr className="border-b border-border text-left text-[12px] text-faint">
          <th className="pb-1 pr-4 font-normal" colSpan={2}>Figures in the text</th>
          <th className="pb-1 pr-4 text-right font-normal">Figure</th>
          <th className="pb-1 pr-4 text-right font-normal">Year-end before</th>
          <th className="w-12 pb-1 text-right font-normal">Page</th>
        </tr>
      </thead>
      <tbody>
        {entries.map(([item, value, before, verdict, page]) => {
          const s = STATE[SAID_STATE[verdict]];
          const word = verdict === "read" ? "read, without a second check" : verdict === "doubtful" ? "doubtful" : s.word;
          return (
            <tr key={item} className="border-b border-hair align-baseline">
              <td className={`w-5 py-1 text-center font-semibold ${s.cls}`} title={word}><span aria-hidden>{s.mark}</span><span className="sr-only">{word}</span></td>
              <td className="py-1 pr-4 text-foreground">{SAID[item] ?? item}</td>
              <td className="py-1 pr-4 text-right tabular-nums text-foreground">{value === null ? "–" : nf(value, 0)}</td>
              <td className="py-1 pr-4 text-right tabular-nums text-muted-foreground">{before === null ? "–" : nf(before, 0)}</td>
              <td className="py-1 text-right tabular-nums">{page ?? "–"}</td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}

function detail([, state, page, figures, proven, doubtful, , rows = 0]: TableEntry): string {
  if (state === "expected" && page !== null) return "expected; a table like it is kept as printed";
  if (state === "partial") return `${rows} ${rows === 1 ? "row" : "rows"} not read${doubtful ? `, ${doubtful} figures doubtful` : ""}`;
  if (state === "doubtful") return `${doubtful} of ${nf(figures, 0)} figures doubtful`;
  if (state === "read") return `${nf(figures - proven, 0)} of ${nf(figures, 0)} without a second check`;
  if (state === "unread" || state === "expected" || state === "none") return STATE[state].word;
  if (figures === 0) return "printed without figures";
  return `${nf(figures, 0)} ${figures === 1 ? "figure" : "figures"}`;
}

export function Rows({ lists, reportKey }: { lists: TableLists; reportKey: string }) {
  const [only, setOnly] = useState<TableState | null>(null);
  const entries = lists.reports[reportKey] ?? [];
  const count = new Map<TableState, number>();
  for (const [, state] of entries) count.set(state, (count.get(state) ?? 0) + 1);
  const held = new Set(entries.map(([id]) => id));
  const absent = Object.entries(lists.tables).filter(([id]) => !held.has(id)).sort((a, b) => a[1][2] - b[1][2]);
  const place = (id: string) => lists.tables[id] ?? [id, "", 0];
  const shown = entries.filter(([, state]) => !only || state === only);
  return (
    <section className="mt-6" aria-label="Tables of the report">
      <h3 className="text-[15px] font-semibold text-foreground">Tables</h3>
      <div className="mt-2 flex flex-col">
        {ORDER.filter((s) => count.has(s)).map((s) => (
          <button
            key={s}
            type="button"
            aria-pressed={only === s}
            onClick={() => setOnly(only === s ? null : s)}
            className={`flex items-baseline gap-2 rounded-[3px] px-1 py-0.5 text-left text-[13px] hover:bg-muted ${only === s ? "bg-muted" : ""}`}
          >
            <span aria-hidden className={`w-4 text-center font-semibold ${STATE[s].cls}`}>{STATE[s].mark}</span>
            <span className="w-8 text-right tabular-nums text-foreground">{count.get(s)}</span>
            <span className="text-muted-foreground">{STATE[s].word}</span>
          </button>
        ))}
      </div>
      {[...SECTIONS.map(([label]) => label), REST].map((label) => {
        const mine = shown.filter(([id]) => sectionOf(place(id)[1]) === label);
        if (mine.length === 0) return null;
        return (
          <table key={label} className="mt-5 w-full text-[13px]">
            <thead>
              <tr className="border-b border-border text-left text-[12px] text-faint">
                <th className="pb-1 pr-4 font-normal" colSpan={2}>{label}</th>
                <th className="pb-1 pr-4 font-normal">State</th>
                <th className="w-12 pb-1 text-right font-normal">Page</th>
              </tr>
            </thead>
            <tbody>
              {mine.map((t) => (
                <tr key={t[0]} className="border-b border-hair align-baseline">
                  <td className={`w-5 py-1 text-center font-semibold ${STATE[t[1]].cls}`}><span aria-hidden>{STATE[t[1]].mark}</span><span className="sr-only">{STATE[t[1]].word}</span></td>
                  <td className="py-1 pr-4 text-foreground">{place(t[0])[0]}</td>
                  <td className="w-[13rem] py-1 pr-4 text-muted-foreground">{detail(t)}</td>
                  <td className="py-1 text-right tabular-nums">{t[2] ?? "–"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        );
      })}
      {!only && (lists.said[reportKey] ?? []).length > 0 && <Said entries={lists.said[reportKey]} />}
      {absent.length > 0 && !only && (
        <details className="mt-5 text-[13px]">
          <summary className="cursor-pointer text-muted-foreground">{absent.length === 1 ? "1 table of the usual layout is" : `${absent.length} tables of the usual layout are`} not in this report</summary>
          <ul className="mt-1 list-disc space-y-0.5 pl-5 text-muted-foreground">
            {absent.map(([id, [name]]) => <li key={id}>{name}</li>)}
          </ul>
        </details>
      )}
    </section>
  );
}

/** Mounted anew for each report (key), so one fetch on mount is enough. */
export default function TableList({ report }: { report: ReportStatus }) {
  const [lists, setLists] = useState<TableLists | null | undefined>(undefined);
  useEffect(() => {
    let gone = false;
    void (async () => {
      let found: TableLists | null = null;
      try {
        const res = await fetch(`/api/admin/report-tables?bank=${encodeURIComponent(report.bank)}`);
        if (res.ok) found = ((await res.json()) as { lists: TableLists }).lists;
      } catch {
        // shown below as not available
      }
      if (!gone) setLists(found);
    })();
    return () => { gone = true; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  if (lists === undefined) return <p className="mt-6 text-[13px] text-faint">Loading the tables…</p>;
  if (lists === null) return <p className="mt-6 text-[13px] text-muted-foreground">The list of this report&apos;s tables is not available yet.</p>;
  return <Rows lists={lists} reportKey={`${report.period} ${report.kind}`} />;
}
