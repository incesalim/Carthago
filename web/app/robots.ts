import type { MetadataRoute } from "next";

// Tell crawlers the whole site is fair game except the password-gated admin
// panel and the internal API routes (neither is indexable content), and point
// them at the generated sitemap. Helps search + URL-categorization vendors
// (why a young domain reads as "uncategorized" until they crawl it).
const BASE = "https://carthago.app";

export default function robots(): MetadataRoute.Robots {
  return {
    rules: {
      userAgent: "*",
      allow: "/",
      // The month views (?asof=YYYY-MM, ?cmp=) are copies of the same pages at
      // an earlier month. From 2026-12-11 crawlers walked every month of every
      // page through the ‹ › links — ~200k requests a day, each a KV/D1 cache
      // miss — so they are closed to crawlers; every page itself stays open.
      // The front frame's view links (?m= which measure leads, ?range=, ?src=
      // the source drawer) are the same page rearranged, about a hundred
      // combinations each, so they are closed for the same reason.
      disallow: [
        "/admin", "/api/",
        ...["asof", "cmp", "m", "range", "src"].flatMap((k) => [`/*?${k}=`, `/*&${k}=`]),
      ],
    },
    sitemap: `${BASE}/sitemap.xml`,
  };
}
