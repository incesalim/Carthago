"use client";

/**
 * /banks — the register.
 *
 * The directory used to be 38 near-identical cards: 31 of them printed the same
 * line ("17 quarters · latest 2026Q1"), so the only thing that differed between
 * them was the name. Worse, the page already fetched every bank's total assets
 * and spent it only on sort() — a banking directory that showed no banking data.
 *
 * So: one hairline row per bank, carrying what actually distinguishes them —
 * size, share, returns, asset quality, capital, and how much history is on file.
 * Type to filter, click a column to rank, and the group rules carry each type's
 * asset subtotal and its MEDIAN ratios, so every bank reads against its own
 * peers rather than against the sector.
 *
 * Flags are rules, not decoration: an amber period = has not filed the latest
 * quarter; a short history bar = a young bank; "clearing" = carried but excluded
 * from every share and concentration figure (Takasbank is a CCP, not a lender).
 */
import { useText } from "@/i18n/use-text";
import { Fragment, useMemo, useState } from "react";
import Link from "next/link";
import BankLogo from "@/app/components/BankLogo";
import { median } from "@/app/lib/heatmap-normalize";
import { normalizeSearchText } from "@/app/lib/search-text";
import { ScrollX } from "@/app/components/ui/scroll-x";
import { Search } from "lucide-react";

export interface RegisterRow {
  ticker: string;
  name: string;
  groupCode: string;
  groupLabel: string;
  /** Latest-period total assets, THOUSAND-TL (null if no balance sheet). */
  assets: number | null;
  /** Quarters of audited history on file. */
  periods: number;
  /** Latest quarter this bank has filed, e.g. "2026Q1". */
  latest: string;
  /** Record-quarter ratios. roe/npl/nim are FRACTIONS; car is in points. */
  roe: number | null;
  npl: number | null;
  nim: number | null;
  car: number | null;
  /** Carried, but out of every peer/share statistic (see PEER_EXCLUDED_TICKERS). */
  excluded: boolean;
}

interface Props {
  rows: RegisterRow[];
  /** Type groups in display order: [code, label]. */
  groups: [string, string][];
  /** The latest quarter anyone has filed — the recency benchmark. */
  latest: string;
  /** Longest run on file, for the history meter. */
  maxPeriods: number;
  /** Fewer quarters than this marks a bank as new: its ratios can be extreme. */
  youngQuarters?: number;
}

type SortKey = "assets" | "roe" | "npl" | "nim" | "car" | "periods";

/** ONE entry per body cell after the bank name — the header and the row are two
 *  halves of the same column list, so they cannot drift apart. (They did: the
 *  share cell had no header, which shifted every label one column left and made
 *  the table print each bank's share under "ROE".)
 *
 *  `share` sorts by assets: share is assets ÷ a constant, so the orders are
 *  identical, and giving it its own key would just let the two disagree. */
const COLUMNS: { key: SortKey; label: string }[] = [
  { key: "assets", label: "Total assets" },
  { key: "assets", label: "Share" },
  { key: "roe", label: "ROE" },
  { key: "npl", label: "NPL" },
  { key: "nim", label: "NIM" },
  { key: "car", label: "CAR" },
  { key: "periods", label: "Filings" },
];

const bn = (v: number | null) =>
  v == null ? "—" : `₺${(v / 1e6).toLocaleString("en-US", { maximumFractionDigits: 0 })}`;
const p1 = (v: number | null) => (v == null ? "—" : `${(v * 100).toFixed(1)}%`);
const p2 = (v: number | null) => (v == null ? "—" : `${(v * 100).toFixed(2)}%`);
/** CAR arrives in percentage POINTS already (audited §4). */
const pts = (v: number | null) => (v == null ? "—" : `${v.toFixed(1)}%`);
const quarter = (p: string) => {
  const m = /^(\d{4})Q([1-4])$/.exec(p);
  return m ? `Q${m[2]} ${m[1]}` : p;
};

