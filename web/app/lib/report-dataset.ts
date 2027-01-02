/**
 * What the report dataset holds: every BRSA report with its statements and
 * footnotes read from the PDF (docs/AUDIT_REPORT_TABLES.md), and for each
 * report whether it was read right. `build-report-dataset.yml` writes this one
 * object next to the dataset in R2; no database is involved.
 */
import { getCorpusBucket } from "./document-corpus";

export const STATUS_KEY = "state/report-tables/status.json";

export const REPORT_STATES = ["clean", "hand", "doubts", "check", "unread"] as const;
export type ReportState = (typeof REPORT_STATES)[number];
export type ReportKind = "unconsolidated" | "consolidated";

export type ReadReport = {
  bank: string;
  period: string;
  kind: ReportKind;
  state: Exclude<ReportState, "unread">;
  /** Where the bank's file came from: "r2", "bddk" (the registry), "bank" (its site) or "archive" (the Banks Association's report archive). */
  source: string;
  tables: number;
  /** The median of the bank's reports for the same kind of quarter. */
  usual_tables: number;
  figures: number;
  proven: number;
  read: number;
  doubtful: number;
  /** Figures a person's eye read or settled. */
  by_eye: number;
  /** Pages whose tables are pictures, read by the shape of their letters. */
  drawn_pages: number;
  /** Main statements without a figure: [table id, "current" | "prior"]. */
  missing: [string, string][];
  /** Rows of main statements that nearly every report has and this one lacks: [table id, row name]. Not in files before 2027-01-02. */
  lost?: [string, string][];
  /** The same for notes whose rows are set by law: own funds, liquidity, funding, leverage. */
  lost_rows?: [string, string][];
  /** Notes the report prints and the reader did not take: [table id, PDF page]. Not in files before 2027-01-02, like the next. */
  unread_tables?: [string, number][];
  /** Notes the bank's other reports or its peers print and nothing of which is found in this one. */
  lost_tables?: [string, number | null][];
  tables_in_doubt: number;
  /** The tables with the most doubtful figures: [table id, figures, first PDF page]. */
  doubts: [string, number, number][];
};
export type UnreadReport = { bank: string; period: string; kind: ReportKind; state: "unread"; reason: string };
export type ReportStatus = ReadReport | UnreadReport;

export type ReportDatasetStatus = {
  builtAt: string | null;
  readerVersion: string | null;
  /** Table id to its Turkish name. */
  tables: Record<string, string>;
  reports: ReportStatus[];
};

export type ReportDatasetResult =
  | { status: "ready"; dataset: ReportDatasetStatus }
  | { status: "not_connected" | "not_built" | "unavailable" };

const isRecord = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);
const isCount = (v: unknown): v is number => typeof v === "number" && Number.isSafeInteger(v) && v >= 0;
const COUNTS = ["tables", "usual_tables", "figures", "proven", "read", "doubtful", "by_eye", "drawn_pages", "tables_in_doubt"] as const;

function parseReport(v: unknown): ReportStatus {
  if (!isRecord(v) || typeof v.bank !== "string" || !/^\d{4}Q[1-4]$/.test(String(v.period))
      || (v.kind !== "unconsolidated" && v.kind !== "consolidated")) throw new Error("Invalid report status");
  if (v.state === "unread") {
    return { bank: v.bank, period: String(v.period), kind: v.kind, state: "unread", reason: String(v.reason ?? "") };
  }
  if (!REPORT_STATES.includes(v.state as ReportState) || COUNTS.some((k) => !isCount(v[k]))
      || !Array.isArray(v.missing) || !Array.isArray(v.doubts) || [v.lost, v.lost_rows, v.unread_tables, v.lost_tables].some((x) => x !== undefined && !Array.isArray(x))) throw new Error("Invalid report status");
  return v as unknown as ReadReport;
}

export function parseReportDataset(value: unknown): ReportDatasetStatus {
  if (!isRecord(value) || value.schema !== "report-dataset-status-1" || !Array.isArray(value.filings) || !isRecord(value.tables)) {
    throw new Error("Invalid report dataset status");
  }
  return {
    builtAt: typeof value.built_at === "string" ? value.built_at : null,
    readerVersion: typeof value.reader_version === "string" ? value.reader_version : null,
    tables: value.tables as Record<string, string>,
    reports: value.filings.map(parseReport),
  };
}

