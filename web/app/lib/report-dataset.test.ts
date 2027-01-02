import { beforeEach, describe, expect, it, vi } from "vitest";
const mocks = vi.hoisted(() => ({ context: vi.fn() }));
vi.mock("server-only", () => ({}));
vi.mock("@opennextjs/cloudflare", () => ({ getCloudflareContext: mocks.context }));
import { getReportDataset, getTableLists, parseReportDataset, parseTableLists, reportReasons, reportTotals, STATUS_KEY, type ReadReport } from "./report-dataset";

const report: ReadReport = {
  bank: "TEST", period: "2021Q4", kind: "unconsolidated", state: "doubts", source: "archive", tables: 100, usual_tables: 104,
  figures: 1000, proven: 850, read: 147, doubtful: 3, by_eye: 0, drawn_pages: 0, missing: [], tables_in_doubt: 1, doubts: [["form-15", 3, 42]],
};
const unread = { bank: "TEST", period: "2020Q2", kind: "consolidated", state: "unread", reason: "the pages are pictures" };
const file = { schema: "report-dataset-status-1", built_at: "2027-01-01T14:00:00Z", reader_version: "note-tables-10",
  tables: { "form-15": "Kur riski", "stmt-cash": "Nakit akış tablosu" }, filings: [report, unread] };
const store = (object: unknown) => ({ env: { AUDIT_DOCUMENTS: { get: vi.fn(async (key: string) => (key === STATUS_KEY ? object : null)) } } });

describe("report dataset status", () => {
  beforeEach(() => mocks.context.mockReset());

  it("reads the one status object", async () => {
    mocks.context.mockReturnValue(store({ size: 100, json: async () => file }));
    const got = await getReportDataset();
    expect(got).toMatchObject({ status: "ready", dataset: { readerVersion: "note-tables-10" } });
    if (got.status === "ready") expect(got.dataset.reports.map((r) => r.state)).toEqual(["doubts", "unread"]);
  });
  it("tells no bucket, no run and a broken file apart", async () => {
    mocks.context.mockReturnValue({ env: {} });
    expect(await getReportDataset()).toEqual({ status: "not_connected" });
    mocks.context.mockReturnValue(store(null));
    expect(await getReportDataset()).toEqual({ status: "not_built" });
    mocks.context.mockReturnValue(store({ size: 100, json: async () => ({ ...file, schema: "another" }) }));
    expect(await getReportDataset()).toEqual({ status: "unavailable" });
  });
  it("refuses a report whose counts are missing instead of showing zero", () => {
    expect(() => parseReportDataset({ ...file, filings: [{ ...report, doubtful: undefined }] })).toThrow();
    expect(() => parseReportDataset({ ...file, filings: [{ ...report, state: "fine" }] })).toThrow();
  });
  it("counts reports and figures, and an unread report adds no figure", () => {
    const t = reportTotals(parseReportDataset(file).reports);
    expect(t).toMatchObject({ reports: 2, doubts: 1, unread: 1, clean: 0, figures: 1000, proven: 850, read: 147, doubtful: 3 });
  });
  it("reads the table list of one bank, and refuses a state it does not know", async () => {
    const lists = { schema: "report-tables-1", bank: "TEST", built_at: null, tables: { "form-15": ["Kur riski", "Mali bünye", 3] },
      reports: { "2021Q4 unconsolidated": [["form-15", "doubtful", 42, 80, 70, 3, 0]] } };
    const get = vi.fn(async () => ({ size: 100, json: async () => lists }));
    mocks.context.mockReturnValue({ env: { AUDIT_DOCUMENTS: { get } } });
    expect(await getTableLists("TEST")).toMatchObject({ bank: "TEST", tables: lists.tables, reports: lists.reports, said: {} });
    expect(get).toHaveBeenCalledWith(expect.stringMatching(/tables\/TEST\.json$/));
    expect(() => parseTableLists({ ...lists, reports: { x: [["form-15", "fine", 42, 80, 70, 3, 0]] } })).toThrow();
  });
  it("says in words why a report needs a look", () => {
    const why = (x: Partial<ReadReport>) => reportReasons({ ...report, doubtful: 0, ...x }, file.tables);
    expect(why({})).toEqual([]);
    expect(why({ missing: [["stmt-cash", "prior"]] })).toEqual(["Nakit akış tablosu: prior period not read"]);
    expect(why({ lost: [["stmt-cash", "2.9.Diğer (+/-)"]] })).toEqual(['Nakit akış tablosu: row "2.9.Diğer (+/-)" not read']);
    expect(why({ lost_rows: [["stmt-cash", "a"]] })).toEqual(['Nakit akış tablosu: row "a" not read']);
    expect(why({ lost_rows: [["stmt-cash", "a"], ["stmt-cash", "b"]] })).toEqual(['Nakit akış tablosu: 2 rows, such as "a", not read']);
    expect(why({ tables: 60 })).toEqual(["60 tables read, usually 104"]);
    expect(why({ doubtful: 3 })).toEqual(["3 doubtful figures in 1 table"]);
    expect(reportReasons(parseReportDataset(file).reports[1], {})).toEqual(["the pages are pictures"]);
  });
});
