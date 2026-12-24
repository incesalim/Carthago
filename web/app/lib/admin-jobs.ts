/**
 * Scheduled jobs — the "did everything run?" half of the admin control center.
 *
 * Every workflow with a `schedule:` block is listed here with its crons, in
 * the order the page shows it. `admin-jobs.test.ts` reads `.github/workflows/`
 * and fails if a scheduled workflow is missing here, or if a cron here differs
 * from the file — a schedule shown on the page is the schedule GitHub runs.
 *
 * Each job's state is read from ITS OWN run history (`listWorkflowRuns`). The
 * repository-wide run list is filled by CI and deploys, which is why the old
 * panel said "no runs" for jobs that had run the day before.
 *
 * ⚠️ GitHub starts scheduled runs late — 5 to 19 hours in Dec 2026 (a Monday
 * 06:00 UTC job started Tuesday 00:53). A job therefore counts as MISSED only
 * when a slot is more than `MISSED_GRACE_HOURS` old with no run since it.
 */
import { nextRun, prevRun } from "./cron";
import {
  DISPATCHABLE,
  GitHubNotConfigured,
  listWorkflowRuns,
  type WorkflowRun,
} from "./github";

export type JobGroup = "data" | "model" | "watch";

export interface ScheduledJob {
  file: string;
  label: string;
  /** What it moves, in a few words. */
  detail: string;
  group: JobGroup;
  /** UTC, exactly as in the workflow file. */
  crons: string[];
  /** The same schedule for a reader in Turkey time (UTC+3, no DST). */
  scheduleText: string;
}

export const JOB_GROUP_LABEL: Record<JobGroup, string> = {
  data: "Data in",
  model: "Written by models",
  watch: "Watching",
};

export const SCHEDULED_JOBS: ScheduledJob[] = [
  {
    file: "refresh-bddk-bulletins.yml",
    label: "BDDK bulletins",
    detail: "monthly and weekly bulletins → D1",
    group: "data",
    crons: [
      "0 13 1-5 * *",
      "0 13 27-31 1,3,5,7,8,10,12 *",
      "0 13 26-30 4,6,9,11 *",
      "0 13 24-29 2 *",
      "30 13 * * 5",
      "30 15 * * 5",
    ],
    scheduleText: "Fridays 16:30 and 18:30, and daily 16:00 around month end",
  },
  {
    file: "refresh-evds-daily.yml",
    label: "EVDS daily series",
    detail: "FX, policy rate, funding",
    group: "data",
    crons: ["0 5 * * 0-5"],
    scheduleText: "Sunday–Friday, 08:00",
  },
  {
    file: "refresh-data.yml",
    label: "Full weekly refresh",
    detail: "every EVDS cadence, TEFAS, KAP, TBB, TÜİK",
    group: "data",
    crons: ["0 3 * * 6"],
    scheduleText: "Saturday, 06:00",
  },
  {
    file: "refresh-news-daily.yml",
    label: "News",
    detail: "KAP bank filings, TCMB, BDDK, Official Gazette",
    group: "data",
    crons: ["0 4 * * *"],
    scheduleText: "Daily, 07:00",
  },
  {
    file: "refresh-news-feed.yml",
    label: "News feed",
    detail: "headlines on /news",
    group: "data",
    // Only GitHub's own fallback run is listed: the hourly weekday runs are
    // dispatched by the web Worker's cron trigger, so they never count as a
    // missed GitHub schedule here.
    crons: ["0 9 * * *"],
    scheduleText: "Weekdays hourly, 08:35–20:35; daily, 12:00",
  },
  {
    file: "refresh-advertised-rates.yml",
    label: "Advertised rates",
    detail: "banks' published deposit and loan rates",
    group: "data",
    crons: ["0 6 * * 1"],
    scheduleText: "Monday, 09:00",
  },
  {
    file: "refresh-presentations-weekly.yml",
    label: "IR presentations",
    detail: "bank results decks",
    group: "data",
    crons: ["0 6 * * 6"],
    scheduleText: "Saturday, 09:00",
  },
  {
    file: "refresh-transcripts-weekly.yml",
    label: "Call transcripts",
    detail: "earnings-call transcripts",
    group: "data",
    crons: ["0 7 * * 6"],
    scheduleText: "Saturday, 10:00",
  },
  {
    file: "refresh-audit.yml",
    label: "Audit reports",
    detail: "discover → extract → validate → D1",
    group: "data",
    crons: ["0 4 20-31 1,4,7,10 *", "0 4 1-29 2 *", "0 4 1-31 5,8,11 *", "0 4 1-15 3 *"],
    scheduleText: "Daily 07:00 inside the filing windows",
  },
  {
    file: "refresh-calendar.yml",
    label: "Release calendar",
    detail: "TCMB's published dates",
    group: "data",
    crons: ["0 6 1 * *"],
    scheduleText: "1st of the month, 09:00",
  },
  {
    file: "summarize-regulations.yml",
    label: "Regulation briefing",
    detail: "weekly summary → /regulation · writes D1",
    group: "model",
    crons: ["0 6 * * 0"],
    scheduleText: "Sunday, 09:00",
  },
  {
    file: "generate-reads.yml",
    label: "Sector reads",
    detail: "\u201cThe Read\u201d headlines",
    group: "model",
    crons: ["30 7 * * 0"],
    scheduleText: "Sunday, 10:30",
  },
  {
    file: "healthcheck.yml",
    label: "Health check",
    detail: "freshness and chart checks → Telegram",
    group: "watch",
    crons: ["0 6 * * *"],
    scheduleText: "Daily, 09:00",
  },
];

