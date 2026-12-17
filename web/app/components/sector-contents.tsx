"use client";

import Link from "next/link";
import { useEffect, useRef, useState, type MouseEvent, type ReactNode } from "react";
import { useText } from "@/i18n/use-text";
import styles from "./sector-report.module.css";

/** The front frame's own anchors (components/front/front-parts.tsx). */
const FRONT_SECTIONS = [
  { id: "front-headline", label: "Summary" },
  { id: "who-moved", label: "Who moved?" },
];

/** How long after the last scroll the rail stays at full strength. */
const IDLE_MS = 1400;

/**
 * Topic navigation as a side rail: one short stacked line per section in the
 * left margin, beside the content column. It takes no room in the page and
 * appears as soon as the reader scrolls. The line of the section being read is
 * longer and in the accent colour (none is, above the first section), and
 * while scrolling that section's name shows beside it. Hover or keyboard focus
 * (a tap on a touch screen) opens the full list of names. Only reading
 * position is client state; section content and figures are server-rendered.
 *
 * The chart-period control, when a page has one, stays in the page under the
 * header.
 */
export function SectorContents({ sections: listed, controls, front = false }: {
  sections: { id: string; label: string }[];
  controls?: ReactNode;
  /** The page opens with the front frame (home and the chapter journeys):
   *  its lead and "Who moved?" get the first two lines, so the rail covers
   *  the whole page from the top. A list names the frame's own anchors
   *  instead (the economy frame has no "Who moved?"). */
  front?: boolean | { id: string; label: string }[];
}) {
  const tx = useText();
  const sections = Array.isArray(front) ? [...front, ...listed] : front ? [...FRONT_SECTIONS, ...listed] : listed;
  const [active, setActive] = useState<string | undefined>(sections[0]?.id);
  const [shown, setShown] = useState(false);
  const [scrolling, setScrolling] = useState(false);
  const ids = sections.map(section => section.id).join("|");

  useEffect(() => {
    const nodes = ids.split("|").map(id => document.getElementById(id)).filter((node): node is HTMLElement => !!node);
    let frame = 0;
    let idle = 0;
    let lastY = window.scrollY;
    const update = (fromScroll: boolean) => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(() => {
        const navH = parseFloat(getComputedStyle(document.documentElement).getPropertyValue("--nav-h")) || 60;
        const edge = navH + Math.min(160, window.innerHeight * 0.25);
        // Above the first section (a chapter's opening frame) no line is
        // current: every line stays grey until the sections begin.
        let current: HTMLElement | undefined;
        for (const node of nodes) {
          if (node.getBoundingClientRect().top <= edge) current = node;
        }
        if (window.scrollY + window.innerHeight >= document.documentElement.scrollHeight - 4) current = nodes.at(-1);
        setActive(current?.id);
        // Hidden at the top of the page, where the header reads alone; it
        // appears as soon as the reader starts scrolling.
        setShown(window.scrollY > 120);
        if (fromScroll && Math.abs(window.scrollY - lastY) > 2) {
          lastY = window.scrollY;
          setScrolling(true);
          window.clearTimeout(idle);
          idle = window.setTimeout(() => setScrolling(false), IDLE_MS);
        }
      });
    };
    const onScroll = () => update(true);
    const onResize = () => update(false);
    update(false);
    window.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("resize", onResize);
    return () => {
      cancelAnimationFrame(frame);
      window.clearTimeout(idle);
      window.removeEventListener("scroll", onScroll);
      window.removeEventListener("resize", onResize);
    };
  }, [ids]);

  return <>
    <SideRail label={tx("On this page")} shown={shown} scrolling={scrolling}
      items={sections.map(({ id, label }) => ({ key: id, href: `#${id}`, label: tx(label), current: active === id }))}
      onPick={setActive} />
    {controls && <div className={styles.period}><span>{tx("Chart period")}</span>{controls}</div>}
  </>;
}

/**
 * The rail itself: short stacked lines, the current one longer and in the
 * accent colour, names on hover/focus, or on a first tap where there is no
 * hover. Used for a chapter's sections (anchors) and a bank page's views
 * (routes).
 */
export function SideRail({ label, items, shown, scrolling = false, onPick }: {
  label: string;
  items: { key: string; href: string; label: string; current: boolean }[];
  shown: boolean;
  scrolling?: boolean;
  onPick?: (key: string) => void;
}) {
  const [open, setOpen] = useState(false);
  const rail = useRef<HTMLElement>(null);

  // A tap outside the opened list (touch screens) closes it.
  useEffect(() => {
    if (!open) return;
    const close = (event: PointerEvent) => {
      if (!rail.current?.contains(event.target as Node)) setOpen(false);
    };
    const escape = (event: KeyboardEvent) => { if (event.key === "Escape") setOpen(false); };
    document.addEventListener("pointerdown", close);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("pointerdown", close);
      document.removeEventListener("keydown", escape);
    };
  }, [open]);

  return <nav ref={rail} aria-label={label} className={styles.rail} data-side-rail
    data-shown={shown || open || undefined} data-scrolling={scrolling || undefined} data-open={open || undefined}>
    <ol>
      {items.map(item => {
        const route = item.href.startsWith("/");
        const body = <>
          <span className={styles.railLabel}>{item.label}</span>
          <span className={styles.railTick} aria-hidden="true" />
        </>;
        const onClick = (event: MouseEvent<HTMLAnchorElement>) => {
          // Without hover, the first tap opens the list of names; a tap on a
          // name then goes there.
          if (!open && window.matchMedia("(hover: none)").matches) {
            event.preventDefault();
            setOpen(true);
            return;
          }
          onPick?.(item.key);
          setOpen(false);
        };
        return <li key={item.key}>
          {route
            ? <Link href={item.href} title={item.label} onClick={onClick} aria-current={item.current ? "page" : undefined}>{body}</Link>
            : <a href={item.href} title={item.label} onClick={onClick} aria-current={item.current ? "location" : undefined}>{body}</a>}
        </li>;
      })}
    </ol>
  </nav>;
}
