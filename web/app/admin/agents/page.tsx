/**
 * /admin/agents — the model-driven lanes, read as an operator reads them:
 * is each one working, is anyone using it, what does a run write, how to run it.
 *
 * Run state comes from each agent's OWN workflow history (listWorkflowRuns).
 * Until 2026-12-19 this page read the newest 50 runs in the whole repository,
 * which CI and deploys fill, so agents that had run 14–20 times showed "never
 * dispatched". The Q&A bot has no workflow; its use is read from D1 `bot_usage`.
 *
 * The roster stays hand-authored in `app/lib/agents-registry.ts` (CI-gated
 * against the workflows). The stage diagrams moved under "How it works".
 */
import type { Metadata } from "next";
import { AGENTS, type AgentDef } from "@/app/lib/agents-registry";
import { GitHubNotConfigured, listWorkflowRuns, type WorkflowHistory } from "@/app/lib/github";
import { allDirect } from "@/app/lib/db";
import { plainDate, trDate, trWhen } from "@/app/lib/admin-format";
import { AdminHeader, AdminSection, RunStrip, adminGate } from "../admin-ui";
import AgentFlow from "./AgentFlow";
import AgentRunControls from "./AgentRunControls";

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "Agents · Admin",
  robots: { index: false, follow: false },
};

const IDLE_DAYS = 30;
const DAY = 86_400_000;

type Outcome = "success" | "failure" | "cancelled" | "running";

interface AgentState {
  agent: AgentDef;
  history: WorkflowHistory | null;
  marks: { outcome: Outcome; at: string; event: string; url: string }[];
  lastAt: string | null;
  lastGoodAt: string | null;
  failing: boolean;
  idle: boolean;
}

interface BotUse {
  last30: number;
  lastDay: string | null;
  previousDay: string | null;
  peak: { day: string; n: number } | null;
}

function outcomeOf(status: string | null, conclusion: string | null): Outcome {
  if (status && status !== "completed") return "running";
  if (conclusion === "success") return "success";
  if (conclusion === "cancelled" || conclusion === "skipped") return "cancelled";
  return "failure";
}

async function botUse(now: Date): Promise<BotUse | null> {
  try {
    const rows = await allDirect<{ day: string; n: number }>(
      "SELECT day, SUM(count) AS n FROM bot_usage GROUP BY day ORDER BY day DESC LIMIT 400",
    );
    const since = new Date(now.getTime() - 30 * DAY).toISOString().slice(0, 10);
    const peak = rows.reduce<{ day: string; n: number } | null>((p, r) => (!p || r.n > p.n ? r : p), null);
    return {
      last30: rows.filter((r) => r.day >= since).reduce((n, r) => n + r.n, 0),
      lastDay: rows[0]?.day ?? null,
      previousDay: rows[1]?.day ?? null,
      peak,
    };
  } catch {
    return null;
  }
}

function list(names: string[]): string {
  if (names.length <= 1) return names.join("");
  return `${names.slice(0, -1).join(", ")} and ${names.at(-1)}`;
}

