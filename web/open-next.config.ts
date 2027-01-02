import { defineCloudflareConfig } from "@opennextjs/cloudflare";
import r2IncrementalCache from "@opennextjs/cloudflare/overrides/incremental-cache/r2-incremental-cache";
import { withRegionalCache } from "@opennextjs/cloudflare/overrides/incremental-cache/regional-cache";

// Next's data cache (`cachedAll`) lives in R2, as OpenNext recommends; it was
// Workers KV until 2027-01-02. Keys carry the build id and OpenNext never removes
// an old build's entries, so the bucket has a lifecycle rule that deletes them
// after 7 days (docs/OPERATIONS.md, "Page cache bucket").
//
// The regional cache keeps an entry in the nearest data centre. "short-lived" is
// at most a minute: with "long-lived", Purge cache in /admin would empty R2 and
// visitors would still be served the old rows until the hour ran out.
export default defineCloudflareConfig({
  incrementalCache: withRegionalCache(r2IncrementalCache, { mode: "short-lived" }),
});
