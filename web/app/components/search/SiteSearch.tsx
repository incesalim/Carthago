"use client";

/**
 * The masthead search box: one field for banks, measures and pages, visible on
 * every width (on a phone it sits in the bar between the mark and the menu).
 * A combobox: arrows move, Enter opens, Escape clears; "/" focuses it from
 * anywhere on a desktop keyboard.
 */
import * as React from "react";
import { useRouter } from "next/navigation";
import { Search } from "lucide-react";
import { useText } from "@/i18n/use-text";
import { cn } from "@/app/lib/cn";
import { searchSite, type SearchResult } from "@/app/lib/site-search";
import BankMark from "@/app/components/BankMark";

export default function SiteSearch({ className }: { className?: string }) {
  const tx = useText();
  const router = useRouter();
  const id = React.useId();
  const inputRef = React.useRef<HTMLInputElement>(null);
  const [query, setQuery] = React.useState("");
  const [open, setOpen] = React.useState(false);
  const [active, setActive] = React.useState(0);
  const results = React.useMemo(() => searchSite(query, (s) => tx(s)), [query, tx]);
  const showList = open && query.trim().length > 0;
  // A phone bar has room for one word of placeholder.
  const [narrow, setNarrow] = React.useState(false);
  React.useEffect(() => {
    const mq = window.matchMedia("(max-width: 639px)");
    const on = () => setNarrow(mq.matches);
    on();
    mq.addEventListener("change", on);
    return () => mq.removeEventListener("change", on);
  }, []);

  // "/" focuses the box, unless the reader is already typing somewhere.
  React.useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== "/" || e.metaKey || e.ctrlKey || e.altKey) return;
      const t = e.target as HTMLElement | null;
      if (t && (t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName))) return;
      e.preventDefault();
      inputRef.current?.focus();
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, []);

  const go = (r: SearchResult) => {
    setQuery("");
    setOpen(false);
    inputRef.current?.blur();
    router.push(r.href);
  };

  const onKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setOpen(true);
      setActive((i) => Math.min(results.length - 1, i + 1));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setActive((i) => Math.max(0, i - 1));
    } else if (e.key === "Enter") {
      const r = results[active];
      if (r) {
        e.preventDefault();
        go(r);
      }
    } else if (e.key === "Escape") {
      if (query) setQuery("");
      else inputRef.current?.blur();
      setOpen(false);
    }
  };

  const listId = `${id}-list`;
  const optionId = (i: number) => `${id}-o${i}`;

  return (
    <div className={cn("relative min-w-0", className)}>
      <label className="flex h-10 items-center gap-2 rounded-md border border-border bg-background px-3 transition-colors focus-within:border-primary focus-within:ring-2 focus-within:ring-ring/30">
        <Search aria-hidden className="size-4 shrink-0 text-muted-foreground" />
        <span className="sr-only">{tx("Search banks and measures")}</span>
        <input
          ref={inputRef}
          type="search"
          role="combobox"
          aria-expanded={showList}
          aria-controls={listId}
          aria-autocomplete="list"
          aria-activedescendant={showList && results[active] ? optionId(active) : undefined}
          autoComplete="off"
          spellCheck={false}
          value={query}
          placeholder={tx(narrow ? "Search" : "Search banks and measures")}
          onChange={(e) => {
            setQuery(e.target.value);
            setActive(0);
            setOpen(true);
          }}
          onFocus={() => setOpen(true)}
          onBlur={() => setTimeout(() => setOpen(false), 120)}
          onKeyDown={onKeyDown}
          className="min-w-0 flex-1 bg-transparent text-[14px] text-foreground placeholder:text-muted-foreground focus:outline-none [&::-webkit-search-cancel-button]:hidden"
        />
        <kbd aria-hidden className="hidden shrink-0 rounded border border-border px-1.5 text-[12px] leading-5 text-faint xl:inline">/</kbd>
      </label>
      {showList && (
        <ul
          id={listId}
          role="listbox"
          aria-label={tx("Search results")}
          className={cn(
            "z-50 overflow-hidden border border-border bg-card py-1 shadow-sheet",
            // Phone: a full-width sheet under the bar. Desktop: a card under the box.
            "max-lg:fixed max-lg:inset-x-0 max-lg:top-[var(--nav-h)] max-lg:border-x-0",
            "lg:absolute lg:right-0 lg:top-full lg:mt-1.5 lg:w-full lg:min-w-[22rem] lg:rounded-lg",
          )}
        >
          {results.length === 0 ? (
            <li className="px-4 py-3 text-[14px] text-muted-foreground">{tx("No bank, measure or page matches “{0}”.", { 0: query.trim() })}</li>
          ) : (
            results.map((r, i) => (
              <li
                key={`${r.kind}-${r.href}-${i}`}
                id={optionId(i)}
                role="option"
                aria-selected={i === active}
                onMouseDown={(e) => {
                  e.preventDefault();
                  go(r);
                }}
                onMouseEnter={() => setActive(i)}
                className={cn(
                  "flex cursor-pointer items-baseline justify-between gap-4 px-4 py-2.5",
                  i === active ? "bg-accent" : "",
                )}
              >
                <span className="flex min-w-0 items-center gap-2 self-center text-[14px] font-medium text-foreground">
                  {r.kind === "bank" && <BankMark ticker={r.ticker} />}
                  <span className="truncate">{r.kind === "bank" ? tx(r.name) : tx(r.label)}</span>
                </span>
                <span className="shrink-0 text-[13px] tabular-nums text-muted-foreground">
                  {r.kind === "bank" ? tx(r.ticker) : r.kind === "measure" ? tx(r.page) : tx(r.section)}
                </span>
              </li>
            ))
          )}
        </ul>
      )}
    </div>
  );
}
