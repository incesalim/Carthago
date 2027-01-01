/**
 * Starts the hourly news run (refresh-news-feed.yml) from the Worker's cron
 * trigger. Pure and dependency-free: it runs outside a request, where the
 * OpenNext context the other GitHub helpers need does not exist.
 */
const URL =
  "https://api.github.com/repos/incesalim/carthago/actions/workflows/refresh-news-feed.yml/dispatches";

export async function dispatchNewsFeed(token: string | undefined, send: typeof fetch = fetch): Promise<void> {
  if (!token) throw new Error("GITHUB_DISPATCH_TOKEN not set: the hourly news run was not started");
  const res = await send(URL, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${token}`,
      Accept: "application/vnd.github+json",
      "Content-Type": "application/json",
      "User-Agent": "carthago-news-cron",
      "X-GitHub-Api-Version": "2022-11-28",
    },
    body: JSON.stringify({ ref: "master" }),
  });
  if (!res.ok) {
    throw new Error(`hourly news dispatch failed: ${res.status} ${(await res.text().catch(() => "")).slice(0, 200)}`);
  }
}
