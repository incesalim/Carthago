/**
 * The analyst's read — the comparability badge plus the latest generated memo.
 *
 * Self-contained on purpose (the page is 1,800 lines): it runs its own
 * queries, and the whole analyst_notes/analyst_signals read follows the
 * read-headlines pattern — UNCACHED direct read, try/catch, silent fallback.
 * The tables are live in D1 (migration 0037 applied; the 2026-08-01 write
 * freeze has lifted), but the guarded read stays: memo generation is a
 * dispatch-run workflow, not a cron, so most banks simply have no memo yet.
 * The badge, by contrast, is built entirely from tables that predate the
 * analyst lane (bank_audit_opinion + the sweep-established reporting unit),
 * so it renders for every bank today.
 */
import { useText } from "@/i18n/use-text";
import { getText } from "@/i18n/server";
import { SecHead } from "@/app/components/desk";
import { classifyBasisLead } from "@/app/lib/analyst/sections";
import { cachedAll, getDB } from "@/app/lib/db";

interface OpinionRow {
  period: string;
  opinion_type: string | null;
  report_kind: string | null;
  auditor: string | null;
  basis_text: string | null;
}

interface NoteRow {
  period: string;
  kind: string;
  title: string;
  body: string;
  model: string | null;
  generated_at: string;
  fact_check_passed: number;
}

interface SignalRow {
  signal_type: string;
  severity: string;
}

// Mirror of src/analyst/extract_basis_metadata.SWEEP_HORIZON: every filing up
// to and including 2026Q1 is thousand-TL, established by the 550-filing sweep.
// Later periods read the pushed analyst_basis_metadata (absent → unknown).
const SWEEP_HORIZON = "2026Q1";

const ASSURANCE: Record<string, string> = {
  review: "limited review",
  audit: "full audit",
};

async function latestNote(ticker: string, kind: string): Promise<NoteRow | null> {
  try {
    const db = await getDB();
    // The view is already partitioned by kind and filtered to passing — the
    // kind bind matches the page's selected basis, never the other one's note.
    const row = await db
      .prepare(
        "SELECT period, kind, title, body, model, generated_at, fact_check_passed " +
          "FROM v_latest_analyst_note WHERE bank_ticker = ? AND kind = ?",
      )
      .bind(ticker, kind)
      .first<NoteRow>();
    return row ?? null;
  } catch {
    return null; // table not migrated yet — render "pending"
  }
}

async function signalsFor(ticker: string, period: string, kind: string): Promise<SignalRow[]> {
  try {
    const db = await getDB();
    const { results } = await db
      .prepare(
        "SELECT signal_type, severity FROM analyst_signals " +
          "WHERE bank_ticker = ? AND period = ? AND kind = ? ORDER BY severity",
      )
      .bind(ticker, period, kind)
      .all<SignalRow>();
    return results;
  } catch {
    return [];
  }
}

/** Minimal markdown-ish renderer for the memo body — headings, bullets,
 *  paragraphs. No raw HTML ever reaches this (the body is LLM text that
 *  passed the figure guard; rendering stays text-only by construction). */
