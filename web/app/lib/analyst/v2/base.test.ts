import { DatabaseSync } from "node:sqlite";
import { describe, expect, it } from "vitest";
import type { Queryable } from "../data";
import { baseGate, falseMedians, hasBase, standsInAnotherRow, SUPERSEDED, topicProblem } from "./base";
import { EvidenceLog } from "./evidence";
import type { Finding } from "./findings";
import { runTool, toolCatalog, type ToolContext } from "./tools";
import { verifyFindings, wrongDirections } from "./verifier";

const near = (a: number, b: number) => Math.abs(a - b) <= 0.011;

/** A base and a report-tables file with two banks, in memory, in the shape store.py writes. */
function context(): ToolContext {
  const d = new DatabaseSync(":memory:");
  d.exec(`ATTACH ':memory:' AS base; ATTACH ':memory:' AS reports;
    CREATE TABLE base.base_measures (measure, theme, name, unit, formula, needs, explanation, flow, affects);
    INSERT INTO base.base_measures VALUES ('npl_ratio','asset_quality','Non-performing loan ratio','pct','100 * npl / loans','','Falls when loans grow',0,'takipteki_krediler');
    CREATE TABLE base.base_items (item, name, flow, unit); INSERT INTO base.base_items VALUES ('npl','Non-performing loans',0,'tl_thousand');
    CREATE TABLE base.base_figures (bank_ticker, period, kind, item, amount, verdict, source, note, quarter_amount, quarter_verdict, quarter_source, quarter_note, year_amount, year_verdict, missing);
    INSERT INTO base.base_figures VALUES ('GARAN','2026Q3','unconsolidated','npl',127,'proven','form-42 p.87','',NULL,NULL,NULL,NULL,NULL,NULL,NULL);
    CREATE TABLE base.base_groups (period, kind, measure, bank_group, value, banks); INSERT INTO base.base_groups VALUES ('2026Q3','unconsolidated','npl_ratio','all banks',3.55,33);
    CREATE TABLE base.base_bridges (bank_ticker, period, kind, bridge, span, name, unit, start_value, end_value, steps, rest, rest_name, verdict, reading, missing);
    INSERT INTO base.base_bridges VALUES ('GARAN','2026Q3','unconsolidated','net_profit','yoy','Net profit','tl_thousand',100,130,'[["net fees",25],["tax",-5]]',10,'rounding','proven','rose',NULL),
      ('GARAN','2026Q3','unconsolidated','roe','yoy','ROE','pp',NULL,NULL,NULL,NULL,NULL,NULL,NULL,'Equity 2025Q3: not printed');
    CREATE TABLE base.base_standings (bank_ticker, period, kind, measure, value, verdict, note, missing, banks, rank, median, peers, peer_median, distance,
      qoq_change, qoq_median, qoq_class, qoq_unusual, yoy_change, yoy_median, yoy_class, yoy_unusual, inputs, reading);
    CREATE TABLE reports.report_tables (table_id, position, table_name); INSERT INTO reports.report_tables VALUES ('form-42',1,'Donuk alacak hareketleri');
    CREATE TABLE reports.report_rows (table_id, row_no, position, label, period_type); INSERT INTO reports.report_rows VALUES ('form-42',236,1,'Dönem İçinde İntikal (+)',NULL);
    CREATE TABLE reports.report_columns (table_id, column_no, position, label, period_type, currency);
    INSERT INTO reports.report_columns VALUES ('form-42',1,1,'III. Grup','current',NULL),('form-42',2,2,'IV. Grup','current',NULL);
    CREATE TABLE reports.report_figures (bank_ticker, period, kind, table_id, row_no, column_no, printed_value, amount_tl_thousand, verdict, source_page);
    INSERT INTO reports.report_figures VALUES ('GARAN','2026Q3','unconsolidated','form-42',236,1,86,86000,'read',87),('GARAN','2026Q3','unconsolidated','form-42',236,2,999,999000,'doubtful',87);`);
  const standing = d.prepare(`INSERT INTO base.base_standings VALUES (?,?,'unconsolidated','npl_ratio',?,'proven','',NULL,33,?,2.61,'large deposit banks',4.2,1,0.4,0.3,'sector_wide',2,1.1,0.9,'sector_wide',2,'stock:npl:0','NPL ratio reading')`);
  standing.run("GARAN", "2026Q3", 4.46, 7); standing.run("AKBNK", "2026Q3", 3.9, 9); standing.run("GARAN", "2026Q2", 4.06, 8);
  const db: Queryable = { all: async <T>(sql: string, binds: unknown[] = []) => d.prepare(sql).all(...(binds as string[])) as T[] };
  return {
    db, snapshot: { id: "test", max_extracted_at: null, extraction_rows: 1 }, log: new EvidenceLog(),
    defaults: { bank: "GARAN", period: "2026Q3", kind: "unconsolidated" }, hasBase: true, contextRegistry: null,
  };
}

