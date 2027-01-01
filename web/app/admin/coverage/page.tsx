/**
 * /admin/coverage — the audit workbench: who has filed this season, and the
 * per-lane coverage matrix with its drill-down and single-cell re-extract, and
 * which reports the full statement-and-footnote reader took (one R2 object).
 * Moved off the overview on 2026-12-19; the overview keeps a one-line summary
 * and a "Needs you" line when cells fail their checks.
 */
import type { Metadata } from "next";
import { Suspense } from "react";
import { getFilingSeason } from "@/app/lib/filing-season";
import { getReportDataset } from "@/app/lib/report-dataset";
import { SecHead } from "@/app/components/desk";
import CoverageMatrix from "./CoverageMatrix";
import ReportTables from "./ReportTables";
import FilingSeason from "../FilingSeason";
import { AdminHeader, adminGate } from "../admin-ui";

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "Coverage · Admin",
  robots: { index: false, follow: false },
};

const NO_DATASET = {
  not_connected: "The R2 bucket is not connected here.",
  not_built: "No run has stored its status yet: start “Build report dataset” with publish on.",
  unavailable: "The stored status could not be read.",
};

export default async function CoveragePage() {
  const gate = await adminGate();
  if (gate) return gate;
  const [season, reports] = await Promise.all([getFilingSeason(), getReportDataset()]);
  const built = reports.status === "ready" ? reports.dataset.builtAt : null;
  return (
    <main className="mx-auto w-full max-w-[1200px] px-4 py-7 sm:px-6 lg:px-8">
      <AdminHeader active="coverage" />
      <p className="mt-7 max-w-[80ch] text-[14px] leading-relaxed text-muted-foreground">
        The quarterly BRSA audit reports: which banks have filed this season, which reports were read in
        full and how well, and for every lane of the site which filings pass their checks. Open a cell for
        its doubtful tables, or for its failed checks and a one-click re-extract.
      </p>
      <section className="mt-8">
        <FilingSeason report={season} />
      </section>
      <section id="report-tables" className="mt-10">
        <SecHead
          title="Report tables"
          meta={built ? `every statement and footnote, read from the PDFs · built ${built.slice(0, 10)}` : "every statement and footnote, read from the PDFs"}
          className="mb-3"
        />
        {reports.status === "ready"
          ? <ReportTables dataset={reports.dataset} />
          : <p className="text-[13px] text-muted-foreground">{NO_DATASET[reports.status]}</p>}
      </section>
      <section className="mt-12">
        <Suspense fallback={<p className="text-[13px] text-faint">Loading coverage…</p>}>
          <CoverageMatrix />
        </Suspense>
      </section>
    </main>
  );
}
