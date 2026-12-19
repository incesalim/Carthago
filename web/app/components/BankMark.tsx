/**
 * BankMark — a bank's square brand mark, for the left edge of any row that
 * names a bank (tables, rankings, pickers, search results).
 *
 * One shape for every bank: a white rounded tile with the bank's symbol
 * centred in it (web/public/logos/<TICKER>.png, see app/lib/bank-marks.ts).
 * The tile stays white in dark mode on purpose — a navy or black mark
 * (Halkbank, Odeabank) would vanish on a dark surface otherwise.
 *
 * Decorative: the bank's name is always printed next to it, so the mark is
 * aria-hidden and has no alt text. A ticker without a committed mark gets the
 * same tile with the name's initials — never a broken image.
 */
import Image from "next/image";
import { BANK_MARKS } from "@/app/lib/bank-marks";
import { bankDisplayName } from "@/app/lib/bank_names";
import { cn } from "@/app/lib/cn";

export function hasBankMark(ticker: string): boolean {
  return BANK_MARKS.has(ticker.toUpperCase());
}

function initials(ticker: string): string {
  const words = bankDisplayName(ticker).split(/\s+/).filter((w) => /^\p{L}/u.test(w));
  const s = words.map((w) => w[0]).join("").slice(0, 2);
  return (s || ticker.slice(0, 2)).toLocaleUpperCase("tr");
}

interface Props {
  ticker: string;
  /** Edge length in px. 18 in single-line rows, 28 beside a two-line name. */
  size?: number;
  className?: string;
}

export default function BankMark({ ticker, size = 18, className }: Props) {
  const t = ticker.toUpperCase();
  const style = { width: size, height: size, borderRadius: Math.max(3, Math.round(size * 0.24)) };
  const tile =
    "inline-flex shrink-0 select-none items-center justify-center overflow-hidden ring-1 ring-black/10 dark:ring-white/15";

  if (!BANK_MARKS.has(t)) {
    return (
      <span
        aria-hidden
        data-bank-mark={t}
        className={cn(tile, "bg-muted font-semibold leading-none text-muted-foreground", className)}
        style={{ ...style, fontSize: Math.max(8, Math.round(size * 0.42)) }}
      >
        {initials(t)}
      </span>
    );
  }
  return (
    <span aria-hidden data-bank-mark={t} className={cn(tile, "bg-white", className)} style={style}>
      <Image src={`/logos/${t}.png`} alt="" width={size} height={size} unoptimized className="h-full w-full" />
    </span>
  );
}
