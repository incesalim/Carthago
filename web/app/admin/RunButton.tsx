"use client";

/**
 * Dispatch one allow-listed workflow from the admin pages (POST
 * /api/admin/dispatch, which re-validates the workflow and inputs). Optional
 * bank picker for the audit workflow; the confirm names what will run.
 * After a successful dispatch the page re-reads itself so the new run shows.
 */
import { useRouter } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";

export default function RunButton({
  workflow,
  label,
  text = "Run",
  banks,
  writesD1 = false,
  primary = false,
}: {
  workflow: string;
  /** The job's name, for the confirm and the toast. */
  label: string;
  text?: string;
  /** Show a bank picker (audit workflow only). */
  banks?: readonly string[];
  writesD1?: boolean;
  primary?: boolean;
}) {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [bank, setBank] = useState("");

  async function run() {
    if (busy) return;
    const scope = bank ? ` for ${bank} (latest period)` : "";
    const warn = writesD1 ? "\n\nThis job writes to D1." : "";
    if (!window.confirm(`Run "${label}"${scope} now?${warn}`)) return;
    setBusy(true);
    try {
      const res = await fetch("/api/admin/dispatch", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ workflow, ...(bank ? { bank } : {}) }),
      });
      const body = (await res.json().catch(() => ({}))) as { error?: string };
      if (res.ok) {
        toast.success(`Started ${label}${scope}`, { description: "It appears in the run strip within a minute." });
        setTimeout(() => router.refresh(), 4000);
      } else {
        toast.error(`Couldn't start ${label}`, { description: body.error ?? `HTTP ${res.status}` });
      }
    } catch {
      toast.error(`Couldn't start ${label}`);
    } finally {
      setBusy(false);
    }
  }

  return (
    <span className="inline-flex items-center gap-2 whitespace-nowrap">
      {banks && banks.length > 0 && (
        <select
          aria-label={`Bank for ${label}`}
          value={bank}
          onChange={(e) => setBank(e.target.value)}
          className="h-7 rounded-md border border-border bg-card px-1.5 text-[12px] text-foreground"
        >
          <option value="">All banks</option>
          {banks.map((b) => (
            <option key={b} value={b}>
              {b}
            </option>
          ))}
        </select>
      )}
      <button
        type="button"
        onClick={() => void run()}
        disabled={busy}
        className={
          primary
            ? "rounded-md border border-border px-3 py-1 text-[13px] text-foreground transition-colors hover:border-foreground disabled:opacity-50"
            : "text-[13px] text-primary hover:underline disabled:opacity-50"
        }
      >
        {busy ? "Starting…" : text}
      </button>
    </span>
  );
}
