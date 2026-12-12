"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import s from "./front.module.css";

/** "Data as of" month picker: a plain select that navigates, keeping the rest of the view. */
export function MonthSelect({ path, query, months, month, latest, label, latestLabel, monthNames }: {
  path: string;
  /** Current query without `asof`. */
  query: string;
  months: string[];
  month: string;
  latest: string;
  label: string;
  latestLabel: string;
  monthNames: string[];
}) {
  const router = useRouter();
  return <select className={s.dlSelect} data-hist={String(month !== latest)} aria-label={label} value={month}
    onChange={(e) => {
      const q = new URLSearchParams(query);
      if (e.target.value === latest) q.delete("asof"); else q.set("asof", e.target.value);
      const pin = q.get("pin");
      if (pin && pin >= (q.get("asof") ?? latest)) q.delete("pin");
      const qs = q.toString();
      router.push(`${path}${qs ? `?${qs}` : ""}`, { scroll: false });
    }}>
    {months.slice().reverse().map((m) => <option key={m} value={m}>
      {`${monthNames[Number(m.slice(5, 7)) - 1]} ${m.slice(0, 4)}${m === latest ? ` · ${latestLabel}` : ""}`}
    </option>)}
  </select>;
}

/** Escape closes the source drawer; focus moves to its close control when it opens. */
export function DrawerKeys({ closeHref }: { closeHref: string }) {
  const router = useRouter();
  useEffect(() => {
    document.getElementById("front-drawer-close")?.focus();
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") router.push(closeHref, { scroll: false }); };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [closeHref, router]);
  return null;
}
