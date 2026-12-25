import Link from "next/link";
import { useText } from "@/i18n/use-text";

export default function NotFound() {
  const tx = useText();
  return (
    <main className="mx-auto w-full max-w-[calc(var(--page-max)+2*var(--page-pad))] px-[var(--page-pad)] py-12">
      <p className="text-[15px] text-muted-foreground">404</p>
      <h1 className="mt-2 text-[clamp(32px,3.6vw,50px)] leading-[1.05] font-bold tracking-[-0.028em]">{tx("Page not found")}</h1>
      <p className="mt-3 text-[15px] text-muted-foreground">{tx("This page does not exist or has moved.")}</p>
      <Link href="/" className="mt-5 inline-block text-[15px] font-medium text-primary hover:underline">{tx("Back to the dashboard")}</Link>
    </main>
  );
}