export default async function AgentsPage() {
  const gate = await adminGate();
  if (gate) return gate;

  const now = new Date();
  const [histories, bot] = await Promise.all([
    Promise.allSettled(AGENTS.map((a) => (a.workflowFile ? listWorkflowRuns(a.workflowFile, 8) : Promise.resolve(null)))),
    botUse(now),
  ]);

  const rejected = histories.filter((r): r is PromiseRejectedResult => r.status === "rejected");
  const configured = !rejected.some((r) => r.reason instanceof GitHubNotConfigured);
  const firstError = rejected.find((r) => !(r.reason instanceof GitHubNotConfigured));
  const ghError = firstError
    ? firstError.reason instanceof Error ? firstError.reason.message : "GitHub request failed"
    : null;

  const states: AgentState[] = AGENTS.map((agent, i) => {
    const r = histories[i];
    const history: WorkflowHistory | null = r.status === "fulfilled" ? r.value : null;
    const marks = (history?.runs ?? []).map((run) => ({
      outcome: outcomeOf(run.status, run.conclusion),
      at: run.createdAt,
      event: run.event,
      url: run.url,
    }));
    const finished = marks.find((m) => m.outcome === "success" || m.outcome === "failure");
    const lastAt = agent.runtime === "worker" ? (bot?.lastDay ?? null) : (marks[0]?.at ?? null);
    return {
      agent,
      history,
      marks,
      lastAt,
      lastGoodAt: marks.find((m) => m.outcome === "success")?.at ?? null,
      failing: agent.status === "live" && finished?.outcome === "failure",
      idle: agent.status !== "retired" && lastAt != null && now.getTime() - new Date(lastAt).getTime() > IDLE_DAYS * DAY,
    };
  });

  // Live first, failing first within that; then evaluation; what is no longer used comes last.
  const rank = (s: AgentState) => (s.agent.status === "live" ? 0 : s.agent.status === "evaluation" ? 2 : s.agent.status === "planned" ? 3 : 4) - (s.failing ? 1 : 0);
  const ordered = [...states].sort((a, b) => rank(a) - rank(b));

  const failing = ordered.filter((s) => s.failing);
  const idle = ordered.filter((s) => s.agent.runtime === "actions" && s.idle && !s.failing);
  const sentences: string[] = [];
  if (failing.length) {
    const publisher = failing.find((s) => s.agent.writes === "d1");
    sentences.push(
      publisher && AGENTS.filter((a) => a.writes === "d1").length === 1
        ? "The only agent that publishes is failing."
        : `${list(failing.map((s) => s.agent.name))} ${failing.length === 1 ? "is" : "are"} failing.`,
    );
  }
  if (idle.length) {
    const latest = idle.map((s) => s.lastAt!).sort().at(-1)!;
    sentences.push(`${list(idle.map((s) => s.agent.name))} ${idle.length === 1 ? "has" : "have"} not run since ${trDate(latest, now)}.`);
  }
  if (bot) sentences.push(`The Telegram bot answered ${bot.last30} ${bot.last30 === 1 ? "question" : "questions"} in the last 30 days.`);
  const lead = failing.length ? sentences.shift()! : null;

  return (
    <main className="mx-auto w-full max-w-[1200px] px-4 py-7 sm:px-6 lg:px-8">
      <AdminHeader active="agents" right={<span>Checked {trWhen(now.toISOString(), now)} Turkey time</span>} />

      <p className="mt-8 max-w-[920px] text-[28px] font-semibold leading-[1.18] tracking-[-0.02em] text-foreground">
        {lead && <span className="text-negative">{lead} </span>}
        {sentences.join(" ") || "Every agent's latest run succeeded."}
      </p>
      <p className="mt-2 text-[14px] text-muted-foreground">
        {AGENTS.filter((a) => a.status !== "retired").length} model-driven lanes in use. For each: is it working, is anyone using it, what a run writes, and how to run it.
      </p>

      {!configured && (
        <p className="mt-4 text-[13px] text-muted-foreground">
          GitHub control is not configured (<code className="rounded bg-muted px-1">GITHUB_DISPATCH_TOKEN</code>), so run history is missing below.
        </p>
      )}
      {ghError && <p className="mt-4 text-[13px] text-warning">Some run history could not be read from GitHub: {ghError}</p>}

      <AdminSection title="At a glance" question="run history from GitHub Actions · bot use from D1" className="mt-9">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[820px] border-collapse text-left">
            <thead>
              <tr className="border-b border-border text-[12px] text-faint">
                <th className="py-2 pr-3 font-medium">Agent</th>
                <th className="py-2 pr-3 font-medium">What it produces</th>
                <th className="py-2 pr-3 font-medium">Last 8 runs</th>
                <th className="py-2 pr-3 font-medium">Last run</th>
                <th className="py-2 font-medium">Writes</th>
              </tr>
            </thead>
            <tbody>
              {ordered.map((s) => (
                <tr
                  key={s.agent.id}
                  className={`border-b border-hair align-top text-[13.5px] ${s.failing ? "bg-negative/[0.05] shadow-[inset_3px_0_0_var(--negative)]" : ""}`}
                >
                  <td className={`py-2.5 pr-3 ${s.failing ? "pl-3" : ""}`}>
                    <a href={`#${s.agent.id}`} className="font-semibold text-foreground hover:underline">{s.agent.name}</a>
                    <div className="mt-0.5 text-[12px] text-faint">
                      {s.agent.status === "evaluation" ? "in evaluation · " : s.agent.status === "retired" ? "not in use · " : ""}
                      {s.agent.runtime === "worker" ? "answers per message" : s.agent.workflowFile === "summarize-regulations.yml" ? "weekly, Sunday 09:00" : "manual"}
                    </div>
                  </td>
                  <td className="py-2.5 pr-3 text-foreground">{s.agent.tagline}</td>
                  <td className="py-2.5 pr-3">
                    {s.agent.runtime === "worker" ? (
                      <span className="text-[12px] text-faint">no runs; it answers per message</span>
                    ) : (
                      <RunStrip marks={[...s.marks].reverse()} />
                    )}
                  </td>
                  <td className="py-2.5 pr-3">
                    {s.agent.runtime === "worker" ? (
                      bot ? (
                        <>
                          <span className="text-foreground">{bot.lastDay ? plainDate(bot.lastDay, false) : "never"}</span>
                          <div className="mt-0.5 text-[12px] text-faint">
                            {bot.last30} {bot.last30 === 1 ? "question" : "questions"} in 30 days
                            {bot.previousDay ? ` · before that ${plainDate(bot.previousDay, false)}` : ""}
                          </div>
                        </>
                      ) : (
                        <span className="text-faint">usage not readable</span>
                      )
                    ) : s.marks[0] ? (
                      <>
                        <a
                          href={s.marks[0].url}
                          target="_blank"
                          rel="noreferrer"
                          className={`hover:underline ${s.marks[0].outcome === "success" ? "text-positive" : s.marks[0].outcome === "failure" ? "text-negative" : "text-muted-foreground"}`}
                        >
                          {s.marks[0].outcome === "success" ? "✓ " : s.marks[0].outcome === "failure" ? "✗ " : ""}
                          {trWhen(s.marks[0].at, now)}
                        </a>
                        {s.marks[0].event !== "schedule" && <span className="ml-1 text-[12px] text-faint">manual</span>}
                        <div className="mt-0.5 text-[12px] text-faint">
                          {s.failing && s.lastGoodAt ? `last good ${trDate(s.lastGoodAt, now)} · ` : ""}
                          {s.history?.totalCount ?? 0} runs in all
                        </div>
                      </>
                    ) : (
                      <span className="text-faint">never run</span>
                    )}
                  </td>
                  <td className={`py-2.5 ${s.agent.writes === "d1" ? "font-semibold text-warning" : "text-foreground"}`}>
                    {s.agent.writes === "d1" ? "D1, publishes" : s.agent.writes === "artifacts" ? "files only" : "nothing"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="mt-2 text-[12px] text-faint">
          Grey in a strip is a cancelled run. Red means &ldquo;read the log&rdquo;, not always &ldquo;broken&rdquo;. Model spend per run is not recorded anywhere yet.
        </p>
      </AdminSection>

      <AdminSection title="Agents" question="what each one is for, and how to run it">
        {ordered.map((s, i) => {
          const a = s.agent;
          const stateWord = a.status === "retired"
            ? { t: "Not in use", c: "text-muted-foreground" }
            : s.failing
            ? { t: `Failing · last good ${s.lastGoodAt ? trDate(s.lastGoodAt, now) : "not in the last 8 runs"}`, c: "text-negative" }
            : a.runtime === "worker" && bot && bot.last30 < 10
              ? { t: "Live · barely used", c: "text-muted-foreground" }
              : s.idle && s.lastAt
                ? { t: `${a.status === "evaluation" ? "In evaluation · " : ""}idle since ${trDate(s.lastAt, now)}`, c: "text-muted-foreground" }
                : { t: a.status === "evaluation" ? "In evaluation" : "Live", c: "text-positive" };
          return (
            <article
              key={a.id}
              id={a.id}
              className={`grid scroll-mt-6 grid-cols-1 gap-x-10 gap-y-4 py-5 lg:grid-cols-[minmax(0,1fr)_340px] ${i < ordered.length - 1 ? "border-b border-hair" : ""}`}
            >
              <div>
                <h3 className="flex flex-wrap items-baseline gap-x-3 text-[18px] font-semibold text-foreground">
                  {a.name}
                  <span className={`text-[12px] font-semibold ${stateWord.c}`}>{stateWord.t}</span>
                </h3>
                <dl className="mt-3 grid grid-cols-[130px_minmax(0,1fr)] gap-x-4 gap-y-1.5 text-[13.5px] leading-relaxed">
                  <dt className="text-faint">Answers</dt>
                  <dd className="text-foreground">{a.question}</dd>
                  <dt className="text-faint">For</dt>
                  <dd className="text-foreground">{a.audience}</dd>
                  {a.runtime === "worker" && bot?.peak && (
                    <>
                      <dt className="text-faint">Use</dt>
                      <dd className="text-foreground">
                        {bot.last30} in the last 30 days; busiest day {plainDate(bot.peak.day, false)} {bot.peak.day.slice(0, 4)} with {bot.peak.n}.
                      </dd>
                    </>
                  )}
                  {s.failing && s.marks[0] && (
                    <>
                      <dt className="text-faint">Last failure</dt>
                      <dd className="text-foreground">
                        {trWhen(s.marks[0].at, now)}.{" "}
                        <a href={s.marks[0].url} target="_blank" rel="noreferrer" className="text-primary underline underline-offset-2">Open the log</a>
                      </dd>
                    </>
                  )}
                  <dt className="text-faint">What proves it</dt>
                  <dd className="text-foreground">{a.guardrail}</dd>
                  <dt className="text-faint">Models</dt>
                  <dd className="text-foreground">{a.models}</dd>
                </dl>
                <details className="mt-3 text-[13px]">
                  <summary className="cursor-pointer text-primary">How it works</summary>
                  <AgentFlow stages={a.stages} edges={a.edges} />
                  <div className="mt-3 text-[12px] text-faint">Output</div>
                  <ul className="mt-1 space-y-0.5">
                    {a.outputs.map((o) => (
                      <li key={o} className="text-[13px] text-muted-foreground">{o}</li>
                    ))}
                  </ul>
                  {a.notes && a.notes.length > 0 && (
                    <ul className="mt-3 space-y-1">
                      {a.notes.map((n) => (
                        <li key={n} className="text-[13px] leading-relaxed text-muted-foreground">— {n}</li>
                      ))}
                    </ul>
                  )}
                  {a.docs && <p className="mt-2 text-[12px] text-faint">More in {a.docs}</p>}
                </details>
              </div>
              <div>
                {a.status === "retired" ? (
                  <div className="rounded-lg bg-background p-4 text-[13px] leading-relaxed text-muted-foreground">
                    <div className="mb-1 font-semibold text-foreground">Not in use</div>
                    Its output is not shown on the site. The How it works notes say what replaced it.
                  </div>
                ) : a.workflowFile ? (
                  <AgentRunControls agent={a} disabled={!configured} />
                ) : (
                  <div className="rounded-lg bg-background p-4 text-[13px] leading-relaxed text-muted-foreground">
                    <div className="mb-1 font-semibold text-foreground">Nothing to run</div>
                    It answers each message inside the Worker. Ask it on Telegram; the How it works notes
                    show how to test it with a full query trace.
                  </div>
                )}
              </div>
            </article>
          );
        })}
      </AdminSection>

      <footer className="mt-12 border-t border-hair pt-3 text-[12px] leading-relaxed text-faint">
        Roster hand-authored in app/lib/agents-registry.ts and CI-gated against .github/workflows. Run
        history from each agent&rsquo;s own GitHub Actions workflow; dispatch is admin-gated and checked
        against each agent&rsquo;s declared inputs.
      </footer>
    </main>
  );
}
