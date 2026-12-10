/**
 * /sector/ratios — retired.
 *
 * The by-bank-type Table-15 scorecard moved to the Overview page, and the live
 * overview (2026-12-10) dropped it: every group comparison now sits in its
 * chapter (capital, asset quality, profitability…). Old deep links land on the
 * overview.
 */
import { redirect } from "next/navigation";

export default function RatiosPage() {
  redirect("/");
}