export const MISSED_GRACE_HOURS = 24;
const HOUR = 3_600_000;

export type JobState = "ok" | "failing" | "missed" | "running" | "never";

export interface RunMark {
  outcome: "success" | "failure" | "cancelled" | "running";
  at: string;
  event: string;
  url: string;
}

export interface JobSummary {
  job: ScheduledJob;
  state: JobState;
  /** Oldest first, at most eight — the strip on the page. */
  strip: RunMark[];
  last: RunMark | null;
  /** Consecutive failed runs, counting back from the newest finished one. */
  failStreak: number;
  /** The same, counting scheduled runs only (manual runs skipped). */
  scheduledFailStreak: number;
  lastSuccessAt: string | null;
  lastScheduledSuccessAt: string | null;
  /** How late GitHub started the newest scheduled run, in hours. */
  lastDelayHours: number | null;
  /** The slot a missed job should have run at. */
  missedSince: string | null;
  nextDue: string | null;
  totalRuns: number;
  dispatchable: boolean;
  actionsUrl: string;
}

function outcome(r: WorkflowRun): RunMark["outcome"] {
  if (r.status && r.status !== "completed") return "running";
  if (r.conclusion === "success") return "success";
  if (r.conclusion === "cancelled" || r.conclusion === "skipped") return "cancelled";
  return "failure";
}

/** Pure: one job's state from its own runs (newest first) at `now`. */
export function summariseJob(
  job: ScheduledJob,
  runs: WorkflowRun[],
  now: Date,
  totalRuns = runs.length,
): JobSummary {
  const marks: RunMark[] = runs.map((r) => ({
    outcome: outcome(r),
    at: r.createdAt,
    event: r.event,
    url: r.url,
  }));
  const last = marks[0] ?? null;

  let failStreak = 0;
  for (const m of marks) {
    if (m.outcome === "running" || m.outcome === "cancelled") continue;
    if (m.outcome !== "failure") break;
    failStreak++;
  }
  let scheduledFailStreak = 0;
  for (const m of marks) {
    if (m.event !== "schedule" || m.outcome === "running" || m.outcome === "cancelled") continue;
    if (m.outcome !== "failure") break;
    scheduledFailStreak++;
  }
  const lastSuccess = marks.find((m) => m.outcome === "success") ?? null;
  const lastScheduledSuccess =
    marks.find((m) => m.outcome === "success" && m.event === "schedule") ?? null;

  const newestScheduled = runs.find((r) => r.event === "schedule");
  let lastDelayHours: number | null = null;
  if (newestScheduled) {
    const queued = new Date(newestScheduled.queuedAt);
    const slot = prevRun(job.crons, queued);
    if (slot) lastDelayHours = (queued.getTime() - slot.getTime()) / HOUR;
  }

  // Missed: the most recent slot older than the grace window has no run after it.
  const dueSlot = prevRun(job.crons, new Date(now.getTime() - MISSED_GRACE_HOURS * HOUR));
  const ranSince =
    dueSlot != null && runs.some((r) => new Date(r.queuedAt).getTime() >= dueSlot.getTime() - 60_000);
  const missedSince = dueSlot && !ranSince ? dueSlot.toISOString() : null;

  const finished = marks.find((m) => m.outcome !== "running" && m.outcome !== "cancelled");
  let state: JobState;
  if (!last) state = missedSince ? "missed" : "never";
  // A run in progress does not hide a failing job: until it succeeds, the last
  // finished result is the job's state.
  else if (finished?.outcome === "failure") state = "failing";
  else if (last.outcome === "running") state = "running";
  else if (missedSince) state = "missed";
  else state = "ok";

  const next = nextRun(job.crons, now);
  return {
    job,
    state,
    strip: marks.slice(0, 8).reverse(),
    last,
    failStreak,
    scheduledFailStreak,
    lastSuccessAt: lastSuccess?.at ?? null,
    lastScheduledSuccessAt: lastScheduledSuccess?.at ?? null,
    lastDelayHours,
    missedSince,
    nextDue: next ? next.toISOString() : null,
    totalRuns,
    dispatchable: DISPATCHABLE.has(job.file),
    actionsUrl: `https://github.com/incesalim/carthago/actions/workflows/${job.file}`,
  };
}

export interface JobsReport {
  configured: boolean;
  error: string | null;
  jobs: JobSummary[];
}

export async function getJobsReport(now = new Date()): Promise<JobsReport> {
  const results = await Promise.allSettled(
    SCHEDULED_JOBS.map((job) => listWorkflowRuns(job.file, 12)),
  );
  const notConfigured = results.some(
    (r) => r.status === "rejected" && r.reason instanceof GitHubNotConfigured,
  );
  if (notConfigured) return { configured: false, error: null, jobs: [] };
  const failed = results.find((r) => r.status === "rejected") as PromiseRejectedResult | undefined;
  const jobs = results.flatMap((r, i) =>
    r.status === "fulfilled" ? [summariseJob(SCHEDULED_JOBS[i], r.value.runs, now, r.value.totalCount)] : [],
  );
  return {
    configured: true,
    error: failed ? (failed.reason instanceof Error ? failed.reason.message : "GitHub request failed") : null,
    jobs,
  };
}
