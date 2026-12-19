/**
 * Cost and load, read from Cloudflare's GraphQL analytics for the admin page.
 *
 * Two independent readings, so one missing permission doesn't blank the other:
 *   - D1 rows read / written per day for THIS database (`bddk-data`), not the
 *     account — `gazelhan` is a second database on the account and not ours.
 *   - Worker requests per day for the `carthago` script.
 *
 * Uses the existing CF_ANALYTICS_TOKEN / CF_ACCOUNT_TAG (the Web Analytics
 * credentials). If that token can't read a dataset, the part comes back with
 * `error` set and the page says "not readable" — never 0. Reporting a missing
 * reading as zero is the silent-wrong shape `src/d1_usage.py` warns about.
 *
 * ⚠️ The billing cycle runs from the 11th to the 10th, not the calendar month.
 */
import { getEnv } from "./cf-env";

const GRAPHQL = "https://api.cloudflare.com/client/v4/graphql";
/** wrangler.jsonc → d1_databases[DB].database_id */
export const D1_DATABASE_ID = "4ff6aaac-b2ca-4371-b93c-282a96083e72";
/** wrangler.jsonc → name */
export const WORKER_SCRIPT = "carthago";
/** Workers Paid: rows written included per cycle (src/d1_usage.py). */
export const D1_WRITE_ALLOWANCE = 50_000_000;

export interface UsageDay {
  date: string;
  value: number;
}

export interface UsagePart {
  ok: boolean;
  error?: string;
  days: UsageDay[];
}

export interface CloudflareUsage {
  configured: boolean;
  cycleStart: string;
  d1Read: UsagePart;
  d1Written: UsagePart;
  requests: UsagePart;
}

/** First day of the billing cycle containing `today` (cycles run 11th → 10th). */
export function cycleStart(today: Date): string {
  const y = today.getUTCFullYear();
  const m = today.getUTCMonth();
  const d = today.getUTCDate() >= 11 ? new Date(Date.UTC(y, m, 11)) : new Date(Date.UTC(y, m - 1, 11));
  return d.toISOString().slice(0, 10);
}

const D1_QUERY = `query($acc:String!,$start:Date!,$end:Date!,$db:String!){viewer{accounts(filter:{accountTag:$acc}){
  d1AnalyticsAdaptiveGroups(limit:100,orderBy:[date_ASC],filter:{date_geq:$start,date_leq:$end,databaseId:$db}){
    sum{rowsRead rowsWritten} dimensions{date}
  }}}}`;

const WORKER_QUERY = `query($acc:String!,$start:Date!,$end:Date!,$script:String!){viewer{accounts(filter:{accountTag:$acc}){
  workersInvocationsAdaptive(limit:1000,orderBy:[date_ASC],filter:{date_geq:$start,date_leq:$end,scriptName:$script}){
    sum{requests} dimensions{date}
  }}}}`;

type Gql<T> = { data?: { viewer?: { accounts?: T[] } }; errors?: { message: string }[] };

async function gql<T>(token: string, query: string, variables: Record<string, string>): Promise<T> {
  const res = await fetch(GRAPHQL, {
    method: "POST",
    headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
    body: JSON.stringify({ query, variables }),
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  const json = (await res.json()) as Gql<T>;
  if (json.errors?.length) throw new Error(json.errors[0].message);
  const acct = json.data?.viewer?.accounts?.[0];
  if (!acct) throw new Error("no account in response");
  return acct;
}

/** Sum rows that share a date (Workers splits by status) and order by date. */
function byDate(rows: { date: string; value: number }[]): UsageDay[] {
  const m = new Map<string, number>();
  for (const r of rows) m.set(r.date, (m.get(r.date) ?? 0) + r.value);
  return [...m.entries()].sort(([a], [b]) => a.localeCompare(b)).map(([date, value]) => ({ date, value }));
}

const failed = (e: unknown): UsagePart => ({
  ok: false,
  error: e instanceof Error ? e.message : "request failed",
  days: [],
});

/** Daily usage for the last `days` days (≤ 31: the adaptive datasets' window). */
export async function getCloudflareUsage(days = 31, now = new Date()): Promise<CloudflareUsage> {
  const env = await getEnv();
  const token = env.CF_ANALYTICS_TOKEN;
  const acc = env.CF_ACCOUNT_TAG;
  const cycle = cycleStart(now);
  const empty: UsagePart = { ok: false, days: [] };
  if (!token || !acc) {
    return { configured: false, cycleStart: cycle, d1Read: empty, d1Written: empty, requests: empty };
  }
  const end = now.toISOString().slice(0, 10);
  const start = new Date(now.getTime() - (days - 1) * 86_400_000).toISOString().slice(0, 10);

  const [d1, workers] = await Promise.allSettled([
    gql<{ d1AnalyticsAdaptiveGroups?: { sum: { rowsRead: number; rowsWritten: number }; dimensions: { date: string } }[] }>(
      token, D1_QUERY, { acc, start, end, db: D1_DATABASE_ID },
    ),
    gql<{ workersInvocationsAdaptive?: { sum: { requests: number }; dimensions: { date: string } }[] }>(
      token, WORKER_QUERY, { acc, start, end, script: WORKER_SCRIPT },
    ),
  ]);

  let d1Read: UsagePart;
  let d1Written: UsagePart;
  if (d1.status === "fulfilled") {
    const g = d1.value.d1AnalyticsAdaptiveGroups ?? [];
    d1Read = { ok: true, days: byDate(g.map((x) => ({ date: x.dimensions.date, value: x.sum.rowsRead }))) };
    d1Written = { ok: true, days: byDate(g.map((x) => ({ date: x.dimensions.date, value: x.sum.rowsWritten }))) };
  } else {
    d1Read = failed(d1.reason);
    d1Written = failed(d1.reason);
  }
  const requests: UsagePart =
    workers.status === "fulfilled"
      ? {
          ok: true,
          days: byDate(
            (workers.value.workersInvocationsAdaptive ?? []).map((x) => ({ date: x.dimensions.date, value: x.sum.requests })),
          ),
        }
      : failed(workers.reason);

  return { configured: true, cycleStart: cycle, d1Read, d1Written, requests };
}
