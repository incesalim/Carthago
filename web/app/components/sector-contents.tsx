"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";
import { useText } from "@/i18n/use-text";
import styles from "./sector-report.module.css";

/** How long after the last scroll the rail stays at full strength. */
const IDLE_MS = 1400;

/**
 * Topic navigation as a side rail: one short stacked line per section in the
 * left margin, beside the content column. It takes no room in the page: it appears once the
 * reader scrolls down into the sections, the line of the section being read is
 * longer and in the accent colour, and while scrolling that section's name
 * shows beside it. Hover or keyboard focus (a tap on a touch screen) opens the
 * full list of names. Only reading position is client state; section content
 * and figures are server-rendered.
 *
 * The chart-period control, when a page has one, stays in the page under the
 * header.
 */
export function SectorContents({ sections, controls }: {
  sections: { id: string; label: string }[];
  controls?: ReactNode;
}) {
  const tx = useText();
  const [active, setActive] = useState(sections[0]?.id);
  const [shown, setShown] = useState(false);
  const [scrolling, setScrolling] = useState(false);
  const [open, setOpen] = useState(false);
  const rail = useRef<HTMLElement>(null);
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
        let current: HTMLElement | undefined = nodes[0];
        for (const node of nodes) {
          if (node.getBoundingClientRect().top <= edge) current = node;
        }
        if (window.scrollY + window.innerHeight >= document.documentElement.scrollHeight - 4) current = nodes.at(-1);
        if (current) setActive(current.id);
        // Hidden at the top of the page, where the header reads alone, and
        // above the sections (a chapter's opening frame); it appears once the
        // reader scrolls down into them.
        const first = nodes[0]?.getBoundingClientRect().top ?? 0;
        setShown(window.scrollY > 120 && first < window.innerHeight * 0.75);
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

  return <>
    <nav ref={rail} aria-label={tx("On this page")} className={styles.rail}
      data-shown={shown || open || undefined} data-scrolling={scrolling || undefined} data-open={open || undefined}>
      <ol>
        {sections.map(({ id, label }) => <li key={id}>
          <a href={`#${id}`}
            onClick={event => {
              // Without hover, the first tap opens the list of names; a tap
              // on a name then goes there.
              if (!open && window.matchMedia("(hover: none)").matches) {
                event.preventDefault();
                setOpen(true);
                return;
              }
              setActive(id);
              setOpen(false);
            }}
            aria-current={active === id ? "location" : undefined}>
            <span className={styles.railLabel}>{tx(label)}</span>
            <span className={styles.railTick} aria-hidden="true" />
          </a>
        </li>)}
      </ol>
    </nav>
    {controls && <div className={styles.period}><span>{tx("Chart period")}</span>{controls}</div>}
  </>;
}
