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
type NavItem = { href: string; label: string; children?: NavChild[] };
type NavSection = { id: string; label: string; items: NavItem[] };

const SECTIONS: NavSection[] = [
  {
    id: "sector",
    label: "Sector",
    items: [
      // FSR story order (spine S1→S7): size → credit → funding → liquidity →
      // asset quality → solvency → earnings. Digital lives under Markets &
      // Macro (structure/context, not a CAMELS vital — audit: relocate).
      { href: "/", label: "Overview" },
      { href: "/credit", label: "Credit" },
      // Funding and liquidity merges Deposits, Liquidity and Market Risk's
      // repricing gap; the three old pages are its detail (reference) layer.
      { href: "/funding", label: "Funding and liquidity" },
      { href: "/asset-quality", label: "Asset Quality" },
      { href: "/capital", label: "Capital" },
      { href: "/profitability", label: "Profitability" },
    ],
  },
  {
    id: "banks",
    label: "By Bank",
    items: [
      { href: "/banks", label: "Banks" },
      { href: "/cross-bank", label: "Compare" },
      // /products is intentionally UNLISTED — reachable by direct URL, but kept
      // out of the nav, the sitemap and search (noindex). Don't re-add it here.
      { href: "/ownership", label: "Ownership" },
      { href: "/actions", label: "Actions" },
    ],
  },
  {
    id: "markets",
    label: "Markets & Macro",
    items: [
      { href: "/rates", label: "Rates" },
      { href: "/funds", label: "Funds" },
      { href: "/digital", label: "Digital" },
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
      { href: "/regulation", label: "Regulation" },
      // The reference layer's front door: sources, definitions, downloads, API.
      { href: "/data", label: "Data and methods" },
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
const NAV_ALIASES: Record<string, string> = { "/deposits": "/funding", "/liquidity": "/funding", "/market-risk": "/funding", "/methodology": "/data" };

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

/** One section's pages, laid out as columns in the open desktop panel. */
function SectionPanel({
  section,
  pathname,
  onNavigate,
}: {
  section: NavSection;
  pathname: string;
  onNavigate: () => void;
}) {
  const tx = useText();
  const active = bestMatch(pathname, section.items.flatMap(hrefsOf));
  return (
    <ul className="grid grid-cols-[repeat(auto-fill,minmax(210px,1fr))] gap-x-8 gap-y-1">
      {section.items.map((item) => (
        <li key={item.href} className="flex flex-col">
          {item.children ? (
            <>
              <span className="px-3 pb-1 pt-2 text-[15px] font-semibold text-foreground">{tx(item.label)}</span>
              <ul className="flex flex-col">
                {item.children.map((c) => (
                  <li key={c.href}>
                    <Link
                      href={c.href}
                      aria-current={active === c.href ? "page" : undefined}
                      onClick={onNavigate}
                      className={cn(
                        "block rounded-md px-3 py-1.5 text-[14px] transition-colors hover:bg-accent",
                        active === c.href ? "font-semibold text-primary" : "text-muted-foreground hover:text-foreground",
                      )}
                    >
                      {tx(c.label)}
                    </Link>
                  </li>
                ))}
              </ul>
            </>
          ) : (
            <Link
              href={item.href}
              aria-current={active === item.href ? "page" : undefined}
              onClick={onNavigate}
              className={cn(
                "block rounded-md px-3 py-2 text-[15px] font-semibold transition-colors hover:bg-accent",
                active === item.href ? "text-primary" : "text-foreground",
              )}
            >
              {tx(item.label)}
            </Link>
          )}
        </li>
      ))}
    </ul>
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
                    "shrink-0 whitespace-nowrap border-b-[3px] pb-2.5 pt-3 text-[14px] transition-colors",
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

export default function Nav() {
  const tx = useText();
  const pathname = usePathname() ?? "/";
  const here = locate(pathname);
  const [menu, setMenu] = React.useState<string | null>(null);
  const [drawer, setDrawer] = React.useState(false);
  const headerRef = React.useRef<HTMLElement>(null);
  const closeRef = React.useRef<HTMLButtonElement>(null);

  // Close the panel and the drawer whenever the route changes (links, back/forward).
  React.useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setMenu(null);
    setDrawer(false);
  }, [pathname]);

  // An open panel closes on Escape (focus returns to its trigger) or on a
  // click anywhere outside the header.
  React.useEffect(() => {
    if (!menu) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      document.getElementById(`nav-trigger-${menu}`)?.focus();
      setMenu(null);
    };
    const onPointer = (e: PointerEvent) => {
      if (!headerRef.current?.contains(e.target as Node)) setMenu(null);
    };
    document.addEventListener("keydown", onKey);
    document.addEventListener("pointerdown", onPointer);
    return () => {
      document.removeEventListener("keydown", onKey);
      document.removeEventListener("pointerdown", onPointer);
    };
  }, [menu]);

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

  const open = SECTIONS.find((s) => s.id === menu) ?? null;
  const rowActive = here ? bestMatch(pathname, here.section.items.map((i) => i.href)) : null;

  return (
    <>
      {/* The bar scrolls away on desktop — pages pin their own headers and
          toolbars to top:0 there. On phones it stays, as the rail's mobile bar
          did, so the menu button is always in reach. */}
      <header ref={headerRef} className="relative z-30 border-b border-border bg-card max-lg:sticky max-lg:top-0">
        <div className="mx-auto flex h-16 w-full max-w-[1440px] items-center gap-4 px-4 sm:px-6 lg:gap-8 lg:px-9">
          <Brand />
          <nav aria-label={tx("Primary")} className="hidden h-full items-stretch gap-1 lg:flex">
            {SECTIONS.map((s) => {
              const current = here?.section.id === s.id;
              const expanded = menu === s.id;
              return (
                <button
                  key={s.id}
                  id={`nav-trigger-${s.id}`}
                  type="button"
                  aria-expanded={expanded}
                  aria-controls={`nav-panel-${s.id}`}
                  onClick={() => setMenu(expanded ? null : s.id)}
                  className={cn(
                    "inline-flex items-center gap-1.5 border-b-[3px] px-3 pt-[3px] text-[15px] font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-ring",
                    current ? "border-primary text-foreground" : "border-transparent text-muted-foreground hover:text-foreground",
                    expanded && "text-foreground",
                  )}
                >
                  {tx(s.label)}
                  <ChevronDown aria-hidden className={cn("size-4 transition-transform", expanded && "rotate-180")} />
                </button>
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

        {open && (
          // Dims the page under the open panel: on the dark theme panel and
          // page are the same surface, and a shadow alone doesn't part them.
          // Inside the header, so the outside-click handler doesn't see it —
          // it closes the panel itself.
          <div
            aria-hidden
            onClick={() => setMenu(null)}
            className="absolute inset-x-0 top-full hidden h-screen bg-foreground/10 lg:block dark:bg-black/50"
          />
        )}
        {open && (
          <div
            id={`nav-panel-${open.id}`}
            role="region"
            aria-labelledby={`nav-trigger-${open.id}`}
            className="absolute inset-x-0 top-full hidden border-b border-border bg-card shadow-sheet lg:block"
          >
            <div className="mx-auto w-full max-w-[1440px] px-6 py-6">
              <SectionPanel section={open} pathname={pathname} onNavigate={() => setMenu(null)} />
            </div>
          </div>
        )}
      </header>

      {/* Where you are: the current section's pages, always visible. Replaces
          the rail's expanded group. Routes outside the nav (about, methodology,
          privacy, a bank's own page tabs) show no row. */}
      {here && (
        <nav aria-label={tx(here.section.label)} className="border-b border-border bg-card">
          <div className="mx-auto flex w-full max-w-[1440px] gap-6 overflow-x-auto px-4 sm:px-6 lg:px-9">
            <React.Suspense fallback={<SectionLinks items={here.section.items} rowActive={rowActive} pathname={pathname} asof={null} />}>
              <SectionLinksAsOf items={here.section.items} rowActive={rowActive} pathname={pathname} />
            </React.Suspense>
          </div>
          {here.item.children && (
            <div className="border-t border-hair bg-background">
              <div className="mx-auto flex w-full max-w-[1440px] gap-5 overflow-x-auto px-4 sm:px-6 lg:px-9">
                {here.item.children.map((c) => (
                  <Link
                    key={c.href}
                    href={c.href}
                    aria-current={here.child === c.href ? "page" : undefined}
                    className={cn(
                      "shrink-0 whitespace-nowrap py-2 text-[13px] transition-colors",
                      here.child === c.href
                        ? "font-semibold text-primary"
                        : "text-muted-foreground hover:text-foreground",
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
