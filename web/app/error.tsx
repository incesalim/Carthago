"use client";

import { useText } from "@/i18n/use-text";

export default function ErrorPage({ reset }: { error: Error & { digest?: string }; reset: () => void }) {
  const tx = useText();
  return (
    <main className="mx-auto w-full max-w-[calc(var(--page-max)+2*var(--page-pad))] px-[var(--page-pad)] py-12">
      <h1 className="text-[clamp(32px,3.6vw,50px)] leading-[1.05] font-bold tracking-[-0.028em]">{tx("This page couldn’t load")}</h1>
      <p className="mt-3 text-[15px] text-muted-foreground">{tx("A server error occurred. Reload to try again.")}</p>
      <button type="button" onClick={reset} className="mt-5 rounded border border-border px-4 py-2 text-[15px] font-medium text-primary focus-visible:outline-2 focus-visible:outline-ring">
        {tx("Reload")}
      </button>
    </main>
  );
}
