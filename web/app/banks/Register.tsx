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
 * Flags are rules, not decoration: an amber "Last filed" = has not filed the
 * latest quarter; "New" = under three years on file; "clearing" = carried but
 * excluded from every share and concentration figure (Takasbank is a CCP).
 *
 * 2026-12-11 pass: no logos (half were illegible squeezed wordmarks, five were
 * placeholders), no filings column (38 rows of the same quarter), units in the
 * header not in every cell, a header that stays in view, rows rendered as
 * plain elements so a re-sort never remounts the table and jumps the page.
 */
import { useText } from "@/i18n/use-text";
import { Fragment, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { median } from "@/app/lib/heatmap-normalize";
import { normalizeSearchText } from "@/app/lib/search-text";
import { Search } from "lucide-react";
import BankMark from "@/app/components/BankMark";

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
  /** Longest run on file (the history meter is retired; kept for callers). */
  maxPeriods?: number;
  /** Fewer quarters than this marks a bank as new: its ratios can be extreme. */
  youngQuarters?: number;
  /** One line on what the figures are, printed above the footnote. */
  caption?: string;
}

type SortKey = "assets" | "roe" | "npl" | "nim" | "car";

/** ONE entry per body cell after the bank name — the header and the row are two
 *  halves of the same column list, so they cannot drift apart. (They did: the
 *  share cell had no header, which shifted every label one column left and made
 *  the table print each bank's share under "ROE".)
 *
 *  `share` sorts by assets: share is assets ÷ a constant, so the orders are
 *  identical, and giving it its own key would just let the two disagree. */
const COLUMNS: { key: SortKey; label: string; unit: string }[] = [
  { key: "assets", label: "Total assets", unit: "₺ bn" },
  { key: "assets", label: "Share", unit: "% of assets" },
  { key: "roe", label: "ROE", unit: "%" },
  { key: "npl", label: "NPL", unit: "%" },
  { key: "nim", label: "NIM", unit: "%" },
  { key: "car", label: "CAR", unit: "%" },
];

/** Units live in the column header, so a cell is the number alone. */
const bn = (v: number | null) =>
  v == null ? "—" : (v / 1e6).toLocaleString("en-US", { maximumFractionDigits: 0 });
const p1 = (v: number | null) => (v == null ? "—" : (v * 100).toFixed(1));
const p2 = (v: number | null) => (v == null ? "—" : (v * 100).toFixed(2));
/** CAR arrives in percentage POINTS already (audited §4). */
const pts = (v: number | null) => (v == null ? "—" : v.toFixed(1));
const quarter = (p: string) => {
  const m = /^(\d{4})Q([1-4])$/.exec(p);
  return m ? `Q${m[2]} ${m[1]}` : p;
};

