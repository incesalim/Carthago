"use client";

import { useText } from "@/i18n/use-text";
import * as React from "react";
import Image from "next/image";
import Link from "next/link";
import { usePathname, useSearchParams } from "next/navigation";
import { ChevronDown, Menu, X } from "lucide-react";
import { cn } from "@/app/lib/cn";
import { ThemeToggle } from "./ui/theme-toggle";
import LanguageSwitcher from "./LanguageSwitcher";

type NavChild = { href: string; label: string };
type NavItem = { href: string; label: string; blurb?: string; children?: NavChild[] };
type NavSection = { id: string; label: string; items: NavItem[] };

const SECTIONS: NavSection[] = [
  {
    id: "sector",
    label: "Sector",
    items: [
      // FSR story order (spine S1→S7): size → credit → funding → liquidity →
      // asset quality → solvency → earnings. Digital lives under Markets &
      // Macro (structure/context, not a CAMELS vital — audit: relocate).
      { href: "/", label: "Overview", blurb: "The sector at a glance, live" },
      { href: "/credit", label: "Credit", blurb: "Loan growth, mix and FX share" },
      // Funding and liquidity merges Deposits, Liquidity and Market Risk's
      // repricing gap; the three old pages are its detail (reference) layer.
      { href: "/funding", label: "Funding and liquidity", blurb: "Deposits, loan/deposit and liquidity buffers" },
      { href: "/asset-quality", label: "Asset Quality", blurb: "Problem loans, Stage 2 and coverage" },
      { href: "/capital", label: "Capital", blurb: "Capital adequacy, CET1 and leverage" },
      { href: "/profitability", label: "Profitability", blurb: "Returns, margins and costs" },
      // Cross-cut, not a CAMELS chapter: where the sector's balance sheet sits.
      { href: "/regions", label: "Regions", blurb: "Loans, deposits and branches by province" },
    ],
  },
  {
    id: "banks",
    label: "By Bank",
    items: [
      { href: "/banks", label: "Banks", blurb: "Every bank’s audited filings" },
      { href: "/cross-bank", label: "Compare", blurb: "Banks side by side, metric by metric" },
      // /products is intentionally UNLISTED — reachable by direct URL, but kept
      // out of the nav, the sitemap and search (noindex). Don't re-add it here.
      { href: "/ownership", label: "Ownership", blurb: "Shareholders and subsidiaries" },
      { href: "/actions", label: "Actions", blurb: "Buybacks, issues and capital events" },
    ],
  },
  {
    id: "markets",
    label: "Markets & Macro",
    items: [
      { href: "/rates", label: "Rates", blurb: "Policy, loan and deposit rates" },
      { href: "/funds", label: "Funds", blurb: "Mutual and pension funds" },
      { href: "/digital", label: "Digital", blurb: "Digital and mobile banking" },
      {
        href: "/non-bank",
        label: "Non-Bank",
        children: [
          { href: "/non-bank", label: "Overview" },
          { href: "/non-bank/share-of-banking", label: "Share of Banking" },
        ],
      },
      {
        href: "/economy",
        label: "Economy",
        children: [
          { href: "/economy", label: "Overview" },
          { href: "/economy/economic-growth", label: "Economic Growth" },
          { href: "/economy/balance-of-payments", label: "Balance of Payments" },
          { href: "/economy/budget", label: "Budget" },
          { href: "/economy/inflation", label: "Inflation" },
          { href: "/economy/foreign-trade", label: "Foreign Trade" },
        ],
      },
    ],
  },
  {
    id: "more",
    label: "More",
    items: [
      { href: "/regulation", label: "Regulation", blurb: "Rules and what changed" },
      // The reference layer's front door: sources, definitions, downloads, API.
      { href: "/data", label: "Data and methods", blurb: "Sources, definitions and the API" },
      {
        href: "/news",
        label: "News",
        children: [
          { href: "/news", label: "Sector Press" },
          { href: "/news/google", label: "Google News" },
        ],
      },
    ],
  },
];

/** Does `pathname` sit at or beneath `href`? The root only matches itself. */
// The funding chapter's detail pages are off the menu; they mark their chapter.
const NAV_ALIASES: Record<string, string> = { "/deposits": "/funding", "/liquidity": "/funding", "/market-risk": "/funding", "/methodology": "/data", "/about": "/data", "/privacy": "/data" };

