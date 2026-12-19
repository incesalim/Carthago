/**
 * /admin/coverage — the audit workbench: who has filed this season, and the
 * per-lane coverage matrix with its drill-down and single-cell re-extract.
 * Moved off the overview on 2026-12-19; the overview keeps a one-line summary
 * and a "Needs you" line when cells fail their checks.
 */
import type { Metadata } from "next";
import { Suspense } from "react";
import { getFilingSeason } from "@/app/lib/filing-season";
import CoverageMatrix from "./CoverageMatrix";
import FilingSeason from "../FilingSeason";
import { AdminHeader, adminGate } from "../admin-ui";

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "Coverage · Admin",
  robots: { index: false, follow: false },
};

export default async function CoveragePage() {
  const gate = await adminGate();
  if (gate) return gate;
  const season = await getFilingSeason();
  return (
    <main className="mx-auto w-full max-w-[1200px] px-4 py-7 sm:px-6 lg:px-8">
      <AdminHeader active="coverage" />
      <p className="mt-7 max-w-[80ch] text-[14px] leading-relaxed text-muted-foreground">
        The quarterly BRSA audit reports: which banks have filed this season, and for every lane
        which filings pass their checks. Open a cell for its failed checks and a one-click re-extract.
      </p>
      <section className="mt-8">
        <FilingSeason report={season} />
      </section>
      <section className="mt-10">
        <Suspense fallback={<p className="text-[13px] text-faint">Loading coverage…</p>}>
          <CoverageMatrix />
        </Suspense>
      </section>
    </main>
  );
}
