/**
 * BankNewsSection — the bank page's "In the news" block: the /news lines that
 * name this bank (src/news/bank_tagger.py), less the filings the list below has.
 * Headline and link only; each row opens the original.
 */
import { useText } from "@/i18n/use-text";
import Link from "next/link";
import type { Story } from "@/app/lib/news-feed";
import { Card } from "@/app/components/ui/card";

/** ISO date → "14 Apr 2026", Turkey time. */
function fmtDate(iso: string): string {
  return new Date(iso).toLocaleDateString("en-GB", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    timeZone: "Europe/Istanbul",
  });
}

export default function BankNewsSection({ items }: { items: Story[] }) {
  const tx = useText();
  return (
    <Card className="p-5">
      <div className="mb-3 flex items-baseline justify-between gap-2">
        <div className="text-sm font-bold text-foreground">{tx("Headlines")}</div>
        <Link href="/news" className="text-xs text-muted-foreground hover:text-foreground">{tx("all news →")}</Link>
      </div>
      <ul className="grid grid-cols-1 gap-x-6 gap-y-3 lg:grid-cols-2">
        {items.map(({ row: it, also }) => (
          <li key={`${it.source}-${it.external_id}`} className="text-xs">
            <a
              href={it.url}
              target="_blank"
              rel="noopener noreferrer"
              className="-mx-2 block rounded-lg px-2 py-1 transition hover:bg-accent"
            >
              <div className="flex items-center gap-2 text-[12px] tracking-wide text-muted-foreground">
                <span className="tabular-nums">{tx(fmtDate(it.published_at))}</span>
                <span className="truncate font-medium text-foreground/70" translate="no">{it.outlet}</span>
              </div>
              <div className="mt-0.5 leading-snug text-foreground line-clamp-2">
                <span lang="tr" translate="no">{it.title}</span>
              </div>
            </a>
            {also.length > 0 && (
              <div className="text-[12px] text-muted-foreground">
                {tx("also in")}{" "}
                {also.map((a, i) => (
                  <span key={a.url}>
                    {i > 0 && ", "}
                    <a href={a.url} target="_blank" rel="noopener noreferrer" translate="no" className="underline underline-offset-4 hover:text-foreground">{a.outlet}</a>
                  </span>
                ))}
              </div>
            )}
          </li>
        ))}
      </ul>
    </Card>
  );
}
