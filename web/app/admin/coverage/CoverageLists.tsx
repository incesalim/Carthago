"use client";

/**
 * One place for the two answers to "what did we read from the reports": every
 * table of every report (the dataset in R2), and the data the site itself
 * shows (the lanes in D1). They are two stores with their own checks, so a
 * report can be right in one and wrong in the other; they are never merged
 * into one mark. The choice is kept in the address (?list=site), and the lane
 * matrix is asked for only when it is shown: it reads D1.
 */
import type { ReactNode } from "react";
import { usePathname, useSearchParams } from "next/navigation";
import { Segmented } from "@/app/components/ui";

export type CoverageList = "reports" | "site";

const LISTS = [
  { value: "reports" as const, label: "All report tables (since 2020)" },
  { value: "site" as const, label: "Data used on the site (since 2022)" },
];
const SAYS: Record<CoverageList, string> = {
  reports:
    "Every statement and footnote table of every audit report, read from the PDFs. One cell is one report. This dataset is kept in our archive; the site does not show it yet.",
  site:
    "The database behind the bank pages: selected kinds of data taken from the same reports, such as the balance sheet, profit and loss and capital. It is read and checked separately from the list above, so a report can pass in one and fail in the other.",
};
/** What the lane matrix writes into the address: a link that carries one of these means that list. */
const LANE_KEYS = ["lane", "kind", "view", "show", "q"];

export function listOf(params: { get(key: string): string | null }): CoverageList {
  const named = params.get("list");
  if (named === "site" || named === "reports") return named;
  return LANE_KEYS.some((k) => params.get(k)) ? "site" : "reports";
}

export function ListChoice({ list, onChange }: { list: CoverageList; onChange: (list: CoverageList) => void }) {
  return (
    <>
      <Segmented options={LISTS} value={list} onChange={onChange} aria-label="Which list" />
      <p className="mb-5 mt-2 max-w-[90ch] text-[14px] leading-relaxed text-muted-foreground">{SAYS[list]}</p>
    </>
  );
}

export default function CoverageLists({ reports, site }: { reports: ReactNode; site: ReactNode }) {
  const params = useSearchParams();
  const pathname = usePathname();
  const list = listOf(params);
  const choose = (next: CoverageList) => {
    const q = new URLSearchParams(params.toString());
    q.set("list", next);
    // not the router: the page's own queries need not run again to show the other list
    window.history.replaceState(null, "", `${pathname}?${q.toString()}`);
  };
  return (
    <>
      <ListChoice list={list} onChange={choose} />
      {list === "reports" ? reports : site}
    </>
  );
}
