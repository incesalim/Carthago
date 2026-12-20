/**
 * The bank page's profit bridge (2026-12-20): the waterfall and the interest
 * fan merged into ONE vertical bridge, so the reader follows a single picture.
 *
 *   interest income  (stacked by source: loans, securities, reserves, …)
 *   − interest expense (stacked by destination: deposits, borrowing, …)
 *   = net interest income
 *   + net fees  + other income (dividend, trading, other operating, netted)
 *   = gross operating profit
 *   − provisions (expected credit losses + other provisions)
 *   − personnel  − other operating expenses
 *   = net operating profit
 *   ± other items (merger surplus, equity-method, monetary position, discontinued)
 *   − tax
 *   = net profit
 *
 * Built ONLY from a renderable `buildWaterfall` (which reconciles every subtotal
 * against the filing) and, for the two stacked columns, a renderable
 * `buildInterestFlow` (which closes both fans against filed interest income).
 * When the fan doesn't close, the interest columns are drawn as single blocks.
 */
import type { InterestFlow, Waterfall } from "./pl-shape";

export interface BridgeSegment {
  label: string;
  value: number;
}

export type BridgeKind = "in" | "out" | "sub" | "res";

export interface BridgeColumn {
  id: string;
  label: string;
  kind: BridgeKind;
  /** Signed delta for in/out; the level for sub/res. */
  value: number;
  /** Bar span on the running total. */
  from: number;
  to: number;
  /** Interest income by source / interest expense by destination (magnitudes). */
  segments?: BridgeSegment[];
}

export interface ProfitBridge {
  columns: BridgeColumn[];
  domain: [number, number];
  /** Shares for the computed lead, or null when the input doesn't resolve. */
  facts: {
    expensePer100: number | null;
    feesCoverCosts: number | null;
    taxRate: number | null;
    topSource: BridgeSegment | null;
  };
}

const MERGE: Record<string, { id: string; label: string }> = {
  dividend: { id: "other_income", label: "Other income, net" },
  trading: { id: "other_income", label: "Other income, net" },
  other_income: { id: "other_income", label: "Other income, net" },
  ecl: { id: "provisions", label: "Provisions" },
  merger: { id: "other_items", label: "Other items" },
  equity_method: { id: "other_items", label: "Other items" },
  monetary: { id: "other_items", label: "Other items" },
  disc_ops: { id: "other_items", label: "Other items" },
};

const SUB_LABEL: Record<string, string> = {
  nii: "Net interest income",
  gross_op: "Gross operating profit",
  net_op: "Net operating profit",
};

export function buildProfitBridge(wf: Waterfall, flow: InterestFlow | null): ProfitBridge | null {
  if (!wf.renderable || wf.steps.length === 0) return null;

  // 1. Merge the waterfall's steps into the bridge's columns, in order. Tax is
  //    kept after "other items" so the bridge always ends tax → net profit.
  type Draft = { id: string; label: string; kind: BridgeKind; value: number };
  const drafts: Draft[] = [];
  let tax: Draft | null = null;
  for (const s of wf.steps) {
    if (s.kind === "subtotal") {
      if (s.id === "pretax") continue; // folded: other items → tax → net profit
      drafts.push({ id: s.id, label: SUB_LABEL[s.id] ?? s.label, kind: "sub", value: s.reported });
      continue;
    }
    if (s.kind === "result") {
      if (tax) drafts.push(tax);
      drafts.push({ id: "net_profit", label: s.reported < 0 ? "Net loss" : "Net profit", kind: "res", value: s.reported });
      continue;
    }
    if (s.id === "tax") {
      tax = { id: "tax", label: "Tax", kind: s.delta < 0 ? "out" : "in", value: s.delta };
      continue;
    }
    const m = s.id.startsWith("prov_") ? MERGE.ecl : MERGE[s.id];
    const id = m?.id ?? s.id;
    const label =
      m?.label ??
      ({
        interest_income: "Interest income",
        interest_expense: "Interest expense",
        net_fees: "Net fees and commissions",
        personnel: "Personnel expenses",
        other_opex: "Other operating expenses",
      } as Record<string, string>)[s.id] ??
      s.label;
    const prev = drafts[drafts.length - 1];
    // Merge only into the IMMEDIATELY preceding column of the same group, so a
    // merged column never jumps across a subtotal.
    if (m && prev && prev.id === id) prev.value += s.delta;
    else drafts.push({ id, label, kind: s.delta < 0 ? "out" : "in", value: s.delta });
  }

  // 2. Running totals.
  let run = 0;
  const columns: BridgeColumn[] = [];
  for (const d of drafts) {
    if (d.kind === "sub" || d.kind === "res") {
      columns.push({ ...d, from: 0, to: d.value });
      run = d.value;
      continue;
    }
    if (d.value === 0) continue;
    const kind: BridgeKind = d.value < 0 ? "out" : "in";
    columns.push({ ...d, kind, from: run, to: run + d.value });
    run += d.value;
  }

  // 3. The two interest columns, stacked when the fan closes.
  if (flow?.renderable) {
    const inc = columns.find((c) => c.id === "interest_income");
    const exp = columns.find((c) => c.id === "interest_expense");
    if (inc) inc.segments = flow.sources.map((n) => ({ label: n.label, value: n.value }));
    if (exp) exp.segments = flow.dests.filter((n) => !n.hero).map((n) => ({ label: n.label, value: n.value }));
  }

  const ends = columns.flatMap((c) => [c.from, c.to]);
  const domain: [number, number] = [Math.min(0, ...ends), Math.max(0, ...ends)];

  const income = columns.find((c) => c.id === "interest_income")?.value ?? null;
  const expense = columns.find((c) => c.id === "interest_expense")?.value ?? null;
  const fees = columns.find((c) => c.id === "net_fees")?.value ?? null;
  const costs =
    -(columns.find((c) => c.id === "personnel")?.value ?? 0) -
    (columns.find((c) => c.id === "other_opex")?.value ?? 0);
  const taxCol = columns.find((c) => c.id === "tax");
  const pretax = wf.steps.find((s) => s.id === "pretax")?.reported ?? null;
  const topSource = flow?.renderable && flow.sources[0] ? { label: flow.sources[0].label, value: flow.sources[0].value } : null;

  return {
    columns,
    domain,
    facts: {
      expensePer100: income && expense != null && income > 0 ? (-expense / income) * 100 : null,
      feesCoverCosts: fees != null && fees > 0 && costs > 0 ? (fees / costs) * 100 : null,
      taxRate: taxCol && pretax && pretax > 0 && taxCol.value < 0 ? (-taxCol.value / pretax) * 100 : null,
      topSource: topSource && income ? { label: topSource.label, value: (topSource.value / income) * 100 } : null,
    },
  };
}