export default function Register({ rows, groups, latest, maxPeriods, youngQuarters = 12 }: Props) {
  const tx = useText();
  const [query, setQuery] = useState("");
  const [grouped, setGrouped] = useState(true);
  const [sortKey, setSortKey] = useState<SortKey>("assets");
  const [sortDir, setSortDir] = useState<-1 | 1>(-1);

  // Share and concentration are over the LENDING banks only — counting a CCP's
  // custody balances as market share would be a category error.
  const total = useMemo(
    () => rows.filter((r) => !r.excluded).reduce((s, r) => s + (r.assets ?? 0), 0),
    [rows],
  );
  const maxAssets = useMemo(
    () => Math.max(...rows.filter((r) => !r.excluded).map((r) => r.assets ?? 0), 1),
    [rows],
  );
  const shareOf = (r: RegisterRow) =>
    r.excluded || r.assets == null || !total ? null : r.assets / total;

  const hits = useMemo(() => {
    const q = normalizeSearchText(query);
    if (!q) return rows;
    return rows.filter(
      (r) =>
        normalizeSearchText(r.name).includes(q) ||
        normalizeSearchText(r.ticker).includes(q) ||
        normalizeSearchText(r.groupLabel).includes(q) ||
        normalizeSearchText(tx(r.groupLabel)).includes(q),
    );
  }, [rows, query, tx]);

  const sort = (list: RegisterRow[]) =>
    [...list].sort((x, y) => {
      const a = x[sortKey];
      const b = y[sortKey];
      if (a == null && b == null) return 0;
      if (a == null) return 1;
      if (b == null) return -1;
      return (a - b) * sortDir;
    });

  const clickSort = (k: SortKey) => {
    if (k === sortKey) setSortDir((d) => (d === -1 ? 1 : -1));
    else {
      setSortKey(k);
      setSortDir(-1);
    }
  };

  const head = "whitespace-nowrap border-b border-border px-3 pb-2.5 pt-3 text-[12px] font-medium";
  const num = "border-b border-hair px-3 py-2.5 text-right text-[13px] tabular-nums";

  /** A bank row. */
  const Row = ({ r, rank }: { r: RegisterRow; rank?: number }) => {
    const share = shareOf(r);
    const young = r.periods < youngQuarters;
    const tone = (v: number | null) =>
      v == null ? "text-faint" : v < 0 ? "text-negative" : "text-foreground";
    return (
      <tr className="group transition-colors duration-100 hover:bg-accent/60">
        <td className="border-b border-hair py-2 pl-5 pr-3">
          <Link href={`/banks/${r.ticker}`} className="flex items-center gap-3 outline-none focus-visible:underline" title={tx("Open {0}", {0: r.name})}>
            {rank != null && (
              <span className="w-5 shrink-0 text-right text-[12px] tabular-nums text-faint">{tx(rank)}</span>
            )}
            <span className="flex h-7 w-9 shrink-0 items-center justify-center">
              <BankLogo ticker={r.ticker} name={tx(r.name)} height={16} maxWidth={32} />
            </span>
            <span className="flex min-w-0 flex-col leading-tight">
              <span className="flex items-center gap-2">
                <span className="truncate text-[14px] font-medium text-foreground group-hover:text-primary">{tx(r.name)}</span>
                {young && (
                  <span
                    className="shrink-0 rounded-sm bg-muted px-1.5 py-px text-[10.5px] font-medium text-muted-foreground"
                    title={tx("Under three years of filings: ratios on a small, young balance sheet can be extreme")}
                  >{tx("New")}</span>
                )}
                {r.excluded && (
                  <span
                    className="shrink-0 rounded-sm bg-muted px-1.5 py-px text-[10.5px] font-medium text-warning"
                    title={tx("Central clearing / CCP — carried, but excluded from share and concentration stats")}
                  >{tx("Clearing house")}</span>
                )}
              </span>
              <span className="mt-0.5 text-[11.5px] text-muted-foreground">
                {tx(r.ticker)}
                {!grouped && <>{" · "}{tx(r.groupLabel)}</>}
              </span>
            </span>
          </Link>
        </td>
        <td className={`${num} text-foreground`}>
          {tx(bn(r.assets))}
          <span className="text-muted-foreground">{tx(" bn")}</span>
        </td>
        <td className="border-b border-hair px-3 py-2.5">
          <div className="flex items-center justify-end gap-2.5">
            <span className="h-1.5 w-16 shrink-0 overflow-hidden rounded-full bg-muted">
              <span
                className="block h-full rounded-full bg-data"
                style={{ width: `${((r.excluded ? 0 : (r.assets ?? 0)) / maxAssets) * 100}%` }}
              />
            </span>
            <span className="w-12 text-right text-[13px] tabular-nums text-muted-foreground">
              {tx(share == null ? "—" : `${(share * 100).toFixed(1)}%`)}
            </span>
          </div>
        </td>
        <td className={`${num} ${tone(r.roe)}`}>{tx(p1(r.roe))}</td>
        <td className={`${num} ${tone(r.npl)}`}>{tx(p2(r.npl))}</td>
        <td className={`${num} ${tone(r.nim)}`}>{tx(p2(r.nim))}</td>
        <td className={`${num} ${tone(r.car)}`}>{tx(pts(r.car))}</td>
        <td className="border-b border-hair py-2.5 pl-3 pr-5">
          <div className="flex items-center justify-end gap-2.5">
            <span
              className="h-1.5 w-12 shrink-0 overflow-hidden rounded-full bg-muted"
              title={tx("{0} quarters filed", {0: r.periods})}
            >
              <span
                className="block h-full rounded-full bg-context"
                style={{ width: `${(r.periods / maxPeriods) * 100}%` }}
              />
            </span>
            <span
              title={
                tx(r.latest === latest
                  ? "Has filed the latest audited quarter"
                  : tx("Has not filed {0} yet", {0: quarter(latest)}))
              }
              className={`w-16 text-right text-[13px] tabular-nums ${
                r.latest === latest ? "text-muted-foreground" : "font-semibold text-warning"
              }`}
            >
              {tx(quarter(r.latest))}
            </span>
          </div>
        </td>
      </tr>
    );
  };

  /** A group row: the group's asset subtotal, its share, and its MEDIAN ratios. */
  const GroupRule = ({ label, list }: { label: string; list: RegisterRow[] }) => {
    const lend = list.filter((r) => !r.excluded);
    const a = lend.reduce((s, r) => s + (r.assets ?? 0), 0);
    const m = (k: "roe" | "npl" | "nim" | "car") => median(lend.map((r) => r[k]));
    const med = "border-b border-border bg-background px-3 pb-2 pt-5 text-right text-[12px] tabular-nums text-muted-foreground";
    return (
      <tr>
        <td className="border-b border-border bg-background pb-2 pl-5 pr-3 pt-5">
          <span className="text-[13px] font-semibold text-foreground">{tx(label)}</span>
          <span className="ml-2 text-[12px] text-muted-foreground">
            {tx(list.length)}{tx(" bank")}{tx(list.length > 1 ? "s" : "")}
          </span>
        </td>
        <td className={med}>{tx(`${bn(a)} bn`)}</td>
        <td className={med}>{tx(total ? `${((a / total) * 100).toFixed(1)}%` : "—")}</td>
        <td className={med}>{tx(p1(m("roe")))}</td>
        <td className={med}>{tx(p2(m("npl")))}</td>
        <td className={med}>{tx(p2(m("nim")))}</td>
        <td className={med}>{tx(pts(m("car")))}</td>
        <td className={`${med} pr-5`}>{tx("Group median")}</td>
      </tr>
    );
  };

  const arrow = (k: SortKey) => (sortKey === k ? (sortDir < 0 ? " ↓" : " ↑") : "");

  return (
    <div className="overflow-hidden rounded-[10px] border border-border bg-card">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2.5 border-b border-border px-5 py-3">
        <div role="group" aria-label={tx("Arrange banks")} className="inline-flex rounded-md border border-border bg-background p-0.5">
          {(
            [
              [true, "By group"],
              [false, "By size"],
            ] as const
          ).map(([g, label]) => (
            <button
              key={label}
              type="button"
              onClick={() => {
                setGrouped(g);
                if (!g) {
                  setSortKey("assets");
                  setSortDir(-1);
                }
              }}
              aria-pressed={grouped === g}
              className={`rounded-[5px] px-3 py-1 text-[13px] font-medium transition-colors duration-150 ${
                grouped === g
                  ? "bg-card text-foreground shadow-[0_1px_2px_rgb(0_0_0/0.08)]"
                  : "text-muted-foreground hover:text-foreground"
              }`}
            >
              {tx(label)}
            </button>
          ))}
        </div>
        <span className="text-[13px] text-muted-foreground">
          {tx(query.trim() ? tx("{0} of {1} banks", {0: hits.length, 1: rows.length}) : tx("{0} banks", {0: rows.length}))}
        </span>
        <label className="ml-auto flex h-8 w-full items-center gap-2 rounded-md border border-border bg-background px-2.5 transition-colors focus-within:border-primary sm:w-56">
          <Search aria-hidden className="size-3.5 shrink-0 text-muted-foreground" />
          <input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder={tx("Find a bank")}
            aria-label={tx("Find a bank")}
            className="w-full bg-transparent text-[13px] text-foreground placeholder:text-faint focus:outline-none"
          />
        </label>
      </div>

      <ScrollX label={tx("Bank register — scrolls horizontally")}>
        <table className="w-full min-w-[960px] border-collapse text-foreground">
          <thead>
            <tr>
              <th className={`${head} pl-5 text-left text-muted-foreground`}>{tx("Bank")}</th>
              {COLUMNS.map((c, i) => (
                <th key={c.label} className={`${head} text-right ${i === COLUMNS.length - 1 ? "pr-5" : ""}`}>
                  <button
                    type="button"
                    onClick={() => clickSort(c.key)}
                    className={`transition-colors duration-150 ${
                      sortKey === c.key && c.label !== "Share" ? "text-foreground" : "text-muted-foreground hover:text-foreground"
                    }`}
                  >
                    {tx(c.label)}
                    {c.label !== "Share" && tx(arrow(c.key))}
                  </button>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {hits.length === 0 ? (
              <tr>
                <td colSpan={8} className="px-5 py-8 text-[13px] text-muted-foreground">{tx("No bank matches “")}{tx(query)}”.
                </td>
              </tr>
            ) : grouped ? (
              groups.map(([code, label]) => {
                const list = hits.filter((r) => r.groupCode === code);
                if (!list.length) return null;
                return (
                  <Fragment key={code}>
                    <GroupRule label={tx(label)} list={list} />
                    {sort(list).map((r) => (
                      <Row key={r.ticker} r={r} />
                    ))}
                  </Fragment>
                );
              })
            ) : (
              sort(hits).map((r, i) => <Row key={r.ticker} r={r} rank={i + 1} />)
            )}
          </tbody>
        </table>
      </ScrollX>

      <p className="border-t border-border px-5 py-3 text-[12px] leading-relaxed text-muted-foreground">{tx("Click a column to rank, a bank to open it. Shares are of the lending banks’ combined assets; Takasbank, a clearing house, holds member collateral and takes no share. A bank that has not filed {0} shows a dash and its last quarter in amber. Banks marked New have under three years of filings, so their ratios can be extreme.", {0: quarter(latest)})}</p>
    </div>
  );
}
