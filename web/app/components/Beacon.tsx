import { getEnv } from "@/app/lib/cf-env";

/**
 * Cloudflare Web Analytics RUM beacon, injected manually.
 *
 * In July 2026 Cloudflare's "automatic" (edge) injection did not fire on the
 * OpenNext Worker response, so we render the snippet ourselves. By December it
 * did fire, which put two beacons on every page and left RUM at 0: the site's
 * dashboard mode must be "Enable with JS Snippet installation", so this is the
 * only snippet (docs/ADMIN.md §3). Cloudflare's site token is public
 * by design, but it is NOT the GraphQL site tag used by the /admin Traffic
 * panel; keeping separate env keys prevents a valid query from returning an
 * empty dataset. Renders nothing when unset (e.g. plain `next dev`), so local
 * page loads never pollute production analytics.
 */
export default async function Beacon() {
  const env = await getEnv();
  const token = env.CF_ANALYTICS_SITE_TOKEN;
  if (!token) return null;
  return (
    <script
      type="module"
      defer
      src="https://static.cloudflareinsights.com/beacon.min.js"
      data-cf-beacon={JSON.stringify({ token })}
    />
  );
}
