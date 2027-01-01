/**
 * The auditor's opinion on the latest filing: assurance, basis, unit, opinion
 * and, when qualified, what the auditor said.
 *
 * Until 2027-01-01 this section also printed the first-generation analyst memo
 * (`v_latest_analyst_note`) when a bank had one. Salim had the two that were
 * live removed: they were two quarters old and read a sector-wide fall in
 * capital ratios as the bank's own. The rows stay in D1; no analyst text is
 * shown here until he approves it (docs/ANALYST_V2.md).
 */
import { getText } from "@/i18n/server";
import { SecHead } from "@/app/components/desk";
import { classifyBasisLead } from "@/app/lib/analyst/sections";
import { cachedAll } from "@/app/lib/db";

interface OpinionRow {
  period: string;
  opinion_type: string | null;
  report_kind: string | null;
  auditor: string | null;
  basis_text: string | null;
}

// Mirror of src/analyst/extract_basis_metadata.SWEEP_HORIZON: every filing up
// to and including 2026Q1 is thousand-TL, established by the 550-filing sweep.
// Later periods read the pushed analyst_basis_metadata (absent → unknown).
const SWEEP_HORIZON = "2026Q1";

const ASSURANCE: Record<string, string> = {
  review: "limited review",
  audit: "full audit",
};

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

  const checks = await validationFor(ticker, latest.period, kind);
  // The header states what the validator actually found for this quarter. It
  // used to read "automated checks passed" for every bank, whatever the
  // bank_audit_validation rows said.
  const failing = checks.filter((c) => c.checks_failed > 0).map((c) => c.statement.replace(/_/g, " "));
  const checksMeta = checks.length === 0
    ? tx("{0} · no validation results stored", { 0: latest.period })
    : failing.length === 0
      ? tx("{0} · all {1} statements reconcile", { 0: latest.period, 1: checks.length })
      : tx("{0} · {1} of {2} statements reconcile; not yet: {3}", { 0: latest.period, 1: checks.length - failing.length, 2: checks.length, 3: failing.map((name) => tx(name)).join(", ") });

  return (
    <section className="mt-8">
      <SecHead
        title={tx("Audit opinion")}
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
    </section>
  );
}