function covers(pathname: string, href: string) {
  if (href === "/") return pathname === "/";
  const path = NAV_ALIASES[pathname] ?? pathname;
  return path === href || path.startsWith(`${href}/`);
}

/** The most specific href that covers the path — so /non-bank/share-of-banking
 *  marks "Share of Banking", not also the /non-bank "Overview" beside it. */
function bestMatch(pathname: string, hrefs: string[]): string | null {
  let best: string | null = null;
  for (const href of hrefs) {
    if (covers(pathname, href) && (best === null || href.length > best.length)) best = href;
  }
  return best;
}

const hrefsOf = (item: NavItem) => [item.href, ...(item.children ?? []).map((c) => c.href)];

/** The section the current route belongs to, with its active item and child. */
function locate(pathname: string) {
  let found: { section: NavSection; item: NavItem; child: string | null; len: number } | null = null;
  for (const section of SECTIONS) {
    for (const item of section.items) {
      const match = bestMatch(pathname, hrefsOf(item));
      if (match && (!found || match.length > found.len)) {
        found = { section, item, child: item.children ? match : null, len: match.length };
      }
    }
  }
  return found;
}

function Brand() {
  const tx = useText();
  return (
    <Link
      href="/"
      aria-label={tx("Carthago — home")}
      className="flex shrink-0 items-center gap-2.5 text-foreground"
    >
      {/* The compass has navy elements that sink into the dark page, so dark
          mode swaps to a tonally-lifted variant of the same mark. Both are
          transparent — no box on either ground. */}
      <Image
        src="/logo.png"
        alt=""
        width={30}
        height={30}
        priority
        unoptimized
        className="size-[30px] shrink-0 object-contain dark:hidden"
      />
      <Image
        src="/logo-dark.png"
        alt=""
        width={30}
        height={30}
        priority
        unoptimized
        className="hidden size-[30px] shrink-0 object-contain dark:block"
      />
      <span className="flex flex-col leading-none">
        <span className="text-[21px] font-bold tracking-[-0.02em]">{tx("Carthago")}</span>
        <span className="mt-1 hidden text-[11px] font-medium text-faint sm:block">{tx("Turkish banking data")}</span>
      </span>
    </Link>
  );
}

/**
 * One section's pages, as the card that drops from its button. Plain pages
 * form the first column, each with a line on what it holds; a page with
 * sub-pages (Economy, Non-Bank, News) becomes a titled group in a second
 * column, so the card stays a compact list rather than a full-width sheet.
 */
