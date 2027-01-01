"use client";

/**
 * Report tables: every BRSA report whose statements and footnotes the PDF
 * reader took, one cell a report. Answers what the lane matrix below cannot:
 * which reports do we pull, which were read right, which hold doubtful
 * figures, which were completed by hand, and which are missing.
 *
 * ReportGrid and ReportDetail are pure, so they can be tested without a page.
 */
import { useCallback, useEffect, useMemo, useState } from "react";
import { Button, Segmented } from "@/app/components/ui";
import { ScrollX } from "@/app/components/ui/scroll-x";
import { nf } from "@/app/lib/chart-format";
import {
  reportReasons,
  reportTotals,
  type ReportDatasetStatus,
  type ReportKind,
  type ReportState,
  type ReportStatus,
} from "@/app/lib/report-dataset";

const CELL: Record<ReportState, { cls: string; word: string }> = {
  clean: { cls: "bg-positive/15 text-positive", word: "nothing doubtful" },
  hand: { cls: "bg-info/15 text-info", word: "nothing doubtful, part of it completed by hand" },
  doubts: { cls: "bg-warning/15 text-warning", word: "some doubtful figures" },
  check: { cls: "bg-negative/15 text-negative", word: "needs a look" },
  unread: { cls: "bg-negative/15 text-negative", word: "not read" },
};
const KINDS = [
  { value: "unconsolidated" as const, label: "Solo" },
  { value: "consolidated" as const, label: "Consolidated" },
];
const SOURCE: Record<string, string> = {
  r2: "our PDF archive",
  bddk: "the BDDK registry",
  bank: "the bank's own site, because the registry does not deliver it",
  archive: "the Banks Association's report archive (the bank's own file), because the registry's file cannot be read",
};

/** ✓, ✎, the number of tables in doubt, ! or ×. */
function glyph(r: ReportStatus): string {
  if (r.state === "unread") return "×";
  if (r.state === "doubts") return String(r.tables_in_doubt);
  return { clean: "✓", hand: "✎", check: "!" }[r.state];
}

