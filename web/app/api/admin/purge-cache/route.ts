/**
 * POST /api/admin/purge-cache — clear the OpenNext incremental cache in R2
 * (NEXT_INC_CACHE_R2_BUCKET) so the dashboard re-reads D1 on the next view.
 *
 * D1 reads are cached ~1h (see `web/app/lib/db.ts`), so a freshly ingested
 * bulletin / EVDS week lands in D1 but doesn't surface in the graphs until that
 * window rolls over. Dropping the cached entries (they repopulate lazily from D1
 * on the next page view) makes a manual /admin refresh visible within a minute,
 * the longest the regional cache in front of R2 holds an entry. No tag cache is
 * configured, so `revalidateTag` is a no-op here — we delete the objects directly.
 *
 * Batched + cursor-paginated: each call lists up to BATCH keys, deletes them in
 * one request, and returns a cursor; the client loops until `done`. Admin-gated.
 */
import { getCloudflareContext } from "@opennextjs/cloudflare";
import { requireAdminOr403 } from "@/app/lib/admin-auth";

export const dynamic = "force-dynamic";

const PREFIX = "incremental-cache/"; // OpenNext's default key prefix
const BATCH = 1000; // R2's limit for one list() and for one delete()

export async function POST(req: Request) {
  const gate = await requireAdminOr403();
  if ("response" in gate) return gate.response;

  let env: CloudflareEnv;
  try {
    ({ env } = await getCloudflareContext({ async: true }));
  } catch {
    return Response.json({ error: "no Cloudflare context (local dev?)" }, { status: 409 });
  }
  const bucket = env.NEXT_INC_CACHE_R2_BUCKET;
  if (!bucket) {
    return Response.json({ error: "NEXT_INC_CACHE_R2_BUCKET not bound" }, { status: 409 });
  }

  let cursor: string | undefined;
  const body = (await req.json().catch(() => ({}))) as { cursor?: unknown };
  if (typeof body.cursor === "string" && body.cursor) cursor = body.cursor;

  const list = await bucket.list({ prefix: PREFIX, limit: BATCH, cursor });
  const keys: string[] = list.objects.map((o: { key: string }) => o.key);
  if (keys.length > 0) await bucket.delete(keys);

  const next: string | null = list.truncated ? list.cursor : null;
  return Response.json({ ok: true, deleted: keys.length, cursor: next, done: next === null });
}
