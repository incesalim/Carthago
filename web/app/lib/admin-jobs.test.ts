import { readdirSync, readFileSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";
import { nextRun, prevRun } from "./cron";
import { SCHEDULED_JOBS, summariseJob } from "./admin-jobs";
import type { WorkflowRun } from "./github";

const WORKFLOWS = path.resolve(__dirname, "../../../.github/workflows");

/** The crons in a workflow file's `schedule:` block, in file order. */
function fileCrons(file: string): string[] {
  const text = readFileSync(path.join(WORKFLOWS, file), "utf8");
  const block = /^ {2}schedule:\n((?: {4}.*\n|\s*#.*\n)+)/m.exec(text);
  if (!block) return [];
  return [...block[1].matchAll(/cron:\s*["']([^"']+)["']/g)].map((m) => m[1]);
}

describe("SCHEDULED_JOBS matches .github/workflows", () => {
  const scheduled = readdirSync(WORKFLOWS)
    .filter((f) => f.endsWith(".yml"))
    .filter((f) => fileCrons(f).length > 0)
    .sort();

  it("lists every scheduled workflow, and nothing else", () => {
    expect(SCHEDULED_JOBS.map((j) => j.file).sort()).toEqual(scheduled);
  });

  it.each(SCHEDULED_JOBS.map((j) => [j.file, j] as const))("%s crons equal the file", (file, job) => {
    expect(job.crons).toEqual(fileCrons(file));
  });
});

describe("cron", () => {
  it("finds the next Sunday 06:00 slot", () => {
    // 2026-12-19 is a Saturday.
    expect(nextRun(["0 6 * * 0"], new Date("2026-12-19T19:00:00Z"))?.toISOString()).toBe(
      "2026-12-20T06:00:00.000Z",
    );
  });
  it("skips Saturday for a Sun–Fri job", () => {
    expect(nextRun(["0 5 * * 0-5"], new Date("2026-12-19T06:00:00Z"))?.toISOString()).toBe(
      "2026-12-20T05:00:00.000Z",
    );
  });
  it("finds the next audit filing window", () => {
    expect(
      nextRun(SCHEDULED_JOBS.find((j) => j.file === "refresh-audit.yml")!.crons, new Date("2026-12-19T12:00:00Z"))?.toISOString(),
    ).toBe("2027-01-20T04:00:00.000Z");
  });
  it("finds the previous slot across several crons", () => {
    const bulletins = SCHEDULED_JOBS.find((j) => j.file === "refresh-bddk-bulletins.yml")!.crons;
    // Friday 18 Dec 2026, 19:58 UTC → the 15:30 Friday slot.
    expect(prevRun(bulletins, new Date("2026-12-18T19:58:00Z"))?.toISOString()).toBe(
      "2026-12-18T15:30:00.000Z",
    );
  });
});

function run(over: Partial<WorkflowRun> & { at: string }): WorkflowRun {
  return {
    id: 1,
    name: "x",
    workflowFile: "summarize-regulations.yml",
    status: "completed",
    conclusion: "success",
    event: "schedule",
    createdAt: over.at,
    queuedAt: over.at,
    updatedAt: over.at,
    url: "https://example.test/run",
    ...over,
  };
}

const weekly = SCHEDULED_JOBS.find((j) => j.file === "summarize-regulations.yml")!;
const daily = SCHEDULED_JOBS.find((j) => j.file === "healthcheck.yml")!;

describe("summariseJob", () => {
  const now = new Date("2026-12-19T20:00:00Z");

  it("reads the Dec 2026 regulation briefing as failing, with the scheduled streak", () => {
    const runs = [
      run({ at: "2026-12-19T19:36:16Z", conclusion: "failure", event: "workflow_dispatch" }),
      run({ at: "2026-12-13T22:16:09Z", event: "workflow_dispatch" }),
      run({ at: "2026-12-13T20:32:00Z", conclusion: "failure" }),
      run({ at: "2026-12-06T14:49:00Z", conclusion: "failure" }),
      run({ at: "2026-10-25T10:18:08Z" }),
    ];
    const s = summariseJob(weekly, runs, now);
    expect(s.state).toBe("failing");
    expect(s.failStreak).toBe(1);
    expect(s.lastSuccessAt).toBe("2026-12-13T22:16:09Z");
    expect(s.lastScheduledSuccessAt).toBe("2026-10-25T10:18:08Z");
    expect(s.strip.map((m) => m.outcome)).toEqual(["success", "failure", "failure", "success", "failure"]);
    // Newest scheduled run: queued 14:32 after the 06:00 slot.
    expect(s.lastDelayHours).toBeCloseTo(14.53, 1);
    expect(s.nextDue).toBe("2026-12-20T06:00:00.000Z");
  });

  it("does not call a late run missed inside the grace window", () => {
    // Daily 06:00 job; today's slot passed 14 h ago and has not run — still inside 24 h.
    const s = summariseJob(daily, [run({ at: "2026-12-18T11:15:00Z" })], now);
    expect(s.state).toBe("ok");
  });

  it("calls a job missed once a slot is a full day old with no run", () => {
    const s = summariseJob(daily, [run({ at: "2026-12-17T11:15:00Z" })], now);
    expect(s.state).toBe("missed");
    expect(s.missedSince).toBe("2026-12-18T06:00:00.000Z");
  });

  it("skips cancelled runs when deciding the state", () => {
    const s = summariseJob(daily, [
      run({ at: "2026-12-19T11:15:00Z", conclusion: "cancelled" }),
      run({ at: "2026-12-19T11:10:00Z" }),
    ], now);
    expect(s.state).toBe("ok");
  });

  it("shows a running job as running", () => {
    const s = summariseJob(daily, [run({ at: "2026-12-19T19:59:00Z", status: "in_progress", conclusion: null })], now);
    expect(s.state).toBe("running");
  });
});
