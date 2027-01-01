/**
 * /admin — the control center overview.
 *
 * Built around the four questions an operator opens it for, in order:
 *   1. Needs you — what will not fix itself (admin-attention.ts decides).
 *   2. Automatic jobs — did every scheduled job run, and how late did GitHub
 *      start it? Each job's OWN run history (admin-jobs.ts).
 *   3. Data on the site / what lands next — is the published data current.
 *   4. Cost and load, readers — what the site costs and who (or what) reads it.
 * Then the audit-filing summary and the manual tools. The coverage matrix and
 * the document reader live on their own tabs (/admin/coverage, /admin/documents):
 * they are workbenches, not status.
 *
 * Read-only on view. Gated by requireAdmin(); noindex. Redesigned 2026-12-19 —
 * mockup and before/after in the project files (admin-redesign-2026-12-19).
 */
import type { Metadata } from "next";
import { getHealthReport, type SourceHealth } from "@/app/lib/admin-health";
import { getFilingSeason } from "@/app/lib/filing-season";
import { getJobsReport, JOB_GROUP_LABEL, type JobGroup, type JobSummary } from "@/app/lib/admin-jobs";
import { attentionItems, type AttentionItem } from "@/app/lib/admin-attention";
import { getCloudflareUsage, D1_WRITE_ALLOWANCE, type UsagePart } from "@/app/lib/cf-usage";
import { getTrafficSummary } from "@/app/lib/cf-analytics";
import { aheadSlots, type AheadSlots } from "@/app/lib/ahead-data";
import { coverageProblems, coverageSummary, statementTypes } from "@/app/lib/coverage";
import { AUDIT_BANKS, AUDIT_WORKFLOW } from "@/app/lib/github";
import { compact, hoursLabel, plainDate, trDate, trDue, trWhen } from "@/app/lib/admin-format";
import { AdminHeader, AdminSection, RunStrip, adminGate } from "./admin-ui";
import PurgeCacheButton from "./PurgeCacheButton";
import RunButton from "./RunButton";

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "Admin",
  robots: { index: false, follow: false },
};

const nf = new Intl.NumberFormat("en-US");

/** A lane whose cells are almost all empty is not built yet; its empties are not "missing". */
const UNBUILT_OK_SHARE = 0.05;

// ---------------------------------------------------------------------------

function Needs({ items }: { items: AttentionItem[] }) {
  if (items.length === 0) {
    return (
      <p className="py-4 text-[14px] text-muted-foreground">
        Nothing. Every scheduled job&rsquo;s latest run succeeded, none missed its slot, and no audit
        statement fails its checks.
      </p>
    );
  }
  return (
    <div>
      {items.map((it) => (
        <div
          key={it.key}
          className="grid grid-cols-1 gap-x-5 gap-y-2 border-b border-hair py-4 sm:grid-cols-[90px_minmax(0,1fr)_auto]"
        >
          <div className={`text-[12px] font-semibold ${it.severity === "fail" ? "text-negative" : "text-warning"}`}>
            {it.tag}
          </div>
          <div>
            <h3 className="text-[16px] font-semibold text-foreground">{it.title}</h3>
            <p className="mt-1 max-w-[72ch] text-[13.5px] leading-relaxed text-muted-foreground">{it.body}</p>
          </div>
          <div className="flex flex-wrap items-center gap-x-4 gap-y-2 sm:justify-end sm:pt-0.5">
            {it.actions.map((a) =>
              a.workflow ? (
                <RunButton key={a.label} workflow={a.workflow} label={it.title} text={a.label} primary={a.primary} />
              ) : (
                <a
                  key={a.label}
                  href={a.href}
                  {...(a.href?.startsWith("http") ? { target: "_blank", rel: "noreferrer" } : {})}
                  className={
                    a.primary
                      ? "rounded-md border border-border px-3 py-1 text-[13px] text-foreground hover:border-foreground"
                      : "text-[13px] text-primary hover:underline"
                  }
                >
                  {a.label}
                </a>
              ),
            )}
          </div>
        </div>
      ))}
    </div>
  );
}

