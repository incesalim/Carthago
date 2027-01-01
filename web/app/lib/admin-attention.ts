/**
 * "Needs you" — the short list at the top of /admin.
 *
 * Only things that will not fix themselves get a line: a scheduled job whose
 * latest run failed, a job that missed its slot by more than a day, a source
 * that went stale without its job already being listed, audit cells failing
 * their checks, and D1 writes eating the cycle's allowance. Each item says what
 * happened in facts (dates, counts) and carries the one action that helps.
 *
 * Pure: the page gathers the inputs, this decides. Tested in
 * admin-attention.test.ts against the Dec 2026 state that motivated it (the
 * regulation briefing's seven failed Sundays went unseen on the old page).
 */
import type { JobSummary } from "./admin-jobs";
import type { SourceHealth } from "./admin-health";
import { trDate, trWhen } from "./admin-format";

export type Severity = "fail" | "warn";

export interface AttentionAction {
  label: string;
  href?: string;
  /** Dispatch this workflow (allow-listed) instead of following a link. */
  workflow?: string;
  primary?: boolean;
}

export interface AttentionItem {
  key: string;
  severity: Severity;
  tag: string;
  title: string;
  body: string;
  actions: AttentionAction[];
}

export interface CoverageError {
  bank: string;
  statement: string;
  period: string;
  kind: string;
}

/** Which job keeps each health source fresh, so one problem is one line. */
const SOURCE_JOB: Record<string, string> = {
  monthly: "refresh-bddk-bulletins.yml",
  weekly: "refresh-bddk-bulletins.yml",
  evds: "refresh-evds-daily.yml",
  news: "refresh-news-daily.yml",
  news_feed: "refresh-news-feed.yml",
  regulation: "summarize-regulations.yml",
};

function jobItem(s: JobSummary, now: Date): AttentionItem | null {
  const label = s.job.label;
  const actions: AttentionAction[] = [];
  if (s.last) actions.push({ label: "Open last run", href: s.last.url });
  if (s.dispatchable) actions.push({ label: "Run again", workflow: s.job.file, primary: true });
  else actions.push({ label: "Run in GitHub", href: s.actionsUrl, primary: true });

  if (s.state === "failing") {
    const sched = s.scheduledFailStreak;
    const title =
      sched >= 2
        ? `${label} has failed its last ${sched} scheduled runs`
        : s.failStreak >= 2
          ? `${label} has failed its last ${s.failStreak} runs`
          : `${label} failed its last run`;
    const parts: string[] = [];
    const lastDone = s.strip.findLast((m) => m.outcome === "success" || m.outcome === "failure");
    if (s.last?.outcome === "running") parts.push(`A run started ${trWhen(s.last.at, now)} is still going.`);
    if (lastDone) parts.push(`Last finished run ${trWhen(lastDone.at, now)}${lastDone.event === "schedule" ? "" : " (manual)"} failed.`);
    if (s.lastSuccessAt) parts.push(`Last success ${trWhen(s.lastSuccessAt, now)}.`);
    else parts.push("No success in the last eight runs.");
    if (s.lastScheduledSuccessAt && s.lastScheduledSuccessAt !== s.lastSuccessAt) {
      parts.push(`Last success on schedule ${trDate(s.lastScheduledSuccessAt, now)}.`);
    }
    return {
      key: `job:${s.job.file}`,
      severity: "fail",
      tag: "Failing",
      title,
      body: parts.join(" "),
      actions,
    };
  }
  if (s.state === "missed") {
    return {
      key: `job:${s.job.file}`,
      severity: "fail",
      tag: "Missed",
      title: `${label} did not run when it was due`,
      body: `It was due ${trWhen(s.missedSince, now)} and has not run since${
        s.last ? `; the last run was ${trWhen(s.last.at, now)}` : ""
      }. GitHub starts schedules late, but not a full day late; check that the workflow is enabled.`,
      actions,
    };
  }
  return null;
}

export function attentionItems(input: {
  jobs: JobSummary[];
  sources: SourceHealth[];
  coverageErrors: CoverageError[];
  statementLabel: (key: string) => string;
  d1WrittenCycle: number | null;
  d1Allowance: number;
  now: Date;
}): AttentionItem[] {
  const { jobs, sources, coverageErrors, statementLabel, d1WrittenCycle, d1Allowance, now } = input;
  const items: AttentionItem[] = [];

  for (const s of jobs) {
    const item = jobItem(s, now);
    if (item) items.push(item);
  }
  const listedJobs = new Set(items.map((i) => i.key));

  for (const src of sources) {
    if (src.key === "audit") continue; // the coverage line below covers audit
    if (src.status !== "stale" && src.status !== "late") continue;
    const job = SOURCE_JOB[src.key];
    if (job && listedJobs.has(`job:${job}`)) continue;
    items.push({
      key: `source:${src.key}`,
      severity: src.status === "stale" ? "fail" : "warn",
      tag: src.status === "stale" ? "Stale" : "Late",
      title: `${src.label} is ${src.status === "stale" ? "stale" : "running late"}`,
      body: `Latest on the site: ${src.latestPeriod ?? "nothing"}.${src.note ? ` ${src.note}.` : ""}`,
      actions: job ? [{ label: "Run the job", workflow: job, primary: true }] : [],
    });
  }

  if (coverageErrors.length > 0) {
    // Group by bank + statement so ISCTR's five NPL-movement cells read as one fact.
    const groups = new Map<string, { bank: string; statement: string; periods: Set<string>; n: number }>();
    for (const e of coverageErrors) {
      const k = `${e.bank}|${e.statement}`;
      const g = groups.get(k) ?? { bank: e.bank, statement: e.statement, periods: new Set(), n: 0 };
      g.periods.add(e.period);
      g.n++;
      groups.set(k, g);
    }
    const parts = [...groups.values()]
      .sort((a, b) => b.n - a.n || a.bank.localeCompare(b.bank) || a.statement.localeCompare(b.statement))
      .map((g) => {
        const periods = [...g.periods].sort();
        const when = periods.length === 1 ? periods[0] : `${periods[0]}–${periods.at(-1)}`;
        return `${g.bank} ${statementLabel(g.statement)}, ${when}${g.n > 1 ? ` (${g.n})` : ""}`;
      });
    const shown = parts.slice(0, 5);
    items.push({
      key: "coverage",
      severity: "fail",
      tag: `${coverageErrors.length} ${coverageErrors.length === 1 ? "cell" : "cells"}`,
      title: `${coverageErrors.length} audit ${coverageErrors.length === 1 ? "statement fails" : "statements fail"} their checks`,
      body: `${shown.join(" · ")}${parts.length > shown.length ? ` · and ${parts.length - shown.length} more` : ""}. Each cell opens with the failed check and a re-extract button.`,
      actions: [{ label: "Open in Coverage", href: "/admin/coverage?list=site", primary: true }],
    });
  }

  if (d1WrittenCycle != null && d1WrittenCycle > d1Allowance * 0.5) {
    const share = Math.round((d1WrittenCycle / d1Allowance) * 100);
    items.push({
      key: "d1-writes",
      severity: d1WrittenCycle > d1Allowance * 0.8 ? "fail" : "warn",
      tag: `${share}%`,
      title: `D1 writes have used ${share}% of this cycle's allowance`,
      body: "Rows written are the cost centre and nothing refuses a large push any more. Find the job that wrote them before the next run repeats it.",
      actions: [{ label: "See cost and load", href: "#cost" }],
    });
  }

  return items.sort((a, b) => (a.severity === b.severity ? 0 : a.severity === "fail" ? -1 : 1));
}
