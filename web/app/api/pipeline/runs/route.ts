/**
 * GET /api/pipeline/runs — the latest GitHub Actions run of every workflow on
 * the /pipeline graph, for its workflow-status overlay. Public (read-only run
 * metadata for a public repo; no token leaked, no triggers).
 *
 * Each workflow is read from ITS OWN run history (`listWorkflowRuns(file, 1)`).
 * Until 2026-12-20 this read the newest 50 runs of the whole repo, which CI and
 * deploys fill, so most workflows showed no run at all — the same bug the admin
 * pages had (docs/ADMIN.md).
 *
 * That is one GitHub call per workflow (~40), so the whole answer is kept in the
 * Worker's edge cache (Cache API) for 5 minutes: repeat hits, crawlers included,
 * never reach GitHub's rate limit (the admin Run buttons share the token) and
 * never touch KV or D1.
 *
 * Returns { configured:false } (HTTP 200, not an error) when GITHUB_DISPATCH_TOKEN
 * isn't set, so the graph degrades to neutral workflow badges instead of failing.
 */
import { GitHubNotConfigured, listWorkflowRuns, type WorkflowRun } from "@/app/lib/github";
import { PIPELINE_NODES } from "@/app/lib/pipeline-graph";

export const dynamic = "force-dynamic";

const TTL_SECONDS = 300;
const CACHE_KEY = "https://carthago.app/__edge-cache/pipeline-runs-v2";

/** Every workflow file the graph draws, once. */
const GRAPH_WORKFLOWS = [
  ...new Set(PIPELINE_NODES.flatMap((n) => (n.workflowFile ? [n.workflowFile] : []))),
];

function edgeCache(): Cache | null {
  // Present in the Workers runtime; absent under vitest / next dev on Node.
  const c = (globalThis as { caches?: CacheStorage & { default?: Cache } }).caches;
  return c?.default ?? null;
}

export async function GET() {
  const cache = edgeCache();
  const hit = await cache?.match(CACHE_KEY).catch(() => undefined);
  if (hit) return hit;

  let runs: WorkflowRun[];
  let failed: string[] = [];
  try {
    const results = await Promise.allSettled(GRAPH_WORKFLOWS.map((f) => listWorkflowRuns(f, 1)));
    const notConfigured = results.find(
      (r) => r.status === "rejected" && r.reason instanceof GitHubNotConfigured,
    );
    if (notConfigured) throw (notConfigured as PromiseRejectedResult).reason;
    runs = results.flatMap((r) => (r.status === "fulfilled" ? r.value.runs.slice(0, 1) : []));
    failed = GRAPH_WORKFLOWS.filter((_, i) => results[i].status === "rejected");
    if (runs.length === 0 && failed.length > 0) {
      throw (results.find((r) => r.status === "rejected") as PromiseRejectedResult).reason;
    }
  } catch (e) {
    if (e instanceof GitHubNotConfigured) {
      return Response.json({ configured: false, runs: [] });
    }
    const detail = e instanceof Error ? e.message : "failed to list runs";
    return Response.json({ configured: true, runs: [], error: detail }, { status: 502 });
  }

  const res = Response.json(
    { configured: true, runs, ...(failed.length ? { unreadable: failed } : {}) },
    { headers: { "Cache-Control": `public, max-age=${TTL_SECONDS}` } },
  );
  // Cache only a complete answer, so one GitHub hiccup is not pinned for 5 minutes.
  if (cache && failed.length === 0) await cache.put(CACHE_KEY, res.clone()).catch(() => {});
  return res;
}