function MenuCard({ section, pathname, onNavigate }: { section: NavSection; pathname: string; onNavigate: () => void }) {
  const tx = useText();
  const active = bestMatch(pathname, section.items.flatMap(hrefsOf));
  const pages = section.items.filter((i) => !i.children);
  const groups = section.items.filter((i) => i.children);
  return (
    <div className={cn("grid gap-x-2 p-2", groups.length ? "w-[36rem] grid-cols-[1fr_13rem]" : "w-[22rem]")}>
      <ul className="flex flex-col">
        {pages.map((item) => {
          const on = active === item.href;
          return (
            <li key={item.href}>
              <Link
                href={item.href}
                aria-current={on ? "page" : undefined}
                onClick={onNavigate}
                className="group/item flex flex-col gap-0.5 rounded-md px-3 py-2.5 outline-none transition-colors duration-100 hover:bg-accent focus-visible:bg-accent"
              >
                <span className={cn("flex items-center gap-2 text-[14px] font-semibold leading-tight", on ? "text-primary" : "text-foreground")}>
                  {tx(item.label)}
                  {on && <span aria-hidden className="size-1.5 rounded-full bg-primary" />}
                </span>
                {item.blurb && <span className="text-[12.5px] leading-snug text-muted-foreground">{tx(item.blurb)}</span>}
              </Link>
            </li>
          );
        })}
      </ul>
      {groups.length > 0 && (
        <div className="flex flex-col gap-3 border-l border-hair py-1 pl-2">
          {groups.map((g) => (
            <div key={g.href} className="flex flex-col">
              <span className="px-3 pb-1 pt-1.5 text-[11px] font-semibold uppercase tracking-[0.06em] text-faint">{tx(g.label)}</span>
              <ul className="flex flex-col">
                {g.children!.map((c) => {
                  const on = active === c.href;
                  return (
                    <li key={c.href}>
                      <Link
                        href={c.href}
                        aria-current={on ? "page" : undefined}
                        onClick={onNavigate}
                        className={cn(
                          "block rounded-md px-3 py-1.5 text-[13.5px] outline-none transition-colors duration-100 hover:bg-accent focus-visible:bg-accent",
                          on ? "font-semibold text-primary" : "text-foreground",
                        )}
                      >
                        {tx(c.label)}
                      </Link>
                    </li>
                  );
                })}
              </ul>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

/** Every section, stacked — the phone menu. */
function DrawerLinks({ pathname, onNavigate }: { pathname: string; onNavigate: () => void }) {
  const tx = useText();
  const active = bestMatch(pathname, SECTIONS.flatMap((s) => s.items.flatMap(hrefsOf)));
  const link = (href: string, label: string, child = false) => (
    <Link
      key={href + label}
      href={href}
      aria-current={active === href ? "page" : undefined}
      onClick={onNavigate}
      className={cn(
        "block border-l-[3px] py-2 transition-colors",
        child ? "pl-7 text-[14px]" : "pl-4 text-[16px]",
        active === href
          ? "border-primary font-semibold text-foreground"
          : "border-transparent text-muted-foreground hover:text-foreground",
      )}
    >
      {tx(label)}
    </Link>
  );
  return (
    <div className="flex flex-col gap-5 overflow-y-auto px-2 py-4">
      {SECTIONS.map((section) => (
        <div key={section.id} className="flex flex-col">
          <span className="px-4 pb-1 text-[13px] font-semibold text-faint">{tx(section.label)}</span>
          {section.items.map((item) =>
            item.children ? (
              <div key={item.href} className="flex flex-col">
                <span className="py-2 pl-4 text-[16px] text-foreground">{tx(item.label)}</span>
                {item.children.map((c) => link(c.href, c.label, true))}
              </div>
            ) : (
              link(item.href, item.label)
            ),
          )}
        </div>
      ))}
    </div>
  );
}

/** Sector chapters read at a past month carry it between each other. */
const SECTOR_HREFS = new Set(["/", "/credit", "/funding", "/deposits", "/liquidity", "/asset-quality", "/capital", "/profitability", "/market-risk"]);

type SectionItem = { href: string; label: string };

function SectionLinks({ items, rowActive, pathname, asof }: { items: readonly SectionItem[]; rowActive: string | null; pathname: string; asof: string | null }) {
  const tx = useText();
  return <>
            {items.map((item) => {
              const active = rowActive === item.href;
              return (
                <Link
                  key={item.href}
                  href={SECTOR_HREFS.has(item.href) && asof ? `${item.href}?asof=${asof}` : item.href}
                  aria-current={active && pathname === item.href ? "page" : undefined}
                  className={cn(
                    "flex shrink-0 items-center whitespace-nowrap border-b-2 pt-0.5 text-[13.5px] transition-colors duration-150",
                    active
                      ? "border-primary font-semibold text-foreground"
                      : "border-transparent font-medium text-muted-foreground hover:text-foreground",
                  )}
                >
                  {tx(item.label)}
                </Link>
              );
            })}
  </>;
}

/** useSearchParams needs a Suspense boundary; the fallback is the same row without the month. */
function SectionLinksAsOf(props: { items: readonly SectionItem[]; rowActive: string | null; pathname: string }) {
  const asof = useSearchParams()?.get("asof") ?? null;
  return <SectionLinks {...props} asof={asof && /^\d{4}-\d{2}$/.test(asof) ? asof : null} />;
}

/** How long the pointer must rest on a section button before its menu opens,
 *  and how long it may stray before the menu closes. Short enough to feel
 *  immediate, long enough that sweeping across the bar opens nothing. */
const OPEN_DELAY = 90;
const CLOSE_DELAY = 180;

export default function Nav() {
  const tx = useText();
  const pathname = usePathname() ?? "/";
  const here = locate(pathname);
  const [menu, setMenu] = React.useState<string | null>(null);
  // Whether the open card appeared from nothing (fade in) or replaced another
  // card (swap in place, no second animation).
  const [fresh, setFresh] = React.useState(true);
  const [drawer, setDrawer] = React.useState(false);
  const chromeRef = React.useRef<HTMLDivElement>(null);
  const closeRef = React.useRef<HTMLButtonElement>(null);
  const timer = React.useRef<ReturnType<typeof setTimeout> | null>(null);

  const clearTimer = () => {
    if (timer.current) clearTimeout(timer.current);
    timer.current = null;
  };
  const menuRef = React.useRef<string | null>(null);
  React.useEffect(() => {
    menuRef.current = menu;
  }, [menu]);
  const show = React.useCallback((id: string | null) => {
    setFresh(menuRef.current === null);
    setMenu(id);
  }, []);

  // Close the menu and the drawer whenever the route changes.
  React.useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setMenu(null);
    setDrawer(false);
  }, [pathname]);

  // The header's height is published as --nav-h, so a page's own sticky
  // toolbar docks directly under it instead of sliding beneath.
  React.useEffect(() => {
    const el = chromeRef.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const root = document.documentElement;
    const publish = () => root.style.setProperty("--nav-h", `${el.offsetHeight}px`);
    publish();
    const ro = new ResizeObserver(publish);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  // An open menu closes on Escape (focus returns to its button) or on a
  // pointer press anywhere outside the header.
  React.useEffect(() => {
    if (!menu) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      document.getElementById(`nav-trigger-${menu}`)?.focus();
      setMenu(null);
    };
    const onPointer = (e: PointerEvent) => {
      if (!chromeRef.current?.contains(e.target as Node)) setMenu(null);
    };
    // Scrolling the page means the reader has moved on: a card left hanging
    // over content that slides beneath it reads as a glitch.
    const startY = window.scrollY;
    const onScroll = () => {
      if (Math.abs(window.scrollY - startY) > 24) setMenu(null);
    };
    document.addEventListener("keydown", onKey);
    document.addEventListener("pointerdown", onPointer);
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => {
      document.removeEventListener("keydown", onKey);
      document.removeEventListener("pointerdown", onPointer);
      window.removeEventListener("scroll", onScroll);
    };
  }, [menu]);

  React.useEffect(() => clearTimer, []);

  // Lock background scroll while the phone drawer is open; Escape closes it.
  React.useEffect(() => {
    if (!drawer) return;
    const previous = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    closeRef.current?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setDrawer(false);
    };
    document.addEventListener("keydown", onKey);
    return () => {
      document.body.style.overflow = previous;
      document.removeEventListener("keydown", onKey);
    };
  }, [drawer]);

  const rowActive = here ? bestMatch(pathname, here.section.items.map((i) => i.href)) : null;

  return (
    <>
      {/* One piece, pinned on every page and every screen: the bar and the
          current section's row never scroll away and never change shape
          between pages. Pages dock their own toolbars under it (--nav-h). */}
      <div ref={chromeRef} className="sticky top-0 z-30">
        <header className="border-b border-border bg-card">
          <div className="mx-auto flex h-14 w-full max-w-[1440px] items-center gap-4 px-4 sm:px-6 lg:gap-8 lg:px-9">
            <Brand />
            <nav aria-label={tx("Primary")} className="hidden h-full items-stretch gap-0.5 lg:flex">
              {SECTIONS.map((s) => {
                const current = here?.section.id === s.id;
                const expanded = menu === s.id;
                return (
                  <div
                    key={s.id}
                    className="relative flex"
                    onPointerEnter={(e) => {
                      if (e.pointerType !== "mouse") return;
                      clearTimer();
                      if (menu && menu !== s.id) show(s.id);
                      else if (!menu) timer.current = setTimeout(() => show(s.id), OPEN_DELAY);
                    }}
                    onPointerLeave={(e) => {
                      if (e.pointerType !== "mouse") return;
                      clearTimer();
                      timer.current = setTimeout(() => setMenu(null), CLOSE_DELAY);
                    }}
                  >
                    <button
                      id={`nav-trigger-${s.id}`}
                      type="button"
                      aria-expanded={expanded}
                      aria-controls={`nav-menu-${s.id}`}
                      onClick={() => {
                        clearTimer();
                        show(expanded ? null : s.id);
                      }}
                      className={cn(
                        "relative inline-flex items-center gap-1 px-3 text-[14.5px] font-semibold outline-none transition-colors duration-150",
                        "after:absolute after:inset-x-3 after:bottom-0 after:h-[3px] after:rounded-t-sm after:transition-colors after:duration-150",
                        current ? "text-foreground after:bg-primary" : "text-muted-foreground after:bg-transparent hover:text-foreground",
                        expanded && "text-foreground",
                        "focus-visible:rounded-md focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-ring",
                      )}
                    >
                      {tx(s.label)}
                      <ChevronDown
                        aria-hidden
                        className={cn("size-3.5 opacity-60 transition-transform duration-200 ease-out", expanded && "rotate-180 opacity-100")}
                      />
                    </button>
                    {expanded && (
                      <div
                        id={`nav-menu-${s.id}`}
                        role="region"
                        aria-labelledby={`nav-trigger-${s.id}`}
                        className={cn(
                          "absolute left-0 top-full z-40 pt-2",
                          fresh && "motion-safe:animate-in motion-safe:fade-in-0 motion-safe:slide-in-from-top-1 motion-safe:duration-150 motion-safe:ease-out",
                        )}
                      >
                        <div className="overflow-hidden rounded-lg border border-border bg-card shadow-sheet">
                          <MenuCard section={s} pathname={pathname} onNavigate={() => setMenu(null)} />
                        </div>
                      </div>
                    )}
                  </div>
                );
              })}
            </nav>
            <div className="ml-auto flex items-center gap-1">
              <LanguageSwitcher />
              <ThemeToggle />
              <button
                type="button"
                aria-label={tx("Open navigation menu")}
                aria-expanded={drawer}
                onClick={() => setDrawer(true)}
                className="inline-flex size-10 items-center justify-center rounded-md text-foreground transition-colors hover:bg-accent focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring lg:hidden"
              >
                <Menu className="size-5" />
              </button>
            </div>
          </div>
        </header>

        {/* Where you are: the current section's pages, always visible. */}
        {here && (
          <nav aria-label={tx(here.section.label)} className="border-b border-border bg-card">
            <div className="mx-auto flex h-11 w-full max-w-[1440px] items-stretch gap-6 overflow-x-auto px-4 [scrollbar-width:none] sm:px-6 lg:px-9">
              <React.Suspense fallback={<SectionLinks items={here.section.items} rowActive={rowActive} pathname={pathname} asof={null} />}>
                <SectionLinksAsOf items={here.section.items} rowActive={rowActive} pathname={pathname} />
              </React.Suspense>
            </div>
            {here.item.children && (
              <div className="border-t border-hair bg-background">
                <div className="mx-auto flex h-9 w-full max-w-[1440px] items-center gap-5 overflow-x-auto px-4 [scrollbar-width:none] sm:px-6 lg:px-9">
                  {here.item.children.map((c) => (
                    <Link
                      key={c.href}
                      href={c.href}
                      aria-current={here.child === c.href ? "page" : undefined}
                      className={cn(
                        "shrink-0 whitespace-nowrap text-[13px] transition-colors duration-150",
                        here.child === c.href ? "font-semibold text-primary" : "text-muted-foreground hover:text-foreground",
                      )}
                    >
                      {tx(c.label)}
                    </Link>
                  ))}
                </div>
              </div>
            )}
          </nav>
        )}
      </div>

      {/* Phone drawer */}
      {drawer && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div
            className="absolute inset-0 bg-foreground/20 backdrop-blur-sm"
            onClick={() => setDrawer(false)}
            aria-hidden
          />
          <aside
            role="dialog"
            aria-modal="true"
            aria-label={tx("Primary")}
            className="absolute inset-y-0 right-0 flex w-80 max-w-[88%] flex-col border-l border-border bg-card shadow-xl"
          >
            <div className="flex h-16 items-center justify-between gap-2 border-b border-border px-4">
              <Brand />
              <button
                ref={closeRef}
                type="button"
                aria-label={tx("Close navigation menu")}
                onClick={() => setDrawer(false)}
                className="inline-flex size-10 items-center justify-center rounded-md text-foreground transition-colors hover:bg-accent focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              >
                <X className="size-5" />
              </button>
            </div>
            <DrawerLinks pathname={pathname} onNavigate={() => setDrawer(false)} />
          </aside>
        </div>
      )}
    </>
  );
}
