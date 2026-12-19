import Link from "next/link";
import { useText } from "@/i18n/use-text";
import { asOfQuery, shiftMonth, type Compare } from "@/app/lib/as-of";
import { monthLabel } from "@/app/lib/desk";
import { cn } from "@/app/lib/cn";

/**
 * The "Data as of" bar: pick the month the page is read at, and what it is
 * compared with. Plain links, so a view is a URL a reader can share and the
 * server computes every figure for it; no client state.
 */
export function DataAsOf({ path, month, latest, months, cmp, compare = true, newer }: {
  path: string;
  /** The month shown. */
  month: string;
  /** The newest month with data. */
  latest: string;
  /** Every month a reader can choose, oldest first. */
  months: string[];
  cmp: Compare;
  /** Show the "Compare with" choice (the overview's tiles use it; chapters do not). */
  compare?: boolean;
  /** At latest: the newest weekly or daily figure on the page, when it runs past `month`. */
  newer?: { date: string; cadence: "weekly" | "daily" };
}) {
  const tx = useText();
  const href = (m: string | null, c: Compare = cmp) => `${path}${asOfQuery(m === latest ? null : m, c)}`;
  const has = new Set(months);
  const prev = has.has(shiftMonth(month, -1)) ? shiftMonth(month, -1) : null;
  const next = has.has(shiftMonth(month, 1)) ? shiftMonth(month, 1) : null;
  // One chip per year: the year's last month with data, or the latest month for this year.
  const years = [...new Set(months.map((m) => m.slice(0, 4)))].slice(-7);
  const yearMonth = (y: string) => months.filter((m) => m.startsWith(y)).at(-1)!;
  const isLatest = month === latest;
  const chip = "rounded px-2 py-1 text-[12px] font-medium tabular-nums";

  return (
    <nav aria-label={tx("Data as of")} className="mt-5 flex flex-wrap items-center gap-x-5 gap-y-2 text-[13px]">
      <div className="flex items-center gap-2">
        <span className="text-muted-foreground">{tx("Data as of")}</span>
        {prev ? <Link rel="nofollow" href={href(prev)} aria-label={tx("Previous month")} className="px-1 text-primary">‹</Link> : <span className="px-1 text-faint" aria-hidden="true">‹</span>}
        <strong className="min-w-[72px] text-center font-semibold text-foreground">{tx(monthLabel(month))}</strong>
        {next ? <Link rel="nofollow" href={href(next)} aria-label={tx("Next month")} className="px-1 text-primary">›</Link> : <span className="px-1 text-faint" aria-hidden="true">›</span>}
        {isLatest
          ? <span className="text-[12px] text-muted-foreground">
              {newer
                ? tx(newer.cadence === "weekly" ? "latest · weekly figures to {0}" : "latest · daily figures to {0}", { 0: tx(newer.date) })
                : tx("latest")}
            </span>
          : <Link rel="nofollow" href={href(null)} className="text-[12px] font-medium text-primary">{tx("Back to latest")}</Link>}
      </div>
      {/* Year shortcuts on wider screens; a phone steps month by month. */}
      <div className="hidden flex-wrap items-center gap-1 sm:flex">
        {years.map((y) => {
          const m = yearMonth(y);
          const active = month.startsWith(y);
          return <Link key={y} rel="nofollow" href={href(m)} aria-current={active ? "true" : undefined}
            className={cn(chip, active ? "bg-foreground text-background" : "text-muted-foreground hover:text-foreground")}>{tx(y)}</Link>;
        })}
      </div>
      {compare && <div className="flex items-center gap-1">
        <span className="mr-1 text-faint">{tx("Compare with")}</span>
        {(["prev", "yoy"] as const).map((c) => (
          <Link key={c} rel="nofollow" href={href(month, c)} aria-current={cmp === c ? "true" : undefined}
            className={cn(chip, cmp === c ? "bg-foreground text-background" : "text-muted-foreground hover:text-foreground")}>
            {tx(c === "prev" ? "Previous month" : "Year ago")}
          </Link>
        ))}
      </div>}
    </nav>
  );
}