function LastRun({ s, now }: { s: JobSummary; now: Date }) {
  if (!s.last) return <span className="text-faint">no runs yet</span>;
  const tone =
    s.last.outcome === "success" ? "text-positive" : s.last.outcome === "failure" ? "text-negative" : "text-muted-foreground";
  const mark = s.last.outcome === "success" ? "✓ " : s.last.outcome === "failure" ? "✗ " : "";
  return (
    <>
      <a href={s.last.url} target="_blank" rel="noreferrer" className={`${tone} hover:underline`}>
        {mark}
        {s.last.outcome === "running" ? "running since " : ""}
        {trWhen(s.last.at, now)}
      </a>
      {s.last.event !== "schedule" && <span className="ml-1 text-[12px] text-faint">manual</span>}
      {s.state === "failing" && s.lastScheduledSuccessAt ? (
        <div className="mt-0.5 text-[12px] text-faint">last good on schedule {trDate(s.lastScheduledSuccessAt, now)}</div>
      ) : s.state !== "failing" && s.scheduledFailStreak >= 2 ? (
        <div className="mt-0.5 text-[12px] text-warning">
          its last {s.scheduledFailStreak} scheduled runs failed; the next one shows if the fix holds
        </div>
      ) : s.state === "missed" ? (
        <div className="mt-0.5 text-[12px] text-negative">missed {trWhen(s.missedSince, now)}</div>
      ) : s.last.event === "schedule" && s.lastDelayHours != null && s.lastDelayHours >= 1 ? (
        <div className="mt-0.5 text-[12px] text-warning">GitHub started it {hoursLabel(s.lastDelayHours)} late</div>
      ) : null}
    </>
  );
}

function JobsTable({ jobs, now }: { jobs: JobSummary[]; now: Date }) {
  const groups: JobGroup[] = ["data", "model", "watch"];
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[860px] border-collapse text-left">
        <thead>
          <tr className="border-b border-border text-[12px] text-faint">
            <th className="py-2 pr-3 font-medium">Job</th>
            <th className="py-2 pr-3 font-medium">Schedule (Turkey time)</th>
            <th className="py-2 pr-3 font-medium">Last 8 runs</th>
            <th className="py-2 pr-3 font-medium">Last run</th>
            <th className="py-2 pr-3 font-medium">Next due</th>
            <th className="py-2 font-medium" />
          </tr>
        </thead>
        <tbody>
          {groups.map((g) => {
            const rows = jobs.filter((s) => s.job.group === g);
            if (rows.length === 0) return null;
            return [
              <tr key={`g-${g}`}>
                <td colSpan={6} className="pb-1.5 pt-5 text-[12px] font-semibold text-muted-foreground">
                  {JOB_GROUP_LABEL[g]}
                </td>
              </tr>,
              ...rows.map((s) => {
                const alert = s.state === "failing" || s.state === "missed";
                return (
                  <tr
                    key={s.job.file}
                    className={`border-b border-hair align-top text-[13.5px] ${alert ? "bg-negative/[0.05] shadow-[inset_3px_0_0_var(--negative)]" : ""}`}
                  >
                    <td className={`py-2.5 pr-3 ${alert ? "pl-3" : ""}`}>
                      <div className="font-semibold text-foreground">{s.job.label}</div>
                      <div className="mt-0.5 text-[12px] text-faint">{s.job.detail}</div>
                    </td>
                    <td className="py-2.5 pr-3 text-foreground">{s.job.scheduleText}</td>
                    <td className="py-2.5 pr-3">
                      <RunStrip marks={s.strip} />
                    </td>
                    <td className="py-2.5 pr-3">
                      <LastRun s={s} now={now} />
                    </td>
                    <td className="py-2.5 pr-3 text-foreground">{trDue(s.nextDue, now)}</td>
                    <td className="py-2.5 text-right">
                      {s.dispatchable ? (
                        <RunButton
                          workflow={s.job.file}
                          label={s.job.label}
                          banks={s.job.file === AUDIT_WORKFLOW ? AUDIT_BANKS : undefined}
                          writesD1
                        />
                      ) : (
                        <a href={s.actionsUrl} target="_blank" rel="noreferrer" className="text-[13px] text-primary hover:underline">
                          GitHub
                        </a>
                      )}
                    </td>
                  </tr>
                );
              }),
            ];
          })}
        </tbody>
      </table>
    </div>
  );
}

// ---------------------------------------------------------------------------

