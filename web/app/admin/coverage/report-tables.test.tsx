import { NextIntlClientProvider } from "next-intl";
import type { ReactElement } from "react";
import { renderToStaticMarkup as draw } from "react-dom/server";
import { describe, expect, it } from "vitest";
import type { ReadReport, ReportStatus, TableLists } from "@/app/lib/report-dataset";
import { ListChoice, listOf } from "./CoverageLists";
import { Rows } from "./TableList";
import ReportTables, { ReportDetail, ReportGrid } from "./ReportTables";

const base: ReadReport = {
  bank: "AAA", period: "2020Q4", kind: "unconsolidated", state: "clean", source: "r2", tables: 100, usual_tables: 100,
  figures: 1000, proven: 900, read: 100, doubtful: 0, by_eye: 0, drawn_pages: 0, missing: [], tables_in_doubt: 0, doubts: [],
};
const reports: ReportStatus[] = [
  base,
  { ...base, period: "2021Q1", state: "hand", by_eye: 12 },
  { ...base, bank: "BBB", state: "doubts", source: "archive", doubtful: 5, read: 95, tables_in_doubt: 2, doubts: [["form-15", 4, 42], ["form-03", 1, 50]] },
  { ...base, bank: "BBB", kind: "consolidated", state: "check", missing: [["stmt-cash", "current"]] },
  { bank: "CCC", period: "2021Q1", kind: "consolidated", state: "unread", reason: "scanned paper" },
];
const tables = { "form-15": "Kur riski", "form-03": "Sermaye", "stmt-cash": "Nakit akış tablosu" };
const none = () => {};
const renderToStaticMarkup = (x: ReactElement) => draw(<NextIntlClientProvider locale="en" messages={{}}>{x}</NextIntlClientProvider>);

describe("report tables", () => {
  it("shows one cell a report, and a dot where there is no report", () => {
    const html = renderToStaticMarkup(<ReportGrid reports={reports.filter((r) => r.kind === "unconsolidated")} chosen={null} onOpen={none} />);
    expect(html.match(/<button/g)).toHaveLength(3);
    expect(html).toContain("BBB 2020Q4: some open points");
    expect(html).toContain("completed by hand");
    expect(html).toContain("·");
  });
  it("says how much of a report is doubtful, and where the PDF came from", () => {
    const html = renderToStaticMarkup(<ReportDetail report={reports[2]} tables={tables} />);
    expect(html).toContain("0.5%");
    expect(html).toContain("report archive");
  });
  it("lists the reports of both bases that need a look, with the reason", () => {
    const html = renderToStaticMarkup(<ReportTables dataset={{ builtAt: null, readerVersion: null, tables, reports }} />);
    expect(html).toContain("4 of 5 reports are read. 2 have no open point, 1 hold a few doubtful figures or an unread note, 1 need a look and 1 could not be read.");
    expect(html).toContain("Nakit akış tablosu: current period not read");
    expect(html).toContain("scanned paper");
  });
  it("keeps an unread report apart from a report with no figure", () => {
    const html = renderToStaticMarkup(<ReportDetail report={reports[4]} tables={tables} />);
    expect(html).toContain("Not read: scanned paper");
    expect(html).not.toContain("figures");
  });
});

describe("the tables of one report", () => {
  const lists: TableLists = {
    bank: "AAA",
    tables: {
      "stmt-assets": ["Aktif kalemler", "Mali tablolar", 1], "form-64": ["Özkaynaklar", "Mali bünye", 2], "form-15": ["Kur riski", "Mali bünye", 3],
      "ek-1": ["Bankanın kendi tablosu", "Yeni bölüm", 4], "form-70": ["Ücretler", "Gelir tablosu dipnotları", 5], "form-71": ["Temettü", "Gelir tablosu dipnotları", 6],
      "form-72": ["Borsaya kote iştirakler", "Aktif dipnotları", 7],
    },
    reports: {
      "2020Q4 unconsolidated": [
        ["stmt-assets", "verified", 7, 90, 90, 0, 0], ["form-64", "unread", 42, 0, 0, 0, 0], ["form-15", "doubtful", 50, 80, 70, 3, 0],
        ["ek-1", "own", 61, 12, 0, 0, 0], ["form-70", "expected", null, 0, 0, 0, 0], ["form-72", "none", 77, 0, 0, 0, 0],
      ],
    },
    said: { "2020Q4 unconsolidated": [["personnel", 3046, 2960, "proven", 8], ["free_provision", 0, null, "read", 131]] },
  };
  const rows = () => renderToStaticMarkup(<Rows lists={lists} reportKey="2020Q4 unconsolidated" />);
  it("lists every table once with its state and page, a section it does not know included", () => {
    const html = rows();
    for (const name of ["Aktif kalemler", "Özkaynaklar", "Kur riski", "Bankanın kendi tablosu", "Ücretler"]) expect(html.split(name)).toHaveLength(2);
    expect(html).toContain("3 of 80 figures doubtful");
    expect(html).toContain("printed, not read");
    expect(html).toContain("expected, not found in the report");
    expect(html).toMatch(/Borsaya kote iştirakler<.*?>the report says there is nothing to give<.*?>77</);
    expect(html).toContain("Other notes the banks print");
  });
  it("shows the figures the text states, and a provision of none as 0, not as unknown", () => {
    expect(rows()).toMatch(/Staff<.*?>3,046<.*?>2,960<.*?>8</);
    expect(rows()).toMatch(/Free provision, TL thousand<.*?>0<.*?>–<.*?>131</);
  });
  it("keeps the tables the report does not hold apart from those that were missed", () => {
    expect(rows()).toMatch(/1 tables? of the usual layout (is|are) not in this report.*Temettü/);
  });
});

describe("the two lists of the coverage page", () => {
  it("opens on the report tables, and on the site's data for a link that names it or one of its lanes", () => {
    expect(listOf(new URLSearchParams(""))).toBe("reports");
    expect(listOf(new URLSearchParams("list=site"))).toBe("site");
    expect(listOf(new URLSearchParams("lane=capital"))).toBe("site");
    expect(listOf(new URLSearchParams("list=reports&lane=capital"))).toBe("reports");
  });
  it("says under each choice what the list stands on", () => {
    expect(renderToStaticMarkup(<ListChoice list="reports" onChange={none} />)).toContain("the site does not show it yet");
    expect(renderToStaticMarkup(<ListChoice list="site" onChange={none} />)).toContain("The database behind the bank pages");
  });
});
