/**
 * /news/google — retired 2026-12-24. Google News links had stopped resolving to
 * publishers and its feeds are licensed for personal use only. The route stays
 * served so old links and the /pipeline graph check keep working.
 */
import { permanentRedirect } from "next/navigation";

export const dynamic = "force-dynamic";

export default function GoogleNewsRedirect() {
  permanentRedirect("/news");
}