const SOURCE_NEXT: Record<string, (a: AheadSlots) => string | null> = {
  monthly: (a) => (a["bddk-monthly"] ? `${a["bddk-monthly"].record ?? "next month"}, ${a["bddk-monthly"].when.toLowerCase().replace(/^\w/, (c) => c.toUpperCase())}` : null),
  weekly: () => "each Friday's run",
  evds: () => "daily, Sunday–Friday",
  audit: (a) => (a["brsa-filings"] ? `${a["brsa-filings"].record ?? "next"} filings, ${a["brsa-filings"].when}` : null),
  news: () => "daily",
  news_feed: () => "hourly on weekdays",
  regulation: () => "Sundays",
};

function fmtPeriod(p: string | null): string {
  if (!p) return "—";
  const m = /^(\d{4}-\d{2}-\d{2})([ T]|$)/.exec(p);
  return m ? plainDate(m[1], false) : p;
}

function SourcesTable({ sources, ahead }: { sources: SourceHealth[]; ahead: AheadSlots }) {
  const word = (s: SourceHealth) =>
    s.key === "audit"
      ? s.latestPeriod ? { t: "Current", c: "text-positive" } : { t: "No data", c: "text-faint" }
      : s.status === "fresh"
        ? { t: "Current", c: "text-positive" }
        : s.status === "late"
          ? { t: "Late", c: "text-warning" }
          : s.status === "stale"
            ? { t: "Stale", c: "text-negative" }
            : { t: "No data", c: "text-faint" };
  return (
    <table className="w-full border-collapse text-left">
      <thead>
        <tr className="border-b border-border text-[12px] text-faint">
          <th className="py-2 pr-3 font-medium">Source</th>
          <th className="py-2 pr-3 font-medium">Latest on site</th>
          <th className="py-2 pr-3 font-medium">State</th>
          <th className="py-2 font-medium">Next expected</th>
        </tr>
      </thead>
      <tbody>
        {sources.map((s) => {
          const w = word(s);
          return (
            <tr key={s.key} className="border-b border-hair align-top text-[13.5px]">
              <td className="py-2.5 pr-3 text-foreground">{s.label}</td>
              <td className="py-2.5 pr-3 font-semibold tabular-nums text-foreground">{fmtPeriod(s.latestPeriod)}</td>
              <td className={`py-2.5 pr-3 ${w.c}`}>{w.t}</td>
              <td className="py-2.5 text-foreground">
                {SOURCE_NEXT[s.key]?.(ahead) ?? "—"}
                {s.note && <div className="mt-0.5 text-[12px] text-faint">{s.note}</div>}
              </td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}

const AHEAD_LABEL: Record<string, (record?: string) => string> = {
  mpc: () => "TCMB rate decision",
  "mpc-minutes": () => "MPC meeting summary",
  "inflation-report": () => "TCMB Inflation Report",
  fsr: () => "TCMB Financial Stability Report",
  "bddk-monthly": (r) => `BDDK monthly bulletin${r ? `, ${r}` : ""}`,
  "brsa-filings": (r) => `${r ? `${r} ` : ""}audit filings (observed lag)`,
};

function Ahead({ ahead, auditWindow, now }: { ahead: AheadSlots; auditWindow: string | null; now: Date }) {
  const rows: { date: string; when: string; what: string }[] = Object.entries(ahead).map(([k, s]) => ({
    date: s!.date,
    when: s!.when,
    what: AHEAD_LABEL[k]?.(s!.record) ?? k,
  }));
  if (auditWindow && new Date(auditWindow).getTime() - now.getTime() > 86_400_000) {
    rows.push({ date: auditWindow.slice(0, 10), when: plainDate(auditWindow.slice(0, 10)), what: "Audit job starts its daily filing window" });
  }
  rows.sort((a, b) => a.date.localeCompare(b.date));
  if (rows.length === 0) return <p className="py-3 text-[13px] text-faint">No dated releases could be derived.</p>;
  return (
    <table className="w-full border-collapse text-left">
      <tbody>
        {rows.map((r) => (
          <tr key={`${r.date}-${r.what}`} className="border-b border-hair text-[13.5px]">
            <td className="w-[140px] py-2.5 pr-3 tabular-nums text-foreground">
              {/[~–]/.test(r.when) ? r.when.replace(/\b([A-Z])([A-Z]+)\b/g, (_, a, b) => a + b.toLowerCase()) : plainDate(r.date)}
            </td>
            <td className="py-2.5 text-foreground">{r.what}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

// ---------------------------------------------------------------------------

function Fig({ label, value, note, muted }: { label: string; value: string; note?: React.ReactNode; muted?: boolean }) {
  return (
    <div className="border-hair py-3 pr-4 sm:border-r sm:last:border-r-0">
      <div className="text-[12px] text-faint">{label}</div>
      <div className={`mt-0.5 text-[26px] font-semibold tracking-[-0.02em] tabular-nums ${muted ? "text-muted-foreground" : "text-foreground"}`}>
        {value}
      </div>
      {note && <div className="mt-0.5 text-[12px] leading-snug text-muted-foreground">{note}</div>}
    </div>
  );
}

function Bars({ part, label, cycleStart }: { part: UsagePart; label: string; cycleStart: string }) {
  if (!part.ok) {
    return (
      <div>
        <div className="text-[13px] font-semibold text-foreground">{label}</div>
        <p className="mt-2 text-[12.5px] text-faint">Not readable with the current analytics token{part.error ? ` (${part.error})` : ""}.</p>
      </div>
    );
  }
  const days = part.days.slice(-31);
  const max = Math.max(1, ...days.map((d) => d.value));
  return (
    <div>
      <div className="flex items-baseline justify-between">
        <span className="text-[13px] font-semibold text-foreground">{label}</span>
        <span className="text-[12px] tabular-nums text-faint">peak {compact(max)}</span>
      </div>
      <div className="mt-2 flex h-[96px] items-end gap-[2px]" role="img" aria-label={`${label}, last ${days.length} days, peak ${compact(max)}`}>
        {days.map((d) => (
          <div
            key={d.date}
            title={`${plainDate(d.date)}: ${nf.format(d.value)}`}
            className={`flex-1 rounded-t-[2px] ${d.date >= cycleStart ? "bg-primary" : "bg-context"}`}
            style={{ height: `${Math.max(1.5, (d.value / max) * 100)}%` }}
          />
        ))}
      </div>
      <div className="mt-1 flex justify-between text-[11px] tabular-nums text-faint">
        <span>{days[0] ? plainDate(days[0].date, false) : ""}</span>
        <span>{days.at(-1) ? plainDate(days.at(-1)!.date, false) : ""}</span>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------

export default async function AdminPage({ searchParams }: { searchParams: Promise<{ error?: string }> }) {
  const sp = await searchParams;
  const gate = await adminGate(sp?.error);
  if (gate) return gate;

  const now = new Date();
  const [{ sources }, season, jobsReport, usage, traffic, ahead, types, summary, problems] = await Promise.all([
    getHealthReport(),
    getFilingSeason(now),
    getJobsReport(now),
    getCloudflareUsage(31, now),
    getTrafficSummary(7),
    aheadSlots(now),
    statementTypes(),
    coverageSummary(),
    coverageProblems(),
  ]);

  const label = new Map(types.map((t) => [t.key, t.label]));
  const statementLabel = (k: string) => label.get(k) ?? k;

  // Coverage: errors, real missing, and empties in lanes that are not built yet.
  const lane = new Map<string, { ok: number; expected: number; missing: number; error: number }>();
  for (const r of summary) {
    const l = lane.get(r.statement_type) ?? { ok: 0, expected: 0, missing: 0, error: 0 };
    if (r.status !== "not_expected") l.expected += r.n;
    if (r.status === "ok" || r.status === "manual") l.ok += r.n;
    if (r.status === "missing") l.missing += r.n;
    if (r.status === "error") l.error += r.n;
    lane.set(r.statement_type, l);
  }
  const unbuilt = [...lane.entries()].filter(([, l]) => l.expected > 0 && l.ok / l.expected < UNBUILT_OK_SHARE);
  const unbuiltKeys = new Set(unbuilt.map(([k]) => k));
  const unbuiltEmpty = unbuilt.reduce((n, [, l]) => n + l.missing, 0);
  const realMissing = [...lane.entries()].filter(([k]) => !unbuiltKeys.has(k)).reduce((n, [, l]) => n + l.missing, 0);
  const errors = problems.filter((p) => p.status === "error");

  const cycleWritten = usage.d1Written.ok
    ? usage.d1Written.days.filter((d) => d.date >= usage.cycleStart).reduce((n, d) => n + d.value, 0)
    : null;
  const items = attentionItems({
    jobs: jobsReport.jobs,
    sources,
    coverageErrors: errors.map((e) => ({ bank: e.bank_ticker, statement: e.statement_type, period: e.period, kind: e.kind })),
    statementLabel,
    d1WrittenCycle: cycleWritten,
    d1Allowance: D1_WRITE_ALLOWANCE,
    now,
  });

  const jobsOk = jobsReport.jobs.filter((s) => s.state === "ok" || s.state === "running").length;
  const sourcesOk = sources.every((s) => s.key === "audit" || s.status === "fresh");
  const verdictLead =
    items.length === 0 ? "Nothing needs you." : `${items.length === 1 ? "One thing needs" : `${["Two", "Three", "Four", "Five"][items.length - 2] ?? items.length} things need`} you.`;
  const verdictRest = jobsReport.configured
    ? `${jobsOk} of ${jobsReport.jobs.length} scheduled jobs are fine, and ${sourcesOk ? "every source on the site is current" : "some sources on the site are behind"}.`
    : "Job status needs the GitHub token (GITHUB_DISPATCH_TOKEN).";

  // Cost figures.
  const lastFull = (p: UsagePart) => (p.ok && p.days.length >= 2 ? p.days.at(-2)! : null);
  const reqDay = lastFull(usage.requests);
  const readDay = lastFull(usage.d1Read);
  const req7 = usage.requests.ok ? usage.requests.days.slice(-8, -1).reduce((n, d) => n + d.value, 0) : null;
  const humanShare = req7 && traffic.configured && traffic.pageViews > 0 ? traffic.pageViews / req7 : null;

  // Audit window: when the audit job next runs, if that is a window opening.
  const auditJob = jobsReport.jobs.find((s) => s.job.file === AUDIT_WORKFLOW);
  const w = season.window;

  return (
    <main className="mx-auto w-full max-w-[1200px] px-4 py-7 sm:px-6 lg:px-8">
      <AdminHeader active="overview" right={<span>Checked {trWhen(now.toISOString(), now)} Turkey time</span>} />

      <p className="mt-8 max-w-[900px] text-[28px] font-semibold leading-[1.18] tracking-[-0.02em] text-foreground">
        <span className={items.some((i) => i.severity === "fail") ? "text-negative" : items.length ? "text-warning" : ""}>
          {verdictLead}
        </span>{" "}
        {verdictRest}
      </p>

      <AdminSection title="Needs you" question="only what will not fix itself" className="mt-9">
        <Needs items={items} />
      </AdminSection>

      <AdminSection title="Automatic jobs" question="did everything run?">
        <p className="mb-1 max-w-[80ch] text-[13px] leading-relaxed text-muted-foreground">
          Every scheduled GitHub Actions job with its last eight runs, oldest on the left. GitHub starts
          scheduled runs hours after the time in the file, so a job counts as missed only after a full
          day without a run.
        </p>
        {!jobsReport.configured ? (
          <p className="py-3 text-[13px] text-muted-foreground">
            GitHub control is not configured: add a fine-grained PAT (Actions read and write) as{" "}
            <code className="rounded bg-muted px-1">GITHUB_DISPATCH_TOKEN</code>.
          </p>
        ) : (
          <>
            {jobsReport.error && (
              <p className="py-2 text-[13px] text-warning">Some jobs could not be read from GitHub: {jobsReport.error}</p>
            )}
            <JobsTable jobs={jobsReport.jobs} now={now} />
          </>
        )}
        <p className="mt-2 text-[12px] text-faint">
          Manual-only jobs are under Tools below, re-extraction is on the Coverage tab, analyst runs are on Agents.
        </p>
      </AdminSection>

      <div className="grid grid-cols-1 gap-x-12 lg:grid-cols-[1.3fr_1fr]">
        <AdminSection title="Data on the site" question="is it current?">
          <SourcesTable sources={sources} ahead={ahead} />
        </AdminSection>
        <AdminSection title="What lands next" question="TCMB calendar and filing history">
          <Ahead ahead={ahead} auditWindow={auditJob?.nextDue ?? null} now={now} />
        </AdminSection>
      </div>

      <AdminSection id="cost" title="Cost and load" question={`billing cycle from ${plainDate(usage.cycleStart, false)} · Cloudflare analytics`}>
        <p className="mb-1 max-w-[80ch] text-[13px] leading-relaxed text-muted-foreground">
          Rows written to D1 are the cost centre, and since August nothing refuses a large write. Reads
          and requests count too: December&rsquo;s jump came from crawlers, not from writes. Spend in
          dollars is only on the{" "}
          <a href="https://dash.cloudflare.com/?to=/:account/billing/billable-usage" target="_blank" rel="noreferrer" className="text-primary underline underline-offset-2">
            Billing page
          </a>
          .
        </p>
        {!usage.configured ? (
          <p className="py-3 text-[13px] text-muted-foreground">Cloudflare analytics credentials are not set (CF_ANALYTICS_TOKEN, CF_ACCOUNT_TAG).</p>
        ) : (
          <>
            <div className="grid grid-cols-2 border-b border-hair sm:grid-cols-4">
              <Fig
                label="Worker requests, yesterday"
                value={reqDay ? compact(reqDay.value) : "—"}
                muted={!reqDay}
                note={reqDay ? plainDate(reqDay.date) : "not readable"}
              />
              <Fig
                label="D1 rows read, yesterday"
                value={readDay ? compact(readDay.value) : "—"}
                muted={!readDay}
                note={readDay ? plainDate(readDay.date) : "not readable"}
              />
              <Fig
                label="D1 rows written, this cycle"
                value={cycleWritten != null ? compact(cycleWritten) : "—"}
                muted={cycleWritten == null}
                note={
                  cycleWritten != null
                    ? `${((cycleWritten / D1_WRITE_ALLOWANCE) * 100).toFixed(cycleWritten / D1_WRITE_ALLOWANCE < 0.1 ? 1 : 0)}% of the 50M included`
                    : "not readable"
                }
              />
              <Fig
                label="Human share of requests"
                value={humanShare != null ? (humanShare < 0.01 ? "<1%" : `${Math.round(humanShare * 100)}%`) : "—"}
                muted={humanShare == null}
                note="beacon page views ÷ Worker requests, last 7 days"
              />
            </div>
            <div className="mt-5 grid grid-cols-1 gap-8 md:grid-cols-3">
              <Bars part={usage.requests} label="Worker requests per day" cycleStart={usage.cycleStart} />
              <Bars part={usage.d1Read} label="D1 rows read per day" cycleStart={usage.cycleStart} />
              <Bars part={usage.d1Written} label="D1 rows written per day" cycleStart={usage.cycleStart} />
            </div>
            <p className="mt-2 text-[12px] text-faint">Last 31 days; blue bars are this billing cycle. This database and this Worker only.</p>
          </>
        )}
      </AdminSection>

      <AdminSection title="Readers" question={`last ${traffic.rangeDays} days · cookieless beacon`}>
        {!traffic.configured || traffic.error ? (
          <p className="py-3 text-[13px] text-muted-foreground">
            Web Analytics {traffic.error ? `could not be read (${traffic.error})` : "is not configured"}.
          </p>
        ) : (
          <div className="grid grid-cols-2 border-b border-hair sm:grid-cols-[1fr_1fr_2fr]">
            <Fig label="Human page views" value={nf.format(traffic.pageViews)} note="a floor: ad blockers (yours too) hide the beacon" />
            <Fig
              label="Visits"
              value={nf.format(traffic.visits)}
              note={(() => {
                const top = [...traffic.daily].sort((a, b) => b.views - a.views)[0];
                return top ? `busiest day ${plainDate(top.date)} (${top.views} views)` : undefined;
              })()}
            />
            <div className="col-span-2 py-3 sm:col-span-1">
              <div className="text-[12px] text-faint">Most read</div>
              <p className="mt-1.5 text-[13px] leading-relaxed text-foreground">
                {traffic.topPaths.length
                  ? traffic.topPaths.map((p) => `${p.path} ${p.views}`).join(" · ")
                  : "no page views recorded"}
              </p>
            </div>
          </div>
        )}
      </AdminSection>

      <AdminSection title="Audit filings" question="the quarterly BRSA reports">
        <div className="grid grid-cols-1 gap-8 pt-2 md:grid-cols-3">
          <div>
            <div className="text-[14px] font-semibold text-foreground">Season</div>
            <div className="mt-1 text-[24px] font-semibold tracking-[-0.02em] text-foreground">
              {w.period} {w.open ? `open, day ${w.dayOfWindow}` : "closed"}
            </div>
            <p className="mt-1 text-[13px] leading-relaxed text-muted-foreground">
              {season.counts.extracted} banks extracted
              {season.counts.partial ? `, ${season.counts.partial} partly` : ""}
              {season.counts.none ? `, ${season.counts.none} not yet` : ""}. Window {plainDate(w.opensISO, false)} → {plainDate(w.closesISO, false)}.
              {!w.open && auditJob?.nextDue ? ` The audit job next runs ${trDue(auditJob.nextDue, now)}; filings outside the window need a manual run.` : ""}
            </p>
          </div>
          <div>
            <div className="text-[14px] font-semibold text-foreground">Checks</div>
            <div className="mt-1 text-[24px] font-semibold tracking-[-0.02em] tabular-nums text-foreground">
              <span className={errors.length ? "text-negative" : "text-positive"}>{nf.format(errors.length)} failing</span>
              <span className="text-faint"> · </span>
              {nf.format(realMissing)} missing
            </div>
            <p className="mt-1 text-[13px] leading-relaxed text-muted-foreground">
              {unbuilt.length > 0 && (
                <>
                  Plus {nf.format(unbuiltEmpty)} empty cells in {unbuilt.length} lanes that are not built yet (
                  {unbuilt.map(([k]) => statementLabel(k)).join(", ")}); those are not counted as missing.{" "}
                </>
              )}
              <a href="/admin/coverage?list=site" className="text-primary underline underline-offset-2">Open Coverage</a>
            </p>
          </div>
          <div>
            <div className="text-[14px] font-semibold text-foreground">Source documents</div>
            <div className="mt-1 text-[24px] font-semibold tracking-[-0.02em] tabular-nums text-foreground">
              {nf.format(sources.find((s) => s.key === "audit")?.rowCount ?? 0)} filings
            </div>
            <p className="mt-1 text-[13px] leading-relaxed text-muted-foreground">
              Each filing&rsquo;s PDF, page structure, tables and notes can be read and searched.{" "}
              <a href="/admin/documents" className="text-primary underline underline-offset-2">Open Documents</a>
            </p>
          </div>
        </div>
      </AdminSection>

      <AdminSection title="Tools" question="manual actions">
        <div className="grid grid-cols-1 gap-8 pt-2 sm:grid-cols-2 lg:grid-cols-4">
          <div>
            <h3 className="text-[14px] font-semibold text-foreground">Acquire audit PDFs</h3>
            <p className="mb-2 mt-1 text-[13px] leading-relaxed text-muted-foreground">
              Download newly published audit PDFs to R2 without extracting them.
            </p>
            <RunButton workflow="acquire-audit.yml" label="Acquire audit PDFs" />
          </div>
          <div>
            <h3 className="text-[14px] font-semibold text-foreground">Purge cache</h3>
            <p className="mb-2 mt-1 text-[13px] leading-relaxed text-muted-foreground">
              Drop cached pages and queries after a manual data fix.
            </p>
            <PurgeCacheButton />
          </div>
          <div>
            <h3 className="text-[14px] font-semibold text-foreground">Sector deck</h3>
            <p className="mb-2 mt-1 text-[13px] leading-relaxed text-muted-foreground">
              The monthly sector outlook as nine slides, from the same figures as the home page.
            </p>
            <span className="flex flex-wrap gap-x-4 gap-y-1 text-[13px]">
              <a href="/api/presentation?lang=tr&print=1" target="_blank" rel="noopener noreferrer" className="text-primary hover:underline">PDF · Türkçe</a>
              <a href="/api/presentation?lang=en&print=1" target="_blank" rel="noopener noreferrer" className="text-primary hover:underline">PDF · English</a>
              <a href="/api/presentation?lang=tr" target="_blank" rel="noopener noreferrer" className="text-primary hover:underline">Preview</a>
            </span>
          </div>
          <div>
            <h3 className="text-[14px] font-semibold text-foreground">Research</h3>
            <p className="mb-2 mt-1 text-[13px] leading-relaxed text-muted-foreground">
              Sector signals worth investigating, and the model-driven agents.
            </p>
            <span className="flex gap-4 text-[13px]">
              <a href="/admin/signals" className="text-primary hover:underline">Signals</a>
              <a href="/admin/agents" className="text-primary hover:underline">Agents</a>
            </span>
          </div>
        </div>
      </AdminSection>

      <footer className="mt-12 border-t border-hair pt-3 text-[12px] leading-relaxed text-faint">
        Read on view: D1 for the data state, GitHub Actions for jobs (each job&rsquo;s own run history),
        Cloudflare analytics for cost and readers. Only the Run, Purge and dispatch buttons change
        anything. Times are Turkey time.
      </footer>
    </main>
  );
}