export async function getReportDataset(): Promise<ReportDatasetResult> {
  const bucket = await getCorpusBucket();
  if (!bucket) return { status: "not_connected" };
  try {
    const object = await bucket.get(STATUS_KEY);
    if (!object) return { status: "not_built" };
    if (object.size > 4_000_000) throw new Error("Oversized report dataset status");
    return { status: "ready", dataset: parseReportDataset(await object.json()) };
  } catch {
    return { status: "unavailable" };
  }
}

export type ReportTotals = Record<ReportState, number> & { reports: number; figures: number; proven: number; read: number; doubtful: number };

export function reportTotals(reports: ReportStatus[]): ReportTotals {
  const out: ReportTotals = { clean: 0, hand: 0, doubts: 0, check: 0, unread: 0, reports: reports.length, figures: 0, proven: 0, read: 0, doubtful: 0 };
  for (const r of reports) {
    out[r.state] += 1;
    if (r.state === "unread") continue;
    for (const k of ["figures", "proven", "read", "doubtful"] as const) out[k] += r[k];
  }
  return out;
}

/** Why a report needs a look, in words; empty when it does not. */
export function reportReasons(r: ReportStatus, tables: Record<string, string>): string[] {
  if (r.state === "unread") return [r.reason || "no table could be read"];
  const out = r.missing.map(([t, p]) => `${tables[t] ?? t}: ${p} period not read`);
  for (const [t, name] of r.lost ?? []) out.push(`${tables[t] ?? t}: row "${name}" not read`);
  for (const t of new Set((r.lost_rows ?? []).map(([id]) => id))) {
    const names = (r.lost_rows ?? []).filter(([id]) => id === t).map(([, name]) => `"${name}"`);
    out.push(`${tables[t] ?? t}: ${names.length === 1 ? `row ${names[0]}` : `${names.length} rows, such as ${names[0]},`} not read`);
  }
  for (const [t, page] of r.unread_tables ?? []) out.push(`${tables[t] ?? t}: printed on PDF page ${page}, not read`);
  for (const [t] of r.lost_tables ?? []) out.push(`${tables[t] ?? t}: expected, not found in the report`);
  if (r.tables < 0.7 * r.usual_tables) out.push(`${r.tables} tables read, usually ${r.usual_tables}`);
  if (r.doubtful) out.push(`${r.doubtful} doubtful figures in ${r.tables_in_doubt} ${r.tables_in_doubt === 1 ? "table" : "tables"}`);
  return out;
}

/** How one table of one report was read; docs in src/audit_reports/note_table_status.py. */
export const TABLE_STATES = ["verified", "read", "hand", "doubtful", "partial", "own", "unread", "expected", "none"] as const;
export type TableState = (typeof TABLE_STATES)[number];
/** [table id, state, first PDF page, figures, proven, doubtful, by eye, rows not read] */
export type TableEntry = [string, TableState, number | null, number, number, number, number, number?];
export type TableLists = {
  bank: string;
  /** Table id to [Turkish name, section, place in the layout]: what the bank's group usually prints and what this bank does. */
  tables: Record<string, [string, string, number]>;
  /** "2026Q3 unconsolidated" to the tables of that report; a table that is not listed is not in the report. */
  reports: Record<string, TableEntry[]>;
  /** Figures the report states in its text and in no table: [item, value, the year-end before, verdict, page]. */
  said: Record<string, SaidEntry[]>;
};
export type SaidEntry = [string, number | null, number | null, "proven" | "read" | "doubtful", number | null];

export function parseTableLists(value: unknown): TableLists {
  if (!isRecord(value) || value.schema !== "report-tables-1" || typeof value.bank !== "string" || !isRecord(value.tables) || !isRecord(value.reports)
      || Object.values(value.tables).some((t) => !Array.isArray(t) || t.length !== 3)
      || Object.values(value.reports).some((r) => !Array.isArray(r) || r.some((t) => !Array.isArray(t) || !TABLE_STATES.includes(t[1])))) {
    throw new Error("Invalid table lists");
  }
  return { bank: value.bank, tables: value.tables as TableLists["tables"], reports: value.reports as TableLists["reports"],
    said: (isRecord(value.said) ? value.said : {}) as TableLists["said"] };
}

export async function getTableLists(bank: string): Promise<TableLists | null> {
  const bucket = await getCorpusBucket();
  if (!bucket) return null;
  try {
    const object = await bucket.get(`state/report-tables/tables/${bank}.json`);
    return object && object.size <= 2_000_000 ? parseTableLists(await object.json()) : null;
  } catch {
    return null;
  }
}
