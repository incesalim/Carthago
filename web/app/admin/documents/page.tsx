/**
 * /admin/documents — the complete audit-document reader (source PDFs, page
 * structure, tables, notes and prose for every filing). It used to sit in the
 * middle of the control center as a 1,200px panel; it is a workbench, so it has
 * its own tab since 2026-12-19.
 */
import type { Metadata } from "next";
import DocumentCorpusPanel from "../DocumentCorpusPanel";
import { AdminHeader, adminGate } from "../admin-ui";

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "Documents · Admin",
  robots: { index: false, follow: false },
};

export default async function DocumentsPage() {
  const gate = await adminGate();
  if (gate) return gate;
  return (
    <main className="mx-auto w-full max-w-[1200px] px-4 py-7 sm:px-6 lg:px-8">
      <AdminHeader active="documents" />
      <section className="mt-8">
        <DocumentCorpusPanel />
      </section>
    </main>
  );
}