function MemoBody({ body }: { body: string }) {
  const tx = useText();
  const blocks = body.split(/\n{2,}/).map((b) => b.trim()).filter(Boolean);
  return (
    <div className="space-y-2.5">
      {blocks.map((b, i) => {
        if (b.startsWith("# ")) return null; // headline is rendered separately
        if (b.startsWith("## ")) {
          return (
            <h4 key={i} className="pt-1 text-[12px] font-bold uppercase tracking-[0.05em] text-foreground">
              {tx(b.slice(3))}
            </h4>
          );
        }
        if (b.split("\n").every((l) => l.trim().startsWith("|"))) {
          const rows = b
            .split("\n")
            .map((l) => l.trim().replace(/^\||\|$/g, "").split("|").map((c) => c.trim()))
            .filter((cells) => !cells.every((c) => /^:?-{2,}:?$/.test(c)));
          return (
            <div key={i} className="overflow-x-auto">
              <table className="w-full border-collapse text-[12px]">
                <tbody>
                  {rows.map((cells, ri) => (
                    <tr key={ri} className="border-b border-hair">
                      {cells.map((c, ci) => (
                        <td key={ci} className={`py-1 pr-3 align-top ${ri === 0 ? "font-semibold text-foreground" : "font-mono text-[12px] text-muted-foreground"}`}>
                          {tx(c)}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          );
        }
        if (/^[-*] /m.test(b)) {
          return (
            <ul key={i} className="list-disc space-y-1 pl-4 text-[12px] leading-relaxed text-muted-foreground">
              {b.split(/\n/).map((li, j) => (
                <li key={j}>{tx(li.replace(/^[-*] /, ""))}</li>
              ))}
            </ul>
          );
        }
        return (
          <p key={i} className="text-[12px] leading-relaxed text-muted-foreground">
            {tx(b)}
          </p>
        );
      })}
    </div>
  );
}

async function validationFor(
  ticker: string,
  period: string,
  kind: string,
): Promise<{ statement: string; checks_failed: number }[]> {
  try {
    return await cachedAll<{ statement: string; checks_failed: number }>(
      "SELECT statement, checks_failed FROM bank_audit_validation " +
        "WHERE bank_ticker = ? AND period = ? AND kind = ? ORDER BY statement",
      [ticker, period, kind],
    );
  } catch {
    return [];
  }
}

export default async function AnalystSection({
  ticker,
  kind,
}: {
  ticker: string;
  kind: string;
}) {
  const tx = await getText();
  const opinions = await cachedAll<OpinionRow>(
    "SELECT period, opinion_type, report_kind, auditor, basis_text " +
      "FROM bank_audit_opinion WHERE bank_ticker = ? AND kind = ? ORDER BY period",
    [ticker, kind],
  );
  if (opinions.length === 0) return null;

  const latest = opinions[opinions.length - 1];
  let streak = 0;
  for (let i = opinions.length - 1; i >= 0; i--) {
    if (opinions[i].opinion_type === "qualified") streak++;
    else break;
  }
  const lead = latest.basis_text
    ? latest.basis_text.slice(0, 600).replace(/\s+/g, " ").trim()
    : null;
  const category = classifyBasisLead(lead);
  // Before the sweep horizon every filing is confirmed in thousand TL; after it
  // the unit is not yet confirmed, so the badge says nothing rather than
  // printing "unit pending" to visitors.
  const unit = latest.period <= SWEEP_HORIZON ? "thousand TL" : null;

  // The quarter is already in the heading's meta line; the badge carries the
  // filing's basis only, each part translated.
  const badge = [
    ASSURANCE[latest.report_kind ?? ""] ?? latest.report_kind ?? "assurance n/a",
    kind,
    "BRSA basis",
    ...(unit ? [unit] : []),
    latest.opinion_type === "qualified"
      ? tx("Qualified{0}{1}{2}", {0: category === "free_provision" ? " — free provision" : "", 1: latest.auditor ? ` (${latest.auditor})` : "", 2: streak > 1 ? tx(" · {0} quarters running", {0: streak}) : ""})
      : `${latest.opinion_type ?? "opinion n/a"}${latest.auditor ? ` (${latest.auditor})` : ""}`,
  ].map((part, i) => {
    const text = tx(part);
    return i === 0 ? text.charAt(0).toLocaleUpperCase(tx.locale) + text.slice(1) : text;
  }).join(" · ");

  const [note, signals, checks] = await Promise.all([
    latestNote(ticker, kind),
    signalsFor(ticker, latest.period, kind),
    validationFor(ticker, latest.period, kind),
  ]);
  // The header states what the validator actually found for this quarter. It
  // used to read "automated checks passed" for every bank, whatever the
  // bank_audit_validation rows said.
  const failing = checks.filter((c) => c.checks_failed > 0).map((c) => c.statement.replace(/_/g, " "));
  const checksMeta = checks.length === 0
    ? tx("{0} · no validation results stored", { 0: latest.period })
    : failing.length === 0
      ? tx("{0} · all {1} statements reconcile", { 0: latest.period, 1: checks.length })
      : tx("{0} · {1} of {2} statements reconcile; not yet: {3}", { 0: latest.period, 1: checks.length - failing.length, 2: checks.length, 3: failing.map((name) => tx(name)).join(", ") });

  // Only a memo that passed its fact check earns the "analyst's read" heading.
  // Without one the section is just the auditor's opinion — no placeholder,
  // no workflow names, nothing that reads as unfinished to a visitor.
  const hasMemo = !!note && note.fact_check_passed === 1;

  return (
    <section className="mt-8">
      <SecHead
        title={tx(hasMemo ? "The analyst's read" : "Audit opinion")}
        meta={checksMeta}
        className="mb-2"
      />
      <p className="mb-3 text-[12px] text-faint">{badge}</p>

      {latest.opinion_type === "qualified" && lead && (
        <details className="mb-3 border-b border-hair pb-2.5">
          <summary className="cursor-pointer text-[12px] font-semibold text-primary">{tx("What the auditor said — basis for the qualified opinion")}</summary>
          <p className="mt-1.5 text-[12px] italic leading-relaxed text-muted-foreground">“{tx(lead)}…”</p>
        </details>
      )}

      {hasMemo && signals.length > 0 && (
        <p className="mb-3 text-[12px] text-muted-foreground">
          {tx(signals.length)}{tx(" comparability signal")}{tx(signals.length === 1 ? "" : "s")}{tx(" this quarter:")}{" "}
          <span className="font-mono text-[12px]">
            {tx(signals.map((s) => `${s.signal_type} [${s.severity}]`).join(" · "))}
          </span>
        </p>
      )}

      {hasMemo && note ? (
        <>
          <h3 className="mb-2 text-[13.5px] font-bold leading-snug text-foreground">{tx(note.title)}</h3>
          <MemoBody body={note.body} />
          <p className="mt-2.5 text-[12px] text-faint">
            {tx(note.period)} · {tx(note.kind)} · {tx("AI-written · generated ")}{tx(note.generated_at.slice(0, 10))}{tx(" · automated checks passed — figures matched to stored rows; wording is the model's")}</p>
        </>
      ) : null}
    </section>
  );
}