const finding = (over: Partial<Finding["claims"][number]>, evidence: string): Finding => ({
  finding_id: "F1", bank: "GARAN", period: "2026Q3", kind: "unconsolidated", classification: "observed_fact", confidence: "high",
  thesis: "The NPL ratio is above its peers.", materiality_rationale: "Large.", counterevidence: [], caveats: [], missing: [], source_pages: [],
  claims: [{ claim_id: "c", claim_kind: "value", subject: { bank: "GARAN", period: "2026Q3", kind: "unconsolidated", metric: "npl_ratio" }, value: 4.46, evidence_ids: [evidence], ...over }],
});

describe("tools over the analyst's base", () => {
  it("replace the older comparison and note tools only where the base is attached", async () => {
    expect(await hasBase(context().db)).toBe(true);
    for (const old of SUPERSEDED) {
      expect(toolCatalog(false)).toContain(`- ${old}(`);
      expect(toolCatalog(true)).not.toContain(`- ${old}(`);
    }
    expect(toolCatalog(true)).toContain("- scan_measures(");
  });

  it("compare_measure shows every bank, the inputs with their page, and says when rule changes are unknown", async () => {
    const r = await runTool(context(), "compare_measure", { measure: "npl_ratio" });
    const data = r.data as { fleet: { bank: string }[]; inputs: { value: number; source: string }[]; context: string };
    expect(data.fleet.map((f) => f.bank)).toEqual(["GARAN", "AKBNK"]);
    expect(data.inputs[0]).toMatchObject({ value: 127, source: "form-42 p.87" });
    expect(r.provenance.source_pages).toEqual([87]);
    expect(data.context).toContain("unknown, not absent");
  });

  it("explain_change keeps the open rest as a step, and gives no steps where a figure is missing", async () => {
    const ctx = context();
    const b = (await runTool(ctx, "explain_change", { bridge: "net_profit" })).data as { change: number; steps: { amount: number }[] };
    expect(b.steps.reduce((s, x) => s + x.amount, 0)).toBe(b.change);
    const none = await runTool(ctx, "explain_change", { bridge: "roe" });
    expect((none.data as { steps: null }).steps).toBeNull();
    expect(none.warnings.join()).toContain("Equity 2025Q3: not printed");
  });

  it("get_report_table withholds a doubtful figure and marks an unconfirmed one", async () => {
    const r = await runTool(context(), "get_report_table", { table: "form-42" });
    expect((r.data as { rows: unknown[] }).rows[0]).toMatchObject({ c1: 86000, c2: null, unconfirmed: "c1" });
    expect(JSON.stringify(r)).not.toContain("999");
  });

  it("list_report_tables finds a table by a Turkish word without its diacritics", async () => {
    const r = await runTool(context(), "list_report_tables", { query: "intikal" });
    expect(r.rows_returned).toBe(1);
  });
});

