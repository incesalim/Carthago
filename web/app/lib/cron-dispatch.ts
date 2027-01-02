/**
 * Starts a GitHub workflow from the Worker's cron triggers. Pure and
 * dependency-free: it runs outside a request, where the OpenNext context the
 * other GitHub helpers need does not exist.
 */
const WORKFLOWS = "https://api.github.com/repos/incesalim/carthago/actions/workflows";

/** Cron (exactly as in `triggers`, wrangler.jsonc) → the workflow it starts. */
export const CRON_WORKFLOWS: Record<string, string> = {
  "35 5-17 * * MON-FRI": "refresh-news-feed.yml",
  "*/15 6-16 * * MON-FRI": "watch-bddk.yml",
};

export async function dispatchForCron(cron: string, token: string | undefined, send: typeof fetch = fetch): Promise<void> {
  const workflow = CRON_WORKFLOWS[cron];
  if (!workflow) throw new Error(`no workflow for cron "${cron}"`);
  if (!token) throw new Error(`GITHUB_DISPATCH_TOKEN not set: ${workflow} was not started`);
  const res = await send(`${WORKFLOWS}/${workflow}/dispatches`, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${token}`,
      Accept: "application/vnd.github+json",
      "Content-Type": "application/json",
      "User-Agent": "carthago-cron",
      "X-GitHub-Api-Version": "2022-11-28",
    },
    body: JSON.stringify({ ref: "master" }),
  });
  if (!res.ok) {
    throw new Error(`dispatch of ${workflow} failed: ${res.status} ${(await res.text().catch(() => "")).slice(0, 200)}`);
  }
}