export function ReportGrid({ reports, chosen, onOpen }: { reports: ReportStatus[]; chosen: ReportStatus | null; onOpen: (r: ReportStatus) => void }) {
  const banks = [...new Set(reports.map((r) => r.bank))].sort();
  const periods = [...new Set(reports.map((r) => r.period))].sort();
  const byKey = new Map(reports.map((r) => [`${r.bank}|${r.period}`, r]));
  return (
    <ScrollX label="Report tables by bank and quarter, scrolls horizontally">
      <table className="w-full border-collapse text-[12px]">
        <thead>
          <tr className="border-b border-foreground">
            <th className="sticky left-0 z-10 bg-card pb-1 pr-3 text-left text-[12px] font-normal text-faint">Bank</th>
            {periods.map((p) => (
              <th key={p} className="px-0.5 pb-1 text-center text-[11px] font-normal tabular-nums text-faint">
                {p.endsWith("Q1") || p === periods[0] ? <span className="block text-foreground">{p.slice(0, 4)}</span> : <span className="block">&nbsp;</span>}
                {p.slice(4)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {banks.map((bank) => (
            <tr key={bank} className="border-t border-hair">
              <th scope="row" className="sticky left-0 z-10 whitespace-nowrap bg-card py-1 pr-3 text-left font-medium text-foreground">{bank}</th>
              {periods.map((p) => {
                const r = byKey.get(`${bank}|${p}`);
                if (!r) return <td key={p} className="text-center text-faint"><span aria-hidden>·</span></td>;
                const open = chosen === r;
                return (
                  <td key={p} className="px-px py-px text-center">
                    <button
                      type="button"
                      onClick={() => onOpen(r)}
                      aria-pressed={open}
                      title={`${bank} ${p}: ${CELL[r.state].word}`}
                      className={`inline-flex h-6 w-7 items-center justify-center rounded-[3px] text-[12px] font-semibold tabular-nums ${CELL[r.state].cls} ${open ? "outline-2 outline-foreground" : ""}`}
                    >
                      <span aria-hidden>{glyph(r)}</span>
                      <span className="sr-only">{CELL[r.state].word}</span>
                    </button>
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </ScrollX>
  );
}

const title = (r: ReportStatus) => `${r.bank} ${r.period} ${r.kind === "consolidated" ? "consolidated" : "solo"}`;
const count = (v: number) => nf(v, 0);
const share = (part: number, whole: number) => (whole ? `${nf((100 * part) / whole, 1)}%` : "–");

export function ReportDetail({ report: r, tables }: { report: ReportStatus; tables: Record<string, string> }) {
  if (r.state === "unread") return <p className="text-[13px] text-muted-foreground">Not read: {r.reason}</p>;
  const notes = [
    ...reportReasons({ ...r, doubtful: 0 }, tables),
    ...(r.by_eye ? [`${count(r.by_eye)} figures read or settled by eye`] : []),
    ...(r.drawn_pages ? [`${r.drawn_pages} pages hold their tables as pictures, read by the shape of the letters`] : []),
    `PDF from ${SOURCE[r.source] ?? r.source}`,
  ];
  return (
    <div>
      <p className="text-[13px] text-muted-foreground">{count(r.figures)} figures in {r.tables} tables</p>
      <dl className="mt-2 text-[13px] tabular-nums">
        {([["Confirmed by a second check", r.proven], ["Read, no second check possible", r.read], ["Doubtful", r.doubtful]] as const).map(([label, n]) => (
          <div key={label} className="flex justify-between gap-4 border-b border-hair py-1">
            <dt className="text-muted-foreground">{label}</dt>
            <dd className="text-foreground">{count(n)} <span className="inline-block w-12 text-right text-muted-foreground">{share(n, r.figures)}</span></dd>
          </div>
        ))}
      </dl>
      <ul className="mt-3 list-disc space-y-0.5 pl-5 text-[13px] text-muted-foreground">
        {notes.map((n) => <li key={n}>{n}</li>)}
      </ul>
      {r.doubts.length > 0 && (
        <table className="mt-4 w-full text-[13px]">
          <thead>
            <tr className="border-b border-border text-left text-[12px] text-faint">
              <th className="pb-1 pr-6 font-normal">Tables with doubtful figures</th>
              <th className="pb-1 pr-6 text-right font-normal">Figures</th>
              <th className="pb-1 text-right font-normal">PDF page</th>
            </tr>
          </thead>
          <tbody>
            {r.doubts.map(([id, n, page]) => (
              <tr key={id} className="border-b border-hair">
                <td className="py-1 pr-6 text-foreground">{tables[id] ?? id}</td>
                <td className="py-1 pr-6 text-right tabular-nums">{n}</td>
                <td className="py-1 text-right tabular-nums">{page}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {r.tables_in_doubt > r.doubts.length && (
        <p className="mt-1 text-[12px] text-faint">and {r.tables_in_doubt - r.doubts.length} more tables with fewer</p>
      )}
    </div>
  );
}

/** Opens over the page like the lane matrix's drawer, so that nothing below the grid moves. */
function ReportDrawer({ report, tables, onClose }: { report: ReportStatus; tables: Record<string, string>; onClose: () => void }) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  return (
    <div className="fixed inset-0 z-50 flex justify-end" role="dialog" aria-modal="true" aria-label={title(report)}>
      <button type="button" aria-label="Close" className="absolute inset-0 bg-black/40" onClick={onClose} />
      <div className="relative flex h-full w-full max-w-md flex-col overflow-y-auto border-l border-border bg-background shadow-xl">
        <div className="flex items-start justify-between gap-3 border-b border-border p-4">
          <div className="min-w-0">
            <p className="text-sm font-semibold text-foreground">{title(report)}</p>
            <p className="text-[13px] text-muted-foreground">{CELL[report.state].word}</p>
          </div>
          <Button variant="ghost" size="icon" onClick={onClose} aria-label="Close drawer">✕</Button>
        </div>
        <div className="p-4"><ReportDetail report={report} tables={tables} /></div>
      </div>
    </div>
  );
}

export default function ReportTables({ dataset }: { dataset: ReportDatasetStatus }) {
  const [kind, setKind] = useState<ReportKind>("unconsolidated");
  const [chosen, setChosen] = useState<ReportStatus | null>(null);
  const close = useCallback(() => setChosen(null), []);
  const shown = useMemo(() => dataset.reports.filter((r) => r.kind === kind), [dataset.reports, kind]);
  const t = useMemo(() => reportTotals(dataset.reports), [dataset.reports]);
  const look = useMemo(() => dataset.reports.filter((r) => r.state === "check" || r.state === "unread"), [dataset.reports]);
  return (
    <div>
      <p className="max-w-[90ch] text-[14px] leading-relaxed text-muted-foreground">
        {count(t.reports - t.unread)} of {count(t.reports)} reports are read. {count(t.clean + t.hand)} hold no doubtful figure,{" "}
        {count(t.doubts)} hold a few, {count(t.check)} need a look and {count(t.unread)} could not be read.
        Of {count(t.figures)} figures {share(t.proven, t.figures)} are confirmed by a second check, {share(t.read, t.figures)} are
        read without one and {share(t.doubtful, t.figures)} are doubtful.
      </p>
      <div className="mb-3 mt-4 flex flex-wrap items-center gap-x-5 gap-y-2">
        <Segmented options={KINDS} value={kind} onChange={setKind} aria-label="Report basis" />
        <p className="text-[12px] text-muted-foreground">
          ✓ nothing doubtful · ✎ completed by hand · a number: tables with doubtful figures · ! needs a look · × not read · dot: no report
        </p>
      </div>
      <ReportGrid reports={shown} chosen={chosen} onOpen={setChosen} />
      <h3 className="mt-6 text-[15px] font-semibold text-foreground">Need a look</h3>
      {look.length === 0 ? (
        <p className="mt-1 text-[13px] text-muted-foreground">None.</p>
      ) : (
        <ul className="mt-1 text-[13px]">
          {look.map((r) => (
            <li key={title(r)} className="flex flex-wrap gap-x-4 border-b border-hair py-1">
              <button type="button" onClick={() => setChosen(r)} className="w-[15rem] shrink-0 text-left font-medium text-primary hover:underline">{title(r)}</button>
              <span className="text-muted-foreground">{reportReasons(r, dataset.tables).join("; ")}</span>
            </li>
          ))}
        </ul>
      )}
      {chosen && <ReportDrawer report={chosen} tables={dataset.tables} onClose={close} />}
    </div>
  );
}
