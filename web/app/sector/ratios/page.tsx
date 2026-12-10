/**
 * /sector/ratios — retired.
 *
 * The by-bank-type Table-15 scorecard became a section of the Overview page,
 * and since the Front Page home (2026-11-30) it is the "Bank groups" table,
 * which shows every group at once — so the old `?type=` selection has nothing
 * left to select. Old deep links land on that table.
 */
import { redirect } from "next/navigation";

export default function RatiosPage() {
  redirect("/#groups");
}
