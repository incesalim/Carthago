/**
 * BankTabs — the per-bank page's five views.
 *
 * These replace the old in-page jump-nav. That nav anchored into ONE document
 * carrying every section at once: 6,710px of scroll, 17 headings, 28 charts, and
 * most numbers stated twice (the brief said them, then the old sections said them
 * again). Each tab now *is* the page — the server renders only the active view, so
 * the payload and the scroll both collapse.
 *
 * Each link preserves the ?statement/?mode/?view/?kind params the Financials
 * controls set, and carries the tab in the URL so a view
 * is shareable and back/forward work.
 */
import { useText } from "@/i18n/use-text";
import Link from "next/link";
import type { ReactNode } from "react";
import styles from "@/app/components/sector-report.module.css";

export type BankTab = "desk" | "financials" | "risk" | "ownership" | "news";

export const BANK_TABS: Array<{ id: BankTab; label: string }> = [
  { id: "desk", label: "Overview" },
  { id: "financials", label: "Financials" },
  { id: "risk", label: "Risk and capital" },
  { id: "ownership", label: "Ownership" },
  { id: "news", label: "News and filings" },
];

/** Shared by the tab strip and the Desk's links into each section. */
export function bankTabHref(ticker: string, tab: BankTab, query = ""): string {
  const params = new URLSearchParams(query);
  if (tab === "desk") params.delete("tab");
  else params.set("tab", tab);
  const qs = params.toString();
  return `/banks/${ticker}${qs ? `?${qs}` : ""}`;
}

export function BankTabs({
  ticker,
  active,
  hide = [],
  query = "",
  controls,
}: {
  ticker: string;
  active: BankTab;
  /** Tabs with nothing to show for this bank — omitted rather than left empty. */
  hide?: BankTab[];
  /** The financials controls' params, preserved across tab switches. */
  query?: string;
  /** The chart-period control, at the strip's right end as on a chapter. */
  controls?: ReactNode;
}) {
  const tx = useText();
  const tabs = BANK_TABS.filter((t) => !hide.includes(t.id));
  // The chapter toolbar (sector-report.module.css): the same pinned strip,
  // the same tab type, the same chart-period control at its right end.
  return (
    <div className={styles.toolbar}>
      <nav aria-label={tx("Bank sections")} className={styles.contents} data-tabs>
        {tabs.map((t) => (
          <Link key={t.id} href={bankTabHref(ticker, t.id, query)} aria-current={t.id === active ? "page" : undefined}>
            {tx(t.label)}
          </Link>
        ))}
      </nav>
      {controls && <div className={styles.range}><span>{tx("Chart period")}</span>{controls}</div>}
    </div>
  );
}
