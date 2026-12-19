/**
 * Shared frame for every /admin page: the sign-in gate, the header with the
 * section tabs, and the section head. One frame so Overview, Coverage,
 * Documents, Signals and Agents read as one tool rather than five pages.
 *
 * Type sizes follow DESIGN.md ("nothing a reader needs below 13px"; labels
 * 11–12px). The old control center used 8.5px mono caps.
 */
import type { ReactNode } from "react";
import Link from "next/link";
import { AdminAuthError, requireAdmin } from "@/app/lib/admin-auth";
import { Card } from "@/app/components/ui";
import LoginForm from "./LoginForm";

export type AdminTab = "overview" | "coverage" | "documents" | "signals" | "agents";

const TABS: { key: AdminTab; label: string; href: string }[] = [
  { key: "overview", label: "Overview", href: "/admin" },
  { key: "coverage", label: "Coverage", href: "/admin/coverage" },
  { key: "documents", label: "Documents", href: "/admin/documents" },
  { key: "signals", label: "Signals", href: "/admin/signals" },
  { key: "agents", label: "Agents", href: "/admin/agents" },
];

function Forbidden() {
  return (
    <main className="mx-auto max-w-md px-4 py-24">
      <Card className="p-8 text-center">
        <h1 className="text-lg font-semibold text-foreground">Admin not configured</h1>
        <p className="mt-2 text-sm text-muted-foreground">
          Set an <code className="rounded bg-muted px-1">ADMIN_PASSWORD</code> secret on the Worker
          to enable the password login (or <code className="rounded bg-muted px-1">ADMIN_DEV_BYPASS=1</code>{" "}
          for local dev). See <code className="rounded bg-muted px-1">docs/ADMIN.md</code>.
        </p>
      </Card>
    </main>
  );
}

/**
 * Returns the page to render instead of the admin content (sign-in form or the
 * not-configured card), or null when the visitor is signed in. Every admin
 * page shows the form itself, so a deep link never dead-ends.
 */
export async function adminGate(error?: string): Promise<ReactNode | null> {
  try {
    await requireAdmin();
    return null;
  } catch (e) {
    if (e instanceof AdminAuthError && e.mode === "login") {
      return <LoginForm error={error === "config" ? "config" : error ? "wrong" : undefined} />;
    }
    return <Forbidden />;
  }
}

export function AdminHeader({ active, right }: { active: AdminTab; right?: ReactNode }) {
  return (
    <header className="flex flex-wrap items-end justify-between gap-x-6 gap-y-2 border-b border-border">
      <div>
        <p className="mb-3 text-[14px] font-semibold text-muted-foreground">Carthago · Control center</p>
        <nav aria-label="Admin sections" className="flex flex-wrap gap-x-6 text-[14px]">
          {TABS.map((t) => (
            <Link
              key={t.key}
              href={t.href}
              aria-current={t.key === active ? "page" : undefined}
              className={
                t.key === active
                  ? "-mb-px border-b-2 border-foreground pb-2.5 font-semibold text-foreground"
                  : "-mb-px border-b-2 border-transparent pb-2.5 text-muted-foreground transition-colors hover:text-foreground"
              }
            >
              {t.label}
            </Link>
          ))}
        </nav>
      </div>
      <div className="flex items-center gap-3 pb-2.5 text-[12px] text-faint">
        {right}
        <form method="post" action="/api/admin/logout">
          <button
            type="submit"
            className="text-muted-foreground underline decoration-border underline-offset-[3px] hover:text-foreground"
          >
            Sign out
          </button>
        </form>
      </div>
    </header>
  );
}

export function AdminSection({
  id,
  title,
  question,
  children,
  className = "mt-11",
}: {
  id?: string;
  title: string;
  /** The question the section answers, right-aligned and quiet. */
  question?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section id={id} className={className}>
      <div className="mb-1.5 flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 border-t-2 border-foreground pt-2.5">
        <h2 className="text-[18px] font-semibold tracking-[-0.01em] text-foreground">{title}</h2>
        {question && <span className="text-[13px] text-faint">{question}</span>}
      </div>
      {children}
    </section>
  );
}

/** The eight-run strip: oldest left. Green ran, red failed, grey cancelled/empty. */
export function RunStrip({
  marks,
  slots = 8,
}: {
  marks: { outcome: "success" | "failure" | "cancelled" | "running"; at: string }[];
  slots?: number;
}) {
  const pad = Math.max(0, slots - marks.length);
  const color = {
    success: "bg-positive",
    failure: "bg-negative",
    cancelled: "bg-context",
    running: "bg-primary animate-pulse",
  } as const;
  const word = { success: "succeeded", failure: "failed", cancelled: "cancelled", running: "running" } as const;
  return (
    <span
      className="inline-flex gap-[3px] align-middle"
      role="img"
      aria-label={`Last ${marks.length} runs: ${marks.map((m) => word[m.outcome]).join(", ") || "none"}`}
    >
      {Array.from({ length: pad }, (_, i) => (
        <i key={`p${i}`} className="block h-4 w-2.5 rounded-[2px] bg-hair" />
      ))}
      {marks.map((m, i) => (
        <i key={i} title={`${word[m.outcome]} · ${m.at.slice(0, 16).replace("T", " ")} UTC`} className={`block h-4 w-2.5 rounded-[2px] ${color[m.outcome]}`} />
      ))}
    </span>
  );
}