describe("the verifier over the base", () => {
  it("rejects a finding about a shared move that does not cite the comparison", async () => {
    const ctx = context();
    const gate = await baseGate(ctx.db, "GARAN", "2026Q3", "unconsolidated");
    expect(gate).toMatchObject([{ measure: "npl_ratio", horizons: ["qoq", "yoy"] }]);
    const scan = await runTool(ctx, "scan_measures", {});
    const cmp = await runTool(ctx, "compare_measure", { measure: "npl_ratio" });
    const verdict = (id: string) => verifyFindings([finding({}, id)], ctx.log, ctx.defaults, { baseGate: gate }).findings[0].verdict;
    expect(verdict(scan.evidence_id)).toBe("fail");
    expect(verdict(cmp.evidence_id)).toBe("pass");
  });

  it("rejects another bank's or another quarter's number", async () => {
    const ctx = context();
    const cmp = await runTool(ctx, "compare_measure", { measure: "npl_ratio" });
    const hist = await runTool(ctx, "get_measure_history", { measure: "npl_ratio" });
    const verdict = (f: Finding) => verifyFindings([f], ctx.log, ctx.defaults).findings[0];
    expect(verdict(finding({ value: 3.9 }, cmp.evidence_id)).checks.find((c) => c.check.includes("own_row"))?.ok).toBe(false);
    expect(verdict(finding({ value: 4.06 }, hist.evidence_id)).verdict).toBe("fail");
    const peer = { bank: "AKBNK", period: "2026Q3", kind: "unconsolidated", metric: "npl_ratio" };
    expect(verdict(finding({ value: 3.9, subject: peer }, cmp.evidence_id)).verdict).toBe("pass");
  });

  it("does not judge a median, which belongs to no row", () => {
    const data = { fleet: [{ bank: "GARAN", value: 4.46 }, { bank: "AKBNK", value: 3.9 }] };
    expect(standsInAnotherRow("compare_measure", data, { bank: "GARAN", period: "2026Q3", metric: "npl_ratio fleet median" }, 3.9, near)).toBe(false);
    expect(standsInAnotherRow("compare_measure", data, { bank: "GARAN", period: "2026Q3", metric: "npl_ratio" }, 3.9, near)).toBe(true);
  });

  it("refuses a verb that contradicts its own numbers", () => {
    expect(wrongDirections("The margin fell from 4.51% to 1.62% while loans rose from 5.5 billion to 6,9 billion.")).toEqual([]);
    expect(wrongDirections("The margin rose from 4.51% at 2026Q2 to 1.62% at 2026Q3.")).toEqual(["rose from 4.51 to 1.62"]);
    expect(wrongDirections("Income fell from 980 million to 1.1 billion TL")).toEqual([]); // other units: not judged
    expect(wrongDirections("Coverage dropped; loans from 5 to 6")).toEqual(["dropped from 5 to 6"]);
  });

  it("holds a finding to the topic it names", () => {
    const t = { topic: "margin", name: "Net interest margin", place: 1, must: true, score: 2, span: "yoy" as const, measures: ["nim"], bridges: ["net_interest_income"], reading: "" };
    expect(topicProblem(t, "The margin fell.", [{ tool: "compare_measure", args: { measure: "nim" } }])).toBeNull();
    expect(topicProblem(t, "The margin fell.", [{ tool: "compare_measure", args: { measure: "npl_ratio" } }])).toContain("cite compare_measure");
    expect(topicProblem(t, "Bad loans rose.", [{ tool: "compare_measure", args: { measure: "nim" } }])).toContain("does not speak");
  });

  it("refuses the ratio of all banks added up as a median", () => {
    const evidence = [{ tool: "compare_measure", data: { medians: { all_banks: 2.79, peers: 2.61 }, banks_added_up_not_a_median: [{ group: "all banks", value: 3.58, banks: 34 }] } }];
    expect(falseMedians("It stayed below the all-bank median of 3.58%.", evidence, near)).toEqual([3.58]);
    expect(falseMedians("2.53% against a 3.58% fleet median", evidence, near)).toEqual([3.58]);
    expect(falseMedians("2.53% against the 2.61% participation-bank median and 3.58% for all banks together", evidence, near)).toEqual([]);
    expect(falseMedians("8.10 percentage points above the 34-bank median", evidence, near)).toEqual([]);
  });

  it("refuses the same figures told a second time", async () => {
    const c = context();
    const cmp = await runTool(c, "compare_measure", { measure: "npl_ratio" });
    const told = (id: string, thesis: string): Finding => {
      const f = finding({}, cmp.evidence_id);
      return { ...f, finding_id: id, thesis, claims: [5.49, 6.89, 1.4, 1.73, 2.18].map((value, i) => ({ ...f.claims[0], claim_id: `${id}.c${i}`, claim_kind: i % 2 ? "value" : "comparison", value, subject: { ...f.claims[0].subject, row: id } })) };
    };
    const r = verifyFindings([told("F1", "Bad loans rose in the quarter."), told("F2", "Asset quality weakened as fresh inflow exceeded collection.")], c.log, c.defaults);
    const check = (i: number) => r.findings[i].checks.find((x) => x.check === "duplicate_finding")?.ok;
    expect([check(0), check(1)]).toEqual([true, false]);
  });
});
