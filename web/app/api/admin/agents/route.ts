/**
 * GET /api/admin/agents — the agent registry plus the latest Actions run for
 * each dispatchable one. Admin-gated.
 *
 * A missing GitHub token is `configured: false`, not an error, so a caller
 * renders the roster and explains what is missing. Each agent's latest run is
 * read from its OWN workflow history: the repository-wide run list is filled by
 * CI and deploys and used to make healthy agents look "never dispatched".
 */
import { requireAdminOr403 } from "@/app/lib/admin-auth";
import { AGENTS } from "@/app/lib/agents-registry";
import { GitHubNotConfigured, listWorkflowRuns, type WorkflowRun } from "@/app/lib/github";

export const dynamic = "force-dynamic";

export async function GET() {
  const gate = await requireAdminOr403();
  if ("response" in gate) return gate.response;

  const files = new Set(AGENTS.map((a) => a.workflowFile).filter(Boolean) as string[]);

  try {
    const histories = await Promise.all([...files].map((f) => listWorkflowRuns(f, 5)));
    const latest: Record<string, WorkflowRun> = {};
    for (const h of histories) if (h.runs[0]) latest[h.file] = h.runs[0];
    const runs = histories
      .flatMap((h) => h.runs)
      .sort((a, b) => b.createdAt.localeCompare(a.createdAt));
    return Response.json({ configured: true, agents: AGENTS, latest, runs: runs.slice(0, 20) });
  } catch (e) {
    if (e instanceof GitHubNotConfigured) {
      return Response.json({ configured: false, agents: AGENTS, latest: {}, runs: [] });
    }
    const detail = e instanceof Error ? e.message : "failed to list runs";
    return Response.json(
      { configured: true, agents: AGENTS, latest: {}, runs: [], error: detail },
      { status: 502 },
    );
  }
}
