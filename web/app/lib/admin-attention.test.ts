import { describe, expect, it } from "vitest";
import { attentionItems } from "./admin-attention";
import { SCHEDULED_JOBS, summariseJob } from "./admin-jobs";
import type { SourceHealth } from "./admin-health";
import type { WorkflowRun } from "./github";

const now = new Date("2026-12-19T20:00:00Z");

function run(at: string, conclusion: string, event = "schedule"): WorkflowRun {
  return {
    id: 1, name: "x", workflowFile: "f", status: "completed", conclusion, event,
    createdAt: at, queuedAt: at, updatedAt: at, url: `https://github.test/${at}`,
  };
}
const job = (file: string) => SCHEDULED_JOBS.find((j) => j.file === file)!;

// The regulation briefing as GitHub had it on 19 Dec 2026.
const regulation = summariseJob(job("summarize-regulations.yml"), [
  run("2026-12-19T19:36:16Z", "failure", "workflow_dispatch"),
  run("2026-12-13T22:16:09Z", "success", "workflow_dispatch"),
  run("2026-12-13T20:32:00Z", "failure"),
  run("2026-12-06T14:49:00Z", "failure"),
  run("2026-11-29T14:41:08Z", "failure"),
  run("2026-11-22T13:42:28Z", "failure"),
  run("2026-11-15T13:04:15Z", "failure"),
  run("2026-11-08T12:21:00Z", "failure"),
  run("2026-11-01T12:12:16Z", "failure"),
  run("2026-10-25T10:18:08Z", "success"),
], now);
const healthy = summariseJob(job("healthcheck.yml"), [run("2026-12-19T11:15:49Z", "success")], now);

const source = (over: Partial<SourceHealth>): SourceHealth => ({
  key: "news", label: "News", latestPeriod: "2026-12-19", lastRefresh: null, rowCount: 1,
  ageHours: 1, cadenceHours: 24, status: "fresh", ...over,
});

const base = {
  jobs: [regulation, healthy],
  sources: [source({}), source({ key: "regulation", label: "Regulation briefings", status: "late" })],
  coverageErrors: [],
  statementLabel: (k: string) => ({ npl_movement: "NPL movement", balance_sheet_assets: "Balance sheet — assets" })[k] ?? k,
  d1WrittenCycle: 1_000_000,
  d1Allowance: 50_000_000,
  now,
};

describe("attentionItems", () => {
  it("names the regulation briefing's scheduled failure streak, once", () => {
    const items = attentionItems(base);
    expect(items).toHaveLength(1);
    expect(items[0].title).toBe("Regulation briefing has failed its last 7 scheduled runs");
    expect(items[0].body).toContain("Last success 14 Dec, 01:16");
    expect(items[0].body).toContain("Last success on schedule 25 Oct");
    expect(items[0].actions.find((a) => a.primary)?.workflow).toBe("summarize-regulations.yml");
  });

  it("is empty when everything ran", () => {
    expect(attentionItems({ ...base, jobs: [healthy], sources: [source({})] })).toEqual([]);
  });

  it("groups audit errors by bank and statement", () => {
    const items = attentionItems({
      ...base,
      jobs: [],
      sources: [],
      coverageErrors: [
        { bank: "ISCTR", statement: "npl_movement", period: "2026Q1", kind: "consolidated" },
        { bank: "ISCTR", statement: "npl_movement", period: "2026Q3", kind: "consolidated" },
        { bank: "ZIRAATD", statement: "balance_sheet_assets", period: "2025Q2", kind: "unconsolidated" },
      ],
    });
    expect(items[0].title).toBe("3 audit statements fail their checks");
    expect(items[0].body).toMatch(/^ISCTR NPL movement, 2026Q1–2026Q3 \(2\) · ZIRAATD Balance sheet — assets, 2025Q2\./);
  });

  it("warns when D1 writes pass half the allowance", () => {
    const items = attentionItems({ ...base, jobs: [], sources: [], d1WrittenCycle: 30_000_000 });
    expect(items[0]).toMatchObject({ severity: "warn", tag: "60%" });
  });

  it("lists a stale source whose job is not already listed", () => {
    const items = attentionItems({ ...base, jobs: [], sources: [source({ key: "evds", label: "EVDS", status: "stale" })] });
    expect(items[0]).toMatchObject({ key: "source:evds", severity: "fail" });
  });
});
