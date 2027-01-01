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
      || !Array.isArray(v.missing) || !Array.isArray(v.doubts) || (v.lost !== undefined && !Array.isArray(v.lost))) throw new Error("Invalid report status");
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
  if (r.tables < 0.7 * r.usual_tables) out.push(`${r.tables} tables read, usually ${r.usual_tables}`);
  if (r.doubtful) out.push(`${r.doubtful} doubtful figures in ${r.tables_in_doubt} ${r.tables_in_doubt === 1 ? "table" : "tables"}`);
  return out;
}