export default function Register({ rows, groups, latest, youngQuarters = 12, caption }: Props) {
  const tx = useText();
  const [query, setQuery] = useState("");
  const [grouped, setGrouped] = useState(true);
  const [sortKey, setSortKey] = useState<SortKey>("assets");
  const [sortDir, setSortDir] = useState<-1 | 1>(-1);
  // Phone: the bank and ONE figure, switchable (index into COLUMNS).
  const [phoneCol, setPhoneCol] = useState(0);
  const [restored, setRestored] = useState(false);

  // The reader's filter, arrangement, sort and phone figure live in the URL,
  // so Back and a shared link return to the same list.
  useEffect(() => {
    const sp = new URLSearchParams(window.location.search);
    const q = sp.get("q");
    const sk = sp.get("sort") as SortKey | null;
    const col = Number(sp.get("col"));
    /* eslint-disable react-hooks/set-state-in-effect */
    if (q) setQuery(q);
    if (sp.get("view") === "size") setGrouped(false);
    if (sk && COLUMNS.some((c) => c.key === sk)) setSortKey(sk);
    if (sp.get("dir") === "asc") setSortDir(1);
    if (Number.isInteger(col) && col > 0 && col < COLUMNS.length) setPhoneCol(col);
    setRestored(true);
    /* eslint-enable react-hooks/set-state-in-effect */
  }, []);
  useEffect(() => {
    if (!restored) return;
    const sp = new URLSearchParams(window.location.search);
    const set = (k: string, v: string | null) => (v ? sp.set(k, v) : sp.delete(k));
    set("q", query.trim() || null);
    set("view", grouped ? null : "size");
    set("sort", sortKey === "assets" ? null : sortKey);
    set("dir", sortDir === 1 ? "asc" : null);
    set("col", phoneCol ? String(phoneCol) : null);
    const qs = sp.toString();
    window.history.replaceState(window.history.state, "", `${window.location.pathname}${qs ? `?${qs}` : ""}${window.location.hash}`);
  }, [restored, query, grouped, sortKey, sortDir, phoneCol]);
  const onPhone = (i: number) => (i === phoneCol ? "" : "max-sm:hidden");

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

  // The header stays under the site bar while the 45 rows scroll past it.
  // Below lg the table sits in a horizontal scroller, which becomes the
  // sticky container: an offset there pushed the header down over the first
  // group row, so it pins at 0 (sticky only for the left-pinned Bank cell).
  const head = "sticky top-0 lg:top-[var(--nav-h)] z-10 whitespace-nowrap border-b border-border bg-card px-3 pb-2.5 pt-3 align-bottom text-[12px] font-medium";
  const num = "border-b border-hair px-3 py-2.5 text-center text-[13px] tabular-nums";

  /** A bank row: a plain function, so a re-sort reorders rows instead of
   *  remounting them (a fresh component type each render did, and the browser
   *  lost its scroll anchor). */
  const row = (r: RegisterRow, rank?: number) => {
    const share = shareOf(r);
    const young = r.periods < youngQuarters;
    const tone = (v: number | null) =>
      v == null ? "text-faint" : v < 0 ? "text-negative" : "text-foreground";
    return (
      <tr key={r.ticker} className="group transition-colors duration-100 hover:bg-accent/60">
        {/* Phone: the bank column stays put while the figures scroll under it. */}
        <td className="border-b border-hair bg-card py-2 pl-5 pr-3 max-lg:sticky max-lg:left-0 max-lg:z-[1] max-sm:pl-4">
          <Link href={`/banks/${r.ticker}`} className="flex items-center gap-3 outline-none focus-visible:underline" title={tx("Open {0}", {0: r.name})}>
            {rank != null && (
              <span className="w-5 shrink-0 text-right text-[12px] tabular-nums text-faint">{tx(rank)}</span>
            )}
            <BankMark ticker={r.ticker} size={28} />
            <span className="flex min-w-0 flex-col leading-tight">
              <span className="flex items-center gap-2">
                <span className="truncate text-[14px] font-medium text-foreground group-hover:text-primary">{tx(r.name)}</span>
                {young && (
                  <span
                    className="shrink-0 rounded-sm bg-muted px-1.5 py-px text-[12px] font-medium text-muted-foreground"
                    title={tx("Under three years of filings: ratios on a small, young balance sheet can be extreme")}
                  >{tx("New")}</span>
                )}
                {r.excluded && (
                  <span
                    className="shrink-0 rounded-sm bg-muted px-1.5 py-px text-[12px] font-medium text-warning"
                    title={tx("Central clearing / CCP — carried, but excluded from share and concentration stats")}
                  >{tx("Clearing house")}</span>
                )}
              </span>
              <span className="mt-0.5 text-[12px] text-muted-foreground">
                {tx(r.ticker)}
                {!grouped && <>{" · "}{tx(r.groupLabel)}</>}
                {r.latest !== latest && (
                  <span className="font-medium text-warning" title={tx("Has not filed {0} yet", {0: quarter(latest)})}>
                    {" · "}{tx("Last filed {0}", {0: quarter(r.latest)})}
                  </span>
                )}
              </span>
            </span>
          </Link>
        </td>
        <td className={`${num} text-foreground ${onPhone(0)}`}>{tx(bn(r.assets))}</td>
        <td className={`border-b border-hair px-3 py-2.5 ${onPhone(1)}`}>
          <div className="flex items-center justify-center gap-2.5">
            <span className="h-1.5 w-16 shrink-0 overflow-hidden rounded-full bg-muted max-sm:hidden">
              <span
                className="block h-full rounded-full bg-data"
                style={{ width: `${((r.excluded ? 0 : (r.assets ?? 0)) / maxAssets) * 100}%` }}
              />
            </span>
            <span className="w-12 text-right text-[13px] tabular-nums text-muted-foreground">
              {tx(share == null ? "—" : (share * 100).toFixed(1))}
            </span>
          </div>
        </td>
        <td className={`${num} ${tone(r.roe)} ${onPhone(2)}`}>{tx(p1(r.roe))}</td>
        <td className={`${num} ${tone(r.npl)} ${onPhone(3)}`}>{tx(p2(r.npl))}</td>
        <td className={`${num} ${tone(r.nim)} ${onPhone(4)}`}>{tx(p2(r.nim))}</td>
        <td className={`${num} pr-5 ${tone(r.car)} ${onPhone(5)}`}>{tx(pts(r.car))}</td>
      </tr>
    );
  };

  /** A group row: the group's asset subtotal, its share, and its MEDIAN ratios. */
  const groupRule = (code: string, label: string, list: RegisterRow[]) => {
    const lend = list.filter((r) => !r.excluded);
    const a = lend.reduce((s, r) => s + (r.assets ?? 0), 0);
    const m = (k: "roe" | "npl" | "nim" | "car") => median(lend.map((r) => r[k]));
    const med = "border-b border-border bg-background px-3 pb-2 pt-5 text-center text-[12px] tabular-nums text-muted-foreground";
    return (
      <tr key={`group-${code}`}>
        <td className="border-b border-border bg-background pb-2 pl-5 pr-3 pt-5 max-lg:sticky max-lg:left-0 max-lg:z-[1] max-sm:pl-4">
          <span className="text-[13px] font-semibold text-foreground">{tx(label)}</span>
          <span className="ml-2 text-[12px] text-muted-foreground">
            {tx(list.length === 1 ? "1 bank" : "{0} banks", {0: list.length})}<span className="max-sm:hidden">{" · "}{tx("total assets, median ratios")}</span>
          </span>
        </td>
        <td className={`${med} ${onPhone(0)}`}>{tx(bn(a))}</td>
        <td className={`${med} ${onPhone(1)}`}>{tx(total ? ((a / total) * 100).toFixed(1) : "—")}</td>
        <td className={`${med} ${onPhone(2)}`}>{tx(p1(m("roe")))}</td>
        <td className={`${med} ${onPhone(3)}`}>{tx(p2(m("npl")))}</td>
        <td className={`${med} ${onPhone(4)}`}>{tx(p2(m("nim")))}</td>
        <td className={`${med} pr-5 ${onPhone(5)}`}>{tx(pts(m("car")))}</td>
      </tr>
    );
  };

  const arrow = (k: SortKey) => (sortKey === k ? (sortDir < 0 ? " ↓" : " ↑") : "");

  return (
    // No overflow clip on the card: it would trap the sticky header. Phones
    // scroll the table sideways inside its own region instead.
    <div className="rounded-[10px] border border-border bg-card">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2.5 rounded-t-[10px] border-b border-border px-5 py-3 max-sm:px-4">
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
        <label className="sm:hidden flex items-center gap-2 text-[13px] text-muted-foreground">
          {tx("Show")}
          <select
            value={phoneCol}
            onChange={(e) => {
              const i = Number(e.target.value);
              setPhoneCol(i);
              setSortKey(COLUMNS[i].key);
              setSortDir(COLUMNS[i].key === "npl" ? 1 : -1);
            }}
            className="h-8 rounded-md border border-border bg-background px-2 text-[13px] font-medium text-foreground"
          >
            {COLUMNS.map((c, i) => (
              <option key={c.label} value={i}>{tx(c.label)}{c.unit ? ` (${tx(c.unit)})` : ""}</option>
            ))}
          </select>
        </label>
        <label className="ml-auto flex h-10 w-full items-center gap-2 rounded-md border border-border bg-background px-2.5 transition-colors focus-within:border-primary max-sm:order-first sm:h-8 sm:w-56">
          <Search aria-hidden className="size-3.5 shrink-0 text-muted-foreground" />
          <input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder={tx("Find a bank")}
            aria-label={tx("Find a bank")}
            className="w-full bg-transparent text-[14px] text-foreground placeholder:text-faint focus:outline-none sm:text-[13px]"
          />
        </label>
      </div>

      <div className="max-lg:overflow-x-auto" role="region" tabIndex={0} aria-label={tx("Bank register — scrolls horizontally")}>
        <table className="w-full border-collapse text-foreground sm:min-w-[600px] lg:min-w-[820px]">
          <thead>
            <tr>
              <th className={`${head} pl-5 text-left text-muted-foreground max-lg:left-0 max-lg:z-20 max-sm:pl-4`}>{tx("Bank")}</th>
              {COLUMNS.map((c, i) => (
                // Headers and figures are both centred (Salim's call, 2026-12-19).
                <th key={c.label} className={`${head} text-center ${i === COLUMNS.length - 1 ? "pr-5" : ""} ${onPhone(i)} max-sm:pr-4`}>
                  <button
                    type="button"
                    onClick={() => clickSort(c.key)}
                    className={`text-center transition-colors duration-150 ${
                      sortKey === c.key && c.label !== "Share" ? "text-foreground" : "text-muted-foreground hover:text-foreground"
                    }`}
                  >
                    {tx(c.label)}
                    {c.label !== "Share" && tx(arrow(c.key))}
                    <span className="block text-[12px] font-normal text-faint">{tx(c.unit)}</span>
                  </button>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {hits.length === 0 ? (
              <tr>
                <td colSpan={7} className="px-5 py-8 text-[13px] text-muted-foreground">{tx("No bank matches “")}{tx(query)}”.
                </td>
              </tr>
            ) : grouped ? (
              groups.map(([code, label]) => {
                const list = hits.filter((r) => r.groupCode === code);
                if (!list.length) return null;
                return (
                  <Fragment key={code}>
                    {groupRule(code, tx(label), list)}
                    {sort(list).map((r) => row(r))}
                  </Fragment>
                );
              })
            ) : (
              sort(hits).map((r, i) => row(r, i + 1))
            )}
          </tbody>
        </table>
      </div>

      <p className="border-t border-border px-5 py-3 text-[12px] leading-relaxed text-muted-foreground">{caption && <>{caption}{" "}</>}{tx("Click a column to rank, a bank to open it. Shares are of the lending banks’ combined assets; Takasbank, a clearing house, holds member collateral and takes no share. A bank that has not filed {0} shows dashes and, in amber, the last quarter it filed. Banks marked New have under three years of filings, so their ratios can be extreme.", {0: quarter(latest)})}</p>
    </div>
  );
}
